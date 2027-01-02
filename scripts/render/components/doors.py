"""The two doors of the start page, and the small lines behind the second one."""
from __future__ import annotations

from typing import Iterable, NamedTuple

from ..common import fraktion_slug
from ..markup import Html, Template, Url, join
from .charts import Line
from .lists import fraktion_name

_DOORS = Template("doors", '<div class="doors" data-component="doors">{doors}</div>')
_DOOR = Template(
    "target title what body",
    '<section class="door"><h2><a href="{target}">{title}</a></h2><p class="door-what">{what}</p>{body}</section>',
)
_SPARKS = Template("items", '<ul class="sparks" role="list" data-component="sparks">{items}</ul>')
_SPARK = Template(
    "colour name value period drawing",
    '<li class="spark {colour}">{name}<svg viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true">{drawing}</svg>'
    '<span class="spark-value"><b>{value}</b> {period}</span></li>',
)
_JOIN = Template("x1 y1 x2 y2", '<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"></line>')


class Spark(NamedTuple):
    """One Fraktion: its line, and its latest value with the period, both as text."""

    name: str
    line: Line
    value: str
    period: str


def doors(items: Iterable[Html]) -> Html:
    return _DOORS.render(doors=join(items))


def door(title: str, target: Url, what: str, body: Html) -> Html:
    """``what`` is one sentence, ``body`` one piece of what stands behind the door."""
    return _DOOR.render(title=title, target=target, what=what, body=body)


def _spark(spark: Spark, top: float) -> Html:
    count = len(spark.line.points)

    def place(index: int) -> tuple[str, str]:
        point = spark.line.points[index]
        if point is None:
            raise ValueError("a line joins two points that are drawn")
        return f"{(index + 0.5) * 100 / count:.1f}", f"{23 - point.value / top * 22:.1f}"

    drawn = []
    for left, right in spark.line.joins:
        (x1, y1), (x2, y2) = place(left), place(right)
        drawn.append(_JOIN.render(x1=x1, y1=y1, x2=x2, y2=y2))
    return _SPARK.render(
        colour=f"f-{fraktion_slug(spark.name)}", name=fraktion_name(spark.name), value=spark.value, period=spark.period, drawing=join(drawn))


def sparks(items: Iterable[Spark]) -> Html:
    """One small line per Fraktion on one shared scale from 0, never laid over each other. The drawing has
    no words of its own: name and latest value stand beside it. Dashes for incomplete periods would read as
    gaps at this size, so the caller says in words that some are."""
    shown = list(items)
    top = max((point.value for spark in shown for point in spark.line.points if point is not None), default=0) or 1
    return _SPARKS.render(items=join(_spark(spark, top) for spark in shown))
