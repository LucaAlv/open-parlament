"""sources.html: which sources the data come from, how they are read, and under
which terms they may be used."""
from __future__ import annotations

from typing import Any, Mapping, NamedTuple

import data_manifest
import render_html
import sitting_coverage
from derive import V1_FIRST_WAHLPERIODE

from .. import shell
from ..common import ATTRIBUTION_NAME, PRODUCT
from ..components.lists import contents, fact_list, lead, prose, section, subsection
from ..markup import Html, Template, href, join


DIP_TERMS_URL = "https://dip.bundestag.de/documents/nutzungsbedingungen_dip.pdf"
STAMMDATEN_URL = "https://www.bundestag.de/services/opendata"

_LEAD = Template(
    "product",
    "{product} basiert auf offiziellen Parlamentsunterlagen. Diese Seite dokumentiert, welche Quellen genutzt "
    "werden, wie sie verarbeitet werden und was bewusst ausgeschlossen bleibt.",
)
DATA_NOTE = (
    "Quellenlinks führen zu Bundestag, DIP und abgeordnetenwatch.de. Was dort steht und ob es erreichbar ist, "
    "bestimmen diese Dienste."
)


# ---------------------------------------------------------------------------
# Datenstand
# ---------------------------------------------------------------------------

STATES = {
    "ready": "Verfügbar",
    "domain_empty": "Keine passenden Daten",
    "partial": "Teilweise verfügbar",
    "unavailable": "Nicht verfügbar",
    "omitted": "Nicht veröffentlicht",
}


class Domain(NamedTuple):
    """One optional source. ``fetched`` names the time of the fetch: one Sitzung
    after the other has many and the manifest gives the oldest, while the roster
    is fetched once."""

    key: str
    title: str
    source: str
    fetched: str


DOMAINS = (
    Domain("votes", "Abstimmungen", "Bundestag", "Ältester Abruf"),
    Domain("profiles", "Profilverknüpfungen", "abgeordnetenwatch.de", "Ältester Abruf"),
    Domain("roster", "Abgeordnetenkader", "Bundestag DIP", "Abgerufen"),
    Domain("summaries", "KI-Zusammenfassungen", "Bundestag-Protokolle mit KI", "Ältester Abruf"),
)

_TIME = Template("label stored time", '{label}: <time datetime="{stored}">{time}</time>')
_STATE = Template("state source times", "{state}<br>Quelle: {source}<br>{times}")
_GENERATED = Template("time rest", "{time}. {rest}")
_OPTIONAL = (
    "Optionale Quellen werden getrennt ausgewiesen, damit fehlende Daten nicht mit einem echten Null-Ergebnis "
    "verwechselt werden."
)


def _time(label: str, value: Any) -> Html:
    """A stored time as the site writes it. ``datetime`` keeps the stored value."""
    stored = str(value)
    return _TIME.render(label=label, stored=stored, time=data_manifest.format_datenstand_timestamp(stored)[0])


def _domain_state(domain: Domain, facts: Mapping[str, Any]) -> Html:
    state = str(facts.get("presentation_state") or "unavailable")
    times: list[str | Html] = []
    if facts.get("acquired_at"):
        times.append(_time(domain.fetched, facts["acquired_at"]))
    if state in {"partial", "unavailable"} and facts.get("attempted_at"):
        times.append(_time("Letzter Versuch", facts["attempted_at"]))
    if facts.get("source_updated_at"):
        times.append(_time("Quellstand", facts["source_updated_at"]))
    else:
        times.append("Kein Quellstand von der Quelle angegeben")
    return _STATE.render(state=STATES.get(state, "Nicht verfügbar"), source=domain.source, times=join(times, " · "))


def _datenstand(manifest: Mapping[str, Any]) -> Html:
    generated_at, domains = manifest.get("generated_at"), manifest.get("domains") or {}
    return section(
        "Datenstand dieser Veröffentlichung",
        [_GENERATED.render(time=_time("Erzeugt", generated_at), rest=_OPTIONAL) if generated_at else _OPTIONAL],
        blocks=[fact_list((domain.title, _domain_state(domain, domains.get(domain.key) or {})) for domain in DOMAINS)],
        anchor="datenstand",
    )


