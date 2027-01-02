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

- `zwischenrufe.count_tree(root, withheld=…)` counts a tree that is already read. `dip.parse_protocol_xml` copies its tree before the first edit and counts at the end, when it knows the withheld units. Reading the XML again would take 136 of the 162 ms a sitting costs, and a full replay about a third longer.
- The parse puts the counts into the report (`validation_summary`), with a version of the reader, so that an older cached report is read again. `persist_report` writes both tables from it.
- A unit withheld later changes the counts with the next build, as it does every other count.

## Steps

1. Reader: `count_tree`, and the collapse of the outside sides per note.
2. Parser and report, then the store with its schema check.
3. Export: sources, dictionary, codebook, recipe, `docs/data-methods.md`, `docs/stable-ids.md`, README, `docs/data-changelog.md`.
4. Replay of a clone of the baseline, compared with the census in `zwischenrufe.md`, and `compare_store_values.py --cohort all`: no other table may move.
