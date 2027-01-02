"""votes/abstimmung-<id>.html: one namentliche Abstimmung (docs/plans/vote-pages.md).

What the vote decided stands first, on the ground, because this site words it.
Then the sheet: the sentence its direction rests on and the Bundestag's own
counts, one card per member. Every figure comes from the store;
``features.votes.stored_vote_pages`` reads it and ``build_site.write_vote_pages``
writes the files."""
from __future__ import annotations

from typing import Any, Callable, Collection, Iterable, Mapping

import antrag_text
import derive
import dip_text
from features import votes as votes_feature
from render_html import format_date, format_int, source_url
import publication_state as publication

from .. import shell
from ..common import bill_slug
from ..components.lists import fact_list, fraktion_name, official_title
from ..components.provenance import Part, Reference, gap, slip
from ..components.votes import KINDS, Counts, Group, Member, kind_word, names_by_vote, verdict, wall
from ..markup import Html, Template, Url, href, join

#: Names a member's page, seen from votes/, or None (``features.votes.member_href``).
MemberHref = Callable[[Mapping[str, Any], Mapping[str, Any]], str | None]

#: The anchors other pages and citations may use (docs/stable-ids.md).
VOTES, DEPARTED, SUBJECT, PAPERS = "stimmen", "anders-gestimmt", "worum-es-geht", "unterlagen"

_BODY = Template("votes departed subject papers", "{votes}{departed}{subject}{papers}")
_VOTES = Template("anchor body", '<section id="{anchor}" aria-label="Ergebnis und Stimmen">{body}</section>')
_SECTION = Template("anchor title body", '<section id="{anchor}" class="vote-section" data-component="section"><h2>{title}</h2>{body}</section>')
_PARAGRAPH = Template("text", "<p>{text}</p>")
_NOTE = Template("text", '<p class="note">{text}</p>')
_STRONG = Template("text", "<b>{text}</b>")
_LINK = Template("target label", '<a href="{target}">{label}</a>')
_SENTENCE = Template("text", '<blockquote class="excerpt">{text}</blockquote>')
_RECORD = Template("text", '<p class="excerpt">{text}</p>')
_DEPARTED = Template("name majority names", '<div class="departed"><h3>{name}</h3><p class="note">{majority}</p>{names}</div>')
_PROCEEDING = Template("title body", '<div class="proceeding"><h3>{title}</h3>{body}</div>')
_TEXT = Template("paragraphs", '<div class="prose">{paragraphs}</div>')
_QUOTE = Template("paragraphs more", '<blockquote class="prose">{paragraphs}</blockquote>{more}')
_CITED = Template("who paper", "{who} (Drucksache {paper})")
_MORE = Template("summary paragraphs", '<details class="plain"><summary>{summary}</summary><blockquote class="prose">{paragraphs}</blockquote></details>')

_RESULT_SOURCES = {
    "official": "Ergebnis laut Beschluss auf bundestag.de.",
    "dip": "Ergebnis laut DIP.",
    "derived": "Ergebnis aus den Stimmenzahlen berechnet (Ja gegen Nein), kein amtliches Ergebnis eindeutig zugeordnet.",
}
_WORDS = {"accepted": "angenommen", "rejected": "abgelehnt"}


def page(entry: votes_feature.StoredVotePage, *, newest: shell.Sitting | None, member_href: MemberHref, bill_slugs: Collection[str]) -> Html:
    """``newest`` is the store's newest Sitzung."""
    vote = entry.vote
    heading = _heading(vote)
    day = format_date(vote.get("date"))
    return shell.page(
        title=f"open-parlament · {heading}" + (f" ({day})" if day else ""),
        heading=official_title(heading, clamp=False),
        back=("Abstimmungen", "votes/index.html"),
        stand=shell.stand_line(newest),
        body=_BODY.render(
            votes=_VOTES.render(anchor=VOTES, body=_verdict(entry, member_href)),
            departed=_SECTION.render(anchor=DEPARTED, title="Anders als die Mehrheit der eigenen Fraktion", body=_departed(vote, member_href)),
            subject=_SECTION.render(anchor=SUBJECT, title="Worum es geht", body=_subject(entry)),
            papers=_SECTION.render(anchor=PAPERS, title="Unterlagen", body=_papers(entry, bill_slugs)),
        ),
        depth=1,
        active="votes",
    )


