# One person, one page: roll-call names joined, office records joined, 21 persons joined

Built 2026-12-23 on `claude/one-person-one-page` (cut from main 8f7623d).

| Part | State |
|---|---|
| (a) Roll-call names joined through the MdB-Stammdaten | built |
| (b) DIP records of people without a Rede, Stimme or page | built 2026-12-26 on the owner's decision: a rule that reads DIP's activities, and six reviewed entries |
| (c) Government members, Bundesrat members and guests under two or three Redner-IDs | applied 2026-12-25 on the owner's decision, after a second reading |

**What the figures were measured on.** A clone of the 813-sitting reference store, replayed by main, on which this branch's `reconcile` ran once more. `reconcile` is the step that groups records into persons. That is not a replay: the XML and the reports were not read again, and recipes r1 and r3, the export and a full build from nothing were not run. Both ran on 2026-12-24, together with six other branches: the replay shows what "What a replay should show" lists, and a build from nothing gives the same 1,833 persons.

## (a) Roll-call names

A roll-call list has no Redner-ID. It prints "Merkel, Dr. Angela Dorothea" where the Plenarprotokoll prints "Dr. Angela Merkel", and a minister's Reden print no Fraktion. The rule that compares name and Fraktion missed both, so the Stimmen of 29 MdBs stood wholly or partly on a second person.

Only MdBs vote, and the MdB-Stammdaten list every MdB with the days of the Mandat. A roll-call record without an MdB id now joins the person who holds the id of the one MdB whose name fits and whose Mandate cover every day it voted on. The full rule, with every case in which it joins nobody, is in `docs/stable-ids.md`, "Roll-call names and the MdB-Stammdaten".

| Figure | Old | New |
|---|---:|---:|
| Persons with a current record | 1,868 | 1,833 |
| `abgeordnete/` pages | 1,605 | 1,598 |
| Pages that say "Nicht zugeordnet" | 12 | 5 |
| Roll-call records moved to the MdB's person | | 3,788, of them 3,023 cast votes |
| `person_aliases` | 20 | 20 |

Unchanged: Reden (61,786), Beiträge (46,742), `vote_members` (506,477) and its counts by Stimme, `votes` (742), and the 1,488 of 1,498 MdB ids that have a person. No joined part held a Rede or a Beitrag, so no count of Reden moves on any page.

**Pages.** The seven pages that are gone are the second pages of Maas, Lamers, Nüßlein, Pasemann, Sekmen, Hollnagel and Fabritius. The person issued first keeps its address, so 18 old addresses now redirect, and 11 of the pages have an address that was not a page before.

### How the joins were checked

- **Against the rule's own claim.** The Bundestag lists every MdB in every roll call of the Mandat. After the join, 28 of the 29 have a record in every roll call of their Mandate and none outside. De Ridder has 613 of 619: the 6 missing are all of 2022-06-03, the first day of her Mandat in WP 20.
- **Against the records already joined.** The rule was run over all 3,240 roll-call records, not only the open ones. 3,215 fit exactly the MdB whose id their person already holds. None fits another MdB, and none fits two. 12 fit nobody but are joined by name and Fraktion already (changed names, such as Korkmaz-Emre and Obermeier). 10 fit an MdB whose id no person holds, and 3 fit nobody.
- **Two ballots in one roll call:** no person has any, before or after.
- **Order and history.** Running the matching over the current records without any history gives the stored grouping exactly, and a second `reconcile` changes nothing. A test covers replay against fresh build on a small store.

### Named in the build log

Three names fit no MdB: Christoph Naser, Stefan Glaser and Dr. Felix Winter entered after the Stand of the file (29.04.2026). A newer file settles them.

150 roll-call records belong to 8 MdBs who have neither a Rede nor a page: Trabert (100), Krüger-Leißner (32), Edathy (5), Wetterich (3), Herdan (3), Florian Jäger (3), Jost (2) and Priska Hinz (2). The log does not name them, because they fit exactly one MdB each. Nobody holds the id they fit.

