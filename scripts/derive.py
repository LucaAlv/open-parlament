"""Values derived from the raw fields of a cached report.

A cached dossier report is a snapshot of what the parser knew when it was
written. Anything that can be worked out from its raw fields (counts, names,
roles) is worked out here, at persist time *and* at render time, and the value
the report cached for it is ignored. A correction to a rule below therefore
reaches the database and the pages with ``--offline --repersist`` and never
needs a re-fetch, and a stale cached report cannot render a value the stored
rows disagree with (plan E2).

Each function follows the CONTEXT.md entry of the same term.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, Mapping, Protocol, TypeVar
from urllib.parse import urlsplit

import protocol_text
import publication_state as publication
from stable_ids import canonical_dip_person_id, document_issuer, document_number, vote_member_occurrence_id

#: The Stimmen a Mehrheitsvotum is chosen among. "nicht abgegeben" (key
#: "absent") is not a Stimme.
MAJORITY_KEYS = ("yes", "no", "abstain")


class CountedItem(Protocol):
    @property
    def top_id(self) -> str | None: ...
    @property
    def heading(self) -> str | None: ...
    @property
    def speech_count(self) -> int: ...


Item = TypeVar("Item", bound=CountedItem)


def busiest_items(items: Iterable[Item], limit: int = 4) -> list[Item]:
    """The agenda items of a Sitzung with the most Reden, most first; those with
    equally many stay in the order of the sitting. An item the Bundestag
    interrupted and resumed counts once, with the Reden of all its parts."""
    return sorted(_resumed_items_joined(items), key=lambda item: item.speech_count, reverse=True)[:limit]


def _resumed_items_joined(items: Iterable[Item]) -> list[Item]:
    blocks = list(items)
    return [
        blocks[parts[0]] if len(parts) == 1
        else replace(blocks[parts[0]], speech_count=sum(blocks[part].speech_count for part in parts))
        for parts in resumed_parts((item.top_id, item.heading) for item in blocks)
    ]


def resumed_parts(blocks: Iterable[tuple[str | None, str | None]]) -> list[list[int]]:
    """Which blocks of a Sitzung are one agenda item: the positions of its parts,
    items in the order of their first part. ``blocks`` are label and heading.

    The XML prints one block per part of an interrupted item. A block is a later
    part when it has the label of an earlier one and the same heading; without a
    heading, or with one that ends in "(Fortsetzung der Aussprache)", it goes on
    with the newest item of that label. The label alone does not say
    so: in a budget week many Einzelpläne stand under one Tagesordnungspunkt, each
    with its own heading."""
    joined: list[list[int]] = []
    of_heading: dict[tuple[str, str], list[int]] = {}
    newest: dict[str, list[int]] = {}
    for position, (top_id, raw_heading) in enumerate(blocks):
        label, heading = (" ".join((text or "").split()) for text in (top_id, raw_heading))
        continues = not heading or heading.endswith("(Fortsetzung der Aussprache)")
        parts = newest.get(label) if continues else of_heading.get((label, heading))
        if not label or parts is None:
            parts = []
            joined.append(parts)
        parts.append(position)
        of_heading.setdefault((label, heading), parts)
        newest[label] = parts
    return joined


# ``resumed_parts`` in SQL: item_parts names for each block (agenda_items.id) the
# first block of its item. A metric's or recipe's ``sql`` must run as it stands on
# the release, so the rule is written twice; a test holds the two together. Goes
# behind WITH RECURSIVE.
ITEM_PARTS_CTE = (
    "blocks AS (\n"
    "  SELECT id, COALESCE(top_id, '') AS label,\n"
    "         COALESCE(heading, '') = '' OR heading GLOB '*(Fortsetzung der Aussprache)' AS continues,\n"
    "         LAG(id) OVER (PARTITION BY protocol_id, top_id ORDER BY item_index) AS previous_id,\n"
    "         FIRST_VALUE(id) OVER (PARTITION BY protocol_id, top_id, heading ORDER BY item_index) AS first_id\n"
    "  FROM agenda_items\n"
    "),\n"
    "earlier_parts AS MATERIALIZED (\n"
    "  SELECT id, CASE WHEN label = '' THEN NULL WHEN continues THEN previous_id ELSE NULLIF(first_id, id) END AS earlier_id\n"
    "  FROM blocks\n"
    "),\n"
    "item_parts AS (\n"
    "  SELECT id AS part_id, id AS item_id FROM earlier_parts WHERE earlier_id IS NULL\n"
    "  UNION ALL\n"
    "  SELECT ep.id, ip.item_id FROM item_parts ip JOIN earlier_parts ep ON ep.earlier_id = ip.part_id\n"
    ")"
)


def majority_vote(counts: Mapping[str, Any] | None) -> str | None:
    """Mehrheitsvotum of one Zusammenschluss in one namentliche Abstimmung.

    The Stimme most of its MdBs gave among Ja, Nein and Enthaltung (a plurality:
    40 Ja / 35 Nein / 25 Enthaltung is Ja). ``None`` when the top count is
    shared by two or more Stimmen, and when no MdB of the Zusammenschluss voted.
    """
    cast = {key: int((counts or {}).get(key) or 0) for key in MAJORITY_KEYS}
    top = max(cast.values())
    if top == 0:
        return None
    leaders = [key for key, count in cast.items() if count == top]
    return leaders[0] if len(leaders) == 1 else None


# v1 coverage starts with the first Wahlperiode that has structured
# Plenarprotokoll XML (PRODUCT.md, "v1 coverage"). The backfill (D3), the
# coverage sentences, the seats from the MdB-Stammdaten and the release check
# start from it. The facts periods do not: they judge from the earliest stored
# sitting, so a build's completeness does not depend on how it was invoked.
V1_FIRST_WAHLPERIODE = 18


# --- Zusammenschluss ---------------------------------------------------------

GRUPPE_DIE_LINKE = "Gruppe Die Linke"
GRUPPE_BSW = "Gruppe BSW"

#: Casefolded spelling -> the one name a parties row carries. A Gruppe is its
#: own kind of Zusammenschluss (CONTEXT.md), never a Fraktion: the sources spell
#: it "Gruppe BSW", "BSW (Gruppe)" and, in the XML of a Rede, plain "BSW" (the
#: BSW only ever sat in the Bundestag as a Gruppe). The WP 20 Gruppe Die Linke
#: stays apart from the Fraktion Die Linke of WP 21.
_SPELLINGS = {
    "b90/grüne": "BÜNDNIS 90/DIE GRÜNEN",
    "grüne": "BÜNDNIS 90/DIE GRÜNEN",
    "bündnis 90/die grünen": "BÜNDNIS 90/DIE GRÜNEN",
    # Spellings the WP 18/19 XML prints (A3 pilot census, docs/plans/a3-pilot.md);
    # only observed ones, no fuzzy whitespace folding that could merge names.
    "bündnis 90/die grüne n": "BÜNDNIS 90/DIE GRÜNEN",
    "bündnis 90/ die grünen": "BÜNDNIS 90/DIE GRÜNEN",
    # Printed in the cached XML where no unit is read yet (Inhaltsverzeichnis,
    # Rednerliste, an 18/144 annex); listed so printed_fraktion accepts them if a
    # Rede ever prints them.
    "bündnis90/die grünen": "BÜNDNIS 90/DIE GRÜNEN",
    "cdu/ csu": "CDU/CSU",
    "linke": "Die Linke",
    "die linke": "Die Linke",
    "fraktionslose": "fraktionslos",
    "fraktionslos": "fraktionslos",
    "gruppe die linke": GRUPPE_DIE_LINKE,
    "die linke (gruppe)": GRUPPE_DIE_LINKE,
    "linke (gruppe)": GRUPPE_DIE_LINKE,
    "gruppe bsw": GRUPPE_BSW,
    "bsw (gruppe)": GRUPPE_BSW,
    "bsw": GRUPPE_BSW,
}
#: The names a merged record can be made of (see ``zusammenschluss``).
_KNOWN = frozenset(
    {"SPD", "CDU/CSU", "AfD", "FDP", "BÜNDNIS 90/DIE GRÜNEN", "Die Linke", GRUPPE_DIE_LINKE, GRUPPE_BSW, "fraktionslos"}
)


def clean_text(value: Any) -> str:
    """Text with non-breaking spaces and runs of whitespace collapsed to single spaces."""
    return protocol_text.collapse_whitespace(str(value if value is not None else ""))


def clamp_text(value: str, limit: int) -> str:
    value = clean_text(value)
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def vote_member_key(vote_id: Any, member: Mapping[str, Any]) -> str | None:
    """Stable occurrence key for one member row in a roll-call vote."""
    vote_id_clean = clean_text(vote_id) or None
    if vote_id_clean is None:
        return None
    name = clean_text(member.get("name")) or None
    faction = zusammenschluss(member.get("faction")) or "Unbekannt"
    return vote_member_occurrence_id(vote_id_clean, name, faction)


def _known(text: str) -> str | None:
    name = _SPELLINGS.get(text.casefold(), text)
    return name if name in _KNOWN else None


def is_mdb_funktion(funktion: Any) -> bool:
    """Whether a DIP ``funktion`` list marks an MdB (CONTEXT.md): "MdB" as an
    exact value. A substring test also matched "MdBR" and "Stellv. MdBR" and
    listed Bundesrat members as MdBs (151 for WP 21 on 2026-10-30).

    DIP's ``funktion`` is the current office only, so an MdB who is also
    Parl. Staatssekretär or Bundesminister does not carry "MdB" here, and it gives
    no Mandat end date: an MdB who left during the Wahlperiode still counts. Who
    sits today is therefore read elsewhere (``persons.memberships``)."""
    return "MdB" in {str(value).strip() for value in funktion or []}


def zusammenschluss(value: Any) -> str | None:
    """The name of a Zusammenschluss as a parties row carries it, from any
    spelling the sources use; other names pass through unchanged.

    ``None`` when there is nothing to name: no value, or a value that is two
    names run together. Bundestag's XML has such merged records ("SPDSPD" for
    one person written twice, "SPDCDU/CSU" for two people folded into one
    element). The first is one name, the second cannot be resolved from the
    string alone.
    """
    text = clean_text(value)
    if not text:
        return None
    if text.casefold() in _SPELLINGS:
        return _SPELLINGS[text.casefold()]
    for cut in range(1, len(text)):
        left, right = _known(text[:cut]), _known(text[cut:])
        if left and right:
            return left if left == right else None
    return text


class UnknownFraktionError(ValueError):
    """A ``<fraktion>`` value that names no Zusammenschluss we know."""


#: What an operator does about an UnknownFraktionError, for every path that reports one.
UNKNOWN_FRAKTION_FIX = ("add the spelling to derive._SPELLINGS if it names a known Zusammenschluss, "
                        "and record the source error in docs/source-errors.md")


def printed_fraktion(value: Any, role: Any = None) -> str | None:
    """The ``<fraktion>`` of one Rede or Beitrag as the protocol prints it, once
    checked against the Zusammenschlüsse we know, so no stray string becomes a
    group of its own in a per-Fraktion count.

    A known name in any spelling, or a merged record of known names (which
    ``zusammenschluss`` reads as nothing), is kept as printed. Two source errors
    are read as what they mean: spoken text after the name and a colon (18/222,
    "CDU/CSU: Ich glaube, ...", docs/source-errors.md C6) is the name, and a
    Land's name beside a Bundesrat member who speaks for it (19/60, "Bremen" for
    "Bürgermeister (Bremen)", E7) is no Fraktion, as the other Bundesrat Reden
    print none. Any other value raises UnknownFraktionError."""
    text = clean_text(value)
    if not text:
        return None
    name = zusammenschluss(text)
    if name is None or name in _KNOWN:
        return text
    head, colon, _ = text.partition(":")
    if colon and _known(clean_text(head)):
        return clean_text(head)
    role_text_ = clean_text(role)
    if re.fullmatch(_LAENDER, text) and side_of_role(role_text_) == "bundesrat" and role_text_.endswith(f"({text})"):
        return None
    raise UnknownFraktionError(f"unknown Fraktion {text!r}")


#: The day the Fraktion Die Linke ended (2023-12-06). The Gruppe Die Linke was
#: recognised only on 2024-02-02; in between the protocols label its 38 MdBs
#: fraktionslos, and the MdB-Stammdaten agree (C1 plan, F4). The XML of a Rede
#: spells both "Die Linke", so a WP 20 Rede naming Die Linke on or after this
#: day is a Gruppe Die Linke Rede. No Rede names Die Linke between the two
#: dates, so which of them the rule uses re-files none. WP 21 has a Fraktion
#: Die Linke again.
DIE_LINKE_FRAKTION_ENDED = "2023-12-06"


VOTE_COUNT_KEYS = ("yes", "no", "abstain", "absent")


def merge_fractions(fractions: Iterable[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """The fraction rows of one namentliche Abstimmung, one per Zusammenschluss.

    Rows that name the same Zusammenschluss under two spellings ("Gruppe BSW",
    "BSW (Gruppe)") are one row: their counts add. Persistence, the vote panel
    and the votes archive all go through this, so none of them can show a
    Mehrheitsvotum that another does not hold. Rows come back in first-seen
    order, named as ``zusammenschluss`` names them ("Unbekannt" for none).
    """
    merged: dict[str, dict[str, Any]] = {}
    for fraction in fractions or []:
        counts = fraction.get("counts") or {}
        row = merged.setdefault(
            zusammenschluss(fraction.get("name")) or "Unbekannt",
            {"counts": {key: 0 for key in VOTE_COUNT_KEYS}, "total": 0},
        )
        for key in VOTE_COUNT_KEYS:
            row["counts"][key] += int(counts.get(key) or 0)
        row["total"] += int(fraction.get("total") or 0)
    return [{"name": name, **row} for name, row in merged.items()]


def member_group(member: Mapping[str, Any]) -> str:
    """The group a roll-call member's Stimme counts for: the one the MdB-Stammdaten
    prove (``refile_vote_members``), else the one the page lists."""
    return member.get("refiled_to") or zusammenschluss(member.get("faction")) or "Unbekannt"


def filed_fractions(vote: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The vote's fraction rows (``merge_fractions``) with each re-filed member's
    Stimme moved from the group the page lists to ``member_group``. A group left
    with nobody loses its row; a group the page has no row for gets one at the
    end. The vote's own fields stay what the page printed, so this is computed
    afresh on every read and can't be applied twice."""
    rows = {row["name"]: row for row in merge_fractions(vote.get("fractions"))}
    emptied = set()
    for member in vote.get("members") or []:
        if not member.get("refiled_to"):
            continue
        listed = zusammenschluss(member.get("faction")) or "Unbekannt"
        for name, step in ((listed, -1), (member["refiled_to"], 1)):
            row = rows.setdefault(name, {"name": name, "counts": {key: 0 for key in VOTE_COUNT_KEYS}, "total": 0})
            row["counts"][member["vote"]] += step
            row["total"] += step
        emptied.add(listed)
    return [row for row in rows.values() if row["total"] or row["name"] not in emptied]


