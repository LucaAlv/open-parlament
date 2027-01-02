"""``datenstand.json``, the manifest of a data release: its format number, the
files a release holds, and the check every reader of a manifest runs
(``validate_manifest``). Also the one reader of an export on disk: the exports
directory holds the manifest and beside it the folder of the generation it
names (``open_export``, ``file_problems``, ``distribution_copy``)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import data_recipes
import reden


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


# The attribution name LICENSE-DATA.md uses; PRODUCT.md has not settled the product name.
ATTRIBUTION_NAME = "open-parlament"

EXPORT_FORMAT = 59
REPO_ROOT = Path(__file__).resolve().parents[1]

# The authored codebook inputs, by CodebookInputs field, as paths below REPO_ROOT.
CODEBOOK_INPUT_FILES = {
    "dictionary": "scripts/data_dictionary.json",
    "methods": "docs/data-methods.md",
    "license": "LICENSE-DATA.md",
    # The reviewed vote links: DATA.md states the review's figures from it, and
    # the release gate reads it as the export's commit holds it.
    "vote_links": "scripts/reviewed_vote_links.json",
    # The words of the term series: the export counts by them and ships them.
    "terms": "scripts/term_lists.json",
    # The repository a release's DATA.md names as the place its release is published.
    "citation": "CITATION.cff",
    # The start guides; the export fills in their figures and query results.
    "guide_de": "docs/start-guide.de.md",
    "guide_en": "docs/start-guide.en.md",
}

# The start guides of a generation: file name, codebook input, language.
GUIDE_FILES = (("README.de.md", "guide_de", "de"), ("README.en.md", "guide_en", "en"))

# The data licence file: a codebook input, and a file of every generation.
LICENSE_FILE_NAME = Path(CODEBOOK_INPUT_FILES["license"]).name

# Per-Wahlperiode counts in DATA.md, in table order.
COVERAGE_COUNT_TABLES = ("agenda_items", "speeches", "contributions", "votes", "vote_members")

# Each counted table's rows joined to their protocol (LEFT: a row without one counts as unbekannt).
COVERAGE_SOURCES = {
    "agenda_items": "agenda_items s LEFT JOIN protocols p ON p.id = s.protocol_id",
    "speeches": f"{reden.REDEN_SQL} LEFT JOIN protocols p ON p.id = s.protocol_id",
    "contributions": f"{reden.BEITRAEGE_SQL} LEFT JOIN protocols p ON p.id = c.protocol_id",
    "votes": "votes s LEFT JOIN protocols p ON p.id = s.protocol_id",
    "vote_members": "vote_members s JOIN votes v ON v.id = s.vote_id LEFT JOIN protocols p ON p.id = v.protocol_id",
}

# Exported in the SQLite file but not as a CSV extract: an internal version mark.
TABLES_WITHOUT_CSV = frozenset({"schema_migrations"})
BAUSTEINE_LABELS = {"votes": "Namentliche Abstimmungen", "aw-profiles": "abgeordnetenwatch-Profile", "mp-roster": "MdB-Kader"}

# A file name in a generation: no path, query or hidden-file syntax.
EXPORT_FILE_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def link_or_copy(source: Path, target: Path) -> None:
    """A file of an export under a second name, on the same bytes where the file system can."""
    try:
        os.link(source, target)  # exports are replaced as a whole, never edited in place
    except OSError:
        shutil.copy2(source, target)


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def share_percent(withheld: int, stored: int) -> float | None:
    """Withheld own words as a share of all own words of Reden, stored or withheld."""
    total = withheld + stored
    return round(withheld / total, 4) if total else None


def export_label(manifest: dict[str, Any]) -> str:
    return "lokaler Export" if manifest["tag"] == "local" else f"Release {manifest['tag']}"


def cited_revision(manifest: dict[str, Any]) -> str:
    return manifest.get("commit") or "unbekannt"


# DATA.md names the latest stored sitting, not the build time: the build time
# lives in datenstand.json, so equal inputs give equal DATA.md bytes.
def latest_sitting(manifest: dict[str, Any]) -> str:
    dates = [row["date_to"] for row in manifest["coverage"]["wahlperioden"] if row["date_to"]]
    return max(dates) if dates else "unbekannt"


def citation(manifest: dict[str, Any]) -> str:
    """How DATA.md, the text of a release and the Daten page cite an export."""
    return (f"{ATTRIBUTION_NAME}, {export_label(manifest)}, Revision {cited_revision(manifest)}, Generation {manifest['generation']}, "
            f"letzte gespeicherte Sitzung {latest_sitting(manifest)}")


# What a suffix on the cited revision means (DATA.md and the Daten page).
REVISION_SUFFIX_NOTE = (
    "Zusatz `-dirty-<Hash>`: versionierte Dateien wichen vom Commit ab, der Hash bezeichnet diese Änderungen; "
    "Zusatz `-unverified`: ob sie abwichen, ließ sich nicht prüfen. Ein Release trägt immer die reine Commit-ID"
)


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


# The URL of one file of a data release (unescaped). GitHub serves a release's
# files flat, so the g-<hash> folder they have on disk is not part of it.
def release_file_href(data_base_url: str, name: str) -> str:
    return f"{data_base_url}{name}"


# The "Datenfehler melden (GitHub)" footer link may come from a --data-manifest that
# the operator fetched from elsewhere, so it gets the same scheme discipline
# as --data-base-url: https://, http://, mailto: or a site-relative path.
_ISSUES_URL_RE = re.compile(r"^(https?://|mailto:|/)")


def safe_issues_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    return value if _ISSUES_URL_RE.match(value) else None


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
def _manifest_recipe_problems(recipes: list[Any], expected_recipes: tuple[dict[str, Any], ...] = data_recipes.RECIPES) -> list[str]:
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
    manifest: Any, source: str, *, subject: str | None = None, recipes: tuple[dict[str, Any], ...] = data_recipes.RECIPES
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
    problems += _manifest_datenstand_problems(manifest)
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


def _is_count(value: Any) -> bool:
    return type(value) is int and value >= 0


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_date(value: Any) -> bool:
    try:
        return isinstance(value, str) and bool(datetime.fromisoformat(value))
    except ValueError:
        return False


# What the Datenstand section, the recipe caveats and the Analysen pages compute with. Presence of
# the older coverage keys is checked above; here a missing key counts as malformed.
def _manifest_datenstand_problems(manifest: dict[str, Any]) -> list[str]:
    problems = []

    def rows(value: Any, holds: Callable[[dict[str, Any]], bool]) -> bool:
        return isinstance(value, list) and all(isinstance(row, dict) and holds(row) for row in value)

    def counts(row: dict[str, Any], *keys: str) -> bool:
        return all(_is_count(row.get(key)) for key in keys)

    protocols, votes, source = manifest.get("protocols"), manifest.get("votes"), manifest.get("stammdaten")
    if isinstance(protocols, dict) and "count" in protocols and not counts(protocols, "count"):
        problems.append("protocols.count must be a nonnegative integer")
    # Null in an export without a dated sitting; the Analysen pages then name none.
    if isinstance(protocols, dict) and not all(key in protocols and (protocols[key] is None or holds(protocols[key])) for key, holds in (
            ("first", _is_text), ("last", _is_text), ("to", _is_date))):
        problems.append("protocols.first, protocols.last and protocols.to must be two document numbers and an ISO date, or null")
    if isinstance(votes, dict) and "count" in votes and "members" in votes and not counts(votes, "count", "members"):
        problems.append("votes.count/members must be nonnegative integers")
    if source is not None:
        try:
            datetime.fromisoformat(source["stand"])
            usable = _is_text(source["sha256"])
        except (KeyError, TypeError, ValueError):
            usable = False
        if not usable:
            problems.append("stammdaten needs stand (an ISO time) and sha256, or must be null")
    coverage = manifest.get("coverage")
    if not isinstance(coverage, dict):
        return problems
    if "dossier_count" in coverage and not counts(coverage, "dossier_count"):
        problems.append("coverage.dossier_count must be a nonnegative integer")
    if coverage.get("catalog_count") is not None and not counts(coverage, "catalog_count"):
        problems.append("coverage.catalog_count must be a nonnegative integer or null")
    bausteine = coverage.get("bausteine", {})
    if not isinstance(bausteine, dict) or not all(key in BAUSTEINE_LABELS and _is_text(value) for key, value in bausteine.items()):
        problems.append(f"coverage.bausteine must give {', '.join(BAUSTEINE_LABELS)} a text")
    if not rows(coverage.get("excluded"), lambda row: all(_is_text(row.get(key)) for key in ("document_number", "reason", "reason_detail"))
                and "date" in row and (row["date"] is None or _is_date(row["date"]))):
        problems.append("coverage.excluded must be a list of objects with document_number, date, reason and reason_detail")
    withheld = coverage.get("withheld")
    if not isinstance(withheld, dict) or not rows(
            withheld.get("by_year"), lambda row: _is_text(row.get("year")) and counts(row, "sittings", "reden_withheld", "words_withheld", "words_stored")):
        problems.append("coverage.withheld.by_year must be a list of objects with year, sittings, reden_withheld, words_withheld and words_stored")
    cut = coverage.get("cut_protocols")
    # DIP has no count for a file it has not indexed: null there, and in the groups of its Wahlperiode.
    if not isinstance(cut, dict) or not (
        rows(cut.get("by_sitting"), lambda row: isinstance(row.get("document_number"), str) and re.fullmatch(
            r"[0-9]{1,3}/[0-9]+", row["document_number"]) is not None and "date" in row and (
            row["date"] is None or _is_date(row["date"])) and (counts(row, "unplaced_reden", "reden", "zu_protokoll") or all(
            key in row and row[key] is None for key in ("unplaced_reden", "reden", "zu_protokoll"))))
        and rows(cut.get("by_wahlperiode"), lambda row: _is_text(row.get("wp")) and counts(
            row, "sittings", "unindexed", "reden", "unplaced_reden"))
        and rows(cut.get("by_zusammenschluss"), lambda row: _is_text(row.get("wp")) and counts(row, "reden_stored") and (
            counts(row, "reden_missing") or row.get("reden_missing") is None and any(
                period["wp"] == row["wp"] and period["unindexed"] for period in cut["by_wahlperiode"])))
    ):
        problems.append("coverage.cut_protocols needs by_sitting, by_wahlperiode and by_zusammenschluss with their counts")
    return problems


# The typed file inventory and the references into it. Every file is named,
# typed and hashed; the recipes and tables point at exactly the CSVs listed.
def _manifest_inventory_problems(manifest: dict[str, Any], files: list[Any]) -> list[str]:
    problems: list[str] = []
    inventory: dict[str, dict[str, Any]] = {}
    kinds: dict[str, list[str]] = {"sqlite": [], "table_csv": [], "recipe_csv": [], "codebook": [], "guide": [], "license": []}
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
    if sorted(kinds["guide"]) != sorted(name for name, _, _ in GUIDE_FILES):
        problems.append("guide needs exactly " + " and ".join(name for name, _, _ in GUIDE_FILES))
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


MANIFEST_NAME = "datenstand.json"


@dataclass(frozen=True)
class FileProblem:
    """One file of a generation's folder that is not as the manifest lists it."""

    name: str
    kind: Literal["missing", "extra", "no file", "size", "hash"]

    def __str__(self) -> str:
        return {
            "missing": f"missing file {self.name}",
            "extra": f"extra file {self.name}",
            "no file": f"{self.name} is not a regular file",
            "size": f"{self.name} has another size than the manifest lists",
            "hash": f"{self.name} has another sha256 than the manifest lists",
        }[self.kind]


