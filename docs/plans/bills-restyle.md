# The Gesetzesvorhaben after DESIGN.md

Restyle step of row 8 in `docs/plans/render-layer-and-order.md` ("the render plan"). It closes the bill part of "Apply DESIGN.md to the site" in `TODOS.md`, and item 2 of "Budget debates".

[m]: measured on 2027-01-02 on the baseline store (816 Sitzungen, 2,425 Gesetzesvorhaben) or on the pages written from it.

## ELI5

There is one page for every law the Bundestag debated, and a list of them. They still have the old look. Two pull requests give them the look of the converted pages. The first changes words and drops repetitions on the old look, where a compare shows each change. The second changes the look and no words.

## Before → after

| | Today | After |
|---|---|---|
| Look | own stylesheet, two scripts on every page | shell, `site.css`, `site.js` |
| Budget bill | the day is printed once per Einzelplan; 39,938 px high at 375 px (`bill-290223`) [m] | one entry per step and day, each Einzelplan below it with its link, decision and note; 35,322 px before the look [m] |
| Verlauf | 4,344 entries "Plenarprotokoll" beside the step printed in that Protokoll [m] | gone; the step names the Protokoll, "Dokumente" links its PDF |
| List | 20 per page, by script; select for the year; sorting | all laws, one foldable group per year with months, the newest open; search; the select for the year stays |
| Explanations of terms | tooltips on hover, by script | one sentence under the Verlauf that links the terms it uses |

## Why it matters

The list is one of seven areas in the navigation, and the first upload waits for the restyle.

## Big decisions

1. **Two pull requests** (L5: never words and look in one).
2. **The list drops paging and sorting.** `DESIGN.md`: "Long lists rely on filters, not paging" and "A list over about 50 rows groups by period". The period is the year of the last recorded step, as the select has it today. Each year is a `folded_group`, as on person pages, because 2,425 rows in the open are about 350,000 px at 375 px. Inside a year the months are headings (2026 has 278 laws [m]). The select for the year stays: 14 years are past the seven from which `DESIGN.md` wants one. Runner-up: keep paging, which the earlier design review chose on 2026-10-08, before `DESIGN.md` existed.
3. **One column.** Today the speakers stand in a narrow column beside the Verlauf. No converted page has a second column.
4. **No state of the law yet.** The store knows DIP's "Beratungsstand" ("Verkündet") since schema 23. To print it is new content, so it is a pull request of its own after the restyle.

## 1. Inventory

Code is `scripts/render/pages/bills.py` unless a file is named. W is the pull request on wording, L the one on look.

