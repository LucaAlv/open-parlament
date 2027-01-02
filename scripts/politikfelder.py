"""Politikfelder: a closed list of 13 policy areas, derived from DIP data.

Every Tagesordnungspunkt and every vote gets 1 to 3 Politikfeld tags, or one
explicit ``untagged`` row. The tags are derived deterministically (no model),
at persist and render time, from three inputs: the report's own fields, the
Vorgang cache (``data/dip-vorgang-cache.json``, filled by the online build)
and the mapping tables below. Nothing is written into a report. A Politikfeld
is not a DIP Sachgebiet (28 labels, folded into the 13 here) and not
``votes.topic`` (the bundestag.de Dachzeile); see CONTEXT.md.

This module does no network I/O. Its one file access is ``load_cache`` and
``save_cache``.
"""

from __future__ import annotations

import glob
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, Collection, Iterable, Literal, Mapping, NamedTuple, get_args

import derive
import dip_decisions
import person_registry as registry

POLITIKFELDER: tuple[str, ...] = (
    "Migration",
    "Soziales",
    "Wirtschaft & Finanzen",
    "Energie & Klima",
    "Verteidigung",
    "Innere Sicherheit",
    "Justiz",
    "Digitales",
    "Gesundheit",
    "Bildung",
    "Verkehr",
    "Außenpolitik",
    "Staat & Demokratie",
)
UNTAGGED = "untagged"
#: What a stored tag row may say: a Politikfeld, or the explicit untagged row.
ALLOWED_LABELS: tuple[str, ...] = POLITIKFELDER + (UNTAGGED,)
MAX_TAGS = 3

#: Where a tag came from. ``untagged``: the item has no topic data at all (a
#: Fragestunde, a Wahl). ``not_fetched``: the data it needs is not in the cache
#: (offline build, failed fetch), so the item may still get tags later.
SOURCES: tuple[str, ...] = (
    "sachgebiet",
    "drucksache",
    "einzelplan",
    "themenbereich",
    "top",
    "untagged",
    "not_fetched",
    "einzelplan_unknown",
)

#: The 28 DIP Sachgebiete and the Politikfeld each folds into.
SACHGEBIET_TO_POLITIKFELD: dict[str, str] = {
    "Migration und Aufenthaltsrecht": "Migration",
    "Soziale Sicherung": "Soziales",
    "Arbeit und Beschäftigung": "Soziales",
    "Gesellschaftspolitik, soziale Gruppen": "Soziales",
    "Raumordnung, Bau- und Wohnungswesen": "Soziales",
    "Wirtschaft": "Wirtschaft & Finanzen",
    "Öffentliche Finanzen, Steuern und Abgaben": "Wirtschaft & Finanzen",
    "Außenwirtschaft": "Wirtschaft & Finanzen",
    "Landwirtschaft und Ernährung": "Wirtschaft & Finanzen",
    "Energie": "Energie & Klima",
    "Umwelt": "Energie & Klima",
    "Verteidigung": "Verteidigung",
    "Innere Sicherheit": "Innere Sicherheit",
    "Recht": "Justiz",
    "Medien, Kommunikation und Informationstechnik": "Digitales",
    "Gesundheit": "Gesundheit",
    "Bildung und Erziehung": "Bildung",
    "Wissenschaft, Forschung und Technologie": "Bildung",
    "Kultur": "Bildung",
    "Sport, Freizeit und Tourismus": "Bildung",
    "Verkehr": "Verkehr",
    "Außenpolitik und internationale Beziehungen": "Außenpolitik",
    "Europapolitik und Europäische Union": "Außenpolitik",
    "Entwicklungspolitik": "Außenpolitik",
    "Staat und Verwaltung": "Staat & Demokratie",
    "Politisches Leben, Parteien": "Staat & Demokratie",
    "Bundestag": "Staat & Demokratie",
    "Deutsche Einheit / Innerdeutsche Beziehungen (bis 1990)": "Staat & Demokratie",
}

