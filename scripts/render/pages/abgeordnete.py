"""abgeordnete/index.html and abgeordnete/<id>.html: the list of members of the
Bundestag and of everyone else who spoke, and one Personenseite each.
``member_rows.collect_abgeordnete`` reads the rows and
``build_site.write_abgeordnete_pages`` writes the files."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from typing import Any, Callable, Iterable, Mapping, Sequence
from urllib.parse import urlparse

import derive
import sitting_coverage
import speech_kinds
from derive import V1_FIRST_WAHLPERIODE
from render_html import cut_gap_sentence, format_count, format_date, format_int, listed_label_and_title, source_url, speech_anchor, split_heading
from stable_ids import protocol_wahlperiode

from .. import shell
from ..common import slugify_document_number
from ..components.controls import button, button_row, search_field
from ..components.lists import GroupCount, Row, day, fact_list, figures, folded_group, fraktion_name, group_counts, prose, rows
from ..components.provenance import Part, Reference, gap, origin_line, slip
from ..components.tables import Column, TableRow, data_table
from ..components.votes import KINDS, cast
from ..markup import Html, Template, Url, href, join

Person = Mapping[str, Any]

_NOTE = Template("text", '<p class="note">{text}</p>')
_LINK = Template("target label", '<a href="{target}">{label}</a>')
_SECTION = Template("anchor title body", '<section id="{anchor}" data-component="section"><h2>{title}</h2>{body}</section>')
_GAPS = Template("gaps", '<div class="gaps">{gaps}</div>')


def _notes(texts: Iterable[str | Html]) -> Html:
    return join(_NOTE.render(text=text) for text in texts if text)


def _domain_gaps(domains: Mapping[str, Any] | None, names: Iterable[str]) -> Html:
    """What an enrichment of the build did not bring, one gap each."""
    gaps = []
    for domain in names:
        state = str(((domains or {}).get(domain) or {}).get("acquisition_state") or "complete")
        text = {
            ("roster", "not_requested"): "Der vollständige Abgeordnetenkader wurde nicht abgerufen.",
            ("roster", "partial"): "Der Abgeordnetenkader ist unvollständig.",
            ("roster", "failed"): "Der Abgeordnetenkader konnte nicht abgerufen werden.",
            ("profiles", "not_requested"): "Die Profile auf abgeordnetenwatch.de wurden nicht abgerufen.",
            ("profiles", "partial"): "Einige Profile auf abgeordnetenwatch.de fehlen.",
            ("profiles", "failed"): "Die Profile auf abgeordnetenwatch.de konnten nicht abgerufen werden.",
        }.get((domain, state))
        if text:
            title = {"not_requested": "Nicht abgerufen", "partial": "Teilweise verfügbar", "failed": "Nicht verfügbar"}[state]
            gaps.append(gap(title, text, thin=True))
    return _GAPS.render(gaps=join(gaps)) if gaps else join(())


# ---------------------------------------------------------------------------
# abgeordnete/index.html
# ---------------------------------------------------------------------------

_INDEX = Template(
    "intro filters count notes gaps current former redner no_results",
    """{intro}{filters}{count}{notes}{gaps}
<div data-person-lists>{current}{former}{redner}{no_results}</div>""",
)
_FILTERS = Template(
    "search parties",
    """<div class="filters">{search}{parties}</div>
