"""analysen/index.html: the analyses over time, one entry each."""
from __future__ import annotations

from .. import shell
from ..components.lists import lead
from ..markup import Html, Template, href, join
from . import politikfelder

_ENTRY = Template("target title text", '<section class="entry"><h2><a href="{target}">{title}</a></h2><p>{text}</p></section>')

#: (file under analysen/, title, what it shows), in the order they were built.
ENTRIES = (
    (politikfelder.OVERVIEW, "Politikfelder im Plenum",
     "Welcher Anteil der Reden auf Migration, Gesundheit oder Verkehr entfällt, Jahr für Jahr, und wie wenig sich die Fraktionen darin unterscheiden."),
)


def page(source: politikfelder.Source | None) -> Html:
    return shell.page(
        title="open-parlament · Analysen",
        heading="Analysen",
        body=join((
            lead("Längere Linien in den Daten des Bundestages. Jede Zahl lässt sich mit einer veröffentlichten Abfrage nachrechnen."),
            *(_ENTRY.render(target=href(file), title=title, text=text) for file, title, text in ENTRIES),
        )),
        depth=1,
        active="analysen",
        stand=shell.stand_line(None if source is None else source.newest),
    )
