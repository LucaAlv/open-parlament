"""The namentliche Abstimmungen on the page of their Sitzung: under each Tagesordnungspunkt,
and in a section of their own where the store links none.

On a sheet stands what a source prints: the Bundestag's counts and Einzelstimmen, DIP's
description, the demands of an Antrag. What this site says about a vote stands on the ground."""
from __future__ import annotations

from typing import Any, Iterable, Mapping

import antrag_text
import derive
import dip_text
import publication_state as publication
import render_html
from features import votes as votes_feature
from features.votes import VotePanelContext
from render_html import format_int, source_url

from ..common import fraktion_slug
from ..components.lists import folded_group, fraktion_name, official_title, prose
from ..components.provenance import Part, Reference, gap, reference_slip, slip
from ..components.votes import KINDS, Counts, cast, counts_text, totals
from ..markup import Html, Template, Url, attrs, href, join, trusted

_STATES = {
    "not_requested": "Hinweis: Abstimmungsdaten wurden für diese Veröffentlichung nicht abgerufen.",
    "partial": "Teilweise verfügbar: Abstimmungsdaten sind unvollständig. Bitte prüfen Sie die Originalquelle.",
    "failed": "Nicht verfügbar: Abstimmungsdaten konnten nicht abgerufen werden.",
}
_OVERVIEW = "https://www.bundestag.de/parlament/plenum/abstimmung"
_INVERTED = "Abgestimmt wurde über die Empfehlung, den Antrag abzulehnen. Ja = Antrag ablehnen · Nein = Antrag annehmen"

_VOTE = Template(
    "state outcome title papers lead committee debate context explanation sheet groups notes members",
    '<section {state} data-component="dossier-vote"><h3>Namentliche Abstimmung</h3><p>{outcome}</p><p class="vote-title">{title}</p>{papers}'
    "{lead}{committee}{debate}{context}{explanation}{sheet}{groups}{notes}{members}</section>",
)
_LINK = Template("target text", '<a href="{target}">{text}</a>')
_ALONE = Template("target text", '<p class="alone"><a href="{target}">{text}</a></p>')
_NOTE = Template("text", '<p class="note">{text}</p>')
_BREAK = Template("", "<br>")
_PARAGRAPH = Template("text", "<p>{text}</p>")


def _external(value: Any, source: str) -> Url | None:
    """A link to a source, or None where its address is missing or not one of that source's."""
    try:
        return href(source_url(value, source)) if value else None
    except (publication.PublicationStateError, ValueError):
        return None


def votes(item: Mapping[str, Any], acquisition_state: str | None, panel: VotePanelContext) -> Html:
    """The votes of one TOP, or of a Sitzung's votes under no TOP. ``acquisition_state``
    is how the Sitzung's vote scan ended; one nobody recorded says no more than one that never ran."""
    state = acquisition_state or "not_requested"
    missing = join(()) if state not in _STATES else gap(
        "Namentliche Abstimmungen", _STATES[state], thin=True,
        way_back=("Beim Bundestag prüfen", href(_OVERVIEW)) if state in ("partial", "failed") else None)
    own = derive.item_votes(item)
    if not own:
        return missing or _NOTE.render(text="Zu diesem TOP ist keine namentliche Abstimmung verzeichnet.")
    sitting = derive.report_drucksachen(panel.report)
    links, chambers = votes_feature.document_source_links(item, sitting), votes_feature.document_source_chambers(item, sitting)
    first = {derive.vote_identity(vote): top for top, vote in derive.iter_report_votes(panel.report)}
    drawn: set[str] = set()
    parts = [missing] if state == "partial" else []
    for vote in own:
        key = derive.vote_identity(vote)
        # A vote under two TOPs has its id where ``derive.iter_report_votes`` first meets it (D9).
        anchored = key not in drawn and (first.get(key, item) is item or first[key] is None)
        drawn.add(key)
        parts.append(_vote(vote, panel, links, chambers, anchored=anchored, linked=first.get(key) is not None))
    return join(parts)


