"""``dev/komponenten.html``: every component in every state, on invented data.

The owner judges the look here and ``tests/komponenten_browser_check.js`` runs
against it. Only a build with the dev view writes it, and the publication check
refuses it (``data-dev-view``). No name, number or link in it is real.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from . import shell
from .common import fraktion_slug
from .components.charts import FULL, SHORT, SHORT_THIN, THIN, Axis, Line, Panel, Point, chart_key, panels
from .components.controls import button, button_row, search_field, select_field, text_field
from .components.lists import (
    Bullets, GroupCount, Row, contents, fact_list, figures, folded_group, fraktion_name, group_counts, lead, official_title, outcome_word, period_heading, prose, result_count, rows, section, share_line, subsection,
    tag_list, tally,
)
from .components.sitting import Ranked, item, papers, ranking
from .components.speech import Contribution, SpeakerRow, speakers, speech
from .components.provenance import Part, Reference, beleg, gap, origin_line, reference_slip, slip, source_line
from .components.tables import Column, TableRow, data_table
from .components.votes import KINDS, Counts, Group, Member, cast, list_key, strip, wall
from .markup import Html, Template, href, join

PATH = Path("dev") / "komponenten.html"

_SECTION = Template("anchor heading parts", '<section id="{anchor}"><h2>{heading}</h2>{parts}</section>')
_PROFILE = Template("target", '<a href="{target}">Beispielprofil</a>')
_EXAMPLE = Template("heading body", '<div class="example"><h3>{heading}</h3>{body}</div>')

SOURCE = Reference("Beispiel, Abstimmung 1", href("#abstimmung"))
SITTING = Reference("Beispiel, Plenarprotokoll 99/12, S. 1 A", href("#abstimmung"))
NEXT_PAGE = Reference("Beispiel, Plenarprotokoll 99/12, S. 2 B", href("#abstimmung"))
INCOMPLETE = gap("Einzelstimmen unvollständig", "Beispiel: Die Quelle nennt nicht zu jeder Stimme ein Mitglied.")

#: As long as the longest official title measured in the store.
LONGEST = 1114
_SENTENCE = (
    "Beispieltitel zu dem Antrag der Beispielfraktion und dem Entwurf eines Asylverfahrensbeschleunigungsgesetzes "
    "sowie zur Änderung des Rindfleischetikettierungsüberwachungsaufgabenübertragungsgesetzes und weiterer Vorschriften, "
)
LONG_TITLE = (_SENTENCE * (LONGEST // len(_SENTENCE) + 1))[: LONGEST - 1] + "."


def group(name: str, *numbers: int, printed: Counts | None = None) -> Group:
    """A Fraktion's row with a numbered, invented member for every vote."""
    counts = Counts(*numbers)
    members = [Member(f"Mitglied {number} ({KINDS[kind][1]})", kind) for kind, count in counts._asdict().items() for number in range(1, count + 1)]
    return Group(name, counts, members, printed=printed)


def example_wall(groups: list[Group], direction: str) -> Html:
    total = Counts(*(sum(column) for column in zip(*(item.counts for item in groups))))
    return wall(origin=SOURCE, total=total, groups=groups, direction=direction, if_incomplete=INCOMPLETE)


def _section(anchor: str, heading: str, examples: Iterable[tuple[str, Html]]) -> Html:
    return _SECTION.render(anchor=anchor, heading=heading, parts=join(_EXAMPLE.render(heading=title, body=body) for title, body in examples))


def _provenance() -> Html:
    return _section("herkunft", "Herkunft", (
        ("Zwei Quellen auf einem Blatt", source_line(slip(
            Part(SITTING, fact_list([("Funktion", "Beispielamt"), ("Wahlperioden", "98, 99")])),
            Part(Reference("Beispiel, Profil"), fact_list([("Wahlkreis", "Beispielstadt")])),
        ))),
        ("Wörtlicher Satz", slip(Part(SITTING, prose([
            "Beispielsatz: Der Ausschuss empfiehlt, den Antrag abzulehnen. Dieser Absatz zeigt die Breite, bei der eine Zeile endet, und ist deshalb etwas länger als nötig.",
            "Ein zweiter Absatz.",
        ])))),
        ("Herkunftszeile mit eigenem Namen", origin_line(SITTING, label="Quelle dieses Satzes")),
        ("Beleg in einer Liste", beleg("Beleg: Beispiel, Plenarprotokoll 99/12", reference_slip(SITTING))),
        ("Beleg mit eigener Adresse", beleg("Frage · Beispielperson · S. 2 B", slip(Part(NEXT_PAGE, prose(["Beispielfrage."]))), anchor="beispielbeitrag")),
        ("Lücke mit eigener Adresse", gap("Beispielprotokoll unvollständig", "Beispiel: Der Datei fehlt der Schluss.", anchor="beispielluecke", body=prose(["Was fehlt: ein Beispielpunkt."]))),
        ("Lücke", gap("Keine in dieser Woche", "Beispiel: In der erfassten Woche gab es keine namentliche Abstimmung.")),
        ("Lücke mit Rückweg", gap("Keine Treffer", "Beispiel: Kein Eintrag passt zu diesem Filter.", way_back=("Filter aufheben", href("#filter")))),
    ))


