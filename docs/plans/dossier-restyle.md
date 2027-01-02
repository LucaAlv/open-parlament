# The Dossier after DESIGN.md

Restyle step of row 6 in `docs/plans/render-layer-and-order.md` ("the render plan"). It closes the Dossier part of "Apply DESIGN.md to the site" in `TODOS.md`. Two more entries, "Readable Tagesordnungspunkt titles on the Dossier" and "A Tagesordnungspunkt with hundreds of Drucksachen shows them all at once", close only with the departures D1 and D2.

[m]: measured on 2026-12-31 on the baseline store (813 Sitzungen, 8,395 Tagesordnungspunkte, 61,787 Reden, 46,743 Beiträge) or on the 813 pages written from it. [r]: measured in the plan review of the same day.

## ELI5

The Dossier is the page of one Sitzung. It still has the old look. This plan gives it the look of the converted pages and follows `DESIGN.md` as it stands, apart from two exceptions ("Big decisions", item 1). Four pull requests do that, one after the other, each small enough to read. The ranking "Meiste Reden" stays, the list of speakers stays, and the Reden stay closed until a reader opens one, as today.

Four ideas for a better page contradict `DESIGN.md` or go beyond it: titles taken from the printed paragraphs, a fold for long lists of Drucksachen, one list of speakers and Reden instead of two, and a list of the items in sitting order. Each is a small pull request of its own on top (D1 to D4), and the owner can refuse any of them without touching the rest.

## Before → after

| | Today | After PR 4 |
|---|---|---|
| Look | own stylesheet and three scripts on every page | shell, `site.css`, `site.js` |
| Reden | list of speakers, then closed cards | the same; a closed Rede says when it has a Zwischenfrage or Kurzintervention |
| Long headings | label as title, wording below | the same, wording on a slip |
| Drucksachen | all as pills; 265 of them are 4,250px high at 375px [r] | all visible in tight columns; the same 265 about 1,930px [r] |
| Meiste Reden | sticky box beside the page, folded on a phone | first section, all rows, one share line each |

## Why it matters

Person pages, the archive, Gesetzesvorhaben and Puls link about 154,000 times into Dossiers [r]. It is the page where a figure is checked against the record.

## What caused this work

Slice 5 is built: the page reads the store. The restyle is the next step of row 6.

## Big decisions

1. **The restyle follows `DESIGN.md`, with two exceptions the owner has not decided.** Zwischenfragen stay in the list of Beiträge (item 6 below), where `DESIGN.md` says one "stays inside the Rede". A Sitzung whose votes were fetched in part, or whose fetch failed, gets the thin gap (section 2, "Vote"), where `DESIGN.md` keeps the thin form for what a whole build or release lacks and the box for an empty place in the view. Every other departure is its own PR (section 9).
2. **Four PRs, not one.** L5 of the render plan asks that copy and look never change in one PR. The earlier version of this plan had both in one PR of seven commits.
3. **Reden stay closed, below the list of speakers.** `DESIGN.md` asks for one slip per Rede and does not say whether it is open or closed; the text of PR 4 says so. Open, 21/75 is 155,912px high at 1280px instead of about 15,000 (comparison pictures of 2026-12-31), and 21/84 306,558px at 375px instead of 21,620 [r].
4. **A second check beside the page compare.** `compare_page_content.py` cannot find a lost paragraph where blocks move (section 6), so every Rede on the page is compared with the store.
5. **The ranking keeps its place, id and order,** and loses its script, its sticky box and its second bar.
6. **Zwischenfragen stay where today's page has them,** before the Reden. The store has no place for them inside the Rede. Storing it is parser work and goes to `TODOS.md`.
7. **Bigger outcome (recommended off):** a page per Rede, which a reader could cite. It takes 61,787 more pages and new link targets.

## Implementation plan

The page is one 1,300-line function with its own CSS. The idea: change the words and places first on the old look, where a strict diff shows them, then swap the markup under a page whose text no longer moves. New parts are one component module, one module for the vote panel and one content check. About 1,000 lines of CSS and 220 lines of script go.

### 1. Inventory

Code is `scripts/render/pages/dossier.py` unless a file is named. "Kit" is `scripts/render/`.