<noscript><p class="note">Suche und Filter brauchen JavaScript. Ohne JavaScript stehen hier alle Personen, und die Suche des Browsers findet jeden Namen.</p></noscript>""",
)
_NO_RESULTS = Template("gap", "<div data-no-results hidden>{gap}</div>")

FORMER = "fruehere-abgeordnete"
REDNER = "weitere-redner"


def index_page(
    mps: Sequence[Person],
    publication_domains: Mapping[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    newest: shell.Sitting | None = None,
) -> Html:
    """``mps`` are the rows of ``member_rows.collect_abgeordnete``. Three groups:
    who sits today, former MdBs since WP 18, and everyone else who spoke
    (``membership``). ``newest`` is the store's newest Sitzung."""
    basis = next((mp["membership_basis"] for mp in mps if mp.get("membership_basis")), None)
    listed = [mp for mp in mps if mp.get("membership") == "current"]
    former = sorted(
        (mp for mp in mps if mp.get("membership") == "former"),
        key=lambda mp: (str(mp.get("name") or "").casefold(), mp["id"]),
    )
    # For the Bundesregierung or the Bundesrat, an MdB of whom nothing says whether
    # the Mandat lasts, or an MdB's second Personenseite. Listed apart so their pages
    # are reachable without calling them Abgeordnete. A page kept only by registry
    # evidence (no Rede, no Beitrag) is not listed.
    redner = sorted(
        (mp for mp in mps if not mp.get("membership") and has_spoken(mp)),
        key=lambda mp: (-_reden(mp), str(mp.get("name") or "").casefold()),
    )
    # By size, as every list of Fraktionen (DESIGN.md Layout); fraktionslos is none.
    sizes = Counter(mp["party"] for mp in listed if mp.get("party"))
    parties = sorted(sizes, key=lambda party: (party in derive.NO_ZUSAMMENSCHLUSS, -sizes[party], party))
    elected = [mandate for mp in listed if (mandate := _mandate_now(mp))]
    # A list read from a roll call is complete without the roster.
    by_roll_call = basis is not None and basis["source"] == "roll_call"
    lead = _membership_sentence(basis)
    body = _INDEX.render(
        intro=prose([lead]) if lead else "",
        # What the counts rest on and leave out stands beside them (DESIGN.md Layout, First rows first).
        notes=_notes([" ".join(filter(None, (
            f"Geordnet nach der Zahl der Reden (insgesamt {format_int(sum(_reden(mp) for mp in listed))}, "
            f"von {format_int(sum(1 for mp in listed if _reden(mp)))} der {format_int(len(listed))} Abgeordneten)." if listed else "",
            coverage.since(V1_FIRST_WAHLPERIODE).sentence(f"seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode"),
            "Als Fraktion steht die letzte bekannte Zugehörigkeit oder „fraktionslos“." if listed or former else "",
            "Wahlkreis und Landesliste stehen nur bei Abgeordneten, die in den MdB-Stammdaten "
            f"(Stand {format_date(listed[0]['mandates_stand'])}) mit einem Mandat der {listed[0]['membership_basis']['wahlperiode']}. Wahlperiode eingetragen sind." if 0 < len(elected) < len(listed) else "",
            "Frühere Abgeordnete ohne erfasste Rede oder Stimme können fehlen." if former else "",
        )))]),
        gaps=_domain_gaps(publication_domains, () if by_roll_call else ("roster",)),
        filters=_FILTERS.render(
            search=search_field(
                "Nach Name, Wahlkreis oder Bundesland suchen" if elected else "Nach Name suchen", "name", data={"data-mp-search": True}),
            parties=button_row("Nach Fraktion", (
                button(f"{party} ({format_int(sizes[party])})", pressed=False, data={"data-party-filter": party}) for party in parties)) if parties else "",
        ),
        count=group_counts([
            GroupCount("Abgeordnete", len(listed), data={"data-count-of": "mp"}),
            *([GroupCount("Frühere Abgeordnete", len(former), href(f"#{FORMER}"), {"data-count-of": "former-mp"})] if former else []),
            GroupCount("Weitere Rednerinnen und Redner", len(redner), href(f"#{REDNER}"), {"data-count-of": "redner"}),
        ], data={"data-mp-count": True}),
        current=_current_table(listed, bool(elected)) if listed else gap(
            "Noch keine Abgeordneten", "Für diesen Datenstand ist keine Liste der Mitglieder des Bundestages abgerufen."),
        former=_former_table(former) if former else "",
        redner=_redner_section(redner),
        no_results=_NO_RESULTS.render(gap=gap(
            "Keine Treffer", "Keine Person passt zu dieser Auswahl.", way_back=("Auswahl aufheben", href("index.html")))),
    )
    return shell.page(
        title="open-parlament · Abgeordnete",
        heading="Abgeordnete",
        body=body,
        data_note=_index_sources(mps, bool(elected)),
        depth=1,
        active="abgeordnete",
        stand=shell.stand_line(newest),
    )


def _index_sources(mps: Sequence[Person], elected: bool) -> str | None:
    """The sources of the lists, each only where it supplied something."""
    membership = " und ".join(
        source for source, used in (
            ("den namentlichen Abstimmungen auf bundestag.de", any(mp.get("votes") for mp in mps)),
            ("den MdB-Stammdaten des Deutschen Bundestages", any(mp.get("mandates") for mp in mps)),
        ) if used
    )
    sources = [
        text for text, used in (
            ("Personenstammdaten aus der DIP-API", any(mp.get("wahlperioden") for mp in mps)),
            (f"Mitgliedschaft und Fraktion aus {membership}", membership),
            ("Wahlkreis und Landesliste aus den MdB-Stammdaten des Deutschen Bundestages", elected),
            ("Reden aus den Plenarprotokollen des Bundestages", any(mp.get("speech_count") for mp in mps)),
        ) if used
    ]
    return "Quellen: " + "; ".join(sources) + "." if sources else None


