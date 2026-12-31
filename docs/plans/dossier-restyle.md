# The Dossier after DESIGN.md

Restyle step of row 6 in `docs/plans/render-layer-and-order.md`. It closes three entries of `TODOS.md`: the Dossier part of "Apply DESIGN.md to the site", "Readable Tagesordnungspunkt titles on the Dossier", and "A Tagesordnungspunkt with hundreds of Drucksachen shows them all at once".

Counts marked [m] were measured on 2026-12-31 on the baseline store (813 Sitzungen, 8,395 Tagesordnungspunkte, 61,787 Reden, 46,743 Beiträge) or on the 813 pages written from it. Section 10 holds what the owner has to answer before the build starts; the plan below assumes the recommended answers.

## 1. Inventory

Code is `scripts/render/pages/dossier.py` unless a file is named. "Kit" is `scripts/render/`.

| Part today | Becomes | State |
|---|---|---|
| Old header, eyebrow "open-parlament", footer with its own nav | `shell.page(active="overview", back=("Sitzungen", "overview.html"), depth=1)`; the sentence on the XML is its `data_note` | kit |
| h1 `protocol.titel`, subtitle with ISO dates | `heading`, `identity` with German dates | kit |
| – | `stand=stand_line(newest)`; no Zitieren line (L2: waits for the release work) | kit |
| Four metric tiles | `lists.figures` | kit |
| `render_cut_gap`, id `cut-gap-title` | `provenance.gap`; the DIP list in `lists.folded_group(quiet=True)` | `gap()` needs an `id` for its title and a body after the reason |
| "Meiste Reden" (`#aufmerksamkeitsrang`), its button and ~170 lines of script | list of the Tagesordnungspunkte in sitting order, `lists.contents` with a count per entry | extend `contents()`; script deleted |
| `.notice` boxes: parser warnings, profile notice | section "Hinweise zu den Daten" at the end, on the ground | kit |
| `article.top-card#top-<index>` | `<section class="item" id="top-<index>">` on the ground, a hairline between two | build `components/dossier.py: agenda_item()` |
| Eyebrow (label, pages), "17 Reden" score, "↑ Meiste Reden" | one `note` line under the title; the jump link goes with the ranking | in `agenda_item()` |
| Heading in parts, `render_top_parts` (`.top-parts`, `.top-part`, `.top-marker`, `.top-subject`) | same parts on a `provenance.slip` with the protocol as origin | CSS moves to `site.css` |
| Politikfeld chips | `lists.tag_list("Politikfelder", …)` | kit |
| Drucksachen pills, `render_top_documents` | `document_list()`: references in one wrapping line, folded from 21 | build |
| "Weitere Beiträge, …", "Zurückgehalten, …", "Auf Verlangen entfernt, …" with the ids of withheld units | same sentences in `note` on the ground, ids kept on the `<span>`s | kit (`prose`) |
| Redeanteil and Textumfang bars | two neutral `lists.share_line` | kit |
| Party stack and badges | `lists.tally` per Fraktion, by size | kit |
| Vote panel, `features/votes.py: render_vote_summary` and what it calls | section 2, "Vote" | new `render/pages/_dossier_votes.py` |
| "Zu diesem TOP ist keine namentliche Abstimmung verzeichnet." on 7,862 items [m] | gone where `acquisition["votes"]` is `complete`; the other states stay, as `gap(thin=True)` | kit |
| "Rednerinnen und Redner", then every speaker again under "Reden" | one list: the closed line of each Rede is the speaker's row | **Speech has to be built** (DESIGN.md "Not built yet") |
| `details.speech-card#speech-<index>-<rede>` | `components/speech.py: speech()` | build |
| Beiträge (`render_contribution_details`, id = occurrence id) | in their Rede as `.contribution`, else rows of "Beiträge" | build |
| `#sitting-votes` (23 pages [m]), "Beiträge ohne gesicherte TOP-Zuordnung" (133 pages [m]) | the same `agenda_item()` form after the last item | build |
| KI-Zusammenfassungen (`features/summaries.py`) | nothing: none exist, not in v1 (D8). The page stops calling the component | – |
| Development view (`render_protocol_api_overview`, `render_top_dev_details`) | `page(dev=True)`, records in `folded_group` with `<pre class="code">`; publication refuses the page as today | build `.code` |
| `attention_runtime_script`, `speech_hash_runtime_script`, `global_header` scripts | `site.js`, see section 4 | extend `unfold` |