def file_problems(folder: Path, files: list[dict[str, Any]], *, hashed_kinds: Collection[str] | None = None) -> list[FileProblem]:
    """How ``folder`` differs from the ``files`` of a validated manifest. Every
    size is compared; ``hashed_kinds`` limits the hashing to these kinds of file,
    because reading a full export takes a while."""
    present = {path.name for path in folder.iterdir()} if folder.is_dir() else set()
    problems = [FileProblem(name, "extra") for name in sorted(present - {entry["name"] for entry in files})]
    for entry in files:
        name, path = entry["name"], folder / entry["name"]
        if name not in present:
            problems.append(FileProblem(name, "missing"))
        elif not path.is_file():
            problems.append(FileProblem(name, "no file"))
        elif path.stat().st_size != entry["bytes"]:
            problems.append(FileProblem(name, "size"))
        elif (hashed_kinds is None or entry["kind"] in hashed_kinds) and hash_file(path) != entry["sha256"]:
            problems.append(FileProblem(name, "hash"))
    return problems


@dataclass(frozen=True)
class Export:
    """An export on disk whose manifest passed ``validate_manifest``."""

    manifest: dict[str, Any]
    folder: Path  # of the generation the manifest names
    manifest_sha256: str  # of the bytes the manifest was parsed from

    def file_problems(self) -> list[FileProblem]:
        return file_problems(self.folder, self.manifest["files"])


