#!/usr/bin/env python3
"""Persist open-parlament reports into a linked SQLite entity graph."""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import ast
import json
import logging
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Collection, Iterable, Mapping
from urllib.parse import urlsplit

import acquisition
import reviewed_units
import speech_kinds
import derive
import dip_cache
import dip_text
import person_registry as registry
import politikfelder
import antrag_text
import publication_state as publication
import vote_links
import protocol_cut
import protocol_text
import reden
import reviewed_end_times
import validate_dip_protocol
import zwischenrufe
from publication_state import AcquisitionState
from stable_ids import (
    AgendaKey, agenda_keys, agenda_occurrence_id, canonical_dip_person_id, contribution_occurrence_id, key_text,
    document_id, document_issuer, document_number as document_number_canonical,
    roster_occurrence_id, source_index, stable_key,
    unprinted_contribution_id, withheld_contribution_id, withheld_occurrence_id, withheld_turn_id,
)


SCHEMA_VERSION = 30
UPGRADE_INSTRUCTION = "Run python3 scripts/build_site.py --offline --repersist --output-dir <site-dir> to upgrade the build store."

def require_current_schema(conn):
    columns = {row[1]: row[2] for row in conn.execute("PRAGMA table_info(mps)")}
    if columns and (columns.get("id") != "TEXT" or "person_id" not in columns):
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    proceedings = {row[1] for row in conn.execute("PRAGMA table_info(proceedings)")}
    if proceedings and "sachgebiet" not in proceedings:
        # Before schema 5: initialize() would add the Politikfeld tables empty and stamp version 5.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if proceedings and "abstract" not in proceedings:
        # Schema 5: initialize() would add vote_proceedings empty, leave every
        # votes.context_state NULL and stamp version 6.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    votes = {row[1] for row in conn.execute("PRAGMA table_info(votes)")}
    if votes and "debate_url" not in votes:
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if votes and "passage_state" not in votes:
        # Schema 7: initialize() would add vote_passages empty and leave every
        # votes.passage_state NULL.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if votes and not {"application_result", "abweichler_count"} <= votes:
        # Schema 12: the outcome and the Abweichler figures were computed by
        # each reader; they are written at persist from the cached reports.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if votes and "top_link_step" not in votes:
        # Schema 14: no deciding step, and the basis CHECK lacks einzelplan and
        # drucksache_call; vote_links works both out from the cached reports.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if votes and not {"vote_heading", "rank", "passage_metadata_missing"} <= votes:
        # Schema 24: no printed heading, name or list order of a vote, and no word on
        # what was not fetched; they are only in the cached reports and DIP answers.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    positions = {row[1] for row in conn.execute("PRAGMA table_info(proceeding_positions)")}
    if positions and "page_start_quadrant" not in positions:
        # Schema 25: a position without the quarters of its pages; only the cached reports hold them.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    item_votes = {row[1] for row in conn.execute("PRAGMA table_info(agenda_item_votes)")}
    if item_votes and "basis" not in item_votes:
        # Schema 13: the links carried no basis; vote_links works it out from the cached reports.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if columns and not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='party_seats'").fetchone():
        # Schema 8: initialize() would add the seat tables empty and stamp version 9.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    fractions = {row[1] for row in conn.execute("PRAGMA table_info(vote_fractions)")}
    if fractions and "rank" not in fractions:
        # Schema 9: no link and fraction order, no per-item Drucksache url, and a
        # missing vote total stored as 0. None of it can be derived from the
        # store, so the cached reports are persisted again.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    rule_inputs = {row[1] for row in conn.execute("PRAGMA table_info(speech_rule_inputs)")}
    if rule_inputs and "reviewed_digest" not in rule_inputs:
        # Schema 11: no withheld Reden (ADR 0005), and speeches.sequence counted
        # stored speeches instead of the source position; the cached XML is re-read.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    vote_members = {row[1] for row in conn.execute("PRAGMA table_info(vote_members)")}
    if vote_members and "listed_party_id" not in vote_members:
        # Schema 10: every Stimme still counts for the group the page lists, and
        # the correction needs the cached reports.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if vote_members and "abweichung" not in vote_members:
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if columns:
        # A store with current mps rows must carry its whole registry:
        # require_current alone accepts a store with no registry tables at all.
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not set(registry.REGISTRY_TABLES) <= tables:
            raise registry.RegistryError("Incomplete person registry; restore the build-store backup")
        registry.require_current(conn)
    protocols = {row[1] for row in conn.execute("PRAGMA table_info(protocols)")}
    if protocols and not {"xml_cut", "sitting_end_corrected"} <= protocols:
        # Schema 15: no mark for a cut Protokoll file and no unprinted_contributions
        # (E16); the cached reports are read again under the cut rule.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if protocols and not {"xml_cut_unplaced_reden", "xml_cut_page"} <= protocols:
        # Schema 16: no count of the DIP Reden a cut cannot place, so a floor
        # and a sitting DIP has not indexed would read as exact counts. Schema 26: no
        # place where a cut file ends.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    withheld = {row[1] for row in conn.execute("PRAGMA table_info(withheld_units)")}
    if withheld and "dip_person_id" not in withheld:
        # Schema 17: no erased units (ADR 0007): no withheld_contributions and no
        # DIP identity on a withheld Rede; the cached reports are read again.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if withheld and "would_be" not in withheld:
        # Schema 18: no would_be on a withheld unit, so erste-reden counted a
        # withheld Beitrag as a first Rede; the cached reports are read again.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    turns = {row[1] for row in conn.execute("PRAGMA table_info(withheld_turns)")}
    if turns and "would_be" not in turns:
        # Schema 19: no reading of a nested turn, so erste-reden missed a whole
        # Rede nested in a withheld unit (18/2 Korte); the cached reports are read again.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    for table, columns_read in (("speeches", {"speaker_name", "speaker_role"}), ("contributions", {"speaker_role"}),
                                ("agenda_items", {"has_procedural_rede"}), ("agenda_item_positions", {"placed_by_paper"}), ("agenda_item_heading_paragraphs", {"text"}),
                                ("protocol_warnings", {"text"})):
        held = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if protocols and not columns_read <= held:
            # Schema 26: what a Dossier prints of a Rede, a heading and the evaluation was only in the cached reports.
            raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if protocols and not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sittings'").fetchone():
        # Schema 21: initialize() would add the catalogue and the exclusion record
        # empty, and the site would say that no sitting was left out.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if protocols and not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='position_decisions'").fetchone():
        # Schema 22: initialize() would add the decisions and referrals empty, and
        # every motion would read as one on which nothing was decided.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if protocols and not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='protocol_acquisition'").fetchone():
        # Schema 23: initialize() would add the table empty, and no sitting would
        # say how completely it was fetched; the cached reports are read again.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    if protocols and conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name IN ('reactions', 'reaction_notes')").fetchone()[0] < 2:
        # Before schema 30: initialize() would add the tables empty, and every sitting
        # would read as one without Beifall.
        raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)
    documents = {row[1] for row in conn.execute("PRAGMA table_info(documents)")}
    if documents and "herausgeber" not in documents:
        # Schema 3 keyed a document by number and URL; its ids and junctions
        # are re-minted from the cached reports, never migrated in place.
        raise RuntimeError("Old build-store schema (documents keyed by URL). " + UPGRADE_INSTRUCTION)
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone():
        stamped = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        if stamped is not None and stamped < 21:
            # Schema 20: agenda_items.id hashed the item's position in the sitting, so an
            # item the source gained renamed the ones after it. No column shows it.
            raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)