# ---------------------------------------------------------------------------
# Quellen
# ---------------------------------------------------------------------------


class Source(NamedTuple):
    title: str
    text: str
    link: str
    url: str


SOURCES = (
    Source(
        "Bundestag Plenarprotokoll XML",
        "Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung. Tagesordnungspunkte, "
        "Redetext, Redner, Seitenangaben und die Drucksachen, die unter einem Tagesordnungspunkt verlinkt "
        "oder in seinen Überschriftszeilen gedruckt sind, werden aus dem offiziellen XML-Protokoll gelesen. "
        "Bei sieben der 13 Reden der 18. Wahlperiode, die das XML in zwei Teilen druckt, stammt die Seite aus "
        "DIP. Bei sechs Reden zur Geschäftsordnung, die das XML in der Rede davor druckt, stammt sie ebenfalls "
        "aus DIP. Bei 858 Reden, für die das XML keine oder eine falsche Seite druckt, stammt sie aus der "
        "amtlichen PDF des Protokolls.",
        "DIP Plenarprotokoll API",
        "https://search.dip.bundestag.de/api/v1/plenarprotokoll",
    ),
    Source(
        "DIP-API-Datensätze",
        "Vorgangspositionen, parlamentarische Aktivitäten, Dokumentmetadaten und verknüpfte Drucksachen "
        "kommen aus der Bundestag-DIP-API und werden dem passenden Tagesordnungspunkt zugeordnet.",
        "DIP-API-Basis",
        "https://search.dip.bundestag.de/api/v1",
    ),
    Source(
        "Drucksachen und PDFs",
        "Dokumentnummern werden aus den Links und den Überschriftszeilen des Protokolls gelesen und mit "
        "DIP-Positionen abgeglichen. PDF-Links erscheinen, wenn der offizielle Datensatz sie enthält.",
        "DIP-Dokumentensuche",
        "https://dip.bundestag.de",
    ),
    Source(
        "Namentliche Abstimmungen",
        "Abstimmungssummen, Fraktionssummen und einzelne Stimmen kommen von den Bundestag-Seiten zu "
        "namentlichen Abstimmungen und werden der Sitzung über das Datum zugeordnet. Wie eine Abstimmung "
        "ihren Tagesordnungspunkt findet, steht unten unter „Abstimmungspanels“. Führt eine Seite ein "
        "Mitglied unter einem Zusammenschluss, dem es laut den geladenen MdB-Stammdaten an diesem Tag nicht "
        "angehörte, zählt seine Stimme für den Zusammenschluss aus den Stammdaten; das Dossier nennt jede "
        "solche Abstimmung.",
        "Bundestag namentliche Abstimmungen",
        "https://www.bundestag.de/parlament/plenum/abstimmung",
    ),
    Source(
        "abgeordnetenwatch.de",
        "Rednerinnen und Redner werden mit ihrem Profil auf abgeordnetenwatch.de verknüpft — primär über die "
        "Bundestags-Redner-ID (ext_id_bundestagsverwaltung), ersatzweise über Name und Fraktion. Die offenen "
        "Daten stehen unter CC0.",
        "abgeordnetenwatch.de API",
        "https://www.abgeordnetenwatch.de/api",
    ),
    Source(
        "MdB-Stammdaten",
        "Enthält der Datenstand die MdB-Stammdaten des Bundestages, stammen daraus die Mandate und "
        "Zugehörigkeiten der Abgeordneten, ihr Wahlkreis und ihre Landesliste, Geburtsjahr, Geschlecht und Beruf. "
        "Die Personenseiten zeigen sie, das Geschlecht steht nur im Datensatz. Wir berechnen aus der Datei auch "
        "Sitzverteilungen und korrigieren Fraktionszuordnungen bei Abstimmungen.",
        "MdB-Stammdaten beim Bundestag",
        STAMMDATEN_URL,
    ),
)


