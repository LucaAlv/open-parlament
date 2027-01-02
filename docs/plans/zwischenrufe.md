# Zwischenrufe and Beifall as counts: the reader and a census

First step of the TODOS.md entry "Zwischenrufe: parse `<kommentar>` and count reactions per Fraktion". `scripts/zwischenrufe.py` reads every note the Stenografischer Dienst put in brackets into an Art (what the protocol calls the reaction) and the Zusammenschluss that reacted, and counts them per sitting. Nothing else uses it yet: no store table, no export, no recipe, no page. The six points its review left were closed on 2027-01-02. Measured on 2026-12-24 over all 813 cached Plenarprotokoll XML files (WP 18 to 21), with the withheld units of a store replayed from main on 2026-12-23.

**In short:** the module gives 99.56% to 99.66% of the notes of each Wahlperiode an Art. In every sitting, notes with an Art, leftovers and notes set apart add up to all notes found. In 400 random comments one was misread, and that is fixed; a second draw of 400 after the fixes had none. A review the same day and the work on its findings searched all comments for rare print forms: 50 comments were misread and 27 notes had the wrong floor. These are fixed too.

## 1. What is counted

- **The unit is a note in the protocol (Vermerk), not a person.** "(Zurufe von der AfD)" is one note, however many called. It says nothing about how many people reacted, or how loudly.
- A comment can hold several notes, parted by dashes. "(Beifall bei der SPD – Lachen bei der AfD)" is two.
- "Heiterkeit und Beifall bei der SPD" is two notes, one per Art.
- A note that names several Zusammenschlüsse is one note. In the tables by Zusammenschluss it stands once under each of them, so those columns add up to more than the notes.
- "Beifall bei Abgeordneten der SPD" and "Beifall bei der SPD" count alike, and so does the Beifall of one named Abgeordneter: each is one note for the SPD.
- A member of the Bundesregierung who calls out, named with the office, counts for the Bundesregierung, as in the Zählung nach Sprechrolle.

| Art | What the protocol prints |
|---|---|
| `beifall`, `heiterkeit`, `lachen`, `widerspruch`, `unruhe` | the word itself |
| `zuruf_mit_worten` | a call with its words: "[Name] [SPD]: …", "Zuruf von der AfD: …" |
| `zuruf_ohne_worte` | "Zuruf des Abg. [Name] [SPD]", "Zurufe von der LINKEN" |
| `zuruf_an_andere` | a Gegenruf, or a call printed with whom it was meant for ("an die AfD gewandt"). Almost always that is not the speaker; the exceptions are in section 4 |
| `sonstige` | rare ones: Zustimmung, Klatschen, Pfiffe, Buhrufe, Lärm |

Two leftover buckets take the rest. `keine_reaktion` opens like neither a reaction nor a call. Nearly all of these 2,971 notes are stage directions ("Schluss: 15.01 Uhr", "Glocke der Präsidentin", "Die Abgeordneten erheben sich"); about 50 are headings and references ("Dritte Beratung"), words of the speaker printed in brackets, or a piece of a broken note. `unlesbar` opens like a reaction or a call but does not read to its end; it gets no Zusammenschluss, because a guess would be wrong for some.

**What leaves the module.** `count_sitting` returns numbers keyed by closed lists of Arten and sides. A key outside the lists raises an error, so no name and no wording can get out in the result (`ClosedListTests`). An error says the number of the sitting, the kind of the error and, for a withheld unit the file lacks, its ID: the rules shared with the parser quote what the file prints, so their text stops here (`CountError`).

## 2. Census

| | WP 18 | WP 19 | WP 20 | WP 21 |
|---|---:|---:|---:|---:|
| Sittings | 244 | 239 | 214 | 116 |
| Comments (`<kommentar>`) | 139,024 | 201,935 | 217,053 | 115,268 |
| Notes found | 161,123 | 237,047 | 266,226 | 139,516 |
| Set apart, withheld | 1,367 | 570 | 14 | 36 |
| Set apart, annex | 12 | 65 | 1 | 0 |
| **Notes counted** | **159,744** | **236,412** | **266,211** | **139,480** |
| `beifall` | 92,151 | 138,003 | 133,465 | 70,511 |
| `heiterkeit` | 3,021 | 3,369 | 2,876 | 1,445 |
| `lachen` | 1,047 | 3,062 | 3,213 | 1,925 |
| `zuruf_mit_worten` | 58,370 | 80,527 | 104,560 | 50,539 |
| `zuruf_ohne_worte` | 2,421 | 7,105 | 16,535 | 12,265 |
| `zuruf_an_andere` | 1,006 | 1,940 | 3,227 | 1,825 |
| `widerspruch` | 865 | 1,218 | 1,292 | 433 |
| `unruhe` | 115 | 105 | 74 | 49 |
| `sonstige` | 39 | 39 | 22 | 7 |
| `keine_reaktion` | 659 | 974 | 891 | 447 |
| `unlesbar` | 50 | 70 | 56 | 34 |
| **Share with an Art** | **99.56%** | **99.56%** | **99.64%** | **99.66%** |
| Comments per sitting | 570 | 845 | 1,014 | 994 |