def _votes() -> Html:
    refiled = [
        group("CDU/CSU", 0, 196, 2, 10),
        group("AfD", 148, 0, 0, 4),
        group("SPD", 3, 110, 1, 6),
        group("fraktionslos", 0, 3, 0, 0, printed=Counts(0, 2, 0, 0)),
        group("Gruppe BSW", 0, 0, 0, 0, printed=Counts(0, 1, 0, 0)),
    ]
    incomplete = [group("SPD", 120, 0, 0, 0), group("FDP", 80, 4, 1, 3)]
    incomplete[1] = incomplete[1]._replace(members=incomplete[1].members[:-1])
    largest = [
        group("SPD", 198, 0, 1, 7), group("CDU/CSU", 0, 181, 3, 13), group("BÜNDNIS 90/DIE GRÜNEN", 112, 1, 0, 5), group("FDP", 84, 2, 1, 5),
        group("AfD", 0, 74, 0, 4), group("Gruppe Die Linke", 0, 22, 4, 2), group("Gruppe BSW", 0, 8, 1, 1), group("fraktionslos", 1, 5, 0, 1),
    ]
    return _section("abstimmung", "Abstimmung", (
        ("Schlüssel über einer Liste", list_key()),
        ("Streifen", strip(Counts(382, 214, 3, 35), direction="direct")),
        ("Streifen, Ja gegen den Antrag", strip(Counts(402, 180, 12, 36), direction="inverted")),
        ("Streifen, einstimmig", strip(Counts(598, 0, 0, 32), direction="direct")),
        ("Streifen, eine Enthaltung unter 736", strip(Counts(400, 335, 1, 0), direction="direct")),
        ("736 Mitglieder", example_wall(largest, "direct")),
        ("Ja gegen den Antrag, mit umgebuchten Stimmen", example_wall(refiled, "inverted")),
        ("Einzelstimmen unvollständig", example_wall(incomplete, "direct")),
    ))


def _lists() -> Html:
    details = join((outcome_word("Antrag: Abgelehnt"), tag_list("Politikfelder", ["Verkehr", "Umwelt"])))
    return _section("listen", "Listen", (
        ("Trefferzahl", result_count(1234, "Abstimmung", "Abstimmungen")),
        ("Trefferzahl je Liste", group_counts([GroupCount("Abgeordnete", 120), GroupCount("Frühere Abgeordnete", 1234, href("#listen"))])),
        ("Zeilen nach Zeitraum", join((
            period_heading("November 2026"),
            rows([
                Row("2026-11-13", "Beispielantrag zur Verkehrspolitik", href("#abstimmung"), details=strip(Counts(382, 214, 3, 35), direction="direct")),
                Row("2026-11-12", "Beispielantrag ohne eigene Seite", details=details),
                Row("2026-11-11", LONG_TITLE, href("#abstimmung"), details=strip(Counts(402, 180, 12, 36), direction="inverted")),
            ]),
        ))),
        ("Zahlen am Seitenanfang", figures([("Reden", 1234, href("#listen")), ("Fraktionen", 5, None)])),
        ("Gruppen zum Aufklappen", join(
            folded_group(f"{number}. Wahlperiode · 2 Stimmen abgegeben", rows([
                Row("2026-11-13", "Beispielabstimmung", href("#abstimmung"), mark=cast(first)), Row("2026-11-12", LONG_TITLE, href("#abstimmung"), mark=cast(second, inverted=True)),
            ], level=4), is_open=number == 99) for number, first, second in ((99, "yes", "no"), (98, "abstain", "absent"))
        )),
        ("Anmerkung zum Aufklappen", folded_group("1 ausgeschlossene Beispielsitzung", lead("Warum sie fehlt."), quiet=True)),
        ("Langer Titel auf der eigenen Seite", official_title(LONG_TITLE[:200], clamp=False)),
        ("Fraktionen", fact_list([("Im Text", fraktion_name("SPD")), ("Groß", fraktion_name("BÜNDNIS 90/DIE GRÜNEN", large=True)), ("Ohne Farbe", fraktion_name("fraktionslos"))])),
        ("Reden, ein Strich je Rede", join(tally(name, count, "Rede", "Reden") for name, count in (
            ("CDU/CSU", 23), ("AfD", 17), ("SPD", 12), ("BÜNDNIS 90/DIE GRÜNEN", 9), ("Die Linke", 1), ("FDP", 0),
        ))),
        ("Reden, ein Strich je zehn", join(tally(name, count, "Rede", "Reden", scale=10) for name, count in (("CDU/CSU", 1230), ("AfD", 871)))),
        ("Anteile", join((
            share_line("Tagesordnungspunkt 5", 12, 48, "12 von 48 Reden"),
            share_line("SPD", 12, 62, "12 von 62 Reden", fraktion=True),
            share_line("Die Linke", 0, 62, "0 von 62 Reden", fraktion=True),
        ))),
    ))


