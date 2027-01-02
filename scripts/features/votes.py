"""Namentliche-Abstimmungen component hooks and dossier rendering."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Mapping

import antrag_text
import derive
import dip_text
import politikfelder
import render_html as html
from render.common import dossier_path

from . import BaseComponent, REGISTRY


RESULT_BADGE_LABELS = {"accepted": "Angenommen", "rejected": "Abgelehnt"}
# Where a result comes from (``votes.result_source``): bundestag.de's own Beschluss
# wording, the decision DIP records on the ballot, or our yes>no rule, which knows
# no other majority. The reader sees which one it is; only the last is computed.
RESULT_SOURCE_NOTES = {
    "official": "Laut Beschluss auf bundestag.de",
    "dip": "Laut DIP, dem Dokumentations- und Informationssystem für Parlamentsmaterialien",
    "derived": "Aus den Stimmenzahlen berechnet (Ja gegen Nein), kein amtliches Ergebnis eindeutig zugeordnet",
}
#: The same in the lead sentence. A result without one of the recorded sources is computed.
RESULT_SOURCE_LEADS = {"official": "laut Beschluss auf bundestag.de", "dip": "laut DIP"}


def result_badge_label(result_raw: Any) -> str | None:
    return RESULT_BADGE_LABELS.get(str(result_raw or ""))


def _badge_subject(vote: Mapping[str, Any]) -> str | None:
    """What the badge's outcome is about, where a bare word would read as the
    outcome of the Antrag or topic in the row's title. A vote on the Vorlage
    itself needs none. ``lead_sentences`` states the outcome in a sentence."""
    if vote.get("inverted"):
        return "Antrag"
    if derive.abstimmungsgegenstand(vote) != "beschlussempfehlung":
        return None
    return "Antrag" if vote.get("result_scope") == "application" else "Beschlussempfehlung"


def missing_result_reason(vote: Mapping[str, Any]) -> str:
    """Why a vote without an outcome has none."""
    if vote.get("procedure_type") == "constitutional_amendment":
        return "Zweidrittelmehrheit der Mitglieder erforderlich (Art. 79 Abs. 2 GG); kein amtliches Ergebnis gefunden"
    return "Mehrheit der Mitglieder erforderlich; kein amtliches Ergebnis gefunden" if vote.get("procedure_type") else "Kein Ergebnis verfügbar"


def render_result_badge(vote: dict[str, Any]) -> str:
    """The Angenommen/Abgelehnt pill for the dossier panel and the votes
    archive, from the persisted ``application_result``; a vote with no recorded
    result renders no badge."""
    result_raw = vote["application_result"]
    result_source = vote.get("result_source")
    label = result_badge_label(result_raw)
    if not label:
        return f'<span class="vote-no-result">{html.esc(missing_result_reason(vote))}</span>'
    subject = _badge_subject(vote)
    if subject:
        label = f"{subject}: {label}"
    if result_source in RESULT_SOURCE_LEADS:
        return (
            f'<span class="vote-result vote-result-{html.esc(result_raw)}"'
            f' title="{html.esc(RESULT_SOURCE_NOTES[result_source])}">{html.esc(label)}</span>'
        )
    return (
        f'<span class="vote-result vote-result-{html.esc(result_raw)} vote-result-derived"'
        f' title="{html.esc(RESULT_SOURCE_NOTES["derived"])}">{html.esc(label)}'
        ' <span class="vote-result-note">(berechnet)</span></span>'
    )


def document_source_links(
    item: Mapping[str, Any], sitting: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, tuple[str, str]]:
    """Map a Drucksache number to (url, source), so a vote's ``document_numbers``
    never need a second URL builder. The XML protocol is authoritative (footer:
    "Das XML-Protokoll ist maßgeblich") and wins over the DIP API when both name a
    URL for the number. ``sitting`` (``derive.report_drucksachen``) serves a number
    DIP lists only under another TOP: the TOP holds the papers of its own debate,
    and a vote can name others (20/3101 at the vote on the Haushalt 2023, 20/71).
    """
    links: dict[str, tuple[str, str]] = {}
    listed = (item.get("api") or {}).get("linked_drucksachen") or []
    for doc in listed:
        number = doc.get("dokumentnummer")
        url = doc.get("url")
        if number and url:
            links.setdefault(str(number), (url, "bundestag-dip"))
    for doc in derive.xml_drucksachen(item):
        number = doc.get("dokumentnummer")
        url = doc.get("url")
        if number and url:
            links[str(number)] = (url, "bundestag-xml")
    own = {str(doc.get("dokumentnummer")) for doc in listed}
    for number, doc in (sitting or {}).items():
        if number not in own and doc.get("url"):
            links.setdefault(number, (doc["url"], "bundestag-dip"))
    return links


def document_source_chambers(
    item: Mapping[str, Any], sitting: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, str]:
    links = document_source_links(item, sitting)
    # The TOP's own records come last, so they win over the sitting's.
    documents = [*(sitting or {}).values(), *derive.xml_drucksachen(item), *((item.get("api") or {}).get("linked_drucksachen") or [])]
    chambers = {}
    for doc in documents:
        number = str(doc.get("dokumentnummer") or "")
        if not number:
            continue
        link = links.get(number)
        # XML chooses the URL; DIP metadata applies only to that same document.
        if link and doc.get("url") != link[0]:
            continue
        if chamber := html.document_chamber(doc):
            chambers[number] = chamber
    return chambers


def render_document_links(
    document_numbers: list[str], links: dict[str, tuple[str, str]], chambers: dict[str, str] | None = None,
) -> str:
    parts = []
    for number in document_numbers:
        link = links.get(str(number))
        href = None
        if link:
            url, source = link
            try:
                href = html.source_url(url, source)
            except (html.publication.PublicationStateError, ValueError):
                # An off-allowlist URL from DIP/XML loses its link, never the build.
                href = None
        chamber = (chambers or {}).get(str(number)) or html.document_chamber({
            "dokumentnummer": number, "url": link[0] if link else None,
        })
        label = f"BR-Drs. {number}" if chamber == "BR" else number
        if href:
            parts.append(f'<a class="doc-link" href="{html.esc(href)}">{html.esc(label)}</a>')
        else:
            parts.append(f'<span class="doc-link muted">{html.esc(label)}</span>')
    if not parts:
        return ""
    return f'<span class="doc-link-list">{"".join(parts)}</span>'


@dataclass(frozen=True)
class VotePanelContext:
    """What every vote panel of one dossier page reads besides the TOP itself:
    all but the lookup and the prefixes are those of the sitting's ``SittingVotes``."""

    report: Mapping[str, Any]
    vote_contexts: Mapping[str, politikfelder.VoteContext]
    vorgang_cache: Mapping[str, Any]
    mp_lookup: dict[str, str] | None
    mp_prefix: str
    #: From the page to the site root, for site-wide links (bundestag.html).
    site_prefix: str
    vote_passages: Mapping[str, antrag_text.VotePassages] = field(default_factory=dict)
    link_reviews: Mapping[str, list[Any]] = field(default_factory=dict)
    co_committees: Mapping[str, Mapping[str, list[str]]] = field(default_factory=dict)
    #: The Zusammenschlüsse in the order the whole page shows them in.
    seat_order: tuple[str, ...] = ()


