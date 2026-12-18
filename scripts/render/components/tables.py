"""Data tables."""
from __future__ import annotations

from typing import Iterable, NamedTuple, Sequence

from render_html import format_int

from ..markup import Html, Template, attrs, join


class Column(NamedTuple):
    label: str
    numeric: bool = False


_TABLE = Template(
    "caption head body",
    '<table class="data" data-component="table"><caption>{caption}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>',
)
_REGION = Template("label table", '<div class="tablewrap" role="region" aria-label="{label}" tabindex="0" data-component="table-region">{table}</div>')
_HEAD = Template("state label", '<th scope="col" {state}>{label}</th>')
_ROW = Template("head cells", '<tr><th scope="row">{head}</th>{cells}</tr>')
_CELL = Template("state value", "<td {state}>{value}</td>")


def data_table(caption: str, columns: Sequence[Column], rows: Iterable[Sequence[str | int | Html]], *, wide: bool = False) -> Html:
    """A table whose first column names its row. Its header stays in view while
    the page scrolls. A ``wide`` one scrolls sideways in a region of its own
    instead, where the header cannot stick to the page.

    Put an absent value into words; None is refused."""

    def state(column: Column) -> dict[str, object]:
        return {"class": "num"} if column.numeric else {}

    def cell(value: object) -> object:
        return format_int(value) if isinstance(value, int) and not isinstance(value, bool) else value

    body = []
    for row in rows:
        if len(row) != len(columns):
            raise ValueError(f"a row has {len(row)} cells for {len(columns)} columns")
        body.append(_ROW.render(
            head=cell(row[0]),
            cells=join(_CELL.render(state=attrs(state(column)), value=cell(value)) for column, value in zip(columns[1:], row[1:], strict=True)),
        ))
    table = _TABLE.render(
        caption=caption,
        head=join(_HEAD.render(state=attrs(state(column)), label=column.label) for column in columns),
        body=join(body),
    )
    return _REGION.render(label=caption, table=table) if wide else table