**Update 2026-12-24:** on `claude/current-members` each of the 8 has a page, because every member the Abgeordnete list shows has one. None of the 8 has a Redner-ID to find the Mandat by, so 13 pages say "Nicht zugeordnet" there. The figures in this report, 5 among them, were measured before that.

### Headings that change

| Person | Old | New |
|---|---|---|
| Maas, Pistorius | none | SPD |
| Lammert | none | CDU/CSU |
| Wissing | none | FDP |
| Sekmen | BÜNDNIS 90/DIE GRÜNEN | CDU/CSU |
| **Nüßlein** | CDU/CSU | **fraktionslos** |
| **Pasemann** | AfD | **fraktionslos** |
| **Hollnagel** | AfD | **fraktionslos** |

The last three are their last status, but not the one most of their Reden were given in. They are listed and not held back: the join is right.

**Update 2026-12-24:** on `claude/current-members` these three headings say "zuletzt fraktionslos" on purpose, because a heading shows the last known status. Recipe r1 counts their Reden for the Fraktion each was given for.

### Per person

"Roll calls in the Mandate" counts the roll calls held on the days of the person's Mandate. Reden and Beiträge are the same before and after.

| Name | MdB id | Roll-call records | Votes cast | Roll calls in the Mandate | Reden | Beiträge | Page |
|---|---|---:|---:|---:|---:|---:|---|
| Heiko Maas | 11004809 | 0 → 319 | 0 → 174 | 319 | 73 | 172 | `person-v1-5c7a…`, was `person-v1-ef63…` |
| Dr. Ursula Leyen | 11004092 | 0 → 318 | 0 → 247 | 318 | 59 | 17 | `p-000547`, was `person-v1-e7a0…` |
| Dr. Michael Kaufmann | 11005100 | 0 → 287 | 0 → 272 | 287 | 51 | 92 | `p-003408`, was `person-v1-f668…` |
| Dr. Georg Nüßlein | 11003602 | 206 → 455 | 190 → 413 | 455 | 67 | 1 | `p-000620`, was `person-v1-16ae…` and `person-v1-8088…` |
| Dr. Angela Merkel | 11001478 | 210 → 455 | 61 → 123 | 455 | 67 | 365 | `p-000583` |
| Norbert Maria Altenkamp | 11004655 | 293 → 531 | 271 → 488 | 531 | 28 | 5 | `p-002114` |
| Prof. Dr. Norbert Lammert | 11001274 | 0 → 211 | 0 → 199 | 211 | 0 | 4 | `p-000528`, was `person-v1-9568…` |
| Prof. h.c. Dr. Karl A. Lamers | 11002716 | 245 → 455 | 193 → 380 | 455 | 6 | 2 | `person-v1-6f47…`, was `p-001549` |
| Dr. h. c. Edelgard Bulmahn | 11000305 | 1 → 211 | 1 → 189 | 211 | 7 | 5 | `p-000291`, was `person-v1-5d54…` |
| Dr. Daniela De Ridder | 11004386 | 403 → 613 | 290 → 482 | 619 | 69 | 30 | `p-000302`, was `person-v1-7970…` |
| Dr. h. c. Gernot Erler | 11000489 | 1 → 211 | 1 → 143 | 211 | 5 | 0 | `p-000322`, was `person-v1-7841…` |
| Prof. Dr. Heribert Hirte | 11004302 | 245 → 455 | 239 → 434 | 455 | 62 | 22 | `p-000431`, was `person-v1-ba15…` |
| Albert H. Weiler | 11004439 | 253 → 455 | 188 → 388 | 455 | 35 | 19 | `person-v1-93d7…` |
| Melis Sekmen | 11005222 | 0 → 187 | 0 → 162 | 187 | 6 | 0 | `person-v1-1a3d…`, was `person-v1-6f10…` |
| Dr. Volker Wissing | 11003702 | 0 → 187 | 0 → 135 | 187 | 26 | 150 | `p-003828`, was `person-v1-a2f0…` |
| Boris Pistorius | 11005543 | 0 → 100 | 0 → 81 | 100 | 23 | 88 | `person-v1-99e9…` |
| Reem Alabali-Radovan | 11005006 | 187 → 287 | 156 → 241 | 287 | 26 | 74 | `p-003119` |
| Frank Pasemann | 11004847 | 196 → 244 | 136 → 160 | 244 | 11 | 3 | `p-002322`, was `p-002974` |
| Michael Georg Link (Heilbronn) | 11003802 | 407 → 431 | 337 → 357 | 431 | 50 | 1 | `p-002274` |
| Dr. Christoph Hoffmann | 11004757 | 425 → 431 | 386 → 392 | 431 | 51 | 257 | `p-002225`, was `p-002644` |
| Catarina dos Santos-Wintz | 11005198 | 282 → 287 | 261 → 266 | 287 | 23 | 1 | `p-003661` |
| Dr. Bruno Hollnagel | 11004760 | 241 → 244 | 227 → 228 | 244 | 24 | 13 | `p-002229`, was `p-002645` |
| Dr. Dr. h.c. Bernd Fabritius | 11004268 | 248 → 250 | 176 → 178 | 250 | 31 | 10 | `p-000327`, was `p-001070` |
| Prof. Dr. Heiko Heßenkemper | 11004751 | 242 → 244 | 126 → 126 | 244 | 6 | 3 | `p-002218`, was `p-002643` |
| Jan Korte | 11003790 | 641 → 642 | 520 → 520 | 642 | 65 | 26 | `p-000502` |
| Petra Pau | 11003206 | 641 → 642 | 566 → 567 | 642 | 57 | 59 | `p-000636` |
| Susanne Ferschl | 11004715 | 430 → 431 | 373 → 374 | 431 | 87 | 32 | `p-002180` |
| Victor Perli | 11004849 | 430 → 431 | 413 → 414 | 431 | 40 | 4 | `p-002324` |
| Ali Al-Dailami | 11005007 | 186 → 187 | 136 → 137 | 187 | 17 | 9 | `p-003117` |

