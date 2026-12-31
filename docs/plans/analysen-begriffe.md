# Begriffe over time: how often the plenary speaks about a topic, by words

Status: plan, 2026-12-30, before review. Todo: "Diskursanalyse: precomputed term series per Zusammenschluss and month".

## ELI5

The Politikfelder pages count what was on the agenda. This analysis counts words: how often do the Reden of each Fraktion say "Klimaschutz", "Klimawandel" and related words, in every 10,000 words? Each topic is a short, published list of word stems. A reader sees the list beside the chart, can check what it catches, and can leave a word out in the downloaded data and count again.

## Before → after

- Before: nothing on the site or in the export says how often a word falls.
- After, PR 1: `data/terms.json` (the lists), a counting rule in `scripts/terms.py`, the export tables `term_mentions` and `speech_words`, and the recipes `r14-begriffe-quartal` and `r15-begriffe-debatten`.
- After, PR 2: `analysen/begriffe.html` and one page per topic. The pages are built, but linked from nowhere and not in the navigation, until the owner has said yes to `docs/plans/begriffe-neutralitaet.md`.

## Measured on the baseline (61,787 Reden, 41.4 million words, 145 months)

- **Compounds.** `klima*` has 1,490 word forms and 36,052 hits. Forms with a lead word (163 forms, 972 hits) are partly the topic (Weltklima, EU-Klimaziel) and partly not (Geschäftsklimaindex, Betriebsklima).
- **A stem catches too much:** `flücht*` also takes "flüchtig", "Ausflüchte" and "verflüchtigt" (about 100 hits of 17,192).
- **Sides use different words.** Per 10,000 words, WP 18 to 21:

| Word | Union | SPD | AfD | FDP | Grüne | Linke | BSW | Regierung |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Klimakrise* | 0.04 | 0.18 | 0.09 | 0.04 | 1.93 | 0.39 | 0.00 | 0.40 |
| Klimawandel* | 0.62 | 1.10 | 0.79 | 0.65 | 0.46 | 1.20 | 0.00 | 1.16 |
| Kernkraft*, Kernenerg* | 0.91 | 0.19 | 3.53 | 0.65 | 0.06 | 0.09 | 0.00 | 0.22 |
| Atom* (Atomwaffen too) | 0.72 | 1.98 | 1.06 | 0.62 | 2.40 | 3.50 | 4.18 | 1.32 |
| Geflüchtet* | 0.15 | 0.81 | 0.13 | 0.38 | 1.49 | 1.40 | 0.22 | 0.51 |
| Massenmigration and the like | 0.01 | 0.01 | 0.98 | 0.01 | 0.01 | 0.01 | 0.00 | 0.01 |

- **Periods.** A group's month has a median of 37,600 words, and 69 of 923 have under 5,000. A group's quarter has a median of 102,652, and 10 of 342 have under 5,000.

## Big decisions

| | Choice | Runner-up, and why not |
|---|---|---|
| D1 What is a word | A run of letters. A hyphen separates, so "EU-Klimaziel" holds "Klimaziel". Case does not count | Words between spaces: "EU-Klimaziel" would need a rule of its own |
| D2 Matching | A pattern is a whole word or a stem with a star at its end (`klima*`). Lead words are listed (`weltklima*`). A topic has exceptions (`flüchtig*`), and an exception wins | `*klima*` with exceptions: every new compound such as Investitionsklima would slip in unseen |
| D3 Table | One row per Rede, topic and word form with its count (`term_mentions`) | One count per Rede and topic. Then nobody can see what a list catches or leave a word out |
| D4 Where | In the export only, built like `sitting_coverage` | In the store: a schema change and a replay for every edit of a list |
| D5 Denominator | Words of all Reden of the group in the period, in the count `sitting_coverage` publishes (words between spaces), as a table of its own, `speech_words` | A second way to count words, which would disagree with the published totals. Or a column in `speech_overview`, which `dossier` rewrites tonight |
| D6 Period | The quarter, within a Wahlperiode | The month the todo names first. One debate moves it, and a month without sittings leaves a hole. The table holds every Rede with its date, so a monthly series is one changed line of SQL |
| D7 Who | As r7, through `reden.REDEN_SQL` and `reden.GROUP_SQL` (`scripts/reden.py`, branch `claude/reden-module-dde794`): Fraktion or Gruppe of the Rede; Bundesregierung, Bundesrat and other roles on their own | |
| D8 Marks | As r7: a quarter with a cut or excluded sitting or over 2 % withheld words is hollow. A group's quarter under 10,000 words stands in the table only | Leaving incomplete quarters out: most of 2024 to 2026 would vanish |
| D9 The way to the Reden | Per quarter the Tagesordnungspunkte with the most hits, linked into the Dossiers, and a ready query for every single Rede | A ranking of Reden: it would read as a ranking of persons |
| D10 Topics | Klima, Migration und Asyl, Kernenergie, Rente, Wohnen, Digitalisierung | More topics later; each needs its own review |
| D11 Both sides' words | A list holds the words of every side for the same thing, and the page shows how the hits split over the words | One neutral word per topic: it would count one side's debate and miss the other's |

## Coverage

Only Reden count (ADR 0001 and 0002). 34 protocol files stop before the end of the day, and the missing Reden are not spread evenly over the Zusammenschlüsse. A rate per 10,000 words suffers less than a count, but the lost hours are the late debates. Such quarters carry the hollow mark, and the page names the number from `r13-fehlende-reden`.

## Tests

- The matching rule on compounds: Klimaschutz, EU-Klimaziel, Weltklimakonferenz yes; Geschäftsklimaindex, Betriebsklima, flüchtig no; a soft hyphen, an umlaut as two code points, upper case.
- `terms.json`: a stem without a star that matches nothing, a double pattern, an unknown key and an exception that hides a whole pattern each stop the build with a sentence.
- `term_mentions` against a count made another way on the baseline; the sum per topic equals r14's hits.
- `speech_words` summed per sitting equals `sitting_coverage.words_stored`.
- A quarter without a hit is 0, and a group without a Rede has no row.
- The page's figures are r14's rows, and no page, feed or navigation links the analysis.

## Failures

A list that changes after a release changes published figures: `terms.json` carries a version, the export names it, and the release note lists changed topics.

## What can't be undone

Nothing before publication. After it, a biased list has been read. That is why the owner's yes gates the link.
