# The reading of a Gesetz, a motion or a report every debate was held on

Measured 2026-12-27 on the 813 sittings of the reference store (v0.50.0.0). `validate_dip_protocol.spoken_readings` holds the rule and every replay applies it (`rematch_dip_records`), together with the one for budget debates ([budget-debates.md](budget-debates.md)).

## What was missing

DIP gives the pages of a Vorgangsposition but no Tagesordnungspunkt. The page rule (`api_fields`) links the two where they share a page and the item's heading fits the title, or its section links a Drucksache of the Vorgang. A debate on several papers often does neither: its heading names another paper, or the XML prints the Drucksachen without a link, which the page rule does not count. So 448 readings that were debated stood on no item, although the store held both the reading and its Reden: 139 of the 668 debates on a Gesetz in WP 18, 194 of 992 in WP 19, 115 of 701 in WP 20 and none of 392 in WP 21 (each Gesetz counted once per sitting). 430 of them have three or more Reden. The first reading of the Heizungsgesetz (20/109) was one: the heading it was debated under is "Abschaffung der Modernisierungsumlage …".

The gap hit WP 18 to 20 and not WP 21, so it skewed comparisons: the share of Reden at an item with a Gesetz seemed to rise from 35.8% in WP 20 to 48.0% in WP 21, and rose from 40.0% to 48.3%. The page of such a Gesetz listed no Reden, or said that some may be missing.

## The rule

DIP links Reden and readings in both directions, and the cached reports hold both:

- a Rede (`aktivitaeten`) names the Vorgänge it was held on and the step of each: "1. Beratung" of Vorgang 298723;
- a reading (`vorgangspositionen`) names its Aktivitäten, with kind, speaker and place.

1. **Which Rede is which.** A record of DIP and a stored Rede are the same where page, quarter page and surname agree. Of DIP's 62,998 records of the kind "Rede", 59,442 fit exactly one item by that, and none fits two.
2. **Which reading.** An item gets the position that lists one of its Reden, or that DIP names for one of them which begins on the position's pages.
3. **Why both directions.** DIP cuts either list after four entries. A debate on more than four Vorgänge needs the reading's own list (26 readings, such as the three on the ESM in 18/63). The later part of an interrupted debate needs the list of the Rede, because the first four speakers all stand in the first part (7 links, such as 21/102 Tagesordnungspunkt 8).
4. **A vote taken later.** DIP lists it as a second position with the same step (19/154, S. 19191). It lists no Rede, so it stays without an item.
5. **Not used for** budget debates, which share one step per day. Until 2026-12-31 it took the Gesetze only ("Motions and reports"), and until 2027-01-02 it left out the debates on no motion and the speakers on the agenda ("Debates on no motion and on the agenda").

Every replay applies the rule, as part of matching the sitting's DIP records again. The Drucksachen come from the cache of the Vorgang Drucksachen, else from what an item of the sitting already held, else from the staged DIP lists (`build_site.staged_drucksachen`): the cache holds nothing of the current Wahlperiode, and lacks four Vorgänge of closed ones (74562, 255322, 268540, 280940). `build_site.stale_causes` names a report "readings" when an item lacks one.

It links the Vorgangsposition to the Tagesordnungspunkt. A Rede still belongs to its item and is attributed to no Vorgang (`CONTEXT.md`).

## How sure it is

| Check | Result |
|---|---|
| Readings the rule finds that had an item before | 2,206. The rule finds an item they had for every one, and for 7 also the later part of an interrupted debate |
| New links whose item prints a Drucksache of the Gesetz in the Protokoll | 441 of 455 |
| The other 14, read one by one | all right: 7 later parts, 5 whose heading prints the title, and 18/89 and 20/207, whose Reden speak about the Gesetz |
| 30 new links drawn at random, heading against title | all fit |

The Drucksache numbers in the second row come from the Protokoll, so that check does not rest on the links the rule reads. The last two rows were read by an AI model, not by a person.

## Figures that move

Both sides are offline rebuilds of one copy of the store on 2026-12-28; old is v0.50.0.0.

| Figure | Old | New |
|---|---|---|
| Links between an item and a position (`agenda_item_positions`) | 13,050 | 13,505 |
| Gesetzgebung positions without an item, of 7,366 | 4,294 | 3,846 |
| Gesetze without any item, of 2,420 | 895 | 666 |
| Reden at an item with a Gesetz | 23,591 | 26,050 |
| Reden at an item with any Vorgang, of 61,786 | 58,432 (94.6%) | 59,640 (96.5%) |
| Positions at several items of a sitting | 253 | 260 |
| Rows in `agenda_item_documents` | 74,877 | 76,497 |
| Drucksachen in `documents` | 27,323 | 27,806 |
| Vorgänge in `proceedings` (debated together with a new reading) | 10,068 | 10,130 |
| Interrupted items with a part without a Vorgang | 10 with 138 Reden | 6 with 112 |

