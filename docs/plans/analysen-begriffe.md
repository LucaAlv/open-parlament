# Begriffe over time: how often the plenary speaks about a topic, by words

Status: plan, 2026-12-31, reviewed. Todo: "Diskursanalyse: precomputed term series per Zusammenschluss and month".

## ELI5

The Politikfelder pages count what was on the agenda. This analysis counts words: how often do the Reden of each Fraktion say "Klimaschutz", "Klimawandel" and related words, in every 10,000 words? Each topic is a short, published list of word stems. A reader sees the list beside the chart, can check what it catches, and can leave a word out in the downloaded data and count again.

## Before → after

- Before: nothing on the site or in the export says how often a word falls.
- After PR 1: the lists in `scripts/term_lists.json`, the counting rule in `scripts/terms.py`, the export tables `term_patterns`, `term_mentions` and `speech_words`, the recipes `r14-begriffe-quartal`, `r15-begriffe-debatten` and `r16-begriffe-woerter`, and the neutrality review of the lists.
- After PR 2: `analysen/begriffe.html` and one page per topic, linked from nowhere and not in the navigation until the owner says the pages may be read.

## Why it matters

The Politikfelder come from DIP's tags on the agenda, so they cannot show a topic that comes up in a debate about something else. Words can. Anyone can check a published list, which is not true of a topic model.

## What caused this work

The owner decided on 2026-09-30 for precomputed series instead of a search on the site, and on 2026-11-06 for term lists instead of a topic model, with the neutrality review as the gate to publication.

## Measured on the baseline before building (61,787 Reden, 42.2 million words, 145 months)

- **Compounds.** `klima*` has some 1,400 word forms and 36,000 hits. Forms with a lead word (163 forms, 972 hits) are partly the topic (Weltklima, EU-Klimaziel) and partly not (Geschäftsklimaindex, Betriebsklima).
- **A stem catches too much:** `flücht*` also takes "flüchtig", "Ausflüchte" and "verflüchtigt" (about 100 hits of 17,192).
- **Sides use different words.** Per 10,000 words, WP 18 to 21, in a first count that took a hyphenated word as one; the figures of the shipped rule are in `begriffe-neutralitaet.md`:

| Word | Union | SPD | AfD | FDP | Grüne | Linke | BSW | Regierung |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Klimakrise* | 0.04 | 0.18 | 0.09 | 0.04 | 1.93 | 0.39 | 0.00 | 0.40 |
| Klimawandel* | 0.62 | 1.10 | 0.79 | 0.65 | 0.46 | 1.20 | 0.00 | 1.16 |
| Kernkraft*, Kernenerg* | 0.91 | 0.19 | 3.53 | 0.65 | 0.06 | 0.09 | 0.00 | 0.22 |
| Atom* (Atomwaffen too) | 0.72 | 1.98 | 1.06 | 0.62 | 2.40 | 3.50 | 4.18 | 1.32 |
| Geflüchtet* | 0.15 | 0.81 | 0.13 | 0.38 | 1.49 | 1.40 | 0.22 | 0.51 |
| Massenmigration and the like | 0.01 | 0.01 | 0.98 | 0.01 | 0.01 | 0.01 | 0.00 | 0.01 |

- **Periods.** A group's month has a median of 38,290 words, and 69 of 923 have under 5,000. A group's quarter has a median of 104,308, and 10 of 342 have under 5,000.

## Big decisions

| | Choice | Runner-up, and why not |
|---|---|---|
| D1 What is a word | A run of letters and digits, so CO2 is one, also where many older protocols print "CO 2". A hyphen separates, so "EU-Klimaziel" holds "Klimaziel". Case does not count | Words between spaces: "EU-Klimaziel" would need a rule of its own |
| D2 Matching | A pattern is a whole word or a stem with a star at its end (`klima*`). Lead words are listed (`weltklima*`). A topic has exceptions (`flüchtig*`), and an exception wins | `*klima*` with exceptions: every new compound such as Investitionsklima would slip in unseen |
| D3 Table | One row per Rede, topic and word form with its count (`term_mentions`) | One count per Rede and topic. Then nobody can see what a list catches or leave a word out |
| D4 Where | In the export only, built like `sitting_coverage` | In the store: a schema change and a replay for every edit of a list |
| D5 Denominator | Words of all Reden of the group in the period, in the count `sitting_coverage` publishes (words between spaces), as a table of its own, `speech_words` | A second way to count words, which would disagree with the published totals. Or a column in `speech_overview`, which another branch is rewriting |
| D6 Period | The quarter, within a Wahlperiode | The month the todo names first. One debate moves it, and a month without sittings leaves a hole. The table holds every Rede with its date, so a monthly series is one changed line of SQL |
| D7 Who | As r7, through `reden.REDEN_SQL` and `reden.GROUP_SQL` (`scripts/reden.py`, branch `claude/reden-module-dde794`): Fraktion or Gruppe of the Rede; Bundesregierung, Bundesrat and other roles on their own | |
| D8 Marks | As r7: a quarter with a cut or excluded sitting or over 2 % withheld words is hollow. A group's quarter under 10,000 words stands in the table only | Leaving incomplete quarters out: most of 2024 to 2026 would vanish |
| D9 The way to the Reden | For each point of the chart (topic, Wahlperiode, quarter, group) the three Tagesordnungspunkte with that group's most hits, linked into the Dossiers, and a ready query for every single Rede of the point | A ranking of Reden: it would read as a ranking of persons |
| D10 Topics | Klima, Migration und Asyl, Kernenergie, Rente, Wohnen, Digitalisierung | More topics later; each needs its own review |
| D11 Both sides' words | A list holds the words of every side for the same thing, and the page shows how the hits split over the words | One neutral word per topic: it would count one side's debate and miss the other's |
| D12 What merging means | Merging PR 1 puts the lists, their counts and both recipes into the next export and onto the Daten page. So PR 1 brings `docs/plans/begriffe-neutralitaet.md` with it, and its first line says: merge only after a yes to that document | A switch that keeps the tables out of the export until then: a second state of the export that somebody has to remember, for a PR that can simply wait |
| D13 The lists in the download | A table `term_patterns` (topic, pattern, include or except) beside the counts | Only in the repository: the download would hold counts whose rule it does not state |