The way of noting may have changed over time, so a rise in notes is not a rise in reactions. A sitting of WP 18 has 570 comments on average, one of WP 20 has 1,014, and calls without words rise from 2,421 in WP 18 to 16,535 in WP 20. The files do not show whether the Bundestag got livelier or the stenographers note more. A comparison across Wahlperioden must say so.

### By who reacted

Groups stand in the order of their seats at the start of the Wahlperiode, never by a count. The numbers are absolute: they depend on how many seats a group has, how long it sat and how often others spoke.

**WP 18**

| reacting | seats | `beifall` | `heiterkeit` | `lachen` | `zuruf_mit_worten` | `zuruf_ohne_worte` | `zuruf_an_andere` | `widerspruch` | `unruhe` | `sonstige` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CDU/CSU | 311 | 45,876 | 1,179 | 342 | 15,015 | 353 | 454 | 261 | 14 | 8 |
| SPD | 193 | 44,260 | 1,242 | 192 | 8,555 | 276 | 184 | 212 | 7 | 14 |
| Die Linke | 64 | 28,764 | 367 | 269 | 12,120 | 1,016 | 150 | 312 | 3 | 8 |
| BÜNDNIS 90/DIE GRÜNEN | 63 | 27,128 | 546 | 406 | 22,564 | 833 | 212 | 230 | 7 | 8 |
| Bundesregierung |  | 1 | 2 | 2 | 148 | 11 | 7 | 0 | 1 | 1 |
| Bundesrat |  | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| ganzes Haus |  | 1,002 | 93 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Tribüne |  | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 |
| ohne Angabe |  | 729 | 728 | 1 | 43 | 35 | 0 | 0 | 85 | 0 |

**WP 19**

| reacting | seats | `beifall` | `heiterkeit` | `lachen` | `zuruf_mit_worten` | `zuruf_ohne_worte` | `zuruf_an_andere` | `widerspruch` | `unruhe` | `sonstige` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CDU/CSU | 246 | 48,207 | 1,274 | 466 | 13,589 | 599 | 407 | 200 | 2 | 9 |
| SPD | 153 | 49,614 | 1,144 | 730 | 11,626 | 1,247 | 297 | 306 | 4 | 8 |
| AfD | 92 | 22,598 | 340 | 1,199 | 16,364 | 1,844 | 364 | 311 | 8 | 6 |
| FDP | 80 | 30,385 | 837 | 386 | 12,092 | 685 | 235 | 133 | 2 | 8 |
| Die Linke | 69 | 32,416 | 554 | 520 | 11,894 | 1,447 | 234 | 289 | 6 | 12 |
| BÜNDNIS 90/DIE GRÜNEN | 67 | 34,506 | 771 | 740 | 14,922 | 1,791 | 394 | 345 | 2 | 5 |
| fraktionslos |  | 114 | 0 | 0 | 2 | 0 | 5 | 0 | 0 | 0 |
| Bundesregierung |  | 2 | 3 | 2 | 74 | 5 | 2 | 2 | 1 | 1 |
| Bundesrat |  | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| Sitzungsleitung |  | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| ganzes Haus |  | 184 | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Tribüne |  | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| ohne Angabe |  | 392 | 557 | 0 | 217 | 85 | 19 | 2 | 80 | 0 |

**WP 20**