def open_export(exports_dir: Path) -> Export:
    """The export in ``exports_dir``; a RuntimeError says why there is no usable one."""
    path = exports_dir / MANIFEST_NAME
    try:
        raw = path.read_bytes()
        parsed = json.loads(raw.decode("utf-8"))
    # ValueError covers JSONDecodeError, UnicodeDecodeError and an integer past
    # the 4300-digit limit; RecursionError a nesting deeper than the parser's stack.
    except (OSError, ValueError, RecursionError) as exc:
        raise RuntimeError(f"cannot read manifest {path}: {exc}") from exc
    manifest = validate_manifest(parsed, str(path), subject=str(path))
    return Export(manifest, exports_dir / manifest["generation"], hashlib.sha256(raw).hexdigest())


def distribution_copy(exports_dir: Path) -> Path | None:
    """The SQLite copy an export of any format names, its first file, or None
    without a readable manifest or file. Its name ends in the export's tag, so
    it is never guessed."""
    try:
        manifest = json.loads((exports_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
        generation, name = str(manifest["generation"]), str(manifest["files"][0]["name"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    # The manifest is the build's own output, but a name that is not a plain file
    # name ("../x", "a/b", "") must not lead the read out of the export directory.
    if any(not part or Path(part).name != part or part in (".", "..") for part in (generation, name)):
        return None
    path = exports_dir / generation / name
    return path if path.is_file() else None