**Ids that other pages link and that stay:** `top-<index>` (Puls, week feed, Gesetzesvorhaben), `speech-<index>-<rede>` (person pages, Gesetzesvorhaben, Puls), contribution occurrence ids (person pages), `vote-<id>` (`features/votes.vote_anchor_id`; vote archive), `cut-gap-title` (Puls), ids of withheld units (Kurzinterventionen answering them). `aufmerksamkeitsrang` is linked only inside the page and goes.

## 2. The new page

One column at every width, no sticky aside. At 1280 text takes the measure (50ch) and rows the page width. At 375 everything stands in one column, the title before its note line. Text in quotes is new or changed; all else keeps its wording.

**Head**
1. Back link "Sitzungen". h1 as stored: Protokoll der 84. Sitzung des 21. Deutschen Bundestages.
2. "Sitzung vom 12. Juni 2026 · verteilt am 15. Juni 2026" (today `2026-06-12`); without a distribution date the second half is missing, as today.
3. Stand line of the shell.
4. Cut file: the gap, wording unchanged.

**Opening**
5. Figures: Tagesordnungspunkte · Reden · Drucksachen · "Namentliche Abstimmungen" (today "Abstimmungen", which reads as if a 0 meant that nothing was voted on).
6. h2 "Tagesordnungspunkte", then one link per item in the order of the sitting: the title and, as text, "17 Reden". An interrupted item stays one entry with the sum of its parts, linked to the first part with a Rede. No Reden: "keine Reden".

**Each Tagesordnungspunkt**
7. h2 with the title (section 3).
8. Note: "Tagesordnungspunkt 33 · S. 10219 B bis 10236 A · 17 Reden". Items titled by their label do not repeat it. Pages today read `10219B-10236A`.
9. Wording of the heading, then "Politikfelder: …".
10. Drucksachen (section 4).
11. The sentences on Beiträge, withheld and erased units.
12. Share lines (example figures): "Reden" with "17 von 118 Reden der Sitzung (14 %)"; "Redetext" with "80.512 Zeichen, 15 % des Redetextes der Sitzung". For a resumed item, today's "gehören zu diesem Teil des Tagesordnungspunkts, 38 zum ganzen" follows the first. In a sitting without a Rede: today's sentence.
13. Tallies per Fraktion. `scale=1`; the most Reden in one item is 97 (21/4) [m], which wraps.
14. Votes, then Reden, then Beiträge.

**Vote** (713 of 742 votes stand at an item, on 309 sittings [m]). A `<section id="vote-<id>">` with h3 "Namentliche Abstimmung", the title link, then:
- `render_vote_lead`'s sentence unchanged. It carries the direction and the outcome in words, so no strip is needed.
- A slip, origin "bundestag.de, Abstimmung …" and "Abstimmungsliste (XLSX)": `votes.totals`, then one row per Fraktion with `fraktion_name`, `counts_text`, Mehrheitsvotum as `votes.cast`, and today's Abweichler and re-filed sentences.
- `folded_group` "Einzelstimmen (N Abgeordnete)" and the context "Worum es geht", wording unchanged.
- `votes.strip`, `votes.key` and `votes.wall` stay out: they raise `UnsettledVoteState` "a" where `votes.inverted` is NULL, which is 629 of 742 votes [m]. The wall belongs to a vote's own page (step 6a). `totals` works for all 742, since no stored count is NULL [m].

