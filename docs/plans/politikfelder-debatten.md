# Politikfelder: the debates behind a value, and the missing Reden as a query

Status: built 2026-12-30. Todo: "Politikfelder over time: which Zusammenschluss emphasises what", left items 1 and 5.

## ELI5

A page says that health took up more of the plenary's Reden in 2021 than before. It does not say which debates did that. This plan lists the five largest debates of each year on the page, and each one leads to its place in the Dossier, so a reader can check the value. The page also says how many Reden are missing from a year whose protocol files stop early. That number gets a published query too, so every figure on the page can be recomputed.

## Before → after

- Before: `analysen/politikfelder-gesundheit.html` shows shares and no debate. After: a section "Die größten Debatten" with up to five Tagesordnungspunkte per period, newest first, each with date, Sitzung, number of Reden, its part of the Politikfeld's text, and a link to `protocols/plenarprotokoll-<sitting>.html#top-<n>`.
- Before: "Wie viele Reden … fehlen, steht nicht in der Abfrage". After: that note names the query instead, and the page reads the number from it.

## Measured on the baseline (813 sittings)

- 11,510 pairs of Tagesordnungspunkt and Politikfeld have a Rede, an interrupted and resumed Tagesordnungspunkt counted once; the five largest of each of the 17 × 14 cells are 1,069 rows (some cells have fewer than five).
- The five hold 43 % of a cell's text on average, 9 % in the lowest cell. So the page calls them the largest, and gives the number of all others.
- All 6,576 Tagesordnungspunkte with a Rede have their anchor in the Dossier.
- 231 of the 1,069 have no heading in the source, 195 of them budget debates ("Einzelplan 15") and 32 Geschäftsordnung. They are shown by their label.
- Missing Reden: 41 (19/2018), 31 (20/2023), 259 (20/2024), 99 (20/2025), 269 (21/2025), 517 (21/2026), 1,216 in all, none of them in a sitting whose file is whole.

## Big decisions

| | Choice | Runner-up, and why not |
|---|---|---|
| D1 Source | A recipe of its own, `r12-politikfelder-debatten`, read from the manifest | A query in the page: a second definition of the figure, and not recomputable |
| D2 Measure | The split share of r7: characters under several Politikfelder divided equally | The full count. The list would not add up to the value it explains |
| D3 How many | Five per Politikfeld and period, ties by Sitzung and position | Ten: twice the rows for a tail of small debates. All 11,510: a table nobody reads, and the store has them |
| D4 Whose | The whole plenary's | Per Fraktion. All speak on the same agenda, so it would be nearly the same list eleven times |
| D5 Missing Reden | A recipe of its own, `r13-fehlende-reden`, one row per period, with periods that lack nothing as 0 | A column in r7. Its rows are groups, and a missing Rede has no stored group to file it under |
| D6 Open counts | A column says whether the number is a floor, by the rule of `protocols.xml_cut_unplaced_reden` | Only the number. It would read as exact where DIP has not indexed a sitting |

## Steps

1. r12 and r13 in the recipe list (after the move of the export by `daten`), with columns, caveat and method; export format raised.
2. `analyses.py`: `debates(rows)` groups r12 by Politikfeld and period; `missing_reden` reads r13's rows and no longer the manifest's coverage.
3. Topic page: the section, with one folded list per period; the note under "Zeiträume und Lücken" links r13.
4. `docs/project-documentation.md`, which names the recipes behind the pages. `docs/data-methods.md` describes r7 alone and stays true.

## Failures

- An export without r12 or r13: `validate_manifest` refuses it, since its recipes are not this build's. The pages need no fallback.
- A Tagesordnungspunkt without label and heading: "Tagesordnungspunkt ohne Bezeichnung".

## Tests

- r12: a Tagesordnungspunkt with two Politikfelder counts half in each; five and no sixth; the order at a tie; the shares of a cell with five or fewer add up to 100 %; Reden without a Politikfeld stand under untagged.
- r13: a cut file, a whole file with 0, an open count, a floor; `zu_protokoll` rows are not counted.
- Pages: the places the links use are the anchors of the demo build's Dossier, which has no export and so no list; the figures equal the recipe's rows on the fixture, and every link and figure was checked once on the baseline.
- Browser: 375 and 1280 px, light and dark, long headings.

## What can't be undone

Nothing. The pages and the export are not public.

## Review record

Read against the code on 2026-12-30 with the checks of `/plan-eng-review` (scope, architecture, tests, speed), by the session that wrote the plan. Nobody was there to answer its questions, so the choices are that session's, and no second model has read it. The branch gets the independent reviews of `docs/agents/review-checklist.md` before its PR.

- F1, links: `--data-manifest` can name another release (`write_analysen_pages` reads `manifest["tag"]`), so a row can name a Sitzung or a position the local store does not hold. The writer gets the positions of the local store, and a debate outside them is printed without a link.
- F2, order: `document_number` sorts as text ("21/80" before "21/9"). Ties run by date, then position, then id.
- F3, the same Reden: r7 joins `mps` (inner). r12 uses the same join. A test holds the split to typed-in values; the sums of all cells were compared with r7's plenary shares once, on the baseline.
- F4, speed: r12 is one pass over 61,787 Reden without their text; measure it in the export.

Read by Codex on 2026-12-30 (`codex review` on 99ed336e). All five findings held and are fixed:
- C1: sections of an interrupted and resumed Tagesordnungspunkt ranked as debates of their own. They are now one, by the rule of `derive.resumed_parts`. On the baseline 15 of the 229 lists change, 11 of them in which debates they name. The first recount had missed it, because it grouped like the query; the new one groups through `derive.resumed_parts`.
- C2: F1's check by position could link the wrong debate of another release. Links now go by `agenda_items.id`.
- C3: a date with a time stopped the render.
- C4: the fallback for older exports could not be reached and is gone.
- C5: the note left out Reden of the Bundesrat and other roles, which count too.

Read by the built-in `code-review` and a fresh reviewer on 2026-12-31, both on 1aa2efc4. Fixed:
- L1: `import build_site` crashed on Python 3.11, which CI runs. No local check ran 3.11.
- L2: ten listed debates linked to a section of an interrupted item without the counted Reden (21/94 TOP 3 led to a card with 0 Reden). r12 now names the first section with a Rede that counts there.
- L3: the untagged list called debates such as 20/169 TOP 7 "ohne Politikfeld", although only a section of them has none. Page and recipe now say so. Whether a section should take the Politikfelder of its item is in TODOS.md, because it would move r7's shares.
- L4: two debates were titled "Berichtigung", a correction note of the source. They go by their label, as on the Sitzungen page.
