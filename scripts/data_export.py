"""The data release: a distribution copy of the build store, one CSV per table
and recipe, DATA.md, the start guides and the manifest, staged as one
generation and swapped in whole (``export_distribution_data``)."""
from __future__ import annotations

import contextlib
import csv
import functools
import gzip
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import build_revision
import confidential_requests
import data_manifest
import data_recipes
import derive
import dip_cache
import facts
import import_closure
import member_rows
import persist_store as pulse_store
import person_registry as registry
import persons
import reden
import release_version
import reviewed_vote_links
import site_store
import sitting_coverage
import sqlite_open
import stammdaten
import start_guide
import terms
import validate_dip_protocol as dip
from render.common import ATTRIBUTION_NAME
from sitting_coverage import EXCLUSION_REASONS
from stable_ids import KEY_VERSION, protocol_wahlperiode


def speaker_label(name: str | None, fraktion: str | None) -> str:
    return str(name or "?") + (f" ({fraktion})" if fraktion else "")


def nested_reden(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The turns of other speakers inside withheld units that count as withheld
    Reden of their own (``withheld_turns.would_be`` in ``dip.WOULD_BE_REDE``), by
    sitting, Rede-ID of the unit and marker, as the manifest lists them
    (``withheld_nested_reden``), plus the turn's speaker."""
    rows = [
        {"document_number": str(number), "rede_id": str(rede_id), "marker": int(marker), "speaker": speaker_label(speaker, fraktion)}
        for number, rede_id, marker, speaker, fraktion, would_be in conn.execute(
            "SELECT p.document_number, w.rede_id, t.marker, t.speaker_name, t.fraktion, t.would_be FROM withheld_turns t "
            "JOIN withheld_units w ON w.id = t.withheld_unit_id JOIN protocols p ON p.id = w.protocol_id")
        if would_be in dip.WOULD_BE_REDE
    ]
    return sorted(rows, key=lambda row: (*unit_order(row), row["marker"]))


def unit_order(unit: dict[str, str]) -> tuple[Any, str]:
    return (document_number_order(unit["document_number"]), unit["rede_id"])


def sqlite_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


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
OVERVIEW_TABLES = frozenset({"person_overview", "speech_overview", "vote_member_overview", "proceeding_overview"})

# The Politikfeld tables are derived by scripts/politikfelder.py from DIP's
# Sachgebiet labels (proceedings.sachgebiet, which is raw DIP data and so stays
# "dip"); no model writes them. vote_proceedings is the same module's choice of
# the Vorgänge a vote is about; proceedings.abstract is DIP's text with the HTML
# stripped, so it stays "dip".
_TABLE_SOURCE_DERIVED = (
    set(registry.REGISTRY_TABLES)
    | {
        "mp_canonical", "sitting_coverage", "regierungsfraktionen", *OVERVIEW_TABLES, "datenstand", "coverage_exclusions", "protocol_acquisition", "protocol_warnings", "speech_rule_inputs", "agenda_item_politikfelder", "vote_politikfelder",
        "vote_proceedings", "vote_passages",
        # The project's own review of vote links (scripts/reviewed_vote_links.json).
        "vote_link_reviews",
        # The project's own term lists and what they count (scripts/terms.py).
        "term_patterns", "term_mentions", "speech_words",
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
    ("votes", "passage_metadata_missing"),
    ("documents", "forderung"),
    ("documents", "forderung_state"),
    ("documents", "forderung_version"),
    # Computed from the counts / the speaker's role when persisting, not read.
    ("vote_fractions", "leading_vote"),
    # derive.vote_outcome and the Abweichler rules, written at persist.
    ("votes", "application_result"),
    ("votes", "abweichler_count"),
    ("vote_members", "abweichung"),
    # Which TOP a DIP position or a vote belongs to: assigned here, stated by neither source.
    ("agenda_item_positions", "agenda_item_id"),
    ("agenda_item_positions", "rank"),
    ("agenda_item_positions", "placed_by_paper"),
    ("agenda_item_votes", "agenda_item_id"),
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
    ("protocols", "xml_cut_page"),
    ("protocols", "xml_cut_page_quadrant"),
    ("protocols", "xml_cut_place_from"),
    ("unprinted_contributions", "kind"),
    # What a withheld unit would be: the parser's label or its withhold entry's
    # reads_as (validate_dip_protocol.would_be), not a DIP field.
    ("withheld_units", "would_be"),
    # Whether a printed <rede> is a procedural step: the reviewed list's reading (ADR 0004).
    ("agenda_items", "has_procedural_rede"),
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
#: The code as this process loaded it: read later, an edit during a long build
#: would be credited to the code that ran.
_SOURCES = import_closure.read_sources(Path(__file__).parent)


@functools.cache
def exporter_sha256() -> str:
    """A hash of this module and every module of scripts/ it imports, directly
    or not: the code that writes DATA.md, the guides, the CSVs and the copy."""
    return import_closure.digest("data_export", _SOURCES)


# speech_overview.heading stops here; agenda_items.heading runs to 48,000 characters,
# and a spreadsheet cell holds 32,767.
OVERVIEW_HEADING_CHARS = 300
DATA_TABLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _write_accented_names(conn: sqlite3.Connection) -> None:
    """Fill mp_canonical.accented_name, on every row of a person whose
    representative name another of their rows prints with more accents
    (registry.accented_label). Call it while the column is still empty."""
    names: dict[str, list[str]] = {}
    evidence = registry.record_evidence(conn)
    for row in conn.execute("SELECT id, person_id, display_name FROM mps"):
        names.setdefault(row["person_id"], []).extend(registry.printed_names({**dict(row), **evidence.get(row["id"], {})}))
    shown = conn.execute(data_recipes.REPRESENTATIVE_SQL + "SELECT person_id, display_name FROM representative").fetchall()
    accented = [(label, person_id) for person_id, name in shown
                if (label := registry.accented_label(name, names[person_id])) is not None]
    conn.executemany("UPDATE mp_canonical SET accented_name = ? WHERE canonical_id = ?", accented)


class StoreUnfit(RuntimeError):
    """The build store itself is wrong, so the pages, which read it too, must not
    be written either, as with ``ExportBusy``, an unreadable registry or a damaged
    database file. Every other failure costs the download alone."""


class ExportBusy(RuntimeError):
    """Another build is writing to the same output directory."""


# The recipes as the caller passes them. Only what the export writes (manifest,
# CSVs, DATA.md) is hashed: the HTML-only keys (excerpt, and a column's align,
# hidden, link, truncate) are rendered from RECIPES at site build time.
def _recipes_hash(recipes: tuple[dict[str, Any], ...]) -> str:
    payload = [
        {
            "id": recipe["id"],
            "title": recipe["title"],
            "sql": recipe["sql"],
            "caveat": recipe.get("caveat"),
            "seat_caveat": bool(recipe.get("seat_caveat")),
            "cut_caveat": bool(recipe.get("cut_caveat")),
            "method": recipe.get("method"),
            "depends_on": recipe.get("depends_on"),
            "columns": [{"name": column["name"], "meaning": column["meaning"]} for column in recipe["columns"]],
        }
        for recipe in recipes
    ]
    return hashlib.sha256(data_manifest.canonical_json(payload).encode("utf-8")).hexdigest()


# Everything a file of the export is made from (docs/plans/export-gaps.md): the
# store, the authored inputs, the person corrections, the code, the arguments by
# value and the libraries whose version the bytes depend on, so a generation's
# name stands for its bytes. tests/test_export_cache_key.py finds an input that
# is missing here.
def _inputs_hash(
    *,
    source_sha256: str,
    recipes_hash: str,
    export_format: int,
    tag: str,
    license_text: str,
    issues_url: str | None = None,
    readiness: dict[str, str] | None = None,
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
        "exporter_sha256": exporter_sha256(),
        "libraries": {"python": sys.version, "sqlite": sqlite3.sqlite_version, "zlib": zlib.ZLIB_RUNTIME_VERSION},
        "codebook_sha256": codebook_sha256,
        "person_corrections": registry.corrections()["sha256"],
        "issues_url": issues_url,
        "readiness": {
            feature_id: (readiness or {}).get(feature_id, "unavailable") for feature_id in ("votes", "aw-profiles", "mp-roster")
        },
    }
    return hashlib.sha256(data_manifest.canonical_json(payload).encode("utf-8")).hexdigest()


def authored_inputs() -> dict[str, Any]:
    """What this tree adds to the store in an export, under the manifest's own keys."""
    return {"export_format": data_manifest.EXPORT_FORMAT, "recipes_hash": _recipes_hash(data_recipes.RECIPES),
            "codebook_inputs": _read_codebook_inputs().sha256}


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
    return data_manifest.hash_file(database_path)


def _read_previous_manifest(exports_dir: Path) -> dict[str, Any] | None:
    manifest_path = exports_dir / data_manifest.MANIFEST_NAME
    if not manifest_path.exists():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):  # as in data_manifest.open_export
        return None
    # Valid JSON that is not an object cannot be reused either: re-export.
    return manifest if isinstance(manifest, dict) else None


# The small text files (DATA.md, the start guides, LICENSE-DATA.md, recipe CSVs) are also hashed:
# DATA.md tells readers to check every file's SHA-256, and these cost nothing to verify.
_REUSE_HASHED_KINDS = ("codebook", "guide", "license", "recipe_csv")


# F1.1: a manifest is only reusable when it matches the current inputs (the
# export format is one of them), passes validate_manifest, and every file it
# names still exists at the recorded size (and hash, for ``hashed_kinds``; None hashes all).
# Anything else re-exports rather than trusting stale bytes, a file the manifest
# does not list included: the store gate and the release refuse such a folder.
def _manifest_reusable(
    manifest: dict[str, Any] | None,
    exports_dir: Path,
    *,
    inputs_hash: str,
    recipes: tuple[dict[str, Any], ...] = data_recipes.RECIPES,
    hashed_kinds: tuple[str, ...] | None = _REUSE_HASHED_KINDS,
) -> bool:
    if not manifest or manifest.get("inputs_hash") != inputs_hash:
        return False
    try:
        data_manifest.validate_manifest(manifest, f"cached {data_manifest.MANIFEST_NAME}", recipes=recipes)
        problems = data_manifest.file_problems(exports_dir / manifest["generation"], manifest["files"], hashed_kinds=hashed_kinds)
    except (RuntimeError, OSError):
        return False
    return not problems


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
            raise ExportBusy(f"another build holds {lock_path} (pid {pid_text or '?'})") from None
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
    terms: str
    citation: str
    guide_de: str
    guide_en: str
    sha256: dict[str, str]  # path below REPO_ROOT -> SHA-256 of the bytes read


def _read_codebook_inputs() -> CodebookInputs:
    texts, hashes = {}, {}
    for field, relative in data_manifest.CODEBOOK_INPUT_FILES.items():
        path = data_manifest.REPO_ROOT / relative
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


def _parse_data_dictionary(text: str) -> dict[str, Any]:
    """The dictionary's JSON with its two maps, and a licence text and allowed
    source tags for every layer: what can be checked without the tables."""
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise RuntimeError(f"export: data dictionary is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("licenses"), dict) or not isinstance(payload.get("tables"), dict):
        raise RuntimeError('export: data dictionary needs "licenses" and "tables" objects')
    licenses = payload["licenses"]
    for layer, notice in licenses.items():
        _authored_text(notice, f"licenses.{layer}")
    unmapped = sorted(licenses.keys() - LICENSE_LAYER_SOURCES.keys())
    if unmapped:
        raise RuntimeError(f"export: data dictionary licence layers without allowed source tags: {', '.join(unmapped)}")
    return payload


# Parse the authored dictionary and check it against the snapshot's actual
# tables: every table and column described, nothing described that the export
# can never contain, no placeholder or copied meaning. Returns it with each column's
# licence-layer key replaced by that layer's text from the "licenses" map.
def _load_data_dictionary(text: str, tables: list[dict[str, Any]]) -> dict[str, Any]:
    payload = _parse_data_dictionary(text)
    licenses, dictionary = payload["licenses"], payload["tables"]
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
    cells = [["" if row[name] is None else _csv_cell_text(row[name]) for name in columns] for row in rows]
    with path.open("w", encoding="utf-8", errors="replace", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for row_cells in cells:
            _write_csv_row(writer, handle, row_cells)
    return sum(_surrogate_count(cell) for row in cells for cell in row)


# Per Wahlperiode: sittings, date range and the COVERAGE_COUNT_TABLES counts,
# numbered periods first and unbekannt last.
def _snapshot_coverage(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    # Grouped by protocol in SQL, so the Wahlperiode rule runs once per protocol.
    coverage: dict[str, dict[str, Any]] = {}
    for document_number, sittings, date_from, date_to in conn.execute(
        "SELECT document_number, COUNT(*), MIN(NULLIF(date, '')), MAX(NULLIF(date, '')) FROM protocols GROUP BY document_number"
    ):
        wp = protocol_wahlperiode(document_number)
        row = coverage.setdefault(wp, {"wp": wp, "sittings": 0, "date_from": None, "date_to": None})
        row["sittings"] += sittings
        if date_from is not None and (row["date_from"] is None or date_from < row["date_from"]):
            row["date_from"] = date_from
        if date_to is not None and (row["date_to"] is None or date_to > row["date_to"]):
            row["date_to"] = date_to
    for name in data_manifest.COVERAGE_COUNT_TABLES:
        for document_number, n in conn.execute(f"SELECT p.document_number, COUNT(*) FROM {data_manifest.COVERAGE_SOURCES[name]} GROUP BY 1"):
            wp = protocol_wahlperiode(document_number)
            row = coverage.setdefault(wp, {"wp": wp, "sittings": 0, "date_from": None, "date_to": None})
            row[name] = row.get(name, 0) + n
    return [
        {**row, **{name: row.get(name, 0) for name in data_manifest.COVERAGE_COUNT_TABLES}}
        for _, row in sorted(coverage.items(), key=lambda item: (not item[0].isdigit(), int(item[0]) if item[0].isdigit() else 0))
    ]


def document_number_order(number: str) -> list[int]:
    return [int(part) for part in str(number).split("/") if part.isdigit()]


def _write_sitting_coverage(conn: sqlite3.Connection, sittings: list[dict[str, Any]], excluded: list[dict[str, Any]]) -> None:
    """Create ``sitting_coverage`` on the distribution copy: one row per stored
    sitting (``_withheld_coverage``'s ``sittings``) and one per excluded sitting
    (``site_store.coverage_exclusions``), whose word counts are unknown and so NULL."""
    stored = {row["document_number"] for row in sittings}
    for number in (row["document_number"] for row in excluded):
        if number in stored:
            raise RuntimeError(f"export: {sitting_coverage.COVERAGE_EXCLUSIONS_FILENAME} lists sitting {number}, which the store holds")
    conn.execute(
        "CREATE TABLE sitting_coverage (document_number TEXT PRIMARY KEY NOT NULL, protocol_id TEXT REFERENCES protocols(id), date TEXT, "
        "words_stored INTEGER, words_withheld INTEGER, excluded INTEGER NOT NULL CHECK (excluded IN (0, 1)))"
    )
    conn.executemany(
        "INSERT INTO sitting_coverage(document_number, protocol_id, date, words_stored, words_withheld, excluded) VALUES (?, ?, ?, ?, ?, ?)",
        [(row["document_number"], row["protocol_id"], row["date"], row["words_stored"], row["words_withheld"], 0) for row in sittings]
        + [(row["document_number"], None, row["date"], None, None, 1) for row in excluded],
    )


def _write_terms(conn: sqlite3.Connection, lists_text: str) -> None:
    """Create the tables of the term series on the distribution copy, from the
    text of the lists the export's cache identity hashed: the patterns, how often
    each Rede says each word form of a topic, and the words of each Rede, counted
    as ``sitting_coverage.words_stored``."""
    try:
        lists = terms.parse(lists_text)
    except terms.TermsError as exc:
        raise RuntimeError(f"export: {data_manifest.CODEBOOK_INPUT_FILES['terms']}: {exc}") from exc
    conn.execute(
        "CREATE TABLE term_patterns (topic TEXT NOT NULL, label TEXT NOT NULL, pattern TEXT NOT NULL, "
        "excluded INTEGER NOT NULL CHECK (excluded IN (0, 1)), PRIMARY KEY (topic, pattern))"
    )
    conn.executemany(
        "INSERT INTO term_patterns(topic, label, pattern, excluded) VALUES (?, ?, ?, ?)",
        [(topic.id, topic.label, pattern, excluded) for topic in lists.topics
         for excluded, patterns in ((0, topic.include), (1, topic.without)) for pattern in patterns],
    )
    conn.execute(
        "CREATE TABLE term_mentions (speech_id TEXT NOT NULL REFERENCES speeches(id), topic TEXT NOT NULL, word TEXT NOT NULL, "
        "hits INTEGER NOT NULL CHECK (hits > 0), PRIMARY KEY (speech_id, topic, word))"
    )
    conn.execute("CREATE TABLE speech_words (speech_id TEXT PRIMARY KEY NOT NULL REFERENCES speeches(id), words INTEGER NOT NULL)")
    mentions, words = [], []
    for speech_id, text in conn.execute(f"SELECT s.id, s.text FROM {reden.REDEN_SQL} ORDER BY s.id"):
        words.append((speech_id, len(dip.WORD_RE.findall(text or ""))))
        mentions += [(speech_id, topic, word, hits) for (topic, word), hits in sorted(lists.count(text or "").items())]
    # The connection commits each statement on its own.
    conn.execute("BEGIN")
    conn.executemany("INSERT INTO speech_words(speech_id, words) VALUES (?, ?)", words)
    conn.executemany("INSERT INTO term_mentions(speech_id, topic, word, hits) VALUES (?, ?, ?, ?)", mentions)
    conn.execute("COMMIT")


def _write_regierungsfraktionen(conn: sqlite3.Connection) -> None:
    """Create ``regierungsfraktionen`` on the distribution copy from
    ``REGIERUNGSFRAKTIONEN``, one row per Fraktion and period. It holds the name
    (``parties.name``) and no key into ``parties``: the list is the same for every
    store, and a store may hold no row for one of its Fraktionen."""
    conn.execute(
        "CREATE TABLE regierungsfraktionen (wahlperiode INTEGER NOT NULL, zusammenschluss TEXT NOT NULL, valid_from TEXT NOT NULL, "
        "valid_until TEXT, source_url TEXT NOT NULL, PRIMARY KEY (wahlperiode, zusammenschluss, valid_from))"
    )
    conn.executemany(
        "INSERT INTO regierungsfraktionen(wahlperiode, zusammenschluss, valid_from, valid_until, source_url) VALUES (?, ?, ?, ?, ?)",
        [(wahlperiode, fraktion, von, bis, url) for wahlperiode, von, bis, fraktionen, url in data_recipes.REGIERUNGSFRAKTIONEN for fraktion in fraktionen],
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
    for mp in member_rows.collect_abgeordnete(conn)[0]:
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
        SELECT p.date, {data_recipes.wahlperiode_sql("p")}, p.document_number, s.page, ai.top_id,
               CASE WHEN length(ai.heading) > {OVERVIEW_HEADING_CHARS}
                    THEN substr(ai.heading, 1, {OVERVIEW_HEADING_CHARS - 1}) || '…' ELSE NULLIF(ai.heading, '') END,
               o.name, {derive.ZUSAMMENSCHLUSS_SQL}, zp.name, s.sprechrolle, s.char_count, m.person_id, s.agenda_item_id, s.id
        FROM {reden.REDEN_SQL}
        JOIN protocols p ON p.id = s.protocol_id
        LEFT JOIN agenda_items ai ON ai.id = s.agenda_item_id
        LEFT JOIN mps m ON m.id = s.mp_id
        LEFT JOIN parties pa ON pa.id = m.party_id
        LEFT JOIN person_overview o ON o.person_id = m.person_id
        LEFT JOIN mdb_zugehoerigkeiten z ON z.mdb_id = o.mdb_id AND z.wahlperiode = {data_recipes.wahlperiode_sql("p")}
             AND z.valid_from <= p.date AND (z.valid_until IS NULL OR p.date < z.valid_until)
        LEFT JOIN parties zp ON zp.id = z.party_id
        ORDER BY {data_recipes.wahlperiode_sql("p")}, {data_recipes.sitting_number_sql("p")}, ai.item_index, s.sequence, s.id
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
        SELECT v.date, {data_recipes.wahlperiode_sql("p")}, v.topic, v.title, v.inverted, o.name, pa.name, vm.vote, vm.abweichung, v.id, o.person_id
        FROM vote_members vm
        JOIN votes v ON v.id = vm.vote_id
        JOIN mps m ON m.id = vm.mp_id
        JOIN person_overview o ON o.person_id = m.person_id
        LEFT JOIN protocols p ON p.id = v.protocol_id
        LEFT JOIN parties pa ON pa.id = vm.party_id
        ORDER BY v.date, CAST(v.id AS INTEGER), v.id, o.name, o.person_id
        """
    )


#: The Vorgangstypen of ``proceeding_overview``, each with the types a Drucksache of
#: its own has. A Beschlussempfehlung or an Änderungsantrag to it is none.
MOTION_DOCUMENT_TYPES: dict[str, tuple[str, ...]] = {
    "Antrag": ("Antrag",), "Entschließungsantrag BT": ("Entschließungsantrag",), "Gesetzgebung": ("Gesetzentwurf", "Gesetzesantrag"),
}


def _write_proceeding_overview(conn: sqlite3.Connection) -> None:
    """Create ``proceeding_overview`` on the distribution copy: one row per motion or
    bill. The last decisions are all those of the latest day with one, in the order of
    the print: a Gesetz often has its 2. and 3. Beratung on one day. DIP names the page
    of each; one before its Beratung or after the sitting is a typing error. That
    decision follows the one DIP lists before it, or stands where the Beratung begins."""
    conn.execute(
        "CREATE TABLE proceeding_overview (wahlperiode INTEGER, proceeding_type TEXT NOT NULL, title TEXT, status TEXT, status_as_of TEXT, "
        "initiators TEXT, documents TEXT, last_decision_date TEXT, last_decisions TEXT, roll_call_votes TEXT, "
        "proceeding_id TEXT PRIMARY KEY NOT NULL REFERENCES proceedings(id))"
    )
    documents: dict[str, list[str]] = {}
    for proceeding_id, proceeding_type, number, issuer, document_type in conn.execute(
            "SELECT p.id, p.proceeding_type, d.document_number, d.herausgeber, d.document_type FROM proceeding_documents l "
            "JOIN proceedings p ON p.id = l.proceeding_id JOIN documents d ON d.id = l.document_id "
            "ORDER BY d.herausgeber != 'BT', d.date, d.document_number"):
        if document_type in MOTION_DOCUMENT_TYPES.get(proceeding_type, ()):
            documents.setdefault(proceeding_id, []).append(number if issuer == "BT" else f"{number} ({issuer})")
    decisions: dict[str, tuple[str, list[str]]] = {}
    for proceeding_id, day, position_type, tenor, vote_method in conn.execute(
            "WITH sitting AS (SELECT protocol_id, MAX(CAST(page_end AS INTEGER)) AS last_page FROM proceeding_positions GROUP BY protocol_id), "
            "decision AS (SELECT pp.proceeding_id, p.date, pp.position_type, d.tenor, d.vote_method, pp.id, d.rank, "
            "CAST(pp.page_start AS INTEGER) AS begins, COALESCE(pp.page_start_quadrant, '') AS begins_quadrant, "
            "CAST(d.page AS INTEGER) AS page, LTRIM(d.page, '0123456789') AS quadrant, sitting.last_page FROM position_decisions d "
            "JOIN proceeding_positions pp ON pp.id = d.proceeding_position_id JOIN protocols p ON p.id = pp.protocol_id "
            "JOIN sitting ON sitting.protocol_id = pp.protocol_id WHERE d.tenor IS NOT NULL), "
            "checked AS (SELECT *, COALESCE((page, quadrant) >= (begins, begins_quadrant) AND page <= last_page, 0) AS plausible FROM decision), "
            "placed AS (SELECT *, MAX(IIF(plausible, rank, NULL)) OVER (PARTITION BY id ORDER BY rank) AS place_rank FROM checked) "
            "SELECT d.proceeding_id, d.date, d.position_type, d.tenor, d.vote_method FROM placed d "
            "LEFT JOIN placed place ON place.id = d.id AND place.rank = d.place_rank "
            "ORDER BY d.date, COALESCE(place.page, d.begins), COALESCE(place.quadrant, d.begins_quadrant), d.position_type, d.id, d.rank"):
        if decisions.get(proceeding_id, ("",))[0] != day:
            decisions[proceeding_id] = (day, [])
        decisions[proceeding_id][1].append(f"{position_type}: {tenor}" + (f" ({vote_method})" if vote_method else ""))
    votes: dict[str, list[str]] = {}
    for proceeding_id, vote_id in conn.execute(
            "SELECT vp.proceeding_id, v.id FROM vote_proceedings vp JOIN votes v ON v.id = vp.vote_id ORDER BY v.date, CAST(v.id AS INTEGER), v.id"):
        votes.setdefault(proceeding_id, []).append(vote_id)
    rows = []
    for proceeding_id, wahlperiode, proceeding_type, title, status, status_as_of, initiators in conn.execute(
            f"SELECT id, wahlperiode, proceeding_type, title, status, status_as_of, initiators_json FROM proceedings "
            f"WHERE proceeding_type IN ({', '.join('?' * len(MOTION_DOCUMENT_TYPES))}) "
            "ORDER BY wahlperiode IS NULL, wahlperiode, CAST(id AS INTEGER), id", tuple(MOTION_DOCUMENT_TYPES)):
        day, tenors = decisions.get(proceeding_id, (None, []))
        rows.append((
            wahlperiode, proceeding_type, title, status, status_as_of, "; ".join(json.loads(initiators or "[]")) or None,
            "; ".join(documents.get(proceeding_id, ())) or None, day, "; ".join(tenors) or None,
            " ".join(votes.get(proceeding_id, ())) or None, proceeding_id,
        ))
    conn.executemany(f"INSERT INTO proceeding_overview VALUES ({', '.join('?' * 11)})", rows)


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
        f"SELECT substr(p.date, 1, 4), s.fraktion, p.document_number, s.text FROM {reden.REDEN_SQL} JOIN protocols p ON p.id = s.protocol_id"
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
        stored_reden = sum(v[0] for (y, _f), v in stored.items() if y == year)
        words = sum(v[1] for (y, _f), v in stored.items() if y == year)
        held = sum(v[0] for (y, _f), v in withheld.items() if y == year)
        held_words = sum(v[1] for (y, _f), v in withheld.items() if y == year)
        by_year.append({"year": year, "sittings": sittings_by_year[year], "reden_stored": stored_reden, "reden_withheld": held,
                        "words_stored": words, "words_withheld": held_words, "share": data_manifest.share_percent(held_words, words)})
    by_fraktion = [
        {"year": year, "fraktion": label, "reden_withheld": cell[0], "words_withheld": cell[1],
         "words_stored": stored.get((year, label), [0, 0])[1], "share": data_manifest.share_percent(cell[1], stored.get((year, label), [0, 0])[1])}
        for (year, label), cell in sorted(withheld.items())
    ]
    by_sitting = [
        {**row, "words_stored": stored_by_protocol.get(number, 0), "share": data_manifest.share_percent(row["words_withheld"], stored_by_protocol.get(number, 0))}
        for number, row in sorted(sittings.items(), key=lambda item: document_number_order(item[0]))
    ]
    all_sittings = [
        {"document_number": number, "protocol_id": protocol_id, "date": date_text, "words_stored": stored_by_protocol.get(number, 0),
         "words_withheld": sittings[number]["words_withheld"] if number in sittings else 0}
        for number, protocol_id, date_text in conn.execute("SELECT document_number, id, date FROM protocols ORDER BY id")
    ]
    units.sort(key=lambda unit: (document_number_order(unit["document_number"]), unit["rede_id"]))
    # Erased Beiträge (ADR 0007): listed by key for the release, in no share (a
    # Beitrag is no Rede, and the share is of Reden's own words).
    has_erased = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'withheld_contributions'").fetchone()
    beitraege = sorted(
        ({"document_number": number, "rede_id": rede_id, "reason": reason} for number, rede_id, reason in conn.execute(
            "SELECT p.document_number, w.rede_id, w.reason FROM withheld_contributions w JOIN protocols p ON p.id = w.protocol_id"
        )) if has_erased else (),
        key=lambda unit: (document_number_order(unit["document_number"]), unit["rede_id"]))
    return {"by_year": by_year, "by_fraktion": by_fraktion, "by_sitting": by_sitting, "sittings": all_sittings, "units": units,
            "unit_count": len(units), "unit_rede_count": sum(unit["would_be"] in dip.WOULD_BE_REDE for unit in units),
            "beitraege": beitraege,
            "nested_reden": [{"document_number": turn["document_number"], "rede_id": turn["rede_id"], "marker": turn["marker"]}
                             for turn in (nested_reden(conn) if has_table else [])]}


def _cut_by_zusammenschluss(conn: sqlite3.Connection, by_wahlperiode: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The stored Reden and those DIP lists after a cut, per Wahlperiode and
    Zusammenschluss, for every Wahlperiode with a cut file. DIP prints "MdB"
    beside a speaker without an office: that Rede counts for the Zusammenschluss
    the person belonged to on the day (``mdb_zugehoerigkeiten``), or, where the
    person has no row there, for the Fraktion DIP prints. Every other Rede was
    given in an office and counts for none, as in ``speech_overview``.
    ``reden_missing`` is None where DIP has indexed no cut sitting of the
    Wahlperiode, and ``missing_percent`` where its count is a floor or unknown."""
    wahlperioden = [cell["wp"] for cell in by_wahlperiode]
    unknown = {cell["wp"] for cell in by_wahlperiode if cell["unindexed"] == cell["sittings"]}
    inexact = {cell["wp"] for cell in by_wahlperiode if cell["unindexed"] or cell["unplaced_reden"]}
    stored = Counter({(str(wp), group): int(count) for wp, group, count in conn.execute(
        "SELECT wahlperiode, zusammenschluss, COUNT(*) FROM speech_overview GROUP BY 1, 2")})
    missing: Counter[tuple[str, str | None]] = Counter()
    for number, day, speaker, belonged in conn.execute(
        "SELECT p.document_number, p.date, u.speaker, "
        "(SELECT pa.name FROM mps m JOIN person_overview o ON o.person_id = m.person_id "
        " JOIN mdb_zugehoerigkeiten z ON z.mdb_id = o.mdb_id AND z.wahlperiode = " + data_recipes.wahlperiode_sql("p") +
        "  AND z.valid_from <= p.date AND (z.valid_until IS NULL OR p.date < z.valid_until) "
        " JOIN parties pa ON pa.id = z.party_id WHERE m.id = u.mp_id) "
        "FROM unprinted_contributions u JOIN protocols p ON p.id = u.protocol_id WHERE u.kind = 'rede'"
    ):
        _name, is_mdb, printed = speaker.partition(", MdB, ")
        group = (belonged or derive.speech_zusammenschluss({"fraktion": printed}, {"dokumentnummer": number, "datum": day})) if is_mdb else None
        missing[protocol_wahlperiode(number), group] += 1
    keys = [key for key in {**stored, **missing} if key[0] in wahlperioden]
    keys.sort(key=lambda key: (wahlperioden.index(key[0]), key[1] is None, -stored[key] - missing[key], key[1] or ""))
    return [{"wp": wp, "zusammenschluss": group, "reden_stored": stored[wp, group],
             "reden_missing": None if wp in unknown else missing[wp, group],
             "missing_percent": None if wp in inexact else round(100 * missing[wp, group] / (stored[wp, group] + missing[wp, group]), 1)}
            for wp, group in keys]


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
        key=lambda row: document_number_order(row["document_number"]))
    by_wp: dict[str, dict[str, Any]] = {}
    for row in by_sitting:
        wp = protocol_wahlperiode(row["document_number"])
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
    return {"by_wahlperiode": by_wahlperiode, "by_sitting": by_sitting,
            "by_zusammenschluss": _cut_by_zusammenschluss(conn, by_wahlperiode)}


def coded_columns(dictionary: dict[str, Any], tables: list[dict[str, Any]]) -> set[tuple[str, str]]:
    """The (table, column) pairs that hold codes: the dictionary's ``unit`` calls
    the values codes, or the table's schema holds the column to a list of texts
    (``CHECK (action IN ('drop', 'flag'))``). The manifest lists the codes each
    holds, so a release can name a code the one before did not have
    (``release_changes.code_changes``). A check that lets NULL through first
    (``CHECK (x IS NULL OR x IN ('…'))``) is not recognised: the unit of such a
    column has to say that it holds codes, as that of
    ``withheld_turns.would_be``, the only one, does."""
    named = {(table, column) for table, entry in dictionary.items() for column, definition in entry["columns"].items()
             if "code" in definition["unit"].lower()}
    return named | {(table["name"], column) for table in tables for column in re.findall(r"\(\s*(\w+) IN \(\s*'", table["sql"] or "")}


def _held_codes(conn: sqlite3.Connection, table: str, columns: list[str]) -> dict[str, list[str]]:
    """The codes each of a table's coded columns holds, in order, read in one
    scan of the table; NULL and '' are no code."""
    if not columns:
        return {}
    rows = conn.execute(f"SELECT DISTINCT {', '.join(map(sqlite_identifier, columns))} FROM {sqlite_identifier(table)}").fetchall()
    return {column: sorted({str(row[index]) for row in rows if row[index] not in (None, "")}) for index, column in enumerate(columns)}


# Each column's DATA.md licence layer must fit the source tag datenstand.json
# ships for it, so the two files never give one column different terms.
def _check_license_layers(dictionary: dict[str, Any]) -> None:
    for table, entry in dictionary.items():
        for column, meta in entry["columns"].items():
            source = column_source(table, column)
            if source not in LICENSE_LAYER_SOURCES[meta["layer"]]:
                raise RuntimeError(
                    f"export: data dictionary licence layer {meta['layer']} for {table}.{column} "
                    f"contradicts its manifest source tag {source}"
                )


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\r\n", "<br>").replace("\r", "<br>").replace("\n", "<br>")


# A line that opens another block than a paragraph: a quote, list item, table
# row, HTML or a rule. An indented line may belong to a list item or be code.
_NO_PARAGRAPH_RE = re.compile(r"\s|[>|<]|[-+*](?:\s|$)|\d{1,9}[.)](?:\s|$)|([-*_])(?:\s*\1){2,}\s*$")


# An embedded document's headings move down one level so they nest under the
# codebook's sections and DATA.md keeps a single H1. A heading written with an
# underline (setext) becomes one with "#". Lines inside a fenced code block are
# code, not headings, and stay as written.
def _demote_headings(text: str) -> str:
    lines, fence = [], None
    start = None  # where the paragraph begins that an underline would turn into a heading
    fresh = True  # whether a paragraph can begin here: after a blank line, a heading or a fence
    for line in text.rstrip().split("\n"):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)", line)
        # A closing marker is bare; an opening one may name a language.
        if marker and (fence is None or marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip()):
            fence, start, fresh = None if fence else marker.group(1), None, True
        elif fence is None:
            underline = re.fullmatch(r" {0,3}(=+|-+)\s*", line)
            if underline and start is not None:
                title = " ".join(part.strip() for part in lines[start:])
                lines[start:] = [f"{'##' if underline[1][0] == '=' else '###'} {title}"]
                start, fresh = None, True
                continue
            heading = re.match(r"#{1,6}(?:\s|$)", line)
            if not line.strip() or heading:
                start, fresh = None, True
            elif _NO_PARAGRAPH_RE.match(line) and (start is None or line[0] != " "):
                start, fresh = None, False
            elif start is None and fresh:
                start = len(lines)
            line = re.sub(r"^(#{1,5}) ", r"#\1 ", line)
        lines.append(line)
    return "\n".join(lines)


# DATA.md quotes LICENSE-DATA.md from its first "## " heading on; the file's
# own preamble, which says what the file is, stays out.
def _license_notice(text: str) -> str:
    start = re.search(r"^## ", text, flags=re.MULTILINE)
    if start is None:
        raise RuntimeError(f"export: {data_manifest.CODEBOOK_INPUT_FILES['license']} has no \"## \" section to embed in DATA.md")
    return _demote_headings(text[start.start():])


def citation_repository_url(citation: str) -> str:
    """The `repository-code` of CITATION.cff: the repository whose releases hold the data."""
    match = re.search(r'^repository-code:\s*"?(https://[^"\s]+?)/?"?\s*$', citation, flags=re.MULTILINE)
    if match is None:
        raise RuntimeError(f"export: {data_manifest.CODEBOOK_INPUT_FILES['citation']} has no https:// repository-code, which DATA.md names for a release")
    return match[1]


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
        return "keiner; es gelten die geschichteten Quellenbedingungen unter „Quellen, Bedingungen und Transformationen“."
    return line if line.endswith(".") else line + "."


def _codebook_files(manifest: dict[str, Any]) -> list[str]:
    """The last section: file format, every file with its hash, the inputs and the build."""
    lines = [
        "## Dateien und Verwendung", "",
        f"Alle folgenden Dateien gehören zu dieser Generation. `datenstand.json` liegt {'eine Ebene darüber' if manifest['tag'] == 'local' else 'im Release neben ihnen'} und enthält auch den SHA-256 von `DATA.md`. Das Codebook enthält keinen eigenen Hash.",
        "SQLite ist maßgeblich: CSV bildet NULL und die leere Zeichenfolge beide als leeres Feld ab. UTF-8, Kopfzeile, Komma als Trennzeichen, minimale Anführungszeichen, LF als Zeilenende. Text einschließlich Zeilenumbrüchen und führender Formelzeichen bleibt unverändert; Tabellenkalkulationen als Text importieren: beim bloßen Öffnen per Doppelklick wertet eine Tabellenkalkulation Zellen, die mit `=`, `+`, `-` oder `@` beginnen, als Formel aus (etwa DIP-Titel, die mit „- “ beginnen), und die Dateien entschärfen solchen Quelltext nicht. Ein Zeichen, das sich nicht als UTF-8 kodieren lässt (ein einzelnes Surrogat aus der Quelle), steht in der CSV als „?“; die Datei verzeichnet dann im Manifest `replacements` > 0.", "",
        "| Datei | Art | Zeilen | Bytes | SHA-256 |", "| --- | --- | ---: | ---: | --- |",
    ]
    for file in manifest["files"]:
        lines.append(f"| [{file['name']}]({file['name']}) | {file['kind']} | {file.get('rows', '—')} | {file['bytes']} | `{file['sha256']}` |")
    lines += ["", "### Eingaben", "", "Die mit diesem Build gelesenen Dateien sind durch ihre Bytes identifiziert:", ""]
    for path, digest in manifest["codebook_inputs"].items():
        lines.append(f"- `{path}`: `{digest}`")
    return lines + [
        "", "### Build dieses Exports", "",
        "Erzeugungszeitpunkt: `generated_at` in `datenstand.json`.",
        f"Build-Revision und Quellenrevision der beigefügten Methoden: `{_export_revision(manifest)}` ({data_manifest.REVISION_SUFFIX_NOTE}).",
        f"Exportformat: {manifest['export_format']}; Store-Schema: {manifest['store_schema']}; Schlüsselversion: {manifest['key_version']}.",
        f"Generation: `{manifest['generation']}`; Eingabehash: `{manifest['inputs_hash']}`; Quell-SHA-256: `{manifest['source_sha256']}`; Schema-SHA-256: `{manifest['schema_hash']}`.",
        f"Lizenzhinweis (der Kurzstring aus `LICENSE-DATA.md`, sofern `--data-license` oder `$OPEN_PARLAMENT_DATA_LICENSE` keinen anderen setzt): {_license_line_text(manifest['license'])}",
    ]


def _codebook_coverage(coverage: dict[str, Any]) -> list[str]:
    known = coverage["catalog_count"] is not None
    expected = (
        "Wie viele Sitzungen DIP je Wahlperiode nennt, führt die Tabelle `sittings`; Erwerbsvollständigkeit je Wahlperiode: **unbekannt**."
        if known else "Erwartete Sitzungszahlen und Erwerbsvollständigkeit je Wahlperiode: **unbekannt**."
    )
    lines = ["", "## Gespeicherte Abdeckung je Wahlperiode", "",
             f"Beobachtungen aus genau dieser SQLite-Datei; keine Erwerbs- oder Vollständigkeitsbescheinigung. Wahlperiode aus der Protokollnummer, nicht aus dem Datum. Nicht zuordenbare Datensätze stehen unter unbekannt. {expected} Wie der Abruf jeder gespeicherten Sitzung endete und was ihr fehlt, sagt `protocol_acquisition`: Ohne gespeicherte Stimmen gab es laut bundestag.de nur dann keine namentliche Abstimmung, wenn dort für `votes` kein `gap` steht.", ""]
    if coverage["wahlperioden"]:
        lines += ["| WP | Sitzungen | Von | Bis | TOPs | Reden | Weitere Beiträge | Abstimmungen | Stimmen |",
                  "| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
        for row in coverage["wahlperioden"]:
            lines.append("| " + " | ".join(str(row[key]) if row[key] is not None else "unbekannt" for key in ("wp", "sittings", "date_from", "date_to", *data_manifest.COVERAGE_COUNT_TABLES)) + " |")
    else:
        lines.append("Leerer Datenbestand: keine gespeicherten Sitzungen oder zuordenbaren Datensätze.")
    bausteine = "; ".join(f"{data_manifest.BAUSTEINE_LABELS[key]} {value}" for key, value in coverage["bausteine"].items()) or "keine"
    lines += ["", f"Separater Build-Kontext (nicht WP-Abdeckung): Katalog {coverage['catalog_count'] if known else 'unbekannt'}, Dossiers {coverage['dossier_count']}; Bausteine: {_md_cell(bausteine)}.",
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


def _codebook_cut_groups(cut: Mapping[str, Any]) -> list[str]:
    """What the cut files leave out per Zusammenschluss, for the Wahlperioden
    whose count is exact: a share needs one."""
    exact = [row["wp"] for row in cut["by_wahlperiode"] if not row["unindexed"] and not row["unplaced_reden"]]
    if not exact:
        return []
    lines = ["", "Wie viele Reden je Fraktion oder Gruppe fehlen, für jede Wahlperiode, deren Zahl feststeht. „Fehlt“ ist der "
             "Anteil der nicht gedruckten an den gespeicherten und nicht gedruckten Reden zusammen, „Anteil“ der Anteil der "
             "Zeile an allen Reden der Wahlperiode, erst nur mit den gespeicherten, dann mit den fehlenden. Eine fehlende Rede, "
             "bei der DIP „MdB“ nennt, zählt für die Fraktion oder Gruppe, der die Person an dem Tag angehörte "
             "(`mdb_zugehoerigkeiten`), sonst für die, die DIP nennt. Jede andere fehlende Rede wurde in einem Amt gehalten und "
             "steht wie die gespeicherten Reden in einer `sprechrolle` in der Zeile „Sprechrolle oder ohne Angabe“.", "",
             "| WP | Fraktion oder Gruppe | Reden gespeichert | nicht gedruckt | fehlt | Anteil gespeichert | Anteil mit den fehlenden |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for wp in exact:
        rows = [row for row in cut["by_zusammenschluss"] if row["wp"] == wp]
        stored, missing = sum(row["reden_stored"] for row in rows), sum(row["reden_missing"] for row in rows)
        for name, have, lack in [*((row["zusammenschluss"] or "Sprechrolle oder ohne Angabe", row["reden_stored"], row["reden_missing"])
                                   for row in rows), ("alle Reden", stored, missing)]:
            lines.append(f"| {wp} | {_md_cell(name)} | {have} | {lack} | {data_recipes.share_de(lack, have + lack)} | "
                         f"{data_recipes.share_de(have, stored)} | {data_recipes.share_de(have + lack, stored + missing)} |")
    return lines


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
    lines += _codebook_cut_groups(cut)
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
    return (f"{ATTRIBUTION_NAME}, {data_manifest.export_label(manifest)}, Revision {_export_revision(manifest)}, Generation {manifest['generation']}, "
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
    path = data_manifest.CODEBOOK_INPUT_FILES["license"]
    return ["## Quellen, Bedingungen und Transformationen", "",
            f"Lizenz- und Transformationshinweis aus `{path}` dieser Build-Eingabe (ADR `docs/adr/0003-licences-and-impressum.md`), wörtlich ab seinem ersten Abschnitt („Short string“), Überschriften eine Ebene tiefer; der Kurzstring ist deutsch, die übrigen Abschnitte sind englisch. Die vollständige Datei liegt diesem Export als `{data_manifest.LICENSE_FILE_NAME}` bei:", "",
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

#: The sources of the links a corrected source error (docs/source-errors.md) or a changed rule
#: made in old sittings, each with the reason DATA.md gives for them.
VOTE_LINK_CAUSES = {
    "source-errors E23": "Als der Parser die Überschriften las, die einige Protokolle an ungewöhnlicher Stelle drucken",
    "source-errors E24": "Als die Drucksachennummer einer Abstimmung berichtigt war, die bundestag.de mit doppelter Wahlperiode druckt",
    "source-errors E25": "Als der Parser Abschnitte teilte, in denen die XML mehrere Debatten unter einem Tagesordnungspunkt führt",
    "sheet 2026-12-31": "Als die Regel einen Antrag auch dem Tagesordnungspunkt zuordnete, unter dem laut DIP zu ihm gesprochen wurde",
}


def vote_link_review_paragraph(entries: list[reviewed_vote_links.Entry]) -> str:
    """The figures of the vote-link review as DATA.md states them: the sample
    reviewed from the sheet, its verdicts, the patterns the rule handles, the
    links the rule change added, those a corrected source error or a
    changed rule added (``VOTE_LINK_CAUSES``), those reviewed for sittings added later and
    those reviewed for the printed Drucksachen, all counted from the entries."""
    sheet = [entry for entry in entries if entry.source == VOTE_LINK_SAMPLE_SOURCE]
    printed = [entry for entry in entries if entry.source == VOTE_LINK_PRINTED_SOURCE]
    later = [entry for entry in entries if entry.source.startswith("sheet ")
             and entry.source not in (VOTE_LINK_SAMPLE_SOURCE, VOTE_LINK_PRINTED_SOURCE, *VOTE_LINK_CAUSES)]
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
    for source, reason in VOTE_LINK_CAUSES.items():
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
        raise RuntimeError(f"export: {data_manifest.CODEBOOK_INPUT_FILES['methods']} must hold the line {VOTE_LINK_REVIEW_MARKER} once")
    try:
        entries = reviewed_vote_links.parse(vote_links_text, data_manifest.CODEBOOK_INPUT_FILES["vote_links"])
    except reviewed_vote_links.ReviewedVoteLinksError as exc:
        raise RuntimeError(f"export: {exc}") from exc
    return methods.replace(VOTE_LINK_REVIEW_MARKER, vote_link_review_paragraph(entries))


def _cut_share(coverage: Mapping[str, Any], wp: str, language: str) -> str:
    """The share of the Reden of a Wahlperiode that cut files leave out, for a
    guide; in words where the export holds no Rede of it or DIP's count is not
    exact."""
    cut = coverage["cut_protocols"]
    if not any(row["wp"] == wp and row["speeches"] for row in coverage["wahlperioden"]):
        return "kein Wert, weil der Datensatz keine enthält" if language == "de" else "no figure, because the dataset holds none"
    if any(row["wp"] == wp and (row["unindexed"] or row["unplaced_reden"]) for row in cut["by_wahlperiode"]):
        return "noch nicht bekannt" if language == "de" else "not yet known"
    groups = [row for row in cut["by_zusammenschluss"] if row["wp"] == wp]
    if not groups:
        return "0 %" if language == "de" else "0%"
    missing = sum(row["reden_missing"] for row in groups)
    share = data_recipes.share_de(missing, missing + sum(row["reden_stored"] for row in groups))
    return f"{share}, je Fraktion verschieden hoch" if language == "de" else f"{data_recipes.percent_en(share)}, different for each group"


def _guide_values(manifest: dict[str, Any], language: str) -> dict[str, Any]:
    """What the markers of a start guide stand for (docs/start-guide.*.md)."""
    protocols, cut = manifest["protocols"], manifest["coverage"]["cut_protocols"]["by_wahlperiode"]
    roll_call_share = data_recipes.share_de(data_recipes.ROLL_CALL_SHARE["roll_calls"], data_recipes.ROLL_CALL_SHARE["decisions"])
    sqlite_file = manifest["files"][0]
    unpacked = data_manifest.format_size_de(sqlite_file["unpacked_bytes"])
    # The citation holds German words only; in English the same facts read in English.
    citation = export_citation(manifest) if language == "de" else (
        f"{ATTRIBUTION_NAME}, {'local export' if manifest['tag'] == 'local' else 'release ' + manifest['tag']}, "
        f"revision {manifest.get('commit') or 'unknown'}, generation {manifest['generation']}, last sitting stored {protocols['to'] or 'unknown'}")
    return {
        "tag": manifest["tag"], "sqlite": sqlite_file["name"], "unpacked_name": sqlite_file["name"].removesuffix(".gz"),
        "unpacked": unpacked if language == "de" else unpacked.replace(",", "."), "citation": citation,
        "sittings": protocols["count"], "from": protocols["from"] or "–", "to": protocols["to"] or "–",
        "speeches": next(table["rows"] for table in manifest["tables"] if table["name"] == "speeches"),
        "votes": manifest["votes"]["count"], "recipes": len(manifest["recipes"]),
        "cut_sittings": sum(row["sittings"] for row in cut),
        "cut_sittings_21": sum(row["sittings"] for row in cut if row["wp"] == "21"),
        "cut_share_21": _cut_share(manifest["coverage"], "21", language),
        "roll_calls": data_recipes.ROLL_CALL_SHARE["roll_calls"], "decisions": data_recipes.ROLL_CALL_SHARE["decisions"],
        "roll_call_percent": roll_call_share if language == "de" else data_recipes.percent_en(roll_call_share),
        "roll_call_day": data_recipes.ROLL_CALL_SHARE["day"] if language == "de" else "-".join(reversed(data_recipes.ROLL_CALL_SHARE["day"].split("."))),
        "cut_missing": _guide_cut_missing(cut, language),
    }


def _guide_cut_missing(cut: list[dict[str, Any]], language: str) -> str:
    """What DIP lists after the cuts, in one sentence: a floor or unknown in the
    cases where ``_codebook_cut`` says „mindestens“ or „offen“."""
    unindexed = sum(row["unindexed"] for row in cut)
    if cut and unindexed == sum(row["sittings"] for row in cut):
        return ("DIP hat diese Sitzungen noch nicht erfasst; wie viele Reden hier fehlen, ist nicht bekannt."
                if language == "de" else
                "DIP has not indexed these sittings yet; how many speeches are missing here is not known.")

    def count(key: str, floor: bool) -> str:
        found = start_guide.number(sum(row[key] for row in cut), language)
        return f"{'mindestens' if language == 'de' else 'at least'} {found}" if floor else found

    reden = count("reden", bool(unindexed or any(row["unplaced_reden"] for row in cut)))
    written = count("zu_protokoll", bool(unindexed))
    return (f"DIP nennt dort {reden} Reden und {written} zu Protokoll gegebene Reden, die hier fehlen."
            if language == "de" else
            f"DIP lists {reden} speeches and {written} speeches submitted in writing there that are missing here.")


def _render_guides(manifest: dict[str, Any], inputs: CodebookInputs, snapshot_path: Path) -> dict[str, str]:
    """The start guides by file name, their queries run on the exported tables.
    Raises RuntimeError when the languages hold different queries."""
    guides = {}
    if len({tuple(start_guide.queries(getattr(inputs, field))) for _, field, _ in data_manifest.GUIDE_FILES}) > 1:
        raise RuntimeError("export: the start guides do not hold the same queries: "
                           + ", ".join(data_manifest.CODEBOOK_INPUT_FILES[field] for _, field, _ in data_manifest.GUIDE_FILES))
    conn = sqlite_open.open_readonly(snapshot_path)
    try:
        for name, field, language in data_manifest.GUIDE_FILES:
            try:
                guides[name] = start_guide.render(getattr(inputs, field), language, _guide_values(manifest, language), conn)
            except RuntimeError as exc:
                raise RuntimeError(f"export: {name} ({data_manifest.CODEBOOK_INPUT_FILES[field]}): {exc}") from exc
    finally:
        conn.close()
    return guides


def _heading_anchor(title: str) -> str:
    """The anchor GitHub and most Markdown viewers give a heading."""
    return re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")


def _codebook_opening(manifest: dict[str, Any], guide: str, body: str) -> str:
    """What a reader meets first: which export this is, what DATA.md holds and
    the German start guide. ``body`` is the rest, whose sections the list names."""
    guide_title, _, guide_text = guide.partition("\n")
    start = f"## {guide_title.lstrip('# ')}\n{_demote_headings(guide_text)}"
    titles = re.findall(r"^## (.+)$", _without_fences(f"{start}\n{body}"), flags=re.MULTILINE)
    return "\n".join([
        "# DATA — Datenwörterbuch dieses Exports", "",
        f"Export: {data_manifest.export_label(manifest)}; letzte gespeicherte Sitzung: {_latest_sitting(manifest)}. "
        "Dateiliste, Prüfsummen und Build stehen am Ende unter „Dateien und Verwendung“.", "",
        *(f"- [{title}](#{_heading_anchor(title)})" for title in titles), "", start, ""])


def _without_fences(text: str) -> str:
    return re.sub(r"^```.*?^```$", "", text, flags=re.MULTILINE | re.DOTALL)


def _render_codebook(manifest: dict[str, Any], dictionary: dict[str, Any], inputs: CodebookInputs, guide: str) -> str:
    body = "\n".join([
        *_codebook_coverage(manifest["coverage"]),
        *_codebook_recipes(manifest),
        *_codebook_tables(manifest["tables"], dictionary),
        _demote_headings(_methods_with_vote_link_review(inputs.methods, inputs.vote_links)), "",
        *_codebook_sources_and_citation(manifest, inputs.license, inputs.citation),
        *_codebook_files(manifest),
    ])
    return _codebook_opening(manifest, guide, body) + body + "\n"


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
    recipes: tuple[dict[str, Any], ...] = data_recipes.RECIPES,
    readiness: dict[str, str] | None = None,
    tag: str = "local",
    license_text: str = "",
    issues_url: str | None = None,
    commit: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    # The tag ends every file name of the generation.
    if not data_manifest.EXPORT_FILE_NAME_RE.fullmatch(tag):
        raise RuntimeError(f"export: tag {tag!r} cannot be part of a file name")
    # A release cites its revision, so it must be one anyone can check out: a
    # bare commit id, and the authored inputs (untracked files do not move the
    # revision) tracked and equal to that commit.
    if tag != "local":
        if not build_revision.is_release_revision(commit):
            unwatched: list[str] = []
            with contextlib.suppress(OSError, subprocess.SubprocessError):  # git itself may be why nobody could say
                unwatched = build_revision.unwatched_files(data_manifest.REPO_ROOT) if commit and "-unverified" in commit else []
            raise RuntimeError(f"export: release {tag} needs a clean, known build revision (got {commit or 'none'})"
                               + (f": {build_revision.unwatched_text(unwatched)}" if unwatched else ""))
        problem = build_revision.authored_inputs_problem(data_manifest.REPO_ROOT, tuple(data_manifest.CODEBOOK_INPUT_FILES.values()))
        if problem:
            raise RuntimeError(f"export: release {tag} needs its authored inputs committed: {problem}")

    try:
        source = open_checked_store(database_path)
    except RuntimeError as exc:
        raise StoreUnfit(str(exc)) from exc
    try:
        try:
            pulse_store.require_current_speech_rules(source)
        except RuntimeError as exc:
            raise StoreUnfit(str(exc)) from exc
        _require_publishable(source)
        # Without the file the seat tables are empty and every Stimme is back under
        # the group its roll-call page lists (E4), while DATA.md describes the correction.
        if tag != "local" and source.execute("SELECT 1 FROM mdb_stammdaten_stand").fetchone() is None:
            raise RuntimeError(
                f"export: release {tag} needs the MdB-Stammdaten, and this store was built without them. Fix: an online build "
                "with --enrich mdb-stammdaten, or restore mdb-stammdaten.* to the store's private directory and run --offline --repersist"
            )
        # A roll-call page that files a member under the wrong group and that the
        # re-filing left alone (derive.refile_vote_members) shows as a Stimme shifted
        # between two groups; DATA.md says those Stimmen are corrected.
        checked = stammdaten.crosscheck(source) if tag != "local" else None
        shifted = sorted({row["vote_id"] for row in checked.disagreements if row["cause"] == "shift_between_groups"}) if checked else []
        if shifted:
            raise RuntimeError(
                f"export: release {tag} holds {len(shifted)} roll-call(s) with Stimmen shifted between groups against the "
                f"MdB-Stammdaten ({', '.join(shifted[:10])}). Fix: read the seat cross-check of the build log and the page of "
                "each vote, and correct the re-filing rule (scripts/derive.py, refile_vote_members)"
            )
        # A build without the DIP lists leaves the type and date of every Drucksache
        # empty that only a protocol names; a later one fills them.
        listed = dip_cache.listed_wahlperioden(exports_dir.parent / dip_cache.BULK_DIRNAME, complete=True)  # both in OUTPUT_DIR/data
        stored = {int(period) for (number,) in source.execute("SELECT document_number FROM protocols")
                  if (period := protocol_wahlperiode(number)).isdigit()}
        unlisted = sorted((stored & set(pulse_store.untyped_documents(source))) - listed)
        if tag != "local" and unlisted:
            output_dir = exports_dir.parent.parent
            site = f"--output-dir {shlex.quote(str(output_dir))}"
            store = "" if database_path == output_dir / sqlite_open.STORE_RELATIVE else f" --database-path {shlex.quote(str(database_path))}"
            prefetches = ", ".join(f"`python3 scripts/prefetch_dip_bulk.py {site} --wahlperiode {period} --drucksachen --overlap-only`" for period in unlisted)
            raise RuntimeError(
                f"export: release {tag} needs the DIP lists of WP {', '.join(map(str, unlisted))}, and this store has Drucksachen of them without "
                f"a type. Fix: run {prefetches} until each is complete (if its counts no longer add up, delete the Wahlperiode's folder in "
                f"{exports_dir.parent / dip_cache.BULK_DIRNAME} first), then `python3 scripts/build_site.py {site}{store} --offline --repersist`"
            )
    finally:
        source.close()
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise RuntimeError(
            f"data export needs SQLite 3.35+ (found {sqlite3.sqlite_version}); "
            "upgrade Python or run the export on another machine"
        )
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
        # What is wrong with these files alone fails here, not after the long
        # copy of the store.
        _parse_data_dictionary(codebook.dictionary)
        _license_notice(codebook.license)
        recipes_hash = _recipes_hash(recipes)
        inputs_hash_at = functools.partial(
            _inputs_hash,
            source_sha256=source_sha256,
            recipes_hash=recipes_hash,
            export_format=data_manifest.EXPORT_FORMAT,
            tag=tag,
            license_text=license_text,
            issues_url=issues_url,
            readiness=readiness,
            codebook_sha256=codebook.sha256,
        )
        inputs_hash = inputs_hash_at(commit=commit)

        if not force and _manifest_reusable(previous, exports_dir, inputs_hash=inputs_hash, recipes=recipes):
            print("export: reused data/exports (unchanged)", file=sys.stderr)
            return previous  # type: ignore[return-value]

        # Only the revision moved: the data files stay as they are. Every one is
        # hashed first, for the new manifest vouches for them.
        restated = previous if not force and previous is not None and _manifest_reusable(
            previous, exports_dir, inputs_hash=inputs_hash_at(commit=previous.get("commit")), recipes=recipes, hashed_kinds=None) else None
        if previous is not None and restated is None:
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
            if restated is not None:
                try:
                    manifest = _restate_revision(
                        restated,
                        folder=exports_dir / restated["generation"],
                        gen_dir=gen_dir,
                        scratch_dir=scratch,
                        commit=commit,
                        source_stat=stat,
                        inputs_hash=inputs_hash,
                        generation=generation,
                        codebook=codebook,
                    )
                # validate_manifest does not know every value the texts print, so
                # a damaged datenstand.json can fail here; the full export heals it.
                except (LookupError, TypeError, AttributeError, ValueError, RuntimeError) as exc:
                    print(f"export: datenstand.json does not give the texts ({type(exc).__name__}: {exc}), re-exporting", file=sys.stderr)
                    restated = None
                    shutil.rmtree(gen_dir)
                    gen_dir.mkdir()
            if restated is None:
                manifest = _run_export(
                    database_path=database_path,
                    gen_dir=gen_dir,
                    scratch_dir=scratch,
                    recipes=recipes,
                    readiness=readiness,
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
            data_manifest.validate_manifest(manifest, "new export", subject="the export's new datenstand.json", recipes=recipes)
            manifest_tmp_path = scratch / data_manifest.MANIFEST_NAME
            manifest_tmp_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            # A forced re-export of unchanged inputs names the published
            # generation again: set it aside for the two renames, not for the
            # whole export.
            if published.exists():
                published.replace(aside)
            gen_dir.replace(published)
            swapped = True
            manifest_tmp_path.replace(exports_dir / data_manifest.MANIFEST_NAME)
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
        if restated is not None:
            print(f"export: data files kept, DATA.md and the start guides written for revision {commit or 'none'} in {elapsed:.1f} s", file=sys.stderr)
            return manifest
        print(
            f"export: distribution copy {data_manifest.format_size_de(sqlite_file['unpacked_bytes'])} -> "
            f"{data_manifest.format_size_de(sqlite_file['bytes'])} gz in {elapsed:.1f} s",
            file=sys.stderr,
        )
        return manifest


def _make_distribution(
    conn: sqlite3.Connection, *, tag: str, license_text: str, source_sha256: str, terms_text: str
) -> tuple[dict[str, Any], list[dict[str, Any]], int | None, str]:
    """Turn a copy of the build store into the tables an export ships. Returns
    what is counted on the way: the withheld and the excluded coverage, the
    number of protocols DIP lists and the hash of the CREATE statements."""
    # The Fakt der Woche tables stay in the build store (Q5,
    # docs/plans/v1-scope-review.md). Child tables first; a store the facts
    # engine never wrote has none. VACUUM INTO below leaves no dropped page.
    for table in reversed(facts.FACTS_TABLES):
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    # Direct exports and older SQLite stores may not have been migrated.
    if "paragraphs_json" in {row["name"] for row in conn.execute("PRAGMA table_info(speeches)")}:
        conn.execute("ALTER TABLE speeches DROP COLUMN paragraphs_json")
    conn.execute(
        "CREATE TABLE mp_canonical (mp_id TEXT PRIMARY KEY NOT NULL REFERENCES mps(id), canonical_id TEXT NOT NULL REFERENCES persons(id), has_page INTEGER NOT NULL, accented_name TEXT)"
    )
    # Read from the copy, not the source: another build may have replaced
    # the store since, and the mapping must match the rows it points at.
    with_page = persons.with_page(conn)
    mp_rows = [
        (mp_id, canonical_id, 1 if canonical_id in with_page else 0)
        for mp_id, canonical_id in sorted(persons.person_of(conn).items())
    ]
    conn.executemany("INSERT INTO mp_canonical(mp_id, canonical_id, has_page) VALUES (?, ?, ?)", mp_rows)
    _write_accented_names(conn)
    # Counted once, for this table and for the manifest.
    withheld_coverage = _withheld_coverage(conn)
    excluded_coverage = site_store.coverage_exclusions(conn)
    catalog_count = site_store.listed_protocols(conn)
    _write_sitting_coverage(conn, withheld_coverage.pop("sittings"), excluded_coverage)
    _write_regierungsfraktionen(conn)
    _write_person_overview(conn)
    _write_speech_overview(conn)
    _write_vote_member_overview(conn)
    _write_proceeding_overview(conn)
    _write_terms(conn, terms_text)
    violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise StoreUnfit(f"export: distribution copy has foreign-key violations: {[tuple(row) for row in violations[:3]]}")
    # Only the CREATE statements feed the hash; iter_tables() would also
    # COUNT(*) every table, which the final snapshot pass does once anyway.
    create_statements = sorted(
        str(row[0] or "")
        for row in conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND substr(name, 1, 7) != 'sqlite_'"
        )
    )
    schema_hash = hashlib.sha256("\n".join(create_statements).encode("utf-8")).hexdigest()
    conn.execute(
        "CREATE TABLE datenstand (tag TEXT PRIMARY KEY NOT NULL, export_format INTEGER, license TEXT, schema_hash TEXT, source_sha256 TEXT)"
    )
    conn.execute(
        "INSERT INTO datenstand(tag, export_format, license, schema_hash, source_sha256) VALUES (?, ?, ?, ?, ?)",
        (tag, data_manifest.EXPORT_FORMAT, license_text, schema_hash, source_sha256),
    )
    conn.execute(f"PRAGMA user_version = {int(data_manifest.EXPORT_FORMAT)}")
    return withheld_coverage, excluded_coverage, catalog_count, schema_hash


def _check_dictionary_on_empty_tables(database_path: Path, codebook: CodebookInputs, scratch_dir: Path) -> None:
    """Every refusal of the data dictionary before the store is copied, which
    takes minutes: the store's tables without their rows go through the same
    ``_make_distribution``."""
    path = scratch_dir / "empty.sqlite"
    source_conn, conn = sqlite_open.open_readonly(database_path), sqlite_open.create_database(path)
    try:
        conn.isolation_level = None  # as on the copy: _write_terms opens its own transaction
        conn.row_factory = sqlite3.Row
        for (statement,) in source_conn.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND substr(name, 1, 7) != 'sqlite_'"):
            conn.execute(statement)
        _make_distribution(conn, tag="local", license_text="", source_sha256="", terms_text=codebook.terms)
        _check_license_layers(_load_data_dictionary(codebook.dictionary, iter_tables(conn)))
    finally:
        source_conn.close()
        conn.close()
    path.unlink()


def _require_publishable(conn: sqlite3.Connection) -> None:
    """Refuses a store whose words or counts must not be published. The export
    never runs the store gate, so it reads the gate's own queries: on the store
    before any step that can fail for a reason of its own, because the pages are
    rendered after such a failure, and on the copy it will publish."""
    # An erased unit's words must not ship (ADR 0007).
    erased_text = pulse_store.erased_rows_with_text(conn)
    if erased_text:
        raise StoreUnfit("export: erased units hold text in the build store (ADR 0007): " + "; ".join(erased_text)
                         + ". Rebuild with --offline --repersist; never publish this store.")
    # A stored Rede or Beitrag keeps its text, so an erased unit also among them
    # would ship, and any withheld Rede among them would count (ADR 0005).
    also_counted = pulse_store.erased_beitraege_also_counted(conn)
    if also_counted:
        raise StoreUnfit("export: erased Beiträge are also stored as counted (in speeches or contributions) in the build "
                         "store (ADR 0007): " + "; ".join(also_counted)
                         + ". Rebuild with --offline --repersist; never publish this store.")
    also_counted = pulse_store.withheld_reden_also_counted(conn)
    if also_counted:
        raise StoreUnfit("export: withheld Reden are also stored as counted in the build store (ADR 0005, ADR 0007): "
                         + "; ".join(also_counted) + ". Rebuild with --offline --repersist; never publish this store.")


# The part of export_distribution_data that actually writes bytes, split out
# so the lock/skip-rule/cleanup logic above stays readable.
def _run_export(
    *,
    database_path: Path,
    gen_dir: Path,
    scratch_dir: Path,
    recipes: tuple[dict[str, Any], ...],
    readiness: dict[str, str],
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
    _check_dictionary_on_empty_tables(database_path, codebook, scratch_dir)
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
    try:
        _require_publishable(dist_conn)
    except StoreUnfit:
        dist_conn.close()
        raise

    try:
        withheld_coverage, excluded_coverage, catalog_count, schema_hash = _make_distribution(
            dist_conn, tag=tag, license_text=license_text, source_sha256=source_sha256, terms_text=codebook.terms)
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
        _check_license_layers(dictionary)
        snapshot_conn.create_function(
            "REGEXP", 2, lambda pattern, value: bool(re.search(pattern, value)) if value is not None else False
        )
        synthetic_rede_ids = int(
            snapshot_conn.execute(
                f"SELECT COUNT(*) FROM {reden.REDEN_SQL} WHERE s.rede_id REGEXP '^[0-9]+:[0-9]+:[0-9]+$'"
            ).fetchone()[0]
        )
        # A Rede that rule 5 (6c) split out of the <rede> it was printed in.
        split_rede_ids = int(
            snapshot_conn.execute(
                f"SELECT COUNT(*) FROM {reden.REDEN_SQL} WHERE s.rede_id REGEXP '^[^:]+:[0-9]+$'"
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
        unpacked_sha256 = data_manifest.hash_file(vacuum_path)
        sqlite_name = f"open-parlament-{tag}.sqlite.gz"
        sqlite_path = gen_dir / sqlite_name
        with vacuum_path.open("rb") as source_file, sqlite_path.open("wb") as target_file:
            gz = gzip.GzipFile(filename="", mode="wb", fileobj=target_file, compresslevel=6, mtime=0)
            try:
                shutil.copyfileobj(source_file, gz)
            finally:
                gz.close()
        sqlite_sha256 = data_manifest.hash_file(sqlite_path)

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
            if table["name"] in data_manifest.TABLES_WITHOUT_CSV:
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
                    "sha256": data_manifest.hash_file(csv_path),
                    "id_columns": id_columns,
                    "replacements": replacements,
                }
            )
            print(f"export: {csv_name} {row_count} rows {data_manifest.format_size_de(csv_path.stat().st_size)}", file=sys.stderr)

        coded = coded_columns(dictionary, tables_info)
        codes = {table["name"]: _held_codes(snapshot_conn, table["name"], [
            column["name"] for column in table["columns"] if (table["name"], column["name"]) in coded]) for table in tables_info}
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
                        **({"codes": codes[table["name"]][column["name"]]} if column["name"] in codes[table["name"]] else {}),
                    }
                    for column in table["columns"]
                ],
                "foreign_keys": table["foreign_keys"],
                "stable_keys": [column["name"] for column in sorted(table["columns"], key=lambda col: col["pk"]) if column["pk"]],
            }
            for table in tables_info
        ]

        stammdaten_row = snapshot_conn.execute("SELECT stand, sha256 FROM mdb_stammdaten_stand").fetchone()
        stammdaten_source = {"stand": stammdaten_row["stand"], "sha256": stammdaten_row["sha256"]} if stammdaten_row else None
        cut_coverage = _cut_coverage(snapshot_conn)
        recipe_rows: list[dict[str, Any]] = []
        for recipe in recipes:
            try:
                cursor = snapshot_conn.execute(recipe["sql"])
                columns = [column[0] for column in cursor.description]
                # Before the rows become dicts, where a repeated name would lose a value.
                repeated = [name for name, count in Counter(columns).items() if count > 1]
                if repeated:
                    raise RuntimeError(f"export: recipe {recipe['id']} repeats the column name {repeated[0]!r}; alias it in the recipe SQL")
                rows = [dict(row) for row in cursor.fetchall()]
            except sqlite3.Error as exc:
                raise RuntimeError(f"export: recipe {recipe['id']} failed: {exc}") from exc
            definitions = {column["name"]: column["meaning"] for column in recipe["columns"]}
            missing = set(columns) - definitions.keys()
            if missing:
                raise RuntimeError(f"export: recipe {recipe['id']} missing output definitions: {', '.join(sorted(missing))}")
            unused = definitions.keys() - set(columns)
            if unused:
                raise RuntimeError(f"export: recipe {recipe['id']} defines columns its SQL does not select: {', '.join(sorted(unused))}")
            csv_name = f"recipe-{recipe['id']}-{tag}.csv"
            csv_path = gen_dir / csv_name
            replacements = _write_recipe_csv(csv_path, columns, rows)
            if replacements:
                print(f"export: recipe {recipe['id']}: {replacements} values had unencodable characters", file=sys.stderr)
            files.append({"name": csv_name, "kind": "recipe_csv", "bytes": csv_path.stat().st_size,
                          "rows": len(rows), "sha256": data_manifest.hash_file(csv_path), "replacements": replacements})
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
                    "caveat": data_recipes.recipe_caveat(recipe, stammdaten_source, cut_coverage),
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
    finally:
        snapshot_conn.close()

    coverage_labels = {"ready": "erfasst", "partial": "teilweise erfasst", "unavailable": "nicht erfasst"}
    manifest: dict[str, Any] = {
        "export_format": data_manifest.EXPORT_FORMAT,
        "store_schema": pulse_store.SCHEMA_VERSION,
        "key_version": KEY_VERSION,
        "codebook_inputs": codebook.sha256,
        "generated_at": _now(),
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
            "dossier_count": protocols_count,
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
    license_path = gen_dir / data_manifest.LICENSE_FILE_NAME
    license_path.write_bytes(codebook.license.encode("utf-8"))
    files.append({"name": license_path.name, "kind": "license", "bytes": license_path.stat().st_size,
                  "sha256": data_manifest.hash_file(license_path)})
    _write_texts(manifest, dictionary, codebook, vacuum_path, gen_dir)
    vacuum_path.unlink()
    return manifest


def _write_texts(manifest: dict[str, Any], dictionary: dict[str, Any], codebook: CodebookInputs, snapshot_path: Path, gen_dir: Path) -> None:
    """The files that print the revision and the generation: both start guides,
    their queries run on ``snapshot_path``, and DATA.md. Each is listed in the
    manifest, whose other files are already there."""
    files = manifest["files"]
    guides = _render_guides(manifest, codebook, snapshot_path)
    for name, text in guides.items():
        guide_path = gen_dir / name
        guide_path.write_text(text, encoding="utf-8")
        files.append({"name": name, "kind": "guide", "bytes": guide_path.stat().st_size, "sha256": data_manifest.hash_file(guide_path)})
    codebook_path = gen_dir / "DATA.md"
    codebook_path.write_text(_render_codebook(manifest, dictionary, codebook, guides["README.de.md"]), encoding="utf-8")
    files.append({"name": codebook_path.name, "kind": "codebook", "bytes": codebook_path.stat().st_size,
                  "sha256": data_manifest.hash_file(codebook_path)})


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def _restate_revision(
    previous: dict[str, Any],
    *,
    folder: Path,
    gen_dir: Path,
    scratch_dir: Path,
    commit: str | None,
    source_stat: os.stat_result,
    inputs_hash: str,
    generation: str,
    codebook: CodebookInputs,
) -> dict[str, Any]:
    """The export ``previous`` describes, as another revision with the same
    inputs would write it: the data files are linked from ``folder``, the files
    that print the revision are written anew. The caller has checked every file."""
    manifest = {
        **previous,
        "generated_at": _now(),
        "commit": commit,
        "source_mtime_ns": source_stat.st_mtime_ns,
        "source_bytes": source_stat.st_size,
        "inputs_hash": inputs_hash,
        "generation": generation,
        "files": [file for file in previous["files"] if file["kind"] not in ("guide", "codebook")],
    }
    for file in manifest["files"]:
        data_manifest.link_or_copy(folder / file["name"], gen_dir / file["name"])
    snapshot_path = scratch_dir / "snapshot.sqlite"
    with gzip.open(folder / manifest["files"][0]["name"], "rb") as packed, snapshot_path.open("wb") as unpacked:
        shutil.copyfileobj(packed, unpacked, 1024 * 1024)
    _write_texts(manifest, _load_data_dictionary(codebook.dictionary, manifest["tables"]), codebook, snapshot_path, gen_dir)
    snapshot_path.unlink()
    return manifest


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