def _membership_sentence(basis: dict[str, Any] | None) -> str:
    """Who the list of current MdBs holds, by what says so (``persons.memberships``)
    and from which day."""
    if basis is None:
        return ""
    day, wahlperiode = format_date(basis["date"]), f'{basis["wahlperiode"]}. Wahlperiode'
    return {
        "roll_call": f"Die Mitglieder des Bundestages, die auf der Liste der namentlichen Abstimmung vom {day} stehen. "
                     "Spätere Ein- und Austritte sind noch nicht berücksichtigt.",
        "stammdaten": f"Die Mitglieder des Bundestages laut den MdB-Stammdaten (Stand {day}) und, wo diese keinen Eintrag haben, laut DIP. "
                      f"Für die {wahlperiode} liegt noch keine namentliche Abstimmung mit vollständiger Liste vor.",
        "dip": f"Die Mitglieder des Bundestages der {wahlperiode} laut DIP, einschließlich ausgeschiedener. "
               "Mitglieder mit einem Regierungsamt können fehlen, weil DIP bei ihnen nur das Amt nennt.",
    }[basis["source"]]


def _reden(mp: Person) -> int:
    return mp.get("speech_count", 0)


def _person_link(mp: Person) -> Html:
    return _LINK.render(target=href(f"{mp['id']}.html"), label=mp.get("name") or "")


def _fraktion_cell(mp: Person) -> str | Html:
    return fraktion_name(mp["party"]) if mp.get("party") else "Fraktion unbekannt"


def _mandate_now(mp: Person) -> Mapping[str, Any] | None:
    """The Mandat of the Wahlperiode the list of current MdBs is about. An MdB who
    came back after the Stand of the MdB-Stammdaten has older ones only, and how
    those were won says nothing about this one."""
    if mp.get("membership") != "current":
        return None
    return next((mandate for mandate in mp.get("mandates") or []
                 if mandate["wahlperiode"] == mp["membership_basis"]["wahlperiode"] and mandate.get("mandatsart")), None)


def _election(mandate: Mapping[str, Any]) -> str:
    """How a Mandat was won. With a Landesliste the Wahlkreis is the one the person
    stood in, and another Land than the list's is named."""
    land, liste = (derive.LAND_NAMES.get(mandate[field] or "") for field in ("wahlkreis_land", "landesliste"))
    wahlkreis = f"im Wahlkreis {mandate['wahlkreis_nummer']} {mandate['wahlkreis_name']}" if mandate["wahlkreis_nummer"] else ""
    if mandate["mandatsart"] == "Direktwahl":
        return f"Direkt gewählt {wahlkreis}, {land}"
    return f"Landesliste {liste}" + (f", angetreten {wahlkreis}" if wahlkreis else "") + (f", {land}" if land and land != liste else "")


def _mp_search_key(mp: Person) -> str:
    mandate = _mandate_now(mp) or {}
    lands = dict.fromkeys(derive.LAND_NAMES.get(mandate.get(field) or "") for field in ("landesliste", "wahlkreis_land"))
    # As the row writes it, so a reader can search for what stands there.
    wahlkreis = f"Wahlkreis {mandate['wahlkreis_nummer']} {mandate['wahlkreis_name']}" if mandate.get("wahlkreis_nummer") else None
    return " ".join(
        str(value).lower()
        for value in (mp.get("name"), mp.get("party"), wahlkreis, *lands)
        if value
    )


def _roster_row(hook: str, mp: Person, cells: Sequence[str | int | Html]) -> TableRow:
    return TableRow(
        (_person_link(mp), _fraktion_cell(mp), *cells, _reden(mp)),
        {hook: True, "data-party": mp.get("party") or "", "data-search": _mp_search_key(mp)},
    )


def _current_table(listed: Sequence[Person], elected: bool) -> Html:
    columns = [Column("Name"), Column("Fraktion", spare=True), Column("Reden", numeric=True)]
    if elected:
        columns.insert(2, Column("Wahlkreis oder Landesliste", spare=True))
    return data_table("Mitglieder des Bundestages", columns, (
        _roster_row("data-mp-row", mp, [_election(mandate) if (mandate := _mandate_now(mp)) else "nicht erfasst"] if elected else [])
        for mp in listed
    ))


def _former_table(former: Sequence[Person]) -> Html:
    columns = [Column("Name"), Column("Fraktion", spare=True), Column("Wahlperioden"), Column("Reden", numeric=True)]
    table = data_table("Frühere Mitglieder des Bundestages", columns, (
        _roster_row("data-former-mp-row", mp, [", ".join(str(number) for number in mp.get("mandate_wahlperioden") or [])]) for mp in former
    ))
    return folded_group(
        f"Frühere Abgeordnete seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode ({format_int(len(former))})",
        join((
            prose([f"Personen, denen ein Mandat seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode zugeordnet ist und die nicht mehr im Bundestag sitzen."]),
            table,
        )), level=2, data={"id": FORMER, "data-former-mps": True},
    )