**Reden.** h3 "Reden", then one `<details class="speech-row" id="speech-…">` per Rede, closed.
- Line: Fraktion bar, name, Fraktion or office, "S. 10219 B". Full target, at least 44px.
- Open: a slip. Origin "Plenarprotokoll 21/84, S. 10219 B" linked to the PDF page, name in `name-large`, "Profil" link, paragraphs in `body`.
- After the last paragraph, in the same slip between hairlines: h4 "Zwischenfrage von … (…)", its text, and "Nicht als Rede gezählt." The same for Kurzintervention and Erwiderung. Before the first one: "Das Protokoll druckt diese Beiträge innerhalb der Rede; die Stelle ist hier nicht verzeichnet." The store holds the parent Rede (`parent_rede_id`) and an order, but no place in the text. This covers 6,667 Beiträge; 445 more name a parent that is no stored Rede [m] and stand in the list below.
- Ansprache (15 [m]): as DESIGN.md says. The empty states keep their wording.

**Beiträge.** h3 "Beiträge, nicht als Reden gezählt", rows of the same form, with the kind ("Frage", "Zu Protokoll gegebene Rede") where a Rede shows only the Fraktion, and today's links ("Bezugsrede", "Enthaltender Beitrag"). Up to 192 in one item (19/10) [m]. They stand after the Reden; today they stand before them.

**End.** `sitting-votes`, Beiträge without an item, then h2 "Hinweise zu den Daten": the stored `protocol_warnings` and the profile notice, one paragraph each. The warning "Die Zahl der Aktivitäten überschritt eine API-Seite; Cursor-Paginierung wurde verwendet." (534 sittings [m]) is not printed: it says how DIP was read and nothing about the data. It stays in the store and the download.

## 3. Title of a Tagesordnungspunkt

New `top_title(item) -> TopTitle | None` in `scripts/top_titles.py`, read from `heading_paragraphs` (`agenda_item_heading_paragraphs`: `klasse`, `text`). `TopTitle(lines, kind, cut, more)`. It works on the first entry of `top_parts(item)` and never on a later one. In this order:

1. **Opener left out of `heading`.** Where the Protokoll prints "ZP 2 Erste Beratung …" in class `T_ZP_NaS`, `heading` drops it and the first part is really the second item. The rule puts the opener back first. That is so for the first entry of 167 items and changes the title of 66 [m].
2. **Format.** After "Aktuelle Stunde", "Vereinbarte Debatte" or "… Regierungserklärung durch …": the next line that is not "auf Verlangen …" or "gemäß …". If it starts in lower case ("aus Anlass …"), the format stands before it.
3. **Einzelplan.** The text after "hier:", with the name of the Einzelplan if it is a line of its own.
4. **Bold line** (`T_fett`, `T_E_fett`), verbatim, with the bold lines directly after it. Skipped: Drucksache lines, "Berichtigung", a line that starts in lower case ("zu dem Vorschlag …"), KOM and Ratsdok numbers, "und", "mit", "sowie".
5. **Bill.** "… eingebrachten Entwurfs eines Zweiten Gesetzes zur X" gives "Zweites Gesetz zur X". This is the only place where a word changes: the case of the ordinal and of "Gesetzes". "…" for a number still open stays. `split_heading` does the same on Sitzungen.
6. **Plain line** directly after "Beratung des Antrags …" where the Protokoll did not print the subject bold (WP 18 and 19).

4 and 5 apply to whichever comes first in print.

| Result [m] | Items |
|---|---|
| Short heading, title as today | 1,007 |
| No heading, titled by its label as today | 430 |
| Laid out in parts today, titled by its label | 6,958 |
| … now with a title | 6,859: bold 3,551, bill 2,568, format 659, Einzelplan 43, plain 35, format alone 3 |
| … rule finds nothing, label stays | 99 |
| Title followed by "und weitere Punkte" | 2,795 |
| Title followed by "…" | 26 |
| Longer than 140 characters | 1,240 (432 longer than 200) |
| Cards that share their `<h2>` with another card of the page | 221 on 73 pages → 58 on 21 |

**Signs.** "und weitere Punkte" at weight 400 where the item holds more than the title names, the phrase Sitzungen already uses. No number, because parts are not exactly the Protokoll's sub-items. " …" where the title goes on with "hier: …" or a KOM number.