# ---------------------------------------------------------------------------
# Wie die Seite sie nutzt
# ---------------------------------------------------------------------------


class Rule(NamedTuple):
    """``anchor`` is linked from other pages of the site."""

    title: str
    text: str | Html
    anchor: str | None = None


AGENDA_RULE = Rule(
    "Tagesordnungspunkte",
    "Aus der Tagesordnungspunkt-Struktur des Plenarprotokoll-XML gelesen. Wo die XML eine Debatte unter "
    "einem anderen Tagesordnungspunkt führt, gelten der Aufruf der Sitzungsleitung und das "
    "Inhaltsverzeichnis des Protokolls; jede dieser Stellen ist einzeln geprüft. Die parlamentarische "
    "Gliederung bildet die Themen-Grenze.",
)
RULES = (
    Rule(
        "Was als Rede zählt",
        "Eine Rede ist ein Redebeitrag zu einem Tagesordnungspunkt. Kurzinterventionen, Erwiderungen, "
        "mündliche Erklärungen nach §§ 30 bis 32 der Geschäftsordnung sowie die Fragen und Antworten der "
        "Befragung der Bundesregierung und der Fragestunde zählen nicht als Reden, sondern als eigene "
        "Beiträge (Tabelle „contributions“ der Daten); die Eingangsberichte einer Befragung sind Reden. "
        "Ansprachen des Präsidiums oder von Gästen, etwa bei Gedenkstunden oder zur Eröffnung einer "
        "Wahlperiode, sind keine Reden und zählen für keine Fraktion. Sitzungsleitung zählt nie, auch wenn "
        "das Protokoll sie als eigene Rede druckt; ebenso wenig der Wahlvorschlag einer Fraktion, die Annahme "
        "einer Wahl, die Antwort auf einen Eid und eine Wortmeldung, die nur einen Antrag zur "
        "Geschäftsordnung stellt. Für Zeichenzahlen zählt nur der Text der Rede.",
    ),
    Rule(
        "Meiste Reden",
        "Tagesordnungspunkte nach Anzahl der extrahierten Reden sortiert. Die Balken zeigen Redeanteil und "
        "Textanteil an der gesamten Sitzung. Beiträge, die keine Reden sind, gehen nicht ein.",
    ),
    Rule(
        "Redner und Fraktionen",
        "Aus den Redner-Knoten im XML-Protokoll gelesen. Regierungsrollen werden angezeigt, wenn das XML eine "
        "Rolle statt einer Fraktion liefert.",
    ),
    Rule(
        "Abgeordnetenprofile",
        "Jeder Name verlinkt das passende Profil auf abgeordnetenwatch.de. Zugeordnet wird über die "
        "Bundestags-Redner-ID, ersatzweise über Name und Fraktion; nur eindeutige Treffer werden verlinkt, "
        "mehrdeutige bleiben ohne Link.",
    ),
    Rule(
        "Verknüpfte Dokumente",
        "Kombiniert Drucksachen, die im Protokoll unter einem Tagesordnungspunkt verlinkt oder in seinen "
        "Überschriftszeilen gedruckt sind, mit zugehörigen DIP-Vorgangspositionen der Sitzung.",
    ),
    Rule(
        "Abstimmungspanels",
        "Werden angezeigt, wenn eine namentliche Abstimmung derselben Sitzung dem Tagesordnungspunkt "
        "zugeordnet ist: meist über eine gemeinsame Drucksachennummer, sonst über den Einzelplan, den sie "
        "nennt, über ihren Titel oder den Aufruf der Sitzungsleitung.",
    ),
    Rule(
        "KI-Zusammenfassungen",
        "Sie sind als „KI-generiert · nicht redaktionell geprüft“ markiert und verlinken drei bis fünf "
        "technisch geprüfte Belegstellen. Diese Linkprüfung beweist weder sachliche Richtigkeit noch "
        "Ausgewogenheit oder Vollständigkeit.",
        anchor="ki-zusammenfassungen",
    ),
)

