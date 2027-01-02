"""The Bundestag's MdB-Stammdaten (C1): where the cached zip lives and how it
is read into the records ``derive.mdb_zugehoerigkeiten`` takes.

The file's redistribution terms are still open (docs/plans/c1-seat-counts.md,
D7), so the cache lives in the store's private directory, never in the
published OUTPUT tree. The reader keeps ids, names, Mandate and how they were
won, Fraktion/Gruppe memberships, and of the biographies birth date, gender and
profession. Religion, family status and the rest never leave the file.
"""

from __future__ import annotations

import codecs
import hashlib
import http.client
import io
import json
import lzma
import os
import re
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import derive
import person_registry as registry
from derive import StammdatenError

URL = "https://www.bundestag.de/resource/blob/472878/MdB-Stammdaten.zip"
CACHE_NAME = "mdb-stammdaten.zip"
#: Beside the cache: the ETag of the cached file (for the conditional GET) and
#: when it was fetched. Kept out of the store so a repersist stays byte-identical.
ETAG_NAME = "mdb-stammdaten.json"
#: Every version of the file a refresh or ``keep_newest`` downloaded, or a refresh read from the cache, in a
#: directory beside the cache. The committee seats in the file cover the current
#: Wahlperiode only, and the Bundestag serves no older version. The name is outside ``mdb-stammdaten.*``,
#: the pattern the store's copies are made with.
VERSIONS_NAME = "stammdaten-versions"
#: In that directory: the ETag and the file name of the version ``keep_newest`` got last. Its own, because the cache can hold an older one.
NEWEST_NAME = "newest.json"
#: A temp file this old was left by a killed run. The download comes before the file, so writing one takes seconds.
STALE_TEMP_SECONDS = 60 * 60
#: The real download is 0.95 MB (plan step 1b); a larger body is refused.
MAX_ZIP_BYTES = 32 * 1024 * 1024
FETCH_TIMEOUT_SECONDS = 60
FETCH_DEADLINE_SECONDS = 5 * 60  # the whole download, not one socket operation
READ_CHUNK_BYTES = 64 * 1024
XML_MEMBER = "MDB_STAMMDATEN.XML"
#: The real XML is 15.3 MB (plan S1); a member declared or read larger is
#: refused before it is parsed.
MAX_XML_BYTES = 64 * 1024 * 1024
#: The root element must start within these first bytes of the XML: the real
#: prolog (declaration, DOCTYPE, one comment) is 150 bytes.
PROLOG_BYTES = 64 * 1024
#: The earliest Stand accepted: the C1 seat counts start with WP 19 (2017), and
#: the file the plan measured is stamped 2026.
EARLIEST_STAND = datetime(2017, 1, 1, tzinfo=timezone.utc)

# What may precede the root element: whitespace, processing instructions (the
# XML declaration), comments, and at most one DOCTYPE naming an external DTD
# only. The Bundestag's file has <!DOCTYPE DOCUMENT SYSTEM "MDB_STAMMDATEN.DTD">;
# ElementTree never loads that DTD, so only an internal subset could declare an
# entity, and that is refused before expat sees it.
_PROLOG_MISC = re.compile(rb"(?:\s+|<\?.*?\?>|<!--.*?-->)*", re.S)
_LITERAL = rb"(?:\"[^\"]*\"|'[^']*')"
_EXTERNAL_DOCTYPE = re.compile(
    rb"<!DOCTYPE\s+[A-Za-z_:][-A-Za-z0-9_.:]*(?:\s+(?:SYSTEM\s+" + _LITERAL + rb"|PUBLIC\s+" + _LITERAL + rb"\s+" + _LITERAL + rb"))?\s*>"
)
_ROOT_START = re.compile(rb"<[A-Za-z_:]")

# The elements each record keeps, by the element that holds them.
_NAME_FIELDS = ("NACHNAME", "VORNAME", "ORTSZUSATZ", "ADEL", "PRAEFIX", "HISTORIE_VON")
_BACKGROUND_FIELDS = ("GESCHLECHT", "GEBURTSDATUM", "BERUF")
_WAHLPERIODE_FIELDS = ("WP", "MDBWP_VON", "MDBWP_BIS", "WKR_NUMMER", "WKR_NAME", "WKR_LAND", "LISTE", "MANDATSART")
_INSTITUTION_FIELDS = ("INSART_LANG", "INS_LANG", "MDBINS_VON", "MDBINS_BIS")