## (b) DIP records without a page

### Built 2026-12-26: DIP's activities instead of the name alone

After (c), 214 persons were one DIP record alone. The rule below ("Rule measured") was not built. Instead a DIP record joins the one speaker whose printed name fits it in a sitting where DIP gives it an activity (`docs/stable-ids.md`, "DIP records and DIP's activities").

**The proof, checked against joins made another way.** 1,367 DIP ids that already had a person hold this proof. 1,366 name exactly that person. The other is Peter Altmaier (816), who also names his own Rede 19/2 `ID19205800`, printed without a Redner-ID. As a second check, the page and quadrant DIP gives for a Rede were compared with the stored Reden without looking at the name: the majority names the right person for all 1,365 ids that can be compared, and 99.7 % of the single matches do. No sitting names two people of one name.

| Outcome | Records |
|---|---:|
| Joined by the rule | 193 |
| Joined with a reviewed `dip_successors` entry, because the person has two DIP ids | 7 |
| No speaker record of the name in the 813 sittings: stay a person of their own | 14 |

45 of the 200 rest on one sitting.

**The six entries.** Linnemann (8250, roster 1173), Bilger (8251, 1013), Steiniger (8255, 1624), Castellucci (8247, 1537) and Otte (8226, 615): DIP moved all activities to the office record, and the roster record has none. The entry points to the roster record, which keeps the biography. Alexander Schweitzer has two office records, 7793 and 8281.

**The 14.** Twelve are named only for answers and never print as a speaker: Kues (749), Leutheusser-Schnarrenberger (1214), Mücke (1234), Seibert (1329), Harald Braun (1369), Seeger (1804), Hebestreit (7538), Hölscher (7587), Dimroth (7597), Pirscher (7855), Henckel (7856) and Kornelius (8175). Wolf Biermann (1833) prints without a Redner-ID in 18/64. Thomas Steffen (8188) has one Rede in DIP, in 21/18; the XML of that sitting prints only Dr. Till Steffen, MdB. The place on the page would have joined the two, so the rule asks for the name.

**Measured on a replay of all 813 sittings**, against the store of v0.49.51.0:

| Figure | Old | New |
|---|---:|---:|
| Persons with a current record | 1,797 | 1,596 |
| Personenseiten | 1,583 | 1,582 |
| Rows of `person_overview` | 1,583 | 1,582 |
| Rows of `unprinted_contributions` on a person without a page | 88 | 0 |
| `person_aliases` | 55 | 61 |
| Fakt `erste-reden`, week 47 of 2017 | 37 | 36 |

Unchanged: Reden (61,786), Beiträge (46,742), `vote_members` (506,477), and the record each of them hangs on. The 200 joined groups are the predicted ones, and no other person changed. The text of 45 pages changed: 43 now name the Reden DIP lists behind the cut of a Protokoll file, and Altmaier's two pages are one, with 36 Reden instead of 35 and 1. That is also why the Fakt moves: he had counted as a new speaker. 97 pages have another address, because DIP's record was often issued first; the old addresses redirect.

### Measured 2026-12-23: a rule by name alone

After (a), 227 persons are one DIP record alone, with no Rede, no Stimme and no page. For most of them another person of the same name holds the Reden: DIP's record of an officeholder gives no Fraktion, so the rule that compares name and Fraktion does not reach it.

Rule measured: the same name exactly (titles ignored), one candidate on each side, and the other person's Wahlperioden inside DIP's list.

| Outcome | Records |
|---|---:|
| Would join | 192 |
| Nobody of that name | 15 |
| Several persons of that name, all among the names of (c) | 13 |
| The DIP ids contradict: Linnemann, Castellucci, Otte, Steiniger, Bilger | 5 |
| Two DIP records of one name: Alexander Schweitzer | 2 |

Persons would go from 1,833 to 1,641. No Rede or Stimme would move and no page would go. But the Überblick of the 192 pages would gain the field "Wahlperioden" with DIP's list, which counts offices as well as Mandate. That is one more thing to decide.

There is stronger proof than a name: DIP's activity records in the cached reports give the DIP person of each Rede (`api_records.aktivitaeten[].person_id`). In (c) they settled every name.

## (c) 21 persons under two or three Redner-IDs: applied

Applied to `scripts/person_corrections.json` on 2026-12-25. The text below is the proposal as it stood; the second reading and the measured result follow here.

**Second reading, 2026-12-25.** All 813 XML files, DIP's activity records and the MdB-Stammdaten were read again, without the first reading's notes. It confirms every entry. Two names needed a closer look. Svenja Schulze: seven sittings of 2025 print both ids in one attribute (`"11005217 999990074"`), so the source itself joins them. Michael Müller: the Stammdaten hold two MdBs of that name, not one; the other (11001561, born 1948) sat until 2009 and is never printed in these files.

**Measured on a replay of all 813 sittings.** Persons with a current record went from 1,833 to 1,797, as predicted, and no Rede, Beitrag or Stimme was lost. Scholz has 90 Reden on one page (74, 15 and 1 before), Maas 120 (73 and 47), Pistorius 51 (26, 23 and 2). Personenseiten went from 1,606 to 1,583 and `person_aliases` from 20 to 55. The Fakt `erste-reden` counts fewer debuts in the weeks in which a second id had counted as a new speaker: 48 of 1,964 stored values move, the winners of 9 weeks change, and 239 weeks can be published instead of 238.

The replay showed two things the proposal had not. The emptied record of `999990109` kept a page headed "Gabriele Lösekrug-Möller" without a Rede; the record of a shared id gets no page now. And DIP's "Wahlperioden", which the 13 DIP records would have brought to pages of people without a Mandat, are shown for records of MdBs only.

**The decision.** TODOS.md, "Placeholder Redner ids put one speaker on two Personenseiten", asks whether the split of government members is deliberate. What speaks for joining: `CONTEXT.md` defines a Person as one human being "the same across Wahlperioden, offices and data sources". The comment in `scripts/derive.py` that raised the doubt (`999990013`) explains a role text and says nothing about pages. What speaks for waiting: a join leaves aliases, so undoing one needs a new store.

### Evidence

Three sources were read for every name, over all 813 cached XML files:

1. **The XML.** Which names and offices each id is printed with. Each id carries one name only, except `999990109`. No sitting prints two ids of one person.
2. **DIP's activity records** of the 538 sittings in which they, Altmaier or Mende speak. Under every id, DIP gives what the name said to the same DIP person. Up to two sittings per name have no activity of the name; each entry lists them.
3. **The MdB-Stammdaten**, for the MdBs among them: one MdB of each name.

A scan of all names in the XML found these 21 and no others under more than one Redner-ID, apart from the ids already reviewed, two empty ids (below) and Michael Roth, whose second id `11003609` is printed once for him and is Sibylle Pfeiffer's (`docs/source-errors.md`, E7).

**No second reader has read these entries.** PR 329 had an independent second reading; this session had no second reader. Have one read them before they are applied. The `reviewed` date in the entries is the first reading.

What each name would show, with the sums taken from the joined page. The person issued first keeps its address; where that is the DIP record, the address was not a page before.

| Name | DIP | Redner-IDs (Reden, Beiträge) | Reden | Beiträge | Roll-call records | Pages | Page |
|---|---:|---|---:|---:|---:|---:|---|
| Heiko Maas | 1984 | 11004809 (73, 172), 999990001 (47, 78) | 120 | 250 | 319 | 2 → 1 | `person-v1-5c7a…` |
| Olaf Scholz | 986 | 11003231 (74, 435), 999990062 (1, 0), 999990073 (15, 33) | 90 | 468 | 287 | 3 → 1 | `person-v1-f464…` |
| Dr. Günter Krings | 387 | 11003574 (75, 449), 999990112 (5, 73) | 80 | 522 | 742 | 2 → 1 | `p-000510` |
| Julia Klöckner | 224 | 11003566 (69, 86), 999990072 (9, 27) | 78 | 113 | 287 | 2 → 1 | `person-v1-f1a9…` |
| Svenja Schulze | 7413 | 11005217 (10, 0), 999990074 (50, 263) | 60 | 263 | 287 | 2 → 1 | `person-v1-a7d2…` |
| Boris Pistorius | 7650 | 11005543 (23, 88), 999990093 (26, 101), 999990038 (2, 0) | 51 | 189 | 100 | 3 → 1 | `person-v1-2d52…` |
| Nancy Faeser | 7887 | 11005452 (9, 2), 999990119 (39, 185) | 48 | 187 | 100 | 2 → 1 | `person-v1-d57c…` |
| Manuela Schwesig | 1959 | 999990099 (4, 0), 999990002 (39, 91) | 43 | 91 | 0 | 2 → 1 | `person-v1-05c6…` |
| Dr. Johanna Wanka | 1457 | 999990030 (23, 75), 999990003 (17, 49) | 40 | 124 | 0 | 2 → 1 | `person-v1-a66b…` |
| Horst Seehofer | 6988 | 11002140 (15, 73), 999990075 (17, 1) | 32 | 74 | 0 | 2 → 1 | `person-v1-4454…` |
| Dr. Volker Wissing | 7517 | 11003702 (26, 150), 999990079 (1, 0) | 27 | 150 | 187 | 2 → 1 | `person-v1-8c2e…` |
| Dr. Ralf Brauksiepe | 213 | 11003055 (21, 116), 999990116 (6, 27) | 27 | 143 | 261 | 2 → 1 | `p-000283` |
| Annegret Kramp-Karrenbauer | 7118 | 11003023 (17, 33), 999990083 (7, 51) | 24 | 84 | 0 | 2 → 1 | `person-v1-77c5…` |
| Michael Müller | 7435 | 11005161 (12, 2), 999990106 (1, 0) | 13 | 2 | 187 | 2 → 1 | `person-v1-187d…` |
| Gabriele Lösekrug-Möller | 1733 | 11003482 (8, 116), 999990109 (5, 11) | 13 | 127 | 211 | 2 → 1 | `p-000557` |
| Dr. Hans-Peter Bartels | 1882 | 11003031 (5, 0), 999990006 (7, 0) | 12 | 0 | 84 | 2 → 1 | `person-v1-c1c3…` |
| Bodo Ramelow | 8174 | 11003824 (3, 1), 999990081 (1, 0) | 4 | 1 | 100 | 2 → 1 | `person-v1-0c08…` |
| Christian Pegel | 7788 | 999990145 (2, 0), 999990059 (1, 0) | 3 | 0 | 0 | 2 → 1 | `person-v1-d4ed…` |
| Dr. Till Backhaus | 7668 | 999990060 (1, 0), 999990098 (1, 0) | 2 | 0 | 0 | 2 → 1 | `person-v1-95d4…` |
| Malu Dreyer | 1451 | 999950000 (0, 1), 999990102 (2, 0) | 2 | 1 | 0 | 2 → 1 | `person-v1-ca60…` |
| Klaus-Dieter Fritsche | 1801 | 999990013 (0, 37), 999990101 (0, 6) | 0 | 43 | 0 | 2 → 1 | `person-v1-1b5a…` |

