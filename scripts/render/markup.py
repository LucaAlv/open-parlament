"""Markup that escapes by default, built on the standard library only.

``Html`` is markup that is already safe. Everything else is text, and text is
escaped wherever it meets markup: ``Html + str``, ``join``, and every field of a
``Template``. A template reads its own literal once, when it is built at import,
so a stray brace or a field in a place no value may stand fails before a page is
written. What a field accepts follows from where it stands:

==================  ====================================================
Text                ``str`` (escaped), ``int``, ``Html``
Quoted attribute    ``str`` (escaped), ``int``; ``Html`` could close the quote
URL attribute       the ``Url`` that ``href()`` returns, as the whole value
Inside a tag        the ``Attrs`` that ``attrs()`` returns
``style``           ``int``, in the form ``--name:{field}``
==================  ====================================================

``None``, ``bool`` and ``float`` are refused everywhere: an absent value must be
put into words by the caller, never printed as an empty string or "None".
"""
from __future__ import annotations

import html
import re
from string import Formatter
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit


class MarkupError(ValueError):
    """A template, attribute name or link the kit refuses."""


class Html(str):
    """Markup that is already safe. Only this module makes one; ``+`` escapes a
    plain string on either side, and every other ``str`` method returns a plain
    string, which is escaped again where it is used."""

    __slots__ = ()

    def __html__(self) -> str:
        return str(self)

    def __add__(self, other: object) -> Html:
        return Html(str(self) + str(esc(other))) if isinstance(other, str) else NotImplemented

    def __radd__(self, other: object) -> Html:
        return Html(str(esc(other)) + str(self)) if isinstance(other, str) else NotImplemented


class Url(str):
    """A link target ``href()`` has checked. Not markup: it is still escaped."""

    __slots__ = ()


class Attrs(str):
    """Attributes ``attrs()`` has built. Not markup outside a tag."""

    __slots__ = ()