def member_href(vote: Mapping[str, Any], member: Mapping[str, Any], mp_lookup: dict[str, str] | None, prefix: str) -> str | None:
    """A roll-call member's Personenseite when the occurrence resolves to one, else
    their public profile when that URL is allowed, else None."""
    # The occurrence is keyed by what the roll-call page prints.
    occurrence_id = derive.vote_member_key(vote.get("id"), {**member, "faction": member.get("listed_faction") or member.get("faction")})
    href = html.mp_page_href({**member, "occurrence_id": occurrence_id}, mp_lookup, prefix)
    profile_url = derive.member_profile_url(member)
    if not href and profile_url:
        try:
            href = html.source_url(profile_url, "public-profile")
        except (html.publication.PublicationStateError, ValueError):
            href = None
    return href


ABWEICHLER_HEADING = "Anders als die Mehrheit der eigenen Fraktion oder Gruppe"
# Public text says what an Abweichler does, never the term (CONTEXT.md, Abweichler).
ABWEICHLER_GAP = "Einzelstimmen unvollständig – nicht ermittelbar, wer anders als die Mehrheit der eigenen Fraktion oder Gruppe stimmt"
# Spells out the CONTEXT.md rule: a Ja beside an Enthaltung majority or a tie is no Abweichung.
ABWEICHLER_NONE = (
    "Niemand stimmt anders als die Mehrheit der eigenen Fraktion oder Gruppe"
    " (gezählt: Ja gegen eine Nein-Mehrheit oder Nein gegen eine Ja-Mehrheit)"
)
def committee_citations(committees: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Who recommended, and the number of the Beschlussempfehlung, for each among the
    vote's Drucksachen. It cites the document and claims no role for this vote (D14),
    so it stays true for a vote on an Entschließungsantrag that lists the law's
    Beschlussempfehlung."""
    lines = []
    for row in committees:
        genitives = [dip_text.committee_genitive(name) for name in row["urheber"]]
        who = ("Beschlussempfehlung " + dip_text.join_with_und(genitives) if all(genitives)
               else "Beschlussempfehlung, Urheber: " + dip_text.join_with_und(row["urheber"]))
        lines.append((who, row["number"]))
    return lines


def committee_links(
    committees: list[dict[str, Any]], links: dict[str, tuple[str, str]], chambers: Mapping[str, str],
) -> dict[str, tuple[str, str]]:
    """The addresses of those documents: from the sitting-wide match, then from ``links``,
    the TOP's own sources, which win as they do for the vote's document list, except a
    Bundesrat paper with the same number: a Beschlussempfehlung is the Bundestag's
    (``derive.report_drucksachen``)."""
    return {
        **{row["number"]: (row["url"], "bundestag-dip") for row in committees if row.get("url")},
        **{number: link for number, link in links.items()
           if chambers.get(number) != "BR" and html.document_chamber({"dokumentnummer": number, "url": link[0]}) != "BR"},
    }


def lead_sentences(vote: Mapping[str, Any], report: Mapping[str, Any]) -> tuple[str, str]:
    """Short factual introduction from stored vote facts, as the text before and after
    the words "namentliche Abstimmung", which the page links; never recomputes an outcome."""
    subject = derive.vote_subject(vote, report)
    kind = derive.abstimmungsgegenstand(vote)
    date = html.format_date(vote.get("date"))
    counts = vote.get("total") or {}
    count_parts = []
    for key, label in (("yes", "Ja"), ("no", "Nein"), ("abstain", "Enthaltungen")):
        value = counts.get(key)
        label = "Enthaltung" if key == "abstain" and value == 1 else label
        count_parts.append(f"{html.format_int(value)} {label}" if isinstance(value, int) and not isinstance(value, bool) else f"{label}: nicht überliefert")
    opening = f"Am {date} fand im Bundestag die " if date else "Im Bundestag fand die "
    inverted_note = ""
    outcome = vote["application_result"]
    if outcome:
        label = RESULT_BADGE_LABELS[outcome].lower()
        if vote.get("inverted"):
            result = f"Die Empfehlung lautete, den Antrag abzulehnen; der Antrag wurde {label}"
        elif vote.get("result_scope") == "application":
            result = f"Der Antrag wurde {label}"
        elif kind == "beschlussempfehlung":
            result = f"Die Beschlussempfehlung wurde {label}"
        elif kind == "vorlage":
            result = f"Die Vorlage wurde {label}"
        else:
            result = f"Das verzeichnete Ergebnis lautet: {label}"
        result += f" ({RESULT_SOURCE_LEADS.get(vote.get('result_source'), 'aus den Stimmenzahlen berechnet')})"
    else:
        if vote.get("inverted"):
            inverted_note = " Die Empfehlung lautete, den Antrag abzulehnen."
        result = "Ergebnis nicht verfügbar" + (f": {missing_result_reason(vote)}" if vote.get("procedure_type") else "")
    return opening, f" „{subject}“ statt ({', '.join(count_parts)}).{inverted_note} {result}."


CONTEXT_NONE = "Keine Beschreibung in DIP"
CONTEXT_NO_VORGANG = "Kein einzelner DIP-Vorgang ermittelt"
CONTEXT_NOT_FETCHED = "Vorgang nicht abgerufen"
CONTEXT_TEXT_NOT_FETCHED = "Antragstext nicht abgerufen"


def dip_vorgang_url(vorgang_id: str) -> str:
    """DIP's page of a Vorgang; the slug before the id is free text DIP ignores.
    A Vorgang id is digits only; anything else would put free text into the DIP
    path, so it raises ValueError (callers show the label unlinked)."""
    if not re.fullmatch(r"[0-9]+", str(vorgang_id)):
        raise ValueError(f"not a DIP Vorgang id: {vorgang_id!r}")
    return f"https://dip.bundestag.de/vorgang/-/{vorgang_id}"


#: The fold under a quoted Antrag. It names no count: a folded paragraph can be a
#: numbered demand, a lettered sub-item or a bullet (19/7398 has 2 numbered demands
#: and 10 sub-items), so a count of "Forderungen" would misstate the Antrag.
QUOTE_MORE = "Ganzen Forderungsteil zeigen"


def vote_anchor_id(vote: Mapping[str, Any]) -> str:
    """The HTML id of a vote's first panel on its dossier page (D9), and the
    fragment of the archive link to it. Every character outside ``[A-Za-z0-9-]``
    (also ``_``) becomes ``_`` plus its code point in hex and ``_``, so the id
    has no space and needs no URL encoding, and two different vote ids never
    share an anchor. A numeric id is unchanged."""
    safe = re.sub(r"[^A-Za-z0-9-]", lambda match: f"_{ord(match.group()):x}_", derive.vote_identity(vote))
    return f"vote-{safe}"


def vote_id_sort_key(vote_id: Any) -> tuple[int, str]:
    # bundestag.de roll-call ids are integers of varying width; compare them
    # numerically so "10" sorts after "9" on the same date.
    text = str(vote_id or "")
    return (int(text), "") if text.isdigit() else (-1, text)


def vote_panel_href(vote: Mapping[str, Any], document_number: str | None) -> str | None:
    """The vote's own panel (D9), on the dossier the build writes for the sitting
    under the same slug, from a page one directory down."""
    if not document_number:
        return None
    return f"../{dossier_path(document_number)}#{vote_anchor_id(vote)}"


def _german_date(iso: str | None) -> str:
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
    return f"{match.group(3)}.{match.group(2)}.{match.group(1)}" if match else str(iso or "")


def _link_review_top(review: Any, items: list[Any]) -> str:
    """The TOP of a reviewed link as the vote page names it: its id, and where the
    sitting repeats that id (sub-items a), b) share one), which section of them it
    is, with the start of its heading."""
    entry = review.entry
    same = sum(1 for item in items if derive.clean_text(item.get("top_id")) == entry.top_id)
    if same < 2:
        return entry.top_id
    heading = html.short(derive.clean_text(items[review.position].get("heading")), 60)
    ordinal = f"Abschnitt {entry.top_occurrence} von {same}"
    return f"{entry.top_id} ({ordinal}: „{heading}“)" if heading else f"{entry.top_id} ({ordinal})"


def link_review_texts(reviews: list[Any], linked: bool, agenda_items: list[Any]) -> list[str]:
    """One sentence per reviewed drop or flag of the vote's TOP links (owner decision
    2): a drop names the TOP the rule linked and the review removed, a flag the
    TOP whose link the review could not settle; each with the review's date and
    note. ``linked``: the vote still has a TOP. ``agenda_items``: the sitting's
    items, to name a sub-item where the TOP id repeats."""
    lines = []
    for review in reviews:
        entry = review.entry
        when = _german_date(entry.reviewed_on)
        top = _link_review_top(review, agenda_items)
        if entry.action == "drop":
            text = (f"Ein Abgleich verband diese Abstimmung {'auch ' if linked else ''}mit {top}; "
                    f"die Prüfung vom {when} ergab, dass sie nicht dazu gehört: {entry.note}")
        else:
            text = f"Die Zuordnung zu {top} ist nicht sicher geprüft (Prüfung vom {when}): {entry.note}"
        lines.append(text)
    return lines


# ---------------------------------------------------------------------------
# Store-to-vote adapter (A4 slices 1 and 4, plan R5)
#
# The votes archive and the vote panels of a Dossier render from the store. The
# vote rules are not expressed again in SQL: the rows are loaded back into the
# shapes the rules read (a vote with its fractions, members and Drucksache
# numbers; an agenda item with the links it shows), and both pages run the same
# derive, politikfelder and votes functions. A difference between the two can
# then only come from what persist stored.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StoredVote:
    """One stored vote, in the shapes the report path hands the vote rules.

    ``vote``: the vote dict (``id``, ``date``, ``title``, ``description``, ``topic``, ``total``
    with ``None`` for a count the source did not give, the result fields,
    ``inverted``, ``document_numbers`` in stored order, ``fractions`` in stored
    order, ``members``). ``item``: the agenda item that supplies the vote's
    links, the one with the lowest ``item_index`` in the vote's sitting, with
    its ``api.linked_drucksachen`` and ``xml_drucksachen`` as stored; ``None``
    for a vote under no TOP. ``sitting_documents``: ``derive.report_drucksachen``
    of the sitting's stored DIP links. ``tagging``: the stored Politikfeld tags
    and their source. ``document_number``: the sitting's protocol number."""

    vote: dict[str, Any]
    item: dict[str, Any] | None
    sitting_documents: Mapping[str, Mapping[str, Any]]
    tagging: politikfelder.Tagging
    document_number: str | None


