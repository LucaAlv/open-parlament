"""A store for tests that render (A4 R1).

The site renders from a store, so a test that runs a build builds one from its
entries through the production rebuild path (``rebuild_database_from_entries``),
never by seeding tables by hand.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Collection

import _support  # noqa: F401
import protocol_cut
import build_site as site
import member_rows
import facts
import persist_store
import render_dossier
import speech_kinds

#: The build date the fixture's rebuild computes facts for.
TODAY = date(2026, 9, 15)


def store_path(output_dir: Path) -> Path:
    """Where a build keeps OUTPUT_DIR's store."""
    return output_dir / "data" / "open-parlament.sqlite"


def build_site_store(
    output_dir: Path,
    entries: list[dict[str, Any]],
    *,
    vorgang_cache: dict[str, Any] | None = None,
    catalog: facts.SittingCatalog | None = None,
    exclusions: Collection[dict[str, Any]] = (),
    dip_bulk_dir: Path | None = None,
) -> Path:
    """Rebuild OUTPUT_DIR's store from ``entries`` (``{"report": ...}`` dicts) as
    a build does and return its path. The rebuild's console lines are swallowed;
    its errors are not.

    ``output_dir`` must sit inside the test's temporary directory, never be it:
    the writer lock and staged copies go to ``.OUTPUT.private`` beside OUTPUT
    (``person_registry.private_dir``), which the temporary directory's cleanup
    removes only when OUTPUT is inside it."""
    if output_dir.resolve().parent == Path(tempfile.gettempdir()).resolve():
        raise ValueError(f"{output_dir} is a temporary directory itself; build the site in a subdirectory of it")
    path = store_path(output_dir)
    with contextlib.redirect_stderr(io.StringIO()):
        site.rebuild_database_from_entries(
            path, entries, preserve_roster=True, today=TODAY, vorgang_cache=vorgang_cache,
            catalog=catalog, exclusions=exclusions, dip_bulk_dir=dip_bulk_dir,
        )
    return path


def dip_list(protocols: list[dict[str, Any]], fetched_at: str = "2026-01-01T06:00:00Z") -> facts.SittingCatalog:
    """DIP's whole list with these protocol records, fetched at ``fetched_at``."""
    return facts.sitting_catalog(protocols, authoritative=True, fetched_at=fetched_at)


def store_people(database_path: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """``(abg_mps, mp_lookup)`` read out of the store, as a build reads them."""
    conn = facts.open_readonly(database_path)
    try:
        return member_rows.collect_abgeordnete(conn)
    finally:
        conn.close()


def persistable(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Copies of the entries that carry a report, completed with what a cached
    report always has and a hand-written test report often leaves out: a
    protocol id (``"test-"`` plus the protocol number) and the current speech
    rule version. Nothing else is filled in, so every figure the store and the
    pages show still comes from the test's own report."""
    complete = []
    for entry in entries:
        if not (entry or {}).get("report"):
            continue
        entry = copy.deepcopy(entry)
        report = entry["report"]
        protocol = report.setdefault("protocol", {})
        protocol.setdefault("id", f"test-{protocol.get('dokumentnummer') or len(complete)}")
        report.setdefault("validation_summary", {}).setdefault("speech_kinds_version", speech_kinds.VERSION)
        report.setdefault("validation_summary", {}).setdefault("cut_rule_version", protocol_cut.CUT_RULE_VERSION)
        report.setdefault("validation_summary", {}).setdefault("protocol_cut", None)
        _support.stamp_reviewed(report)
        complete.append(entry)
    return complete


def archive_rows(entries: list[dict[str, Any]], vorgang_cache: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The votes archive rows a build shows for ``entries``: a store rebuilt from
    them (``persistable``) with ``vorgang_cache``, read by
    ``votes_archive_rows``. Entries without a report are left out, as the
    rebuild has nothing to persist for them."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp) / "site"
        return site.votes_archive_rows(build_site_store(output_dir, persistable(entries), vorgang_cache=vorgang_cache))


def bills(*entries: dict[str, Any], vorgang_cache: dict[str, Any] | None = None, drucksachen: Collection[dict[str, Any]] = ()) -> list[dict[str, Any]]:
    """The Gesetzesvorhaben a build shows for ``entries``: a store rebuilt from
    them (``persistable``), read as a render reads it. ``drucksachen`` are the
    rows of a staged DIP list; without any, no list is staged."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp) / "site"
        bulk_dir = bulk_folder(output_dir / "data" / "dip-bulk", *drucksachen) if drucksachen else None
        return site.read_bills(build_site_store(output_dir, persistable(list(entries)), vorgang_cache=vorgang_cache, dip_bulk_dir=bulk_dir))


def bulk_folder(root: Path, *drucksachen: dict[str, Any]) -> Path:
    """A folder of staged DIP lists (``dip_cache.BULK_DIRNAME``) with these Drucksachen."""
    (root / "wp19").mkdir(parents=True)
    listed = {"positions": [{"compact": doc} for doc in drucksachen]}
    (root / "wp19" / "drucksachen-2021.json").write_text(json.dumps(listed), encoding="utf-8")
    return root


def archive_page(rows: list[dict[str, Any]], newest: Any = None) -> str:
    """The page votes/index.html as the build writes it for ``rows``. ``newest`` is
    the newest Sitzung for the Stand line, or None as in a build without a store."""
    with tempfile.TemporaryDirectory() as tmp:
        written = site.write_votes_archive_page(Path(tmp), rows, newest)
        return Path(written["index_path"]).read_text(encoding="utf-8")


def stored_dossier(report: dict[str, Any], *, vorgang_cache: dict[str, Any] | None = None) -> site.dossier_page.Stored:
    """What a store holds for the Dossier of ``report``, persisted alone. A Rede written by
    hand need not count its paragraphs, which every parsed one does."""
    [entry] = persistable([{"report": report}])
    for item in entry["report"].get("agenda_items") or []:
        for rede in item.get("xml_speakers") or []:
            rede.setdefault("paragraph_count", len(rede.get("paragraphs") or []))
    placed = render_dossier.placed(entry["report"])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "store.sqlite"
        with contextlib.closing(persist_store.connect(path)) as conn:
            persist_store.persist_report(conn, placed, vorgang_cache)
            persist_store.settle_listed_names(conn)
        [stored] = site.StoredDossiers(path).values()
        return stored


def dossier(report: dict[str, Any], *, vorgang_cache: dict[str, Any] | None = None, **page: Any) -> str:
    """The Dossier of ``report`` as a build writes it: persisted, then rendered from the store."""
    return site.dossier_page.page(stored_dossier(report, vorgang_cache=vorgang_cache), cached=report, **page)


def write_report_files(report: dict[str, Any], output_dir: Path, *args: Any, vorgang_cache: dict[str, Any] | None = None, **options: Any) -> dict[str, Any]:
    """``build_site.write_report_files`` with the sitting of a store that holds ``report`` alone."""
    return site.write_report_files(report, output_dir, *args, stored=stored_dossier(report, vorgang_cache=vorgang_cache), **options)


def vote_counts(entries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The entries with their protocol ids, and the stored count of each one's votes."""
    entries = persistable(entries)
    with tempfile.TemporaryDirectory() as tmp:
        path = build_site_store(Path(tmp) / "site", entries)
        with contextlib.closing(facts.open_readonly(path)) as conn:
            return entries, site.votes_feature.sitting_vote_counts(conn)