def _plain(value: object) -> str:
    """The text of a ``str`` or ``int``; TypeError for anything else."""
    if isinstance(value, str):
        return str(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return str(int(value))
    raise TypeError(f"expected str or int, not {type(value).__name__} ({value!r})")


def esc(value: object) -> Html:
    """``value`` as markup: ``Html`` passes, text and whole numbers are escaped."""
    return value if isinstance(value, Html) else Html(html.escape(_plain(value), quote=True))


def join(items: Iterable[object], separator: str = "") -> Html:
    """The items in order, each escaped unless it is ``Html``, like the separator."""
    return Html(str(esc(separator)).join(str(esc(item)) for item in items))


def trusted(markup: str, reason: str) -> Html:
    """Markup from a helper outside the kit, taken as safe without a check.

    ``reason`` says why that is right. tests/test_render_markup.py lists every
    call, so a new one is always seen in review."""
    if not reason.strip():
        raise MarkupError("trusted() needs a reason")
    return Html(markup)


# ---------------------------------------------------------------------------
# Links and attributes
# ---------------------------------------------------------------------------

_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def href(value: str) -> Url:
    """A link target: http or https with a host, mailto, or a relative path,
    query or fragment. Raises MarkupError for everything else.

    This checks the form only. An external source link goes through the host
    allowlist of ``render_html.source_url`` first."""
    if not isinstance(value, str) or isinstance(value, Html):
        raise TypeError(f"a link target is a plain str, not {type(value).__name__}")
    value = str(value)

    def refuse(why: str) -> MarkupError:
        return MarkupError(f"link target {value[:80]!r} refused: {why}")

    if not value or value != value.strip():
        raise refuse("empty, or with space around it")
    if _CONTROL.search(value) or "\\" in value:
        raise refuse("it holds a control character or a backslash")
    # On the raw string: a parser may read "///host" as a path, a browser does not.
    if value.startswith("//"):
        raise refuse("it would leave the site without naming a scheme")
    match = _SCHEME.match(value)
    if match is None:
        return Url(value)
    scheme = match.group(1).lower()
    if scheme == "mailto" and len(value) > len("mailto:"):
        return Url(value)
    if scheme not in {"http", "https"}:
        raise refuse("only http, https, mailto and relative links are allowed")
    try:
        parts = urlsplit(value)
        host, _ = parts.hostname, parts.port
    except ValueError as exc:
        raise refuse(str(exc)) from exc
    if not host or re.search(r"\s", parts.netloc):
        raise refuse("it names no valid host")
    if "@" in parts.netloc:
        raise refuse("it holds user information")
    return Url(value)


_ATTRIBUTE_NAME = re.compile(
    r"aria-[a-z]+|data-[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
    r"|checked|class|colspan|datetime|disabled|for|hidden|id|lang|multiple|name|open|role|rowspan|scope|selected|tabindex|type|value"
)


def attrs(values: Mapping[str, object]) -> Attrs:
    """Attributes for a field that stands inside a tag, from checked names.

    ``True`` prints the bare name and ``False`` leaves the attribute out. An
    ``aria-*`` state needs its word ("true", "false"), because a bare one is
    invalid. Links and styles have positions of their own in a template."""
    parts = []
    for name, value in values.items():
        if not _ATTRIBUTE_NAME.fullmatch(name):
            raise MarkupError(f"attribute name {name!r} is not one attrs() writes")
        if isinstance(value, Html):
            raise TypeError(f"attribute {name}: markup may not stand in an attribute")
        if isinstance(value, bool):
            if name.startswith("aria-"):
                raise TypeError(f'attribute {name}: write "true" or "false", not {value}')
            if value:
                parts.append(name)
            continue
        try:
            parts.append(f'{name}="{esc(value)}"')
        except TypeError as exc:
            raise TypeError(f"attribute {name}: {exc}") from None
    return Attrs(" ".join(parts))


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

URL_ATTRIBUTES = frozenset({"href", "src", "action", "formaction", "poster", "xlink:href"})
_NO_VALUE_ATTRIBUTES = frozenset({"srcset", "srcdoc"})
_RAW_ELEMENTS = frozenset({"script", "style"})
# HTML separates tag parts on these five characters only; str.isspace() also takes NBSP, \v and U+001C..1F.
_HTML_SPACE = "\t\n\f\r "
_CUSTOM_PROPERTY = re.compile(r";?--[a-z][a-z0-9-]*:")


class _Field(str):
    """A field's name, among the literal's characters."""


class _Scanner:
    """Reads a template's literal the way an HTML parser would, far enough to
    know what surrounds each field. ``kinds`` holds one position per field."""

    def __init__(self) -> None:
        self.kinds: list[str] = []
        self.read = self.text
        self.where = "text"
        self.tag = ""
        self.closing = False
        self.attribute = ""
        self.quote = ""
        self.value: list[str] = []
        self.raw = ""

    def feed(self, tokens: list[str]) -> None:
        for token in tokens:
            self.read(token)
        if self.where != "text":
            raise MarkupError(f"it ends inside {self.where}")

    def go(self, state: Any, where: str) -> None:
        self.read, self.where = state, where

    @staticmethod
    def refuse(token: str, place: str) -> None:
        if isinstance(token, _Field):
            raise MarkupError(f"field {{{str(token)}}} may not stand in {place}")

    def text(self, token: str) -> None:
        if isinstance(token, _Field):
            self.kinds.append("text")
        elif token == "<":
            self.go(self.tag_open, "a tag")

    def tag_open(self, token: str) -> None:
        self.refuse(token, "a tag name")
        if token == "/":
            self.closing = True
        elif token == "!" or token == "?":
            self.raw = ""
            self.go(self.declaration, "a comment or declaration")
        elif token.isascii() and token.isalpha():
            self.tag = token.lower()
            self.go(self.tag_name, "a tag")
        else:  # "a < b" is text
            self.closing = False
            self.go(self.text, "text")
            self.text(token)

    def declaration(self, token: str) -> None:
        self.refuse(token, "a comment or declaration")
        self.raw += token
        comment = self.raw.startswith("--")
        if (self.raw.endswith("-->") and len(self.raw) > 4) if comment else token == ">":
            self.go(self.text, "text")

    def tag_name(self, token: str) -> None:
        self.refuse(token, "a tag name")
        if token == ">" or token in _HTML_SPACE or token == "/":
            self.go(self.in_tag, "a tag")
            self.in_tag(token)
        else:
            self.tag += token.lower()

    def in_tag(self, token: str) -> None:
        if isinstance(token, _Field):
            if self.closing:
                self.refuse(token, "an end tag")
            self.kinds.append("attrs")
            self.go(self.after_value, "a tag")
        elif token == ">":
            self.close_tag()
        elif not token in _HTML_SPACE and token != "/":
            self.attribute = token.lower()
            self.go(self.attribute_name, "a tag")

    def close_tag(self) -> None:
        raw = not self.closing and self.tag in _RAW_ELEMENTS
        self.closing = False
        if raw:
            self.raw = ""
            self.go(self.raw_text, f"<{self.tag}>")
        else:
            self.go(self.text, "text")

    def raw_text(self, token: str) -> None:
        self.refuse(token, f"<{self.tag}>")
        self.raw += token.lower()
        if self.raw.endswith(f"</{self.tag}>"):
            self.go(self.text, "text")

    def attribute_name(self, token: str) -> None:
        self.refuse(token, "an attribute name")
        if token == "=":
            self.go(self.before_value, "a tag")
        elif token == ">":
            self.close_tag()
        elif token in _HTML_SPACE or token == "/":
            self.go(self.in_tag, "a tag")
        else:
            self.attribute += token.lower()

    def before_value(self, token: str) -> None:
        self.refuse(token, "an unquoted attribute")
        if token in "\"'":
            self.quote, self.value = token, []
            self.go(self.quoted, "an attribute")
        elif not token in _HTML_SPACE:
            self.go(self.unquoted, "a tag")

    def unquoted(self, token: str) -> None:
        self.refuse(token, "an unquoted attribute")
        if token == ">":
            self.close_tag()
        elif token in _HTML_SPACE:
            self.go(self.in_tag, "a tag")

    def quoted(self, token: str) -> None:
        if not isinstance(token, _Field) and token == self.quote:
            self.close_value()
            self.go(self.after_value, "a tag")
        else:
            self.value.append(token)

    def after_value(self, token: str) -> None:
        self.refuse(token, "a tag without a space before it")
        if not (token in _HTML_SPACE or token in "/>"):
            raise MarkupError("an attribute is followed by neither a space nor the end of the tag")
        self.go(self.in_tag, "a tag")
        self.in_tag(token)

    def close_value(self) -> None:
        fields = [token for token in self.value if isinstance(token, _Field)]
        if not fields:
            return
        name = self.attribute
        if name.startswith("on") or name in _NO_VALUE_ATTRIBUTES:
            self.refuse(fields[0], f"the attribute {name}")
        kind = "attribute"
        if name in URL_ATTRIBUTES:
            if len(self.value) > 1:
                raise MarkupError(f"field {{{str(fields[0])}}} must be the whole value of {name}, or no part of it")
            kind = "url"
        elif name == "style":
            self.check_style(fields[0])
            kind = "style"
        self.kinds.extend([kind] * len(fields))

    def check_style(self, first: str) -> None:
        before = ""
        for token in [*self.value, ";"]:
            if isinstance(token, _Field):
                if not _CUSTOM_PROPERTY.fullmatch(before):
                    self.refuse(token, "style except as --name:{field}")
                before = "{}"
            elif before == "{}" and token != ";":
                self.refuse(first, "style beside other text; the form is --name:{field}")
            else:
                before = token if before == "{}" else before + token
        if before not in {"{};", ";"}:
            self.refuse(first, "style beside another declaration; the form is --name:{field}")


def _tokens(literal: str) -> list[str]:
    """The literal's characters, with a ``_Field`` where a field stands."""
    tokens: list[str] = []
    for text, name, spec, conversion in Formatter().parse(literal):
        tokens.extend(text)
        if name is None:
            continue
        if not name.isidentifier():
            raise MarkupError(f"field {{{name}}} needs a plain name")
        if spec or conversion:
            raise MarkupError(f"field {{{name}}} may have no conversion or format")
        tokens.append(_Field(name))
    return tokens


class Template:
    """A piece of markup with named fields, checked when it is built.

    ``fields`` declares the names, separated by spaces, and must match the
    literal. Build templates at module level, so a mistake stops the import."""

    __slots__ = ("_label", "_fields", "_parts")

    def __init__(self, fields: str, literal: str) -> None:
        self._label = " ".join(literal.split())[:60]
        declared = fields.split()
        try:
            tokens = _tokens(literal)
            used = {str(token) for token in tokens if isinstance(token, _Field)}
            if len(set(declared)) != len(declared) or set(declared) != used:
                raise MarkupError(f"declared fields {sorted(declared)} are not the used fields {sorted(used)}")
            scanner = _Scanner()
            scanner.feed(tokens)
        except ValueError as exc:
            raise MarkupError(f"template {self._label!r}: {exc}") from exc
        self._fields = frozenset(used)
        self._parts = self._compile(tokens, scanner.kinds)

    @staticmethod
    def _compile(tokens: list[str], kinds: list[str]) -> tuple[tuple[str, str, str], ...]:
        """(text before, field name, position), the last one without a field."""
        parts, text, remaining = [], "", iter(kinds)
        for token in tokens:
            if isinstance(token, _Field):
                kind = next(remaining)
                # Attrs brings its own space, so an empty one leaves none behind.
                parts.append((text.rstrip(_HTML_SPACE) if kind == "attrs" else text, str(token), kind))
                text = ""
            else:
                text += token
        return (*parts, (text, "", ""))

    def render(self, **values: object) -> Html:
        if values.keys() != self._fields:
            missing, unknown = sorted(self._fields - values.keys()), sorted(values.keys() - self._fields)
            raise TypeError(f"template {self._label!r}: missing fields {missing}, unknown fields {unknown}")
        out = []
        for text, name, kind in self._parts:
            out.append(text)
            if name:
                try:
                    out.append(_POSITIONS[kind](values[name]))
                except TypeError as exc:
                    raise TypeError(f"template {self._label!r}, field {name}: {exc}") from None
        return Html("".join(out))


def _in_attribute(value: object) -> str:
    if isinstance(value, Html):
        raise TypeError("markup may not stand in an attribute")
    return str(esc(value))


def _in_url(value: object) -> str:
    if not isinstance(value, Url):
        raise TypeError(f"a link target comes from href(), not {type(value).__name__}")
    return str(esc(value))


def _in_tag(value: object) -> str:
    if not isinstance(value, Attrs):
        raise TypeError(f"attributes come from attrs(), not {type(value).__name__}")
    return f" {value}" if value else ""


def _in_style(value: object) -> str:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"a custom property takes an int, not {type(value).__name__}")
    return str(int(value))


_POSITIONS = {
    "text": lambda value: str(esc(value)),
    "attribute": _in_attribute,
    "url": _in_url,
    "attrs": _in_tag,
    "style": _in_style,
}
