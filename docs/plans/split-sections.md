# Sections of the XML that hold several debates

Read 2026-12-24 and 2026-12-25 on the 813 XML files of the reference store. The error is E25 in `docs/source-errors.md`; the borders are the `section` entries of `scripts/reviewed_units.json`, and `validate_dip_protocol.split_sections` applies them.

## Why a reviewed list and not a rule

- The Inhaltsverzeichnis alone is no safe sign of a border. It also changes its title inside one debate: 19/33 lists the last two speakers of a debate under the next one (E20), 21/6 has shifted names (E21), 20/54 lists single Reden elsewhere.
- In the second reading of a budget it shows no border at all: every debate of the day is listed under "Tagesordnungspunkt II" or "Tagesordnungspunkt I". Only the chair's call and the printed heading part them.
- A call alone is no safe sign either. The chair also announces an item early (18/56), breaks off (19/178), or comes back to an earlier item for the result of a vote (19/153 to 19/223, 20/38).

So each border was read, and an entry quotes the words the new debate begins with. If the XML of a sitting changes there, the entry no longer fits and the run stops.

## What an entry does

- **`begins` with words:** everything from the paragraph that opens with them becomes a Tagesordnungspunkt of its own, `item` its `top-id`. The paragraph stands after the last word of the Rede before: at the end of that `<rede>`, or loose in the section.
- **The next section already has that `top-id` and prints no heading:** the part joins it (19/4, Tagesordnungspunkt 3).
- **`begins` empty:** the first debate of the section stands under a wrong `top-id`; the item is renamed. The report keeps the printed one as `source_top_id`.
- **The section begins without a debate** (18/50: the budget bill is called and nobody speaks to it; 19/143: 16 votes): the first item keeps the heading and has no Rede.
- **Pages of the item before a border:** what is voted on after its last Rede stands before the next debate (18/36 and 18/221: the 3. Beratung), and an item without a Rede has no page range at all. So the parser notes `between_pages`, from the last page a Rede up to there begins on to the first page of the debate split off, and `overlaps` matches DIP positions by them too. Every item without a Rede since the last one gets them, for they can all stand there (18/30: nine). A title alone does not claim a position whose Drucksache only another item prints (18/30: Tagesordnungspunkt 5, the election of a Kommission, against Tagesordnungspunkt 8 on another Kommission). The report does not keep these pages.
- **Budget debates split off** print no heading and no Drucksache, so nothing but DIP's own note ("Epl 05 - Auswärtiges Amt", "Schlussrunde") names their position. `budget_debate_positions` matches by it, and adds the positions of the budget bill and the Finanzplan for the whole day. The item that keeps the bill's heading and has no Rede does not hold the position of the Einzelplan that begins on its page.
- Rede ids, texts, kinds, pages and speakers do not change. Only the item does. A Fragestunde turn has no Rede id and goes by its place in the item, so 317 turns of 18/19 and 18/53 get another id, and 292 of the old ids now name another turn. The person bound to an id is dropped where the turn now under it names no known person (`person_registry.unbind`; two turns of 18/19).

## Labels

- The label is the one the Inhaltsverzeichnis gives, in the spelling the store uses for a `top-id`: "Einzelplan 16", "Tagesordnungspunkt 29", "Schlussrunde".
- **First reading of a budget:** the heading of the Haushaltsgesetz stays on "Tagesordnungspunkt 1", and each Geschäftsbereich gets its "Einzelplan NN", as in the sittings whose XML parts the day itself (18/186, 19/32, 20/24 and most later ones). Where the day begins with a Geschäftsbereich, "Tagesordnungspunkt 1" has no Rede.
- **The "Allgemeine Finanzdebatte" stays with "Tagesordnungspunkt 1"** (18/28, 18/119, 18/185, 19/31). It is the debate on the minister's speech that opens it, and the chair calls nothing between the two. In 18/49 the two stay apart, because there the XML prints no section and the Inhaltsverzeichnis was all there was.
- **Second reading of a budget:** each debate keeps "Tagesordnungspunkt II", "Tagesordnungspunkt I" or its "(Fortsetzung)", as the debates the XML parts itself in the same sittings do. The Einzelplan stands in the heading, printed after the chair's call.

## Split or renamed: 55 sittings

