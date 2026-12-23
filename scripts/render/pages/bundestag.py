"""bundestag.html: "So arbeitet der Bundestag".

Static prose: who brings in Vorlagen, when the Bundestag sits, how it votes, the
freies Mandat and the way from Gesetzentwurf to Gesetz. Every statement cites the
Grundgesetz or the Geschäftsordnung (GOBT), checked against the official texts on
2026-10-30; nothing here is derived from the data."""
from __future__ import annotations

from typing import NamedTuple

import render_html

from .. import shell
from ..common import PRODUCT
from ..components.lists import contents, lead, section
from ..components.provenance import Reference
from ..markup import Html, Template, href, join

GOBT_URL = "https://www.bundestag.de/parlament/aufgaben/rechtsgrundlagen/go_btg"

LEAD = (
    "Die Regeln hinter den Sitzungen, Reden und Abstimmungen auf dieser Website, aus dem Grundgesetz und der "
    "Geschäftsordnung des Deutschen Bundestages (GOBT). Jeder Abschnitt nennt seine Rechtsgrundlage."
)
DATA_NOTE = (
    "Grundgesetz nach gesetze-im-internet.de, Geschäftsordnung nach bundestag.de, beide abgerufen am 30.10.2026."
)

_VORLAGEN = Template(
    "glossary",
    "Eine Vorlage aus der Mitte des Bundestages, etwa ein Gesetzentwurf oder ein Antrag, muss von "
    "einer Fraktion oder von fünf Prozent der Mitglieder des Bundestages unterzeichnet sein. Welche "
    "Vorlagen auf die Tagesordnung kommen können, zählt die Geschäftsordnung auf: unter anderem "
    "Gesetzentwürfe, Anträge, Unterrichtungen und Große Anfragen. Was die Vorgangstypen im DIP "
    'bedeuten, erklärt das <a href="{glossary}">Glossar der Vorgangstypen</a>.',
)
_NAMENTLICH = Template(
    "product votes",
    "Eine namentliche Abstimmung findet statt, wenn eine Fraktion oder fünf Prozent der anwesenden "
    "Mitglieder sie bis zum Beginn der Sitzung verlangen. Jedes Mitglied gibt dann eine "
    "Abstimmungskarte mit seinem Namen ab. Nur bei ihr ist festgehalten, wie jedes einzelne Mitglied "
    "gestimmt hat; {product} zeigt Einzelstimmen deshalb nur für "
    '<a href="{votes}">namentliche Abstimmungen</a>.',
)

_MANDAT = Template(
    "product",
    "Die Abgeordneten sind „Vertreter des ganzen Volkes, an Aufträge und Weisungen nicht gebunden "
    "und nur ihrem Gewissen unterworfen“. Eine Stimme gegen das Mehrheitsvotum des eigenen "
    "Zusammenschlusses verstößt gegen keine Regel. {product} nennt sie Abweichung und zählt sie, "
    "ohne sie zu bewerten.",
)


def _gg(article: str, label: str) -> Reference:
    """One article of the Grundgesetz on gesetze-im-internet.de."""
    return Reference(label, href(render_html.source_url(f"https://www.gesetze-im-internet.de/gg/art_{article}.html", "gesetze-im-internet")))


def _gobt(label: str) -> Reference:
    """The Geschäftsordnung des Deutschen Bundestages on bundestag.de."""
    return Reference(label, href(render_html.source_url(GOBT_URL, "bundestag-dip")))


class Section(NamedTuple):
    """``anchor`` is linked from other pages of the site."""

    anchor: str
    title: str
    paragraphs: tuple[str | Html, ...]
    basis: tuple[Reference, ...]