| Part today | Becomes | In |
|---|---|---|
| Header, eyebrow, footer with its own nav | `shell.page(active="overview", back=("Sitzungen", "overview.html"), depth=1)`; "Das XML-Protokoll gilt als maßgeblich." is its `data_note` | PR 4 |
| Subtitle with ISO dates | a `note` line under the page head, section 2 item 3 | PR 2 dates, PR 4 place |
| – | Stand line; no Zitieren line (L2: waits for the release work) | PR 4 |
| Four metric tiles | `lists.figures` | PR 4 |
| `render_cut_gap`, id `cut-gap-title` | `provenance.gap`, which gets a heading with an id and a body; DIP's list in `lists.folded_group(quiet=True)` | PR 3, 4 |
| "Meiste Reden" (`#aufmerksamkeitsrang`) | section "Meiste Reden", section 2 item 6 | PR 2, 4 |
| `.notice`: parser warnings (655 pages [r]) | section "Hinweise zu den Daten" at the end, on the ground, one paragraph each | PR 4 |
| Profile notice (all 813 pages in a build without abgeordnetenwatch.de [r]) | `gap(thin=True)`, the form `DESIGN.md` gives a source a whole build lacks, in the same section | PR 4 |
| `article.top-card#top-<index>` | `<section class="item" id="top-<index>">` on the ground, a hairline between two | PR 4 |
| Eyebrow, "17 Reden" score, "↑ Meiste Reden" | a `note` line under the title, and the link at every width | PR 4 |
| `render_top_parts` | same parts, on a slip that names the Protokoll, without a page: the store knows the page of the item's first Rede, and the heading can stand pages before it (21/50 TOP 9) | PR 4 |
| Politikfeld chips | `lists.tag_list` | PR 4 |
| Drucksachen pills | all visible in columns, only the linked ones 44px high (section 4) | PR 4 |
| Sentences on Beiträge, withheld and erased units, with the ids of the units | same sentences in `note`, ids kept | PR 4 |
| Beiträge (`render_contribution_details`, id = occurrence id) | rows that open to a slip: `provenance.beleg` with an id | PR 3, 4 |
| Redeanteil and Textumfang bars | two neutral `lists.share_line` | PR 4 |
| Party stack and badges | `lists.tally` per Fraktion | PR 4 |
| Vote panel (`features/votes.py: render_vote_summary`) | section 2, "Vote"; new `render/pages/_dossier_votes.py` | PR 4 |
| "Rednerinnen und Redner" | list of the speakers, each row one full target | PR 4 |
| `details.speech-card#speech-<index>-<rede>` | `components/speech.py: speech()`, a closed `<details>` with the slip inside | PR 3, 4 |
| `#sitting-votes` (23 pages [m]), "Beiträge ohne gesicherte TOP-Zuordnung" (133 pages [m]) | the same section form after the last item | PR 4 |
| KI-Zusammenfassungen | nothing: none exist, not in v1. The page stops calling the component | PR 4 |
| Development view | `page(dev=True)`, records in `folded_group` with `<pre class="code">`; publication refuses the page as today | PR 4, `.code` from `claude/daten-restyle` |
| `attention_runtime_script`, `speech_hash_runtime_script`, theme script | `site.js`: `unfold` also opens a Rede and a Beitrag and scrolls to it. A browser opens only what encloses a link's target, not the target itself | PR 3 |

**Ids that other pages link.** All links from the built site into Dossiers were followed [r]; none is broken today.

| Id | Linked from | Links |
|---|---|---|
| `speech-<index>-<rede>` | person pages 61,787, Gesetzesvorhaben 32,169 | 93,956 |
| occurrence id of a Beitrag | person pages | 46,644 |
| `top-<index>` | Gesetzesvorhaben 11,893, week feed 123, Puls 32 | 12,048 |
| `vote-<id>` | Gesetzesvorhaben 1,074, archive 742 | 1,816 |
| `cut-gap-title` | Puls and week feed, when the week holds a cut Sitzung | 0 in this build |
| `sitting-votes` | Puls (`puls.py:52`), when a vote has no Tagesordnungspunkt | 0 in this build |

The last two have no link in the baseline build, so only a test protects them. A vote under two Tagesordnungspunkte has its id on the first panel alone (`_panel_id`); a second one would be a double id. `aufmerksamkeitsrang` and the ids of withheld units are linked only inside the page and stay.

**What goes, by name.** Nothing else may be missing after PR 4:
- in the ranking: the bar of the Redetext (its share stands in words at every item), the tooltip with the whole heading (it stands at the item), the fold with its button, and the mark of the item in view;
- the hover texts of the bars and stacks (16,764 on the bars [r]); their figures stand beside them in words;
- "Seite" twice and the profile link twice per speaker: once each, at the slip;
- "Bezugsrede" on the 2,939 Kurzinterventionen and Erwiderungen that now stand in that Rede;
- the coloured pills: the word stays;
- the footer's own nav: the shell has every target;
- the KI component, which prints nothing.

### 2. The new page

One column at every width, no sticky box. At 375 and 320px everything stands in one column. The order of the blocks in an item is today's, so that the compare of PR 4 stays readable.