87 borders in 39 sittings and 22 wrong or incomplete `top-id`s in 21 sittings, 16 of which have no border. They add 86 items, and in 19/4 the part joins the next section. 1,228 Reden stand under another item, 1,033 of them also under another label. Another 42 Reden (16 in 18/41, 14 in 18/43, 12 in 18/70) keep their debate, but its item has a new number in the sitting and therefore a new id.

18/18, 18/19, 18/26, 18/28, 18/29, 18/30, 18/31, 18/33, 18/36, 18/41, 18/42, 18/43, 18/45, 18/47, 18/49, 18/50, 18/51, 18/52, 18/53, 18/60, 18/68, 18/69, 18/70, 18/95, 18/119, 18/120, 18/121, 18/122, 18/185, 18/188, 18/193, 18/212, 18/221, 19/4, 19/18, 19/31, 19/46, 19/98, 19/143. Only renamed: 19/110, 19/124, 19/146, 19/212, 19/213, 19/230, 20/17, 20/32, 20/56, 20/79, 20/154, 20/186, 21/29, 21/78, 21/84 (twice), 21/92.

- **How they were found:** first by the number in the chair's call against the `top-id`. That misses a Zusatzpunkt filed under the Tagesordnungspunkt of the same number and a debate printed after the close of the sitting. A second search over all 813 files compared kind and number, for every run of Reden the Inhaltsverzeichnis lists elsewhere, and looked for heading lines after "(Schluss: … Uhr)". A third compared the number the heading prints with the `top-id`. The last two found 18/33 (twice), 18/45 and nine wrong names. A second reading without knowledge of the first confirmed every entry and found seven more places: the border after Einzelplan 03 in 18/41, which nobody speaks to, and the names of 19/110, 20/154, 20/186, 21/29, 21/84 (Tagesordnungspunkt 33) and 21/92. Names without a number and without a Rede stay open (TODOS.md, "Misfiled debates").

- **18/60, Tagesordnungspunkt 5** has no call in the XML: its heading follows the close of the sitting inside the last Rede of Tagesordnungspunkt 19. The Inhaltsverzeichnis and the pages (5535 to 5550) show the border.
- **18/51, Einzelplan 11:** the Inhaltsverzeichnis lists the 12 Reden only under "Tagesordnungspunkt 1: (Fortsetzung)". The chair calls the Einzelplan. A comparison of item and Inhaltsverzeichnis therefore keeps listing these 12.

## Read and not split

- **Only Erklärungen, no Rede:** 18/23, Zusatzpunkte 7 and 8, called in the section of Zusatzpunkt 4.
- **Items called together:** 19/170, 19/229 and many more. The Inhaltsverzeichnis lists the Reden of a debate on "Tagesordnungspunkt 5 und Zusatzpunkt 2" under the later one.
- **One debate, held by subject:** 18/196 (two items debated together). Until 2027-01-02 also the Aussprache on a Regierungserklärung (18/10, 18/11, 18/12, 21/3, 21/4, 21/5). It is split since, at 21 calls: DIP gives each block a position, the XML of WP 19 and 20 prints each as a section, and only a block of its own can have its Politikfelder.
- **The Inhaltsverzeichnis is the wrong side:** 20/185 and 19/33. In 19/33 the chair names `ID193305200` and `ID193306900` as the last speakers of the debate they stand in.
- **No border at the call:** 18/56 (the Fragestunde has its own section), 19/178 (the chair breaks off; Einzelplan 10 has its own section), 19/46 Einzelplan 30 (the Einzelpläne 32 and 60 follow without a debate).
- **Part of the same item:** 18/215, 19/83 and 19/134 (Geschäftsordnung or Erklärungen on the item under debate).
- **A Redner, not the chair, names the Einzelplan:** 20/24, 20/42, 20/120, 21/23, 21/93, 21/113.
- **Single Reden the Inhaltsverzeichnis lists elsewhere:** 19/65, 19/68, 19/158, 19/162, 19/195, 20/6, 20/31, 20/54, 21/6. Not a second debate, and only the two of 20/54 are surely misfiled; TODOS.md, "Single Reden that stand under another Tagesordnungspunkt than the Inhaltsverzeichnis names".

## Figures that move

