"""Fills the start guides of an export (docs/start-guide.*.md) with its own figures.

A guide types no figure. ``{{name}}`` stands for a value of the export, and
``{{result}}`` below a ```sql block for what that query returns on the exported
tables. What the sentences around them say about an example is typed, so check
it when an example changes."""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping

NO_ROWS = {"de": "*Keine Zeile in diesem Export.*", "en": "*No row in this export.*"}
_QUERY_RE = re.compile(r"^```sql\n(?P<sql>.*?)\n```\n(?P<after>\s*\{\{result\}\})?", flags=re.MULTILINE | re.DOTALL)
_MARKER_RE = re.compile(r"\{\{([a-z0-9_]+)\}\}")


def queries(text: str) -> list[str]:
    """The SQL of every ```sql block of a guide, in order."""
    return [match["sql"] for match in _QUERY_RE.finditer(text)]


def number(value: int, language: str) -> str:
    """``value`` with the thousands separator of the language."""
    return f"{value:,}" if language == "en" else f"{value:,}".replace(",", ".")


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return re.sub(r"\r\n|\r|\n", "<br>", text.replace("|", "\\|"))


def _result_table(conn: sqlite3.Connection, sql: str, language: str) -> str:
    try:
        cursor = conn.execute(sql)
        rows = [tuple(row) for row in cursor]
    except sqlite3.Error as exc:
        raise RuntimeError(f"query failed: {exc}") from exc
    if not rows:
        return NO_ROWS[language]
    numeric = [all(isinstance(value, (int, float)) for value in column if value is not None) for column in zip(*rows)]
    lines = ["| " + " | ".join(_cell(column[0]) for column in cursor.description) + " |",
             "| " + " | ".join("---:" if right else "---" for right in numeric) + " |"]
    return "\n".join(lines + ["| " + " | ".join(map(_cell, row)) + " |" for row in rows])


def render(text: str, language: str, values: Mapping[str, object], conn: sqlite3.Connection) -> str:
    """``text`` with every marker filled. Raises RuntimeError for a marker the
    export has no value for, a query without its result (or the reverse) and a
    query that fails."""
    def with_result(match: re.Match[str]) -> str:
        if match["after"] is None:
            raise RuntimeError(f"the query {match['sql'][:60]!r} has no {{{{result}}}} below it")
        return f"```sql\n{match['sql']}\n```\n\n{_result_table(conn, match['sql'], language)}"

    def value(match: re.Match[str]) -> str:
        name = match[1]
        if name == "result":
            raise RuntimeError("{{result}} stands below no query")
        if name not in values:
            raise RuntimeError(f"no value for {{{{{name}}}}}")
        found = values[name]
        return number(found, language) if isinstance(found, int) else str(found)

    # Text and queries apart: what a query returns is data, and may itself hold "{{".
    parts, end = [], 0
    for match in _QUERY_RE.finditer(text):
        parts += [_prose(text[end:match.start()], value), with_result(match)]
        end = match.end()
    return "".join([*parts, _prose(text[end:], value)])


def _prose(text: str, value) -> str:
    if "{{" in _MARKER_RE.sub("", text):
        raise RuntimeError("a marker is not of the form {{name}}")
    return _MARKER_RE.sub(value, text)