@dataclass(frozen=True)
class Stammdaten:
    """One read of the file: the ``MDB`` records, the Stand its ``VERSION``
    stamps (ISO UTC) and the sha256 of the zip."""

    records: list[dict[str, Any]]
    stand: str
    sha256: str


def cache_path(database_path: Path) -> Path:
    """The cached zip of the store at ``database_path``: in its private
    directory, which is never published (``person_registry.private_dir``)."""
    return registry.private_dir(database_path) / CACHE_NAME


def etag_path(database_path: Path) -> Path:
    return registry.private_dir(database_path) / ETAG_NAME


def versions_dir(database_path: Path) -> Path:
    return registry.private_dir(database_path) / VERSIONS_NAME


def crosscheck_path(database_path: Path) -> Path:
    return registry.private_dir(database_path) / CROSSCHECK_NAME


def _fields(element: ET.Element, names: tuple[str, ...]) -> dict[str, str | None]:
    return {name: (element.findtext(name) or "").strip() or None for name in names}


def _children(element: ET.Element, container: str) -> list[ET.Element]:
    found = element.find(container)
    return list(found) if found is not None else []


def _ascii_digits(text: str) -> bool:
    # str.isdigit alone accepts superscripts such as "²", which int() rejects.
    return text.isascii() and text.isdigit()


def _xml_bytes(zip_bytes: bytes, name: str) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            # The Bundestag's zip carries a macOS resource fork (__MACOSX/) beside
            # the XML; only the top-level member is the file.
            info = next((item for item in archive.infolist() if item.filename == XML_MEMBER), None)
            if info is None:
                raise StammdatenError(f"{name}: no {XML_MEMBER} in the zip")
            if info.file_size > MAX_XML_BYTES:
                raise StammdatenError(f"{name}: {XML_MEMBER} is larger than {MAX_XML_BYTES} bytes")
            with archive.open(info) as member:
                data = member.read(MAX_XML_BYTES + 1)
    # zlib.error: a corrupt deflate stream; lzma.LZMAError: a corrupt LZMA one
    # (a corrupt bzip2 stream raises OSError); RuntimeError: an encrypted member;
    # NotImplementedError: a compression method zipfile lacks; ValueError: a member name that is not the UTF-8 it claims.
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, EOFError, zlib.error, lzma.LZMAError,
            RuntimeError, NotImplementedError, ValueError) as exc:
        raise StammdatenError(f"{name}: not a zip file the Stammdaten can be read from ({exc})") from None
    if len(data) > MAX_XML_BYTES:
        raise StammdatenError(f"{name}: {XML_MEMBER} is larger than {MAX_XML_BYTES} bytes")
    return data


def _refuse_declarations(xml: bytes, name: str) -> None:
    """Raise unless the root element starts within PROLOG_BYTES after nothing
    but whitespace, processing instructions, comments and one DOCTYPE that names
    an external DTD only: an internal subset (where an ENTITY is declared) is
    refused before expat parses it. A file in an encoding other than UTF-8 or
    ASCII starts no root element in these bytes, so it is refused too."""
    head = xml[:PROLOG_BYTES]
    if head.startswith(codecs.BOM_UTF8):
        head = head[len(codecs.BOM_UTF8):]
    end = _PROLOG_MISC.match(head).end()
    doctype = _EXTERNAL_DOCTYPE.match(head, end)
    if doctype:
        end = _PROLOG_MISC.match(head, doctype.end()).end()
    if head.startswith(b"<!", end):
        raise StammdatenError(f"{name}: {XML_MEMBER} declares a DOCTYPE with an internal subset or an ENTITY; "
                              "only a DOCTYPE naming an external DTD is read")
    if not _ROOT_START.match(head, end):
        raise StammdatenError(f"{name}: {XML_MEMBER} starts no root element within its first {PROLOG_BYTES} bytes")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stand(version: str, name: str) -> str:
    """The Stand ``VERSION`` stamps, as ISO UTC. Raises StammdatenError for a
    stamp that is no Unix timestamp, or one before EARLIEST_STAND or later than
    a day from now, which would otherwise drive ``near_stand``, the refiling window, the manifest
    and the Daten page."""
    try:
        instant = datetime.fromtimestamp(int(version), timezone.utc) if _ascii_digits(version) else None
    except (OverflowError, OSError, ValueError):
        instant = None
    if instant is None:
        raise StammdatenError(f"{name}: VERSION {version!r} is not a Unix timestamp")
    latest = _now() + timedelta(days=1)
    if not EARLIEST_STAND <= instant <= latest:
        raise StammdatenError(f"{name}: VERSION {version!r} is a Stand before 2017 or after "
                              f"{latest.replace(microsecond=0).isoformat()} ({instant.isoformat()})")
    return instant.isoformat()