**Head**
1. Back link "Sitzungen". h1 as stored.
2. Stand line. A page written by `render_dossier.py` alone gets "lokaler Build", because its store holds one Sitzung and would name it as the newest.
3. Under the page head a `note` line on the ground: "Sitzung vom 12.06.2026 · verteilt am 15.06.2026 · Plenarprotokoll 21/84 (PDF)", the last part a link. It is no identity line: `DESIGN.md` keeps that for pages about one person, and says "its protocol's own date stands with the protocol". Without a distribution date (all of Wahlperiode 18) that part is missing, as today.
4. Cut file: the gap, wording unchanged.

**Opening**
5. Figures: Tagesordnungspunkte · Reden · Drucksachen · "Namentliche Abstimmungen" (today "Abstimmungen", which reads as if a 0 meant that nothing was voted on).
6. h2 "Meiste Reden" with "Nach Anzahl der Reden sortiert". One row per Tagesordnungspunkt, all of them (median 7, most 48 in 18/221; over 30 on 16 pages [r]). A row: link with label and subject, what the item was on for in `note`, then `share_line` "17 von 118 Reden (14 %)". Subject and procedure come from `split_heading`, as on Sitzungen: an Antrag's title is the wording of whoever tabled it, so it never stands without its procedure. An interrupted item stays one row, linked to its first part with a Rede. The empty states keep their wording.

**Each Tagesordnungspunkt**
7. h2: a heading of one paragraph of up to 140 characters, else the label, as `DESIGN.md` and today.
8. Note: "Tagesordnungspunkt 33 · S. 10219 B bis 10236 A · 17 Reden", without the label where that is the title. Then "↑ Meiste Reden".
9. Wording in parts on a slip, whole. The markers and weights are today's; the width is the shared measure, which `DESIGN.md` already settles.
10. "Politikfelder: …".
11. h3 "Drucksachen" and all references, laid out as section 4 says. On the ground: `DESIGN.md` says "A list or table is the site's arrangement, so it sits on the ground", and this one is put together from the XML and DIP. A `note` under it names both. Runner-up: a slip with one part per source; the 15,446 references that both sources name [r] would then stand under one of them only.
12. The sentences on Beiträge, withheld and erased units, then the Beiträge as rows: name and kind; open, a slip with "Quelle: Plenarprotokoll 21/84, S. 10219", the links ("Enthaltende Rede", "Bezugsrede", "Enthaltender Beitrag") and the text. The link to the person moves from the closed line into the open part, since a link inside a `<summary>` is two controls in one.
13. Share lines: "Reden" with "17 von 118 Reden der Sitzung (14 %)", "Redetext" with "80.512 Zeichen, 15 % des Redetextes der Sitzung". A resumed item says "17 in diesem Teil, 38 im ganzen Tagesordnungspunkt". A Sitzung without a Rede: today's sentence.
14. Tallies per Fraktion, `scale=1`, in the order of `site_store.seat_order`: `DESIGN.md` wants one order within a view, by size, and today every item has its own.
15. Votes, then the speakers, then the Reden.

**Vote** (713 of 742 votes stand at an item [m]). On the ground, in today's order:
- h3 "Namentliche Abstimmung" with today's result word ("berechnet" included, 8 votes [r]), the title link, the vote's Drucksachen;
- `render_vote_lead`'s sentence, the committee line (742 votes [r]), "Bericht und Debatte beim Bundestag" (333 [r]), "Worum es geht", the sentence on an inverted vote (113 [r]) and the link reviews. The earlier version of this plan did not name these six;
- a slip with origin "bundestag.de, Abstimmung …" and "Abstimmungsliste (XLSX)" that holds only `votes.totals`, the counts as printed;
- on the ground again, one row per Fraktion: name, `counts_text`, Mehrheitsvotum as `votes.cast`, then the names of those who voted otherwise. `DESIGN.md` lists "Mehrheitsvotum and Abweichungen", the derived "angenommen" and "für"/"gegen" on an inverted vote under `ground`; the earlier version had the first two on the slip. All of them are now on the ground. In the 87 votes with a re-filed count the row says so "in words, with both numbers and the source"; today's sentence names only the people, and the re-filed Stimmen give the Bundestag's number;
- `folded_group` "Einzelstimmen (N Abgeordnete)": a slip with one `h4` per Fraktion and each name linked to its person page, with `votes.cast` without its "(hier: …)", which is ground and stands in the sentence above. Not `votes.wall_text`: it prints names without links and refuses an incomplete group.
- `strip`, `key` and `wall` stay out. They raise `UnsettledVoteState` where `votes.inverted` is NULL, 629 of 742 votes [m]. `claude/vote-direction-known` lowers that number; it does not reach zero. The wall belongs to a vote's own page (step 6a).
- No vote at an item: today's sentence stays as a `note` line. `not_requested`, `partial` and `failed` become `gap(thin=True)`.

