"""The dataset as something to download, cite and query: a data release, its CSV
files, the citation, the list of changes and the code block (DESIGN.md Daten,
Code and downloads). On the ground, since the dataset is this site's own work."""
from __future__ import annotations

from typing import Iterable, NamedTuple, Sequence

from ..markup import Html, Template, Url, attrs, join
from .controls import button
from .lists import day


class File(NamedTuple):
    name: str
    target: Url
    #: As a reader reads it, "264,6 MB"; empty where none is printed.
    size: str = ""


class Release(NamedTuple):
    #: "stable" or "main"; both may name one version.
    kind: str
    version: str
    #: What this release is, in one sentence.
    sentence: str
    database: File
    checksum: str
    #: The file with the checksum of every file of the release.
    checksums: File
    tables: Sequence[File]
    tables_size: str


HEADINGS = {"stable": "Stabiler Stand", "main": "Laufender Stand"}

_RELEASES = Template("items", '<div class="releases" data-component="releases">{items}</div>')
_RELEASE = Template(
    "anchor heading kind version sentence state target size csv checksum sums sums_name",
    '<article class="release" id="{anchor}" data-component="release"><h2>{heading} <span class="rel-kind">{kind}</span></h2>'
    '<p class="rel-id">{version}</p><p class="rel-text">{sentence}</p>'
    '<p><a {state} href="{target}">SQLite herunterladen ({size})</a></p>{csv}'
    '<p class="checksum"><span>SHA-256 der SQLite-Datei</span> <code>{checksum}</code></p>'
    '<p class="checksum">Prüfsummen aller Dateien: <a href="{sums}">{sums_name}</a></p></article>',
)
_CSV = Template(
    "label files",
    '<details class="csv" data-component="csv"><summary class="ctl">{label}</summary><ul class="files" role="list">{files}</ul></details>',
)
_FILE = Template("target name size", '<li><a href="{target}">{name}</a> <span>{size}</span></li>')


def csv_control(label: str, files: Iterable[File]) -> Html:
    """The files of a release, opened in place. ``label`` says how many they are
    and how large together, since that is all the closed control shows."""
    return _CSV.render(label=label, files=join(_FILE.render(target=file.target, name=file.name, size=file.size) for file in files))


def release(item: Release) -> Html:
    """One release. The stable one's download is the page's one main action,
    because citations should name it; the main one's never is."""
    return _RELEASE.render(
        anchor=f"{item.kind}-{item.version}", heading=HEADINGS[item.kind], kind=item.kind, version=item.version, sentence=item.sentence,
        state=attrs({"class": "ctl primary" if item.kind == "stable" else "ctl"}), target=item.database.target, size=item.database.size,
        csv=csv_control(f"{len(item.tables)} CSV-Dateien, {item.tables_size}", item.tables), checksum=item.checksum,
        sums=item.checksums.target, sums_name=item.checksums.name,
    )


def releases(items: Iterable[Html]) -> Html:
    """Side by side from 761px, in the order given: stable first."""
    return _RELEASES.render(items=join(items))


# ---------------------------------------------------------------------------
# Code and citation
# ---------------------------------------------------------------------------

_CODE = Template(
    "state label text copy",
    '<div class="code-block" data-component="code" data-copy><pre {state} tabindex="0" role="region" aria-label="{label}"><code>{text}</code></pre>{copy}</div>',
)
# A citation never scrolls, so it is no stop for the keyboard.
_CITATION = Template(
    "text copy", '<div class="code-block" data-component="citation" data-copy><p class="code cite-text"><code>{text}</code></p>{copy}</div>')


def _copy_button() -> Html:
    """Hidden until ``site.js`` has wired it, so no dead button shows."""
    return button("Kopieren", data={"data-copy-button": True, "aria-live": "polite", "hidden": True})


def code(text: str, *, label: str) -> Html:
    """Code as it is run. A long one scrolls in itself; ``label`` names it."""
    return _CODE.render(state=attrs({"class": "code"}), label=label, text=text, copy=_copy_button())


def citation(text: str) -> Html:
    return _CITATION.render(text=text, copy=_copy_button())


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------


class Change(NamedTuple):
    date: str
    kind: str
    version: str
    summary: str
    target: Url
    #: One line per moved figure, with its old and new value.
    moved: Sequence[str] = ()


_CHANGES = Template("items", '<ul class="relog" role="list" data-component="changes">{items}</ul>')
_CHANGE = Template(
    "day kind summary moved target version",
    '<li>{day} <span class="rel-kind">{kind}</span><div><p>{summary}</p>{moved}<p><a href="{target}">Alle Änderungen in {version}</a></p></div></li>')
_MOVED = Template("items", '<ul class="bullets">{items}</ul>')
_MOVED_ITEM = Template("text", "<li>{text}</li>")


def changes(items: Iterable[Change]) -> Html:
    """What each release changed, newest first."""
    return _CHANGES.render(items=join(
        _CHANGE.render(
            day=day(item.date), kind=item.kind, summary=item.summary, target=item.target, version=item.version,
            moved=_MOVED.render(items=join(_MOVED_ITEM.render(text=text) for text in item.moved)) if item.moved else "",
        ) for item in items))