def _zip_file_bytes(path: Path) -> bytes:
    """The bytes of the zip at ``path``. Raises StammdatenError for a file that
    cannot be read or is over MAX_ZIP_BYTES."""
    try:
        # A hand-placed file over the cap is refused unread (the cache is only ever written from a capped download).
        size = path.stat().st_size
        if size > MAX_ZIP_BYTES:
            raise StammdatenError(f"{path.name}: larger than {MAX_ZIP_BYTES} bytes")
        return path.read_bytes()
    except OSError as exc:
        raise StammdatenError(f"{path.name}: not a zip file the Stammdaten can be read from ({exc})") from None


def read_zip(path: Path) -> Stammdaten:
    """The Stammdaten in the zip at ``path``, read once: the sha256 names the
    bytes the records came from, even if the file is replaced meanwhile. Raises
    StammdatenError as ``read_zip_bytes`` does, and for a file that cannot be read."""
    return read_zip_bytes(_zip_file_bytes(path), path.name)


def read_zip_bytes(data: bytes, name: str) -> Stammdaten:
    """The Stammdaten in the zip ``data`` (``name`` labels the errors). Raises
    StammdatenError naming the cause for a file that is no zip, lacks the XML or
    a plausible ``VERSION`` stamp, declares entities, does not parse, or holds an
    ``MDB`` without ``ID`` or a non-numeric ``WP``."""
    xml = _xml_bytes(data, name)
    _refuse_declarations(xml, name)
    try:
        root = ET.fromstring(xml)
    # LookupError: an XML declaration naming an encoding expat does not know; ValueError: a multi-byte one.
    except (ET.ParseError, LookupError, ValueError) as exc:
        raise StammdatenError(f"{name}: {XML_MEMBER} does not parse ({exc})") from None
    if root.tag != "DOCUMENT":
        raise StammdatenError(f"{name}: root element {root.tag!r}, not DOCUMENT")
    stand = _stand((root.findtext("VERSION") or "").strip(), name)
    records = []
    for mdb in root.iter("MDB"):
        mdb_id = (mdb.findtext("ID") or "").strip()
        if not mdb_id:
            raise StammdatenError(f"{name}: an MDB without ID")
        periods = []
        for period in _children(mdb, "WAHLPERIODEN"):
            fields = _fields(period, _WAHLPERIODE_FIELDS)
            if not _ascii_digits(fields["WP"] or ""):
                raise StammdatenError(f"{name}: MdB {mdb_id}: WP {fields['WP']!r} is not a number")
            fields["INSTITUTIONEN"] = [_fields(item, _INSTITUTION_FIELDS) for item in _children(period, "INSTITUTIONEN")]
            periods.append(fields)
        records.append({
            "ID": mdb_id,
            "NAMEN": [_fields(item, _NAME_FIELDS) for item in _children(mdb, "NAMEN")],
            "BIOGRAFISCHE_ANGABEN": {name: (mdb.findtext(f"BIOGRAFISCHE_ANGABEN/{name}") or "").strip() or None for name in _BACKGROUND_FIELDS},
            "WAHLPERIODEN": periods,
        })
    return Stammdaten(records=records, stand=stand, sha256=hashlib.sha256(data).hexdigest())