**Speakers and Reden** ("Reading a speech" in `DESIGN.md`)
- h3 "Rednerinnen und Redner": one row per Rede in order: Fraktion bar, name, Fraktion or office, "S. 10219 B". An Ansprache has a row too, with "Ansprache" where a Rede shows the Fraktion. The whole row links to the Rede, opens it, and is at least 44px high.
- h3 "Reden": one `<details id="speech-…">` per Rede, closed as today. Its line: Fraktion bar, name, page, and what the Rede has: "mit 2 Zwischenfragen und 1 Kurzintervention" (4,602 Reden have a Zwischenfrage, Kurzintervention or Erwiderung [r]). Open: a slip as wide as the measure, "Quelle: Plenarprotokoll 21/84, S. 10219 B", linked to the PDF page; name as `h4` in `name-large` with the bar; paragraphs in `body`. Under the slip, on the ground, "Profil auf open-parlament" and "Profil auf abgeordnetenwatch.de": they supply no line of the sheet.
- **Kurzintervention and Erwiderung** are printed after the Rede. They stand at the end of its slip, between hairlines, under an h4 with the kind and the name, and "Nicht als Rede gezählt." `DESIGN.md` wants them there, and the store has their order: 2,939 of 3,010 follow their Rede directly [r]. The other 71 follow another Rede or have no stored one; they stay in the list of Beiträge with their link. Runner-up: leave all in that list, as today.
- **Zwischenfrage (3,669)** is printed inside the Rede. The store has its Rede and an order, but no place in the text, so it stays in the list of Beiträge, as today. Under that list, once per item that has one: "Zwischenfragen druckt das Protokoll innerhalb der Rede. Hier stehen sie davor, mit einem Link zur Rede." The open Rede links each of its Zwischenfragen. The sentence must not speak of "Beiträge": of Kurzinterventionen and Erwiderungen it would be false, and 1,381 Reden have only those [r].
- **Ansprache (15 on 10 Sitzungen):** a closed row of its own in document order; open, a slip under a small heading "Ansprache", with origin line, name without a Fraktion bar, the printed role and "Nicht als Rede gezählt.", as `DESIGN.md` says. It keeps its id. The store's `sequence` gives its place, and no Ansprache shares a number with a Rede [r].

**End.** `sitting-votes`, Beiträge without an item, then h2 "Hinweise zu den Daten". The warning on cursor pagination (534 Sitzungen [m]) stays there too.

**States.** Without JavaScript everything can be opened and read; a link to a Rede or Beitrag lands on its closed row. By keyboard: rows, links and `<summary>` only, no script control but the theme button. In print a Rede or Beitrag stays closed unless the reader opened it, as today: a median Sitzung has 326,000 characters of Reden [r], more than 100 pages. The Einzelstimmen open, as every `.fold` does. The `h2` stays with its wording, "↑ Meiste Reden" goes.

### 3. Titles from the paragraphs (D1 only)

`top_title(item) -> TopTitle | None` in `scripts/top_titles.py`, read from the heading paragraphs, on the first entry of `top_parts`. In this order:

1. **Format.** After "Aktuelle Stunde", "Vereinbarte Debatte" or "… Regierungserklärung durch …": the next line that is not "auf Verlangen …", "auf Antrag …" or "gemäß …". If it starts in lower case, the format stands before it.
2. **Einzelplan.** The text after "hier:", with the name of the Einzelplan if that is a line of its own.
3. **Bold line** (`T_fett`, `T_E_fett`), verbatim, with the bold lines directly after it. Skipped: Drucksache lines, "Berichtigung", "Federführung strittig", readings ("Dritte Beratung"), a line in lower case, KOM, SEK, JOIN, SWD and Ratsdok numbers, lines that are only "und", "mit", "sowie" or "zu".
4. **Bill.** "… eingebrachten Entwurfs eines Zweiten Gesetzes zur X" gives "Zweites Gesetz zur X". Only the case changes.
5. **Plain line** directly after "Beratung des Antrags …" (Wahlperioden 18 and 19).

3 and 4 apply to whichever comes first in print. **An item of six or more parts keeps its label** (new, below). Nothing found: the label, 99 items [m].

**Check in the review [r].** 60 items drawn at random (own seed) from the 6,859 with a title, each read against its stored paragraphs. No title has a wrong word and none belongs to another item. **Five of 60 mislead:** they name the first of many unrelated bills as if the item were about it: 20/106 TOP 32, 19/95 TOP 27, 19/46 TOP III, 19/173 TOP 33 (37 parts, among them animal welfare and the Sozialcharta) and 18/215 TOP 34. "und weitere Punkte" does not repair that. All five have six or more parts, as 502 of the 6,958 laid-out items do. With the new rule none of the 60 misleads; one good title (19/176 TOP 7) is lost. Runner-up: title plus "und weitere Punkte" for these too.