| reacting | seats | `beifall` | `heiterkeit` | `lachen` | `zuruf_mit_worten` | `zuruf_ohne_worte` | `zuruf_an_andere` | `widerspruch` | `unruhe` | `sonstige` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SPD | 206 | 70,127 | 1,183 | 747 | 14,642 | 3,148 | 662 | 511 | 6 | 6 |
| CDU/CSU | 197 | 37,173 | 921 | 1,061 | 36,276 | 3,762 | 894 | 354 | 16 | 6 |
| BÜNDNIS 90/DIE GRÜNEN | 118 | 68,716 | 1,085 | 652 | 16,384 | 3,631 | 796 | 409 | 5 | 4 |
| FDP | 92 | 56,645 | 917 | 317 | 8,285 | 1,188 | 238 | 143 | 2 | 3 |
| AfD | 82 | 18,381 | 363 | 1,104 | 25,623 | 4,726 | 532 | 197 | 14 | 2 |
| Die Linke | 39 | 12,545 | 150 | 69 | 3,101 | 785 | 73 | 57 | 1 | 1 |
| Gruppe Die Linke | 28 | 2,870 | 20 | 4 | 185 | 138 | 2 | 9 | 0 | 0 |
| Gruppe BSW | 10 | 914 | 4 | 0 | 20 | 25 | 4 | 1 | 0 | 0 |
| fraktionslos |  | 2,021 | 6 | 1 | 60 | 24 | 16 | 3 | 0 | 0 |
| Bundesregierung |  | 3 | 4 | 2 | 69 | 16 | 8 | 1 | 1 | 0 |
| Bundesrat |  | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| Sitzungsleitung |  | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ganzes Haus |  | 112 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Tribüne |  | 8 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| ohne Angabe |  | 454 | 187 | 1 | 165 | 50 | 14 | 2 | 41 | 0 |

**WP 21**

| reacting | seats | `beifall` | `heiterkeit` | `lachen` | `zuruf_mit_worten` | `zuruf_ohne_worte` | `zuruf_an_andere` | `widerspruch` | `unruhe` | `sonstige` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CDU/CSU | 208 | 31,564 | 485 | 262 | 7,507 | 1,312 | 337 | 81 | 3 | 1 |
| AfD | 152 | 16,962 | 562 | 1,165 | 22,175 | 3,787 | 701 | 134 | 10 | 3 |
| SPD | 120 | 29,768 | 391 | 188 | 5,068 | 1,483 | 217 | 70 | 2 | 0 |
| BÜNDNIS 90/DIE GRÜNEN | 85 | 20,219 | 398 | 288 | 11,323 | 3,154 | 451 | 117 | 4 | 0 |
| Die Linke | 64 | 12,742 | 157 | 232 | 4,484 | 3,040 | 127 | 103 | 2 | 3 |
| FDP (misprint, see limits) |  | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fraktionslos |  | 50 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Bundesregierung |  | 0 | 2 | 2 | 24 | 7 | 2 | 1 | 0 | 0 |
| Bundesrat |  | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| weitere Sprechrolle |  | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Sitzungsleitung |  | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| ganzes Haus |  | 42 | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Tribüne |  | 0 | 0 | 0 | 0 | 5 | 0 | 0 | 1 | 0 |
| ohne Angabe |  | 218 | 40 | 2 | 27 | 9 | 1 | 1 | 29 | 0 |

"ganzes Haus" is "Beifall im ganzen Hause" and the like. "ohne Angabe" is a note that names no side ("Beifall", "Heiterkeit"), or a person without their group ("Beifall der Abg. [Name]").

### By who had the floor

| who had the floor | WP 18 | WP 19 | WP 20 | WP 21 |
|---|---:|---:|---:|---:|
| CDU/CSU | 49,038 | 49,190 | 61,921 | 32,084 |
| SPD | 32,621 | 36,471 | 51,480 | 18,551 |
| AfD | 0 | 36,793 | 28,633 | 33,128 |
| BÜNDNIS 90/DIE GRÜNEN | 25,299 | 24,554 | 35,990 | 19,821 |
| Die Linke | 25,074 | 24,944 | 11,980 | 13,310 |
| FDP | 0 | 24,559 | 25,985 | 0 |
| Gruppe Die Linke | 0 | 0 | 3,235 | 0 |
| Gruppe BSW | 0 | 0 | 1,373 | 0 |
| fraktionslos | 11 | 518 | 2,388 | 202 |
| Bundesregierung | 12,492 | 12,094 | 16,198 | 8,582 |
| Bundesrat | 318 | 563 | 1,092 | 107 |
| weitere Sprechrolle | 44 | 71 | 58 | 31 |
| Sitzungsleitung | 14,774 | 26,636 | 25,876 | 13,664 |
| ohne Angabe | 73 | 19 | 2 | 0 |

The floor is the last speaker printed before the note. While the chair speaks between two Reden or inside one, it is the Sitzungsleitung, and so it is during an address the Präsident gives as Präsident.

## 3. How far to trust it