def seat_rows(records: list[dict[str, Any]], *, since_wahlperiode: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The ``mdb_zugehoerigkeiten`` and ``party_seats`` rows of ``records``,
    after the size check. Raises StammdatenError on a broken rule,
    on records with no Mandat from ``since_wahlperiode`` on, which the size
    check, checking only the Wahlperioden present, would let through empty,
    and on rows the store's tables would refuse (``persist_seat_counts``: a
    Zugehörigkeit or seat row that ends no later than it starts, seats of zero
    or less, a repeated primary key), which would otherwise be cached and then
    fail every later rebuild, and on a Wahlperiode whose Mandate are all
    fraktionslos."""
    zugehoerigkeiten = derive.mdb_zugehoerigkeiten(records, since_wahlperiode=since_wahlperiode)
    keys: set[tuple[str, int, str]] = set()
    for row in zugehoerigkeiten:
        key = (row["mdb_id"], row["wahlperiode"], row["valid_from"])
        if row["valid_until"] is not None and row["valid_until"] <= row["valid_from"]:
            raise StammdatenError(f"MdB {key[0]}, WP {key[1]}: a Zugehörigkeit from {key[2]} ends on {row['valid_until']}")
        if key in keys:
            raise StammdatenError(f"MdB {key[0]}, WP {key[1]}: the Zugehörigkeit from {key[2]} is listed twice")
        keys.add(key)
    # A renamed INSART_LANG label would match no membership, file every Mandat
    # as fraktionslos and still total the legal size.
    groups: dict[int, set[str]] = {}
    for row in zugehoerigkeiten:
        groups.setdefault(row["wahlperiode"], set()).add(row["party"])
    for wahlperiode, parties in sorted(groups.items()):
        if parties == {"fraktionslos"}:
            raise StammdatenError(
                f"WP {wahlperiode}: every Mandat is fraktionslos, no INSART_LANG {derive.STAMMDATEN_FRAKTION_ART!r} "
                "membership was read; the file's labels may have changed"
            )
    seats = derive.party_seats(zugehoerigkeiten)
    derive.check_seat_totals(seats)
    keys = set()
    for row in seats:
        key = (row["party"], row["wahlperiode"], row["valid_from"])
        if row["seats"] <= 0:
            raise StammdatenError(f"WP {key[1]} {key[0]}: {row['seats']} seats from {key[2]}")
        if row["valid_until"] is not None and row["valid_until"] <= row["valid_from"]:
            raise StammdatenError(f"WP {key[1]} {key[0]}: a seat count from {key[2]} ends on {row['valid_until']}")
        if key in keys:
            raise StammdatenError(f"WP {key[1]} {key[0]}: the seat count from {key[2]} is listed twice")
        keys.add(key)
    if not seats:
        raise StammdatenError(f"no Mandat from Wahlperiode {since_wahlperiode} on")
    return zugehoerigkeiten, seats


@dataclass(frozen=True)
class StoreRows:
    """The rows one file gives the store's four tables (``persist_store.persist_seat_counts``)."""

    zugehoerigkeiten: list[dict[str, Any]]
    seats: list[dict[str, Any]]
    angaben: list[dict[str, Any]]
    mandate: list[dict[str, Any]]


def store_rows(records: list[dict[str, Any]], *, since_wahlperiode: int) -> StoreRows:
    """Every row the store keeps of ``records``, checked: the one function both
    the fetch and the rebuild ask, so no file is cached that a later rebuild
    refuses. Raises StammdatenError as ``seat_rows``, ``derive.mdb_angaben`` and
    ``derive.mdb_mandate`` do, and where no MdB has a gender, a birth date or a
    profession: a renamed element reads as empty for everyone."""
    zugehoerigkeiten, seats = seat_rows(records, since_wahlperiode=since_wahlperiode)
    angaben = derive.mdb_angaben(records, since_wahlperiode=since_wahlperiode)
    for field, column in (("GESCHLECHT", "gender"), ("GEBURTSDATUM", "birth_year"), ("BERUF", "profession")):
        if all(row[column] is None for row in angaben):
            raise StammdatenError(f"no MdB has a {field}; the file's labels may have changed")
    return StoreRows(zugehoerigkeiten, seats, angaben, derive.mdb_mandate(records, since_wahlperiode=since_wahlperiode))


#: The causes a disagreeing roll-call is filed under, in the order they are
#: tried (``crosscheck``): a day after ``derive.last_proved_day``, which the
#: file may not have caught up with yet (D6, E4 item 2); the page's counts
#: differ from the seats by exactly the Stimmen E4 re-filed; and, by the shape
#: of the filed differences, a Zugehörigkeit change dated on the vote's day,
#: Stimmen under another group (the totals agree), members missing from the
#: roll-call, and anything else.
CAUSES = ("near_stand", "refiled", "change_on_vote_day", "shift_between_groups", "roll_call_short", "unexplained")
#: The cross-check report, beside the cached file: never published (D9).
CROSSCHECK_NAME = "seat-crosscheck.json"


@dataclass(frozen=True)
class CrossCheck:
    """The stored seat counts against every stored roll-call's group totals, the
    page's and the filed ones (E4 item 4). ``compared`` counts the roll-calls
    checked; ``disagreements`` holds one row per roll-call and group where the
    page's count or the filed count differs from the seats, with the
    roll-call's cause; ``refiled`` lists every Stimme E4 re-filed, compared or
    not. Roll-calls with nothing to compare are listed by id instead: no seat
    count on their date, no group totals, a group the roll-call could not name
    (``Unbekannt``, plan F3), or re-filed Stimmen the group totals cannot hold
    (a page count below zero)."""

    stand: str
    sha256: str
    compared: int
    disagreements: list[dict[str, Any]]
    without_seat_count: list[str]
    without_totals: list[str]
    with_unbekannt: list[str]
    moves_inconsistent: list[str]
    refiled: list[dict[str, Any]]


