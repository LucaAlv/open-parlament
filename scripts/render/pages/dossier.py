"""protocols/<Sitzung>.html: the Dossier of one Sitzung, read from the store (``Stored``).

The Sitzung comes in the shape of a parsed report (``stored_report``). Its cached report
gives only the records of the development view, which no store holds.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

import derive
import render_html
import speech_kinds
import validate_dip_protocol
from dip_text import join_with_und
from features.votes import SittingVotes, VotePanelContext
from render_html import (
    contribution_counts, distinct_document_count, format_count, format_date, format_int, item_stats,
    listed_label_and_title, mp_page_href, percent, resumed_items_joined, report_cut, safe_href, source_url,
    speech_anchor, split_heading, top_document_sources, top_documents, vote_key,
)
from stable_ids import (
    AgendaKey, agenda_keys, contribution_occurrence_id, key_text, printed_in, source_index,
    withheld_contribution_id, withheld_occurrence_id,
)

from .. import shell
from ..components.lists import Bullets, figures, folded_group, prose, share_line, tag_list, tally
from ..components.provenance import Part, Reference, beleg, gap, slip
from ..components.sitting import Ranked, item as item_section, papers, ranking
from ..components.speech import Contribution, NOT_COUNTED, SpeakerRow, speakers, speech, speech_text
from ..markup import Html, Template, Url, attrs, href, join, trusted
from . import _dossier_votes

_NOTE = Template("text", '<p class="note">{text}</p>')
_PARAGRAPH = Template("text", "<p>{text}</p>")
_LINK = Template("target text", '<a href="{target}">{text}</a>')
_HEADING = Template("text", "<h3>{text}</h3>")
_SECTION = Template("state heading body", "<section {state}><h2>{heading}</h2>{body}</section>")
_NAMED = Template("anchor text", '<span id="{anchor}">{text}</span>')


def printed_page(place: Mapping[str, Any] | None) -> str:
    """A place of the Protokoll as it is cited, "10219 B"; "" without one."""
    if not place or not place.get("page"):
        return ""
    return f"{place['page']} {place['quadrant']}" if place.get("quadrant") else str(place["page"])


def page_range_text(item: dict[str, Any]) -> str:
    page_range = item.get("page_range") or {}
    start, end = printed_page(page_range.get("start")), printed_page(page_range.get("end"))
    if not start or not end:
        return "keine Seitenangabe"
    return f"S. {start}" if start == end else f"S. {start} bis {end}"


def share_percent(value: int, total: int) -> str:
    """A share in whole percent, a half up. One that is not 0 never reads as none, one that is not all never as all."""
    share = percent(value, total)
    if 0 < share < 1:
        return "unter 1 %"
    if 99 < share < 100:
        return "über 99 %"
    return f"{(200 * value + total) // (2 * total) if total else 0} %"


def speaker_profile(speaker: dict[str, Any] | None) -> dict[str, Any] | None:
    profile = (speaker or {}).get("abgeordnetenwatch")
    if isinstance(profile, dict) and profile.get("url"):
        source_url(profile["url"], "abgeordnetenwatch")
        return profile
    return None


def pdf_page_href(protocol: Mapping[str, Any], page: Any) -> Url | None:
    """The protocol's PDF at a printed page, else the PDF itself, else None. The
    target is the anchor the Bundestag sets per printed page (``#P.11593``), the one
    DIP links to: the file's own page number counts the Inhaltsverzeichnis in front
    of the first printed page, whose length the XML does not give."""
    pdf = safe_href(protocol.get("pdf_url"))
    printed = str(page or "")
    if not pdf:
        return None
    return href(f"{pdf}#P.{printed}" if printed.isdecimal() else pdf)


def printed_at(protocol: Mapping[str, Any], place: Mapping[str, Any] | None) -> Reference:
    """The Plenarprotokoll as the source of what stands at ``place`` in it, linked to that page of the PDF."""
    where = printed_page(place).replace(" ", "\u00a0")
    name = f"Plenarprotokoll {protocol.get('dokumentnummer') or ''}".strip()
    return Reference(f"{name}, S.\u00a0{where}" if where else name, pdf_page_href(protocol, (place or {}).get("page")))


def cut_gap(report: dict[str, Any]) -> Html | None:
    """What a cut Sitzung's page says under its head (step 7): where the file stops, what
    it announces, what DIP lists after it, the PDF at that page and DIP's speakers. No row
    looks like a Rede. None for a whole Sitzung."""
    cut = report_cut(report)
    if cut is None:
        return None
    protocol = report.get("protocol") or {}
    page, quadrant = cut.get("page"), cut.get("quadrant")
    place = f"Seite {page}{' ' + quadrant if quadrant else ''}" if page else ""
    if place and cut.get("place_from") == "dip":
        place += " (Seite laut DIP)"
    stop = f"Die Protokolldatei des Bundestages endet nach der Rede auf {place}." if place else (
        "Die Protokolldatei des Bundestages endet vor dem Ende der Sitzung.")
    announced = format_date(cut.get("announced"))
    edition = (f" Sie ist eine Erstausgabe; den endgültigen Bericht kündigt sie für den {announced} an, "
               "er erschien nur als PDF.") if announced else " Sie ist eine Erstausgabe; der endgültige Bericht erschien nur als PDF."
    if not cut["indexed"]:
        missing = " DIP hat diese Sitzung noch nicht erfasst; wie viel fehlt, ist offen."
    else:
        counts = (f"{format_count(cut['reden'], 'Rede', 'Reden')} und "
                  f"{format_count(cut['zu_protokoll'], 'zu Protokoll gegebene Rede', 'zu Protokoll gegebene Reden')}")
        floor = "mindestens " if cut["unplaced_reden"] else ""
        missing = f" Laut DIP fehlen danach {floor}{counts}; keine Zahl auf dieser Seite enthält sie."
        if cut["unplaced_reden"]:
            missing += (f" {format_count(cut['unplaced_reden'], 'weitere Rede', 'weitere Reden')} nennt DIP an der Stelle "
                        "des Abbruchs, ohne dass sich sagen lässt, ob sie davor oder danach liegen.")
    target = pdf_page_href(protocol, page)
    rows = []
    for entry in cut.get("entries") or []:
        bits = [str(entry.get("speaker") or "Ohne Namen")]
        if entry.get("page"):
            bits.append(f"S. {printed_page(entry)}")
        if entry.get("kind") == "zu_protokoll":
            bits.append("zu Protokoll")
        rows.append(" · ".join(bits))
    return gap(
        "Protokolldatei endet vorzeitig", stop + edition + missing, anchor="cut-gap-title",
        # "ab Seite" only where the link opens there: without a page it is the bare PDF.
        way_back=None if target is None else (f"Im PDF ab Seite {page}" if "#P." in target else "Vollständiges Protokoll als PDF", target),
        body=folded_group(f"Von DIP genannt, nicht gedruckt ({format_int(len(rows))})", prose([Bullets(rows)]), quiet=True) if rows else None,
    )


def _name_of(contribution: Mapping[str, Any], item: Any) -> str:
    """What two Beiträge with one key have in common: the rede id, or the place the key is made of without one."""
    rede_id = key_text(contribution.get("rede_id"))
    return f"rede id {rede_id!r}" if rede_id else f"agenda item {item!r} and sequence {contribution['sequence']}, and have no rede id"


def refuse_repeated_card_keys(report: dict[str, Any], protocol: dict[str, Any]) -> None:
    """A card's HTML id is its Beitrag's occurrence id, which covers the whole
    protocol, so two Beiträge with one key (a rede id equal after key_text) would
    share an id and a parent link would go to the first. The store cannot hold the
    pair (primary key on contributions.id); a fetched report with one is refused
    here, before it replaces the cached one."""
    seen: set[str] = set()
    items = report.get("agenda_items") or []
    for source, agenda_key in [(report, None), *zip(items, agenda_keys(items))]:
        for c in source.get("xml_contributions") or []:
            key = contribution_occurrence_id(protocol.get("id"), agenda_key, c["sequence"], c.get("rede_id"))
            if key in seen:
                raise ValueError(f"protocol {protocol.get('id')}: two Beiträge share {_name_of(c, agenda_key)}, so their cards would share one HTML id")
            seen.add(key)


@dataclass(frozen=True)
class Parent:
    """What a Beitrag names as the unit it is printed in or answers: a link inside the page."""

    label: str
    anchor: str
    #: Why the unit is not on the page, where only its name is.
    note: str = ""


def parent_of(c: dict[str, Any], item: dict[str, Any], protocol: dict[str, Any], agenda_key: AgendaKey | None) -> Parent | None:
    # Keys are matched by the store's rule (key_text), so a key differing only in
    # whitespace still finds its parent, and a blank one looks nothing up.
    parent = key_text(c.get("parent_rede_id"))
    if not parent:
        return None
    # A nested turn names the unit that prints it in its key; an Erwiderung printed in a Kurzintervention answers for another.
    contained = printed_in(c.get("rede_id")) == parent
    parent_label = "Enthaltende Rede" if contained else "Bezugsrede"
    for i, speech in enumerate(item.get("xml_speakers") or []):
        if key_text(speech.get("rede_id")) == parent:
            return Parent(parent_label, speech_anchor(item, speech, i))
    for other in item.get("xml_contributions") or []:
        if key_text(other.get("rede_id")) == parent:
            return Parent("Enthaltender Beitrag", contribution_occurrence_id(protocol.get("id"), agenda_key, other["sequence"], other.get("rede_id")))
    # The containing Beitrag of a nested turn was erased (ADR 0007): link to its
    # name on the line withheld_contributions prints. Matched through the
    # id function, so a key the store cleans still finds its row. A withheld
    # Rede's own nested turns are never stored as Beiträge, so this branch never
    # meets a withheld Rede; a Kurzintervention answering one is the next branch.
    anchor = withheld_contribution_id(protocol.get("id"), parent)
    for other in item.get("xml_withheld_contributions") or []:
        if withheld_contribution_id(protocol.get("id"), other.get("rede_id")) == anchor:
            return Parent("Enthaltender Beitrag", anchor, speech_kinds.WITHHELD_REASONS[speech_kinds.ERASED][0])
    # A Kurzintervention or Erwiderung is printed outside the Rede it answers and stays
    # stored when that Rede is withheld (ADR 0005) or erased (ADR 0007): link to that
    # Rede's name on the line top_withheld prints, matched through the id
    # function. The line gives the reason; the card says only that the Rede is
    # withheld, or that its text was removed. A withheld unit that would not be a
    # Rede (``would_be``, e.g. one read as a Zwischenfrage) is an „Einheit“ there,
    # as ``withheld_noun`` calls it on that line.
    anchor = withheld_occurrence_id(protocol.get("id"), parent)
    for other in item.get("xml_withheld") or []:
        if withheld_occurrence_id(protocol.get("id"), other.get("rede_id")) == anchor:
            note = (speech_kinds.WITHHELD_REASONS[speech_kinds.ERASED][0]
                    if other.get("reason") == speech_kinds.ERASED else "zurückgehalten")
            unit_label = parent_label if withheld_noun([other], 1) == "Rede" else (
                "Enthaltende Einheit" if contained else "Bezugseinheit")
            return Parent(unit_label, anchor, note)
    return None


@dataclass(frozen=True)
class Places:
    """Where the Beiträge of one Tagesordnungspunkt stand on the page."""

    #: The list before the Reden, in the order of the Protokoll.
    listed: list[dict[str, Any]]
    #: rede_id of a Rede -> the Kurzinterventionen and Erwiderungen printed directly after it.
    after: dict[str, list[dict[str, Any]]]
    #: rede_id of a Rede -> its Zwischenfragen, which are ``listed``: the store has no place for them in the text.
    asked: dict[str, list[dict[str, Any]]]
    #: The Reden, each with its position among them, and the Ansprachen (None), as held.
    spoken: list[tuple[int | None, dict[str, Any]]]


def places(item: dict[str, Any]) -> Places:
    """An answer to a Rede stands in it where the Protokoll prints nothing in between;
    one that follows another unit stays in the list, as its link says more there."""
    contributions = item.get("xml_contributions") or []
    for c in contributions:
        speech_kinds.validate_kind(c["kind"])
    answers = {c["sequence"]: c for c in contributions if c["kind"] in {speech_kinds.KURZINTERVENTION, speech_kinds.ERWIDERUNG}}
    after: dict[str, list[dict[str, Any]]] = {}
    asked: dict[str, list[dict[str, Any]]] = {}
    reden = item.get("xml_speakers") or []
    for speech in reden:
        rede_id = key_text(speech.get("rede_id"))
        place = speech.get("sequence")
        while rede_id and place is not None and (answer := answers.get(place + 1)) and key_text(answer.get("parent_rede_id")) == rede_id:
            after.setdefault(rede_id, []).append(answer)
            place += 1
        if zwischenfragen := [c for c in contributions if c["kind"] == speech_kinds.ZWISCHENFRAGE and rede_id and key_text(c.get("parent_rede_id")) == rede_id]:
            asked[rede_id] = zwischenfragen
    moved = {id(c) for group in after.values() for c in group}
    spoken: list[tuple[int | None, dict[str, Any]]] = [*enumerate(reden), *((None, c) for c in contributions if c["kind"] == speech_kinds.ANSPRACHE)]
    if len(spoken) > len(reden):
        spoken.sort(key=lambda row: row[1]["sequence"])
    return Places([c for c in contributions if id(c) not in moved and c["kind"] != speech_kinds.ANSPRACHE], after, asked, spoken)


def has_parts(speech: dict[str, Any], where: Places) -> str:
    """What one Rede has besides its text: "mit 2 Zwischenfragen und 1 Kurzintervention", else ""."""
    rede_id = key_text(speech.get("rede_id"))
    counts = Counter(c["kind"] for c in [*where.asked.get(rede_id, ()), *where.after.get(rede_id, ())])
    return "mit " + join_with_und([format_count(counts[kind], *speech_kinds.KIND_LABELS[kind]) for kind in (
        speech_kinds.ZWISCHENFRAGE, speech_kinds.KURZINTERVENTION, speech_kinds.ERWIDERUNG) if counts[kind]]) if counts else ""


def ansprache_role(c: dict[str, Any]) -> str:
    """ADR 0004: the page names in what capacity the address was given."""
    speaker = c.get("speaker") or {}
    return derive.role_without_name(derive.role_text(speaker), (
        speaker.get("display_name"), speaker.get("first_name"), speaker.get("last_name"))) or ""


#: Not that the Protokoll prints none: 19/2 has Altmaier's Rede, in a file that gives its text to nobody (docs/source-errors.md, E2).
NO_TEXT = "Der Text dieser Rede fehlt in unseren Daten. Maßgeblich ist das Protokoll."
ZWISCHENFRAGEN_PLACE = "Zwischenfragen druckt das Protokoll innerhalb der Rede. Hier stehen sie davor, mit einem Link zur Rede."


@dataclass(frozen=True)
class Beitraege:
    """The Beiträge of one TOP or, with ``agenda_key`` None, of the sitting outside any TOP.
    ``agenda_key`` is the item's in ``agenda_keys`` of the whole sitting, so an element's
    HTML id is the stored ``contributions.id``."""

    item: dict[str, Any]
    protocol: dict[str, Any]
    agenda_key: AgendaKey | None
    mp_lookup: dict[str, str] | None = None

    def key(self, c: dict[str, Any]) -> str:
        return contribution_occurrence_id(self.protocol.get("id"), self.agenda_key, c["sequence"], c.get("rede_id"))

    def name(self, c: dict[str, Any]) -> str:
        return derive.speaker_display_name(c.get("speaker") or {}) or "Nicht zugeordnet"

    def person(self, c: dict[str, Any]) -> Url | None:
        """The speaker's page. The registry lookup keys occurrences; never guess a person from a name."""
        person = (self.mp_lookup or {}).get(self.key(c))
        return href(f"../abgeordnete/{person}.html") if person else None

    def row(self, c: dict[str, Any]) -> Html:
        """A Beitrag in the list: who and what it is, opening to its text and to what it belongs to."""
        found, person = parent_of(c, self.item, self.protocol, self.agenda_key), self.person(c)
        links = [_PROFILE.render(target=person)] if person else []
        if found:
            links.append(_LINK.render(target=href(f"#{found.anchor}"), text=found.label) + (f" ({found.note})" if found.note else ""))
        return beleg(
            _ROW.render(name=self.name(c), kind=speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0])),
            slip(Part(printed_at(self.protocol, c.get("source_page")), speech_text(c.get("paragraphs") or []))) + (_AFTER.render(links=_apart(links)) if links else ""),
            anchor=self.key(c))

    def ansprache(self, c: dict[str, Any]) -> Html:
        place = printed_page(c.get("source_page"))
        kind = speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0])
        return speech(
            self.key(c), self.name(c), [kind, f"S. {place}" if place else ""], c.get("paragraphs") or [], origin=printed_at(self.protocol, c.get("source_page")),
            fraktion=None, kind=kind, role=ansprache_role(c), after=_profiles(self.person(c), c.get("speaker")))

    def answer(self, c: dict[str, Any]) -> Contribution:
        """A Kurzintervention or Erwiderung at the end of the Rede it follows."""
        return Contribution(
            self.key(c), speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0]), self.name(c),
            printed_at(self.protocol, c.get("source_page")), c.get("paragraphs") or [], self.person(c))