**Nothing found.** The label is the title and the wording stands below, as today. The 99 are mostly recommendations of the Vermittlungsausschuss and the Wahlprüfungsausschuss, elections in one long sentence, and disputes before the Bundesverfassungsgericht: one sentence without a subject of its own.

**Wording below.** Where the item is one part and its title is a line of it word for word (2,816 [m]), only the other lines follow, in `body` on the ground. Everywhere else the whole wording stands on a slip, nothing left out. The dropped openers are printed there too, since the store has them (834 items have at least one [m]).

**Check of the rule.** Read by eye: 100 random titles against their paragraphs; one was incomplete ("Bundesministerium des Innern" without "Einzelplan 06", 18/138) and is fixed in rule 3. Against `split_heading(heading).subject`, which Sitzungen and person pages show: same 5,884, title contained in the longer list text 865, list text contained in the title 5, different 105. Of the 105, 66 have a dropped opener, so the list can name the wrong item (21/71, Zusatzpunkt 2 does). Separately, 17 headings keep "... Gesetzes" in the genitive on those pages. Both are faults of the lists, not of this rule: file them in `TODOS.md`, not in this PR.

| Sitzung, today's title | New title |
|---|---|
| 21/84, Tagesordnungspunkt 33 | Der Veteranentag – In Anerkennung, Respekt und Dankbarkeit für den Einsatz unserer Veteraninnen und Veteranen für Frieden und Freiheit |
| 21/101, Tagesordnungspunkt 1 | Zum Europäischen Rat am 15./16. Oktober 2026 |
| 20/53, Zusatzpunkt 9 | Aktuelle Stunde zu der Antwort der Bundesregierung auf die Frage 5 auf Drucksache 20/3428 |
| 19/74, Zusatzpunkt 1 | Zollverfahren vereinfachen – Bürokratie abbauen |
| 18/158, Tagesordnungspunkt 16 | Medizinische Versorgung für Geflüchtete und Asylsuchende diskriminierungsfrei sichern |
| 19/236, Tagesordnungspunkte 45, 14 und Zusatzpunkt 6 | Gesetz zum Erlass eines Tierarzneimittelgesetzes und zur Anpassung arzneimittelrechtlicher und anderer Vorschriften *und weitere Punkte* |
| 18/209, Tagesordnungspunkt 33 | … Gesetz zur Änderung der Abgabenordnung *und weitere Punkte* |
| 20/70, Einzelplan 06, 21 | Einzelplan 06 Bundesministerium des Innern und für Heimat *und weitere Punkte* |
| 19/83, Tagesordnungspunkt 13 | Änderung der Geschäftsordnung des Deutschen Bundestages … *und weitere Punkte* |
| 21/71, Zusatzpunkt 2 | Zweites Gesetz zur Änderung des Energiesteuergesetzes zur temporären Absenkung der Energiesteuer für Kraftstoffe (2. Energiesteuersenkungsgesetz) *und weitere Punkte* |

Rule finds nothing: 20/154, Tagesordnungspunkt 34 (disputes before the Bundesverfassungsgericht) keeps its label.

## 4. Long lists of Drucksachen

Distribution over 8,395 items [m]: none 1,122; more than 5: 2,970; more than 10: 1,683; more than 12: 1,361; **more than 20: 708 on 278 sittings**; more than 30: 471; more than 50: 62; more than 100: 6. Longest: 265 (19/236), 247 (19/235), 188 (19/233), 135 (18/243).

- **Up to 20:** h3 "Drucksachen" and the references, all visible.
- **From 21:** `folded_group("265 Drucksachen", …, level=3)`, closed, holding all of them. `DOCUMENTS_SHOWN = 20` in `components/dossier.py`. Not "the first 20 and a line for the rest": the order is that of the source, so the first 20 are not the important ones.
- **No script needed:** `<details>`. **Print:** the `.fold` rule in `site.css` opens it.
- **Link target inside:** a Drucksache has no id, so nothing links into this list. Beiträge inside a closed Rede do have ids. Browsers that follow the HTML standard open every `<details>` around a target; `site.js` does it for the rest: `unfold` opens `details.fold` only if it is the target itself, and changes to opening each closed `<details>` from the target outwards, then scrolls. This replaces `speech_hash_runtime_script`.
- **Search in the page:** Chromium opens a closed `<details>` on a hit. The browser check covers Chromium; look at Safari and Firefox by hand and write the result in the landing note.

