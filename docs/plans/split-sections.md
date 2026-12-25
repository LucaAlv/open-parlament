# Sections of the XML that hold several debates

Read 2026-12-24 and 2026-12-25 on the 813 XML files of the reference store. The error is E24 in `docs/source-errors.md`; the borders are the `section` entries of `scripts/reviewed_units.json`, and `validate_dip_protocol.split_sections` applies them.

## Why a reviewed list and not a rule

- The Inhaltsverzeichnis alone is no safe sign of a border. It also changes its title inside one debate: 19/33 lists the last two speakers of a debate under the next one (E20), 21/6 has shifted names (E21), 20/54 lists single Reden elsewhere.
- In the second reading of a budget it shows no border at all: every debate of the day is listed under "Tagesordnungspunkt II" or "Tagesordnungspunkt I". Only the chair's call and the printed heading part them.
- A call alone is no safe sign either. The chair also announces an item early (18/56), breaks off (19/178), or comes back to an earlier item for the result of a vote (19/153 to 19/223, 20/38).

So each border was read, and an entry quotes the words the new debate begins with. If the XML of a sitting changes there, the entry no longer fits and the run stops.

## What an entry does

- **`begins` with words:** everything from the paragraph that opens with them becomes a Tagesordnungspunkt of its own, `item` its `top-id`. The paragraph stands after the last word of the Rede before: at the end of that `<rede>`, or loose in the section.
- **The next section already has that `top-id` and prints no heading:** the part joins it (19/4, Tagesordnungspunkt 3).
- **`begins` empty:** the first debate of the section stands under a wrong `top-id`; the item is renamed. The report keeps the printed one as `source_top_id`.
- **The section begins without a debate** (18/50: the budget bill is called and nobody speaks to it; 19/143: 16 votes): the first item keeps the heading and has no Rede. It has no page range either, since that counts Reden, so the parser notes `between_pages`, from the last page before it to the first of the debate split off, and `overlaps` matches its DIP positions by them. The report does not keep them.
- Rede ids, texts, kinds, pages and speakers do not change. Only the item does.

## Labels

- The label is the one the Inhaltsverzeichnis gives, in the spelling the store uses for a `top-id`: "Einzelplan 16", "Tagesordnungspunkt 29", "Schlussrunde".
- **First reading of a budget:** the heading of the Haushaltsgesetz stays on "Tagesordnungspunkt 1", and each Geschäftsbereich gets its "Einzelplan NN", as the XML itself does since 20/50. Where the day begins with a Geschäftsbereich, "Tagesordnungspunkt 1" has no Rede.
- **The "Allgemeine Finanzdebatte" stays with "Tagesordnungspunkt 1"** (18/28, 18/119, 18/185, 19/31). It is the debate on the minister's speech that opens it, and the chair calls nothing between the two. In 18/49 the two stay apart, because there the XML prints no section and the Inhaltsverzeichnis was all there was.
- **Second reading of a budget:** each debate keeps "Tagesordnungspunkt II", "Tagesordnungspunkt I" or its "(Fortsetzung)", as the debates the XML parts itself in the same sittings do. The Einzelplan stands in the heading, printed after the chair's call.

## Split or renamed: 50 sittings

86 borders in 39 sittings and 16 wrong `top-id`s in 16 sittings, eleven of which have no border. They add 85 items, and in 19/4 the part joins the next section. 1,153 Reden change their item, 932 of them also its label.

18/18, 18/19, 18/26, 18/28, 18/29, 18/30, 18/31, 18/33, 18/36, 18/41, 18/42, 18/43, 18/45, 18/47, 18/49, 18/50, 18/51, 18/52, 18/53, 18/60, 18/68, 18/69, 18/70, 18/95, 18/119, 18/120, 18/121, 18/122, 18/185, 18/188, 18/193, 18/212, 18/221, 19/4, 19/18, 19/31, 19/46, 19/98, 19/143. Only renamed: 19/124, 19/146, 19/212, 19/213, 19/230, 20/17, 20/32, 20/56, 20/79, 21/78, 21/84.

- **How they were found:** first by the number in the chair's call against the `top-id`. That misses a Zusatzpunkt filed under the Tagesordnungspunkt of the same number and a debate printed after the close of the sitting. A second search over all 813 files compared kind and number, for every run of Reden the Inhaltsverzeichnis lists elsewhere, and looked for heading lines after "(Schluss: … Uhr)". A third compared the number the heading prints with the `top-id`. The last two found 18/33 (twice), 18/45 and nine wrong names, and nothing else.

- **18/60, Tagesordnungspunkt 5** has no call in the XML: its heading follows the close of the sitting inside the last Rede of Tagesordnungspunkt 19. The Inhaltsverzeichnis and the pages (5535 to 5550) show the border.
- **18/51, Einzelplan 11:** the Inhaltsverzeichnis lists the 12 Reden only under "Tagesordnungspunkt 1: (Fortsetzung)". The chair calls the Einzelplan. A comparison of item and Inhaltsverzeichnis therefore keeps listing these 12.

## Read and not split