_PROFILE = Template("target", '<a href="{target}">Profil auf open-parlament</a>')
_OTHER_PROFILE = Template("target", '<a href="{target}">Profil auf abgeordnetenwatch.de</a>')
_ROW = Template("name kind", '<span class="frak">{name}</span> · {kind}')
_AFTER = Template("links", '<p class="speech-after">{links}</p>')
_APART = Template("link", "<span>{link}</span>")


def _apart(links: Iterable[Html]) -> Html:
    return join((_APART.render(link=link) for link in links), " ")


def _profiles(person: Url | None, speaker: dict[str, Any] | None) -> Html | None:
    """Below a slip: the speaker's page here, and on abgeordnetenwatch.de."""
    other = speaker_profile(speaker)
    links = ([_PROFILE.render(target=person)] if person else []) + ([_OTHER_PROFILE.render(target=href(other["url"]))] if other else [])
    return _apart(links) if links else None


def contribution_rows(beitraege: Beitraege, listed: list[dict[str, Any]]) -> Html:
    """The Beiträge that stand in a list of their own, and where the Protokoll prints
    those a reader would look for inside a Rede."""
    note = _NOTE.render(text=ZWISCHENFRAGEN_PLACE) if any(c["kind"] == speech_kinds.ZWISCHENFRAGE for c in listed) else ""
    return _ROWS.render(rows=join(map(beitraege.row, listed))) + note if listed else join(())