SECTIONS = (
    Section(
        "vorlagen",
        "Wer Vorlagen einbringt",
        (
            "Gesetzentwürfe bringen die Bundesregierung, der Bundesrat oder Abgeordnete „aus der Mitte des "
            "Bundestages“ ein. Vorlagen der Bundesregierung gehen zuerst an den Bundesrat, der dazu Stellung "
            "nehmen kann.",
            _VORLAGEN.render(glossary=href(f"sources.html#{render_html.VORGANGSTYP_GLOSSARY_ANCHOR}")),
        ),
        (_gg("76", "Art. 76 Abs. 1 und 2 GG"), _gobt("§§ 75, 76 Abs. 1 GOBT")),
    ),
    Section(
        "sitzungen",
        "Wann der Bundestag tagt",
        (
            "Der Bundestag bestimmt selbst, wann seine Sitzungen schließen und wieder beginnen. In welchen "
            "Wochen er sitzt, legt der Sitzungskalender fest; über diesen Arbeitsplan verständigen sich die "
            "Fraktionen im Ältestenrat, und dort werden auch Termin und Tagesordnung jeder Sitzung "
            "vereinbart.",
            "Verlangen ein Drittel der Mitglieder, der Bundespräsident oder der Bundeskanzler eine Sitzung, "
            "muss die Präsidentin oder der Präsident des Bundestages sie einberufen. Eine solche Sondersitzung "
            "kann außerhalb jeder Sitzungswoche liegen.",
        ),
        (_gg("39", "Art. 39 Abs. 3 GG"), _gobt("§ 6 Abs. 2, §§ 20, 21 Abs. 2 GOBT")),
    ),
    Section(
        "abstimmen",
        "Wie abgestimmt wird",
        (
            "Abgestimmt wird durch Handzeichen oder durch Aufstehen oder Sitzenbleiben, die "
            "Schlussabstimmung über einen Gesetzentwurf immer durch Aufstehen oder Sitzenbleiben. Ist sich der "
            "Sitzungsvorstand über das Ergebnis auch nach der Gegenprobe nicht einig, werden die Stimmen "
            "gezählt, auf seine Anordnung im sogenannten Hammelsprung: Alle verlassen den Saal und kommen "
            "durch die Tür „Ja“, „Nein“ oder „Enthaltung“ zurück.",
            _NAMENTLICH.render(product=PRODUCT, votes=href("votes/index.html")),
            "Beschlossen ist, wofür die Mehrheit der abgegebenen Stimmen stimmt, soweit das Grundgesetz "
            "nichts anderes bestimmt. Stimmengleichheit verneint die Frage, Enthaltungen zählen für die "
            "Mehrheit nicht mit. Manche Beschlüsse brauchen mehr: Eine Änderung des Grundgesetzes etwa "
            "braucht zwei Drittel der Mitglieder des Bundestages und zwei Drittel der Stimmen des "
            "Bundesrates.",
        ),
        (_gg("42", "Art. 42 Abs. 2 GG"), _gg("79", "Art. 79 Abs. 2 GG"), _gobt("§§ 48, 51, 52 GOBT")),
    ),
    Section(
        "mandat",
        "Freies Mandat",
        (_MANDAT.render(product=PRODUCT),),
        (_gg("38", "Art. 38 Abs. 1 Satz 2 GG"),),
    ),
    Section(
        "gesetzgebung",
        "Vom Gesetzentwurf zum Gesetz",
        (
            "Gesetzentwürfe berät der Bundestag in drei Beratungen, die meisten anderen Vorlagen in einer. "
            "Nach der ersten Beratung wird ein Gesetzentwurf in der Regel an einen Ausschuss überwiesen; "
            "dessen Beschlussempfehlung und Bericht sind die Grundlage der zweiten Beratung. Nach der dritten "
            "Beratung folgt die Schlussabstimmung.",
            "Den Gesetzesbeschluss leitet die Präsidentin oder der Präsident des Bundestages dem Bundesrat "
            "zu. Der Bundesrat kann den Vermittlungsausschuss anrufen. Braucht das Gesetz seine Zustimmung, "
            "muss er zustimmen; sonst kann er Einspruch einlegen, den der Bundestag zurückweisen kann. Ein "
            "zustande gekommenes Gesetz fertigt der Bundespräsident nach Gegenzeichnung aus und verkündet es "
            "im Bundesgesetzblatt.",
        ),
        (_gobt("§§ 78, 80, 81, 84, 86 GOBT"), _gg("77", "Art. 77 GG"), _gg("78", "Art. 78 GG"), _gg("82", "Art. 82 Abs. 1 GG")),
    ),
)


def page() -> Html:
    return shell.page(
        title="open-parlament · So arbeitet der Bundestag",
        heading="So arbeitet der Bundestag",
        body=join((
            lead(LEAD),
            contents((item.title, href(f"#{item.anchor}")) for item in SECTIONS),
            *(section(item.title, item.paragraphs, basis=item.basis, anchor=item.anchor) for item in SECTIONS),
        )),
        data_note=DATA_NOTE,
        active="bundestag",
    )
