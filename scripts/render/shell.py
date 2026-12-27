"""The page around every page: head, header, navigation, page head and footer
(DESIGN.md Header, Navigation, Footer, Page head, Stand line).

A page links the shared stylesheet and carries no CSS of its own. Pages that
still build their own head keep ``features.NAV_ITEMS`` until they move here.
"""
from __future__ import annotations

from datetime import date
from typing import NamedTuple

import render_html

from . import static
from .markup import Html, Template, attrs, href, join, trusted


class Link(NamedTuple):
    key: str
    label: str
    path: str


NAV = (
    Link("pulse", "Aktuell", "puls.html"),
    Link("overview", "Sitzungen", "overview.html"),
    Link("votes", "Abstimmungen", "votes/index.html"),
    Link("bills", "Gesetzesvorhaben", "bills/index.html"),
    Link("abgeordnete", "Abgeordnete", "abgeordnete/index.html"),
    Link("analysen", "Analysen", "analysen/index.html"),
    Link("database", "Daten", "database.html"),
)

FOOTER = (
    Link("sources", "Quellen und Methode", "sources.html"),
    Link("bundestag", "So arbeitet der Bundestag", "bundestag.html"),
    Link("impressum", "Impressum", "impressum.html"),
    Link("datenschutz", "Datenschutz", "datenschutz.html"),
)

_LINK = Template("target state label", '<a href="{target}" {state}>{label}</a>')


def _links(items: tuple[Link, ...], prefix: str, active: str | None) -> Html:
    return join(
        _LINK.render(
            target=href(prefix + item.path),
            state=attrs({"aria-current": "page"} if item.key == active else {}),
            label=item.label,
        )
        for item in items
    )


# ---------------------------------------------------------------------------
# Stand line
# ---------------------------------------------------------------------------


class Sitting(NamedTuple):
    """A Sitzung as the Stand line names it: "21/109" and its date (ISO)."""

    number: str
    date: str | date


_STAND = Template("text", '<p class="stand" data-component="stand">{text}</p>')
_NEWEST = Template(
    "number iso day",
    'lokaler Build · neueste Sitzung {number} vom <time datetime="{iso}" data-age>{day}</time>',
)


def stand_line(newest: Sitting | None) -> Html:
    """How far the figures on the page reach. ``newest`` is the newest Sitzung of
    the store the page was read from, or None when the writer has no store.

    Pages read the local store until A4 slice 10, whatever release is passed to
    the build, so the line cannot take a release name: it would name one the
    rows were not read from."""
    if newest is None:
        return _STAND.render(text="lokaler Build")
    day = newest.date if isinstance(newest.date, date) else date.fromisoformat(newest.date)
    if not newest.number:
        raise ValueError("the newest Sitzung has no number")
    return _STAND.render(text=_NEWEST.render(number=newest.number, iso=day.isoformat(), day=render_html.format_date(day.isoformat())))


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

_BACK = Template("target label", '<p class="back"><a href="{target}">{label}</a></p>')
_NOTE = Template("note", '<p class="data-note">{note}</p>')

_PAGE = Template(
    "title bootstrap stylesheet script body_state home nav back heading identity stand zitieren gap body data_note foot_nav",
    """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>{bootstrap}  <link rel="stylesheet" href="{stylesheet}">
  <script src="{script}" defer></script>
</head>
<body {body_state}>
<a class="skip" href="#inhalt">Zum Inhalt</a>
<header class="site">
  <a class="brand" href="{home}">open-parlament</a>
  <button class="theme" type="button" data-theme-toggle aria-label="Dunkel: dunkles Design einschalten">Dunkel</button>
  <nav class="site-nav" aria-label="Bereiche">{nav}</nav>
</header>
<main id="inhalt" tabindex="-1">
<div class="page-head">{back}<h1>{heading}</h1>{identity}{stand}{zitieren}{gap}</div>
{body}
</main>
<footer class="site-foot">
  <p class="prov"><b>Blatt mit Rand:</b> steht so in der Quelle, die das Blatt oben nennt. <b>Offene Fläche:</b> von dieser Website berechnet oder zusammengestellt.</p>
  {data_note}
  <nav class="foot-nav" aria-label="Über diese Website">{foot_nav}</nav>
</footer>
</body>
</html>
""",
)


def page(
    *,
    title: str,
    heading: str | Html,
    body: Html,
    data_note: str | Html | None = None,
    depth: int = 0,
    active: str | None = None,
    back: tuple[str, str] | None = None,
    identity: Html | None = None,
    stand: Html | None = None,
    zitieren: Html | None = None,
    gap: Html | None = None,
    analysen: bool = False,
    dev: bool = False,
) -> Html:
    """A complete page. ``depth`` counts the directories between the page and the
    site's root, and every path here is written from that root: ``back`` is the
    parent page as (label, path). ``active`` is a key of NAV or FOOTER.
    ``identity`` says in one line who or what the heading names, such as a
    member's Fraktion.

    ``analysen`` adds the Analysen link, once the first analysis exists. ``dev``
    marks a page the publication check refuses."""
    nav = NAV if analysen else tuple(item for item in NAV if item.key != "analysen")
    if active is not None and active not in {item.key for item in (*nav, *FOOTER)}:
        raise ValueError(f"no link in the navigation or footer has the key {active!r}")
    prefix = "../" * depth
    nothing = join(())
    names = static.names()
    return _PAGE.render(
        title=title,
        bootstrap=trusted(render_html.theme_bootstrap_script(), "fixed script, holds no data"),
        stylesheet=href(f"{prefix}{static.DIRECTORY}/{names.css}"),
        script=href(f"{prefix}{static.DIRECTORY}/{names.js}"),
        body_state=attrs({"data-dev-view": dev}),
        home=href(f"{prefix}index.html"),
        nav=_links(nav, prefix, active),
        back=nothing if back is None else _BACK.render(label=back[0], target=href(prefix + back[1])),
        heading=heading,
        identity=identity or nothing,
        stand=stand or nothing,
        zitieren=zitieren or nothing,
        gap=gap or nothing,
        body=body,
        data_note=nothing if data_note is None else _NOTE.render(note=data_note),
        foot_nav=_links(FOOTER, prefix, active),
    )