_ROWS = Template("rows", '<div class="contributions">{rows}</div>')


def top_contributions(item: dict[str, Any]) -> Html:
    """The Beiträge of one agenda item by kind: what was said there that is no
    Rede. Empty when there are none."""
    counts = contribution_counts(item)
    for kind in counts:
        speech_kinds.validate_kind(kind)
    if not counts:
        return join(())
    return _NOTE.render(text="Weitere Beiträge, keine Reden und nicht mitgezählt: " + ", ".join(
        format_count(counts[kind], *speech_kinds.KIND_LABELS[kind]) for kind in speech_kinds.CONTRIBUTION_KINDS if counts.get(kind)) + ".")


def withheld_speaker_name(speaker: dict[str, Any] | None) -> str:
    """The speaker of a withheld unit as the line names them: the name as the cards
    print it (``derive.undouble``), with the Fraktion when the record has one."""
    speaker = speaker or {}
    name = derive.undouble(speaker.get("display_name")) or "Unbekannter Redner"
    return f"{name} ({speaker['fraktion']})" if speaker.get("fraktion") else name


def withheld_noun(rows: list[dict[str, Any]], count: int) -> str:
    """What the Dossier calls ``count`` of one agenda item's withheld units: Rede(n)
    where each counts as a withheld Rede (``validate_dip_protocol.WOULD_BE_REDE``),
    else Einheit(en), which is true of a unit read as a Zwischenfrage, the
    Redner's own words or another Beitrag kind as well."""
    reden = all(row.get("would_be") in validate_dip_protocol.WOULD_BE_REDE for row in rows)
    if count == 1:
        return "Rede" if reden else "Einheit"
    return "Reden" if reden else "Einheiten"