def _vote(
    vote: Mapping[str, Any], panel: VotePanelContext, links: dict[str, tuple[str, str]], chambers: dict[str, str], *, anchored: bool, linked: bool,
) -> Html:
    key = derive.vote_identity(vote)
    page = Reference(f"bundestag.de, Abstimmung {vote['id']}", href(source_url(vote.get("detail_url"), "bundestag-roll-call")))
    sheet = _external(vote.get("xlsx_url"), "bundestag-roll-call")
    papers = votes_feature.render_document_links(vote.get("document_numbers") or [], links, chambers)
    committees = derive.vote_committees(vote, panel.report)
    before, after = votes_feature.lead_sentences(vote, panel.report)
    debate = publication.vote_debate_url(vote.get("debate_url"))
    reviews = votes_feature.link_review_texts(panel.link_reviews.get(key) or [], linked, panel.report.get("agenda_items") or [])
    departed = derive.vote_abweichler(vote)
    return _VOTE.render(
        state=attrs({"class": "vote", **({"id": votes_feature.vote_anchor_id(vote)} if anchored else {})}),
        outcome=trusted(votes_feature.render_result_badge(vote), "features.votes escapes the outcome and its note"),
        title=_LINK.render(target=page.target, text=official_title(derive.clean_text(vote.get("title")) or "Ohne Titel", clamp=True)),
        papers=_NOTE.render(text="Drucksachen " + trusted(papers, "features.votes escapes each number and checks each link")) if papers else "",
        lead=prose([join((before, _LINK.render(target=href(f"{panel.site_prefix}bundestag.html#abstimmen"), text="namentliche Abstimmung"), after))]),
        committee=_committees(committees, votes_feature.committee_links(committees, links, chambers)),
        debate=_ALONE.render(target=href(debate), text="Bericht und Debatte beim Bundestag") if debate else "",
        context=_context(key, panel),
        explanation=join(_NOTE.render(text=text) for text in ([_INVERTED] if vote.get("inverted") else []) + reviews),
        sheet=slip(Part(page, join((
            _ORIGIN_FILE.render(target=sheet) if sheet else "",
            _totals(vote.get("total") or {}),
        )))),
        groups=_groups(vote, departed, panel),
        notes=_departed_note(vote, departed),
        members=_members(vote, page, panel),
    )


_ORIGIN_FILE = Template("target", '<p class="alone"><a href="{target}">Abstimmungsliste (XLSX)</a></p>')


def _totals(total: Mapping[str, Any]) -> Html:
    counts = Counts(**{kind: total.get(kind) for kind in KINDS})
    if None not in counts:
        return totals(counts)
    return _PARAGRAPH.render(text=", ".join(
        f"{KINDS[kind][2]}: nicht überliefert" if count is None else f"{format_int(count)} {KINDS[kind][1 if count == 1 else 2]}"
        for kind, count in counts._asdict().items()))


def _committees(committees: list[dict[str, Any]], links: dict[str, tuple[str, str]]) -> Html:
    """One citation per Beschlussempfehlung among the vote's Drucksachen."""
    if not committees:
        return _NOTE.render(text="Ausschuss nicht ermittelt")
    return _NOTE.render(text=join((
        join((who, " (Drucksache ", trusted(votes_feature.render_document_links([number], links, {number: "BT"}), "features.votes escapes each number and checks each link"), ")"))
        for who, number in votes_feature.committee_citations(committees)), _BREAK.render()))


# ---------------------------------------------------------------------------
# Worum es geht
# ---------------------------------------------------------------------------

_CONTEXT = Template("blocks", '<div class="vote-context"><h4>Worum es geht</h4>{blocks}</div>')
_TEASER = Template("teaser paragraphs", '<details class="plain teased"><summary><span class="teaser">{teaser}</span> <span class="more">Ganze Beschreibung</span></summary>{paragraphs}</details>')
_QUOTE = Template("paragraphs more", '<blockquote class="speech-text">{paragraphs}</blockquote>{more}')
_MORE = Template("summary paragraphs", '<details class="plain"><summary>{summary}</summary><blockquote class="speech-text">{paragraphs}</blockquote></details>')
_TEXT = Template("paragraphs", '<div class="speech-text">{paragraphs}</div>')


def _paragraphs(texts: Iterable[str]) -> Html:
    return join(_PARAGRAPH.render(text=text) for text in texts)