- **Not moved:** Reden, Beiträge, persons, votes, the 713 links of votes to items, and the values and winners of all 1,964 stored facts. For 31 facts the number of candidates of the week (`week_n`) rises. No position or Drucksache leaves an item.
- **Politikfelder:** 11 items with 74 Reden have other fields. Six had none: five later parts of interrupted debates, and 20/207 Zusatzpunkt 9d. In the other five, the new Gesetz changes the three fields that count most. In 19/160 Tagesordnungspunkt 15, for one, Außenpolitik (from DIP's "Europapolitik") and Gesundheit take the place of Digitales and Justiz. 18 more items have the same fields in another order.
- **Pages:** 354 pages of a Gesetz and 127 of a sitting read differently. The page of the Heizungsgesetz names 26 speakers (20 before). In the list of votes, 25 votes name the kind of paper they were on ("–" before), and on the pages of the sittings 24 votes name the committee ("Ausschuss nicht ermittelt" before).
- **An interrupted debate counts once** on the page of a Gesetz, with the Reden of all its parts: 21/21 Tagesordnungspunkt 7 with 15 Reden (6 before). 20/175 still counts twice, because the XML labels its later part Zusatzpunkt 4 and the first Zusatzpunkt 3 (`TODOS.md`).
- **Drucksachen of a Vorgang that already had its item:** 563/24 at 19/212 Tagesordnungspunkt 11 (an Unterrichtung of 2024, now the last step on the page of Gesetz 272824) and 21/1661 at 21/25 Einzelplan 07. The staged lists name both.
- **A second replay** changes none of the 813 reports.

## Motions and reports (2026-12-31)

The rule now takes every Vorgangstyp except Regierungserklärung, Vereinbarte Debatte, Aktuelle Stunde and Ansprache/Erklärung/Mitteilung (`DEBATES_ON_NO_MOTION`). Those followed on 2027-01-02.

**Rule and page rule.** Counted on the baseline of 2026-12-30: with the rule opened to every Vorgangstyp but the Gesetzgebung, 8,269 of the positions it finds stand on the same item already and 18 on another one (10 of the 18 are debates on no motion, which the rule leaves out). All 18 are later parts of an interrupted debate, so the rule is right there. The two disputed Anträge (18/33, 19/5) go to the item where their speakers spoke.

**New links read one by one:** of 300 new Entschließungsanträge, 294 fit the item by title; the other 6 and 150 links of all other types counted then were read, by an AI model, and are right.

Both sides are offline rebuilds of one copy of the store:

| Figure | Old | New |
|---|---|---|
| Links between an item and a position | 18,836 | 19,184 |
| of the 348 new ones: Entschließungsantrag, Untersuchungsausschuss, report, Antrag, other | | 302, 21, 7, 6, 12 |
| Entschließungsanträge without an item | 396 | 96 |
| Reden at an item with any Vorgang, of 61,787 | 60,085 | 60,302 |
| Reden at an item without a Politikfeld | 1,600 | 1,580 |
| Rows in `agenda_item_documents` | 77,058 | 77,211 |
| Positions under more than one item | 262 of 18,030 | 270 of 18,370 |
| Links `paper_links.place` adds (the rule now finds 127 of them first) | 5,252 | 5,125 |

- **Politikfelder:** three items get their first one (19/5 Zusatzpunkt 5 and 20/178 Tagesordnungspunkt 7: Staat & Demokratie; 20/169 Tagesordnungspunkt 14: Wirtschaft & Finanzen), one has its two in another order (19/221 Tagesordnungspunkt 22). 47 more keep theirs, now from the Sachgebiet DIP gives the Vorgang.
- **Votes:** one new link. Vote 495 (19/5, Antrag 19/236) stands at Zusatzpunkt 5 a, which prints the motion, and now also at Zusatzpunkt 5, where it was debated and called. It is the only vote at two items; both links are reviewed (`scripts/reviewed_vote_links.json`), which the release gate asks for.
- **Facts:** 62 of 1,964 change, 61 of them the fact `meistdiskutierter-vorgang` of a month. October 2017 and October 2021 get a value (6 Reden each, on the rules of procedure in 19/1 and 20/1), below the floor for posting, and with them later months are compared with more months. No value of another month moves. Two months read differently: in May 2022 the most active member now leads (`aktivste-abgeordnete`, before `meistdiskutierter-vorgang`, now compared within WP 20 alone), and July 2022 gets a second fact that may be posted.
- **Notices:** every replay now states again which items have DIP records. 25 notices on 25 sittings change: 17 false ones go, 8 true ones come.
- **A second replay** finds no reading left to add in any of the 813 reports.

## Debates on no motion and on the agenda (2027-01-02)

**Debates on no motion.** The rule takes them too, with one condition (`holds_the_debate_of`). DIP has a position for every block of the Aussprache on a Regierungserklärung, all with one title and one step, and two blocks meet in a quarter page. So a block is an item's own only if it does not end where the item's first Rede begins, and does not begin where its last one does. An address (Ansprache/Erklärung/Mitteilung) must hold the whole item: the farewell to a foreign minister inside another debate (18/215) is a passage of that debate. The same condition now holds for a match by title. It takes away four links of addresses that only a shared page and a word of the title had made: 18/153, 18/173, 19/236 and 20/84.

**Debates on the agenda.** An item "Zur Geschäftsordnung" prints no heading and no Drucksache, so neither pages nor title gave it a Vorgang. `agenda_motions` gives it the positions DIP names for its speakers ("Zur Geschäftsordnung BT") that touch its quarter pages, and those that list one of them wherever they stand: in 18/6 DIP puts the motion at the election it was about, 30 pages on. The link says what the motion on the agenda was about, for example which Gesetz was to be taken off. It does not make that Gesetz the subject: such an item gets no Drucksache and no Politikfeld of it, counts for no vote, and does not appear among the debates, speakers and figures on the page of the Gesetz (`derive.debated_positions`). The recipe `r5-vorgaenge-meiste-reden` leaves its Reden out too (`derive.NOT_ON_THE_AGENDA_SQL`).

Both sides are offline rebuilds of the baseline of 2027-01-02 (816 sittings):

| Figure | Old | New |
|---|---|---|
| Links between an item and a position | 19,291 | 19,466 |
| gained, lost | | 194, 19 |
| Debates without a heading (no debate on the agenda) that have Reden and no Vorgang | 29 | 2 |
| Items "Zur Geschäftsordnung" with a Vorgang, of 61 | 0 | 58 |
| Positions on a Regierungserklärung, on a Vereinbarte Debatte | 80, 146 | 132, 159 |
| Reden at an item with any Vorgang, of 62,072 | 60,718 | 61,790 |
| Positions under more than one item | 270 of 18,477 | 284 of 18,628 |
| Positions of a Gesetzgebung without an item, of 7,401 | 1,155 | 1,125 |

- **The 19 links lost:** 15 move to the debate on the agenda beside them, where DIP's pages and speakers place them. The other four are the addresses above.
- **Two second readings stand at both:** in 20/211 and 21/109 DIP names the reading itself for the speakers on the agenda. It carries the votes, so it also stays at the item of the Gesetz, and the page of the Gesetz shows it there alone.
- **The three debates on the agenda without a Vorgang** (19/73, 20/167 and 21/10) hold no Rede.
- **The two debates without a heading and without a Vorgang** are 18/218 Zusatzpunkt 4c and 18/221 Zusatzpunkt 5. Their two Reden each are on the agenda, which the label does not say (`TODOS.md`, "Motions on the items they were debated on").
- **Politikfelder:** three items get their first one: 18/45 Zusatztagesordnungspunkt 1 and 20/169 Tagesordnungspunkt 7 (Außenpolitik), 19/95 Tagesordnungspunkt 3 (Gesundheit). The debates on a government programme have no Sachgebiet in DIP.
- **Facts:** `meistdiskutierter-vorgang` moves in two months: December 2021 from 17 to 19 Reden (the Regierungserklärung in 20/8) and May 2025 from 15 to 245 (the Aussprache on the government programme in 21/3 to 21/5). January 2022 already read so, with 238. Later months are compared with these values, so October 2022, November 2022 and February 2023 fall below the floor for posting, and in June 2022 `aktivste-abgeordnete` leads.
- **Notices:** 16 sittings no longer say that an item has no DIP position.
- **Votes, Abweichler, Reden and Beiträge:** none moves.

## What still has no item

As of 2026-12-28, before `scripts/paper_links.py` placed most of these readings by their own Drucksache; 1,160 positions are left since (`docs/data-methods.md`, "Vorgänge und Tagesordnungspunkte").

3,846 positions of a Gesetz:

| Positions | Why |
|---|---|
| 3,597 | DIP names no Rede: third readings (1,466), readings without a debate or with written Reden only, later referrals, and votes taken apart from the debate |
| 182 | the debate comes after the point where a cut-off Protokoll file ends, so its Reden are not in the store |
| 55 | second readings of the budget, left to the rule for budget debates |
| 12 | the stored pages of the Reden differ from DIP's: 19/118 (8), 19/26, 20/73, 20/80 and 21/109 |

The 12 need the right pages and no other rule: once a reviewed `page` entry corrects them, the next replay links the reading.