#: A vote with no vote_politikfelder row: persist writes one for every vote, so
#: only a store persisted outside that path lacks it; shown as no tag at all.
_NO_TAGGING: politikfelder.Tagging = ([politikfelder.UNTAGGED], "not_fetched")
_TOTAL_COLUMNS = (("yes", "yes_count"), ("no", "no_count"), ("abstain", "abstain_count"), ("absent", "absent_count"))


def _by_vote(conn: Any, query: str) -> dict[str, list[Any]]:
    """The rows of ``query`` under their first column, a vote id."""
    grouped: dict[str, list[Any]] = {}
    for row in conn.execute(query):
        grouped.setdefault(row[0], []).append(row)
    return grouped


def _vote_dicts(conn: Any) -> dict[str, dict[str, Any]]:
    """Vote id -> the vote as the rules read it, in the order of each sitting's list.

    One query per table, grouped by vote id in Python, never a query per vote:
    vote_members alone runs into the hundreds of thousands of rows. ``fractions``
    are the counts after ``derive.refile_vote_members``, so a member's ``faction``
    is the group the Stimme counts for; ``listed_faction`` is the one the page
    prints, only where it is another."""
    fractions = _by_vote(conn, (
        "SELECT vf.vote_id, pa.name, vf.yes_count, vf.no_count, vf.abstain_count, vf.absent_count, vf.total_count "
        "FROM vote_fractions vf JOIN parties pa ON pa.id = vf.party_id ORDER BY vf.vote_id, vf.rank, pa.name"))
    members = _by_vote(conn, (
        "SELECT vm.vote_id, COALESCE(vm.listed_name, mps.display_name), pa.name, listed.name, vm.vote, mps.profile_url "
        "FROM vote_members vm JOIN mps ON mps.id = vm.mp_id LEFT JOIN parties pa ON pa.id = vm.party_id "
        "LEFT JOIN parties listed ON listed.id = vm.listed_party_id"))
    numbers = _by_vote(conn, (
        "SELECT vd.vote_id, d.document_number FROM vote_documents vd JOIN documents d ON d.id = vd.document_id "
        "ORDER BY vd.vote_id, vd.rank"))
    return {
        row["id"]: {
            **{key: row[key] for key in (
                "id", "date", "topic", "title", "description", "vote_heading", "detail_url", "xlsx_url", "debate_url",
                "result_raw", "result_source", "result_scope", "procedure_type",
                # Persisted by derive.vote_outcome and derive.vote_abweichler_count.
                "application_result", "abweichler_count")},
            "total": {key: row[column] for key, column in _TOTAL_COLUMNS},
            "inverted": None if row["inverted"] is None else bool(row["inverted"]),
            "document_numbers": [number for _, number in numbers.get(row["id"], ())],
            "fractions": [{"name": name, "counts": {"yes": yes, "no": no, "abstain": abstain, "absent": absent}, "total": total}
                          for _, name, yes, no, abstain, absent, total in fractions.get(row["id"], ())],
            "members": [{"name": name, "faction": faction, "listed_faction": listed, "vote": choice, "profile_url": url}
                        for _, name, faction, listed, choice, url in members.get(row["id"], ())],
        }
        for row in conn.execute("SELECT * FROM votes ORDER BY protocol_id, rank, id")
    }