def _context(key: str, panel: VotePanelContext) -> Html:
    """One sheet per Vorgang the vote is about (``politikfelder.vote_vorgang_ids``) with
    DIP's abstract, else the demands of its Anträge. It describes the Vorhaben, not the
    vote's result. Where there is neither, a line says whether DIP was asked. Under each stand
    the committees that advised on it beside the leading one: DIP refers the Vorgang, so
    the line says nothing about the vote's own Vorlage, which can be an Entschließungsantrag."""
    context, records = panel.vote_contexts[key], (panel.vorgang_cache or {}).get("vorgaenge") or {}
    passages, advising = panel.vote_passages.get(key), panel.co_committees.get(key) or {}
    not_fetched = _NOTE.render(text=votes_feature.CONTEXT_NOT_FETCHED)
    blocks = []
    for vorgang_id in context.vorgang_ids:
        record = records.get(vorgang_id)
        try:
            target = _external(votes_feature.dip_vorgang_url(vorgang_id), "bundestag-dip")
        except ValueError:
            target = None
        origin = Reference(f"Deutscher Bundestag/Bundesrat – DIP, Vorgang {vorgang_id}", target)
        title = derive.clean_text((record or {}).get("titel"))
        name = _PARAGRAPH.render(text=official_title(title, clamp=False)) if title else ""
        abstract = (record or {}).get("abstract")
        if abstract:
            teaser, more = dip_text.abstract_teaser(abstract)
            text = _TEASER.render(teaser=teaser, paragraphs=_TEXT.render(paragraphs=_paragraphs(abstract.split("\n\n")))) if more else _TEXT.render(paragraphs=_paragraphs([teaser]))
            blocks.append(slip(Part(origin, join((name, text)))))
        else:
            blocks.append(slip(Part(origin, name)) if name else reference_slip(origin))
            blocks.append(not_fetched if record is None else _without_abstract(passages, vorgang_id))
        if names := advising.get(vorgang_id):
            blocks.append(_NOTE.render(text=f"{'Mitberatender Ausschuss' if len(names) == 1 else 'Mitberatende Ausschüsse'}: {dip_text.join_with_und(names)}"))
    if not blocks:
        blocks.append(not_fetched if context.state == "not_fetched" else _NOTE.render(text=votes_feature.CONTEXT_NO_VORGANG))
    elif context.state == "not_fetched" and all(vorgang_id in records for vorgang_id in context.vorgang_ids):
        blocks.append(not_fetched)  # a number of the vote the cache cannot resolve (D7)
    return _CONTEXT.render(blocks=join(blocks))


def _without_abstract(passages: antrag_text.VotePassages | None, vorgang_id: str) -> Html:
    """The quoted Anträge where there are any, else that DIP describes nothing, with a note
    when an Antrag that could stand here is not in the cache."""
    group = (passages.by_vorgang.get(vorgang_id) if passages else None) or []
    parts = [_passage(passage) for passage in group if passage.state == "extracted"] or [_NOTE.render(text=votes_feature.CONTEXT_NONE)]
    if passages and (passages.metadata_missing or any(passage.state == "not_fetched" for passage in group)):
        parts.append(_NOTE.render(text=votes_feature.CONTEXT_TEXT_NOT_FETCHED))
    return join(parts)


def _passage(passage: antrag_text.Passage) -> Html:
    """The demands of one Antrag, as it words them. The line above names who demands it, so
    a rejected Antrag never reads as the position of the Bundestag."""
    assert passage.forderung is not None
    shown, rest = antrag_text.forderung_teaser(passage.forderung)
    title = f" „{passage.titel}“" if passage.titel else ""
    authors = f" ({dip_text.join_with_und(list(passage.urheber))})" if passage.urheber else ""
    return _NOTE.render(text=f"Aus dem {passage.drucksachetyp}{title}{authors}:") + slip(Part(
        Reference(f"Drucksache {passage.number}", _external(passage.pdf_url, "bundestag-dip")),
        _QUOTE.render(paragraphs=_paragraphs(shown), more=_MORE.render(summary=votes_feature.QUOTE_MORE, paragraphs=_paragraphs(rest)) if rest else "")))


# ---------------------------------------------------------------------------
# The Fraktionen and the members
# ---------------------------------------------------------------------------

_GROUPS = Template("rows", '<ul class="vote-groups" role="list" data-component="vote-groups">{rows}</ul>')
_GROUP = Template("state name counts majority refiled departed", '<li {state}>{name} <p class="vrow-count">{counts}</p>{majority}{refiled}{departed}</li>')
_MAJORITY = Template("position", '<div class="majority"><span class="lab">Mehrheit:</span> {position}</div>')
_DEPARTED = Template("label names", '<div class="departed"><p class="note">{label}</p><ul role="list">{names}</ul></div>')
_NAME = Template("name", "<li>{name}</li>")
_MEMBER_GROUP = Template("name rows", '<section class="member-group"><h5>{name}</h5><ul role="list">{rows}</ul></section>')
_MEMBER = Template("name vote", "<li>{name} {vote}</li>")
_MOVED = Template("name listed", "<span>{name} (dort {listed})</span>")


def _name(vote: Mapping[str, Any], member: Mapping[str, Any], panel: VotePanelContext) -> str | Html:
    target = votes_feature.member_href(vote, member, panel.mp_lookup, panel.mp_prefix)
    return _LINK.render(target=href(target), text=member["name"]) if target else str(member.get("name") or "")