_STAAT = ("Staat & Demokratie",)
_WIRTSCHAFT = ("Wirtschaft & Finanzen",)
#: Haushalt Einzelplan -> Politikfelder, keyed by (Wahlperiode, Einzelplan).
#: The Bundestag recuts ministries between Wahlperioden, so the number alone
#: does not say what an Einzelplan is about. Checked against the Einzelplan
#: headings of the WP 20 and 21 sittings in the cache (2026-10-04) and, for WP
#: 18 and 19, of the budget weeks 18/68-71 (Nov 2014) and 19/63-66 (Nov 2018)
#: (A3 pilot census, 2026-10-20), plus WP 18 Einzelplan 21 from the sittings 18/138
#: and 18/201 (2026-11-18); a pair not listed here is stored as
#: ``einzelplan_unknown``. Bau sat with Umwelt in WP 18 and with Inneres in WP 19
#: and counts for Soziales, as the DIP Sachgebiet does.
EINZELPLAN_TO_POLITIKFELDER: dict[tuple[str, str], tuple[str, ...]] = {
    # Wahlperiode 18: Union and SPD
    ("18", "01"): _STAAT,  # Bundespräsident und Bundespräsidialamt
    ("18", "02"): _STAAT,  # Deutscher Bundestag
    ("18", "03"): _STAAT,  # Bundesrat
    ("18", "04"): _STAAT,  # Bundeskanzlerin und Bundeskanzleramt
    ("18", "05"): ("Außenpolitik",),  # Auswärtiges Amt
    ("18", "06"): ("Innere Sicherheit", "Migration"),  # Inneres
    ("18", "07"): ("Justiz",),  # Justiz und Verbraucherschutz
    ("18", "08"): _WIRTSCHAFT,  # Finanzen
    ("18", "09"): ("Wirtschaft & Finanzen", "Energie & Klima"),  # Wirtschaft und Energie
    ("18", "10"): _WIRTSCHAFT,  # Ernährung und Landwirtschaft
    ("18", "11"): ("Soziales",),  # Arbeit und Soziales
    ("18", "12"): ("Verkehr", "Digitales"),  # Verkehr und digitale Infrastruktur
    ("18", "14"): ("Verteidigung",),
    ("18", "15"): ("Gesundheit",),
    ("18", "16"): ("Energie & Klima", "Soziales"),  # Umwelt, Naturschutz, Bau und Reaktorsicherheit
    ("18", "17"): ("Soziales",),  # Familie, Senioren, Frauen und Jugend
    ("18", "19"): _STAAT,  # Bundesverfassungsgericht
    ("18", "20"): _STAAT,  # Bundesrechnungshof
    ("18", "21"): ("Digitales",),  # Bundesbeauftragte für den Datenschutz und die Informationsfreiheit
    ("18", "23"): ("Außenpolitik",),  # wirtschaftliche Zusammenarbeit und Entwicklung
    ("18", "30"): ("Bildung",),  # Bildung und Forschung
    ("18", "32"): _WIRTSCHAFT,  # Bundesschuld
    ("18", "60"): _WIRTSCHAFT,  # Allgemeine Finanzverwaltung
    # Wahlperiode 19: Union and SPD
    ("19", "01"): _STAAT,
    ("19", "02"): _STAAT,
    ("19", "03"): _STAAT,
    ("19", "04"): _STAAT,
    ("19", "05"): ("Außenpolitik",),
    ("19", "06"): ("Innere Sicherheit", "Migration", "Soziales"),  # Innern, für Bau und Heimat
    ("19", "07"): ("Justiz",),  # Justiz und Verbraucherschutz
    ("19", "08"): _WIRTSCHAFT,
    ("19", "09"): ("Wirtschaft & Finanzen", "Energie & Klima"),  # Wirtschaft und Energie
    ("19", "10"): _WIRTSCHAFT,  # Ernährung und Landwirtschaft
    ("19", "11"): ("Soziales",),
    ("19", "12"): ("Verkehr", "Digitales"),  # Verkehr und digitale Infrastruktur
    ("19", "14"): ("Verteidigung",),
    ("19", "15"): ("Gesundheit",),
    ("19", "16"): ("Energie & Klima",),  # Umwelt, Naturschutz und nukleare Sicherheit
    ("19", "17"): ("Soziales",),  # Familie, Senioren, Frauen und Jugend
    ("19", "19"): _STAAT,
    ("19", "20"): _STAAT,
    ("19", "21"): ("Digitales",),  # Bundesbeauftragte für den Datenschutz und die Informationsfreiheit
    ("19", "23"): ("Außenpolitik",),
    ("19", "30"): ("Bildung",),  # Bildung und Forschung
    ("19", "32"): _WIRTSCHAFT,
    ("19", "60"): _WIRTSCHAFT,
    # Wahlperiode 20: Ampel
    ("20", "01"): _STAAT,  # Bundespräsident und Bundespräsidialamt
    ("20", "02"): _STAAT,  # Deutscher Bundestag
    ("20", "03"): _STAAT,  # Bundesrat
    ("20", "04"): _STAAT,  # Bundeskanzler und Bundeskanzleramt
    ("20", "05"): ("Außenpolitik",),  # Auswärtiges Amt
    ("20", "06"): ("Innere Sicherheit", "Migration"),  # Inneres und Heimat
    ("20", "07"): ("Justiz",),
    ("20", "08"): _WIRTSCHAFT,  # Finanzen
    ("20", "09"): ("Wirtschaft & Finanzen", "Energie & Klima"),  # Wirtschaft und Klimaschutz
    ("20", "10"): _WIRTSCHAFT,  # Ernährung und Landwirtschaft
    ("20", "11"): ("Soziales",),  # Arbeit und Soziales
    ("20", "12"): ("Verkehr", "Digitales"),  # Digitales und Verkehr
    ("20", "14"): ("Verteidigung",),
    ("20", "15"): ("Gesundheit",),
    ("20", "16"): ("Energie & Klima",),  # Umwelt
    ("20", "17"): ("Soziales",),  # Familie, Senioren, Frauen und Jugend
    ("20", "19"): _STAAT,  # Bundesverfassungsgericht
    ("20", "20"): _STAAT,  # Bundesrechnungshof
    ("20", "21"): ("Digitales",),  # Bundesbeauftragter für den Datenschutz
    ("20", "22"): _STAAT,  # Unabhängiger Kontrollrat
    ("20", "23"): ("Außenpolitik",),  # wirtschaftliche Zusammenarbeit und Entwicklung
    ("20", "25"): ("Soziales",),  # Wohnen, Stadtentwicklung und Bauwesen
    ("20", "30"): ("Bildung",),  # Bildung und Forschung
    ("20", "32"): _WIRTSCHAFT,  # Bundesschuld
    ("20", "60"): _WIRTSCHAFT,  # Allgemeine Finanzverwaltung
    # Wahlperiode 21: Union and SPD
    ("21", "01"): _STAAT,
    ("21", "02"): _STAAT,
    ("21", "03"): _STAAT,
    ("21", "04"): _STAAT,
    ("21", "05"): ("Außenpolitik",),
    ("21", "06"): ("Innere Sicherheit", "Migration"),  # Inneres
    ("21", "07"): ("Justiz",),  # Justiz und Verbraucherschutz
    ("21", "08"): _WIRTSCHAFT,
    ("21", "09"): ("Wirtschaft & Finanzen", "Energie & Klima"),  # Wirtschaft und Energie
    ("21", "10"): _WIRTSCHAFT,  # Landwirtschaft
    ("21", "11"): ("Soziales",),
    ("21", "12"): ("Verkehr",),
    ("21", "14"): ("Verteidigung",),
    ("21", "15"): ("Gesundheit",),
    ("21", "16"): ("Energie & Klima",),  # Umwelt
    ("21", "17"): ("Bildung", "Soziales"),  # Bildung, Familie, Senioren, Frauen und Jugend
    ("21", "19"): _STAAT,
    ("21", "20"): _STAAT,
    ("21", "21"): ("Digitales",),
    ("21", "22"): _STAAT,
    ("21", "23"): ("Außenpolitik",),
    ("21", "24"): ("Digitales", "Staat & Demokratie"),  # Digitales und Staatsmodernisierung
    ("21", "25"): ("Soziales",),
    ("21", "30"): ("Bildung",),  # Forschung, Technologie und Raumfahrt
    ("21", "32"): _WIRTSCHAFT,
    ("21", "60"): _WIRTSCHAFT,
}

