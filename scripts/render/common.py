"""Helpers several pages share. A helper moves here from ``build_site`` or
``render_html`` with the first page that needs it on both sides
(docs/plans/render-layer-and-order.md L1)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from render_html import format_date
from stable_ids import parse_wahlperiode

from .markup import Html, Template, href

#: The product's name in a sentence. It never breaks at its hyphen (DESIGN.md Header).
PRODUCT = Template("", '<span class="product">open-parlament</span>').render()

#: Name as a ``parties`` row carries it (``derive.zusammenschluss``) -> the slug
#: of its colour. A Gruppe takes the colour of its party (DESIGN.md Colors).
FRAKTION_SLUGS = {
    "CDU/CSU": "cdu",
    "AfD": "afd",
    "SPD": "spd",
    "BÜNDNIS 90/DIE GRÜNEN": "gruene",
    "Die Linke": "linke",
    "Gruppe Die Linke": "linke",
    "FDP": "fdp",
    "BSW": "bsw",
    "Gruppe BSW": "bsw",
}


def fraktion_slug(name: str) -> str:
    """The slug behind the class ``f-<slug>``; ``none`` for fraktionslos, roles
    and every name the map does not hold."""
    return FRAKTION_SLUGS.get(name, "none")


# ---------------------------------------------------------------------------
# The operator of the site (ADR 0003 D4)
#
# Name, address, e-mail and hosting come from a local file outside git
# (--operator-file, build_site.load_operator), never from the repository. A
# value the file does not give renders as a marked placeholder, so a build
# without it is visible: scripts/deploy_site.py refuses a page that carries
# data-operator-missing.
# ---------------------------------------------------------------------------

#: The values as ``load_operator`` returns them, None without an operator file.
Operator = Mapping[str, str] | None

_MISSING = Template("field", '<span data-operator-missing="{field}">Angabe folgt.</span>')
_OPERATOR_LINK = Template("target label", '<a href="{target}">{label}</a>')
_ADDRESS = Template("name street postal_code city", "{name}<br>{street}<br>{postal_code} {city}")


def operator_value(operator: Operator, field: str) -> str | Html:
    """The value as text, or its placeholder."""
    value = (operator or {}).get(field)
    return _MISSING.render(field=field) if value is None else value


def operator_link(operator: Operator, field: str, *, label: str | None = None, mailto: bool = False) -> str | Html:
    value = (operator or {}).get(field)
    if value is None:
        return operator_value(operator, field)
    return _OPERATOR_LINK.render(target=href(f"mailto:{value}" if mailto else value), label=label or value)


def operator_address(operator: Operator) -> Html:
    return _ADDRESS.render(**{field: operator_value(operator, field) for field in ("name", "street", "postal_code", "city")})


# Turn "21/84" into "21-84" so it can be used inside a file name.
def slugify_document_number(document_number: str) -> str:
    value = document_number.strip().replace("/", "-")
    value = re.sub(r"[^a-zA-Z0-9_.-]+", "-", value)
    return value.strip("-").lower()


def protocol_wahlperiode(document_number: Any) -> str:
    """"21/94" -> "21"; "unbekannt" for a number that names no Wahlperiode."""
    wahlperiode = parse_wahlperiode(document_number)
    return "unbekannt" if wahlperiode is None else str(wahlperiode)


def day_html(day: str) -> str:
    """An ISO day as a German date in its <time>."""
    return f'<time datetime="{day}">{format_date(day)}</time>'


def dossier_path(number: str) -> str:
    """The Dossier of a Sitzung, seen from a page at the root of the site."""
    return f"protocols/plenarprotokoll-{slugify_document_number(number)}.html"