def vote_groups_cover_total(vote: Mapping[str, Any]) -> bool:
    """Whether the vote's fraction rows, fraktionslos and Unbekannt included,
    add up to its total on every count. Only then can a claim about the whole
    vote ("Niemand stimmt anders …", an Abweichler count) rest on its groups: a
    Zusammenschluss missing from both the rows and the Einzelstimmen leaves the
    others complete. No total, no fraction row or a count the total does not
    hold as a number covers nothing. Four zeros are no total either: a
    roll-call's counts add up to the seats, and reports parsed before 0.32
    padded a listing without chart values with 0 (persist stores them NULL)."""
    total = vote.get("total") or {}
    rows = filed_fractions(vote)
    if not total or not rows or all(total.get(key) == 0 for key in VOTE_COUNT_KEYS):
        return False
    return all(
        isinstance(total.get(key), int) and not isinstance(total.get(key), bool)
        and sum(row["counts"][key] for row in rows) == total[key]
        for key in VOTE_COUNT_KEYS
    )


def speech_zusammenschluss(speaker: Mapping[str, Any] | None, protocol: Mapping[str, Any] | None = None) -> str | None:
    """The Zusammenschluss the Plenarprotokoll names beside a Redner for one
    Rede: ``zusammenschluss`` of the raw string, told apart by the Sitzung when
    the same spelling names two Zusammenschlüsse (WP 20 Gruppe Die Linke against
    the Fraktion Die Linke)."""
    name = zusammenschluss((speaker or {}).get("fraktion"))
    if name == "Die Linke" and protocol:
        wahlperiode = str(protocol.get("dokumentnummer") or "").split("/")[0]
        if wahlperiode == "20" and str(protocol.get("datum") or "") >= DIE_LINKE_FRAKTION_ENDED:
            return GRUPPE_DIE_LINKE
    return name


# --- Redner ------------------------------------------------------------------


def redner_ids(value: Any) -> list[str]:
    """The ids in a ``<redner id>`` attribute. Bundestag's merged records carry
    two in one attribute ("11005217 999990074"); the first is the person."""
    return str(value if value is not None else "").split()


def first_redner_id(value: Any) -> str | None:
    ids = redner_ids(value)
    return ids[0] if ids else None