Both sides are offline rebuilds of the same copy of the store on 2026-12-25 (813 sittings); old is v0.49.47.0. The cache of the new side holds the twelve answers DIP gave on 2026-12-25 for papers and Vorgänge the debates now apart name; the reference store holds them too since that day. Unchanged: Reden (61,786), Beiträge (46,742), votes (742) with every member and total, characters (292,111,768) and withheld units.

| Figure | Old | New | Reason |
|---|---|---|---|
| `agenda_items` | 8,309 | 8,395 | 87 borders; in 19/4 the part joins an item that exists |
| – without a heading | 389 | 435 | debates of a first budget reading, for which the XML prints none |
| – second or later of their `top_id` | 171 | 189 | debates of a second budget reading keep "Tagesordnungspunkt II" |
| `agenda_item_votes` | 709 | 713 | 282 (18/42), 298 (18/47), 450 (18/212) and 490 (19/4) find their item; 261 moves from "Einzelplan 15" to Tagesordnungspunkt 6 of 18/30 |
| `vote_link_reviews` | 2 | 1 | the link of 282 to a wrong item no longer arises, so none is dropped |
| `agenda_item_positions` | 11,687 | 11,882 | none lost. Split budget debates get the position of their Einzelplan and those of the budget bill and the Finanzplan for the day (`budget_debate_positions`); 12 items without a Rede before a split get the 51 positions that stand there (`between_pages`); the other new ones match by the pages, heading or Drucksachen of their own debate |
| `agenda_item_documents` | 58,193 | 60,643 | 2,388 more from DIP, most of them the papers of the budget bill on each of its debates, and 65 printed Drucksachen that stand under two debates of a section. Three links go: 18/42 Tagesordnungspunkt IV listed the papers of the mission debated before it (MINUSMA), which keep their own item |
| `proceedings`, `proceeding_positions`, `documents` | 10,024, 16,403, 27,277 | 10,062, 16,469, 27,313 | come with those positions |
| `agenda_item_politikfelder` | 14,378 | 14,505 | each debate has its own fields |
| – `einzelplan` / `sachgebiet` / `drucksache` / `untagged` | 485 / 10,198 / 2,644 / 1,051 | 648 / 10,180 / 2,628 / 1,049 | a debate named after an Einzelplan takes its fields from it, before the budget bill (`tags_for_agenda_item`); items that get positions take theirs from the Vorgang instead of the printed Drucksachen |
| Reden an item–Inhaltsverzeichnis comparison lists | 840 in 59 sittings | 350 in 40 | the rest are calls of two items together and names of budget items |
| Pages with other text | – | 32 of 2,420 in `bills/`, 825 of 6,209 in `abgeordnete/`, 68 of 813 in `protocols/` | persons, Reden and Tagesordnungspunkte of the debates that moved; the number of pages is unchanged |

Reden on the pages of the budget bills (`agenda_item_positions`):

| Haushaltsgesetz | Old | New | Finanzplan | Old | New |
|---|---|---|---|---|---|
| 2014 | 14 | 168 | 2013 to 2017 | 0 | 171 |
| 2015 | 129 | 193 | 2014 to 2018 | 116 | 180 |
| 2016 | 90 | 175 | 2015 to 2019 | 77 | 162 |
| 2017 | 64 | 75 | 2016 to 2020 | 50 | 61 |
| 2018 | 79 | 94 | 2017 to 2021 | 64 | 79 |

They still listed too few: 343 budget debates had no link to the position of their Einzelplan, and 341 of them none to the budget bill. `docs/plans/budget-debates.md` gives them theirs.

Share of the plenum per Politikfeld (recipe r7, `plenum_zeichen_prozent`; 91 of 238 values move). Until 2020, those of at least one point and the largest of 2016, all from debates split off or renamed:

