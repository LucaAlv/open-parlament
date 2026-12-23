"""impressum.html (ADR 0003 D4): who runs the site and how to reach them."""
from __future__ import annotations

from .. import shell
from ..common import Operator, operator_address, operator_link, operator_value
from ..components.lists import prose, section
from ..markup import Html, Template, href, join

_EMAIL = Template("email", "E-Mail: {email}")
_RESPONSIBLE = Template("name", "{name}, Anschrift wie oben.")
_SOURCES = Template(
    "licence",
    "Die Daten stammen aus öffentlichen Quellen des Deutschen Bundestages, vor allem aus dem "
    "Dokumentations- und Informationssystem für Parlamentsmaterialien (Quelle: „Deutscher "
    "Bundestag/Bundesrat – DIP“). Welche Bedingungen für welche Daten gelten, steht unter "
    '<a href="{licence}">Quellen und Methode</a>.',
)


def page(operator: Operator) -> Html:
    return shell.page(
        title="open-parlament · Impressum",
        heading="Impressum",
        body=join((
            prose(["Anbieterkennzeichnung dieser Website."]),
            # A no-break space after each "§" keeps the sign on the line of its number.
            section("Angaben gemäß §\u00a05 DDG und §\u00a018 Abs. 1 MStV", prose([
                operator_address(operator),
                _EMAIL.render(email=operator_link(operator, "email", mailto=True)),
            ])),
            section("Verantwortlich für den Inhalt nach §\u00a018 Abs. 2 MStV", prose([
                _RESPONSIBLE.render(name=operator_value(operator, "name")),
            ])),
            section("Fehler melden und Kontakt", prose([
                "Fehler in den Daten und auf der Website werden öffentlich über GitHub Issues gemeldet. "
                "Die E-Mail-Adresse oben ist nur für Anliegen gedacht, die nicht öffentlich sein sollen: "
                "Datenschutzanfragen, Berichtigungs- oder Löschwünsche betroffener Personen, Presseanfragen "
                "und Sicherheitshinweise.",
            ])),
            section("Quellen", prose([_SOURCES.render(licence=href("sources.html#lizenz"))])),
        )),
        active="impressum",
    )