def _redner_section(redner: Sequence[Person]) -> Html:
    labels = [" · ".join(redner_details(mp)) for mp in redner]
    table = data_table("Weitere Rednerinnen und Redner", [Column("Name"), Column("Sprechrolle"), Column("Reden", numeric=True)], (
        TableRow((_person_link(mp), label or "nicht erfasst", _reden(mp)), {
            "data-redner-row": True,
            "data-search": " ".join(value.lower() for value in (mp.get("name") or "", label) if value),
        })
        for mp, label in zip(redner, labels)
    ))
    return _SECTION.render(anchor=REDNER, title="Weitere Rednerinnen und Redner", body=join((
        prose([
            "Hier stehen die übrigen Seiten von Personen, die im Plenum gesprochen haben, etwa von Vertreterinnen und Vertretern der "
            "Bundesregierung oder des Bundesrates. Auch ein Mitglied des Bundestages kann hier stehen, wenn offen ist, ob sein Mandat besteht, "
            "zum Beispiel weil es nach der letzten namentlichen Abstimmung begann. Druckt das Plenarprotokoll zu einer Rede "
            "keine oder eine andere Redner-ID, kann hier eine weitere Seite zu jemandem stehen, der auch oben in einer der Listen steht.",
        ]),
        table if redner else gap("Keine weiteren Redner", "In den erfassten Plenarprotokollen sprach niemand außerhalb der Liste."),
    )))


# ---------------------------------------------------------------------------
# What a person is called
# ---------------------------------------------------------------------------


def has_spoken(mp: Person) -> bool:
    """A Redner (CONTEXT.md): at least one Rede or Beitrag."""
    return bool(mp.get("speech_count") or mp.get("contribution_count"))


def redner_details(mp: Person) -> list[str]:
    """What the protocols say about a Person who is no proven current or former
    MdB (``membership``): the Sprechrollen they spoke in, and "Mitglied des
    Bundestages laut Plenarprotokoll" when a Rede, Beitrag or namentliche
    Abstimmung records a Mandat. Not "früheres": the Mandat can still last. The
    registry's ever_mdb evidence is not used: it was set for Bundesrat members
    before the exact MdB rule."""
    details = list(mp.get("sprechrollen") or [])
    if mp.get("mandat_in_protocols"):
        details.append("Mitglied des Bundestages laut Plenarprotokoll")
    return details


def redner_label(mp: Person) -> str:
    """What the page calls a Person outside both lists of MdBs. A page kept only by
    registry evidence (no Rede, no Beitrag) does not call its Person a Redner."""
    parts = (["Redner"] if has_spoken(mp) else []) + redner_details(mp)
    return " · ".join(parts) or "Keine Reden erfasst"


def person_line(mp: Person) -> list[tuple[str, str | None]]:
    """What the page says the person is, in parts of (words, Fraktion). An MdB is
    shown as one and a former MdB as a former one (CONTEXT.md, Personenseite);
    everyone else is a Redner with the Sprechrolle they spoke in."""
    membership, party = mp.get("membership"), mp.get("party")
    if membership == "current":
        parts = [("", party) if party else ("Fraktion unbekannt", None)]
    elif membership:
        parts = [("Früheres Mitglied des Bundestages", None), *([("zuletzt", party)] if party else [])]
    else:
        # The Fraktion the protocols record, where nothing says who sits today.
        parts = [(redner_label(mp), None), *([("Fraktion", party)] if mp.get("mandat_in_protocols") and party else [])]
    if membership and mp.get("sprechrollen"):  # redner_label names it for the others
        parts.append((f"Sprechrolle {', '.join(mp['sprechrollen'])}", None))
    return parts


# ---------------------------------------------------------------------------
# abgeordnete/<id>.html
#
# The <id> in the file name is the issued person key from the registry, which is
# also what mp_lookup maps source occurrences and external ids to, so speaker
# links from dossier and bill pages resolve here.
# ---------------------------------------------------------------------------

_DETAIL = Template("counts coverage overview reden contributions votes", """{counts}{coverage}{overview}{reden}{contributions}{votes}""")
_PERSON_LINE = Template("parts", '<p class="person-line">{parts}</p>')
_LINE_PART = Template("words fraktion", "{words} {fraktion}")
_PROFILE = Template("target label", '<p class="onward"><a href="{target}">{label}</a></p>')
_STRETCH = Template("name days", "<div>{name}{days}</div>")
_DAYS = Template("words", " {words}")
_SINCE = Template("word day", "{word} {day}")
_SPAN = Template("start end", "{start} bis {end}")
_REDE = Template("reference excerpt", '<p class="note">{reference}</p>{excerpt}')
_EXCERPT = Template("text", '<p class="excerpt">{text}</p>')

PROTOCOLS = "Plenarprotokolle des Bundestages"