## 5. Shared code

| Helper | Other callers | What happens |
|---|---|---|
| `render_html.render_party_stack`, `render_politikfeld_tags`, `POLITIKFELD_CHIP_CSS`, `item_stats`, `global_header_styles`, `page_scripts` | Puls (old look), partly home, Daten, Gesetzesvorhaben | stay; the Dossier stops calling the first three |
| `features.votes.render_result_badge`, `render_document_links` | vote archive, Gesetzesvorhaben | stay, with `.vote-result*` and `.doc-link` in `site.css` |
| `features.votes`: panel, rows, Einzelstimmen, context | Dossier only | markup moves to `_dossier_votes.py` in `Html`; facts and wording (`render_vote_lead`, `RESULT_*`) stay in `features/votes.py` |
| `render_vote_stack`, `render_vote_pills` | only `features/votes.py` | deleted |
| `top_parts` and its regexes, `TOP_TITLE_CHARS` | Dossier | move to `scripts/top_titles.py` beside `top_title` |
| `VOTE_RESULT_BADGE_CSS`, `DOC_LINK_CSS`, the page's `<style>` | tests | deleted with the page's stylesheet |
| `strip_heading_boilerplate`, `split_heading`, `listed_label_and_title` | facts, Sitzungen, person pages | untouched |

The Dossier links `site.css` only; `pages/dossier.py` leaves `NOT_RESTYLED` in `tests/_support.py`, and the rule there keeps an inline `<style>` out. Puls keeps its own stylesheet and links to Dossiers by id only.

**Two build faults to settle here** (`TODOS.md`, "Before dossiers (step 6)"):
- `render_static.write` runs in `render_site`, after the Dossiers. It moves to where the output directories are created, in both build paths of `build_site.py` and in `build_demo_site.py`. `render_dossier.py` writes one page alone and gets the assets beside its output.
- A leftover Dossier links a pruned `site.<hash>.css` and then fails every later build with `missing-asset`. After the last page, delete the `protocols/plenarprotokoll-*.html` this build did not write, only on a build that wrote the whole store, and print their names.

`page()` gets `newest: shell.Sitting | None`; `write_report_files` passes the newest Sitzung of the store. Every build writes all Dossiers, so the line does not go stale.

`claude/quellen-restyle` changes `lists.py`, `site.css` and `compare_page_content.py` (`subsection`, `section(blocks=…)`). It should land first; merge it before commit 4.

## 6. Order of work

Each commit leaves the tests green. Pages are written three times with one `SOURCE_DATE_EPOCH`: A before commit 1, B after commit 3, C after commit 6.

1. `top_titles.py`: `top_parts` moved, `top_title` added, with tests. A = same pages.
2. **Copy on the old look, items:** titles with signs, note line, dates, page ranges, dropped openers, "Namentliche Abstimmungen", share sentences, no box for "keine namentliche Abstimmung", Drucksachen fold.
3. **Copy on the old look, order:** list of items for the ranking (its script goes), Beiträge into their Rede and after the Reden, one list for speakers and Reden, notes at the end. Compare A with B by kind of difference and read ten pages in full, since this is where content can get lost.
4. Kit: `speech.py`, `dossier.py`, `gap` and `contents` extended, `site.js`, `site.css`, `specimen.py`, the agreed changes to DESIGN.md.
5. Build order and leftover pages.
6. **Restyle:** `page()` returns `shell.page(…)`; old CSS, scripts and tests go.
7. `TODOS.md`, the result paragraph in `render-layer-and-order.md`, browser check in `run_bills_browser_check.mjs`.

