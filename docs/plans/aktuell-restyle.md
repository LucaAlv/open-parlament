# Aktuell after DESIGN.md

Restyle step of row 7 in `docs/plans/render-layer-and-order.md` ("the render plan"). Aktuell is `puls.html`, written by `scripts/render/pages/puls.py`. The page already reads the store (A4 slice 6).

[m]: measured on 2027-01-02 on the store of that day (816 Sitzungen, 750 votes), on the page for KW 51/2026.

## ELI5

Aktuell tells a returning visitor what the last Sitzungswoche was about. It has the old look: cards inside cards, pills, colours that mean nothing, and words that depend on the day the page was built. Two pull requests change that. The first changes words on the old look. The second changes the look and leaves the words, apart from the list in section 4.

## Before → after

| | Today | After |
|---|---|---|
| Heading | "Was der Bundestag in KW 51/2026 verhandelt hat", four wordings by build day | "Letzte Sitzungswoche: KW 51/2026", one wording |
| Age of the data | "vor 2 Wochen", "Auswertung vom", "Woche läuft", "Nicht aktuell" after four weeks, all fixed at build | the Stand line, whose age the browser works out |
| First screen at 375 px | heading, chips, facts, cut note | heading, Stand line, next planned Sitzungswoche, newest vote, title of the largest item |
| Newest vote | not on the page, only counts per Sitzung | a Vote lead, also in a week without a vote |
| Own CSS | about 480 lines, one inline script for the filter, one for the calendar | none; `site.css` and `site.js` |
| Sparkline | bars, and a table in a fold that scrolls on phones | one line per week with its figures in words, no table needed |

## Decisions

1. **The order on the page follows "Return mode rules" in `DESIGN.md`:** heading, Stand line, next planned Sitzungswoche, newest vote, largest item. The sentence on the delay stands below them.
2. **The Politikfeld filter goes, the Politikfelder stay as text in every row.** Over all 279 stored weeks the list has 1 to 8 rows [m], which a reader scans faster than they set a filter, and the filter would stand above the largest item and push it off the first screen. Runner-up: a select above the rows, because this is the only place that looks up a week by topic.
3. **"Wer sprach" becomes names with their Fraktion bar and a count,** in the order of the seats. The stacked bar tells its parts apart by colour alone, which `DESIGN.md` rules out.
4. **The five cards become sections on the ground.** Figures to compare are tables, the Redeanteil and the weeks are share lines.
5. **No release, no overdue gap.** The due date comes with the release job. Until then the Stand line says "lokaler Build", like every other page.
6. **A vote whose direction is not established** takes the wording recommended in `docs/plans/vote-page-states.md` (a): the Beschlussempfehlung is named, and one sentence says what is not known. The ballots are drawn either way, because a card shows what was cast. `strip()` refuses a vote without a direction on purpose, so the Vote lead says itself which votes may be drawn: a vote on the Vorlage itself (454 votes, `derive.abstimmungsgegenstand`) has no recommendation that could be inverted and is drawn plain; only a Beschlussempfehlung of unknown direction gets the sentence. It reads "Ob sie die Annahme oder die Ablehnung empfahl, konnten wir nicht eindeutig zuordnen." and names no Antrag, because 7 of the 8 votes that get it concern none (Wahleinsprüche, the Vermittlungsausschuss, an Unterrichtung). 14 votes name no subject the rule knows; they read as in the votes archive, the bare result and the ballots.
7. **The newest vote** is the latest date and, among votes of one day, the first on the Bundestag's list (`rank`). That list mostly runs newest first [m], so it is the last vote of the day. A 2. Lesung gives way to the 3. Lesung of the same law on that day, which the list can put below it (votes 1049 and 1050).
8. **A group of equal motions keeps its equal weight.** KW 51/2026 opens with five Anträge of which none may lead. The heading is the type label with the link ("Antrag · Beratung · 5 Anträge gemeinsam"), the titles follow as a list of equals.
9. **Order of the sections:** newest vote, "Meiste Reden", "Sitzungen", Wochenvergleich. The Sitzungen stand below the topics, because the largest item belongs on the first screen.

