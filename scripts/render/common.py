"""Helpers several pages share. A helper moves here from ``build_site`` or
``render_html`` with the first page that needs it on both sides
(docs/plans/render-layer-and-order.md L1)."""
from __future__ import annotations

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