def top_withheld(item: dict[str, Any], protocol: dict[str, Any]) -> Html:
    """The units of one agenda item the parser withheld (ADR 0005) or erased on
    request (ADR 0007), Reden or units a reviewed entry reads as a Beitrag kind
    (``withheld_noun``): who, and why, without the text. They count nowhere, so the page says so instead of
    leaving a speaker out silently. Each name carries the id its stored row has, so a
    Kurzintervention or Erwiderung answering the Rede links to it. Empty when there are none."""
    rows = item.get("xml_withheld") or []
    if not rows:
        return join(())
    parts = []
    # A whole Rede of another speaker that a unit's entry reads in it (``turns``) is a
    # withheld Rede too (owner decision 2026-12-14): it follows its unit on the line
    # and in the count, as the gap note and DATA.md count it.
    counted: list[dict[str, Any]] = []
    for row in rows:
        label = speech_kinds.WITHHELD_REASONS.get(row.get("reason"), (row.get("reason") or "", ""))[0]
        anchor = withheld_occurrence_id(protocol.get("id"), row.get("rede_id"))
        entry = f"{withheld_speaker_name(row.get('speaker'))}: {label}"
        parts.append(_NAMED.render(anchor=anchor, text=entry))
        counted.append(row)
        for turn in row.get("nested_turns") or []:
            if turn.get("would_be") in validate_dip_protocol.WOULD_BE_REDE:
                parts.append(f"{withheld_speaker_name(turn.get('speaker'))}: ganze Rede in dieser Einheit")
                counted.append(turn)
    nested = len(counted) - len(rows)
    if nested and withheld_noun(rows, len(rows)) not in ("Rede", "Reden"):
        # Beside a unit that is no Rede, the units and the nested Reden are counted
        # apart: a nested Rede is no unit of its own (19/18).
        count = (f"{format_int(len(rows))} {withheld_noun(rows, len(rows))} und {format_int(nested)} "
                 f"{'ganze Rede' if nested == 1 else 'ganze Reden'} darin")
    else:
        count = f"{format_int(len(counted))} {withheld_noun(counted, len(counted))}"
    # An erased Rede keeps no text anywhere (ADR 0007): the pointer says so.
    erased = sum(row.get("reason") == speech_kinds.ERASED for row in rows)
    where = ("Grund in withheld_units." if erased == len(rows)
             else "Text und Grund in withheld_units, außer wo der Text auf Verlangen entfernt ist." if erased
             else "Text und Grund in withheld_units.")
    if nested:
        where = where[:-1] + ", die ganzen Reden anderer Redner darin in withheld_turns."
    return _NOTE.render(text=join((f"Zurückgehalten, nicht mitgezählt ({count}): ", join(parts, "; "), f". {where}")))


def withheld_contributions(item: dict[str, Any], protocol: dict[str, Any]) -> Html:
    """The Beiträge of one agenda item, or of the sitting, erased on request
    (ADR 0007): who, and of what kind, without the text. An erased Beitrag counts
    nowhere and is gone from the cards, so the page names it here. Each name carries
    the id its stored row has, so a turn whose containing Beitrag was erased links
    to it. Empty when there are none."""
    rows = sorted(item.get("xml_withheld_contributions") or [], key=lambda row: row["sequence"])
    if not rows:
        return join(())
    parts = []
    for row in rows:
        speech_kinds.validate_kind(row["kind"])
        anchor = withheld_contribution_id(protocol.get("id"), row["rede_id"])
        entry = f"{withheld_speaker_name(row.get('speaker'))}, {speech_kinds.KIND_LABELS[row['kind']][0]}"
        parts.append(_NAMED.render(anchor=anchor, text=entry))
    noun = "Beitrag" if len(rows) == 1 else "Beiträge"
    # An erased Beitrag's reason is always "erased" (validate_dip_protocol.erased_contribution),
    # so the line gives none per row; withheld_contributions keeps no text.
    return _NOTE.render(text=join((
        f"Auf Verlangen entfernt, nicht mitgezählt ({format_int(len(rows))} {noun}): ", join(parts, "; "), ". Grund in withheld_contributions.")))


