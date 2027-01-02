#!/usr/bin/env python3
"""Compare every Dossier with the store it was written from: nothing lost, doubled or moved to another id.

    python3 tests/dossier_content_check.py STORE PAGES [--before OLD_PAGES] [--gone REGEX]

STORE is the SQLite file, PAGES the folder with the ``plenarprotokoll-*.html``. Under the id of each
element this holds the page to the tables: every paragraph of each Rede and Beitrag exactly once and in
order; the words of every heading; every Drucksache with an address one of its sources gives; every
vote with its counts, the counts of each Fraktion and every Stimme; the names of withheld and erased units.
With ``--before`` every id and every link target of the older page must still be there, unless
``--gone`` matches it. Exit codes: 0 nothing found, 1 a problem.

``scripts/compare_page_content.py`` compares two pages place by place. It finds a lost paragraph only
where the blocks keep their order, and its ``--multiset`` form only one that holds a number. This check
is for a change that moves blocks, so it asks the store, and reads the tables itself: a fault of
``stored_report`` would otherwise look right on both sides.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import multiprocessing
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Iterator

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
from compare_page_content import Node, read_tree
from features.votes import vote_anchor_id
from render.common import dossier_path
from render_html import safe_href, speech_anchor

#: How a page may name a Stimme, in any case: the words in use and the ones before the restyle.
KINDS = {"yes": ("Ja",), "no": ("Nein",), "abstain": ("Enthaltung", "Enthaltungen", "enthalten"), "absent": ("nicht abgegeben",)}


def walk(node: Node) -> Iterator[Node]:
    for child in node.children:
        if isinstance(child, Node):
            yield child
            yield from walk(child)


def words(text: str) -> str:
    return " ".join(text.split())


def text_of(node: Node, *, titles: bool = False, apart: str = " ") -> str:
    """The text below ``node``, element by element; with the hover texts if ``titles``."""
    parts = [node.attrs.get("title", "")] if titles else []
    for child in node.children:
        parts.append(child if isinstance(child, str) else text_of(child, titles=titles, apart=apart) if child.tag not in ("script", "style") else "")
    return apart.join(part for part in parts if part)


def joined(text: str) -> str:
    """Without any space: a marker and its text stand in two elements on the page and in one line of the store."""
    return "".join(text.split())


def paragraphs(node: Node, others: set[str]) -> list[str]:
    """The printed paragraphs of a unit, without those of another unit that stands inside it."""
    found = []
    for child in node.children:
        if not isinstance(child, Node) or child.attrs.get("id") in others:
            continue
        found += [words(text_of(child, apart=""))] if child.tag == "p" else paragraphs(child, others)
    return [text for text in found if text]


def within(needle: list[str], stack: list[str]) -> bool:
    return any(stack[at:at + len(needle)] == needle for at in range(len(stack) - len(needle) + 1))


def problems(conn: sqlite3.Connection, protocol_id: str, page: Node) -> list[str]:
    """What the page of the Sitzung ``protocol_id`` lacks or says twice."""
    found: list[str] = []
    ids = Counter(node.attrs["id"] for node in walk(page) if node.attrs.get("id"))
    found += [f"id {name} stands {count} times" for name, count in ids.items() if count > 1]
    at = {node.attrs["id"]: node for node in walk(page) if node.attrs.get("id")}
    items = {row["id"]: row for row in conn.execute("SELECT * FROM agenda_items WHERE protocol_id = ?", (protocol_id,))}

    def place(name: str, what: str) -> Node | None:
        if name not in at:
            found.append(f"{what}: no element has the id {name}")
        return at.get(name)

    found += _units(conn, protocol_id, items, place)
    for row in items.values():
        what = f"item {row['item_index']}"
        section = place(f"top-{row['item_index']}", what)
        if section is not None and joined(row["heading"] or "") not in joined(text_of(section)):
            found.append(f"{what}: its heading is not there whole")
    found += _documents(conn, protocol_id, items, at)
    found += _votes(conn, protocol_id, place)
    for table in ("withheld_units", "withheld_contributions"):
        for row in conn.execute(f"SELECT * FROM {table} WHERE protocol_id = ?", (protocol_id,)):
            if table == "withheld_units" and row["agenda_item_id"] is None:
                continue  # outside every item: no place on the page
            line = place(row["id"], f"withheld {row['rede_id']}")
            if line is not None and joined(row["speaker_name"] or "Unbekannter Redner") not in joined(text_of(line)):
                found.append(f"withheld {row['rede_id']}: {row['speaker_name']} is not named")
    return found


def _units(conn: sqlite3.Connection, protocol_id: str, items: dict[str, Any], place: Any) -> list[str]:
    found, units, position = [], [], Counter[str]()
    for row in conn.execute("SELECT * FROM speeches WHERE protocol_id = ? ORDER BY agenda_item_id, sequence", (protocol_id,)):
        item = row["agenda_item_id"]
        units.append((speech_anchor({"index": items[item]["item_index"]}, row_dict(row), position[item]), f"Rede {row['rede_id']}", row["text"], item))
        position[item] += 1
    for row in conn.execute("SELECT * FROM contributions WHERE protocol_id = ?", (protocol_id,)):
        units.append((row["id"], f"{row['kind']} {row['rede_id']}", row["text"], row["agenda_item_id"]))
    names = {name for name, *_ in units}
    for name, what, text, item in units:
        node = place(name, what)
        if node is None:
            continue
        stored = [line for line in map(words, (text or "").split("\n")) if line]
        printed = paragraphs(node, names - {name})
        if stored and not within(stored, printed):
            lost = [line for line in stored if line not in printed]
            found.append(f"{what}: its text is not there whole and in order" + (f", lost: {lost[0][:80]!r}" if lost else ""))
        doubled = [line for line, count in (Counter(printed) & Counter({line: len(printed) for line in stored})).items() if count > stored.count(line)]
        if doubled:
            found.append(f"{what}: a paragraph stands there too often: {doubled[0][:80]!r}")
    return found


def row_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(zip(row.keys(), row))


def _documents(conn: sqlite3.Connection, protocol_id: str, items: dict[str, Any], at: dict[str, Node]) -> list[str]:
    found = []
    wanted: dict[tuple[str, str], set[str]] = defaultdict(set)
    for item, number, url in conn.execute(
            "SELECT x.agenda_item_id, d.document_number, x.url FROM agenda_item_documents x JOIN documents d ON d.id = x.document_id "
            "JOIN agenda_items ai ON ai.id = x.agenda_item_id WHERE ai.protocol_id = ?", (protocol_id,)):
        wanted[item, number].update(filter(None, [safe_href(url)]))
    listed = {item: Counter() for item, _ in wanted}
    for item in listed:
        section = at.get(f"top-{items[item]['item_index']}")
        for node in walk(section) if section is not None else ():
            if node.tag in ("a", "span"):
                listed[item][words(text_of(node)).removeprefix("BR-Drs. "), node.attrs.get("href", "")] += 1
    for (item, number), urls in wanted.items():
        what = f"item {items[item]['item_index']}: Drucksache {number}"
        if not any(listed[item][number, url] for url in (urls or {""})):
            found.append(f"{what} is not listed{' with its address' if urls else ''}")
    return found


def _votes(conn: sqlite3.Connection, protocol_id: str, place: Any) -> list[str]:
    found = []
    for vote in conn.execute("SELECT * FROM votes WHERE protocol_id = ?", (protocol_id,)).fetchall():
        what = f"vote {vote['id']}"
        panel = place(vote_anchor_id({"id": vote["id"]}), what)
        if panel is None:
            continue
        if not says(text_of(panel), {kind: vote[f"{kind}_count"] for kind in KINDS if vote[f"{kind}_count"] is not None}):
            found.append(f"{what}: its counts are missing")
        rows = [(joined(text_of(node)), node) for node in walk(panel) if node.tag in ("div", "li", "tr")]
        for group in conn.execute("SELECT pa.name, f.* FROM vote_fractions f JOIN parties pa ON pa.id = f.party_id WHERE f.vote_id = ?", (vote["id"],)):
            own = [node for text, node in rows if text.startswith(joined(group["name"]))]
            counts = {kind: group[f"{kind}_count"] for kind in KINDS if group[f"{kind}_count"]}
            if not any(says(text_of(node, titles=True), counts) for node in own):
                found.append(f"{what}: the counts of {group['name']} are missing")
        printed = Counter(filter(None, (stimme(text_of(node)) for node in walk(panel) if node.tag == "li")))
        cast = Counter((joined(name), kind) for name, kind in conn.execute(
            "SELECT COALESCE(m.listed_name, mp.display_name), m.vote FROM vote_members m LEFT JOIN mps mp ON mp.id = m.mp_id WHERE m.vote_id = ?", (vote["id"],)))
        lost = cast - printed
        if lost:
            found.append(f"{what}: {sum(lost.values())} Stimmen are missing, such as {next(iter(lost))}")
    return found


def stimme(text: str) -> tuple[str, str] | None:
    """The member and the kind of a row such as "Wiese, Otto nicht abgegeben"."""
    text = joined(text)
    for kind, names in KINDS.items():
        for word in names:
            if text.casefold().endswith(joined(word).casefold()):
                return text[:-len(joined(word))], kind
    return None


def says(text: str, counts: dict[str, int]) -> bool:
    """Whether ``text`` gives every count with its word, "Ja: 382" or "382 Ja". One of the two forms has to
    hold for all: in "Ja 382 Nein 214" the 382 also stands before "Nein"."""
    def form(pattern: str) -> bool:
        return all(any(re.search(pattern.format(word=word, number=f"{count:,}".replace(",", r"\.?")), text, re.IGNORECASE) for word in KINDS[kind])
                   for kind, count in counts.items())
    return form(r"\b{word}:?\s+{number}\b(?![.]\d)") or form(r"(?<![\d.])\b{number}\s+{word}\b")


def lost_since(before: Node, page: Node, gone: str | None) -> Counter[str]:
    """The ids and link targets of ``before`` that ``page`` no longer has."""
    def of(tree: Node) -> Iterable[str]:
        for node in walk(tree):
            if node.attrs.get("id"):
                yield f"id {node.attrs['id']}"
            if node.tag == "a" and node.attrs.get("href"):
                yield f"link {node.attrs['href']}"
    lost = Counter(set(of(before)) - set(of(page)))
    return Counter({name: count for name, count in lost.items() if gone is None or not re.search(gone, name)})


def check(store: Path, pages: Path, before: Path | None, gone: str | None, sitting: tuple[str, str]) -> tuple[str, list[str]]:
    protocol_id, number = sitting
    name = Path(dossier_path(number)).name
    path = pages / name
    if not path.is_file():
        return number, [f"no page {name}"]
    page = read_tree(path.read_text(encoding="utf-8"))
    with contextlib.closing(sqlite3.connect(f"{store.resolve().as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        found = problems(conn, protocol_id, page)
    if before is not None:
        found += [f"gone: {what}" for what in sorted(lost_since(read_tree((before / name).read_text(encoding="utf-8")), page, gone))]
    return number, found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("store", type=Path)
    parser.add_argument("pages", type=Path)
    parser.add_argument("--before", type=Path, help="older pages whose ids and link targets must still be there")
    parser.add_argument("--gone", help="regular expression for what may be gone: 'id …' or 'link …'")
    parser.add_argument("--jobs", type=int, default=5)
    parser.add_argument("--show", type=int, default=40, help="how many Dossiers with a problem to print")
    args = parser.parse_args()
    with contextlib.closing(sqlite3.connect(f"{args.store.resolve().as_uri()}?mode=ro", uri=True)) as conn:
        sittings = conn.execute("SELECT id, document_number FROM protocols ORDER BY date, id").fetchall()
    run = functools.partial(check, args.store, args.pages, args.before, args.gone)
    with multiprocessing.get_context("spawn").Pool(args.jobs) as pool:
        results = pool.map(run, sittings, chunksize=8)
    bad = [(number, found) for number, found in results if found]
    for number, found in bad[:args.show]:
        print(f"{number}: {len(found)} problems")
        for problem in found[:args.show]:
            print(f"  {problem}")
    print(f"{len(results)} Dossiers read, {len(bad)} with a problem, {sum(len(found) for _, found in bad)} problems")
    return 1 if bad or not results else 0


if __name__ == "__main__":
    sys.exit(main())