def person_page(
    mp: Person,
    publication_domains: Mapping[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    newest: shell.Sitting | None = None,
) -> Html:
    tally = mp.get("vote_tally") or {}
    membership = mp.get("membership")
    contributions = sum((mp.get("contribution_counts") or {}).values())
    # Only an MdB votes. A list of none says nothing about anyone else.
    could_vote = bool(mp.get("votes") or membership or mp.get("is_mdb") or mp.get("mandat_in_protocols"))
    if membership == "former":
        back = ("Frühere Abgeordnete", f"abgeordnete/index.html#{FORMER}")
    elif not membership and has_spoken(mp):
        back = ("Weitere Rednerinnen und Redner", f"abgeordnete/index.html#{REDNER}")
    else:
        back = ("Alle Abgeordnete", "abgeordnete/index.html")
    name = str(mp.get("name") or "")
    return shell.page(
        title=f"{name} · open-parlament",
        heading=name,
        identity=_PERSON_LINE.render(parts=join((
            _LINE_PART.render(words=words, fraktion=fraktion_name(fraktion, large=True)) if fraktion else words
            for words, fraktion in person_line(mp)
        ), " · ")),
        body=_DETAIL.render(
            counts=figures([
                ("Reden", _reden(mp), href("#reden")),
                *([("Weitere Beiträge", contributions, href("#beitraege"))] if contributions else []),
                *([("Stimmen in namentlichen Abstimmungen", sum(tally.get(kind, 0) for kind in ("yes", "no", "abstain")), href("#abstimmungen"))]
                  if could_vote else []),
            ]),
            coverage=_notes([person_coverage_text(mp, coverage)]),
            overview=_overview(mp, publication_domains),
            reden=_reden_section(mp),
            contributions=contributions_section(mp),
            votes=_votes_section(mp) if could_vote else "",
        ),
        data_note="Diese Seite zeigt nur Angaben aus den Quellen, die sie bei jedem Abschnitt nennt.",
        depth=1,
        active="abgeordnete",
        back=back,
        stand=shell.stand_line(newest),
    )


# --- Überblick: what the sources say about the person -------------------------


def _facts(fields: Iterable[tuple[str, Any]]) -> Html | None:
    """The fields a source supplied; None without one."""
    supplied = [(label, str(value)) for label, value in fields if value]
    return fact_list(supplied) if supplied else None


def _overview(mp: Person, publication_domains: Mapping[str, Any] | None) -> Html:
    """One sheet with a part per source, then what this site adds to it. The
    profile the person's Redner-ID or name was matched to supplies no field, so it
    is a link below the sheet and no source."""
    parts = []
    # Functions only when DIP carries roles beyond plain "MdB".
    roles = [str(role) for role in mp.get("person_roles") or [] if str(role).strip().lower() != "mdb"]
    listed = _facts((("Wahlperioden", ", ".join(str(number) for number in mp.get("wahlperioden") or [])), ("Funktionen", ", ".join(roles))))
    if listed:
        parts.append(Part(Reference("Personendaten des DIP", None, in_words=True), listed))
    mandates, notes, missing = _mandates(mp)
    if mandates:
        parts.append(mandates)
    gaps = [missing] if missing else []
    if not parts:
        gaps.append(gap("Keine Stammdaten", "Keine weiteren Stammdaten verfügbar."))
    profile = href(source_url(mp["profile_url"], "public-profile")) if mp.get("profile_url") else None
    profile_host = "abgeordnetenwatch.de" if (urlparse(str(profile)).hostname or "").endswith("abgeordnetenwatch.de") else "bundestag.de"
    return _SECTION.render(anchor="ueberblick", title="Überblick", body=join((
        slip(*parts) if parts else "",
        _notes([" ".join(notes)]),
        _PROFILE.render(target=profile, label=f"Profil auf {profile_host}") if profile else "",
        _GAPS.render(gaps=join(gaps)) if gaps else "",
        _domain_gaps(publication_domains, ("roster", "profiles")),
    )))


def _mandates(mp: Person) -> tuple[Part | None, list[str], Html | None]:
    """What the MdB-Stammdaten say: year of birth, profession, and the Mandate with
    how each was won and its Zugehörigkeiten, newest first, with the notes on them; or a gap where a Mandat is known but this page has no entry;
    or neither where nothing says the person held one. The gap speaks of the
    page, not the person: a person can have their entry on a second page of
    theirs."""
    stand = format_date(mp.get("mandates_stand"))
    mandates = mp.get("mandates")
    if not mandates:
        if mandates is not None or not (mp.get("is_mdb") or mp.get("mandat_in_protocols")):
            return None, [], None
        if stand:
            return None, [], gap("Mandate nicht zugeordnet", f"Dieser Seite ist kein Eintrag der MdB-Stammdaten (Stand {stand}) zugeordnet.")
        return None, [], gap("Mandate nicht verfügbar", "Dieser Datenstand enthält keine MdB-Stammdaten.")
    facts = _facts((("Geburtsjahr", mp.get("birth_year")), ("Beruf", mp.get("profession"))))
    table = data_table(
        "Mandate und Zugehörigkeit",
        [Column("Wahlperiode"), Column("Mandat", spare=True), Column("Wahlkreis oder Landesliste", spare=True), Column("Zugehörigkeit")],
        ((f"{mandate['wahlperiode']}.",
          _span(mandate["valid_from"], mandate["valid_until"], open_from="seit"),
          _election(mandate) if mandate.get("mandatsart") else "nicht erfasst",
          _zugehoerigkeiten(mandate["zugehoerigkeiten"])) for mandate in mandates),
    )
    notes = [f"Mandate sind ab der {V1_FIRST_WAHLPERIODE}. Wahlperiode erfasst; Änderungen nach dem {stand} fehlen."]
    if any(len(mandate["zugehoerigkeiten"]) > 1 for mandate in mandates):
        notes.append("Am Tag eines Wechsels zählt die neue Zugehörigkeit.")
    held = {str(mandate["wahlperiode"]) for mandate in mandates}
    voted = {protocol_wahlperiode(vote["document_number"]) for vote in mp.get("votes") or [] if vote.get("document_number")}
    notes += [
        f"Für die {wahlperiode}. Wahlperiode nennen die MdB-Stammdaten (Stand {stand}) kein Mandat; diese Seite führt aber "
        "Stimmen aus namentlichen Abstimmungen dieser Wahlperiode."
        for wahlperiode in sorted(voted - held - {"unbekannt"}, key=int, reverse=True)
    ]
    return Part(Reference(f"MdB-Stammdaten des Deutschen Bundestages, Stand {stand}", in_words=True), join((facts or "", table))), notes, None


def _span(valid_from: str | None, valid_until: str | None, *, open_from: str) -> Html:
    """The days of a Mandat or Zugehörigkeit in words. ``valid_until`` is the
    first day after it, as stored; the page names the last day."""
    start = day(valid_from) if valid_from else None
    if valid_until is None:
        return _SINCE.render(word=open_from, day=start or "")
    end = day((date.fromisoformat(valid_until) - timedelta(days=1)).isoformat())
    return _SPAN.render(start=start, end=end) if start else _SINCE.render(word="bis", day=end)


def _zugehoerigkeiten(stretches: Sequence[Mapping[str, Any]]) -> Html:
    """One line per Zugehörigkeit of a Mandat. The Mandat column gives the first
    and the last day, so a line names only the days of a change."""
    lines = []
    for index, stretch in enumerate(stretches):
        valid_from = stretch["valid_from"] if index else None
        valid_until = stretch["valid_until"] if index < len(stretches) - 1 else None
        days = _DAYS.render(words=_span(valid_from, valid_until, open_from="ab")) if valid_from or valid_until else ""
        lines.append(_STRETCH.render(name=fraktion_name(stretch["party"]), days=days))
    return join(lines)


# --- The lists, one group per Wahlperiode -------------------------------------


def _wahlperiode_groups(entries: Iterable[tuple[Mapping[str, Any], Row]], count: Callable[[list[Mapping[str, Any]]], str]) -> Html:
    """``entries`` (a Rede, Beitrag or Stimme and its row) as one folded list per
    Wahlperiode, newest first and that one open, "unbekannt" last; the order
    within a group is the given one. The Wahlperiode is the sitting's
    (``protocol_wahlperiode``), never read off the date: a constituent day lies
    in two. ``count`` words a group's size for its summary."""
    groups: dict[str, list[tuple[Mapping[str, Any], Row]]] = {}
    for entry, row in entries:
        groups.setdefault(protocol_wahlperiode(entry.get("document_number")), []).append((entry, row))
    newest_first = sorted(groups, key=lambda wp: int(wp) if wp.isdigit() else -1, reverse=True)
    return join(
        folded_group(
            f"{f'{wp}. Wahlperiode' if wp.isdigit() else f'Wahlperiode {wp}'} · {count([entry for entry, _ in groups[wp]])}",
            rows((row for _, row in groups[wp]), level=4),
            is_open=index == 0,
        )
        for index, wp in enumerate(newest_first)
    )


def _iso_day(value: str | None) -> str | None:
    """The day of a stored date, None where it has none to print."""
    return value[:10] if value and format_date(value) else None


def _dossier(unit: Mapping[str, Any]) -> str:
    return f"../protocols/plenarprotokoll-{slugify_document_number(unit['document_number'])}.html"


def _speech_target(speech: Mapping[str, Any]) -> Url | None:
    """The Rede in its Dossier; the Dossier alone where the store gives the Rede no
    id, since its anchor then rests on a position this page does not know."""
    if not speech.get("document_number"):
        return None
    if not speech.get("rede_id"):
        return href(_dossier(speech))
    return href(f"{_dossier(speech)}#{speech_anchor({'index': speech.get('item_index')}, speech, 0)}")


def _rede_row(speech: Mapping[str, Any]) -> Row:
    """What the Rede was about, where it is printed and what the item was on for."""
    heading = split_heading(speech.get("heading"))
    text = excerpt(speech)
    return Row(
        date=_iso_day(speech.get("date")),
        title=heading.subject or listed_label_and_title({"top_id": speech.get("top_id")})[1],
        target=_speech_target(speech),
        details=_REDE.render(
            reference=" · ".join(part for part in (speech_reference(speech), heading.context) if part),
            excerpt=_EXCERPT.render(text=text) if text else ""),
    )


def _reden_section(mp: Person) -> Html:
    unprinted = mp.get("unprinted")
    note = cut_gap_sentence(
        unprinted["sittings"], unprinted["rede"], unprinted["zu_protokoll"], "auf dieser Seite",
        floor=unprinted["floor"], unindexed=unprinted["unindexed"]) if unprinted else ""
    speeches = mp.get("speeches") or []
    entries = [(speech, _rede_row(speech)) for speech in speeches]
    return _SECTION.render(anchor="reden", title="Reden im Bundestag", body=join((
        origin_line(Reference(f"{PROTOCOLS}, bei jeder Rede genannt", in_words=True)) if speeches else "",
        _notes([note]),
        _wahlperiode_groups(entries, lambda reden: format_count(len(reden), "Rede", "Reden"))
        if speeches else gap("Keine Reden", "In den erfassten Plenarprotokollen wurden keine Reden erkannt."),
    )))


def contributions_section(mp: Person) -> Html:
    """Beiträge that are no Rede, by kind. Never part of "Reden"."""
    counts = mp.get("contribution_counts") or {}
    if not counts:
        return join(())
    for kind in counts:
        speech_kinds.validate_kind(kind)
    links = mp.get("contribution_links") or []
    entries = [
        (unit, Row(
            date=_iso_day(unit.get("date")),
            title=speech_kinds.label_start(speech_kinds.KIND_LABELS[unit["kind"]][0]),
            target=href(f"{_dossier(unit)}#{unit['id']}"),
            mark=_NOTE.render(text=f"BT-PlPr. {unit['document_number']}"),
        ))
        for unit in links
    ]
    return _SECTION.render(anchor="beitraege", title="Weitere Beiträge (keine Reden)", body=join((
        prose(["Zwischenfragen, schriftliche Beiträge, Kurzinterventionen, Erwiderungen, mündliche Erklärungen, Ansprachen sowie "
               "Fragen und Antworten zählen gesondert."]),
        fact_list(
            (speech_kinds.label_start(speech_kinds.KIND_LABELS[kind][1]), format_int(counts[kind]))
            for kind in speech_kinds.CONTRIBUTION_KINDS if counts.get(kind)
        ),
        origin_line(Reference(f"{PROTOCOLS}, bei jedem Beitrag genannt", in_words=True)) if links else "",
        _wahlperiode_groups(entries, lambda units: format_count(len(units), "Beitrag", "Beiträge")),
    )))


def _votes_section(mp: Person) -> Html:
    votes = mp.get("votes") or []
    entries = []
    for vote in votes:
        kind = (vote.get("vote") or "").lower()
        entries.append((vote, Row(
            date=_iso_day(vote.get("date")),
            title=vote.get("title") or vote.get("topic") or "Namentliche Abstimmung",
            target=href(source_url(vote["detail_url"], "bundestag-roll-call")) if vote.get("detail_url") else None,
            mark=cast(kind, inverted=bool(vote.get("inverted"))) if kind in KINDS else _NOTE.render(text=vote.get("vote") or "Stimme nicht erfasst"),
        )))
    return _SECTION.render(anchor="abstimmungen", title="Namentliche Abstimmungen", body=join((
        origin_line(Reference("bundestag.de, bei jeder Abstimmung verlinkt", in_words=True)) if votes else "",
        _wahlperiode_groups(entries, _vote_group_count)
        if votes else gap("Keine Abstimmungen", "Keine namentlichen Abstimmungen erfasst."),
    )))


def _vote_group_count(votes: list[Mapping[str, Any]]) -> str:
    """"182 Stimmen abgegeben, 12 nicht abgegeben"; the first figure counts what
    the page head's "Stimmen in namentlichen Abstimmungen" counts."""
    directions = Counter((vote.get("vote") or "").lower() for vote in votes)
    cast = format_count(sum(directions[side] for side in ("yes", "no", "abstain")), "Stimme", "Stimmen")
    absent = f", {format_int(directions['absent'])} nicht abgegeben" if directions["absent"] else ""
    return f"{cast} abgegeben{absent}"


#: The length of a stored excerpt (``validate_dip_protocol.snippet_of``).
EXCERPT_LENGTH = 240


# The words of a greeting. A name counts only behind one that calls for it.
_GREETING_WORDS = frozenset(
    "ganz sehr so und auch an auf der den die des im zu alle meine mein vielen herzlichen schönen besten recht dank danke schön guten gute "
    "morgen tag abend moin glück grüß gott damen herren kolleginnen kollegen bürgerinnen bürger mitbürgerinnen mitbürger zuhörerinnen zuhörer "
    "zuhörende zuschauerinnen zuschauer gäste besucherinnen besucher abgeordnete abgeordneten tribünen tribüne bildschirmen hause hohes haus "
    "präsidium demokratischen fraktionen freunde genossinnen genossen".split())
_GREETING_ADJECTIVE = re.compile(r"(?:hoch)?(?:geehrt|verehrt|geschätzt|wert|lieb)(?:e|er|es|en)", re.IGNORECASE)
_GREETING_TITLE = re.compile(r"Frau|Herrn?|\w*(?:[Pp]räsident|[Mm]inister|[Kk]anzler|[Ss]ekretär|[Bb]eauftragte|[Kk]olleg)(?:in|en|e|r|s)?")
_GREETING_NAME = re.compile(r"[A-ZÄÖÜ][\w’'-]*\.?|von|van|de|der|zu|h\.|c\.")
_GREETING_PART = re.compile(r"(?:Dr|Prof|h|c)\.|[\w’'-]+|[^\w\s]")


def _after_greeting(text: str) -> int:
    """Where the first sentence that is no greeting starts."""
    start, titled = 0, False
    for part in _GREETING_PART.finditer(text):
        word = part[0]
        if word in "!.":
            start, titled = part.end(), False
        elif word in ",–-":
            titled = False
        elif _GREETING_TITLE.fullmatch(word):
            titled = True
        elif not (word.lower() in _GREETING_WORDS or _GREETING_ADJECTIVE.fullmatch(word) or titled and _GREETING_NAME.fullmatch(word)):
            break
    return start


#: An excerpt with less than this behind its greeting keeps the greeting.
_EXCERPT_LEAST = 40


def excerpt(speech: Person) -> str:
    """The first words of a Rede after its greeting, with an ellipsis where the
    greeting or the store cut them. At the store's full length the last word can
    be half a word and goes; a shorter excerpt was cut after a word, whose space
    the store strips."""
    text = _stored_excerpt(speech)
    rest = text[_after_greeting(text):].lstrip(" –-")
    return f"… {rest}" if rest != text and len(rest) >= _EXCERPT_LEAST else text


def _stored_excerpt(speech: Person) -> str:
    text = (speech.get("snippet") or "").strip()
    if len(text) < EXCERPT_LENGTH:
        return f"{text} …" if text and speech.get("char_count", 0) > len(text) else text
    return (text.rpartition(" ")[0] or text).strip() + " …"


def speech_reference(speech: Person) -> str:
    """Where the Rede is printed: "BT-PlPr. 21/84, S. 10276"."""
    return ", ".join(
        part for part in (
            f'BT-PlPr. {speech["document_number"]}' if speech.get("document_number") else "",
            f'S. {speech["page"]}' if speech.get("page") else "",
        ) if part)


def person_coverage_text(mp: Person, coverage: sitting_coverage.SittingCoverage) -> str:
    """What a Personenseite's counts leave out: one sentence per Wahlperiode of
    the person with a Sitzung without a Dossier, newest first. Their Wahlperioden
    are those the page shows: of a Rede, Beitrag, Stimme or Mandat, and the ones
    the Überblick lists. A page with none speaks of the whole covered range."""
    units = [unit for key in ("speeches", "contribution_links", "votes") for unit in mp.get(key) or []]
    periods = {protocol_wahlperiode(unit.get("document_number")) for unit in units}
    periods.update(str(number) for number in mp.get("wahlperioden") or [])
    periods.update(str(mandate["wahlperiode"]) for mandate in mp.get("mandates") or [])
    sentences = [
        share.sentence(f"der {number}. Wahlperiode")
        for number, share in reversed(coverage.per_wahlperiode(V1_FIRST_WAHLPERIODE))
        if str(number) in periods
    ] or [coverage.since(V1_FIRST_WAHLPERIODE).sentence(f"seit der {V1_FIRST_WAHLPERIODE}. Wahlperiode")]
    # Without a catalogue every Wahlperiode gives the same short sentence.
    return " ".join(dict.fromkeys(filter(None, sentences)))
