# The DIP position of every budget debate

Measured 2026-12-25 on the 813 sittings of the reference store, 114 of which have a position DIP notes a budget debate on. `validate_dip_protocol.budget_debate_positions` holds the rule and `match_debates` applies it on every replay, together with the one for the debated readings of a Gesetz, a motion or a report ([spoken-readings.md](spoken-readings.md)).

## What was missing

DIP has one position per debate of a budget: "1. Beratung (Einzelpläne)" or "2. Beratung (Einzelpläne)" of the budget bill, with a note ("Epl 05 - Auswärtiges Amt"). Its title is that of the bill, and the section of the debate often prints neither that title nor a Drucksache, so the usual rule (a shared page, and a title or Drucksache that fits) gave it no item. v0.49.48.0 matched by the note, but only for the 46 debates a `section` entry had split off. 343 others with 5,902 Reden held no position of their Einzelplan, and 341 of them none of the budget bill (WP 18: 77, WP 19: 113, WP 20: 99, WP 21: 54).

## The rule

1. **By number.** The item names an Einzelplan in its `top_id` or its heading, DIP's note names the same, and the two share a page. The number is compared, not the spelling: "Einzelplan 4" and "Einzelplan 04" are read alike. Of a list ("Einzelplan 32, 60") only the first number is read; DIP's note brings the others (rule 4). "Einzelplan 1.7" is the outline number I.7 and names none.
2. **By name.** The same for "Allgemeine Finanzdebatte" and "Schlussrunde" in the `top_id`.
3. **By pages, for those two debates only.** The opening debate and the last round of a first reading mostly stand under the item of the budget bill, which names no Einzelplan ("Tagesordnungspunkt 1"). The item is that debate if its Reden begin on more than one page and all of those pages lie inside the position. That holds for 16 items with 249 Reden, each read, and no other item lies inside such a position: the opening debates of 18/28, 18/119, 18/185, 19/31 and 19/110, and the last rounds of 18/122, 19/34, 19/50, 19/113, 19/181, 20/26, 20/52, 20/120, 21/19, 21/29 and 21/94.
4. **Debated together.** Where the note says so ("Epl 07 - … (zusammenberaten mit Epl 19, Rednerliste s. dort)", "Allgemeine Finanzdebatte (einschl. Epl 08, 20, 32, 60)"), the item holds the positions of all of them.
5. **The bill for the whole day.** With the position of its Einzelplan, a debate gets those of the budget bill and the Finanzplan that cover the day, whose notes send the reader to the Einzelpläne for the speakers.

470 items with 8,007 Reden are budget debates by this rule: 454 by number or name, 16 by pages. Three items without a Rede (18/41, Einzelpläne 01 to 03) have theirs through `between_pages` (`docs/plans/split-sections.md`).

## Why a replay only adds

A replay keeps the DIP matches a report was given when it was fetched. Matching all 813 sittings anew would add 180 more links to 64 items in 25 sittings, none of them a budget debate (20/97, 19/161, 20/210): their pages or headings were corrected after the fetch. Whether each of those is right is a question of its own (`docs/data-methods.md`, "Vorgänge und Tagesordnungspunkte").

So `match_debates` runs after every replay, in every sitting, but only on items the rule finds a position for. It adds to what they hold and takes nothing away. A second replay changes nothing. The Drucksachen of the budget bills come from the cache of the Vorgang Drucksachen. That cache leaves out the current Wahlperiode, so for WP 21 they come from the reports that already hold them (`build_site.budget_drucksachen`).

`build_site.stale_causes` names a report "budget" when a debate in it lacks a position the rule finds in the report's own DIP records. An online run then reads that sitting again.

## Votes

A budget debate now holds the bill, and with it all papers of the bill. These papers say nothing about which debate of the day a vote belongs to. If they counted, votes 703 and 704 (19/197) and 961 (21/25) would leave their item or gain a second one. So a position given by this rule is marked `budget_debate` in the report, and `vote_links` reads neither its Drucksachen nor its title as evidence. With that, no vote link moves.

## What still has no position

- **20/151, Einzelplan 10 (21 Reden):** DIP's note on that position is empty. The item holds the position by its pages and heading, and the budget bill with it, so its Reden count.
- **90 items that name an Einzelplan and have no Rede:** they have no pages, so nothing says where they meet DIP's position. 66 are parts of a second reading that were voted on without a debate, or whose debate stands under another item (Einzelplan 01, 02, 03, 32 and 60, or 06 to 08). The other 24 are reports of the Haushaltsausschuss and bills whose heading mentions an Einzelplan. No Rede is missing from a bill's page because of them.
- **19/180 Tagesordnungspunkt 4 and 21/102 Tagesordnungspunkt 39 (one Rede each):** no budget debates. Their heading mentions an Einzelplan.
- **21/25, Einzelplan 07:** has its positions, but the Vorgang 325734 (an Entschließungsantrag beraten with it) brings no Drucksachen offline. An online run fetches them.

## Figures that move

Both sides are offline rebuilds of the same copy of the store on 2026-12-25 (813 sittings); old is v0.49.48.0. Unchanged, row by row: Reden (61,786), Beiträge (46,742), characters (292,111,768), agenda items (8,395), votes (742) with every member and total, vote links (713) and withheld units (99). Replaying the new store again changes nothing, and replaying a store v0.49.48.0 has rebuilt gives the same DIP records.