#: A dotted outline number ("Einzelplan 1.7" as the top_id of an Einzelplan 17 item)
#: is not an Einzelplan.
_EINZELPLAN_RE = re.compile(r"\bEinzelplan\s+(\d{1,2})\b(?!\.\d)")

#: The blocks of the Aussprache after an election, by DIP's note on the position ("Themenbereiche Recht und
#: Verbraucherschutz"). Each is the remit of a ministry and has the Politikfelder of its Einzelplan
#: (``EINZELPLAN_TO_POLITIKFELDER``). The block of the Bundeskanzleramt in 20/11 names three matters, and each
#: counts as the DIP Sachgebiet does. The Generalaussprache is on no single field and is not here. Every note
#: of 18/10 to 18/12, 19/22 to 19/24, 20/10 to 20/12 and 21/3 to 21/5 is listed (2027-01-02).
THEMENBEREICH_TO_POLITIKFELDER: dict[str, tuple[str, ...]] = {
    "Arbeit und Soziales": ("Soziales",),
    "Außen, Europa und Menschenrechte": ("Außenpolitik",),
    "Bildung und Forschung": ("Bildung",),
    "Bildung, Familie, Frauen, Senioren und Jugend": ("Bildung", "Soziales"),
    "Digitales und Staatsmodernisierung": ("Digitales", "Staat & Demokratie"),
    "Digitales und Verkehr": ("Verkehr", "Digitales"),
    "Ernährung und Landwirtschaft": _WIRTSCHAFT,
    "Familie, Senioren, Frauen und Jugend": ("Soziales",),
    "Finanzen und Haushalt": _WIRTSCHAFT,
    "Forschung, Technologie und Raumfahrt": ("Bildung",),
    "Gesundheit": ("Gesundheit",),
    "Innen": ("Innere Sicherheit", "Migration"),
    "Innen und Heimat": ("Innere Sicherheit", "Migration"),
    "Innen, Bau und Heimat": ("Innere Sicherheit", "Migration", "Soziales"),
    "Landwirtschaft, Ernährung und Heimat": _WIRTSCHAFT,
    "Ostdeutschland, Integration und Kultur (Bundeskanzleramt)": ("Migration", "Bildung", "Staat & Demokratie"),
    "Recht": ("Justiz",),
    "Recht und Verbraucherschutz": ("Justiz",),
    "Umwelt, Klimaschutz, Naturschutz und nukleare Sicherheit": ("Energie & Klima",),
    "Umwelt, Naturschutz und nukleare Sicherheit": ("Energie & Klima",),
    "Umwelt, Naturschutz, Bau und Reaktorsicherheit": ("Energie & Klima", "Soziales"),
    "Umwelt, Naturschutz, nukleare Sicherheit und Verbraucherschutz": ("Energie & Klima",),
    "Verkehr": ("Verkehr",),
    "Verkehr und digitale Infrastruktur": ("Verkehr", "Digitales"),
    "Verteidigung": ("Verteidigung",),
    "Wirtschaft und Energie": ("Wirtschaft & Finanzen", "Energie & Klima"),
    "Wirtschaft und Klimaschutz": ("Wirtschaft & Finanzen", "Energie & Klima"),
    "Wirtschaftliche Zusammenarbeit und Entwicklung": ("Außenpolitik",),
    "Wohnen, Stadtentwicklung und Bauwesen": ("Soziales",),
    "Wohnen, Stadtentwicklung, Bauwesen und Kommunen": ("Soziales",),
}

Tagging = tuple[list[str], str]


def empty_cache() -> dict[str, Any]:
    return {"version": 1, "vorgaenge": {}, "dokumentnummern": {}}


class CacheLoadError(RuntimeError):
    pass


