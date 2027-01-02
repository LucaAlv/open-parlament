"""Small multiples: one panel per Fraktion or topic on one shared axis
(DESIGN.md "Small multiples"), drawn as SVG here, so a page needs no script to
show them. ``site.js`` adds the crosshair and the value under the pointer.

The figures and the rules which of them may be joined come from the caller
(``analyses``); this module only places them.
"""
from __future__ import annotations

import json
import math
from typing import Iterable, NamedTuple, Sequence

from ..markup import Html, Template, attrs, join

#: The drawing's own units. A panel is about as wide on the page, so a label
#: keeps its size.
WIDTH, HEIGHT = 340, 176
LEFT, RIGHT, TOP, BOTTOM = 52, 14, 12, 26

#: How a value is marked: complete, with something missing, a period too short to
#: join, or both of these. A shape each, since the colour already names the
#: Fraktion; ``SHORT_THIN`` is the hollow dot on the dash.
FULL, THIN, SHORT, SHORT_THIN = "full", "thin", "short", "short-thin"
#: The two parts of a chart without marks, as the key names them: a ``Curve``
#: and the single values behind it.
CURVE, DOTS = "curve", "dots"


#: With more periods than this, marks of the usual size would touch.
MANY_PERIODS = 25


class Point(NamedTuple):
    value: float
    mark: str


class Line(NamedTuple):
    """One point per period, None where nothing is drawn, and the pairs of
    neighbouring points a line joins."""

    points: Sequence[Point | None]
    joins: Sequence[tuple[int, int]] = ()


class Curve(NamedTuple):
    """A line without marks, for more periods than marks have room. ``runs`` are
    the values it joins without a break, each with the period it starts at."""

    runs: Sequence[tuple[int, Sequence[float]]]


class Axis(NamedTuple):
    """The periods from the oldest to the newest as the tooltip names them, the
    first period of each part of the time axis with its label, and the steps of
    the scale. ``unit`` follows the highest step."""

    periods: Sequence[str]
    parts: Sequence[tuple[int, str]]
    steps: Sequence[int]
    unit: str = " %"


class Panel(NamedTuple):
    """``title`` is the panel's heading, ``latest`` the value and period printed
    beside it, None without one, and ``beside`` a value to compare it with, for a
    panel whose latest period is not the page's newest. ``readings`` name the value of every period in
    words, for the tooltip. ``label`` says what the drawing shows and where the
    same values stand as a table."""

    title: str | Html
    line: Line | Curve
    ghosts: Sequence[Line | Curve]
    latest: tuple[str, str] | None
    readings: Sequence[str]
    label: str
    colour: str = "f-none"
    beside: str = ""
    #: The single values behind a ``Curve``, one per period, None without one.
    dots: Sequence[float | None] = ()


_PANELS = Template("state panels", '<div class="panels" {state} data-component="panels">{panels}</div>')
_PANEL = Template(
    "state title latest plot",
    '<figure {state} data-component="panel"><figcaption><h3>{title}</h3>{latest}</figcaption><div class="plot">{plot}</div></figure>',
)
_LATEST = Template("value period beside", '<p class="panel-latest"><b>{value}</b> {period}{beside}</p>')
_BESIDE = Template("text", ' <span class="panel-beside">{text}</span>')
_SVG = Template("width height label drawing", '<svg viewBox="0 0 {width} {height}" role="img" aria-label="{label}">{drawing}</svg>')
_LINE = Template("kind x1 y1 x2 y2 state", '<line class="{kind}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" {state}></line>')
_PATH = Template("kind d", '<path class="{kind}" d="{d}"></path>')
_TEXT = Template("kind x y text", '<text class="{kind}" x="{x}" y="{y}">{text}</text>')
_CIRCLE = Template("kind x y radius state", '<circle class="{kind}" cx="{x}" cy="{y}" r="{radius}" {state}></circle>')
_KEY = Template("items", '<ul class="chart-key" data-component="chart-key">{items}</ul>')
_KEY_ITEM = Template("mark text", "<li>{mark}<span>{text}</span></li>")
_KEY_MARK = Template("shape", '<svg class="key-mark" viewBox="0 0 28 14" width="28" height="14" aria-hidden="true">{shape}</svg>')


def steps(highest: float) -> tuple[int, ...]:
    """The steps of a scale from 0 that holds ``highest``: at most four, in whole
    numbers, so an axis starts at zero and is easy to read."""
    top = max(1, math.ceil(highest))
    step = next(size for size in (1, 2, 5, 10, 20, 25, 50, 100, 250, 500, 1000, 2500) if size * 4 >= top)
    return tuple(range(0, math.ceil(top / step) * step + 1, step))