def _groups(vote: Mapping[str, Any], departed: Mapping[str, Any], panel: VotePanelContext) -> Html:
    """One row per Fraktion: its counts, the Stimme of its majority and who voted otherwise,
    all worked out here. A Stimme re-filed from the MdB-Stammdaten is named with its row."""
    fractions = {row["name"]: row["counts"] for row in derive.merge_fractions(vote.get("fractions"))}
    moved = sorted((member for member in vote.get("members") or [] if member.get("listed_faction")), key=lambda member: str(member.get("name") or ""))
    no_members = bool(departed) and all(group["state"] == "no_members" for group in departed.values())
    rows = []
    for name in derive.in_seat_order({**fractions, **{member["listed_faction"]: None for member in moved}}, panel.seat_order):
        counts = Counts(**{kind: (fractions.get(name) or {}).get(kind, 0) for kind in KINDS})
        # From the counts, never the report's cached leading_vote: a stale report
        # must not show a Mehrheitsvotum the store does not hold.
        leading = derive.majority_vote(counts._asdict())
        # A tie has no Mehrheitsvotum; on an inverted vote it is named.
        position = cast(leading, inverted=bool(vote.get("inverted"))) if leading in KINDS else (
            _PARAGRAPH.render(text=derive.fraction_position(counts._asdict(), True)) if vote.get("inverted") and any(counts[:3]) else "")
        group = departed.get(name) or {}
        rows.append(_GROUP.render(
            state=attrs({"class": f"vote-group f-{fraktion_slug(name)}"}), name=fraktion_name(name), counts=counts_text(counts),
            majority=_MAJORITY.render(position=position) if position else "",
            refiled=_refiled(name, counts, moved),
            departed=_DEPARTED.render(
                label=f"{votes_feature.ABWEICHLER_HEADING} ({format_int(len(group['members']))}):",
                names=join(_NAME.render(name=_name(vote, member, panel)) for member in group["members"]),
            ) if group.get("members") else _NOTE.render(text=votes_feature.ABWEICHLER_GAP) if group and group["state"] != "complete" and not no_members else "",
        ))
    return _GROUPS.render(rows=join(rows))


def _refiled(name: str, counts: Counts, moved: list[Mapping[str, Any]]) -> Html | str:
    """Where a row differs from the Bundestag's page: its number there, and who was moved."""
    came = [member for member in moved if member["faction"] == name]
    left = [member for member in moved if member["listed_faction"] == name]
    if not came and not left:
        return ""
    printed = Counts(**{kind: count - sum(member["vote"] == kind for member in came) + sum(member["vote"] == kind for member in left)
                        for kind, count in counts._asdict().items()})
    who = "; ".join([f"{member['name']} (dort {member['listed_faction']})" for member in came] + [f"ohne {member['name']} (hier {member['faction']})" for member in left])
    there = f"Auf der Bundestag-Seite stehen {counts_text(printed)}" if any(printed) else f"Die Bundestag-Seite führt niemanden unter „{name}“"
    return _NOTE.render(text=f"Nach den MdB-Stammdaten gezählt: {who}. {there}.")


def _departed_note(vote: Mapping[str, Any], departed: Mapping[str, Any]) -> Html | str:
    """The line for the whole vote: that nobody departed, or that it cannot be said, where no
    row carries that note itself (no member rows at all, members of a group without a
    row, or groups that do not add up to the vote)."""
    count = derive.vote_abweichler_count(vote, departed)
    unknown = (departed and all(group["state"] == "no_members" for group in departed.values())) or any(group.get("unlisted") for group in departed.values())
    if unknown or (count is None and derive.abweichler_groups_complete(departed)):
        return _NOTE.render(text=votes_feature.ABWEICHLER_GAP)
    return _NOTE.render(text=votes_feature.ABWEICHLER_NONE) if count == 0 else ""


def _member_name(vote: Mapping[str, Any], member: Mapping[str, Any], panel: VotePanelContext) -> str | Html:
    name, listed = _name(vote, member, panel), member.get("listed_faction")
    return _MOVED.render(name=name, listed=listed) if listed else name


def _members(vote: Mapping[str, Any], page: Reference, panel: VotePanelContext) -> Html:
    """Every Stimme of the Bundestag's page under the Fraktion it counts for here. Where that page
    lists the member elsewhere, the row says where. What a Ja meant on an inverted vote is said
    on the ground above, not here."""
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for member in vote.get("members") or []:
        groups.setdefault(str(member.get("faction") or "Unbekannt"), []).append(member)
    sections = [
        _MEMBER_GROUP.render(name=name, rows=join(
            _MEMBER.render(name=_member_name(vote, member, panel), vote=cast(member["vote"]) if member.get("vote") in KINDS else str(member.get("vote") or ""))
            for member in sorted(groups[name], key=lambda member: str(member.get("name") or ""))))
        for name in derive.in_seat_order(groups, panel.seat_order)
    ]
    count = len(vote.get("members") or [])
    return folded_group(f"Einzelstimmen ({format_int(count)} Abgeordnete)", slip(Part(page, join(sections))), level=4) if count else join(())
