"""Buttons and fields. Each is at least 44px high and outlined, never filled,
except the one primary button a page may have."""
from __future__ import annotations

from typing import Iterable, Mapping, Sequence

from ..markup import Html, Template, attrs, join

_BUTTON = Template("state label", '<button type="button" {state} data-component="button">{label}</button>')
_BUTTON_ROW = Template("label buttons", '<fieldset class="btn-row" data-component="button-row"><legend>{label}</legend>{buttons}</fieldset>')
_SELECT = Template("label name options", '<label class="field" data-component="field"><span>{label}</span><select name="{name}">{options}</select></label>')
_OPTION = Template("state label", "<option {state}>{label}</option>")
_SEARCH = Template("label state", '<label class="field" data-component="field"><span>{label}</span><input {state} autocomplete="off"></label>')
_TEXT = Template("label name value", '<label class="field" data-component="field"><span>{label}</span><input type="text" name="{name}" value="{value}"></label>')


def button(
    label: str, *, pressed: bool | None = None, disabled: bool = False, primary: bool = False, data: Mapping[str, str] | None = None,
) -> Html:
    """``pressed`` is for a button that switches something, None for any other.
    ``data`` holds the ``data-*`` attributes a script selects by."""
    state: dict[str, object] = {"class": "ctl primary" if primary else "ctl", "disabled": disabled, **(data or {})}
    if pressed is not None:
        state["aria-pressed"] = "true" if pressed else "false"
    return _BUTTON.render(state=attrs(state), label=label)


def button_row(label: str, buttons: Iterable[Html]) -> Html:
    """Up to six options of one filter; seven or more are a ``select_field``. The
    votes archive is the one exception (DESIGN.md Filters)."""
    return _BUTTON_ROW.render(label=label, buttons=join(buttons))


def select_field(label: str, name: str, options: Sequence[tuple[str, str]], *, selected: str | None = None) -> Html:
    """A native select of (value, label) options under its visible label."""
    if selected is not None and selected not in {value for value, _ in options}:
        raise ValueError(f"{selected!r} is none of the options of {label}")
    return _SELECT.render(
        label=label,
        name=name,
        options=join(_OPTION.render(state=attrs({"value": value, "selected": value == selected}), label=text) for value, text in options),
    )


def search_field(label: str, name: str, *, data: Mapping[str, object] | None = None) -> Html:
    """``data`` holds the ``data-*`` attributes a script selects by."""
    return _SEARCH.render(label=label, state=attrs({"type": "search", "name": name, **(data or {})}))


def text_field(label: str, name: str, *, value: str = "") -> Html:
    return _TEXT.render(label=label, name=name, value=value)