def load_cache(output_dir: Path | str) -> dict[str, Any]:
    """Load v1 data, preserving corrupt content; refuse incompatible or unreadable files."""
    path = cache_path(output_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TypeError("cache must be an object")
        version = data.get("version", 1)
        if type(version) is not int or version != 1:
            raise CacheLoadError(
                f"Unsupported Vorgang cache version {version!r} at {path}. "
                "Fix: use compatible code or restore a version 1 cache; the file is untouched"
            )
        vorgaenge = data["vorgaenge"]
        dokumentnummern = data["dokumentnummern"]
        if not isinstance(vorgaenge, dict) or not isinstance(dokumentnummern, dict):
            raise TypeError("vorgaenge and dokumentnummern must be objects")
    except FileNotFoundError:
        print(
            f"note: no Vorgang cache at {path} yet; Politikfelder stay not_fetched until an online build fills it.",
            file=sys.stderr,
        )
        return empty_cache()
    except OSError as exc:
        raise CacheLoadError(
            f"Cannot read Vorgang cache {path}: {exc}. "
            "Fix: restore read access or restore the cache; the file is untouched"
        ) from exc
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        note = preserve_corrupt(path)
        print(
            f"warning: unreadable {path}: {exc} ({note}); Politikfelder fall back to not_fetched "
            "until an online build refills it.",
            file=sys.stderr,
        )
        return empty_cache()
    # A record or number list of the wrong shape is dropped, not trusted: it counts as a cache miss.
    vorgaenge = {
        str(k): {**v, "sachgebiet": [] if v.get("sachgebiet") is None else v["sachgebiet"]}
        for k, v in vorgaenge.items()
        if isinstance(v, dict)
        and (v.get("sachgebiet") is None or (
            isinstance(v["sachgebiet"], list) and all(isinstance(label, str) for label in v["sachgebiet"])
        ))
    }
    # Keys in the canonical form the lookups use ("21/06561" is "21/6561"); a cache
    # written before numbers were canonicalised keeps its answers, and two spellings
    # of one number keep the union of theirs (an empty answer never erases another).
    canonical: dict[str, list[str]] = {}
    for key, ids in dokumentnummern.items():
        if not isinstance(ids, list):
            continue
        merged = canonical.setdefault(derive.canonical_document_number(key) or str(key), [])
        merged.extend(str(i) for i in ids if str(i) not in merged)
    return {"version": 1, "vorgaenge": vorgaenge, "dokumentnummern": canonical}


def preserve_corrupt(path: Path) -> str:
    """Move a corrupt cache file out of the way to a uniquely named ``.corrupt``
    file, preferably in the private directory, so a later save cannot overwrite
    what it held. Returns a note for the warning."""
    for position, directory in enumerate((registry.private_dir(path), path.parent)):
        kept = None
        try:
            if position == 0:
                registry.ensure_private_dir(directory)
            else:
                directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=directory, prefix=path.name + ".", suffix=".corrupt", delete=False) as handle:
                kept = Path(handle.name)
            path.replace(kept)
            return f"moved to {kept}"
        except OSError:
            if kept is not None:
                try:
                    kept.unlink(missing_ok=True)
                except OSError:
                    pass
    return "left in place"


#: Age after which a temporary cache file in the private directory counts as a
#: killed save's leftover (a full save takes well under a second).
STALE_TEMP_SECONDS = 3600


def cache_path(output_dir: Path | str) -> Path:
    return Path(output_dir) / "data" / "dip-vorgang-cache.json"