def _cause(differences: dict[str, int], changes: dict[str, int]) -> str:
    """How a roll-call's filed differences (filed minus Stammdaten, per group)
    are filed, by their shape, first fit wins. ``changes`` counts the
    Zugehörigkeiten of each group that start or end on the roll-call's day: a
    change explains a group's difference only when there are as many as the
    difference is large, so an unrelated Nachrücker that day explains nothing."""
    if all(changes.get(party, 0) >= abs(difference) for party, difference in differences.items()):
        return "change_on_vote_day"
    if sum(differences.values()) == 0:
        return "shift_between_groups"
    if all(difference <= 0 for difference in differences.values()):
        return "roll_call_short"
    return "unexplained"


def crosscheck(conn: sqlite3.Connection) -> CrossCheck | None:
    """Each roll-call's group totals against that group's ``party_seats`` on the
    roll-call's date, in the roll-call's Wahlperiode (C1 plan step 5): the filed
    counts (``vote_fractions.total_count``) and the page's, which are the filed
    ones with the re-filed Stimmen (``vote_members.listed_party_id``) put back,
    over the groups either side names. Roll-calls go in date and id order. None
    when the store holds no Stammdaten."""
    provenance = conn.execute("SELECT stand, sha256 FROM mdb_stammdaten_stand").fetchone()
    if provenance is None:
        return None
    # The same boundary as the refiling: a later day proves nothing.
    last_proved_day = derive.last_proved_day(provenance[0])
    totals: dict[str, dict[str, int]] = {}
    for vote_id, party, total in conn.execute(
        "SELECT vf.vote_id, p.name, vf.total_count FROM vote_fractions vf JOIN parties p ON p.id = vf.party_id"
    ):
        totals.setdefault(vote_id, {})[party] = total
    moves: dict[str, list[tuple[str, str, str]]] = {}
    for vote_id, member, listed, filed in conn.execute(
        """SELECT vm.vote_id, m.display_name, l.name, p.name FROM vote_members vm JOIN mps m ON m.id = vm.mp_id
           JOIN parties l ON l.id = vm.listed_party_id JOIN parties p ON p.id = vm.party_id
           ORDER BY vm.vote_id, m.display_name, vm.mp_id"""
    ):
        moves.setdefault(vote_id, []).append((member, listed, filed))
    votes = conn.execute(
        """SELECT v.id, v.date, CAST(substr(pr.document_number, 1, instr(pr.document_number, '/') - 1) AS INTEGER)
           FROM votes v LEFT JOIN protocols pr ON pr.id = v.protocol_id
           ORDER BY v.date, CAST(v.id AS INTEGER), v.id"""
    ).fetchall()
    compared, disagreements, refiled = 0, [], []
    without_seat_count, without_totals, with_unbekannt, moves_inconsistent = [], [], [], []
    for vote_id, day, protocol_wahlperiode in votes:
        refiled += [{"vote_id": vote_id, "date": day, "member": member, "listed": listed, "filed": filed}
                    for member, listed, filed in moves.get(vote_id, ())]
        filed_totals = totals.get(vote_id)
        if not filed_totals:
            without_totals.append(vote_id)
            continue
        # The page's counts: each re-filed Stimme back in the group the page lists.
        page = Counter(filed_totals)
        for _member, listed, filed in moves.get(vote_id, ()):
            page[filed] -= 1
            page[listed] += 1
        page_totals = {party: count for party, count in page.items() if count}
        if "Unbekannt" in filed_totals or "Unbekannt" in page_totals:
            with_unbekannt.append(vote_id)
            continue
        if any(count < 0 for count in page_totals.values()):
            moves_inconsistent.append(vote_id)
            continue
        # On the day one Bundestag hands over to the next both may have seat rows;
        # the vote's protocol says which one it belongs to.
        by_wahlperiode: dict[int, dict[str, int]] = {}
        for wahlperiode, party, count in conn.execute(
            """SELECT ps.wahlperiode, p.name, ps.seats FROM party_seats ps JOIN parties p ON p.id = ps.party_id
               WHERE ps.valid_from <= ? AND (ps.valid_until IS NULL OR ? < ps.valid_until)""",
            (day, day),
        ):
            by_wahlperiode.setdefault(wahlperiode, {})[party] = count
        if protocol_wahlperiode:
            by_wahlperiode = {protocol_wahlperiode: by_wahlperiode.get(protocol_wahlperiode, {})}
        if len(by_wahlperiode) != 1 or not next(iter(by_wahlperiode.values())):
            without_seat_count.append(vote_id)
            continue
        [(wahlperiode, seats)] = by_wahlperiode.items()
        compared += 1
        parties = sorted(seats.keys() | filed_totals.keys() | page_totals.keys())
        filed_differences = {party: filed_totals.get(party, 0) - seats.get(party, 0) for party in parties
                             if filed_totals.get(party, 0) != seats.get(party, 0)}
        page_differences = {party: page_totals.get(party, 0) - seats.get(party, 0) for party in parties
                            if page_totals.get(party, 0) != seats.get(party, 0)}
        if not filed_differences and not page_differences:
            continue
        if day > last_proved_day:
            cause = "near_stand"
        elif not filed_differences:
            cause = "refiled"
        else:
            changes = dict(conn.execute(
                """SELECT p.name, COUNT(*) FROM mdb_zugehoerigkeiten z JOIN parties p ON p.id = z.party_id
                   WHERE z.wahlperiode = ? AND (z.valid_from = ? OR z.valid_until = ?) GROUP BY p.name""",
                (wahlperiode, day, day),
            ))
            cause = _cause(filed_differences, changes)
        disagreements += [
            {"vote_id": vote_id, "date": day, "wahlperiode": wahlperiode, "party": party,
             "stammdaten_seats": seats.get(party, 0), "roll_call_total": page_totals.get(party, 0),
             "filed_total": filed_totals.get(party, 0), "page_difference": page_differences.get(party, 0),
             "filed_difference": filed_differences.get(party, 0), "cause": cause}
            for party in parties if party in filed_differences or party in page_differences
        ]
    return CrossCheck(stand=provenance[0], sha256=provenance[1], compared=compared, disagreements=disagreements,
                      without_seat_count=without_seat_count, without_totals=without_totals, with_unbekannt=with_unbekannt,
                      moves_inconsistent=moves_inconsistent, refiled=refiled)