def _heading(vote: Mapping[str, Any]) -> str:
    return next((text for field in ("vote_heading", "title", "description", "topic") if (text := derive.clean_text(vote.get(field)))), "Ohne Titel")


def _official(vote: Mapping[str, Any]) -> str | None:
    """The whole title on bundestag.de, which says what was voted on, such as an Änderungsantrag to the
    Gesetzentwurf the heading names. None where the heading is that title."""
    title = derive.clean_text(vote.get("description"))
    return title if title and title != _heading(vote) else None


def _external(value: Any, source: str) -> Url | None:
    """A link to a source, or None where its address is missing or not one of that source's."""
    try:
        return href(source_url(value, source)) if value else None
    except (publication.PublicationStateError, ValueError):
        return None


def _linked(label: str, target: Url | None) -> str | Html:
    return label if target is None else _LINK.render(target=target, label=label)


# ---------------------------------------------------------------------------
# Verdict and sheet
# ---------------------------------------------------------------------------


def _verdict(entry: votes_feature.StoredVotePage, member_href: MemberHref) -> Html:
    vote = entry.vote
    decided = derive.vote_verdict(vote)
    day, number = format_date(vote.get("date")), entry.document_number
    evidence = _evidence(entry)
    return verdict(
        decided.words.replace("Beschlussempfehlung", "Beschluss\u00adempfehlung"),  # wider than a narrow phone at this size
        title=_official(vote),
        when=" · ".join(filter(None, (f"Abstimmung vom {day}" if day else "", f"Sitzung {number}" if number else ""))),
        meaning=_meaning(vote, decided),
        sheet=wall(
            origin=Reference(f"bundestag.de, Abstimmung {vote['id']}", _external(vote.get("detail_url"), "bundestag-roll-call")),
            total=Counts(**vote["total"]),
            groups=_groups(vote, member_href),
            direction="inverted" if vote.get("inverted") else None,
            before=evidence,
            before_label="Quelle dieses Satzes" if vote.get("inversion_source") == "bundestag-protocol" else "Quelle",
            if_incomplete=gap("Einzelstimmen unvollständig", "Die Stimmen der Mitglieder ergeben nicht die Zahlen ihrer Fraktionen. Darum steht hier keine Karte je Mitglied."),
        ),
    )


def _meaning(vote: Mapping[str, Any], decided: derive.VoteVerdict) -> list[str | Html]:
    """What was voted on, what a Ja meant and where the outcome comes from, each only where the store says so."""
    source = vote.get("result_source")
    from_source = votes_feature.RESULT_SOURCE_LEADS.get(source, "aus den Stimmenzahlen berechnet")
    result = _RESULT_SOURCES.get(source, _RESULT_SOURCES["derived"]) if decided.outcome else votes_feature.missing_result_reason(vote) + "."
    if decided.case in ("against", "against_failed"):
        said: list[str | Html] = ["Abgestimmt wurde über die Empfehlung, den Antrag abzulehnen. " + _STRONG.render(text="Ja heißt hier: gegen den Antrag.")]
        sides = _sides(vote)
        if sides:
            said.append(sides)
        if decided.case == "against_failed":
            return [*said, f"Die Empfehlung wurde abgelehnt ({from_source}). Über den Antrag ist damit nicht entschieden."]
        if decided.outcome and vote.get("result_scope") != "application":
            if decided.outcome == "rejected":
                return [*said, f"Die Empfehlung wurde angenommen, der Antrag ist damit abgelehnt ({from_source})."]
            return [*said, f"Die Empfehlung wurde abgelehnt, der Antrag wurde angenommen ({from_source})."]
        return [*said, result]
    if decided.case == "for" and vote.get("inversion_source") == "bundestag-protocol":
        return ["Der Ausschuss empfahl die Annahme.", result]
    if decided.case == "open":
        return ["Ob sie empfahl, den Antrag anzunehmen oder abzulehnen, konnten wir nicht eindeutig zuordnen.", result]
    if decided.case == "neutral" and decided.outcome:
        return [f"Das verzeichnete Ergebnis lautet: {_WORDS[decided.outcome]} ({from_source})."]
    return [result]