def _sitting() -> Html:
    words = ["Beispielrede: Dieser Absatz zeigt, wie der Text einer Rede auf dem Blatt steht, und ist deshalb etwas länger als nötig, damit eine Zeile umbricht.", "Ein zweiter Absatz."]
    return _section("sitzung", "Sitzung", (
        ("Rangfolge", ranking([
            Ranked("Beispielpunkt 5", "Beispielantrag zur Verkehrspolitik", "Beratung eines Beispielantrags", href("#beispielpunkt"), 12, "12 von 48 Reden, 25 %"),
            Ranked("Beispielpunkt 6", LONG_TITLE, "", href("#beispielpunkt-6"), 1, "1 von 48 Reden, 2 %"),
        ], of=48)),
        ("Redeliste", speakers([
            SpeakerRow("Beispielperson 1", "BÜNDNIS 90/DIE GRÜNEN", "S. 1 A", href("#beispielrede"), "BÜNDNIS 90/DIE GRÜNEN"),
            SpeakerRow("Beispielperson 2", "Ansprache", "S. 2 B", href("#beispielansprache"), None),
        ])),
        ("Rede", speech(
            "beispielrede", "Beispielperson 1", ["BÜNDNIS 90/DIE GRÜNEN", "S. 1 A", "mit Kurzintervention"], words, origin=SITTING, fraktion="BÜNDNIS 90/DIE GRÜNEN",
            contributions=[Contribution("beispielintervention", "Kurzintervention", "Beispielperson 3", SITTING, ["Ein Beispielsatz dazu."], href("#sitzung"))],
            after=_PROFILE.render(target=href("#sitzung")),
        )),
        ("Ansprache", speech("beispielansprache", "Beispielperson 2", ["Ansprache", "S. 2 B"], words, origin=NEXT_PAGE, fraktion=None, kind="Ansprache", role="Beispielamt")),
        ("Drucksachen", papers([(f"99/{number}", href("#sitzung") if number % 3 else None) for number in range(12340, 12361)] + [("BR-Drs. 256/1/26", href("#sitzung"))])),
        ("Tagesordnungspunkt", item("Beispielpunkt 5", lead("Beratung eines Beispielantrags."), anchor="beispielpunkt")
            + item("Beispielpunkt 6", lead("Ein zweiter Beispielpunkt."), anchor="beispielpunkt-6")),
    ))


def _text() -> Html:
    return _section("text", "Textseite", (
        ("Einleitung und Inhalt", lead("Worum es auf der Beispielseite geht.") + contents([("Beispielabschnitt", href("#beispielabschnitt")), ("Listen", href("#listen"))])),
        ("Abschnitt mit Aufzählung und Rechtsgrundlage", section(
            "Beispielabschnitt",
            ["Ein Absatz des Beispieltextes, der auf eine Aufzählung führt:", Bullets(["ein Beispielpunkt", "noch ein Beispielpunkt"]), "Ein Absatz danach."],
            basis=[Reference("Art. 1 Beispielgesetz", href("#text")), Reference("§§ 2, 3 Beispielordnung", href("#text")), Reference("§ 4 Beispielordnung")],
            anchor="beispielabschnitt",
        )),
        ("Abschnitt mit Unterabschnitten", section(
            "Beispielbegriffe",
            ["Ein Absatz, der für alle Begriffe gilt."],
            blocks=[
                subsection("Beispielbegriff", ["Was der erste Begriff bedeutet."], link=("Quelle des Beispielbegriffs", href("#text"))),
                subsection("Noch ein Begriff", ["Was der zweite Begriff bedeutet."]),
            ],
        )),
    ))