_LINK = Template("target label", '<a href="{target}">{label}</a>')
_SQLITE = Template("published links", "Die normalisierten Entitäten {published}; {links}.")


def coverage_method_text(coverage: sitting_coverage.SittingCoverage) -> str:
    """The Methodik's rule on Sitzungen without a Dossier, with the figures of
    each Wahlperiode where the catalogue is known."""
    rule = (
        "Ein Dossier ist unsere Auswertung einer Sitzung auf Grundlage ihres Plenarprotokolls. Zahlen zu Reden, "
        f"Tagesordnungspunkten und Abstimmungen umfassen {sitting_coverage.ONLY_WITH_DOSSIER}. "
        "Eine Sitzung ohne Dossier zählt nicht als null, sie fehlt."
    )
    periods = coverage.per_wahlperiode(V1_FIRST_WAHLPERIODE)
    if not periods or any(share.total is None for _number, share in periods):
        return f"{rule} Wie viele Sitzungen fehlen, ist für diesen Build nicht bekannt."
    dated = f" vom {coverage.catalog_day}" if coverage.catalog_day else ""
    figures = ", ".join(f"{number}. Wahlperiode {share.ratio()}" for number, share in periods)
    return f"{rule} Laut DIP-Katalog{dated} gibt es ein Dossier für: {figures}."


def _rules(coverage: sitting_coverage.SittingCoverage, database_href: str | None, database_page_href: str | None) -> list[Rule]:
    rules = [AGENDA_RULE, Rule("Nur Sitzungen mit Dossier", coverage_method_text(coverage)), *RULES]
    links = [(database_page_href, "Daten"), (database_href, "SQLite herunterladen")]
    if any(target for target, _ in links):
        rules.append(Rule("SQLite-Graph", _SQLITE.render(
            published="werden als SQLite-Datei veröffentlicht" if database_href else "erscheinen als SQLite-Datei mit der ersten Datenveröffentlichung",
            links=join((_LINK.render(target=href(target), label=label) for target, label in links if target), " · "),
        )))
    return rules


# ---------------------------------------------------------------------------
# Lizenz und Weiterverwendung
# ---------------------------------------------------------------------------

