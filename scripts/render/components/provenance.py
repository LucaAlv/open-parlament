"""Where a figure comes from: slip, origin line, source line, Beleg and gap."""
from __future__ import annotations

from typing import Iterable, NamedTuple

from ..markup import Html, Template, Url, attrs, join


class Reference(NamedTuple):
    """A named place in a source, linked where it has an address. An external
    ``target`` has passed ``render_html.source_url`` before ``href()``.
    ``in_words`` is for a source that is named and not numbered, such as
    "Plenarprotokolle des Bundestages": it is set as words, not in mono."""

    text: str
    target: Url | None = None
    in_words: bool = False


class Part(NamedTuple):
    """What one source supplied to a slip."""

    origin: Reference
    body: Html


_LINKED = Template("state target text", '<a {state} href="{target}">{text}</a>')
_PLAIN = Template("state text", '<span {state}>{text}</span>')
_ORIGIN = Template("label reference", '<p class="origin" data-component="origin"><b class="lab">{label}:</b> {reference}</p>')
_SLIP = Template("parts", '<div class="slip" data-component="slip">{parts}</div>')
_PART = Template("origin body", '<div class="slip-part">{origin}{body}</div>')
_REFERENCE_SLIP = Template("reference", '<div class="slip tight" data-component="slip">{reference}</div>')
_FADEN = Template("slip", '<div class="sourced" data-component="source-line"><div class="faden" aria-hidden="true"></div>{slip}</div>')
_BELEG = Template("state summary slip", '<details {state} data-component="beleg"><summary>{summary}</summary>{slip}</details>')
_GAP = Template(
    "state title reason body way_back",
    '<div {state} data-component="gap">{title}<p>{reason}</p>{body}{way_back}</div>',
)
_GAP_TITLE = Template("title", '<p class="gap-title">{title}</p>')
_GAP_HEADING = Template("anchor title", '<h2 class="gap-title" id="{anchor}">{title}</h2>')
_LEGAL_BASIS = Template("references", '<p class="basis" data-component="legal-basis"><b class="lab">Rechtsgrundlage:</b> {references}</p>')
# The dot stays with the reference before it, so no line starts with one.
_FURTHER = Template("reference", "<span>{reference} ·</span> ")
_LAST = Template("reference", "<span>{reference}</span>")
_WAY_BACK = Template("target label", '<p class="gap-back"><a href="{target}">{label}</a></p>')


def _reference(reference: Reference) -> Html:
    if not isinstance(reference, Reference):
        raise TypeError(f"an origin is a Reference, not {type(reference).__name__}")
    if not reference.text.strip():
        raise ValueError("a reference names its source")
    state = attrs({"class": "ref words" if reference.in_words else "ref"})
    if reference.target is None:
        return _PLAIN.render(state=state, text=reference.text)
    return _LINKED.render(state=state, target=reference.target, text=reference.text)


def origin_line(reference: Reference, *forms: Reference, label: str = "Quelle") -> Html:
    """The first line inside a slip. It names the source the rows were actually
    read from, never a default. ``forms`` are further forms of the same source,
    such as a protocol's XML beside its PDF."""
    return _ORIGIN.render(label=label, reference=join((_reference(item) for item in (reference, *forms)), " "))


def slip(*parts: Part) -> Html:
    """A sheet of what the source prints. Each part opens with its own origin
    line, so a sheet from two sources names both. Nothing this site worked out
    belongs on it, except a re-filed count that says so in its row."""
    if not parts:
        raise ValueError("a slip needs a part with its origin; reference_slip() holds a reference alone")
    return _SLIP.render(parts=join(_PART.render(origin=origin_line(part.origin), body=part.body) for part in parts))


def reference_slip(reference: Reference) -> Html:
    """A sheet holding only its reference, which is already the origin line."""
    return _REFERENCE_SLIP.render(reference=_reference(reference))


def source_line(sheet: Html) -> Html:
    """The short line that runs from the figure above to its ``sheet``."""
    return _FADEN.render(slip=sheet)


def beleg(summary: str | Html, sheet: Html, *, anchor: str | None = None) -> Html:
    """A source line folded up, for lists. ``summary`` names the source. A link to
    ``anchor``, its id, opens it."""
    return _BELEG.render(state=attrs({"class": "beleg", **({} if anchor is None else {"id": anchor})}), summary=summary, slip=source_line(sheet))


def legal_basis(references: Iterable[Reference]) -> Html:
    """The articles and paragraphs a section of this site's own text rests on.
    It closes the section, on the ground: the text explains the law and does not
    print it."""
    items = [_reference(reference) for reference in references]
    if not items:
        raise ValueError("a legal basis names at least one reference")
    *further, last = items
    return _LEGAL_BASIS.render(references=join((*(_FURTHER.render(reference=item) for item in further), _LAST.render(reference=last))))


def gap(
    title: str, reason: str | Html, *, way_back: tuple[str, Url] | None = None, thin: bool = False, anchor: str | None = None, body: Html | None = None,
) -> Html:
    """An empty place in the file: what is missing and why, with a way back
    (label, target) where there is one. ``thin`` is the form for what a whole
    build or release lacks: one line, not a box in the place of the missing thing. With ``anchor`` the title is
    a heading with that id, for a gap other pages link. ``body`` is what is known of
    the missing part, such as a list of names."""
    if not title.strip() or not reason.strip():
        raise ValueError("a gap says what is missing and why")
    return _GAP.render(
        state=attrs({"class": "gap thin" if thin else "gap"}),
        title=_GAP_TITLE.render(title=title) if anchor is None else _GAP_HEADING.render(anchor=anchor, title=title),
        reason=reason,
        body=body or "",
        way_back=join(()) if way_back is None else _WAY_BACK.render(label=way_back[0], target=way_back[1]),
    )