def _tables() -> Html:
    return _section("tabellen", "Tabellen", (
        ("Auf der Seite", data_table("Reden je Fraktion (Beispieldaten)", [Column("Fraktion"), Column("Reden", numeric=True), Column("Beiträge", numeric=True)], [
            (fraktion_name("CDU/CSU"), 1230, 88), (fraktion_name("SPD"), 871, 0), (fraktion_name("fraktionslos"), 4, 1),
        ])),
        ("Fraktion auf dem Handy unter dem Namen", data_table("Personen (Beispieldaten)", [Column("Name"), Column("Fraktion", spare=True), Column("Reden", numeric=True)], [
            TableRow(("Beispielperson 1", fraktion_name("SPD"), 12), {"data-party": "SPD"}), ("Beispielperson 2", fraktion_name("fraktionslos"), 3),
        ])),
        ("Breit, rollt im eigenen Bereich", data_table("Abstimmungen (Beispieldaten)", [
            Column("Titel"), Column("Ergebnis"), Column("Ja", numeric=True), Column("Nein", numeric=True), Column("Enthaltungen", numeric=True), Column("Nicht abgegeben", numeric=True),
        ], [
            (official_title("Beispielantrag zur Verkehrspolitik", clamp=True), "Angenommen", 382, 214, 3, 35),
            (official_title(LONG_TITLE, clamp=True), "Abgelehnt", 180, 402, 12, 36),
        ], wide=True)),
        ("Auf einem Blatt", slip(Part(SOURCE, data_table("Stimmen (Beispieldaten)", [Column("Fraktion"), Column("Ja", numeric=True)], [("SPD", 120), ("FDP", 80)])))),
    ))


def _charts() -> Html:
    periods = [f"{year} (WP {wahlperiode})" for wahlperiode, year in ((98, 2091), (98, 2092), (98, 2093), (99, 2093), (99, 2094), (99, 2095))]
    marks = (FULL, THIN, SHORT_THIN, SHORT, FULL, FULL)

    def line(*values: float | None) -> Line:
        points = [None if value is None else Point(value, mark) for value, mark in zip(values, marks, strict=True)]
        return Line(points, [pair for pair in ((0, 1), (4, 5)) if all(points[index] is not None for index in pair)])

    series = {"CDU/CSU": line(8, 9.5, 7, 14, 11, 12.4), "BÜNDNIS 90/DIE GRÜNEN": line(9, 11, 8.5, 3, 12, 10.8), "FDP": line(7.5, 8, 9.5, None, None, None)}
    chart = panels(Axis(periods, [(0, "2091"), (3, "2093")], (0, 5, 10, 15)), (
        Panel(
            title=name, line=own, ghosts=[other for key, other in series.items() if key != name], latest=latest,
            readings=["keine Rede" if point is None else f"{point.value} %".replace(".", ",") for point in own.points],
            label=f"Liniendiagramm mit Beispieldaten: {name}.", colour=f"f-{fraktion_slug(name)}",
        )
        for (name, own), latest in zip(series.items(), (("12,4 %", "2095"), ("10,8 %", "2095"), ("8 %", "2092")), strict=True)))
    return _section("diagramme", "Diagramme", (
        ("Kleine Vielfache", chart_key([(FULL, "Jahr"), (THIN, "Jahr mit Lücken"), (SHORT, "Jahr mit wenigen Sitzungen"), (SHORT_THIN, "Jahr mit wenigen Sitzungen und Lücken"), ("ghost", "die übrigen Fraktionen")]) + chart),
    ))


def _controls() -> Html:
    return _section("filter", "Bedienung", (
        ("Auswahl aus bis zu sechs", button_row("Ergebnis", [
            button("Alle", pressed=True), button("Angenommen", pressed=False), button("Abgelehnt", pressed=False), button("Ohne Ergebnis", pressed=False, disabled=True),
        ])),
        ("Auswahl aus sieben oder mehr", select_field("Politikfeld", "politikfeld", [("", "Alle"), *((f"feld-{number}", f"Beispielfeld {number}") for number in range(1, 8))])),
        ("Textfeld", text_field("Name", "name")),
        ("Suche", search_field("Nach Name suchen", "suche")),
        ("Hauptaktion und gesperrt", join((button("Beispieldaten laden", primary=True), button("Nicht verfügbar", disabled=True)), " ")),
    ))


def page() -> Html:
    return shell.page(
        title="open-parlament · Komponenten",
        heading="Komponenten",
        body=join((
            prose(["Beispieldaten. Keine Zahl, kein Name und kein Titel auf dieser Seite ist echt."]),
            _provenance(), _votes(), _lists(), _sitting(), _text(), _tables(), _charts(), _controls(),
        )),
        data_note="Beispieldaten für die Entwicklung.",
        depth=1,
        back=("Beispiel für einen Rückweg", "index.html"),
        stand=shell.stand_line(shell.Sitting("99/12", "2026-11-13")),
        gap=gap("Nicht aktuell", "Beispiel für einen überfälligen Stand.", thin=True),
        dev=True,
    )


def write(output_dir: Path) -> None:
    path = output_dir / PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page(), encoding="utf-8")
