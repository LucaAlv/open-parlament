"""Helpers several pages share. A helper moves here from ``build_site`` or
``render_html`` with the first page that needs it on both sides
(docs/plans/render-layer-and-order.md L1)."""
from __future__ import annotations

import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from render_html import format_date

from .markup import Html, Template, href

# The attribution name LICENSE-DATA.md uses; PRODUCT.md has not settled the product name.
ATTRIBUTION_NAME = "open-parlament"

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


def day_html(day: str) -> str:
    """An ISO day as a German date in its <time>."""
    return f'<time datetime="{day}">{format_date(day)}</time>'


def dossier_path(number: str) -> str:
    """The Dossier of a Sitzung, seen from a page at the root of the site."""
    return f"protocols/plenarprotokoll-{slugify_document_number(number)}.html"


def vote_slug(vote_id: str) -> str:
    """A vote's id for an address or an anchor. Every character outside
    ``[A-Za-z0-9-]`` (also ``_``) becomes ``_`` plus its code point in hex and
    ``_``, so no two ids share one and none leaves its folder. The Bundestag's
    ids are numbers and stay as they are."""
    return re.sub(r"[^A-Za-z0-9-]", lambda match: f"_{ord(match.group()):x}_", vote_id)


def vote_path(vote_id: str) -> str:
    """The page of a vote, seen from the root of the site (docs/stable-ids.md)."""
    return f"votes/abstimmung-{vote_slug(vote_id)}.html"


def resolve_today(value: date | datetime | None = None, *, environ: dict[str, str] | None = None) -> date:
    """The build date: an explicit value, else SOURCE_DATE_EPOCH (UTC), else today."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    env = os.environ if environ is None else environ
    epoch = env.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            return datetime.fromtimestamp(int(epoch), tz=timezone.utc).date()
        except (ValueError, OverflowError, OSError) as exc:
            raise ValueError(f"SOURCE_DATE_EPOCH must be an integer Unix timestamp, got {epoch!r}") from exc
    return date.today()


def entry_protocol(entry: dict[str, Any]) -> dict[str, Any]:
    """The DIP protocol record inside a built dossier entry, or {}."""
    return ((entry.get("report") or {}).get("protocol")) or {}


def dossier_href(entry: dict[str, Any]) -> str:
    return f"protocols/{Path(entry['page_path']).name}"


# Return the first of the given values that is non-empty after stripping.
def first_value(*values: Any) -> str:
    for value in values:
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def bill_slug(vorgang_id: str) -> str:
    """File name of a Gesetz page without its suffix: "bill-315678"."""
    return f"bill-{slugify_document_number(vorgang_id)}"
