"""Who spoke and what was said: the list of speakers, a Rede that opens to its slip, what the
Protokoll prints with it (DESIGN.md "Reading a speech")."""
from __future__ import annotations

from typing import Iterable, NamedTuple, Sequence

from ..common import fraktion_slug
from ..markup import Html, Template, Url, attrs, join
from .provenance import Part, Reference, origin_line, slip

NOT_COUNTED = "Nicht als Rede gezählt."


class SpeakerRow(NamedTuple):
    """One Rede in the list of speakers. ``who`` is the Fraktion, the office or "Ansprache".
    ``fraktion`` gives the bar its colour; None for an Ansprache, which has no bar."""

    name: str
    who: str
    place: str
    target: Url
    fraktion: str | None


_SPEAKERS = Template("rows", '<ol class="speakers" role="list" data-component="speakers">{rows}</ol>')
_SPEAKER = Template(
    "target state bar name who place",
    '<li><a {state} href="{target}"><span class="frak">{bar}{name}</span> <span class="speaker-who">{who}</span> <span class="speaker-place">{place}</span></a></li>',
)
_BAR = Template("", '<i class="fbar" aria-hidden="true"></i>')


def _bar(fraktion: str | None) -> str | Html:
    return "" if fraktion is None else _BAR.render()


def _state(name: str, fraktion: str | None) -> str:
    return name if fraktion is None else f"{name} f-{fraktion_slug(fraktion)}"


def speakers(rows: Iterable[SpeakerRow]) -> Html:
    """The speakers in the order they spoke. Each row is one link to the Rede, which opens it."""
    return _SPEAKERS.render(rows=join(
        _SPEAKER.render(target=row.target, state=attrs({"class": _state("speaker", row.fraktion)}), bar=_bar(row.fraktion),
                        name=row.name, who=row.who, place=row.place)
        for row in rows))


class Contribution(NamedTuple):
    """A Kurzintervention or Erwiderung printed after the Rede it belongs to. ``target`` is the
    person's page, if they have one."""

    anchor: str
    kind: str
    name: str
    origin: Reference
    paragraphs: Sequence[str]
    target: Url | None = None


_TEXT = Template("paragraphs", '<div class="speech-text">{paragraphs}</div>')
_PARAGRAPH = Template("text", "<p>{text}</p>")
_LINKED = Template("target name", '<a href="{target}">{name}</a>')
_CONTRIBUTION = Template(
    "anchor kind name note origin text",
    '<section class="contribution" id="{anchor}" data-component="contribution"><h4>{kind}: {name}</h4>'
    '<p class="note">{note}</p>{origin}{text}</section>',
)


def speech_text(paragraphs: Iterable[str]) -> Html:
    """The words of the Protokoll, one paragraph each, hugging the measure."""
    return _TEXT.render(paragraphs=join(_PARAGRAPH.render(text=text) for text in paragraphs))


def _contribution(item: Contribution) -> Html:
    return _CONTRIBUTION.render(
        anchor=item.anchor, kind=item.kind, note=NOT_COUNTED, origin=origin_line(item.origin), text=speech_text(item.paragraphs),
        name=item.name if item.target is None else _LINKED.render(target=item.target, name=item.name))


_SPEECH = Template(
    "anchor state bar name facts head slip after",
    '<details {state} id="{anchor}" data-component="speech"><summary><span class="frak">{bar}{name}</span> <span class="speech-facts">{facts}</span></summary>'
    "{head}{slip}{after}</details>",
)
_NAME = Template("bar name", '<h4 class="frak-large">{bar}{name}</h4>')
_KIND = Template("kind", '<h4 class="speech-kind">{kind}</h4>')
_PLAIN_NAME = Template("name role note", '<p class="frak-large">{name}</p>{role}<p class="note">{note}</p>')
_ROLE = Template("role", '<p class="note">{role}</p>')
_AFTER = Template("links", '<p class="speech-after">{links}</p>')


def speech(
    anchor: str, name: str, facts: Iterable[str], paragraphs: Iterable[str], *, origin: Reference, fraktion: str | None,
    kind: str = "", role: str = "", before: Html | None = None, contributions: Iterable[Contribution] = (), after: Html | None = None,
) -> Html:
    """One Rede, closed: who, and ``facts`` such as the Fraktion, the page and what it has. Open, its
    slip. ``before`` stands on the slip above the text, ``after`` on the ground below it, such as the
    links to the speaker's profiles, which supply no line of the slip. An address that is no Rede
    (an Ansprache, ADR 0004) names its ``kind`` and the printed ``role``, and has no Fraktion."""
    if bool(kind) != (fraktion is None):
        raise ValueError("a Rede has a Fraktion or 'Unbekannt', and what is no Rede says what it is")
    head = _PLAIN_NAME.render(name=name, role=_ROLE.render(role=role) if role else "", note=NOT_COUNTED) if kind else _NAME.render(bar=_bar(fraktion), name=name)
    body = join((head, before or "", speech_text(paragraphs), *map(_contribution, contributions)))
    return _SPEECH.render(
        anchor=anchor, state=attrs({"class": _state("speech", fraktion)}), bar=_bar(fraktion), name=name, facts=" · ".join(filter(None, facts)),
        head=_KIND.render(kind=kind) if kind else "", slip=slip(Part(origin, body)), after=_AFTER.render(links=after) if after else "")