NO_REDEN_PROCEDURAL = ("Keine Reden: Was das Protokoll hier als Rede druckt, sind Verfahrensschritte "
                       "(Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung), die nicht als Rede zählen.")


#: What a heading paragraph opens with. The marker is a sub-item's letter ("a)", "4 a)",
#: "ZP 2 b)") or the number of a whole item ("ZP 2", "22 Beratung …"); other numbers belong
#: to the text ("17. Juni 1953", "15. Bericht …"). A dash opens an entry inside a
#: sub-item, but "– Einzelplan 20 –" is a title between dashes, unless it opens a reading.
_TOP_MARKER = re.compile(
    r"(?P<marker>(?:ZP ?\d+\.?|(?:\d+|[IVX]+)\.?"
    r"(?= ?(?:[a-z]{1,4}\)|–|- |(?:Beratung|Erste|Zweite|Dritte|Wahlvorschlag)\b)))?"
    r" ?(?:[a-z]{1,4}\))?) ?(?P<dash>(?:–|-(?= ))(?:(?= ?(?:Erste|Zweite|Dritte)\b)|(?!.*[–-]$)))? ?"
)

#: What some protocols print bold below an item though it is no subject: its Drucksache, and
#: that the lead committee of its referral is disputed.
_TOP_REFERENCE = re.compile(r"Drucksachen? \d|Federführung strittig")

#: What some protocols print bold between two titles though it names nothing: a joining word, the number of a proposal.
_TOP_JOINING = re.compile(r"und|mit|sowie|KOM ?\(\d{4}\).*")

#: A number in a column of its own ("1→Eidesleistung …") marks an item whatever follows it.
_TOP_NUMBER = re.compile(r"\t*(\d+)\t+")

#: What still belongs to an item after its Drucksache: the report on it, what it is about, and
#: the rest of the committees it goes to. Anything else opens the next item.
_TOP_SAME_ITEM = re.compile(r"(?:\w+ )?(?:Beschlussempfehlung|Bericht)\b|hier:|Stellungnahme\b|Ausschuss für\b")

#: What opens an item of its own even where no Drucksache is printed before it.
_TOP_NEW_ITEM = re.compile(r"(?:(?:Erste|Zweite|Zweite und dritte|Dritte) )?Beratung\b|Wahlvorschl[aä]ge?\b")

#: A reading or final vote as the chair calls it later in the sitting ("dritten Beratung").
#: The Protokoll prints it bold among the speeches, so it is no title and no part of the item
#: above it.
_TOP_READING = re.compile(r"(?:zweite|dritte)n? Beratung|Schlussabstimmung", re.IGNORECASE)

#: What closes some sittings: a correction to the record of an earlier one, printed bold after
#: the last item. It is no title either, and its own text can follow it. ``heading_lines`` ends
#: before it, so ``top_parts`` meets none.
_TOP_CORRECTION = re.compile(r"Berichtigung(?:en)?")

#: DESIGN.md "Long words and long titles": a longer official title is set in body, not in a heading.
TOP_TITLE_CHARS = 140


def top_parts(item: dict[str, Any]) -> list[dict[str, Any]]:
    """The heading of an agenda item as the parts the Protokoll prints: each a dict of
    ``marker`` and ``content``, whose entries are paragraphs or, for a dash, a part.

    Empty where the item is titled by its ``heading`` as it is: the report has no
    ``heading_paragraphs`` (parsed before it held them), they do not add up to ``heading``,
    or one short paragraph is the whole heading.
    """
    paragraphs = item.get("heading_paragraphs") or []
    heading = derive.clean_text(item.get("heading"))
    lines = validate_dip_protocol.heading_lines(paragraphs)
    made = {id(line) for line in lines}  # by identity: two lines can be equal
    if validate_dip_protocol.joined_heading(paragraphs) != heading:
        return []
    if len(heading) <= TOP_TITLE_CHARS and len(lines) == 1:
        return []
    parts: list[dict[str, Any]] = []
    part: dict[str, Any] | None = None
    entry: dict[str, Any] | None = None
    part_column = entry_column = entries = 0
    after_subject = after_reference = False
    for paragraph in paragraphs:
        if id(paragraph) not in made:
            if "NaS" in paragraph["klasse"]:
                # A line that ``heading`` leaves out, such as the chair's call of the next item:
                # what follows must not stand under the item before it.
                part = None
            elif "Drs" in paragraph["klasse"] or _TOP_REFERENCE.match(derive.clean_text(paragraph["text"])):
                after_reference = True
            continue
        subject = paragraph["klasse"] in {"T_fett", "T_E_fett"}
        text = derive.clean_text(paragraph["text"])
        match = _TOP_MARKER.match(text)
        marker, dash, start = match["marker"].strip(), match["dash"], match.end()
        number = None if marker else _TOP_NUMBER.match(paragraph["text"])
        if number:
            marker, dash, start = number[1], None, len(number[1]) + 1
        elif part and marker and subject and after_subject and not after_reference:
            # "b)" printed bold right below "hier: a)" (19/68): a list inside the title, no item.
            marker, dash, start = "", None, 0
        reference = bool(_TOP_REFERENCE.match(text))
        reading = bool(_TOP_READING.fullmatch(text))
        apart = reading or bool(_TOP_CORRECTION.fullmatch(text))
        # The tabs up to a text are its column in print. Wahlperiode 18 and 19 print
        # almost none (0), 20 only some: there only a report leaves an entry, once it can
        # be on several.
        # A second tab after a dash moves its text, not the entry (20/119 TOP 6).
        column = re.sub(r"(–\t)\t+", r"\1", paragraph["text"]).count("\t")
        if part and not marker and not dash:
            if entry and (
                column < entry_column if column
                else entries > 1 and (after_reference or not subject and _TOP_SAME_ITEM.match(text))
            ):
                entry = None
            if (
                0 < column < part_column
                or apart
                or (after_reference and not reference and not _TOP_SAME_ITEM.match(text))
                or (after_subject and not subject and _TOP_NEW_ITEM.match(text))
            ):
                part = None
        elif dash and not entries and after_reference and _TOP_NEW_ITEM.match(text[start:]):
            # The first of several bills, after an item that has no dash of its own.
            part = None
        if marker or not part:
            part, entry, entries = {"marker": marker, "content": []}, None, 0
            part_column = column - bool(dash) if marker else 0
            parts.append(part)
        if dash:
            entry, entry_column, entries = {"marker": dash, "content": []}, column, entries + 1
            part["content"].append(entry)
        (entry or part)["content"].append({
            "subject": subject and not reference and not apart and not _TOP_JOINING.fullmatch(text),
            "text": text[start:],
        })
        # The next item can follow a reading as it follows a Drucksache.
        after_subject, after_reference = subject, reference or reading
    return parts