| Figure | Old | New | Reason |
|---|---|---|---|
| Budget debates without the position of their Einzelplan | 343 (5,902 Reden) | 0 | counted by the script that found the 343 |
| `agenda_item_positions` | 11,882 | 13,049 | 1,175 more, all on budget debates. 8 fewer, on six third readings (18/44, 18/204, 19/66, 20/71, 21/25, 21/45): they held the second reading's position for the day, which ends on the page they begin on. While no other item held it, `vote_links.item_positions` left it there. Each keeps the bill's "3. Beratung" |
| `agenda_item_documents` | 60,643 | 74,846 | the papers of the bill and the Finanzplan on each debate; none gone |
| – from a position that only touches the item | 19 on 5 items | 35 on 11 | the Finanzplan's papers stay on those six third readings |
| `proceeding_positions`, `proceedings`, `documents` | 16,469, 10,062, 27,313 | 16,547, 10,068, 27,320 | the Finanzplan 2020 to 2024 and five Entschließungsanträge had no item before |
| Bill positions without an item | 4,760 of 7,366 | 4,298 | |
| Bills without any item | 899 of 2,420 | 898 | the Haushaltsbegleitgesetz 2014, debated with the opening of 18/28 |
| `agenda_item_politikfelder`, `untagged` | 1,049 | 1,035 | 14 opening debates and last rounds have the field of the budget bill, Wirtschaft & Finanzen, as the others did |
| – `sachgebiet` / `drucksache` / `einzelplan` | 10,180 / 2,628 / 648 | 10,196 / 2,627 / 647 | those 14, 18/28 Tagesordnungspunkt 1, and 20/183 "Allgemeine Finanzdebatte, Einzelplan 08", whose field stays the same |
| Pages with other text | – | 20 of 2,420 in `bills/`, 95 of 813 in `protocols/` | none in `abgeordnete/` |
| Kind of paper on `votes/index.html` | "–" 14 times, "Beschlussempfehlung" once | "Gesetzentwurf" 12 times, "Antrag" twice, "Unterrichtung" once | the item of the vote now holds the paper. "Unterrichtung" is a vote of 2018-07-04 for which bundestag.de prints 19/1077 instead of 19/1700 (TODOS.md) |

Reden on the pages of the budget bills and of the Finanzpläne (`agenda_item_positions`):

| Haushaltsgesetz | Old | New | Finanzplan | Old | New |
|---|---|---|---|---|---|
| 2014 | 168 | 422 | 2013 to 2017 | 171 | 408 |
| 2015 | 193 | 405 | 2014 to 2018 | 180 | 392 |
| 2016 | 175 | 401 | 2015 to 2019 | 162 | 388 |
| 2017 | 75 | 425 | 2016 to 2020 | 61 | 411 |
| 2018 | 94 | 521 | 2017 to 2021 | 79 | 506 |
| 2019 | 16 | 525 | 2018 to 2022 | 1 | 510 |
| 2020 | 32 | 543 | 2019 to 2023 | 16 | 527 |
| 2021 | 16 | 549 | 2020 to 2024 | 0 | 260 |
| 2022 | 19 | 663 | 2021 to 2025 | 1 | 645 |
| 2023 | 19 | 678 | 2022 to 2026 | 1 | 660 |
| 2024 | 303 | 708 | 2023 to 2027 | 303 | 708 |
| 2025, WP 20 (first reading only) | 1 | 336 | 2024 to 2028, WP 20 | 1 | 336 |
| 2025, WP 21 | 309 | 675 | 2024 to 2028, WP 21 | 290 | 657 |
| 2026 | 278 | 708 | 2025 to 2029 | 278 | 690 |
| 2027 | 378 | 705 | 2026 to 2030 | 345 | 687 |

A Finanzplan has fewer because it is not part of the third reading. For the one of 2020 to 2024 DIP lists no position in the first reading at all (19/178 to 19/181).

Share of the plenum per Politikfeld (recipe r7, `plenum_zeichen_prozent`; 20 of 238 values move, two per year, by the 14 debates that had no field):

| Year | Wirtschaft & Finanzen, old | New | Without a field, old | New |
|---|---|---|---|---|
| 2014 | 25.7 | 26.2 | 6.3 | 5.9 |
| 2015 | 30.1 | 31.1 | 1.8 | 0.8 |
| 2018 | 24.5 | 25.3 | 6.4 | 5.7 |
| 2019 | 30.3 | 30.6 | 1.3 | 0.9 |
| 2020 | 31.4 | 31.7 | 1.3 | 0.9 |
| 2022 | 28.8 | 29.7 | 5.8 | 4.9 |
| 2023 | 29.4 | 29.7 | 1.8 | 1.4 |
| 2024 | 29.8 | 30.2 | 1.9 | 1.5 |
| 2025 (WP 21) | 26.1 | 26.6 | 7.9 | 7.4 |
| 2026 | 28.7 | 29.1 | 1.3 | 0.9 |

Stored facts: one value moves, ten may now be published, none less.

- **Most debated Vorgang, November 2022:** 16 → 18 Reden. It is now the Haushaltsgesetz 2023, by its third reading in 20/71; before, an Antrag in 20/66. That third reading held the second reading's position, and with it the Finanzplan, so it counted as a debate on two Vorgänge. The fact may now be published. Four other months get another percentile by it.
- **Longest debate of the week,** same value, but now with a topic and so publishable: 2016-W36, 2019-W37, 2020-W40, 2022-W12, 2022-W36, 2023-W36, 2025-W28, 2025-W39 and 2026-W37. Each is the debate on Einzelplan 04 (Bundeskanzler and Bundeskanzleramt) in a first reading.
