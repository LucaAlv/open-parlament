"""analysen/index.html: the analyses over time, one entry each."""
from __future__ import annotations

from .. import shell
from ..components.lists import lead
from ..markup import Html, Template, href, join
from . import politikfelder, praesenz

_ENTRY = Template("target title text", '<section class="entry"><h2><a href="{target}">{title}</a></h2><p>{text}</p></section>')

#: (file under analysen/, title, what it shows), in the order they were built.
ENTRIES = (
    (politikfelder.OVERVIEW, "Politikfelder im Plenum",
     "Welcher Anteil der Reden auf Migration, Gesundheit oder Verkehr entfällt, Jahr für Jahr, für das ganze Plenum und für jede Fraktion."),
    (praesenz.FILE, praesenz.TITLE,
     "Welcher Anteil jeder Fraktion in einer Sitzung mit namentlicher Abstimmung mindestens eine Stimme abgibt."),
)


def page(source: politikfelder.Source | None) -> Html:
    return shell.page(
        title="open-parlament · Analysen",
        heading="Analysen",
        body=join((
            lead("Längere Linien in den Daten des Bundestages. Jeder Anteil lässt sich mit einer veröffentlichten Abfrage nachrechnen."),
            *(_ENTRY.render(target=href(file), title=title, text=text) for file, title, text in ENTRIES),
        )),
        depth=1,
        active="analysen",
        stand=politikfelder.stand(source),
    )