Michael Müller was in doubt as a possible namesake. DIP gives the Rede of the Regierender Bürgermeister in 19/203 to the same person (7435) as the 13 sittings of the MdB.

13 of the entries also name the person's DIP record, which stands alone today: Pistorius, Schwesig, Wanka, Seehofer, Wissing, Kramp-Karrenbauer, Lösekrug-Möller, Bartels, Ramelow, Pegel, Backhaus, Dreyer and Fritsche. They are the 13 of "several persons of that name" in (b).

### The two partitions

- **`999990109`** is printed for Lösekrug-Möller in 10 sittings of WP 18 and for Dr. Tim Ostermann in an annex of 19/234, which is not stored. The new entry gives each their own id. Her `same_person` entry therefore leaves `999990109` out: an id with a partition may not stand there.
- **`11005304`** is Föhr's id and also stands on Mende's Reden. The changed entry adds Mende's own id `11005303`, which the MdB-Stammdaten give him and the XML never prints. His page would then show his Mandat.

Both were run through the binding code on a small test store, once new and once as a replay of a store built without them: each of the four people has one record group and the right MdB id.

### Not proposed

- **Peter Altmaier** keeps a second page with one Rede, 19/2 `ID19205800`. The XML prints it with an empty Redner-ID (`docs/source-errors.md`, E2), and neither list can name an occurrence without an id. DIP gives the Rede to his person (816), so there is no doubt who spoke. A `merges` entry could join the two persons, but it names person keys, which a build from nothing issues anew.
- **Dr. Ole Schröder** has an empty id in 19/6, but only in the table of contents. He has one page.

### What the entries would do

Measured with `reconcile` on the same clone, after (a). There `999990109` stood in Lösekrug-Möller's entry, because a partition only takes effect in a replay; the store holds only her units under that id.

| Figure | After (a) | With the entries |
|---|---:|---:|
| Persons with a current record | 1,833 | 1,797 |
| `abgeordnete/` pages | 1,598 | 1,575 |
| `person_aliases` | 20 | 56 |
| Reden, Beiträge, roll-call records, votes | | unchanged |
| Persons with two ballots in one roll call | 0 | 0 |

23 pages and the 13 DIP records without a page would go; every old address would redirect. "Nicht zugeordnet" would stay at 5 pages, and go to 4 with Mende's partition. Not measured: the Fakt `erste-reden` can lose a debut that a second id counted twice, as it did for Träger and Warken (`docs/plans/split-mdbs/report.md`).

A visible side effect of naming the DIP record: the Überblick of those 13 pages would gain the field "Wahlperioden" with DIP's list. DIP counts offices as well as Mandate there, so Pegel, who never held a Mandat from WP 18 on, would show 18 to 21. Leaving the `dip:` ids out avoids that and leaves 13 persons without a page.

## What a replay should show

For (a), against a replay of main: the figures of the table above. Recipe rows that show a roll-call name should now carry the name of the MdB's person; the counts in them should not move, except where one MdB had two rows. Every value of the Fakt `erste-reden` should be unchanged, because no Rede changes its person.

A full build from nothing groups the same way only if it has DIP's roster and the MdB-Stammdaten. Without the Stammdaten (`--without-stammdaten`) the 29 MdBs are split again.
