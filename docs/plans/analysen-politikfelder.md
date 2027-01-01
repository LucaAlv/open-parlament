# Analysen: Politikfelder over time, the first analysis page

Status: plan, 2026-12-28. Todos: "Politikfelder over time: which Zusammenschluss emphasises what" (Stage 2, item 3) and the nav part of "Apply the v1 surface list".

Frame, settled elsewhere and not reopened here: figures come from recipe `r7-politikfelder-jahre`; coverage minimum 98 % and the `duenn` mark (N9, ADR 0006); small multiples, one panel per Fraktion, no overlaid colours, a table for every chart (`DESIGN.md`); Python-drawn SVG (`docs/plans/frontend-go-no-go.md`); no figure defined in a renderer (`render-layer-and-order.md` L4).

## ELI5

The Bundestag's record says which topic each agenda item belongs to. Adding up how much was said under each topic, year by year, shows what the plenary spent its words on. This plan puts that on the website for the first time, as small line charts, one per topic. A second kind of page takes one topic and shows each Fraktion beside the others. The honest result there is that the Fraktionen barely differ, because they all speak on the same agenda, and the page says that first. Years with missing protocol parts look different from complete ones. Very short periods, a few sittings around an election, are never joined to the line. Every number comes from a published query, so anyone can recompute it.

## Before → after

Before: the site has the daily view only; "Analysen" is in no navigation. After:
1. `analysen/index.html`: the list of analyses, one entry for now. Heading "Analysen", one sentence per analysis.
2. `analysen/politikfelder.html`: "Politikfelder im Plenum". One panel per Politikfeld, the plenary's split share per period, plus "Ohne Politikfeld". Then the table of all values. Each panel's title links to its page.
3. `analysen/politikfelder-<slug>.html`, 14 pages, "Ohne Politikfeld" among them: one Politikfeld, one panel per Fraktion and Gruppe, the Bundesregierung and the whole plenary; table of all groups with their Reden.
4. "Analysen" in both navigations.

Next PR, stacked: the Tagesordnungspunkte behind each period on the Politikfeld page, linked into the Dossiers (PRODUCT.md criterion 3).

## Why it matters

`PRODUCT.md` promises two equal angles. The landing page's redesign (step 12) and the public site wait for the first analysis.

## What caused this work

The roadmap in `TODOS.md`, Stage 2 item 3, and the owner's request of 2026-12-28 to push the project as far as possible in a day.

## Measured on the baseline (813 sittings, 2026-12-28)

| | WP 18 | WP 19 | WP 20 | WP 21 |
|---|---:|---:|---:|---:|
| Reden characters under a TOP with a Politikfeld | 97.5 % | 97.9 % | 96.8 % | 96.2 % |
| TOPs with a Politikfeld | 88.4 % | 87.4 % | 88.6 % | 85.0 % |

- r7 has 17 periods (calendar year within a Wahlperiode). 8 are thin: 18/2013 (3.25 % withheld), 18/2014 (18/20 excluded), and 19/2018, 20/2023, 20/2024, 20/2025, 21/2025 and 21/2026 (protocol files that stop early, 15 of 65 in 21/2026).
- 4 periods are short: 18/2013, 19/2017, 20/2021 and 20/2025 hold 5 to 9 sittings; every other holds 35 or more. Their shares are single debates: Energie & Klima is 0.8 % in 20/2025 and 7.7 % before and after.
- The untagged share is 0.7 to 7.4 % in full periods and up to 22.0 % in short ones.
- The groups hardly differ: over periods of 20 sittings or more and groups with 100 Reden or more, the split share of a Fraktion or Gruppe lies a median 0.2 points from the plenary's, 90th percentile 0.8, largest 6.4 (Gruppe BSW, Außenpolitik, 2024). Bundesregierung: median 1.1, 90th percentile 3.3.

## Big decisions


| | Choice | Runner-up, and why not |
|---|---|---|
| D1 Measure | Split share of characters (`*_geteilt_prozent`) everywhere, one measure per page set | Full count. It rises when TOPs carry more Politikfelder, so it misleads over time, and two measures on neighbouring pages would contradict each other |
| D2 Source | The r7 rows in the export's manifest, as the Daten page reads them | A second query on the store. It would be a second definition of the same figure |
| D3 Period | r7's: calendar year within a Wahlperiode. The line breaks at each Wahlperiode | Joining the two halves of 2017, 2021 and 2025, which r7 does not publish |
| D4 Thin | Hollow marker and dashed line to it, named in the key and in the table with its reason | Leaving thin periods out. The newest four would vanish |
| D5 Short | Under 20 Sitzungen: a small separate mark, never joined by the line, never the labelled latest value | Drawing them alike: the reader sees Energie & Klima collapse and recover in 2025 |
| D6 Few Reden | A group's period with under 100 Reden is not drawn, only listed in the table | Drawing it. One debate then moves the share by points |
| D7 Panels | Every Fraktion and Gruppe, the Bundesregierung, the plenary. Bundesrat, weitere Sprechrollen and fraktionslose MdBs stand in the table | Fraktionen alone: ministers' Reden would be missing without a word |
| D8 Order of Politikfelder | Alphabetical, "Ohne Politikfeld" last | By size: reads as a ranking of importance |
| D9 Order of groups | Seats in the newest Wahlperiode, then groups no longer in the Bundestag by their last seats, then Bundesregierung | |
| D10 What the page says first | That the shares follow the agenda, and that a Fraktion's share is a median x points from the plenary's (computed from r7 at build) | Leaving it in a footnote. It is the answer to the question the reader came with |