_PARTS = Template("cells", '<div class="top-parts">{cells}</div>')
_MARKER = Template("marker", '<span class="top-marker">{marker}</span>')
_PART = Template("content", '<div class="top-part">{content}</div>')
_SUBJECT = Template("text", '<p class="top-subject">{text}</p>')


def parts_as_printed(parts: list[dict[str, Any]]) -> Html:
    """``top_parts`` as markup. Every marker is text, so print and copying keep the wording whole."""
    return _PARTS.render(cells=join(
        join((_MARKER.render(marker=part["marker"]) if part["marker"] else "", _PART.render(content=join(
            parts_as_printed([entry]) if "content" in entry else (_SUBJECT if entry["subject"] else _PARAGRAPH).render(text=entry["text"])
            for entry in part["content"]))))
        for part in parts))


def sitting_dates(protocol: Mapping[str, Any]) -> str:
    """When the Sitzung was and when its Protokoll was distributed, which DIP does not
    give for every one (no Sitzung of Wahlperiode 18)."""
    distributed = format_date(protocol.get("verteildatum"))
    return f"Sitzung vom {format_date(protocol.get('datum'))}" + (f" · verteilt am {distributed}" if distributed else "")


def protocol_title(report: dict[str, Any]) -> str:
    protocol = report.get("protocol") or {}
    return f"open-parlament · {protocol.get('dokumentnummer', 'Plenarprotokoll')}"


def speaker_rows(where: Places, stats: dict[str, Any], beitraege: Beitraege) -> Html:
    """Who spoke, in order, each row a link to the Rede or Ansprache."""
    rows = []
    for position, unit in where.spoken:
        speaker, place = unit.get("speaker") or {}, printed_page(unit.get("source_page"))
        if position is None:
            who, anchor, party = speech_kinds.label_start(speech_kinds.KIND_LABELS[unit["kind"]][0]), beitraege.key(unit), None
        else:
            party = stats["parties"][position]
            who, anchor = office_or(speaker, party), speech_anchor(beitraege.item, unit, position)
        rows.append(SpeakerRow(derive.speaker_display_name(speaker) or "Nicht zugeordnet", who, f"S. {place}" if place else "", href(f"#{anchor}"), party))
    return speakers(rows)


def office_or(speaker: Mapping[str, Any], party: str) -> str:
    return speaker.get("role") or speaker.get("role_short") or party


def no_reden(item: dict[str, Any], where: Places) -> str:
    """Why an item has no Rede, or "" where it has one or where only an Ansprache was held."""
    if item.get("xml_speakers"):
        return ""
    if item.get("xml_withheld"):
        noun = withheld_noun(item["xml_withheld"], len(item["xml_withheld"]))
        return f"Keine gezählten Reden; zurückgehaltene {noun} siehe oben"
    if where.listed or item.get("xml_withheld_contributions"):
        return "Keine Reden; weitere Beiträge siehe oben"
    if where.spoken:
        return ""
    return NO_REDEN_PROCEDURAL if speech_kinds.has_procedural_rede(item) else "Keine Reden im XML"


def spoken_units(where: Places, stats: dict[str, Any], beitraege: Beitraege) -> Html:
    """The Reden and Ansprachen in the order held, each closed."""
    units = []
    for position, unit in where.spoken:
        if position is None:
            units.append(beitraege.ansprache(unit))
            continue
        rede_id, speaker, party = key_text(unit.get("rede_id")), unit.get("speaker") or {}, stats["parties"][position]
        place, asked = printed_page(unit.get("source_page")), where.asked.get(rede_id, ())
        person = mp_page_href(speaker, beitraege.mp_lookup, "../abgeordnete/")
        before = [_NOTE.render(text="Zwischenfragen in dieser Rede: " + join((
            _LINK.render(target=href(f"#{beitraege.key(c)}"), text=beitraege.name(c)) for c in asked), ", "))] if asked else []
        if not unit.get("paragraphs"):
            before.append(_NOTE.render(text=NO_TEXT))
        units.append(speech(
            speech_anchor(beitraege.item, unit, position), derive.speaker_display_name(speaker) or "Nicht zugeordnet",
            [office_or(speaker, party), f"S. {place}" if place else "", has_parts(unit, where)], unit.get("paragraphs") or [],
            origin=printed_at(beitraege.protocol, unit.get("source_page")), fraktion=party, before=join(before),
            contributions=map(beitraege.answer, where.after.get(rede_id, ())), after=_profiles(href(person) if person else None, speaker)))
    return _SPOKEN.render(units=join(units)) if units else join(())


_SPOKEN = Template("units", '<div class="speeches">{units}</div>')