def _sides(vote: Mapping[str, Any]) -> str:
    """Who was for and against the Antrag on an inverted vote, by the majority of each Fraktion or Gruppe."""
    sides: dict[str, list[str]] = {}
    for fraction in _by_size(vote):
        position = derive.fraction_position(fraction["counts"], True)
        if position and fraction["name"] not in derive.NO_ZUSAMMENSCHLUSS:
            sides.setdefault(position, []).append(fraction["name"])
    labels = (("für den Antrag", "Mehrheitlich für den Antrag"), ("gegen den Antrag", "Mehrheitlich gegen den Antrag"),
              ("Enthaltung", "Mehrheitlich enthalten"), ("geteilt", "Ohne Mehrheit"))
    return " ".join(f"{label}: {', '.join(sides[position])}." for position, label in labels if position in sides)


def _evidence(entry: votes_feature.StoredVotePage) -> Part | None:
    """What the direction of the vote rests on, as its source words it. DIP's note is put together by this
    site from the number, the note and the Beschlusstenor, so it is not set as a quotation."""
    vote = entry.vote
    text, source = vote.get("inversion_excerpt"), vote.get("inversion_source")
    if vote.get("inverted") is None or not text:
        return None
    if source == "bundestag-protocol":
        return Part(Reference(f"Plenarprotokoll {entry.document_number}, ohne Seitenangabe", _external(entry.pdf_url, "bundestag-xml")), _SENTENCE.render(text=text))
    if source == "bundestag-roll-call":
        return Part(Reference(f"bundestag.de, Abstimmung {vote['id']}, Titel der Abstimmung", _external(vote.get("detail_url"), "bundestag-roll-call")), _SENTENCE.render(text=text))
    if source == "bundestag-dip-beschlussfassung":
        return Part(Reference("DIP, Beschlussfassung zu dieser Abstimmung", in_words=True), _RECORD.render(text=text))
    return Part(Reference("DIP, Titel der Drucksache", in_words=True), _SENTENCE.render(text=text))