## 1. Inventory

| Part today | Becomes | PR |
|---|---|---|
| Header, footer with its own nav, theme script | `shell.page(active="pulse")`; `data_note` "Das XML-Protokoll gilt als maßgeblich." | 2 |
| Eyebrow "Wochenübersicht" and `<title>` | gone; the title reads "open-parlament · Aktuell" | 1 |
| h1, four wordings | "Letzte Sitzungswoche: KW 51/2026"; for a week chosen with `--week` while a newer one is stored "Ausgewählte Sitzungswoche: KW 24/2026" | 1 |
| Flag "Nicht aktuell", `STALE_AFTER_WEEKS`, "Auswertung vom", "Woche läuft", "vor N Wochen" | gone; the Stand line | 1, 2 |
| Chips, one per Sitzung | section "Sitzungen", one row each, newest first: date, number, its Reden, Tagesordnungspunkte and votes | 2 |
| Facts line (Reden, Tagesordnungspunkte, Sitzungen, last Protokoll) | the same figures as a note in "Sitzungen" | 1, 2 |
| Cut note of the head | the same sentence, as a note under the figures it qualifies | 2 |
| Links "Wochenvergleich" and "Neuestes Protokoll" | gone: the second names the last Protokoll of the shown week, which is false for a chosen older week, and the Sitzungen are linked beside it | 1 |
| Line on the next Sitzungswoche (`sitzungskalender.py`) | the same mechanism; "Nächste geplante Sitzungswoche:" and "Geplante Sitzungswoche:" | 1, script to `site.js` in 2 |
| Radar rows `#thema-<n>` | `lists.rows` with the date first, the title as heading, a share line, the speakers by Fraktion | 2 |
| Trace "Fortgesetzt: … → …", sibling titles, "namentlich abgestimmt" | the same, in the row | 2 |
| Method note of the radar with its denominator, cut note of the radar | the same sentences, as notes under the heading | 2 |
| Note on Sitzungen without a date | the same sentence, in "Sitzungen" | 2 |
| Politikfeld filter and chips | the tags as text | 2 |
| KI-Zusammenfassung in a row | gone: not in v1, the store holds none | 2 |
| "Außerdem, nicht als Thema gerankt" | the same sentence as a note | 2 |
| "Verglichen werden …", each week's missing Sitzungen, the weekdays both weeks share | the same sentences above the table; without them its figures contradict "Sitzungen" | 2 |
| Wochenpuls (three tiles) | table: this week, the week before, the change | 2 |
| Sparkline and "Verlauf als Tabelle" | "Reden je Woche": one share line per week, with the missing Reden in words | 2 |
| Redeanteil with its shift in percentage points | share lines in the Fraktion's colour, in seat order, the shift in words; a Fraktion the Wahlperiode's seat order does not name (FDP beside a week of the 21.) follows by its share, then the other roles in `f-none` | 2 |
| Debattenprofil | table, each type linked to its explanation | 2 |
| "Wieder auf der Tagesordnung" | `lists.rows`, date of the latest call first, both calls linked | 2 |
| Votes card `#abstimmungen` | the sentence under the Vote lead and the counts in the Sitzung rows | 2 |
| `render_pulse_shell` (empty store, no date) | a `gap` | 2 |

**Ids other pages link:** none. The built site holds no link to `puls.html#…` [m]. `wochenvergleich`, `thema-<n>` and `abstimmungen` stay, because they cost nothing.

**Links out** keep their targets: `#top-<index>`, `#sitting-votes`, `#cut-gap-title`, `sources.html#<type>`, `bundestag.html#abstimmen`. The Vote lead links the vote's panel in the Dossier; the page of its own comes after the merge.

## 2. The states of a week