@dataclass(frozen=True)
class Stored:
    """What the store holds for one Dossier. ``sitting``: the Sitzung in the shape of a
    report (``stored_report.sitting``). ``acquisition``: component -> how its
    fetch ended (``protocol_acquisition.state``); one it does not name was never
    recorded."""

    sitting: Mapping[str, Any]
    acquisition: Mapping[str, str | None] = field(default_factory=dict)
    votes: SittingVotes = field(default_factory=SittingVotes)
    #: The Zusammenschlüsse of its Wahlperiode, most seats first (``site_store.seat_order``).
    seat_order: tuple[str, ...] = ()
    #: The newest dated Sitzung of the store, for the Stand line; None where the store holds this one alone.
    newest: shell.Sitting | None = None


@dataclass(frozen=True)
class _Sitting:
    """What the sections of one page share."""

    protocol: dict[str, Any]
    stored: Stored
    mp_lookup: dict[str, str] | None
    speeches: int
    chars: int
    #: Index of an item that is a part of an interrupted one -> the Reden of the whole.
    resumed: Mapping[Any, int]

    def votes(self, item: Mapping[str, Any]) -> Html:
        votes = self.stored.votes
        return _dossier_votes.votes(item, self.stored.acquisition.get("votes"), VotePanelContext(
            report=votes.report, vote_contexts=votes.vote_contexts, vorgang_cache=votes.vorgang_cache, vote_passages=votes.vote_passages,
            link_reviews=votes.link_reviews, co_committees=votes.co_committees, mp_lookup=self.mp_lookup, mp_prefix="../abgeordnete/",
            site_prefix="../", seat_order=self.stored.seat_order))


_RANKING_ID = "aufmerksamkeitsrang"
_TO_RANKING = Template("target", '<p class="alone to-ranking"><a href="{target}">↑ Meiste Reden</a></p>')


def page(stored: Stored, mp_lookup: dict[str, str] | None = None, *, include_dev_view: bool = False, cached: Mapping[str, Any] | None = None) -> Html:
    """The Dossier of one Sitzung, from the store. ``cached``, its cached report, gives
    only the records of the development view, which the publication check refuses."""
    report, votes = stored.sitting, stored.votes
    protocol = report.get("protocol") or {}
    items = list(report.get("agenda_items") or [])
    stats = {item["index"]: item_stats(item, protocol) for item in items}
    # Each TOP's Drucksachen once: its section lists them, the head counts them.
    documents = {item["index"]: top_documents(item) for item in items}
    report_votes = list(derive.iter_report_votes(votes.report))
    # An interrupted and resumed item has a section per part and one row in the ranking.
    parts_of_items = [[items[part] for part in parts] for parts in derive.resumed_parts((item.get("top_id"), item.get("heading")) for item in items)]
    ranked = [(item, item_stats(item, protocol), parts) for item, parts in zip(resumed_items_joined(items), parts_of_items)]
    sitting = _Sitting(
        protocol, stored, mp_lookup, sum(one["speech_count"] for one in stats.values()), sum(one["total_chars"] for one in stats.values()),
        {part["index"]: whole["speech_count"] for _, whole, parts in ranked if len(parts) > 1 for part in parts})
    cached_items = {source_index(item["index"]): item for item in (cached or {}).get("agenda_items") or []} if include_dev_view else {}
    body = [
        _head_line(protocol),
        cut_gap(report) or "",
        figures([
            ("Tagesordnungspunkte", len(ranked), None), ("Reden", sitting.speeches, None),
            ("Drucksachen", distinct_document_count(documents.values()), None),
            ("Namentliche Abstimmungen", len({vote_key(vote) for _, vote in report_votes}), None)]),
        _ranking(items, [(item, whole) for item, whole, _ in ranked], sitting.speeches),
    ]
    for item, agenda_key in zip(items, agenda_keys(items)):
        body.append(_item(item, agenda_key, sitting, stats[item["index"]], documents[item["index"]], cached_items.get(item["index"], item) if include_dev_view else None))
    if loose := [vote for item, vote in report_votes if item is None]:
        body.append(_section("TOP nicht zugeordnet", sitting.votes({"votes": loose}), anchor="sitting-votes", state="item"))
    if report.get("xml_contributions") or report.get("xml_withheld_contributions"):
        body.append(_section("Beiträge ohne gesicherte TOP-Zuordnung", join((
            top_contributions(report), withheld_contributions(report, protocol),
            contribution_rows(Beitraege(report, protocol, None, mp_lookup), report.get("xml_contributions") or []))), state="item"))
    body.append(_data_notes(report, stored.acquisition))
    if include_dev_view:
        body.append(trusted(render_html.render_protocol_api_overview(cached or {}), "render_html escapes the records; only the development view prints them"))
    return shell.page(
        title=protocol_title(report), heading=str(protocol.get("titel") or protocol["dokumentnummer"]), body=join(body),
        data_note="Das XML-Protokoll gilt als maßgeblich.", depth=1, active="overview", back=("Sitzungen", "overview.html"),
        stand=shell.stand_line(stored.newest), dev=include_dev_view)


def _section(heading: str, body: Html, *, anchor: str | None = None, state: str | None = None) -> Html:
    return _SECTION.render(state=attrs({**({"class": state} if state else {}), **({"id": anchor} if anchor else {})}), heading=heading, body=body)


def _head_line(protocol: Mapping[str, Any]) -> Html:
    name, target = f"Plenarprotokoll {protocol.get('dokumentnummer') or ''} (PDF)", pdf_page_href(protocol, None)
    return _NOTE.render(text=join((sitting_dates(protocol), _LINK.render(target=target, text=name) if target else ""), " · " if target else ""))