LICENCE_INTRO = (
    "Die Daten dieser Website und jedes Downloads verbinden Quellen mit unterschiedlichen Bedingungen; jede "
    "Schicht behält ihre eigenen:"
)
# Summarises LICENSE-DATA.md by source (ADR 0003 D1).
LICENCE_LAYERS = (
    (
        "DIP und Plenarprotokolle: Sitzungen, Tagesordnungspunkte, Reden und Beiträge, Vorgänge und Drucksachen",
        Template(
            "terms",
            '<a href="{terms}">Nutzungsbedingungen des DIP</a>. Quellenangabe „Deutscher Bundestag/Bundesrat – DIP“; '
            "zitierte Plenarprotokolle als „BT-PlPr.“ mit Nummer, etwa „BT-PlPr. 21/84“.",
        ).render(terms=href(DIP_TERMS_URL)),
    ),
    (
        "Namentliche Abstimmungen: Ergebnisse und Einzelstimmen",
        "Quelle „Deutscher Bundestag“ (Ergebnisse und Namenslisten auf bundestag.de). "
        "Der Ausgang stammt von bundestag.de, sonst aus der in DIP verzeichneten Beschlussfassung, sonst aus unserer Rechnung Ja gegen Nein. "
        "Das Plenarprotokoll nennt Ja, Nein und Enthaltungen. Die Weiterverbreitung der Listen ist ungeklärt.",
    ),
    (
        "MdB-Stammdaten: Mitgliedschaften, Wahlkreis und Landesliste, Geburtsjahr, Geschlecht, Beruf und Stand der Datei",
        Template(
            "stammdaten",
            'Quelle „Deutscher Bundestag – <a href="{stammdaten}">MdB-Stammdaten</a>“. '
            "Der Bundestag nennt die maschinelle Weiterverarbeitung, aber keine Lizenz zur Weiterverbreitung. "
            "Wir berechnen daraus Sitzverteilungen und korrigieren auch Fraktionszuordnungen bei Abstimmungen. "
            "Auf den Personenseiten zeigen wir daraus Geburtsjahr, Beruf, Mandate und Zugehörigkeiten. Beginnt am letzten Tag eines Mandats in "
            "derselben Wahlperiode ein anderes desselben Zusammenschlusses, steht dort der Vortag als Ende.",
        ).render(stammdaten=href(STAMMDATEN_URL)),
    ),
    (
        "abgeordnetenwatch.de: Profil-ID und Profil-Link",
        Template("cc0", '<a href="{cc0}">CC0 1.0</a>; die Quelle wird ohne Pflicht genannt.').render(
            cc0=href("https://creativecommons.org/publicdomain/zero/1.0/deed.de")),
    ),
    (
        "Eigene Auswertungen: Zählungen, Zuordnungen, Politikfelder und Personenregister",
        # The name stays plain text: readers copy the attribution.
        Template(
            "cc_by name",
            '<a href="{cc_by}">CC BY 4.0</a>, Namensnennung „{name}, Adrian Luca Veh“. '
            "Die Bedingungen der verwendeten Quelldaten gelten weiter.",
        ).render(cc_by=href("https://creativecommons.org/licenses/by/4.0/deed.de"), name=ATTRIBUTION_NAME),
    ),
)
LICENCE_CHANGES = (
    "Die Daten sind aufbereitet und verändert: Protokolle und DIP-Datensätze sind in Tabellen zerlegt und Leerraum ist "
    "vereinheitlicht. Nach Nr. 5 der DIP-Nutzungsbedingungen dürfen DIP-Daten "
    "nicht in einem entstellenden Zusammenhang verwendet werden und nicht so, dass Mitglieder des Bundestages, des "
    "Bundesrates, der Bundesregierung oder andere herabgesetzt werden können; diese Bedingung der Quelle gilt für jede "
    "Weiterverwendung."
)
_LICENCE_FILE = Template("linked", "Details: <code>LICENSE-DATA.md</code> liegt jedem Export bei{linked}.")
_LICENCE_LINKED = Template("daten", ' und ist auf der Seite <a href="{daten}">Daten</a> verlinkt')


def _licence(database_href: str | None) -> Html:
    linked = _LICENCE_LINKED.render(daten=href("database.html")) if database_href else ""
    return section(
        "Lizenz und Weiterverwendung",
        [LICENCE_INTRO],
        blocks=[fact_list(LICENCE_LAYERS), prose([LICENCE_CHANGES, _LICENCE_FILE.render(linked=linked)])],
        anchor="lizenz",
    )


# ---------------------------------------------------------------------------
# The two glossaries. Other pages link each term by its anchor.
# ---------------------------------------------------------------------------

VORGANGSTYPEN = (
    "Jede Vorgangsposition einer Sitzung gehört zu einem Vorgang im DIP, und jeder Vorgang hat dort einen "
    "Typ. Das Debattenprofil auf der Puls-Seite zählt je Kalenderwoche jeden Tagesordnungspunkt einmal pro "
    "vorkommendem Vorgangstyp: Wiederholte Vorgangspositionen desselben Typs zählen einmal, mehrere "
    "verschiedene Typen desselben Tagesordnungspunkts jeweils einmal. Die Bezeichnungen folgen der "
    "DIP-Klassifikation; die Erläuterungen fassen zusammen, was jeweils dahintersteht."
)
_VORLAGEN = Template(
    "vorlagen",
    "Wer welche Vorlagen einbringen kann und wie sie beraten werden: "
    '<a href="{vorlagen}">So arbeitet der Bundestag</a>.',
)
BEGRIFFE = (
    "Kurze Erläuterungen zu Dokumenten, Beratungen und Beteiligten. Die Links führen zu den offiziellen "
    "Quellen des Deutschen Bundestages."
)
_BERATUNG = Template(
    "bundestag",
    "Wie der Bundestag Vorlagen berät und abstimmt, mit den Artikeln des Grundgesetzes und den Paragrafen der "
    'Geschäftsordnung: <a href="{bundestag}">So arbeitet der Bundestag</a>.',
)