| Part today | Becomes | In |
|---|---|---|
| **List.** Header, footer, intro | `shell.page(active="bills", depth=1)`, `prose` | L |
| "Die Liste zeigt Vorhaben aus den hier ausgewerteten Sitzungen, nicht alle Gesetzesvorhaben." | "… aus den Sitzungen mit Dossier, …" (the word of `CONTEXT.md`); a note under the result count, with what the year means: "Erfasste Aktivität, nicht das Jahr der Einbringung" (743 laws differ [m]) | W, L |
| Search, year, sorting, paging, reset, criteria line, `?q`, `?year`, `?sort`, `?page` | search field (`[data-bill-search]`, `?q=` stays) and the select for the year (`?year=` stays); years are groups with the id `jahr-2026`; sorting and paging go | L |
| Row: title, "Zuletzt erfasst: date · step", counts | `Row`: date, title, note "step · counts" | L |
| "0 namentliche Abstimmungen" on 2,167 of 2,425 rows [m] | only where there is one | W |
| "7 Dokumente" (Plenarprotokolle counted in) | "5 Drucksachen", without the Protokolle, which "Beratungen im Plenum" counts already; no count for the six laws with Protokolle only [m], because a law always has a Drucksache | W |
| **Page of one law.** h1, eyebrow, back link | `official_title(clamp=False)`; over 140 characters in `body` (689 titles [m]); no eyebrow | L |
| "Zuletzt erfasst: … · Quelle öffnen" | the link names its source ("BT-PlPr. 21/118, S. 15068 D") | W |
| Sentence that this is not the legal state | stays, as a note | – |
| Row of six links to the sections | `figures`: Beratungen im Plenum, Reden, namentliche Abstimmungen, Drucksachen, each a link to its section. No figure where the store does not know: no Reden for the 70 laws without a Tagesordnungspunkt [m] | L |
| `#verlauf`: days with steps | `rows`: date, step, note with the source | L |
| one entry per Einzelplan (median 1, most 15 alike on one page [m]) | one entry per step and day; several positions of DIP stand below it, each with its items as links | W |
| the line "In DIP als Nachtrag geführt", "… als Fortsetzung geführt" | stays, at the position it belongs to | – |
| title of a step where it differs from the law's (votes) | stays, as text of the row | L |
| "Beschluss laut DIP: " on each of up to 10 lines of one step | once, then the decisions as a list | W |
| `#plenarstellen` | `rows`: date, "Sitzung 19/223, Tagesordnungspunkt 1", number of Reden. The 287 Beratungen without an item (255 laws [m]) keep step, pages and "kein Tagesordnungspunkt zugeordnet" | L |
| Sentences on what is missing (Reden of a Beratung without an item, Sitzungen without Dossier) | stay, as notes in their section | – |
| `#redner`: 12, the rest folded | `data_table`: person with Fraktion bar, Reden as links, Zeichen; the rest stays folded (most: 403 people [m]) | L |
| `#abstimmungen` and its two further lists | `rows`; without the strip, because `votes.inverted` is NULL on most votes; description and result of each vote stay | L |
| `#dokumente` | `data_table`: number with its chamber ("BR-Drs. 460/26", 9,072 entries are the Bundesrat's [m]), kind, date, Urheber | L |
| Protokolle in `#dokumente`, one row per page range (37 rows for 8 Protokolle on `bill-290223`; 1,037 laws repeat one [m]) | a list of their own, one row per Protokoll with its pages as links | L |
| "Urheber der verknüpften Dokumente: …" | gone: the list below names them at each paper | W |
| "Weitere Vorgänge …" (most: 120 [m]) | `data_table`, folded above 12 with the count | L |
| `#quellen`: number of the Vorgang | `source_line` to a slip "DIP, Vorgang 276429", linked as the vote panel does | L |
| "S. 28579D–28581A" | "S. 28579 D bis 28581 A", as `DESIGN.md` writes it and the Dossier will | W |
| Tooltips (`render_parliamentary_term`, `render_bill_help_script`) | "Was die Schritte bedeuten: 1. Beratung, Gesetzesbeschluss, …", links to `sources.html#parlament-…`. The terms explained today outside the Verlauf (Fraktion, Sprechrolle, Tagesordnungspunkt, Drucksache, Gesetzgebung) join that sentence | L |
| No date of the data on the page | the Stand line of every converted page (`newest`) | L |

**Ids other pages link:** none. Only `bills/index.html` and `bills/bill-<id>.html` are linked (navigation, Daten, start page, Dossier, Puls). The six section ids stay. The targets this page links in the Dossiers (`#top-`, `#speech-`, `#vote-`) do not change.

## 2. Wording (pull request W)

In `bill_rows.py`, so `data/bills.json` changes with the page:
1. One event per step, title and day. What DIP gives under it are its `parts`: one per position, each with `places` (`label`, `href`) and `details` (`label`, `values`). A step whose parts share a single place names it in `source`, as before. With several, `source` is the Protokoll and links the Dossier. Two parts of an interrupted item are one place.
2. No "Plenarprotokoll" event. Each of the 4,344 has a step on the same day from the same Protokoll, and none is the latest step [m]. `BILL_STEP_RANK` loses the kind.
3. The labels of `details`: "Beschluss laut DIP" ("Beschlüsse laut DIP" for several), "Ausschüsse laut DIP", "Vermerk in DIP", and without values "In DIP als Nachtrag geführt" and "In DIP als Fortsetzung geführt".
4. Pages with a space before the quadrant and "bis" in a range.
5. `introduced_by` goes: nothing else reads it.

Check, done on 2027-01-02 over all 2,425 pages: `compare_page_content.py --multiset` finds no number and no link target that is gone from a page; counts fall where an entry was repeated. 202 links are new, each to the Dossier of a day with several places.

## 3. Look (pull request L)

Built on 2027-01-02, branch `claude/bills-restyle`. Compared over all 2,425 pages with those of pull request W: no link to a source, a Dossier or a person is gone. The glossary links went from one per mention to one sentence per page, "Was die Begriffe bedeuten: …". Gone as numbers are only counts of 0 and the running number before a Rede. The folder `bills/` takes 57 MB instead of 123 MB, and the longest page 27,337 px instead of 35,322 at 375 px.

- `bills.py` is rewritten on the components. `bills/` leaves the old shell, so the stylesheet, `render_bill_script`, `render_bill_help_script` and `render_parliamentary_term` go.
- The list is one page without paging or sorting: a folded group per year, months inside it, the newest year open. The year stays a select, now with "ohne Datum".
- A Verlauf of more than 50 steps stands by month (11 laws), a step of more than three parts folds them, and a table shows twelve rows before it folds the rest.
- `site.js` gets one block for the list: it folds accents and ß as today, wants every word, hides rows and empty years, opens the years with a hit while a search is on and restores them afterwards, and writes `?q=` and `?year=`. A year chosen is a step Back returns from; typing is none.
- New CSS only where no component fits, in one block "Gesetzesvorhaben".
- The module joins the restyled ones, so the source rules of `_support.NOT_RESTYLED` apply.
- `publication_state.py` scans the text of `bills.json`; the test of `render_parliamentary_term` in `test_render_html.py` goes with the function.

## 4. Tests

| Protects | Fails when |
|---|---|
| A budget day is one entry per step, with each Einzelplan, its link, decision and note | the day repeats, or an Einzelplan loses its part |
| A decision, a committee and a note each stand under their own label, once | a label is repeated or a value lost |
| A page with everything and one with nothing (no item, no vote, no Reden) | an empty part is silent |
| A title of 642 characters is whole on its page and cut on the list | it overflows or is cut |
| Every link from the fixture store reaches an id | a target moved |
| Without script all years can be opened, and the note says to open the years before the browser's search is used (a closed group is not searched in every browser) | the list needs the script, or the note promises a search that finds nothing |
| Browser: search by title, number, accents; a year opens and closes; 320, 375 and 1280 px, light, dark, print; targets 44 px | – |

By eye: `bill-290223` (longest), `bill-340172` (no item), `bill-276429` (many votes), `bill-327969` (642 characters in the title), the list.

## 5. Left out, with the runner-up

| Choice | Runner-up |
|---|---|
| "Dokumente" stays beside the Verlauf, which names the same papers by date | one list: the Urheber would move into the Verlauf |
| Votes without strip | the row of the archive, once every vote has a direction |
| Speakers in a table | the speaker row of the Dossier, which `claude/dossier-*` builds now |
| List without sorting by title or oldest first | the three orders of the old page; the search finds a title, and the years stand in order |
| The newest step first | oldest first, as the law went |

## What can't be undone

Nothing: the pages are rebuilt from the store. No figure of the dataset changes. `data/bills.json` changes its shape, and nothing but the page reads it.