At least 2,162 of the 3,551 bold titles are the wording of an Antrag from a Fraktion or Abgeordnete [r] ("Verein Indymedia verbieten"). The wording right below says whose it is. Wherever such a title stands alone, as in a list, its procedure stands beside it.

**Signs.** "und weitere Punkte" at weight 400 where the item holds more than the title names. "…" at the end where the title goes on. A "…" at the start is the Protokoll's own open number ("… Gesetz zur Änderung …").

**Wait for `claude/heading-lines-2`.** It reads the openers `heading` leaves out today (21/71, Zusatzpunkt 2; 834 items have at least one [m]). The rule of the earlier version that put them back is therefore gone, and so is the plan to print them on the card: the page would state more than `heading`. Measure the table again on a store built after that branch:

| Result before that branch [m] | Items |
|---|---|
| Short heading, title as today | 1,007 |
| No heading, titled by its label | 430 |
| Laid out in parts | 6,958 |
| … with a title by the rule | 6,859: bold 3,551, bill 2,568, format 659, Einzelplan 43, plain 35, format alone 3 |
| … nothing found | 99 |
| Longer than 140 characters | 1,240 |
| Cards that share their `<h2>` on a page | 221 on 73 pages → 58 on 21, before the six-part rule |

**Against the lists.** `split_heading`, which Sitzungen and person pages show, gives another title for 105 items; 66 of them have a dropped opener. Separately, 17 headings keep "… Gesetzes" in the genitive there. File both in `TODOS.md`.

### 4. Long lists of Drucksachen

Over 8,395 items [m]: none 1,122; more than 10: 1,683; more than 12: 1,361; more than 20: 708 on 278 Sitzungen; more than 50: 62; more than 100: 6. Longest: 265 (19/236).

**In the restyle all are visible, in tighter rows.** `DESIGN.md`: "Don't make anything a tap target below 44px". Only a linked reference is a target. In 19/236 only 16 of the 265 are links, because the protocols of Wahlperioden 18 and 19 print most numbers without one; in all lists 54,119 are links and 7,493 are not [r].

- A `<ul>` as a grid at every width: `repeat(auto-fill, minmax(4.75rem, 1fr))`, gap 8px, in `figure-small`. That makes four columns at 375px and three at 320px. A long label ("BR-Drs. …") spans two columns.
- A linked reference is 44px high, an unlinked one 24px. A row with one link in it is 44px.
- The heading "Drucksachen" stands above the list, not beside it. Today it takes a third of the width and leaves two columns.

Height of the block with its heading, measured on today's page and on a trial page with `site.css` [r]:

| | today 375px | after 375px | today 320px | after 320px |
|---|---|---|---|---|
| 265 references, 16 linked (19/236) | 4,250 | 1,927 | 8,474 | 2,542 |
| 134 references, all linked (20/203) | 2,266 | 1,605 | 4,354 | 2,133 |

The same 265 with every row at 44px: 2,969. So nothing has to be folded for the page to get shorter. The fold is D2, a PR nothing else depends on. Runner-up: commas in running text, where a link needs no 44px; that would call a list a sentence.

### 5. Shared code

| Helper | Other callers | What happens |
|---|---|---|
| `render_party_stack`, `render_politikfeld_tags`, `POLITIKFELD_CHIP_CSS`, `global_header_styles`, `page_scripts` | Puls, partly home and Daten | stay; the Dossier stops calling them |
| `render_result_badge`, `render_document_links` | archive, Gesetzesvorhaben | stay; `site.css` has their rules |
| `features/votes.py`: panel, rows, Einzelstimmen, context | Dossier only | markup moves to `_dossier_votes.py` in `Html`; facts and wording stay |
| `render_vote_stack`, `render_vote_pills` | only `features/votes.py` | deleted |
| `VOTE_RESULT_BADGE_CSS`, `DOC_LINK_CSS`, the page's `<style>` | tests | deleted |
| `compare_page_content.MEANING_CLASSES`: `vote-yes`, `vote-no`, `vote-abstain`, `vote-absent`, `vote-split` | its test wants a CSS rule for each | removed with the CSS, as step 3 did with `vote-badge`. The compare of PR 4 then runs with the script of the commit before |

`Stored` gets `newest` and `seat_order`, read once in `StoredDossiers.__init__`.

**Build order (PR 1).** `render_static.write` runs in `render_site`, after the Dossiers. It also runs right before the first Dossier, in both build paths of `build_site.py` and in `build_demo_site.py` (not where the output directories are created: a refused run writes no file). `render_dossier.py` writes the assets beside its output from PR 4 on, when a Dossier links them. A leftover Dossier would link a pruned stylesheet and fail every later build with `missing-asset`. So after the last page a build that wrote the whole store deletes the `protocols/plenarprotokoll-<number>-<number>.html` it did not write and prints their names, also when it ends with exit 1 because a Sitzung was not acquired.