| Year | Politikfeld | Old | New | Reason |
|---|---|---|---|---|
| 2014 | Wirtschaft & Finanzen | 33.6 | 25.7 | whole days of the budgets 2014 and 2015 had the fields of the Haushaltsgesetz; each debate now has those of its Einzelplan |
| 2014 | Soziales | 21.9 | 25.1 | Einzelpläne 11 and 17 in 18/30, 18/41 and 18/51 |
| 2014 | Außenpolitik | 29.4 | 24.9 | 18/41, 18/69, 18/30 and 18/42: other debates stood under the item of the Auswärtiges Amt or of a mission |
| 2014 | Staat & Demokratie | 12.7 | 10.9 | 18/69 and 18/68: other debates stood under the Bundeskanzleramt or another item with this field |
| 2014 | Verteidigung | 11.9 | 10.1 | 18/42 and 18/30: other debates stood under Verteidigung |
| 2014 | Gesundheit | 4.1 | 5.6 | Einzelplan 15 in 18/30, 18/41, 18/49 and 18/68 |
| 2014 | Innere Sicherheit | 3.0 | 4.3 | Einzelplan 06 in 18/28, 18/43 and 18/68 |
| 2014 | Migration | 4.5 | 5.7 | the same debates |
| 2015 | Wirtschaft & Finanzen | 33.5 | 30.1 | budget 2016, as for 2014 |
| 2015 | without a field | 3.9 | 1.8 | 18/119 and 18/122 stood under "Geschaeftsordnung" |
| 2015 | Soziales | 23.1 | 24.2 | Einzelpläne 11, 16 and 17 in 18/121 and 18/122 |
| 2015 | Energie & Klima | 13.1 | 14.1 | Einzelplan 09 in 18/121 and Einzelplan 16 in 18/122 |
| 2016 | Wirtschaft & Finanzen | 27.1 | 26.2 | budget 2017 (18/185) |
| 2017 (WP 19) | Außenpolitik | 48.4 | 49.9 | the first Rede of 19/4 Tagesordnungspunkt 3 and its heading |
| 2017 (WP 19) | Verteidigung | 34.0 | 35.4 | the same |
| 2017 (WP 19) | without a field | 3.0 | 1.6 | the same |

From 2022 on the shares move because of the order of the rules. A debate on one Einzelplan, mostly of a second reading and already an item of its own, had the field of the budget bill, Wirtschaft & Finanzen, wherever DIP links the bill to it; now it has the fields of its Einzelplan, as in every other sitting: 14 items with 305 Reden in WP 20 (20/42, 20/149 to 20/151) and 46 with 889 in WP 21 (21/23, 21/24, 21/42 to 21/44, 21/91, 21/110 to 21/113). "Einzelplan 09" in 21/29 and "Einzelplan 05" in 21/92 had no number and so no field.

| Year | Wirtschaft & Finanzen, old | New | Largest gain |
|---|---|---|---|
| 2022 | 29.3 | 28.8 | none; the one debate already had Soziales |
| 2024 | 34.5 | 29.8 | Staat & Demokratie 13.9 → 15.1 |
| 2025 | 36.4 | 26.1 | Staat & Demokratie 12.4 → 16.4 |
| 2026 | 34.5 | 28.7 | Staat & Demokratie 12.5 → 14.5 |

Stored facts: 12 values move, and 132 percentiles alone, because a value they are compared with moved.

| Fact | Period | Old | New |
|---|---|---|---|
| Longest debate (characters) | 2014-W08 | 132,834 | 94,707 |
| | 2014-W15 | 403,815 | 190,623 |
| | 2014-W48 | 474,087 | 192,061 |
| | 2015-W37 | 474,428 | 193,694 |
| | 2016-W36 | 430,071 | 189,103 |
| Most debated Vorgang (Reden) | 2014-02 | 19 | 14 |
| Closest roll call; most Abweichler | 2014-W26 | none | 56.6 %; 14 |
| | 2014-W27 | none | 59.7 %; 5 |
| | 2017-W03 | none | 61.8 %; 1 |

Five facts change whether they may be published. Three may now: the closest roll call of 2014-W39 and the longest debates of 2014-W51 and 2016-W07. Two no longer may: the most Abweichler of 2015-W27 (its rank fell) and the longest debate of 2016-W36, whose new winner, Einzelplan 04 of 18/186, had no DIP position and so no topic (it has since: `docs/plans/budget-debates.md`).

In four of the five weeks, the old "longest debate" was all budget debates of a day under one item. In 2014-W08 it was Tagesordnungspunkt 17 of 18/18 with Tagesordnungspunkt 18 under it. The two last facts are given for a week once every roll call of its sittings has an item (`scripts/facts.py`, "roll-call votes matched no TOP"): 282, 298 and 450 were the only ones missing there.