def undouble(text: Any) -> str | None:
    """A name with every word made of two identical halves halved
    ("SvenjaSvenja SchulzeSchulze" -> "Svenja Schulze"): the XML of a merged
    record writes each name field twice. Names start with a capital, so a real
    word never has two identical halves."""
    words = str(text if text is not None else "").split()
    if not words:
        return None
    halved = [word[: len(word) // 2] if len(word) % 2 == 0 and word[: len(word) // 2] == word[len(word) // 2 :] else word for word in words]
    return " ".join(halved)


def speaker_display_name(speaker: Mapping[str, Any] | None) -> str:
    return undouble((speaker or {}).get("display_name")) or "Unbekannt"


# --- Sprechrolle ---------------------------------------------------------------

#: The three sides a Rede in a Sprechrolle counts for (ADR 0001, amendment
#: 2026-09-26). A speaker with no <rolle> has no Sprechrolle (None).
SPRECHROLLE_LABELS = {
    "bundesregierung": "Bundesregierung",
    "bundesrat": "Bundesrat",
    "weitere": "weitere Sprechrolle",
}

#: The 16 Länder by the code the MdB-Stammdaten give them (WKR_LAND, LISTE).
LAND_NAMES = {
    "BW": "Baden-Württemberg", "BY": "Bayern", "BE": "Berlin", "BB": "Brandenburg", "HB": "Bremen", "HH": "Hamburg", "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern", "NI": "Niedersachsen", "NW": "Nordrhein-Westfalen", "RP": "Rheinland-Pfalz", "SL": "Saarland",
    "ST": "Sachsen-Anhalt", "SN": "Sachsen", "SH": "Schleswig-Holstein", "TH": "Thüringen",
}
_LAENDER = "|".join(LAND_NAMES.values())

#: Which side each ``<rolle_lang>`` string counts for: (pattern matching the
#: whole string, side), first match wins. To map a new role add it here (the
#: build names it and where when one is missing).
SPRECHROLLE_RULES: tuple[tuple[str, str], ...] = (
    # A Land in brackets: Ministerpräsident(in), Minister(in), Staatsminister(in),
    # Senator(in), Bürgermeister (Hessen), ... speak for the Bundesrat.
    (rf".+ \(({_LAENDER})\)", "bundesrat"),
    # Auxiliary organs of the Bundestag: neither government nor Bundesrat.
    (r"Wehrbeauftragte[r]? des Deutschen Bundestages", "weitere"),
    (r"Polizeibeauftragte[r]? des Bundes beim Deutschen Bundestag", "weitere"),
    # Who speaks for the Bundesregierung: its members (Art. 62 GG) and those who
    # speak on its behalf (ADR 0001).
    (r"Bundeskanzler(in)?", "bundesregierung"),
    (r"Bundesminister(in)?( .+)?", "bundesregierung"),
    # 19/100 Karliczek: the XML splits the first letter off.
    (r"B undesminister(in)? .+", "bundesregierung"),
    (r"Parl\. Staatssekretär(in)? (beim|bei der|bei) .+", "bundesregierung"),
    # WP 18 <rolle_kurz>: the ministry as an abbreviation (R2, a closed list;
    # BMBF, BMG, BMZ added by the owner 2026-10-22).
    (r"Parl\. Staatssekretär(in)? (BMF|BMWi|BMJV|BMI|BMEL|BMUB|BMBF|BMG|BMZ)", "bundesregierung"),
    # 18/124 and 18/211: the ministry named without the minister (owner, 2026-10-22).
    (r"Parl\. Staatssekretär im Bundesministerium des Innern", "bundesregierung"),
    (r"Parl\. Staatssekretär für Verkehr und digitale Infrastruktur", "bundesregierung"),
    # Explicit historical government role in 19/13, Redner 999990013.
    (r"Staatssekretär(in)? im Bundeskanzleramt", "bundesregierung"),
    (r"Staatsminister(in)? (beim|bei der|bei|im) .+", "bundesregierung"),
    # 19/70: the split first letter, as "B undesminister" above.
    (r"S taatsminister(in)? (beim|bei der|bei|im) .+", "bundesregierung"),
    (r"Beauftragte[r]? (der Bundesregierung|des Bundesministeriums) .+", "bundesregierung"),
    # 18/109 (owner, 2026-10-22).
    (r"Drogenbeauftragte der Bundesregierung", "bundesregierung"),
    (r"Koordinator(in)? der Bundesregierung .+", "bundesregierung"),
)
_COMPILED_RULES = tuple((re.compile(pattern), side) for pattern, side in SPRECHROLLE_RULES)

class SprechrolleError(Exception):
    """Speaker roles no rule maps; the message is the finished ``ERROR [sprechrolle]`` line."""


class PresidiumRoleError(SprechrolleError):
    """A Rede that still carries a presidium role (ADR 0004): the parser gives
    every presidium <rede> a reviewed kind or refuses it, so a report holding one
    was made by an older parser."""


#: The presidium (ADR 0004), matched against a role with whitespace removed
#: ("Vizepräsident in"). It is no Sprechrolle: no rule maps it.
PRESIDIUM_ROLE = re.compile(r"(?:Vize|Alters)?Präsident(?:in)?", re.IGNORECASE)

#: Beitrag kinds whose speaker's role picks no side and counts for no one: an
#: Ansprache of the presidium or a guest (ADR 0004). Its Sprechrolle is NULL.
SIDELESS_KINDS = frozenset({"ansprache"})


def role_without_name(role: str | None, name_parts: Iterable[str | None] = ()) -> str:
    """``role`` without the words of the speaker's printed name: 18/178, 19/9 and
    19/73 print "Präsident Dr. Norbert Lammert" as the role."""
    role = role or ""
    for part in name_parts:
        for token in (part or "").split():
            role = re.sub(rf"(?<![\w.-]){re.escape(token)}(?![\w-])", " ", role)
    return clean_text(role)


def is_presidium_role(role: str | None, name_parts: Iterable[str | None] = ()) -> bool:
    """Whether ``role``, without the speaker's name (``role_without_name``), is
    the presidium's. A guest's role ("Präsidentin des Bundesrates") is none."""
    return bool(PRESIDIUM_ROLE.fullmatch(re.sub(r"\s+", "", role_without_name(role, name_parts))))


def role_text(speaker: Mapping[str, Any] | None) -> str:
    """The ``<rolle_lang>`` of a speaker (``role``), else its short form."""
    speaker = speaker or {}
    return clean_text(speaker.get("role") or speaker.get("role_short"))


def side_of_role(text: str) -> str | None:
    """The side a role string counts for, or None when no rule maps it."""
    for pattern, side in _COMPILED_RULES:
        if pattern.fullmatch(text):
            return side
    return None


def sprechrolle(speaker: Mapping[str, Any] | None, *, strict: bool = True) -> str | None:
    """The side one Rede counts for, None for a speaker without a role.

    A speaker dict that already carries a derived ``sprechrolle`` (a row read
    from the store) keeps it. A role no rule maps raises SprechrolleError under
    ``strict`` (persist: nothing is silently guessed) and reads as None
    otherwise (a page must render).
    """
    if speaker and "sprechrolle" in speaker:
        return speaker["sprechrolle"] or None
    text = role_text(speaker)
    if not text:
        return None
    side = side_of_role(text)
    if side is None and strict:
        raise SprechrolleError(f'no Sprechrolle rule maps the role "{text}"')
    return side


def unmapped_sprechrollen_error(unmapped: Mapping[str, list[str]], *, limit: int = 4) -> SprechrolleError:
    """One error naming every unmapped role with where it occurs (protocol and
    Rede id), where the rules live and what to do."""
    parts = []
    for role in sorted(unmapped):
        where = unmapped[role]
        shown = ", ".join(where[:limit]) + (f" and {len(where) - limit} more" if len(where) > limit else "")
        parts.append(f'"{role}" ({shown})')
    return SprechrolleError(
        f"ERROR [sprechrolle]: {len(unmapped)} speaker role(s) map to no Sprechrolle: {'; '.join(parts)}. "
        "The store keeps what it holds of the sitting(s). "
        "Fix: add each role to SPRECHROLLE_RULES in scripts/derive.py as bundesregierung, bundesrat or weitere. "
        "Docs: README.md#sprechrolle-rules"
    )


def find_unmapped_sprechrollen(reports: Iterable[Mapping[str, Any]]) -> dict[str, list[str]]:
    """Every distinct role in the reports' speakers that no rule maps, with
    "protocol Rede-id" for each occurrence."""
    unmapped: dict[str, list[str]] = {}
    for report in reports:
        number = clean_text((report.get("protocol") or {}).get("dokumentnummer")) or "?"
        for item in [report, *(report.get("agenda_items") or [])]:
            contributions = [c for c in item.get("xml_contributions") or [] if c.get("kind") not in SIDELESS_KINDS]
            for speech in [*(item.get("xml_speakers") or []), *contributions]:
                text = role_text(speech.get("speaker"))
                if text and side_of_role(text) is None:
                    unmapped.setdefault(text, []).append(f"{number} {speech.get('rede_id') or '?'}")
    return unmapped


def presidium_reden(reports: Iterable[Mapping[str, Any]]) -> list[str]:
    """"protocol Rede-id" of every Rede whose speaker carries a presidium role."""
    found = []
    for report in reports:
        number = clean_text((report.get("protocol") or {}).get("dokumentnummer")) or "?"
        for item in [report, *(report.get("agenda_items") or [])]:
            for speech in item.get("xml_speakers") or []:
                speaker = speech.get("speaker") or {}
                names = (speaker.get("display_name"), speaker.get("first_name"), speaker.get("last_name"))
                if is_presidium_role(role_text(speaker), names):
                    found.append(f"{number} {speech.get('rede_id') or '?'}")
    return found


def check_sprechrollen(reports: Iterable[Mapping[str, Any]]) -> None:
    """Raise one SprechrolleError listing every unmapped role of ``reports``; a
    Rede with a presidium role raises PresidiumRoleError first."""
    reports = list(reports)
    presidium = presidium_reden(reports)
    if presidium:
        shown = ", ".join(presidium[:4]) + (f" and {len(presidium) - 4} more" if len(presidium) > 4 else "")
        raise PresidiumRoleError(
            f"ERROR [sprechrolle]: {len(presidium)} Rede(n) carry a presidium role ({shown}). ADR 0004: the presidium "
            "has no Sprechrolle; the parser gives each presidium <rede> a reviewed kind (scripts/reviewed_units.json) "
            "or refuses it. The store keeps what it holds of the sitting(s). Fix: reparse the cached XML with --offline --repersist.")
    unmapped = find_unmapped_sprechrollen(reports)
    if unmapped:
        raise unmapped_sprechrollen_error(unmapped)


#: The Zusammenschluss a speech counts for in SQL, given ``speeches s`` and
#: ``parties pa`` (the speaker's row): none for a Rede in a Sprechrolle (it
#: counts for its side), else the Zusammenschluss the Plenarprotokoll names,
#: else the speaker's party as the store holds it (an approximation of the
#: Zugehörigkeit on the day, ADR 0001).
ZUSAMMENSCHLUSS_SQL = (
    "CASE WHEN s.sprechrolle IS NOT NULL THEN NULL ELSE COALESCE(NULLIF(s.fraktion, ''), pa.name) END"
)


# --- Personenkennung -----------------------------------------------------------

#: The match kind of an abgeordnetenwatch lookup by the Redner-ID sent to its
#: ext_id field. That id is a Personenkennung: the Bundestag assigned it to the
#: Person, and abgeordnetenwatch records it for the same Person. Any other kind
#: ("name": found by searching a name) is a Namensabgleich, a guess.
TRUSTED_AW_MATCH = "ext_id"


def trusted_aw_id(profile: Mapping[str, Any] | None, match: Any = None) -> int | None:
    """The abgeordnetenwatch id of ``profile`` when it may serve as identity,
    else None. An id with no recorded match kind (a cache from before the kind
    was kept) counts as found by name, until it is resolved again."""
    profile = profile or {}
    kind = match if match is not None else profile.get("match")
    value = profile.get("id")
    return value if isinstance(value, int) and kind == TRUSTED_AW_MATCH else None


def aw_key(aw_id: Any, match: Any) -> str | None:
    """The key ``aw:<id>`` of a trusted abgeordnetenwatch id (``trusted_aw_id``).
    This and the next two build every Personenkennung; None where there is none."""
    trusted = trusted_aw_id({"id": aw_id}, match)
    return f"aw:{trusted}" if trusted else None


def dip_key(dip_person_id: Any) -> str | None:
    """The key ``dip:<id>`` of a DIP person id, in canonical form."""
    dip_id = canonical_dip_person_id(dip_person_id)
    return f"dip:{dip_id}" if dip_id else None


def xml_key(redner_id: Any) -> str | None:
    """The key ``xml:<id>`` of one Redner-ID (``first_redner_id`` of the attribute)."""
    return f"xml:{redner_id}" if redner_id else None


def mp_identity(
    *,
    aw_politician_id: Any = None,
    aw_match: Any = None,
    dip_person_id: Any = None,
    xml_redner_id: Any = None,
    profile_url: Any = None,
    display_name: Any = None,
    party_name: Any = None,
) -> str:
    """The key a source record is stored under: its best Personenkennung, else its
    profile URL, else name and Zusammenschluss."""
    kennung = aw_key(aw_politician_id, aw_match) or dip_key(dip_person_id) or xml_key(xml_redner_id)
    if kennung:
        return kennung
    if profile_url:
        return f"profile:{profile_url}"
    return f"name-party:{clean_text(display_name) or 'Unbekannt'}|{clean_text(party_name) or 'Unbekannt'}"


def member_profile_url(member: Mapping[str, Any]) -> str | None:
    """A roll-call member's profile URL: the abgeordnetenwatch profile, else the
    member's own link; either only when it names a person (``person_profile_url``).
    The abgeordnetenwatch profile counts only for a trusted match kind
    (``trusted_aw_id``: found by the Redner-ID); a profile found by name is a
    guess and stays off a named Abweichler."""
    aw = member.get("abgeordnetenwatch") or {}
    aw_url = person_profile_url(aw.get("url")) if trusted_aw_id(aw) is not None else None
    return aw_url or person_profile_url(member.get("profile_url"))


_UNSAFE_URL_CHARS = re.compile(r"[\\\s\x00-\x1f\x7f]")
#: A "." or ".." path segment, also percent-encoded: a browser resolves it, so
#: "/abgeordnete/../apps" leaves the person path (WHATWG URL, dot segments).
_DOT_SEGMENT = re.compile(r"(?:^|/)(?:\.|%2e){1,2}(?:/|$)", re.IGNORECASE)


def person_profile_url(url: Any) -> str | None:
    """``url`` when it is a page about one person: an MdB biography on
    https on bundestag.de (``/abgeordnete/…``) or abgeordnetenwatch (``/profile/…``); else None.
    bundestag.de links an MP without a biography back to the Abstimmung itself
    (77 rows on the reference cache); that page names nobody. A URL a browser
    could read as another host (a backslash, user info, a port, whitespace or a
    control character), or whose path climbs out with a dot segment, is none."""
    if not url or _UNSAFE_URL_CHARS.search(str(url)):
        return None
    try:
        parts = urlsplit(str(url))
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or port is not None or parts.username is not None or parts.password is not None:
        return None
    if _DOT_SEGMENT.search(parts.path):
        return None
    if host in {"www.bundestag.de", "bundestag.de"} and parts.path.startswith("/abgeordnete/"):
        return str(url)
    if host in {"www.abgeordnetenwatch.de", "abgeordnetenwatch.de"} and parts.path.startswith("/profile/"):
        return str(url)
    return None


def vote_member_identity(member: Mapping[str, Any]) -> str:
    """The identity key persist hands ``upsert_mp`` for a roll-call member
    (``mp_identity`` of what a vote row carries). Merges the identity registry
    makes later are not seen here."""
    return mp_identity(aw_politician_id=trusted_aw_id(member.get("abgeordnetenwatch")), aw_match=TRUSTED_AW_MATCH,
                       profile_url=member_profile_url(member), display_name=member.get("name"),
                       party_name=zusammenschluss(member.get("faction")))


def item_votes(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The roll-call votes listed under one TOP."""
    return item.get("votes") or []


def require_vote_shape(report: Mapping[str, Any]) -> None:
    """Raise ValueError for a report whose votes a reader would lose: a TOP's
    singular ``"vote"`` (a shape from before ``"votes"``), a ``votes`` or
    ``sitting_votes`` value that is not a list (``{}`` and ``""`` included), or a vote
    without an id (also in ``api_records``' ``sitting_votes`` and ``matched_roll_call_votes``, which the vote links read). An absent or null value, an empty list, or an empty ``"vote"`` is
    no vote. None of these occurs in the current cache (0 of 246 votes); report
    loading, persist and the standalone renderer all refuse them, so a stale report
    fails loudly instead of persisting as a sitting without votes."""
    items = report.get("agenda_items") or []
    for item in items:
        if item.get("vote"):
            raise ValueError(f'TOP {item.get("index")} has a singular "vote" (a shape from before "votes")')
    # Each message names the holder, so the reader knows where in the file to look.
    records = report.get("api_records") or {}
    holders = [*((f'TOP {item.get("index")}', item.get("votes")) for item in items), ("sitting_votes", report.get("sitting_votes")),
               *((f"api_records.{name}", records.get(name)) for name in ("sitting_votes", "matched_roll_call_votes"))]
    for holder, votes in holders:
        if votes is None:
            continue
        if not isinstance(votes, list):
            raise ValueError(f"{holder}: roll-call votes are not a list")
        for vote in votes:
            if not isinstance(vote, dict) or not clean_text(vote.get("id")):
                raise ValueError(f"{holder}: a roll-call vote has no id")


def vote_identity(vote: Mapping[str, Any]) -> str:
    """A vote's identity within a sitting: its id, cleaned as persist cleans it
    (``clean_text``: whitespace collapsed). The scraper always sets one and
    ``require_vote_shape`` refuses a vote without it; a missing or blank id
    raises here too, so ``None`` never becomes the identity ``"None"``."""
    vote_id = clean_text(vote.get("id"))
    if not vote_id:
        raise ValueError("a roll-call vote has no id")
    return vote_id


def iter_report_votes(report: Mapping[str, Any]):
    """Yield (TOP or None, vote), once per vote identity across a sitting."""
    seen = set()
    for item in report.get("agenda_items") or []:
        for vote in item_votes(item):
            key = vote_identity(vote)
            if key not in seen:
                seen.add(key)
                yield item, vote
    for vote in report.get("sitting_votes") or []:
        key = vote_identity(vote)
        if key not in seen:
            seen.add(key)
            yield None, vote


def _normalised_title(title: Any) -> str:
    return " ".join(str(title or "").split())


def matched_positions(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The DIP positions of an agenda item but those placed by their paper (``paper_links``).
    Votes, Politikfelder and the counts of the page matching pass over these."""
    return [position for position in (item.get("api") or {}).get("positions") or [] if not position.get("by_paper")]


#: How DIP words the position of a motion on the agenda or the procedure, before what it aims at
#: ("Geschäftsordnungsantrag auf Aufsetzung auf die TO"). "Beratung über Bericht gemäß § 62 Abs. 2
#: Geschäftsordnung BT" is a debate on the matter itself.
PROCEDURAL_MOTIONS = ("Geschäftsordnungsantrag", "Antrag zur Geschäftsordnung")


def dealt_twins(position: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The Vorgänge a DIP position says were beraten with its own: its ``mitberaten`` list, but none for a
    motion on the agenda (``PROCEDURAL_MOTIONS``). Such a motion names every matter it wants on or off the agenda,
    and the item it stands under deals with its own alone (20/109: the Eisenbahngesetz under the debate on rents)."""
    if clean_text(position.get("vorgangsposition")).startswith(PROCEDURAL_MOTIONS):
        return []
    return list(position.get("mitberaten") or [])


def agenda_procedures(item: Mapping[str, Any]) -> tuple[list[dict[str, str]], dict[str, str] | None]:
    """The DIP procedures of one agenda item, and the lead among them.

    Procedures come from ``matched_positions`` in DIP order, then from each position's
    ``mitberaten`` twins (they carry id, titel, vorgangstyp and vorgangsposition;
    in 40 TOPs of the archive the only Gesetzgebung procedure is a twin), but for
    those a motion on the agenda names (``dealt_twins``). Dedup is
    first-seen by id; titles are whitespace-normalised. A twin decided under
    another item (``api.motions_elsewhere``, ``vote_links.debated_items``) is none.

    Lead = the first Gesetzgebung procedure, else the first procedure, else None.
    """
    positions = matched_positions(item)
    elsewhere = (item.get("api") or {}).get("motions_elsewhere") or []
    procedures: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    def add(record: Mapping[str, Any], vorgang_id: Any) -> None:
        key = str(vorgang_id or "")
        if not key or key in seen_ids:
            return
        seen_ids.add(key)
        procedures.append(
            {
                "vorgang_id": key,
                "titel": _normalised_title(record.get("titel")),
                "vorgangstyp": str(record.get("vorgangstyp") or ""),
                "vorgangsposition": str(record.get("vorgangsposition") or ""),
            }
        )

    for position in positions:
        add(position, position.get("vorgang_id"))
    for position in positions:
        for twin in dealt_twins(position):
            if str(twin.get("id")) not in elsewhere:
                add(twin, twin.get("id"))

    lead = next((p for p in procedures if p["vorgangstyp"] == "Gesetzgebung"), None)
    if lead is None and procedures:
        lead = procedures[0]
    return procedures, lead


def is_gesetzgebung(position: Mapping[str, Any]) -> bool:
    """Whether a Vorgangsposition belongs to a Gesetzgebung, the only legislation
    (CONTEXT.md): DIP's Vorgangstyp says so. An Entschließungsantrag or Antrag
    that accompanies one is its own Vorgang, and a Rechtsverordnung is none even
    when the Bundestag must consent to it. A keyword test would also keep
    anything mentioning "Grundgesetz" or "gesetzliche Krankenversicherung"."""
    return str(position.get("vorgangstyp") or "") == "Gesetzgebung"


#: DIP's Vorgangstyp of an Entschließungsantrag. It is an unselbständige Vorlage
#: (§ 75 Abs. 2 Buchstabe c GOBT): moved to a Gesetzentwurf, a Regierungserklärung
#: or the like, and debated with it, so it does not make a second subject.
ENTSCHLIESSUNGSANTRAG = "Entschließungsantrag BT"


_INFLECTION_RE = re.compile(r"(?:e[mnrs]?|n|s)$")
_ON_A_GESETZ_RE = re.compile(r"Entschließungsantrag (?:zum (?:\w+ )?Gesetz|zur dritten Beratung des (?:\w+ )?Gesetzes)\b")


def entschliessungsantrag_laws(position: Mapping[str, Any]) -> set[str]:
    """The Vorgang ids of the Gesetzgebungen an Entschließungsantrag is on, from its
    raw Vorgangsposition. ``mitberaten`` alone does not say: it names every Vorgang
    of the debate, rival bills included. DIP's title does ("Entschließungsantrag zum
    Zweiten Gesetz zur …"), compared without inflection. Of two titles it holds, one
    inside the other, the longer counts; rival bills of one title leave it open. A
    Gesetz renamed since goes by another title: the only one of the debate is meant
    when the Antrag is on a Gesetz at all (60319, voted on as 5. SGB XI-ÄndG)."""
    def words(title: Any) -> str:
        stems = (_INFLECTION_RE.sub("", word) for word in re.findall(r"\w+", str(title or "").casefold()))
        return f" {' '.join(stems)} "

    title = words(position.get("titel"))
    laws = {str(law["id"]): words(law.get("titel")) for law in position.get("mitberaten") or [] if law.get("id") and is_gesetzgebung(law)}
    named = {law for law, name in laws.items() if name.strip() and name in title}
    if not named and len(laws) == 1 and _ON_A_GESETZ_RE.match(clean_text(position.get("titel"))):
        return set(laws)
    return {law for law in named if not any(laws[law] in laws[other] for other in named - {law})}


def debated_vorgang(item: Mapping[str, Any]) -> str | None:
    """The one Vorgang an agenda item debates, or None for a verbundene
    Beratung of several (or an item without a Vorgang). Of
    ``agenda_procedures``' set, Entschließungsanträge do not count beside
    another Vorgang; an item about nothing but one Entschließungsantrag debates
    that. ``facts.SINGLE_VORGANG_CTE`` is this rule in SQL, over the positions of
    ``paper_links`` too."""
    procedures, _ = agenda_procedures(item)
    main = [p["vorgang_id"] for p in procedures if p["vorgangstyp"] != ENTSCHLIESSUNGSANTRAG]
    candidates = main or [p["vorgang_id"] for p in procedures]
    return candidates[0] if len(candidates) == 1 else None


#: A Drucksache number's shape, e.g. "21/6561" (ASCII digits, like stable_ids).
DOCUMENT_NUMBER_RE = re.compile(r"\b[0-9]{1,2}/[0-9]{1,6}\b")
#: Its shape on the vote pages of bundestag.de, in the chair's announcements and in
#: DIP's decisions on a vote. Unlike ``DOCUMENT_NUMBER_RE`` (Plenarprotokoll headings of
#: every Wahlperiode) the Wahlperiode has two digits: bundestag.de lists namentliche
#: Abstimmungen from WP 17 and structured XML starts at WP 18, so "2/3-Mehrheit" or
#: "3/4" is never a Drucksache here and must neither join a vote's documents nor read
#: as the "different document" that refuses an official outcome.
VOTE_DOCUMENT_NUMBER_RE = re.compile(r"\b[1-9][0-9]/[0-9]{1,6}\b")


def is_bundestag_xml_url(url: Any) -> bool:
    """Whether a Drucksache link of the XML parser points at the Bundestag's XML
    host. Reports cached before ``validate_dip_protocol.extract_drucksachen``
    checked the host still hold numbers read off news-site URLs ("11/09" from a
    dated euronews path); persist and the Politikfelder both skip those."""
    parts = urlsplit(str(url))
    return parts.scheme == "https" and (parts.hostname or "").lower().rstrip(".") in publication.SOURCE_HOSTS["bundestag-xml"]


def printed_drucksachen(docs: Iterable[Mapping[str, Any]] | None) -> list[Mapping[str, Any]]:
    """The Drucksache references among ``docs`` that can be Drucksachen: one
    without a link, or linked to the Bundestag's XML host. The one host test for
    the parser's ``api_fields`` and the vote links."""
    return [doc for doc in docs or [] if not doc.get("url") or is_bundestag_xml_url(doc["url"])]


def xml_drucksachen(item: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The agenda item's XML Drucksache references that can be Drucksachen: one
    without a link (printed as plain text), or linked to the Bundestag's XML host. A reference whose link
    points elsewhere is a number read off a quoted URL in a report cached before
    ``validate_dip_protocol.extract_drucksachen`` checked the host (88/739016 from
    a syriahr.com path in 20/206); persist, the Politikfelder, the dossier and the
    vote links all read the references through this one rule."""
    return printed_drucksachen(item.get("xml_drucksachen"))


def report_wahlperiode(report: Mapping[str, Any]) -> str:
    """The Wahlperiode of a sitting, from its protocol number "20/194" ("" if unknown)."""
    number = str((report.get("protocol") or {}).get("dokumentnummer") or "")
    return number.split("/")[0] if "/" in number else ""


def plausible_document_number(number: Any, wahlperiode: str) -> bool:
    """Whether a Drucksache number can belong to a sitting of ``wahlperiode``: its
    prefix is that Wahlperiode or the one before (16 of 5,414 numbers in the archive
    cite the earlier one). Anything else is a case number or a fragment such as
    "76/787" or "2/3"; with no known Wahlperiode nothing is filtered."""
    if not (wahlperiode.isascii() and wahlperiode.isdigit()):
        return True
    return str(number).split("/")[0] in {wahlperiode, str(int(wahlperiode) - 1)}


def canonical_document_number(number: Any) -> str:
    """A Bundestag Drucksache number as the store keys it (``stable_ids.document_number``:
    "21/06561" is "21/6561"), so the Politikfelder look up and cache the same text."""
    return document_number(number, "BT") or ""


def item_document_numbers(item: Mapping[str, Any], wahlperiode: str) -> list[str]:
    """Drucksache numbers an agenda item names, in first-seen order.

    The XML parser's ``xml_drucksachen`` and the API's ``linked_drucksachen``
    (the numbers ``vote_links.top_links`` reads), then
    numbers in the heading. A heading also carries case numbers of other
    shapes ("10/21", "1/22" in Streitsachen lists), so every number counts only
    when ``plausible_document_number`` accepts it. The same rules as persist
    decide what is a Bundestag Drucksache: an XML number only from the XML host (``xml_drucksachen``),
    a linked paper only when ``stable_ids.document_issuer`` says BT, and every
    number in its canonical form.
    """
    numbers: list[str] = []

    def add(number: Any) -> None:
        text = canonical_document_number(number)
        if text and text not in numbers and plausible_document_number(text, wahlperiode):
            numbers.append(text)

    for doc in xml_drucksachen(item):
        add(doc.get("dokumentnummer"))
    for doc in (item.get("api") or {}).get("linked_drucksachen") or []:
        # A Bundesrat paper ("20/23" at .../brd/2023/0020-23.pdf) shares the shape of a Bundestag number.
        if document_issuer(doc.get("herausgeber"), doc.get("url")) == "BT":
            add(doc.get("dokumentnummer"))
    for number in DOCUMENT_NUMBER_RE.findall(str(item.get("heading") or "")):
        add(number)
    return numbers


#: Groups whose MdBs have no Zusammenschluss, so none of them can make an Abweichung.
NO_ZUSAMMENSCHLUSS = frozenset({"fraktionslos", "Unbekannt"})


def vote_abweichler(vote: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The Abweichler of one namentliche Abstimmung, per Zusammenschluss.

    The Mehrheitsvotum comes from the group's reported fraction counts, never
    from its member list; a member is an Abweichler on Ja against a Nein
    Mehrheitsvotum or Nein against a Ja one. Inversion changes what Ja means,
    not who voted unlike their group, so it plays no part here.

        no member rows, though counts say some ► no_members (nobody named)
        member Stimmen ≠ fraction counts ──────► partial  (nobody named)
        counts match ─► Mehrheitsvotum Ja/Nein? ─no─► complete, no members
                                               └yes─► complete, members with
                                                      the opposite Ja/Nein

    fraktionslos and an unknown affiliation are no Zusammenschluss and get no
    entry. Where other groups have fraction rows, a Zusammenschluss with member
    rows but none has no counts to check them against: partial, marked
    ``unlisted``. A vote with no fraction row at all has no groups. Members come back
    alphabetical, as the Einzelstimmen list them.

    A member listed twice (the same identity key the store binds on,
    ``vote_member_identity``) counts once, with the last row's Stimme and
    Zusammenschluss; a duplicate standing in for a missing member then fails the
    count. The store refuses such a vote (``persist_store.VoteMemberCollisionError``).
    Merges the identity registry makes later are not seen here.
    """
    latest = {vote_member_identity(member): member for member in vote.get("members") or []}
    members_by_group: dict[str, list[Mapping[str, Any]]] = {}
    for member in latest.values():
        members_by_group.setdefault(member_group(member), []).append(member)
    result: dict[str, dict[str, Any]] = {}
    for fraction in filed_fractions(vote):
        name = fraction["name"]
        if name in NO_ZUSAMMENSCHLUSS:
            continue
        members = members_by_group.get(name) or []
        stimmen = Counter(str(member.get("vote") or "") for member in members)
        if not members and stimmen != Counter(fraction["counts"]):
            result[name] = {"members": [], "state": "no_members"}
            continue
        if stimmen != Counter(fraction["counts"]):
            result[name] = {"members": [], "state": "partial"}
            continue
        leading = majority_vote(fraction["counts"])
        abweichler = [
            member for member in members
            if leading in {"yes", "no"} and member.get("vote") in {"yes", "no"} and member.get("vote") != leading
        ]
        result[name] = {"members": sorted(abweichler, key=lambda member: str(member.get("name") or "")), "state": "complete"}
    for name in (members_by_group.keys() - result.keys() - NO_ZUSAMMENSCHLUSS) if result else ():
        result[name] = {"members": [], "state": "partial", "unlisted": True}
    return result


def abweichler_groups_complete(groups: Mapping[str, Mapping[str, Any]]) -> bool:
    """Whether ``vote_abweichler`` found groups and every one's member rows are complete."""
    return bool(groups) and all(group["state"] == "complete" for group in groups.values())


def vote_abweichler_count(vote: Mapping[str, Any], groups: Mapping[str, Mapping[str, Any]] | None = None) -> int | None:
    """The vote's Abweichler, the one vote-wide count the archive and the panel's
    "Niemand stimmt anders …" rest on; None unless every group is complete
    (``abweichler_groups_complete``) and the groups add up to the vote
    (``vote_groups_cover_total``). ``groups`` is ``vote_abweichler(vote)``,
    passed by a caller that already has it."""
    groups = vote_abweichler(vote) if groups is None else groups
    if not abweichler_groups_complete(groups) or not vote_groups_cover_total(vote):
        return None
    return sum(len(group["members"]) for group in groups.values())


def vote_member_abweichungen(vote: Mapping[str, Any], groups: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, int | None]:
    """Each member's Abweichung, by ``vote_member_identity``, as persist stores
    it in ``vote_members.abweichung``: 1 for a member ``vote_abweichler`` names,
    0 for any other member of a complete group (a tie or an Enthaltung
    Mehrheitsvotum included, where no Stimme is one), None where nobody can be
    named: the member's group is partial or has no fraction row, or the member is
    fraktionslos or Unbekannt. Where ``vote_abweichler_count`` is a number, the
    1s add up to it. ``groups`` is ``vote_abweichler(vote)``, passed by a caller
    that already has it."""
    groups = vote_abweichler(vote) if groups is None else groups
    named = {
        vote_member_identity(member)
        for group in groups.values() if group["state"] == "complete"
        for member in group["members"]
    }
    flags: dict[str, int | None] = {}
    for member in vote.get("members") or []:
        key = vote_member_identity(member)
        group = groups.get(member_group(member))
        flags[key] = None if group is None or group["state"] != "complete" else int(key in named)
    return flags


_VOTE_SUBJECT_RECOMMENDATION = re.compile(r"^\W*(?:Beschreibung:\s*)?(?:(?:Zweite|Dritte|Erste)\s+)?Beschlussempfehlung", re.I)
_VOTE_SUBJECT_TEMPLATE = re.compile(
    r"^\W*(?:Beschreibung:\s*)?(?:Gesetzentwurf|Gesetzesentwurf|Entwurf|Antrag|Änderungsantrag|Entschließungsantrag|Geschäftsordnungsantrag|Artikel|Teile)\b",
    re.I,
)


def abstimmungsgegenstand(vote: Mapping[str, Any]) -> str | None:
    """The listed subject class, preserving the acquisition rule and precedence."""
    for field in ("description", "vote_heading", "title"):
        text = str(vote.get(field) or "")
        if _VOTE_SUBJECT_RECOMMENDATION.search(text):
            return "beschlussempfehlung"
        if _VOTE_SUBJECT_TEMPLATE.search(text):
            return "vorlage"
    return None


def vote_subject(vote: Mapping[str, Any], report: Mapping[str, Any]) -> str:
    """Stored wording for this ballot, without assigning a neighboring Vorlage."""
    labels = list(dict.fromkeys(clean_text(vote.get(field)) for field in ("description", "vote_heading", "title") if clean_text(vote.get(field))))
    qualified = [label for label in labels if re.search(r"\b(?:Buchstabe|Artikel|Teile|Geschäftsordnungsantrag)\b|\bhier\s*:", label, re.I)]
    if qualified:
        # A title fallback must not erase a procedural subject or a split ballot's scope.
        return " · ".join(dict.fromkeys([labels[0], *qualified]))
    numbers = {canonical_document_number(n) for n in vote.get("document_numbers") or []}
    docs = report_drucksachen(report)
    if len(numbers) == 1 and abstimmungsgegenstand(vote) != "beschlussempfehlung":
        number = next(iter(numbers))
        doc = docs.get(number) or {}
        kind, title = doc.get("drucksachetyp"), clean_text(doc.get("titel"))
        variants = {
            (clean_text(other.get("drucksachetyp")), clean_text(other.get("titel")))
            for item in report.get("agenda_items") or []
            for other in (item.get("api") or {}).get("linked_drucksachen") or []
            if canonical_document_number(other.get("dokumentnummer")) == number
            and document_issuer(other.get("herausgeber"), other.get("url")) == "BT"
        }
        if (kind in {"Gesetzentwurf", "Antrag", "Änderungsantrag", "Entschließungsantrag"}
                and title and len(variants) == 1):
            return f"{kind}: {title}"
    return labels[0].removeprefix("Beschreibung:").strip() if labels else "Gegenstand nicht überliefert"


def report_drucksachen(report: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Bundestag Drucksache number -> its DIP record, from every TOP of a sitting.

    A vote's Drucksachen are often linked under another TOP of the same
    sitting than the one the vote sits under (5 of 217 Beschlussempfehlungen
    on the reference store), so a vote is matched against the whole sitting.
    First-seen wins; Bundesrat papers, which share the number shape, are left out.
    """
    documents: dict[str, Mapping[str, Any]] = {}
    for item in report.get("agenda_items") or []:
        for doc in (item.get("api") or {}).get("linked_drucksachen") or []:
            if document_issuer(doc.get("herausgeber"), doc.get("url")) != "BT":
                continue
            number = canonical_document_number(doc.get("dokumentnummer"))
            if number:
                documents.setdefault(number, doc)
    return documents


def vote_committees(vote: Mapping[str, Any], report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The Beschlussempfehlungen among a vote's Drucksachen, with their urheber.

    One entry per matched Drucksache, in the vote's order: its number, DIP
    type, the committees DIP names as its urheber, and its URL. This cites a
    document and claims no role: a vote on an Entschließungsantrag lists the
    law's Beschlussempfehlung too. A Beschlussempfehlung without an urheber
    names no committee and is left out, as the store's join leaves it out.
    """
    documents = report_drucksachen(report)
    committees: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in vote.get("document_numbers") or []:
        number = canonical_document_number(raw)
        doc = documents.get(number)
        if not doc or number in seen or not str(doc.get("drucksachetyp") or "").startswith("Beschlussempfehlung"):
            continue
        urheber = list(dict.fromkeys(clean_text(name) for name in doc.get("urheber") or [] if clean_text(name)))
        if not urheber:
            continue
        seen.add(number)
        committees.append(
            {"number": number, "drucksachetyp": str(doc.get("drucksachetyp")), "urheber": urheber, "url": doc.get("url")}
        )
    return committees


def vote_outcome(vote: Mapping[str, Any]) -> str | None:
    """Outcome of the Antrag, separately from the voted recommendation."""
    result = vote.get("result_raw")
    if result not in {"accepted", "rejected"}:
        return None
    if vote.get("inverted") and vote.get("result_scope") != "application":
        # A recommendation to reject that failed leaves the Antrag undecided, unless the result is from DIP, which records what became of it.
        return "rejected" if result == "accepted" else "accepted" if vote.get("result_source") == "dip" else None
    return result


def fraction_position(counts: Mapping[str, Any] | None, inverted: bool | None = None) -> str | None:
    leading = majority_vote(counts)
    if inverted:
        if leading == "yes":
            return "gegen den Antrag"
        if leading == "no":
            return "für den Antrag"
        if leading == "abstain":
            return "Enthaltung"
        if any(int((counts or {}).get(key) or 0) for key in MAJORITY_KEYS):
            return "geteilt"
        return None
    return {"yes": "Ja", "no": "Nein", "abstain": "Enthaltung"}.get(leading)


# --- Zugehörigkeit and seats from the MdB-Stammdaten ---------------------------

#: Stammdaten ``INS_LANG`` -> the Zusammenschluss a parties row names, for
#: every name WP 18-21 uses (C1 plan S2). The map is closed: a name outside it
#: fails the build, where ``zusammenschluss`` would pass it through and the
#: seats would land on a group no other table names.
STAMMDATEN_ZUSAMMENSCHLUESSE = {
    "Fraktion der Christlich Demokratischen Union/Christlich - Sozialen Union": "CDU/CSU",
    "Fraktion der Sozialdemokratischen Partei Deutschlands": "SPD",
    "Fraktion BÜNDNIS 90/DIE GRÜNEN": "BÜNDNIS 90/DIE GRÜNEN",
    "Fraktion DIE LINKE.": "Die Linke",
    "Fraktion Die Linke": "Die Linke",
    "Fraktion Alternative für Deutschland": "AfD",
    "Fraktion der Freien Demokratischen Partei": "FDP",
    "Gruppe Die Linke": GRUPPE_DIE_LINKE,
    "Gruppe BSW - Bündnis Sahra Wagenknecht - Vernunft und Gerechtigkeit": GRUPPE_BSW,
    "Fraktionslos": "fraktionslos",
}

#: The ``INSART_LANG`` of a Fraktion or Gruppe membership; WP 21 also lists
#: committees, ministries and other bodies, which are no Zugehörigkeit.
STAMMDATEN_FRAKTION_ART = "Fraktion/Gruppe"




class StammdatenError(Exception):
    """The MdB-Stammdaten break a rule the seat counts rest on."""


def _stammdaten_date(text: Any, where: str, *, required: bool = False) -> date | None:
    """A ``TT.MM.JJJJ`` date of the Stammdaten; StammdatenError naming
    ``where`` when it is malformed, or blank and ``required``."""
    value = clean_text(text)
    if not value and not required:
        return None
    try:
        day, month, year = value.split(".")
        return date(int(year), int(month), int(day))
    except ValueError:
        raise StammdatenError(f"{where}: date {value!r} is not TT.MM.JJJJ") from None


def _stammdaten_name(names: Iterable[Mapping[str, Any]], day: date, where: str) -> str:
    """The display name in force on ``day``: the ``NAME`` whose history starts
    last on or before it, else the earliest. The history has gaps and
    overlapping ends, so the start date alone decides."""
    dated = sorted(((_stammdaten_date(item.get("HISTORIE_VON"), where) or date.min, index), item) for index, item in enumerate(names))
    if not dated:
        return ""
    chosen = next((item for (von, _), item in reversed(dated) if von <= day), dated[0][1])
    return clean_text(" ".join(clean_text(chosen.get(part)) for part in ("VORNAME", "ADEL", "PRAEFIX", "NACHNAME", "ORTSZUSATZ")))


def _mandate_stretches(mdb_id: str, names: list[Mapping[str, Any]], wahlperiode: int,
                       period: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[tuple[str, str | None]]]:
    """The Mandat's ``mdb_zugehoerigkeiten`` rows, and its rule-3 stretches (Mandat
    days no Fraktion or Gruppe record covers) as (first day, end) pairs, the end
    being the day a record takes over or the first day after the Mandat (None
    while it is open)."""
    where = f"MdB {mdb_id}, WP {wahlperiode}"
    mandate_from = _stammdaten_date(period.get("MDBWP_VON"), where, required=True)
    mandate_bis = _stammdaten_date(period.get("MDBWP_BIS"), where)
    # MDBWP_BIS is the Mandat's last day; a whole Wahlperiode's ends on the
    # next Bundestag's constituent day, which so lies in both.
    mandate_until = mandate_bis + timedelta(days=1) if mandate_bis else None
    # Rule 0: the Stammdaten repeats a membership once per Fraktion function
    # (FKT_LANG); the same name and dates are one membership.
    records = {
        (clean_text(item.get("INS_LANG")), clean_text(item.get("MDBINS_VON")), clean_text(item.get("MDBINS_BIS")))
        for item in period.get("INSTITUTIONEN") or []
        if clean_text(item.get("INSART_LANG")) == STAMMDATEN_FRAKTION_ART
    }
    # Sorted by start date, then by record: a set has no order, and two
    # memberships starting on one day would otherwise come out in hash order.
    memberships = sorted(
        ((record, _stammdaten_date(record[1], where, required=True), _stammdaten_date(record[2], where)) for record in records),
        key=lambda membership: (membership[1], membership[0]),
    )
    stretches = []
    for record, von, bis in memberships:
        # Rule 1: on a handover day the old membership's MDBINS_BIS is the new
        # one's MDBINS_VON, and the day belongs to the new one.
        handover = any(other_von == bis for other, other_von, _ in memberships if other != record)
        until = None if bis is None else bis if handover else bis + timedelta(days=1)
        # Rule 2: a membership counts only within its Mandat.
        von = max(von, mandate_from)
        if mandate_until and (until is None or until > mandate_until):
            until = mandate_until
        # A membership with no day left after the clip lies outside its Mandat
        # or is a one-day entry on a handover day; neither is a Zugehörigkeit.
        if until is not None and until <= von:
            raise StammdatenError(
                f"{where}: membership {record[0]} {record[1]}-{record[2]} covers no day of its Mandat "
                f"({von.isoformat()} to {until.isoformat()} after clipping)"
            )
        stretches.append((record, von, until))

    covered: list[tuple[str, date, date | None]] = []
    unrecorded: list[tuple[str, str | None]] = []

    def cover(party: str, von: date, until: date | None) -> None:
        # One row per unbroken stretch of one Zugehörigkeit.
        if covered and covered[-1][0] == party and covered[-1][2] == von:
            covered[-1] = (party, covered[-1][1], until)
        else:
            covered.append((party, von, until))

    cursor: date | None = mandate_from
    previous = None
    for record, von, until in stretches:
        # Rule 4: at most one Zugehörigkeit per day (CONTEXT.md).
        if previous and (cursor is None or von < cursor):
            raise StammdatenError(
                f"{where}: two memberships on the same day: "
                f"{previous[0]} {previous[1]}-{previous[2]} and {record[0]} {record[1]}-{record[2]}"
            )
        # Rule 3: a Mandat day no membership covers is fraktionslos.
        if cursor is not None and von > cursor:
            cover("fraktionslos", cursor, von)
            unrecorded.append((cursor.isoformat(), von.isoformat()))
        if record[0] not in STAMMDATEN_ZUSAMMENSCHLUESSE:
            raise StammdatenError(
                f"{where}: Fraktion/Gruppe {record[0]!r} is not in "
                "STAMMDATEN_ZUSAMMENSCHLUESSE; add it there with the Zusammenschluss it names"
            )
        cover(STAMMDATEN_ZUSAMMENSCHLUESSE[record[0]], von, until)
        cursor, previous = until, record
    if cursor is not None and (mandate_until is None or cursor < mandate_until):
        cover("fraktionslos", cursor, mandate_until)
        unrecorded.append((cursor.isoformat(), mandate_until.isoformat() if mandate_until else None))
    return [
        {
            "mdb_id": mdb_id,
            "name": _stammdaten_name(names, von, where),
            "wahlperiode": wahlperiode,
            "party": party,
            "valid_from": von.isoformat(),
            "valid_until": until.isoformat() if until else None,
        }
        for party, von, until in covered
    ], unrecorded


def mdb_zugehoerigkeiten(mdbs: Iterable[Mapping[str, Any]], *, since_wahlperiode: int) -> list[dict[str, Any]]:
    """One row per MdB, Wahlperiode and unbroken stretch of one Zugehörigkeit
    or of fraktionslos days, from MdB-Stammdaten records (C1 plan, "Interval
    rules").

    Each record is one ``MDB`` element as a dict keyed by its element names,
    with ``NAMEN`` and ``WAHLPERIODEN`` lists and each ``WAHLPERIODE`` holding
    its ``INSTITUTIONEN`` list; dates stay as the file writes them
    (``TT.MM.JJJJ``). A row's ``party`` is the Zusammenschluss or
    ``"fraktionslos"``; ``valid_from`` is its first day and ``valid_until`` the
    first day it no longer covers, None while the Mandat is open. Wahlperioden
    before ``since_wahlperiode`` are skipped unread (rule 7).

    Raises StammdatenError on two memberships on one day, a membership that
    covers no day of its Mandat or a Fraktion/Gruppe name outside
    STAMMDATEN_ZUSAMMENSCHLUESSE.
    """
    return _zugehoerigkeiten_and_unrecorded(mdbs, since_wahlperiode)[0]


def _zugehoerigkeiten_and_unrecorded(
    mdbs: Iterable[Mapping[str, Any]], since_wahlperiode: int,
) -> tuple[list[dict[str, Any]], dict[tuple[int, str], list[tuple[str, str | None]]]]:
    """``mdb_zugehoerigkeiten``, and each (Wahlperiode, MdB id)'s rule-3 stretches
    from the same traversal (``_mandate_stretches``)."""
    mandates = []
    unrecorded: dict[tuple[int, str], list[tuple[str, str | None]]] = {}
    for mdb in mdbs:
        for period in mdb.get("WAHLPERIODEN") or []:
            wahlperiode = int(period["WP"])
            if wahlperiode >= since_wahlperiode:
                mdb_id = clean_text(mdb["ID"])
                rows, stretches = _mandate_stretches(mdb_id, list(mdb.get("NAMEN") or []), wahlperiode, period)
                mandates.append(rows)
                if stretches:
                    unrecorded.setdefault((wahlperiode, mdb_id), []).extend(stretches)
    # A Mandat's MDBWP_BIS is its last day, and a Nachrücker's normally starts
    # the day after. Where a Mandat of the same Zusammenschluss starts on that
    # last day itself (Lambsdorff and Willkomm, 07.08.2023; the Berlin repeat
    # election moving a seat to another Land's list, 04.03.2024), the day is
    # the new Mandat's, as a handover day between two groups belongs to the new
    # one (rule 1); otherwise the seat counts twice that day. Each new Mandat
    # takes the last day of one leaver only, the leavers taken in id order.
    starts = Counter((rows[0]["wahlperiode"], rows[0]["party"], rows[0]["valid_from"]) for rows in mandates if rows)
    for rows in sorted(mandates, key=lambda rows: rows[0]["mdb_id"] if rows else ""):
        last = rows[-1] if rows else None
        if not last or last["valid_until"] is None:
            continue
        last_day = (date.fromisoformat(last["valid_until"]) - timedelta(days=1)).isoformat()
        key = (last["wahlperiode"], last["party"], last_day)
        if last_day != last["valid_from"] and starts[key]:
            starts[key] -= 1
            last["valid_until"] = last_day
    # A rule-3 tail the pass above shortens keeps its full end in ``unrecorded``,
    # which guards one more day, never one less.
    return [row for rows in mandates for row in rows], unrecorded


#: What ``GESCHLECHT`` and ``MANDATSART`` may say; the store's tables hold them to it.
GENDERS = ("männlich", "weiblich", "divers")
MANDATSARTEN = ("Direktwahl", "Landesliste")


def _since(mdbs: Iterable[Mapping[str, Any]], since_wahlperiode: int) -> Iterable[tuple[Mapping[str, Any], str, list[Mapping[str, Any]]]]:
    """Each MdB with a Mandat from ``since_wahlperiode`` on, the id, and those Mandate."""
    for mdb in mdbs:
        periods = [period for period in mdb.get("WAHLPERIODEN") or [] if int(period["WP"]) >= since_wahlperiode]
        if periods:
            yield mdb, clean_text(mdb["ID"]), periods


def mdb_angaben(mdbs: Iterable[Mapping[str, Any]], *, since_wahlperiode: int) -> list[dict[str, Any]]:
    """One row per MdB with a Mandat from ``since_wahlperiode`` on, from the
    records ``mdb_zugehoerigkeiten`` reads: year of birth, gender and profession,
    None where the file leaves one empty. Raises StammdatenError on a gender
    outside GENDERS or a birth date that is none."""
    rows = []
    for mdb, mdb_id, _periods in _since(mdbs, since_wahlperiode):
        fields = mdb.get("BIOGRAFISCHE_ANGABEN") or {}
        gender = clean_text(fields.get("GESCHLECHT")) or None
        if gender is not None and gender not in GENDERS:
            raise StammdatenError(f"MdB {mdb_id}: GESCHLECHT {gender!r} is none of {', '.join(GENDERS)}")
        born = _stammdaten_date(fields.get("GEBURTSDATUM"), f"MdB {mdb_id}")
        rows.append({"mdb_id": mdb_id, "birth_year": born.year if born else None, "gender": gender,
                     "profession": clean_text(fields.get("BERUF")) or None})
    return rows


def _mandat(where: str, period: Mapping[str, Any]) -> dict[str, Any]:
    """How a Mandat was won and where, as ``mdb_mandate`` stores it."""
    art, number, name, land, liste = (clean_text(period.get(field)) for field in ("MANDATSART", "WKR_NUMMER", "WKR_NAME", "WKR_LAND", "LISTE"))
    if art not in MANDATSARTEN:
        raise StammdatenError(f"{where}: MANDATSART {art!r} is none of {', '.join(MANDATSARTEN)}")
    for field, code in (("WKR_LAND", land), ("LISTE", liste)):
        if code and code not in LAND_NAMES:
            raise StammdatenError(f"{where}: {field} {code!r} is no Land")
    if len({bool(number), bool(name), bool(land)}) > 1:
        raise StammdatenError(f"{where}: only some of WKR_NUMMER, WKR_NAME and WKR_LAND are filled ({number!r}, {name!r}, {land!r})")
    # str.isdigit alone accepts superscripts such as "²", which int() rejects.
    if number and not (number.isascii() and number.isdigit() and int(number) > 0):
        raise StammdatenError(f"{where}: WKR_NUMMER {number!r} is not the number of a Wahlkreis")
    if art == "Direktwahl" and not number:
        raise StammdatenError(f"{where}: a Direktwahl without a Wahlkreis")
    if art == "Landesliste" and not liste:
        raise StammdatenError(f"{where}: a Landesliste without a LISTE")
    return {"mandatsart": art, "wahlkreis_nummer": int(number) if number else None, "wahlkreis_name": name or None,
            "wahlkreis_land": land or None, "landesliste": liste or None}


def mdb_mandate(mdbs: Iterable[Mapping[str, Any]], *, since_wahlperiode: int) -> list[dict[str, Any]]:
    """One row per MdB and Wahlperiode from ``since_wahlperiode`` on, from the same
    records: the kind of Mandat, the Wahlkreis and the Landesliste, the Länder by
    their codes. Raises StammdatenError on a word or code the tables do not know,
    half a Wahlkreis, a Mandat without what it was won by, an MdB listed twice for a
    Wahlperiode, and two Direktmandate of one Wahlkreis at the same time. The winner
    of a by-election comes after the first one, at the earliest on that one's last day."""
    rows: dict[tuple[str, int], dict[str, Any]] = {}
    direct: dict[tuple[int, int], list[tuple[date, str, date | None]]] = {}
    for _mdb, mdb_id, periods in _since(mdbs, since_wahlperiode):
        for period in periods:
            wahlperiode = int(period["WP"])
            where = f"MdB {mdb_id}, WP {wahlperiode}"
            if (mdb_id, wahlperiode) in rows:
                raise StammdatenError(f"{where}: the Mandat is listed twice")
            row = rows[mdb_id, wahlperiode] = {"mdb_id": mdb_id, "wahlperiode": wahlperiode, **_mandat(where, period)}
            if row["mandatsart"] == "Direktwahl":
                direct.setdefault((wahlperiode, row["wahlkreis_nummer"]), []).append(
                    (_stammdaten_date(period.get("MDBWP_VON"), where, required=True), mdb_id, _stammdaten_date(period.get("MDBWP_BIS"), where)))
    for (wahlperiode, number), held in direct.items():
        held.sort(key=lambda mandat: mandat[:2])
        for (_von, earlier, last_day), (first_day, later, _bis) in zip(held, held[1:]):
            if last_day is None or first_day < last_day:
                raise StammdatenError(f"WP {wahlperiode}, Wahlkreis {number}: {earlier} and {later} hold the Direktmandat at the same time")
    return list(rows.values())


def party_seats(zugehoerigkeiten: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One row per Zusammenschluss (or fraktionslos), Wahlperiode and unbroken
    seat count, from ``mdb_zugehoerigkeiten`` rows: the seats of a group on a
    day are the rows of its party that cover the day. Days with no seat get no
    row. Ordered by Wahlperiode, party and first day. Raises StammdatenError
    when a row ends before it starts, which would count a negative seat."""
    changes: dict[tuple[int, str], Counter] = {}
    for row in zugehoerigkeiten:
        steps = changes.setdefault((row["wahlperiode"], row["party"]), Counter())
        steps[row["valid_from"]] += 1
        if row["valid_until"] is not None:
            steps[row["valid_until"]] -= 1
    rows: list[dict[str, Any]] = []
    for (wahlperiode, party), steps in sorted(changes.items()):
        count, open_row = 0, None
        for day in sorted(steps):
            count += steps[day]
            if count < 0:
                raise StammdatenError(f"WP {wahlperiode} {party}: {count} seats on {day}; a Zugehörigkeit ends before it starts")
            if open_row and open_row["seats"] == count:
                continue
            if open_row:
                open_row["valid_until"] = day
            open_row = None
            if count:
                open_row = {"party": party, "wahlperiode": wahlperiode, "valid_from": day, "valid_until": None, "seats": count}
                rows.append(open_row)
    return rows


def person_name_key(name: Any) -> frozenset[str]:
    """The words of a person's name, whatever their order and without titles, so
    a roll-call page's "Heßenkemper, Prof. Dr. Heiko" and the Stammdaten's "Heiko
    Heßenkemper" are one key: casefolded, without parentheses ("(Univ Kyiv)"; a bracket inside a bracket goes with its
    outer one) and without words ending in a dot. Empty for a name with no word left."""
    text = protocol_text.without_brackets(unicodedata.normalize("NFC", str(name or ""))).replace(",", " ")
    return frozenset(word for word in text.casefold().split() if not word.endswith("."))


#: How long the MdB-Stammdaten may take to record a change, in days before the
#: file's Stand: a vote on a later day is not re-filed, and the seat cross-check
#: files a disagreement on it as near the Stand (TODOS E4 deferred item 2;
#: docs/data-methods.md). The file says nothing about its lag, so the window
#: covers a summer break with room to spare.
STAMMDATEN_LAG_DAYS = 90


def last_proved_day(stand: str) -> str:
    """The last day MdB-Stammdaten with Stand ``stand`` (a UTC instant) prove a
    group on: ``STAMMDATEN_LAG_DAYS`` before the Stand's UTC day."""
    return (datetime.fromisoformat(stand).astimezone(timezone.utc).date() - timedelta(days=STAMMDATEN_LAG_DAYS)).isoformat()


@dataclass(frozen=True)
class RefilingSource:
    """``mdb_zugehoerigkeiten`` rows as ``refile_vote_members`` looks them up: the
    MdBs behind a name per Wahlperiode, each MdB's rows, each MdB's rule-3
    stretches per Wahlperiode (first day and end, as ``_mandate_stretches``
    gives them), and ``last_proved_day`` of the file's Stand."""

    mdb_ids: dict[tuple[int, frozenset[str]], set[str]]
    rows: dict[tuple[int, str], list[Mapping[str, Any]]]
    unrecorded: Mapping[tuple[int, str], list[tuple[str, str | None]]]
    last_proved_day: str


def refiling_source(zugehoerigkeiten: Iterable[Mapping[str, Any]], stand: str,
                    unrecorded: Mapping[tuple[int, str], list[tuple[str, str | None]]]) -> RefilingSource:
    """The lookup for ``zugehoerigkeiten``; ``stand`` is the file's Stand, a UTC
    instant; ``unrecorded`` holds the rule-3 stretches of the same records."""
    mdb_ids: dict[tuple[int, frozenset[str]], set[str]] = {}
    rows: dict[tuple[int, str], list[Mapping[str, Any]]] = {}
    for row in zugehoerigkeiten:
        mdb_ids.setdefault((row["wahlperiode"], person_name_key(row["name"])), set()).add(row["mdb_id"])
        rows.setdefault((row["wahlperiode"], row["mdb_id"]), []).append(row)
    return RefilingSource(mdb_ids, rows, dict(unrecorded), last_proved_day(stand))


def stammdaten_refiling_source(mdbs: list[Mapping[str, Any]], stand: str, *, since_wahlperiode: int) -> RefilingSource:
    """The ``refiling_source`` of MdB-Stammdaten records with Stand ``stand``.
    Raises StammdatenError as ``mdb_zugehoerigkeiten`` does."""
    zugehoerigkeiten, unrecorded = _zugehoerigkeiten_and_unrecorded(mdbs, since_wahlperiode)
    return refiling_source(zugehoerigkeiten, stand, unrecorded)


def _proved_group(source: RefilingSource, wahlperiode: int | None, name: Any, day: str) -> str | None:
    """The group the Stammdaten prove for the member named ``name`` on ``day``, or
    None where they prove none and the page stands:

        within 90 days of the Stand, or after it ─► None  (the file may not record
                                                           a change yet)
        no one MdB of that name in the WP ────────► None  (a namesake, or no such MdB)
        a Mandat day no record covers, or the ────► None  (a Mandat or a change
          day a record takes over from one               entered late reads
                                                         fraktionslos)
        a change on that very day ────────────────► None  (the day can't say which
                                                           came first)
        no row covers the day ────────────────────► None
    """
    key = person_name_key(name)
    ids = source.mdb_ids.get((wahlperiode, key), ()) if key else ()
    if day > source.last_proved_day or len(ids) != 1:
        return None
    mdb_id = next(iter(ids))
    # A stretch's end is the day a record takes over (a change day the merged
    # seat rows can hide) or the first day after the Mandat, which no row of
    # this Mandat covers: both prove nothing.
    if any(start <= day and (end is None or day <= end) for start, end in source.unrecorded.get((wahlperiode, mdb_id), ())):
        return None
    rows = source.rows[(wahlperiode, mdb_id)]
    if any(day in (row["valid_from"], row["valid_until"]) for row in rows):
        return None
    covering = [row for row in rows if row["valid_from"] < day and (row["valid_until"] is None or day < row["valid_until"])]
    return covering[0]["party"] if len(covering) == 1 else None


_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def refile_vote_members(vote: Mapping[str, Any], wahlperiode: int | None, source: RefilingSource | None) -> bool:
    """Mark each member the Stammdaten place in another group than the roll-call
    page does with ``refiled_to`` (docs/source-errors.md E4), after clearing any
    mark an earlier run left: the mark is always worked out from what the page
    printed. Without ``source`` no member is marked. Returns False for a vote left
    as the page has it because the page contradicts itself on a group of a move:
    its row does not count exactly the members the list names under it (no row, a
    Stimme that is no count, or a chart that already holds the Stimme where the
    Stammdaten put it). Else True."""
    members = vote.get("members") or []
    for member in members:
        member.pop("refiled_to", None)
    day = str(vote.get("date") or "")
    if source is None or not _ISO_DAY.fullmatch(day):
        return True
    listed_times = Counter(person_name_key(member.get("name")) for member in members)
    moves = []
    for member in members:
        group = _proved_group(source, wahlperiode, member.get("name"), day)
        listed = zusammenschluss(member.get("faction")) or "Unbekannt"
        if group and group != listed and listed_times[person_name_key(member.get("name"))] == 1:
            moves.append((member, listed, group))
    if not moves:
        return True
    counted = {row["name"]: Counter(row["counts"]) for row in merge_fractions(vote.get("fractions"))}
    named: dict[str, Counter] = {}
    for member in members:
        named.setdefault(zusammenschluss(member.get("faction")) or "Unbekannt", Counter())[member.get("vote")] += 1
    if any(counted.get(group, Counter()) != named.get(group, Counter()) for move in moves for group in move[1:]):
        return False
    for member, _listed, group in moves:
        member["refiled_to"] = group
    return True


def refile_report_votes(report: Mapping[str, Any], source: RefilingSource | None) -> list[str]:
    """``refile_vote_members`` on every copy of every vote in ``report`` (a vote can
    sit under two TOPs, and each copy is rendered). Returns the votes it had to
    leave as the page has them."""
    number = report_wahlperiode(report)
    wahlperiode = int(number) if number.isascii() and number.isdigit() else None
    refused = []
    for votes in [*(item_votes(item) for item in report.get("agenda_items") or []), report.get("sitting_votes") or []]:
        for vote in votes:
            if not refile_vote_members(vote, wahlperiode, source):
                refused.append(vote_identity(vote))
    return refused


#: Each Wahlperiode's legal number of seats, overhang and balance seats
#: included (C1 plan rule 6). A Wahlperiode missing here fails the size check.
BUNDESTAG_SIZES = {18: 631, 19: 709, 20: 736, 21: 630}


def check_seat_totals(seats: Iterable[Mapping[str, Any]], sizes: Mapping[int, int] = BUNDESTAG_SIZES) -> None:
    """Rule 6: on no day do a Wahlperiode's ``party_seats`` add up to more than
    its legal size, and on some day they reach it (its first, when the
    Stammdaten are whole). Raises StammdatenError naming the Wahlperiode."""
    changes: dict[int, Counter] = {}
    for row in seats:
        steps = changes.setdefault(row["wahlperiode"], Counter())
        steps[row["valid_from"]] += row["seats"]
        if row["valid_until"] is not None:
            steps[row["valid_until"]] -= row["seats"]
    for wahlperiode, steps in sorted(changes.items()):
        size = sizes.get(wahlperiode)
        if size is None:
            raise StammdatenError(f"WP {wahlperiode} has no legal size in BUNDESTAG_SIZES; add it there")
        total = largest = 0
        for day in sorted(steps):
            total += steps[day]
            if total > size:
                raise StammdatenError(f"WP {wahlperiode}: {total} seats on {day}, more than the legal {size}")
            largest = max(largest, total)
        if largest < size:
            raise StammdatenError(f"WP {wahlperiode}: at most {largest} seats on any day, never the legal {size}")