**Branches in flight.**

| Branch | Why it matters | Order |
|---|---|---|
| `claude/compare-hidden-differences` | without it the compare reads neither share lines nor folded or hidden text | before PR 2 |
| `claude/quellen-restyle` | same lines in `lists.py`, `site.css`, `NOT_RESTYLED` | before PR 3 |
| `claude/heading-lines-2` | changes headings and `top_parts` | before D1; before A is written, or after C |
| `claude/bills-from-store` | same helpers in `features/votes.py`, same browser check | before PR 4 |
| `claude/vote-direction-known` | the number of votes without a direction | any |

### 6. Order of work

Tests **and** browser checks are green after every commit. Pages are written three times from one store with one `SOURCE_DATE_EPOCH`: A before PR 2, B after PR 2, C after PR 4.

**PR 1. The assets exist before the first Dossier.** One commit, under 200 lines. Full site from the store identical before and after.

**PR 2. Wording and places on the old look.** Three commits:
1. `tests/dossier_content_check.py` (below), green on A.
2. Wording: German dates, "S. 10219 B bis 10236 A", "Namentliche Abstimmungen", the share sentences without "extrahiert", subject and procedure in the ranking, the ranking's note without colour names, Mehrheitsvotum of an inverted vote as "Nein (hier: für den Antrag)", one order of the Fraktionen.
3. Places: Ansprachen into document order; Kurzinterventionen and Erwiderungen to the end of their Rede with "Nicht als Rede gezählt."; what a closed Rede has, on its line; the sentence on Zwischenfragen. `speech_hash_runtime_script` also opens the Rede around a Kurzintervention, because person pages link it.

A to B is compared by kind and counted; the two moves touch 2,939 and 15 cards. Ten pages are read in full.

**PR 3. The parts, on the specimen page only.** `speech.py`, `beleg` and `gap` with an id, `.item`, speaker row, ranking row, the grid of Drucksachen, print rules, `unfold` in `site.js`, `specimen.py`, `komponenten_browser_check.js`. No page changes: the site differs only in the names of the stylesheet and the script. `DESIGN.md`: four new inventory rows (Ranking, Tagesordnungspunkt, Drucksachen, Speakers), because these parts had none. `.code` is not part of it: `claude/daten-restyle` builds it, and PR 4 needs it if that branch is refused.

**PR 4. The restyle.** Three commits:
1. `_dossier_votes.py` with its tests, not called yet. The source rules apply to it from the start.
2. `page()` returns `shell.page(…)`. In the **same** commit, because each turns red alone: the `<style>` and the two CSS constants go (the file leaves `NOT_RESTYLED`, and a hex colour or "heute" in it is then refused), `MEANING_CLASSES`, `test_global_header.py`, the ported tests, the new browser check, and the two old checks that read a Dossier: "cut dossier" in `run_bills_browser_check.mjs` (`details.cut-list`, `.top-head`) and the speech links in `bills_browser_check.js` (`details#speech-…`, `.open`). The earlier version had the browser checks in a last commit, with red ones until then.
3. Functions, scripts and tests nothing calls any more; `TODOS.md`; the result paragraph in the render plan.

A reader starts with commit 2's `page()` beside a specimen page and skips commit 3, which only deletes.

**Gate of PR 4:** the compare B to C over 813 pages. Expected, each counted: the frame; `style` widths of stacks, now ticks and counts; origin lines; the parts that go (section 1). A lost id or link is a defect.

**Can the compare find lost content?** Tried on 21/84 [r]: one paragraph of a Rede without a digit was deleted.

| Case | `compare_page_content.py` | `--multiset` |
|---|---|---|
| only the paragraph is missing | 1 difference, found | **no difference** |
| speakers and Reden change places | 467 differences | no difference |
| both | 468, and the output ends with "52 more … not shown" | **no difference** |

So the compare works for PR 4, where the order stays, and fails where blocks move: PR 2 commit 3, D3 and D4. `tests/dossier_content_check.py` closes that. It reads the store and a folder of pages and checks, under the id of each element: every paragraph of each Rede and Beitrag exactly once and in order; every heading paragraph that makes `heading`; every Drucksache with its address; every vote with its counts and every Stimme; the names of withheld and erased units; every link target of the page before, unless named. It is run by hand on all pages, and in the test suite on the fixtures.

**What neither can see:** states the store does not hold. It has no profile of abgeordnetenwatch.de, no vote without a result and no `partial` or `failed` source. Fixture tests cover those.

**Departures.** One PR each on top of PR 4, in any order (section 9).

### 7. Tests