def _by_size(vote: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The groups of the vote, the largest first, those without a Zusammenschluss last."""
    return sorted(derive.merge_fractions(vote.get("fractions")), key=lambda row: (row["name"] in derive.NO_ZUSAMMENSCHLUSS, -row["total"], row["name"]))


def _name_order(member: Mapping[str, Any]) -> tuple[str, str]:
    return derive.name_sort_key(member["name"])


def _member(vote: Mapping[str, Any], member: Mapping[str, Any], member_href: MemberHref) -> Member:
    target = member_href(vote, member)
    return Member(member["name"], member["vote"], href(target) if target else None)


def _groups(vote: Mapping[str, Any], member_href: MemberHref) -> list[Group]:
    """One row per group with the counts a Stimme was filed under, and the printed ones where re-filing moved a
    Stimme in or out. A group the page printed and the re-filing left with nobody comes back with zero counts. So
    does a group with members and no stored counts, and ``wall`` then finds the list incomplete."""
    people = sorted(vote["members"], key=_name_order)
    moved = [member for member in people if member.get("listed_faction")]
    rows = [(row["name"], Counts(**{kind: row["counts"][kind] for kind in KINDS})) for row in _by_size(vote)]
    emptied = sorted({group for member in people for group in (member["faction"], member.get("listed_faction")) if group} - {name for name, _ in rows})
    groups = []
    for name, counts in (*rows, *((name, Counts(0, 0, 0, 0)) for name in emptied)):
        printed = Counts(**{
            kind: count - sum(member["vote"] == kind and member["faction"] == name for member in moved)
            + sum(member["vote"] == kind and member["listed_faction"] == name for member in moved)
            for kind, count in counts._asdict().items()})
        groups.append(Group(name, counts, [_member(vote, member, member_href) for member in people if member["faction"] == name],
                            printed if printed != counts else None))
    return groups


# ---------------------------------------------------------------------------
# Who departed from their Fraktion
# ---------------------------------------------------------------------------


def _departed(vote: Mapping[str, Any], member_href: MemberHref) -> Html:
    count = vote["abweichler_count"]
    if count is None:
        return gap("Nicht ermittelbar", votes_feature.ABWEICHLER_GAP + ".")
    if count == 0:
        return _PARAGRAPH.render(text=votes_feature.ABWEICHLER_NONE + ".")
    groups, inverted = derive.vote_abweichler(vote), bool(vote.get("inverted"))
    parts = []
    for row in _by_size(vote):
        people = sorted((groups.get(row["name"]) or {}).get("members") or [], key=_name_order)
        if people:
            majority = kind_word(derive.majority_vote(row["counts"]), inverted=inverted)
            parts.append(_DEPARTED.render(
                name=fraktion_name(row["name"]), majority=f"Mehrheit: {majority}",
                names=names_by_vote([_member(vote, member, member_href) for member in people], inverted=inverted)))
    who = "1 Mitglied stimmte" if count == 1 else f"{format_int(count)} Mitglieder stimmten"
    return _PARAGRAPH.render(
        text=f"{who} anders als die Mehrheit der eigenen Fraktion oder Gruppe. "
             "Gezählt wird Ja gegen eine Nein-Mehrheit und Nein gegen eine Ja-Mehrheit, keine Enthaltung.") + join(parts)


# ---------------------------------------------------------------------------
# Worum es geht
# ---------------------------------------------------------------------------


def _paragraphs(texts: Iterable[str]) -> Html:
    return join(_PARAGRAPH.render(text=text) for text in texts)


def _subject(entry: votes_feature.StoredVotePage) -> Html:
    """One sheet per Vorgang the vote is about: DIP's abstract, else the demands of its Anträge. It describes the
    Vorhaben, not the result."""
    context, records = entry.context, entry.sitting.vorgang_cache["vorgaenge"]
    passages = entry.sitting.vote_passages.get(entry.vote["id"])
    advising = entry.sitting.co_committees.get(entry.vote["id"]) or {}
    if not context.vorgang_ids:
        return gap("Nicht abgerufen", "Der Vorgang dieser Abstimmung wurde bei DIP nicht abgerufen.") if context.state == "not_fetched" else gap(
            "Kein einzelner Vorgang", "Dieser Abstimmung konnten wir keinen einzelnen Vorgang bei DIP zuordnen.")
    blocks = []
    for vorgang_id in context.vorgang_ids:
        record = records.get(vorgang_id)
        origin = Reference(f"DIP, Vorgang {vorgang_id}", _external(votes_feature.dip_vorgang_url(vorgang_id), "bundestag-dip"))
        title = derive.clean_text((record or {}).get("titel")) or f"DIP-Vorgang {vorgang_id}"
        parts = []
        if record is None:
            parts.append(gap("Nicht abgerufen", "Dieser Vorgang wurde bei DIP nicht abgerufen."))
        elif record.get("abstract"):
            parts.append(slip(Part(origin, _TEXT.render(paragraphs=_paragraphs(record["abstract"].split("\n\n"))))))
        else:
            quoted = [passage for passage in (passages.by_vorgang.get(vorgang_id) or () if passages else ()) if passage.state == "extracted"]
            parts.extend(_passage(passage) for passage in quoted)
            if not quoted:
                parts.append(gap("Keine Beschreibung", "DIP beschreibt diesen Vorgang nicht.", thin=True))
            if votes_feature.antrag_text_missing(passages, vorgang_id):
                parts.append(gap(votes_feature.CONTEXT_TEXT_NOT_FETCHED, "Hier kann fehlen, was ein Antrag zu diesem Vorgang fordert.", thin=True))
        names = advising.get(vorgang_id)
        if names:
            parts.append(_NOTE.render(text=f"{'Mitberatender Ausschuss' if len(names) == 1 else 'Mitberatende Ausschüsse'}: {dip_text.join_with_und(names)}"))
        blocks.append(_PROCEEDING.render(title=official_title(title, clamp=False), body=join(parts)))
    if context.state == "not_fetched" and all(vorgang_id in records for vorgang_id in context.vorgang_ids):
        blocks.append(gap("Nicht abgerufen", "Zu dieser Abstimmung kann ein weiterer Vorgang gehören, der bei DIP nicht abgerufen wurde."))
    return join(blocks)


def _passage(passage: antrag_text.Passage) -> Html:
    """The demands of one Antrag, as it words them. The note names who demands it, so that a rejected Antrag never
    reads as the position of the Bundestag."""
    assert passage.forderung is not None
    shown, rest = antrag_text.forderung_teaser(passage.forderung)
    authors = f" von {dip_text.join_with_und(list(passage.urheber))}" if passage.urheber else ""
    title = f" „{passage.titel}“" if passage.titel else ""
    return _NOTE.render(text=f"Das fordert der {passage.drucksachetyp}{title}{authors}:") + slip(Part(
        Reference(f"Drucksache {passage.number}", _external(passage.pdf_url, "bundestag-dip")),
        _QUOTE.render(paragraphs=_paragraphs(shown), more=_MORE.render(summary=votes_feature.QUOTE_MORE, paragraphs=_paragraphs(rest)) if rest else "")))


# ---------------------------------------------------------------------------
# Unterlagen
# ---------------------------------------------------------------------------


def _papers(entry: votes_feature.StoredVotePage, bill_slugs: Collection[str]) -> Html:
    vote, report = entry.vote, entry.sitting.report
    documents = derive.report_drucksachen(report)
    top = entry.item or {}
    links = {**{number: (document["url"], "bundestag-dip") for number, document in documents.items() if document.get("url")},
             **votes_feature.bundestag_source_links(votes_feature.document_source_links(top, documents), votes_feature.document_source_chambers(top, documents))}

    def paper(number: str) -> str | Html:
        return _linked(number, _external(*links[number]) if number in links else None)

    facts: list[tuple[str, str | Html]] = []
    wahlperiode = (entry.document_number or "").split("/")[0]
    for raw in vote["document_numbers"]:
        if not derive.plausible_document_number(raw, wahlperiode):  # a Richtlinie's "96/71" in the listing
            continue
        document = documents.get(derive.canonical_document_number(raw)) or {}
        facts.append((document.get("drucksachetyp") or "Drucksache", paper(raw)))
    for row in derive.vote_committees(vote, report):
        facts.append(("Ausschuss", _CITED.render(who=votes_feature.recommendation_by(row["urheber"]), paper=paper(row["number"]))))
    for vorgang_id in entry.context.vorgang_ids:
        facts.append(("Vorgang", _linked(f"DIP, Vorgang {vorgang_id}", _external(votes_feature.dip_vorgang_url(vorgang_id), "bundestag-dip"))))
        slug = bill_slug(vorgang_id)
        if slug in bill_slugs:
            title = derive.clean_text((entry.sitting.vorgang_cache["vorgaenge"].get(vorgang_id) or {}).get("titel")) or f"Vorgang {vorgang_id}"
            facts.append(("Gesetzesvorhaben", _linked(title, href(f"../bills/{slug}.html"))))
    dossier = votes_feature.vote_panel_href(vote, entry.document_number)
    if dossier:
        facts.append(("Sitzung", _linked(f"Dossier der Sitzung {entry.document_number}", href(dossier))))
    debate = publication.vote_debate_url(vote.get("debate_url"))
    for label, target in (("Abstimmung und Namensliste", _external(vote.get("detail_url"), "bundestag-roll-call")),
                          ("Abstimmungsliste (XLSX)", _external(vote.get("xlsx_url"), "bundestag-roll-call")),
                          ("Bericht und Debatte", href(debate) if debate else None)):
        if target is not None:
            facts.append(("Beim Bundestag", _linked(label, target)))
    reviews = votes_feature.link_review_texts(
        entry.sitting.link_reviews.get(vote["id"]) or [], entry.item is not None, report.get("agenda_items") or [])
    return fact_list(facts) + join(_NOTE.render(text=text) for text in reviews)