| Check | Result |
|---|---|
| Every note accounted for, per sitting | 813 of 813 sittings |
| Comments read against `<kommentar` tags in the raw file | equal in 812 sittings; 20/25 has one more, a stage direction the file prints as `<name>`, which the parser already treats as one |
| 100 random comments per Wahlperiode, each reading compared with the text | 1 of 400 wrong (WP 18: 1, others 0). A misprinted tag, "[CDU/CS]", hid a second caller inside the words of the first. Fixed |
| A new draw of 400 after all fixes (491 notes) | 0 wrong. 226 were compared one by one; 174 had the same wording pattern as a comment already checked |
| About 28 comments from each rare case | "Schluss: 22.48 Uhr" was read as a call. Fixed |
| Review: 200 more random comments, read by a second AI agent | 0 wrong |
| Review and follow-up: search of all 673,280 comments for rare print forms, each hit read | 50 comments misread: 37 calls that lost their colon stood under `keine_reaktion` (one in a withheld unit); 6 notes left out a group the print names or put "ohne Angabe" beside it; 2 calls of a Bundesminister to someone else counted as ordinary calls; 3 misspelt reaction words, a call after a stray colon and a song. All fixed |
| Groups printed before a note's colon against the groups counted, all comments | none left out (4 before the review). Notes that name an office are left aside here |
| Recount with a second reader, written separately before this one, over the same comments | Beifall and calls per Zusammenschluss are the same in 668,620 of 673,211 comments (99.32%). In 4,533 of the other 4,591 this module finds more; 3,006 of those hold a note like "Heiterkeit und Beifall", whose Beifall the second reader leaves out. Per group and Wahlperiode, calls differ by 0.10% to 1.04% (the few of fraktionslose Abgeordnete aside), Beifall by at most 1.40% |
| First speaker of each stored Rede with a speaker marker | side as in the store for 61,570 of 61,570 |
| Paragraph before the note belongs to the stored Rede whose side has the floor | 520,296 of 520,390 notes placed with the Rede's own side. In 80 of the 94 others a second speaker of the same side has the floor, 12 stand in a withheld unit, 2 differ in how the text is printed |
| The other way round: notes placed with the Sitzungsleitung after a paragraph the stored Rede holds | 7, and the module is right: there the store counts the chair's handover as the end of the Rede (TODOS.md, "A chair's label printed as an ordinary paragraph") |
| Labels of the chair printed as ordinary paragraphs, roles printed with the name, reviewed speakers under a presidium label | 27 notes had the wrong floor: 14, 11 and 2. All fixed |

The comparisons were made by AI agents, the one that wrote the module and the ones that reviewed and fixed it, not by a person. No error in 400 still allows a true rate of up to about 0.7%.

`ReadSampleTests` holds the first 400 comments (`tests/fixtures/zwischenrufe/notes.tsv`), with every name and every word outside the grammar replaced, and the floor of 98% with an Art in each Wahlperiode.

## 4. Known limits