def save_cache(output_dir: Path | str, cache: Mapping[str, Any]) -> None:
    """Write the cache atomically (``write_atomic``). Only the Vorgang cache's own
    keys are written: the Drucksache texts that ride along in memory
    (``antrag_text.CACHE_NAMESPACE``) have their own file."""
    own = {key: cache[key] for key in ("version", "vorgaenge", "dokumentnummern") if key in cache}
    text = json.dumps(own, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    write_atomic(cache_path(output_dir), text.encode("utf-8"))


def write_atomic(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` atomically. The temporary file is staged in the private
    directory beside the published tree (``person_registry.private_dir``), so a
    killed build leaves nothing half-written in ``data/``. Only when that
    directory cannot be made or written (a read-only parent of OUTPUT, a directory
    another user left) or is on another file system, where the rename could not be
    atomic, is it staged next to the cache. A temporary file a killed save left in
    either place is removed once it is older than STALE_TEMP_SECONDS (a younger one
    may be a running build's)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    candidates = [path.parent]
    try:
        private = registry.private_dir(path)
        registry.ensure_private_dir(private)
        if private.stat().st_dev == path.parent.stat().st_dev:
            candidates.insert(0, private)
    except OSError:
        pass
    pattern = f".{glob.escape(path.name)}.*.tmp"
    for directory in candidates:
        for stale in directory.glob(pattern):
            try:
                if time.time() - stale.stat().st_mtime > STALE_TEMP_SECONDS:
                    stale.unlink(missing_ok=True)
            except OSError:
                pass  # another build's save took it first
    for staging in candidates:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                "wb", dir=staging, prefix=f".{path.name}.", suffix=".tmp", delete=False
            ) as handle:
                temporary = Path(handle.name)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
                try:
                    temporary.chmod(0o644)  # the published caches are world-readable
                except OSError:
                    pass
            temporary.replace(path)
            return
        except OSError:
            if staging == candidates[-1]:
                raise
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass


def fields_for_sachgebiete(sachgebiete: Iterable[Any]) -> list[str]:
    """The Politikfelder of a Sachgebiet list, in order, without repeats. A label
    outside the 28 known ones is skipped; the mapping test names it."""
    fields: list[str] = []
    for label in sachgebiete or ():
        field = SACHGEBIET_TO_POLITIKFELD.get(str(label))
        if field and field not in fields:
            fields.append(field)
    return fields


def unknown_sachgebiete(cache: Mapping[str, Any]) -> set[str]:
    """Sachgebiet labels in the cache that the mapping does not know."""
    labels: set[str] = set()
    for record in (cache.get("vorgaenge") or {}).values():
        labels.update(str(label) for label in record.get("sachgebiet") or ())
    return labels - set(SACHGEBIET_TO_POLITIKFELD)


def _union(per_vorgang: list[list[str]]) -> list[str]:
    """First Vorgang's fields in its own order, then the others' fields by how
    many Vorgänge carry them (ties: POLITIKFELDER order), at most MAX_TAGS."""
    if not per_vorgang:
        return []
    tags = list(per_vorgang[0])
    counts: Counter[str] = Counter(field for fields in per_vorgang[1:] for field in fields)
    rest = sorted((f for f in counts if f not in tags), key=lambda f: (-counts[f], POLITIKFELDER.index(f)))
    return (tags + rest)[:MAX_TAGS]


def _from_vorgaenge(vorgang_ids: list[str], cache: Mapping[str, Any]) -> tuple[list[str], bool]:
    """(tags, a needed Vorgang is missing from the cache) for ordered ids, lead first."""
    records = cache.get("vorgaenge") or {}
    per_vorgang: list[list[str]] = []
    missing = False
    for vorgang_id in vorgang_ids:
        record = records.get(str(vorgang_id))
        if record is None:
            missing = True
            continue
        fields = fields_for_sachgebiete(record.get("sachgebiet"))
        if fields:
            per_vorgang.append(fields)
    return _union(per_vorgang), missing


#: A number that resolves to more Vorgänge than this (a Plenarprotokoll or a Sammelübersicht;
#: the real cache has numbers with 69) says nothing about any one of them.
MAX_NUMBER_FANOUT = 10
#: A number naming this many Vorgänge or fewer is "narrow". One that names two is an Antrag
#: with the EU paper it comments on, or a Beschlussempfehlung on two Vorlagen, so it counts
#: only where none of the vote's numbers names one Vorgang alone (``_vorgaenge_of_numbers``).
NARROW_NUMBER_FANOUT = 2


def _ranked(id_lists: list[list[str]]) -> list[str]:
    """Vorgang ids ranked by how many of the lists name them (ties: first seen)."""
    counts: Counter[str] = Counter()
    first_seen: dict[str, int] = {}
    for ids in id_lists:
        for vorgang_id in ids:
            counts[vorgang_id] += 1
            first_seen.setdefault(vorgang_id, len(first_seen))
    return sorted(counts, key=lambda v: (-counts[v], first_seen[v]))


def _vorgaenge_of_numbers(
    numbers: Iterable[str], cache: Mapping[str, Any], *, narrow_first: bool = False, in_part: Collection[str] = ()
) -> tuple[list[list[str]], bool]:
    """Tiers of Vorgang ids that Drucksache numbers resolve to, and whether a number is
    missing from the cache. Each tier is ranked by how many numbers name a Vorgang
    (ties: first seen), so the best-supported one leads.

    The last tier holds every number with at most ``MAX_NUMBER_FANOUT`` Vorgänge: a
    huge fan-out says nothing about any one of them. With ``narrow_first`` a tier of
    the narrow numbers (at most ``NARROW_NUMBER_FANOUT`` Vorgänge) comes before it,
    for a vote, whose own Antrag is narrow and whose Beschlussempfehlung is a bundle
    that would pull in Vorgänge the vote is not about. That tier holds only the
    numbers naming a single Vorgang where there is one: a Beschlussempfehlung on two
    rival bills names both, and the vote was on the bill its own Drucksache names.

    A number of ``in_part`` is a paper of which only one item is meant ("18/11472 Nr.
    1.3"), and DIP names the Vorgänge of all its items. In the last tier it adds to
    the rank of a Vorgang another number names, and brings in one of its own only
    when no other number names any."""
    resolved = cache.get("dokumentnummern") or {}
    named: list[list[str]] = []
    whole: set[str] = set()
    missing = False
    for number in numbers:
        if str(number) not in resolved:
            missing = True
            continue
        ids = [str(i) for i in resolved[str(number)] or ()]
        if ids:
            named.append(ids)
            if str(number) not in in_part and len(ids) <= MAX_NUMBER_FANOUT:
                whole.update(ids)
    tiers = []
    if narrow_first:
        own = [ids for ids in named if len(ids) == 1]
        tiers.append(_ranked(own or [ids for ids in named if len(ids) <= NARROW_NUMBER_FANOUT]))
    ranked = _ranked([ids for ids in named if len(ids) <= MAX_NUMBER_FANOUT])
    tiers.append([vorgang_id for vorgang_id in ranked if vorgang_id in whole] or ranked)
    return tiers, missing


def _einzelplan_tags(item: Mapping[str, Any], wahlperiode: str) -> tuple[list[str], bool]:
    """(tags, a named Einzelplan is not in the table) from the item's heading and
    TOP id. In 117 TOPs of the archive (2026-10-09) the Einzelplan is only in
    ``top_id`` ("Einzelplan 04") and the heading is empty."""
    tags: list[str] = []
    unknown = False
    text = f"{item.get('heading') or ''} {item.get('top_id') or ''}"
    for match in _EINZELPLAN_RE.finditer(text):
        fields = EINZELPLAN_TO_POLITIKFELDER.get((wahlperiode, match.group(1).zfill(2)))
        if fields is None:
            unknown = True
            continue
        for field in fields:
            if field not in tags:
                tags.append(field)
    return tags[:MAX_TAGS], unknown


def _themenbereich(note: Any) -> str | None:
    """The remit a DIP note names: "Gesundheit" for "Themenbereich Gesundheit"."""
    match = re.match(r"Themenbereiche?\s+(.+)", derive.clean_text(note))
    return match[1] if match else None


def _themenbereich_tags(item: Mapping[str, Any]) -> list[str]:
    """The Politikfelder of the blocks DIP notes on the item's positions. The note is only on the raw positions."""
    positions = ((item.get("api") or {}).get("raw") or {}).get("positions") or []
    fields = [field for position in positions
              for field in THEMENBEREICH_TO_POLITIKFELDER.get(_themenbereich(position.get("abstract")) or "", ())]
    return list(dict.fromkeys(fields))[:MAX_TAGS]


def unknown_themenbereiche(notes: Iterable[Any]) -> set[str]:
    """The remits in DIP's notes that ``THEMENBEREICH_TO_POLITIKFELDER`` does not know: a new government's."""
    return {remit for note in notes if (remit := _themenbereich(note)) and remit not in THEMENBEREICH_TO_POLITIKFELDER}


def agenda_item_vorgang_ids(item: Mapping[str, Any]) -> list[str]:
    """The item's Vorgang ids, the lead procedure first."""
    procedures, lead = derive.agenda_procedures(item)
    ids = [p["vorgang_id"] for p in procedures]
    if lead is not None:
        ids.remove(lead["vorgang_id"])
        ids.insert(0, lead["vorgang_id"])
    return ids


#: A heading or ``top_id`` that starts with an Einzelplan, after list marks ("a)", "–"), a
#: TOP number ("I.4", "32") or "hier:" (19/63 prints "h ier:").
_EINZELPLAN_FIRST_RE = re.compile(r"(?:[a-z]\)|[–-]|[IVX]+(?:\.\d+)?\b|\d+(?:\.\d+)?\b|h ?ier:|\s)*Einzelplan\b")


def names_einzelplan_first(item: Mapping[str, Any]) -> bool:
    """Whether a TOP is the budget debate of an Einzelplan: its heading or ``top_id``
    starts with one. Its Vorgänge and the Drucksachen it prints are those of the whole
    budget, so its Einzelplan says more about it. A TOP that names an Einzelplan further on (a
    Rechnung des Bundesrechnungshofes among other papers) is not one."""
    return any(_EINZELPLAN_FIRST_RE.match(derive.clean_text(item.get(name))) for name in ("heading", "top_id"))


def reads_cited_numbers(item: Mapping[str, Any], vorgang_ids: list[str], wahlperiode: str) -> bool:
    """Whether a TOP's tags may come from the Drucksache numbers it names: only when
    DIP gives it no Vorgang of its own and it is not a budget TOP whose Einzelplan
    gives a tag (``names_einzelplan_first``). A TOP with Vorgänge but no Sachgebiet is not
    the TOP of the Drucksachen it merely cites (a Sammelübersicht of 17 Vorgänge
    cites dozens of unrelated numbers). ``fetch_targets`` asks for a TOP's numbers
    by the same rule, so no TOP number is fetched that the tagging never reads."""
    return not vorgang_ids and not (names_einzelplan_first(item) and _einzelplan_tags(item, wahlperiode)[0])


def shown(tagging: Tagging) -> list[str]:
    """The tags a page shows. A ``not_fetched`` row is stored as ``untagged`` (every
    vote has a row) but is not "no Politikfeld", so pages show it as nothing at all."""
    tags, source = tagging
    return [] if source == "not_fetched" else tags


def tags_for_agenda_item(item: Mapping[str, Any], cache: Mapping[str, Any], *, wahlperiode: str) -> Tagging:
    """Tags and source of one Tagesordnungspunkt.

    The order is sachgebiet (its Vorgänge), drucksache (the Drucksache numbers
    it names), einzelplan (its heading or ``top_id``), then untagged; a TOP that
    starts with an Einzelplan takes that first, since its Vorgänge and Drucksachen
    are those of the whole budget (``names_einzelplan_first``). A block of the Aussprache
    after an election takes the remit DIP notes on it (themenbereich): its Vorgang is that of the
    whole Regierungserklärung. A rule that finds no
    field falls through to the next, so a Vorgang DIP has not yet given a
    Sachgebiet does not end the search. When nothing yields a tag and a needed
    cache entry is missing, the source is ``not_fetched`` instead of ``untagged``.
    """
    if names_einzelplan_first(item) and (tags := _einzelplan_tags(item, wahlperiode)[0]):
        return tags, "einzelplan"
    if tags := _themenbereich_tags(item):
        return tags, "themenbereich"
    missing = False
    ids = agenda_item_vorgang_ids(item)
    tags, ids_missing = _from_vorgaenge(ids, cache)
    missing |= ids_missing
    if tags:
        return tags, "sachgebiet"

    if reads_cited_numbers(item, ids, wahlperiode):
        numbers = derive.item_document_numbers(item, wahlperiode)
        in_part = {derive.canonical_document_number(doc.get("dokumentnummer"))
                   for doc in derive.xml_drucksachen(item) if doc.get("in_part")}
        (number_ids,), numbers_missing = _vorgaenge_of_numbers(numbers, cache, in_part=in_part)
        missing |= numbers_missing
        tags, ids_missing = _from_vorgaenge(number_ids, cache)
        missing |= ids_missing
        if tags:
            return tags, "drucksache"

    tags, unknown = _einzelplan_tags(item, wahlperiode)
    if tags:
        return tags, "einzelplan"
    if missing:
        return [UNTAGGED], "not_fetched"
    if unknown:
        return [UNTAGGED], "einzelplan_unknown"
    return [UNTAGGED], "untagged"


def vote_document_numbers(vote: Mapping[str, Any], wahlperiode: str = "") -> list[str]:
    """The Drucksache numbers a vote names that can belong to its sitting (the roll-call
    scraper reads every ``12/345``-shaped string, so "76/787" turns up)."""
    numbers: list[str] = []
    for number in vote.get("document_numbers") or ():
        text = derive.canonical_document_number(number)
        if text and text not in numbers and derive.plausible_document_number(text, wahlperiode):
            numbers.append(text)
    return numbers


def tags_for_vote(
    vote: Mapping[str, Any],
    linked_item_tags: Iterable[Tagging],
    cache: Mapping[str, Any],
    *,
    wahlperiode: str = "",
    linked_vorgang_ids: Iterable[str] = (),
    decided_vorgang_ids: Iterable[str] = (),
) -> Tagging:
    """Tags and source of one vote.

    First the Vorgang DIP records the decision on the vote under
    (``decided_vorgang_ids``), then those the vote's own Drucksache numbers name
    (source ``drucksache`` for both), so a vote on one Vorgang of a bundled TOP does
    not inherit the others' fields; then the union of the TOPs it is linked to
    (source ``top``); then untagged, or ``not_fetched`` when a needed cache entry is
    missing. While the decided Vorgang itself is missing the vote is ``not_fetched`` at
    once: its numbers and TOPs can name another Vorgang. A Beschlussempfehlung or Sammelübersicht number can name Vorgänge the
    vote is not about; when some of the resolved Vorgänge are among those of the TOPs
    the vote sits under (``linked_vorgang_ids``), only those count.
    """
    tags, decided_missing = _from_vorgaenge(list(decided_vorgang_ids), cache)
    if tags:
        return tags, "drucksache"
    if decided_missing:
        return [UNTAGGED], "not_fetched"
    tiers, missing = _vorgaenge_of_numbers(vote_document_numbers(vote, wahlperiode), cache, narrow_first=True)
    linked = {str(i) for i in linked_vorgang_ids}
    # A tier that holds a Vorgang of the vote's TOP is about that TOP and comes first, narrowed
    # to those Vorgänge; the other tiers follow. The first tier that yields a tag wins.
    ordered = [t for t in tiers if linked & set(t)] + [t for t in tiers if not linked & set(t)]
    for tier in ordered:
        number_ids = [i for i in tier if i in linked] if linked & set(tier) else tier
        tags, ids_missing = _from_vorgaenge(number_ids, cache)
        missing |= ids_missing
        if tags:
            return tags, "drucksache"

    per_item: list[list[str]] = []
    for item_tags, source in linked_item_tags:
        if source == "not_fetched":
            missing = True
        elif item_tags and item_tags != [UNTAGGED]:
            per_item.append(list(item_tags))
    union: list[str] = []
    for tags_of_item in per_item:
        for field in tags_of_item:
            if field not in union:
                union.append(field)
    if union:
        return union[:MAX_TAGS], "top"
    return [UNTAGGED], "not_fetched" if missing else "untagged"


#: What ``vote_vorgang_ids`` says of a vote's context (``votes.context_state``):
#: ``resolved``, DIP's decision on the vote or else its narrow numbers name Vorgänge and
#: every one has a cached record, and the cache knows all numbers that were read;
#: ``not_fetched``, at least one Vorgang or Drucksache is not in the cache (offline build,
#: failed fetch): a named Vorgang has no record, or one of the numbers read is missing,
#: whether or not the others name a Vorgang; rows that are known are still listed;
#: ``none``, DIP names no Vorgang for the vote, the cache knows every number and none
#: names a Vorgang narrowly.
ContextState = Literal["resolved", "none", "not_fetched"]
CONTEXT_STATES: tuple[str, ...] = get_args(ContextState)


class VoteContext(NamedTuple):
    """``vote_vorgang_ids``'s answer: the Vorgänge, best first, and its state."""

    vorgang_ids: list[str]
    state: ContextState


def _names_vorgang(vote: Mapping[str, Any], record: Mapping[str, Any]) -> bool:
    """Whether the vote's own words name the Vorgang: a vote on an Entschließungsantrag, which
    also lists the papers of the debate, or the title of the bill two were merged into (767)."""
    text = derive.clean_text(vote.get("description") or vote.get("title")).casefold()
    if text.startswith("Entschließungsantrag".casefold()):
        return record.get("vorgangstyp") == derive.ENTSCHLIESSUNGSANTRAG
    title = derive.clean_text(record.get("titel")).casefold()
    return bool(title) and title.removeprefix("gesetz ") in text


def vote_vorgang_ids(
    vote: Mapping[str, Any],
    cache: Mapping[str, Any],
    *,
    wahlperiode: str = "",
    linked_vorgang_ids: Iterable[str] = (),
    decided_vorgang_ids: Iterable[str] = (),
) -> VoteContext:
    """The Vorgänge a vote is about, for its prose context, and the state of that
    answer (one of CONTEXT_STATES).

    Where DIP records its decision on the vote under a Vorgang (``decided_vorgang_ids``),
    that is the answer and the numbers are not read: they also name what DIP decided
    apart, the law an Entschließungsantrag belongs to or a rival bill. Else only the
    narrow tier of the vote's Drucksache numbers counts (those naming one
    Vorgang, else those naming two), narrowed to the Vorgänge of the TOPs the vote
    sits under when the two meet. The wide tier, which
    ``tags_for_vote`` may still fall back to, is never used: a Beschlussempfehlung
    bundle would show the abstracts of Vorgänge the vote is not about. Where a vote's
    tags come from the narrow tier, both pick the same Vorgänge. A Vorgang id can be
    resolved while its own record is not in the cache yet, or while another of the
    vote's numbers is not; the ids are kept and the state is ``not_fetched`` (D7), so
    a cache that lost one number fails the replay guard. Of several Vorgänge the one the
    vote names (``_names_vorgang``) comes first."""
    ids, missing = list(decided_vorgang_ids), False
    if not ids:
        (narrow, _wide), missing = _vorgaenge_of_numbers(
            vote_document_numbers(vote, wahlperiode), cache, narrow_first=True
        )
        linked = {str(i) for i in linked_vorgang_ids}
        ids = [i for i in narrow if i in linked] if linked & set(narrow) else narrow
    if ids:
        records = cache.get("vorgaenge") or {}
        if len(ids) > 1:
            ids.sort(key=lambda vorgang_id: not _names_vorgang(vote, records.get(vorgang_id) or {}))
        complete = not missing and all(i in records for i in ids)
        return VoteContext(ids, "resolved" if complete else "not_fetched")
    return VoteContext([], "not_fetched" if missing else "none")


vote_key = derive.vote_identity


def vote_linked_vorgang_ids(report: Mapping[str, Any]) -> dict[str, list[str]]:
    """The Vorgang ids of every TOP a vote sits under, keyed by ``vote_key``: the
    union over all of them, so a vote cited under two TOPs gets one answer."""
    linked_ids: dict[str, list[str]] = {}
    for item in report.get("agenda_items") or []:
        for vote in derive.item_votes(item):
            linked_ids.setdefault(vote_key(vote), []).extend(agenda_item_vorgang_ids(item))
    return linked_ids


def report_vote_vorgaenge(report: Mapping[str, Any], cache: Mapping[str, Any]) -> dict[str, VoteContext]:
    """``vote_vorgang_ids`` of every vote of one sitting report, keyed by ``vote_key``.
    Persist stores the answer (``vote_proceedings``), and the panels read the
    stored one."""
    wahlperiode = derive.report_wahlperiode(report)
    linked_ids = vote_linked_vorgang_ids(report)
    decided_ids = dip_decisions.decided_vorgang_ids(report)
    return {
        vote_key(vote): vote_vorgang_ids(
            vote, cache, wahlperiode=wahlperiode, linked_vorgang_ids=linked_ids.get(vote_key(vote), ()),
            decided_vorgang_ids=decided_ids.get(vote_key(vote), ()),
        )
        for _item, vote in derive.iter_report_votes(report)
    }


def report_politikfelder(
    report: Mapping[str, Any], cache: Mapping[str, Any]
) -> tuple[list[Tagging], dict[Any, Tagging]]:
    """Tags of every agenda item (a list parallel to ``report["agenda_items"]``)
    and of every vote (keyed by ``vote_key``) of one sitting report. A vote cited
    under several TOPs takes the union over all of them, so persist and render
    agree on one answer."""
    wahlperiode = derive.report_wahlperiode(report)
    item_tags: list[Tagging] = []
    linked: dict[Any, list[Tagging]] = {}
    linked_ids = vote_linked_vorgang_ids(report)
    decided_ids = dip_decisions.decided_vorgang_ids(report)
    for item in report.get("agenda_items") or []:
        tagging = tags_for_agenda_item(item, cache, wahlperiode=wahlperiode)
        item_tags.append(tagging)
        for vote in derive.item_votes(item):
            linked.setdefault(vote_key(vote), []).append(tagging)
    vote_tags: dict[Any, Tagging] = {}
    for _item, vote in derive.iter_report_votes(report):
        key = vote_key(vote)
        vote_tags[key] = tags_for_vote(
            vote, linked.get(key, []), cache, wahlperiode=wahlperiode, linked_vorgang_ids=linked_ids.get(key, ()),
            decided_vorgang_ids=decided_ids.get(key, ()),
        )
    return item_tags, vote_tags


def fetch_targets(reports: Iterable[Mapping[str, Any]], cache: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """What an online build still has to fetch for ``reports``.

    Returns (Vorgang ids, Drucksache numbers). Ids: every id the TOPs name that
    is missing from the cache, plus cached ones still without a Sachgebiet (DIP
    may have filled it since), plus the Vorgänge a vote's context reads
    (``report_vote_vorgaenge``) that have no record or an empty abstract.

    Numbers: those of every vote, and of every TOP whose tags may come from them
    (``reads_cited_numbers``), that the cache has not resolved, plus the Vorgänge
    already resolved numbers name. A number naming more than ``MAX_NUMBER_FANOUT``
    asks for none: nothing reads them (``_vorgaenge_of_numbers``), and they are mostly
    oral questions and petitions, which DIP gives no Sachgebiet, so every build would
    ask again (13,908 of 17,180 ids on 2026-12-23, more than DIP answers in one go).
    """
    records = cache.get("vorgaenge") or {}
    resolved = cache.get("dokumentnummern") or {}
    ids: list[str] = []
    numbers: list[str] = []

    def want_id(vorgang_id: str) -> None:
        record = records.get(vorgang_id)
        if (record is None or not record.get("sachgebiet")) and vorgang_id not in ids:
            ids.append(vorgang_id)

    def want_number(number: str) -> None:
        # A number DIP has not yet linked to a Vorgang resolves to [] and is asked again.
        if not resolved.get(number) and number not in numbers:
            numbers.append(number)
        ids_named = resolved.get(number) or ()
        if len(ids_named) <= MAX_NUMBER_FANOUT:
            for vorgang_id in ids_named:
                want_id(str(vorgang_id))

    for report in reports:
        wahlperiode = derive.report_wahlperiode(report)
        for item in report.get("agenda_items") or []:
            vorgang_ids = agenda_item_vorgang_ids(item)
            for vorgang_id in vorgang_ids:
                want_id(vorgang_id)
            if not reads_cited_numbers(item, vorgang_ids, wahlperiode):
                continue
            for number in derive.item_document_numbers(item, wahlperiode):
                want_number(number)
        for _item, vote in derive.iter_report_votes(report):
            for number in vote_document_numbers(vote, wahlperiode):
                want_number(number)
        # DIP often adds an abstract after the Sachgebiet (D11): ask again for the
        # Vorgänge a vote's context shows while theirs is empty.
        for context in report_vote_vorgaenge(report, cache).values():
            for vorgang_id in context.vorgang_ids:
                record = records.get(vorgang_id)
                if (record is None or not record.get("abstract")) and vorgang_id not in ids:
                    ids.append(vorgang_id)
    return ids, numbers