def require_current_speech_rules(conn: sqlite3.Connection) -> None:
    """Certify persisted inputs, independently of report files and schema IDs."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speech_rule_inputs'").fetchone()
    invalid = not exists
    if exists:
        invalid = bool(conn.execute(
            "SELECT 1 FROM protocols p LEFT JOIN speech_rule_inputs r ON r.protocol_id=p.id "
            "WHERE r.version IS NULL OR r.version != ? LIMIT 1", (speech_kinds.VERSION,)
        ).fetchone())
    if invalid:
        raise RuntimeError(f"Missing/stale persisted speech rules (required {speech_kinds.VERSION}). "
                           "Run --offline --repersist with the complete cached XML/reports before facts, export or rendering.")
    # The reviewed list changes what a parse emits, so a sitting persisted under
    # other entries than the file holds now is stale too (R3).
    stale_reviewed = sorted(
        str(document_number or protocol_id)
        for protocol_id, document_number, stored in conn.execute(
            "SELECT p.id, p.document_number, r.reviewed_digest FROM protocols p "
            "JOIN speech_rule_inputs r ON r.protocol_id = p.id")
        if stored != reviewed_units.sitting_digest(str(document_number or ""))
    ) if exists else []
    if stale_reviewed:
        shown = ", ".join(stale_reviewed[:5]) + (f" and {len(stale_reviewed) - 5} more" if len(stale_reviewed) > 5 else "")
        raise RuntimeError(f"Persisted Reden of {shown} predate the current scripts/reviewed_units.json. "
                           "Run --offline --repersist with the complete cached XML/reports before facts, export or rendering.")
    # The corrected end times are a persisted input too (scripts/reviewed_end_times.json, D2).
    stale_end = [
        str(number) for number, stored in conn.execute("SELECT document_number, sitting_end_corrected FROM protocols")
        if stored != getattr(reviewed_end_times.for_sitting(str(number or "")), "end", None)
    ] if "sitting_end_corrected" in {row[1] for row in conn.execute("PRAGMA table_info(protocols)")} else []
    if stale_end:
        raise RuntimeError(f"Persisted end times of {', '.join(sorted(stale_end)[:5])} predate the current "
                           "scripts/reviewed_end_times.json. Run --offline --repersist before facts, export or rendering.")
    # The cut rule decides which sittings are marked and what unprinted_contributions holds (E16).
    stale_cut = conn.execute(
        "SELECT p.document_number FROM protocols p JOIN speech_rule_inputs r ON r.protocol_id = p.id "
        "WHERE r.cut_rule_version IS NOT ? ORDER BY p.document_number LIMIT 1", (protocol_cut.CUT_RULE_VERSION,)
    ).fetchone() if exists else None
    if stale_cut:
        raise RuntimeError(f"Persisted sittings such as {stale_cut[0]} predate the current rule for cut Protokoll files "
                           f"({protocol_cut.CUT_RULE_VERSION}). Run --offline --repersist with the complete cached "
                           "XML/reports before facts, export or rendering.")
    # The Antrag passages are a persisted input too: a store persisted by another
    # extractor holds passages the pages would no longer quote.
    stale = conn.execute(
        "SELECT document_number FROM documents WHERE forderung_state IS NOT NULL "
        "AND forderung_version IS NOT ? LIMIT 1", (antrag_text.EXTRACTOR_VERSION,)
    ).fetchone() if "forderung_version" in {row[1] for row in conn.execute("PRAGMA table_info(documents)")} else None
    if stale:
        raise RuntimeError(f"Stale persisted Antrag passages (extractor {antrag_text.EXTRACTOR_VERSION} required, "
                           f"e.g. Drucksache {stale[0]}). Run --offline --repersist before facts, export or rendering.")




def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def clean(value: Any) -> str | None:
    """A stored text value by the one key rule (``stable_ids.key_text``)."""
    return key_text(value)


def clean_wording(value: Any) -> str | None:
    """A stored wording: ``clean`` inside each paragraph, the paragraph breaks kept."""
    if value is None:
        return None
    return protocol_text.join_paragraphs(str(value).split(protocol_text.PARAGRAPH_BREAK)) or None


def page_number(page: dict[str, Any] | None) -> int | None:
    if not page or page.get("page") is None:
        return None
    try:
        return int(page["page"])
    except (TypeError, ValueError):
        return None


def source_page_ref(page: dict[str, Any] | None) -> tuple[int | None, str | None]:
    if not page:
        return None, None
    return page_number(page), clean(page.get("quadrant"))


def require_build_store(conn: sqlite3.Connection, db_path: Path) -> None:
    """Refuse an exported distribution SQLite (nonzero user_version or a
    datenstand table) as the build store. ``connect``, the facts engine
    (``run_facts_engine``) and the rebuild (``_rebuild_database_from_entries``)
    check this before they compute into or replace a store."""
    user_version = conn.execute("PRAGMA user_version").fetchone()[0]
    has_datenstand = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'datenstand'"
    ).fetchone()
    if user_version or has_datenstand:
        raise RuntimeError(
            f"error: {db_path} is a distribution copy (user_version={user_version}); "
            "it cannot be used as the build store"
        )


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        require_build_store(conn, db_path)
    except RuntimeError:
        conn.close()
        raise
    return conn


def _sql_list(values: tuple[str, ...]) -> str:
    """A SQL value list for a CHECK constraint, from the closed lists in politikfelder."""
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def initialize(conn: sqlite3.Connection) -> None:
    require_current_schema(conn)
    registry.initialize(conn)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
          version INTEGER PRIMARY KEY NOT NULL,
          applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS parties (
          id TEXT PRIMARY KEY NOT NULL,
          name TEXT NOT NULL UNIQUE,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mps (
          id TEXT PRIMARY KEY NOT NULL,
          identity_key TEXT NOT NULL UNIQUE,
          person_id TEXT NOT NULL REFERENCES persons(id),
          dip_person_id TEXT UNIQUE,
          xml_redner_id TEXT,
          display_name TEXT NOT NULL,
          title TEXT,
          function TEXT,
          wahlperiode TEXT,
          profile_url TEXT,
          party_id TEXT REFERENCES parties(id) ON DELETE SET NULL,
          birth_year INTEGER,
          gender TEXT,
          profession TEXT,
          wahlkreis TEXT,
          bundesland TEXT,
          aw_politician_id INTEGER,
          aw_match TEXT,
          person_roles_json TEXT,
          is_mdb INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS protocols (
          id TEXT PRIMARY KEY NOT NULL,
          document_number TEXT NOT NULL UNIQUE,
          date TEXT,
          title TEXT,
          verteildatum TEXT,
          pdf_url TEXT,
          xml_url TEXT,
          xml_header_json TEXT NOT NULL DEFAULT '{}',
          -- 1 when the Protokoll XML is a first edition that stops partway
          -- through the sitting (E16, protocol_cut): its Reden are incomplete.
          xml_cut INTEGER NOT NULL DEFAULT 0 CHECK (xml_cut IN (0, 1)),
          xml_final_announced TEXT,
          xml_last_rede_id TEXT,
          -- Where the last Rede of a cut file begins, and whether its
          -- Inhaltsverzeichnis or DIP gives it (protocol_cut). NULL without a place.
          xml_cut_page INTEGER,
          xml_cut_page_quadrant TEXT,
          xml_cut_place_from TEXT CHECK (xml_cut_place_from IN ('inhaltsverzeichnis', 'dip')),
          -- How many DIP Reden a cut file's cut cannot place before or after it
          -- (protocol_cut.unplaced): 0 when its count of Reden after the cut is
          -- exact, more when that count is a floor; NULL when DIP has not indexed
          -- the sitting (the count is open) and for a sitting that is not cut.
          xml_cut_unplaced_reden INTEGER CHECK (xml_cut_unplaced_reden >= 0),
          -- The end time the printed PDF gives where scripts/reviewed_end_times.json
          -- corrects the XML head (HH:MM); NULL elsewhere. xml_header_json stays as printed.
          sitting_end_corrected TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        -- What DIP lists in the part of a sitting its cut Protokoll file does
        -- not print (E16): Reden after the file's last <rede> and Reden zu
        -- Protokoll no stored one matches. No text, in no count: they are no Reden.
        CREATE TABLE IF NOT EXISTS unprinted_contributions (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          dip_activity_id TEXT NOT NULL,
          kind TEXT NOT NULL CHECK (kind IN ('rede', 'zu_protokoll')),
          mp_id TEXT REFERENCES mps(id) ON DELETE SET NULL,
          dip_person_id TEXT,
          speaker TEXT NOT NULL,
          page INTEGER,
          page_quadrant TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(protocol_id, dip_activity_id)
        );

        CREATE TABLE IF NOT EXISTS agenda_items (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          item_index INTEGER NOT NULL,
          top_id TEXT,
          heading TEXT,
          page_start INTEGER,
          page_start_quadrant TEXT,
          page_end INTEGER,
          page_end_quadrant TEXT,
          -- 1 where the item prints a <rede> the reviewed list reads as a procedural
          -- step or as Sitzungsleitung (ADR 0004), which is stored nowhere.
          has_procedural_rede INTEGER NOT NULL DEFAULT 0 CHECK (has_procedural_rede IN (0, 1)),
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(protocol_id, item_index)
        );

        -- The heading paragraphs of an item as printed, those after a Rede too, each
        -- with its klasse in the XML and the tabs the XML sets. agenda_items.heading
        -- joins some of them to one line (validate_dip_protocol.heading_lines).
        CREATE TABLE IF NOT EXISTS agenda_item_heading_paragraphs (
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          print_class TEXT NOT NULL,
          text TEXT NOT NULL,
          PRIMARY KEY (agenda_item_id, rank)
        );

        CREATE TABLE IF NOT EXISTS proceedings (
          id TEXT PRIMARY KEY NOT NULL,
          title TEXT,
          proceeding_type TEXT,
          sachgebiet TEXT,
          abstract TEXT,
          wahlperiode INTEGER,
          -- DIP's beratungsstand on the day status_as_of. Both NULL: this project has
          -- no answer. Only status NULL: DIP names no state. Never "rejected".
          status TEXT,
          status_as_of TEXT,
          last_document_date TEXT,
          initiators_json TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        -- DIP's Verkündungen of a Gesetz, and the days it or parts of it take
        -- effect, each in DIP's order from 1.
        CREATE TABLE IF NOT EXISTS proceeding_promulgations (
          proceeding_id TEXT NOT NULL REFERENCES proceedings(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          kind TEXT,
          signed_on TEXT,
          promulgated_on TEXT,
          citation TEXT,
          pdf_url TEXT,
          PRIMARY KEY (proceeding_id, rank)
        );

        CREATE TABLE IF NOT EXISTS proceeding_effective_dates (
          proceeding_id TEXT NOT NULL REFERENCES proceedings(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          date TEXT,
          note TEXT,
          PRIMARY KEY (proceeding_id, rank)
        );

        CREATE TABLE IF NOT EXISTS proceeding_positions (
          id TEXT PRIMARY KEY NOT NULL,
          proceeding_id TEXT REFERENCES proceedings(id) ON DELETE CASCADE,
          position_type TEXT,
          proceeding_type TEXT,
          title TEXT,
          document_kind TEXT,
          activity_count INTEGER,
          document_number TEXT,
          page TEXT,
          page_start TEXT,
          page_start_quadrant TEXT,
          page_end TEXT,
          page_end_quadrant TEXT,
          pdf_url TEXT,
          xml_url TEXT,
          mitberaten_json TEXT NOT NULL DEFAULT '[]',
          abstract TEXT,
          protocol_id TEXT REFERENCES protocols(id) ON DELETE CASCADE,
          -- DIP's nachtrag and fortsetzung; NULL where DIP gives neither yes nor no.
          is_supplement INTEGER CHECK (is_supplement IN (0, 1)),
          is_continuation INTEGER CHECK (is_continuation IN (0, 1)),
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        -- What the Bundestag decided on a position, one row per decision DIP records
        -- (beschlussfassung), in DIP's order from 1 and DIP's words. vote_method is
        -- NULL where DIP names no kind of vote.
        CREATE TABLE IF NOT EXISTS position_decisions (
          proceeding_position_id TEXT NOT NULL REFERENCES proceeding_positions(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          tenor TEXT,
          vote_method TEXT,
          majority TEXT,
          note TEXT,
          document_numbers TEXT,
          page TEXT,
          PRIMARY KEY (proceeding_position_id, rank)
        );

        -- The committees a position was referred to (ueberweisung), as above.
        CREATE TABLE IF NOT EXISTS position_referrals (
          proceeding_position_id TEXT NOT NULL REFERENCES proceeding_positions(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          committee TEXT,
          committee_short TEXT,
          is_lead INTEGER CHECK (is_lead IN (0, 1)),
          referral_type TEXT,
          PRIMARY KEY (proceeding_position_id, rank)
        );

        CREATE TABLE IF NOT EXISTS documents (
          id TEXT PRIMARY KEY NOT NULL,
          herausgeber TEXT NOT NULL CHECK (herausgeber IN ('BT', 'BR')),
          document_number TEXT NOT NULL,
          url TEXT NOT NULL DEFAULT '',
          document_type TEXT,
          date TEXT,
          title TEXT,
          origin_json TEXT NOT NULL DEFAULT '[]',
          -- The title in DIP's record of a quoted Antrag, only where "title", from
          -- the Vorgangsposition, words it differently (settle_quoted_documents).
          own_title TEXT,
          forderung TEXT,
          forderung_state TEXT CHECK (forderung_state IN (%(document_states)s)),
          forderung_version INTEGER,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(herausgeber, document_number)
        );

        -- The Tagesordnungspunkte a DIP position was debated under: the build
        -- assigns them by shared pages and title or Drucksache
        -- (vote_links.item_positions), DIP names none. One position can lie under
        -- several (the Haushaltsgesetz under several Einzelpläne): one row per
        -- item, rank the position's place among that item's, from 1: in DIP order,
        -- then those placed by their own Drucksache (paper_links).
        CREATE TABLE IF NOT EXISTS agenda_item_positions (
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          proceeding_position_id TEXT NOT NULL REFERENCES proceeding_positions(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          -- 1 for those placed by their own Drucksache. Votes and Politikfelder
          -- pass over them.
          placed_by_paper INTEGER NOT NULL DEFAULT 0 CHECK (placed_by_paper IN (0, 1)),
          PRIMARY KEY (agenda_item_id, proceeding_position_id)
        );

        CREATE TABLE IF NOT EXISTS agenda_item_documents (
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          source TEXT NOT NULL,
          proceeding_id TEXT REFERENCES proceedings(id) ON DELETE SET NULL,
          proceeding_position_id TEXT,
          -- The url this source printed for the Drucksache under this item
          -- (documents.url is one url per Drucksache across all sittings), and
          -- the reference's position in that source's list for the item.
          url TEXT,
          rank INTEGER NOT NULL,
          PRIMARY KEY (agenda_item_id, document_id, source)
        );

        -- The Drucksachen of a Vorgang, its own paper and every other: those under its
        -- Tagesordnungspunkte and those the staged DIP lists give it.
        CREATE TABLE IF NOT EXISTS proceeding_documents (
          proceeding_id TEXT NOT NULL REFERENCES proceedings(id) ON DELETE CASCADE,
          document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          PRIMARY KEY (proceeding_id, document_id)
        );

        CREATE TABLE IF NOT EXISTS speeches (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          rede_id TEXT,
          sequence INTEGER NOT NULL,
          mp_id TEXT REFERENCES mps(id) ON DELETE SET NULL,
          -- The name the parser reads for this Rede (without a namenszusatz, "von
          -- der"); mps.display_name is that of the person's record. The office is <rolle_lang>, else <rolle_kurz>.
          speaker_name TEXT,
          speaker_role TEXT,
          page INTEGER,
          page_quadrant TEXT,
          paragraph_count INTEGER NOT NULL DEFAULT 0,
          char_count INTEGER NOT NULL DEFAULT 0,
          text TEXT,
          snippet TEXT,
          fraktion TEXT,
          unattributed_char_count INTEGER,
          sprechrolle TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(protocol_id, rede_id),
          UNIQUE(agenda_item_id, sequence)
        );

        -- What is spoken in a sitting and is not a Rede (CONTEXT.md: Beitrag):
        -- Kurzintervention, Erwiderung, Frage and Antwort of a Befragung or a
        -- Fragestunde. speeches holds Reden only. A Fragestunde turn has no
        -- rede_id and no page; a question read out by the Sitzungsleitung whose
        -- asker never speaks has no mp_id and keeps the announced name.
        CREATE TABLE IF NOT EXISTS speech_rule_inputs (
          protocol_id TEXT PRIMARY KEY NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          version INTEGER,
          -- reviewed_units.digest of the reviewed-list entries the parse applied
          reviewed_digest TEXT,
          -- protocol_cut.CUT_RULE_VERSION the report was read under
          cut_rule_version INTEGER
        );

        -- Units the parser withheld (ADR 0005): a refused Rede, a unit on the
        -- reviewed list, or an erased Rede (reason erased, ADR 0007, which keeps
        -- no text here or in its turns). Most are Reden; would_be says what each
        -- would be. Outside every count; no person bound. speeches and
        -- contributions never hold them.
        CREATE TABLE IF NOT EXISTS withheld_units (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          rede_id TEXT NOT NULL,
          sequence INTEGER NOT NULL,
          reason TEXT NOT NULL,
          reason_detail TEXT NOT NULL,
          -- what the unit would be if accepted: validate_dip_protocol.would_be, or
          -- the withhold entry's reads_as; the CHECK holds it to
          -- validate_dip_protocol.WOULD_BE_VALUES. A store built before 2026-12-07
          -- lacks the CHECK until a rebuild rewrites it (a --repersist keeps the
          -- old store only when its rows and its DDL both equal the rebuild's).
          -- erste-reden counts a unit as an earlier Rede only as speech or unreviewed.
          would_be TEXT NOT NULL CHECK (would_be IN (%(would_be_values)s)),
          xml_redner_id TEXT,
          -- DIP Personenkennung of a speaker with no Redner-ID (D8): erste-reden binds it
          dip_person_id TEXT,
          speaker_name TEXT,
          fraktion TEXT,
          page INTEGER,
          page_quadrant TEXT,
          char_count INTEGER NOT NULL DEFAULT 0,
          word_count INTEGER NOT NULL DEFAULT 0,
          nested_word_count INTEGER NOT NULL DEFAULT 0,
          text TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(protocol_id, rede_id),
          UNIQUE(agenda_item_id, sequence)
        );

        -- Turns of other speakers inside a withheld Rede, in marker order.
        CREATE TABLE IF NOT EXISTS withheld_turns (
          id TEXT PRIMARY KEY NOT NULL,
          withheld_unit_id TEXT NOT NULL REFERENCES withheld_units(id) ON DELETE CASCADE,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          marker INTEGER NOT NULL,
          xml_redner_id TEXT,
          speaker_name TEXT,
          fraktion TEXT,
          -- what the turn would be where the unit's withhold or erase entry reads it
          -- (turns, schema 20): one of validate_dip_protocol.WOULD_BE_VALUES; NULL
          -- where no entry reads it. erste-reden counts a turn read as speech.
          would_be TEXT CHECK (would_be IS NULL OR would_be IN (%(would_be_values)s)),
          char_count INTEGER NOT NULL DEFAULT 0,
          word_count INTEGER NOT NULL DEFAULT 0,
          text TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(withheld_unit_id, marker)
        );

        -- Beiträge erased on request (ADR 0007): a Zwischenfrage, Kurzintervention,
        -- Erwiderung, Fragestunde turn, written Rede or Ansprache. Outside every
        -- count; no person bound; never in contributions. text is always NULL.
        -- withheld_units holds every other withheld unit, mostly Reden; would_be
        -- says what each would be, and erste-reden reads it by would_be.
        CREATE TABLE IF NOT EXISTS withheld_contributions (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          agenda_item_id TEXT REFERENCES agenda_items(id) ON DELETE CASCADE,
          kind TEXT NOT NULL,
          -- the parser key the erase entry names
          rede_id TEXT NOT NULL,
          sequence INTEGER NOT NULL,
          reason TEXT NOT NULL,
          reason_detail TEXT NOT NULL,
          xml_redner_id TEXT,
          dip_person_id TEXT,
          speaker_name TEXT,
          fraktion TEXT,
          page INTEGER,
          char_count INTEGER NOT NULL DEFAULT 0,
          word_count INTEGER NOT NULL DEFAULT 0,
          text TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(protocol_id, rede_id)
        );

        CREATE TABLE IF NOT EXISTS contributions (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          agenda_item_id TEXT REFERENCES agenda_items(id) ON DELETE CASCADE,
          kind TEXT NOT NULL,
          rede_id TEXT,
          parent_rede_id TEXT,
          sequence INTEGER NOT NULL,
          mp_id TEXT REFERENCES mps(id) ON DELETE SET NULL,
          speaker_name TEXT,
          speaker_role TEXT,
          fraktion TEXT,
          sprechrolle TEXT,
          page INTEGER,
          char_count INTEGER NOT NULL DEFAULT 0,
          text TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(protocol_id, rede_id),
          UNIQUE(agenda_item_id, sequence)
        );

        CREATE TABLE IF NOT EXISTS votes (
          id TEXT PRIMARY KEY NOT NULL,
          protocol_id TEXT REFERENCES protocols(id) ON DELETE SET NULL,
          date TEXT,
          topic TEXT,
          title TEXT,
          description TEXT,
          -- The heading over the vote on its roll-call page.
          vote_heading TEXT,
          detail_url TEXT,
          -- The vote's place among those of its sitting, from 1, in the order of
          -- the bundestag.de list (vote_links.vote_order).
          rank INTEGER,
          -- NULL when the source gave no total for that count, never 0.
          yes_count INTEGER,
          no_count INTEGER,
          abstain_count INTEGER,
          absent_count INTEGER,
          result_raw TEXT,
          result_source TEXT,
          result_scope TEXT,
          procedure_type TEXT,
          inverted INTEGER CHECK (inverted IN (0, 1) OR inverted IS NULL),
          inversion_source TEXT,
          inversion_excerpt TEXT,
          -- The Antrag's outcome (derive.vote_outcome): result_raw, reversed
          -- where inverted applies to it.
          application_result TEXT CHECK (application_result IN ('accepted', 'rejected')),
          -- derive.vote_abweichler_count; NULL where a group is partial or the
          -- groups do not add up to the total, never 0 for unknown.
          abweichler_count INTEGER CHECK (abweichler_count >= 0),
          xlsx_url TEXT,
          debate_url TEXT,
          context_state TEXT CHECK (context_state IN (%(context_states)s)),
          passage_state TEXT CHECK (passage_state IN (%(passage_states)s)),
          -- antrag_text.VotePassages.metadata_missing, which passage_state does not
          -- say: one quoted Antrag makes that extracted.
          passage_metadata_missing INTEGER CHECK (passage_metadata_missing IN (0, 1)),
          -- Which step of vote_links.top_links decided the vote's TOPs: none (no
          -- TOP), match (the plain Drucksache or title match), or a later step
          -- (call, einzelplan, narrowed), which the release gate checks.
          top_link_step TEXT NOT NULL CHECK (top_link_step IN (%(link_steps)s)),
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS agenda_item_votes (
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          -- What the link rests on (vote_links.top_links): a shared Drucksache
          -- printed under the TOP, one only a DIP Vorgang of the TOP holds, the
          -- unique title match, the vote's Einzelplan, or the number the chair
          -- names in the section where the vote is called.
          basis TEXT NOT NULL CHECK (basis IN (%(link_bases)s)),
          -- The note of a reviewed link flagged as unsure (scripts/reviewed_vote_links.json,
          -- action flag); NULL otherwise.
          review_note TEXT,
          PRIMARY KEY (agenda_item_id, vote_id)
        );

        -- Reviewed links a one-off entry dropped or flagged
        -- (scripts/reviewed_vote_links.json), kept for the vote page.
        CREATE TABLE IF NOT EXISTS vote_link_reviews (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          protocol TEXT NOT NULL,
          top_id TEXT NOT NULL,
          top_occurrence INTEGER NOT NULL CHECK (top_occurrence >= 1),
          heading TEXT,
          action TEXT NOT NULL CHECK (action IN ('drop', 'flag')),
          note TEXT NOT NULL,
          reviewed_on TEXT NOT NULL,
          PRIMARY KEY (vote_id, protocol, top_id, top_occurrence)
        );

        CREATE TABLE IF NOT EXISTS agenda_item_politikfelder (
          agenda_item_id TEXT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
          politikfeld TEXT NOT NULL CHECK (politikfeld IN (%(labels)s)),
          rank INTEGER NOT NULL,
          source TEXT NOT NULL CHECK (source IN (%(sources)s)),
          PRIMARY KEY (agenda_item_id, politikfeld)
        );

        CREATE TABLE IF NOT EXISTS vote_politikfelder (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          politikfeld TEXT NOT NULL CHECK (politikfeld IN (%(labels)s)),
          rank INTEGER NOT NULL,
          source TEXT NOT NULL CHECK (source IN (%(sources)s)),
          PRIMARY KEY (vote_id, politikfeld)
        );

        CREATE TABLE IF NOT EXISTS vote_proceedings (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          proceeding_id TEXT NOT NULL REFERENCES proceedings(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          -- 1 where DIP's record of the Vorgang was in the cache, else 0: only then
          -- does an empty proceedings.abstract mean that DIP has none.
          fetched INTEGER NOT NULL CHECK (fetched IN (0, 1)),
          PRIMARY KEY (vote_id, proceeding_id)
        );

        CREATE TABLE IF NOT EXISTS vote_passages (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          proceeding_id TEXT NOT NULL REFERENCES proceedings(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          PRIMARY KEY (vote_id, document_id)
        );

        CREATE TABLE IF NOT EXISTS vote_documents (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          -- Position in the vote's list of Drucksache numbers.
          rank INTEGER NOT NULL,
          PRIMARY KEY (vote_id, document_id)
        );

        CREATE TABLE IF NOT EXISTS vote_fractions (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          party_id TEXT NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
          yes_count INTEGER NOT NULL DEFAULT 0,
          no_count INTEGER NOT NULL DEFAULT 0,
          abstain_count INTEGER NOT NULL DEFAULT 0,
          absent_count INTEGER NOT NULL DEFAULT 0,
          total_count INTEGER NOT NULL DEFAULT 0,
          leading_vote TEXT,
          -- First-seen order of derive.merge_fractions, the order the source lists them;
          -- a group only a re-filed Stimme adds comes last (derive.filed_fractions).
          rank INTEGER NOT NULL,
          PRIMARY KEY (vote_id, party_id)
        );

        CREATE TABLE IF NOT EXISTS vote_members (
          vote_id TEXT NOT NULL REFERENCES votes(id) ON DELETE CASCADE,
          mp_id TEXT NOT NULL REFERENCES mps(id) ON DELETE CASCADE,
          -- The group the Stimme counts for, in vote_fractions too.
          party_id TEXT REFERENCES parties(id) ON DELETE SET NULL,
          -- The group the roll-call page lists, only where the MdB-Stammdaten
          -- prove another one (derive.refile_vote_members); else NULL.
          listed_party_id TEXT REFERENCES parties(id) ON DELETE SET NULL,
          -- The name the roll-call page prints, only where the person's record
          -- shows another one (settle_listed_names); else NULL.
          listed_name TEXT,
          vote TEXT NOT NULL,
          -- derive.vote_member_abweichungen: 1 an Abweichung, 0 none, NULL where
          -- the member's group is partial or has no counts, or the member is
          -- fraktionslos or Unbekannt.
          abweichung INTEGER CHECK (abweichung IN (0, 1)),
          PRIMARY KEY (vote_id, mp_id)
        );

        -- C1: Zugehörigkeit and seat counts from the MdB-Stammdaten
        -- (derive.mdb_zugehoerigkeiten / derive.party_seats), recomputed on
        -- every rebuild. fraktionslos is the parties row of that name, as in
        -- vote_fractions and speeches. valid_until is exclusive; NULL while
        -- open at the Stammdaten's Stand.
        CREATE TABLE IF NOT EXISTS mdb_zugehoerigkeiten (
          mdb_id TEXT NOT NULL,
          name TEXT NOT NULL,
          wahlperiode INTEGER NOT NULL,
          party_id TEXT NOT NULL REFERENCES parties(id),
          valid_from TEXT NOT NULL,
          valid_until TEXT,
          PRIMARY KEY (mdb_id, wahlperiode, valid_from)
        );

        CREATE TABLE IF NOT EXISTS party_seats (
          party_id TEXT NOT NULL REFERENCES parties(id),
          wahlperiode INTEGER NOT NULL,
          valid_from TEXT NOT NULL,
          valid_until TEXT,
          seats INTEGER NOT NULL CHECK (seats > 0),
          PRIMARY KEY (party_id, wahlperiode, valid_from)
        );

        -- The MdB-Stammdaten file both tables were derived from: its Stand
        -- (the VERSION stamp) and sha256. One row, none without a cached file.
        CREATE TABLE IF NOT EXISTS mdb_stammdaten_stand (
          sha256 TEXT PRIMARY KEY NOT NULL,
          stand TEXT NOT NULL
        );

        -- How completely each part of a Sitzung was fetched (acquisition.report_acquisition,
        -- A4 slice 3). state is how the fetch ended, NULL where the report does not
        -- say; gap is what is still missing, NULL for nothing. The two differ: votes
        -- fetched whole of which one hangs on no TOP are complete with a gap.
        CREATE TABLE IF NOT EXISTS protocol_acquisition (
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          component TEXT NOT NULL CHECK (component IN (%(components)s)),
          state TEXT CHECK (state IN (%(acquisition_states)s)),
          gap TEXT CHECK (gap IN (%(gap_reasons)s)),
          scan_pages INTEGER,
          acquired_at TEXT,
          attempted_at TEXT,
          PRIMARY KEY (protocol_id, component)
        );

        -- The notes of a sitting's evaluation, as the Dossier prints them, in its
        -- order: what it could not place, what disagrees with DIP, how DIP paged.
        CREATE TABLE IF NOT EXISTS protocol_warnings (
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          text TEXT NOT NULL,
          PRIMARY KEY (protocol_id, rank)
        );

        -- What the Stenografischer Dienst noted in brackets, as counts (scripts/zwischenrufe.py).
        -- notes are Vermerke, never people. Without callers, words, the Rede and who had the
        -- floor: docs/data-methods.md says why. A note that names several Zusammenschlüsse
        -- stands once under each; everyone outside one shares a single side. No row means 0.
        CREATE TABLE IF NOT EXISTS reactions (
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          side TEXT NOT NULL CHECK (side IN (%(sides)s)),
          kind TEXT NOT NULL CHECK (kind IN (%(reaction_kinds)s)),
          notes INTEGER NOT NULL CHECK (notes > 0),
          PRIMARY KEY (protocol_id, side, kind)
        );

        -- Every note of the file once, by what it says; the last four kinds are not reactions
        -- or not counted as such: another note, one the reader does not understand, one in a
        -- withheld unit, one in an annex.
        CREATE TABLE IF NOT EXISTS reaction_notes (
          protocol_id TEXT NOT NULL REFERENCES protocols(id) ON DELETE CASCADE,
          kind TEXT NOT NULL CHECK (kind IN (%(note_kinds)s)),
          notes INTEGER NOT NULL CHECK (notes > 0),
          PRIMARY KEY (protocol_id, kind)
        );

        -- Every Plenarprotokoll DIP lists, with or without a Dossier (A4 slice 2).
        -- id is DIP's id, the key of protocols too. An entry whose number or date
        -- names no sitting stays as DIP gives it. Empty without a whole list.
        CREATE TABLE IF NOT EXISTS sittings (
          id TEXT PRIMARY KEY NOT NULL,
          document_number TEXT,
          date TEXT,
          title TEXT,
          pdf_url TEXT
        );

        -- When DIP's whole list was fetched. One row, none when the build had no
        -- whole list, so an empty sittings is never read as "DIP lists nothing".
        CREATE TABLE IF NOT EXISTS sitting_catalog_stand (
          fetched_at TEXT PRIMARY KEY NOT NULL
        );

        -- The sittings kept out whole (ADR 0005, data/coverage-exclusions.json).
        CREATE TABLE IF NOT EXISTS coverage_exclusions (
          document_number TEXT PRIMARY KEY NOT NULL,
          date TEXT,
          reason TEXT NOT NULL,
          reason_detail TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_agenda_items_protocol ON agenda_items(protocol_id);
        CREATE INDEX IF NOT EXISTS idx_proceeding_positions_protocol ON proceeding_positions(protocol_id);
        CREATE INDEX IF NOT EXISTS idx_mps_person ON mps(person_id);
        CREATE INDEX IF NOT EXISTS idx_speeches_mp ON speeches(mp_id);
        CREATE INDEX IF NOT EXISTS idx_speeches_agenda_item ON speeches(agenda_item_id);
        CREATE INDEX IF NOT EXISTS idx_contributions_mp ON contributions(mp_id);
        CREATE INDEX IF NOT EXISTS idx_contributions_agenda_item ON contributions(agenda_item_id);
        CREATE INDEX IF NOT EXISTS idx_positions_proceeding ON proceeding_positions(proceeding_id);
        CREATE INDEX IF NOT EXISTS idx_agenda_item_positions_position ON agenda_item_positions(proceeding_position_id);
        CREATE INDEX IF NOT EXISTS idx_vote_proceedings_proceeding ON vote_proceedings(proceeding_id);
        CREATE INDEX IF NOT EXISTS idx_vote_members_mp ON vote_members(mp_id);
        CREATE INDEX IF NOT EXISTS idx_vote_members_party ON vote_members(party_id);
        CREATE INDEX IF NOT EXISTS idx_votes_detail_url ON votes(detail_url);
        CREATE INDEX IF NOT EXISTS idx_unprinted_protocol ON unprinted_contributions(protocol_id);
        CREATE INDEX IF NOT EXISTS idx_unprinted_mp ON unprinted_contributions(mp_id);
        """
        % {
            "labels": _sql_list(politikfelder.ALLOWED_LABELS),
            "sources": _sql_list(politikfelder.SOURCES),
            "context_states": _sql_list(politikfelder.CONTEXT_STATES),
            "document_states": _sql_list(antrag_text.DOCUMENT_STATES),
            "passage_states": _sql_list(antrag_text.PASSAGE_STATES),
            "link_bases": _sql_list(vote_links.BASES),
            "link_steps": _sql_list(vote_links.STEPS),
            "would_be_values": _sql_list(validate_dip_protocol.WOULD_BE_VALUES),
            "components": _sql_list(acquisition.STORED_COMPONENTS),
            "acquisition_states": _sql_list(tuple(state.value for state in AcquisitionState)),
            "sides": _sql_list(zwischenrufe.SIDES),
            "reaction_kinds": _sql_list(zwischenrufe.KINDS),
            "note_kinds": _sql_list(zwischenrufe.NOTE_KINDS),
            "gap_reasons": _sql_list(tuple(reason.value for reason in acquisition.STORED_GAPS)),
        }
    )
    _migrate_mps_columns(conn)
    _migrate_speeches_columns(conn)
    _migrate_speech_paragraphs(conn)
    _migrate_party_names(conn)
    now = utc_now()
    conn.execute(
        """
        INSERT OR IGNORE INTO schema_migrations(version, applied_at)
        VALUES (?, ?)
        """,
        (SCHEMA_VERSION, now),
    )