Each with the repo's `# Value:` line. In `tests/test_dossier_page.py` unless a file is named.

| PR | Protects | Fails when |
|---|---|---|
| 1 | assets exist before the first Dossier; a leftover Dossier goes, none on a partial build | an interrupted build leaves unstyled pages; the next build stops |
| 2 | each Rede and Beitrag stands once, under its id | a move drops or doubles one |
| 2 | a Kurzintervention stands at the end of its Rede, one that follows another Rede in the list | it is counted, lost or put into the wrong Rede |
| 2 | the line of a closed Rede names its Zwischenfragen and Kurzinterventionen; the sentence on Zwischenfragen stands only where there is one | a reader does not learn they exist; the sentence is said of a Kurzintervention |
| 2 | an Ansprache stands between the Reden around it | the order comes from the kind |
| 3 | `beleg` and `gap` with an id; `speech` escapes a hostile paragraph (`<script>`, 20,000 characters without a space) | a link loses its target; escaping is bypassed |
| 4 | every id of the table in section 1 exists once, `sitting-votes`, `cut-gap-title` and a vote under two items included | a link from another page leads nowhere |
| 4 | speakers: one row per Rede and Ansprache, Fraktion or office, page, link to an existing slip | a row leads nowhere |
| 4 | both profile links, on a fixture with abgeordnetenwatch.de | the store has none, so no compare sees the loss |
| 4 | vote with `inverted` NULL, inverted, tied, without a result, with a re-filed Stimme, with an incomplete group | `strip` or `wall` is called; a sentence is lost |
| 4 | Mehrheitsvotum, Abweichungen, "berechnet" and "für"/"gegen" stand outside the slip | a figure this site worked out looks like the record |
| 4 | votes `not_requested`, `partial`, `failed`; complete and none | absence and missing data look alike |
| 4 | long heading: label once, whole wording; 21 Drucksachen all visible | a departure slips in unasked |
| 4 | withheld and erased units: names, count, ids | a unit is silently missing |
| 4 | one Dossier written alone names no newest Sitzung | the Stand line is false |

**Ported in PR 4:** `TopWordingTests` (19), the tests of `AttentionRankingTests` on rows, order, resumed items, label and empty states, the document and source link tests of `DossierLayoutTests` and `DossierSourceLinkTests`, and the Dossier assertions in the 15 other files that import the page. **Deleted:** `CurrentTopHighlightTests` (21), and the tests on the fold, the sticky box, the script and the page's own CSS, because that behaviour is gone.

**Browser check** `tests/dossier_browser_check.js` at 1280, 375 and 320px, light, dark and print, on a fixture with a cut file, a vote, 21 Drucksachen, a resumed item, an Ansprache, a Kurzintervention and a heading of 300 characters: no sideways scroll (`clientWidth <= width`); targets at least 44px; Tab reaches every row and shows focus; a hash on a Rede, on a Beitrag and on a Kurzintervention inside a Rede lands in view and open; with scripts off every `<details>` opens; print shows what was open; in the list of Drucksachen every link is 44px high and four references share a row at 375px. By eye in both schemes: 21/84, 19/236, 19/55 (cut), 18/237 (heaviest), 20/209, 18/217 (188 Beiträge), 18/4 (no Reden), 18/223 (four Ansprachen).

**Per departure:** listed in section 9.

### 8. Weight and time

| Today [m] | |
|---|---|
| 813 pages | 608,391,495 bytes, median 634,185 |
| Largest | 18/237 2,943,062 bytes (gzip 662,395), 83,549 tags |
| Inline CSS and script on every page | 43,705 + 14,372 bytes, replaced by shared files loaded once |
| CPU for all 813 | 9.8 s in `dossier.page`, 21.8 s reading the store |

Heights with closed Reden today, 375px / 1280px [r]: 21/84 21,620 / 15,016; 20/209 25,390 / 16,598; 18/237 94,432 / 57,024; 19/236 140,889 / 78,518.

After PR 4: same store, same machine. Stop and look for the cause if the total size grows, if `dossier.page` takes more than twice as long, or if one of these four pages is taller than today at 375px.

### Alternatives

Points `DESIGN.md` is silent on (7 to 15 of the earlier list) and choices of detail, as this plan proposes them. The two rows marked (D1) hold only if the owner accepts D1; on the first of them `DESIGN.md` is not silent: it sets an official title of more than about 140 characters "in `body`, not in a heading".