Bigger outcome (recommended off): measure emphasis where groups do choose, such as the Anträge, Kleine Anfragen and Aktuelle Stunden each one tables, instead of the shared agenda. That would answer "who emphasises what" where Redeanteile cannot. It takes the initiators of every Drucksache in the store and an analysis of its own.

## Implementation plan

The page has to answer two questions with figures that already exist, and keep a hurried reader from concluding more than they support. The one idea: the pages print the rows of r7 and nothing else (since 2026-12-30 also those of r12 and r13, `politikfelder-debatten.md`), and one small module decides which of them may be drawn as a line. Added are that module, a chart component, two page modules and a few lines of script. Nothing can be deleted except the shell's `analysen` flag.

### Files and steps


- `scripts/analyses.py` (group "domain"): r7 rows to `Period`, `Series`, `Point` with the marks of D3 to D6 and the median of D10. No SQL, no HTML. Constants `SHORT_PERIOD_SITTINGS = 20`, `FEW_REDEN = 100`.
- `scripts/render/components/charts.py`: `panels()` and `panel()`: SVG with `role="img"`, a label naming its table, ghost lines, markers. Text in HTML where it must not scale. `site.css` gets `.panels`, `.panel` as the inventory names them (3, 2, 1 columns).
- `site.js`: pointer or touch over a panel shows the same period's value in every panel of the group. Without script the latest value stands and the table has all.
- `scripts/render/pages/analysen.py`, `scripts/render/pages/politikfelder.py`.
- `build_site.write_analysen_pages`: reads r7's rows from the manifest and the seat order from the store. Without a manifest, or with no r7 rows, the three kinds of page say so in a gap; the 14 pages are always written, so no link breaks.
- Provenance: the Stand line and the source line come from the manifest the rows came from (its tag, first and last Sitzung), never from the local store, because `--data-manifest` can name another release. The source line links the recipe on the Daten page.
- Nav: the shell's `analysen` flag goes, `features.NAV_ITEMS` gets the entry.

### Failures

| What fails | What the reader sees |
|---|---|
| The export failed or is missing | A gap on each page: the analysis needs the data export |
| r7 has no rows, or one period | A gap, or dots without a line |
| No seat table (build without the MdB-Stammdaten) | Groups in alphabetical order |
| JavaScript off | The latest value in each panel and the full table |

### Tests


- Every number printed on the pages equals the r7 row it names (page read back with `tests/_page.py`), on the Daten fixture and once by hand on the baseline.
- Marks: thin, short, few Reden, break at a Wahlperiode, a group that leaves.
- Absent is not zero: a group without a Rede in a period has no point and "keine Rede" in the table; a real 0.0 is drawn.
- Every panel link on the overview leads to a page the build writes, with and without rows.
- A manifest of another release than the local store: the pages name the manifest's tag and last Sitzung.
- Empty: no manifest, no rows, one period.
- Browser: 1280 and 375 px, light, dark, no JavaScript, keyboard, no sideways scroll.
- A fresh subagent looks for the wrong conclusion a hurried reader draws.

### Alternatives

- One page with a select for the Politikfeld: needs JavaScript to show anything but one topic, and has no address per topic to cite.
- A heat table of groups against Politikfelder: compact, but it shows differences of 0.2 points as if they were findings.

### Trade-offs

Sixteen pages instead of one, and a chart whose main message about the Fraktionen is that there is little to see.

### What can't be undone

Nothing: the pages are not public, and a revert removes them.

### What's still uncertain

Whether readers take a hollow marker for what it is. The key says it in words, and the reader test (step 13) can check it.

## Review record

Read by gpt-6.1-sol on 2026-12-28 (`gstack-autoplan`, one read). The owner is away and had asked for autonomous work through to shipping, so no owner approval is recorded.
- F1: fixed: 14 pages, one for "Ohne Politikfeld", and a test that every panel link has its page.
- F2: fixed: provenance comes from the manifest, with a test on a manifest that differs from the store.