**Gate:** `scripts/compare_page_content.py B C` over all 813 pages. Expected, and nothing else: header, navigation, back link, Stand line, theme button and footer; `style` percentages of the party stack and vote stack (now ticks and counts); the origin lines of the slips. "Das Protokoll druckt …" and "Nicht als Rede gezählt." go into commit 3, so they are no difference here. A lost `id` or link is a defect. Count each kind; the counts must be explained by the number of pages, items, Reden and votes.

## 7. Tests

New, in `tests/test_dossier_page.py` and `tests/test_top_titles.py`, each with the repo's `# Value:` line:

| Protects | Fails when |
|---|---|
| Ten titles of section 3 from their stored paragraphs | a rule or their order changes |
| 21/71: the title is that of the opener `heading` leaves out | the title comes from the second item |
| "und weitere Punkte" and "…" appear exactly where there is more | an item with two parts looks like one |
| Every heading paragraph is on the card (property over the fixtures) | the title replaces a line that is then printed nowhere |
| No title found: label once, whole wording | the label stands twice, or an empty h2 |
| A hostile paragraph (`<script>`, 20,000 characters without a space) is escaped and handled in linear time | escaping is bypassed, a regex backtracks |
| 20 Drucksachen are open, 21 are folded with "21 Drucksachen" and all 21 links | the limit moves, a link is lost |
| Every id of section 1 exists once, also for Beiträge inside a Rede | a link from a person page leads nowhere |
| Each Rede and each Beitrag stands once; the sum of closed lines equals the counts above | speakers are listed twice or a Beitrag is dropped |
| A Zwischenfrage stands in its parent Rede with "Nicht als Rede gezählt."; one without a stored parent in the list | it is counted, or lost |
| Vote with `inverted` NULL renders, and says no direction | `strip` or `wall` is called |
| Votes not fetched: gap; complete and none: no sentence | absence and missing data look alike |
| Withheld and erased units: names, count, ids | a unit is silently missing |
| Build: assets exist before the first Dossier; a leftover Dossier is removed, and none on a partial build | an interrupted build leaves unstyled pages; the next build stops |

**Ported** (same behaviour, new markup): `TopWordingTests` (19, to `test_top_titles.py`), the source link and documents tests of `DossierLayoutTests` and `DossierSourceLinkTests`, and the Dossier assertions in `test_debated_items`, `test_a1_followups`, `test_cut_protocols`, `test_features_votes`, `test_votes_from_store`, `test_withholding`, `test_erase`, `test_presidium_kinds`, `test_politikfelder`, `test_zusammenschluss`, `test_acquisition_store`, `test_dossier_store`, `test_build_site`.
**Deleted:** `CurrentTopHighlightTests` (21) and the tests of `AttentionRankingTests` (32) on the script, collapse and sticky aside, because that behaviour is gone. The ones on a resumed item as one row, on counts and on items without a heading are ported to the list of items. Also deleted: tests on the page's own CSS and footer in `DossierLayoutTests`, and `VOTE_RESULT_BADGE_CSS` in `test_global_header.py`; the shell and `site.css` have their own.

**Browser check** `tests/dossier_browser_check.js`, at 1280, 375 and 320px, light, dark and print, on a fixture with a cut file, a vote, 21 Drucksachen, a resumed item, a Zwischenfrage and a 300-character title: no sideways scroll (`clientWidth <= width`, as in `abgeordnete_browser_check.js`, since `innerWidth` cannot fail under emulation); targets at least 44px; a hash on a Beitrag opens its Rede and lands in view; the page reads in full with scripts off; in print the Drucksachen are open. By eye, on real pages in both schemes: 21/84, 19/236, 19/55 (cut), 18/237 (heaviest), 20/209 (few items), 18/217 (188 Beiträge), 18/4 (no Reden).

## 8. Weight and time

| Today [m] | |
|---|---|
| 813 pages | 608,391,495 bytes, median 634,185 |
| Largest | 18/237 2,943,062 bytes (gzip 662,395), 83,549 tags; 20/47 2,350,052; 20/66 2,336,230 |
| Inline CSS and script on every page | 43,705 + 14,372 bytes; replaced by the shared `site.css` and `site.js` (35,356 + 15,669 bytes, loaded once) |
| Height at 375px | 19/236 140,889px; 19/55 47,453px; 21/84 21,620px |
| Height at 1280px | 19/55 30,590px; 21/84 15,016px |
| CPU for all 813 | 9.8 s in `dossier.page`, 21.8 s reading the store; median page 5.3 ms, slowest 206 ms (20/66) |