| Choice | Runner-up | Wrong if |
|---|---|---|
| Titles over 140 characters (D1): `body` at 600, still the `<h2>`, never clamped | keep the label for them | they read as running text |
| "und weitere Punkte" at weight 400 in the heading (D1) | a line below | screen readers stumble over it |
| Beiträge as rows that open to a slip | open slips | up to 192 in one item: too long either way |
| Withheld and erased units as sentences in `note` | a gap box each | readers miss them |
| Reden closed | open slips | readers want to read a Sitzung from top to bottom |
| Closed Reden and Beiträge stay closed in print, as today | all open | people print a Dossier for its text |
| Development view: `folded_group` and `.code` | keep the old markup | – |
| "keine namentliche Abstimmung" (7,862 items [m]) stays as a `note`; the pagination warning stays | drop both | neither helps a reader; then a small wording PR |
| Openers `heading` leaves out wait for `claude/heading-lines-2` | print them on the card | that branch does not land |
| All ranking rows visible | five and a fold | 16 pages with over 30 rows start too low |
| Fraktion rows of a vote on the ground, not on the slip | a table on the slip | – |
| Four PRs | one with seven commits | – |

### Trade-offs

- Speakers stand twice, in their list and as the line of each closed Rede, as today. D3 removes that.
- PR 2 works on markup that PR 4 replaces. That is the price of a compare that means something.
- Zwischenfragen stand outside their Rede until the parser stores their place. PR 4 files that in `TODOS.md`.

### What can't be undone

Nothing: the pages are rebuilt from the store, no schema and no figure changes, and nothing is published. The deletion of leftover pages in PR 1 removes files a build can write again.

### What's still uncertain

- The numbers of section 3 after `claude/heading-lines-2`.
- Whether Safari and Firefox find text inside a closed `<details>`. Today's page has the same limit. Look by hand; write the result into the landing note.

### 9. Departures, one PR each

None is part of PR 1 to 4. Each stands on PR 4, in any order, and changes `DESIGN.md` in the same PR. Each works if the others are refused.

| | What changes | Sentence in `DESIGN.md` that has to change | If the others are refused | Recommended |
|---|---|---|---|---|
| **D1** Derived titles | section 3; 6,859 items at most, fewer with the six-part rule. The wording below stays whole, title line included | "Every other one is titled by its label …"; "No short title is added, because the record prints none." | the ranking keeps `split_heading` | yes, after `claude/heading-lines-2` |
| **D2** Drucksachen fold | from 21 on (708 items [m]) `folded_group("265 Drucksachen")` holds all; open in print | "never fold or remove a source": add "except a list whose line gives its full count" | touches one function; nothing depends on it | no: the tight rows of section 4 take away more than half of the height already |
| **D3** One list of closed Reden | the list of speakers goes; the line of each closed Rede takes over what its row says (Fraktion or office); one heading, "Reden" | "Above the slips, a list of the speakers in order" | touches the two lists only | yes: the same names stand twice, one list below the other |
| **D4** Items in sitting order | h2 "Tagesordnungspunkte" in place of "Meiste Reden": one link per item with its number ("TOP 33"), subject, procedure and "17 Reden"; `aufmerksamkeitsrang` and "↑ Meiste Reden" go, "↑ Tagesordnungspunkte" comes | "Contents list" is only for long text pages: add this use, with the count | titles from `split_heading`; from D1 if accepted, still with the procedure | yes: it also works as a contents list |

**Tests.** D1: ten titles from their stored paragraphs; six parts keep the label; "und weitere Punkte" exactly where there is more; every heading paragraph is on the card. D2: 20 open, 21 folded with all 21 links. D3: one row per Rede and Ansprache; Fraktion or office on each. D4: sitting order, number on each row, sums equal the figure above, a resumed item once. D1, D3 and D4 also run `dossier_content_check.py`.

**Dropped; the rule in `DESIGN.md` stays:** the wording without its title line; Zwischenfragen at the end of their Rede; the dates in the identity line.

**Only the owner can decide:** D1 to D4, and the two exceptions of "Big decisions", item 1, before PR 4.

## Review record

Review of 2026-12-31 (`/autoplan`, nobody present to answer).

- **No other model has read this plan.** The one read `/autoplan` asks for did not happen: the Codex account had reached its usage limit (free again at 19:25 the same day). Do it before PR 2 starts.
- **Not approved.** The approval step belongs to the owner.
- **Corrected against the code and `DESIGN.md`:** the departures taken out of the restyle; copy and look in separate PRs (L5); Mehrheitsvotum and Abweichungen moved off the slip; six parts of the vote panel, the links from the Einzelstimmen and the second profile link named; `sitting-votes` added to the linked ids; links to closed Reden and Beiträge opened by `site.js`; browser checks moved into the commit that breaks them; a check that finds lost text where blocks move; the six-part rule for titles; five branches in flight and their order; "keine namentliche Abstimmung" kept, because `DESIGN.md` never removes a gap.
- **Corrected after the comparison pictures:** Reden closed; the sentence on the place in the Protokoll said of Zwischenfragen only; a closed Rede names what it has; tighter rows for the Drucksachen.