def _vorgangstypen() -> Html:
    return section(
        "Vorgangstypen im Debattenprofil",
        [VORGANGSTYPEN, _VORLAGEN.render(vorlagen=href("bundestag.html#vorlagen"))],
        blocks=[
            subsection(kind, [entry["lang"]], anchor=render_html.vorgangstyp_anchor(kind))
            for kind, entry in render_html.VORGANGSTYP_GLOSSARY.items()
        ],
        anchor=render_html.VORGANGSTYP_GLOSSARY_ANCHOR,
    )


def _begriffe() -> Html:
    return section(
        "Parlamentarische Begriffe",
        [BEGRIFFE, _BERATUNG.render(bundestag=href("bundestag.html"))],
        blocks=[
            subsection(
                term, [entry["lang"]], anchor=f"parlament-{entry['slug']}",
                link=(
                    entry.get("source_label", "Erläuterung beim Deutschen Bundestag"),
                    href(render_html.source_url(entry["source_url"], "bundestag-dip")),
                ),
            )
            for term, entry in render_html.PARLIAMENTARY_GLOSSARY.items()
        ],
        anchor="parlamentarische-begriffe",
    )


NOT_USED = (
    "Für den aktuellen Prototyp werden keine Nachrichtenartikel, Umfrage-Aggregatoren, Wahlkampfmaterialien, "
    "Social-Media-Posts oder redaktionellen Kommentare als Quellen genutzt. Die aktuellen Seiten zeigen "
    "extrahierte Datensätze und mechanische Kennzahlen; sie treffen keine unbelegten Haltungs-Aussagen."
)

#: The sections in page order: (title, anchor).
CONTENTS = (
    ("Datenstand dieser Veröffentlichung", "datenstand"),
    ("Quellen", "quellen"),
    ("Wie die Seite sie nutzt", "methode"),
    ("Lizenz und Weiterverwendung", "lizenz"),
    ("Vorgangstypen im Debattenprofil", render_html.VORGANGSTYP_GLOSSARY_ANCHOR),
    ("Parlamentarische Begriffe", "parlamentarische-begriffe"),
    ("Was nicht genutzt wird", "nicht-genutzt"),
)


def page(
    *,
    newest: shell.Sitting | None = None,
    database_href: str | None = None,
    database_page_href: str | None = None,
    publication_manifest: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> Html:
    """``newest`` is the newest Sitzung in the store, ``coverage`` its
    ``build_sitting_coverage``; ``publication_manifest`` is ``data/features.json``."""
    return shell.page(
        title="open-parlament · Quellen und Methode",
        heading="Quellen und Methode",
        stand=shell.stand_line(newest),
        body=join((
            lead(_LEAD.render(product=PRODUCT)),
            contents((title, href(f"#{anchor}")) for title, anchor in CONTENTS),
            _datenstand(publication_manifest or {}),
            section("Quellen", [], blocks=[subsection(item.title, [item.text], link=(item.link, href(item.url))) for item in SOURCES], anchor="quellen"),
            section(
                "Wie die Seite sie nutzt", [],
                blocks=[subsection(rule.title, [rule.text], anchor=rule.anchor) for rule in _rules(coverage, database_href, database_page_href)],
                anchor="methode",
            ),
            _licence(database_href),
            _vorgangstypen(),
            _begriffe(),
            section("Was nicht genutzt wird", [NOT_USED], anchor="nicht-genutzt"),
        )),
        data_note=DATA_NOTE,
        active="sources",
    )