# Bio/roster columns added after the initial release. SQLite has no
# "ADD COLUMN IF NOT EXISTS", so check the live schema before each ALTER to keep
# initialize() idempotent on pre-existing databases.
_MPS_ADDED_COLUMNS: tuple[tuple[str, str], ...] = (
    ("birth_year", "INTEGER"),
    ("gender", "TEXT"),
    ("profession", "TEXT"),
    ("wahlkreis", "TEXT"),
    ("bundesland", "TEXT"),
    ("aw_politician_id", "INTEGER"),
    ("aw_match", "TEXT"),
    ("person_roles_json", "TEXT"),
    ("is_mdb", "INTEGER NOT NULL DEFAULT 0"),
)


# The Fraktion the XML names for the speaker of this Rede, added with the Fakten
# cards (plan D13): it is the affiliation at the time of the speech, where
# mps.party_id is the affiliation as of the last build.
_SPEECHES_ADDED_COLUMNS: tuple[tuple[str, str], ...] = (
    ("fraktion", "TEXT"),
    ("unattributed_char_count", "INTEGER"),
    ("sprechrolle", "TEXT"),
)


def _migrate_added_columns(
    conn: sqlite3.Connection, table: str, columns: tuple[tuple[str, str], ...]
) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name, decl in columns:
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")