Repeat after commit 6: same store, same machine, `time.process_time()` around `StoredDossiers[id]` and `dossier.page`, `scrollHeight` with Playwright. Stop and look for the cause if the total size grows, if `dossier.page` takes more than twice as long, or if one of the pages above is taller at 375px. `Html` joins escape each value once; the 61,787 Reden go through one `Template` per paragraph, which is the place to measure first.

## 9. Decisions and risks

| Decision | Runner-up | Wrong if |
|---|---|---|
| Title from paragraphs | `split_heading` on `heading`, already used on lists | the two disagree beyond the 105 known cases after a data update |
| Label where the rule finds nothing | first words with "…" | readers cannot tell the 99 apart; look at them once more |
| Title taken out of the wording below where it is a printed line | print it twice | someone quotes the card and misses the order "Antrag, then title" |
| Fold from 21, whole list | from 13 (1,361 items); first 12 visible | 20 references still fill more than one phone screen |
| Reden closed, speaker row as the line | speaker list above open slips, as DESIGN.md reads | readers do not find the text; pages with 67 Reden (median [m]) are the test |
| Items in sitting order | by number of Reden, as today | the owner wants the ranking kept |
| Vote without strip | wait for state (a) | state (a) is settled before commit 6: then add `strip` |
| Copy changes in two commits | one | – |

Risks: the comparison A to B is large and by design not empty, so lost content hides best there (hence the id, sum and paragraph tests before the restyle). Merge conflicts with `claude/quellen-restyle`. The PR is over 200 lines and needs `code-review` high and one Codex pass (`docs/agents/review-checklist.md`).

## 10. Questions on DESIGN.md, to be answered before the build

**Departures from a rule**
1. **Derived title.** "No short title is added, because the record prints none." Recommended: change the rule. Of the 6,859 titles, 4,291 are printed lines and 2,568 are the bill's printed name with only its case changed. Without it 6,958 cards are titled "Tagesordnungspunkt N".
2. **Wording without its title line** where the title is that line ("Whole. Nothing … is cut"). Recommended: yes, the card still holds every line.
3. **Folding Drucksachen** against "never fold or remove a source". Recommended: allow it for a list whose line gives its full count, open in print.
4. **Closed Reden, no separate speaker list** against "Above the slips, a list of the speakers". Recommended: yes; today's page folds them too and names every speaker twice.
5. **Zwischenfrage at the end of its Rede** against "stays inside the Rede". Recommended: at the end with the sentence of section 2, until the parser stores the place (needs a replay; new entry in `TODOS.md`).
6. **Identity line with the dates of the sitting.** DESIGN.md knows this line only on person pages. Recommended: allow it.

**Silent**
7. Titles longer than 140 characters (1,240): recommended `body` at weight 600, still the `<h2>`, never clamped.
8. "und weitere Punkte" inside a heading: recommended weight 400, same size.
9. List of items at the top, and dropping the ranking "Meiste Reden": recommended, sitting order with counts.
10. Beiträge of a Fragestunde or Befragung (35,749 on 440 items [m]) and zu Protokoll: recommended the row form of a Rede with the kind in words.
11. Withheld and erased units: recommended the existing sentences in `note` on the ground, no gap box, since each names what is missing in one line.
12. Closed Reden in print: recommended they stay closed lines with their page number; opening all would print every speech of the sitting.
13. Development view: recommended `folded_group` and `.code`, no design of its own.
14. Removing "keine namentliche Abstimmung" on 7,862 items and the pagination warning on 534 sittings: recommended, since neither is a gap.
15. Openers that `heading` leaves out: recommended to print them on the card from the stored paragraphs. The stored `heading` itself stays an open entry in `TODOS.md`.