def _voting_sittings(conn: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """Protocol id -> agenda item id -> the TOP with its Drucksachen, for every
    sitting with a vote, in item order and in each source's own order."""
    sittings: dict[str, dict[str, dict[str, Any]]] = {}
    for protocol_id, item_id, item_index, top_id, heading in conn.execute(
        "SELECT protocol_id, id, item_index, top_id, heading FROM agenda_items "
        "WHERE protocol_id IN (SELECT protocol_id FROM votes) ORDER BY protocol_id, item_index"
    ):
        sittings.setdefault(protocol_id, {})[item_id] = {
            "index": item_index, "top_id": top_id, "heading": heading,
            "api": {"linked_drucksachen": []}, "xml_drucksachen": [], "votes": [],
        }
    for protocol_id, item_id, source, url, number, document_type, issuer, title, origin in conn.execute(
        "SELECT ai.protocol_id, ai.id, aid.source, aid.url, d.document_number, d.document_type, d.herausgeber, d.title, d.origin_json "
        "FROM agenda_item_documents aid JOIN agenda_items ai ON ai.id = aid.agenda_item_id "
        "JOIN documents d ON d.id = aid.document_id "
        "WHERE ai.protocol_id IN (SELECT protocol_id FROM votes) "
        "ORDER BY ai.protocol_id, ai.item_index, aid.source, aid.rank"
    ):
        item = sittings[protocol_id][item_id]
        if source == "api":
            item["api"]["linked_drucksachen"].append({
                "dokumentnummer": number, "url": url, "drucksachetyp": document_type, "herausgeber": issuer,
                "titel": title, "urheber": json.loads(origin),
            })
        elif source == "xml":
            item["xml_drucksachen"].append({"dokumentnummer": number, "url": url})
    return sittings


#: vote id -> its TOPs in its own sitting, the lowest ``item_index`` first, where
#: ``derive.iter_report_votes`` meets the vote.
_VOTE_ITEMS = (
    "SELECT aiv.vote_id, ai.id FROM agenda_item_votes aiv JOIN agenda_items ai ON ai.id = aiv.agenda_item_id "
    "JOIN votes v ON v.id = aiv.vote_id AND v.protocol_id = ai.protocol_id ORDER BY aiv.vote_id, ai.item_index"
)


def stored_votes(conn: Any) -> list[StoredVote]:
    """Every vote in the store as a ``StoredVote``."""
    taggings = {vote_id: ([field_name for _, field_name, _ in rows], rows[0][2]) for vote_id, rows in _by_vote(
        conn, "SELECT vote_id, politikfeld, source FROM vote_politikfelder ORDER BY vote_id, rank").items()}
    sittings = _voting_sittings(conn)
    sitting_documents = {protocol_id: derive.report_drucksachen({"agenda_items": list(items.values())})
                         for protocol_id, items in sittings.items()}
    supplying = {vote_id: rows[0][1] for vote_id, rows in _by_vote(conn, _VOTE_ITEMS).items()}
    votes = _vote_dicts(conn)
    return [
        StoredVote(
            vote=votes[vote_id],
            item=sittings[protocol_id][supplying[vote_id]] if vote_id in supplying else None,
            sitting_documents=sitting_documents.get(protocol_id, {}),
            tagging=taggings.get(vote_id, _NO_TAGGING),
            document_number=document_number,
        )
        for vote_id, protocol_id, document_number in conn.execute(
            "SELECT v.id, v.protocol_id, p.document_number FROM votes v LEFT JOIN protocols p ON p.id = v.protocol_id")
    ]


@dataclass(frozen=True)
class SittingVotes:
    """What the vote panels of one Dossier read from the store.

    ``report``: the sitting in the shape ``derive.iter_report_votes`` walks, its
    ``agenda_items`` with their ``votes`` and Drucksachen and its
    ``sitting_votes``: the committee line looks a vote's Drucksachen up across all
    TOPs, and a vote's anchor goes where the walk first meets it. ``vote_contexts``:
    vote id -> the Vorgänge it is about, whose title and abstract
    ``vorgang_cache`` holds if DIP's record was fetched. ``vote_passages``: vote id -> the Anträge quoted for
    it. ``link_reviews``: vote id -> the reviewed drops and flags of its TOP
    links, which the panel names. ``co_committees``: vote id -> per Vorgang the
    committees that advised on it beside the leading one (``_co_committees``)."""

    report: Mapping[str, Any] = field(default_factory=dict)
    vote_contexts: Mapping[str, politikfelder.VoteContext] = field(default_factory=dict)
    vorgang_cache: Mapping[str, Any] = field(default_factory=dict)
    vote_passages: Mapping[str, antrag_text.VotePassages] = field(default_factory=dict)
    link_reviews: Mapping[str, list[Any]] = field(default_factory=dict)
    co_committees: Mapping[str, Mapping[str, list[str]]] = field(default_factory=dict)

    def item(self, index: int) -> Mapping[str, Any]:
        """The TOP at ``item_index`` ``index``; one without votes where the sitting has none."""
        return next((item for item in self.report.get("agenda_items") or () if item["index"] == index), {"votes": []})


@dataclass(frozen=True)
class _StoredReview:
    """A ``vote_link_reviews`` row as ``reviewed_vote_links.Review``: the entry and
    the position of its TOP in the sitting."""

    entry: Any
    position: int


def _stored_passages(conn: Any, votes: Mapping[str, Any]) -> dict[str, antrag_text.VotePassages]:
    """``antrag_text.report_vote_passages`` of every vote, from the stored rows.
    ``votes``: vote id -> its row, with ``passage_state`` and ``passage_metadata_missing``."""
    by_vote: dict[str, dict[str, list[antrag_text.Passage]]] = {}
    for vote_id, rows in _by_vote(conn, (
        "SELECT vp.vote_id, vp.proceeding_id, d.id, d.document_number, d.document_type, COALESCE(d.own_title, d.title), d.origin_json, d.url, "
        "d.forderung_state, d.forderung FROM vote_passages vp JOIN documents d ON d.id = vp.document_id ORDER BY vp.vote_id, vp.rank"
    )).items():
        for _, vorgang_id, document_id, number, kind, title, origin, url, state, text in rows:
            opening, *demands = (text or "").split("\n\n")
            by_vote.setdefault(vote_id, {}).setdefault(vorgang_id, []).append(antrag_text.Passage(
                number=number, drucksache_id=document_id, vorgang_id=vorgang_id, drucksachetyp=kind or "", titel=title or "",
                urheber=tuple(json.loads(origin)), pdf_url=url, state=state,
                forderung=antrag_text.Forderung(opening, tuple(demands)) if text else None))
    return {vote_id: antrag_text.VotePassages(by_vote.get(vote_id, {}), row["passage_state"], bool(row["passage_metadata_missing"]))
            for vote_id, row in votes.items()}


def _co_committees(conn: Any) -> dict[str, dict[str, list[str]]]:
    """Vote id -> Vorgang id -> its co-advising committees (mitberatend) as of the day
    before the vote, in the order they were first named. A referral of the same day
    does not count: vote 921 rejects going on without the committees, and only then
    was the bill referred. A later step changes an earlier one: a referral that is
    lifted ("Aufhebung der Überweisung") goes, and the last role of a committee
    counts. The Haushaltsausschuss that only reports on the cost (§ 96 of the
    Geschäftsordnung) says so. A Vorgang without one is left out."""
    referrals: dict[str, list[Any]] = {}
    for vorgang_id, *row in conn.execute(
        "SELECT pp.proceeding_id, p.date, r.committee, r.is_lead, r.referral_type FROM position_referrals r "
        "JOIN proceeding_positions pp ON pp.id = r.proceeding_position_id JOIN protocols p ON p.id = pp.protocol_id "
        "WHERE r.committee IS NOT NULL AND pp.proceeding_id IN (SELECT proceeding_id FROM vote_proceedings) "
        "ORDER BY p.date, p.document_number, pp.id, r.rank"
    ):
        referrals.setdefault(vorgang_id, []).append(row)
    result: dict[str, dict[str, list[str]]] = {}
    for vote_id, day, vorgang_id in conn.execute(
        "SELECT vp.vote_id, v.date, vp.proceeding_id FROM vote_proceedings vp JOIN votes v ON v.id = vp.vote_id ORDER BY vp.vote_id, vp.rank"
    ):
        roles: dict[str, set[str]] = {}
        for referred, committee, is_lead, kind in referrals.get(vorgang_id, ()):
            if day and referred >= day:
                break
            if kind == "Aufhebung der Überweisung":
                roles.pop(committee, None)
            elif is_lead:
                roles[committee] = {"lead"}
            elif is_lead == 0:
                role = "cost" if "§ 96" in (kind or "") else "advising"
                roles[committee] = (roles.get(committee, set()) - {"lead"}) | {role}
        names = [committee if "advising" in role else f"{committee} (nach § 96 der Geschäftsordnung)"
                 for committee, role in roles.items() if "lead" not in role]
        if names:
            result.setdefault(vote_id, {})[vorgang_id] = names
    return result


def stored_sitting_votes(conn: Any) -> dict[str, SittingVotes]:
    """Protocol id -> its ``SittingVotes``, for every sitting with a vote."""
    votes, sittings = _vote_dicts(conn), _voting_sittings(conn)
    tops = _by_vote(conn, _VOTE_ITEMS)
    states = {row["id"]: row for row in conn.execute("SELECT id, protocol_id, context_state, passage_state, passage_metadata_missing FROM votes")}
    sitting_votes: dict[str, list[dict[str, Any]]] = {}
    # ``votes`` runs in the order of each sitting's list, so every TOP's votes do.
    for vote_id, vote in votes.items():
        protocol_id = states[vote_id]["protocol_id"]
        for _, item_id in tops.get(vote_id, ()):
            sittings[protocol_id][item_id]["votes"].append(vote)
        if vote_id not in tops:
            sitting_votes.setdefault(protocol_id, []).append(vote)

    # Without a record a Vorgang reads as not fetched; its row alone does not say so.
    vorgaenge = {vorgang_id: {"titel": title, "abstract": abstract} for vorgang_id, title, abstract in conn.execute(
        "SELECT id, title, abstract FROM proceedings WHERE id IN (SELECT proceeding_id FROM vote_proceedings WHERE fetched)")}
    contexts = {vote_id: politikfelder.VoteContext([], row["context_state"]) for vote_id, row in states.items()}
    for vote_id, vorgang_id in conn.execute("SELECT vote_id, proceeding_id FROM vote_proceedings ORDER BY vote_id, rank"):
        contexts[vote_id].vorgang_ids.append(vorgang_id)
    passages, co_committees = _stored_passages(conn, states), _co_committees(conn)

    reviews: dict[str, list[_StoredReview]] = {}
    for row in conn.execute("SELECT * FROM vote_link_reviews ORDER BY vote_id, top_id, top_occurrence"):
        items = list(sittings.get(states[row["vote_id"]]["protocol_id"], {}).values())
        same = [position for position, item in enumerate(items) if item["top_id"] == row["top_id"]]
        reviews.setdefault(row["vote_id"], []).append(_StoredReview(SimpleNamespace(**dict(row)), same[row["top_occurrence"] - 1]))

    result = {}
    for protocol_id in dict.fromkeys(row["protocol_id"] for row in states.values()):
        report = {"agenda_items": list(sittings.get(protocol_id, {}).values()), "sitting_votes": sitting_votes.get(protocol_id, [])}
        own = [vote_id for vote_id, row in states.items() if row["protocol_id"] == protocol_id]
        result[protocol_id] = SittingVotes(
            report, {vote_id: contexts[vote_id] for vote_id in own}, {"vorgaenge": vorgaenge},
            {vote_id: passages[vote_id] for vote_id in own}, {vote_id: reviews[vote_id] for vote_id in own if vote_id in reviews},
            {vote_id: co_committees[vote_id] for vote_id in own if vote_id in co_committees})
    return result


@dataclass(frozen=True)
class SittingVoteCount:
    """The roll-call votes of one sitting, counted: by vote, since one can lie
    under several TOPs, and by TOP, an interrupted and resumed one once.
    ``first_index``: the first TOP with a vote, None where no TOP has one."""

    vote_ids: frozenset[str]
    top_count: int
    first_index: int | None


def sitting_vote_counts(conn: Any) -> dict[str, SittingVoteCount]:
    """Protocol id -> its ``SittingVoteCount``, for every sitting with a vote."""
    vote_ids: dict[str, set[str]] = {}
    for vote_id, protocol_id in conn.execute("SELECT id, protocol_id FROM votes"):
        vote_ids.setdefault(protocol_id, set()).add(vote_id)
    with_vote = {item_id for _, item_id in conn.execute(_VOTE_ITEMS)}
    items: dict[str, list[tuple[str, int, str | None, str | None]]] = {}
    for protocol_id, *item in conn.execute(
        "SELECT protocol_id, id, item_index, top_id, heading FROM agenda_items "
        "WHERE protocol_id IN (SELECT protocol_id FROM votes) ORDER BY protocol_id, item_index"
    ):
        items.setdefault(protocol_id, []).append(tuple(item))
    counts = {}
    for protocol_id, ids in vote_ids.items():
        blocks = items.get(protocol_id, [])
        parts = derive.resumed_parts((top_id, heading) for _, _, top_id, heading in blocks)
        counts[protocol_id] = SittingVoteCount(
            frozenset(ids),
            sum(any(blocks[part][0] in with_vote for part in block) for block in parts),
            next((index for item_id, index, _, _ in blocks if item_id in with_vote), None),
        )
    return counts


@dataclass(frozen=True)
class LinkedVotes:
    """What the pages of a Vorgang read of the stored votes. ``votes``: vote id ->
    the fields a list row and ``render_result_badge`` need, with the sitting's
    ``protocol_number``. ``of_vorgang``: Vorgang id -> the votes
    ``vote_proceedings`` gives it. ``of_item``: (protocol id, ``item_index``) ->
    the votes linked to that TOP."""

    votes: Mapping[str, dict[str, Any]] = field(default_factory=dict)
    of_vorgang: Mapping[str, list[str]] = field(default_factory=dict)
    of_item: Mapping[tuple[str, int], list[str]] = field(default_factory=dict)


def linked_votes(conn: Any) -> LinkedVotes:
    votes = {}
    for row in conn.execute(
        "SELECT v.id, v.date, v.title, v.description, v.vote_heading, v.result_source, v.result_scope, v.procedure_type, v.inverted, "
        "v.application_result, p.document_number FROM votes v LEFT JOIN protocols p ON p.id = v.protocol_id"
    ):
        votes[row["id"]] = {
            **{key: row[key] for key in ("id", "date", "title", "description", "vote_heading", "result_source", "result_scope",
                                         "procedure_type", "application_result")},
            "inverted": None if row["inverted"] is None else bool(row["inverted"]),
            "protocol_number": row["document_number"],
        }
    of_vorgang: dict[str, list[str]] = {}
    for vote_id, vorgang_id in conn.execute("SELECT vote_id, proceeding_id FROM vote_proceedings"):
        of_vorgang.setdefault(vorgang_id, []).append(vote_id)
    of_item: dict[tuple[str, int], list[str]] = {}
    for vote_id, protocol_id, item_index in conn.execute(
        "SELECT aiv.vote_id, ai.protocol_id, ai.item_index FROM agenda_item_votes aiv JOIN agenda_items ai ON ai.id = aiv.agenda_item_id"
    ):
        of_item.setdefault((protocol_id, item_index), []).append(vote_id)
    return LinkedVotes(votes, of_vorgang, of_item)


COMPONENT = BaseComponent(REGISTRY["votes"])