def _stand_day(stand: str) -> str:
    return datetime.fromisoformat(stand).astimezone(timezone.utc).strftime("%d.%m.%Y")


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to https://www.bundestag.de, never to plain http or another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://www.bundestag.de/"):
            raise StammdatenError(f"refusing a redirect to {newurl[:200]!r}: only https://www.bundestag.de is followed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(etag: str | None) -> tuple[bytes, str | None] | None:
    """GET the file, conditionally on ``etag``: its body and ETag, or None on
    304 Not Modified. Raises StammdatenError for a body over MAX_ZIP_BYTES, a
    redirect off https://www.bundestag.de, or a body not complete within
    FETCH_DEADLINE_SECONDS (overrun by at most one socket read of up to
    FETCH_TIMEOUT_SECONDS)."""
    headers = {"Accept": "application/zip"}
    if etag:
        headers["If-None-Match"] = etag
    try:
        deadline = time.monotonic() + FETCH_DEADLINE_SECONDS
        opener = urllib.request.build_opener(_SameHostRedirects())
        with opener.open(urllib.request.Request(URL, headers=headers), timeout=FETCH_TIMEOUT_SECONDS) as response:
            chunks: list[bytes] = []
            total = 0
            while total <= MAX_ZIP_BYTES:
                if time.monotonic() > deadline:
                    raise StammdatenError(f"the download did not finish within the {FETCH_DEADLINE_SECONDS} s deadline")
                # read1 returns after one socket read; read(n) would wait for n bytes, so a server
                # dripping a byte per FETCH_TIMEOUT_SECONDS would never reach the deadline check.
                chunk = response.read1(min(READ_CHUNK_BYTES, MAX_ZIP_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            body = b"".join(chunks)
            new_etag = response.headers.get("ETag")
    except urllib.error.HTTPError as exc:
        if exc.fp is not None:
            exc.close()
        # urllib raises on 304 like on any non-2xx status.
        if exc.code == 304:
            return None
        raise
    if len(body) > MAX_ZIP_BYTES:
        raise StammdatenError(f"the download is larger than {MAX_ZIP_BYTES} bytes")
    return body, new_etag


def _write_atomic(path: Path, body: bytes) -> None:
    """Write ``body`` to ``path`` through a temp file beside it, so that ``path``
    holds a whole file at every moment. Raises OSError; the temp file is gone then."""
    handle, temp_name = tempfile.mkstemp(prefix=".mdb-stammdaten.", suffix=".tmp", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(body)
        registry.sync(temp)  # else a power cut can leave the new name on an empty file
        os.replace(temp, path)
        registry.sync(path.parent)
    finally:
        temp.unlink(missing_ok=True)


def _sweep(folder: Path) -> None:
    """Remove the temp files of killed runs, not one another run is writing now."""
    for temp in folder.glob(".mdb-stammdaten.*.tmp"):
        try:
            if time.time() - temp.stat().st_mtime > STALE_TEMP_SECONDS:
                temp.unlink()
        except FileNotFoundError:
            pass


def archive_version(database_path: Path, body: bytes, version: Stammdaten | None) -> Path | None:
    """Keep the zip ``body`` under its Stand and sha256 in ``versions_dir``.
    ``version`` is None for a body ``read_zip_bytes`` refuses: a zip is then kept
    as ``unknown-stand-…``, because a later reader may read it (the Bundestag may
    move or rename the XML), and anything else (an error page) is no version. A
    damaged file under that name is written again. Returns where the version lies,
    or None for no version. Raises OSError."""
    if version is None and not zipfile.is_zipfile(io.BytesIO(body)):
        return None
    folder = versions_dir(database_path)
    registry.ensure_private_dir(folder)
    _sweep(folder)
    stand = version.stand[:10] if version else "unknown-stand"
    path = folder / f"{stand}-{hashlib.sha256(body).hexdigest()[:16]}.zip"
    if not path.is_file() or path.read_bytes() != body:
        _write_atomic(path, body)
    return path


def _held_etag(folder: Path) -> str | None:
    """The ETag of the version ``keep_newest`` got last, while the archive still holds it whole."""
    try:
        newest = json.loads((folder / NEWEST_NAME).read_text(encoding="utf-8"))
        name, etag = newest["file"], newest["etag"]
        whole = hashlib.sha256((folder / Path(name).name).read_bytes()).hexdigest()[:16] == Path(name).stem.rpartition("-")[2]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return etag if whole and isinstance(etag, str) else None


def keep_newest(database_path: Path) -> bool:
    """Archive the version the Bundestag serves now, unless the archive got it
    before. True when a file was downloaded. The cache stays as it is, so no
    figure of the store moves; ``refresh`` is what takes a new version into the
    seat tables. Raises StammdatenError when it cannot say that the newest
    version is archived, also for a zip that cannot be read: that is kept, but
    without its ETag, so the next call fetches it whole again."""
    folder = versions_dir(database_path)
    try:
        registry.ensure_private_dir(folder.parent)
        answer = _download(etag := _held_etag(folder))
        if answer is None:
            if etag is None:
                raise StammdatenError(f"{URL} answered 304 Not Modified to an unconditional request")
            return False
        body, new_etag = answer
        try:
            version, refused = read_zip_bytes(body, "the download"), None
        except StammdatenError as exc:
            version, refused = None, exc
        path = archive_version(database_path, body, version)
        if path is None:
            raise StammdatenError(f"{URL} answered with something that is not a zip file")
        if refused:
            raise StammdatenError(f"{refused}; the file is kept as {path.name}")
        _write_atomic(folder / NEWEST_NAME, json.dumps({"etag": new_etag, "file": path.name}).encode("utf-8"))
        return True
    except (OSError, http.client.HTTPException) as exc:  # URLError is an OSError
        raise StammdatenError(f"could not archive the newest version ({exc})") from exc


def refresh(database_path: Path, *, since_wahlperiode: int) -> None:
    """``--enrich mdb-stammdaten``: fetch the file into the store's cache when
    it changed. A download replaces the cache only after it passes the checks
    the rebuild applies (``read_zip``, ``store_rows``); a failed fetch or check
    keeps the previous file and warns, so a Bundestag outage never empties the
    seat tables. A cached zip that can be opened is kept in ``versions_dir`` before
    anything is fetched, or nothing is fetched, as when the cached file is there but cannot be read; a download is kept there too, also one the checks
    refuse. Every outcome is one stderr line, and a download that could not be
    archived is one more."""
    path = cache_path(database_path)
    sidecar = etag_path(database_path)
    # Before anything is read, swept or written there: a symlink, a foreign
    # owner or a group-writable directory is refused here, not by the writer
    # lock after the zip and the ETag sidecar were written through it.
    try:
        registry.ensure_private_dir(path.parent)
    except OSError as exc:
        print(f"warning: [stammdaten] not fetching, the private directory cannot be used ({exc}); "
              "the cached file, if any, stays as it is", file=sys.stderr)
        return
    previous = previous_body = unreadable = None
    if path.is_file():
        try:
            previous_body = _zip_file_bytes(path)
            previous = read_zip_bytes(previous_body, path.name)
        except StammdatenError as exc:
            unreadable = exc  # never offered for a 304; replaced by a good download if its bytes could be kept
    try:
        etag = json.loads(sidecar.read_text(encoding="utf-8")).get("etag") if previous else None
    except (OSError, ValueError, AttributeError):
        etag = None
    if previous:
        kept = f"keeping the cached file (Stand {_stand_day(previous.stand)})"
    elif unreadable:
        # rebuild_seat_counts raises on this file, so the build stops, not runs without seat counts.
        kept = (f"the cached file {path.name} is unreadable ({unreadable}); "
                "the next rebuild stops until " + ("a fetch succeeds or the file is removed" if previous_body is not None else "it is readable or removed"))
    else:
        kept = "no cached file: keine Sitzzahlen until a fetch succeeds"
    if unreadable and previous_body is None:
        # No permission, or over the cap: a file somebody placed there, of which no copy can be kept.
        print(f"warning: [stammdaten] not fetching, the cached file cannot be read, so it is not replaced; {kept}", file=sys.stderr)
        return
    # Before the fetch, so that the cache is not the only copy of its version
    # while the server has nothing newer, and is replaced only once it is kept.
    if previous_body is not None:
        try:
            archive_version(database_path, previous_body, previous)
        except OSError as exc:
            print(f"warning: [stammdaten] not fetching, the cached file could not be archived in {versions_dir(database_path)} ({exc}); {kept}",
                  file=sys.stderr)
            return
    try:
        answer = _download(etag if isinstance(etag, str) else None)
    except (StammdatenError, urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        print(f"warning: [stammdaten] fetching {URL} failed ({exc}); {kept}", file=sys.stderr)
        return
    if answer is None:
        if previous is None:  # no If-None-Match was sent, so a 304 names no file
            print(f"warning: [stammdaten] {URL} answered 304 Not Modified to an unconditional request; {kept}", file=sys.stderr)
        else:
            print(f"stammdaten: unchanged (Stand {_stand_day(previous.stand)})", file=sys.stderr)
        return
    body, new_etag = answer
    # Checked in memory, from the bytes that are then written: the sha256 the
    # rebuild stores names the bytes these checks passed.
    fetched = refused = None
    try:
        fetched = read_zip_bytes(body, "the download")
        store_rows(fetched.records, since_wahlperiode=since_wahlperiode)
    except StammdatenError as exc:
        refused = exc
    try:
        # A version the checks refuse, here or below, is a version all the same.
        archive_version(database_path, body, fetched)
    except OSError as exc:
        # The cached version is kept by now, so this one may replace it; the next refresh archives it from the cache.
        print(f"warning: [stammdaten] the downloaded file could not be archived in {versions_dir(database_path)} ({exc})", file=sys.stderr)
    if refused:
        print(f"warning: [stammdaten] the downloaded file fails the checks ({refused}); {kept}", file=sys.stderr)
        return
    # A CDN serving an older zip under another ETag must not move the seat
    # tables, r2 and the manifest Stand backwards.
    if previous and datetime.fromisoformat(fetched.stand) < datetime.fromisoformat(previous.stand):
        print(f"warning: [stammdaten] the downloaded file has Stand {_stand_day(fetched.stand)}, older than the cached file's; "
              f"{kept}", file=sys.stderr)
        return
    try:
        _sweep(path.parent)
        _write_atomic(path, body)
        # Written after the file: a crash in between leaves the new file with the
        # old ETag, which costs one full download next time, never a stale 304.
        try:
            sidecar.write_text(json.dumps({"etag": new_etag, "fetched_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}),
                               encoding="utf-8")
        except OSError as exc:
            print(f"warning: [stammdaten] the file is cached, but its ETag could not be saved ({exc}); "
                  "the next run downloads it in full", file=sys.stderr)
    except OSError as exc:
        print(f"warning: [stammdaten] the downloaded file could not be cached ({exc}); {kept}", file=sys.stderr)
        return
    print(f"stammdaten: fetched, Stand {_stand_day(fetched.stand)}, sha256 {fetched.sha256[:12]}…", file=sys.stderr)