- **Unread misprints: 210 of 801,847 notes.** Examples: "[Name] [SPD]. Das ist falsch!" (36 calls that lost their colon or their words), "Beifall bei der SDP", "[Name] [SPD] [Ort]: …", "Beifall bei der AfD: …" (a lost caller or a wrong word), "[Name] [CDU/CSU], an Abg. [Name] [BÜNDNIS 90/DIE GRÜNEN]: gewandt: …", and a caller printed straight after a group with no dash between.
- **A misprint that reads well is taken as printed.** 21/115 prints "Beifall bei der FDP" though the FDP had no seats in WP 21.
- **A call with an addressee can be meant for the speaker.** The module does not compare the two. In at least 18 of the 7,998 notes under `zuruf_an_andere` they are the same: 15 name the Abgeordnete who has the floor, 2 say "an den Redner gewandt" just after the chair spoke, and 1 turns to the Präsidentin while she speaks.
- **A few lost breaks.** In 200,000 comments, 10 look like two notes read as one, for example where the dash is printed "–." or "?-".
- **A member of the Bundesregierung printed with a Fraktion tag** instead of the office counts for the Fraktion. The note does not say which was meant. For the floor the office counts through the whole `<rede>`, wherever the file prints it (since 2027-01-02). That moved one note each in 20/165 and 21/55, so the tables above are off by these two. In 21/58 the store holds an answer of a Bundesministerin in the Regierungsbefragung (`ID215802800`) as a question of her Fraktion, and the module counts its note for the Bundesregierung.
- **Notes in withheld units are not counted.** 1,987 notes stand in the 99 withheld units of 71 sittings. A `<rede>` that holds a withheld part is set apart whole, so some notes of its other speakers go with it. Most are in WP 18 (1,367).
- **94 notes have a floor "ohne Angabe"**, where the file names a speaker but no side the project knows (a guest's Ansprache counts for none, ADR 0004): 55 in the sitting of the Bundespräsident's oath (18/223: 25 the Bundespräsident, 13 his predecessor, 17 the Präsidentin des Bundesrates), 19 the Präsident of the Assemblée nationale (19/9), 18 a guest who sang and spoke (18/64), and 2 a Vizepräsidentin who spoke for herself while another chaired, printed with no Fraktion (20/196).

## 5. What wiring it in needs

Decisions first:

1. **The privacy check.** `docs/legal/clinic-2026-11/03-dsfa-schwellenwert.md` asks for a new check when Zwischenrufe are added. It is owed before the first `--publish` that holds them. Counts between groups carry no name, but a note about fraktionslose Abgeordnete, or about a group with one or two people present, can point to a person.
2. **Whether to show it in the first release.** The roadmap has it in stage 3.
3. **The key.** See below.
4. **Whether `zuruf_an_andere` stays apart** from the other calls, and whether a call addressed to the speaker belongs in it. Added into the calls, it would raise them by 1.7% to 2.9%, depending on the Wahlperiode.

**The key, weighed on 2027-01-02 with the 816 sittings of the baseline.** Recommended: sitting, who reacted and Art. That is the middle one of three scopes the privacy check of 2026-12-28 weighed: counts per side, without callers, words or Rede.

| Key | What a user could ask | Why not |
|---|---|---|
| Rede (`speech_id`) | who is heckled or applauded, by person, gender or topic | The row names the speaker. It needs a new threshold check |
| Sitting and who had the floor | which side is heckled by which | It looks anonymous and often is not: `speeches` names who spoke. Table below |
| **Sitting, who reacted, Art** | how often each group claps, laughs or calls out | Nothing about the person who spoke |

In how many sittings did only one person have the floor for a side, with a Rede or a Beitrag? There the floor names that person:

| Side | WP 18 | WP 19 | WP 20 | WP 21 |
|---|---:|---:|---:|---:|
| fraktionslos | 2 of 2 | 65 of 103 | 69 of 172 | 45 of 45 |
| weitere Sprechrolle | 8 of 8 | 7 of 7 | 4 of 4 | 2 of 2 |
| Gruppe BSW | | | 19 of 57 | |
| Bundesrat | 19 of 21 | 28 of 29 | 37 of 44 | 11 of 12 |
| Bundesregierung | 13 of 240 | 18 of 233 | 21 of 205 | 4 of 116 |
| Die Linke | 1 of 242 | 3 of 238 | 6 of 141 | 2 of 119 |

Then: one table keyed by sitting, who reacted and Art, with everyone outside the Fraktionen and Gruppen in one row; a second one, or a marked row, for notes without the double count, because the first adds up to more than the notes; the notes set apart and left over per sitting; and one recipe with notes per Zusammenschluss and Wahlperiode, absolute, per seat and per 10,000 words. Seats change within a Wahlperiode (`party_seats`). The text beside it must say that notes are not people and that the way of noting may have changed.

## 6. Reproduce

From the repository root, with `STORE` a data directory that holds `open-parlament.sqlite` and `xml/` (about 50 seconds of computing time). The first column names the table of section 2:

```python
import collections, sqlite3, sys
from pathlib import Path
sys.path.insert(0, "scripts")
import zwischenrufe

store = Path("STORE")
db = sqlite3.connect(f"file:{store}/open-parlament.sqlite?mode=ro", uri=True)
withheld = collections.defaultdict(list)
for number, rede_id in db.execute(
        "select p.document_number, w.rede_id from withheld_units w join protocols p on p.id = w.protocol_id"):
    withheld[number].append(rede_id)
counts = collections.Counter()
for path in (store / "xml").glob("plenarprotokoll-*.xml"):
    wahlperiode, number = path.stem.split("-")[1:]
    sitting = zwischenrufe.count_sitting(path.read_text(encoding="utf-8"), withheld=withheld[f"{wahlperiode}/{number}"])
    counts["census", wahlperiode, "sittings"] += 1
    counts["census", wahlperiode, "comments"] += sitting.comments
    counts["census", wahlperiode, "notes found"] += sitting.found
    for reason, count in sitting.set_apart.items():
        counts["census", wahlperiode, f"set apart, {reason}"] += count
    for (floor, art), count in sitting.notes.items():
        counts["census", wahlperiode, "notes counted"] += count
        counts["census", wahlperiode, art] += count
        counts["who had the floor", wahlperiode, floor] += count
    for (_, reacting, art), count in sitting.reactions.items():
        counts["who reacted", wahlperiode, reacting, art] += count
for key, count in sorted(counts.items()):
    print(*key, count, sep="\t")
```