| State | What stands on the page |
|---|---|
| Finished | the sentence on the delay, word for word from `DESIGN.md` |
| Newest stored Sitzung lies before the last planned day of its week | instead of it: "Geplant ist die Sitzungswoche bis 18. Dezember 2026, die neueste ausgewertete Sitzung ist vom 16.12.2026." True on any day, so it does not go stale, and true where an earlier Sitzung of the week is missing. The start page prints it too |
| Not in the calendar, or no calendar | the sentence on the delay |
| A Sitzung inside the week is missing | "2 von 3 Sitzungen (nur Sitzungen mit Dossier)" in the facts and in the lines of the weeks, as today |
| The feature `votes` is off | no Vote lead, no sentence on votes, as today's card |
| A Protokoll cut short | the cut notes, wording unchanged, at the figures they qualify |
| No vote in the week | "In KW 48/2026 gab es keine namentliche Abstimmung." and the newest vote below its older date. Where the search for votes is unfinished or the last planned day has no stored Sitzung: "Die Abstimmungen aus KW 48/2026 sind noch nicht vollständig abgerufen." Where only a Sitzung is missing, or nothing lists them, the sentence speaks of the "Sitzungen mit Dossier", because a missing one need not come (18/20 is excluded for good) |
| No vote in the store | a gap in place of the Vote lead |
| No week before within reach | the figures without a comparison, and why |
| No store, or no dated Sitzung | a gap and a link to Sitzungen |

All 22 weeks of the 2026 calendar that the store holds ended with a Sitzung on the last planned day [m], so the second state stands for an unfinished week and not for a week that ended early.

## 3. New code

- `components/vote_lead.py`: `vote_lead()`, plain values in, `Html` out. A module of its own, because the vote pages change `components/votes.py` at the same time.
- `features/votes.py`: `newest_vote()` and the verdict in words, beside `render_result_badge`, which keeps its wording.
- `lists.py`: `fraktion_counts()`, names with bar and count in one line.
- `site.js`: the calendar line. `sitzungskalender.render_next_sitting` returns `Html`.
- `render_html.py` loses what only Puls called: `render_delta`, `render_sparkline`, `render_sparkline_table`, `sparkline_cut_legend`, `render_share_shift`, `render_type_mix`.

## 4. Order of work

**PR 1, words.** On the old look. Also: "→ 2. Beratung diese Woche" becomes "in KW 51/2026", "Aktuelle Stunde · Aktuelle Stunde" is printed once, "bisher" goes, the planned weeks that the store holds no longer count as "noch nicht ausgewertet" (item 5 of "Puls outward"; the embedded weeks carry the mark, because the browser counts again), a reader inside the shown week gets the planned week after it, and "DIP-API-Daten ergänzen jede Sitzung" goes from three pages. The other places that name the page follow in the same pull request: the feed's channel title, the old header's nav, the query texts on Daten, and the week line of the start page, which gets one wording too. The count of open weeks reads "Seit KW 24 ist 1 geplante Sitzungswoche vergangen, die hier noch nicht ausgewertet ist", because the calendar can list more that are held.

**PR 2, look.** `compare_page_content.py` between the pages of PR 1 and PR 2, every difference explained by the inventory. New words are only: the Vote lead, the sentence on votes, the headings of the tables, the per-Sitzung counts (the ones `overview.html` prints).

**Done:** tests, the browser check, and a look at 375 and 1280 px, light and dark, for a finished week, an unfinished one, one with a cut Protokoll and no week at all.

Registers to update in PR 2: `NOT_RESTYLED`, `code_rules_baseline.json`, "Not built yet" for the Vote lead in `DESIGN.md`, `specimen.py`, the three browser checks of the page, `docs/project-documentation.md`, README, CONTRIBUTING.

## Not in this plan

The overdue gap and the release in the Stand line (release work), the Zitieren line (`DESIGN.md` does not ask for it here), links to the vote pages (after the merge), the figures themselves.