def _migrate_speech_paragraphs(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(speeches)")}
    if "paragraphs_json" not in columns:
        return
    if tuple(int(part) for part in sqlite3.sqlite_version.split(".")) < (3, 35, 0):
        logging.getLogger(__name__).warning(
            "Keeping legacy speeches.paragraphs_json: SQLite %s needs an upgrade to >= 3.35 to drop it",
            sqlite3.sqlite_version,
        )
        return
    conn.execute("ALTER TABLE speeches DROP COLUMN paragraphs_json")


def _migrate_mps_columns(conn: sqlite3.Connection) -> None:
    _migrate_added_columns(conn, "mps", _MPS_ADDED_COLUMNS)


def _migrate_speeches_columns(conn: sqlite3.Connection) -> None:
    _migrate_added_columns(conn, "speeches", _SPEECHES_ADDED_COLUMNS)


# Before the list-repr fix below, persist_sampled_people wrote DIP's list-valued
# person.fraktion through str(), so the live store grew a second parties row per
# Fraktion ("['CDU/CSU']" beside "CDU/CSU", 913 mps.party_id rows pointing at the
# nine repr rows on the 2026-09-19 store). The names are merged back here rather
# than at read time, because every consumer joins on parties.id.
def _migrate_party_names(conn: sqlite3.Connection) -> None:
    rows = [dict(row) for row in conn.execute("SELECT id, name FROM parties ORDER BY id")]
    by_name = {row["name"]: row["id"] for row in rows}
    plan = [
        (row["id"], row["name"], clean_name)
        for row in rows
        for clean_name in [derive.zusammenschluss(unwrap_dip_faction(row["name"]))]
        if clean_name and clean_name != row["name"]
    ]
    if not plan:
        # The normal case on every build after the first: read only, no commit,
        # so initialize() never disturbs a caller's own transaction.
        return
    # A rename or merge can change a vote's groups (a merged row's Mehrheitsvotum,
    # a group renamed to fraktionslos), so these votes' figures are rewritten.
    renamed = [party_id for party_id, _name, _clean in plan]
    marks = ", ".join("?" * len(renamed))
    touched = sorted({row[0] for row in conn.execute(
        f"SELECT vote_id FROM vote_fractions WHERE party_id IN ({marks}) "
        f"UNION SELECT vote_id FROM vote_members WHERE party_id IN ({marks})", (*renamed, *renamed))})
    for party_id, name, clean_name in plan:
        keeper = by_name.get(clean_name)
        if keeper is None or keeper == party_id:
            conn.execute("UPDATE parties SET name = ? WHERE id = ?", (clean_name, party_id))
            by_name.pop(name, None)
            by_name[clean_name] = party_id
            continue
        _repoint_party(conn, party_id, keeper)
        conn.execute("DELETE FROM parties WHERE id = ?", (party_id,))
        by_name.pop(name, None)
    rewrite_vote_figures(conn, touched)
    conn.commit()


def stored_vote_groups(conn: sqlite3.Connection, vote_id: str) -> dict[str, Any]:
    """One stored vote in the shape the derive vote rules read: its total, its
    vote_fractions rows and its vote_members, each member named by its mps id
    and placed in the group its Stimme counts for (as
    ``features.votes.stored_votes`` reads them for the archive)."""
    total = conn.execute(
        "SELECT yes_count, no_count, abstain_count, absent_count FROM votes WHERE id = ?", (vote_id,)).fetchone()
    return {
        "total": dict(zip(derive.VOTE_COUNT_KEYS, total)) if total else {},
        "fractions": [
            {"name": name, "counts": dict(zip(derive.VOTE_COUNT_KEYS, counts)), "total": row_total}
            for name, *counts, row_total in conn.execute(
                "SELECT pa.name, vf.yes_count, vf.no_count, vf.abstain_count, vf.absent_count, vf.total_count "
                "FROM vote_fractions vf JOIN parties pa ON pa.id = vf.party_id WHERE vf.vote_id = ? "
                "ORDER BY vf.rank, pa.name", (vote_id,))
        ],
        "members": [
            {"name": mp_id, "faction": party, "vote": choice}
            for mp_id, party, choice in conn.execute(
                "SELECT vm.mp_id, pa.name, vm.vote FROM vote_members vm LEFT JOIN parties pa ON pa.id = vm.party_id "
                "WHERE vm.vote_id = ? ORDER BY vm.mp_id", (vote_id,))
        ],
    }


def rewrite_vote_figures(conn: sqlite3.Connection, vote_ids: list[str]) -> None:
    """Rewrite ``votes.abweichler_count`` and ``vote_members.abweichung`` of
    ``vote_ids`` from the stored rows, after a change to the rows that
    ``persist_vote`` derived them from. The outcome reads no group row and stays."""
    for vote_id in vote_ids:
        vote = stored_vote_groups(conn, vote_id)
        groups = derive.vote_abweichler(vote)
        conn.execute("UPDATE votes SET abweichler_count = ? WHERE id = ?",
                     (derive.vote_abweichler_count(vote, groups), vote_id))
        flags = derive.vote_member_abweichungen(vote, groups)
        conn.executemany("UPDATE vote_members SET abweichung = ? WHERE vote_id = ? AND mp_id = ?", [
            (flags[derive.vote_member_identity(member)], vote_id, member["name"]) for member in vote["members"]])


def _repoint_party(conn: sqlite3.Connection, old_id: str, new_id: str) -> None:
    """Move every reference off ``old_id`` so the duplicate row can be deleted."""
    conn.execute("UPDATE mps SET party_id = ? WHERE party_id = ?", (new_id, old_id))
    conn.execute("UPDATE vote_members SET party_id = ? WHERE party_id = ?", (new_id, old_id))
    conn.execute("UPDATE vote_members SET listed_party_id = ? WHERE listed_party_id = ?", (new_id, old_id))
    # vote_fractions is keyed (vote_id, party_id): a vote that already counted the
    # clean Fraktion absorbs the duplicate's counts instead of colliding with it.
    counts = ("yes_count", "no_count", "abstain_count", "absent_count", "total_count")
    for duplicate in [
        dict(row)
        for row in conn.execute("SELECT * FROM vote_fractions WHERE party_id = ?", (old_id,))
    ]:
        existing = conn.execute(
            "SELECT * FROM vote_fractions WHERE vote_id = ? AND party_id = ?",
            (duplicate["vote_id"], new_id),
        ).fetchone()
        if existing is None:
            conn.execute(
                "UPDATE vote_fractions SET party_id = ? WHERE vote_id = ? AND party_id = ?",
                (new_id, duplicate["vote_id"], old_id),
            )
            continue
        merged = [int(existing[name] or 0) + int(duplicate[name] or 0) for name in counts]
        merged_by_name = dict(zip(counts, merged))
        # The merge changes yes/no/abstain totals, so the Mehrheitsvotum must
        # be recomputed from them - leaving the keeper row's old leading_vote
        # would let a merge silently reverse which side of a vote counts as
        # the Zusammenschluss's own for the Abweichler metrics.
        new_leading = derive.majority_vote(
            {
                "yes": merged_by_name["yes_count"],
                "no": merged_by_name["no_count"],
                "abstain": merged_by_name["abstain_count"],
            }
        )
        # The merged row keeps the place the first of the two had.
        assignments = ", ".join(f"{name} = ?" for name in counts) + ", leading_vote = ?, rank = MIN(rank, ?)"
        conn.execute(
            f"UPDATE vote_fractions SET {assignments} WHERE vote_id = ? AND party_id = ?",
            (*merged, new_leading, duplicate["rank"], duplicate["vote_id"], new_id),
        )
        conn.execute(
            "DELETE FROM vote_fractions WHERE vote_id = ? AND party_id = ?",
            (duplicate["vote_id"], old_id),
        )


def unwrap_dip_faction(value: Any) -> str | None:
    """DIP's person.fraktion is a list; take its first entry.

    Accepts the live list (``["CDU/CSU"]``) and the repr an earlier build wrote
    into the store (``"['CDU/CSU']"``). Anything else comes back unchanged.
    """
    if isinstance(value, (list, tuple)):
        return next((clean(item) for item in value if clean(item)), None)
    text = clean(value)
    if not text or not (text.startswith("[") and text.endswith("]")):
        return text
    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return text
    if isinstance(parsed, (list, tuple)):
        return next((clean(item) for item in parsed if clean(item)), None) or text
    return text


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def upsert_party(conn: sqlite3.Connection, name: str | None, now: str) -> str | None:
    # Every name enters parties through derive.zusammenschluss, so one
    # Zusammenschluss is one row whatever spelling its source used.
    name = derive.zusammenschluss(clean(name))
    if not name:
        return None
    conn.execute(
        """
        INSERT INTO parties(id, name, created_at, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET updated_at = excluded.updated_at
        """,
        (stable_key("party", name), name, now, now),
    )
    return conn.execute("SELECT id FROM parties WHERE name = ?", (name,)).fetchone()["id"]


def speaker_party_name(speaker: dict[str, Any] | None, protocol: dict[str, Any] | None = None) -> str | None:
    if not speaker:
        return None
    # Only a Zusammenschluss is a party. A role speaker (Bundesregierung,
    # Bundesrat, weitere Sprechrolle) belongs to none: the Rede counts for its
    # side (speeches.sprechrolle), and there is no "Regierung" row.
    return derive.speech_zusammenschluss(speaker, protocol)


def upsert_mp(
    conn: sqlite3.Connection,
    *,
    now: str,
    display_name: str | None,
    party_id: str | None,
    identity_key: str,
    dip_person_id: Any = None,
    xml_redner_id: Any = None,
    title: Any = None,
    function: Any = None,
    wahlperiode: Any = None,
    profile_url: Any = None,
    birth_year: Any = None,
    gender: Any = None,
    profession: Any = None,
    wahlkreis: Any = None,
    bundesland: Any = None,
    aw_politician_id: Any = None,
    aw_match: Any = None,
    person_roles_json: Any = None,
    occurrence_id: str,
    is_mdb: bool = False,
) -> str:
    dip_person_id = canonical_dip_person_id(dip_person_id)
    if is_mdb and dip_person_id in registry.dip_successors():
        # A re-issued DIP person record (dip_successors): its successor is the
        # roster authority for the biography and the page heading. The old record
        # stays matching evidence, and its id reads as the successor's
        # Personenkennung (person_registry.mp_keys).
        is_mdb = False
    if is_mdb and dip_person_id:
        # A DIP roster row names its person by DIP id only. A Redner-ID inherited from
        # a preserved or earlier row would let the roster record collide with a speaker
        # record's hard id (and the rebind check) before any protocol says so.
        xml_redner_id = None
    evidence = dict(display_name=clean(display_name), xml_redner_id=clean(xml_redner_id),
                    dip_person_id=dip_person_id, aw_politician_id=aw_politician_id,
                    aw_match=aw_match, profile_url=profile_url, is_mdb=is_mdb,
                    party=(conn.execute("SELECT name FROM parties WHERE id=?", (party_id,)).fetchone()[0] if party_id else None),
                    title=clean(title), function=clean(function), wahlperiode=clean(wahlperiode),
                    birth_year=birth_year, gender=clean(gender), profession=clean(profession),
                    wahlkreis=clean(wahlkreis), bundesland=clean(bundesland),
                    person_roles_json=clean(person_roles_json))
    record_id, person_id, identity_key, evidence = registry.bind(conn, identity_key, evidence, occurrence_id)
    # The row shows what the registry settled for the record across this build's
    # occurrences, not whichever occurrence was persisted last. A partition record
    # other than the profile owner carries no profile (bind blanked it).
    display_name = evidence.get("display_name", display_name)
    xml_redner_id = evidence.get("xml_redner_id", xml_redner_id)
    dip_person_id = evidence.get("dip_person_id", dip_person_id)
    title, function, wahlperiode, birth_year, gender, profession, wahlkreis, bundesland, person_roles_json = (
        evidence.get(field) for field in (
            "title", "function", "wahlperiode", "birth_year", "gender", "profession", "wahlkreis", "bundesland",
            "person_roles_json"))
    aw_politician_id, aw_match, profile_url = (evidence.get(field) for field in ("aw_politician_id", "aw_match", "profile_url"))
    if len(evidence.get("pairs", ())) > 1 and evidence.get("party"):
        party_id = conn.execute("SELECT id FROM parties WHERE name=?", (evidence["party"],)).fetchone()[0]
    conn.execute(
        """
        INSERT INTO mps(
          id, person_id, identity_key, dip_person_id, xml_redner_id, display_name, title,
          function, wahlperiode, profile_url, party_id,
          birth_year, gender, profession, wahlkreis, bundesland,
          aw_politician_id, aw_match, person_roles_json, is_mdb,
          created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(identity_key) DO UPDATE SET
          dip_person_id = COALESCE(excluded.dip_person_id, mps.dip_person_id),
          xml_redner_id = COALESCE(excluded.xml_redner_id, mps.xml_redner_id),
          display_name = COALESCE(NULLIF(excluded.display_name, 'Unbekannt'), mps.display_name),
          title = excluded.title,
          function = excluded.function,
          wahlperiode = excluded.wahlperiode,
          profile_url = excluded.profile_url,
          party_id = COALESCE(excluded.party_id, mps.party_id),
          birth_year = excluded.birth_year,
          gender = excluded.gender,
          profession = excluded.profession,
          wahlkreis = excluded.wahlkreis,
          bundesland = excluded.bundesland,
          aw_politician_id = excluded.aw_politician_id,
          aw_match = excluded.aw_match,
          person_roles_json = excluded.person_roles_json,
          is_mdb = MAX(mps.is_mdb, excluded.is_mdb),
          updated_at = excluded.updated_at
        """,
        (
            record_id, person_id, identity_key,
            clean(dip_person_id),
            clean(xml_redner_id),
            clean(display_name) or "Unbekannt",
            clean(title),
            clean(function),
            clean(wahlperiode),
            clean(profile_url),
            party_id,
            birth_year if isinstance(birth_year, int) else None,
            clean(gender),
            clean(profession),
            clean(wahlkreis),
            clean(bundesland),
            aw_politician_id if isinstance(aw_politician_id, int) else None,
            clean(aw_match) if isinstance(aw_politician_id, int) else None,
            clean(person_roles_json),
            1 if is_mdb else 0,
            now,
            now,
        ),
    )
    return record_id


def _encodes_document_number(issuer: str, number: str, path: str) -> bool:
    """Whether a dserver path is the one DIP files this Drucksache's PDF under:
    ``/btd/20/086/2008601.pdf`` for BT 20/8601, ``/brd/2023/0040-23.pdf`` for
    BR 40/23. Other number shapes (zu40/23, 137/1/23) encode nothing checkable."""
    head, sep, tail = number.partition("/")
    if not sep or not (head.isascii() and head.isdigit() and tail.isascii() and tail.isdigit()):
        return False
    if issuer == "BT":
        return path == f"/btd/{int(head)}/{int(tail) // 100:03d}/{int(head)}{int(tail):05d}.pdf"
    return len(tail) == 2 and path.startswith("/brd/") and path.endswith(f"/{int(head):04d}-{tail}.pdf")


def _document_url_rank(issuer: str, number: str, url: str) -> tuple[int, int, str]:
    """Smaller is better. One Drucksache can arrive with several URLs (a
    rewritten host, DIP filing one number under another document's PDF, a
    malformed path), so the stored URL is chosen by content, never by which
    report persisted last: an official host, then the path that encodes this
    number, then the smallest text."""
    if not url:
        return (2, 1, "")
    parts = urlsplit(url)
    official = parts.scheme == "https" and (parts.hostname or "").lower().rstrip(".") in publication.SOURCE_HOSTS["bundestag-dip"]
    encodes = _encodes_document_number(issuer, number, parts.path)
    return (0 if official else 1, 0 if encodes else 1, url)


def upsert_document(
    conn: sqlite3.Connection,
    *,
    now: str,
    document_number: Any,
    herausgeber: Any = None,
    url: Any = None,
    document_type: Any = None,
    date: Any = None,
    title: Any = None,
    origin: Any = None,
) -> str | None:
    """One row per Drucksache, keyed by issuer and number (stable_ids.document_id).

    Every representation of the document folds into that row independently of
    persist order: the URL by ``_document_url_rank``, the DIP metadata (type,
    date, title, Urheber) as one unit from the fullest representation, ties by
    content. An XML anchor or a roll-call number joins the row DIP described."""
    issuer = document_issuer(herausgeber, url)
    number = document_number_canonical(document_number, issuer)
    if not number:
        return None
    key = document_id(issuer, number)
    url_text = clean(url) or ""
    metadata = (clean(document_type), clean(date), clean(title), dumps(origin or []))
    existing = conn.execute(
        "SELECT url, document_type, date, title, origin_json FROM documents WHERE id = ?", (key,)
    ).fetchone()
    if existing:
        url_text = min((existing["url"], url_text), key=lambda value: _document_url_rank(issuer, number, value))
        metadata = min(
            (tuple(existing[field] for field in ("document_type", "date", "title", "origin_json")), metadata),
            key=_document_metadata_rank,
        )
    conn.execute(
        """
        INSERT INTO documents(
          id, herausgeber, document_number, url, document_type, date, title, origin_json, created_at, updated_at
        )
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          url = excluded.url,
          document_type = excluded.document_type,
          date = excluded.date,
          title = excluded.title,
          origin_json = excluded.origin_json,
          updated_at = excluded.updated_at
        """,
        (key, issuer, number, url_text, *metadata, now, now),
    )
    return key


def _document_metadata_rank(metadata: tuple[Any, ...]) -> tuple[int, str]:
    """Smaller is better: the representation that names the most fields, then
    the smallest by content, so two DIP positions describing one Drucksache
    differently settle the same way in every persist order."""
    document_type, date, title, origin_json = metadata
    filled = sum(value is not None for value in (document_type, date, title)) + (origin_json != "[]")
    return (-filled, dumps(list(metadata)))


def replace_protocol(conn: sqlite3.Connection, report: dict[str, Any], now: str) -> None:
    protocol = report.get("protocol") or {}
    protocol_id = clean(protocol.get("id"))
    if not protocol_id:
        raise ValueError("Report has no protocol.id")

    conn.execute("DELETE FROM agenda_items WHERE protocol_id = ?", (protocol_id,))
    conn.execute("DELETE FROM contributions WHERE protocol_id = ?", (protocol_id,))
    # Erased Beiträge outside any TOP have no agenda item to cascade from.
    conn.execute("DELETE FROM withheld_contributions WHERE protocol_id = ?", (protocol_id,))
    conn.execute(
        """
        INSERT INTO protocols(
          id, document_number, date, title, verteildatum, pdf_url, xml_url,
          xml_header_json, sitting_end_corrected, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          document_number = excluded.document_number,
          date = excluded.date,
          title = excluded.title,
          verteildatum = excluded.verteildatum,
          pdf_url = excluded.pdf_url,
          xml_url = excluded.xml_url,
          xml_header_json = excluded.xml_header_json,
          sitting_end_corrected = excluded.sitting_end_corrected,
          updated_at = excluded.updated_at
        """,
        (
            protocol_id,
            clean(protocol.get("dokumentnummer")) or protocol_id,
            clean(protocol.get("datum")),
            clean(protocol.get("titel")),
            clean(protocol.get("verteildatum")),
            clean(protocol.get("pdf_url")),
            clean(protocol.get("xml_url")),
            dumps(protocol.get("xml_header") or {}),
            corrected_end(protocol),
            now,
            now,
        ),
    )


def corrected_end(protocol: dict[str, Any]) -> str | None:
    """The end time scripts/reviewed_end_times.json gives this sitting, or None.
    Refuses an entry whose ``xml_end`` the report's XML head no longer prints:
    the file may have been replaced, and the entry is read again or deleted.
    ``build_site.fetch_report`` asks before it writes a fetched report."""
    number = derive.clean_text(protocol.get("dokumentnummer"))
    entry = reviewed_end_times.for_sitting(number)
    if entry is None:
        return None
    printed = (protocol.get("xml_header") or {}).get("sitzung_end")
    if printed != entry.xml_end:
        raise reviewed_end_times.ReviewedEndTimesError(
            f"scripts/reviewed_end_times.json: the entry of {number} corrects the end {entry.xml_end}, but the XML of "
            f"{number} ({protocol.get('xml_url') or 'no xml_url'}) prints {printed!r}; read "
            f"{entry.pdf_url} again, correct or delete the entry, and fetch the sitting again with an online update and "
            f"--document-number {number}: a cached report can still hold the old file and its uncorrected end")
    return entry.end


def persist_sampled_people(conn: sqlite3.Connection, report: dict[str, Any], now: str) -> None:
    skipped = 0
    for person in report.get("sampled_people") or []:
        if not canonical_dip_person_id(person.get("id")):
            # Without its DIP id a person has no identity of its own: every such
            # row would share one name-party:Unbekannt record.
            skipped += 1
            continue
        fraktion = unwrap_dip_faction(person.get("fraktion"))
        party_id = upsert_party(conn, fraktion, now)
        display_name = clean(person.get("titel")) or clean(person.get("id")) or "Unbekannt"
        upsert_mp(
            conn,
            now=now,
            display_name=display_name,
            party_id=party_id,
            identity_key=derive.mp_identity(dip_person_id=person.get("id")),
            dip_person_id=person.get("id"),
            occurrence_id=roster_occurrence_id(person.get("id")),
            title=person.get("titel"),
            function=person.get("funktion"),
            wahlperiode=person.get("wahlperiode"),
        )
    if skipped:
        protocol = (report.get("protocol") or {}).get("dokumentnummer")
        print(f"warning: [persist] {protocol}: {skipped} sampled DIP persons have no id and were skipped", file=sys.stderr)


def persist_agenda_item(
    conn: sqlite3.Connection,
    protocol_id: str,
    item: dict[str, Any],
    agenda_key: AgendaKey,
    now: str,
) -> str:
    page_range = item.get("page_range") or {}
    start_page, start_quadrant = source_page_ref(page_range.get("start"))
    end_page, end_quadrant = source_page_ref(page_range.get("end"))
    item_index = source_index(item.get("index"))
    agenda_id = agenda_occurrence_id(protocol_id, agenda_key)
    conn.execute(
        """
        INSERT INTO agenda_items(
          id, protocol_id, item_index, top_id, heading, page_start, page_start_quadrant,
          page_end, page_end_quadrant, has_procedural_rede, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            agenda_id, protocol_id,
            item_index,
            agenda_key.top_id,
            clean(item.get("heading")),
            start_page,
            start_quadrant,
            end_page,
            end_quadrant,
            int(speech_kinds.has_procedural_rede(item)),
            now,
            now,
        ),
    )
    conn.executemany(
        "INSERT INTO agenda_item_heading_paragraphs(agenda_item_id, rank, print_class, text) VALUES (?, ?, ?, ?)",
        [(agenda_id, rank, paragraph["klasse"], paragraph["text"])
         for rank, paragraph in enumerate(item.get("heading_paragraphs") or [], start=1)])
    return agenda_id


def persist_agenda_documents(
    conn: sqlite3.Connection,
    item: dict[str, Any],
    agenda_item_id: str,
    now: str,
) -> None:
    # derive.xml_drucksachen drops numbers read off a news-site URL in an old
    # cached report: keyed by number alone, such a fragment would join the real
    # Drucksache of that number.
    #
    # Each row keeps the url its source printed for this item and the place of
    # the reference's first occurrence in that source's list, so the votes
    # archive can rebuild the item's links as votes_feature.document_source_links
    # reads them: an XML reference listed twice ends on its last url, a DIP
    # link on its first.
    ranks = {"xml": 0, "api": 0}

    def next_rank(source: str) -> int:
        ranks[source] += 1
        return ranks[source]

    for doc in derive.xml_drucksachen(item):
        document_id = upsert_document(
            conn,
            now=now,
            document_number=doc.get("dokumentnummer"),
            url=doc.get("url"),
        )
        if document_id:
            seen = conn.execute(
                "SELECT 1 FROM agenda_item_documents WHERE agenda_item_id = ? AND document_id = ? AND source = 'xml'",
                (agenda_item_id, document_id),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO agenda_item_documents(agenda_item_id, document_id, source, url, rank)
                VALUES (?, ?, 'xml', ?, ?)
                ON CONFLICT(agenda_item_id, document_id, source) DO UPDATE SET
                  url = COALESCE(excluded.url, agenda_item_documents.url)
                """,
                (agenda_item_id, document_id, clean(doc.get("url")), 0 if seen else next_rank("xml")),
            )

    for doc in (item.get("api") or {}).get("linked_drucksachen") or []:
        document_id = upsert_document(
            conn,
            now=now,
            document_number=doc.get("dokumentnummer"),
            herausgeber=doc.get("herausgeber"),
            url=doc.get("url"),
            document_type=doc.get("drucksachetyp"),
            date=doc.get("datum"),
            title=doc.get("titel"),
            origin=doc.get("urheber") or [],
        )
        if document_id:
            proceeding_id = clean(doc.get("vorgang_id"))
            # Linked Drucksachen can belong to a co-advised (mitberatener) Vorgang
            # that never appears as a matched position, so the proceedings row may
            # not exist yet. Record it as a graph node first to satisfy the FK; any
            # later position upsert enriches it via COALESCE.
            if proceeding_id:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO proceedings(id, created_at, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (proceeding_id, now, now),
                )
                # Here, not from agenda_item_documents: that keeps one Vorgang per
                # Drucksache, and a Beschlussempfehlung can belong to several.
                conn.execute("INSERT OR IGNORE INTO proceeding_documents(proceeding_id, document_id) VALUES (?, ?)", (proceeding_id, document_id))
            seen = conn.execute(
                "SELECT 1 FROM agenda_item_documents WHERE agenda_item_id = ? AND document_id = ? AND source = 'api'",
                (agenda_item_id, document_id),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO agenda_item_documents(
                  agenda_item_id, document_id, source, proceeding_id, proceeding_position_id, url, rank
                )
                VALUES (?, ?, 'api', ?, ?, ?, ?)
                ON CONFLICT(agenda_item_id, document_id, source) DO UPDATE SET
                  url = COALESCE(agenda_item_documents.url, excluded.url)
                """,
                (
                    agenda_item_id,
                    document_id,
                    proceeding_id,
                    clean(doc.get("vorgangsposition_id")),
                    clean(doc.get("url")),
                    0 if seen else next_rank("api"),
                ),
            )


def persist_position(
    conn: sqlite3.Connection,
    position: Mapping[str, Any],
    now: str,
    vorgang_cache: dict[str, Any] | None = None,
    *,
    on_item: bool,
) -> str | None:
    """Write one position (``compact_position``'s shape) and its Vorgang; returns
    the position's id, None when it has none. DIP can word a law's title
    differently from reading to reading: one on no Tagesordnungspunkt
    (``on_item`` False) only fills an empty title."""
    title = "excluded.title, proceedings.title" if on_item else "proceedings.title, excluded.title"
    proceeding_id = clean(position.get("vorgang_id"))
    position_id = clean(position.get("id"))
    if proceeding_id:
        # The raw DIP labels of this position's own Vorgang, the main input of the
        # Politikfelder (a twin or a Vorgang found through a Drucksache number is not
        # stored here). NULL when the Vorgang is not in the cache (offline build, failed fetch).
        record = ((vorgang_cache or {}).get("vorgaenge") or {}).get(proceeding_id)
        sachgebiet = None if record is None else dumps(record.get("sachgebiet") or [])
        conn.execute(
            f"""
            INSERT INTO proceedings(id, title, proceeding_type, sachgebiet, abstract, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              title = COALESCE({title}),
              proceeding_type = COALESCE(excluded.proceeding_type, proceedings.proceeding_type),
              sachgebiet = COALESCE(excluded.sachgebiet, proceedings.sachgebiet),
              abstract = COALESCE(excluded.abstract, proceedings.abstract),
              updated_at = excluded.updated_at
            """,
            (
                proceeding_id,
                clean(position.get("titel")),
                clean(position.get("vorgangstyp")),
                sachgebiet,
                _abstract(record),
                now,
                now,
            ),
        )
    if not position_id:
        return None
    source = position.get("source") or {}
    conn.execute(
        """
        INSERT INTO proceeding_positions(
          id, proceeding_id, position_type, proceeding_type,
          title, document_kind, activity_count, document_number, page, page_start,
          page_end, pdf_url, xml_url, mitberaten_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          proceeding_id = excluded.proceeding_id,
          position_type = excluded.position_type,
          proceeding_type = excluded.proceeding_type,
          title = excluded.title,
          document_kind = excluded.document_kind,
          activity_count = excluded.activity_count,
          document_number = excluded.document_number,
          page = excluded.page,
          page_start = excluded.page_start,
          page_end = excluded.page_end,
          pdf_url = excluded.pdf_url,
          xml_url = excluded.xml_url,
          mitberaten_json = excluded.mitberaten_json,
          updated_at = excluded.updated_at
        """,
        (
            position_id,
            proceeding_id,
            clean(position.get("vorgangsposition")),
            clean(position.get("vorgangstyp")),
            clean(position.get("titel")),
            clean(position.get("dokumentart")),
            position.get("aktivitaet_anzahl"),
            clean(source.get("dokumentnummer")),
            clean(source.get("seite")),
            clean(source.get("anfangsseite")),
            clean(source.get("endseite")),
            clean(source.get("pdf_url")),
            clean(source.get("xml_url")),
            dumps(position.get("mitberaten") or []),
            now,
            now,
        ),
    )
    return position_id


def persist_positions(
    conn: sqlite3.Connection,
    positions: Iterable[Mapping[str, Any]],
    agenda_item_id: str,
    now: str,
    vorgang_cache: dict[str, Any] | None = None,
) -> set[str]:
    """Write the positions of one Tagesordnungspunkt and their links; returns their ids."""
    stored = set()
    for rank, position in enumerate(positions, 1):
        position_id = persist_position(conn, position, now, vorgang_cache, on_item=True)
        if position_id:
            stored.add(position_id)
            conn.execute(
                "INSERT INTO agenda_item_positions(agenda_item_id, proceeding_position_id, rank, placed_by_paper) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(agenda_item_id, proceeding_position_id) DO NOTHING",
                (agenda_item_id, position_id, rank, int(bool(position.get("by_paper")))),
            )
    return stored


def persist_position_records(conn: sqlite3.Connection, report: Mapping[str, Any], protocol_id: str, position_ids: Collection[str]) -> None:
    """Write what DIP records on the positions ``position_ids`` of the sitting: the
    decisions, the referrals, the note, the quarters of its pages and whether one adds to another step. Read from the raw records, because the copy
    of a position under a Tagesordnungspunkt (``compact_position``) holds none of them."""
    raw_lists = [((item.get("api") or {}).get("raw") or {}).get("positions") for item in report.get("agenda_items") or []]
    raw = {clean(position.get("id")): position
           for positions in [*raw_lists, (report.get("api_records") or {}).get("vorgangspositionen")]
           for position in positions or [] if isinstance(position, dict)}

    def entries(position: Mapping[str, Any], name: str) -> Iterable[tuple[int, dict[str, Any]]]:
        listed = position.get(name)
        return enumerate((entry for entry in (listed if isinstance(listed, list) else []) if isinstance(entry, dict)), 1)

    def flag(record: Mapping[str, Any], name: str) -> int | None:
        value = record.get(name)
        return int(value) if isinstance(value, bool) else None

    for position_id in position_ids:
        position = raw.get(position_id) or {}
        printed = position.get("fundstelle") or {}
        conn.execute("UPDATE proceeding_positions SET abstract = ?, protocol_id = ?, is_supplement = ?, is_continuation = ?, "
                     "page_start_quadrant = ?, page_end_quadrant = ? WHERE id = ?",
                     (clean(position.get("abstract")), protocol_id, flag(position, "nachtrag"), flag(position, "fortsetzung"),
                      clean(printed.get("anfangsquadrant")), clean(printed.get("endquadrant")), position_id))
        conn.execute("DELETE FROM position_decisions WHERE proceeding_position_id = ?", (position_id,))
        conn.executemany(
            "INSERT INTO position_decisions(proceeding_position_id, rank, tenor, vote_method, majority, note, document_numbers, page) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(position_id, rank, *(clean(decision.get(name)) for name in (
                "beschlusstenor", "abstimmungsart", "mehrheit", "abstimm_ergebnis_bemerkung", "dokumentnummer", "seite")))
             for rank, decision in entries(position, "beschlussfassung")])
        conn.execute("DELETE FROM position_referrals WHERE proceeding_position_id = ?", (position_id,))
        conn.executemany(
            "INSERT INTO position_referrals(proceeding_position_id, rank, committee, committee_short, is_lead, referral_type) VALUES (?, ?, ?, ?, ?, ?)",
            [(position_id, rank, clean(referral.get("ausschuss")), clean(referral.get("ausschuss_kuerzel")),
              flag(referral, "federfuehrung"), clean(referral.get("ueberweisungsart")))
             for rank, referral in entries(position, "ueberweisung")])


def resolve_speaker(
    conn: sqlite3.Connection,
    speaker: dict[str, Any] | None,
    now: str,
    protocol_id: str,
    rede_id: str | None,
    occurrence_id: str,
    protocol: dict[str, Any] | None = None,
    sideless: bool = False,
    printed: dict[str, set[str]] | None = None,
) -> tuple[str | None, str | None, str | None]:
    """The store row of the person a Rede or Beitrag names: ``(mp_id,
    fraktion, sprechrolle)``, bound to the registry as ``occurrence_id``.
    ``fraktion`` is the Zusammenschluss as the protocol states it for this unit,
    normalised the same way parties.name is; NULL when the XML names none (a
    minister speaking in role, or a merged record naming two), and the reader
    then falls back to the MP's party. ``sideless`` (an Ansprache, ADR 0004)
    gives no Sprechrolle: the presidium's or a guest's role counts for no side.
    ``printed`` collects the names a sitting prints for each row
    (``person_registry.note_dip_speakers``)."""
    speaker = registry.corrected_speaker(speaker or {}, protocol_id, rede_id)
    profile = speaker.get("abgeordnetenwatch") or {}
    party_name = speaker_party_name(speaker, protocol)
    party_id = upsert_party(conn, party_name, now)
    display_name = clean(derive.undouble(speaker.get("display_name"))) or "Unbekannt"
    xml_redner_id = derive.first_redner_id(speaker.get("xml_redner_id"))
    aw_politician_id = profile.get("id") if isinstance(profile.get("id"), int) else None
    mp_id = upsert_mp(
        conn,
        now=now,
        display_name=display_name,
        party_id=party_id,
        identity_key=derive.mp_identity(
            aw_politician_id=aw_politician_id,
            aw_match=profile.get("match"),
            dip_person_id=speaker.get("dip_person_id"),
            xml_redner_id=xml_redner_id,
            display_name=display_name,
            party_name=party_name,
        ),
        dip_person_id=speaker.get("dip_person_id"),
        xml_redner_id=xml_redner_id,
        occurrence_id=occurrence_id,
        profile_url=profile.get("url"),
        aw_politician_id=aw_politician_id,
        aw_match=profile.get("match"),
    )
    if printed is not None:
        printed.setdefault(mp_id, set()).add(display_name)
    return mp_id, derive.speech_zusammenschluss(speaker, protocol), None if sideless else derive.sprechrolle(speaker)


def persist_speeches(
    conn: sqlite3.Connection,
    protocol_id: str,
    item: dict[str, Any],
    agenda_item_id: str,
    now: str,
    protocol: dict[str, Any] | None = None,
    printed: dict[str, set[str]] | None = None,
) -> None:
    for rede in reden.in_report(item, {**(protocol or {}), "id": protocol_id}):
        speech, rede_id, speech_id = rede.record, rede.rede_id, rede.id
        mp_id, speech_fraktion, sprechrolle = resolve_speaker(
            conn, speech.get("speaker"), now, protocol_id, rede_id, speech_id, protocol, printed=printed
        )
        page, quadrant = source_page_ref(speech.get("source_page"))
        conn.execute(
            """
            INSERT INTO speeches(
              id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, speaker_name, speaker_role,
              page, page_quadrant, paragraph_count, char_count, text, snippet, fraktion,
              unattributed_char_count, sprechrolle, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                speech_id, protocol_id,
                agenda_item_id,
                rede_id,
                rede.sequence,
                mp_id,
                clean(derive.undouble(rede.speaker.get("display_name"))),
                derive.role_text(rede.speaker) or None,
                page,
                quadrant,
                int(speech["paragraph_count"]),
                int(speech["char_count"]),
                clean_wording(speech.get("text")),
                clean(speech.get("snippet")),
                speech_fraktion,
                # NULL for a report cached before the parser measured it:
                # unknown is not zero.
                None
                if speech.get("unattributed_char_count") is None
                else int(speech["unattributed_char_count"]),
                sprechrolle,
                now,
                now,
            ),
        )


def persist_contributions(
    conn: sqlite3.Connection,
    protocol_id: str,
    item: dict[str, Any],
    agenda_item_id: str | None,
    agenda_key: AgendaKey | None,
    now: str,
    protocol: dict[str, Any] | None = None,
    printed: dict[str, set[str]] | None = None,
) -> None:
    for contribution in item.get("xml_contributions") or []:
        speech_kinds.validate_kind(contribution["kind"])
        speaker = contribution.get("speaker") or {}
        rede_id = clean(contribution.get("rede_id"))
        contribution_id = contribution_occurrence_id(
            protocol_id, agenda_key, int(contribution["sequence"]), rede_id
        )
        # A question read out by the Sitzungsleitung whose asker never speaks
        # names a person the XML has no id for: keep the announced name, no MP.
        if speaker and speaker.get("xml_redner_id"):
            mp_id, fraktion, sprechrolle = resolve_speaker(
                conn, speaker, now, protocol_id, rede_id, contribution_id, protocol,
                sideless=contribution["kind"] in derive.SIDELESS_KINDS, printed=printed,
            )
        else:
            mp_id, fraktion, sprechrolle = None, None, None
            registry.unbind(conn, contribution_id)
        page, _quadrant = source_page_ref(contribution.get("source_page"))
        conn.execute(
            """
            INSERT INTO contributions(
              id, protocol_id, agenda_item_id, kind, rede_id, parent_rede_id, sequence, mp_id,
              speaker_name, speaker_role, fraktion, sprechrolle, page, char_count, text,
              created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                contribution_id,
                protocol_id,
                agenda_item_id,
                contribution["kind"],
                rede_id,
                clean(contribution.get("parent_rede_id")),
                int(contribution["sequence"]),
                mp_id,
                clean(derive.undouble(speaker.get("display_name"))),
                derive.role_text(speaker) or None,
                fraktion,
                sprechrolle,
                page,
                int(contribution["char_count"]),
                clean_wording(contribution.get("text")),
                now,
                now,
            ),
        )


def persist_withheld(
    conn: sqlite3.Connection, protocol_id: str, item: dict[str, Any], agenda_item_id: str, now: str
) -> None:
    """The units the parser withheld in this item (ADR 0005), each with what it
    would be (``would_be``) and the other speakers' turns inside it. The speaker is kept as printed and bound to no
    person: a withheld Rede adds nothing to a person, a Fraktion or a count."""
    for unit in item.get("xml_withheld") or []:
        rede_id = clean(unit.get("rede_id"))
        unit_id = withheld_occurrence_id(protocol_id, rede_id)
        speaker = unit.get("speaker") or {}
        page, quadrant = source_page_ref(unit.get("source_page"))
        conn.execute(
            """
            INSERT INTO withheld_units(
              id, protocol_id, agenda_item_id, rede_id, sequence, reason, reason_detail, would_be,
              xml_redner_id, dip_person_id, speaker_name, fraktion, page, page_quadrant, char_count, word_count,
              nested_word_count, text, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                unit_id, protocol_id, agenda_item_id, rede_id, int(unit["sequence"]),
                unit["reason"], unit["reason_detail"], unit["would_be"],
                derive.first_redner_id(speaker.get("xml_redner_id")),
                canonical_dip_person_id(speaker.get("dip_person_id")),
                clean(derive.undouble(speaker.get("display_name"))), clean(speaker.get("fraktion")),
                page, quadrant, int(unit["char_count"]), int(unit["word_count"]),
                int(unit["nested_word_count"]), clean_wording(unit.get("text")), now, now,
            ),
        )
        for turn in unit.get("nested_turns") or []:
            turn_speaker = turn.get("speaker") or {}
            conn.execute(
                """
                INSERT INTO withheld_turns(
                  id, withheld_unit_id, protocol_id, marker, xml_redner_id, speaker_name, fraktion, would_be,
                  char_count, word_count, text, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    withheld_turn_id(protocol_id, rede_id, turn["marker"]), unit_id, protocol_id, int(turn["marker"]),
                    derive.first_redner_id(turn_speaker.get("xml_redner_id")),
                    clean(derive.undouble(turn_speaker.get("display_name"))), clean(turn_speaker.get("fraktion")),
                    turn.get("would_be"),
                    int(turn["char_count"]), int(turn["word_count"]), clean_wording(turn.get("text")), now, now,
                ),
            )


def persist_withheld_contributions(
    conn: sqlite3.Connection, protocol_id: str, units: list[dict[str, Any]], agenda_item_id: str | None, now: str
) -> None:
    """Beiträge erased on request (ADR 0007), of one TOP or, with
    ``agenda_item_id`` None, of the sitting outside any TOP. The speaker is kept
    as printed and bound to no person; no text is written."""
    for unit in units:
        speech_kinds.validate_kind(unit["kind"])
        key = clean(unit.get("rede_id"))
        speaker = unit.get("speaker") or {}
        page, _quadrant = source_page_ref(unit.get("source_page"))
        conn.execute(
            """
            INSERT INTO withheld_contributions(
              id, protocol_id, agenda_item_id, kind, rede_id, sequence, reason, reason_detail,
              xml_redner_id, dip_person_id, speaker_name, fraktion, page, char_count, word_count,
              text, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                withheld_contribution_id(protocol_id, key), protocol_id, agenda_item_id, unit["kind"], key,
                int(unit["sequence"]), unit["reason"], unit["reason_detail"],
                derive.first_redner_id(speaker.get("xml_redner_id")),
                canonical_dip_person_id(speaker.get("dip_person_id")),
                clean(derive.undouble(speaker.get("display_name"))), clean(speaker.get("fraktion")),
                page, int(unit["char_count"]), int(unit["word_count"]), clean_wording(unit.get("text")), now, now,
            ),
        )


#: Where an erased unit's text would sit (ADR 0007), as (table, query of its
#: protocol and unit): one tuple, so the gate and the export guard read the same
#: tables (D2). A table that may hold an erased unit's words joins it here.
ERASED_TEXT_QUERIES = (
    ("withheld_units", "SELECT protocol_id, rede_id FROM withheld_units "
                       "WHERE reason = 'erased' AND text IS NOT NULL"),
    ("withheld_turns", "SELECT t.protocol_id, w.rede_id || ' marker ' || t.marker FROM withheld_turns t "
                       "JOIN withheld_units w ON w.id = t.withheld_unit_id "
                       "WHERE w.reason = 'erased' AND t.text IS NOT NULL"),
    ("withheld_contributions", "SELECT protocol_id, rede_id FROM withheld_contributions WHERE text IS NOT NULL"),
)


def erased_rows_with_text(conn: sqlite3.Connection, limit: int = 5) -> list[str]:
    """Up to ``limit`` erased rows that hold text, as "<table> <protocol> <unit>":
    an erasure that left words behind (ADR 0007). The store gate fails on any,
    and the export refuses to write a distribution copy (the export never runs
    the gate)."""
    hits: list[str] = []
    for table, query in ERASED_TEXT_QUERIES:
        hits += [f"{table} {protocol_id} {unit}" for protocol_id, unit in conn.execute(f"{query} LIMIT {int(limit)}")]
    return hits[:limit]


def erased_beitraege_also_counted(conn: sqlite3.Connection, limit: int = 5) -> list[str]:
    """Up to ``limit`` erased Beiträge (ADR 0007) also stored as counted in their
    sitting, as "<protocol> <unit>": in ``speeches`` by key, in ``contributions``
    by key or, for a Fragestunde turn, which a stored Beitrag keeps without one,
    by its TOP and place. A hit may still carry the erased words. The store gate
    fails on any, and the export refuses to write a distribution copy."""
    return [f"{protocol_id} {rede_id}" for protocol_id, rede_id in conn.execute(
        "SELECT w.protocol_id, w.rede_id FROM withheld_contributions w WHERE EXISTS (SELECT 1 FROM speeches s "
        "WHERE s.protocol_id = w.protocol_id AND s.rede_id = w.rede_id) OR EXISTS (SELECT 1 FROM contributions c "
        "WHERE c.protocol_id = w.protocol_id AND (c.rede_id = w.rede_id OR (c.rede_id IS NULL "
        "AND c.agenda_item_id IS w.agenda_item_id AND c.sequence = w.sequence))) "
        f"ORDER BY w.protocol_id, w.rede_id LIMIT {int(limit)}")]


def withheld_reden_also_counted(conn: sqlite3.Connection, limit: int = 5) -> list[str]:
    """Up to ``limit`` withheld Reden, erased or not, whose rede_id is also a
    stored Rede or Beitrag of the same sitting, or that prints a stored Beitrag
    (``stable_ids.printed_in``), as "<protocol> <rede_id>". A
    withheld Rede is outside every count (ADR 0005), and an erased one's words
    must not ship (ADR 0007). parent_rede_id does not say what is inside: that of a
    Kurzintervention or Erwiderung names the Rede it answers, and it stays counted
    when that Rede is withheld. The key is compared exactly: when only a split part ``R:n``
    is withheld, the outer ``R`` stays stored (D4) and may have Beiträge. The
    store gate fails on any, and the export refuses to write a distribution copy."""
    return [f"{protocol_id} {rede_id}" for protocol_id, rede_id in conn.execute(
        "SELECT w.protocol_id, w.rede_id FROM withheld_units w WHERE EXISTS (SELECT 1 FROM speeches s "
        "WHERE s.protocol_id = w.protocol_id AND s.rede_id = w.rede_id) OR EXISTS (SELECT 1 FROM contributions c "
        "WHERE c.protocol_id = w.protocol_id AND (c.rede_id = w.rede_id "
        "OR (substr(c.rede_id, 1, length(w.rede_id) + 8) = 'nested:' || w.rede_id || ':' "
        "AND instr(substr(c.rede_id, length(w.rede_id) + 9), ':') = 0))) "
        f"ORDER BY w.protocol_id, w.rede_id LIMIT {int(limit)}")]


def _vote_id(vote: dict[str, Any]) -> str:
    """A vote's id; report loading refuses a vote without one, so a missing id
    here is a scraper bug, never data to skip."""
    try:
        return derive.vote_identity(vote)
    except ValueError:
        raise ValueError(f"roll-call vote without an id: {vote.get('title')!r} ({vote.get('date')})") from None


def persist_seat_counts(
    conn: sqlite3.Connection,
    zugehoerigkeiten: Iterable[Mapping[str, Any]],
    seats: Iterable[Mapping[str, Any]],
    *,
    stand: str,
    sha256: str,
    now: str,
) -> None:
    """Replace ``mdb_zugehoerigkeiten`` and ``party_seats`` with the rows of
    ``derive.mdb_zugehoerigkeiten`` and ``derive.party_seats`` (C1), and
    ``mdb_stammdaten_stand`` with the Stand and sha256 of the file they came
    from. Each ``party`` name, ``"fraktionslos"`` included, becomes its parties
    row."""
    party_ids: dict[str, str] = {}

    def party_id(name: str) -> str:
        if name not in party_ids:
            party_ids[name] = upsert_party(conn, name, now)
        return party_ids[name]

    conn.execute("DELETE FROM mdb_zugehoerigkeiten")
    conn.execute("DELETE FROM party_seats")
    conn.execute("DELETE FROM mdb_stammdaten_stand")
    conn.execute("INSERT INTO mdb_stammdaten_stand(sha256, stand) VALUES (?, ?)", (sha256, stand))
    conn.executemany(
        "INSERT INTO mdb_zugehoerigkeiten(mdb_id, name, wahlperiode, party_id, valid_from, valid_until) VALUES (?, ?, ?, ?, ?, ?)",
        [(row["mdb_id"], row["name"], row["wahlperiode"], party_id(row["party"]), row["valid_from"], row["valid_until"])
         for row in zugehoerigkeiten],
    )
    conn.executemany(
        "INSERT INTO party_seats(party_id, wahlperiode, valid_from, valid_until, seats) VALUES (?, ?, ?, ?, ?)",
        [(party_id(row["party"]), row["wahlperiode"], row["valid_from"], row["valid_until"], row["seats"]) for row in seats],
    )


def persist_sitting_catalog(conn: sqlite3.Connection, records: Iterable[Mapping[str, Any]], fetched_at: str | None) -> None:
    """Fill ``sittings`` with DIP's whole list of Plenarprotokolle, as its
    records give them, and ``sitting_catalog_stand`` with the time of the fetch.
    DIP may repeat a record from one page of its list to the next; it is stored once."""
    if not clean(fetched_at):
        raise ValueError("DIP's list of Plenarprotokolle carries no fetch time")
    rows: dict[str | None, tuple[str | None, ...]] = {}
    for record in records:
        if not clean(record.get("id")):
            raise ValueError(f"DIP's list holds a Plenarprotokoll without an id ({record.get('dokumentnummer')!r})")
        rows[clean(record.get("id"))] = (
            clean(record.get("id")), clean(record.get("dokumentnummer")), clean(record.get("datum")),
            clean(record.get("titel")), clean((record.get("fundstelle") or {}).get("pdf_url")))
    conn.executemany("INSERT INTO sittings(id, document_number, date, title, pdf_url) VALUES (?, ?, ?, ?, ?)", rows.values())
    conn.execute("INSERT INTO sitting_catalog_stand(fetched_at) VALUES (?)", (clean(fetched_at),))


def persist_coverage_exclusions(conn: sqlite3.Connection, rows: Iterable[Mapping[str, Any]]) -> None:
    """Fill ``coverage_exclusions`` with the rows of ``build_site.exclusion_rows``."""
    conn.executemany(
        "INSERT INTO coverage_exclusions(document_number, date, reason, reason_detail) "
        "VALUES (:document_number, :date, :reason, :reason_detail)", rows)


def _total_count(value: Any) -> int | None:
    """One count of a vote's total as stored: NULL when the report gives none,
    so ``derive.vote_groups_cover_total`` on the store can't pass on an
    invented 0 (review checklist class 5)."""
    if value is None or value == "":
        return None
    return int(value)


def _stored_total(total: Mapping[str, Any]) -> tuple[int | None, int | None, int | None, int | None]:
    """A vote's Ja, Nein, Enthaltung and nicht abgegeben as stored. Four zeros
    are a missing total, not a tally: a roll-call's counts add up to the
    seats, and reports parsed before 0.32 padded a listing without chart
    values with 0 (``vote_counts_from_csv``)."""
    counts = tuple(_total_count(total.get(key)) for key in ("yes", "no", "abstain", "absent"))
    if all(count == 0 for count in counts):
        return (None, None, None, None)
    return counts


class VoteMemberCollisionError(ValueError):
    """Two members of one vote resolved to one person, so one Stimme would be lost."""


def persist_vote(
    conn: sqlite3.Connection,
    vote: dict[str, Any],
    protocol_id: str,
    now: str,
    *,
    top_link_step: str,
    rank: int | None = None,
) -> None:
    """``top_link_step``: the step of ``vote_links.top_links`` that decided the vote's TOPs.
    ``rank``: its place among the votes of the sitting."""
    vote_id = _vote_id(vote)
    total = vote.get("total") or {}
    result_raw, result_source = vote.get("result_raw"), vote.get("result_source")
    # The figures every SQL reader counts, written by the functions the
    # dossier panel calls, so the store holds one definition (L4).
    abweichler_groups = derive.vote_abweichler(vote)
    abweichungen = derive.vote_member_abweichungen(vote, abweichler_groups)
    conn.execute(
        """
        INSERT INTO votes(
          id, protocol_id, date, topic, title, description, vote_heading, detail_url, rank, yes_count, no_count,
          abstain_count, absent_count, result_raw, result_source, result_scope, procedure_type,
          inverted, inversion_source, inversion_excerpt, application_result, abweichler_count,
          xlsx_url, debate_url, top_link_step, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          protocol_id = excluded.protocol_id,
          vote_heading = excluded.vote_heading,
          rank = excluded.rank,
          date = excluded.date,
          topic = excluded.topic,
          title = excluded.title,
          description = excluded.description,
          detail_url = excluded.detail_url,
          yes_count = excluded.yes_count,
          no_count = excluded.no_count,
          abstain_count = excluded.abstain_count,
          absent_count = excluded.absent_count,
          result_raw = excluded.result_raw,
          result_source = excluded.result_source,
          result_scope = excluded.result_scope,
          procedure_type = excluded.procedure_type,
          inverted = excluded.inverted,
          inversion_source = excluded.inversion_source,
          inversion_excerpt = excluded.inversion_excerpt,
          application_result = excluded.application_result,
          abweichler_count = excluded.abweichler_count,
          top_link_step = excluded.top_link_step,
          debate_url = CASE WHEN ? THEN excluded.debate_url ELSE COALESCE(excluded.debate_url, votes.debate_url) END,
          -- A copy of the vote without a link (e.g. the same vote attached to
          -- a second agenda item) never erases one already stored, so a
          -- missing link normally falls back to COALESCE. Two cases must
          -- NOT fall back, though: an explicit ambiguous-match refusal
          -- (xlsx_ambiguous) - COALESCE alone can't tell "no fresh data
          -- this copy" from "fresh data explicitly rejected this match"
          -- (Codex structured review, 2026-09-27) - and a changed date or
          -- title, the same guard carry_forward_vote_provenance already
          -- applies at the report layer: an old link was matched by
          -- (date, title), so once either changes it no longer vouches
          -- for this row (coverage audit, 2026-09-27). Across builds the
          -- store is rebuilt, so ordinary carry-forward happens in the
          -- report (build_site.carry_forward_vote_provenance).
          xlsx_url = CASE
            WHEN ? THEN NULL
            WHEN excluded.date IS NOT votes.date OR excluded.title IS NOT votes.title THEN excluded.xlsx_url
            ELSE COALESCE(excluded.xlsx_url, votes.xlsx_url)
          END,
          updated_at = excluded.updated_at
        """,
        (
            vote_id,
            protocol_id,
            clean(vote.get("date")),
            clean(vote.get("topic")),
            clean(vote.get("title")),
            clean(vote.get("description")),
            clean(vote.get("vote_heading")),
            clean(vote.get("detail_url")),
            rank,
            *_stored_total(total),
            clean(result_raw),
            clean(result_source),
            clean(vote.get("result_scope")),
            clean(vote.get("procedure_type")),
            None if vote.get("inverted") is None else int(bool(vote.get("inverted"))),
            clean(vote.get("inversion_source")),
            clean(vote.get("inversion_excerpt")),
            derive.vote_outcome(vote),
            derive.vote_abweichler_count(vote, abweichler_groups),
            clean(vote.get("xlsx_url")),
            clean(vote.get("debate_url")),
            top_link_step,
            now,
            now,
            "debate_url" in vote,
            bool(vote.get("xlsx_ambiguous")),
        ),
    )
    conn.execute("DELETE FROM vote_fractions WHERE vote_id = ?", (vote_id,))
    conn.execute("DELETE FROM vote_members WHERE vote_id = ?", (vote_id,))
    conn.execute("DELETE FROM vote_documents WHERE vote_id = ?", (vote_id,))

    # rank counts the vote's Drucksachen from 1 without gaps, in the order of its
    # number list (the parser sorts it): a number that repeats or resolves to no
    # document takes no rank. The archive shows the links and picks the
    # Drucksachetyp in that order.
    document_rank = 0
    for number in vote.get("document_numbers") or []:
        document_id = upsert_document(conn, now=now, document_number=number)
        if document_id:
            inserted = conn.execute(
                """
                INSERT OR IGNORE INTO vote_documents(vote_id, document_id, rank)
                VALUES (?, ?, ?)
                """,
                (vote_id, document_id, document_rank + 1),
            ).rowcount
            document_rank += inserted

    # A vote lists a few hundred members of a handful of Zusammenschlüsse; each
    # party is upserted once per vote (a repeat upsert with the same ``now``
    # changes nothing).
    party_ids: dict[str, str | None] = {}

    def party(name: str) -> str | None:
        if name not in party_ids:
            party_ids[name] = upsert_party(conn, name, now)
        return party_ids[name]

    # Rows of one vote that name the same Zusammenschluss under two
    # spellings ("Gruppe BSW", "BSW (Gruppe)") are one row: their counts add.
    for rank, merged in enumerate(derive.filed_fractions(vote), start=1):
        party_name = merged["name"]
        party_id = party(party_name)
        if party_id is None:
            continue
        conn.execute(
            """
            INSERT INTO vote_fractions(
              vote_id, party_id, yes_count, no_count, abstain_count, absent_count,
              total_count, leading_vote, rank
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vote_id,
                party_id,
                merged["counts"]["yes"],
                merged["counts"]["no"],
                merged["counts"]["abstain"],
                merged["counts"]["absent"],
                merged["total"],
                # Derived from the counts: a cached report's own
                # leading_vote is ignored, so a rule change applies on
                # re-persist (plan F1/E2).
                derive.majority_vote(merged["counts"]),
                rank,
            ),
        )

    stored: dict[str, str] = {}  # person record -> the member of this vote it stands for

    for member in vote.get("members") or []:
        listed_party_id = party(derive.zusammenschluss(member.get("faction")) or "Unbekannt")
        party_id = party(derive.member_group(member))
        profile = member.get("abgeordnetenwatch") or {}
        aw_politician_id = profile.get("id") if isinstance(profile.get("id"), int) else None
        profile_url = derive.member_profile_url(member)
        mp_id = upsert_mp(
            conn,
            now=now,
            display_name=clean(member.get("name")) or "Unbekannt",
            # The page's group, also for a re-filed Stimme: the identity registry
            # reads this as name-and-party evidence, and a correction of one vote
            # must not split or move a person.
            party_id=listed_party_id,
            # The key vote_abweichler dedupes on, so derive and the store agree.
            identity_key=derive.vote_member_identity(member),
            occurrence_id=derive.vote_member_key(vote_id, member),
            profile_url=profile_url,
            aw_politician_id=aw_politician_id,
            aw_match=profile.get("match"),
        )
        listed = f"{clean(member.get('name'))} ({clean(member.get('faction'))}, {profile_url or 'no profile link'})"
        if mp_id in stored:
            # Never overwritten: 63 rows of 11 votes were lost that way (v0.21.0.0). No stored
            # vote has such a pair (2026-12-31: 506,477 member rows of 742 votes, none shared).
            raise VoteMemberCollisionError(
                f"vote {vote_id} lists two members that resolve to one person: {stored[mp_id]} and {listed}. "
                "Fix: if they are two people of one name, the occurrence id must tell them apart "
                "(derive.vote_member_key); if the page lists one member twice, correct the cached report")
        stored[mp_id] = listed
        conn.execute(
            """
            INSERT INTO vote_members(vote_id, mp_id, party_id, listed_party_id, listed_name, vote, abweichung)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (vote_id, mp_id, party_id, listed_party_id if member.get("refiled_to") else None,
             clean(member.get("name")), clean(member.get("vote")) or "unknown", abweichungen[derive.vote_member_identity(member)]),
        )


def settle_listed_names(conn: sqlite3.Connection) -> None:
    """Keep ``vote_members.listed_name`` only where the person's record shows
    another name. Runs once every report is persisted and the registry is
    reconciled, for only then is a record's name settled."""
    conn.execute("UPDATE vote_members SET listed_name = NULL "
                 "WHERE listed_name = (SELECT display_name FROM mps WHERE mps.id = vote_members.mp_id)")


def settle_quoted_documents(conn: sqlite3.Connection, vorgang_cache: dict[str, Any] | None) -> None:
    """Give each Antrag a vote quotes the title, type, Urheber and PDF address of
    its own DIP record, for the quote is taken from that Drucksache. What the record
    does not name stays as stored. ``documents.title`` stays the one the
    Vorgangsposition gives, as for every other Drucksache. Runs once every
    report is persisted and ``fill_missing_metadata`` is done, for only then is
    ``title`` settled."""
    for key, number, title in conn.execute(
        "SELECT id, document_number, title FROM documents WHERE forderung_state IS NOT NULL"
    ).fetchall():
        record = antrag_text.cached_drucksache(vorgang_cache or {}, number) or {}
        own, urheber = clean(record.get("titel")), record.get("urheber")
        conn.execute("UPDATE documents SET own_title = ?, document_type = COALESCE(?, document_type), "
                     "origin_json = COALESCE(?, origin_json), url = COALESCE(?, url) WHERE id = ?",
                     (own if own != title else None, clean(record.get("drucksachetyp")), dumps(urheber) if urheber else None,
                      clean(record.get("pdf_url")), key))


def _warn_merged_redner_ids(report: dict[str, Any]) -> None:
    """A ``<redner id>`` with two ids is a merged record in the Bundestag XML;
    the first is used. Say where, so the source can be checked."""
    number = clean((report.get("protocol") or {}).get("dokumentnummer")) or "?"
    for item in report.get("agenda_items") or []:
        for speech in item.get("xml_speakers") or []:
            raw = (speech.get("speaker") or {}).get("xml_redner_id")
            ids = derive.redner_ids(raw)
            if len(ids) > 1:
                print(
                    f"warning: [redner-id] {number} Rede {speech.get('rede_id') or '?'}: the Redner id \"{raw}\" "
                    f"names {len(ids)} ids (a merged record in the Bundestag XML); using the first, {ids[0]}.",
                    file=sys.stderr,
                )


def persist_politikfelder(
    conn: sqlite3.Connection,
    report: dict[str, Any],
    agenda_ids: dict[int, str],
    vorgang_cache: dict[str, Any] | None,
) -> None:
    """Write the tags of every agenda item and vote of ``report``. Derived on the
    spot from the report and the Vorgang cache; ``untagged`` and ``not_fetched``
    are stored as an explicit ``untagged`` row, so every vote has a row."""
    item_tags, vote_tags = politikfelder.report_politikfelder(report, vorgang_cache or politikfelder.empty_cache())
    for item, (tags, source) in zip(report.get("agenda_items") or [], item_tags):
        agenda_item_id = agenda_ids.get(source_index(item.get("index")))
        if agenda_item_id is None:
            continue
        conn.execute("DELETE FROM agenda_item_politikfelder WHERE agenda_item_id = ?", (agenda_item_id,))
        for rank, field in enumerate(tags, start=1):
            conn.execute(
                "INSERT INTO agenda_item_politikfelder(agenda_item_id, politikfeld, rank, source) VALUES (?, ?, ?, ?)",
                (agenda_item_id, field, rank, source),
            )
    for _item, vote in derive.iter_report_votes(report):
        vote_id = _vote_id(vote)
        tags, source = vote_tags[politikfelder.vote_key(vote)]
        conn.execute("DELETE FROM vote_politikfelder WHERE vote_id = ?", (vote_id,))
        for rank, field in enumerate(tags, start=1):
            conn.execute(
                "INSERT INTO vote_politikfelder(vote_id, politikfeld, rank, source) VALUES (?, ?, ?, ?)",
                (vote_id, field, rank, source),
            )


def _abstract(record: dict[str, Any] | None) -> str | None:
    """A cached Vorgang's abstract as stored: sanitised plain text, NULL when the
    Vorgang is not in the cache or DIP gives no abstract."""
    return dip_text.abstract_text((record or {}).get("abstract")) or None


def persist_vote_context(
    conn: sqlite3.Connection,
    report: dict[str, Any],
    vorgang_cache: dict[str, Any] | None,
    now: str,
) -> None:
    """Write the Vorgänge each vote of ``report`` is about (``vote_proceedings``) and
    the state of that answer (``votes.context_state``), from the same
    ``report_vote_vorgaenge`` the Antrag passages read. A Vorgang only a vote names gets
    a proceedings row with the cached titel (D12); on a row a TOP already wrote, the
    titel fills only an empty title, so a position's title stays. The Vorgangstyp is
    left to ``fill_missing_metadata``, once every position has had its say (D10)."""
    cache = vorgang_cache or politikfelder.empty_cache()
    records = cache.get("vorgaenge") or {}
    contexts = politikfelder.report_vote_vorgaenge(report, cache)
    for _item, vote in derive.iter_report_votes(report):
        vote_id = _vote_id(vote)
        context = contexts[politikfelder.vote_key(vote)]
        conn.execute("DELETE FROM vote_proceedings WHERE vote_id = ?", (vote_id,))
        for rank, proceeding_id in enumerate(context.vorgang_ids, start=1):
            record = records.get(proceeding_id) or {}
            conn.execute(
                """
                INSERT INTO proceedings(id, title, abstract, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                  title = COALESCE(proceedings.title, excluded.title),
                  abstract = COALESCE(excluded.abstract, proceedings.abstract),
                  updated_at = excluded.updated_at
                """,
                (proceeding_id, clean(record.get("titel")), _abstract(record), now, now),
            )
            conn.execute(
                "INSERT INTO vote_proceedings(vote_id, proceeding_id, rank, fetched) VALUES (?, ?, ?, ?)",
                (vote_id, proceeding_id, rank, int(proceeding_id in records)),
            )
        conn.execute("UPDATE votes SET context_state = ? WHERE id = ?", (context.state, vote_id))


@dataclass(frozen=True)
class Known:
    """What the store before a rebuild knows from DIP and the rebuild could lose with a
    cache or list on disk. One rule for all of it: it counts where today's sources say
    nothing, or for a state something older, and the run says how much it kept."""

    #: The Drucksachen: id and the columns of ``DOCUMENT_FILLS``.
    documents: tuple[tuple[Any, ...], ...] = ()
    #: Vorgang id -> its state, in the shape of the Vorgang cache's ``stand``.
    states: Mapping[str, dict[str, Any]] = field(default_factory=dict)
    #: Vorgang id -> its ``LABELS``.
    labels: Mapping[str, tuple[str | None, ...]] = field(default_factory=dict)
    #: (Vorgang id, Drucksache id, issuer, number) of the links the DIP lists gave: one
    #: a Tagesordnungspunkt gives comes back with its report.
    papers: tuple[tuple[str, str, str, str], ...] = ()


def read_known(conn: sqlite3.Connection) -> Known:
    """``Known`` of a store; an early one lacks a table or column and knows nothing of it."""
    columns = {table: {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
               for table in ("documents", "proceedings", "proceeding_documents", "agenda_item_documents")}
    documents = tuple(conn.execute(f"SELECT id, {', '.join(DOCUMENT_FILLS)} FROM documents")) if set(DOCUMENT_FILLS) <= columns["documents"] else ()
    papers = tuple(conn.execute(
        "SELECT link.proceeding_id, d.id, d.herausgeber, d.document_number FROM "
        "(SELECT proceeding_id, document_id FROM proceeding_documents "
        "EXCEPT SELECT proceeding_id, document_id FROM agenda_item_documents WHERE source = 'api') link "
        "JOIN documents d ON d.id = link.document_id ORDER BY 1, 2")) if columns["proceeding_documents"] and "source" in columns["agenda_item_documents"] else ()
    labels = {key: tuple(values) for key, *values in conn.execute(f"SELECT id, {', '.join(LABELS)} FROM proceedings")} if set(LABELS) <= columns["proceedings"] else {}
    states: dict[str, dict[str, Any]] = {}
    if "status_as_of" in columns["proceedings"]:
        for key, wahlperiode, status, as_of, last_date, initiators in conn.execute(
                "SELECT id, wahlperiode, status, status_as_of, last_document_date, initiators_json FROM proceedings WHERE status_as_of IS NOT NULL"):
            states[key] = {"abgerufen": as_of, "beratungsstand": status, "initiative": json.loads(initiators or "[]"), "datum": last_date,
                           "wahlperiode": wahlperiode, "verkuendung": [], "inkrafttreten": []}
        for table, name, names in (("proceeding_promulgations", "verkuendung", PROMULGATION_FIELDS), ("proceeding_effective_dates", "inkrafttreten", EFFECTIVE_FIELDS)):
            for key, *values in conn.execute(f"SELECT proceeding_id, {', '.join(names)} FROM {table} ORDER BY proceeding_id, rank"):
                if key in states:
                    states[key][name].append(dict(zip(names.values(), values)))
    return Known(documents, states, labels, papers)


#: The columns of ``proceedings`` a Vorgang can owe to its record in the Vorgang cache,
#: beside its state.
LABELS = ("title", "proceeding_type", "sachgebiet", "abstract")

#: The columns of ``proceeding_promulgations`` and ``proceeding_effective_dates`` with
#: DIP's name for each.
PROMULGATION_FIELDS = {"kind": "einleitungstext", "signed_on": "ausfertigungsdatum", "promulgated_on": "verkuendungsdatum",
                       "citation": "fundstelle", "pdf_url": "pdf_url"}
EFFECTIVE_FIELDS = {"date": "datum", "note": "erlaeuterung"}


def _newest_state(cached: Mapping[str, Any], known: Mapping[str, Any]) -> Mapping[str, Any]:
    """The newer of DIP's cached answer and the ``known`` one, the cached at a tie. One
    that only says the Vorgang was left out counts when the other says no more."""
    def rank(stand: Mapping[str, Any]) -> tuple[bool, str]:
        return any(value for name, value in stand.items() if name != "abgerufen"), str(stand.get("abgerufen") or "")

    return max(cached, known, key=rank)


def persist_vorgang_state(conn: sqlite3.Connection, vorgang_cache: dict[str, Any] | None, known: Known = Known()) -> None:
    """Write where every stored Vorgang stands, who brought it in, and a Gesetz's
    Verkündung and Inkrafttreten, from the cached answer (its ``stand``) or, where that
    is no newer, from the previous store's (``known``), with a warning. A Vorgang
    without either keeps NULL in every field, the day included: its state is unknown.
    One the cache has no record of, or an empty one, keeps its ``LABELS`` the same way."""
    records = (vorgang_cache or {}).get("vorgaenge") or {}
    conn.execute("DELETE FROM proceeding_promulgations")
    conn.execute("DELETE FROM proceeding_effective_dates")
    kept = 0
    for (proceeding_id,) in conn.execute("SELECT id FROM proceedings ORDER BY id").fetchall():
        cached = (records.get(proceeding_id) or {}).get("stand") or {}
        stand = _newest_state(cached, known.states.get(proceeding_id) or {})
        # An answer without any field, known as such, is nothing to keep.
        carried = stand is not cached and any(value for name, value in stand.items() if name != "abgerufen")
        record = records.get(proceeding_id) or {}
        # DIP leaves a Vorgang out of an answer: its record is there, and empty.
        if proceeding_id in known.labels and not any(record.get(name) for name in ("titel", "vorgangstyp", "sachgebiet", "abstract")):
            held = conn.execute(f"SELECT {', '.join(LABELS)} FROM proceedings WHERE id = ?", (proceeding_id,)).fetchone()
            filled = [now if now not in (None, "[]") or before is None else before for now, before in zip(held, known.labels[proceeding_id])]
            if filled != list(held):
                conn.execute(f"UPDATE proceedings SET {', '.join(f'{column} = ?' for column in LABELS)} WHERE id = ?", (*filled, proceeding_id))
                carried = True
        kept += carried
        conn.execute(
            "UPDATE proceedings SET wahlperiode = ?, status = ?, status_as_of = ?, last_document_date = ?, initiators_json = ? WHERE id = ?",
            (stand.get("wahlperiode"), clean(stand.get("beratungsstand")), clean(stand.get("abgerufen")), clean(stand.get("datum")),
             dumps(stand.get("initiative") or []) if stand else None, proceeding_id))
        for table, name, names in (("proceeding_promulgations", "verkuendung", PROMULGATION_FIELDS), ("proceeding_effective_dates", "inkrafttreten", EFFECTIVE_FIELDS)):
            conn.executemany(
                f"INSERT INTO {table}(proceeding_id, rank, {', '.join(names)}) VALUES (?, ?, {', '.join('?' * len(names))})",
                [(proceeding_id, rank, *(clean(entry.get(field_name)) for field_name in names.values()))
                 for rank, entry in enumerate(stand.get(name) or [], 1)])
    if kept:
        print(f"warning: [proceedings] {kept} Vorgänge keep the state, title, type, Sachgebiet or abstract of the previous store, because the Vorgang cache "
              "has no answer of DIP, an older one, or one that leaves them out. Fix: restore the newest data/dip-vorgang-cache.json; an online update "
              "asks DIP only for those without an answer, still open or dealt with since", file=sys.stderr)


def persist_proceeding_documents(conn: sqlite3.Connection, bulk_dir: Path | None, known: Iterable[tuple[str, str, str, str]] = ()) -> None:
    """Link every stored Vorgang to the Drucksachen the DIP lists staged in ``bulk_dir``
    give it, beside those of its Tagesordnungspunkte (``persist_agenda_documents``). A
    Drucksache only the lists name is added with its url and Urheber;
    ``fill_missing_metadata`` gives it the rest. A link the previous store had from the
    lists (``known``) stays, with a warning, unless a list names that Drucksache: then
    the list says which Vorgänge it belongs to."""
    if bulk_dir is None:
        return
    proceedings = {row[0] for row in conn.execute("SELECT id FROM proceedings")}
    stored = {row[0] for row in conn.execute("SELECT id FROM documents")}
    now = utc_now()
    for proceeding_id, listed in dip_cache.bulk_vorgang_drucksachen(bulk_dir, proceedings).items():
        for drucksache in listed:
            issuer = document_issuer(drucksache.get("herausgeber"), drucksache.get("url"))
            number = document_number_canonical(drucksache.get("dokumentnummer"), issuer)
            if not number:
                continue
            key = document_id(issuer, number)
            if key not in stored:
                upsert_document(conn, now=now, document_number=number, herausgeber=issuer, url=drucksache.get("url"), origin=drucksache.get("urheber"))
                stored.add(key)
            conn.execute("INSERT OR IGNORE INTO proceeding_documents(proceeding_id, document_id) VALUES (?, ?)", (proceeding_id, key))
    linked = {tuple(row) for row in conn.execute("SELECT proceeding_id, document_id FROM proceeding_documents")}
    lost = [paper for paper in known if paper[0] in proceedings and paper[:2] not in linked]
    named = dip_cache.bulk_drucksache_values(bulk_dir, {paper[1] for paper in lost}) if lost else {}
    kept = [paper for paper in lost if paper[1] not in named]
    for proceeding_id, key, issuer, number in kept:
        if key not in stored:
            upsert_document(conn, now=now, document_number=number, herausgeber=issuer)
            stored.add(key)
        conn.execute("INSERT INTO proceeding_documents(proceeding_id, document_id) VALUES (?, ?)", (proceeding_id, key))
    if kept:
        print(f"warning: [documents] {len(kept)} links between a Vorgang and a Drucksache stay as in the previous store, because the lists in "
              f"{bulk_dir} do not name the Drucksache. Fix: run scripts/prefetch_dip_bulk.py --drucksachen for their Wahlperiode until it stages every month",
              file=sys.stderr)


#: The columns of ``documents`` the staged DIP lists fill, with the lists' name for each.
#: Empty is NULL, "" for ``url`` and "[]" for ``origin_json``.
DOCUMENT_FILLS = {"document_type": "drucksachetyp", "date": "datum", "title": "titel", "url": "url", "origin_json": "urheber"}


def fill_missing_metadata(conn: sqlite3.Connection, vorgang_cache: dict[str, Any] | None, bulk_dir: Path | None,
                          known: Known = Known()) -> None:
    """Fill what the sittings' own DIP answers left NULL, once every report is
    persisted, so the result does not depend on their order; a filled cell stays.

    - Where every Vorgang stands (``persist_vorgang_state``): rewritten whole.
    - The Drucksachen of a Vorgang no Tagesordnungspunkt lists
      (``persist_proceeding_documents``): the lists in ``bulk_dir``.
    - The title of a Vorgang: that of its newest position, since DIP renames a Gesetz
      whose title a committee changes, and only from that reading on.
    - Title and Vorgangstyp of a Vorgang no position names, only a linked
      Drucksache or a roll call: the Vorgang cache.
    - Type, date, title, link and Urheber (``DOCUMENT_FILLS``) of a Drucksache only
      the XML or a roll call names: the DIP lists staged in ``bulk_dir``
      (``dip_cache.bulk_drucksache_values``), each only where they agree on one value. ``bulk_dir`` None asks for no fill; a
      folder that is not there is a warning.
    - What these sources say nothing about: what the previous store knew (``known``), with a
      warning, so a rebuild whose cache or lists are missing or staged half-way empties no
      cell an earlier one filled. A value the lists no longer agree on goes.

    What is left without a type is counted per Wahlperiode."""
    persist_vorgang_state(conn, vorgang_cache, known)
    persist_proceeding_documents(conn, bulk_dir, known.papers)
    newest = dict(conn.execute("SELECT pp.proceeding_id, pp.title FROM proceeding_positions pp JOIN protocols p ON p.id = pp.protocol_id "
                               "WHERE pp.title IS NOT NULL ORDER BY p.date, CAST(pp.id AS INTEGER)"))
    conn.executemany("UPDATE proceedings SET title = ?1 WHERE id = ?2 AND title IS NOT ?1", ((title, key) for key, title in newest.items()))
    records = (vorgang_cache or {}).get("vorgaenge") or {}
    for (proceeding_id,) in conn.execute("SELECT id FROM proceedings WHERE title IS NULL OR proceeding_type IS NULL").fetchall():
        record = records.get(proceeding_id) or {}
        conn.execute("UPDATE proceedings SET title = COALESCE(title, ?), proceeding_type = COALESCE(proceeding_type, ?) WHERE id = ?",
                     (clean(record.get("titel")), clean(record.get("vorgangstyp")), proceeding_id))
    if bulk_dir is None:
        return
    lacking = {key: held for key, *held in conn.execute(f"SELECT id, {', '.join(DOCUMENT_FILLS)} FROM documents")
               if any(value in (None, "", "[]") for value in held)}
    if not lacking:
        return
    # Not those without Urheber alone: DIP names none for a Beschluss of the Bundesrat.
    bare = sum(any(value in (None, "") for value in held) for held in lacking.values())
    if bare and not bulk_dir.is_dir():
        print(f"warning: [documents] {bare} Drucksachen lack a type, date, title or link and {bulk_dir} is not there to fill them "
              "from. Fix: run scripts/prefetch_dip_bulk.py --drucksachen per Wahlperiode, or accept the empty cells", file=sys.stderr)
    listed = dip_cache.bulk_drucksache_values(bulk_dir, lacking)
    before = {key: values for key, *values in known.documents if key in lacking}
    kept = 0
    for key, held in lacking.items():
        said = listed.get(key, {})
        filled, carried = list(held), False
        for index, name in enumerate(DOCUMENT_FILLS.values()):
            if held[index] not in (None, "", "[]"):
                continue
            seen = said.get(name)
            if seen:
                if len(seen) == 1:
                    [value] = seen
                    filled[index] = dumps(list(value)) if name == "urheber" else value
            elif key in before and before[key][index] not in (None, "", "[]"):
                filled[index], carried = before[key][index], True
        if filled != held:
            conn.execute(f"UPDATE documents SET {', '.join(f'{column} = ?' for column in DOCUMENT_FILLS)} WHERE id = ?", (*filled, key))
        kept += carried
    if kept:
        print(f"warning: [documents] {kept} Drucksachen keep the type, date, title, link or Urheber of the previous store, because the lists in "
              f"{bulk_dir} do not name them. Fix: run scripts/prefetch_dip_bulk.py --drucksachen for their Wahlperiode until it stages every month",
              file=sys.stderr)
    untyped = untyped_documents(conn)
    if untyped:
        unlisted = sorted(set(untyped) - dip_cache.listed_wahlperioden(bulk_dir))
        print("[documents] without a type after the fill: " + ", ".join(f"WP {wp}: {count}" for wp, count in sorted(untyped.items())) + "."
              + (f" No staged list for WP {', '.join(map(str, unlisted))}." if unlisted else ""), file=sys.stderr)


def untyped_documents(conn: sqlite3.Connection) -> dict[int, int]:
    """Per Wahlperiode, how many Bundestag Drucksachen have no type."""
    return {wahlperiode: count for wahlperiode, count in conn.execute(
        "SELECT CAST(substr(document_number, 1, instr(document_number, '/') - 1) AS INTEGER) AS wp, COUNT(*) FROM documents "
        "WHERE document_type IS NULL AND herausgeber = 'BT' GROUP BY wp")}


def persist_vote_passages(
    conn: sqlite3.Connection,
    report: dict[str, Any],
    vorgang_cache: dict[str, Any] | None,
    now: str,
) -> None:
    """Write the Anträge each vote's "Worum es geht" quotes (``vote_passages``),
    their passage on the document row (``documents.forderung``) and the state of
    the answer (``votes.passage_state``), from the same ``report_vote_passages``
    ``require_vorgang_cache_for_tags`` reads. A document's passage depends on the cache alone, so
    every vote that quotes it writes the same value."""
    cache = vorgang_cache or politikfelder.empty_cache()
    passages = antrag_text.report_vote_passages(report, cache)
    for _item, vote in derive.iter_report_votes(report):
        vote_id = _vote_id(vote)
        answer = passages[politikfelder.vote_key(vote)]
        conn.execute("DELETE FROM vote_passages WHERE vote_id = ?", (vote_id,))
        rank = 0
        for group in answer.by_vorgang.values():
            for passage in group:
                document_id = upsert_document(conn, now=now, document_number=passage.number, herausgeber="BT")
                if document_id is None:
                    continue
                conn.execute(
                    "UPDATE documents SET forderung = ?, forderung_state = ?, forderung_version = ? WHERE id = ?",
                    (passage.forderung.text() if passage.forderung else None, passage.state,
                     antrag_text.EXTRACTOR_VERSION, document_id),
                )
                rank += 1
                conn.execute(
                    "INSERT OR IGNORE INTO vote_passages(vote_id, document_id, proceeding_id, rank) VALUES (?, ?, ?, ?)",
                    (vote_id, document_id, passage.vorgang_id, rank),
                )
        conn.execute("UPDATE votes SET passage_state = ?, passage_metadata_missing = ? WHERE id = ?",
                     (answer.state, int(answer.metadata_missing), vote_id))


def acquisition_rows(report: Mapping[str, Any]) -> list[tuple[Any, ...]]:
    """What ``protocol_acquisition`` holds of ``report``, without the protocol id."""
    return [(component, row.state and row.state.value, row.gap and row.gap.reason.value,
             row.gap and row.gap.scan_pages, clean(row.acquired_at), clean(row.attempted_at))
            for component, row in acquisition.report_acquisition(report).items()]


def persist_acquisition(conn: sqlite3.Connection, report: dict[str, Any], protocol_id: str) -> None:
    """How completely this sitting is fetched, one row per component."""
    conn.execute("DELETE FROM protocol_acquisition WHERE protocol_id = ?", (protocol_id,))
    conn.executemany(
        "INSERT INTO protocol_acquisition(protocol_id, component, state, gap, scan_pages, acquired_at, attempted_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(protocol_id, *row) for row in acquisition_rows(report)])


def persist_warnings(conn: sqlite3.Connection, report: dict[str, Any], protocol_id: str) -> None:
    conn.execute("DELETE FROM protocol_warnings WHERE protocol_id = ?", (protocol_id,))
    conn.executemany("INSERT INTO protocol_warnings(protocol_id, rank, text) VALUES (?, ?, ?)",
                     [(protocol_id, rank, text) for rank, text in enumerate(report.get("warnings") or [], start=1)])


def persist_reactions(conn: sqlite3.Connection, report: Mapping[str, Any], protocol_id: str) -> None:
    """The counts of Beifall, Lachen and Zurufe the parse made (``zwischenrufe.SittingCounts.stored``)."""
    counts = report.get("xml_reactions") or {}
    for table in ("reactions", "reaction_notes"):
        conn.execute(f"DELETE FROM {table} WHERE protocol_id = ?", (protocol_id,))
    conn.executemany("INSERT INTO reactions(protocol_id, side, kind, notes) VALUES (?, ?, ?, ?)",
                     [(protocol_id, *row) for row in counts.get("sides") or []])
    conn.executemany("INSERT INTO reaction_notes(protocol_id, kind, notes) VALUES (?, ?, ?)",
                     [(protocol_id, *row) for row in counts.get("kinds") or []])


def persist_unprinted(conn: sqlite3.Connection, report: dict[str, Any], protocol_id: str, now: str) -> None:
    """The mark of a cut Protokoll file on ``protocols``, with the count of DIP
    Reden its cut cannot place (NULL where DIP has not indexed the sitting), and
    the DIP entries in the part it does not print (E16,
    ``validation_summary.protocol_cut``). A
    whole sitting is unmarked and has none. ``mp_id`` stays empty here:
    ``resolve_unprinted_people`` binds it once every report and the roster are
    in, so the order of the sittings cannot decide it."""
    cut = (report.get("validation_summary") or {}).get("protocol_cut")
    conn.execute("DELETE FROM unprinted_contributions WHERE protocol_id = ?", (protocol_id,))
    conn.execute(
        "UPDATE protocols SET xml_cut = ?, xml_final_announced = ?, xml_last_rede_id = ?, xml_cut_unplaced_reden = ?, "
        "xml_cut_page = ?, xml_cut_page_quadrant = ?, xml_cut_place_from = ? "
        "WHERE id = ?",
        # A cut read under rule 2 has no unplaced_reden: NULL, and the rule-version
        # check (require_current_speech_rules) asks for a replay.
        (1, clean(cut.get("announced")), clean(cut.get("last_rede_id")), cut.get("unplaced_reden"),
         cut.get("page"), clean(cut.get("quadrant")), cut.get("place_from") if cut.get("page") else None, protocol_id) if cut
        else (0, None, None, None, None, None, None, protocol_id),
    )
    for entry in (cut or {}).get("entries") or []:
        conn.execute(
            """
            INSERT INTO unprinted_contributions(
              id, protocol_id, dip_activity_id, kind, mp_id, dip_person_id, speaker, page, page_quadrant,
              created_at, updated_at
            )
            VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                unprinted_contribution_id(protocol_id, entry["dip_activity_id"]), protocol_id,
                str(entry["dip_activity_id"]), entry["kind"], canonical_dip_person_id(entry.get("dip_person_id")),
                clean(entry.get("speaker")) or "", entry.get("page"), clean(entry.get("quadrant")), now, now,
            ),
        )


def resolve_unprinted_people(conn: sqlite3.Connection) -> None:
    """Bind every unprinted entry to the ``mps`` row of its DIP person, where
    one has that ``dip_person_id``; the rest stay unbound."""
    conn.execute(
        "UPDATE unprinted_contributions SET mp_id = "
        "(SELECT m.id FROM mps m WHERE m.dip_person_id = unprinted_contributions.dip_person_id)"
    )


def persist_report(
    conn: sqlite3.Connection, report: dict[str, Any], vorgang_cache: dict[str, Any] | None = None
) -> None:
    now = utc_now()
    initialize(conn)
    protocol = report.get("protocol") or {}
    protocol_id = clean(protocol.get("id"))
    if not protocol_id:
        raise ValueError("Report has no protocol.id")

    try:
        derive.require_vote_shape(report)
    except ValueError as exc:
        raise ValueError(f"Report {protocol.get('dokumentnummer') or protocol_id}: {exc}") from exc
    # The links are the rule's (vote_links), never a placement a cached report
    # kept from an older rule or a carry-forward.
    misplaced = vote_links.placement_errors(report)
    if misplaced:
        shown = "; ".join(misplaced[:3]) + (f"; and {len(misplaced) - 3} more" if len(misplaced) > 3 else "")
        raise ValueError(f"Report {protocol.get('dokumentnummer') or protocol_id} places votes against the vote-link rule: "
                         f"{shown}. Run vote_links.attribute_votes on it (an --offline --repersist does).")
    # The rule's links with the reviewed drops and flags of the sitting applied
    # (scripts/reviewed_vote_links.json); a stale entry stops the run here.
    vote_bases, link_reviews = vote_links.reviewed_links(report)
    flag_notes = {(review.entry.vote_id, review.position): review.entry.note
                  for review in link_reviews if review.entry.action == "flag"}
    # From here on every item has the DIP records of its own debate (agenda_item_positions,
    # agenda_item_documents, the Politikfelder); only the vote links above weigh the wider list.
    report = vote_links.debated_report(report)
    derive.check_sprechrollen([report])
    _warn_merged_redner_ids(report)
    with conn:
        replace_protocol(conn, report, now)
        conn.execute("INSERT OR REPLACE INTO speech_rule_inputs(protocol_id, version, reviewed_digest, cut_rule_version) "
                     "VALUES (?, ?, ?, ?)",
                     (protocol_id, (report.get("validation_summary") or {}).get("speech_kinds_version"),
                      # Every parse records the entries it applied; a report
                      # without the key predates rule 8 and is refused by version.
                      protocol["reviewed_digest"] if "reviewed_digest" in protocol
                      else reviewed_units.sitting_digest(str(protocol.get("dokumentnummer") or "")),
                      (report.get("validation_summary") or {}).get("cut_rule_version")))
        persist_acquisition(conn, report, protocol_id)
        persist_warnings(conn, report, protocol_id)
        persist_reactions(conn, report, protocol_id)
        persist_unprinted(conn, report, protocol_id, now)
        persist_sampled_people(conn, report, now)
        # The names the sitting prints for each speaker, for DIP's activities below.
        printed: dict[str, set[str]] = {}
        persist_contributions(conn, protocol_id, report, None, None, now, protocol, printed)
        persist_withheld_contributions(conn, protocol_id, report.get("xml_withheld_contributions") or [], None, now)
        # The report is a complete snapshot for this sitting. Remove old votes
        # from the sitting that disappeared from the refreshed report; linked
        # data is cascaded with them.
        report_vote_pairs = list(derive.iter_report_votes(report))
        current_vote_ids = {_vote_id(vote) for _, vote in report_vote_pairs}
        old_vote_ids = [
            row["id"] for row in conn.execute("SELECT id FROM votes WHERE protocol_id = ?", (protocol_id,))
            if row["id"] not in current_vote_ids
        ]
        for old_vote_id in old_vote_ids:
            conn.execute("DELETE FROM votes WHERE id = ?", (old_vote_id,))
        agenda_ids: dict[int, str] = {}
        items = report.get("agenda_items") or []
        # What says what became of a Vorgang is stored also when no item lists it.
        position_ids = {persist_position(conn, validate_dip_protocol.compact_position(position), now, vorgang_cache, on_item=False)
                        for position in validate_dip_protocol.positions_without_item(report)}
        for item, agenda_key in zip(items, agenda_keys(items)):
            agenda_item_id = persist_agenda_item(conn, protocol_id, item, agenda_key, now)
            agenda_ids[source_index(item.get("index"))] = agenda_item_id
            position_ids |= persist_positions(conn, (item.get("api") or {}).get("positions") or [], agenda_item_id, now, vorgang_cache)
            persist_agenda_documents(conn, item, agenda_item_id, now)
            persist_speeches(conn, protocol_id, item, agenda_item_id, now, protocol, printed)
            persist_contributions(conn, protocol_id, item, agenda_item_id, agenda_key, now, protocol, printed)
            persist_withheld(conn, protocol_id, item, agenda_item_id, now)
            persist_withheld_contributions(conn, protocol_id, item.get("xml_withheld_contributions") or [], agenda_item_id, now)
        persist_position_records(conn, report, protocol_id, sorted(filter(None, position_ids)))
        registry.note_dip_speakers(conn, printed, (report.get("api_records") or {}).get("aktivitaeten") or [])
        ranks = {vote_id: rank for rank, vote_id in enumerate(vote_links.vote_order(report, vote_bases), start=1)}
        for _item, vote in report_vote_pairs:
            persist_vote(conn, vote, protocol_id, now, top_link_step=vote_bases[_vote_id(vote)].step, rank=ranks[_vote_id(vote)])
        # The sitting's review records are the entries applied now, never an older run's.
        conn.execute("DELETE FROM vote_link_reviews WHERE protocol = ? OR vote_id IN (SELECT id FROM votes WHERE protocol_id = ?)",
                     (clean(protocol.get("dokumentnummer")), protocol_id))
        for review in link_reviews:
            entry = review.entry
            conn.execute(
                "INSERT INTO vote_link_reviews(vote_id, protocol, top_id, top_occurrence, heading, action, note, reviewed_on) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (entry.vote_id, entry.protocol, entry.top_id, entry.top_occurrence, entry.heading_starts or None,
                 entry.action, entry.note, entry.reviewed_on),
            )
        # iter_report_votes deliberately yields one row per vote. A vote may
        # still be cited under more than one TOP, so write every link.
        for position, item in enumerate(report.get("agenda_items") or []):
            agenda_item_id = agenda_ids.get(source_index(item.get("index")))
            if agenda_item_id is None:
                continue
            for vote in derive.item_votes(item):
                vote_id = _vote_id(vote)
                conn.execute(
                    "INSERT OR IGNORE INTO agenda_item_votes(agenda_item_id, vote_id, basis, review_note) VALUES (?, ?, ?, ?)",
                    (agenda_item_id, vote_id, vote_bases[vote_id].tops[position], flag_notes.get((vote_id, position))),
                )
        persist_politikfelder(conn, report, agenda_ids, vorgang_cache)
        persist_vote_context(conn, report, vorgang_cache, now)
        persist_vote_passages(conn, report, vorgang_cache, now)


def main() -> int:
    # Writing one report straight into a carried store bypassed the staged rebuild:
    # it committed before the registry was reconciled and re-read each touched
    # person record from that one report. Every write now goes through the build.
    print("error: persisting a single report is not supported. Run python3 scripts/build_site.py "
          "--offline --repersist --output-dir <site-dir> to persist every cached report.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
