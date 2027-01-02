# The counts of Zwischenrufe in the store and the export

Branch `claude/zwischenrufe-zahlen`, stacked on `claude/zwischenrufe-leser` (PR 432). Schema 30, export format 62, recipe `r21-reaktionen`. It merges after `claude/rows-aussprache-blocks` (schema 29, format 61). Merging it decides that the counts go into the export, so the first line of the PR says so.

## What is stored

Scope B of the privacy check of 2026-12-28: no caller, no words, no `speech_id`, no one who had the floor.

| Table | Key | Holds |
|---|---|---|
| `reactions` | `protocol_id`, `side`, `kind` | Notes per Fraktion or Gruppe and kind. Everyone else stands in one row, `ohne Fraktion oder Gruppe`, never split: fraktionslose Abgeordnete, Bundesregierung, Bundesrat, chair, gallery, the whole house, and notes that name nobody. A note that names several groups counts once under each, and once at most under the last row |
| `reaction_notes` | `protocol_id`, `kind` | Every note of the sitting once: the kinds, `keine_reaktion`, `unlesbar`, and what is set apart (`zurueckgehalten`, `anlage`). Its sum is all notes of the file |

Counts of 0 have no row. A sitting whose file holds no note has none at all. `docs/data-methods.md` says so.

## How it gets there

- `zwischenrufe.count_report(report, tree)` counts a tree that is already read. `build_site.reparse_cached_xml` copies the tree before the parser marks it, and counts when the report knows the withheld units. Reading the XML again would take 136 of the 162 ms a sitting costs. The parser itself does not count: the reader uses the parser's rules, so that would be an import cycle.
- The counts stand in the report as `xml_reactions`, with the version of the reader, so that an older cached report is read again. `persist_report` writes both tables from it.
- A unit withheld later changes the counts with the next build, as it does every other count.

## Result

Replay of a clone of the baseline on 2 January 2027 (816 sittings): 26,283 rows in `reactions`, 6,824 in `reaction_notes`. Their sum is 807,433 notes, the number `count_sitting` finds. 199 are `unlesbar`, 1,544 `zurueckgehalten` and 78 `anlage`. The other 47 tables are equal row by row, without the timestamps of the run.

One note names a group on a day without seats: the "Beifall bei der FDP" of 21/115, a misprint. It stands in `reactions`, and `r21-reaktionen` leaves it out.

## Left

The page, see TODOS.md, "Zwischenrufe: parse `<kommentar>` and count reactions per Fraktion".