Bigger outcome (recommended off): a search over every word on the site, without a download. It takes an index of 41 million words in pieces a browser can load, and it was decided against on 2026-09-30 in favour of the SQLite download.

## Implementation plan

The plenary's words are in the store, but counting them needs a rule for German compounds. The one idea: count once per Rede, topic and word form while the export is written, and let plain SQL do the rest. New parts are one list file, one small module and three export tables. Nothing can be deleted. The store and its schema do not change, so no replay is needed.

**PR 1, export format 56** (needs the counting module and the recipes r12 and r13)
1. `scripts/terms.py`: load and check `scripts/term_lists.json`; `count(text)` gives the hits per topic and word form. One pass over a Rede; each distinct word form is looked up once and remembered.
2. `scripts/data_export.py`: write the three tables from the Reden of the export copy, words counted by the function `sitting_coverage` uses.
3. `scripts/data_recipes.py`: r14 (Wahlperiode, Quartal, Thema, Gruppe, Reden, Wörter, Treffer, per 10,000 words, the r7 marks) and r15 (per Thema, Wahlperiode, Quartal and Gruppe the three Tagesordnungspunkte with the most hits of that group, resumed TOPs joined as in r12). r16, added while building: the ten words of each topic a group says most, per Wahlperiode, so the page can show which word carries a value.
4. `scripts/data_manifest.py`: `scripts/term_lists.json` joins the hashed input files and `terms.py` the exporter hash, and the counts come from the same bytes that are hashed.
5. README, `docs/data-methods.md`, `docs/plans/begriffe-neutralitaet.md`, `TODOS.md`.

**PR 2** (stacked): the pages, drawn with the chart code of the Politikfelder pages, plus the split of hits over word forms.

### Coverage

Only Reden count (ADR 0001 and 0002). 34 protocol files stop before the end of the day, and the missing Reden are not spread evenly over the Zusammenschlüsse. A rate per 10,000 words suffers less than a count, but the lost hours are the late debates. Such quarters carry the hollow mark, and the page names the number from `r13-fehlende-reden`.

### Tests

- The matching rule on compounds: Klimaschutz, EU-Klimaziel, Weltklimakonferenz yes; Geschäftsklimaindex, Betriebsklima, flüchtig no; a soft hyphen, an umlaut as two code points, upper case.
- `term_lists.json`: a double pattern, an unknown key and an exception that hides a whole pattern each stop the build with a sentence. The real lists on a store without any of their words give 0 hits and a valid export.
- A changed list and a changed `terms.py` each make the export new; list bytes that differ from the cited commit are refused.
- r15 keeps a group's own debates where another group has more hits, and splits a quarter that spans two Wahlperioden.
- `term_mentions` against a count made another way on the baseline; the sum per topic equals r14's hits.
- `speech_words` summed per sitting equals `sitting_coverage.words_stored`.
- A quarter without a hit is 0, and a group without a Rede has no row.
- The page's figures are r14's rows, and no page, feed or navigation links the analysis.

### Failures

- A broken list (unknown key, double pattern, an exception that hides a whole pattern) stops the build with a sentence that names topic and pattern.
- A pattern without a hit on the full baseline is found in the review of the lists, not by the build: a small store or the one-debate demo cannot hold every word.
- A Rede without text counts 0 words and 0 hits, and is not in the denominator.
- A list that changes after a release changes published figures. `term_lists.json` carries a version, `term_patterns` ships the list, and the changes file `scripts/release_job.py` drafts names the list and each recipe whose result moved, not the changed topics.
- What a reader sees: a quarter without a sitting is a gap, a quarter without a hit is 0, a thin quarter is a table row that says why it is not drawn.

### Alternatives

- A topic model: no list to agree on, but nobody can recount it. Decided against.
- Counting inside SQL with `LIKE`: no word boundaries, no compounds, and minutes per query.
- SQLite's full-text index in the download: serves free search, but adds hundreds of megabytes and still needs the lists.

### Trade-offs

The export takes longer (one more pass over 42 million words, 67 seconds on a busy machine) and grows by 200,000 short rows. A list always misses words nobody thought of; the neutrality review says which are known.

### What can't be undone

Nothing before a release. After one, a biased list has been read and cited. That is why PR 1 waits for the owner's yes.

### What's still uncertain

- The final lists. They are proposed, with counts, in the neutrality review.
- Whether ten thousand words is the right lower limit for a drawn quarter. It hides 17 of 342 today.

## Review record
Read once by gpt-6.1-sol on 2026-12-31. The owner has not answered the brief: the run was unattended, and the yes that counts is the one to the neutrality review before PR 1 is merged.

- F1: fixed: the list is a hashed input of the export and `terms.py` part of the exporter hash, with tests for both.
- F2: fixed: a pattern without a hit no longer stops a build; the check runs on the baseline when a list is reviewed.
- F3: fixed: r15 ranks per topic, Wahlperiode, quarter and group, three debates each instead of five for the whole quarter.