def _ranking(items: list[dict[str, Any]], ranked: list[tuple[dict[str, Any], dict[str, Any]]], total: int) -> Html:
    """Every Tagesordnungspunkt by its number of Reden. One that was interrupted has one row, which goes to its first part with a Rede."""
    if not items:
        return _section("Meiste Reden", _NOTE.render(text="Keine Tagesordnungspunkte im XML-Protokoll gefunden."), anchor=_RANKING_ID)
    if not total:
        procedural = any(speech_kinds.has_procedural_rede(item) for item in items)
        return _section("Meiste Reden", _NOTE.render(text=(
            "Keine Reden in dieser Sitzung: Was das Protokoll als Rede druckt, sind Verfahrensschritte "
            "(Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung) – kein Ranking möglich." if procedural
            else "Keine Reden im XML extrahiert – kein Ranking möglich.")), anchor=_RANKING_ID)
    rows = []
    for item, stats in sorted(ranked, key=lambda row: row[1]["speech_count"], reverse=True):
        label, title = listed_label_and_title(item)
        topic, count = split_heading(title), stats["speech_count"]
        rows.append(Ranked(
            label, topic.subject, topic.context, href(f"#top-{source_index(item['index'])}"), count,
            f"{format_int(count)} von {format_int(total)} Reden ({share_percent(count, total)})"))
    return _section("Meiste Reden", _NOTE.render(text="Nach Anzahl der Reden sortiert") + ranking(rows, of=total), anchor=_RANKING_ID)


def _item(
    item: dict[str, Any], agenda_key: AgendaKey, sitting: _Sitting, stats: dict[str, Any], documents: list[tuple[tuple[str, str], str, str | None]],
    dev: Mapping[str, Any] | None,
) -> Html:
    """One Tagesordnungspunkt. An item without a heading (such as "Zur Geschäftsordnung") or with
    one laid out in parts is titled by its label, which then leaves the line below; the index is
    the file's position, not the Bundestag's number, so it is never shown."""
    protocol, label, parts = sitting.protocol, str(item.get("top_id") or "").strip(), top_parts(item)
    titled = bool(str(item.get("heading") or "").strip()) and not parts
    where, beitraege = places(item), Beitraege(item, protocol, agenda_key, sitting.mp_lookup)
    counts = stats["party_counts"]
    index = source_index(item["index"])
    labels = [tag for tag in item["politikfelder"] or [] if tag != render_html.politikfelder.UNTAGGED]
    missing = no_reden(item, where)
    spoken = spoken_units(where, stats, beitraege)
    return item_section(
        str(item["heading"]) if titled else label or "Tagesordnungspunkt ohne Bezeichnung",
        _NOTE.render(text=" · ".join(filter(None, (label if titled else "", page_range_text(item), format_count(stats["speech_count"], "Rede", "Reden"))))),
        _TO_RANKING.render(target=href(f"#{_RANKING_ID}")) if sitting.speeches else join(()),
        slip(Part(_wording_source(item, protocol), parts_as_printed(parts))) if parts else join(()),
        tag_list("Politikfelder", labels) if labels else join(()),
        _documents(documents, top_document_sources(item)),
        top_contributions(item), top_withheld(item, protocol), withheld_contributions(item, protocol), contribution_rows(beitraege, where.listed),
        _shares(item, sitting, stats),
        join(tally(name, counts[name], "Rede", "Reden") for name in derive.in_seat_order(counts, sitting.stored.seat_order)),
        sitting.votes(sitting.stored.votes.item(index)),
        _HEADING.render(text="Rednerinnen und Redner") + speaker_rows(where, stats, beitraege) if where.spoken else join(()),
        trusted(render_html.render_top_dev_details(dict(dev)), "render_html escapes the records; only the development view prints them") if dev is not None else join(()),
        _HEADING.render(text="Reden"),
        _NOTE.render(text=missing) if missing else join(()),
        spoken,
        anchor=f"top-{index}",
    )


def _wording_source(item: Mapping[str, Any], protocol: Mapping[str, Any]) -> Reference:
    """The Protokoll without a page: the store knows where the item's first Rede begins, and the
    heading can stand pages before it. The link opens there all the same, the nearest place known."""
    start = (item.get("page_range") or {}).get("start") or {}
    return printed_at(protocol, None)._replace(target=pdf_page_href(protocol, start.get("page")))


def _documents(documents: list[tuple[tuple[str, str], str, str | None]], sources: Iterable[str]) -> Html:
    if not documents:
        return join(())
    names = {"bundestag-xml": "aus dem Protokoll", "bundestag-dip": "aus DIP"}
    return (_HEADING.render(text="Drucksachen") + papers((label, href(target) if target else None) for _, label, target in documents)
            + _NOTE.render(text=f"Zusammengestellt {' und '.join(name for source, name in names.items() if source in sources)}."))


def _shares(item: Mapping[str, Any], sitting: _Sitting, stats: Mapping[str, Any]) -> Html:
    if not sitting.speeches:
        # A Sitzung with no Rede at all (18/4, 20/5: only the election, the acceptance
        # and the oaths) has no share to show, not 0 %.
        return _NOTE.render(text="Keine Reden in dieser Sitzung, daher kein Rede- und kein Textanteil.")
    count, chars, whole = stats["speech_count"], stats["total_chars"], sitting.resumed.get(item["index"])
    of_whole = "" if whole is None else f" · {format_int(count)} in diesem Teil, {format_int(whole)} im ganzen Tagesordnungspunkt"
    return _SHARES.render(rows=join((
        share_line("Reden", count, sitting.speeches, f"{format_int(count)} von {format_int(sitting.speeches)} Reden der Sitzung ({share_percent(count, sitting.speeches)}){of_whole}"),
        share_line("Redetext", chars, sitting.chars, f"{format_int(chars)} Zeichen, {share_percent(chars, sitting.chars)} des Redetextes der Sitzung") if sitting.chars else "")))


_SHARES = Template("rows", '<div class="shares">{rows}</div>')


def _data_notes(report: Mapping[str, Any], acquisition: Mapping[str, str | None]) -> Html:
    """What is wrong or missing in the data of the whole page."""
    profiles = {
        "not_requested": "Hinweis: Profilverknüpfungen wurden nicht abgerufen.",
        "partial": "Teilweise verfügbar: Einige Profilverknüpfungen fehlen.",
        "failed": "Nicht verfügbar: Profilverknüpfungen konnten nicht abgerufen werden.",
    }.get(acquisition.get("profiles") or "not_requested")
    warnings = [str(warning) for warning in report.get("warnings") or []]
    if not warnings and not profiles:
        return join(())
    return _section("Hinweise zu den Daten", join((
        prose(warnings) if warnings else "", gap("Profile auf abgeordnetenwatch.de", profiles, thin=True) if profiles else "")), state="item")