def _n(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0")


def _x(axis: Axis, index: float) -> float:
    return LEFT + (index + 0.5) * (WIDTH - LEFT - RIGHT) / len(axis.periods)


def _y(axis: Axis, value: float) -> float:
    return HEIGHT - BOTTOM - value / axis.steps[-1] * (HEIGHT - TOP - BOTTOM)


def _line(kind: str, x1: float, y1: float, x2: float, y2: float, **data: object) -> Html:
    return _LINE.render(kind=kind, x1=_n(x1), y1=_n(y1), x2=_n(x2), y2=_n(y2), state=attrs(data))


def _grid(axis: Axis) -> Html:
    lines = [_line("grid", LEFT, _y(axis, step), WIDTH - RIGHT, _y(axis, step)) for step in axis.steps]
    lines += [_line("part", x, TOP, x, HEIGHT - BOTTOM) for index, _ in axis.parts[1:] for x in [_x(axis, index - 0.5)]]
    texts = [
        _TEXT.render(kind="step", x=_n(LEFT - 6), y=_n(_y(axis, step) + 4), text=f"{step}{axis.unit}" if step == axis.steps[-1] else str(step))
        for step in axis.steps
    ]
    texts += [_TEXT.render(kind="year", x=_n(_x(axis, index - 0.5) + 2), y=_n(HEIGHT - 6), text=label) for index, label in axis.parts]
    return join([*lines, *texts])


def _path(axis: Axis, kind: str, runs: Iterable[tuple[int, Sequence[float]]]) -> Html:
    """All runs in one element: a page with an element per value would hold
    thousands. A run of one value is a dot, which its round ends make."""
    parts = []
    for start, values in runs:
        if start + len(values) > len(axis.periods):
            raise ValueError("a run ends within the axis")
        points = [f"{_n(_x(axis, start + step))} {_n(_y(axis, value))}" for step, value in enumerate(values)]
        parts.append("M" + "L".join(points) + ("h0" if len(points) == 1 else ""))
    return _PATH.render(kind=kind, d="".join(parts)) if parts else join(())


def _segments(axis: Axis, line: Line | Curve, *, ghost: bool) -> Html:
    if isinstance(line, Curve):
        return _path(axis, "ghost" if ghost else "line", line.runs)
    drawn = []
    for left, right in line.joins:
        ends = line.points[left], line.points[right]
        if ends[0] is None or ends[1] is None:
            raise ValueError("a line joins two points that are drawn")
        kind = THIN if THIN in (ends[0].mark, ends[1].mark) else FULL
        drawn.append(_line(
            "ghost" if ghost else f"line {kind}", _x(axis, left), _y(axis, ends[0].value), _x(axis, right), _y(axis, ends[1].value),
            **({} if ghost else {"data-join": kind})))
    return join(drawn)


def _dot(mark: str, x: float, y: float, *, small: bool = False, **data: object) -> Html:
    radius = ("1.5" if mark == FULL else "2") if small else ("3.5" if mark == FULL else "4")
    return _CIRCLE.render(kind=f"mark {mark}", x=_n(x), y=_n(y), radius=radius, state=attrs(data))


def _shape(mark: str, x: float, y: float, *, small: bool = False, **data: object) -> Html:
    if mark == SHORT:
        reach = 3 if small else 5
        return _line("mark short", x - reach, y, x + reach, y, **data)
    if mark == SHORT_THIN:
        reach = 4 if small else 9
        return join((_line("mark short", x - reach, y, x + reach, y), _dot(THIN, x, y, small=small, **data)))
    if mark not in (FULL, THIN):
        raise ValueError(f"no mark for {mark!r}")
    return _dot(mark, x, y, small=small, **data)


def _panel(axis: Axis, panel: Panel) -> Html:
    for line in (panel.line, *panel.ghosts):
        if isinstance(line, Line) and len(line.points) != len(axis.periods):
            raise ValueError("a line has one point per period, None where it has none")
    if len(panel.readings) != len(axis.periods):
        raise ValueError("a panel has one reading per period")
    if panel.dots and len(panel.dots) != len(axis.periods):
        raise ValueError("a panel has one dot per period, None where it has none")
    return _PANEL.render(
        state=attrs({"class": f"panel {panel.colour}", "data-readings": json.dumps(list(panel.readings), ensure_ascii=False)}),
        title=panel.title,
        latest="" if panel.latest is None else _LATEST.render(value=panel.latest[0], period=panel.latest[1], beside=_BESIDE.render(text=panel.beside) if panel.beside else ""),
        plot=_SVG.render(
            width=WIDTH, height=HEIGHT, label=panel.label,
            drawing=join((
                _grid(axis),
                *(_segments(axis, ghost, ghost=True) for ghost in panel.ghosts),
                _path(axis, "dots", [(index, [value]) for index, value in enumerate(panel.dots) if value is not None]),
                _segments(axis, panel.line, ghost=False),
                *(_shape(point.mark, _x(axis, index), _y(axis, point.value), small=len(axis.periods) > MANY_PERIODS, **{"data-mark": point.mark})
                  for index, point in enumerate(panel.line.points if isinstance(panel.line, Line) else ()) if point is not None),
            )),
        ),
    )


def panels(axis: Axis, items: Iterable[Panel]) -> Html:
    """The panels in the order given, all on ``axis``."""
    return _PANELS.render(
        state=attrs({
            "data-periods": json.dumps(list(axis.periods), ensure_ascii=False),
            "data-start": f"{LEFT / WIDTH:.4f}", "data-end": f"{(WIDTH - RIGHT) / WIDTH:.4f}",
        }),
        panels=join(_panel(axis, item) for item in items),
    )


def mark_icon(mark: str) -> Html:
    """The mark alone, as a table's header or the key shows it. Decorative: the
    words stand beside it."""
    return _KEY_MARK.render(shape=_shape(mark, 14, 7))


def _key_shape(kind: str) -> Html:
    if kind == "ghost":
        return _line("ghost", 1, 7, 27, 7)
    if kind == CURVE:
        return _PATH.render(kind="line", d="M1 7L27 7")
    if kind == DOTS:
        return _PATH.render(kind="dots", d="M5 9h0M11 4h0M17 10h0M23 6h0")
    return _shape(kind, 14, 7)


def chart_key(items: Iterable[tuple[str, str]]) -> Html:
    """What each mark or line means. The first part is a mark, ``ghost``, ``CURVE`` or ``DOTS``."""
    return _KEY.render(items=join(
        _KEY_ITEM.render(mark=_KEY_MARK.render(shape=_key_shape(kind)), text=text)
        for kind, text in items))
