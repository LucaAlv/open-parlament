"""Data tables."""
from __future__ import annotations

from typing import Iterable, Mapping, NamedTuple, Sequence

from render_html import format_int

from ..markup import Html, Template, attrs, join


class Column(NamedTuple):
    """A ``spare`` column gives way up to 760px: its value then stands under the
    row's name instead."""

    label: str | Html
    numeric: bool = False
    spare: bool = False


class TableRow(NamedTuple):
    """A row a script selects or reads by its ``data-*`` attributes."""

    cells: Sequence[str | int | Html]
    data: Mapping[str, object]


_TABLE = Template(
    "caption head body",
    '<table class="data" data-component="table"><caption>{caption}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>',
)
_REGION = Template("label table", '<div class="tablewrap" role="region" aria-label="{label}" tabindex="0" data-component="table-region">{table}</div>')
_HEAD = Template("state label", '<th scope="col" {state}>{label}</th>')
_ROW = Template("state head spare cells", '<tr {state}><th scope="row">{head}{spare}</th>{cells}</tr>')
# Hidden where the column shows, so the value is on screen once at every width.
_SPARE = Template("value", ' <span class="spare-line">{value}</span>')
_CELL = Template("state value", "<td {state}>{value}</td>")


def data_table(caption: str, columns: Sequence[Column], rows: Iterable[Sequence[str | int | Html] | TableRow], *, wide: bool = False) -> Html:
    """A table whose first column names its row. Its header stays in view while
    the page scrolls. A ``wide`` one scrolls sideways in a region of its own
    instead, where the header cannot stick to the page.

    A figure that moves under the row's name on a phone takes its column's label
    with it. Put an absent value into words; None is refused."""

    def state(column: Column) -> dict[str, object]:
        classes = [name for name, wanted in (("num", column.numeric), ("spare", column.spare)) if wanted]
        return {"class": " ".join(classes)} if classes else {}

    def cell(value: object) -> object:
        return format_int(value) if isinstance(value, int) and not isinstance(value, bool) else value

    body = []
    for item in rows:
        row, data = item if isinstance(item, TableRow) else (item, {})
        if len(row) != len(columns):
            raise ValueError(f"a row has {len(row)} cells for {len(columns)} columns")
        body.append(_ROW.render(
            state=attrs(data),
            head=cell(row[0]),
            spare=join(_SPARE.render(value=join((f"{column.label}: ", cell(value))) if column.numeric else cell(value)) for column, value in zip(columns, row) if column.spare),
            cells=join(_CELL.render(state=attrs(state(column)), value=cell(value)) for column, value in zip(columns[1:], row[1:], strict=True)),
        ))
    table = _TABLE.render(
        caption=caption,
        head=join(_HEAD.render(state=attrs(state(column)), label=column.label) for column in columns),
        body=join(body),
    )
    return _REGION.render(label=caption, table=table) if wide else table