- **Only Erklärungen, no Rede:** 18/23, Zusatzpunkte 7 and 8, called in the section of Zusatzpunkt 4.
- **Items called together:** 19/170, 19/229 and many more. The Inhaltsverzeichnis lists the Reden of a debate on "Tagesordnungspunkt 5 und Zusatzpunkt 2" under the later one.
- **One debate, held by subject:** 18/11, 18/12, 21/3, 21/4, 21/5, 20/10 (a Regierungserklärung), 18/196 (two items debated together).
- **The Inhaltsverzeichnis is the wrong side:** 20/185 and 19/33. In 19/33 the chair names `ID193305200` and `ID193306900` as the last speakers of the debate they stand in.
- **No border at the call:** 18/56 (the Fragestunde has its own section), 19/178 (the chair breaks off; Einzelplan 10 has its own section), 19/46 Einzelplan 30 (the Einzelpläne 32 and 60 follow without a debate).
- **Part of the same item:** 18/215, 19/83 and 19/134 (Geschäftsordnung or Erklärungen on the item under debate).
- **A Redner, not the chair, names the Einzelplan:** 20/24, 20/42, 20/120, 21/23, 21/93, 21/113.
- **Single Reden the Inhaltsverzeichnis lists elsewhere:** 19/65, 19/68, 19/158, 19/162, 19/195, 20/6, 20/31, 20/54, 21/6. Not a second debate; TODOS.md, "Single Reden that stand under another Tagesordnungspunkt than the Inhaltsverzeichnis names".

## Figures that move

Both sides are offline rebuilds of the same copy of the store on 2026-12-25 (813 sittings); old is v0.49.46.0. For the new side the cache of the copy says that the Drucksachen 18/728, 18/1328 and 18/2567 have no Vorgang, since nothing was requested from DIP; the reference store needs the real answers first. Unchanged: Reden (61,786), Beiträge (46,742), votes (742) with every member and total, characters (292,111,768), withheld units, `bills/` and `abgeordnete/` pages.

| Figure | Old | New | Reason |
|---|---|---|---|
| `agenda_items` | 8,309 | 8,394 | 86 borders; in 19/4 the part joins an item that exists |
| – without a heading | 389 | 435 | debates of a first budget reading, for which the XML prints none |
| – second or later of their `top_id` | 171 | 188 | debates of a second budget reading keep "Tagesordnungspunkt II" |
| `agenda_item_votes` | 708 | 712 | 282 (18/42), 298 (18/47), 450 (18/212) and 490 (19/4) find their item; 261 moves from "Einzelplan 15" to Tagesordnungspunkt 6 of 18/30 |
| `vote_link_reviews` | 2 | 1 | the link of 282 to a wrong item no longer arises, so none is dropped |
| `agenda_item_documents` | 58,193 | 58,371 | 114 DIP and 64 printed Drucksachen stand under two debates that shared one item; no link is lost |
| `agenda_item_positions` | 11,687 | 11,698 | the split items match DIP by their own pages and heading |
| `proceedings`, `proceeding_positions`, `documents` | 10,024, 16,403, 27,277 | 10,033, 16,425, 27,282 | come with those positions |
| `agenda_item_politikfelder` | 14,378 | 14,486 | each debate has its own fields |
| – `einzelplan` / `sachgebiet` / `drucksache` / `untagged` | 485 / 10,198 / 2,644 / 1,051 | 562 / 10,223 / 2,645 / 1,054 | "Einzelplan 11" says the field itself |
| – `not_fetched` | 0 | 2 | 18/26, Tagesordnungspunkte 11 and 14 (10 Reden): their Vorgänge were never asked for (TODOS.md, "Misfiled debates") |
| Reden an item–Inhaltsverzeichnis comparison lists | 840 in 59 sittings | 350 in 40 | the rest are calls of two items together and names of budget items |

Share of the plenum per Politikfeld (recipe r7, `plenum_zeichen_prozent`; 52 of 238 values move, all in 2014 to 2020). The largest:

| Year | Politikfeld | Old | New | Reason |
|---|---|---|---|---|
| 2014 | Wirtschaft & Finanzen | 33.6 | 24.8 | whole days of the budgets 2014 and 2015 had the fields of the Haushaltsgesetz; each debate now has those of its Einzelplan |
| 2014 | Soziales | 21.9 | 25.1 | Einzelpläne 11 and 17 in 18/30, 18/41 and 18/51 |
| 2014 | Außenpolitik | 29.4 | 25.4 | 18/41, 18/69, 18/30 and 18/42: other debates stood under the item of the Auswärtiges Amt or of a mission |
| 2014 | Staat & Demokratie | 12.7 | 10.4 | 18/69 and 18/68: other debates stood under the Bundeskanzleramt or another item with this field |
| 2014 | Verteidigung | 11.9 | 10.1 | 18/42 and 18/30: other debates stood under Verteidigung |
| 2014 | Gesundheit | 4.1 | 5.6 | Einzelplan 15 in 18/30, 18/41, 18/49 and 18/68 |
| 2014 | Innere Sicherheit | 3.0 | 4.3 | Einzelplan 06 in 18/28, 18/43 and 18/68 |
| 2014 | Migration | 4.5 | 5.7 | the same debates |
| 2015 | Wirtschaft & Finanzen | 33.5 | 30.1 | budget 2016, as for 2014 |
| 2015 | without a field | 3.9 | 1.8 | 18/119 and 18/122 stood under "Geschaeftsordnung" |
| 2016 | Wirtschaft & Finanzen | 27.1 | 25.7 | budget 2017 (18/185) |
| 2016 | without a field | 0.8 | 1.3 | the Schlussrunde of 18/188 stands alone |
| 2017 (WP 19) | Außenpolitik | 48.4 | 49.9 | the first Rede of 19/4 Tagesordnungspunkt 3 and its heading |
| 2017 (WP 19) | without a field | 3.0 | 1.6 | the same |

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

The old "longest debates" were whole budget days under one item. The two last facts are given for a week once every roll call of its sittings has an item (`scripts/facts.py`, "roll-call votes matched no TOP"): 282, 298 and 450 were the only ones missing there.
