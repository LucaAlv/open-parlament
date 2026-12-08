# TODOS

Open work, grouped by area. The roadmap orders the items that lead to v1. Every other item keeps its own priority. Finished items get one line each under Completed. This file was last cleaned up on 2026-11-02, against main v0.31.0.0, brought up to date on 2026-11-04, against v0.32.0.0, and checked entry by entry on 2026-11-14, against v0.41.0.0. The roadmap was rewritten on 2026-11-06 from the owner's answers in `docs/plans/v1-scope-review.md`.

## Roadmap to v1 (updated 2026-11-06)

The goal comes from PRODUCT.md: a citable dataset for WP 18 to the present, and one site with two equal angles, the daily view and long-term analysis. Scope decisions: `docs/plans/v1-scope-review.md`. Items are named by their headings below. There are three stages, and the data comes first.

**Done so far** (see Completed):
- A1 what counts as a Rede; A2 stable ids; A3 coverage run (v0.27.0.0).
- A4 slices 0 and 1 (v0.29.0.0, v0.32.0.0).
- B1–B4, the daily vote panel. C1, Fraktion seat counts (v0.31.0.0).
- The code half of D: licence files, Impressum and Datenschutz pages (v0.30.0.0), release script, data changelog, CITATION.cff (v0.26.0.0), abgeordnetenwatch source tags (v0.20.5.1).
- E4 roll-call re-filing (v0.34.0.0), shared Redner-IDs (v0.35.0.0), coverage gate PR 1 and PR 2 (v0.37.0.0, v0.39.0.0, ADR 0005), ADR 0004 kinds (v0.40.0.0), the registry fix (v0.41.0.0). A fresh reference store of 718 sittings (2026-11-12).

**Stage 1: the data release.** Needs no redesign, no site host and no A4 slice.
1. "Coverage gate before the first data release". Today 806 sittings (2026-11-21): WP 18 244 of 245, WP 19 all 239, WP 20 214, WP 21 109. Only 18/20 stays out. 18/62 and 18/90 came back on 2026-11-20 and 21/107 to 21/109 on 2026-11-21. Owed on this store before the release: the store gate (step 8) and the CPP-BT figures. Both redone on 2026-11-30 after the replay on v0.48.1.0 (7970644, speech rule 20, Reden 61,637 → 61,104, Beiträge 45,991 → 46,510, withheld 100 → 99, each move the one the CHANGELOG names for #213, #214, #217, #223 and #231; no vote moved). Gate: all 21 checks pass, 35 contested votes, 0 release refusals, 33 cut sittings (receipt `.context/gate-2026-11-30-receipt.json`). CPP-BT: every figure in `docs/data-methods.md` confirmed by measurement (81,397 shared ids, 0 only ours, 2,362 only theirs, all classified or known; 1,700 ratio rows, down from 1,862). Rollback copy `.context/site.pre-v0.48.1` (+ `.site.pre-v0.48.1.private`). A store rebuilt on a later main owes both again.
2. Correctness P1s:
   - ~~"Correct the WP 19/20 roll-call group misattributions (E4)", merged as #138; the repersist is owed.~~ **Done 2026-11-12:** the owner rebuilt the store online from 28799ac instead of repersisting it. The new reference store, `.context/site`, holds the E4 correction exactly as recorded: 100 Stimmen, 55 roll-calls, the six MdBs and the committed TSV byte for byte (`docs/plans/e4-repersist.md`, "Outcome").
   - ~~"The carried-forward registry diverges from a fresh build after A3", part 2, with "Registry `ever_mdb` evidence still marks 151 Bundesrat members as former MdBs".~~ **Done 2026-11-13** (see Completed). Follow-ups: ~~"Roster MdB records that never join their speaker"~~ (v0.46.53.0), "Government-office DIP records: a second person without a page", "Registry fix review: deferred findings".
   - ADR 0004 kinds: built (see Completed); the owner decisions left are in "ADR 0004 follow-ups".
   - ~~Plan item 1.5 of "A3 /gstack-ship review: deferred findings".~~ Measured 2026-11-12: 937 of 945 WP 18/19 MdB ids find their abgeordnetenwatch profile, no wrong person ([a3-phase4.md](docs/plans/a3-phase4.md), "Plan item 1.5"). Follow-ups: "abgeordnetenwatch profiles for WP 18/19: what item 1.5 leaves open".
   - "Check that vote links are right".
   - ~~Before T4: facts must treat a sitting with withheld Reden as partial (P1 under "Found by PR 2's ship review" in the coverage gate entry).~~ **Built in PR A of `docs/plans/withheld-before-t4.md`** (2026-11-14, ADR 0005 "Facts").
3. "Main and stable releases": ~~the review checklist~~ (done 2026-11-15) and ~~the policy text~~ (`docs/release-policy.md`, 2026-11-20). Left for the first release: the swap of the `CLAUDE.md` section on the day of the first `--publish`, ~~the owner's sign-off of the thresholds~~ (signed off 2026-11-21), and the first review record.
4. ~~"Rename the project to open-parlament".~~ Done 2026-11-30 (PR A #235 and PR B). ~~"Comparison and joinable ids in DATA.md"~~ is written (2026-11-20, see Completed); "Vergleich section in DATA.md: what it leaves open" holds the rest.
5. Owner inputs: the e-mail for "Settle the roll-call source for redistribution" (sent 2026-11-21, answer awaited) (best sent early: the coverage gate leans on votes, and a no changes their source), the terms in "Settle the MdB-Stammdaten redistribution terms", ~~a Zenodo account~~ (set up 2026-11-21), ~~the trademark check~~ (done 2026-11-21, no live hit). Before the first `--publish` (owner, 2026-11-21): ADR 0003 question 4 in writing to the Cyber Law Clinic Hamburg, per "ADR 0003 legal questions: what the research leaves to do".
6. The first release: the first real `--publish` of "Write the release script", "A DOI per release and a citation file" (DOI on stable releases only). Items 1–5 of "Release pipeline: deferred /ship review findings", which had to come first, are done (2026-11-17).
7. "Public repository: follow-ups": the two GitHub settings are on (2026-11-21); the test-excerpt question rides on the e-mail of item 5. On the day of the first `--publish`: open the `data-quality` issues, the roadmap milestones and a few contributor issues (decided 2026-11-26).

**Stage 2: the public site.** Daily view plus one analysis.
1. "Split the dataset from the site" (A4), "Apply DESIGN.md to the site" and "Apply the v1 surface list", in the order of `docs/plans/render-layer-and-order.md` (decided 2026-11-10):
   - ~~step 0, the surface cuts~~ (done 2026-11-30, branch `claude/surface-cuts`; see "Apply the v1 surface list");
   - step 1, the shared layer (`scripts/render/`, one stylesheet, fonts, page shell);
   - step 2, the pilot restyle of `votes/index.html`;
   - then each page group as move and port (the A4 slice, strict oracle), then restyle (content oracle), never both in one PR.

   Slice 11 dissolves into the per-page moves and a closing PR. All of it comes before going public. Slice details are in `docs/plans/a4-site-from-release.md`. Main is at schema 12 and export format 18 (v0.41.0.0), so the next slice takes the numbers after those. Decided: D8 no summaries, D9 no new third-party data, D10 both dumps dropped.
2. ~~"Persist or prove the vote outcome and Abweichler count", before slice 2.~~ **Done in #160 (v0.44.0.0):** schema 13, export format 19.
3. "Politikfelder over time: which Zusammenschluss emphasises what", the first analysis. It takes C1's seat table where it needs a denominator. Agenda-item tag coverage in WP 18 is 60.7% (1,445 of 2,381 items, the tagging replayed over the reports of the 801-sitting store on 2026-11-18; its stored tables read 1,443 until the next repersist; 59.7% was measured before T4): check it before calling the analysis good enough. The Reden-character coverage in `docs/plans/v1-scope-review.md` E9 (92.7% for WP 18) is still the 2026-11-06 measure: in the stored tables of the 801-sitting store, 91.6% of WP 18 Reden characters sit under a TOP with a Politikfeld (71,915,490 of 78,488,817, read 2026-11-19), and 91.9% once the two Einzelplan 21 TOPs (25 Reden, 192,790 characters) are repersisted. Re-measure all four Wahlperioden with the analysis.
4. Abstimmungen: "B4 extractive fallback: finish validation locally" and the rest of "Abstimmungen for the daily view".
5. "Site hosting plan": a German host with SSH, provider to pick; `generation_file_href` changes; `data/` is not deployed wholesale; the deploy gate. Then the Impressum inputs and Datenschutz values. Before going public: the home address in the Impressum (ADR 0003 question 1, amendment 2026-11-21).
6. Automatic main releases: "Scheduled data-release workflow", with an alert when an update fails.
7. "Reader test before launch".

**Stage 3: further analyses,** each when ready.
1. "Diskursanalyse: precomputed term series per Zusammenschluss and month". Term lists are confirmed; the neutrality review gates publication.
2. "Zwischenrufe: parse `<kommentar>` and count reactions per Fraktion".
3. "Muster" and "Präsenz".

**Later:** AI summaries and the LLM-content items, "Rebuild Fakt der Woche", the XLSX roll-call source, Puls and copy fixes. WP 1–17 come after v1, because the DIP catalog has no structured XML for them.

## v1 scope items (2026-11-06)

### Owner decisions of 2026-11-23

Seven decisions for the first release, all as recommended:
1. **Kurzinterventionen and Erwiderungen stored as Reden are corrected before the release.** Census against DIP on the 806-sitting replay of v0.46.47.0: 228 clear rows and 41 to read, not the 33 of "N8 findings that are not N8 entries", which counted 82 sittings. Plan: `docs/plans/beitraege-as-reden.md`. **1 to 3 built 2026-11-23, v0.46.49.0** (speech rule 13, export format 24; Reden 61,660 → 61,163, 61,140 with the bare motions below, and 61,137 after the /ship review).
2. **Oral Erklärungen nach § 30, § 31 and § 32 GO become Beiträge of one new Kind, `erklaerung`,** text kept, in no Reden figure. This replaces the interim choice for the seven § 31 Erklärungen of #213. 99 clear rows and 12 to read. Same plan.
3. **Reden zu Protokoll printed inside a TOP become `zu_protokoll`** (18/39, 18/46, 18/54, 18/60 and 18/66: 118 clear rows and 4 to read). Widens the decision of 2026-09-30. Same plan.
4. **Paragraph breaks are kept** in `speeches.text` and `contributions.text` before the release ("ADR 0003 legal questions"), a PR of its own after 1 to 3. **Built 2026-11-23, v0.46.50.0** (speech rules 14 and 15, export format 25; ADR 0003, amendment of that day): the printed paragraphs. The separator is one `\n`, the build's choice and not part of the decision, whose note expected `\n\n` and one character more per break: with one `\n` no character count moves (the owner was told on 2026-11-23). The figures of this paragraph are the replay before the quotes; the shipped ones stand below. Replayed on a clone of the 806-sitting v0.46.49.0 store (`.context/paragraphs-after`): every stored wording equals the old one but for the breaks (594,359 in Reden, 72,018 in Beiträge), `speeches.paragraph_count` sums to 655,495 (was 923,339, every `<p>`), and no count, `char_count`, snippet or Fakt moves. 744 paragraphs of Reden still open with a lower-case letter (quotes and lists set as a block, a block quote a Zwischenruf interrupts, and sentences the XML goes on in a `J`, as 20/122 „Deswegen geben wir Ihnen morgen“ ‖ „beim Deutschlandpakt …“, which ADR 0003 counts as an indent); unread, no figure. The reference store owes the replay.
   **With it, "WP 18 block quotes" (owner, 2026-11-23):** WP 18 wraps 1,939 of its 3,893 block-quote paragraphs (`<p klasse="Z">`) in `<zitat>`, which the parser skipped: 1,814 inside a `<rede>`, 105 in a TOP, 15 in annexes, 5 in openings. It read the bare ones, and WP 19 on print no others. Speech rule 15 reads both. Replayed (`.context/quotes-after` against `.context/paragraphs-after`): 1,028 Reden gain 302,012 characters (41,335 words), all in WP 18 (78,486,429 → 78,788,441, +0.4%); 110 Beiträge gain 39,630, and 6 withheld Reden and 1 turn in one gain 1,005 and 819. No Rede, Beitrag, Kind, speaker or vote moves. The words of each of the 1,913 changed units are the old ones plus quote paragraphs of its sitting. 733 Reden, 32 Beiträge, 2 withheld Reden and 1 turn change breaks only: an `O` after a quote and a `<kommentar>` opens a paragraph (790 breaks in those Reden, all four Wahlperioden). Shipped: 596,844 breaks in Reden, 72,232 in Beiträge, `paragraph_count` sum 657,980, 864 paragraphs opening in lower case. Share of WP 18 characters by `speeches.fraktion` (not recipe r2, where no share moves at one decimal): CDU/CSU 38.721 → 38.700, SPD 26.048 → 26.038, Grüne 14.759 → 14.755, Die Linke 13.973 → 14.029. 31 of 1,944 Fakt rows move (25 in value, 5 in percentile, 1 in rank), 590 → 589 Fakten: 2016-W07 loses laengste-debatte (102,876, its percentile fell), five other periods keep their winners with a new value or order. 53 quote paragraphs are in no stored unit: the chair's, and written annexes and openings the store does not hold. CPP-BT leaves quotes out, so its token comparison has to be rerun on this.
5. **Raw vote pages wait until after the release** ("Keep the raw vote pages and DIP sitting records").
6. **The data release does not wait for a site host** ("Write the release script").
7. **The clinic packet goes out before text-free withholding is built** and says it is planned. The build comes before the first `--publish`. **Amended 2026-11-28 (owner):** the packet is sent and the clinic has not answered; the owner takes the risk and the build starts without the answer. If the answer changes the takedown process or the bases, the build is adjusted then. Question 4 still gates the first `--publish` (ADR 0003).

Work that also comes before the release: ~~the `facts` tables leave the release~~ (Q5; done 2026-11-27, v0.46.60.0, export format 29; `docs/plans/facts-out-of-export.md`. The export alone changes: the build store and the Fakt pages keep the tables. On a clone of the 806-sitting store replayed with v0.46.58.0: tables 37 → 34, table CSVs 36 → 33, rows 1,372,489 → 1,367,645 (the 8 + 1,944 + 2,892 facts rows), relationships 52 → 50, schema hash `0c6b0488…` → `a5331682…`; no figure and none of the 1,944 Fakt values moves, and `database.html` is the only page that differs beyond the build time and the generation id. This also does the `facts` tables half of "Apply the v1 surface list". Left for that item: what DATA.md and the codebook still say about the website's Fakten, e.g. that a withheld or cut sitting keeps its week incomplete, which stays true while the pages exist. Wording only, from the red team of 2026-11-27 (its third point, the Daten page intro, was fixed after code review the same day), no correctness defect, and gone or to be reread once the pages leave: `LICENSE-DATA.md` „Topic-based facts retain an unknown topic“ speaks of Fakten the export does not hold; its `derived` row names nothing behind the site's Fakt figures, which the short string still covers), ~~"Rename the project to open-parlament"~~ (done 2026-11-30), ~~"Roster MdB records that never join their speaker"~~ (done 2026-11-25, v0.46.53.0), and items ~~1 to 4~~ (done 2026-11-26, v0.46.55.0) and 7 of "E4 /gstack-review: deferred findings". One replay and one gate run at the end.

**Answered 2026-11-23:** the 287 Wortmeldungen zur Geschäftsordnung and the 62 Erklärungen zum Vermittlungsverfahren stay Reden (`docs/plans/beitraege-as-reden.md`, section 3). 23 bare motions among the 34 shortest Geschäftsordnung rows are procedural (owner, 2026-11-23); the /ship review found a 35th such row, 21/10 `ID211006000`, a bare motion by two blind readings, so 24 are.

**Priority:** P1

### Turns DIP types otherwise: what the build of 2026-11-23 leaves open

**What:** From `docs/plans/beitraege-as-reden.md` (decisions 1 to 3, built 2026-11-23):
1. ~~**Own words printed as a new `<rede>`.**~~ **Built 2026-11-23** (`docs/plans/split-reden.md`, ADR 0004 amendment "split Reden"): the census finds 13, not 8, all WP 18; each is one Rede now (kind `own_words`, speech rule 16; Reden 61,137 → 61,124). The two parts of 19/224 Weisgerber (a repeated Redebeitrag) stay two. Where the first part is a split one, the entry gives the page the Rede begins on (code review of 2026-11-24).
2. ~~**Bare Geschäftsordnung motions.**~~ **Decided and built 2026-11-23:** 24 turns under 400 characters are procedural (ADR 0004 amendment of that day). **The 32 of 400 to 799 characters were read twice, blind, the same day** (`docs/plans/split-reden.md`, section 2): the 20 both readers call a motion with high confidence are listed (Reden 61,124 → 61,104). The five both call a motion but at least one hedges on (19/83 `ID198305200`, 19/171 `ID1917105500`, 20/44 `ID204406300`, 20/94 `ID209406700`, 20/114 `ID2011409200`) stay Reden (owner, 2026-11-24), and so do the two the readers differ on (18/149 `ID1814901300`, 21/105 `ID2110502300`). **Left for the owner:** 18/191 `ID1819102000` (Veit, 249 characters), which only withdraws a Wortmeldung and DIP does not list; a Rede today.
3. **Turns no Kind fits, left as Reden:** 20/54 Boehringer and Ulrich (a word outside the Geschäftsordnung), 20/31 von Storch (against an Ordnungsruf), 20/195 von Storch (a question to the chair), 19/192 Thomae, 21/18 Brandner, and Kauder's answer to van Aken's § 31 Erklärung in 18/91.
4. **Parents of unlisted Kurzinterventionen.** A Kurzintervention two Redner answer keeps the last Rede as its parent (18/215 Gehrcke, 19/26 Nolte, 19/162 Frohnmaier, 19/212 Scheer, 20/3 Rottmann, 20/132 Brandes, 21/62 Dzienus). Nothing reads the parent for a figure.
5. **Guard reach.** It compares exact page and quadrant only, as the Inhaltsverzeichnis prints them: a Rede without a page, or one page off, is not seen (the census' second pass found 13 such rows, all read). In 21/109, all but one Rede of 20/80 and the last 57 Reden of 19/118 (all stored on p. 14524) the stored pages (from the XML's Inhaltsverzeichnis) differ from DIP's by more than one (20/80: 9469 against about 9610), so the guard is empty there. Nothing wrong is stored there today: the counts per Kind equal DIP's. **Also unseen (plan review D5, 2026-11-28):** a unit the parser makes from a speaker tag, `N<ordinal>`, has no page, since `parse_toc` reads pages only from an `xref` with a `rid`; 20/196's Inhaltsverzeichnis prints 25667C beside Özoğuz's name as a bare link with no rid (XML lines 908-911). Start at the rid-less Inhaltsverzeichnis entries; how many units a fix would give a page is not measured.
6. **The last 49 sitting/kind differences against DIP** (`a1-classification-diagnostics.json`) are unread.
7. **Guard blind spots no stored row reaches** (review 2026-11-23; probed with built cases). **Guard side built 2026-11-28** (branch `turn-guard-cleanup`, `speech_kinds.dip_typed_reden`, ADR 0002 "The guard", widened): only DIP types the store keeps as Reden explain a stored Rede (`DIP_REDE_TYPES`, measured on the 806 sittings), so a Zwischenfrage, Frage or written § 31 Erklärung there no longer hides a Kurzintervention; a Rede listed as `rede` still uses up one such Aktivität and every other Rede of the place stays named until it has its own entry; "Rede (zu Protokoll gegeben)" and "Berichterstattung (zu Protokoll gegeben)" name a Rede as `zu_protokoll`; a Rede without `<nachname>` goes by its shown name, and with none ("Dr. h. c.", 19/69) by its place; whole-`<rede>` Befragung Fragen and Antworten are read and named where DIP types an Erklärung; persons are compared by surname and, where both print one, a shared given name; a stored Kurzintervention, Erwiderung or Erklärung DIP types "Rede" is named; a sitting with more Reden and Beiträge than Aktivitäten, or Befragung turns and no Aktivität of a Befragung type, is refused as unchecked; each row says what an entry can say for it (no `rede` in a Befragung or for a speaker without a Bundestag Redner-ID); the store gate reads only stored sittings, one report at a time, and fails when it reads none. On the main replay of the 806 sittings this named four Beiträge DIP calls Reden, each read against the chair's words and listed with the Kind the rules give (18/54 `ID1805401800` Erwiderung, 19/165 `ID1916507900`, 19/179 `ID1917902100`, 19/200 `ID1920002900` Kurzinterventionen); no figure moves. **Left, deliberately:** (a) no reviewed entry confirms a Befragung Frage or Antwort DIP mistypes as an Erklärung, so such a row can only be cleared by an `erklaerung` entry (DIP right) or a code change (DIP wrong); no held case; build a confirming entry kind when one appears (plan review R3, 2026-11-28). (b) A Rede zu Protokoll DIP types "Rede" is not named: in an annex the heading decides (20/66 `ID206621500` Steffen stands in "Zu Protokoll gegebene Reden" and DIP calls it "Rede"), and inside a TOP every one is listed. (c) "Unchecked" counts, it does not match places: a sitting DIP has indexed in part but with at least as many Aktivitäten as units passes, and a count of matched places would refuse sittings whose stored pages differ from DIP's: all 65 Reden of 21/109, 80 of the 81 of 20/80 and the last 57 of the 171 of 19/118 (item 5). **Parser side built 2026-11-28** (wave 3, branch `parser-rules`, speech rule 19): `classify_reden`'s final pass passes over presidium `<rede>`s (`speech_kinds.CHAIR_LABELS`), as its main loop does, so a chair `<rede>` between a Kurzintervention and the listed Erwiderung that answers it, or between two Erwiderungen of one exchange, breaks no exchange (no held case; 0 parents move over the 806 sittings). Where a Kurzintervention of the open run (since the last Rede or Erwiderung) is listed, the main Redner's reply needs its own `erwiderung` or `rede` entry, or the run stops with a `ReviewedUnitsError` that names the reply; the one held case, 20/210 `ID2021004000` Steiniger, is listed as `erwiderung`, which it already was (no figure moves). The run ends at an Erwiderung too: in 19/23 (Binding), 20/211 (Baerbock) and 21/33 (Moll) a listed exchange is followed by a further Kurzintervention the chair grants, whose reply the chair's words settle, and none needs an entry.
8. ~~**Özoğuz's persönliche Erklärung in 20/196** is stored nowhere.~~ **Built 2026-11-28** (wave 3, branch `parser-rules`, ADR 0004 amendment of 2026-11-22 on name speakers): `validate_dip_protocol.name_tags` also counts each `<p klasse="N">` that stands directly in a TOP, so an `N<ordinal>` entry can name it (all 27 such labels are WP 20/21, where no `name_*` entry stood, so no ordinal moved). A `name_rede` and an `erklaerung` entry on 20/196 `N150` store her Erklärung nach § 32 (DIP p. 25667C): Redner-ID 11004124, no role, no Fraktion printed (the reader falls back to her party), parent none, no page. An entry on a presidium label applies only where the last chair label before it names another person (plan review D3); the guarantee is partial, since a label right after another person's chair label (a handover) passes too. Beiträge 46,509 → 46,510, Erklärungen 121 → 122, 20/196 Beiträge 162 → 163; Hoffmann's Erwiderung after it (`ID2019611800`) moves from sequence 18 to 19 and keeps parent none. The 26 unlisted labels stay chair text (ADR 0004 O16).
9. **20/195 `ID2019500500` (Vogel)** stays a Rede; the two readers differed (A Rede, B Erwiderung), and DIP says Geschäftsordnung.
10. ~~**Test lanes and tools.**~~ **Done 2026-11-28** (branch `turn-guard-cleanup`): `.gstack/pregate.json` runs `tests/test_listed_units.py` for `speech_kinds.py`, `validate_dip_protocol.py`, `validate_store_gate.py` and `check_withhold_one.py`; `check_withhold_one.check_sitting` parses with every entry of the sitting, so the exchange picks reach listed units, and a `joined-target` pick set withholds each joined Rede whole; `KIND_LABELS` read "mündliche Erklärung" and "zu Protokoll gegebener Beitrag" inside a sentence and `label_start` capitalises them where they open a field or card; the architecture docs list `erklaerung` and `ansprache`.
11. **What the code review of the split Reden left (2026-11-24; no figure, none reached by a held sitting).** **Done 2026-11-28** (branch `turn-guard-cleanup`): `check_withhold_one` passes unit kinds and `own_words` (item 10); `join_own_words` refuses a first part with a made-up id (`N<n>`, `M<n>`); ADR 0002 says 44 bare motions and lists `merged_zwischenfrage` and `joined_rede`, and ADR 0004's paragraph on the 24 points to the later reading; `docs/data-methods.md` cites functions, not lines; `docs/source-errors.md` E18 holds the 13 split Reden; where the Inhaltsverzeichnis lacks the page of the `<rede>` a first part was split off or of the rest, the `page` check now refuses instead of dropping that bound (all 7 held entries with a page have both); the presidium guard of `join_own_words` and `PAGE_RE` with page 0 or quadrant E have tests. **Left, deliberately:** an `own_words` entry names only the rest, so a changed predecessor of the same owner passes (Codex, ship 2026-11-24). The predecessor changes only if the Bundestag reprints the XML, the join already requires the rest to follow its owner's `<rede>` directly, and naming the predecessor would add a field to 13 entries for a check no input reaches; revisit if a WP 18 XML is ever reprinted.
12. **What the ship review of the guard cleanup left (2026-11-28; no figure, none reached by a held sitting).** **Done 2026-11-30** (branch `turn-guard-leftovers`): `WithholdOneJoinRoundTests` and `DipTypedGuardGapTests` in `tests/test_listed_units.py` cover the `joined-target-2` and `joined-target-3` rounds (and, through `picks`, which join each round takes), the "unchecked" line of a tagged export's refusal, a sitting whose only stored units are Reden zu Protokoll, the handoff in `speech_kinds._explained`, and `run_gate`'s use of check 7. Each was seen to fail with its branch broken; no script changed for them. The optional guard on `int()` in `dip_typed_reden` was not built: the parser stores a page as an integer or none (`parse_toc` through `page_number`, an `own_words` entry's page through `int()`), so no input reaches it, and a guard would leave a malformed unit unplaced, naming fewer units, where the run now stops. As recorded: Tests no change needs today: `check_withhold_one` rounds `joined-target-2` and on (`_pick_sets`; every held TOP has at most one join), the "unchecked" line of a tagged export's refusal (`dip_typed_row_label`), a sitting whose only stored units are Reden zu Protokoll (the "written" group counts toward `counted`), and the branch of `speech_kinds._explained` that hands an Aktivität to another unit (a greedy match passes both tests: a unit with no given name fitting two Aktivitäten and "Hans" fitting one of them). `dip_typed_reden` calls `int()` on a stored page and would raise on a page that is not a number; the parser stores only numbers. The `run_gate` line wiring check 7 has no test of its own (its two helpers have).
13. **The interruption sentence in Özoğuz's Erklärung, 20/196** (plan review D4, 2026-11-28). Its last paragraph, „Jetzt unterbrechen wir die Sitzung für zwei Minuten.“, is printed under her label (XML lines 3749-3762) and DIP's text of the PDF (`plenarprotokoll-text` 5680) gives it to her as well; most likely Kubicki, who chairs, said it. It stays in her unit as printed (`N150`, item 8), and her entry's reason says so. Open: whether to record it in `docs/source-errors.md` and report it to the Bundestag; that report needs the owner's go.
14. **"DIP lists nothing (p. None)" in reasons where DIP does list an Aktivität** (Codex, ship review 2026-11-28; predates the parser-rules build). The census wrote that phrase where the stored unit has no page, so it could not look DIP up by place, not where DIP is silent. 20/210 `ID2021003900` (Gottschalk, listed `kurzintervention`) says so, but DIP lists Aktivität 1708898 "Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT" for him at p. 27259B, and the readers' "no § 30" was their reading of the chair's words, not DIP's silence. The reply `ID2021004000` (Steiniger) had the same phrase and now names DIP's Erwiderung at 27259C. Open: (a) re-read Gottschalk's turn against DIP's § 30 type (the chair's words decide where they name a kind, ADR 0002), (b) check the three other entries that open so (19/161 `ID1916105600`, 20/210 `ID2021004800` and `ID2021004900`) against DIP by person and sitting, and correct each reason. No figure moves unless (a) changes his Kind.
15. **What the code review of `parser-rules` left (2026-11-28; no figure, no shipped entry reaches either).** **Done 2026-11-30** (branch `turn-guard-leftovers`): (a) the guard compares the two labels by surname (`validate_dip_protocol.same_chair`; a surname that lacks the other's last letter counts as the same; ADR 0004). Measured on the 806 held sittings: every parse is identical before and after. Of 110,847 chair labels, at 73 label positions in 25 sittings a mis-keyed entry now stops the run and passed before, and no position that stopped before passes now; the one shipped entry on a chair label, 20/196 `N150`, passes under both. The 25 (against the 22 written below) are 23 sittings where one surname joins two printings, and 19/24 („Opperman“) and 20/11 („Göring-Eckard“), joined by the last-letter rule. (b) The refusal names a delegated reply as one; where the delegate already holds a Rede of the agenda item, it advises no `erwiderung` entry. **Left open (no held sitting reaches any):** a surname split or misspelled any other way still passes the guard, and so does a label with stray punctuation without a colon (the 806 sittings' chair labels give 27 surname keys, all a chair's surname or one of those two misprints); `speech_kinds.person_name` and `speech_kinds._last_word` both use `\([^)]*\)`, which is quadratic on a long run of unclosed "(" (14 to 21 s for 200,000 of them through `chair_person`; the longest held chair label has 94 characters); no entry records a delegated Erwiderung where the delegate already holds a Rede of the agenda item (the refusal says so), so such a sitting stays refused. Added by the ship review of 2026-11-30, none reached by a held sitting: a label with a colon between the role word and the name („Vizepräsidentin: Petra Pau“) is a chair tag to `chair_tag`, but `_NAME_TAG_CHAIR_NAME` needs a space after the role word, so `chair_person` keys it on the role word and a mis-keyed entry would pass, as it did under the old comparison; ADR 0004's list of what still passes does not name this form, and `sitting_chairs` uses the same pattern, so check both when changing it. The delegate-with-an-earlier-Rede advice says to leave the sitting refused, but not that `reviewed_units.ReviewedUnitsError` stops the whole run. `speech_kinds.VERSION` stays 20: a cached report is current only under the digest of the shipped reviewed list, and every held sitting parses identically with that list under the old and the new guard. As recorded: (a) The guard against an entry on the chair's own presidium label (`validate_dip_protocol.mark_name_speakers`, `chair_person`) compares the name as printed after the role word. In 22 of the 806 sittings one chair is printed two ways (19/124 „Vizepräsident in Claudia Roth“ gives `in Claudia Roth` against `Claudia Roth`; 19/101 `Wo lfgang Schäuble`; title variants), so a mis-keyed `N<ordinal>` entry on such a label passes where ADR 0004 says the run stops. Compare a normalised key (surname, without titles and split words), or name this gap where ADR 0004 calls the guarantee partial. (b) `speech_kinds.classify_reden`'s refusal of an unlisted reply to a listed Kurzintervention always says „the main Redner answers“, also when the reply is a `delegated_reply` from another Abgeordnete; name that case in the message.

**Priority:** P2 (what item 2 leaves, before the first `--publish`, since it moves Rede counts), P3 (the rest)
**Depends on:** None

### Paragraph breaks and block quotes: what the code review left open (2026-11-23)

Found by `code-review` on the working tree of `claude/paragraph-breaks` (Standards, Spec, review checklist). No current input reaches 1 or 2 and no figure depends on 3 to 6. Items 1, 5 and 6 were closed on 2026-11-27 (branch `paragraph-leftovers`); 3, 4 and the two notes after 6 are open; 2 records a measurement, with only the excluded 18/20 unmeasured.
1. ~~**`validate_dip_protocol.unwrap_quotes` is quadratic per parent.**~~ **Done 2026-11-27:** each parent's children are listed anew and assigned once (50,000 sibling `<zitat>` took 20 s before; the test allows 3 s). The text after an empty `<zitat/>` stays where it stood. A `<zitat>` anywhere under a `<p>` refuses the sitting, as text in a `<zitat>` outside its `<p>` does: the XML has no such case to say whether the quote is a paragraph of its own (nested `<p>` occurs only through `<fussnote>`). None of the 806 cached sittings has either shape, and all parse as before. **Left (latent, no held file nests a `<zitat>`):** with quotes nested in quotes the cost grows with children × depth; their output is tested; a stack walk from the outermost one is the remedy if such a file appears.
2. **Every rule now reads the unwrapped quotes** (`chair_paragraph_texts`, `called_drucksachen`, `classify_reden`, `fragestunde_turns`). Parsed with and without the unwrapping, the 114 sittings with a `<zitat>` differ in no field but text, its counts and the snippet. `<zitat>` stands in WP 18 only, so only the excluded 18/20 is unmeasured.
3. **Whitespace is normalised in four places** (`speech_kinds._clean`, `validate_dip_protocol.clean_text`, `persist_store.clean`, `join_paragraphs`), and four call sites wrap `own_text.text` in `clean_text` to match a rule: a flat text on `SpeechText` would do. The search for "Herbeirufung" is not wrapped; it is one word.
4. **Placement and names:** `ParagraphFlow` and `join_paragraphs` sit in `speech_kinds`, so its `VERSION` also moves for text shape; three walks pair `flow.see` with `flow.add` by hand; the markup classes are bare strings; the targets of one `flow.add` call are built inline.
5. ~~**`tests/test_offline_v5_sources.py` restates the `O` rule.**~~ **Done 2026-11-27:** its reader returns each turn's source `<p>` one by one, and the comparisons check that the parsed paragraphs are those texts in order, each one `<p>` or several in a row of one turn. The rule is tested through `parse_protocol_xml` on 20/44 `ID204414000`, with the paragraph count, each paragraph's first and last words and four junctions inside paragraphs typed out (not each whole paragraph); that Rede catches a `J` that runs on after a `<kommentar>` and a flush `O` that no longer does. That an `O` runs on only after a `<kommentar>`, that a `Z` closes the paragraph and that another turn ends it are held not by that Rede but by the made-up cases of `tests/test_rede_text.py`. The evidence for the rule is still the print (ADR 0003, amendment 2026-11-23).
6. ~~**A report without `paragraphs`** would show its whole text as one `<p>`.~~ **Done 2026-11-27:** both fallbacks of `render_html` are removed, and with them the one that showed the 240-character snippet as the whole Rede. The parser always writes `paragraphs`. Without them a Rede's card says it holds no Redetext and a Beitrag's card has no text. The diagnostic texts of the report JSON keep the space join on purpose.

**When 3 and 4 are done:** after the turn-guard and parser-rule waves and before the rename. They must be a refactor with no change in output, checked by byte-identical stored text on a replay.
**Seen on 2026-11-27 (wording, predates the change):** the card of a Rede without words tells the reader to rebuild the JSON with the current validator, which cannot help where the source itself is the cause. On a store replayed on main 355de4c only one record has no paragraphs: 19/2 `ID19205800`, Altmaier's Rede with an empty Redner-ID (docs/source-errors.md E2), whose report holds no text although E2 counts its 6,180 characters as unattributed; why the report keeps none of them is unread. The two Beiträge 18/63 `ID1806309700` and 18/76 `ID1807611000` were empty only in the unreplayed reference store's stale reports; a replay gives them 10 and 15 paragraphs (Codex claims check, `/ship` of `paragraph-leftovers`, 2026-11-28).
**Left by the `/ship` review of `paragraph-leftovers` (2026-11-28), no current input reaches either:**
- `tests/test_rede_text.py` `test_many_quotes_under_one_element_unwrap_in_linear_time` bounds CPU time at 3 s without a `gstack-timing-ok:` comment (pregate warning). It measures 0.04 s here and the quadratic code took about 25 s; add the comment with that reason.
- The summary-source counters (`render_html.summary_unavailable_message`, the citable-speech count in `build_site.py`) still count a speech with `text` but no `paragraphs` as having words, while its card now shows no text. The plan kept them on purpose (they feed summaries, never render a `<p>`, and mirror each other); the parser always writes `paragraphs`. If a later change lets a record hold text without paragraphs, align the three.

**Priority:** P3
**Depends on:** None

### Protokoll XML files that stop mid-sitting (33 sittings)

**What:** The check of 2026-11-23 found that 429 of the 435 missing Reden zu Protokoll, and 1,189 spoken Reden DIP lists (WP 19 41, WP 20 389, WP 21 759), are in the part of 33 sittings the Protokoll XML does not print: it is the first edition, and dserver never replaced it (`docs/source-errors.md` E16, `docs/plans/zu-protokoll-gap.md`). DATA.md names it. Left: (1) build `docs/plans/cut-protocols.md` (D1, D2 and D3 decided; step 0 done 2026-11-24): mark the 33 sittings incomplete: detect the notice at parse time, compare with DIP's Reden after the last `<rede>`, make Period completeness false, show it in the dossier, export it. Moves Fakten. (2) E16 goes to the Bundestag: the owner sends it themselves (contact in `docs/source-errors.md`); set E16 to sent when they say so. (3) After the first release, if the XML stays: read the rest from the PDF, pilot on 20/147, 20/178, 21/40, 21/83 and 21/99. (4) Not read: the other 28 PDFs beyond their closing line, the 11 votes without a TOP in these sittings.

**Why:** 7.5 % of WP 21's Reden are missing while the weeks and months of these sittings count as complete; every Rede count for them is too small.

**Effort:** M (1), S (2), L (3)
**Priority:** P1 (1, before the first `--publish`), P2 (2, 3)
**Depends on:** None (D2 decided 2026-11-24: `times` basis, four end times corrected by a reviewed list, step 3b of the plan)

### Surface cuts (step 0): what the /ship review of 2026-11-30 leaves open

The cut of `api-sitzungen.html`, `settings.html` and the `fakt/` pages (branch `claude/surface-cuts`) left these items:

- ~~**A rebuild keeps the cut pages.**~~ **Done on the same branch (PR #238 review):** `render_site` removes `fakt/`, `api-sitzungen.html` and `settings.html` before it writes the core pages, pinned by `test_a_rebuild_removes_the_cut_pages_an_older_build_left`. The snapshot renders under `.context/` (`*-after`, `*-base`, `main-*`) still hold the pages, which is correct for the revisions they record.
- ~~**Overview catalog counts without a reader.**~~ **Done (surface-cut-leftovers, 2026-12-06).**
- ~~**Votes archive footer article.**~~ **Done (surface-cut-leftovers, 2026-12-06).**
- ~~**Dead helper.**~~ **Done (surface-cut-leftovers, 2026-12-06).**
- ~~**Stale comments and messages.**~~ **Done (surface-cut-leftovers, 2026-12-06).**
- **Daten transformation note.** The Daten page shows the manifest's `transformation` text "die Tabellen zum Fakt der Woche entfernt" (`scripts/build_site.py`, around `.transformation-note`). It is still true for the build store but names a product the site no longer has. Reword it to "die Tabellen der Fakten-Berechnung entfernt" when the Fakt der Woche rebuild is decided. `tests/test_demo_site.py::test_the_cut_pages_are_gone_and_nothing_links_them` asserts no page says "Fakt der Woche" and passes only because the demo's Daten page does not render that note.
- ~~**Unused imports.**~~ **Done (surface-cut-leftovers, 2026-12-06).**
- ~~**Cut-pages test hygiene.**~~ **Done (surface-cut-leftovers, 2026-12-06).**

**Effort:** S
**Priority:** P3

### Cut Protokoll files, steps 1 to 6: what the reviews left open (2026-11-26)

Found by `code-review high main` and the `/ship` review (Codex, red team, native adversarial, targeted gate reader) on `claude/cut-protocols-6541f3` (steps 1 to 6 of `docs/plans/cut-protocols.md`). Fixed on the branch: a cut sitting without DIP Aktivitäten is fetched again (`facts.CUT_PROTOCOL_UNINDEXED`); the codebook text of `protocols.xml_last_rede_id` names 20/210's order; a repeated DIP Aktivität counts once and one without an id is refused (`protocol_cut._distinct`); the gate fails on an unprinted Rede bound to no MdB; a cut report read from another file than the cached XML is fetched again (`replaced_cut_files`). On the replay none of the items below is reached (all 33 marked sittings hold no withheld Rede and 6 or more unprinted entries, every unprinted row is bound), and no figure depends on them:
1. **Done (reader edges, 2026-11-27):** a `ProtocolCutError` has its own fix text (`protocol_cut.REFUSAL_FIX`) on the replay and online, and the online `cut_summary` refusal is a source refusal, no traceback. It stays a `ValueError`. The gate names it as a problem since item 4. **Done (zitat fix text, 2026-11-30):** both `<zitat>` refusals of `unwrap_quotes` raise `QuoteShapeError`, still a `ValueError` (the gate names it as a problem), and the replay prints `QUOTE_SHAPE_FIX` instead of saying the file "is not the Plenarprotokoll XML". **Left:** the online `build_report` refuses the two as a source refusal with the cause and no fix text, as before; no held file reaches either. Also left, both older than this change (`code-review high`, 2026-11-30): (a) check 8 of the gate reports either `<zitat>` refusal as "the cut rule refuses its cached XML and DIP's Aktivitäten" with no fix text (`validate_store_gate._recomputed_cut` catches every `ValueError` there; `test_a_marked_sitting_a_quote_refuses_is_named` pins the wording); (b) the `[repersist]` and `[persist]` errors in `build_site.main` add a period after a typed fix of `reparse_cached_xml` that ends with one, so they print `..`. From the `/gstack-ship` review of the same change (2026-11-30): (c) `QUOTE_SHAPE_FIX` says to count "each opening <zitat>", but the number counts every `zitat` element, `<zitat/>` and one with attributes included, a commented-out one not.
2. **Done (steps 7 to 10, `CUT_RULE_VERSION` 2):** a withheld Rede counts as printed in rule 2's "whole" test (`protocol_cut.printed_reden`) and in rule 3's count in the gate.
3. **Done (steps 7 to 10):** a place without a quadrant compares by page alone (`protocol_cut.after_cut`), in `protocol_cut` and `unmarked_cut_evidence`.
4. **Done (cut rule and gate, 2026-11-27):** check 8 fails a marked sitting no cached report was read for, and a run that reads none. For a marked sitting whose XML prints the notice it re-runs `protocol_cut` over the cached XML and DIP Aktivitäten (`validate_store_gate._recomputed_cut`), fails one the rule reads whole, and names a parse or rule refusal as a problem.
5. **Done (reader edges, 2026-11-27):** the line counts and names only replaced sittings the run acquires. Unlike the fix text above it leaves out `waiting` ones: they are not acquired, and the "not acquirable yet" line names them. It now names both causes (another hash, or a report read from another file).
6. **Done (cut rule 4, 2026-11-27):** a tie on page and quadrant goes to the later `<rede>` of the Sitzungsverlauf (`protocol_cut.last_printed_rede`). The replay of the 806 sittings moved no `xml_last_rede_id`.
7. **Done (reader edges, 2026-11-27):** the cached report keeps what DIP listed at the fetch and when (`protocol.xml_listed_hash`, `xml_fetched_at`); no store column. While DIP lists that same hash, the mismatch alone waits `CUT_REFETCH_DAYS` (7), then the sitting is fetched again, since DIP may list a replaced file before dserver serves it (ADR 0006). The md5 of the file alone would have skipped forever: the cached file is the last fetch. A report cached without the keys is fetched once.
8. **Done (cut rule and gate, 2026-11-27):** coverage tests for `protocol_cut._place`'s `anfangsseite`/`anfangsquadrant` fallback, `build_report`'s `cut_summary` call on the online path, `reviewed_end_times.load` on a missing, unreadable or malformed file, `unmarked_cut_evidence` below threshold and the missing-catalog branch of `end_time_check`, each proved by a mutation. No test for the corrected end in a Fakt's citation: `resolve_fact_citation` giving 19/55's 01:28 against the XML's 01:30 is already pinned by `CorrectedEndReceiptTests.test_the_protocol_receipt_names_both_ends` (`tests/test_cut_protocols.py`), and the export's `sitzung_end` column leaves with the `facts` tables ("Apply the v1 surface list").
9. **Done (steps 7 to 10):** `CUT_RULE_VERSION` is 2, with items 2 and 3.
10. **Done (cut rule 4 and reader edges, 2026-11-27):** `_distinct` refuses an id-less Aktivität only where it can become an entry: a "Rede (zu Protokoll gegeben)", or a "Rede" the `CHAIR` filter does not drop. `replaced_cut_files` decodes the cached XML strictly; a file that is not UTF-8 stops the backfill and is named. Found by the red team and the native adversarial reader in `/ship` pass 2.
11. **Done (reader edges, 2026-11-27):** the Wochenvergleich names the cut sittings its compared figures of the earlier week hold (it was reached: KW 46/2026 against KW 45 with 21/105), and a count of zero reads „keine Rede“, a floor of zero as open.
12. **Done (reader edges, 2026-11-27):** „Im PDF ab Seite N“ only where the link carries `#page=`.
13. **Done (reader edges, 2026-11-27):** the corrected end stands only on the cited sitting's receipt of a Fakt whose metric SQL holds `facts.SITZUNG_END_SQL`.
14. **Done (reader edges, 2026-11-27):** the E17 paragraph types no total (checked per sitting on the 806: DIP 4.599, stored 4.174, 429 in the cut files, four more stored), and the census test reads through that paragraph.
15. **Done (cut rule 4, 2026-11-27):** each withheld record keeps `would_be` in the report JSON ("speech", "beitrag", "zu_protokoll", "procedural", or "unreviewed" for a unit ADR 0004 says must be reviewed first). `protocol_cut.printed_reden` counts only the would-be Reden, a would-be Rede zu Protokoll matches DIP's entry as a stored one does, and `cut_summary` writes `printed_reden`, which gate rule 3 reads. ADR 0006 says so. On the replay of the 806 sittings, 87 of the 99 withheld units would be a Rede and 12 a Beitrag (in 10 sittings, none of them cut). The 33 marked sittings, their 1,189 Reden and 429 Reden zu Protokoll after the cut, and `xml_cut_unplaced_reden` are unchanged. Follow-ups: "erste-reden counts withheld units known not to be Reden" and "A unit withheld by the reviewed list keeps the parser's reading".
16. **Five edges the native adversarial reader found in steps 7 to 10 that no current sitting reaches** (`/ship`, 2026-11-26; all 33 cut sittings are indexed with `xml_cut_unplaced_reden = 0`). (a) **Done (reader edges, 2026-11-27):** the week sentence says „mindestens“ when a cut sitting of the week is not indexed. (b) **Done (reader edges, 2026-11-27):** a Personenseite with unprinted rows also names the cut sittings of the person's Wahlperioden that are not indexed or leave Reden unplaced, and calls its count a floor; pages without unprinted rows are the entry "A Personenseite without unprinted rows says nothing of an open cut sitting". (c) `protocol_cut.dip_indexed` reads one Aktivität as a fully indexed sitting; if DIP fills a sitting's Aktivitäten in stages, a cut gets exact counts (and the existing "whole" test could unmark it) while indexing is incomplete. Check whether DIP indexes in stages before building on it. (d) **Done (with item 4, 2026-11-27):** the store gate compares `protocols.xml_cut_unplaced_reden`, NULL included, and each unprinted row's DIP id, kind, DIP person, page and quadrant with the recomputed cut. (e) **Done (2026-11-27):** `persist_unprinted` reads `unplaced_reden` with `.get`, stores NULL, and the rule-version check asks for a replay.

**Priority:** P3
**Depends on:** None

### Which withheld units count as withheld Reden outside erste-reden (owner question)

**What:** since schema 19 `withheld_units.would_be` says what each withheld unit would be, and `erste-reden` (version 5) counts only `speech` and `unreviewed` as an earlier Rede. Four other readers still count every withheld unit as a withheld Rede: the codebook's "Reden zurückgehalten" column (`build_site._codebook_withheld`, from `withheld_rede_count`), the per-TOP message in `render_html.render_speech_details` (from the report's `xml_withheld`), the Daten page's count (`build_site.render_daten_datenstand`) and `facts.gap_note`. Which `would_be` values should each count? ADR 0005's completeness counts stay as they are (any withheld unit makes its sitting incomplete for speeches).

Replay of 2026-12-06 (806 sittings): 99 withheld units, 77 `speech` (73 refused, 4 reviewed), 20 `beitrag` (12 refused, 8 reviewed), 2 `own_words` (reviewed), none `zu_protokoll`, `procedural` or `unreviewed`; the store's `would_be` equals each report record's. So these readers call 22 units Reden that are none. The two debut rows `erste-reden` v5 returned (2018-W08 Straetmanns, 2018-W16 Münz) post no value because their weeks stay incomplete: 19/14 and 19/25 each hold one withheld unit, read as a Beitrag.

**Why:** "N Reden zurückgehalten" is wrong by 22 units on the current store wherever these readers print it.

Three more readers, found in the branch review of 2026-12-06: (a) the N9 withheld share "% der Redewörter" (`build_site.py` around 4790) sums `withheld_units.word_count` for every unit, the 20 `beitrag` and 2 `own_words` units included, against a denominator of `speeches` only, so the share is inflated by their words; (b) DATA.md's N9 definition (`build_site._codebook_withheld`, "**Zurückgehaltene Rede:** eine Rede, ...") calls every `withheld_units` row a Rede, while the table description and data dictionary now say "Zurückgehaltene Einheiten, meist Reden" and export `would_be`, so DATA.md contradicts itself; decide its wording with the counts; (c) `validate_store_gate.withheld_without_redner_id` fails on any withheld unit with no Redner-ID and justifies itself by erste-reden's binding, but since v5 a unit read as `beitrag`, `zu_protokoll`, `procedural` or `own_words` binds no one there; all 99 units have a Redner-ID today, so no release is blocked yet. Scope it to `facts.ERSTE_REDEN_WITHHELD` or say in its docstring why every `would_be` stays strict.

**Context:** split from "erste-reden counts withheld units known not to be Reden" (done 2026-12-06), whose scope was the metric and the stored column.

**Effort:** S once decided
**Priority:** P2
**Depends on:** owner decision

### Store gate: compare each stored `withheld_units.would_be` with the report

**What:** ~~`validate_store_gate.py` checks each unprinted row against the recomputed cut (item 16d of "Cut Protokoll files"), but not the new `withheld_units.would_be` against the report's withheld record. A persist or carry-forward that wrote a stale or wrong `would_be` would move `erste-reden` with nothing raised. Fix: compare the stored value per (sitting, `rede_id`) with the report's `xml_withheld` record, as for unprinted rows.~~ **Done (2026-12-07, gate-leftovers):** check 10, `withheld_would_be_check`, compares them per (sitting, cleaned `rede_id`), both ways, and names a sitting with stored withheld units but no cached report (`test_the_stored_would_be_matches_the_report`, `test_the_gate_run_applies_check_10`). The replay writes the report it compares against, so it proves the store holds the replayed report's value, not that the parse is right.

What remains is the paragraph below: the release tooling.

The release and correction-proof tooling misses a `would_be` change too (branch review, 2026-12-06): the manifest's `withheld_reden` entries carry only (document_number, rede_id, reason), so `release_changes.withheld_reason_changed` and CHANGES.md compare only `reason`, and `compare_store_values._withheld_rows` compares only (reason, word_count). Editing `reads_as` on an existing reviewed entry flips `would_be` (say `speech` to `beitrag`) with `reason` still `reviewed` and moves erste-reden debut rows; in an incomplete week no Fakt value moves either, so neither the changelog nor the README recipe "Validate a data correction" shows it. Carry `would_be` in both.

**Context:** schema 19 (2026-12-06). Not done in that change because other sessions were editing the gate at the time.

**Effort:** S
**Priority:** P3
**Depends on:** schema 19

### Store gate checks 8 and 10: edges the gate-leftovers review left

**What:** six edges the `/review` of the gate-leftovers branch (2026-12-07) found, none a correctness defect and none reached by a current input; all 806 replayed sittings pass. The duplicate-report edge is item 8 of "Cut rule 4 and gate check 8".
1. Untested in check 8: `_stored_sitting_reports` (`validate_store_gate.py`) cleans a report's Dokumentnummer with `persist_store.clean`, as persist stores it; check 8 used `str()` before. **Partly done 2026-12-07** (ship of gate-leftovers): the helper is covered through check 10, where `test_the_stored_would_be_matches_the_report` reads a report whose number is padded (`" 18/7\u00a0"`) and fails with `str()` in the helper. Left: an inline `str()` in `cut_protocol_check` itself still passes every test. Fix: a `GateTests` case that rewrites the cached report's `dokumentnummer` to `"20/999 "` and asserts `cut_protocol_check(...)["problems"] == []`.
2. ~~Untested: check 10 skips a cached report for a sitting the store does not hold (`if number in numbers` in `_stored_sitting_reports`). Dropping the filter passes `test_validate_store_gate.py`, and would flag each `xml_withheld` unit of such a report as "recorded in the report but not stored".~~ **Done 2026-12-07** (ship of gate-leftovers): `test_the_stored_would_be_matches_the_report` points the report at 18/8, a sitting the store does not hold, and asserts that only 18/7's missing report is named; dropping the filter fails it.
3. Untested: check 10 reads only `agenda_items[].xml_withheld`, not `xml_withheld_contributions` (which feeds `withheld_contributions`). The fixture has none, so reading them too passes the test. Fix: give one `run()` case an `xml_withheld_contributions` entry with its own `rede_id` and assert `problems == []`.
4. Check 10 has no "judged nothing" guard: zero stored withheld units and no report read give no problem. Check 8's `if not read` guard reads the same glob over all stored sittings and fails the gate first, so it is covered today. Fix: `if not read and numbers`, as in check 8.
5. `withheld_would_be_check`'s docstring names "a carry-forward inside the replay" among what it catches, but the replay has none for `withheld_units`: `replace_protocol` cascades the old rows away and `persist_withheld` is the only writer, copying `unit["would_be"]` as it is. So check 10 guards against a future transform or second writer. Fix: say so in the docstring.
6. Check 10 sorts each problem's names as text (`sorted(names)[:10]`), so 21/10 comes before 21/9 and the ten shown are not the ten earliest. Fix: sort by `_sitting_order` of the sitting, then the `rede_id`.

7. A cached report that is not valid JSON, or not a JSON object, ends checks 8 and 10 in a traceback: `_stored_sitting_reports` runs `json.loads` and `report.get` unguarded. Unreachable today, since the replay loads and rewrites every report before the checks; check 8 had the same exposure before. Fix: catch `json.JSONDecodeError` and a non-dict report and name the file as a problem. From the ship review's native adversarial pass, 2026-12-07.
8. A sitting persisted without a Dokumentnummer is stored under its protocol id (`clean(dokumentnummer) or protocol_id`), which no report's cleaned Dokumentnummer matches, so check 10 names it "stored withheld units but no cached report read". The gate fails, but the message names the wrong cause; no stored sitting lacks one. Decide whether persist should refuse a report without a Dokumentnummer. Same source.

**Why:** 1–3 leave a behaviour the branch added unguarded; 4–6 are a latent gap, a docstring claim and output order; 7–8 are input shapes no current input has.

**Effort:** S
**Priority:** P3
**Depends on:** None

### erste-reden's withheld filter is an allow-list, and `would_be` has no CHECK

**Done (2026-12-07, erste-reden-check):** the allow-list stays, built from `speech_kinds.REDE_STATUS[None]` and `WOULD_BE_UNREVIEWED`; a test places every `WOULD_BE_VALUES` member on exactly one side, and another asserts every member of the tuple is a `WOULD_BE_VALUES` value. `withheld_units.would_be` has a CHECK interpolated from `WOULD_BE_VALUES`, with no schema bump: no schema-19 store holds a value it refuses, and the next bump rebuilds every store with it (until then an existing store keeps its DDL; see "`--repersist` keeps a store across a DDL-only change"). The SQL text and its hash are unchanged, so no erste-reden row moves. A deny-list was not taken: it would change the SQL and its receipt for no added safety once the CHECK and the partition test stand.

**What:** `facts.ERSTE_REDEN_WITHHELD = ("speech", "unreviewed")` names the values that suppress a debut, so any other value leaves the debut standing. `WOULD_BE_VALUES` derives from `speech_kinds.REDE_STATUS.values()`, so a future Rede-like status joins it unseen, and `withheld_units.would_be` is `TEXT NOT NULL` with no CHECK, so a misspelled or new value is stored and silently excluded. Either posts a debut a withheld Rede precedes, against ADR 0005 ("drop a debut rather than post a false one"). No current input reaches it: the parser yields only the six values (`test_would_be_values_are_every_would_be_and_nothing_else`). Fix: invert to a deny-list (`beitrag`, `zu_protokoll`, `procedural`, `own_words`) so an unknown value suppresses, or add a test that places every `WOULD_BE_VALUES` member on one side; and add a CHECK interpolated from `WOULD_BE_VALUES` (as `forderung_state` interpolates its states), which answers plan decision D2's objection to a hand-kept literal list. Also build the tuple's `"speech"` from its constant (`speech_kinds.REDE_STATUS[None]`) rather than a bare string, and assert in a test that every member of `ERSTE_REDEN_WITHHELD` is in `WOULD_BE_VALUES`: a renamed Rede status would otherwise match nothing and post false debuts silently.

**Context:** branch review of erste-reden v5, 2026-12-06 (Codex edge-case pass and the native edge-case audit); the bare `"speech"` from the ship run's adversarial review of PR #251.

**Effort:** S
**Priority:** P3
**Depends on:** schema 19

### Stale comments and docs after schema 19

**Done (2026-12-07, erste-reden-check):** (1) the block sits above `_MALFORMED_NUMBER`'s comment again; (2) the docstring says the store keeps `would_be`, not `kind`; (3) ADR 0007 has a dated amendment; (4) `withheld_units.reason` and `reason_detail`, and `withheld_contributions.reason` and `reason_detail`, are tagged `derived` in the export manifest (they were `dip`; no figure moves). Their data-dictionary licence is the entry "Withheld reasons are licensed as mixed source data".

**What:** (1) `scripts/facts.py`: the `ERSTE_REDEN_WITHHELD` block was inserted between the `#: 0 for a sitting number of the form WP/number, else 1` doc-comment and `_MALFORMED_NUMBER`, so that comment now heads the wrong constant; move the block above it. (2) `validate_dip_protocol.withheld_record`'s docstring ends "The report keeps both, the store neither"; the store now keeps `would_be`. (3) ADR 0007 still says "`withheld_units` stays Reden only, so *Erste Reden*, coverage and completeness read it unchanged" ("Store, gate, export"), and its rejected `unit_kind` column ("Considered Options") is close to the `would_be` column schema 19 added; amend with a dated note. (4) Predating schema 19: `withheld_units.reason` is the project's code yet `build_site.column_source` tags it `dip` (not in `_COLUMN_SOURCE_DERIVED`); `would_be` got its own override in the review fix.

**Context:** branch review of erste-reden v5, 2026-12-06.

**Effort:** S
**Priority:** P4

### Withheld reasons are licensed as mixed source data

**What:** in `scripts/data_dictionary.json`, `withheld_units.reason` and `withheld_contributions.reason` carry the licence layer `eigene-auswertung-uebernommene-quelldaten`, though they hold only the project's codes (`speech_kinds.WITHHELD_REASONS`, `ERASED`); `eigene-auswertung` fits. `withheld_contributions.kind` (the parser's Kind) is probably derived, as `unprinted_contributions.kind` is, yet `build_site.column_source` tags it `dip`. The manifest tags of both `reason` columns moved to `derived` on 2026-12-07; `_check_license_layers` accepts either tag under the mixed layer, so nothing fails today.

**Why:** the Daten page and the export caption the project's own codes as partly DIP data.

**Context:** erste-reden-check plan, decision D2 (2026-12-07): left out of that change to keep the data dictionary untouched.

**Effort:** S
**Priority:** P4

### `--repersist` keeps a store across a DDL-only change

**What:** `build_site._same_content` (build_site.py:1800-1808) digests rows and column names, never `sqlite_master.sql`, so `--repersist` with `keep_if_unchanged=True` (build_site.py:3067, :2221) keeps an old store when only a CHECK or another constraint changed. A CHECK added or widened without a schema bump never reaches an existing store: the `withheld_units.would_be` CHECK of 2026-12-07 reaches it only at the next schema bump. Fix: add the DDL to the digest, and check that migrated stores (ALTER TABLE ADD COLUMN, whose DDL text differs from a fresh CREATE) are not then replaced on every run.

**Why:** a constraint the code relies on can be missing from the store the build reads, with nothing saying so. The export copies the store's DDL (`source_conn.backup`, build_site.py:5499), so an export from such a store carries export format 34 without the `would_be` CHECK that README.md and docs/stable-ids.md describe for format 34. No such store exists today: the reference store predates schema 19 and must be rebuilt.

**Context:** erste-reden-check plan, decision D3 (2026-12-07); ship review of PR #252 (2026-12-07).

**Effort:** S
**Priority:** P4

### A withheld unit's nested Reden and Beiträge count nowhere

**What:** a unit withheld by the reviewed list counts as one unit by its reading (`would_be`, `kind`). What it holds of other speakers counts nowhere. Whole Reden nested in a withheld unit are not in `protocol_cut.printed_reden`: 18/2 Haßelmann and Korte (`ID1800202300`), 18/83 Weinberg (`ID1808301300:3`), 19/18 Dröge (`ID191802600`). The Kurzintervention and Erwiderung in 18/83 `ID1808302100:2:2:2` are not in `validate_dip_protocol.printed_kind_counts`, which is 18/83's Kind warning today (DIP 1/1, XML 0/0). Tempel's Kurzintervention is nested marker 8, but Mayer's Erwiderung sits in the unit's own text, so counting the nested turns alone would miss it.

**Why:** the cut rule and the Kind comparison read the file as printing fewer Reden and Beiträge than it does. No cut-rule figure is wrong today, since none of these sittings is cut; other readers were not checked.

**Pros:** a first edition holding such a unit is judged by what it prints. **Cons:** each nested unit needs a reading, either per nested turn on the entry or from the Dröge floor form (see "A floor form `split_nested_reden` misses" in "N8 findings that are not N8 entries (2026-11-15)"), which would keep those Reden stored instead.

**Context:** found in the eng review of "A unit withheld by the reviewed list keeps the parser's reading" (2026-11-30). It predates that change. Start at `withheld_record`'s `nested_turns` and `printed_kind_counts`.

**erste-reden (measured on the live store, 2026-12-06):** `erste-reden` does not see a Rede nested in a withheld unit. Jan Korte (`11003790`) speaks a whole Rede nested in 18/2 `ID1800202300` (2013-11-18, marker 3, 772 words). His first counted Rede is 18/6 `ID1800600100` (2013-12-19), which `erste-reden` takes as his debut in 2013-W51 (a source of that week's row, value 36, complete). That debut is false. Haßelmann (first stored Rede in 18/1), Weinberg (first stored in 18/6, nested in 18/83) and Dröge (first stored in 18/14, nested in 19/18) have earlier stored Reden and are unaffected; Tempel's and Mihalic's nested turns in 18/83 are Beiträge. Counting a nested Rede as a withheld Rede of its speaker, or storing it (Dröge floor form), would drop Korte's 2013-W51 debut row (value 36 → 35).

**Effort:** M
**Priority:** P3
**Depends on:** `reads_as` on withhold entries (2026-11-30)

### `reads_as`: what the review of 2026-11-30 leaves open

Found by the `/gstack-ship` review of the `reads_as` change (PR #243: Codex, red team and the native adversarial pass). None reaches a current entry or moves a stored figure; each is deferred under CLAUDE.md "Review findings: fix now or defer" as latent or older than the change.

1. **A reading does not reach the neighbouring units' labels.** `WITHHOLD_READING` is applied in the emit loop, after `speech_kinds.classify_reden` has labelled every `<rede>` and updated its exchange and Befragung state from the parser's misreading. `reads_as: "rede"` on the 21/66 fixture's Kurzintervention `ID216604700` still leaves `ID216604800` stored as an Erwiderung to it (`printed_kind_counts` gives `{'erwiderung': 1}`); `reads_as: "kurzintervention"` does not make the next Rede of the main speaker an Erwiderung; Codex reproduced a Befragung where `reads_as: "erklaerung"` lets the classifier take the Erklärung for a question, so the minister's opening report is stored as `befragung_antwort` and `printed_reden` drops to 0. The 14 entries are not affected: the four `rede` readings sit on units labelled as a plain Rede, and the Zwischenfrage and `own_words` readings sit between Reden. Fix: feed the reading into `classify_reden` as listed unit kinds are (`listed_unit`), or until an entry needs them narrow `reviewed_units.WITHHOLD_READINGS` to `rede`, `zwischenfrage` and `own_words` and refuse `reads_as` on a unit whose label is not a plain Rede. Fragestunde TOPs have no guard like the Befragung one.
2. **The same swap is withheld by refusal in 9 more units, read as `speech`.** The asker's Zwischenfrage printed as its own `<rede>` with the rest of the Redner's Rede nested in it, withheld as `refused_nested_contribution`, so `reads_as` cannot reach it: 18/127 `ID1812705000`, 18/158 `ID1815826800`, `ID1815828300`, `ID1815828500`, `ID1815828700`, 18/159 `ID1815914100`, 18/160 `ID1816000400`, 19/18 `ID191806600`, 21/106 `ID2110609100:4` (a heuristic scan; confirm each against the XML). `printed_reden` would then go 18/158 104 → 100 (DIP 99), 18/127 95 → 94 (DIP 94), 21/106 83 → 82 (DIP 82). 19/18 counts 57 like DIP only because Dröge's Rede nested in `ID191802600` counts nowhere (see "A withheld unit's nested Reden and Beiträge count nowhere"), so fixing one without the other trips gate rule 3 there. None of these sittings carries the first-edition notice. Fix: a `withhold` entry with `reads_as` for each (their reason becomes `reviewed`), or a parser rule for the swap shape. They still count as earlier Reden in `erste-reden` (`would_be` `speech`); none is its person's earliest unit on the store of 2026-12-06, so no debut moves today.
3. ~~A `zwischenfrage` or `own_words` reading is not checked against the file.~~ **Done 2026-12-06** (branch `claude/reading-guards-bf9c69`): `check_withheld_readings`; a `zwischenfrage` without nested turns needs a Rede before it by another speaker (owner decision D2). All 14 entries pass.
4. ~~`parse_protocol_xml(reviewed=...)` does not validate a list it is handed.~~ **Done 2026-12-06** (branch `claude/reading-guards-bf9c69`): `withheld_reading` refuses a reading outside `WITHHOLD_READING` with `ReviewedUnitsError`.
5. **A `zwischenfrage` reading without nested turns passes where either speaker has no identity.** `check_withheld_readings` (`same = bool(own) and own == redner`) takes a missing identity, on the unit or on the Rede before it, as "another speaker", so the reading passes whoever spoke before. A `withhold` entry reaches it too, not only an erase entry: a probe with R1 without identity and a withhold entry reading R2 (Redner-ID 102) as `zwischenfrage` passed and moved `printed_reden` 2 → 1. None of the 14 entries reaches it (replay of 806 sittings unchanged). Fix: refuse a `zwischenfrage` reading without nested turns unless both identities are present and differ (or compare names), with withhold and erase regression cases for a Rede before it without identity. Found by Codex and the edge-case audit in the `/review` of branch `claude/reading-guards-bf9c69` (2026-12-06).
6. **An `erase` entry's `reads_as` overrides a unit-kind entry for the same unit.** `_check` keys erase entries apart (`(sitting, rede_id, ERASE)`, `reviewed_units.py`), so `[kurzintervention R2, erase R2 reads_as rede]` loads, and `withheld_reading` never reads `rede.get("listed_unit")`: the probe's withheld record came out `would_be` `speech`, kind None, over the reviewed Kurzintervention. A `withhold` entry with `reads_as` beside a unit-kind entry is refused as "listed twice". No erase entry exists. Fix: refuse `reads_as` in `withheld_reading` where `rede.get("listed_unit")` is set (or in `_check`, an erase entry with `reads_as` beside a `UNIT_KINDS` entry), plus an erase + kurzintervention regression test. Found by the state-machines specialist and the edge-case audit, same review.
7. **Three guards of the reading checks survive mutation.** With the tests of `test_erase` and `test_withholding` green: dropping `rede.get("reviewed_kind")` from `withheld_reading` (both tests use a Vizepräsidentin's `<rede>`, which `presidium_owner` already refuses); leaving withheld Reden out of `reden` in `check_withheld_readings` (no case has a withheld Rede before the read unit; the zwischenfrage in "own words after a withheld Zwischenfrage" is `would_be` beitrag); dropping `asked and` (no nested turn without identity). Fix: an `ansprache` entry plus a reading on `by("R2", "G", "Gast")`; passes a withheld Rede by A then A read as `own_words`; refuses a nested turn without identity after a Rede without identity (erase entries only). The testing specialist checked a stub for the first against its mutant. Same review. (`before[-1]` → `before[0]`, the fourth, is caught since the ship review: the row "own words after its speaker's Rede and another's".)
8. **Smaller gaps from the same review.** A `zwischenfrage` reading with nested turns never compares the unit's own speaker, so a real Rede by C holding a Zwischenfrage of the previous Redner also passes; what would prove the swap (the unit's own text being short, the nested Redner's text making up most of it) needs a decision. `ERASE_READ_REDE_ID_RE` accepts `A<n>` and `N<n>` keys with `reads_as`; both refuse later at parse ("names no unit", `apply_erasures`), not at file check; add `A[1-9]\d*` to its lookahead. The `withheld_units` codebook text (`build_site.py` `"withheld_units"`) calls every row a Rede, but a unit a `withhold` (since v0.48.8.0) or `erase` entry reads as `zwischenfrage`, `own_words` or another Beitrag kind is held there too; say so, as `docs/data-methods.md` now does for erase entries. The Dossier has the same wording: `render_html.render_top_withheld` counts every `withheld_units` row as „Rede“/„Reden“ (`noun = "Rede" if len(rows) == 1 else "Reden"`), and the empty-cards fallback says „zurückgehaltene Reden“, so the 8 entries read as `zwischenfrage` and the 2 read as `own_words` show as Reden today; choose the noun by `would_be` or say „Einheit“. `release_changes.py` labels a key that moves to `withheld_reden` „jetzt als entfernte Rede geführt“, which calls an erased unit read as a Beitrag kind a Rede (no erase entry exists yet). Ship review of 2026-12-06, PR #250; wording only, no figure moves.

**Effort:** M
**Priority:** P3
**Depends on:** `reads_as` on withhold entries (v0.48.8.0)

### Text-free withholding (ADR 0007): what the build of 2026-11-29 leaves open

**What:** (a) and (b) stay open (2026-12-06): each is a design gap that needs a turn-level reason on `withheld_turns` or a rule for the inner turn first. (a) A turn inside a Rede that is already withheld (a located refusal or a `withhold` entry) cannot be erased alone: its `nested:` key names no emitted unit and the entry stops as stale. The takedown draft says to erase the whole Rede then; a turn-level erase would need a reason on `withheld_turns`, which has none. (b) An erased Beitrag `<rede>` whose inner turn no rule reads (a located refusal would withhold it whole, with that turn's text) refuses; `check_withhold_one.py --kind erase` counts it under `beitrag_with_unread_turn`. One whose inner turns the rules read keeps them stored as Beiträge (8 Befragung turns in the 806-sitting check). (c) ~~The Dossier names an erased Rede but not an erased Beitrag: it disappears from the Beiträge list with no line.~~ **Done 2026-12-06**: `render_html.render_withheld_contributions` names each erased Beitrag with its kind, in its TOP and in the sitting section „Beiträge ohne gesicherte TOP-Zuordnung“ (which now opens for a lone erased Beitrag); a TOP holding only one says „Keine Reden; weitere Beiträge siehe oben“, and a stored turn whose containing Beitrag was erased links to its name (`tests/test_erase.py` `SiteTests`: `test_the_dossier_names_an_erased_beitrag_in_its_top`, `test_the_dossier_opens_the_sitting_section_for_a_lone_erased_beitrag`, `test_a_top_with_only_an_erased_beitrag_points_above`, `test_a_turn_whose_beitrag_was_erased_links_to_its_line`). (d) The schema-number pins updated on this branch (`tests/test_a1_followups.py`, `tests/test_repersist.py`, `tests/test_vote_links.py`) still carry `# pregate-literal: VERSION=16` comments from an older bump; the pre-gate's `literals` check reads every 17 and 18 in files that import the store module.

Left by the code review of `919959b` (2026-11-29); the owner then asked for all of them fixed:

(e) ~~The gate's Redner-ID exemption is wider than designed~~ **Done 2026-11-29**: only an erased Rede passes on `dip_person_id` (`validate_store_gate.withheld_without_redner_id`; `tests/test_erase.py`, `test_the_no_redner_id_check_passes_a_dip_identity_only_for_an_erased_row`).

(f) ~~The Dossier's Kind notice miscounts after a withheld or erased Beitrag~~ **Done 2026-11-29**: the DIP comparison reads `validate_dip_protocol.printed_kind_counts`, which counts erased Beiträge and withheld Reden that would be a Beitrag; a withheld record carries its label's `kind` (`test_an_erased_or_withheld_kurzintervention_stays_in_the_count_compared_with_dip`).

(g) ~~`withheld_contributions.reason` lists six codes in the codebook~~ **Done 2026-11-29**: the unit is „Der Code erased.“

(h) ~~The test that the dictionary's `reason` meaning names every code of `WITHHELD_REASONS`~~ **Done 2026-11-29** (`tests/test_withholding.py`, `test_the_reason_meaning_names_every_code`).

Left by the `/ship` review of v0.47.0.0 (2026-11-29), both latent or for the owner:

(i) ~~The export guard does not refuse an erased Beitrag that is also still stored in `contributions` with its text. Only the store gate checks that (`validate_store_gate.erased_beitrag_also_counted`), and the export never runs the gate. No build path writes such a store: `apply_erasures` takes the unit out of its list before persist, and persist deletes a protocol's `contributions` and `withheld_contributions` rows before rewriting them. Codex reproduced it only on a store built by hand. Fix: let `_run_export` refuse on the gate's duplicate query too (key, or TOP and place for a Fragestunde turn), with a test beside `test_erased_units_reach_the_export_without_text_and_text_refuses_it`.~~ **Done 2026-11-30**: `build_site._run_export` refuses on the gate's query, now shared as `persist_store.erased_beitraege_also_counted` (`tests/test_daten_export.py`, `test_the_export_refuses_an_erased_beitrag_also_stored_with_its_text`).

(j) ~~Owner decision: should a release that releases an erased Rede (the entry removed, so its text comes back) count against `WITHHELD_CAP` and need `--confirm-withheld`, as a released erased Beitrag now does (`publish_release.withheld_cap_problem`)? ADR 0007 names only Beiträge, and released withheld Reden of any reason have never counted. Codex and a native reviewer both raised it.~~ **Decided and built 2026-11-29 (owner: yes):** a released erased Rede counts against the cap and is named for `--confirm-withheld`; a released Rede withheld for another reason still does not (`tests/test_erase.py`, `test_a_released_erased_rede_is_capped`).

Left by the `/gstack-ship` review of the (j) change (2026-11-29), none reached by the shipped list (it holds no `erase` entry):

(k) ~~The build's run summary (`build_site.newly_withheld_lines`) gives the cap hint only for newly withheld Reden; a released Rede gets a bare "no longer withheld" line with no reason, so an operator who lifts three erasures learns of `--confirm-withheld` only when publish refuses. Name the reason and add the hint for `erased` (native adversarial reader).~~ **Done 2026-11-30**: `newly_withheld_lines` gives each released Rede the speaker, reason and detail it had, and a released erased one brings the cap hint (`tests/test_withholding.py`, `test_the_run_summary_names_why_a_released_rede_was_withheld`).

(l) ~~An erased key that moves between `withheld_reden` and `withheld_beitraege` (a Kind override removed while the `erase` entry stays) counts twice in `withheld_cap_problem`: released erased Rede plus added erased Beitrag, or the reverse. The (j) change adds the Rede-to-Beitrag direction; the reverse already counted twice. It over-asks (one confirmation too many, the key named twice) and never releases text. Fix: count unique `(document_number, rede_id)` keys and name each once (Codex, reproduced on the Kurzintervention fixture).~~ **Done 2026-11-30**: `withheld_cap_problem` counts and names each Sitzung and key once (`tests/test_erase.py`, `test_a_key_that_moves_between_the_two_lists_counts_once`).

(m) ~~Predates (j): publish checks `--previous-manifest` for shape and the latest release tag only, and the cap trusts its reasons, so a local file carrying that tag but omitting an erased Rede lowers the count. Compare it with the published release asset (sha256) before trusting it (Codex).~~ **Done 2026-11-30**: the `--previous-manifest` bytes are compared with the `datenstand.json` the latest release published (`gh release download`, sha256); every run refuses a mismatch, a dry run too; `--publish` also refuses an asset it cannot fetch, which a dry run names first (`publish_release.published_manifest_problem`; `tests/test_publish_release.py`, `test_a_previous_manifest_that_is_not_the_published_one_is_refused`, `test_a_previous_manifest_that_cannot_be_checked_is_refused`).

(n) ~~Wording: ADR 0007 "Releases" and `docs/data-changelog.md` say a released erased unit gets its text back, which is not so in the move of (l); `docs/data-changelog.md` says released Reden are listed in `CHANGES.md` with their reason, but `release_changes.render_markdown` prints only the key (Codex).~~ **Done 2026-11-30**: both sides changed. `CHANGES.md` gives a released Rede the reason it had, and a key that moved or left a list no longer reads as released from erasure (`release_changes.render_markdown`); ADR 0007 and `docs/data-changelog.md` no longer say a released erased unit gets its text back (`tests/test_erase.py`, `test_the_changelog_says_what_a_released_unit_was` and the moved-key test of (l)).

(o) ~~Wording: the cap's refusal (`publish_release.withheld_cap_problem`) says "adds or changes" and sends the owner to check "an erased unit (no text) against its case in the register"; for a released erased Rede the check is that the `erase` entry was withdrawn on purpose. Name released erased units on their own in the message (native adversarial reader, rerun).~~ **Done 2026-11-30**: the refusal names the keys no longer listed as erased in a group of their own (`release_changes.listed_as_erased` keeps a moved key out of it; `tests/test_erase.py`, `test_a_released_erased_rede_is_capped`).

(p) ~~The build's run summary (`build_site.newly_withheld_lines`) compares only `withheld_units` keys, so an added or released erased Beitrag, and a reason change from or to erased on a kept key, print nothing. `CHANGES.md` lists them and publish counts them toward the cap, but publish refuses only when more than 2 units count and some are unconfirmed, so one or two pass without any prompt. Fix: let the summary name them (`release_changes.withheld_changes` computes the same sets from manifests). Latent: no shipped entry reaches it. S, P3.~~ **Done 2026-12-06**: `build_site.newly_withheld_lines` reads both stores and takes its sets from `release_changes.withheld_fields`, the ones `CHANGES.md` lists: added and released erased Beiträge and reason changes to or from erased each print, and a moved key says where it is now (`tests/test_withholding.py`, `test_the_run_summary_names_erased_beitraege_and_reason_changes`, `test_the_run_summary_names_a_moved_key_once_per_side`).

(q) ~~The cap hint of a released erased Rede in that summary can promise too much. It reads: if the last published release lists such a unit as erased, a release counts it. A unit that release lists as an erased Beitrag and the new build lists as one again does not count, even when an unpublished build in between held it as an erased Rede: the summary compares two local builds, the cap two published manifests (`publish_release.withheld_cap_problem`). It over-warns on stderr and releases no text. Latent: no shipped entry reaches it. S, P3.~~ **Done 2026-12-06**: one closing line counts what `release_changes.capped_units` (shared with the cap) counts against the replaced store, and says a release counts against the last published release (`test_the_run_summary_cap_line_names_both_baselines`).

(r) Predates (n): `docs/release-policy.md` ("Withheld Reden are listed") and ADR 0005 ("The cap") say the owner reads each newly withheld Rede before confirming it. An erased Rede has no text; `docs/data-changelog.md` says to check its case in the register. Fix: say the same in both. ADR 0005 also says the run summary names every Rede a rebuild "no longer withholds"; it names every Rede that left `withheld_units`, also one now listed as an erased Beitrag. Fix that sentence with it. S, P3. **Still open (2026-12-06):** waits on the revision of the clinic draft; fix with (y).

Left by the `/code-review` of `2449d53` (2026-11-30), none a merge blocker:

(s) ~~Predates (n): `CHANGES.md` can read `nicht mehr zurückgehalten` for a non-erased Rede that is still withheld under another key, or whose sitting left the export (`release_changes._released_rede_line`). A position-built key that is renumbered (ADR 0004 records `ID1802902700:2` becoming `:2:2:2`) then shows one `neu zurückgehalten` line and one `nicht mehr zurückgehalten` line, although its text never entered the counted Reden. (n) guards this wording for erased keys only, and added the old reason to the line. Fix: let the line speak of the key only, as the erased one does. Latent. S, P3.~~ **Done 2026-12-06**: the line reads `unter diesem Schlüssel nicht mehr zurückgehalten` (`tests/test_erase.py`, `test_the_changelog_says_what_a_released_unit_was`; `docs/data-changelog.md`).

(t) ~~The cap's refusal can drop the instruction to read a newly withheld Rede (`publish_release.withheld_cap_problem`). A key that leaves `withheld_beitraege` and joins `withheld_reden` with a non-erased reason (a `rede` Kind entry and a `withhold` entry replace the `erase` entry) is named only under "No longer listed as erased", which asks whether the entry was withdrawn on purpose, not for the read in `withheld_units` that ADR 0005 requires. `test_the_changelog_says_what_a_released_unit_was` builds this case but checks only the Markdown. Fix: name a key of `withheld_reden_added` with a non-erased reason in the read-the-text group, or let the second heading ask for the read too. Latent: no shipped entry reaches it. S, P3.~~ **Done 2026-12-06**: with (w): the refusal has three groups; a key no longer listed as erased but now withheld as a Rede for another reason is named under "No longer listed as erased, now withheld for another reason", which asks for the read in `withheld_units` (`tests/test_erase.py`, `test_a_key_now_withheld_for_another_reason_is_named_for_the_read`).

(u) ~~The same heading names one check for every key under it, "check that its erase entry was withdrawn on purpose". A key also lands there when a position-built key was renumbered or its sitting left the export; the entry is then still in `scripts/reviewed_units.json`, and the message does not say whether to confirm or to stop. Only the docstring and ADR 0007 name those causes. Fix: name them in the heading and say what to check when the entry is still there. Latent: no shipped entry reaches it. S, P3.~~ **Done 2026-12-06**: the heading "No longer listed as erased under this key" names renumbering, the sitting leaving the export and a withdrawn entry, and what to check for each (`test_a_key_no_longer_listed_as_erased_names_each_cause`).

Left by the `/ship` review of `302e4c4` (2026-11-30):

(v) ~~Predates (i): the export guards against only part of an erased unit also stored as counted. (i) gave `build_site._run_export` the gate's Beitrag query, but not `validate_store_gate.withheld_also_counted`, and the export never runs the gate. An erased Rede that is also in `contributions` or `speeches` with its text therefore exports; the gate fails on it. An erased Beitrag that is also in `speeches` passes the gate and the export, since `persist_store.erased_beitraege_also_counted` reads `contributions` only. Reproduced on stores built by hand (`test_erase.mixed_sitting`): the `speeches` rows of both kinds and the `contributions` row of an erased Rede all exported. Fix: let the export refuse on the Rede query too, shared as the Beitrag one is, let the Beitrag query read `speeches` as well, and test each case beside `test_the_export_refuses_an_erased_beitrag_also_stored_with_its_text`. Latent: no build path is known to write such a store. S, P3.~~ **Done 2026-12-06**: `persist_store.withheld_reden_also_counted` (moved from the gate) and `erased_beitraege_also_counted` (now also reading `speeches`) both run in the gate and in `build_site._run_export`, which refuses every withheld Rede also stored as counted, erased or not (owner decision 2026-12-06) (`tests/test_daten_export.py`, `test_the_export_refuses_any_withheld_unit_also_stored_as_counted`; `tests/test_erase.py`, `test_the_gate_flags_an_erased_beitrag_also_stored_as_a_rede`).

(w) ~~A second route into (t): a key that stays in `withheld_reden` while its reason turns from `erased` to another (a `withhold` entry replaces the `erase` entry) is also named only under "No longer listed as erased". Its text ships in `withheld_units`, and the message does not ask for the read. The one-list message before (o) asked for it. Fix with (t): put every key whose new reason is a Rede reason other than `erased` in the read-the-text group, or let the second heading ask for the read. Latent: no shipped entry reaches it. S, P3.~~ **Done 2026-12-06**: with (t), same test, subtest "(w) an erased Rede now reviewed".

(x) ~~The cap and `CHANGES.md` take one Sitzung and key in both lists for one unit (`publish_release.withheld_cap_problem`, `release_changes.listed_as_erased`). If one unit's key were released and a different unit were newly listed as erased under it in the other list, the cap would count one unit where there are two, so three could count as two and pass unconfirmed, and `CHANGES.md` would say the first is now listed there. That needs a renumbered position-built key and an `erase` entry that now targets the other unit. Read from the code, not reproduced. Fix: state the assumption in ADR 0007, or name keys that moved between the lists apart in the refusal. Latent. S, P3.~~ **Done 2026-12-06**: ADR 0007 "Releases (D10)" states the assumption and why no entry is re-pointed silently (owner decision 2026-12-06: docs, not a fourth refusal group; checked by diff).

(y) Predates (n): step 6 of `docs/legal/clinic-2026-11/04-takedown-verfahren.md` asks for `--confirm-withheld` only above two new or changed withheld units. The cap also counts released erased units (Beiträge since v0.47.0.0, Reden since v0.47.1.0). Fix: say so there, with (r). S, P3. **Still open (2026-12-06):** waits on the revision of the clinic draft; fix with (r).

Left by the code review of the (m) change (2026-11-30), none a correctness defect:

(z) ~~A dry run that cannot fetch the published `datenstand.json` (offline, gh missing or not logged in) only warns, then `build_release_directory` still writes `data-<version>/` from the unchecked `--previous-manifest`. If that file was wrong, the later `--publish` with the right file is refused by the reuse check ("remove it or use a fresh --output-dir") until the operator deletes the directory. The mismatch test's Value line names exactly this as a failure; only the fetch-failure path still allows it. Fix: skip the release directory in a dry run while `published_problem` is set, or say in the warning that the directory was built from an unchecked file (`publish_release.run_release`, the `--publish would refuse: {published_problem}` line).~~ **Done 2026-12-06**: a dry run whose `--previous-manifest` cannot be checked builds no release directory and says so; the following `--publish` with the right file passes (`tests/test_publish_release.py`, `test_a_dry_run_that_cannot_check_the_previous_manifest_builds_no_release_directory`).

(aa) ~~Test gap: `test_a_previous_manifest_that_is_not_the_published_one_is_refused` claims it fails when the comparison "runs after assemble", but its local file leaves out one withheld Rede (R3), under `WITHHELD_CAP = 2`, so moving `published_manifest_problem` below `withheld_cap_problem` (and before `build_release_directory`) keeps it green. Then a mismatched file that exceeds the cap would be refused with a `--confirm-withheld` message that hides the real cause. Fix: add a subtest whose local file leaves out three or more withheld Reden and assert the mismatch message is the refusal.~~ **Completed:** v0.48.3.0 (2026-11-30). Subtest "every withheld Rede left out, over the cap" (local file without R1–R3, dry run); red when the comparison is moved below the cap, green at HEAD.

(ab) ~~`published_manifest_problem` formats an `OSError` as `{exc or 'no message'}`; an exception is always truthy, so the fallback never applies and an `OSError()` without args prints "could not run: " with nothing after it. Fix: `str(exc) or 'no message'`.~~ **Done 2026-12-06**: `publish_release._gh` reads `str(exc) or 'no message'` (`test_a_gh_that_cannot_run_without_a_message_says_so`).

Left by the /ship review of the (m) change (2026-11-30, native adversarial reader), none a correctness defect; each fails closed:

(ac) ~~An orphan `data-*` tag on origin (pushed by a failed `gh release create`, no release behind it) becomes `latest`, so the download fails and `--publish` refuses with "cannot fetch the datenstand.json …" without saying the tag has no release or how to delete it. `remote_tag_exists` gives that advice, but only for the tag being created. Before (m) such a tag was accepted silently, so the refusal is safer; only the message is unhelpful. Fix: on gh's "release not found", reuse the delete-the-tag wording, or leave origin tags without a release out of `latest` (`publish_release.published_manifest_problem`, `run_release`).~~ **Done 2026-12-06**: on gh's "release not found" the refusal names the orphan tag and how to delete it, in `_orphan_tag_advice`'s words, which `remote_tag_exists`' refusal uses too (`test_an_orphan_previous_tag_names_how_to_delete_it`).

(ad) ~~The `gh release download` call has no timeout, so a stalled network hangs a dry run that before (m) only made `git ls-remote` calls; with `text=True`, stderr that is not UTF-8 raises `UnicodeDecodeError` as a traceback instead of a `ReleaseError`. Every other gh call in `publish_release.py` shares both patterns. Fix: pass `timeout=` and read `subprocess.TimeoutExpired` and `ValueError` as fetch failures, in one helper all gh calls use.~~ **Done 2026-12-06**: every gh call runs through `publish_release._gh`: timeout 120 s (`GH_TIMEOUT`), 3600 s for `gh release create` (`GH_CREATE_TIMEOUT`, owner decision 2026-12-06), `errors="replace"` (`test_a_gh_answer_that_is_not_utf8_or_never_comes_is_refused`, a real gh stand-in process).

(ae) The cap's baseline is now the published release asset, which anyone with write access can delete and re-upload unless GitHub immutable releases are on; an asset with a withheld or erased Rede left out would lower the cap's count the way (m) described for a local copy. Nothing ties the asset to the `SHA256SUMS` that release published (which can be replaced too). Decide with the hosting plan: turn on immutable releases for the repository, or check the asset against a hash recorded outside the release (owner decision). **Still open (2026-12-06):** the owner's call after the clinic answers its open question 4 (`docs/legal/clinic-2026-11/04-takedown-verfahren.md`, around line 50).

Left by the `/review` of `6445af5` (2026-12-06), none a correctness defect:

(af) Docs that the (v) and (z) fixes left stale. ADR 0007 "One query, two guards (D2)" still says `persist_store.erased_beitraege_also_counted` finds an erased Beitrag "still in `contributions`"; it now reads `speeches` too, and the export also refuses any withheld Rede stored as counted (`persist_store.withheld_reden_also_counted`). `docs/project-documentation.md` (the `scripts/publish_release.sh` paragraph) still says the dry run "writes the release directory"; one that cannot fetch the published `datenstand.json` builds none. Fix: one sentence each. S, P3.

(ag) Test gaps in the run summary and the cap's refusal. Nothing tests `build_site.newly_withheld_lines` for an erased Beitrag that comes back as a Rede withheld for another reason (`, now a withheld Rede (<reason>)`), a reviewed Rede that becomes an erased Beitrag, or a newly erased Rede. For `publish_release.withheld_cap_problem`, no test checks the groups and the all-confirmed pass for a newly erased Rede, a newly erased Beitrag, or a Beitrag now a Rede for another reason. The code was traced as correct; these tests would only guard it. **Partly done 2026-12-06** (ship of v0.48.11.0): `test_the_run_summary_names_a_moved_key_once_per_side` now covers the erased Beitrag that comes back as a Rede withheld for another reason and the reviewed Rede that becomes an erased Beitrag, and `test_the_run_summary_names_erased_beitraege_and_reason_changes` a previous store without `withheld_contributions`; the newly erased Rede in the summary and the five cap cells (a newly erased Rede unconfirmed and confirmed, a newly erased Beitrag confirmed, a Beitrag now a Rede for another reason confirmed, a released reviewed Rede named in `--confirm-withheld`) stay open. Fix: subtests beside `test_the_run_summary_names_a_moved_key_once_per_side` and `test_a_key_now_withheld_for_another_reason_is_named_for_the_read`. ~~Also: `test_a_gh_answer_that_is_not_utf8_or_never_comes_is_refused` sets both gh timeouts to 1 s for its "not UTF-8" subtests too, so a slow process start could flake; patch the timeouts in the "no answer" subtests only.~~ **Done 2026-12-07**: only the "no answer" subtests patch the timeouts (it flaked once in a local run of the #253 merge while two suites ran at once; a gh stand-in that starts 1.5 s late reproduced it in all three "not UTF-8" subtests). S, P3.

(ah) A `gh release create` that times out (`GH_CREATE_TIMEOUT`) can leave a draft release beside the tag. `_orphan_tag_advice` says to delete only the tag, and `gh release list` (`remote_versions`) still lists the draft's tag, so the next `--publish` takes it as the latest release and refuses the right `--previous-manifest`. It fails closed. Fix: let the advice name `gh release delete <tag> --cleanup-tag` as the create refusal does. Also check whether 3600 s is enough for a full release upload once its real size is known. S, P3.

(ai) Predates this branch: the `git ls-remote` calls in `publish_release.origin_versions` and `remote_tag_exists` have no timeout, so a stalled origin still hangs a dry run with `--previous-manifest` or a `--publish`; (ad) gave only gh one. Fix: pass a timeout and read `subprocess.TimeoutExpired` as a refusal, as `_gh` does. S, P3.

(aj) Latent: `build_site._rebuild_database_from_entries` runs `newly_withheld_lines` after the rebuild and before `_replace_store`, outside the `try` that removes the temp store. An exception there (a `ChangesError` from `release_changes.withheld_list` on a blank or duplicate key, or a damaged previous store) aborts the build, keeps the old store and leaves the temp file on disk. No input reaches it: the columns are NOT NULL and the keys unique. Fix: let the summary warn instead of abort, or clean the temp file. S, P3.

(ak) Wording: on a first build (no previous store) the summary's closing line says every withheld unit "counts toward the withheld cap against the store this build replaced", though there was none and an initial release has no cap. Fix: leave the cap line out when there is no previous store. S, P3.

Left by the ship review of v0.48.11.0 (2026-12-06), neither a correctness defect:

(al) A dry run whose `--previous-manifest` cannot be checked (offline, gh not logged in) returns before `build_release_directory`, so it no longer rehearses `staging_problem`, the CHANGES.md render, the checksums or the existing-directory check; `--publish` still runs all of them, so nothing wrong ships, and this is the trade-off (z) chose. Fix: build into a throwaway temp directory instead of skipping (`publish_release.run_release`, the `if published_problem:` branch). S, P3.

(am) The orphan-tag advice in `published_manifest_problem` keys on gh's "release not found", which gh also prints for a release deleted on purpose without `--cleanup-tag`; the advice then suggests deleting a tag that may still mean something. It is conditional ("if a failed run left it") and the run refuses either way. Fix: tell the owner to confirm with `gh release view <tag>` first. S, P4.

**Why:** (a) and (b) are requests the operator cannot meet without erasing more than asked or deciding the inner turn first; (c) leaves a reader no sign that a Beitrag was removed.

**Effort:** S each.
**Priority:** P3 (no request has come in).

### ~~The cached-kind check skips erased Beiträge~~

**Done (2026-12-07, cached-kind-erased)**: `validate_cached_kinds` walks the `xml_withheld_contributions` of the report and of each TOP, refuses a row with no `sequence`, `kind` or `rede_id` or whose `reason` is not `erased`, and checks its Kind, each as a `CachedReportError` naming the report (`tests/test_a1_followups.py` `test_validate_cached_kinds_checks_the_erased_contributions`); `tests/test_build_site.py` `test_offline_render_refuses_a_bad_erased_contribution_before_any_write` shows a plain `--offline` render stops before any page or JSON is written. The check runs only in the `--offline` branch (`build_site.py` near line 14143). Where a report's cached XML exists, the store is rebuilt from a fresh parse, and `validate_dip_protocol.erased_contribution` always sets `reason` to `erased`. Every report the current parser wrote therefore holds only good rows, and a bad row needs a hand-damaged cached JSON.

Left by the review of cached-kind-erased (2026-12-07), none a correctness defect (the parser never writes such a row):

(a) The check refuses a missing key (`row.get(key) is None`) but not a wrong type: a `sequence` that is a string in one row and an int in another passes, and the sort in `render_html.render_withheld_contributions` then raises a bare `TypeError` mid-render, after earlier reports were written; an empty `rede_id` passes too. Codex reproduced the mixed-type failure on main as well. Fix: require an int `sequence` and a non-empty str `rede_id`. S, P3.

(b) A row that is not a dict, a list that is not a list, or an unhashable `kind` raises a bare `AttributeError`/`TypeError` instead of a `CachedReportError` naming the report. It stops before any write. The `xml_contributions` check above it has the same gap. Fix: check the shapes and raise `CachedReportError`. S, P4.

(c) Every refusal says "reparse cached XML with --offline --repersist", but on that path the XML was already reparsed before the check, so a refusal there is a parser bug and the advice just repeats it. Fix: name the parser on the repersist path. S, P4.

Left by the review of cached-kind-erased (2026-12-07), sibling paths the check does not cover (class 1). Each needs a damaged cached JSON, and each predates the change. `xml_contributions` has the same gaps:

(d) The online build keeps every current cached report as loaded (`load_existing_detail_entries`, then `merge_detail_entries`) and re-parses only stale ones. It persists them (`persist_withheld_contributions` stores `reason` as given) and re-renders them, all without `validate_cached_kinds`. A row with a valid Kind and a wrong `reason` is printed under „Auf Verlangen entfernt“, and a bad Kind raises a bare `ValueError` mid-persist. Fix: run `validate_cached_kinds(existing_entries)` right after the load, before step 2 writes. S, P3.

(e) On `--offline --repersist`, `reparse_cached_xml` skips a report whose cached XML is missing and keeps its JSON rows. `require_parsed_reports` refuses only stale reports, so `repersist_cached_reports` stores those rows and swaps the store in before the check at line 14143 refuses. The run then leaves a new store beside the old pages. That contradicts the "all or nothing" comment above the repersist branch. Fix: run `validate_cached_kinds` inside `repersist_cached_reports` before `rebuild_database_from_entries`, and refuse a non-`erased` reason in `persist_withheld_contributions`. S, P3.

(f) No doc names the cached-kind check. The README troubleshooting table lists `ERROR [cached input]` only for the MdB-Stammdaten mismatch, and the offline-render paragraph of `docs/project-documentation.md` lists the store, schema and Stammdaten checks but not `validate_cached_kinds` (an unknown Kind, and now a bad erased-Beitrag row). Each error names its fix (`--offline --repersist`), so the gap is low-impact. Fix: one troubleshooting row and one sentence. Found by the docs audit of cached-kind-erased (2026-12-07). S, P4.

**What:** `build_site.validate_cached_kinds` checks the Kind of every `xml_contributions` row of a cached report and its TOPs, but not of `xml_withheld_contributions`. The Dossier now renders those rows (`render_html.render_withheld_contributions`, which calls `speech_kinds.validate_kind`), so a cached report with an unknown Kind there fails during rendering with a bare `ValueError` instead of a `CachedReportError` naming the report. A row missing `sequence`, `kind` or `rede_id` fails the same way with a bare `KeyError`. Because the check runs before any page is written and rendering does not, such a failure can leave a half-rebuilt site: the Codex review of the erased-Beitrag Dossier change (2026-12-06) reproduced two reports where the first report's JSON and HTML were written before the second aborted. Fix: add the `xml_withheld_contributions` of the report and of each TOP to the kinds it checks, require those three keys on each row, and test that the refusal comes before any write. Refuse there too a row whose `reason` is not `erased`: `render_withheld_contributions` prints every row under „Auf Verlangen entfernt“ and the nested-turn link takes the erased label from the constant, never from the row, so such a row would claim a removal on request that did not happen (native adversarial review of v0.48.10.0, 2026-12-06).

**Why:** the refusal should name the report to rebuild, and come before anything on disk changes. Latent: only the parser writes the list, with kinds it validated, and `scripts/reviewed_units.json` holds no erase entry yet, so no cached report carries a row. Left by the plan for TODOS „Text-free withholding (ADR 0007)“ (c) (owner decision D4, 2026-12-06), since `build_site.py` was being edited by other sessions.

**Effort:** S
**Priority:** P3

### ~~No test pins the undoubled name on the withheld lines~~

**Done 2026-12-06** (v0.48.10.0): `tests/test_erase.py` `SiteTests` now render a doubled `display_name` on the withheld-Reden line („SvenjaSvenja SchulzeSchulze“) and on the erased-Beiträge line („GastGast ZweiZwei“) and assert the halved name with no doubled one left; a revert to the raw name fails both. A whitespace-only `display_name` („Unbekannter Redner“) is still unpinned.

### ~~A Kurzintervention or Erwiderung whose Rede was withheld loses its Bezugsrede link without a word~~

**What:** `render_html.render_contribution_details` links a stored Beitrag to its parent only when the parent is in `xml_speakers`, `xml_contributions` or (since `9af0464`) `xml_withheld_contributions`. A Kurzintervention or Erwiderung is its own `<rede>` whose `parent_rede_id` names the Rede it answers, and it stays stored when that Rede is withheld (ADR 0005) or erased (ADR 0007), as `validate_store_gate.withheld_also_counted` says. Its card then shows no „Bezugsrede“ link and no note that the Rede is withheld or its text removed, while a nested turn of an erased Beitrag now gets „(Text auf Verlangen entfernt)“. The comment `9af0464` added at `render_html.py:2071` („A withheld Rede's turns are never stored as Beiträge, so no parent is a withheld Rede“) is true for nested turns only and reads as if it covered every parent. Fix: look the parent up in `xml_withheld` too, link to the withheld-Rede line (which needs an id per name, as the erased-Beitrag line has) with the reason's label, and reword the comment.

**Why:** the reader cannot tell that the Rede a Kurzintervention answers exists but is withheld. Predates `9af0464`. Found by the edge-case audit of the /review of `9af0464` (2026-12-06).

**Effort:** S
**Priority:** P3

**Done (2026-12-07, bezugsrede-withheld):** `render_contribution_details` now also looks the parent up in `xml_withheld` (matched through `withheld_occurrence_id`) and links „Bezugsrede“ to the Rede's name on the withheld-Reden line, which `render_top_withheld` now gives a `<span id>` per name (the stored row id). The label is „(zurückgehalten)“, or „(Text auf Verlangen entfernt)“ for an erased Rede (owner decision D1 = B: the line one click away gives the reason). The comment now says the erased-Beitrag branch covers nested turns only. The 11 cards in the 2026-11-30 store (18/8, 18/82, 18/124, 18/210, 18/219, 19/18) gain the link. Still unlinked, as for `xml_speakers`: a parent in another TOP, and the sitting-level section, which has no `xml_withheld`.

### ~~Contribution cards repeat their id prefix~~

**What:** a Beitrag card's id is `contribution-{contribution_occurrence_id(...)}`, which reads `contribution-contribution-v1-…` (`render_html.render_contribution_details`, the `cards.append` line, and the „Enthaltender Beitrag“ href beside it). The withheld anchors dropped their doubled prefix in `bezugsrede-withheld`; these did not, because `build_site.py` (around :10731) builds a link to the card with the same prefix and was another session's file in the 2026-12-07 dispatch. Fix: drop `contribution-` in both places and in the tests that assert it, in one change.

**Why:** cosmetic; pre-release, nothing links to these anchors yet. Found while planning `bezugsrede-withheld` (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** a Beitrag card's id is the bare `contribution_occurrence_id` (`contribution-v1-…`), and the „Enthaltender Beitrag“ href and `build_site.render_contributions_panel`'s link use it unprefixed. The card, Abgeordnete-panel and erased-Beitrag tests assert the new form, and two assert `contribution-contribution-` is absent. Checked on the 18/8 page: every stored `contributions.id` of that sitting is a card id on the page (8 of 8; on main, 0 of 8).

### ~~The key whitespace rule is hand-copied four times~~

**What:** NBSP-as-space, collapse whitespace, blank as None is written out separately in `persist_store.clean`, `stable_ids.speech_rede_id`, `stable_ids.canonical_dip_person_id` and `stable_ids._key_text`. Make `_key_text` the one public helper (in `stable_ids`, which `render_html` already imports) and have the other three call it.

**Why:** a fourth copy that drifts makes a page anchor and its stored row id differ again (review checklist class 4). No copy differs today. Found while planning `bezugsrede-withheld` (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** `stable_ids.key_text` (was `_key_text`) is the one public helper; `persist_store.clean`, `speech_rede_id` and `canonical_dip_person_id` call it (`test_one_key_rule_backs_clean_the_rede_id_and_the_dip_person_id`). Left for the wave-3 text-normaliser refactor, as they are not key ids of this kind: `build_site.profile_rede_id` (~:1259) and the copy at ~:1202, `derive.py` ~:89 and `stable_ids.document_number`.

### ~~A withheld name lands flush at the top edge~~

**What:** clicking „Bezugsrede“ or „Enthaltender Beitrag“ on a card scrolls the target `<span id>` on the withheld line to the very top of the viewport (`getBoundingClientRect().top` ≈ 0 at 1280px and at 375px, checked on the 18/8 Dossier), so the first pixels of the line sit on the edge with no breathing room. The page has no sticky header, so nothing hides it. Fix: a `scroll-margin-top` on the withheld spans (or on `[id]` targets generally), per DESIGN.md spacing.

**Why:** cosmetic. Found in the browser check of `bezugsrede-withheld` (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** `.top-withheld span[id] { scroll-margin-top:16px; }` (DESIGN.md spacing.lg, the value `.speech-card` uses) covers the names on both withheld lines; a rule for every `[id]` was not taken, as `.top-card` and `aside` already set their own margin (`test_a_withheld_name_scrolls_to_a_margin_below_the_edge`). Browser check on the 18/8 Dossier rendered from the cached report, clicking each of its two „Bezugsrede“ links: the target span's `getBoundingClientRect().top` is 16 at 1280px and 15.8 at 375px, against 0 and −0.2 on main.

### ~~Two parent lookups on a Beitrag card still compare raw keys~~

**What:** in `render_html.render_contribution_details`, the `xml_speakers` and `xml_contributions` branches compare `parent_rede_id` with the raw `rede_id` text, while the two withheld branches now match through the id functions. A parent key differing only in whitespace would lose its link. Fix: compare through `speech_rede_id` / the normalising helper above.

**Why:** latent: both sides come from the same parser and hold no whitespace today. Found while planning `bezugsrede-withheld` (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** `render_contribution_details` reads the parent key, both sides of the `xml_speakers` and `xml_contributions` lookups and the `nested:` test of `parent_label` through `stable_ids.key_text`, and builds a parent Beitrag's href from that Beitrag's own key, which `contribution_occurrence_id` now cleans as persist does (`test_a_beitrag_card_labels_and_links_its_parent_by_kind`, with a raw key on each side). No link moves on real data: no cached report's `rede_id` or `parent_rede_id` holds whitespace.

### ~~`withheld_turn_id` does not normalise its keys as its two siblings now do~~

**What:** `stable_ids.withheld_occurrence_id` and `withheld_contribution_id` pass both arguments through `_key_text`, so a raw parser key and the cleaned stored one give one id. `withheld_turn_id` (`stable_ids.py`, beside them) still hashes `str(protocol_id)` and the raw `rede_id`. Its only caller, `persist_store.persist_withheld`, passes cleaned values, so no `withheld_turns.id` is wrong today; a renderer or validator that later builds a turn anchor from the raw key would get a different id (review checklist class 4). Fix: wrap both key arguments in `_key_text` as the siblings do; no stored id moves.

**Why:** latent. Found by the edge-case audit of the /review of `bezugsrede-withheld` (2026-12-07).

**Also:** the protocol id is normalised in only the two withheld ids. `speech_occurrence_id`, `contribution_occurrence_id` and `withheld_turn_id` hash it raw, and in the two withheld ids a blank protocol id (`""`, whitespace or None) now hashes as `"None"`, so `""` and None give one id there and two elsewhere. No protocol id is blank or holds whitespace today. Fix: decide once whether every id function normalises its protocol id, and apply it to all of them (the adversarial pass of the /gstack-ship run of `bezugsrede-withheld`, 2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** one rule for every id function: `_protocol_key` (`key_text`, a blank protocol id hashing as "None" as `str(None)` always has) in `speech_occurrence_id`, `contribution_occurrence_id`, `withheld_occurrence_id`, `withheld_turn_id`, `withheld_contribution_id`, `unprinted_contribution_id` and `synthetic_rede_id`; the source key goes through `key_text` in all but `unprinted_contribution_id` (whose DIP activity id is a number), so `contribution_occurrence_id` now hashes the same cleaned `rede_id` as persist (a whitespace-only one takes the index/sequence form, as persist's `clean` already made it). Refusing a blank protocol id was not taken: `--no-persist` renders and hand-built test reports reach these functions with `protocol.get("id")`. No stored id moved: every id of the reference store (speeches 61,104, contributions 46,510, withheld_units 99, withheld_turns 166, unprinted_contributions 1,618) recomputed through the new functions gives the stored id, and none of the 806 cached reports' protocol ids, 118,211 `rede_id` or 7,031 `parent_rede_id` values differs from its `key_text` form, so no page-side id moves either (`test_every_occurrence_id_normalises_its_protocol_id_and_key`).

### ~~A Beitrag card whose parent is stored as a Beitrag always says „Enthaltender Beitrag“~~

**What:** in `render_html.render_contribution_details`, the `xml_contributions` branch and the erased-Beitrag branch both label the parent link „Enthaltender Beitrag“. If a Kurzintervention's or Erwiderung's parent Rede were stored as a Beitrag (speech rule 13 keeps its `rede_id`), or stored as one and then erased, the card would say „Enthaltender Beitrag“ where „Bezugsrede“ is meant. Check the store for a Kurzintervention or Erwiderung whose `parent_rede_id` names a row of `contributions` or `withheld_contributions`; if one exists, use `parent_label` in those two branches too.

**Why:** unverified: it needs a data check, and `parent_rede_id` normally names a plain Rede. It predates `bezugsrede-withheld`, whose new branch mirrors it. Found by the adversarial pass of its /gstack-ship run (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** no case, so no code change. On the reference store (schema 18) 0 of the 2,967 Kurzinterventionen and Erwiderungen with a parent have that parent in `contributions`, and `withheld_contributions` is empty. `parent_label` was not applied to the two Beitrag branches: it would label a `nested:` turn inside a stored Beitrag „Enthaltende Rede“ and need a further rule for a case no data reaches. `test_a_beitrag_card_labels_and_links_its_parent_by_kind` pins „Enthaltender Beitrag“ for a turn in a stored Beitrag.

### ~~Parent-link tests on a Beitrag card miss four cases~~

**What:** mutants of `render_html.render_contribution_details` and its caller survive the full suite in four places: (1) the withheld-Rede branch loosened to link the first withheld Rede of the TOP, since every fixture has one withheld row and it matches; (2) `parent_label` always „Bezugsrede“, so no test sees „Enthaltende Rede“ for a Zwischenfrage or `nested:` turn; (3) the counted-speech and stored-Beitrag parent branches dropped, since no test asserts either link; (4) the `render_html` call site passing another protocol to `render_top_withheld` than to the cards, since no full-page test ties a card's href to the line's span id. Also, `test_erase.py`'s `line.count('<span id="withheld-')` passes with or without the doubled prefix, because the id namespace itself starts with `withheld-contribution-` (exact-id assertions elsewhere pin the prefix). Fix: extend `test_a_kurzintervention_links_to_its_withheld_bezugsrede` with a second withheld Rede ahead of the parent and a card whose parent is in no unit of the TOP; add a test that a Zwischenfrage, a `nested:` turn and a turn in a stored Beitrag link „Enthaltende Rede“ to `#speech-…` and „Enthaltender Beitrag“ to `#contribution-…`; optionally one full `render_html` page with a withheld Rede and a Kurzintervention.

**Why:** test coverage of correct code (owner decision 2026-12-07, deferred from the /gstack-ship run of `bezugsrede-withheld`, value-weighted coverage 71%). All 11 real cards link to a target on their page (checked on the reference store).

**Effort:** S
**Priority:** P3

**Done (2026-12-08, v0.48.19.0, dossier-cards):** each mutant now fails a `tests/test_erase.py` `SiteTests` test: (1) the extended `test_a_kurzintervention_links_to_its_withheld_bezugsrede` (withheld decoys before and after the parent, and a card whose parent is in no unit of the TOP); (2) and (3), plus a dropped `nested:` arm, a raw `rede_id` in `parent_label` and a raw key on either side of a lookup, `test_a_beitrag_card_labels_and_links_its_parent_by_kind`; (4) the full-page `test_a_dossier_page_links_a_kurzintervention_to_its_withheld_rede`, and another protocol passed to `render_withheld_contributions` at the TOP or the sitting call site, exact-span assertions in `test_the_dossier_names_an_erased_beitrag_in_its_top` and `test_the_dossier_opens_the_sitting_section_for_a_lone_erased_beitrag`. The span count now counts `withheld-contribution-v`. Each mutant was applied by hand and reverted.

### ~~A whitespace-only parent key could match a withheld row with a blank key~~

**What:** in `render_html.render_contribution_details`, a card whose `parent_rede_id` is whitespace-only passes `if parent:`, and the withheld branches normalise it to None through the id functions. It would then match any `xml_withheld` or `xml_withheld_contributions` row whose `rede_id` is None or blank and print a false „Bezugsrede (zurückgehalten)“ link; two blank-key withheld rows in one TOP would also give duplicate HTML ids. Persist refuses blank keys (NOT NULL, primary key), but rendering also runs under `--no-persist`. Fix: skip the parent lookup when the normalised parent key is None, or have the withheld id functions refuse a None key.

**Why:** latent: keys come from `<rede id>` and are never blank today. Found by the edge-case audit of the /review of `bezugsrede-withheld` (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** the parent key is read through `key_text`, so a blank one skips the lookup (`test_a_blank_parent_key_links_nothing`: before, the card linked the erased Beitrag with a blank key). The withheld id functions still accept None, as `tests/test_stable_ids.py` pins.

### ~~No test pins the escaping of a name on the withheld lines~~

**What:** `render_top_withheld` used to escape the whole joined line; since `bezugsrede-withheld` it escapes each entry inside its `<span id>` and joins raw HTML, as `render_withheld_contributions` does. No test gives either line a speaker name, Fraktion or reason holding `&`, `<` or `"`, so dropping the per-entry `esc()` would pass every test. Fix: add a row with a markup character in `display_name` and `fraktion` to a `tests/test_erase.py` `SiteTests` withheld-line test, and assert the escaped form is inside the span and the raw form is absent.

**Why:** test hygiene; the escaping is correct today. Found by the testing specialist of the /review of `bezugsrede-withheld` (2026-12-07).

**Effort:** S
**Priority:** P4

**Done (2026-12-08, v0.48.19.0, dossier-cards):** `test_the_dossier_says_an_erased_redes_text_is_removed` (Reden line) and `test_the_dossier_names_an_erased_beitrag_in_its_top` (Beiträge line) give a row the name `A & <B> "C"` and Fraktion `X&Y`, assert the escaped entry is the whole content of its exact `<span id>` and that `<B>` is absent. Dropping the per-entry `esc()` in `render_top_withheld` or in `render_withheld_contributions` now fails the matching test (applied by hand and reverted).

### `facts.is_synthetic_rede_id` reads the raw protocol id

**What:** since v0.48.19.0, `stable_ids.synthetic_rede_id` builds its prefix from `key_text(protocol_id)`, while `facts.is_synthetic_rede_id` (`facts.py` ~:1632) still checks `str(rede_id).startswith(f"{protocol_id}{SYNTHETIC_REDE_ID_SEPARATOR}")` with the protocol id as given. The two differ only for a protocol id holding whitespace or NBSP. Fix: compare against the same normalised protocol key (make `_protocol_key` public or share one helper), and add a row to `test_every_occurrence_id_normalises_its_protocol_id_and_key`.

**Why:** latent: its callers pass the stored, already cleaned `protocol_id`, and no stored or cached protocol id holds whitespace. If one did, a synthetic Rede would count as real in `coverage['synthetic_rede_ids']` (review checklist class 4). Found by the native adversarial review of dossier-cards (2026-12-08).

**Effort:** S
**Priority:** P4

### Two Beiträge with whitespace-equal rede ids share one card id

**What:** `render_html.render_contribution_details` keys each card by `contribution_occurrence_id`, which now reads the rede id through `key_text`. Two `xml_contributions` in one TOP whose rede ids are equal, or (since v0.48.19.0) equal after whitespace folding, get the same HTML id, and a parent href goes to the first. Persist refuses such a pair (primary key on `contributions.id`), but `--no-persist` renders it. Fix: refuse a duplicate card key while rendering a TOP, naming the protocol and rede id, or check whether the parser can emit one at all and pin that it cannot.

**Why:** predates the branch for exact duplicates; no held Protokoll is known to produce one. Found by the native adversarial review of dossier-cards (2026-12-08).

**Effort:** S
**Priority:** P4

### No test tells the Zwischenfrage arm of `parent_label` from the `nested:` arm

**What:** `render_contribution_details` labels a parent „Enthaltende Rede“ when the card is a Zwischenfrage or its rede id starts with `nested:`. Every Zwischenfrage in the tests also has a `nested:` id, so dropping the `ZWISCHENFRAGE` arm passes every test. Fix: add a Zwischenfrage whose rede id is not `nested:` to `test_a_beitrag_card_labels_and_links_its_parent_by_kind`, if the parser can emit one; if it cannot, drop the arm.

**Why:** test hygiene; the arm predates dossier-cards. Found by the /ship coverage audit of dossier-cards (2026-12-08).

**Effort:** S
**Priority:** P4

### ~~The erased-Beitrag anchor uses raw keys, the stored row cleaned ones~~

**What:** `render_withheld_contributions` and the nested-turn link build the anchor as `withheld_contribution_id(protocol.get("id"), row["rede_id"])`; `persist_store.persist_withheld_contributions` builds the row id from `clean(...)` of both, which collapses whitespace and NBSP. The docstring says each name „carries the id its stored row has“, which fails for a key with whitespace. Fix: build both from one function (review checklist class 4), or drop the claim. The HTML id also repeats its prefix (`withheld-withheld-contribution-v…`).

**Why:** latent: parser keys, erase keys and protocol ids hold no whitespace today. Found by the edge-case audit of the /review of `9af0464` (2026-12-06).

**Effort:** S
**Priority:** P3

**Done (2026-12-07, bezugsrede-withheld):** `stable_ids.withheld_occurrence_id` and `withheld_contribution_id` now normalise both arguments as `persist_store.clean` does (NBSP, whitespace runs, blank as None), so the renderer's raw key and persist's cleaned one give one id; no stored id changes. The erased-Beitrag span and the nested-turn link use that id without the doubled prefix (`withheld-contribution-v1-…`), and the link matches its row through the id function. `tests/test_erase.py` `test_a_withheld_name_carries_its_stored_rows_id_for_a_key_with_whitespace` persists keys holding NBSP and compares each row id with the rendered span.

### Cut rule 4 and gate check 8: latent edges the ship review left

**What:** five edges the `/ship` review of cut rule 4 (2026-11-28) found that no current sitting reaches; items 1–5 are done, items 6–8 (found at the plan review of 2026-12-07) are open. All 806 replayed sittings pass check 8 with no problem.
1. ~~`validate_store_gate._recomputed_cut` catches `ProtocolCutError`, `ValueError` and `ReviewedUnitsError`, but not `derive.SprechrolleError` (a speaker role no rule maps), which is no `ValueError`: check 8 would end in a traceback instead of naming the sitting. The replay refuses such a file first, so the gate does not see one today. Fix: add it to the tuple, with a test like `test_a_marked_sitting_whose_recompute_refuses_is_named`. Found by Codex.~~ **Done (2026-12-07, gate-leftovers):** caught, which covers `PresidiumRoleError` too (`test_a_marked_sitting_whose_recompute_refuses_is_named`, third case).
2. ~~`cut_protocol_check` sorts the marked sittings without a report, and the marked sittings of its receipt, by `tuple(int(part) for part in n.split("/"))`; a `document_number` not of the form `<WP>/<Nr>` raises `ValueError`. Every stored number has that form. Fix: one sort key that refuses with a named problem, shared by both sorts.~~ **Done (2026-12-07, gate-leftovers):** both sorts use `_sitting_order`, which sorts such a number last, and check 8 names it once (`test_a_malformed_document_number_is_named_not_a_traceback`).
3. ~~`protocol_cut._distinct` refuses an id-less Aktivität only where it can become an entry, and keeps any other without collapsing a repeat across cursor pages. Nothing counts those today; a rule that counts another kind must deduplicate them first.~~ **Done (2026-12-07, gate-leftovers):** the docstring now states it, and that rule 3 does count id-less DIP Reden (item 7).
4. ~~The gate re-parses each marked sitting with `parse_protocol_xml`'s default reviewed list, as the replay does. If the replay ever passes its own `reviewed` entries, the gate must pass the same ones or it reports rows the rule does not give.~~ **Done (2026-12-07, gate-leftovers):** a comment at `_recomputed_cut`'s `parse_protocol_xml` call says so, naming the replay's parse site (`build_site.reparse_cached_xml`) and `validate_dip_protocol.build_report`'s.
5. ~~`validate_dip_protocol.would_be` falls back to the label's own kind where `speech_kinds.REDE_STATUS` has no row.~~ Done in v0.48.8.0: it raises `ReconciliationError` for a kind with no status (`test_would_be_refuses_a_kind_with_no_status`).
6. `cut_protocol_check` calls `ET.fromstring(text)` before `_recomputed_cut`. `ET.ParseError` is a `SyntaxError`, so a cached XML that does not parse ends check 8 in a traceback. The replay refuses such a file first (`build_site.reparse_cached_xml` raises `CachedReportError` on `ET.ParseError`). Fix: name it as a problem of the sitting.
7. Rule 3 (`protocol_cut.unmarked_cut_evidence`) counts id-less DIP Reden, a repeat across cursor pages included, because it calls `_distinct` without `sitting`. Six copies of one give `dip_reden_more=5`, a false "looks cut" gate problem. It moves no figure. Fix: deduplicate or refuse them there. Found by Codex at the plan review.
8. The reports glob `plenarprotokoll-[0-9]*-[0-9]*.json` also matches a stray copy such as `plenarprotokoll-20-999 copy.json`. Check 8 would judge both files. Check 10 (`withheld_would_be_check`) merges the units of both: where both list a unit, the file that sorts last gives its `would_be`, and a unit only the copy lists stays recorded, so a correct store fails with "recorded in the report but not stored" (Codex, branch review 2026-12-07). The build's own loader (`plenarprotokoll-*.json` in `build_site.py:1543`) loads such a copy too, and `merge_detail_entries` keeps the entry that sorts last per sitting, persists it and writes it to the canonical report path; a copy named `… copy.json` sorts before the canonical file, `…_old.json` after it. None of the 806 reports in `.context/site/data` has a copy (2026-12-07). The ship review's Codex outside voice raised it again as blocking (2026-12-07: a stale `…_old.json` copy that agrees with a wrong store hides the mismatch); kept deferred under plan decision D10, since no current input has a copy and the root is the build's loader. Fix: refuse a second report with the same cleaned Dokumentnummer, in the build's loader and in `_stored_sitting_reports`.

**Why:** each would turn a named gate problem into a traceback or a miscount the day such input appears.

**Effort:** S
**Priority:** P3
**Depends on:** None

### ~~Bullet points of written Reden printed between two `<rede>`s~~

**Done 2026-11-27** (branch `claude/vigorous-mendeleev-a93c94`, speech rule 18): the 24 loose paragraphs of six Reden zu Protokoll (18/136 Strebl and Kapschack, 18/206 Binding, 18/209 Klimke, 18/243 Bahr, 19/104 Höferlin) are listed with kind `annex_paragraphs`, placed against the PDFs, and moved back in by `move_annex_paragraphs`; a text paragraph loose after a `<rede>` now refuses its sitting unless listed (`docs/source-errors.md` E17).

### E17 annex texts: what the code review of 2026-11-26 leaves open

**What:** Items 2 to 7 are done (2026-11-27, with the bullet points above): annex entries are keyed by label and applied in document order, a block wrap ends at the next listed text, an unidentified marker beside another writer's marker refuses with the guard's error (a lone one refuses too since 2026-11-30; see below), `written_contributions` uses `ANNEX_HEADINGS`, the docs say "two or more", and the untested paths have tests. Left: item 1, **keys of annex Reden without an id**, answered "refuse": `mark_annex_texts` stops with `ReviewedUnitsError` when a split part or a wrapped text would go in before an id-less annex `<rede>` of its block, whose `annex_rede_key` would shift. None of the 806 held files has an id-less annex `<rede>`. If one ever appears next to a listed text, carry the inventory key per element through the edit instead (and keep it clear of the `annex:<block>:<place>` ids wraps make).

**Why:** a future sitting with that shape stops the run with a precise message and has no fix through the list.

**Effort:** S
**Priority:** P4
**Depends on:** None

### Loose annex paragraphs: what the /ship review of 2026-11-27 leaves open

**What:** Found by Codex, the native adversarial reader and the coverage audit on the /ship of `annex_paragraphs` (v0.46.59.0). None is reached by the 806 held files: after a `<rede>` in their zu-Protokoll blocks the only loose children are the 24 listed `J` paragraphs, 16 `Ende`, 11 `Standard` and 1 `p`, and no annex `<rede>` lacks an id or holds a lone unidentified marker. Items 2 and 3 are open.
1. ~~**A paragraph holding only a page anchor refuses its sitting.**~~ **Done 2026-11-30** (branch `annex-paragraph-guards`): `elem_text`, which the stored paragraphs are read with, leaves out what a druckseitennummer anchor holds and keeps its tail, so the page number is no word in the guard, in a Rede or in a moved run.
2. **A run has no end marker.** `move_annex_paragraphs` takes every text paragraph after `first` up to a non-text element or another entry's `first`, so an unrelated trailing text paragraph would be credited to the host's writer. The run already ends only at a non-text element (a heading, a `<rede>`, a page scrap, a marker), the block end or another entry's `first`. So the rule this item first proposed, refusing a run that does not end at a heading, a non-text element or the block end, could only newly refuse two runs on one host (`test_two_runs_of_one_host`), and would still credit a trailing paragraph: no structural rule sees one. Left open on 2026-11-30. Fix: a required `last` key on `annex_paragraphs` (the run is `first` through `last`; text left behind refuses through the loose-text guard), on the six shipped entries too, once the work on `scripts/reviewed_units.py` running in parallel on 2026-11-30 has landed. All six shipped runs end at the next `<rede>`.
3. **An id-less annex host cannot be listed.** The guard now refuses loose text after an annex `<rede>` without an id (named `annex:<block>:<n>`), but `ANNEX_HOST_ID_RE` accepts only a source id, so `annex_paragraphs` cannot repair it. Fix with item 1 of the entry above. A second refusal has no fix through the list either: a source speaker marker without a Redner-ID in a zu-Protokoll `<rede>` (item 4), since no entry kind can give a source marker one; the refusal's fix text says so. None of the 4,044 held markers lacks one.
4. ~~**A lone unidentified marker passes the guard.**~~ **Done 2026-11-30** (branch `annex-paragraph-guards`): any marker without a Redner-ID in a zu-Protokoll `<rede>` refuses its sitting, a marker paragraph without a `<redner>` element included. Both refusals of the guard name an id-less `<rede>` by its key.
5. ~~**Untested arms** (coverage audit): `made()`'s id collision (`created` or `taken`); `first` found twice; two entries on one `first` paragraph; the owner-absent message; an `annex_rede` entry sharing a `rede_id` with another kind.~~ **Done 2026-11-30** (branch `annex-paragraph-guards`): each has a test that fails when its arm is broken. `made()`'s collision is tested through `mark_annex_texts` itself: `raw_rede_inventory` refuses a source id with a colon first, so no source id reaches the `taken` side through `parse_protocol_xml`.

Latent, found while planning and building items 1 and 4; no held input reaches them:
- `speech_kinds._text`, `called_drucksachen`, `protocol_cut` and `vote_link_review` call `itertext()` themselves and would still read the number of a page anchor in the body. None stores Rede text; the text they read feeds rules.
- `written_contributions` reads an anchor's page from `@id` only. The form that carries text has `@href` (in WP 20 also `@id`), so such an anchor without `@id` in an annex body would set the current page to None.
- A page anchor standing directly in the block between two loose paragraphs ends the run. The rest refuses its sitting, and no second entry can place it: its `after` would be a paragraph that has not moved yet.
- ~~`elem_text` walks a paragraph by recursion (`_printed_text`), where `itertext()` did not: elements nested about 1,000 deep raise `RecursionError` instead of parsing.~~ **Done (2026-12-07, annex-guards-2):** `_printed_text` walks with an explicit stack. The deepest element of the 806 held files stands 11 levels down.
- On the 806 held files, page anchors carry text only in the front matter (`<vorspann>`, 127,584 anchors), so no held input reaches the first of these; all 4,609 anchors in the annex blocks have an `@id`, so none reaches the second either.

**Why:** 3 would stop a future sitting with no fix through the list; 2 would misattribute words silently.

**Effort:** S
**Priority:** P4
**Depends on:** 2: the parallel `reviewed_units.py` work. 3: item 1 of "E17 annex texts".

### Annex guards: what the /ship review of 2026-12-03 leaves open

**What:** Left by the review of branch `annex-paragraph-guards`; none is reached by the 806 held files. The held-store replay of `elem_text` is tracked in "`elem_text` leaving out page anchors has no replay of the moved texts".
1. ~~**A lone marker paragraph without a `<redner>` element gets the wrong message.**~~ **Done (2026-12-07, annex-guards-2).** The guard reads such a `<rede>` as "holds no speaker marker", not "a speaker marker without a Redner-ID", though it refuses either way and no list entry fixes it. Fix: when `ids` is empty and the `<rede>` holds a `p[@klasse='redner']`, raise the second message.
2. ~~**`_printed_text` is recursive.**~~ **Done (2026-12-07, annex-guards-2).** Elements nested about 1,000 deep raise `RecursionError`, where `itertext()` did not. Fix: walk with an explicit stack.
3. **Other `itertext()` readers keep page numbers.** `speech_kinds._text`, `called_drucksachen`, `protocol_cut._flat_text` and `vote_link_review` read a body anchor's `<seite>` number as words, so they can disagree with the stored text. Predates the branch. Fix: one shared printed-text reader, once a held case appears.
4. **The measured counts have no script.** "4,044 markers, none without a Redner-ID" and "4,609 annex anchors, all with `@id`" (docs/source-errors.md E17, the entries above) were counted by hand on 2026-11-30, and the new refusal depends on the first. Fix: add both counts to the census script, or a replay check that fails on an id-less marker in the held store.
5. **Other tree walks still recurse.** Left by the /ship review of `annex-guards-2` (2026-12-07). `chair_paragraph_texts.chair_text` copies a paragraph with `ET.fromstring(ET.tostring(...))`, and the stdlib serializer recurses, as does a `copy.deepcopy` of an element; so a paragraph nested about 1,000 deep still raises `RecursionError` there, though `elem_text` no longer does. The deepest held element stands 11 levels down. Fix: once a held case appears, copy without serializing, or refuse the sitting with a clear message on a depth past a bound.
6. **The "(id None)" refusal is worded in two places.** `mark_annex_texts` raises "holds a speaker marker without a Redner-ID (id None)" from the new all-markers-lack-`<redner>` branch and, with the raw id, from the per-marker loop below it. Rewording one leaves the other behind. Wording only. Fix: one small message builder both raises call.

**Why:** 4 checks that the claims in DATA and docs hold on the real store; 1 to 3 are a misleading message and two latent inconsistencies; 5 is a latent crash and 6 wording drift.

**Effort:** S
**Priority:** P4
**Depends on:** None


### Census script of the Protokoll gap: hygiene

**What:** **Done (2026-11-27):** the docstring names the TSV columns and that `fehlend_zu_protokoll` can be negative; a value without a page prints empty, not 0; contribution kinds and table rows are counted apart; a Vorgangsposition's `anfangsseite` given as text is read as a number; the soft hyphen is written as an escape. On the replay of the 806 the old and the new script print the same bytes, equal to `per-sitting.tsv`, which was not regenerated. ~~Was: the docstring named neither the columns nor the negative case; a missing page printed as `0` (20/7, 20/97, 18/223, 19/161 print no pages); one Counter mixed kinds and table names; a textual `anfangsseite` would have stopped the run; the soft hyphen was literal.~~

**Why:** A later rerun could read an unknown as zero. No committed row is affected.

**Effort:** S
**Priority:** P4
**Depends on:** None

### A Personenseite without unprinted rows says nothing of an open cut sitting

**What:** A cut sitting is open when DIP has not indexed it, or lists Reden at the cut that it cannot place (`protocols.xml_cut_unplaced_reden` NULL or above 0). Since 2026-11-27 a Personenseite with unprinted rows names the open sittings of the person's Wahlperioden (`collect_abgeordnete`). A person with no unprinted row, whose only missing Rede is in such a sitting, sees nothing: the store keeps no speaker for an unplaced Rede, and nobody knows the speakers of an unindexed sitting. Two ways: the "open" sentence on every Personenseite of the Wahlperiode, or a store table of the unplaced speakers (schema change, and still nothing for unindexed sittings). ADR 0006 limits the sentence to pages with unprinted rows, so widening it is the owner's call (plan review of the reader edges, 2026-11-27). On the 2026-11-27 replay no sitting is open (33 cut, all indexed, 0 unplaced).

**Why:** While a sitting is open, such a person's Rede count can be too small with no word of it.

**Effort:** S
**Priority:** P3
**Depends on:** The owner's decision

### A deferred cut sitting held back by votes too is not named as deferred

**What:** `unacquirable_lines` names a deferred cut sitting (`replaced_cut_files`) only among the sittings in `withheld`. One with a vote gap besides, in `structural` or `vote_only` (a vote no TOP claims, or votes switched off), shows only that vote line, not that its changed hash waits `CUT_REFETCH_DAYS`. It is still fetched afterwards. Name the deferred sittings of those two lists as well, within `--protocol-wahlperiode`. Red team of the reader edges, 2026-11-27; no stored sitting is deferred.

**Why:** The operator cannot see that the run skipped a file DIP lists as changed.

**Effort:** S
**Priority:** P4
**Depends on:** None

### ~~The Puls sparkline spans cut weeks without naming them~~

**Done 2026-11-30** (branch `claude/puls-cut-weeks-fabf49`; no figure moves): each sparkline point carries its week's cut sittings and the Reden DIP lists after them (`render_html.week_sparkline_points`); a cut week's bar gets a dashed cap that tall on the same scale, or a dashed outline where the count is open (not indexed, or Reden the cut cannot place and none listed), and its `title` says what is missing. Under the sparkline one sentence names the cut sittings of every plotted week with the Reden missing „in diesem Verlauf“, and a legend for the marks drawn. On the reference store: 9 of the 12 plotted weeks, 394 Reden, all exact.

**The Debattenprofil question, answered: it loses Tagesordnungspunkte.** A cut report's `agenda_items` stop at the cut (ADR 0006): 21/108's last stored TOP, Zusatzpunkt 12, ends on page 13767C, the cut page. DIP's `api_records.vorgangspositionen` hold positions starting after the cut page that no stored TOP carries in 32 of the 33 cut sittings (21/108: 21 positions on 11 pages, 14 of them Gesetzgebung; 21/83: 33 on 21 pages; only 20/185 has none). `week_stats` counts `vorgangstyp_counts` from the stored TOPs, so the card undercounts a cut sitting's week and its deltas shift. Noted, not counted: the card now names the cut sittings of both whole weeks („Tagesordnungspunkte, die erst danach aufgerufen wurden, fehlen im Debattenprofil“, `build_site.week_cut_top_note`), with no count, since the store holds no TOP list after a cut and DIP's positions are not TOPs.

### The shown week's Wochenpuls figures lose a cut sitting's part unnamed

**What:** The Wochenpuls „Tagesordnungspunkte“ and „Reden“ figures of the shown week lose a cut sitting's part too (the stored TOPs and Reden stop at the cut, ADR 0006), but the page-head note names only „Redeanteil und Rangfolge dieser Woche“; the compared week is covered by „Vergleichswerten“. The sparkline and Debattenprofil sentences (2026-11-30) name their own figures and still leave the shown week's Tagesordnungspunkte figure unnamed. Name it in the page-head note or on the card (one sentence per figure, design review D4 of "The Puls sparkline spans cut weeks without naming them").

**Why:** KW 46/2026 holds 21/108, whose stored TOPs stop at Zusatzpunkt 12 while DIP lists 21 more positions; the figure reads as the whole week.

**Effort:** S
**Priority:** P3
**Depends on:** None

### The Puls sparkline's bars are readable only on hover

**What:** Every sparkline bar's week and count, and since 2026-11-30 a cut week's missing Reden, live only in a `title` attribute (`render_html.render_sparkline`), for all bars since before the cut marks. Keyboard and touch readers cannot map a bar to its week, and the cut sentence under it names only five of the nine cut sittings on the reference store („und 4 weitere“). DESIGN.md asks charts for `role="img"`, a label and a table (Accessibility), and says `title` reaches neither touch nor screen readers reliably (Components, the vote wall); until then the cut marks are visual only. Give the sparkline a label and a table of week, Reden and Reden laut DIP fehlend.

**Why:** A reader without a mouse cannot tell which week a dashed cap belongs to.

**Effort:** S
**Priority:** P3
**Depends on:** None

### „Wieder auf der Tagesordnung“ and the Wochenradar lose a cut sitting's later Vorgänge unnamed

**What:** `render_html.returning_vorgaenge` and the occurrence index behind the Wochenradar read `report["agenda_items"]` (`scripts/render_html.py` around lines 1717 and 1763), which stop at the cut for a cut Protokoll file (ADR 0006). A Vorgang called after the cut and returning that week is missing from the „Wieder auf der Tagesordnung“ card and the radar, and neither says so. Found by the `/gstack-ship` adversarial review of "The Puls sparkline spans cut weeks without naming them" (2026-11-30); it predates that branch and moves no figure there. Name the cut sittings on both, as `build_site.week_cut_top_note` does for the Debattenprofil, with no count (DIP's Vorgangspositionen after a cut are not Tagesordnungspunkte).

**Why:** KW 46/2026 holds 21/108, where DIP lists 21 positions after the cut; a Vorgang among them that returns that week does not appear on the card.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Two small leftovers in the Puls sparkline code

**What:** (1) `render_html.render_sparkline`'s docstring says a cut week's cap is drawn „on the same scale“, but the cap is clamped to `100 - height` when the bar sits at its 6% floor (pinned by `test_sparkline_points_carry_the_cut_and_scale_with_it`); no bar on the reference store is near the floor. Say "up to the track's top" there. (2) One blank line, not two, separates `sparkline_cut_legend` from `_parse_datum` in `scripts/render_html.py`. Both from the `/gstack-ship` review of 2026-11-30.

**Why:** The docstring should state what the code draws.

**Effort:** XS
**Priority:** P4
**Depends on:** None

### Coverage gate before the first data release

**What:** The reference store holds 806 sittings since 2026-11-21 (718 before T4, 801 after it on 2026-11-17, 803 with 18/62 and 18/90 on 2026-11-20); only 18/20 stays on the record. The 2026-11-21 online update (`--backfill-incomplete --protocol-wahlperiode 21 --sleep 2`, on main 08d1e72) added 21/107 to 21/109 and re-fetched 21/104 and 21/105, whose Reden, Beiträge and TOP counts did not change: Reden 61,308 → 61,559, Beiträge 45,669 → 45,928, votes 727 → 736 (the 9 entries the roll-call list held for 21/108 and 21/109), vote links 701 → 710, withheld Reden 102 → 102. The store before it is `.context/dip-pulse-site.pre-21-update`. Decision N1 (2026-11-07) replaces the whole-sitting rule of 2026-10-22: one refused unit no longer keeps out a sitting. Before the first release:
1. Keep each sitting and its TOPs, Drucksache links and votes. Withhold only refused `<rede>` units, flagged with a reason, text kept, outside all Reden counts. Record this in an ADR. **Built in coverage gate PR 2 (2026-11-13, ADR 0005, `docs/plans/coverage-gate-pr2.md`):** located refusals and reviewed entries are withheld into `withheld_units`/`withheld_turns`; speech rule 8, schema 12, export format 17.
2. Account for every unit: each `<rede>` id in a sitting's XML ends up stored, withheld with a reason, or excluded by a named rule such as §31. The build refuses a sitting that does not add up. This would have caught "Reden the parser drops without refusing". **Reconciliation done in v0.37.0.0 (2026-11-12, coverage gate PR 1):** every `<rede>` now ends stored, procedural or excluded by a named rule, or the sitting is refused; "withheld with a reason" arrives with PR 2.
3. Counts name the units they omit as well as the sittings. Coverage is published per year, by sittings and by units, and the withheld share by words per sitting, year and Fraktion (N9). **Built in PR 2:** DATA.md "Abdeckung nach Jahr und zurückgehaltene Reden" and the Daten page; the share is own words over own words of all Reden.
4. A written bar: a sitting stays out whole only with a named source defect, or a defect that cannot be narrowed to single units. 18/20, whose file holds sitting 21, stays out. Replace the bare "excluded" in `coverage-exclusions.json` with each sitting's real reason. **Built in PR 2:** reason codes `source_defect`, `not_narrowable`, `awaiting_rule`, `awaiting_acquisition` plus a sentence; the loader refuses a bare "excluded". The 86 reasons of the pre-T4 record are in `docs/plans/coverage-gate-pr2/coverage-exclusions.json`; it was copied into the reference store's `data/` on 2026-11-14. Since T4 (2026-11-17) the store's own `data/coverage-exclusions.json` is the current record, with 3 entries (18/20 `source_defect`, 18/62 and 18/90 `awaiting_rule`). Do not seed a store from the 86-entry file: it would keep the 83 restored sittings out again.
5. Parser rounds then shrink the withheld list, one owner-approved rule at a time.
6. Fetch the 85 sittings. Their votes, TOPs and links were never acquired (decision 0 of 2026-10-22). Fetch the XML first and scan it for shared ids and Reden outside a TOP. Check whether the bulk prefetch covers the rest; otherwise about 26 DIP requests per sitting, about 2,200 in all [estimated from A3]. **XML fetched and audited 2026-11-12** (`docs/plans/withholding-preflight/report.md`): re-audited 2026-11-13 after #147 and after the parser learned to read 19/36's Anlage 2 (a Zu-Protokoll continuation by Stamm-Fibich, TOP 5, printed under the title "Liste der entschuldigten Abgeordneten"; `docs/source-errors.md` E8): 71 of the 85 parse once single Reden are withheld, all refusals `located_nested_contribution` (107 markers; 90 Reden, 94,707 words; share per sitting median 1.69%, max 8.42%); 13 parse with no refusal (the N7, ADR 0004 and round 2 sittings below); 18/20 is rejected as expected. Between the two re-audits 19/36 refused as `rede_reconciliation` (70 / 89 Reden / 93,582 words / median 1.71%). The votes, TOPs and links are still to acquire. **Planned in `docs/plans/t4-acquire.md`** (owner accepted all nine decisions on 2026-11-15): 83 sittings back (82 of the 85 plus 21/106), about 600 to 800 DIP requests with the bulk caches, N8 on W1's XML before the fetch, T4 before vote-link PR C. **Done 2026-11-17** ([t4-acquire.md](docs/plans/t4-acquire.md), "Outcome"): 83 sittings restored, record 86 → 3 entries (18/20 `source_defect`, 18/62 and 18/90 `awaiting_rule`), 801 protocols, 102 withheld Reden in 74 sittings, votes 619 → 727. 982 DIP requests against the budget of 600 to 800, because of restarts (V4). The store gate passed at adfe50c (V5). ~~Left: the rule and two-sitting run for 18/62 and 18/90 (decision 4), and an online update for 21/107 to 21/109.~~ **Both done** (2026-11-20 and 2026-11-21, see "What" and the rule's bullet below).
7. Measure: votes against the roll-call list, date by date; TOPs restored; the abgeordnetenwatch match share of WP 18/19 Redner (re-run `scripts/measure_aw_match_share.py` on the step 6 output with the same scratch cache, then cite both receipts: the first is `docs/plans/a3-aw-match-share.json`); and a per-sitting comparison with CPP-BT by `rede_id`, surname and tokens. **Done 2026-11-18** ([t4-acquire.md](docs/plans/t4-acquire.md), "Outcome"; receipts in `docs/plans/t4-acquire/`): votes per restored sitting match their list candidates (108 = 101 + 7, 0 fetch errors), TOPs equal the XML in every sitting (8,189), E4 re-files 157 Stimmen in 87 roll-calls, all in its windows, and the figures moved are named old → new (M6) with the coverage tables for N9 (M7). The whole roll-call list (74 pages, 2026-11-18) is accounted for: 727 entries stored under their dates, 1 on 18/20, and 9 on 21/108 and 21/109 for the next update. The 63 vote-id gaps left are ids the list never shows. abgeordnetenwatch (M3): 941 / 949 WP 18/19 MdB found (0.9916, was 937 / 945), 32,361 / 32,908 Reden (0.9834, was 0.9827), the same 8 flags, 12 of 12 name links (Laumann new, read: right person). CPP-BT (M4): no id of ours missing, all 972 new difference rows in restored sittings and explained; the 77 procedural ids were added to `scripts/cpp_bt_known_differences.tsv`. M4 found 33 more speeches printed as `<name>` and counted nowhere ("ADR 0004 follow-ups").
   For `erste-reden` v3 (ADR 0005 "Facts"), also measure on the T4 store: how many withheld Reden carry a Redner-ID that `scripts/person_corrections.json` partitions (expected 0; each one drops every sharer from the debut count), and how many carry a Redner-ID that no `mps` row holds. The second binds no one, so if its speaker has stored Reden under a record without a Redner-ID, their next stored Rede posts as a debut. On the 2026-11-14 store, 8 persons with Reden have no record with a Redner-ID (11 Reden): 5 Länder or government guests, one MdB (Maika Friemann-Jennert), Peter Altmaier filed by name and party, and one record named `Unbekannt`. Look at each such withheld Rede before the gate passes. The gate's `every_withheld_rede_has_a_redner_id` check (PR B) must read true. **Answered by M5 of [t4-acquire.md](docs/plans/t4-acquire.md) (2026-11-18):** 0 withheld Reden carry a partitioned Redner-ID, 0 carry one no `mps` row holds, and the gate check reads true. The persons without a record with a Redner-ID went 8 → 9: Monika Heinold (18/180), whom #171's partition of `999990055` files under her DIP person. No withheld Rede carries her name or that id, so none can post a false debut.
8. Rebuild the store on current main and run the gate on it. **Replayed 2026-11-14:** the reference store `.context/site` went through one `--offline --repersist` on v0.41.0.0 (schema 11 → 12, speech rule 9): Reden 54,937 → 54,855, Personenseiten 1,658, 0 withheld units; the pre-replay copy is `.context/dip-pulse-site.pre-v0.41`. **Done 2026-11-17 with T4:** the store gate ran on the 801-sitting store at adfe50c (v0.46.6.0) and passed all 15 checks (`docs/plans/t4-acquire.md`, V5). A rebuild on a later main still needs a fresh gate run before the release. The first release must not go out while any exclusion still reads `awaiting_rule` or `awaiting_acquisition`: the bar allows only `source_defect` and `not_narrowable`. Enforced by PR B of `docs/plans/withheld-before-t4.md` (2026-11-14) in `publish_release.run_release`: `--publish` refuses while any exclusion reads another code, the first release included; dry runs stay allowed (owner decision D6, 2026-11-14).

**Found by PR 2's re-measure at its tip (2026-11-13), for T4 and ADR 0004:**
- ~~**19/36 needs an annex rule.**~~ **Done by #150 (2026-11-13):** the parser reads its Anlage 2 as the Zu-Protokoll continuation its heading names (`MISTITLED_ZU_PROTOKOLL`, `docs/source-errors.md` E8). Re-measured on PR 2 merged with #150: 19/36 parses once `ID193612200` is withheld (954 own and 171 nested words) and passes the persist role check.
- ~~**18/173 and 18/193 wait on ADR 0004 too.**~~ **Done by v0.40.0.0 (ADR 0004):** the reviewed list names their presidium `<rede>`s (`ID1817301900`, `ID1819300700`) and 18/215's; all three, and the seven, parse and pass the persist role check on W1's XML. `coverage-exclusions.json` records the ten as `awaiting_acquisition`.
- **So T4 can restore 82 of the 85 plus 21/106:** 68 that parse once withheld and persist, N7's four with their reviewed entries, and the ten ADR 0004 sittings (v0.40.0.0). 18/62 and 18/90 wait on a rule for a Vizepräsidentin's Nachfrage in the Fragestunde, and 18/20 stays out.
- **Rule for 18/62 and 18/90 built and approved by the owner 2026-11-20** (branch `claude/rule-18-62-18-90-e926a3`, ADR 0004 "Amendment 2026-11-20"; v0.46.33.0). The five presidium markers outside a `<rede>` are four Nachfragen by Petra Pau (three in 18/62, one in 18/90) and one chair turn by Johannes Singhammer in 18/62, printed as a speaker (`docs/source-errors.md` E11). `mark_presidium_markers_outside_reden` reads a Vizepräsident(in) printed with a Fraktion as the MdB's Frage, unless the last chair `<name>` names them: then the marker is Sitzungsleitung. No reviewed entry, because the list names units by `<rede>` id. All 803 cached files parsed with and without the rule: only 18/62 and 18/90 differ. Offline, with DIP stubbed empty: 18/62 11 Reden and 160 Beiträge, 18/90 13 and 120, 0 withheld, both pass the persist role check. No speech-rule bump, because no stored sitting changes (as with round 2's Vizepräsident rule). **Run 2026-11-20** on main 08d1e72: `--document-number 18/62 --document-number 18/90 --include-document-number 18/62 --include-document-number 18/90 --vote-scan-pages 200 --sleep 2` took both off the record (store 801 → 803 sittings; the store before it is `.context/dip-pulse-site.pre-18-62-90`). The store holds what the offline run predicted: 18/62 11 Reden and 160 Beiträge, 18/90 13 and 120, 0 withheld. Neither date has an entry on the roll-call list, and the votes stayed at 727.

**Found by PR 2's ship review (2026-11-13), latent until a withheld Rede is stored (T4 or 21/106):**
- ~~**P1, before T4: facts must treat a sitting with withheld Reden as partial.**~~ **Built in PR A of `docs/plans/withheld-before-t4.md` (2026-11-14):** a sitting with `withheld_rede_count > 0` is incomplete for speeches with the note "Sitzung X: N Reden zurückgehalten", an absent count is unknown, `erste-reden` v3 ranks withheld Reden beside stored ones, and the backfill leaves a sitting that only withheld Reden. Original finding: `facts.completeness_from_reports` (`scripts/facts.py:940`) counts a sitting's speeches as complete once its XML parsed. Before ADR 0005 a sitting with a refused Rede stayed out and the week's speech facts were withheld as `not_persisted`; after T4 they would publish on partial data with no gap note. For `erste-reden` it is a false statement: if a member's real debut Rede is withheld, their next stored Rede is posted as their first. Fix: read `validation_summary.withheld_rede_count > 0` as a partial speeches gap with a gap note ("Sitzung X: N Reden zurückgehalten"), and withhold `erste-reden` for anyone with a withheld Rede on or before their first stored one. Test-first; record the rule in ADR 0005.
- ~~**P3: the refusal for a report stale only by its reviewed digest names the wrong cause.**~~ **Built in PR B of `docs/plans/withheld-before-t4.md` (2026-11-14):** `stale_causes` names the speech rule, the reviewed list or both. Original finding: `require_parsed_reports` (`scripts/build_site.py`) says the report "predates the current speech-counting rule" when it was parsed under other reviewed-list entries and its XML is not cached. The fix (`--fetch-xml`, then `--offline --repersist`) is the same; say which of the two made it stale.
- ~~**P2, before the first release: the withheld cap trusts the manifest's own list**~~ **Built in PR B of `docs/plans/withheld-before-t4.md` (2026-11-14):** `release_changes.withheld_list` refuses a missing or malformed list (a previous one before format 17 may lack it), and `publish_release.withheld_export_problem` matches it against the exported `withheld_units` rows. Original finding: (Codex, twice, at PR 2's ship). `release_changes.withheld_changes` reads a missing or empty `withheld_reden` as "none withheld", and nothing reconciles the list with the exported `withheld_units` rows, so a format-17 manifest with the list removed passes the cap of two with no confirmation and no changelog lines. Our exporter always writes it, so only a hand-edited manifest reaches this. Fix: require the list in a current manifest (allow its absence only in a previous one before format 17) and check it against the export's withheld rows.
- ~~**P3: a report without `reviewed_digest` is taken as current.**~~ **Built in PR B of `docs/plans/withheld-before-t4.md` (2026-11-14):** an absent digest is stale; the demo fixture carries its parsed digest, pinned by a test. Original finding: `persist_report` writes the current list's digest when the key is absent, and `unparsed_reports` treats the absence as fresh (Codex). Every parse since rule 8 sets the key, so only hand-built reports reach this, among them the committed demo fixture `tests/fixtures/demo-report-21-84.json`. Fix: treat an absent digest as stale, and have `extract_demo_fixture.py` keep the parsed digest.
- ~~**P3: the store gate's "withheld also counted" check misses nested Beiträge**~~ **Built in PR B of `docs/plans/withheld-before-t4.md` (2026-11-14):** the check also flags a stored Beitrag whose `parent_rede_id` is the withheld Rede. Original finding: (Codex). `validate_store_gate.withheld_also_counted` compares equal `rede_id` only, so a counted `nested:R2:2` whose `parent_rede_id` is a withheld R2 passes. The parser's commit-on-finish never emits one; extend the query as a guard on that.
- ~~**P3: a missing `scripts/reviewed_units.json` reads as an empty list**~~ **Built in PR B of `docs/plans/withheld-before-t4.md` (2026-11-14):** `reviewed_units.load` refuses it. Original finding: (red team and the targeted gate reader). `reviewed_units.load` turns `FileNotFoundError` into no entries, so a deleted or renamed file silently releases the five reviewed Reden after the forced repersist. The file is checked in; refuse its absence.
- **P3: pass-1 diagnostics of a withheld Rede stay in `xml_turn_diagnostics`** (adversarial pass). A `merged_erwiderung`, `merged_rede` or procedural entry that targets a withheld Rede is kept; only `check_withhold_one.py` reads these, and nothing persists them. Fix (corrected 2026-11-14, `docs/plans/withheld-before-t4.md` B7): keep them, because ADR 0005 D7 records "partly merged into X, rest withheld" there; mark them `withheld` if they ever reach the store or a page. The only renderer reader, `reviewed_procedural`, looks for `(reviewed)` presidium evidence a withheld Rede cannot carry.
- ~~**P3: the reviewed digest is keyed by two spellings of the sitting**~~ **Built in PR B of `docs/plans/withheld-before-t4.md` (2026-11-14):** the online `build_report` refuses an XML whose `wahlperiode/sitzung-nr` differs from `dokumentnummer` (one helper, `xml_sitting_mismatch`, for the online parse, `--fetch-xml` and the re-parse), so both spellings are equal for every stored report; 718 of 718 are on the reference store. Original finding: (adversarial pass): the parse by the XML's `wahlperiode/sitzung-nr`, persist and the cache check by `dokumentnummer`. They agree for all five listed sittings; a padded `dokumentnummer` with a listed entry would read as stale on every run. Key both by one normalized number.

**Decided 2026-11-07, in `docs/plans/v1-scope-review.md`:**
- N7 A: 18/2, 18/29, 18/83 and 19/25 have known wrong units and no refusal, so step 1 alone does not reach them. They come back with a reviewed list of single units to withhold, each with a reason, in the same withheld state as step 1.
- N8 A: restored sittings get the same merge and attribution review as the 400 kept sittings, about human ~3 days / CC ~half a day [estimated]. Any wrong unit goes on that withheld list with a reason. The gate in step 8 does not pass until this review has.

Also listed with no refusal, and not part of N7: 18/178, 18/223, 18/245, 19/1, 19/9, 19/19 and 19/73 parse with their ADR 0004 kinds since that build and leave the list in step 6's fetch, after the N8 review; 18/1 parses too since its nested acceptance is read (6d); 18/62 and 18/90 stay out by the owner's round 2 decision.

**21/106 joined the list on 2026-11-12 (owner, during the fresh build).** The parser refuses `21/106 Zusatzpunkt 13: unresolved nested contribution at ID2110609100:4 marker 2`. In Bessin's (AfD) Rede, the chair asks whether she allows a Zwischenfrage from Edis (Die Linke). She says "Selbstverständlich" (marker 2), then answers a heckle from the Regierungsbank in a second turn before Edis is called, and only then does Edis ask. No rule covers a same-speaker turn between the grant and the question. This is a parser gap, not a source defect, so under step 4's bar 21/106 comes back as one withheld Rede (or with a rule) and leaves the list with `--include-document-number 21/106`. It is one of three sittings with XML after the old store's 21/103. The other two, 21/104 and 21/105, are in the fresh store; 21/107 to 21/109 had no XML on 2026-11-12. The list now holds 86.

The implementer must prove (answered by PR 1 and PR 2, v0.37.0.0 and v0.39.0.0: `docs/plans/coverage-gate-pr2.md`, `scripts/check_withhold_one.py`, ADR 0005; the classes that could not be narrowed are on the record as `awaiting_rule`, 18/62 and 18/90. Line numbers are from 2026-11-09: `split_nested_reden` is now `validate_dip_protocol.py:1045`, called at `:1718`, and the pass-1 merge rules sit near `:1830-1950`):
- withholding one unit leaves every other unit's id, sequence and text unchanged, although classification carries state across turns and TOPs;
- each refusal class has a home: Fragestunde markers have no rede id, Befragung turns raise a different error, "conflicting roles" is sitting-wide, and 18/90's defect is outside any `<rede>`. A class that cannot be narrowed stays out under the bar;
- step 2 also accounts for Fragestunde turns, which have no `rede_id`;
- step 2 inventories the raw XML before `split_nested_reden` (`validate_dip_protocol.py:943`, called at `:1396`), because that and two other functions edit the tree, and a source id in storage does not prove its split-off units survived;
- withholding has a written rule for split-off units and for text moved between units (`merged_rede`, `merged_erwiderung`, `resumed`, `merged_zwischenfrage`, `:1450-1562`).

**Settled by `/plan-eng-review` on 2026-11-09 (`docs/plans/v1-scope-review.md`, "Eng review: the withholding build", tasks W1-W8):**
- Two PRs: first the raw XML inventory and reconciliation, then withholding.
- First fetch only the XML of the 85 and audit it, before PR 2.
- Withheld units go in a separate `withheld_units` table.
- `speeches.sequence` becomes the source position.
- Only the refused part of a split Rede is withheld. Text that pass 1 moved out of it stays where it went.
- A weekly release goes out and lists newly withheld Reden, but stops above 2.
- The audit script is deleted in PR 2.

All ten choices were answered by the owner's adjudicator hook.

**N9, decided 2026-11-09:** no bar on sittings. Every sitting stays in, and each analysis on the site declares a minimum coverage, marking a period below it as thin. The owner sets the number after step 6's fetch measures the withheld share by words. **Number set by the owner on 2026-11-21: 98%.** An analysis marks a period as thin when less than 98% of the own words of its Reden, stored or withheld, are stored (a withheld share above 2%, the share ADR 0005 defines and DATA.md publishes), at the analysis's own grain (a month in a monthly series, a year in a yearly one), and also when the period holds an excluded sitting, whatever its share (today 18/20, 2014-03-13, so March 2014). An analysis may declare a higher minimum; 98% is the default. Measured 2026-11-21 on the 806-sitting store (`_withheld_coverage`, read-only): 102 withheld Reden, 80,109 of 41,840,330 own words (0.19%); WP 18 0.50%, WP 19 0.17%, WP 20 0.008%, WP 21 0.001%. Thin today by year: 2013 only (3.25%). By month, 4 of 144 are over 2% (2015-08 6.3%, 2013-11 3.6%, 2021-09 2.9%, 2013-12 2.7%), plus March 2014 for 18/20: 5 months. At 99% it would be 10 months, at 95% one. The `<name>` speakers (decision of 2026-11-21) are not in these shares; their build lowers WP 18's share (0.498% → 0.469% in the plan's prototype).

**N10, decided 2026-11-09:** a reviewed sample of vote links before the first release, in "Check that vote links are right".

Withholding works on the whole `<rede>`, as decided. After round 2's rules that means 90 Reden in 71 sittings (W1 run, 2026-11-12, and again after #147 and #150 on 2026-11-13; the blockers file lists 86 Reden, 87 counting ID1802102900 under both 18/20 and 18/21), and no refused marker is a Rede's first, so each withheld Rede includes an opening nobody questioned. The ADR says so. `scripts/audit_offline_turns.py` showed the idea; PR 2 builds it into the parser and retires the script (D10).

**Why:** The sittings left out hold links no single other dataset was found to combine: the store has 0 of its 556 votes on those dates. For those years the parts exist separately, ParlLawSpeech to 2021 and BTVote to WP 19. Long-term analysis needs those years too. Measured against CPP-BT on 2026-11-07, the sittings left out are longer than the rest, with median Reden 70 against 54 in WP 18 and 125 against 102.5 in WP 19. By words, we hold 69.0% of 2018, 73.0% of 2014 and 73.1% of 2015. A trend across those years compares unlike coverage, and the shortfall falls on the longest days.

**Context:** Refused markers after round 2's rules: 103 in 69 sittings, at most 4 per sitting (`docs/plans/a3-wp18-19-round2-blockers.tsv`). Fallback: release WP 20 and 21 first as a complete set, if the first of the proofs above fails or the per-unit change passes twice its estimate. Evidence: `docs/research/bundestag-corpora-landscape-2026-11.md`, `docs/plans/v1-scope-review.md` (N1, N7, N8).

**Effort:** L (the per-unit change alone: human ~3–4 weeks / CC ~3–5 days, estimated; first stated as ~2 weeks / ~1–2 days)
**Priority:** P1
**Depends on:** the correctness P1s of stage 1

### Withheld-Reden PRs A and B: deferred review findings (2026-11-15)

Found by the code review of PR A (127e1c2) and PR B (fc1676e) of `docs/plans/withheld-before-t4.md`. None moves a figure today; fix when the code is next touched.

- **A, console: the incomplete report's last line can be false.** `build_site.format_incomplete_report` prints "Fix: none available now; run an online update once DIP publishes the missing protocols" whenever `acquirable` is empty. After T4 a store whose only gaps are withheld-Reden sittings gets that line, though nothing awaits DIP: the line above it ("N sittings hold withheld Reden …") names the real remedy. The same false line predates PR A for a store whose only gaps are structural vote gaps. Fix: say which remedy applies (parser rule or reviewed list, then `--offline --repersist`; a better match rule; a larger `--vote-scan-pages`) and keep "online update" for the not-yet-published case.
- **A, console: the partial counter prints the reason code.** The same function lists "speeches: withheld_reden (N×)" under "in the store but not fully acquired" (a deliberate choice of PR A, so the count does not split per number). A sitting with withheld Reden and a votes gap, built with votes off, lands in `incomplete_sitting_protocols`'s `vote_only` list ("held back only by votes"), so main's `[backfill]` withheld line does not name it. Word both for a reader.
- ~~**A, latent: `facts.gap_note` renders "None Reden zurückgehalten"** for a gap with reason `withheld_reden` and no count (`gap.get("withheld_reden")` has no fallback). `completeness_from_reports` always sets the count with the reason, and `period_gaps` copies it, so no input reaches it today.~~ Done 2026-11-18: a gap with no count reads "Sitzung N: Reden zurückgehalten".
- **A, console: one sitting can be named on two lines.** In `format_incomplete_report`, a sitting that is structural for votes and also holds withheld Reden is named both on the vote-structural line and on the withheld line. Both statements are true and no figure moves; say once that it is on both, or name it only on the line of its first gap. Found by /ship's adversarial pass on PR A.
- **A, hygiene:** the comment of `test_a_sitting_held_back_only_by_withheld_reden_is_not_reacquired` (`tests/test_backfill.py`) still names `_structural_vote_gap`, renamed `_structural_gap` by PR A.
- **B, design: `every_withheld_rede_has_a_redner_id` has no pass path for a Rede the source prints with `<redner id="">`.** 4 of about 77,000 cached Reden do (19/2 `ID19205800` Altmaier, 18/46 `ID1804617400`, 18/76 `ID1807611000`, 18/104 `ID1810402200`); none is in the 85 sittings T4 acquires. If one is ever withheld, the gate fails until the owner decides how it binds (item 7 of the coverage gate entry already asks for a look at each).
- ~~**B, robustness: a missing `scripts/reviewed_units.json` is a traceback, not a clean stop, in two tools.**~~ **Done 2026-11-18 for `validate_store_gate.main` (exit 2), `measure_aw_match_share.main` (exit 2) and `build_demo_site.main` (exit 1):** each loads the list at startup and prints `ERROR [reviewed-units]`. **Still open:** `reparse_cached_xml`'s except list lacks `ReviewedUnitsError`, and the stale-report paths (`unparsed_reports`, `warn_unparsed_reports`, `require_parsed_reports`) still raise it as a traceback when called outside a build entry point (both in `build_site.py`, held by another branch). Original text: `validate_store_gate` (its `--persist-only` order-independence clones) and `measure_aw_match_share` never call `reviewed_units.load()` at startup, and `reparse_cached_xml`'s except list lacks `ReviewedUnitsError`. The gate still fails and the build's own entry points stop cleanly. /ship's adversarial pass on PR B found the same gap in `build_demo_site.build_demo_store` and in the stale-report paths (`unparsed_reports`, `warn_unparsed_reports`, `require_parsed_reports`), which reach `sitting_digest` through `stale_causes`: a missing list fails closed there too, but as a traceback. Fix: load the list at each tool's start.
- **B, latent: the offline re-parse still checks the sitting after the parse** (review of the 2026-11-18 online fix). `build_site.reparse_cached_xml` runs `parse_protocol_xml` (which applies the reviewed list for the XML's own number) before `reparse_report_xml` reaches `check_xml_belongs_to_report`; only the online `build_report` now compares the root first. A cached `data/xml` file whose root names another sitting and that a stale reviewed entry makes the parser refuse would end `--offline` with a `ReviewedUnitsError` traceback, not a "wrong sitting" `CachedReportError`; adding `ReviewedUnitsError` to the except list (the item above) would still print the generic "not the Plenarprotokoll XML" message. No input reaches it: all 801 cached XMLs of the reference store name their own sitting in the root (checked 2026-11-18), and a file is cached only after the online check or `fetch_missing_xml`'s root check. Fix: in `reparse_cached_xml`, parse the root and run `dip.xml_sitting_mismatch(document_number, dip.xml_root_sitting(root))` before `parse_protocol_xml`, raising `CachedReportError` with the mismatch; `fetch_missing_xml` can use `xml_root_sitting` in place of its hand-built header.
- **B, online sitting check: what the v0.46.28.0 ship review left open** (native adversarial reader, 2026-11-20; none moves a figure, all fail closed):
  1. **A right-sitting `ReviewedUnitsError` or `SprechrolleError` still escapes `build_report` as a traceback.** Both subclass `Exception`, not `ValueError`, so `build_report`'s `except (ET.ParseError, ValueError)` around `parse_protocol_xml` misses them and `build_dossiers_with_progress` re-raises. Predates the branch, which only moved the wrong-sitting case to a refusal. Fix: catch each apart with its own fix pointer (a stale reviewed entry: `scripts/reviewed_units.json`; an unmapped Sprechrolle: the role table).
  2. **A well-formed non-protocol page (an XHTML maintenance page served with HTTP 200) is refused as "it is the XML of /, not of 21/42".** `build_report` never checks `root.tag == "dbtplenarprotokoll"` as `fetch_missing_xml` does. Base printed the same line (the page parsed, then failed the sitting check), so this predates the branch. The refusal is `source_rejected`, which stops the build and points at `--exclude-document-number`, though the cause is a transient outage. Fix: check the root tag first and raise a not-source-rejected `DipError` (source unavailable) so the sitting is skipped, not excluded.
  3. **The missing-dokumentnummer refusal prints "the XML of /" when the root also lacks the attributes** (`xml_sitting_mismatch`). Wording only; no DIP record lacks the field.
  4. **Each sitting's XML is parsed twice online** (`ET.fromstring` for the root check, then again in `parse_protocol_xml`). A few MB per sitting, sequential build; let `parse_protocol_xml` take a root if it ever shows in a profile.
  5. **`measure_aw_match_share` prints an unknown-Fraktion refusal without its fix** (fix-check and red team, pass 2). The replay error now carries the spelling-list remedy in `CachedReportError.fix`, and the script's handler (`measure_aw_match_share.py`, `except (build.CachedReportError, ...)`) raises `UsageError(str(exc))`, which prints only the message. Nothing false prints and it exits 2; it already dropped the `fix` of `require_parsed_reports`' error. Fix: print `f"{exc}. {build.cached_report_fix(exc)}"` for a `CachedReportError`.
  6. **`validate_store_gate --persist-only` lets a `CachedReportError` escape as a traceback** into the child log (it catches only `CachedRosterError`), so an unknown spelling shows without its fix. The traceback predates v0.46.28.0; the gate fails closed. Fix: catch `site.CachedReportError`, print `ERROR [gate]: {exc}. {site.cached_report_fix(exc)}` and exit 2.
  7. **Wording:** the `--repersist` refusal for an error with its own `fix` ends "<fix>. Docs: …" without the "then re-run" the default branch prints.
- **B, docs gaps (found by /ship's docs audit on PR B):** README has no troubleshooting row for "scripts/reviewed_units.json is missing", which now stops every run. CONTRIBUTING and the German README release paragraph do not say that `--publish` refuses while an exclusion awaits acquisition or a rule (ADR 0005 and `docs/project-documentation.md` do). `docs/project-documentation.md`'s `validate_store_gate.py` entry does not list the two withheld-Rede checks, and ADR 0005 names only the Redner-ID one.
- **B, latent: `withheld_export_problem` would merge a duplicate exported row.** It keys the exported `withheld_units` rows by (sitting, Rede-ID), so two identical rows would read as one, while the manifest list refuses a duplicate. No store can export one: `withheld_units` has `UNIQUE(protocol_id, rede_id)` (`persist_store.py:378`). Count the rows if the export ever stops coming from the store.
- **B, wording:** `stale_clauses` reads "1 predate …" / "1 were parsed …", and a report stale for both causes is counted in both clauses, so they can sum past the header's count. Three older texts still name only the licence as a `--publish` refusal: the `--publish` help in `publish_release.parse_args`, the header comment of `scripts/publish_release.sh`, and the dated status note in `docs/designs/daten-page.md` (about line 335).

### Fact citations by id: deferred review findings (2026-11-18)

Found by the review of `todo/facts-citations`. None moves a figure or a page; fix when the code is next touched.

- **Stale docstrings in `scripts/facts.py`.** `_speech_receipt` says a synthetic-id speech is cited by "the page anchor (document_number, page, page_quadrant) (D14)", and `receipts()` says every receipt cites a stable key, never a store row id. Citations now resolve by `source_entity_id` (`speeches.id` for a synthetic Rede, `agenda_items.id` for an agenda item or proceeding); `page` and `page_quadrant` stay on the receipt for display only. The ids are content-derived TEXT keys and the facts tables are recomputed each build, so reword both to say that.
- **`docs/stable-ids.md`, `fact_sources.source_entity_id` row** lists "speech/document/vote/protocol key" and leaves out the agenda item. Agenda-item and proceeding receipts carry `agenda_items.id`, which citations now depend on. Add it.
- **Test hygiene, `tests/test_fact_citations.py`.** The six new tests lack the `# Value: protects=...; fails_when=...; why_new=...; seam=...` annotation their neighbours carry. In `test_a_receipt_without_an_id_does_not_resolve` the agenda-item and proceeding asserts are equivalent mutants: removing the `if agenda_item_id is None: return None` guards still returns None, because `ai.id = NULL` matches nothing. Drop those two asserts or say the guards are a shortcut.
- **`facts.period_gaps` still writes a missing withheld count as the string "None"** (red team, v0.46.31.0 ship). `gap["withheld_reden"] = str(state.get("withheld_reden"))` turns `None` into `"None"`, which passes `gap_note`'s new `None`/`""` guard, so a gap built through `period_gaps` with no count would still print "Sitzung N: None Reden zurückgehalten". No input reaches it: `completeness_from_reports` sets the `withheld_reden` reason only together with an int count. Fix: set the key only when the count is not None, and test `period_gaps` and `gap_note` together.
- **A receipt without a `source_entity_id` can no longer resolve** (native adversarial, v0.46.31.0 ship). `_source_values` stores a `stable_key("source-reference", …)` hash in its place, which matches no `speeches.id` or `agenda_items.id`, so the citation returns None and the card is left out. Every receipt writer (`_receipt`, the document receipt) sets a row id today, so no input reaches it. If a writer ever omits the id, refuse the receipt at write time instead of hashing.
- **The proceeding assert in `test_an_id_from_another_protocol_does_not_resolve` may be vacuous** (coverage rating, v0.46.31.0 ship): if the 21/1 fixture item has no `_single_vorgang` row, the `JOIN` returns None whatever the document check does. Seed a Vorgang for that item, or assert the same id resolves under its own sitting first.

### Refuse a release while a v1 sitting is neither stored nor excluded

**Done 2026-11-17 (branch `claude/release-script-batch-45ef0a`, owner decision 6 of `docs/plans/t4-acquire.md`):** `publish_release.unreleased_sittings_problem` reads the DIP catalog the build leaves next to the exports directory (`plenarprotokoll-catalog.json`, or `--catalog`). `--publish` refuses, naming them, while a sitting from WP 18 on that the catalog lists with an XML URL is neither in the export's `protocols` table nor on `coverage.excluded`; the dry run says the same and still builds. A sitting DIP lists without XML (`incomplete_sitting_protocols`' `waiting`) is not refused. Every run refuses a catalog it cannot read or that is not `"authoritative": true`, and `--publish` refuses a catalog that lacks a stored v1 sitting (older than the export). On the reference export of 2026-11-16 it names one sitting, 21/107 (dated 2026-11-11: XML listed, not stored, not excluded). Tests: `MissingSittingTests` in `tests/test_publish_release.py`. Not done: having `--include-document-number` drop from the record only the sittings the run stored (the refusal now catches what it leaves). Limit (adversarial review, 2026-11-17): the check trusts the catalog the build left; nothing binds that file to the export, so a catalog older than DIP's current list cannot show sittings DIP listed since, and a leftover file from an earlier build passes as long as it lists every stored sitting. Record the catalog's `fetched_at` (or hash) in the manifest at export and compare it at release; that is an export-format change, so it waits for the next format bump.

### A dry run prints a gh command that skips every --publish gate

**What:** a dry run of `scripts/publish_release.py` prints the raw `gh release create …` command (`run_release`, the "The command --publish would run" lines). Copying it and running it by hand skips the exclusion bar, the catalog check, the vote-link review and the `--previous-manifest` comparison with the published `datenstand.json`, all of which only `--publish` enforces.

**Fix:** print `scripts/publish_release.sh … --publish` as the step to run, and show the gh command only as information.

**Context:** found by Codex in the plan review of Text-free withholding (m) (2026-11-30).

**Effort:** S.
**Priority:** P3.
**Depends on:** none.

### N8 findings that are not N8 entries (2026-11-15)

From the N8 review of the 82 restored sittings ([n8-review.md](docs/plans/t4-acquire/n8-review.md); rows in `n8-review.tsv` by `class`). The 10 wrong units N8 found are withheld by the entries of #165 (v0.46.1.0). The two sitting-level defects, 18/158's 37 § 31 declarations printed in the Sitzungsverlauf and 19/13's Befragung under the broken heading "Befr agung", are read by the parser rules of #166 (v0.46.2.0). What follows applies to all 801 sittings:

- **Beiträge stored as Reden** (`storewide_beitrag_as_rede`, 33 in the 82): Kurzinterventionen and Erwiderungen announced in wording `classify_reden` does not read ("hat die Möglichkeit, zu reagieren", "zu einer Erwiderung", a bare name), Erklärungen nach § 30 and § 32 printed as a `<rede>`, and one procedural exchange (19/192 Thomae). This is ADR 0002's precision-first detector. In the 718 stored sittings, 0.6 % (WP 18) and 0.9 % (WP 19) of stored Reden are under 2,500 characters and open without a salutation, against about 1 % in the 82. Measure the class in all 801 sittings, decide a rule with the owner, and replay it with old and new figures. Kurzintervention and Erwiderung counts are checked against DIP's `aktivitaetsart`, which helps: ADR 0002 measured 636 against DIP's 682.
- **Reden zu Protokoll printed inside a TOP** (`storewide_zu_protokoll_in_top`): 18/60 TOPs 17 and 18 and the kept 18/39, 18/46 and 18/54 print the TOP's Reden zu Protokoll as `<rede>`s, which are stored as Reden. The decision of 2026-09-30 types written submissions as `zu_protokoll`. Check whether that decision covers these, and count them.
- **A presidium member's Zwischenfrage read as the chair** (`presidium_member_as_mdb`): 18/113 `ID1811302500`. Pau, printed with her Vizepräsidentin role, asks Castellucci a question, and the turn is ruled `procedural`. Widen D4's rule for 18/62 and 18/90 (`docs/plans/t4-acquire.md`, step 5) to cover it. The rule as built (2026-11-20, ADR 0004 amendment) reads markers outside a `<rede>` only and does not cover this one: inside a `<rede>` WP 18/19 prints the chair as a presidium marker too, so the last chair `<name>` does not say who presides there.
- **Latent edges of the Fragestunde presidium rule** (`mark_presidium_markers_outside_reden`, found by the ship review of v0.46.33.0 on 2026-11-20; no cached XML of the 803 files reaches any of them, so nothing was fixed):
  1. `fragestunde_turns` trusts a `sitzungsleitung="1"` attribute that is already in the source XML. A source marker carrying it would lose its turn, and the role check would pass. `presidium_marker` trusts the attribute the same way inside a `<rede>`. Fix: clear the attribute on every `<redner>` before the marking passes.
  2. A marker without a `<vorname>` is matched against the chair by surname alone. Fix: require both name parts before a marker is read as the chair.
  3. The presidium `<rolle>` is removed before `effective_role` compares it with a role printed in the label, so a marker with a Vizepräsident role, a Fraktion and a printed government role would no longer refuse as "conflicting roles". Fix: leave the role when the label prints one.
  4. The chair is the last `<name>` without a `<nachname>`, matched as a suffix and without Unicode normalisation. Twelve cached `<name>` texts are not shaped "Titel Vorname Nachname:" (19/214 "Vizepräsidentin Claudia Roth:.", 19/167 "Vizepräsidentin Petra Pau: –", the stage direction in 20/25, a party fragment in 19/69). One of them right before a chairing Vizepräsident(in) marker would read the chair as an asking MdB.
  5. The role is removed at a marker under any Tagesordnungspunkt, not only in a Fragestunde. Nothing reads such a marker elsewhere today.
  6. `docs/data-methods.md` does not say that the chair is read from `<name>` elements only; ADR 0004 does.
- **45 withheld Reden whose refused turn is admissible** (`withheld_admissible`): ordinary granted Zwischenfragen ("Gerne", "Ja, bitte") and announced Kurzinterventionen whose grant wording the rules do not read. They cost coverage, not correctness. The rule rounds of "WP 18/19: nested Erwiderung, Erklärung and Geschäftsordnung turns" can take them as test cases.
- **A floor form `split_nested_reden` misses:** "Als Nächstes für <Fraktion> die Kollegin <Name>" (19/18, Dröge). N8 withholds that Rede by entry. A `NESTED_REDE_FLOOR` form for "Als Nächste(s)" would keep Ernst's and Dröge's Reden instead, but it applies to every sitting, so it needs a replay.

**Priority:** P2. The Beiträge stored as Reden and the Reden zu Protokoll inside a TOP are decided (2026-11-23, "Owner decisions of 2026-11-23", 1 and 3) and come before the release.
**Depends on:** T4 (it measures all 801 sittings).

### Keep the raw vote pages and DIP sitting records (check thoroughly first)

**Status: idea, not specced. Do not build it until the checks below are done and the owner has seen their result.**

**What:** Every online fetch keeps its raw response in the store's private directory, the way the Plenarprotokoll XML is kept in `data/xml/` since A1:
1. The bundestag.de roll-call (namentliche Abstimmung) pages, as fetched.
2. The per-sitting DIP Plenarprotokoll record each report is built from. The person, Vorgang and Drucksache caches already keep DIP's answers, so this part matters less.

`--offline --repersist` would then re-read the raw pages as it re-reads the XML today, and refuse a vote whose raw page is missing.

**Why:** Today the official result, its scope and the page's own Fraktion counts exist only inside the cached report JSON, already parsed. A fix to the vote-page parser cannot be applied offline, and a figure that moves cannot be explained afterwards. Found on 2026-11-12: on the fresh reference store `result_scope = application` is 34, where 24 was recorded. The scope is read at fetch time and the old store is gone, so which 10 are new, and why, cannot be told (E4 verification, `docs/plans/e4-repersist.md` "Outcome").

**Check thoroughly before implementing:**
- **Redistribution:** whether the raw pages may be kept and published. Until "Settle the roll-call source for redistribution" is answered, they stay in `.OUTPUT.private/`, never in the published tree.
- **Disk:** measure the size of the 619 vote pages and the DIP records. Not measured; expected small next to the 5.5 GB store directory.
- **Requests:** what re-fetching all 619 vote pages once costs, so existing sittings get their raw page too. Without it they only get one on their next online fetch. A re-fetch cannot settle the 34 vs 24: the fresh build already fetched every page and the old store is gone. It gives a kept baseline from which a later change can be told.
- **Coverage:** which values in a report come only from a fetch (official result, scope, page counts, anything else), measured from the code, not assumed.
- **Parser:** whether the vote-page parser can re-read a stored page without its fetch context (URL, date, the TOP it was matched to).
- **Refusal:** how a re-persist treats a vote with no raw page, and how a store moves from today's reports to raw pages without a mixed state.
- **Change detection:** whether bundestag.de pages change after publication, and how a changed page is detected and recorded.

**Context:** Raised 2026-11-13 after the fresh store build. The XML precedent: `data/xml/`, README §"Re-persist the cached reports". Related: "Persist or prove the vote outcome and Abweichler count", "Check that vote links are right", "Settle the roll-call source for redistribution".

**Effort:** unknown until the checks are done; roughly one PR for the vote pages and a smaller one for the DIP records [estimated]
**Priority:** P3. The owner decided on 2026-11-23 that this waits until after the first data release.
**Depends on:** the checks above; the redistribution answer for anything published

### Shared Redner-IDs: what the fix leaves open

**What:** The fix of 2026-11-07 (`docs/stable-ids.md`, `docs/source-errors.md` E7; figures in `docs/plans/shared-redner-ids-old-new.tsv`) leaves these:
1. **Dr. Carsten Sieling keeps two pages:** the MdB record `xml:11004157` (7 Reden, 62 Stimmen) and the empty DIP row `dip:1886` (MdBR, Bremen). This predates the fix: a DIP row with no party joins no name+party bucket. A reviewed merge names person keys, which are reissued in a fresh build, so it needs a stable way to name them.
2. ~~**Not scanned: 21/106.**~~ **Done 2026-11-17:** v0.46.6.0 scanned the 719 stored sittings and the 83 T4 sittings' XML and gave `11004105`, `11002190` and `999990055` entries. 21/106 was fetched by T4's last run, whose `reconcile` name check passed (exit 0), so it prints no shared id without an entry.
3. **`999990109` and `11003609` have no entry,** because their second person sits in an annex and a speaker list that are not stored. The Reden fix of 2026-11-07 did not store Tim Ostermann's annex unit of 19/234; if a later rule does, the build refuses until `999990109` has an entry.
4. **The name check does not catch two people who share a word,** such as a given name: a surname change looks the same.
5. **C5 (Föhr/Mende) was not checked against the PDF.** Its six reviewed occurrences and its partition are unchanged, 0 of its units moved.
6. ~~Done 2026-11-17~~ (see Completed, "Shared Redner-IDs: loader checks, role words, one record load", and "Roster and replay-profile edges": `test_a_reparse_copies_no_profile_across_a_shared_id` and `ReparseProfileTests` both drive `reparse_cached_xml`).
7. ~~Done 2026-11-17~~ (see Completed, "Shared Redner-IDs: loader checks, role words, one record load").
8. **`_on_shared_id` knows only `xml:` keys.** An old record keyed `aw:` (a trusted lookup under the shared id) or `profile:` that holds a shared id keeps a dip-only rebind, so a replay differs from a fresh build. None exists in the A3 store. Decide on the record's evidence instead of its key prefix.
9. ~~Done 2026-11-17~~ (see Completed, "Shared Redner-IDs: loader checks, role words, one record load").
10. ~~Done 2026-11-17~~ (see Completed, "Shared Redner-IDs: loader checks, role words, one record load").
11. **`render_html` corrects only `xml_speakers`;** the `xml_speakers_first` fallback of a legacy truncated item still links the raw shared-id speaker. No cached item hits it today.
12. ~~Done in part, v0.46.10.0~~: office words are dropped from the name check (see Completed, "Shared Redner-IDs: loader checks, role words, one record load"). The rest of the printed office phrase still counts: "Redner-ID name check: what the v0.46.10.0 ship review left open", item 1.
13. **Profile coverage metadata counts raw profiles** (`build_site.py`, the ready/partial counts), including the trusted ones `corrected_speaker` drops for shared ids: off by a few speakers.
14. ~~Done 2026-11-17~~ (see Completed, "Shared Redner-IDs: loader checks, role words, one record load").
15. ~~Done 2026-11-17~~ (see Completed, "Shared Redner-IDs: loader checks, role words, one record load").
16. **The name check compares names within one record only.** Two records that share a Redner-ID (an `aw:` and an `xml:` record) and hold one name each pass it, and pass 1 of `match_rows` then joins them on the Redner-ID. A cross-record check over the A3 store's 784 multi-record Redner-ID groups found no clash today. Compare names across each pass-1 component.
17. ~~**A name-matched profile of a partition's profile owner can reach another owner.**~~ **Done (2026-11-17):** `registry.redner_id_profile_reaches` replaces `profile_follows_redner_id`; see Completed.
18. **An `xml:` own id is checked for shape, not for canonical form** (left from item 15, which covers `dip:` own ids only): `xml:011004157` passes `OWN_ID_RE`, but Redner-IDs are compared as printed strings, so the occurrence would bind a record no speaker line names. No entry does this today. Decide the canonical form of a Redner-ID (`derive.first_redner_id` keeps leading zeros) before refusing one.
19. **`attach_speaker_profiles`' same-identity branch ignores the partition.** Within one agenda item a re-parsed speaker takes the profile a cached speaker of the same `(xml_redner_id, first_name, last_name)` carried, before the Redner-ID fallback and its owner check. Two owners of a shared id printed with the same garbled name fields in one item (the 11005304 double name "Dirk-UlrichAlexander Mende Föhr") would share a profile. Each garbled occurrence sits in a different sitting today, so no item has two. Key the branch by occurrence (`rede_id`) or apply `redner_id_profile_reaches` there too. Found by the roster-profile-build TODO run, 2026-11-17.
20. ~~**The profile check reads the raw `rede_id`.**~~ **Done (2026-11-18):** `profile_rede_id` passes the id persist keys the occurrence by; see Completed, "Profile check rede id and Redner-ID name check edges".
21. ~~**`profile_rede_id` keys an `xml_speakers_first` entry by its list position, not its sequence.**~~ **Done (v0.46.29.0, 2026-11-20):** it takes the sequence of the `xml_speakers` entry at the same position; see Completed.
22. ~~**No test pins `profile_rede_id`'s Beitrag branch.**~~ **Done (v0.46.29.0, 2026-11-20):** `ReparseProfileTests` asserts a Beitrag with no rede id is looked up by None; see Completed.

**Why:** None of them is a wrong unit in the store today. Items 6–16 come from the pre-landing and adversarial reviews of 2026-11-09; item 17 from the /ship review of v0.46.6.0.

**Effort:** S each
**Priority:** P3
**Depends on:** None

### Redner-ID name check: what the v0.46.10.0 ship review left open

**What:** v0.46.10.0 drops office words from `person_registry._name_words` ("Shared Redner-IDs: what the fix leaves open", item 12). Its /ship review left these. No current input reaches any of them: on the 801-sitting replay the check refuses nothing and no figure moves, none of the 9,648 printed and roster names it reads reduces to no words, and no MdB-Stammdaten name word reads as an office.
1. **The rest of the office phrase still counts as a shared word.** Printed names carry the whole phrase ("Parl. Staatssekr., Bundesministerium für Umwelt, …", "Stellv. MdBR (Minister für …), Bayern"), so "bundesministerium", "für", "des", the ministry's subject and the Land stay. Two officials of one ministry or Land under one Redner-ID pass the check. Today no record with a Redner-ID holds such a name: the XML's name fields carry at most the office word. Drop the words after an office marker, or compare only the given name and surname fields.
2. ~~**A name that is only an office word empties and is skipped (fail-open).**~~ **Done (2026-11-18):** see Completed, "Profile check rede id and Redner-ID name check edges".
3. ~~**A surname that ends like an office refuses one person (fail-closed).**~~ **Done (v0.46.29.0):** same Completed line. Two names that share only an office-like word are one person when both are a given name plus that word, unbracketed, and the given names agree (one is the other or its one-letter initial): "Karl Bürgermeister"/"K. Bürgermeister" link, "Sieling Bürgermeister"/"Bovenschulte Bürgermeister" and "Anna Innenministerin"/"Bea Innenministerin" stop the build.
4. ~~**Compound offices outside the endings list.**~~ **Done (2026-11-18):** same Completed line. `bundeskanzler(in)` stays a whole word; an ending "kanzler" would read the surname Kanzler as an office.
5. **`test_reconcile_loads_the_records_once_before_the_guesses` asserts a call count** (`_load_rows` called twice), not that the name check reads the live rows the merges read. Replace it with a reconcile-level refusal test, or keep it as a performance guard and say so.
6. **`scripts/measure_aw_match_share.py` shares the private `_name_words`,** so its precision check now drops offices and strips brackets too, while `derive.person_name_key` and `_vote_member_name_parts` do not ("Architecture review 2026-11-15" names the divergence). A rerun of the A3 item 1.5 measurement can move by a label whose name word was bracketed.
7. **The duplicate own-id refusal compares exact strings:** one person given `xml:<id>` in one partition and `dip:<id>` in another forms two reviewed records. No entry does this.
8. **An office-only name beside the same office used as a surname refuses one person (fail-closed).** "Bürgermeister" and "Karl Bürgermeister" under one Redner-ID share no word ({bürgermeister} and {karl}), and `_same_office_surname` needs both names in the given-name-plus-office shape, so the build stops. Before v0.46.29.0 the pair linked; the bare office could equally be the office holder Sieling, so linking it is a guess. No stored name has this pair. Found by the v0.46.29.0 /ship review (red team, fix-check).
9. **A longer spelling of one given name with an office-like surname refuses one person (fail-closed).** "Karl Bürgermeister" and "Karl-Heinz Bürgermeister" (or "K.-H. Bürgermeister") share no word, and `_same_office_surname` accepts only an equal given name or a one-letter initial, so the build stops; "K. Bürgermeister" and "Karl-Heinz Bürgermeister" link. Compare the first part of a hyphenated given name if it ever occurs. No stored name has this pair. Found by the v0.46.29.0 /ship review (fix-check, red team).

**Why:** The check guards every future sitting against filing two people as one person. Items 1 and 2 are ways it lets two people through.

**Effort:** S each
**Priority:** P3
**Depends on:** None

### Check that vote links are right

**What:** A namentliche Abstimmung links to a Tagesordnungspunkt of its own Sitzung in one of two ways. Since PR B of `docs/plans/vote-links-and-figures.md` (branch `claude/vote-link-attribution`, built 2026-11-14) one function, `scripts/vote_links.py`, applies the rule online (`enrich_with_api`), on replay (`reparse_cached_xml`, with and without XML) and after carry-forward, and persist refuses a report that disagrees with it:
- **Shared Drucksache.** The vote's Drucksachen overlap the Tagesordnungspunkt's: those its XML prints under it plus those DIP links to its Vorgangspositionen, `mitberaten` Vorgänge included. A vote can link to several Tagesordnungspunkte this way.
- **Unique title.** A vote whose Drucksachen overlap no Tagesordnungspunkt of the Sitzung is matched by `vote_links.title_matches` against each Tagesordnungspunkt's heading and linked Vorgang titles. It is linked only when exactly one Tagesordnungspunkt matches. The match is fuzzy: a substring in either direction, or at least 65% of the vote title's words longer than four letters.

`agenda_item_votes.basis` records the step: 180 `drucksache_xml`, 510 `drucksache_vorgang`, 20 `title` of the 710 links on the 806-sitting reference store (801 sittings, after T4: 174, 507, 20 of 701; 718 sittings, before T4: 174, 401, 15 of 590).

Until 2026-11-15 this entry cited `match_roll_call_votes` (3355) as the rule. That helper did not ship: it had no production caller since v0.10.0.0 and no title fallback (see "One module for the link between a namentliche Abstimmung and its Tagesordnungspunkt"). PR B deletes it.

No test or gate yet checks that a link is right. Decision N10 (2026-11-09), sized in the plan (owner decision 4, 2026-11-14, which includes all title links). **The sheet is written and waits for the review (2026-11-20):** `docs/plans/vote-links-review.tsv`, with the reviewer's notes in `docs/plans/vote-links-review-summary.md`. **Regenerated 2026-11-21 on the 806-sitting store: 408 links in 201 units.** The 399 rows written on the 801-sitting store are unchanged; all 9 links of 21/108 and 21/109 are added with `batch = nov21` (5 in S2: TOP 5 of 21/108 with 2 votes and TOP 26 of 21/109 with 3; 4 plain links in S4, all of that batch's plain links because it holds fewer than 10). `scripts/vote_link_review.py` takes several `--batch-protocols` for this, so a later batch changes no earlier draw. 18/62, 18/90 and 21/107 have no vote. Counts on the 718 sittings → on all 801; the 70 rows of the restored sittings carry `batch = t4`:
- S1: all votes linked to more than one TOP, 13 (47 links) → 17 (61 links). Ten of the 13 are Haushalt votes; six link to 4 to 7 Haushalt TOPs (votes 894, 898, 960, 961, 979, 980). New with T4: 280 in 18/42 (2 TOPs) and 562, 563, 564 in 19/68 (4 TOPs each);
- S2: all TOPs with more than one vote, 84 (238 links) → 105 (292 links);
- S3: all title links, 15 → 20: votes 317, 369, 374, 432, 495, 514, 535, 595, 638, 703, 704, 758, 759, 805 and 863, and with T4 251, 279, 388, 390 and 732. Four of the 15 (514, 535, 638, 863) carry no Drucksache at all, so for those the title is the only evidence there can be;
- S4: random plain links, 50 (34 Vorgang-only, 16 printed) → 60: the same 50, plus 10 of the 51 plain links of the restored sittings (16%, at least 10; all Vorgang-only). Seed 20261114, recorded in the sheet. `--batch-protocols` keeps the restored sittings out of the first draw, so it picks the 50 it picked on the 718-sitting store.

Rows 329 → 399 → 408 (2026-11-21), units 155 → 195 → 201. 27 links are in S1 and S2 (14 before T4), 7 title links are in S2. The counts in the list above are those of the 801 sittings; with the `nov21` batch S2 is 107 TOPs (297 links) and S4 is 64.

**Review passes 1 and 2 done and their disagreements decided (2026-11-21), offline; PR C is next.** The sheet carries the verdicts for all 408 rows; pass 2 is in `docs/plans/vote-links-review-pass2.tsv`; the outcome is at the end of `docs/plans/vote-links-review-summary.md`. Results:
- 356 right and 52 wrong, every wrong row from a pattern (`rule`): A umbrella Drucksache 43 (16 votes), B 2, C 2, D (vote taken in a separate Zusatzpunkt section, new) 5.
- 0 one-off drops, 0 flags, 0 unsure.
- S4, the random stratum: 0 errors in 64, so the unreviewed plain links are wrong at under 4.6% (95%).
- Pass 2 agreed on 116 of 119 rows. The owner decided the three disagreements on 2026-11-21: votes 703 and 704 in 19/197 right, vote 317 in 18/69 wrong, pattern A (reached by the title path). An independent third reader's check supports both.
- No online look is needed (0 requests).

PR C has to add the missing right links for 317, 375, 557 and the five D votes, not only drop the wrong ones.

**PR C is planned (2026-11-21): [`docs/plans/vote-pr-c.md`](docs/plans/vote-pr-c.md).** Six rule steps fix all four patterns, measured offline on the 806 cached reports: 710 → 676 links, all 52 reviewed wrong links gone, all 356 right ones kept, 0 votes on two or more TOPs (17 today), 70 → 60 votes without a TOP. It also drops 2 wrong links outside the sample (548, 604, pattern D) and links 10 Einzelplan votes that have no TOP today. A file of 428 reviewed entries backs a CI oracle, a store-gate check and a release gate on every contested vote. The plan takes deferred items 1, 3, 4, 8 (first test), 14 (a), 15 and the leading-zero comparison. Two PRs: C1 (rule, record, gates; figures move) and C2 (one-off drops and flags). **Owner decisions of 2026-11-21 ("Yes, accept both"):** the release gate checks every contested vote, not only votes still linked to two or more TOPs (this amends decision 6), and C2 is built right after C1, before the first `--publish`.

**PR C1 built (2026-11-21, branch `claude/vote-pr-c-24221e`, not merged):** the six rule steps in `scripts/vote_links.py` (`top_links` returns the TOPs and the deciding step), the parse field `called_drucksachen`, `scripts/reviewed_vote_links.json` with 428 entries and its loader, the CI oracle (`tests/test_vote_link_oracle.py` over `tests/fixtures/vote_links/reviewed-sittings.json.gz`), the store-gate check, the release gate on every contested vote, schema 15 and export format 21. The replay moves the figures the plan predicts; its deviations are in the plan, "Deviations in the build". Left for **PR C2**: `drop` and `flag` acting in `vote_links.links` (the loader refuses both until then), persist filling `agenda_item_votes.review_note` and `vote_link_reviews` (both created empty in C1), and the vote panel's two lines of decision 2.

**PR C2 built (2026-11-22, branch `claude/vote-pr-c2-18ee0a`, not merged):** `drop` and `flag` entries act through `vote_links.links` (`reviewed_vote_links.apply`), online and on every replay; a stale one stops the run. Persist fills `agenda_item_votes.review_note` and `vote_link_reviews`; the vote panel names each drop and flag; the store gate and the release check both kinds. The shipped file holds none, and the replay of the 806-sitting store moves no figure.

Measured on the A3 store, 2026-11-07: 590 links, 556 votes, 0 across protocols. Counted again on 2026-11-15 from the cached reports of the 718-sitting reference store: the same 590 links, 575 through a shared Drucksache and 15 through a unique title. `scripts/vote_link_review.py` writes the sheet (`docs/plans/vote-links-review.tsv`); the restored sittings' multi-link and title cases are in it. A link means the TOP that dealt with the voted Vorlage, the most specific sub-item; it does not mean the vote alone settled that TOP (owner decision 1; `docs/data-methods.md`, "Abstimmungen und Tagesordnungspunkte"). Report how many reviewed links were right, fixed or flagged.

**Decided (2026-11-14):** a pattern is fixed in the rule; a one-off wrong link is dropped and the vote page says so; an unsure link stays, flagged (owner decision 2). Gate: a release refuses a vote linked to two or more TOPs without a review row (decision 6). PR C carries all three.

**For PR C (done in C1: numbers compare canonically, DIP-linked ones only with `herausgeber` BT):** the rule compares Drucksache numbers as plain strings, as the live rule always did, so a leading zero ("20/0301" against "20/301") shares nothing; `derive.canonical_document_number` would match them. **Counted 2026-11-20 on the 801 cached reports, the rule's input: 0 such pairs.** No number of a vote and none printed under or linked to a TOP differs from its canonical form, so the change would add or change no link today; it stays worth making as a guard. ~~The sheet's `tally` column reads `several` for 138 of 329 rows.~~ **Done (2026-11-20):** it read `several` for 179 of the 399 rows, 177 of them because the protocol prints the table "Endgültiges Ergebnis" after the chair's announcement (every match is inside the Sitzungsverlauf, so keeping only that part would have changed nothing). `find_tally` now counts a match inside that table only when it is the only one, and the sheet shows `several` for a vote that shares its tally with another vote of its sitting: 9 rows (270 and 274 in 18/37, 303 and 306 in 18/61, 1026 to 1030 in 21/99), 379 `unique`, 11 `none`. The reviewer's notes say so.

**Deferred from the PR B code review (2026-11-15), none a wrong figure today:**
1. ~~**Online run, kept reports.**~~ **Done in PR C1:** `rebuild_database_from_entries` places every report by the rule right before persist, `load_existing_detail_entries` places every loaded report, and a change of what the rule reads from the XML bumps `vote_links.INPUTS_VERSION` (stale cause `votes`). Original: An online build re-parses only stale cached reports (`unparsed_reports`, `build_site.py:15078`), so a kept report reaches `persist_report` without `vote_links.attribute_votes`. Today every cached placement equals the rule (replay: 590 = 590 links), but a rule change without a schema bump would make `placement_errors` refuse every kept sitting and stop the online build. PR C bumps the schema, which forces `--offline --repersist` first; any later rule change must too, or attribute every entry before persist. The ship's Codex pass adds: the replay corrects placement only in memory and never rewrites the cached JSON, so after a rule change `--offline --repersist` alone does not stop the next online build refusing a kept report. Attribute every retained report before persist, or write the repaired placement back.
2. ~~**Review sheet `shared` column.**~~ **Done (2026-11-17):** a number printed under the TOP and Vorgang-linked shows as `number:type:Vorgang:xml`; printed-only stays `number:xml:-`. The `basis` column was already right.
3. ~~**Two rule runs in `enrich_with_api`.**~~ **Done in PR C1:** one `top_links` run over the list candidates drives the warnings and, through `attribute_votes(placed=…)`, the placement. Original: `candidate_tops` (from list candidates, `validate_dip_protocol.py:4195`) drives the unmatched warnings; `attribute_votes` (from fetched votes) drives placement. They agree because `fetch_roll_call_vote_detail` keeps `title` and `document_numbers`; derive the warnings from `placed` instead.

**Deferred from the PR B ship review (2026-11-15):**
4. ~~**Carry-forward drops the votes of a repeated TOP id (predates PR B).**~~ **Done in PR C1:** a run that fetched no vote carries every cached vote (`vote_links.report_votes`) and the rule places them; tested on a repeated `top_id`. Original: `reuse_existing_dossier_enrichments` keys the cached items by `agenda_item_reuse_keys`, so of two cached TOPs sharing a `top_id` the last wins and the first one's votes are never collected; `attribute_votes` then places only what was carried. On main the first occurrence got a copy of the last one's votes instead, losing the same votes. Real sittings with votes under a repeated `top_id`: 20/152 ("Tagesordnungspunkt I" twice, both occurrences hold votes 897 and 898) and 21/25 (one vote under both), so nothing is lost today; a sitting whose repeated TOPs hold different votes would lose the first one's. Collect every cached vote (all TOPs and `sitting_votes`) independently of TOP reuse before `attribute_votes`, with a test on a repeated `top_id`. Found by Codex.
5. ~~**Persist's placement gate does not check `sitting_votes` is whole.**~~ **Done (2026-11-18):** `vote_links.placement_errors` also names a vote the rule links to no TOP that `sitting_votes` lacks.
6. ~~**Review sheet evidence by `item_index`.**~~ **Done (2026-11-17):** `build_sheet` reads the cached report's TOP by `(top_id, top_occurrence)`, counted as the store counts them, so a replay that renumbers the store no longer shows another TOP's Drucksachen. It shows `?` when the cached report lacks the TOP or holds its `top_id` a different number of times than the store (a replay that adopted a TOP under a repeated `top_id` shifts the occurrences). Left from the ship review, none a wrong row today: of two cached TOPs with the same `index` and `top_id` the file order decides; Drucksache numbers are compared without stripping whitespace (predates the change). A cached report of the wrong shape that persist would also refuse (`agenda_items` not a list, `api` or an `xml_drucksachen` entry not an object) still ends in a traceback, not exit 2; no producer writes one. Still open, from the same review: the sheet reads the cached JSON, which a replay never rewrites (item 1), so a TOP whose content a replay changed without changing how often its `top_id` occurs shows the cached Drucksachen; replay the report before the review, or also require the cleaned heading to match. **Checked on the reference store, 2026-11-20: no row is affected.** No row shows `?`; for all 514 linked TOPs (701 links) the cached TOP paired by `(top_id, top_occurrence)` has the store's heading and the store's Drucksache set (`agenda_item_documents`, `xml` and `api`), and the rule run on the 801 cached reports gives the store's 701 links with the same basis. And the `shared` format reads by field count (`n:xml:-` puts `xml` in the type slot, `n:type:id:xml` appends it); say so in the reviewer's notes. From the PR #169 code review (2026-11-17): the occurrence count is written twice, in `stored_links` (store rows by `item_index`) and `CachedTops` (cached items by `source_index`), and the two must agree for the pairing to hold; one shared helper over `(top_id, index)` pairs would keep them from drifting. And the example sitting with "Tagesordnungspunkt I" twice differs between the module docstring (21/24), the plan (961) and item 4 above (20/152, 21/25); check which sittings hold it and use one.
7. ~~**One rule for printed Drucksachen.**~~ **Done (2026-11-18):** `vote_links.top_links` and `vote_link_review.shared_documents` read the references through `derive.xml_drucksachen`. Counted on the 801 cached reports of the reference store: 0 of 8,189 TOPs give another number set, 0 reports change a link, 0 placement errors.
8. **Tests.** ~~No test covers `reparse_cached_xml`'s XML branch placing votes under a TOP the re-parse adds~~ (done in PR C1, on 18/49's adopted TOP 1). Still open: a vote id given twice (last entry decides). **Sheet part done (2026-11-17):** a test covers `top_occurrence` 2 in the review sheet, and the 2-second bound in `tests/test_vote_link_review.py` carries its `gstack-timing-ok` reason.

**Deferred from the vote-link rules ship review (v0.46.26.0, 2026-11-20), none a wrong figure today:**
9. ~~**A linked vote that also sits in `sitting_votes` passes the gate.**~~ **Done (2026-11-20):** `vote_links.placement_errors` also names a vote the rule links to a TOP that `sitting_votes` holds too. No stored figure or link moved.
10. ~~**Two host checks for printed Drucksachen.**~~ **Done (2026-11-20):** `derive.printed_drucksachen` is the one host test; `position_matches_top` and `derive.xml_drucksachen` both call it, and `is_bundestag_document_url` delegates to `derive.is_bundestag_xml_url`. No stored figure or link moved.
11. ~~**An id-less `api_records` vote fails persist without the protocol number.**~~ **Done (2026-11-20):** `derive.require_vote_shape` also checks the ids of `api_records.sitting_votes` and `matched_roll_call_votes`, and persist prefixes its refusal with the protocol number. No stored figure or link moved.
12. ~~**One misplaced unlinked vote gives two errors.**~~ **Done (2026-11-20):** a vote held under a TOP the rule does not link it to, and missing from `sitting_votes`, gives the one "sits under" error. No stored figure or link moved.
13. ~~**`vote_links` uses the private `derive._clean`**~~ **Done (2026-11-20):** `derive._clean` is now the public `derive.clean_text`; `vote_links` calls it. No stored figure or link moved.

**Deferred from the review of the items 9 to 13 guards (2026-11-21), none a wrong figure or link:**
14. **Wording and hygiene left by the guards.** ~~(a) `vote_links.placement_errors`' docstring does not name the new "linked to a TOP and also sits in sitting_votes" error.~~ (done in PR C1) (b) The `require_vote_shape` docstring now holds one very long line after the `api_records` clause; wrap it. (c) `enrich_with_api`'s `position_matches_top` filters `top["drucksachen"]` through `derive.printed_drucksachen`, but `extract_drucksachen` already applied the host test to every parsed TOP, so the call only keeps the two paths textually joined. (d) `tests/test_derive.py` `test_parser_and_vote_links_share_one_host_test` asserts through `inspect.getsource(...)` containing a name, which breaks on a rename that keeps the behaviour. (e) `require_vote_shape` calls `.get` on `report["api_records"]`; a non-dict, non-empty value (a list or string) raises AttributeError in the loader and renderer, as it already did in `vote_links.links`. The scraper always writes a dict. (f) `vote_links._vote_order` reads `api_records.roll_call_vote_candidates` and calls `.get("id")` on each entry, which `require_vote_shape` does not check: a non-dict candidate raises AttributeError from `attribute_votes`, outside persist's ValueError prefix. 0 of 806 cached reports hold one. Widen the shape check to that list if (e) is fixed (v0.46.36.0 ship red team).

**Deferred from the code review of the 806-sitting sheet (branch `claude/store-806`, 2026-11-21), none a wrong row today:**
15. ~~**Regenerating the sheet erases filled verdicts.**~~ **Done in PR C1:** the sheet fills its five verdict columns from `scripts/reviewed_vote_links.json` by row key, and `--entries` merges a filled sheet into that file, refusing an empty or changed verdict. Original: `vote_link_review.py` writes the whole file anew, and since 2026-11-21 a later fetch means a regeneration with one more `--batch-protocols` list. Once the review has started, carry the five verdict columns over by row key (`vote_id`, `protocol`, `top_id`, `top_occurrence`), or refuse to overwrite a sheet that holds a verdict without a flag. Until then: regenerate only before the first verdict, or merge by hand from git.
16. **Extending an existing batch list changes that batch's S4 draw.** Only a batch given as a new list, after the earlier ones, leaves earlier draws as they were. A sitting added to `vote-links-review-later-sittings.tsv` would re-draw `nov21` once its plain links pass 10 (`batch_sample_size`), and nothing reports it. Record each list's sittings in the sheet header and refuse a regeneration whose earlier batch differs, or state the rule in the script's help.
17. **`--batch-name` without `--batch-protocols` is accepted and ignored**, so a forgotten list flag gives a sheet with no batch kept apart and a changed first draw, with exit 0. Refuse names without lists.
18. **No test runs two batches through `main()` to a written sheet.** The per-name `batch` column and the per-batch header lines are tested for one batch and for the refusals only.
19. **The sheet header names a branch commit** (`code revision`), which a squash merge does not keep on main (63e0ec6 now, 4b13df9 before). Record the revision of main the script equals, or the script file's blob hash.

**Deferred from the PR C1 code review (`/code-review high`, 2026-11-21), none a wrong link or figure on the 806-sitting store** (the replay equals `expected-links.tsv`):
20. **Entries for headingless sections pin nothing.** `reviewed_vote_links.problems` checks `heading.startswith(entry.heading_starts)` and `page != entry.page_start`; the seven `right` entries on Zusatzpunkt sections (votes 476, 477, 480, 548, 579, 588, 604) have `heading_starts` "" and `page_start` null, so a re-parse that swaps in another headingless `Zusatzpunkt n` of the same occurrence, or gives it a heading, still passes the store gate and the release. Compare the full `heading_start(heading)` for equality, and pin such a section by its `called_drucksachen` or the page of the chair's call.
21. **Non-canonical protocol spellings in entries are silently skipped.** `_PROTOCOL_RE` (`\d{2}/\d{1,3}`) accepts "21/045"; such an entry never meets the export's "21/45", counts as `skipped`, and `vote_link_review_refusals` shows only refusals, not the skipped count. A contested link is still refused (no entry), so only `wrong` and stale-`right` entries escape. Refuse non-canonical spellings in the loader and print the skipped count in the dry run. Also: duplicate JSON keys inside one entry are accepted (last wins); a blank CSV `item_index` raises `TypeError`, which the release does not catch (the store never writes one).
22. **Gate tests do not prove key discrimination.** Looking entries up by (protocol, vote_id) only still passes all `GateTests`; add a case where an entry for another TOP, occurrence or vote must not satisfy a contested link, a `wrong` entry on a second TOP of a contested vote, and a `--publish` run that passes with every link reviewed. The `blob_text() is None` branch and the bad-CSV branches of `vote_link_review_refusals` are untested.
23. **`--entries` overwrites everything but the verdict.** `vote_link_review.merge_entries` compares only `verdict`; pattern, evidence, reviewer, note, `heading_starts`, `page_start` and `source` are replaced. Re-merging a regenerated sheet under a new `sheet <date>` turns the 20 `plan vote-pr-c` entries into sheet entries, which moves the sample size and "added" figures `vote_link_review_paragraph` writes into DATA.md. Refuse a changed field other than evidence and reviewer, or keep `source`. Also: `sheet_entries` binds a row by `(top_id, top_occurrence)` without comparing the sheet's `top_heading` with the store, and does not check that the vote is in the sitting or the link in `agenda_item_votes` (both surface only in the store gate).
24. **`vote_link_review.py` CLI edges.** `--fixture` and `--out` accept the store's own path (a probe overwrote `open-parlament.sqlite` with gzip bytes); `OSError` is not caught (`--fixture ..` leaves a `.partial` file, a missing `--entries-file` directory gives a traceback); `--entries` with `--fixture` or `--out` silently drops the second; `read_filled_sheet` drops a quoted multi-line cell's continuation line that starts with `#`.
25. **Step edges no input reaches.** (a) Step 5 counts a position that does not touch the TOP at all (overlap ≤ 0) as a one-page boundary, and never marks a Vorgang that reaches the TOP only as `mitberaten` of a boundary position (both as in the plan's experiment, `docs/plans/vote-pr-c/rules.py` at 76cb71d, now superseded by `scripts/vote_links.py`). (b) Step 6 does not read "I. Dritte Beratung", "1. Dritte Beratung" or "22 a) Dritte Beratung" (the vote stays `narrowed`, which the gate sees). (c) Step 3's third-reading guard lets "Zweite und dritte Beratung" or "dritter Beratung" through (gated as `einzelplan`). (d) `_called_numbers` and `called_drucksachen` read "no Rede" as `len(speeches)`, which leaves out procedural and withheld Reden: 18/130 TOPs 23 and 24 hold Beiträge and no Rede; no headingless section with a withheld Rede exists. (e) `chair_numbers` reads a two-digit Bundesrat form ("Drucksache 21/25") as a Bundestag number and stops at a soft hyphen or zero-width space inside a number ("19/12\xad34" → "19/12"); "Drucksachen 19/1 bis 19/5" gives only 19/1. (f) `stable_ids.document_issuer` defaults to BT when a DIP entry has neither `herausgeber` nor URL (0 of 10,844 such entries).
26. **The step can say `match` while `basis` names step 2 or 3.** Where step 2 or 3 picks the single TOP step 1 found, the vote is `match` (not contested) and its link's basis is `drucksache_call` or `einzelplan` (279 and 374 today). DATA.md and the dictionary say so since this review; decide whether such a vote should count as contested.
27. **Release condition in the dictionary.** `agenda_item_votes` and `votes.top_link_step` in `scripts/data_dictionary.json` name only the votes a later step placed as needing a review; the gate also takes a vote linked to two or more TOPs at step `match` (none today; DATA.md states both).
28. **Interrupted replay leaves the dossiers off the store.** `--offline --repersist` swaps the store before `rebuild_cached_detail_pages` rewrites the cached JSON; stopped in between, a later plain `--offline` attributes the stale JSON (no `called_drucksachen`, so no step 2) and renders, and rewrites, a placement the store does not hold, until the next repersist. Refuse or skip attribution for a report stale for `votes` in the plain render. Also: no test ties `vote_links.INPUTS_VERSION` to the chair-text pattern, so a change of `_CHAIR_CALL_RE` without a bump would leave cached `called_drucksachen` stale.
29. **Coverage lost in `test_vote_interpretation`.** After step 2 moved vote 811 to TOP 10 alone, no vote in that fixture sits under two TOPs, so "every copy holds the same interpretation" is trivially true there. Add a two-TOP vote to the fixture.
30. **`compare_store_values` reports `vote_fractions.leading_vote` as moved when only links moved.** It counts each `vote_fractions` row once per protocol the vote reaches through `agenda_item_votes` (`_vote_protocols`), and an unlinked vote under NULL, so the C1 replay printed yes 2,301 → 2,183, no 2,067 → 1,926, NULL 125 → 114 while every `(vote_id, party_id, leading_vote)` row is identical (4,497 both sides, checked by SQL). Key the vote figures by `votes.protocol_id`, not by links.
31. ~~**The branch's pregate policy cannot be read before it lands.**~~ **Done before the C1 ship (2026-11-21):** the plan's experiment scripts `docs/plans/vote-pr-c/harness.py` and `rules.py` left the tree (superseded by `scripts/vote_links.py` and `tests/test_vote_link_oracle.py`; in history at 76cb71d) and the `strays.allow` line went with them, so the branch's `.gstack/pregate.json` only adds test lanes.

**Deferred from the C1 ship (v0.46.38.0, 2026-11-21: Codex and the coverage audit; the red team found nothing), none a wrong link or figure on the 806-sitting store:**
32. **Contested links the sheet never shows.** `vote_link_review.py` draws S1–S4 only (`:318-323`), so a vote placed by `einzelplan` or `drucksache_call` that is the only vote under its TOP, or a `narrowed` link the random draw misses, never reaches the sheet, while the release gate refuses it until an entry exists. The gate fails safe; the sheet-to-entries workflow cannot clear such a vote. Add every contested link to the sheet as its own stratum, independent of the sample (Codex P2). Codex's P1 on the same file (a sheet row bound by occurrence alone, `:433-439`) is item 23; its headingless-entry P2 (`reviewed_vote_links.py:299-303`) is item 20.
33. **The title fallback still reads procedural motions' `mitberaten` titles.** Step B removes the Drucksachen of a Vorgang a Geschäftsordnungsantrag only names, but `vote_links._position_titles` still offers that Vorgang's title to the title match (`:150-156`), so a vote whose only number match was such a Vorgang can come back on the same TOP as a `title` link, which is not contested. Apply the step-B exclusion to the titles too (Codex P2). No stored vote takes this path: the replay equals `expected-links.tsv`.
34. **Test gaps in new error branches** (coverage audit): `build_demo_site`'s `votes` stale reason has no test; `publish_release.vote_link_review_refusals` has none for a commit without (or with a broken) `scripts/reviewed_vote_links.json`, for missing or damaged vote-link CSV tables, or for an `agenda_item_votes` row naming an unknown item; `vote_link_review_paragraph`'s branches (`ruled` below `wrong`, no added links) and `_methods_with_vote_link_review`'s marker-count refusal are untested; nothing asserts that `enrich_with_api` runs the rule once.

**Deferred from the second C1 ship run (2026-11-21: Codex and the native adversarial pass; the red team, the batched specialists and the gate reader found nothing), none a wrong link or figure on the 806-sitting store.** Codex's second finding, the interrupted replay, is item 28; Codex reproduced it on 18/237, where the stale JSON puts votes 476 and 477 under TOP 47 instead of Zusatzpunkte 10 and 11.
35. **Step 6 ignores an explicit second reading.** `vote_links.top_links` step 6 (`:293`) keeps the "Dritte Beratung" TOP for any vote left on two or more TOPs, also for an Änderungsantrag that says "zweiten Beratung" and names two Einzelpläne (so step 3 does not fire): Codex reproduced it on synthetic TOPs sharing the Haushaltsgesetz Drucksache. Measured 2026-11-21 over all 806 cached reports: step 6 decides only votes 319 (18/71) and 781 (20/42), both third-reading Haushaltsgesetz votes, neither says "zweiten Beratung". Such a vote is `narrowed`, so the release gate refuses it without a `right` entry. Fix: skip step 6 when the vote's text says "zweiten Beratung" and not "dritten Beratung" (the step 3 test), then replay to show no link moves.
36. **Step 2 can take a budget vote before step 3.** Step 2 fires when exactly one headingless section without Rede names any of the vote's numbers; a chair-call section naming the Haushaltsgesetz Drucksache would pull every Einzelplan vote carrying that number to itself as `call`. Gated as contested; no stored vote takes this path (the replay equals `expected-links.tsv`). Restrict step 2 to numbers no TOP heading section also matches by Einzelplan, or run step 3 first for single-Einzelplan votes.
37. **Step 3 reads the vote's `description`.** A cached vote or list candidate without one is never recognised as an Entschließungsantrag, so a title naming one Einzelplan pulls it to that section (`einzelplan`, gated). `INPUTS_VERSION` re-reads only the XML side. Check how many stored votes lack a description, and treat a missing one as "not known to be a plain vote".
38. **The release gate's export read assumes the column constraints.** `reviewed_vote_links.sittings_of_rows` sorts by `(str(protocol), number(item_index))`, which raises TypeError (not caught by `run_release`, which catches KeyError and ValueError) on a blank `item_index`; `top_link_step` from the CSV is not checked against `vote_links.STEPS`. Both are NOT NULL / CHECK columns in the store, so no export reaches either.
39. **Two step tests** (coverage audit): step 5 with a TOP or position that has no page data must keep both TOPs (`_overlap` returns None, which `_boundary_vorgaenge` treats as holding); `_dip_documents` must keep a Vorgang a procedural motion names as `mitberaten` when another position of the same TOP deals with it (`named - dealt`).

**Deferred from vote PR C2 (2026-11-22), none a wrong link or figure (no entry drops or flags); 43–48 from its code review, 49–51 from its ship review:**
40. **`.vote-state-note` has no rule on the dossier.** The class carries no style in `render_html`'s stylesheet, so the note renders at body size in full ink, where DESIGN.md sets notes in `note` size. Older than C2 (the inverted-vote explanation and `_refiled_note_html` use it); C2's drop and flag lines use the same class (`vote-link-review` added as a hook). Fix with the site restyle or a one-line rule.
42. **A stale acting entry stops the run with a wrapped error, not an `ERROR [reviewed-vote-links]` line.** At persist it surfaces as `DatabaseRebuildError` naming the sitting; online, from `enrich_with_api`, as a traceback. The message names the entry and the fix. A malformed file is caught at `main` with the tagged line.
43. **The drop and flag line names the TOP only by `top_id`.** `features/votes._link_review_html` prints `entry.top_id`, but sub-items share their top_id and differ by `top_occurrence` (the record holds e.g. 18/18 "Tagesordnungspunkt 16" #2 with heading "b) Zweite und dritte Beratung…"). A drop on sub-item b would read "verband diese Abstimmung auch mit Tagesordnungspunkt 16" while the vote still sits under 16 a. Name the sub-item (heading start or letter) where the TOP id repeats in the sitting. Wording; no entry acts yet.
44. **A `wrong` + `flag` entry is shown as "nicht sicher geprüft".** `reviewed_vote_links.check` accepts verdict `wrong` with action `flag` (plan section 4's table allows it), and the gate accepts the link; `problems` skips its "reviewed wrong, but the rule makes the link" check for flags. The panel line and `docs/data-methods.md` describe every flag as a link the review could not confirm, which is untrue for one it judged wrong. Either refuse (wrong, flag) in `check` or word the line by verdict.
45. **"entfernt sind 1 Verknüpfungen".** `build_site.vote_link_review_paragraph` has no singular for the drop and flag counts; one drop prints "Als Einzelfall entfernt sind 1 Verknüpfungen, als nicht sicher geprüft markiert 0". Inflect both counts.
46. **No release test runs a drop or flag through the exported CSVs.** `tests/test_publish_release.py` `VoteLinkReviewGateTests` covers only none/rule entries, so `vote_link_review_refusals` over an export holding `agenda_item_votes.review_note` and a `vote_link_reviews` row (int parse of `top_occurrence`, empty note as "", the reverse "no acting entry names it" check) is untested on the publish path.
47. **`vote_links.CONTESTED_STEPS` is an unused alias.** C2 moved the constant to `reviewed_vote_links.CONTESTED_STEPS`; nothing reads the old name. Delete it.
48. **The sitting page reruns the link rule per sitting.** `render_html.render_html` calls `vote_links.reviewed_links(report)` only to collect the reviews, which reruns `top_links` (`apply` short-circuits only after it); `attribute_votes`, `placement_errors` and persist already ran it. Filter `reviewed_vote_links.in_force()` by protocol for acting entries first (none for the 806 sittings today) and skip the rule when empty.
49. **No test that `listed_only` still refuses a stale entry whose vote is listed** (v0.46.40.0 ship review, pass 2). `tests/test_vote_link_reviews.OnlineFetchTests` covers only a skipped scan, where no vote is listed, so a filter that dropped every entry would pass. Add a case where the fetch lists the entry's vote and the entry names a TOP or heading the sitting lacks, and assert `enrich_with_api` raises `ReviewedVoteLinksError`.
50. **A flag's note is compared exactly after the CSV round trip** (v0.46.40.0 ship review). `reviewed_vote_links.problems` compares `entry.note` with `review_note` and `vote_link_reviews.note` read back from the export; a whitespace or newline change on the way would refuse a valid flag (loudly). Normalise both sides with `derive.clean_text`, or forbid newlines in notes in `check`.
51. **The entries are process-global** (v0.46.40.0 ship review). `reviewed_vote_links.use`, `using`, `in_force` and the file cache hold one list per process with no invalidation, so concurrent `using()` callers or a long-lived process that edits the file would read stale entries. Only tests and one-shot CLI runs reach it today; pass the entries explicitly if either ever changes.

**Why:** The links are the stated difference from other datasets (`PRODUCT.md`, Positioning), and every planned count could pass with a misleading link. The likeliest errors: an amendment that shares a Drucksache with an unrelated TOP on the same day, and a fuzzy title match that binds a neighbouring TOP (review checklist class 7).

**Effort:** M (human ~2 days / CC ~2 h, estimated)
**Priority:** P1
**Depends on:** The owner's review of the sheet, then PR C. T4 restored the 83 sittings on 2026-11-17: 701 links on the store then (174 `drucksache_xml`, 507 `drucksache_vorgang`, 20 `title`; 710 since 2026-11-21), 111 of them in restored sittings, 70 of which are in the sheet with `batch = t4` (`docs/plans/t4-acquire.md`, step 4).

### Vergleich section in DATA.md: what it leaves open

**What:** `docs/data-methods.md`, "Vergleich mit anderen Datensätzen und Verknüpfung" (decision N4), was written on 2026-11-20 from each dataset's own pages and from `scripts/compare_cpp_bt.py` on the 801-sitting store against CPP-BT 2026-09-19. Left:
1. **ParlLawSpeech's codebook was not read.** It sits in the GESIS data archive (DOI 10.7802/2824), whose page answers 403 to a script; the owner can fetch it in a browser. The section says so and gives only the core variables of the project page. With it, check whether the German file (12 variables, 7 of them core) has a speaker id or a Drucksache number. CPP-BT's and BTVote's codebooks were read on 2026-11-20 with the owner's OK, and their cells are filled.
2. **Not claimed, because not verified:** what CPP-BT does with another speaker's text inside a `<rede>` (Zwischenfragen, our `nested:` ids). Its codebook says the text comes from the element's `<p>` paragraphs without the speaker's introduction, comments, quotes and presidium remarks, and is silent on Zwischenfragen; the section says exactly that. The first run found that adding our nested turns to our words made the token fit worse (`docs/release-reviews/cpp-bt-first-run-2026-11-14.md`). Only CPP-BT's text file (124 MB) can settle it. Also unverified: whether BTVote's `id_de_parliament` is the id of the MdB-Stammdaten; the section only quotes the codebook's name for it.
3. **The figures are a dated measurement** (first written 2026-11-20 on 801 sittings, restated 2026-11-22 on 806). They move with the store and with each CPP-BT version. **18/62, 18/90 and 21/107 to 21/109 entered on 2026-11-20 and 2026-11-21 (806 sittings). Re-run on 2026-11-22 with the O13 build (806 sittings, CPP-BT 2026-09-19): the section's figures are restated from it** (81,444 shared Rede-IDs in 791 sittings, 2,315 only theirs, surnames 320 of 81,438, Fraktion 1 of 71,346, Redner-ID 81,370 of 81,429, counted by hand as before). **Re-run again on 2026-11-22 after the v0.46.42.0 replay (`<name>` speakers, speech rule 11): 81,446 shared Rede-IDs (+2, the two released Reden), 2,313 only theirs (withheld 95 → 93), surnames 320 of 81,440, Fraktion 1 of 71,348, `ID…:N` rows in `speeches` 65 → 131, `nested:` 4,000 → 4,056, Fragestunde rows 19,893 → 19,899, ratio outliers 1,861 → 1,802 of 60,136; every only-theirs id `known` or `classified`.** Redner-ID, counted over shared ids without `:N` in `speeches` and `contributions` with a non-empty, non-`NA` id on both sides: 81,372 of 81,430, 58 differ (4 with CPP-BT's 10000). The same definition gives 81,370 of 81,428 (58) on the pre-replay store, one fewer than the 81,429 / 59 counted by hand before; the extra pair was not found, so the script comparison below should fix the definition. Re-run again whenever the store or the CPP-BT version changes. `docs/release-review.md` step 5 says when and how to replace them; do it once before the first `--publish` if the store changed. ~~The Redner-ID agreement (81,370 of 81,429 on 2026-11-22; recomputed independently by the O13 branch review, 59 differ) is not in the script's output; add a `redner_id` comparison to `scripts/compare_cpp_bt.py` so the review does not count it by hand.~~ **Done (v0.46.45.0):** the script prints `redner_id_agree`, `_differ`, `_differ_theirs_10000`, `_compared`, three `redner_id_not_compared_*` counts and a `redner_id_definition` line, and lists each differing id as a `redner_id` row (status `reported`, not a pass condition); `docs/release-review.md` steps 4 and 5 say so. Run on the reference store (806 sittings, CPP-BT 2026-09-19): 81,372 of 81,430 agree, 58 differ, 4 with 10000 — the figure in `docs/data-methods.md` stands. Left out: 14 ids whose person has no `xml_redner_id` on our side, 1 whose only stored row is a `:N` part, 1 with `NA` at CPP-BT. **The 59 against 58:** the hand count most likely took the stored `:4` part of 18/2 `ID1800202300` (Thomas Oppermann, 11003820) as the element's speaker, but the element's own speaker is Peter Beyer (11004010 at CPP-BT), whose Rede is withheld (`reviewed`); this is the single `redner_id_not_compared_ours_no_own_row` id, and counting it gives exactly 59 differing. Not shown on the pre-replay store, which no longer exists. Still open in item 3: re-measure and replace the figures in `docs/data-methods.md` the next time the store or CPP-BT moves (nothing moved here). Not for the script: 10 Reden in 21/18, 21/24, 21/25, 21/28, 21/44 and 21/45 carry two ids at CPP-BT (`11005217 999990074`), which counts as a difference; if that is wanted as agreement, say so.
4. **The `PLATZHALTER` refusal of plan PR C** (`docs/plans/release-readiness.md`, 3b) was not built: the section landed with real figures and has no placeholder. Build it only if a placeholder is ever written into `docs/data-methods.md`.
5. **Found while measuring, both older than this change:**
   - `docs/data-methods.md`, "Begriffe und Zählgrenzen": "in den 718 gehaltenen Sitzungen 50 Marken in 24 Sitzungen … rund 1.750 Wörter" was counted on the 718-sitting store. Recount on the 801 and replace the sentence's figures. **Recounted 2026-11-22:** the sentence is wrong, not just dated: 74 markers in 31 sittings, 19,686 words, including 23 unstored Reden ([loose-speaker-markers.md](docs/plans/loose-speaker-markers.md)). ~~The sentence is rewritten by that build.~~ **Done 2026-11-22:** the build replaced it with the rule.
   - ~~The comparison now finds 1 Fraktion difference, not 2: 18/222 `ID1822204600`…~~ **Done (v0.46.45.0):** v0.46.9.0 (#174, `derive.printed_fraktion`, `docs/source-errors.md` C6) cleaned the label. The row is removed, not kept as a guard: a row matching the old wrong label would mark its return as known. `docs/release-review.md` step 4 speaks of one Fraktion row; a test pins it.

6. ~~**From the ship review (2026-11-20), not fixed:** `docs/release-reviews/TEMPLATE.md` has a part "6. Findings" and a separate "Verdict"…~~ **Done (v0.46.45.0):** the template has "6. Verdict" holding the findings table and the verdict, and part 4 carries step 4's full title; a test compares the numbered parts with the steps.
7. **From the fix-check (2026-11-20), two notes on the section's wording:**
   - "die Zeile dazu steht in `speeches` oder … in `contributions`" (the `nested:` bullet) holds on the 801-sitting store (0 of 3,971 nested Beiträge have a parent in neither table), but the parser does not guarantee it: `validate_dip_protocol.py` adds a Rede's nested units before it checks `procedural_reden`, so a resumed procedural Rede that is stored nowhere could leave a nested Beitrag without a parent row. Not constructed. Either refuse that case in the parser or soften the sentence.
   - The overlap sentence names what the comparison skips but not synthetic ids (Protokollkennung:TOP:Sequenz), which `source_rede_id()` also drops. The store has none.

**Why:** A false statement about another dataset in DATA.md is a correctness defect, so what could not be checked is written here and not in the release.

**Effort:** S
**Priority:** P2 (item 3 before the first `--publish`)
**Depends on:** The owner fetching the GESIS codebook (item 1)

### Main and stable releases

**What:** Main release: automatic per completed Sitzungswoche, published only if every check passes; every one kept, with a date and checksums. Stable release: one frozen main release, reviewed by the owner about every three months, with a DOI; a marker on that release, not a second database. Needed: a written review checklist (coverage per year, figures moved since the last stable, spot checks against protocols, a per-sitting comparison by `rede_id`, surname and tokens with CPP-BT's newest speech metadata, outside the build and with no dependency on it; method in `docs/research/bundestag-corpora-landscape-2026-11.md`, and the first run's script was throwaway, so write one when the checklist is built); the rule that a bug found in review is fixed in a new main release, the change is checked, and that release becomes stable; both downloads and the last review date on the Daten page, which also explains why the two can differ; each page naming its main release; the site showing the age of its data; the `CLAUDE.md` pre-release section rewritten as a stability policy.

**Done 2026-11-15 (the release review PR):** `docs/release-review.md`, `scripts/compare_cpp_bt.py` with `scripts/cpp_bt_known_differences.tsv`, and the first run (`docs/release-reviews/cpp-bt-first-run-2026-11-14.md`).

**Done 2026-11-20 (documentation):** `docs/release-policy.md` (what main and stable releases are, the `stable-<version>` tag as the marker, the bug-in-review rule, why the two can differ, what a release fixes, and the finished `CLAUDE.md` section); a pointer to it in `CLAUDE.md`'s pre-release section; `docs/release-reviews/TEMPLATE.md` for the review record; step 5 of `docs/release-review.md` now checks the Vergleich section that exists.

**Left, for the first release:**
- ~~The owner signs off the token-ratio thresholds (15%, 50 tokens; the first run recommends keeping both) and the spot-check size (five sittings).~~ **Signed off by the owner on 2026-11-21**, all three unchanged (`docs/release-review.md`, steps 3 and 4).
- On the day of the first `--publish`: replace `CLAUDE.md`'s pre-release section with the block in `docs/release-policy.md`, and do the three edits listed under it (plan PR D). Not before: until then nothing is published and the pre-release rule is the true one (owner decision 2026-11-14).
- The first release's review record (`docs/release-reviews/<version>.md`) and its `stable-<version>` tag. The DOI waits for the Zenodo account.

**Left, for the site (stage 2):** both downloads and the last review date on the Daten page, with why the two can differ (the paragraph is in `docs/release-policy.md`); each page naming its main release; the site showing the age of its data; automatic main releases ("Scheduled data-release workflow").

**Lower-priority edges of `scripts/compare_cpp_bt.py`** (the PR's review found them; none is reached by the first run's inputs):
- ~~A Rede whose speaker has no `mp_id` has no name on our side, so its surname is not compared; Fraktion is not compared for 9,616 shared ids (about 13%). Neither count is in the pass rule of `docs/release-review.md` step 4.~~ **Done (v0.46.45.0):** both counts print on every run, zero included (`surname_not_compared` 6 of 81,446 and `fraktion_not_compared` 10,098 of 81,446 on the reference store, 2026-11-22), and step 4's pass rule asks for them in the record beside the last stable's, a rise explained. No ceiling: a ceiling would be a new threshold and needs the owner's sign-off.
- **From the v0.46.45.0 ship review (2026-11-22), notes, none reached by the reference inputs:**
  - `redner_id` is now a required CPP-BT column. A CPP-BT version that drops or renames it stops the whole comparison with exit 2, losing the gating `only_ours` and only-theirs checks, although Redner-ID is not a pass condition. Fail-closed is defensible; if a later CPP-BT changes the column, either make it optional (count every shared id as `theirs_empty`) or say in `docs/release-review.md` step 4 that a missing column stops the run.
  - `docs/release-review.md` step 4 states a store-dated figure ("10,098 of 81,446 on 2026-11-22") in the process text, outside the dated measurement step 5 tells the reviewer to refresh. Drop the figure or move it into the record template.
  - The step 4 definition of `surname_not_compared` leaves out two cases the code also skips: a `display_name` that folds to empty (nothing before the first comma, or wholly bracketed) and a CPP-BT surname that is bracket-only (`fold_name` drops `[...]` and `(...)`). No store value reaches either.
  - `redner_id_key` returns None for a non-string value, so a numeric `mps.xml_redner_id` would count as `ours_empty`. The store column is TEXT.
- Corrupt input still gives a traceback, not exit 2: an encrypted or unsupported zip, an unwritable `--out` directory. (~~a `.sqlite.gz` with a bad deflate stream, a known-differences file that is not UTF-8~~ done 2026-11-18.)
- ~~A known-differences row with `only_theirs` and an empty `rede_id`~~ is refused now (2026-11-18). A duplicate id in CPP-BT is first-wins and only counted.

**Why:** The owner cannot review every release once the project is live. Decision Q3.

**Effort:** M
**Priority:** P1 (checklist and policy for the first release; the rest for the site)
**Depends on:** The release script

### ~~Rename the project to open-parlament~~

**Done 2026-11-30:** PR A (#235, v0.48.0.0) renamed the files, modules, env vars and the store; PR B named the project open-parlament on the site, in the export (asset, licence string, codebook, export format 32) and in `CITATION.cff` (`docs/plans/rename-open-parlament.md`).

**What:** Replace "Bundestag-Puls" and "poliwatch" in the site, code (44 lines in `scripts/` name Bundestag-Puls, 2026-11-14), README, `CITATION.cff`, the CC BY attribution string and `CONTEXT.md`. Check whether storage keys and file names such as `bundestag-pulse.sqlite` follow.

**Trademark check, done by the owner on 2026-11-21: no live hit, the rename goes ahead.** Searched TMview (territories DE, EM, WO; status filed or registered; Nice classes 9, 35, 38, 41, 42) and DPMAregister (registered or applied) for `open parlament`, `openparlament`, `offenes parlament` and `open parliament`. A register search only, not legal advice.

**Why:** Decision Q11. Citations copy whatever the first release says.

**Effort:** M
**Priority:** P1
**Depends on:** None

### Rename PR A: what the code review of 2026-11-29 leaves open

Left by the code review of the rename's PR A (`docs/plans/rename-open-parlament.md`; standards, spec and review-checklist passes). None moves a figure or a published line. The Pi runbook finding (the migration block restarted the timer after a refused move) was fixed in the PR.

(a) About 20 tests spell the store as `"data" / "open-parlament.sqlite"` instead of `sqlite_open.STORE_RELATIVE`: `tests/_site_store_fixture.py:29`, `test_data_pipeline_cli.py:534`, `test_registry_contracts.py:1300,1508,1619`, `test_private_staging.py:69`, `test_stammdaten.py:278`, and `test_validate_store_gate.py:78,105,203,264,635-642,743`. The plan kept literal fixture paths on purpose, but the next store rename touches all of them again. Pointing `_site_store_fixture.py` at the constant is the cheap first step.
(b) `validate_store_gate.py` neither refuses nor cleans a directory that still holds a store under another name. `_require_stammdaten_of_store` (`:755`) and the counts in `run_gate` (`:911`) skip when `data/open-parlament.sqlite` is missing. `_data_clone`'s glob (`:795`) no longer removes an old-named store from the clone, so the replay starts a fresh store beside it. An unmigrated `.context/dip-pulse-site` gated on this code fails late and confusingly instead of at once. Refuse at the start when OUTPUT_DIR has no `STORE_RELATIVE`. The plan rejects migration code, not a refusal.
(c) `tests/test_repo_hygiene.py` test hygiene (still true after PR B's rewrite): the old-name alternation is written twice (the compiled `old` and the broader `git grep -E` string); the `historical` tuple and the `20`-line cap on the `docs/pi.md` block are inline literals; renaming the block's marker comments raises `StopIteration` instead of a message. PR B rewrites this test anyway (D2, D10).
(d) `docs/project-documentation.md`: the file tree's comment column is misaligned after the shorter module names. The v31 entry puts the store-file clause („the build store is `data/open-parlament.sqlite`“) inside the export-format list, though the export never carries the store's name. Wording only.
(e) `.gstack/pregate.json` maps `docs/plans/withholding-preflight/fetch_and_audit.py` and `scripts/audit_offline_turns.py`, which do not exist. Both are on main before the rename.
(f) The rename script rewrote old names inside done and struck-through TODOS entries, so a dated record such as "Done 2026-11-12 … `.context/site`" names the directory by its later name. The hand fixes kept only the quoted names. Leave it unless a reader is misled; PR B's D10 allowlist keeps TODOS.md out of the hygiene test.
(g) Left by the /ship review of PR A (2026-11-29), all below the blocking floor: `docs/pi.md`'s migration block runs `daemon-reload` and starts the timer without checking that the `ExecStart` edit happened (`grep -q 'scripts/build_site.py' /etc/systemd/system/poliwatch-update.service` before `daemon-reload`); neither migration block removes staged copies a crashed pre-rename run left as `bundestag-pulse.sqlite.*.tmp*` or the old writer lock in the private directory, which `build_site._staged_store_path` no longer sweeps because it matches only the current store name (none exist in the reference private directory today; they can hold speech text); the operator migration's kill step in `docs/plans/rename-open-parlament.md` misses the demo preview server's `.context/dip-pulse-demo-server.pid` and does not check that the PID still names a preview server; ~~the hygiene test's download-recipe exemption applies to every file, not only README.md and `scripts/build_site.py`~~ (gone 2026-11-30: PR B renamed the recipe and dropped the exemption).
(h) No test reads the rendered default `database_href` (`build_site.py:7925`, `:11856`, now `sqlite_open.STORE_RELATIVE.as_posix()`). The real site build always passes it explicitly (`render_site`, `build_site.py:14083`, `:14097`, `:14117`, from the export manifest or `None`), so the default never reaches a published page; a one-line assertion in an existing render test would pin it.
(i) Between PR A's merge and the operator migration the three reference-store tests (`test_annex_texts`, `test_name_speakers`, `test_presidium_kinds`) skip, because `.context/site` does not exist yet. Run the migration before relying on the suite as proof for PR B.

### Rename PR B: what the code review of 2026-11-30 leaves open

Left by the code review of the rename's PR B (standards, spec and review-checklist passes). None moves a figure or a published line. One finding was fixed in the PR: README, `docs/stable-ids.md` and `docs/project-documentation.md` said format 32 renamed "the codebook's title line", but DATA.md's title (`build_site.py` `_codebook_header`) is unchanged; the line that changed is the „Diesen Export zitieren“ citation line. They now say "citation line". (The plan's own wording, `docs/plans/rename-open-parlament.md:142, :186`, is a historical record and stays.)

(a) `scripts/build_site.py:3876`: the comment above `ATTRIBUTION_NAME` still says "PRODUCT.md has not settled the product name". The owner settled it on 2026-11-29. One-line comment edit.
(b) `docs/data-methods.md` (embedded in every DATA.md): „Eine DOI je Release entsteht mit dem Zenodo-Upload und existiert noch nicht.“ No Zenodo upload exists in the code yet (see "A DOI per release"). The sentence is not false today, but „ist geplant“ would claim less. Revisit when the Zenodo step lands.
(c) `LICENSE:3` ("Copyright (c) 2026 Luca Veh") and ADR 0003:82 still say "Luca Veh", while `CITATION.cff`, the data attribution and Zenodo say "Adrian Luca Veh". The plan leaves the MIT file alone on purpose; the owner decides whether the code licence gets the full name.
(d) `tests/test_repo_hygiene.py`: TODOS.md and ADR 0003 are exempt as whole files, so an old name could return there unseen. Narrowing to the quoted-history paragraphs would need markers like `docs/pi.md`'s. PR A's (c) (the alternation written twice, inline literals, `StopIteration` on a renamed marker) still applies to the rewritten test; building the `git grep -E` argument from `old.pattern` fixes the duplication.
(e) No test pins `abgeordnetenwatch.USER_AGENT` (`scripts/abgeordnetenwatch.py:38`); only the repo-wide name scan covers it.
(g) `CHANGELOG.md` on main (before this PR): the `## [0.47.1.0] - 2026-11-29` heading is missing, so the 0.48.0.0 entry also carries 0.47.1.0's paragraph ("A data release that brings an erased Rede's words back …") and its own second `### Changed` list. Restore the heading above that paragraph. Found by the /ship run of PR B.
(f) The attribution's author part („Adrian Luca Veh“) is a literal in `render_sources_page`, `LICENSE-DATA.md`, `scripts/data_dictionary.json` and the test; `AttributionTests` keeps them equal, so a named constant would only save a place to forget.

### Reference-store tests bound to one laptop path

**What:** `tests/test_annex_texts.py:639`, `tests/test_name_speakers.py:397` and `tests/test_presidium_kinds.py:776` read the reference store's XML at the fixed path `/Users/luca/Projects/poliwatch/.context/site/data/xml` (`.context/dip-pulse-site` before the rename's PR A) and skip with "reference store XML not present" elsewhere. Derive the path from one place (an environment variable, or the main checkout of the repository) so these checks run wherever the store exists.

**Why:** These checks only run where this laptop path exists: not in CI, not in a checkout under another folder name. Found by the eng review of `docs/plans/rename-open-parlament.md` (2026-11-29, D12). Fixing it also lets PR B's hygiene-test allowance for `/Users/luca/Projects/poliwatch/` be dropped.

**Effort:** S
**Priority:** P3
**Depends on:** None (easier after the rename's PR A)

### Apply the v1 surface list

**What:** Cut `api-sitzungen.html` (WP 1–17 metadata goes to the release through slice 2, the exclusion list to `overview.html`) and `settings.html`. Remove the 333 KB sitting list from `sources.html`. Take Fakt der Woche off `puls.html`, the nav and its archive pages, ~~and its `facts` tables out of the release~~ (done 2026-11-27, v0.46.60.0, export format 29; `docs/plans/facts-out-of-export.md`). Once the pages are gone, also drop the sentences on the Daten page (intro and transformation note) that say the download lacks the Fakt der Woche tables, or reread them. Set the nav to Aktuell, Sitzungen, Abstimmungen, Gesetzesvorhaben, Abgeordnete, Analysen (once it exists), Daten, and the footer to Quellen und Methode, So arbeitet der Bundestag, Impressum, Datenschutz. Drop the "Erfasste Quelldaten" block in slice 7, after checking no field readers need exists only there. Shorten the Daten page.

**Why:** Decisions Q5, Q6, Q7, Q10.

**Order (2026-11-10, `docs/plans/render-layer-and-order.md`):**
- ~~The page cuts (`api-sitzungen.html`, `settings.html`, the Fakt pages and their references, the `sources.html` sitting list) are step 0, before any port or restyle.~~ **Done 2026-11-30 (branch `claude/surface-cuts`):** the three pages, their renderers, the `facts` site component and the Fakten nav entry and home row are gone; `overview.html` loses the catalog button, `sources.html` the "Erzeugte Sitzungsdatensätze" table, and the Daten lede its Fakt sentence. Oracle on the 806-sitting store (offline render of main 29a858d against the branch, both `--today 2026-11-30`): apart from the nav on every page, only those removals, two timestamps and the build-revision string differ; the export's source SHA-256 and every data file are unchanged. Kept on purpose: the Daten page's transformation note ("die Tabellen zum Fakt der Woche entfernt") is the manifest's `transformation` field and stays true while the build store holds those tables. The facts engine still computes into the build store, and `--backfill-incomplete` reads its gaps; "Rebuild Fakt der Woche" decides its future. An output directory rendered before this change keeps its old `fakt/`, `api-sitzungen.html` and `settings.html` (no build writes or removes them now): delete them by hand once, before any deploy.
- The nav change comes with the new page shell (step 1).
- The "Erfasste Quelldaten" block goes in slice 7.
- The Daten page comes at step 10.

**Effort:** M
**Priority:** P2
**Depends on:** Fits with A4 slices 2 and 7 and "Apply DESIGN.md to the site"

### Overview metric tiles are unreadable in dark mode

**What:** On `overview.html` in dark mode, the four metric tiles of each dossier card (TOPs, Reden, Drucksachen, Personen) keep a light background while their numbers turn near-white, so the figures barely show. Seen at 375px on the 806-sitting render, 2026-11-30, during the Stage 2 step 0 browser check; the step did not touch these tiles.

**Why:** A reader in dark mode cannot read a sitting's counts on the archive page.

**Effort:** S (or fold into the `overview.html` restyle, step 5 of `docs/plans/render-layer-and-order.md`)
**Priority:** P3
**Depends on:** None

### Public repository: follow-ups

**Done 2026-11-14** (`docs/plans/release-readiness.md`, item 1): `SECURITY.md` no longer says the repository is not public; `CITATION.cff` has `repository-code` (its test asserts the line). `url` stays out until the site has a host (owner decision).

**Full-history scan, 2026-11-14, clean.** gitleaks 8.30.1 (`--redact`) over a mirror clone: 153 `refs/pull/*` and 22 branches, 1,068 commits scanned, 27 findings. 22 are test fixtures of the vendored gstack in `e5f86e1` under `.claude/skills/gstack/` (AWS, GCP, GitHub-PAT, JWT and generic-key shapes). The other 5 were read by hand and are false positives, all rule `generic-api-key`: three are the test placeholders at `tests/test_dip_request_log.py:19` (commits `4705fb3`, `8b93eb5`, `874fa3f`), two match the words "keys, A2-coordinated contract" at `docs/plans/a1-followups.md:350` (commits `92e4946`, `ae1886b`). No secret in the history; no value is written down here.

**What is left:**
- ~~The owner turns on secret scanning and push protection (Settings → Code security), and "Block command line pushes that expose my email".~~ **Done by the owner on 2026-11-21:** secret scanning and push protection read `enabled` in the repository API (checked 2026-11-21); the account's "Block command line pushes that expose my email" is on, by the owner's word (the API does not show it). The commit history stays as it is (decided 2026-11-14); this repo's `user.email` is the GitHub noreply address.
- One sentence in the roll-call e-mail ("Settle the roll-call source for redistribution"): are test excerpts of the roll-call pages in a public code repository covered (`tests/fixtures/roll_call_detail_*.html`, `member_votes.html`, `namenslisten_list.html`, `roll_call_1002.json`, and named Stimmen in `docs/plans/e4-refiled-votes-old-new.tsv`)? **Asked in the owner's e-mail of 2026-11-21** (question 3), answer awaited.
- GitHub issues for readers and contributors, on the day of the first `--publish` (owner decision, 2026-11-26). TODOS.md stays the agents' working backlog: the gstack skills write to it, a PR strikes its entry with the fix, and agents read it offline. No wholesale move, because most entries are written for the owner and agents (`.context/` stores, versions, plan docs) and would make a noisy tracker. On release day:
  1. Every open item that leaves a published figure wrong or incomplete becomes an issue labelled `data-quality`, written for someone citing the data, and DATA.md links the label. The TODOS.md entry becomes `→ #NN`.
  2. The roadmap becomes milestones or one pinned tracking issue.
  3. A few self-contained issues for outside help, written for a stranger, `good first issue` where it fits.
  4. Everything else is promoted by the `→ #NN` rule in `docs/agents/issue-tracker.md` when someone takes it up or it is specced.

**Why:** Found by the v1 scope review. The issues item: a 2,863-line TODOS.md is unreadable from outside, and transparency starts to matter once someone cites a figure; before the release nobody depends on one.

**Effort:** S
**Priority:** P1
**Depends on:** None

### Reader test before launch

**What:** Five outside readers on a frozen build of the finished site, with tasks from PRODUCT.md criteria 1 to 3 on desktop and mobile; measure correct answers and time. Covers the grey ground and vote wall that `DESIGN.md` leaves open. Open: a pass rule (proposed: fix any task fewer than four of five complete correctly). The owner handles the researcher check of the data release (decision N5).

**Why:** Nobody outside the project has seen the site. Decision Q16 puts it after the rollout, so `DESIGN.md` choices stay easy to change until then. Replaces the five-reader week radar test.

**Effort:** M; the owner recruits, about 45 minutes per reader
**Priority:** P1 for launch
**Depends on:** "Apply DESIGN.md to the site"

### Rebuild Fakt der Woche

**What:** Rethink it before it returns. Start from "what happened this week that a citizen should know, and what does the record show that a headline would not?", not "what number was unusual?". Test on outside readers before building.

**Why:** The last three weekly cards in the A3 build all won on the longest sitting. The owner would not subscribe to it. Improving it is required, but not for v1. "Fakt der Woche, rasterize and post one card", the ledger, Approach B and Approach C wait for this rethink.

**Effort:** L
**Priority:** P3
**Depends on:** v1

## Daten

### Give the agenda items of 18/49 and 18/44 adopted from the Inhaltsverzeichnis their DIP links

**What:** Offline replay gives the adopted items an empty `api`, because the cached report holds no match for them. A fresh online acquisition alone fixes only "Tagesordnungspunkt 1" of 18/49, the one adopted item with a heading (the T_ paragraphs it takes from `<sitzungsbeginn>`). `enrich_with_api` matches positions through `position_matches_top`, which with no Drucksache in the XML falls back to `title_matches(top["heading"], titel)`, and that is False for an empty heading. "Zur Geschäftsordnung" (18/44), "Allgemeine Finanzdebatte" and "Einzelplan 06" (18/49) have heading "" [measured on the fixtures, 2026-11-09], so they would get activities by page range but no position. DIP's positions are there: 18/49 "1. Beratung" 4459–4544 and "1. Beratung (Einzelpläne)" 4459–4485 and 4485–4507; 18/44 "Geschäftsordnungsantrag auf Absetzung von der TO" 3927–3931.

Speakers of the 29 adopted Reden also get an abgeordnetenwatch profile on replay only through the `by_redner_id` fallback (profiles other cached reports resolved), since the old report held no item for them; a fresh build resolves them itself. Not measured how many go without.

**Why:** Until then these items show no Vorgang or Drucksache link. Reden are counted; only the links are missing.

**Context:** Needs a matching rule for an adopted item first (for example `title_matches` against `top_id`, or the page range alone when the item's top_source is `inhaltsverzeichnis`), then re-acquisition: about 26 DIP requests per sitting, with the DIP key. `reparse_report_xml` keeps the items once they are in the report. Re-match from `api_records` offline only if the key stays out of reach. Report moved figures.

**Effort:** S
**Priority:** P2
**Depends on:** a DIP key

### Reden outside a TOP: what the ship review left open

**What:** Latent findings of the 2026-11-09/10 ship review of `adopt_reden_outside_tops`; no current input reaches them.
1. `no_api_fields()` restates the `api` shape `enrich_with_api` builds inline; a field added to one is missing from the other. Build both from one helper.
2. ~~A non-Rede element between two Reden in `<sitzungsverlauf>` is refused with "after a TOP".~~ **Completed:** 2026-11-17, v0.46.8.0. The refusal names the element ("after a `<p>` element"). The `open_block = None` reset stays: a second `<sitzungsbeginn>` between two Reden would reach it.
3. An Inhaltsverzeichnis title ending in "-" with no `A_TOP` continuation is cut silently.
4. ~~Tests do not pin the T_ paragraph move or `ZU_PROTOKOLL_ANNEX`'s end anchor.~~ **Completed:** 2026-11-17, v0.46.8.0 (`SitzungsbeginnParagraphTests`, `ZuProtokollAnnexTitleTests`; the four mutants are killed).
5. ~~**A Rede listed in two Inhaltsverzeichnis blocks goes to the first one.**~~ **Completed:** 2026-11-17, v0.46.8.0. Refused when the blocks name different items (`toc_block_label`); two blocks of one title still adopt it once.
6. ~~**`top_source` is read back from the XML attribute.**~~ **Completed:** 2026-11-17, v0.46.8.0. `adopt_reden_outside_tops` strips it from every `<sitzungsverlauf>` element first, also in sittings with no Rede outside a TOP, and tracks the TOPs it adopts by object.
7. **The Politikfelder regression guard keys TOPs by index** (`build_site.py`, `missing_tops`/`known_tops`). After renumbering, a store whose Vorgang cache lacks 18/2000 and 18/2001 would refuse naming the wrong item, and a real `not_fetched` regression on a moved item would go unseen. The A3 replay of 2026-11-10 did not trip it. Key the guard by (protocol, top_id, heading), or skip sittings whose item set changed.
8. **A second replay can refuse** when an adopted item and a real item share a `top_id` and an empty heading and the adopted one has no Reden ("ambiguous or missing source TOP"). Match on `top_source` too. Not the case in 18/44 or 18/49.
9. **`reparse_report_xml` leaves stale fields:** `xml_top_fields` omits a falsy `top_source`, so a stale flag is never cleared, and `validation_summary.xml_drucksache_count`/`tops_with_xml_drucksachen` are not refreshed after T_ paragraphs move. Neither is displayed.
10. **Replay and a fresh build can attach votes differently** on an adopted item that now holds a Drucksache (18/49 item 1 holds 18/2000 and 18/2001): replay keeps `votes: []`. No roll-call vote touches them today.
11. ~~**An annex title not seen yet still drops its Reden silently.**~~ **Completed:** v0.37.0.0 (2026-11-12). An annex holding Reden now needs a named rule (`ANNEX_EXCLUSIONS`) or the Zu-Protokoll title, else the sitting is refused.

**Why:** Each is a wrong refusal message or an unguarded rule that a later edit could break without a failing test.

**Context:** `scripts/validate_dip_protocol.py` `adopt_reden_outside_tops`, `no_api_fields`, `ZU_PROTOKOLL_ANNEX`; tests in `tests/test_reden_outside_tops.py`, `tests/test_written_top_association.py`.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Speaker markers outside any `<rede>`: what the code review left open (2026-11-22)

**What:** Findings of the 2026-11-22 code review of the loose-marker build (`mark_loose_markers`, ADR 0004 amendment of 2026-11-22 on markers outside any `<rede>`). No current input reaches items 1 to 3 or 5; item 4 predates the build.
1. **The owner checks compare the raw Redner-ID.** `owner_id()`, the `printed` check and the `wrap` owner in `mark_loose_markers` read `redner.get("id")` as printed; `mark_name_speakers` compares through `redner_key`. A marker printing its id with spaces or several ids would stop the run on a correct entry ("listed as own words, but …", "a moved run must open with the owner's words"). Compare through `redner_key` / `derive.first_redner_id`.
2. **Loose ordinals are keyed by `id()`** (`loose_marker_ordinals`), read before `exclude_annex_reden_in_verlauf`, `adopt_reden_outside_tops`, `mark_name_speakers` and the other tree edits. No pass frees a TOP-level marker today; if one ever does, a new `<p klasse="redner">` can reuse the address and be placed by another marker's entry. Store the ordinal on the element (an attribute, as `top_source` is).
3. **A loose marker with no Redner-ID can never be listed.** Loose kinds must pass the digits-only `REDNER_ID_RE`, but `mark_loose_markers` compares the entry with `printed or ""`, so such a marker refuses its sitting and `UNLISTED_LOOSE_MARKER_FIX` asks for an entry `_check` rejects. Allow an empty `redner_id` for `loose_sitzungsleitung` and `loose_remark` (as `NAME_KINDS_WITHOUT_SPEAKER` does), or say in the refusal that a code change is needed.
4. **The guard covers only markers standing directly in a source TOP.** A marker directly in `<sitzungsverlauf>` or `<sitzungsbeginn>`, or one `mark_name_speakers` creates directly in a TOP, is not in `loose_ordinals`: nothing reads it and nothing refuses it. Refuse (or count) any `p[@klasse='redner']` left outside a `<rede>` in a non-Fragestunde container after placement. Census the 806-sitting store first.
5. **`marker_ordinal` holds three kinds of number:** the sitting-wide M ordinal (loose procedural diagnostics), the N ordinal (name diagnostics), and the marker's place in its `<rede>`. Loose and name diagnostics both carry `source_rede_id: None`, so M3 and N3 of one TOP look alike. Nothing reads the field today. Emit `M3`/`N3` or add a field naming the ordinal's space.
6. **A `next` run puts its first marker in front of the host's owner marker** (ship review, Codex, 2026-11-22). Classification and the speaker read the Rede's first marker, so a loose marker printed with other metadata than the owner's (a Fraktion-only label before a minister's Rede, say) would set the Rede's speaker and role. All 23 `next` runs on the 806-sitting store open with `<name>` metadata identical to the host owner's (checked 2026-11-22), so nothing moves today. Insert the run after the owner marker, or refuse a run whose first marker's `<name>` differs from the owner's.
7. **A `next` run moves turns without the chair text between them** (same review). Two separately granted Zwischenfragen of one asker in one `next` run would merge into one Beitrag, since segmentation never sees the second grant. No `next` run on the store holds a Zwischenfrage (checked 2026-11-22). Refuse a `next` run with a Beitrag kind after its first turn, or keep the chair's grant text with each turn.
8. **A `none` marker inside a wrapped range ends up after the new `<rede>`** (ship review, native adversarial). Its turn stays in the TOP but loses its source position. Nothing reads it today (`loose_procedural` builds its diagnostic before any move); fix it if a consumer ever reads TOP-level order.

**Why:** Items 1 and 3 would stop a run or refuse a sitting on a correct entry; items 2 and 4 are places where words could go uncounted with no refusal; item 5 misleads anyone joining diagnostics to markers; items 6 and 7 would store a turn under the wrong role or merge two Beiträge on an entry the store does not hold yet.

**Context:** `scripts/validate_dip_protocol.py` `loose_marker_ordinals`, `mark_loose_markers`, `parse_protocol_xml`; `scripts/reviewed_units.py` `_check`; tests in `tests/test_loose_markers.py`.

**Effort:** S each (item 4: M with the census; items 6 and 7: S, with a test each)
**Priority:** P3 (item 4: P2, before the first `--publish`, if the census finds such markers)
**Depends on:** None

### Rede reconciliation (coverage gate PR 1): what it leaves open

**What:** The reconciliation in `parse_protocol_xml` (plan `docs/plans/coverage-gate-w1-w2.md`) leaves these, all predating it:
1. **Dead `unplaced` path.** `speech_kinds.fragestunde_turns` never sets `speaker = "unplaced"`, so `unplaced_turn_count` is always 0 and the summary key it feeds says nothing. Remove the path or make it fire for a marker that names no one.
2. **`derive.SprechrolleError` escapes `build_report`.** It subclasses `Exception` (`derive.py:309`), so an unmapped Sprechrolle raised inside the parser leaves a fresh build without `source_rejected`. The offline reparse already catches it.
3. **Marker-level losses inside a stored Rede are not reconciled:** other speakers' segments in an annex Rede (`_nested` in `written_contributions`), segments with no text, and the later markers of a merged Zwischenfrage, which keep no unit id. Markers standing directly in a TOP that is not a Fragestunde belong to no `<rede>` and are not counted either. The PR 1 corpus run (2026-11-12, 718 held sittings) counted 50 such markers in 24 sittings, against 16,389 Fragestunde markers; the ones read were a Redner's short reply outside any `<rede>`, such as accepting a Zwischenfrage ("Ja, gerne.", 19/114 TOP 1, 20/9 TOP 7, 21/24 Einzelplan 23), but the longest run to 292 words (median 8, about 1,750 in all). The list per sitting (TOP and marker count) is in the plan's "PR 1 validation". **Recounted 2026-11-22 on the 806-sitting store** ([loose-speaker-markers.md](docs/plans/loose-speaker-markers.md)): 74 markers in 31 sittings and 19,686 words, of which 23 are whole WP 18 Reden. None is stored. The 1,750 counted only up to the first `<kommentar>`. **Built 2026-11-22** (owner's answers of that day, ADR 0004 amendment "speaker markers outside any `<rede>`"): each marker is placed by a `loose_*` entry of `scripts/reviewed_units.json`, and an unlisted one refuses its sitting. The TOP-marker half of this item is done; the other losses named here stay open.
4. **The Fragestunde marker check guards only future edits.** `parse_protocol_xml` compares the direct `<p klasse="redner">` children of the TOP with the turns `fragestunde_turns` opened from the same children, and that function appends one item per marker or raises, so the check cannot fire today. No tree edit moves a Fragestunde marker, so a raw-tree count would give the same number. Keep it as a guard on `fragestunde_turns`, or count markers that open a turn with text if an empty turn should become visible.
5. **Pass 1's duplicate-id guards are unreachable.** `raw_rede_inventory` now refuses any repeated `<rede>` id before pass 1 runs, so the `sum(r.get("id") == … for r in redes) == 1` checks in the `reply`, `resumed` and `unique_next` rules, and the last-wins `by_id` dict, never see a duplicate. The two `test_a1_followups.py` duplicate mutations now expect the inventory's message. Remove the guards or turn them into asserts.
6. ~~**A raw `<rede>` id shaped like a split part could hide an unread Rede.**~~ **Done 2026-11-18:** `raw_rede_inventory` refuses a source id containing ":" (`test_a_source_rede_id_with_a_colon_refuses`); none of the 801 cached XMLs trips it.
7. **The 19/115 continuation rule matches any title starting "Zu der Abstimmung über".** `ANNEX_EXCLUSIONS` `paragraph_31_continuation` (`zu der abstimmung über .+`) was written for the second block of 19/115's §31 declarations and matches only that block in the 718 held sittings, but a future annex with such a title would drop its Reden without the review the table asks for. Pin it to the observed title, or require that the block follow a §31 block in the same `anlage`.
8. **`record_status`'s "has two statuses" error names no sitting.** Every other reconciliation message starts with wp/nr; the online and offline callers prefix the document number, but `extract_demo_fixture.py` does not. Pass the sitting in. (Held back 2026-11-18: the change makes `sitting` a parameter of `record_status`, and one caller is `exclude_annex_reden_in_verlauf`, which another branch of that night's batch was editing. The other callers are `written_contributions` (has `root`) and three in `parse_protocol_xml` (has `sitting`); the call in `exclude_annex_reden_in_verlauf` runs first on an empty dict with ids the inventory made unique, so it cannot raise today. Update `tests/test_rede_reconciliation.py`'s direct call too.)
9. ~~**The pre-gate skips two parser test files when only `validate_dip_protocol.py` changes.**~~ **Done 2026-11-18:** both are in the mapping.
10. **"nested contribution needs a source rede id" is unreachable.** `raw_rede_inventory` refuses every `<rede>` without id outside an annex before the walk, and the walk reads only TOP Reden, so the check at `validate_dip_protocol.py:1891` never fires. `report.md`'s list of classes that did not occur still names it as `nested_needs_source_id` (the W1 audit script that classified it is retired with PR 2). Remove the check or turn it into an assert.
11. ~~**The W1 `preflight.json` writes the median share as an unrounded float** (`0.017099999999999997`): `statistics.median` averages two rounded shares. Round it in `fetch_and_audit.py`'s `summary()`.~~ **Moot:** coverage gate PR 2 retires `fetch_and_audit.py`; `preflight.json` stays as W1's record.

**Why:** Each is below the `<rede>` grain the coverage gate is defined on, or a refusal path that predates the change; CLAUDE.md sends them here.

**Effort:** S each
**Priority:** P3
**Depends on:** None

### T4 parser rules for 18/158 and 19/13: what they leave open (2026-11-15)

**What:** The two rules of #166 (v0.46.2.0, `docs/source-errors.md` E9, E10) leave these:
1. ~~**`scripts/compare_cpp_bt.py` will list 18/158's 37 declarations as `in_top_other`.**~~ **Done 2026-11-18 (T4 M4):** it did, and the 37 are now in `scripts/cpp_bt_known_differences.tsv` with E9 as the reason.
2. **The 18/158 rule needs the annex number to match.** In 18/212, 18/237, 19/71, 20/66 and 20/73 the Inhaltsverzeichnis numbers its "Anlage" blocks differently from the `<anlage>`s (18/212's "Anlage 8" lists the Reden of Anlage 10), and 18/221 writes "Anlage16"; their Reden all stand in the annexes, so nothing is lost. A future sitting with both an offset and Reden printed in the Sitzungsverlauf would store those Reden as Reden without a word. Refusing a Sitzungsverlauf `<rede>` that the Inhaltsverzeichnis lists under any "Anlage" block the rule does not place would make that visible; no sitting of the 802 does it today.
3. **Eight other headings split a word** (E10's list, all WP 19 and all stored). They decide no count, but the pages print them as the source does, and `title_matches` loses the split word ("Bun desregierung" in 19/69) when it scores a heading against a DIP title. Fix the display with a general join only if one can be found that the 38,011 headings of the 802 sittings do not contradict.
4. **The moved declarations leave the Fragestunde asker candidates** (code-review, 2026-11-16). `exclude_annex_reden_in_verlauf` removes the `<rede>`s before `speech_kinds.asker_candidates(root.iter("redner"))` runs, so their markers no longer count as candidates, while § 31 declarants in a real annex still do. 18/158 has no Fragestunde, so nothing moves today. In a future sitting with both, a read-out question could get a different `mp_id`, or none, than it would if the same declaration were printed in an annex. Build the candidates before the move, or collect the moved markers and pass them in.
5. ~~**`heading_formats` rebuilds the unspaced prefixes on every call**~~ **Done 2026-11-18:** `speech_kinds._UNSPACED_BEFRAGUNG_PREFIXES` is a module constant.
6. **Three walks map a rid to its Inhaltsverzeichnis block** (code-review, 2026-11-16): `exclude_annex_reden_in_verlauf` (later block wins), `adopt_reden_outside_tops` (drops untitled blocks, refuses two different remaining labels, and groups a run by `toc_block_label`, not by block) and `parse_protocol_xml`'s `rid_pages` merge over `parse_toc`'s blocks (refuses a rid two blocks list at different `{page, quadrant}`, since 2026-11-18). Inside one block `parse_toc` still keeps the last xref of a rid without comparing (item 6 of "One rule for which Inhaltsverzeichnis block a Rede belongs to"). One shared helper would let a fix to one reach the others.
7. ~~**The empty-TOP cleanup also drops TOPs that were empty in the source**~~ **Done 2026-11-18:** `exclude_annex_reden_in_verlauf` removes only a TOP it took a `<rede>` from and left childless. Parsing the 801 cached XMLs with the old and the new rule gives the same TOP list in every sitting (only 18/158 triggers the rule; the childless TOPs of 21/18, 21/28, 21/42, 21/45 and 21/93 are untouched by both).

**Why:** None moves a figure of the 718 stored sittings or of the two sittings the rules are for; CLAUDE.md sends them here.

**Effort:** S each
**Priority:** P3
**Depends on:** T4 storing 18/158 (item 1)

### Vote links: the Vorgang-level side of patterns B and C

**What:** PR C1 fixes patterns B (procedural motions) and C (a one-page boundary overlap) for the vote rule only. `agenda_item_documents` still gives Zusatzpunkt 12 of 19/105 49 Drucksachen, ZP 5 of 19/37 7 and ZP 14 of 20/109 10 through the `mitberaten` lists of Geschäftsordnungsanträge, and 32 TOP–Vorgang assignments in 17 sittings rest on a DIP position that touches the TOP on one page while covering another on more [measured offline on the 806 cached reports, 2026-11-21, docs/plans/vote-pr-c.md section 8]. Fixing them means making the DIP position assignment replayable (it runs online only; a replay keeps every DIP field) and moves documents, bill pages and Politikfelder.

**Why:** A TOP that only voted on putting an item on the agenda is shown as dealing with its Drucksachen, and Politikfelder follow them.

**Effort:** M
**Priority:** P2
**Depends on:** vote PR C; best with "Printed Drucksachen are read only from links", which also moves `agenda_item_documents`

### Printed Drucksachen are read only from links

**What:** `validate_dip_protocol.extract_drucksachen` reads a TOP's Drucksachen only from `<a>` elements. All 481 WP 18/19 files and 119 of the 214 WP 20 files (20/1 to 20/116, plus 20/139, 20/201 and 20/212) print them as plain text in `T_Drs` paragraphs: 20/11 prints 10 under its TOPs. So these sittings have `xml_drucksache_count` 0 and no `agenda_item_documents` row with `source = xml`, and their vote links rest on DIP Vorgang positions and titles alone (all 174 `basis = drucksache_xml` links are in WP 20 from 20/120 on, 82, and in WP 21, 92). Read the numbers from `T_Drs` text as well, behind the host filter, then count how many TOP Drucksachen and vote links it adds and check them. A rule change moves `agenda_item_documents` and possibly `agenda_item_votes`, so it goes with or after vote PR C and its review.

**Why:** The XML holds the TOP-to-Drucksache link the store leaves out for 600 sittings. DIP covers much of it (2,918 of the 5,010 WP 18 and 19 TOPs, 58%, have a Vorgang link), but not where DIP assigns no position. Found by T4 step 2 (2026-11-18). It predates T4 and hits kept and restored sittings alike.

**Votes with an obvious TOP and none linked (vote PR C, 2026-11-21).** The plan's second reviewer found about 25 of the 60 votes still without a TOP after PR C1 that have one plainly, from the chair's call: 346–351 (18/115, TOP 13 and TOP 18), 417 and 418 (18/190), 282 (18/42, TOP IV), 298 (18/47), 630 and 631 (19/126), 648 and 650 (19/137), 490 (19/4), 767–770 (20/28), 780 (20/42), 800 (20/54), 840 (20/97), 814 (20/66). None is a wrong link; each is a missing one, mostly where WP 18/19 print Drucksachen as plain text. Reading `T_Drs` text should link most; each new link needs its own review rows (`scripts/vote_link_review.py`, then `--entries`). Also a known gap of step 2: when two headingless sections name a vote's Drucksache, it does not fire and the vote stays on the joint debate TOP as a plain `match` the release gate does not see (none on the store).

**Effort:** M (human ~1 day / CC ~1 h, plus the re-measure)
**Priority:** P2
**Depends on:** vote PR C ("Check that vote links are right")

### A debate marker paragraph's own words are dropped for the Redner

**What:** Outside the annexes, `speech_segments(inline=False)` reads no text from a speaker marker of the Rede's own writer, so words the XML prints after that label are lost. Two held debate markers carry such words (measured 2026-11-30 on the 806 held files, leaving out 18/158's excluded § 31 annex): 18/222 `ID1822204600`, whose stored Erwiderung lacks "Ich glaube, ich habe auch nicht gesagt – –", and 19/30 `ID193001800`, whose stored Rede lacks the "Ja." of a resumption marker. Both are the source error of docs/source-errors.md C6 (spoken words that the XML also puts in `<fraktion>`). Older than the fix that reads a written Rede's whole marker paragraph (speech rule 21), which does not reach this path. Fix: read `marker_words` for the writer's own markers on both paths, test first, check the print, bump `speech_kinds.VERSION` and report the moved texts.

**Why:** Stored text and word counts of two units are short.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Docs still name speech rule 20 after the bump to 21

**What:** `speech_kinds.VERSION` is 21 (a written Rede keeps its whole marker paragraph), but `README.md:311` ("Speech rules are version 20; since 15 …, since 16 …, since 20 …") and `docs/project-documentation.md:730` ("The speech rule is version 20") still name 20, and neither says what 21 changed. `docs/data-methods.md:159` also says "Zählregel 20", but that one labels the rule its CPP-BT figures were measured under and stays true until those are re-measured. Found in the review of the marker-paragraph change (077721e). Fix: set both statements to 21 and add "since 21 a written Rede's marker paragraph is read whole".

**Why:** A reader or operator checking a store against the docs is told the wrong current rule.

**Effort:** S
**Priority:** P3
**Depends on:** None

### `elem_text` leaving out page anchors has no replay of the moved texts

**What:** `elem_text` (`scripts/validate_dip_protocol.py`) now leaves out what a `druckseitennummer` anchor holds for all 39 callers, not only marker paragraphs, but 077721e measured only the 9 marker-paragraph units. No replay of the 806 held sittings (README "Validate a data correction", `scripts/compare_store_values.py`) reports what else moved: paragraph, heading and name texts and word counts wherever an anchor sits inside an element. Found in the review of the marker-paragraph change; the worktree had no store copy to replay on. Fix: replay on a copy of the reference store, report the moved units with old and new values in the PR, and bump nothing further (speech rule 21 already covers it).

**Why:** The pre-release rule asks for old and new values whenever a change moves a figure; none is on record for this one.

**Effort:** S
**Priority:** P3
**Depends on:** None

### The label readers still read the `<redner>` tail alone

**What:** `marker_words` reads a marker paragraph across inline elements (label colon in the `<redner>` tail or the tail of an interrupting element), but three readers of the label still take the `<redner>` tail only: `speech_kinds.py:497`, `validate_dip_protocol.py` `_REDNER_LABEL_RE` use (about line 762) and the `partition(":")[0]` at about line 2267. For `Name (<i>SPD</i>): Text` they see `Name (`, so they find no colon or no label match, while `marker_words` returns "Text". No held file is known to print a label this way (not measured). Fix: measure on the 806 held files; if any label holds an inline element, give the three readers one shared label-text helper next to `marker_words`, test first, and report the moved units.

**Why:** A latent disagreement over where a label ends; it would misclassify a marker only for an unusual XML shape.

**Effort:** S
**Priority:** P3
**Depends on:** None

### `elem_text` anchor skipping is tested only through marker paragraphs

**What:** `elem_text` now leaves out what a `druckseitennummer` anchor holds (`_printed_text`) for all 45 callers, but the only new test (`test_a_written_rede_keeps_what_follows_an_inline_element`) exercises it inside a marker paragraph. Add a test with an anchor inside an ordinary Rede paragraph and one inside a TOP heading paragraph, each checking that the page number is no word and that the anchor's tail stays.

**Why:** A later change to `_printed_text` (for example dropping the anchor's tail) would alter paragraph and heading text with no test failing.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Reden whose Inhaltsverzeichnis entry prints no page

**What:** After the repeated-title fix (2026-11-17, v0.46.8.0), 416 of 61,284 stored Reden in 7 sittings still have no `source_page` [measured: offline replay of the 801-sitting reference store]. 20/97 (152), 20/210 (134), 19/161 (106) and 20/7 (14) list every Rede in the Inhaltsverzeichnis with an empty page (`<xref pnr="" div="">`, `<seite/>`); 20/85 (5), 19/18 (4) and 19/33 (1) print Reden the Inhaltsverzeichnis does not list.

**Why:** A Rede with no page has no citation, and a TOP whose Reden all lack one has no page range for DIP's position matching (36 TOPs with Reden have none).

**Context:** `validate_dip_protocol.py` `parse_toc` / `rid_pages`. The Sitzungsverlauf carries `<a typ="druckseitennummer">` markers, which `written_contributions` already reads for annex Reden (`annex_pages`); the last marker before a `<rede>` could stand in when the Inhaltsverzeichnis has no page. Check the quadrant (the marker has none) and report moved figures.

**Effort:** S
**Priority:** P2
**Depends on:** None

### One rule for which Inhaltsverzeichnis block a Rede belongs to (v0.46.8.0 ship review)

**What:** Findings from the v0.46.8.0 ship review of `parse_toc` / `adopt_reden_outside_tops`. All are latent: none occurs in the 801 stored sittings.
1. ~~**A Rede listed at two different pages gets the later block's page, with no refusal.**~~ **Done 2026-11-18:** the `rid_pages` merge refuses a rid two blocks list at different `{page, quadrant}`; across the 801 cached XMLs none refuses and every parse is unchanged.
2. ~~**`adopt_reden_outside_tops`' "before" scan is cubic.**~~ **Done 2026-11-18:** it tracks the first disallowed element directly.
3. ~~**One item's run splits into several adopted TOPs.**~~ **Done 2026-11-18:** runs are compared by `toc_block_label`.
4. ~~**An untitled block beside a titled one gives a confusing refusal.**~~ **Done 2026-11-18:** empty labels are dropped before counting, and the Rede takes the titled block's label.
5. The three rid → block walks (item 6 of "T4 parser rules for 18/158 and 19/13") were the common cause of 1 and 3, both now closed in place; one helper with one ambiguity rule is still open there. 18/89 is a third sitting with Reden outside a TOP (15, adopted as "Zusatztagesordnungspunkt 4"); `docs/data-methods.md` and `docs/source-errors.md` C7 name it since v0.46.8.0, but the `adopt_reden_outside_tops` docstring still names only 18/44 and 18/49, and "Give the agenda items of 18/49 and 18/44 adopted from the Inhaltsverzeichnis their DIP links" should check whether 18/89's adopted item lacks its DIP links too.
6. **A Rede listed twice in one block at two pages still takes the later page, with no refusal** (review of `todo/parser-toc-reconcile`, 2026-11-18). Item 1's refusal compares blocks only; inside one block `parse_toc` writes `rid_pages[rid] = page_ref` per xref, so a block listing Rede X at 100 A and again at 200 B would cite 200 B. Measured 2026-11-18 with a scratch script: none of the 801 cached XMLs lists a rid twice in one block at different `{page, quadrant}`. Fix: the same `setdefault`-and-compare refusal in `parse_toc`'s xref loop (it needs the sitting for the message, or raise a bare message the caller prefixes), with a doctored-18/44 test beside `tests/test_reden_outside_tops.py`'s two-page case. The v0.46.30.0 red team adds a mixed case the cross-block check also misses: block A lists X at P1 then P2 and block B lists X at P2, so P1 is lost without a refusal. The in-block refusal closes both.

Left by the v0.46.30.0 /ship review (red team, native adversarial reader; Codex adversarial and structured were clean). All latent: none occurs in the 801 cached XMLs.
7. **On replay the new two-pages refusal names the wrong fix** (red team and native adversarial). It is a plain `ValueError`, so `reparse_cached_xml` (`scripts/build_site.py`, the `except (dip.ET.ParseError, OSError, UnicodeDecodeError, ValueError, derive.SprechrolleError)` branch) prints "is not the Plenarprotokoll XML of … delete corrupt XML and run --fetch-xml again", and a re-fetch returns the same file. The existing `adopt_reden_outside_tops` refusals (no entry, two titles, Rede after a TOP or other element) print the same wrong advice. Online all of them are a correct `source_rejected`. Fix: one source-shape exception (or `ReconciliationError`) for these refusals, caught apart in `reparse_cached_xml` with a `fix=` that points to `docs/source-errors.md`, plus a test of the printed line like `test_rede_reconciliation.py`'s "names itself, not a corrupt file". Deferred at ship by the AUQ adjudicator (wording on a path no input reaches).
8. **Grouping by label could fuse two different items that share a title.** Since item 3, two adjacent runs under, say, two separate "Zur Geschäftsordnung" blocks become one adopted TOP. That is right for a "(Fortsetzung)" listing, which is what 18/44, 18/49 and 18/89 show (their parse is unchanged), but a future sitting with two real same-titled items would get one. Option: merge across blocks only when the later block is a continuation (no Drucksachen of its own, or "Fortsetzung" in its title), else refuse.
9. **Untitled blocks.** A Rede listed in an untitled and a titled block now takes the titled label, with nothing proving the untitled block belongs to that item; a Rede listed only in untitled blocks refuses with "no Inhaltsverzeichnis entry", which is false (it has an entry without a title). No stored block is untitled. Name the untitled block in the message, or refuse whenever a listing block is untitled.
10. **The two-pages compare is exact and covers every xref.** `{page, quadrant}` is compared as parsed: the quadrant from `div` or `<seitenbereich>` is not stripped or case-folded, so "A" against " A" would refuse a sitting over nothing, and `parse_toc` keeps every `xref` with a `rid` whatever its `ref-type`, while the message says "Rede". Normalise the quadrant and limit the check (or the wording) to Rede xrefs.
11. **Alternating labels give two adopted TOPs with one `top-id`** (predates v0.46.30.0). Runs X, Y, X under `<sitzungsverlauf>` produce three TOPs, two of them `top-id` X, and nothing downstream refuses a repeated `top-id`. Decide whether a repeat should refuse.
12. **The colon refusal also covers annex Reden**, which `split_nested_reden` never splits, so it is broader than the rule needs (0 of 85,352 source ids contain a colon). `raw_rede_id("annex:1:2")` would return "annex"; no caller passes an annex key to it today.

**Why:** Item 1 would put a wrong page into a citation without a refusal if a future sitting listed one Rede at two pages; the rest are cost and clarity.

**Context:** `scripts/validate_dip_protocol.py` `parse_toc`, `parse_protocol_xml` (the `rid_pages` merge), `adopt_reden_outside_tops`, `toc_block_label`. Deferred under CLAUDE.md "Review findings: fix now or defer" (latent, no current input reaches them).

**Effort:** S
**Priority:** P2
**Depends on:** None

### Fraktion check and vote binding: what the v0.46.9.0 ship review left open

**What:** Findings of the v0.46.9.0 ship review of `derive.printed_fraktion` and the vote re-scope. None moves a figure of the 801 cached sittings.
1. **An unknown `<fraktion>` stops the whole online update, not one sitting** (native adversarial; owner decision). `printed_fraktion` raises inside `parse_redner`; online that becomes `DipError(source_rejected=True)`, which `build_dossiers_with_progress` re-raises (D4), so a scheduled update keeps failing until code changes. 126 `<redner>` in the cached XML print values the check would refuse ("zur Geschäftsordnung" ×58, "Erklärung nach § 29/30/31 GO" ×46, "BÜNDNIS 90/" ×3, "DIE LINKE T", ...), all in the Inhaltsverzeichnis, the Rednerliste or an unread annex today. Decide: refuse the build (today), or skip the sitting onto the exclusion record with a reason.
2. ~~**On replay the refusal names the wrong fix**~~ **Done 2026-11-18:** `reparse_cached_xml` and `build_report` catch `UnknownFraktionError` apart and name `derive._SPELLINGS` and `docs/source-errors.md` (`derive.UNKNOWN_FRAKTION_FIX`). Online it is still a source refusal that stops the run (item 1 decides that). The dev tools `check_withhold_one.py` and `extract_demo_fixture.py` still show it as a traceback.
3. **The colon rule is general:** any "<known name>:<anything>" reads as the name ("fraktionslos: AfD" → fraktionslos). The two real cases (18/222, 19/30) are spoken text. Limit it to known shapes if a second label ever appears.
4. **A replay cannot undo an old re-scope:** `interpret_sitting_votes` seeds `result_scope` from the stored copy and `_read_contradicted_official_result` only narrows, so a vote an older parser re-scoped on a title alone keeps `proposition` until a fresh fetch. Only 990 is re-scoped today, on the chair's evidence.
5. **`speech_kinds._fraktion` still reads the raw `<fraktion>`** (asker candidates, the Kurzintervention check), so a C6-shaped value there would give another party key than the stored one. No Fragestunde or Kurzintervention unit carries one.
6. **A page with no Enthaltungen figure cannot bind a DIP decision** whose tally ends in ":0" (`tally_of` reads the missing count as unknown, by design). Say so in `docs/project-documentation.md`, or read a missing trailing count as 0 only when Ja and Nein are given.
7. ~~The comment above the two new `derive._SPELLINGS` entries describes the code before they were added.~~ **Done 2026-11-18.**

**Why:** 1 decides whether one garbled source value can stop the data updates; the rest are wording and latent edges.

**Context:** `scripts/derive.py` (`printed_fraktion`, `_SPELLINGS`), `scripts/validate_dip_protocol.py` (`parse_redner`, `dip_decision_evidence`, `_read_contradicted_official_result`, `interpret_sitting_votes`), `scripts/build_site.py` (`reparse_cached_xml`, `build_dossiers_with_progress`), `scripts/speech_kinds.py`. Deferred under CLAUDE.md "Review findings: fix now or defer".

**Effort:** S
**Priority:** P2
**Depends on:** item 1 needs the owner's choice

### Which text stands for a "Neudruck eines Redebeitrages"

**What:** 19/35 reprints a Rede of Birgit Malsack-Winkemann from 19/34 (`ID193402300`), 19/45 one from 19/44. Both stay out of the store, so the original is what counts. The reprint is not a small correction: the texts of 19/34 and 19/35 match at a ratio of 0.65 [measured: `difflib`], and the order of arguments changes.

**Why:** A reader citing the 19/34 Rede gets the text the Bundestag later replaced, with no note. 19/44 is among the excluded sittings, so that original is not held at all.

**Context:** Owner decision: keep the first print, show the reprint as the text, or keep both. Other reprint titles ("Neudruck: Antwort", "Technisch bedingter Neudruck der zu Protokoll gegebenen Rede") hold no `<rede>` in the 716 files and were not read.

**Effort:** S
**Priority:** P3
**Depends on:** the coverage gate, for 19/44

### Take namentliche Abstimmungen from the official XLSX instead of the chart markup

**What:** `parse_roll_call_list_page()` / `parse_fraction_votes()` (`scripts/validate_dip_protocol.py`) read `data-chart-values` from bundestag.de HTML: four numbers (Ja, Nein, Enthaltung, nicht abgegeben) summing to the seat count, and `vote_counts_from_csv` keeps only the first four numbers it finds. The Bundestag also publishes one XLSX per namentliche Abstimmung (list: `/ajax/filterlist/de/parlament/plenum/abstimmung/liste/462112-462112`, e.g. `https://www.bundestag.de/resource/blob/1217428/20260925_3-xls.xlsx`) with columns `Wahlperiode, Sitzungnr, Abstimmnr, Fraktion/Gruppe, Name, Vorname, Titel, ja, nein, Enthaltung, ungültig, nichtabgegeben, Bezeichnung, Bemerkung`. Ingest that instead (or alongside), store ungültig as its own Stimme value and keep Bemerkung.

**Why:** Ungültig is an official Stimme value we cannot represent; if it ever occurs, the chart numbers either hide it or shift it into another category, silently. Bemerkung gives the stated reason for some uncast Stimmen (30 most recent votes, 2026-09-25: "gesetzlicher Mutterschutz" 42×, "Geburt eines Kindes" 1×), which the site could show next to "nicht abgegeben". The XLSX also carries Sitzungnr/Abstimmnr, a sturdier join to the Sitzung than matching by date.

**Context:** Sample of 30 XLSX files (18,895 Stimmen) had zero ungültig, so today's counts are not wrong in practice; this is about not being able to tell. HTML scraping of the filterlist also breaks whenever bundestag.de changes its markup.

**Prerequisite (A3 review D7, 2026-10-19): page the Namenslisten list.** What: page the Namenslisten list beyond offset 0 so every vote back to WP 18 gets its XLSX link. Why: 10 of 619 stored votes link an XLSX (fresh store, 2026-11-14), and no WP 18/19 vote will. Context: `validate_dip_protocol.py:2931` fetches only `offset=0&limit=200`; offsets 200 and 400 reach 2022 and 2019. Depends on: none.

**Effort:** M
**Priority:** P3
**Depends on:** None

### Parse the "Entschuldigte Abgeordnete" appendix of each Plenarprotokoll

**What:** Every Plenarprotokoll XML has an `<anlage>` headed "Entschuldigte Abgeordnete" (confirmed in 21/84) listing the MdBs excused for that Sitzung. Parse it into a per-Sitzung, per-MdB table and show "entschuldigt" next to a Stimme "nicht abgegeben" where it applies.

**Why:** It is the only published statement about an MdB's absence (CONTEXT.md: entschuldigt). Without it the site can only say "nicht abgegeben", which readers may still read as skipping the vote.

**Context:** Needs the Person identity merge to map listed names to MdBs (the appendix gives names and Zusammenschluss, check whether it carries redner ids). Never derive "anwesend" from it: not being excused does not mean present.

**Effort:** M
**Priority:** P3
**Depends on:** None

### Persist per-sitting acquisition state in the store (`protocol_acquisition`)

**What:** A `protocol_acquisition(protocol_id, component, state, fetched_at)` table written at persist time from each report's acquisition states (votes: `acquisition_state` as consumed by `render_vote_summary`; XML parsed or not; AI summaries), exported with the Daten CSVs; the facts engine and the Daten page read it instead of re-deriving it.

**Why:** The store cannot tell "no roll-call vote happened" from "votes were not fetched"; the state lives only in the report JSON. The facts engine (A1) gates week completeness from the in-memory `entries` and A0's replay re-derives the same map from the cached JSON, so two derivations of "complete" exist and can drift, and the download keeps a silent gap. Chosen at the eng review 2026-09-19 (D10: gate from entries now, schema later; D17: record).

**Context:** Needs a stable state vocabulary per component (`complete`, `partial`, `failed`, `not_requested` already exist for votes in `scripts/features/votes.py`). Natural B / Daten-pilot item.

**Update 2026-09-24 (v0.6.0.0 ship, adversarial review):** the D10 gap this item exists to close now has a concrete repro. `week_is_complete()` (facts.py) only iterates `week.protocols` - the protocols actually present in the store - so a sitting whose dossier fetch fails (`build_dossiers_with_progress`'s `dip.DipError` -> `continue` path, a real path, not synthetic) is invisible to the completeness check rather than failing it. Repro: seeding 1 of several expected sittings for a period yields `complete=1, publishable=1`. Self-heals once the missing sitting is later acquired (`compute()` recomputes fully every build), but a wrong winner can publish and poison later baselines before that happens. Flagging the repro here in case it changes the priority math — see the database state review update below, which raises this to P2.

**Update 2026-09-24 (database state review):** raised to P2. Since A1 shipped, the facts engine publishes on every build, so this is now a live path to a wrong published card, not a hypothetical. A cheaper first slice than the full table: have `build_dossiers_with_progress` record the protocol ids it skipped on `dip.DipError`, and make `week_is_complete()` fail any week containing one.

**Update 2026-09-29 (fix-votes-completeness):** the repro above is fixed. Facts periods are judged against the DIP catalog (`facts.sitting_gaps`, `period_gaps`), so a sitting whose dossier failed or was never built keeps its period incomplete, and reports without acquisition metadata count as unknown. What remains for this item is the duplicate derivation of "complete" (build entries vs the cached JSON) and the silent gap in the Daten download, so priority drops to P3.

**Effort:** M
**Priority:** P3
**Depends on:** None (A1 works without it)

### Line-by-line audit of the ingestion modules

**What:** Review `scripts/validate_dip_protocol.py` (XML parsing, roll-call scraping, DIP enrichment) and `scripts/abgeordnetenwatch.py` line by line, adding fixture tests for every parse branch that has none. Include the roll-call `fetch_html` path, which has a 60 s timeout but no retry/backoff, unlike `ApiClient.get_json`.

**Why:** `docs/audit-remediation-plan.md` (2026-08-18, "fog of war", Task 8) named these two modules, then at 56% and 40% coverage, as never audited, and they do all the acquisition and identity work. The `SPDSPD` doubled-`<redner>` bug under `parties.name` is the kind of source quirk such an audit finds. No evidence it was done, and it was never mirrored here.

**Effort:** M
**Priority:** P3
**Depends on:** None

### Export robustness gaps found by the codebook review

**Done in v0.26.0.0 (#123):**
- (1) The publish step undoes the generation swap on any failure after it.
- (2) `validate_public_output` also scans the export's DATA.md and datenstand.json.

Open: (3) and (4) below.

**What:** (3) Smaller: authored-input and licence-layer errors surface only after the store copy and CSV pass (pre-validate the dictionary shape and the licence doc's `## ` section first); `render_daten_recipes` defaults `data_base_url` (make it a required keyword); `_recipes_hash` raises a raw `KeyError` for an old-shape caller recipe; ~~decide whether recipe CSVs keep formula-leading text unchanged~~ recommendation recorded 2026-10-31 (see "CSV formula injection" below, owner decides). (4) Found in /ship runs 4 and 5 (2026-10-30/31), none reachable with today's inputs: export `RuntimeError`s (dictionary drift, recipe failure, copy failure) escape `main()` as a traceback after the store was persisted, so no site renders (pre-existing pattern; run the dictionary check against the source schema before the copy and decide whether `main()` turns them into `data_export_error`); recipe definitions are checked one way only (a definition with no SQL column passes); `_protocol_wahlperiode` accepts Unicode digits; `_demote_headings` treats a fence line with an info string inside an open fence as a close, ignores 1–3-space-indented fences and setext headings, and `_license_notice` has the same edges; `_PLACEHOLDER_RE` rejects legitimate text (`XXX-Straße`, `??`) and `_authored_text`'s bare minimum length 8 rejects short units such as „Anzahl“ (name it or drop it); ~~`_write_recipe_csv` writes `str()` of a BLOB; recipe with duplicate output column names collapses; `_md_cell` leaves `\r`; DATA.md licence line „..“ and names only `--data-license`~~ Done 2026-10-31 (branch `fix/todo-batch-3-export-output`): a BLOB or a repeated recipe column name now raises a `RuntimeError` in the CSV writers (no store column or recipe has either; float cells keep Python's shortest round-trip repr, which is exact), `_md_cell` turns CR and CRLF into `<br>`, the licence line names both `--data-license` and `$OPEN_PARLAMENT_DATA_LICENSE` and ends in one full stop. A BLOB cell or a duplicate recipe column name now raises a `RuntimeError`, which escapes `main()` as a traceback after the store was persisted (the same pre-existing pattern as the other export `RuntimeError`s; no input today triggers it); floats keep their shortest repr by decision. Follow-up: move the duplicate-name check to the cursor in `export_distribution_data` (before `dict(row)` collapses the rows) once that function is free to edit; today it runs in `_write_recipe_csv`. `_manifest_reusable` keeps an `export_format` parameter that `validate_manifest` overrides with the global; DATA.md's recipe section hard-codes „LIMIT 5“ instead of reading each recipe's limit (D2); ~~`csv.writer(..., lineterminator="\n")` may not quote a bare `\r`~~ Done 2026-10-31: `_write_csv_row` quotes any row holding a `\r` itself (measured: 3.11.15 and 3.13.12 already quote it, so only older patch levels were exposed; a test pins the bytes on every version). Done when each item has a fix and a test, or a recorded decision.

**Why:** Deferred by the owner during the codebook /ship (2026-10-30, decisions D4 and D7). (1) predates the branch and the window is narrow; (2) guards a leak that does not exist today. (4) is latent, cosmetic or naming, deferred under the CLAUDE.md fix-now-or-defer rule (2026-10-31).

**Effort:** M
**Priority:** P2
**Depends on:** None

### Recipe SQL disagrees with the site's own counting rules in edge cases

**What:** ~~(1) r4 and r5 take the "first" sitting by lexicographic `MIN(document_number)` ("21/100" < "21/99"); order numerically (D5).~~ **Done 2026-11-05:** r5 and `_VOTE_PROTOCOL_SQL` (r3, r4, r6) order by Wahlperiode and sitting number. Replay of 716 sittings: r3, r4 and r6 0 rows moved (no vote has TOPs in more than one sitting); r5 278 of 7,925 rows change `erste_drucksache`, for example proceeding 230141 19/21 → 19/5; none of the 278 is in the published LIMIT 5, and all six recipe CSVs are byte-identical, apart from r2's new file name. ~~(2) r4 ranks by `ABS(yes_count - no_count)` with no guard, and the vote parser stores a block without `data-chart-values` as 0:0:0:0 (`validate_dip_protocol.py` pads with 0, `persist_store.py` `int(total.get("yes") or 0)`), so such a vote would rank as the narrowest; `facts.py` already guards with `yes_count + no_count > 0`. 0 such votes in reference export g-c1944485a5d4.~~ **Done 2026-11-05:** already fixed by export format 14: the parser stores a missing total as NULL and r4 filters NULL counts. ~~(3) r3 excludes only `fraktionslos`; the site's Abweichung rule (`derive.vote_abweichler`) also skips the `Unbekannt` group and groups whose member votes do not match the fraction counts (`partial`).~~ **Built 2026-11-14** with "Persist or prove the vote outcome and Abweichler count": r3 counts `vote_members.abweichung = 1`, written by the site's rule; 0 rows moved on the reference store. (4) Check whether the shared „Unbekannt“ speaker record (`resolve_speaker` for an unnamed Redner) reaches `mp_canonical` and so r1/r2; 0 such rows in the reference export. (5) r6 groups on the raw `origin_json` urheber, while the vote panels (`derive.vote_committees`) strip and de-duplicate each name, and its `LIKE 'Beschlussempfehlung%'` is case-insensitive where the site's `startswith` is not; neither differs on today's DIP strings. Each change moves published figures: report old and new rows per the CLAUDE.md pre-release rule. Done when each recipe matches the site rule or DATA.md names the difference, with old/new figures recorded.

**Why:** Found by the codebook /ship runs 4 and 5 (2026-10-30/31); deferred because each would move recipe figures and needs its own measurement.

**Effort:** S
**Priority:** P2
**Depends on:** None

### Export cache key: too broad with git, too narrow without

**What:** `EXPORTER_SHA256` hashes the whole 13k-line `build_site.py` and `commit` carries a hash of the whole tracked diff, so any edit forces a full ~290 MB re-export (D4); rewrite only DATA.md when only the revision or unrelated code moved. In the other direction, with no git (`resolve_commit()` is `None`) edits to `facts.py` (`wahlperiode`, `FACTS_TABLES`) or `persist_store.SCHEMA_VERSION` do not change the key, and DATA.md quotes CONTEXT.md and ADRs 0001/0002 that are not in `codebook_inputs`, so a reused generation can keep a stale DATA.md. Done when the key covers exactly what DATA.md and the CSVs are built from, with a test per input.

**Why:** D4 deferred by the owner on 2026-10-30; the narrow direction was found by the run-5 adversarial review (2026-10-31).

**Effort:** M
**Priority:** P2
**Depends on:** None

### compare_store_values: review notes on the vote figures and the export copy

**What:** Notes from the v0.46.3.0 /gstack-ship review (adversarial pass) and its build. None is a wrong figure on a store the current code builds:
1. ~~One-sided votes are not named.~~ Done in v0.46.14.0.
2. **A re-keyed member reads as two lines.** Members are keyed by `mps.identity_key`, so a person whose key changes between stores shows as "only in old" and "only in new" member rows instead of one move.
3. **Member moves are silent when one side lacks `vote_members.abweichung`.** `member_changes` returns nothing then, and the "N votes ... changed" header counts outcome and count moves only. Unreachable today: schema 13 added the three columns together. Fix: say on which side the member flags are unavailable.
4. ~~Manifest names are joined unchecked.~~ Done in v0.46.14.0.
5. ~~A corrupt `.gz` copy raises.~~ Done in v0.46.14.0.
6. **The copy can be older than the store.** `datenstand.json` names the last export, which can predate the store being compared, as the old glob could. A check against the manifest's source size or mtime would warn.
7. ~~An open store on the exit-2 path.~~ Done in v0.46.14.0.
8. ~~A member-list change reads as an Abweichung move.~~ Done in v0.46.14.0.
9. ~~Orphan member rows drop out silently.~~ Done in v0.46.14.0.

From the v0.46.14.0 /gstack-ship review (specialist and adversarial passes, 2026-11-18). None is reachable by a store the current code builds, or each is wording only:
10. **The one-sided member rows header can be false.** It says "the member list changed, no Abweichung moved", but a re-keyed member (item 2) or an orphan row on one side can carry abweichung 1 in old and 0 in new: a real flag move then reads as a list change. Figures stay right, and the vote still lists under "changed" through `abweichler_count`. Fix: drop "no Abweichung moved", or count the one-sided rows that carry abweichung 1.
11. ~~**Stale docstrings.**~~ Done 2026-11-18.
12. ~~**The vote groups section reads "(all) present -> present" when one store lacks the vote figures.**~~ Done 2026-11-18: the side reads `unavailable`.
13. **Two keys can fold into one.** A `vote_fractions` row whose party has no `parties` row is keyed "None" in the count lines (the member lines print "NULL"), so two such rows in one vote collapse; an orphan `mp_id` equal to another member's `identity_key` would collapse the same way. Unreachable: `party_id` is a NOT NULL foreign key with ON DELETE CASCADE, and 0 such rows exist on the reference store. Fix: key a missing party by `vf.party_id` with a marker, and prefix orphan keys (`mp_id:<id>`).
14. ~~**Every OSError while unpacking the export copy reads "unavailable".**~~ Done 2026-11-18: only `gzip.BadGzipFile`, `EOFError` and `zlib.error` do.
15. ~~**One-sided member rows are not tested past the list limits.**~~ Done 2026-11-18.

The earlier entry here, "compare_store_values cannot find a tagged export's SQLite copy", is done in v0.46.3.0: the copy is the first file of the generation `datenstand.json` names.

**Why:** below the fix-now floor under CLAUDE.md "Review findings" (latent, wording, or predating the change). Found 2026-11-17.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Codebook follow-ups: licence layers and test hygiene

**What:** (1) The CC BY metadata layers (`eigene-metadaten`, `eigene-metadaten-zuordnung`, `eigene-auswertung-uebernommene-quelldaten`) accept `dip`/`bundestag.de` tags, so whether e.g. `mps.identity_key` (built from DIP/XML names) is own metadata rests on authoring judgment; decide per column. (2) Join tables tagged `bundestag.de` may need their own bundestag.de licence layer instead of a DIP one. (3) ~~The Unbekannt party row is not described under `parties.name`.~~ Done 2026-10-31: the dictionary now says it is the project's placeholder for a vote member whose list names no Zusammenschluss. (4) `test_codebook_describes_all_real_columns_and_snapshot_coverage` packs ~40 assertions with negative string pins; `test_codebook_matches_stored_codes_and_period_units` and `test_authored_definitions_distinguish_sources_units_and_exact_quotations` grep German fragments; derive expectations from the store or code where possible (/test-audit). (5) ~~The embedded short string says „Details in LICENSE-DATA.md“, a file only a published release carries; say so in DATA.md or ship the file with every export.~~ Done 2026-11-01: every export carries `LICENSE-DATA.md`, and DATA.md says so. (6) DATA.md links into github.com/LucaAlv/poliwatch (the B4 audit link) and names repo paths; check the repo is public before a release cites them. (7) `person_records.home_person_id` can keep a retired person id within one generation (`person_registry.merge` repoints `person_id` but not `home_person_id`), while DATA.md's alias line speaks only of cross-generation joins; latent today (0 merges in `scripts/person_corrections.json`). (8) The audit's "Could not verify" list (docs/research/codebook-dictionary-audit-2026-10-31.md section 3). Done when each has a decision or a fix.

**Why:** Informational findings from the codebook /ship runs 4 and 5, deferred under the CLAUDE.md fix-now-or-defer rule.

**Effort:** S
**Priority:** P3
**Depends on:** None

### C1 seat counts: deferred findings

**What:** Items from the C1 build (steps 3–9, 2026-11-01). Each was deferred under the fix-now-or-defer rule, because none is a wrong figure today:
1. **`stammdaten.refresh` makes one attempt.** There is no retry and no line in the DIP request log. A failed fetch keeps the previous file, and the next build retries.
2. **A failed ETag sidecar write is reported wrongly.** If the sidecar write fails after the replace, the warning names the old Stand although the new file is cached. The next fetch is then a full download.
3. ~~**The online path's cross-check call has no test of its own.** The offline one does. The Politikfeld summary beside it is in the same position.~~ **Done 2026-11-02** in the /gstack-ship run: `test_backfill.py` pins the online call after the rebuild (the Politikfeld summary beside it is still untested).
4. **A real misattribution can be filed as `change_on_vote_day`.** This happens when it falls on a day whose Zugehörigkeit changes cover the difference. The count rule narrows it, and the reference data has no such case.
5. ~~**A `shift_between_groups` could be a derivation fault rather than a source error.** Step 9 compares the ids with E4 again.~~ **Done by v0.34.0.0 (#138):** E4 re-filed the 100 Stimmen from the MdB-Stammdaten, `shift_between_groups` 55 → 0. Independence of that check: "E4 /gstack-review" item 4.
6. **`validate_manifest` does not check the shape of the manifest's `stammdaten`.** A published override manifest with a malformed `stand` makes the Daten page raise in `stammdaten_stand_day`. The export writes the key from the store, so no current input reaches this. Codex (2026-11-02, P2) adds that an object with a valid `stand` but no `sha256`, or a non-object value, also passes and raises in `render_daten_datenstand` (`KeyError('sha256')`) after other pages are written, leaving partly updated output. Fix: accept only null or an object with a parseable `stand` and a 64-hex `sha256`.
7. **An earlier cross-check report can stay in place.** This happens if the store cannot be read when the cross-check runs. The build has just written the store, so no current input reaches this.
8. ~~**`stammdaten.refresh` can create the private directory world-readable.** It runs `path.parent.mkdir(parents=True, exist_ok=True)` without `mode=0o700`, while every other creator of the private directory passes it (`person_registry`, `politikfelder`, the export work dir). The zip itself is written 0600. In a build, the writer lock creates the directory first, so no current input reaches this. Found in step 9, when a direct `refresh` call created `drwxr-xr-x`.~~ **Done 2026-11-05:** closed by item 33: `ensure_private_dir` creates it 0700.

Items 9–20 come from the pre-landing review of 305cfee (2026-11-02: specialists, red team, adversarial pass; Codex still owed). A scan of the live file (Stand 29.04.2026, 4,614 MdB) found 0 zero-length memberships, 0 memberships outside their Mandat and 0 same-start ties, and the seat rows (2,914 / 171) were identical under four `PYTHONHASHSEED` values, so none of these moves a figure today:

9. ~~**`_mandate_stretches` accepts inverted, zero-length and seed-dependent stretches.** Two reviewers asked for this before merge. Rule 2 clips only the endpoints, so a membership wholly before `MDBWP_VON` or after `MDBWP_BIS` gives `valid_until < valid_from`; `party_seats` then emits `seats=-1` (`if count:` is true), and `check_seat_totals` cannot see it. Separately, `records` is a set sorted by start date only, so a one-day membership (`MDBINS_VON == MDBINS_BIS`) on a handover day ties with the next membership: under `PYTHONHASHSEED` 1 and 3 it gives a zero-length row that collides on the primary key with the next row; other seeds raise "two memberships on the same day". Such a file passes `seat_rows`, so `refresh` caches it, and every later rebuild fails at `CHECK (seats > 0)` or the primary key until the cache is deleted by hand. Fix: sort by `(von, record)`, raise StammdatenError for `until is not None and until <= von` after the clip, and refuse `seats <= 0` in `party_seats`; add both shapes to `tests/test_seat_counts.py`. The ship's adversarial pass (2026-11-02) adds: `seat_rows` is the gate `refresh` uses, but it checks less than `persist_seat_counts` enforces (`seats > 0`, the primary keys), so such a file is cached and every later rebuild dies with a raw `sqlite3.IntegrityError` rather than DatabaseRebuildError; make `seat_rows` assert positive seats, `valid_until > valid_from` and key uniqueness.~~ **Done 2026-11-05:** `_mandate_stretches` sorts by `(von, record)` and refuses a stretch that ends no later than it starts, so a one-day membership on a handover day is refused alike under every hash seed. `party_seats` refuses a negative count, and `seat_rows` refuses what the store's CHECK and primary keys would refuse. The live file passes: 2,914 and 171 rows at Stand 29.04.2026, identical to main under four `PYTHONHASHSEED` values.
10. ~~**`read_zip` can raise exceptions other than StammdatenError.** `int(VERSION)` / `datetime.fromtimestamp` raise OverflowError or ValueError for 20+ digits or out-of-range values; `str.isdigit()` accepts non-ASCII digits such as "²", which `int()` then rejects (also `WP`); a corrupt deflate stream raises `zlib.error` and an encrypted member RuntimeError, neither caught by `_xml_bytes`. Then `refresh` crashes instead of keeping the cached file, a bit-rotted cache is never self-healed, and `rebuild_seat_counts` escapes with a traceback instead of DatabaseRebuildError. Fix: make `read_zip` raise only StammdatenError (ASCII-digit checks, wrap the conversions, widen the `_xml_bytes` except).~~ **Done 2026-11-02** in the /gstack-ship run: ASCII-digit checks for VERSION and WP, the timestamp conversion wrapped, `_xml_bytes` also catches `zlib.error`, RuntimeError and NotImplementedError, and the parse also catches LookupError (an unknown declared encoding, found by the ship's adversarial pass); `test_stammdaten.py` has the rows. ~~**Still open:** a corrupt ZIP_LZMA member raises `lzma.LZMAError`, which escapes.~~ **Done 2026-11-03:** `_xml_bytes` also catches `lzma.LZMAError`; `test_stammdaten.py` has corrupt LZMA and bzip2 rows (an encrypted member cannot be written by `zipfile`, so that branch has no test).
11. **`stammdaten.refresh` runs outside `registry.writer_lock`.** Two concurrent online builds can race: the stale-temp sweep unlinks the other build's in-flight temp file (a spurious warning, no corruption). Fix: take the writer lock around `refresh` or drop the sweep. (The double read of the zip, parse then hash, is fixed: `read_zip` hashes the buffer it parsed, v0.46.15.0.)
12. ~~**`log_seat_crosscheck` can fail the build.** Its docstring says it never does, but only `sqlite3.Error` is caught; an OSError from `path.unlink`, `path.parent.mkdir` or `dip.write_text_atomic` (full disk, permissions) leaves `main()` after the store swap and before the site and export. Fix: catch OSError around the report write and unlink and print a note.~~ **Done 2026-11-05:** `write_crosscheck_report` turns an OSError into a note, and the summary leaves out the report path when nothing was written.
13. **WP 22 will freeze the seat data quietly.** `BUNDESTAG_SIZES` stops at WP 21. Once the file lists a WP 22 Mandat, `check_seat_totals` raises, `refresh` rejects every new file with a warning, and the seat tables stay at the last accepted Stand while the build passes. Decide whether that should fail the build, and add 22 when its size is known.
14. **The handover-day trim only fires when the newcomer's first row is the leaver's group.** A Nachrücker whose Fraktion membership starts after the Mandat (first row `fraktionslos`) on a leaver's last day counts that day twice, below the cap, so the size check passes it. The live file has no such case; its 6 same-day starts after a leaver's last day are cross-group (e.g. 04.03.2024, the Berlin repeat election), where the source gives both people a Mandat that day.
15. ~~**`refresh` never compares the Stand.**~~ **Done in v0.46.15.0**: an older download keeps the cached file and its ETag and warns. A download with the same Stand and other bytes still replaces it.
16. **`after_stand` compares whole UTC days.** A vote on the Stand's own day, after the file was generated, is filed as `change_on_vote_day` or `unexplained`; the UTC date can also differ from the Berlin date near midnight. Cosmetic.
17. ~~**`ET.fromstring` parses the download without refusing a DOCTYPE.**~~ **Done in v0.46.15.0**. The premise "the real file has none" was wrong: the real file opens with `<!DOCTYPE DOCUMENT SYSTEM "MDB_STAMMDATEN.DTD">`, so `read_zip` accepts one DOCTYPE naming an external DTD only (ElementTree never loads it) and refuses an internal subset, a bare `<!ENTITY`, and a prolog that reaches no root element within its first 64 KiB.
18. ~~**Test gaps.** `log_seat_crosscheck`'s "no seat count on the date", "no group totals" and unreadable-store branches have no test; nor does `refresh` with a corrupt cache plus a stale ETag sidecar (no If-None-Match may be sent).~~ **Done 2026-11-02** in the /gstack-ship run (coverage audit): both not-compared branches, the unreadable store and the corrupt cache with a stale or damaged sidecar have tests.
19. **Cosmetics.** `tests/test_repersist.py` Value headers name `seam=repersist_cached_report` (the function is `repersist_cached_reports`); the two "MdB-Stammdaten nicht geladen" warnings word one condition differently and mix languages; four blank lines before `StammdatenError` in `derive.py`; `CROSSCHECK_NAME` sits ~90 lines below `CACHE_NAME`/`ETAG_NAME`; `log_seat_crosscheck` builds `by_cause` with a `not in` list scan (a dict per cause saves ~3 lines).
20. ~~**`_apply_features_file` and `ENRICHMENT_IDS` are dead code.** No caller reaches `_apply_features_file`, the only reader of `ENRICHMENT_IDS`, which still lists three enrichments without `mdb-stammdaten`. The live path (`ENRICHMENT_REGISTRY`) is right. Delete both.~~ **Done 2026-11-03:** both deleted, with `_apply_feature_tokens` (their only helper) and the imports only they used (`subprocess`, `features.resolve`, `features.REGISTRY`).
21. **A rebuild without the cached zip empties seat tables the previous store held.** `rebuild_seat_counts` warns and returns when no cache exists, and the fresh staged store replaces the old one: r2's `sitzanteil_prozent` goes blank, the manifest's `stammdaten` becomes null, the Daten page says "Sitzzahlen: keine", and the exit code stays 0 (a lost `.OUTPUT.private`, a new machine, another `--database-path`). Documented as designed; the review's D1 (2026-11-02) kept it. Options if it bites: refuse the rebuild when the old store had a Stand row and no cache exists (naming `--enrich mdb-stammdaten`), or carry the three tables forward like `preserve_roster`, which risks stale beats fresh.
22. ~~**A corrupt cache gets the wrong warning.** When the cached zip exists but `read_zip` fails, `refresh` words `kept` as "no cached file: keine Sitzzahlen until a fetch succeeds". If the fetch then fails or the download fails the seat checks, the corrupt file stays and the next `rebuild_seat_counts` raises DatabaseRebuildError, so the build stops rather than running without seat counts. Fix: name the unreadable file in `kept`. (/gstack-ship state-machine review, 2026-11-02.)~~ **Done 2026-11-05:** `kept` names the unreadable file and its cause, and says the next rebuild stops until a fetch succeeds or the file is removed.
23. ~~**A 304 can pin a cached file that newer rules reject.** On 304 `refresh` checks the cached file with `read_zip` only, not `seat_rows`; after a rule change (a new name in `STAMMDATEN_ZUSAMMENSCHLUESSE`, a `BUNDESTAG_SIZES` edit) every rebuild fails while the fetch keeps answering "unchanged" until the cache is deleted by hand. No current input reaches it. Fix: run `seat_rows` on a 304 and drop the ETag when it fails.~~ **Done 2026-11-05:** closed without a change. The proposed ETag drop is a no-op: `refresh` already sends no If-None-Match when `read_zip` fails, and a 200 overwrites the sidecar. Running `seat_rows` on every 304 costs each build a derivation, and no current input needs it.
24. ~~**Untested `refresh` cells.** No cache with a failed cache write; a corrupt cache with an invalid download, a failed fetch, or a failed cache write. The state-machine review's matrix (2026-11-02) lists the expected rows.~~ **Done 2026-11-05:** the rows for no cache with a failed cache write, and a corrupt cache with an invalid download, a failed fetch or a failed cache write, have tests. Still untested: a corrupt cache with a 304 answer.
25. **`read_zip` parses the whole tree, up to three times per build.** `ET.fromstring` on up to `MAX_XML_BYTES` (64 MB; the real XML is 15.3 MB) costs roughly 10-20x in memory, and an `--enrich mdb-stammdaten` build parses the old cache, the download and the cache again in the rebuild. Fix: `iterparse` with element clearing, a lower cap, and a VERSION-only read of the old cache for the log line.
26. ~~**The Daten page's Stammdaten line may overflow at 375px.** The sha256 sits in a bare `<code>`; only `code.sha` gets `overflow-wrap:anywhere`, and `.stammdaten-line` is missing from the 14px rule beside `.coverage-line`. Derived from the CSS by the red team (2026-11-02); not rendered. Fix: use `class="sha"` and add the class to the 14px rule, then check at 375px and in dark mode.~~ **Done 2026-11-03:** `.stammdaten-line` joined the 14px rule and its `<code>` may break anywhere (kept inline rather than `class="sha"`, which is a block); a rendered Daten page overflowed by 148px at 375px before, 0 now.
27. **Two stores in one `OUTPUT/data` share one cross-check report.** `crosscheck_path` is per private directory, not per store, so a second store there would overwrite (or unlink) the first store's `seat-crosscheck.json`. No current build uses two stores per OUTPUT.
28. ~~**`_download` follows redirects to any scheme or host.** urllib's default handler would follow a 30x from the fixed https URL to plain http or another host; the body is then checked only by the zip and seat rules. Optional: refuse a redirect off https://www.bundestag.de.~~ **Done 2026-11-18:** `_SameHostRedirects` refuses any redirect that does not stay on https://www.bundestag.de/.
29. **Cosmetics.** The `stammdaten.py` module docstring names only the cache and the reader, not `refresh`, `seat_rows` and `crosscheck`; the ETag sidecar writes a `fetched_at` nothing reads.
30. ~~**P2: a renamed `INSART_LANG` label would make every MdB fraktionslos and pass every check.** `_mandate_stretches` keeps only institutions whose `INSART_LANG` equals `"Fraktion/Gruppe"`; the closed-name check runs only on those, and rule 3 files every uncovered Mandat day as fraktionslos. If the Bundestag renamed the label, a file with 630 fraktionslos seats in WP 21 passes `check_seat_totals` (630 is the legal size), `refresh` caches it, and r2 and the seat tables publish fraktionslos at 100 % with only cross-check warnings. Reproduced on synthetic records by the ship's adversarial pass (2026-11-02); the live file has the label. Fix: make `seat_rows` refuse a Wahlperiode with Mandate but no matched Fraktion/Gruppe membership (or an implausible fraktionslos share on its first day).~~ **Done 2026-11-05:** `seat_rows` refuses a Wahlperiode whose Mandate are all fraktionslos; no share threshold. The live file passes.
31. ~~**`--enrich all` now downloads the MdB-Stammdaten.** `all` expands to every registered enrichment, so existing `all` configurations fetch and may replace the cache. The tests pin this as intended; say so in the README's enrichment table if it stays.~~ **Done 2026-11-05:** the README says so beside the `--enrich` values.
32. ~~**The download timeout is per socket operation, not total.** `urlopen(..., timeout=60)` then `response.read(MAX_ZIP_BYTES + 1)`: a slow-drip server can stall an online build for a long time. Fix: read in chunks against a monotonic deadline.~~ **Done v0.46.27.0:** `_download` reads with `read1` (one socket read each, at most 64 KiB) against a 5-minute monotonic deadline (`FETCH_DEADLINE_SECONDS`); the /ship review replaced `read(64 KiB)`, which waited for a whole chunk. Chunk framing and the header phase stay open in item 45.
33. ~~**P2: `stammdaten.refresh` and `log_seat_crosscheck` skip `registry.ensure_private_dir`.** Every other writer to the private directory (the staged store, politikfelder, the export work dir) calls it first, which refuses a symlink, a foreign owner or a group-writable directory before anything is written or swept. `refresh` reads the cache, sweeps `.mdb-stammdaten.*.tmp`, writes the temp file and the ETag sidecar (following a symlink) before the writer lock validates the directory; `log_seat_crosscheck` writes or unlinks its report after a bare `mkdir`. Codex (2026-11-02) reproduced it: with `.OUTPUT.private` planted as a symlink to an attacker's directory holding `mdb-stammdaten.json -> <a builder-writable file>`, one refresh truncated that file before the writer lock refused the directory. Needs a planted symlink in the site's parent. Fix: call `registry.ensure_private_dir(path.parent)` at the top of `refresh` (warn and keep on PermissionError) and before the report write; this also closes item 8. Deferred by the ship's adjudicated D2 (third fix cycle).~~ **Done 2026-11-05:** `refresh` and the report write call `registry.ensure_private_dir` first; on a refusal `refresh` warns and fetches nothing.
34. **A same-day cross-group handover can overshoot a full Wahlperiode and freeze the seat data.** The Nachrücker trim in `mdb_zugehoerigkeiten` keys on the leaver's group, so a leaver of another group (or a fraktionslos leaver) whose Mandat ends on the day a Nachrücker's starts counts twice that day. WP 21 sits at exactly 630, so that day reads 631, `check_seat_totals` raises, and `refresh` rejects every later file with a warning while the build passes on the old Stand. Reproduced on synthetic records by the ship's second adversarial pass; how often the source dates a Nachrücker on the leaver's last day is not measured. Related to items 13 and 14. Options: key the trim on Wahlperiode and day regardless of group, or make the overshoot a warning with a "Stand frozen" line.
35. **`_repoint_party` does not repoint the seat tables.** `_migrate_party_names` repoints `mps`, `vote_members` and `vote_fractions`, not `mdb_zugehoerigkeiten.party_id` or `party_seats.party_id`; the following `DELETE FROM parties` would hit the foreign key. Seat rows are written with normalized names after `initialize()`, and a schema-8 store is refused, so no current input reaches it.
36. **The Nachrücker trim can take a seat from the wrong leaver.** It pairs a leaver with any same-group Mandat starting on the leaver's last day, before pairing the normal case (a newcomer the day after). With leaver X ending 10.05, leaver Z ending 09.05, Y2 starting 10.05 (for Z) and Y1 starting 11.05 (for X), X loses 10.05 and `party_seats` reads 2, 1, 2 instead of 2, 2, 2; the size check and the cross-check's `change_on_vote_day` cannot see it. Measured on the live file (29.04.2026): the trim fires twice (FDP 2023-08-07, Grüne 2024-03-04) and neither has a same-group leaver the day before or a starter the day after, so no current figure moves. Fix: pair day-after newcomers first, trim only the leftovers. (Ship adversarial pass 3, 2026-11-02.)
37. ~~**`read_zip` accepts any VERSION that fits a datetime as the Stand.**~~ **Done in v0.46.15.0**: a Stand before 2017-01-01 or after now plus a day is refused.
38. **A huge in-cap XML can raise MemoryError out of `refresh`.** `ET.fromstring` on up to 64 MB of tiny elements is not a StammdatenError, so the build dies before the writer lock instead of keeping the cache. The crash form of item 25; same remedy. **2026-11-18:** the oversized-file route (item 42) is closed; an in-cap 64 MB XML of tiny elements can still raise MemoryError, so this stays open with item 25.
39. **Stammdaten refresh keeps an older-Stand cache: re-downloads every run** (review of the stammdaten store gate, 2026-11-17): `stammdaten.refresh` keeps the cached file when the fetched Stand is older, but also keeps the old ETag sidecar, so each later refresh downloads the full zip again and warns again. Cosmetic cost (bandwidth, one warning); fix by a "seen older" marker beside the ETag.
40. ~~**A store the offline Stammdaten check cannot query stops the render with no fix** (v0.46.15.0 /gstack-ship review, specialist and adversarial). `stammdaten_store_mismatch`'s `sqlite3.Error` branch (a store from an older schema without `mdb_stammdaten_stand`, or no SQLite file) prints "the store … cannot be read (…); it is left as it is" and stops a plain `--offline` render before `require_current_schema` could name the remedy. Untested. Fix: end the message with the `--offline --repersist` pointer, or let a missing table fall through to the schema check; add a test with the table dropped.~~ **Done 2026-11-18:** the message ends with the `--offline --repersist` pointer; a missing table does not fall through to the schema check (decision kept conservative); tested.
41. ~~**`_data_clone` can end the store gate with a traceback and no receipt**~~ **Done 2026-11-18:** `validate_store_gate.main` turns OSError and a failed `cp` clone (CalledProcessError) into `ERROR [gate]` with exit 2.
42. ~~**`read_zip` reads the cached zip whole with no size cap** (v0.46.15.0 ship review). `MAX_ZIP_BYTES` applies to downloads only; a hand-placed oversized file gives MemoryError, not StammdatenError, in `refresh` and `rebuild_seat_counts`. The cache is only ever written from a capped download. Fix: stat the file and refuse above `MAX_ZIP_BYTES` before reading.~~ **Done 2026-11-18:** `read_zip` stats the file and raises StammdatenError above `MAX_ZIP_BYTES` before reading.
43. **The future-Stand bound reads the host clock on every cache read** (v0.46.15.0 ship review). `_stand` refuses a Stand more than a day after now on each read, so a build host whose clock runs more than a day behind the file's VERSION makes a cache that passed before unreadable: rebuilds stop and `refresh` sends no If-None-Match. Decide whether the future bound belongs only in `refresh`, where the file arrives.
44. **Four untested refusal branches** (v0.46.15.0 ship coverage audit): `read_zip` on a missing or unreadable path (the OSError branch); `stammdaten_store_mismatch` on an unreadable store (item 40); `run_gate` with `store_counts` raising DatabaseError (`counts_before` unavailable); and `run_gate`'s `input_store.get("roster")` with an unavailable snapshot when the fresh build succeeds. **2026-11-18:** the first two (`read_zip` on a missing path, `stammdaten_store_mismatch` on an unreadable store) now have tests; the `run_gate` two remain.
45. **The download deadline still misses chunk framing and the header phase** (v0.46.27.0 /ship review: red team and native adversarial reader). `_download` reads the body with `response.read1`, so a body of declared length is cut off within one socket read of `FETCH_DEADLINE_SECONDS`. With `Transfer-Encoding: chunked`, `read1` goes through `http.client`'s `_read1_chunked`, whose chunk-size line `readline` (up to 64 KiB) and trailer lines can each take many socket reads of up to 60 s; the status line and headers are read inside `opener.open` before the first deadline check (that half predates item 32). Only www.bundestag.de itself can do this (TLS, same-host redirects); a failed fetch keeps the cached file. Fix: a watchdog that shuts the socket down at the deadline, covering headers and framing, with a chunked-body test. The `_download` docstring's "overrun by at most one socket read" holds for the body loop only; narrow it with the fix.
46. **A refused redirect leaves the 30x response open** (v0.46.27.0 /ship review, native adversarial). `_SameHostRedirects.redirect_request` raises before urllib's `http_error_302` reads and closes `fp`, so the socket stays open until garbage collection: one per refused build. Fix: close `fp` (when not None) before raising.
47. **`read_zip` checks the size and reads in two steps** (v0.46.27.0 /ship review, native adversarial). A cached file swapped for a larger one between `stat()` and `read_bytes()` is read whole (MemoryError). Swapping it needs write access to the private cache directory. Fix: open once and `read(MAX_ZIP_BYTES + 1)`.

Done when each has a fix or a decision.

**Why:** Items 1–8 are the "Left open" lists in `docs/plans/c1-seat-counts.md`, steps 4, 5, 7 and 9; items 9–20 are the deferred findings of the 2026-11-02 pre-landing review; items 22–38 are the deferred findings of the 2026-11-02 /gstack-ship review.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Acquire ceremony addresses omitted from sampled plenary XML

**What:** If ceremony addresses are to be ingested, acquire an explicit ceremony source and define its sitting association. The inspected 2016 and 2021 memorial speeches precede their plenary sittings and are absent from the plenary XML; do not synthesize a guest unit or treat all role-less speakers as guests.

**Why:** A1's source-backed guest check corrects the original assumption that those guest addresses inflate delivered Rede counts, but cannot ingest text its source omits.

**Priority:** P2
**Depends on:** Separate source acquisition and evidence-backed association; see [coverage evidence](docs/plans/a1-validation.md).

### Harden the vote acquisition and catalog completeness paths (open review findings)

**Partly done (A3, 2026-10-20):** (2) the backfill now prints its judged range and the selected sittings per Wahlperiode, and judges from the v1 floor; (5) every online build ends with a summary of the sittings it did not acquire and exits 1 when one was lost to an outage.

**What:** Findings from the /ship review rounds of fix-votes-completeness (2026-09-29) that were accepted, not fixed:
(1) `source_stale` (`validate_dip_protocol.enrich_with_api`) holds a genuinely vote-free sitting of the last 14 days partial when the list head is older, delaying its week's and month's vote Fakt by up to two weeks; (2) the judged range starts at the earliest stored sitting, so one old cached dossier turns `--backfill-incomplete` into a job of hundreds of sittings and nothing prints the range; (3) the `numFound` check in `fetch_protocols` hard-stops every build if DIP's count ever includes unretrievable documents, with no override; (4) report JSON, SQLite and the catalog file are written at different points, so a build interrupted between them leaves `--offline` judging completeness from new reports against an old store; (5) a build whose every refresh was skipped exits 0; (6) the build-wide roll-call page cache is a snapshot, and list pagination can shift under a long build (duplicates a boundary entry); (7) `namenslisten_entries()` has no outage cooldown, so an outage costs about 3 minutes per vote; (8) an empty list page after page 1 counts as the end of the list; (9) catalog entries in range with no usable number or date only warn instead of failing closed, and duplicate document numbers keep the last; (10) `api_records.matched_roll_call_votes` and `roll_call_vote_candidates` describe the fresh scan while `agenda_items[].votes` may be cached after a no-scan run; (11) some date checks use the wall clock, not `--today`; (12) a failed vote-detail page stops matching for the rest of that sitting; (13) an uncaught `JSONDecodeError` from the DIP API aborts a build; (14) the offline build trusts the cached catalog with no age check; (15) the in-progress ISO week can be judged complete.

**Why:** Each is a place where a build can publish a slightly stale fact, waste a long backfill, or stop. None was reproduced as a wrong published fact on the reference copy; they were found by reading the code. Codex adversarial and structured reviews of the final tree were unavailable (usage limit), so this list has Claude-only coverage.

**Effort:** M
**Priority:** P2
**Depends on:** None

### Vote direction: what the 2026-11-07 fix left open

Found while fixing how vote pages state the outcome of a Beschlussempfehlung to reject (votes 990, 638, 695, 774, 777, 801). None of these is a false statement: a vote without an established direction reads "Beschlussempfehlung: Angenommen" and "Die Beschlussempfehlung wurde angenommen".

1. **Vote 883 is a rejection the replay cannot establish.** bundestag.de: "Beschlussempfehlung 20/9559 (Antrag 20/9305 ablehnen)". It sits in report 20/141 (date 2023-11-30), but its documents are in the XML of 20/140 (2023-11-29), whose positions hold no decision on it. It needs (2) or (3).
2. **Votes whose documents their own report's XML never names.** 11 of 619: 883, 944, 945, 943, 948, 956, 969, 978, 977, 1008, 1034. For 883 and 956 the documents are in the previous sitting's XML, and the vote's date is the next sitting's, which is likely why they were filed there. The others were not traced. Chair evidence and the TOP link cannot reach any of them. Find out whether they are filed under the wrong sitting, and whether `votes.protocol_id` is wrong.
3. **The page's "(Antrag X ablehnen)" is not cached.** It states the direction outright on 990, 774, 777 and 883, and not on 638 and 695; 801 reads "(Entschl 20/2347)" with no direction. `fetch_roll_call_vote_detail` could keep it as evidence, but a replay gains nothing until each sitting is fetched again.
4. **The chair parser misses two shapes DIP now covers.** `_ANTRAG_WORD_RE` does not match "Entschließungsantrag" (777), and `fits` refuses a clause naming no Antrag number (774). A sitting cached before DIP records its decision would miss these until it is fetched again. How long DIP takes to record a decision was not measured. If it matters, take the Antrag number from the TOP's earlier sentence and diff all records and conflicts over the 619 votes.
5. **No state for a direction never established.** `inverted` is 1 or NULL, so the store cannot tell an established recommendation to accept from an unknown one. A state on the page needs a stored value: `inverted = 0` is free, and DIP's recorded acceptance ("Annahme …" or "Zustimmung …") on 108 Beschlussempfehlung votes is the evidence it would use, beside the chair's "anzunehmen". After this fix 15 Beschlussempfehlung votes have neither: Haushalt 374, 435, 531, 556, 705, 778; Bundeswehr 261, 611, 943, 944, 945, 948; and 883, 1008, 1034. Owner decision on the wording.
6. **DESIGN.md has no subject for a non-inverted Beschlussempfehlung.** Verdict and Vote lead name the Antrag on an inverted vote, and neither says what a non-inverted Beschlussempfehlung's verdict reads. Whoever applies them should carry "Beschlussempfehlung angenommen" over from `features.votes._badge_subject`, or the display verdict brings back the bare word this fix removed.
7. **DIP has a result where the site says "Ergebnis nicht verfügbar".** 12 votes with no result (special-majority procedures) have a DIP decision bound by tally: 481, 465, 467, 468, 307, 308, 574, 612, 613, 624, 970, 971. DIP's Beschlusstenor could supply the outcome. On the 350 votes with both a decision bound by tally and an outcome, it never disagrees with `derive.vote_outcome` after this fix, so it could also be a standing cross-check in the replay.
8. **The re-scope sticks in a saved report.** `_read_contradicted_official_result` writes `proposition` into the report. If a vote like 990 later lost its established direction, a replay would keep `proposition` where a fresh fetch gives `application`. No current input reaches this: 990 stands on both the chair and DIP, and either reading says the ballot passed. Keeping the page's scope in its own report field, as `official_result` keeps its word, would end it.
9. **The long badge wraps at 375px on the dossier panel.** Uppercased, "BESCHLUSSEMPFEHLUNG: ANGENOMMEN (BERECHNET)" breaks onto two lines inside its pill (20/210). It stays inside the card and the page does not scroll. Cosmetic, and the Stimmkarte work replaces this pill.
10. **A latent edge in the DIP binding (red team, 2026-11-07).** "Beschlussempfehlung auf Ablehnung" could also stand on a Gesetzentwurf, and the page would then say "den Antrag abzulehnen"; all 86 bound votes are on an Antrag or Entschließungsantrag. Gate on a linked document's type. (The second edge, `tally_of` reading an unknown count as 0, is done: see Completed.) The rival half is done too (v0.46.9.0). Left beside it (v0.46.9.0 ship review): a rival whose `total` is empty reads as compatible with every tally, so one roll-call with no parsed tally blocks every tally-only bind in its sitting (fails closed; no cached sitting has one; narrow it to rivals with at least one known count); a vote with document numbers is bound with no rival check at all; and `tally_of` calls `int()` on a rival's count unguarded, so a non-numeric count such as "–" refuses the sitting (as before).
11. ~~**The re-scope trusts any inversion source (ship review, 2026-11-09).**~~ Done 2026-11-17, see Completed.
12. **`derive.vote_outcome` turns a failed recommendation to reject into "Antrag angenommen".** On an inverted vote with Nein ≥ Ja it flips the derived "rejected" to "accepted", and the lead says "der Antrag wurde angenommen"; but the Antrag can still fall in a vote of its own. The DIP route accepts "Ablehnung der Beschlussempfehlung auf Ablehnung" as direction, which is right for `inverted`, and adds a way into this flip. 0 of 95 inverted votes have Nein ≥ Ja. Return None (or say "die Empfehlung wurde abgelehnt") there unless the result is official and about the Antrag.
13. **The DIP route has no rival check where the chair route has one.** For a vote whose listing is neither Vorlage nor Beschlussempfehlung, an Antrag number shared with the decision plus an equal tally binds; equal tallies on distinct votes are common (1026, 1027, 1028 all 445:132:1). 3 of 86 bound votes are of that kind (720, 575, 1003), all correct. A tally-only bind (no document numbers, 638) also trusts that the sitting's roll-calls were all acquired. Require the protocol path's rivals check, or a complete acquisition state, for those cases.
14. **A no-XML replay lets DIP re-open a vote the chair refused.** Without cached XML, evidence is None unless a protocol inversion was kept, so a chair "accept" or "conflict" recorded earlier is not carried forward, and a DIP decision can set `inverted`. A later XML pass where the chair refutes it also leaves item 8's `proposition`. No real case.
15. **Malformed DIP input.** `dip_vote_decisions` skips a non-dict position, a non-list `beschlussfassung` and non-ASCII digits since 2026-11-17 (see Completed). Left: the older `context_items` loop in `interpret_sitting_votes` (and `position_drucksache_numbers`) still raises on a position that is not a dict, and `clamp_text(note, 300)` could cut the rejecting phrase from a long note (fails closed). No cached record has either shape.
16. **The archive badge reads stored rows without `vote_heading`.** `_badge_subject` classifies over description, `vote_heading` and title, and the votes table keeps no `vote_heading`, so a vote whose Beschlussempfehlung wording sat only there would read differently on the archive and the dossier panel. Measured 2026-11-09: 0 of 597 badges differ. `_badge_subject` and `render_vote_lead` are also two copies of one decision (the lead names the Antrag for any application scope); have both read one helper.
17. ~~**Smaller structure.**~~ Done 2026-11-17: `dip_vote_decisions` returns `DipDecision` NamedTuples, see Completed.
18. **`result_scope = application` is 34 on the fresh reference store, against 24 recorded by #140.** Measured 2026-11-12 on `.context/site`, which was built online from 28799ac and fetched every roll-call page again (`docs/plans/a3-phase4.md`, "Fresh reference store"). The 34 are 710, 712, 750, 753, 754, 760, 763, 768–771, 780–782, 802, 813, 842, 846, 848, 849, 851, 864, 865, 870, 877, 878, 891, 900, 919, 921, 938, 981, 996 and 1011. In 33 of them the official word agrees with the Ja or Nein majority. 996 is an inverted Beschlussempfehlung to reject whose box says "abgelehnt", which is the right word. The scope is read at fetch time and a replay keeps it. So either bundestag.de changed these pages after the A3 store cached them, or the A3 store's reports predate the scope rule. The A3 store is not on this machine, so nobody can tell which 10 votes are new. Read the pages of a few of them, such as 750, 753 and 754, check that each badge ("Antrag: …") is true, and correct `docs/source-errors.md` E6's scale if the pages say otherwise. 990 stays `proposition`.

**Effort:** M
**Priority:** P2 (1 and 2 first: a real rejection reads without its direction)
**Depends on:** None

### ADR 0004 follow-ups (owner decisions and deferred findings)

**What:** The ADR 0004 build (`docs/plans/adr-0004-presidium-kinds.md`) took every choice the plan auto-decided and left these:
- **Owner decisions.** ~~O13: the nominations printed as a `<rede>`.~~ **Decided by the owner on 2026-11-21 (option B, procedural) and built on 2026-11-22** (`docs/plans/o13-nominations.md`; ADR 0004 amendment 2026-11-21): four `procedural` entries in `scripts/reviewed_units.json` for 18/1 `ID1800100100` and 19/1 `ID19100900` (Kauder, CDU/CSU), 20/1 `ID20100700` (Mützenich, SPD) and 21/1 `ID21101200` (Merz, CDU/CSU), and four `only_theirs` rows in `scripts/cpp_bt_known_differences.tsv`. A Wahlvorschlag is a motion in the election, not a contribution to a debate (ADR 0002); GO-BT § 2 (1) has said the Präsident is elected „ohne Aussprache“ since the 2025 rewrite (Drucksache 21/1538). Measured by replaying the 806-sitting store: Reden 61,559 → 61,555, CDU/CSU 17,043 → 17,040, SPD 13,149 → 13,148, speech characters −474, `fact_sources` 3,014 → 3,011, 33 of 1,944 Fakt values moved (no published flag, rank or winner). The earlier note "no debut moves" was wrong for Kauder: his first stored Rede moves from 18/1 to 18/2 `ID1800200500`. The two Geschäftsordnung speeches in a Vizepräsident election (19/124 `ID1912404500`, 20/44 `ID204406300`) stay Reden. The reference store owes one `--offline --repersist` after the merge (the four sittings' `reviewed_digest` changes). To confirm: O1–O12 and O14–O18, and the hard cases H2 (19/1's empty `<rede>`, built as Sitzungsleitung), H3 (18/245 Singhammer, built as Ansprache), H4 (18/173 Lammert, built as Ansprache), H5 (18/1 Hintze, built as procedural with the chair's announcement printed under him; check the PDF page). **Confirmed by the owner on 2026-11-21:** O1–O12 and O14–O18 as built, and H2 to H5 as built. The PDF check for H5 is dropped: either reading counts nothing.
- **`--confirm-withheld` help names a unit that is no longer withheld-shaped** (O13 build, 2026-11-22, cosmetic): `scripts/publish_release.py` gives `18/1:ID1800100100` as its example id, which is now a reviewed procedural unit (Kauder's nomination). Replace it with a real withheld id when the file is next touched.
- **O13 branch review (2026-11-22), deferred, no figure moves:**
  - **An unlisted nomination is counted as a Rede unread.** CONTEXT.md (Rede) and `docs/data-methods.md` now say a Fraktion's nomination printed as a `<rede>` is no Rede, but only the four listed ids are handled. The P4/P5 candidate check (`scripts/validate_dip_protocol.py`, `procedural_candidate`) withholds an unlisted oath answer or acceptance; nothing does the same for a nomination, so a new one (WP 22's constituent sitting, or a nomination in a Vizepräsident election) would be stored as a Rede, against ADR 0004's "nothing is counted unread". None of the 806 cached sittings has one (`docs/plans/o13-nominations.md`, section 5). Fix: add a nomination candidate (a short `<rede>` that proposes someone, "schlägt/schlage … vor", under a TOP whose heading names a Wahl) to the `unreviewed_presidium` check, or have data-methods.md say only listed nominations are covered.
  - **`CensusReplayTests` skips the sittings T4 restored.** `tests/test_presidium_kinds.py` replays only census rows with `stored == 'kept'`, a column written before T4. 74 rows in sittings now in the store (18/1, 19/1, 18/178, 18/245, 19/9, 19/19 and others) are never replayed against the real XML, among them the 18/1 and 19/1 nominations, which only the synthetic `NominationTests` cover. Fix: select rows by whether the sitting's XML is in the store, not by the stale column (or refresh the column with the census re-run below). The O13 change itself (reading `nomination` as procedural) touches only the four O13 rows.
  - **Plan text: March 2025 had three sittings.** `docs/plans/o13-nominations.md:51` says 2025-03 loses its `meistdiskutierter-vorgang` value with "21/1, the only sitting that month"; the store also holds 20/213 (2025-03-13) and 20/214 (2025-03-18), and Month periods span Wahlperioden (`scripts/facts.py`, `sitting_months`). The replay did measure the value moving. Correct the parenthetical, and check why 20/213 and 20/214 give that month no single-Vorgang TOP, since the ADR 0004 amendment's "whose most discussed Vorgang was the Präsident's election" depends on it.
  - **ADR 0004's "82 of them" now reads as if it includes the nominations.** `docs/adr/0004-presidium-counts-for-the-fraktion.md:29` adds the nomination to what `procedural` covers, then keeps "82 of them were counted as Reden in the 718 kept sittings"; the 82 were oath answers and acceptances only (with the two kept nominations it would be 84). Say "82 oath answers and acceptances", or move the amendment clause after the figure.
  - **Two O13 tests proposed at ship, not written** (ship coverage audit, 2026-11-22; wording and test hygiene, no figure moves):
    1. Assert the Methodik page (`render_facts_methodik`) and the Quellen page (`render_sources_page`) in `scripts/build_site.py` both contain "Wahlvorschlag einer Fraktion, die Annahme einer Wahl", beside the existing methodik test in `tests/test_facts.py`. Today only the two `render_html.py` strings are asserted (`tests/test_presidium_kinds.py`, `SiteTests`), so either sentence could revert unnoticed.
    2. In `tests/test_compare_cpp_bt.py` `test_shipped_known_differences_file`, check that every `only_theirs` row naming "reviewed procedural unit" or "reviewed unit (Sitzungsleitung)" in `scripts/cpp_bt_known_differences.tsv` has a matching `rede_id` in `scripts/reviewed_units.json`. Today the test checks only the file's format and that each row has a reason, so a mistyped id would surface only in the release review's CPP-BT run. The reverse direction (every list entry has a row) needs CPP-BT's id set and does not belong in a unit test.
- **H1, O18: 19/1 Schäuble's address carries Solms's Redner-ID 11002190.** Done in v0.46.6.0 (2026-11-17): the entry for 11002190 names Solms as the id's holder, so his records stay as they are and only the Ansprache binds to Schäuble (11001938). The reviewed-units list entry still names the id as printed, which is right.
- **H7: 18/113 marker 3**, Pau's 1,897-character contribution as an Antrag's author, dropped by 6d inside another Redner's `<rede>`. Goes with the 18/96 / 18/109 rule below.
- **18/96 and 18/109** (`a3-pilot.md:207-208`): a Vizepräsidentin's Befragung Nachfrage dropped inside de Maizière's answer, and Bulmahn's closing text after another chair's marker. Pre-existing misses on kept sittings; they need their own rule and owner decision. Check first whether the A3 rule-5 work already restored 18/109's closing text (the commit once cited here, 5cc5982, is not in this repository's history).
- **Name-tag plan scripts, hygiene** (review of `docs/plans/name-tag-speakers.md`, 2026-11-21): `classify.py` writes a fixed "803 XML files … (2026-11-20)" header whatever store it reads, and its docstring names an `outside2.py` that does not exist (the outside-`<rede>` pass is inside `classify.py`). Left out of the build PR (2026-11-22): the pre-gate gives `docs/plans/**/*.py` no lane, and a branch may not add an empty lane, so the fix needs `"docs/plans/**/*.py"` in `empty_lanes` landed on main first (its own PR).
- **The ADR 0004 plan links a draft file that is gone** (found 2026-11-23, internal docs, no figure): `docs/plans/adr-0004-presidium-kinds.md:82` links `adr-0004-reviewed-units.draft.json`, which #154 moved to `scripts/reviewed_units.json`. Point the link there and say the move is done. `docs/plans/adr-0004-census/review.py` (docstring and line 264) still writes the draft under its old path, so running it recreates the file; its 136 entries are all in the live list, unchanged, which also holds later ones.
- **A replay keeps an occurrence on its old record when the source first gives it an id** (found replaying the `<name>` speakers build, 2026-11-22): 18/104 `ID1810402200` was stored before as an empty Rede bound to `name-party:Unbekannt|Unbekannt`. After the rule its marker carries Christian Kühn's Redner-ID 11004333, but `person_registry.bind` moves a bound occurrence only on a hard-id conflict, and the old record has no id, so the replayed `mps` row keeps the identity key `name-party:Unbekannt|Unbekannt` (display name "Christian Kühn"). The Rede still counts for Kühn, because the record merges into his person by unique name and party, so no figure is wrong; a fresh build would bind the occurrence to `xml:11004333` directly. Decide whether a record with no official id should yield its occurrence to one with an id, and check the other occurrences bound to `name-party:` records.
- **`<name>` speakers rule, latent review findings** (code review of `claude/name-speakers-build`, 2026-11-22; none reached by the 806 held files, no figure). (a) `mark_name_speakers` wraps a Rede outside any `<rede>` only up to the next `<name>`, so a chair interjection mid-Rede ("Gestatten Sie eine Zwischenfrage?") would end it and leave the rest as chair text; all 14 current `N<ordinal>` Reden end cleanly at the chair's hand-over. Keep chair turns inside the wrap unless another speaker follows. (b) A Rede bound by `dip:<n>` (18/63 Blankau-Rosenfeldt `ID1806307200:2`) cannot be withheld by an entry: its `xml_redner_id` is None, so the withhold owner check in `parse_protocol_xml` reads None, and `reviewed_units._check` takes only digits for a withhold entry. Compare `dip:` + `dip_person_id` and accept `dip:<n>` there. (c) `name_tag_marker` reads a Fraktion only from a tag without a comma, so "X (SPD), Berichterstatter" stores "(SPD)" as Ortszusatz and no Fraktion; no current entry has that shape. (d) `chair_tag` takes any tag opening with Präsident/Vizepräsident as the chair's, so a guest printed "Präsident der Republik … :" would be skipped as Sitzungsleitung, and `sitting_chairs` would add a bogus chair name; every role-prefixed tag in WP 18–21 today is a real chair. Also `name_tag_marker`'s "names no person" is a plain `ValueError`, reported as corrupt XML like the outside-speaker refusal was before 1765417; make it a `ReviewedUnitsError`, since only a listed entry reaches it. From the /ship review of v0.46.42.0 (Codex, reproduced on synthetic XML; still no held sitting reaches them; deferred by the owner's adjudicator because no figure moves): (e) an unlisted `<name>` inside a `<rede>` stays a `<name>`, so its paragraphs are read as chair text and the withheld record of the host holds only the host's words (`nested_word_count` misses the unlisted turn); count the unlisted turn's words in the withheld record. (f) a `name_fragestunde_frage` entry becomes a flat marker, but the `listed_kind` check runs only in a TOP the parser reads as Fragestunde; under any other heading the question is dropped with no refusal. Require every converted marker to be consumed or refused. Also from that review: a tag printed twice in one host `<rede>` with two different kinds cannot be listed (the key is `rede_id` + tag; it fails loudly), and `name_procedural` finds its TOP only at parent or grandparent depth (a deeper tag fails as "outside any TOP").
- **`<name>` speakers rule, test gaps** (coverage audit of the /ship of v0.46.42.0: 22 of 30 changed paths tested, 73%; deferred as test hygiene). No unit test covers: `name_tag_marker` on a tag naming no person; a kind that cannot stand outside any `<rede>`; `name_procedural` outside any TOP; `name_rede` outside a `<rede>` whose parent is not a TOP; `name_befragung_antwort` (29 shipped entries) and `name_fragestunde_frage` (6) with the Fragestunde `listed_kind` mismatch; a duplicate (sitting, rede_id, name) entry; `reviewed_units.digest` order-independence for two entries that differ only in `name`; `check_withhold_one.check_sitting` with the default shipped names. The shipped entries are exercised only by the store replay. `MakeEntriesTests` keeps the one-off generator `docs/plans/name-tag-speakers/make_entries.py` alive; retire it once the list is reviewed.
- **Johanna Wanka is two persons** (found while planning the `<name>` rule, 2026-11-20; a `same_person` entry in `scripts/person_corrections.json` can join her since v0.46.53.0): the XML gives her Redner-ID 999990003 in 18/43–18/108 and 999990030 in 18/121–18/244, and the store keeps one person per id. She has two Personenseiten and two debuts. Heiko Maas (999990001 as minister in WP 18, 11004809 as MdB from WP 19) and Manuela Schwesig (999990002, 999990099) are split the same way in the store today. Ramelow will be split the same way once his 19/99 Rede (999990081) is stored next to his MdB id 11003824. A reviewed `merges` entry in `scripts/person_corrections.json` would join each pair. Check first that no other holder shares either id (`docs/source-errors.md` E7).
- **A stage direction printed as `<name>` cuts the speaker short** (found by the review of T4 step 2, 2026-11-18). **Built 2026-11-20 on branch `claude/stage-direction-name-d93b24`, approved by the owner on 2026-11-21 (v0.46.37.0)** (ADR 0004 amendment "a stage direction printed as `<name>`", `docs/source-errors.md` E12): a `<name>` whose whole text is one pair of parentheses is read as a `<kommentar>`. The scan of all 806 cached files (replayed 2026-11-21) finds exactly one, 20/25 `ID202506700` (`<name>(Vizepräsident Wolfgang Kubicki räuspert sich)</name>`), and no `<name>` that names no speaker, so that half of the proposed rule is not built. Only that unit moves: Lamya Kaddor's Rede 16 → 18 paragraphs, 5,317 → 5,661 characters, 783 → 835 words; Reden and Beiträge unchanged. Speech rule 9 → 10: the reference store owes one `--offline --repersist` after the merge.
  - **Review of the branch (2026-11-21), deferred, no figure:** (a) `StageDirectionNameTests` and `kaddor()` in `tests/test_a3_round2.py` sit after the `if __name__ == '__main__': unittest.main()` guard, so `python tests/test_a3_round2.py` runs before they are defined and skips them (discover runs them); move them above the guard. (b) `mark_stage_direction_names` renames a parenthesised childless `<name>` anywhere in the tree, also a direct child of a `<tagesordnungspunkt>` or `<sitzungsbeginn>`, where the tests cover nothing; none exists in the 806 files held, so it is latent. Add a TOP-level fixture or restrict the rule to `<name>` inside a `<rede>`. (c) From the ship review (v0.46.37.0): a later protocol that prints a real chair turn behind a parenthesised label, `<name>(Vizepräsident X)</name>`, would be read as a stage direction and the chair's words credited to the previous speaker. None of the 806 files holds one. A guard would count parenthesised `<name>` elements per sitting on each fetch and stop on any sitting other than 20/25.
- **Display gaps, no figure:** addresses a WP 20/21 protocol prints as `<name>` chair text are not shown as Ansprachen; Solms's 19/1 opening address is loose `<p>` text after the empty `ID19100200`; an Ansprache's `char_count` and text can include chairing (whole-`<rede>` grain, O2).
- **A stored role for Ansprachen** (O10): the Dossier card's "Ansprache · Präsident" comes from the report. The A4 slice that moves the Dossier onto the store must persist the role (schema bump) or drop the suffix; add it to that slice's requirements in `docs/plans/a4-site-from-release.md`.
- **Guest person pages** (risk 4): a guest bound by Redner-ID gets an `mps` row and a page, as Bundesrat members do. Decide whether a non-MdB guest gets a page under `abgeordnete/`. **Decided by the owner on 2026-11-21: no.** A person who is not an MdB and whose only contribution is an Ansprache gets no page under `abgeordnete/`; the address shows on the sitting's Dossier with its printed role. On the 806-sitting store that is Joachim Gauck, François de Rugy and Malu Dreyer (Lammert, the fourth person with only Ansprachen there, is an MdB and keeps his page). Bundesrat members and ministers keep their pages, because their Reden count. Built in stage 2 with the site work.
- **Census re-run** before step 6 admits the excluded sittings and before each data release: `docs/plans/adr-0004-census/census.py` and `review.py`; a row `review.py` cannot place is a new case for the owner. 18/20 is not in the census (W1's fetch failed for it).
- **The "Ja." acceptance test** (`validate_dip_protocol.procedural_candidate`) reads only the TOP heading and the previous `<rede>`'s trailing chair text; a "Ja." under a prompt printed elsewhere is counted as a Rede, caught only by the census re-run.
- ~~**AGENTS.md interpreter path** `/opt/miniconda3/bin/python3.13` does not exist on the current machine.~~ **Done in v0.37.0.0 (#147):** AGENTS.md names uv's CPython 3.13.18.
- **Ship review 2026-11-13, adversarial pass: deferred** (none reached by any current input). Three earlier items closed on the rebase onto #152: a list edit now forces a re-read of exactly the sittings it touches (`reviewed_digest`, ADR 0005 R3), and an unlisted unit or another speaker's turn in a listed procedural `<rede>` is withheld instead of refusing the sitting. Open:
  - A candidate flagged on a 6c split part (`IDxxx:N`) can never be listed: ADR 0004 entries name a whole `<rede>` and are matched before the split. It is withheld (`unreviewed_presidium`) instead.
  - `derive.presidium_reden` strips the display name, first and last name from a role; the parser also strips `namenszusatz`. Defence in depth only (the speech rule bump re-parses every report).

**Why:** the build counts no presidium `<rede>`, oath answer or acceptance unread (an unlisted one is withheld); these are the decisions and gaps it did not settle.

**Priority:** P2 (O13 and H1 are done; the display gaps after the first data release)
**Depends on:** the owner for the decisions; coverage gate step 6 for H1.

### WP 18/19: nested Erwiderung, Erklärung and Geschäftsordnung turns (rule 5, a later round)

**What:** Three recurring kinds that WP 18/19 prints inside another speaker's `<rede>`, each needing its own rule. Since v0.39.0.0 (ADR 0005) their sittings parse with the refused Reden withheld, and leave the exclusion list at coverage-gate step 6 (T4); each rule then moves its withheld Reden back into the counts, with old/new figures (owner decision 5, 2026-10-22, [round 2](docs/plans/a3-rule5-wp18-19-round2.md)).
- **erwiderung-nested:** the addressee answers a Kurzintervention nested, and the chair's wording ("möchte noch kurz erwidern", "wünschen Sie zu erwidern?") is outside `invited`. 18/11, 18/20, 18/42, 18/88, 18/127, 19/12, 19/14.
- **erklaerung-nested:** a persönliche Erklärung, an Erklärung zur Aussprache (§ 30) or zur Abstimmung (§ 31) printed nested. 18/29, 18/97, 18/98, 18/117, 18/118. In 18/29, R3's wider floor wording now splits Groth's § 31 Erklärung (`ID1802902700:2`) as a Rede of its own; DIP lists it as "Mündliche Erklärung gem. § 31", so the rule must keep an Erklärung out of 6c.
- **go-debate:** Geschäftsordnung statements or motions printed nested. 18/2, 18/3, 18/67, 18/89.

**Why:** Each kind blocks 4–7 sittings; together they are about a quarter of the remaining WP 18/19 exclusions ([audit](docs/plans/a3-wp18-19-audit.md), [round-2 result](docs/plans/a3-wp18-19-round2-result.md)).

**Priority:** P2
**Depends on:** an owner yes per rule, then a test-first build and a new-rule unit review, as in round 2.

### 20/11: the chair's handover exchange with the next speaker, filed inside the previous `<rede>`

**What:** In 20/11 TOP 2 the XML keeps, inside Miersch's `<rede id="ID201100900">` after his "Vielen Dank.", the chair's "Nächster Redner: … Karsten Hilse", a remark to Hilse, Hilse's "Das freut mich sehr." and "Jetzt erteile ich Ihnen das Wort für Ihre Rede." The validator refuses the sitting (`unresolved nested contribution at ID201100900 marker 2`), rightly: Hilse's line is no Zwischenfrage. A rule would treat a nested exchange between the chair and the speaker of the next `<rede>`, after a floor grant to that speaker, as Sitzungsleitung, not a nested contribution. Since v0.39.0.0 20/11 parses with `ID201100900` withheld (ADR 0005, `awaiting_acquisition` on the exclusion record); the rule would restore that Rede to the counts, with old/new figures. The source error is E1 in [docs/source-errors.md](docs/source-errors.md).

**Why:** 20/11 (2022-01-13; TOP 2 is a climate and energy debate with Minister Habeck) is excluded since 2026-10-28 ([a3-phase3.md](docs/plans/a3-phase3.md), 4.4).

**Priority:** P2
**Depends on:** an owner yes on the rule, then test-first, and a check that no WP 18–21 sitting moves except 20/11.

### A3 pre-landing review: deferred findings (2026-11-01)

**What:** Findings of the /gstack-review of `worktree-a3-plan` (tip 41a7781) that are not correctness defects for any current input, so they were recorded instead of fixed (CLAUDE.md). The review fixed the literal `{abdeckung}` in the stored and exported `fact_metrics.caveat` and README rows 163/164; everything below is open. Found by reading the code (specialist, adversarial and red-team passes); none was reproduced as a wrong published figure.
- **Exclusion record (D2):** ~~(a) `--exclude-document-number` with a number the catalog does not list is silently dropped (not recorded, nothing printed), and with `--offline`/`--fetch-xml` the flag is ignored without an error; reject both, as `--include-document-number` already is.~~ **Done 2026-11-05:** an unknown number is refused online with exit 2, and the flag is refused beside `--offline` and `--fetch-xml`. ~~(b) A malformed `data/coverage-exclusions.json` (non-list `exclusions`, a non-dict entry, a missing `document_number`) ends every run, offline included, in a traceback; turn it into an `ERROR [cached input]` exit 1.~~ **Done 2026-11-05:** already done in #132 (`CoverageExclusionsError`). (c) The exclusion is applied after `load_existing_detail_entries`, whose `require_vote_shape` still raises for a stored-then-excluded sitting with an outdated report, so the exclusion cannot rescue that sitting. (d) `protocols/` dossier pages are never pruned (bills, Abgeordnete and Fakt pages are), so a stored-then-excluded sitting keeps an unlinked page on disk. (e) `dossier_failure_reasons` (`excluded`, `source_unavailable`) is set on the catalog dicts and written into `plenarprotokoll-catalog.json` (85 keys on `~/agent-runs/a3/full`); with `fetch_catalog` reusing closed Wahlperioden for 7 days, a sitting taken back with `--include-document-number` but not re-acquired keeps `presentation_state="unavailable"`/`excluded` in the publication manifest while the Daten list no longer names it. Strip the key in `catalog_payload`, or keep the reasons apart (offline renders currently read them back from the file; decide that too).
- **DIP request budget:** (a) `XmlPacer.fetch` raises `SourceSlowError` from `finally`, which discards a complete XML that took over 10 s and replaces an in-flight `DipError` (including `source_rejected`); nothing catches it, so the run ends in a traceback without the `[summary]`. Deliver the body and stop on the next call, and catch it in `main()`. (b) The pacer counts one request per `fetch()`, while `_fetch_page` retries up to twice more. (c) The per-sitting `/person` loop counts a 404 toward `PERSON_FAILURE_LIMIT`, while the breaker treats a 404 as DIP answering; with `DIP_FAILURE_LIMIT = 2` the person limit of 3 is rarely reachable anyway. (d) `DipBreaker` resets on 401/403, so a revoked key or a WAF 403 never stops the run. (e) After a breaker trip, `--enrich mp-roster` fails the rebuild (`DatabaseRebuildError`) before the `[summary]` prints; `ingest_mdb_roster` does not use the person cache `prefetch_dip_bulk --persons` fills. (f) `DipCache.save` rewrites both cache files after every sitting even when nothing changed. (g) The 2.0 s pace is defined three times (`BACKFILL_SLEEP_SECONDS`, `prefetch_dip_bulk.SLEEP_SECONDS`, `XmlPacer.spacing`).
- **Caches and catalog:** (a) `fetch_catalog` accepts the cached merge when the distinct-id count equals DIP's total, so a swap (one sitting gone, one added) in a closed Wahlperiode serves stale rows for up to 7 days. (b) A Vorgang cached from a closed-WP sitting (`linked_drucksachen_for_vorgang` labels it with the sitting's WP) never expires even if it is still extended in the current WP; a build between the WP 18 and WP 19 bulk prefetch embeds partial Drucksache lists in its reports. (c) `prefetch_dip_bulk._merge_vorgaenge` swallows an unreadable other-WP `vorgaenge.json` (`except (OSError, ValueError): pass`), which silently skips the cross-WP drop.
- **Identity and attribution:** (a) `_mp_external_ids` gives a record's one bundestag.de member number to every Wahlperiode it voted in, so a WP 19+20 record carrying its WP 20 number "conflicts" in WP 19 with a WP-19-only record of the same person (false split, not false merge); check against the gate store. (b) `person_registry._vote_evidence` takes a vote's Wahlperiode from `votes.protocol_id`, the recipes from `_VOTE_PROTOCOL_SQL` (agenda item first); share one rule. (c) A Rede split out by 6c cites the start page of its enclosing printed Rede (`rid_pages` from the table of contents), not the page it starts on.
- **Facts and pages:** (a) `write_facts_pages` rewrites `facts/methodik.html` on a render with no store file (since A4 slice 0 only a direct `render_site` call; the demo builds a store since slice 1) with `coverage=None`, overwriting the published "seit …" caveat with the neutral one; guard it like the archive page. (b) `coverage_label` names the earliest stored sitting, which can claim "seit Beginn der 18. Wahlperiode" mid-backfill while later Wahlperioden have gaps.
- **Performance:** `agenda_item_votes` has no index led by `vote_id`; `_VOTE_PROTOCOL_SQL` (r3, r4, r6) is a correlated scan per row (22 s on a synthetic 154k-row shape). Add `idx_agenda_item_votes_vote`.
- **Stderr and tests:** `ingest_mdb_roster` stats (`fetched`, `skipped_no_id`) count a person once per Wahlperiode; untested: the `CatalogCountMismatch` fallback, `_profiles_conflict`'s mixed number/link branches, the 6c page carry-over, `prefetch_dip_bulk` exit 2 and `--persons`; ~~`if __name__ == "__main__"` sits mid-file in `tests/test_a3_round2.py` and `tests/test_validate_dip_protocol.py`; unused imports in `tests/test_dip_request_log.py` (`re`) and `tests/test_validate_store_gate.py` (`hashlib`)~~ **Done 2026-11-05.** ~~`test_xml_pacing.test_backfill_dip_api_spacing_is_two_seconds` duplicates the backfill test.~~ Not a duplicate, kept: it is the only test pinning the value 2.0.

**Why:** Each is a place where a later edge case, operator typo or DIP outage could cost a run or publish a stale state; the review sorted them out of the A3 landing per the fix-now-or-defer rule.

**Effort:** M
**Priority:** P2 (exclusion record, budget (a)/(e), catalog (e)); P3 for the rest
**Depends on:** A3 merged

### A3 /gstack-ship review: deferred findings (2026-11-01)

**What:** Findings of the /gstack-ship review of `worktree-a3-plan` (after the main v0.26.1.0 merge 752684f) that are not correctness defects for any current input (CLAUDE.md). The same review fixed the stale "gemessen über 58 vergleichbare Wochen" in the knappste-abstimmung caveat, the Abgeordnete index copy for the former-MdB table, the `mps.wahlperiode` dictionary source and five README/PRODUCT.md/stable-ids sentences. Open:
- **Exclusion record (D2), continued:** ~~(f) `update_coverage_exclusions` runs right after the dossier loop (`build_site.py`, before `reparse_cached_xml`/`require_parsed_reports` and the store rebuild), so a run that then fails with "The previous store is untouched" leaves the record listing a sitting the store still holds. Since A4 slice 0 a plain `--offline` render refuses that state ("recorded as excluded are still in the store", fix `--offline --repersist`) instead of rendering "nicht erfasst (ausgeschlossen)" beside counts that include it. Write the record after the store swap so the refusal cannot arise. (Also raised by the 2026-10-31 adversarial pass.)~~ **Done 2026-11-05:** the record is written after `rebuild_database_from_entries` returns. The window that is left is under "TODO round 2026-11" item 1. (g) `validate_manifest` does not check `coverage.excluded` (list of strings), so a malformed `--data-manifest` crashes `render_daten_datenstand`. (h) Untested cells of the exclusion state matrix: `--include-document-number` for a sitting not on the record (stored, unstored, rejected source), excluding an already-excluded sitting (recorded_at kept), and the plain `--offline` render of a recorded sitting (stored, unstored, already excluded: dossier dropped, store kept, `coverage.excluded` lists it); `test_backfill.py:527` stubs the store rebuild.
- **Gate and prefetch robustness:** `validate_store_gate.audit_links` raises on a href with `%00` or an over-long path, and resolves `..` outside the site; `_data_clone` `rmtree`s any `fresh`/`half` in `--scratch` without a marker; `prefetch_dip_bulk` and a build rewrite the same `data/dip-*-cache.json` without the writer lock; `dip_cache._closed` accepts non-dict `drucksachen` items (AttributeError later).
- **Parser:** `split_nested_reden` searches the chair text for the raw `last_name`, not `asker_name(last_name)`, so a WP 18/19 name printed with a middle initial ("W. Birkwald") misses a 6c split (no case found in the 716 cached sittings). `audit_offline_turns` looks up `mark_roleless_chairs`/`split_nested_reden` with `getattr` no-op defaults; call them directly. No test fails if the audit drops `mark_roleless_chairs` (18-100 audits the same without it).
- **One key, one rule:** the Wahlperiode of a document number is parsed in `build_site.wahlperiode_of`, `prefetch_dip_bulk._wahlperiode_of`, `person_registry._vote_evidence`, `facts.coverage_label` and `_wahlperiode_sql`, beside the strict `facts.wahlperiode`; they disagree on malformed input ("21/x", stray whitespace). `compare_store_values` calls the private `registry._vote_evidence`. R3/R6 switched to an inner join on `protocols`, so a vote with NULL `protocol_id` would drop out (persist always sets it today; R4's method text says so, R3/R6 do not).
- **Cleanup (advisory):** `prefetch_dip_bulk.staged_positions` is test-only; `_catalog_list` repeats the cursor-paging loop of `counted_list`/`fetch_protocols`/`list_all`; the export manifest's `split_rede_ids` has no reader. Gate coverage: `validate_store_gate.store_counts`/`_store_identity`/`_persist_clone` run only in the real gate.
- **Adversarial pass leftovers:** (a) `DIP_REQUEST_LOG` logs `parts.netloc` and the full query of a non-DIP URL, so userinfo or a foreign token would land in the log (only DIP-supplied XML/roll-call URLs reach it today); log `hostname` and drop the query. (b) `prefetch_dip_bulk` never refreshes `total.json`, so with `--overlap-only` on the current Wahlperiode a grown DIP count makes every run stop on the final count check until the staging directory is deleted; and early in a Wahlperiode one month chunk can hold every position, which the `below=` guard rejects. Both stop the run; nothing wrong is written. ~~(c) The Daten scope line says "jede Sitzung ab der 18. Wahlperiode, für die der DIP-Katalog ein XML-Protokoll führt" while 85 such sittings are excluded; the next line names them, but the sentence could say "bis auf die ausgeschlossenen".~~ **Done 2026-11-05:** it says so when the build has exclusions.
- **Roster Wahlperioden, rule edges (adversarial pass on 8f13bf1):** ~~(a) list-of-ints check~~ done 2026-11-17 (see Completed). (b) The cut is per whole Wahlperiode and only ~200 of 1,360 MdB records carry a Fraktion role, so an MdB who takes a Land office mid-period (e.g. after a 2026 Landtag election) loses that whole period, and with no other period, the roster row; none on today's cache. Require sitting evidence (a vote or speech in that period) before cutting, or accept and document it. (c) Stores keep the old lists until `--enrich mp-roster` runs again (`preserve_roster`).
- **Roster Wahlperioden, residue:** `land_office_wahlperioden` drops the Wahlperioden DIP gives only a Land-government role (fixed in this review: 11 of the 1,360 cached MdB records, e.g. Scholz, Habeck, Högl). An office without a `bundesland` still counts: Eva Högl keeps WP 20, when she was Wehrbeauftragte and no MdB. DIP's `person_roles` mark Fraktion membership for only some periods, so a full rule needs another source (the Bundestag's MdB Stammdaten) or per-WP vote/speech evidence.
- ~~**Plan item 1.5 (Deferred from plan: docs/plans/a3-coverage.md):** the share of WP 18/19 Redner whose redner-id finds an abgeordnetenwatch `ext_id_bundestagsverwaltung` was never measured (a3-pilot.md: "not measured"; Phase 3 ran no aw-profiles). Measure it with `--enrich aw-profiles` on a clone of the A3 store and record it in the [Phase 4 record](docs/plans/a3-phase4.md).~~ **Done 2026-11-12** with the read-only `scripts/measure_aw_match_share.py` instead (0 DIP requests): M1 640/640 (WP 18), 719/727 (WP 19), 937/945 distinct MdB ids; Reden-weighted 98.3%; 8 name-rule flags and 11 name-found links reviewed, all the right person. Record: [a3-phase4.md](docs/plans/a3-phase4.md), "Plan item 1.5"; receipt `docs/plans/a3-aw-match-share.json`. Coverage-gate step 7 re-runs it.

**Why:** Recorded by the ship review so the PR could land; each is a latent edge, a guard gap no current input reaches, or test hygiene.

**Effort:** M
**Priority:** P2 (publication guard); P3 for the rest
**Depends on:** A3 merged

### abgeordnetenwatch profiles for WP 18/19: what item 1.5 leaves open

**What:** The measurement of 2026-11-12 ([a3-phase4.md](docs/plans/a3-phase4.md), "Plan item 1.5") found no wrong person. It leaves:
1. **Enriching WP 18/19 in the store (owner decision).** The fresh store (28799ac) holds no abgeordnetenwatch data at all: 0 `mps` rows with `aw_match`, no `abgeordnetenwatch-cache.json`, so all 945 distinct WP 18/19 MdB ids carry no profile link (M6). With a clean M3/M4, they could. Ways: `--enrich aw-profiles` on an online rebuild (a re-acquisition, about 26 DIP requests per sitting), or new code that attaches cached ext_id profiles offline in `reparse_cached_xml`, gated by `registry.redner_id_profile_reaches`. The scratch cache `~/agent-runs/aw-match/scratch/aw-cache.json` holds every answer of the run. Until then the Daten source card ("Rednerinnen und Redner werden … verknüpft — primär über die Bundestags-Redner-ID", `build_site.py`) describes a link a store built without `aw-profiles` does not have.
2. **Person pages link name-found profiles.** `render_abgeordnete_detail` (`build_site.py`) links `mps.profile_url` as "abgeordnetenwatch.de-Profil" whatever `aw_match` says, and persist writes `profile_url` for `aw_match = 'name'`. 91 such rows were in the reference store of 2026-10-31. In WP 18/19 a build would name-link 11 speakers (8 MdBs whose abgeordnetenwatch ext id is wrong, see 3, and 3 without one); all 11 are the right person today, by name and birth year. Roll-call links were restricted to trusted matches on 2026-10-31; person pages were not. Predates item 1.5.
3. **abgeordnetenwatch holds a four-digit `ext_id_bundestagsverwaltung` for 8 WP 19 MdBs** who left during the period: Bayaz `2028` (Bundestag id `11004664`), Beer `2031`, Gehrke `2085`, Hebner `2100`, Jung `2130`, Kemmerich `2136`, Löbel `2165`, Schüle `2239`. Seehofer, Kramp-Karrenbauer and Pinkwart have none. A source error at abgeordnetenwatch (outside `docs/source-errors.md`, which lists Bundestag sources); reporting it needs the owner's go.
4. ~~**The merged-record lookup key.**~~ **Done 2026-11-17** (`todo/abgeordnetenwatch-client`): `enrich_report_with_profiles` passes `derive.first_redner_id`. Offline on a clone of the 801-sitting store, with the item 1.5 scratch cache, the 10 merged-id speakers (Svenja Schulze, WP 21) get no profile either way (neither key nor her name search is cached); online they would be asked by `11005217`, not by the raw value.
5. **The roster's abgeordnetenwatch lookup is a name search only** (`ingest_mdb_roster`), so its biography columns are unverified in the same way. Also, `candidacies-mandates?politician=` returned no WP 18/19 Bundestag mandate for the 19 profiles reviewed (Franz-Josef Jung: 0 rows), so `fetch_bio` likely gives WP 18/19 leavers no Wahlkreis; not measured.
6. **A mandate check per hit, or the birth-year check in code,** if a future M3 flag is not settled by the name and the ext id. The review of 2026-11-12 compared birth years by hand (Stammdaten `GEBURTSDATUM` against `year_of_birth`), all 19 equal.

**Why:** None is a wrong link today; 1 is a coverage decision, 2 a latent false link, 3 a source error, 5 and 6 latent edges.

**Effort:** S each, except 1 (M with the offline attach, or the re-acquisition's run time)
**Priority:** P2 (1, 2); P3 for the rest
**Depends on:** 1 on the owner; 2 before any WP 18/19 store enrichment

### A3 item 1.5 review (2026-11-13): deferred findings

**What:** `/code-review high` and the `/ship` review of the item 1.5 branch. The review's findings 1–4 were fixed in 6daafe2; ship fixed the M2 share with unanswered ids and the `--json` overwrite (c08fb0f, 8c1ef51). These are not correctness defects in any current figure:
1. **The 2 s pace and the 60 s 429 wait apply to every build** (`abgeordnetenwatch.DEFAULT_MIN_INTERVAL`, `HTTP_429_WAIT_SECONDS`). A cold-cache `--enrich aw-profiles` run, about 1,300 roster name searches and `fetch_bio` calls, takes about 43 min instead of about 11. A 429 does not count toward the cut-off, so a run of them costs up to 4 × 60 s per request with no overall limit. The build's `--abgeordnetenwatch-sleep` accepts values below 2.0, while the script refuses them. The owner should confirm the fair-use reading of the API page (2026-11-12) and the cost.
2. **A failed ext_id lookup leaves a name-found link that later builds never retry** (predates item 1.5). `resolve` falls through to the name search after a `failed` lookup. The `match = 'name'` profile is then stored in the report, and `enrich_report_with_profiles` skips any speaker that already holds an `abgeordnetenwatch` key, so a transient error gives that speaker an untrusted link in that report for good.
3. ~~**No test covers a sitting the exclusion record lists.**~~ **Done** in e275e62 (`test_a_sitting_in_the_exclusion_record_is_skipped_and_reported`).
4. ~~**`lookup_ext_id` ignores `enabled`.**~~ **Done 2026-11-17** (`todo/abgeordnetenwatch-client`, with 5, 6, 8 and 11).
5. ~~**Dead exponential back-off.**~~ **Done 2026-11-17**: one 60 s wait per 429 (`HTTP_429_WAIT_SECONDS`); `Retry-After` is still not read.
6. ~~**A dropped connection or read timeout ends a run with a traceback.**~~ **Done 2026-11-17**: `OSError` and `http.client.HTTPException` are counted failures; `name_fallback` saves in `finally`.
7. **`--offline` exits 0 while ids are unanswered,** although `--help` says 0 is a complete result. The shares print as bounds, so no figure is wrong; only automation reading the exit status is misled. Return a distinct code, or document offline as always 0.
8. ~~**A malformed entry inside the answers file gives a traceback.**~~ **Done 2026-11-17**: exit 2 naming the file and the id.
9. ~~**A partial `mdb_zugehoerigkeiten` table is used whole.** `mdb_sources` takes the table as the Mandat source if it holds any row; a store built with `--roster-wahlperiode 21` only would push WP 18/19 MdBs from M1 to M1a/M1b and shift the M1 share, visible only as zip disagreements. Fall back to the zip, or refuse, when the table has no WP 18 or WP 19 row. Check before the coverage-gate step 7 re-run on a new store. Checked on the T4 store (2026-11-18): the table holds WP 18 to 21 rows, the receipt reads `mdb_zugehoerigkeiten`, 0 disagreements with the zip.~~ **Done 2026-11-18** (`todo/aw-measure`): the table is the Mandat source only with a WP 18 and a WP 19 row; otherwise the zip, or exit 2 naming `--roster-wahlperiode` when there is none.
10. **An answer is reused by state alone.** `lookup_all` reuses an earlier answer when the cache still holds the same state, not the same profile; a cache re-seeded from an enriched store could pair one run's candidate count with another profile. Store the profile id in the answer and require it to match.
11. ~~**`save()` uses a fixed `<cache>.tmp` name.**~~ **Done 2026-11-17**: the cache and the answers file go through `aw.write_text_atomic` (mkstemp in the same directory). Left open (P3, hygiene): a save killed with SIGKILL leaves its hidden `.<name>.<random>.tmp` beside the cache, and nothing removes it later (`politikfelder.write_atomic` removes such files after `STALE_TEMP_SECONDS`).
12. **The store guard misses a symlinked `OUTPUT_DIR/data`.** `run()` protects the resolved OUTPUT_DIR and private directory; if `data` links outside OUTPUT_DIR, `--json` at the store path resolves outside both and would overwrite it. Add the resolved store path's directory to the protected roots.
13. ~~**The offline request count ignores the answers file.** `--offline` prints "an online run sends N ext_id requests" with N = every Redner-ID, but online `lookup_all` skips an id once it is answered. On the T4 store it printed 1,041, where the online run asks 20 (the ids its own table counts as uncached), plus the name searches. Print the unanswered count. Found by T4 step 2 (2026-11-18).~~ **Done 2026-11-18** (`todo/aw-measure`): the offline line counts the ids with no non-failed answer in the answers file (the receipt's `requests.ext_id_keys` still holds every id). **Left open (review 2026-11-18, no figure moves):** the count is a lower bound. Online `lookup_all` also asks again when the cache no longer holds an answered id (`lookup_ext_id(key, network=False).state` differs from the answer's state: cache deleted or reformatted), which the offline line does not count. Count with the same state comparison, or print "at least N" (the tests at `tests/test_measure_aw_match_share.py` 408 and 411 pin the wording).
14. ~~**`write_text_atomic` sets mode 0644 outright** (`os.fchmod`), ignoring the umask, so under umask 077 the cache and answers files are world-readable where `write_text` kept them private. They hold public abgeordnetenwatch data. Use `0o666 & ~umask`. From the v0.46.13.0 /ship review (adversarial reader).~~ **Done 2026-11-18** (`todo/aw-measure`): the file gets `0o666 & ~umask`.
15. **Two `write_text_atomic` helpers.** `validate_dip_protocol.write_text_atomic`, used by about 15 build call sites, still writes through a fixed `.<name>.tmp` name, so the two-writer collision item 11 fixed for the aw cache remains for build outputs. Make one mkstemp-based helper and import it. From the v0.46.13.0 /ship review.
16. **The cooldown ends with the retries.** After the last 429 retry `_request` returns, and the next lookup (or `resolve`'s name fallback) asks again after the normal 2 s interval, not 60 s. The old loop had the same gap. Keep a resolver-wide cooldown on every 429. From Codex's structured review of v0.46.13.0 (P2).
17. ~~**The answers file is checked for its state only.** A hand-edited entry with state `hit` but a non-integer `candidates` or no `cached_id` passes `_load_answers` and raises later in `measure`. Validate the fields an entry is reused with. From Codex's structured review of v0.46.13.0 (P2).~~ **Done 2026-11-18** (`todo/aw-measure`): `_load_answers` refuses (exit 2, file and id) an entry without `cached_id` or with a `candidates`/`cached_id` that is neither None nor an int. `cached_id` may be None: a fresh hit on an uncached id writes it so.
18. ~~**A build gives no warning when abgeordnetenwatch lookups fail.** A dropped connection or timeout is a counted failure recorded only in `stats` and `last_error`, so a flaky network gives fewer profile links without a line in the build output. Failures are not cached, so the next build asks again. Print the error count when it is above zero. From the v0.46.13.0 /ship review.~~ **Done 2026-11-18** (`todo/aw-measure`): already done: `build_site` prints the abgeordnetenwatch summary line with the `errors` count after every run, in a `finally` block.
19. **`write_text_atomic` reads the umask by setting it** (v0.46.27.0 /ship review, native adversarial). `os.umask(0)` then restoring it leaves the process umask at 0 for a moment; a file another thread created then would get mode 0666. No caller is threaded today. Fix: read the umask once at import.

**Why:** 1 is a build-time cost and a policy reading; 2 is a latent untrusted link; 9 can skew a future run; the rest are hygiene or latent.

**Effort:** S each
**Priority:** P2 (1, 2, 9); P3 for the rest
**Depends on:** 1 on the owner

### Refuse a render when the Vorgang cache is newer than the store

**What:** Record a fingerprint of the Vorgang cache (`dip-vorgang-cache.json`, plus the Antrag cache) when the store is persisted. An offline render then refuses when the cache on disk differs, and the message names `--offline --repersist`. This is the same shape as `require_current_speech_rules` (`persist_store.py:93`).

**Why:** From A4 slice 1 on, the votes archive shows the Politikfelder persisted in the store, not tags recomputed from the cache at render time (`docs/plans/a4-site-from-release.md`, R4: `tests/test_politikfelder.py:1445` is rewritten). A cache refreshed without a repersist would therefore leave stale tags on the page, with no warning. No current command updates the cache without a persist, so the issue is latent. It matters more once slices 4–7 read more cache-derived data from the store: "Worum es geht", Antrag passages and dossier tags.

**Context:** Found by the outside voice of the A4 eng review (2026-11-01, O7; decision R9 in the plan). Start from the speech-rule check and add one store table or `PRAGMA user_version`-style row for the fingerprint.

**Update 2026-11-03 (A4 slice 1 built):** the gap is now live for `votes/index.html`: `tests/test_politikfelder.py` `test_the_archive_shows_the_persisted_tags_and_the_front_page_the_render_time_cache` pins that an offline render without a repersist keeps the stored tags while puls.html follows the cache. Still latent in practice: no command refreshes the cache without a persist.

**Effort:** S
**Priority:** P3
**Depends on:** none (A4 slice 1 is built)

### A4 slice 1 /ship review: deferred findings (2026-11-04)

**What:** Non-correctness findings from the manual ship of A4 slice 1 (v0.32.0.0; checklist pass and red team). None moves a figure today.
- (a) **Archive vs dossier after a failed online rebuild.** Online step 2 writes the refreshed reports and dossier pages before `rebuild_database_from_entries`; when that raises `DatabaseRebuildError` the old store stays. A later plain `--offline` passes `store_coverage_gap` (it compares protocol ids only) and renders the dossiers from the new reports but `votes/index.html` from the old store, so a late-published roll-call vote shows in the dossier and not in the archive (R3). Needs the same fix as "Refuse a render when the Vorgang cache is newer than the store": persist a per-report fingerprint and refuse a render whose cached report differs, or leave a "repersist pending" marker after a failed rebuild.
- (b) `_total_count` coerces any value with `int()` (`"3"`, `3.0`, `True` → 3, 3, 1; `12.7` → 12), while `derive.vote_groups_cover_total` on the report path accepts only real ints, so archive and panel could disagree on the Abweichler count. Latent: the parser emits ints or `None`. Store NULL for anything but an int.
- (c) A cached report from before 0.32 still prints "0 Ja, 0 Nein, 0 Enthaltungen" in its dossier lead for a listing that had no chart values, until the sitting is fetched again; the store already holds NULL. Read four zeros as missing on the report path too, or reparse.
- (d) `require_current_schema` checks only `vote_fractions.rank`; a hand-altered store missing `vote_documents.rank` or `agenda_item_documents.rank` fails with a raw SQLite error. No code path makes such a store.
- ~~(e) Wording: the `stored_votes` docstring still says 556 votes / 382,441 `vote_members` (reference store now 619 / 425,322); the `rank` dictionary text says "Position der ersten Nennung" while the value is a dense rank over accepted references; `vote_documents.rank` follows the parser's `sorted(set(...))`, not page order; a double blank line in `features/votes.py` where `write_pages` was.~~ **Done 2026-11-05:** the docstring names no counts, and the dictionary and the persist comment say what the rank is, in the text sort of the parser's list. No export format bump, as in #124.
- (f) Persist runs one `SELECT` per TOP Drucksache reference for its `seen` check; a Python set would do. Not measured.
- ~~(g) Test hygiene: `test_politikfelder.CacheFileTests.test_save_falls_back_to_data_on_another_file_system_or_a_read_only_parent` fails when the suite runs as root (chmod 0o555 does not stop root), as in the cloud container; skip it when `os.geteuid() == 0`. `tests/run_bills_browser_check.mjs` can exit 1 after every check passed, when Chrome still writes into its temp profile during cleanup (`ENOTEMPTY`); retry the `rmSync` or pass `maxRetries`.~~ **Done 2026-11-05:** the read-only-parent half is its own test and skipped as root. As root it passed without testing anything rather than failing, as the entry said. The runner's `rmSync` retries. Chrome now gets 60 s to start (15 s failed one CI run on #131), and an early exit is reported with its code.

**Effort:** S each
**Priority:** P3 ((a) P2)
**Depends on:** none

### A4 slice 0 review: deferred findings

**What:** Non-blocking findings from the `/gstack-review` of A4 slice 0 (e184ccc, 2026-11-01; specialists, Claude adversarial, red team). None moves a figure or breaks a page.
- (a) **The coverage check matches sitting ids only.** `store_coverage_gap` (`build_site.py:759`) compares the protocol ids, not the content. An online run that refreshes an already-stored sitting (backfill, narrowed `--document-number`, vote enrichment) and then fails its staged rebuild leaves new report JSON beside the old store row, and the offline render passes. Dossiers and `puls.html` then come from the new JSON, while MP pages, facts and the export come from the old store. This predates slice 0, and each later slice that moves a page onto the store shrinks it. The fix is a per-protocol report digest recorded at persist (like `speech_rule_inputs`) and compared in the check.
- (b) **The online call site of `store_coverage_gap`** (after `rebuild_database_from_entries`, `main`) has no refusal test, because `test_backfill.py` mocks the function. It can only fail after the store swap and the first dossier pass. Either move it before the swap or drop it as tautological (the rebuild already refuses missing evidence), and test whichever stays.
- (c) **One key, one function:** the rebuild's missing-evidence check keys on the raw `str(protocol["id"])` (`_rebuild_database_from_entries`), while `persist_report` and `store_coverage_gap` use `pulse_store.clean`. A report with a blank id, or two reports with different ids but one `dokumentnummer`, ends in a refusal `--offline --repersist` cannot cure. Strict repersist and the lenient render load (`load_existing_detail_entries`) also disagree on unreadable or numberless reports. All latent: DIP ids are numeric strings.
- ~~(d) **Refusal text:** the not-stored case names only `--offline --repersist`. When that repersist fails on the same report (pre-A1 without XML, new Sprechrolle), the text should also name moving the report out of `data/` or excluding the sitting in an online run. While an online update runs in another terminal, the offline check can see its fresh reports before the swap and give the same wrong advice. Say "if an online update is running, wait for it", or probe `registry.writer_lock`. (The lockout itself is R2's intent, plan O6.)~~ **Done 2026-11-04:** the not-stored case also says to follow the repersist's own Fix, to move a not-stored report out of `data/` or to exclude the sitting; the offline render adds `CONCURRENT_UPDATE_NOTE` (wait for a running online update). Wording, not a lock probe: the writer lock covers only the rebuild, not the fetch before it.
- ~~(e) The F7 comment "Refused before anything is written" overstates. `main` has already created the output directories, and the Antrag and Politikfeld cache loads can quarantine a corrupt cache. Say "before any page or store is written".~~ **Done 2026-11-04:** the comment says "before any page or store is written" and names the directories and the cache quarantine.
- ~~(f) `docs/project-documentation.md`'s scratch-preview example is an online run: it needs `DIP_API_KEY`, does a full staged rebuild and export, and `cp -c` is macOS-only. Say so, and add the README recipe's non-macOS copy command.~~ **Done 2026-11-04:** the example says it is an online run (`DIP_API_KEY`, whole-store rebuild, facts, export step), gives the non-macOS copy and copies the MdB-Stammdaten cache into `.context/.scratch.private/`; the README recipe does the same.
- ~~(g) Test hygiene: `tests/_site_store_fixture.py` `store_people` has no caller, and `build_site_store`'s `today`, `vorgang_cache` and `catalog` parameters are never passed. Slice 1 either uses them or drops them.~~ **Done 2026-11-03** (A4 slice 1): `vorgang_cache` is used by `archive_rows` and the Politikfeld render test; `store_people` is used by the demo test; `today` (now the module's `TODAY`) and `catalog` are gone.
- ~~(h) **The F7 refusal does not mention a backup.** `error: no store at …` names `--offline --repersist` first. For a store that was lost rather than never built, that repersist starts a fresh person registry (new keys and aliases, no roster); `docs/stable-ids.md` "Backup and recovery" says to restore the build store instead. Say "restore the store from a backup if you have one; otherwise …" in the message and the README row.~~ **Done 2026-11-04:** the refusal, its README row and `docs/project-documentation.md` say to restore a backup first, that a rebuilt store issues person keys anew, and that a repersist without a store has no MdB roster (`--enrich mp-roster`).
- ~~(i) Design records still describe `--no-persist` as live: `docs/designs/daten-page.md` (lines 214, 228, 258, 298, 351-352, 420, 441) and `docs/designs/fakt-der-woche.md:311`. Add a one-line "superseded by A4 slice 0 (v0.29.0.0): `--no-persist` removed" note to each.~~ **Done 2026-11-04:** both records carry a "Superseded in part" line under their header.

**Why:** Each is a robustness or wording gap with no current input that moves a figure. (a) is the largest: it can leave pages that disagree with each other after a failed online refresh.

**Context:** The review's real-store smoke run (A3 full clone, `--offline --repersist` then `--offline`) is recorded in the review log. Codex reviewed the same tip (`codex review --base main`, read-only sandbox) and found no actionable regressions; it ran 11 targeted tests, and the sandbox blocked its full-suite run (the review's own run passed 1914).

**Effort:** (a) M; (b), (c) S
**Priority:** P2 for (a); P3 for (b) and (c)
**Depends on:** A4 slice 0 merged

### TODO round 2026-11: deferred review findings

**What:** Non-correctness findings from building and reviewing `fix/todo-round-2026-11` (2026-11-05):
1. **A stop between the store swap and the exclusion record.** The record is now written after `rebuild_database_from_entries`. A killed process, or an OSError from `write_text_atomic` (a traceback, now after the swap), leaves a store without the freshly excluded sitting and a record that does not list it. A plain `--offline` then refuses with "cached report(s) are not in the store". The state is safe and the refusal names a fix, but that fix re-stores the sitting; re-running the exclusion is the right one. Say so, or write the record before the swap and roll it back on failure. The write also sits outside any `except OSError`, so a full disk gives a traceback; catch it there and print the online re-run command. An `--include-document-number` run stopped at that point is the mirror case: the record still lists a sitting the store now holds, the refusal's `--offline --repersist` drops it again, and "edited by hand" (`store_coverage_gap`, README's error table) doesn't describe it.
2. **`--include-document-number` with an unknown number, or one not on the record, is still a silent no-op.** The exclude side now refuses an unknown number.
3. **`resolve_data_base_url` refuses Unicode format characters (category Cf),** including the zero-width non-joiner some IDN host names use. Punycode works. Owner-supplied input.
4. **Test hygiene.** `test_malformed_operator_files`' "nested too deeply" fixture shrank to 50,000 bytes because the 64 KiB cap now fires first, and nothing asserts the order of the two refusals. The hash-seed test in `tests/test_seat_counts.py` shows one outcome across seeds but does not pin the sort key itself.
5. **`log_seat_crosscheck` removing a stale report now creates or chmods the private directory,** through `ensure_private_dir`. A build has normally made it, but a plain `--offline` render of a copied store without seat tables doesn't hold the writer lock: it reproducibly created `.site.private` beside the output and changed an existing one from 0775 to 0700 (review, 2026-11-05). For a removal, skip the call and unlink only if the directory exists. A `refresh` blocked by a bad private directory leaves the cache in use until the writer lock refuses the same directory later in the build; the warning could say so.
6. **`tests/run_bills_browser_check.mjs`.** Only the DevTools wait got the 60 s budget; the steps after it keep 10 s. Chrome runs with `stdio: 'ignore'`, so the early-exit error gives the code but not the reason. 60 s is a judgement, not a measurement.
7. **`vote_documents.rank` follows text order** (20/10000 before 20/9999), and the votes archive prints that order. Use `stable_ids.document_sort_key` if the archive should read numerically; that moves the rank column, so it needs an old/new report.
8. **`docs/plans/a4-slice1-oracle/t11_measure.py` M2 keys its `documents` lookup on the number alone,** so a number both chambers use overwrites itself. That produced the false "BT 19/19" finding. Key it on `(herausgeber, document_number)` if the oracle runs again.
9. **`refresh` checks a download against the seat rules, but not the cached file.** A cached zip that parses and breaks a rule gets a 304 and prints "unchanged", then every rebuild stops until someone deletes the file. The real file passes (2,914 / 171 rows), so this needs a future file or a future rule. Offer no ETag for a cached file that fails `seat_rows`.
10. **A new refusal outranks a stretch the old code absorbed.** Memberships A (P, x to y), Z (P, y to y) and C (Q, from y) used to load and now refuse the whole file. It's the documented intent, and the real file has no such row; whether the shape can occur is unknown.
11. **`--data-issues-url` echoes its value when refused,** so a URL with credentials reaches the log. Same class as the `--data-base-url` leak fixed in this review, but it predates the round.
12. **`erste_drucksache` and r5's method text say "verknüpfte Sitzungen";** the SQL counts only those with a Rede, as the `sitzungen` column says. 0 of 7,925 rows differ on the replay store.
13. **Tests and small things.** `run_exclusion_main` mocks the rebuild and the coverage check, so the new record order never meets a real rebuild. `--operator-file <(…)` now refuses as a FIFO, which is documented, though a sentence should say a scheduled build must write the secret to a file. `causes =", ".join` lacks a space. `seat_rows` repeats its seen-key loop, and the data options and licence file are resolved twice per run.
14. **Uncovered state cells.** No test excludes a sitting that `--limit`, `--protocol-wahlperiode` or `--document-number` narrows out of the acquisition; all exclusion tests run with `--backfill-incomplete`, so a regression that built `listed_in_catalog` from `acquisition_scope` would refuse real sittings unnoticed. The code is right today (`protocols` is the whole catalog). Also untested, and safe today: a recorded exclusion when the rebuild fails, a bad operator file with `--validate-publication`, and a bad operator file or data option with `--list-features`.
15. **r3 re-runs `_VOTE_PROTOCOL_SQL` for every `vote_members` row.** About 14 s on the reference store, against 0.06 s with `vp AS MATERIALIZED (SELECT v.id, <expr> FROM votes v)` (measured on a COUNT over the same joins, not on r3 itself; the new order adds nothing measurable). Predates the round. Materialize it in r3, or index `agenda_item_votes(vote_id)`.
16. **Two docstrings overstate.** `seat_rows` says the store's tables would refuse an empty or inverted row; the schema has only `CHECK (seats > 0)` and the primary keys, so these checks are the only guard for intervals. `refresh` says every outcome is one stderr line; a lost ETag write prints two. Its comment says a group-writable private directory is refused; `ensure_private_dir` repairs it and refuses only when the bits stay. `docs/designs/daten-page.md`'s r2 sketch orders by characters alone, the recipe by Wahlperiode first.
17. **The Daten page's `curl -LO` and `url =` snippets embed `data_base_url` unquoted,** and the guard still accepts `;`, `$`, quotes and backticks. The value is operator-supplied.
18. **The Fakt der Woche places a vote by another rule than the recipes.** `facts.py` takes the vote's own protocol first, then the smallest DIP protocol id; `_VOTE_PROTOCOL_SQL` takes the first sitting whose agenda item claims the vote, by number, then its own protocol. Predates this round, which only makes the recipe side precise. 0 of 619 votes differ on the replay store, so no figure moves today; a vote claimed in two sittings could.
19. **A refused Stammdaten download only warns.** A future file with a one-day row on a handover day is refused, so the seat tables stay on the old Stand with a green build; the cross-check's `after_stand` warning is the only other signal. Related to item 10.
20. **Small ones.** A failed write leaves the earlier cross-check report in the private directory, and the summary line only drops its path. No test pins that a non-ASCII `--data-base-url` with no secret shows the placeholder, which also hides a legitimate IDN host from the message.

**Why:** Deferred under the CLAUDE.md fix-now-or-defer rule: none is a wrong figure or a false statement today.

**Effort:** S each
**Priority:** P3
**Depends on:** None

## Protokoll-Dossier

### Split or filter overview.html by Wahlperiode

**What:** Split or filter `overview.html` by Wahlperiode instead of one page with every card.

**Why:** A3 (v1 coverage) took the page from about 290 to 718 cards (A3 review D8, 2026-10-19; the fresh store of 2026-11-12). Page weight after A3: measured in the A3 Phase 4 check.

**Context:** `render_overview` (`scripts/build_site.py:11044`) renders one card per generated dossier.

**Effort:** S
**Priority:** P3
**Depends on:** A3 (v1 coverage)

### Say when a count covers only Sitzungen mit Dossier

**Part 1 completed:** v0.23.4.0 (2026-10-29). Public copy says "Dossier": the Methodik's "Erzeugtes JSON" bullet ("Jedes Dossier verlinkt …", was "Sitzungsseite"), the overview heading "Erzeugte Dossiers" (was "Sitzungsdossiers"), and the internal component label "Dossiers" (was "Protokoll-Dossiers"). A test keeps the avoided names off both pages.

**What is left:** wherever a published count spans a range for which the catalog lists more Sitzungen than have a Dossier, say so, e.g. "in 60 von 94 Sitzungen (nur Sitzungen mit Dossier)". Audit on main at v0.23.1.0 (2026-10-29):
- Already disclosed: the Daten Datenstand ("N von M Protokollen im Katalog als Dossier erfasst", `render_daten_datenstand`), the votes archive footer ("… der Sitzungen in der Datenbank dieses Builds, also nur Sitzungen mit Dossier", A4 slice 1), and the catalog's "Erzeugte Dossiers" tile and its "Nur mit Dossier" filter.
- Not disclosed: the Abgeordnete list's "Reden" column (`render_abgeordnete_index`), the puls.html header and Wochenvergleich, the Fakten pages and Methodik, and the speech counts on the Gesetzesvorhaben pages.

**Why:** CONTEXT.md "Sitzung mit Dossier": every count covers only Sitzungen mit Dossier, because the store is rebuilt only from Dossier entries (`rebuild_database_from_entries`). A build with `--detail-limit` silently reports a subset as if it were the whole Wahlperiode.

**Context:** A3 merged (v0.27.0.0): `render_abgeordnete_index` (`build_site.py:9697`), `coverage_line` in `render_daten_datenstand` (`:5265`) and the Fakten coverage text (`facts.coverage_label`, `fill_caveat`, `facts.py:2464`, `:2480`) exist. Reuse those rather than adding a second coverage phrase.

**Effort:** S–M
**Priority:** P3
**Depends on:** `worktree-a3-plan` merged

## Puls

The week radar shipped in 0.3.0.0 (#58, 2026-09-18), so the remaining items are no longer blocked by it. The weekday comparison is completed below.

### LLM five-word topic label per Tagesordnungspunkt

**What:** Generate a short neutral topic label (about five words) per TOP once, cached alongside the KI-Zusammenfassung, and use it as the radar row's headline — and as the dossier "Meiste Reden" row title, replacing the deterministic boilerplate-stripped fallback now used there.

**Why:** The DIP Vorgang title is up to 200 characters and, for Antrag-only groups, the lead title is one Fraktion's slogan chosen by DIP ordering. A generated neutral label reads in five seconds and sidesteps the lead-title problem; the Vorgang title stays as the deterministic fallback.

**Context:** The summaries pipeline (`--summary-mode`) already calls an LLM per TOP with receipts; add one more field to its output. Dossier ranking rows now strip boilerplate when they use an XML heading; radar rows still prefer the DIP Vorgang title and otherwise truncate the raw XML heading. The generated label would replace both display paths. Of 459 ranked top-5 rows in the cache, the 61 without a DIP title are Einzelpläne, Regierungserklärungen and "Zur Geschäftsordnung", all already subject-first.

**Effort:** L
**Priority:** P3
**Depends on:** summary data available

### Puls outward (batch 7): deferred review findings

**What:** The /gstack-review of `fix/todo-batch-7-puls-outward` and the v0.28.0.0 /ship (2026-11-01) left these:
1. ~~Verify `data/sitzungskalender.json` against the first real bundestag.de fetch.~~ Verified by the fresh online build (2026-11-12): 43 weeks from 2 files, 22 for 2026, 21 for 2027; the module docstring now records it, and a week listed twice or split into two events is merged per ISO week (done 2026-11-17). Left, decisions: a SUMMARY like "Keine Sitzungswoche" or `STATUS:CANCELLED` still counts as planned; a parse with 10–15 weeks silently replaces a cached 22-week year, so refuse one that loses cached future weeks; a week spanning New Year rejects its whole year, and since 0.46.17.0 the per-ISO-week merge also builds such a week from two events either side of 31 December (both in one ISO week), so key the merge on (calendar year, ISO week) or split the merged week at 31 December when deciding this (ship review of 0.46.17.0, specialist red team and adversarial); two files for one year do not merge (the later file replaces the earlier one's year).
2. A failed calendar fetch never advances `fetched_at`, so while bundestag.de is down or blocking, every online persisting build retries, at up to about 15 minutes each (5 fetches, 60 s timeout, 2 retries). Record the last attempt and add a total time budget. (A `fetched_at` in the future is now treated as due, 2026-11-17.)
4. An RSS item is published (fixed GUID, fixed pubDate) for any finished week, even when DIP's Plenarprotokoll lag or an incomplete backfill leaves the week with only some sittings; feed readers never re-fetch an item under an unchanged GUID. Hold the item until the week is complete, or add a completeness field. Decide before `OPEN_PARLAMENT_SITE_URL` is set for a public site.
5. The gap sentence ("… sind hier noch nicht ausgewertet") is false on a pinned `--week`/`--today` build whose archive does hold later weeks; count only planned weeks with no sitting in the archive, or drop the clause when the week is pinned.
6. Smaller: the calendar index page and `.ics` files are read without a size cap, and the index goes through stdlib `html.parser` (quadratic on hostile markup before the 2025 patch releases); `urlopen` follows a redirect from bundestag.de to any host, and the host check ignores the port; the cache and feed temp files are a fixed name in the published `data/` and `feeds/`, with no lock; `refresh_if_due` and `render_site` both load a damaged cache, so it warns twice; `CHANNEL_TITLE` repeats the puls.html `<title>` literal (its comment says it is the one place to change); the feed calls `render_html._entry_protocol` (private); `_is_due` uses bare literals for October and the daily retry; `build_payload(weeks_back=)` and `refresh_if_due(max_age_days=)` are parameters no caller sets.
7. ~~From the 0.46.17.0 ship review: `_cut` separator controls, `_XML_ILLEGAL` surrogates and U+FFFE/U+FFFF, the invalid-URL warning with `repr()` or fully hidden `@` value~~ (done 2026-11-18: spaced, extended, and the warning shows `scheme://host/` with userinfo masked, `ungueltig` when unparseable). Still open from that fix's review: (a) `_XML_ILLEGAL` covers the RSS text only, `write()` first dumps the JSON payload with `ensure_ascii=False` and writes UTF-8, which still raises `UnicodeEncodeError` on a lone surrogate in a title (`'a\ud800b'`); no current input carries one (entries come from the store or cache, sqlite text cannot hold one), fix by sanitising titles when the payload is built or by `ensure_ascii=True`; (b) `_shown_url` masks the host as `***` whenever `@` appears outside the netloc, also for a harmless query (`https://pulse.example.org/?mail=a@b` logs `https://***/`); conservative and leaks nothing, mask only when the netloc itself is the secret if the operator needs the host; (c) from the v0.46.25.0 ship review: the separator spacing sits in `_cut`, which only the item title uses, so the item description (`_item_description`, written through `_xml_text` alone) still glues two words at a `\x0b`, `\x0c` or `\x1c`-`\x1f` in a lead title or sibling title (`Titel\x0bmit` reads `Titelmit`); whether any stored title carries one is not checked; fix by spacing `_SPLIT_SEPARATORS` inside `_xml_text` so both paths share it; (d) `_shown_url` logs an IPv6 host without brackets (`https://::1/`), log line only.

**Why:** (1) is the one unverified input format. The rest fail soft, need an operator mistake, or have no current input (RSS is written only with `OPEN_PARLAMENT_SITE_URL`, which nothing sets yet).

**Effort:** M
**Priority:** P2 ((4) before a public feed)
**Depends on:** None

## Fakten

Design doc: `docs/designs/fakt-der-woche.md` (office hours, 2026-09-19). The session chose Approach A (engine + two metrics + one weekly SVG card + Methodik, registry-shaped) as a **test run** of the concept; Approach A (A0 + A1, all eight metrics, weekly and monthly) shipped in v0.6.0.0. The items below are Approach B/C, the full implementation A was the test for. They are deliberately not discarded.

### Two comments still say the metric caveat is exported

**What:** Since export format 29 the release holds no `fact_metrics`. The `metric_row` docstring in `scripts/facts.py` still calls the caveat "stored and exported", and the "Value (review 2026-11-01)" comment above `test_the_stored_caveat_has_its_coverage_slot_filled` in `tests/test_facts.py` still names the download `fact_metrics-local.csv.gz`. Drop the export from both.

**Why:** Code review of the format 29 branch, 2026-11-27. Comments only, so deferred under `CLAUDE.md`, "Review findings: fix now or defer". No output or test result depends on them.

**Effort:** S

### Pin the two format 29 Daten sentences in a test

**What:** No test reads the clause "die Tabellen zum Fakt der Woche entfernt" in `manifest["transformation"]` (`_run_export`, `scripts/build_site.py`) or the Daten lede's "Die Tabellen mit den berechneten Kennzahlen zum Fakt der Woche sind nicht enthalten" (`render_database_page`). Add one assertion each, e.g. in `test_the_release_holds_no_facts_table_and_the_store_keeps_them` and an existing `render_database_page` test. Drop both with the sentences once Fakt der Woche leaves the site ("Apply the v1 surface list").

**Why:** /gstack-ship coverage audit of v0.46.60.0, 2026-11-27: 10 of 12 changed paths tested; these two are wording only, so deferred under `CLAUDE.md`. Both sentences are right in the rendered clone output.

**Effort:** S

### Fakt der Woche, rasterize and post one card

**What:** Open a published Fakt der Woche card, rasterise it with `qlmanage` (or equivalent), and post it. The one A1 "done when" criterion that isn't code - split out on its own so it doesn't keep a fully-shipped engineering item sitting open.

**Why:** A1's design doc lists this as part of proving the cards are postable; intentionally not gated on the v0.6.0.0 ship (2026-09-24 ship decision D1: manual/promotional action, unrelated to code correctness).

**Effort:** S
**Priority:** P3
**Depends on:** A1 shipped (done)

### Fakt der Woche, publication ledger (`facts_published`)

**What:** A `facts_published` table (or a JSON file under `data/`) appended the first time a week's card is selected, preserved across online rebuilds the way roster rows are (`rebuild_database_from_entries`, `scripts/build_site.py:1606`), never overwritten; the week page shows "veröffentlicht als … / aktuell …" when they differ.

**Why:** A1 only promises "spätere Wochen ändern frühere Karten nicht"; data corrections and metric version bumps can still change an old card, and the changed-winners report only lands in the build log. The ledger makes a posted card reproducible forever and lets the site show its own corrections. Chosen at the eng review (D11: 11A now, ledger recorded) on 2026-09-19.

**Context:** Needs a preservation path through the rebuild (like `preserve_roster`) or a file outside the store, plus two-value rendering on the week page. Not worth building before a card has actually been posted.

**Effort:** M
**Priority:** P3
**Depends on:** A1 shipped and at least one card posted

### One rule for a Tagesordnungspunkt's Thema (lead Vorgang), computed once at persist time

**What:** Compute a Tagesordnungspunkt's Thema/lead Vorgang once, at persist time, with `topic_identity`'s full rule (`derive.agenda_procedures`: `mitberaten` twins, `equal_weight`), and store it. `LEAD_POSITION_CTE` (`scripts/facts.py`) and the `_lead_position_topic` TEMP table in `build_site._ensure_lead_position_tables` then read the stored value instead of re-implementing a simpler rule in SQL (no twins, no `equal_weight`).

**Why:** Until the rule exists once, the Wochenradar and a Fakt card (`laengste-debatte` and the other metrics that name a topic) can name different Themen for the same TOP. Split from the `meistdiskutierter-vorgang` item (done 2026-10-30, see Completed), whose metric no longer uses a lead Vorgang at all.

**Context:** Adds a stored column to `agenda_items`, so it touches the store schema; do it with or after "The store owns its schema and its rebuild". Any metric that names a topic then needs a version bump.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Fakt der Woche, Approach B: site-wide facts layer (full implementation)

**What:** On top of A1: MP-level metrics via `mp_canonical` (a TEMP table `facts.ensure_canonical` fills from the persisted `mps.person_id`) (first speech in the Bundestag, longest speech of the WP, lone dissent against the own Fraktion; never attendance rankings), proceeding-level metrics (see Approach C), badge hooks in the dossier and MP renderers ("in dieser Woche: knappste Abstimmung der Wahlperiode", "hielt die längste Rede der 21. Wahlperiode") that read from `facts`, and an Open Discourse-compatible export view/CSV variant (their column names for `speeches`, `contributions`, `politicians`, `factions`, `electoral_terms`) so WP20/21 slots into existing notebooks. Done when every badge on a rebuilt site resolves to a `facts` row and the compatibility CSVs load in an Open Discourse notebook unchanged.

**Why:** A0/A1 prove the rule on a side page; B is the distinguishing feature on every page ("every number on this site knows how unusual it is") and the "build on my work" surface. Decided at office hours 2026-09-19: A is the test run, B is the full implementation, not discarded.

**Context:** Adding a metric is a registry entry plus a test once A's shape exists. The badge hooks touch `render_vote_summary` (`scripts/features/votes.py`) and the MP page renderer; keep the fixed Fraktion order and the "kein Redebeitrag" rule from the Plenarwatch-Lücken items. Open Discourse's `contributions` parsing is the reference for the Zwischenrufe item below. feed.json/RSS stay behind the Daten pilot gate.

**Effort:** L
**Priority:** P2
**Depends on:** A1 shipped and A0's pass criteria met

### Fakt der Woche, Approach C: proceeding-trajectory metrics and a timeline page

**What:** A third metric family over the joins (returns of a proceeding to the plenary, speech volume across its debates, final roll-call margin) with a `fakt/<year>-W<ww>.html` card that opens a per-proceeding timeline (debates → speakers → documents → votes). Done when the timeline renders for a proceeding with ≥3 plenary appearances and the card states "seit Beginn unserer Abdeckung (Januar 2022)" wherever a count is censored by the store's start date.

**Why:** Codex's lateral at office hours 2026-09-19: the joins are the asset the corpora lack, and a card that opens a story beats a number. Deferred behind A and B because it needs a bill/timeline page that does not exist and better proceeding titles (see "LLM five-word topic label per Tagesordnungspunkt" under Puls).

**Effort:** L
**Priority:** P3
**Depends on:** Approach B; a bill/timeline page; the LLM topic-label item

## Gesetzesvorhaben


## Abgeordnete

### Link `mdb_zugehoerigkeiten` to the MP pages

**What:** `mdb_zugehoerigkeiten.mdb_id` is the same number as the protocol XML Redner-ID (`mps.xml_redner_id`; checked on Dobrindt 11003516 and Kraft 11004792). Join the two through the person registry. Each Personenseite then shows its Mandat dates and its Zugehörigkeit history per Wahlperiode, and R1/R3 can take the Fraktion of a Rede's or Stimme's date instead of the representative record's.

Done when:
- a Personenseite lists its Mandate and Zugehörigkeiten from the store;
- the join's unmatched ids are counted in the build log.

**Why:** Left out of C1 by design: the seat counts need no person link.

**Context:**
- **Redner-ID collision:** one Redner-ID can name two people (Completed, "The Bundestag XML gives one Redner-ID to two people (11005304)"). Guard that case.
- **Government MdBs:** government MdBs without a roster row have Stammdaten rows, which ties in with "List MdBs in a government office as Abgeordnete".

**Effort:** M
**Priority:** P3
**Depends on:** None

### Placeholder Redner ids put one speaker on two Personenseiten

**What:** (2026-11-25, v0.46.53.0: 14 MdBs, Dahmen among them, are joined by a reviewed `same_person` entry, see `docs/source-errors.md` E15. The government members, Bundesrat members and guests are open and can use one once the owner decides on government roles; the figures below predate it.) (Re-measured 2026-11-12 on the fresh 718-sitting store: 93 placeholder records, 89 with Reden; Dahmen 7/37 and Giffey 34 unchanged. The other per-person figures below predate #141.) 98 `mps` records have an `xml:99999…` key, a placeholder-looking Redner id in the Bundestag XML. 86 of them are a person of their own although the same name also has another person, holding 463 Reden and 1,423 other Beiträge. Examples: Svenja Schulze (48 Reden, 262 Beiträge), Dr. Franziska Giffey (34, 119), Klara Geywitz (27, 157), Dr. Janosch Dahmen (7 Reden under `999990105`, 37 on his main page). Measured 2026-11-05 on e7b06f3: the same in a store-less build and an upgraded store, and E4 does not touch it. Since 2026-11-07 the records `xml:999990108`, `xml:999990124`, `xml:999990127`, `xml:999990134` and `xml:999990141` are gone (`docs/source-errors.md` E7, C8). So for Widmann-Mauz, Kramme and Ferlemann this decision was taken ahead of it: their Staatssekretär units are on their main pages, because no record could stay on an id shared with someone else. Object here if that is wrong for them.

**Why:** A reader sees part of a person's Reden on each page, so a page's Reden count is short. This has not been checked against the intent: a comment in `derive.py` reads one such id (`999990013`) as an explicit government role, so the split may be deliberate for some of them, though not obviously for Dahmen, who held no government post. Decide that first, then report the moved person counts and pages old/new.

**Context:** The name matching behind these counts ignores titles and anything after the first comma. Registry territory: needs a registry reviewer.

**Effort:** M
**Priority:** P2
**Depends on:** None

### The Abgeordnete index scrolls sideways at 375px

**What:** At 375px the table on `abgeordnete/index.html` (`table.mp-table`, columns Name, Fraktion, Wahlkreis / Bundesland, Reden) is 404px wide, so the page scrolls horizontally and the Reden column sits past the edge. Found in the /ship browser check of 0.41.0.0 (2026-11-13, dark mode, store of 718 sittings); that release touches no rendering code, so this predates it. The Personenseiten themselves do not overflow.

**Why:** On a phone the Reden count is cut off unless the reader scrolls the whole page sideways.

**Context:** Fix with a scroll container around the table or by folding Wahlkreis / Bundesland under the name below a breakpoint, then check at 375px and in dark mode (DESIGN.md).

**Effort:** S
**Priority:** P3
**Depends on:** None

### Roster duplicates: what the build and its code review leave open

**What:** From `docs/plans/roster-duplicates/report.md` (v0.46.53.0) and the code review of 2026-11-24. No current input reaches items 1, 2 and 5.
1. **Two differently marked voters join one bare speaker. Reproduced, latent; would merge two real people.** Pass 3 of `person_registry.match_rows` asks `_namesakes` of the anchor and each voter, never of two voters. Speaker "Ada Schmidt" (WP 18, 19) without a joined roster record, voters "Schmidt (Köln), Ada" (WP 18) and "Schmidt (Bonn), Ada" (WP 19) without a shared roll call or a contradicting member number: all three become one person, where before v0.46.53.0 each marked voter stayed alone. No roll-call record of the 806 sittings prints a Wahlkreiszusatz. Fix: ask it of every pair of `groups`, and in the final `by_anchor` clash check; test first.
2. **A listed Redner-ID printed only for another person is not refused. Reproduced, latent; would merge two real people.** `require_reviewed_redner_ids` compares the names within one record. A store in which `xml:999990105` is printed only for "Bea Fremd", beside 11004962 for Janosch Dahmen, passes it, and the `same_person` entry joins the two durably. None of the 806 XML files prints a listed id for anyone else. Fix: run the same name check over the names of all live records of one entry. (Two names that share a word pass it either way.)
3. ~~**Page headings follow DIP's spelling.** "Aniko Glogowski-Merten", "Zada Salihovic" and "Ana-Maria Trasnea" lose an accent the Bundestag prints, and recipes r1 and r3 show the same label.~~ **Built 2026-11-26** (`claude/accent-headings-67b4b7`): `person_registry.accented_label` gives the heading and the recipes' label the accents another printing of the person adds and nothing else, reading a roll call's "surname, given name" in the label's word order too; the export writes it to `mp_canonical.accented_name` (export format 27). Six headings move: the three, "Sevim Dağdelen", "Aydan Özoğuz" and "Adis Ahmetović"; the MdB-Stammdaten of the 2026-11-26 replay copy spell all six with the accent. Ahmetović's is printed only in the roll-call lists, in 177 of the 281 roll calls with his Stimme in the cached reports; a first version of the rule left it out because it counted by `mps.display_name`, which shows the accented spelling for 3 Stimmen only. Run against the same replay copy's store, the current code leaves no page whose printings add an accent its heading lacks; the HTML saved in `.context/accents-after` predates the Ahmetović fix and still heads his page "Adis Ahmetovic". A Wahlkreiszusatz is no accent: "Achim Post (Minden)" stays, the Bundestag prints the same bracket as `<ortszusatz>`. The Abgeordnete list's search strips accents from both sides; with the new headings "Dagdelen" or "Salihovic" would have found nobody ("Mijatovic" and "Muller" already did not). By design, one accented printing wins however rare it is; and a source record's own `mps.display_name` is still the spelling `person_registry._pair_rank` ranks first, with alphabetical order only as its last tie-break ("Sevim Dagdelen", "Ahmetovic, Adis"). Recipe r3 breaks a tie by that unaccented name, not by the shown label, so an accent this rule adds never changes who is in its five (found by Codex at ship); a source spelling that itself changes can still move a tie.
4. **Wording:** CONTEXT.md "Namensabgleich" puts the fold into the sentence on roll-call records, although pass 2 and the stale-roster pass use it too; docs/stable-ids.md names the arrays of the corrections file without `dip_successors` and `same_person`, both required.
5. **Input edges:** the guard skips its check when the two sides print one (name, party) pair alike in another bucket, as any exact pair always joined; a voter of other Wahlperioden printed with another accent or mark vetoes the whole folded bucket, so a valid voter beside it stays unjoined (none of the 806 sittings); two `same_person` ids with two different trusted abgeordnetenwatch ids would pull the record of the second in (no record holds a trusted id on an offline store); `xml:0001` is accepted in `same_person`, matches nothing and passes the partition check (`_validate_same_person`); a name of combining marks only folds to "" (`_bucket_name`), which `name_party_keys` no longer drops; a `wahlperiode` text such as "2021-03" would add 2021 and 3 (`_wahlperioden`).
6. **A plain `--offline` render of a store from before the change.** `mp_keys` gives both records of a `same_person` entry the entry's first id, so `collect_abgeordnete` sees two owners for it and drops it from the link lookup (`xml:11004962` Dahmen, `xml:11003550` Heller) until the store is repersisted. Links go through the occurrence bindings, which are there; Codex found no broken one.
7. **A listed id that matches no record is silently inert** (a typo such as `xml:98` for `xml:99`); a count of entries with fewer than two ids in the store would show it. Removing an entry keeps the merge as an alias until a fresh build (docs/stable-ids.md says so; its sentence "an incremental replay and a fresh replay ... group records identically" holds for unchanged corrections).
8. **Dark mode, predates v0.46.53.0:** on a Personenseite the box "Wahlperioden" (`.field`) prints pale text on white (seen on `p-000650`, 2026-11-25; computed colours rgb(230, 237, 243) on rgb(255, 255, 255)); the buttons "Alle Abgeordnete" and "Bundestag-Profil" are white too. Also predates, seen 2026-11-26 on `p-000300` at 1280px, light and dark: in "Namentliche Abstimmungen" the first titles wrap in a column about 60px wide and break mid-word ("Änderun / g des").
9. **Smells:** `same_person()` returns a map but reads like a predicate; `_load_rows` and `compare_store_values._zusammenfuehrung` repeat the pairing of vote and spoken evidence.

**Why:** Items 1 and 2 are the two ways the new rules could merge two people if a source ever prints such input.

**Effort:** S (items 1 and 2)
**Priority:** P2
**Depends on:** None

### Accent headings: what the code review of 2026-11-26 leaves open

**What:** Non-correctness findings of the `code-review high` of `claude/accent-headings-67b4b7`.
1. **A pre-format-27 baseline shows no r3 row count.** `compare_store_values._recipe_rows` runs this tree's recipe SQL on each store's own Verteilkopie. `REPRESENTATIVE_SQL` now reads `mp_canonical.accented_name`, so on a copy exported before format 27 the SQL fails and the old side prints "unavailable" (`.context/site`, format 22: main's tool gives 1,432 r3 rows, this branch's none; both give 1,432 on a copy exported by this branch, then format 26). A baseline rebuilt on format 27 shows it again. Otherwise have the tool say that the copy is older than the recipe.
2. **Search test and comment.** `test_the_abgeordnete_list_search_ignores_accents_on_both_sides` only looks for three strings in the script, so a filter that hides every row would pass it. (The accent searches worked when the script ran in Node on the 1,605 rows of the replayed list page on 2026-11-26; the page was not opened in a browser.) The comment beside `fold` in `render_abgeordnete_script` says "as in the bill search", but the bill search also folds ß to ss and the list search does not. Codex at ship: `fold` runs after `trim`, so a query that starts with a pasted combining mark and a space ("\u0301 Sevim") folds to " sevim" and misses rows, and a query of a combining mark alone folds to empty and clears the filter; trim after folding.
3. **Fact receipts keep the source spelling.** The red team at ship: Fakt receipts name the person from `mps.display_name` (`facts.py` queries near lines 342, 482 and 538; the receipt name in `build_site.py` near line 11058) and link to the Personenseite, so a receipt can read "Sevim Dagdelen" under a heading "Sevim Dağdelen". Vote member lists and Rede pages print the source spelling by design. Either resolve the receipt name through `mp_canonical.accented_name`, or say in DATA.md which labels keep the source spelling.

**Why:** Item 1 weakens the before-and-after comparison of a data correction once, until the baseline is rebuilt. Item 2 leaves the search without a behaviour test. Item 3 shows one person under two spellings on linked pages.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Government-office DIP records: a second person without a page

**What:** DIP issued five MdBs a new person record for a government office and keeps the old MdB record on the roster: Linnemann 1173 → 8250, Otte 615 → 8226, Steiniger 1624 → 8255, Castellucci 1537 → 8247, Bilger 1013 → 8251 (2026-11-12 store). The new record is a person of its own with no Reden, no Stimmen and no page; the MdB page is complete. They are not in `dip_successors`, because there the old record would lose `is_mdb` and the page its biography.

**Why:** The published registry tables count each of them as two persons. No page or figure on a page moves.

**Context:** A `dip_successors` entry in the other direction (new → old), or a reviewed merge, would join them. Decide when the registry tables are first published.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Registry fix review (dip_successors, live preserved roster rows): deferred findings (2026-11-13)

**What:** Non-correctness findings from the `code-review high` of the registry fix (`docs/plans/registry-split-koestering-krampe.md`). None moves a figure on the 2026-11-12 reference store. The review's one gate gap (no hard replay-vs-fresh check once the input is itself a replay) was fixed in the same branch with `replay_vs_fresh`, and so was the page keying of `person_pages` (a person with a binding the input lacks showed as lost plus gained instead of changed).
- (a) **A `dip_successors` entry cannot be withdrawn in a replay.** Pass 1 joins the old and new records durably (the retired person key stays an alias), and the old row is stored with `is_mdb = 0` and no `ever_mdb`. Deleting or correcting the entry therefore leaves the merge in place. `_read_roster_rows` then keeps the old row only through `is_mdb`, `roster_member` or `superseded_dip_person`, and all three are false, so every offline replay drops the record until the next `--enrich mp-roster` build. A wrong entry needs a `splits` entry, and the removal needs the old row to come back from the roster. Latent: both entries are reviewed.
- (b) **A successor the roster stops listing.** `ingest_mdb_roster` warns when the roster lists a superseded id without its successor, but `upsert_mp` still stores the old record as a non-MdB, so the person has no roster MdB record at all. If DIP dropped 8257 and kept 8054, Krampe's page would lose `is_mdb`, the roster Wahlperioden and the biography until the entry is edited. Consider keeping `is_mdb` on the old record when its successor is not on this roster, or refusing the build. Latent.
- (d) **Test gap:** no test drives `run_gate` with the new checks (`replay_keeps_input_grouping_and_pages`, `fresh_build_lists_the_input_roster`, `replay_groups_like_fresh`): the snapshot taken before the replay, and the fresh store passed to `replay_vs_fresh`. A refactor that snapshots after the replay would pass every unit test. Only the full-data receipt shows the checks working.
- (e) ~~**Efficiency:** `dip_successors()` rebuilt its dict on every call.~~ Done 2026-11-17 (see Completed, "Shared Redner-IDs: loader checks, role words, one record load").
- (f) **Left from the fix of 2026-11-17** (`_read_roster_rows` now keeps a superseded-id row only when its `function` holds the exact "MdB"): a row a report sampled under the old id whose DIP `funktion` is itself "MdB" still reads as a roster row, since `mps` keeps no mark of which source wrote a row. Every cached report samples only the successor ids. A sharper test would also require `person_roles_json`, which only the roster ingest writes; check that every stored roster row of an older store carries it first.
- ~~(i) **A gate edge in `validate_store_gate.persist_only`**~~ **Not open (checked 2026-11-18):** `persist_only` reads its protocols with `load_cached_protocols`, which already merges `data/plenarprotokoll-catalog.json` with the cached reports, so a catalog Wahlperiode with no cached sitting is counted; pinned by a test. (Its second half was fixed 2026-11-17.)

**Effort:** S each
**Priority:** P3 ((a) and (b) P2 if an entry is ever revised)
**Depends on:** None

### Group MP pages by Wahlperiode and write abgeordnete.json without indent

**What:** Group or page the speech and vote rows on each MP page by Wahlperiode, and write `data/abgeordnete.json` without `indent=2`.

**Why:** After A3 a long-serving MdB shows up to twelve years of Reden and roll-call votes in one list, and the JSON grows with them (A3 review D9, 2026-10-19). Sizes after A3: measured in the A3 Phase 4 check.

**Context:** MP detail page `render_abgeordnete_detail` (`scripts/build_site.py:9902`); JSON dump `:10102`.

**Effort:** M
**Priority:** P3
**Depends on:** A3 (v1 coverage)

### Store DIP `person_roles` so a Rede without a Zusammenschluss uses the Zugehörigkeit of its Wahlperiode

**What:** ADR 0001 says a Rede whose Plenarprotokoll names no Zusammenschluss counts for the speaker's Zugehörigkeit on the date of the Sitzung. The store keeps no membership history: `mps.person_roles_json` is DIP's `funktion` list, and `compact_person` drops DIP's `person_roles` (fraktion and Wahlperiode per role). The Rede therefore counts for the speaker's party as the store holds it. Keep `person_roles`, and let `derive` pick the role of the Rede's Wahlperiode.

**Update 2026-11-01:** `mdb_zugehoerigkeiten` (C1) holds the Zugehörigkeit per day, keyed by the Redner-ID number. With "Link `mdb_zugehoerigkeiten` to the MP pages", the Rede's date can pick it directly, and DIP's `person_roles` are no longer needed for this.

**Why:** Measured 2026-09-29: only 1 Rede (20/109 ID2010905000) has neither a Zusammenschluss nor a Sprechrolle, so the approximation costs almost nothing today; `compare_store_values.py` reports the count so it stays visible.

**Effort:** S
**Priority:** P3
**Depends on:** None

### List MdBs in a government office as Abgeordnete

**What:** DIP's `funktion` holds only a person's current office, so 48 WP 21 MdBs whose office is Parl. Staatssekretär (27), Bundesminister (8), Staatsminister (7), Vizepräsident(in) (4) or another government one are not in the roster: the Abgeordnete list has 589 of about 630. Their Mandat shows in DIP only as a `person_roles` entry with a `fraktion` for the Wahlperiode, and not even that for some (Merz, Dobrindt, Dorothee Bär, Wadephul: roles end at WP 20 on 2026-10-30), so DIP alone cannot list all of them; the Bundestag's MdB-Stammdaten (MDB_STAMMDATEN XML, with MDBWP_VON/BIS) can, and would also give Mandat end dates.

**Why:** They are MdBs (CONTEXT.md) and the list says it is complete.

**Update 2026-11-01:** the MdB-Stammdaten are now in the store (C1). `mdb_zugehoerigkeiten` has a row for every Mandat from WP 18 on, these 48 included, with Mandat dates. The roster rule can take membership from there instead of DIP's `person_roles`; the registry join for party-less Sprechrolle records is still needed.

**Context:** Tried 2026-10-30 with the `person_roles` rule (637 listed) and backed out: the registry's name guesses match on (name, party), and a Rede given as a member of the Bundesregierung has no party, so 29 of the 48 split into an Abgeordnete row without Reden and a separate Redner page with them (5 such splits before). Needs, first, a registry rule that joins a party-less Sprechrolle record to a roster record of the same name (`person_registry.match_rows`, A.2 territory: guard namesakes), then the roster rule (`derive.is_mdb_funktion` plus the Fraktion role, display name = the name segment of DIP's `titel`, Fraktion from the role when the top-level field is empty).

**Effort:** M
**Priority:** P2
**Depends on:** None

### Apply the voter-link patch after refetching the WP 18/19 roll-call lists

**What:** `docs/plans/a3-voter-profile-links.patch` (`derive.person_profile_url` plus tests) accepts bundestag.de's WP 19 archive biographies and `/redirect/<n>` links as voter profile links, so pass 3 can key WP 18/19 voters by member number. It changes nothing on the A3 store until the roll-call lists are fetched again: `full`'s reports were written after #107 dropped the WP 18/19 links. Steps:
1. Refetch about 306 roll-call lists from bundestag.de (WP 18 127, WP 19 179).
2. Apply the patch.
3. Repersist and report persons old/new.

**Why:**
- WP 18/19 voter pages would link to the archived biography.
- WP 18 title variants would become one voter record.
- A partial refetch makes things worse. A hybrid measurement with only 5 linked reports split 16 persons and joined 2 (1,942 → 1,956), because it mixes `/redirect/N` keys with name+party keys. So refetch all 306 lists or none.

**Context:** "The voter-link patch (not applied)" in [the Phase 4 record](docs/plans/a3-phase4.md). Owner decision 2026-11-01: deferred, not part of the A3 merge.

**Effort:** M (mostly fetch time)
**Priority:** P3
**Depends on:** A3 merged

## Design

### Apply DESIGN.md to the site

**What:** `DESIGN.md` ("Stimmkarte") was written and approved by the owner on 2026-11-04, and revised with the owner on 2026-11-06. No site page uses it yet. Apply it in the current Python renderer:
1. **One shared stylesheet.** Replace each page's inline `<style>` (41,232 bytes on a dossier, repeated on every page) and its own `:root` block with one cached file, linked relatively so every page depth works.
2. **Fonts.** Self-host D-DIN Condensed Bold, Atkinson Hyperlegible Next and Mono as WOFF2 (about 95 KB), with their OFL licence texts. Serve D-DIN unmodified: its names are reserved. The Datenschutz sentence about same-host assets stays true; check it when this lands.
3. **Fraktion colours.** Replace `PARTY_COLORS` in `render_html.py` with the tuned values. Bundesregierung, Bundesrat and fraktionslos lose their hues. Today's values were not tuned against the design's grounds.
4. **Components.** Vote wall and strip, tally, source line, origin line, gap, slip versus ground, navigation, Stand line, Zitieren line, vote lead, home doors, Daten's release blocks and CSV control. Votes pages first: the archive now renders from the store (#133). Do not convert `api-sitzungen.html`, `settings.html`, Fakt der Woche or the AI summary: all are out of v1 (`docs/plans/v1-scope-review.md`).

**Why:** the owner finds the site unattractive, and the design system does nothing until pages use it. Every page has to carry the token blocks and the font stack today.

**Context:**
- `DESIGN.md` holds the rules and a component inventory with tokens for the stylesheet.
- Preview on real data, every surface at 375 px and in dark mode, with a switch back to the earlier look and a page comparing grounds: `~/.gstack/projects/LucaAlv-poliwatch/designs/design-system-20261104/stimmkarte-v2.html`, generator `build_preview_v2.py` beside it, for values and markup.
- Known limits are in DESIGN.md under Colors: Fraktion hues fail colour-blind separation, so the rules "always with the name" and "facet, never overlay" are binding. Ja and Nein are close in lightness in dark mode.
- Nobody outside this project has seen the design. The five-reader test runs after this rollout, just before launch (decision Q16), so keep to `DESIGN.md` "Held Open Until the Reader Test": the ground and the vote wall stay token-only. Beside its tasks, ask what the edged sheet means and what a Ja on the BAföG vote means.
- Age and overdue are worked out in the browser (`DESIGN.md`, Stand line), which retires `STALE_AFTER_WEEKS`, "Auswertung vom" and the "Woche läuft" state in `build_site.py`. The due date needs the scheduled workflow's rule; the identifier format needs the release work.
- The Zitieren line (`DESIGN.md`) needs three things from the release work: which Sitzungen the stable release holds, a comparison of each record against that release (without it, "unverändert" may not be printed), and a page rebuild whenever a release is marked stable. A site build today has none of them.
- The origin line must name what each sheet's rows were actually read from, so check each renderer's source when applying it. A person page mixes DIP (Funktion, Wahlperioden) and abgeordnetenwatch.de (Geburtsjahr, Beruf, Bundesland, Wahlkreis). The preview's person sheet is too narrow to show this: it has one DIP line, and its Fraktion and Wahlkreis rows need checking.
- The CSV control lists a release's files, because no single archive exists. One archive per release would make it a direct download; decide that in the release work.
- The Puls sparkline's cut marks (`.spark-gap`, `.spark-bar.open` in `build_site.py`) are dashed in `var(--muted)`, as the dossier's `.cut-gap`; both move to `--edge` (`DESIGN.md` slip-edge) with the palette.
- The nested cards the puls.html review flagged are absorbed here. `DESIGN.md` makes visited links look like unvisited ones, so every link `:visited` rule goes (`render_html.py`, `build_site.py`).
- Tests assert CSS and markup strings, so expect churn (`tests/test_render_html.py`, `tests/test_build_site.py`, the browser checks). Put an inverted vote in the tests.
- The preview and the chart prototype exist only on the owner's machine, under `~/.gstack`. Copy into the repository whatever the pages need.
- The preview predates E4: `build_preview_v2.py` reads `vote_fractions` as the printed counts, and its store and the A3 store have no `listed_party_id`. Pages need the rule under `DESIGN.md` Vote wall, on a store rebuilt with E4. A row with a re-filed Stimme prints both numbers, which goes beyond today's note (`_refiled_note_html` names the members). Put a re-filed vote in the tests. Release identifiers, dates, sizes, the 29 files in the CSV control and the citation in the preview are examples.
- Deferred from the `/gstack-ship` review of this entry (2026-11-07), none of them a wrong statement on a page today:
  - **Gaps to settle in `DESIGN.md` before building the pieces.** Verdict and Vote lead give no wording when `derive.vote_outcome` is None (22 of 556 votes in the A3 store, and it could be the newest), and the Vote lead has no "berechnet" note for a `result_source` that is not official (356 of 534 verdicts there). Sitzungen promises a reason per excluded sitting: since v0.39.0.0 each of the 86 entries in `coverage-exclusions.json` has a reason code and a sentence, so Sitzungen can print them. The word for a verdict comes from the site's labels (`RESULT_BADGE_LABELS`), not from `derive.vote_outcome`, which returns a code.
  - **Wording that disagrees within `DESIGN.md`.** "Generated text" on a slip is undefined, and the inverted vote's key ("Ja (hier: gegen den Antrag)") stands on the slip although Surfaces lists "für" and "gegen" as ground. The log's rows on display size, a third mode and both doors on the first screen are not marked superseded. "Below 760px" and "Between 760 and 1000px" disagree with `max-width: 760px` at exactly 760. The radar row's title size is not in the front matter. The Stand line example says "Release" where visitors read "Stand". "Six small panels" is fixed only in the log, and the Analysen layout depends on the count. CSS variable and family names need a stated mapping to the front-matter tokens. Atkinson Mono 700 has no use in the type scale, and the five-font count depends on it.
  - **References that need another document.** `docs/plans/v1-scope-review.md` and commit cc0b0f7 are only on `claude/strange-germain-01ea7e`, so decisions Q3 to Q16 can't be followed from main until that lands. "Principle 6" is `PRODUCT.md`'s and "stage 2" the plan's Q1; neither is named as such. The log's "Mehr" is "Weitere Bereiche" in today's code.
  - **Figures tied to one store.** The longest title, 642 characters, holds for the preview store; the A3 store has 1,114. The three-month gap behind "date first" also comes from the preview store: on the A3 store the newest vote is in the latest Sitzungswoche. 252 MB is the A3 build's gzipped SQLite.
  - **States the rules leave open, from the adversarial passes. Settle these with the owner before building vote pages, because each can print something false.** (a) Direction unknown: `recommendation_inversion` returns True or None, never False, and None also covers a conflict, a blocked read and no evidence (`validate_dip_protocol.py`), so the store cannot tell "not inverted" from "not known". NULL mostly means not inverted: in the E4 gate store (619 votes, 2026-11-07 fix applied) 95 are inverted and 15 Beschlussempfehlung votes have no established direction ("Vote direction: what the 2026-11-07 fix left open", item 5). The A3 store's "NULL on 529 of 556" predates the interpretation fixes and measures nothing. `DESIGN.md` has no state for "direction not established" on a Beschlussempfehlung; since the fix the site names the Beschlussempfehlung in such a verdict ("Beschlussempfehlung: Angenommen"), which is true either way. (b) "A week without a roll call says so" and "Letzte namentliche Abstimmung" need complete acquisition (`validate_dip_protocol.py` scan states, the partial warning in `features/votes.py`); partial data must not read as "no vote". (c) A count the source did not give is NULL, today "nicht überliefert" (`tests/test_features_votes.py`), and the strip and totals have no form for it. A member's `vote` can be `unknown`, which the wall's four kinds leave out. (d) Release states: no release yet (`local` builds), no stable release, no DOI, a record in stable but gone from main. "Unverändert" needs its unit defined as every figure printed on the page. Two releases can reach the same Sitzung and differ in an aggregate (E4 moved Abweichungen 3,711 → 3,720), which the "counts over many Sitzungen" state can't say. (e) `DESIGN.md`'s Verdict and Vote lead say an inverted vote reads "Antrag abgelehnt". In the E4 gate store 94 of 95 inverted votes read that after the 2026-11-07 fix and one has no result; before it, vote 990 read "Antrag: Angenommen" from a self-contradicting bundestag.de box (`docs/source-errors.md` E6). `derive.vote_outcome` returns accepted when `result_raw` is rejected, so the page reads the outcome and never hard-codes the word. `inversion_source` has four values (protocol, roll-call page, DIP title, DIP Beschlussfassung), and the excerpt can be a whole title, not a sentence. (f) `person_corrections.json` splits a `redner_id` into two people, so "Quelle: Plenarprotokolle" on a person's Reden needs a row that says where the site decided the person. (g) The next Sitzungswoche is written at build, so a late release can name a past week, and the calendar can be empty.
  - **Other points from those passes, not all checked.** A Fragestunde has contributions and no Reden, and the reading component has no place for them. Small multiples ask for neutral ghost lines while "don't overlay" forbids overlaying, and the Analysen door's reasoning relies on that ban. Fraktion order "by size" has no reference date, tie-break or place for Gruppen and Unbekannt. A tally can mix one tick per Rede and one per ten in a view, and has no cap. First-screen figures use a 667 px screen, and mobile Safari's viewport is smaller; fallback fonts move them too. `box-shadow` edges vanish under forced colours, and print drops background-drawn cards and strips. The strip, controls and fields wear the same edge colour the footer explains as "steht so in der Quelle". `overflow-wrap: anywhere` can collapse table columns on long titles.
  - **Component list and tests.** This entry names fewer components than the `DESIGN.md` inventory, which also has Speech with its blocker (`speeches.text` has no paragraphs) and Small multiples. Tests worth naming: no "unverändert" without a comparison, incomplete member rows give a gap and not a wall, an unmapped Fraktion takes `f-none`, no inline hex in markup, and the word check on data lines. Colour values and card geometry are not asserted.

**Settle while applying:**
- **Fonts without a package manager.** The `@fontsource` packages are a one-time download source. Commit the five WOFF2 files (D-DIN Condensed Bold; Atkinson Next variable, latin and latin-ext; Atkinson Mono 400 and 700) and the licence texts, with no `package.json`.
- **How and in what order (decided 2026-11-10).** `docs/plans/render-layer-and-order.md`:
  - L2 settles the shared layer: package `scripts/render/`, a stylesheet whose token blocks are generated from DESIGN.md, hashed asset names (this replaces the stale-stylesheet item that stood here), the page shell and the components.
  - L5 settles tests: `tests/_page.py`, stylesheet tests, the content compare for restyle PRs, and browser checks ported to `data-*` hooks.
  - The pilot (`votes/index.html`) keeps today's content. The strip and counts on vote rows, the per-vote pages and the Vote lead wait for states (a) to (g) above.
  - Until slice 10, the Stand line's release slot reads "lokaler Build".
- **Reviews until this lands.** The `CLAUDE.md` rule to flag UI that does not match `DESIGN.md` means new or changed UI. Existing pages are this entry, not findings.

**Effort:** L
**Priority:** P2
**Depends on:** The shared layer, step 1 of `docs/plans/render-layer-and-order.md`

### Persist or prove the vote outcome and Abweichler count

**What:**
- **Three definitions exist today:**
  - The site computes a vote's outcome (`derive.vote_outcome`) and Abweichler count (`derive.vote_abweichler_count`, `derive.py:784`; `vote_outcome` at `:886`) at render time.
  - The release defines the outcome as SQL (`docs/project-documentation.md`, about `:665`).
  - The release defines the Abweichler count as recipe `r3-abweichler` (`build_site.py:3664`, tested by `tests/test_mehrheitsvotum.py:163`).
- **Choose one:**
  - Persist both as columns and point the SQL snippet and the recipe at them.
  - Or keep the derive functions and prove on the reference store that they equal the SQL and the recipe on every vote.
- **Never a third definition.** `vote_abweichler_count` returns None unless every group is complete and covers the total, so compare that case first.
- **Report.** Old and new values of any figure that moves.

**Why:** principle 6 and `docs/plans/render-layer-and-order.md` L4. The Vote lead on Home and Aktuell reads the outcome, and the landing page is ported in slice 2.

**Built 2026-11-14** (branch `claude/plan-vote-links-2ed5ac`, `docs/plans/vote-links-and-figures.md` part 2; owner decision 3: persist). `votes.application_result`, `votes.abweichler_count` and `vote_members.abweichung` are written at persist by `derive.vote_outcome`, `derive.vote_abweichler_count` and the new `derive.vote_member_abweichungen`, and rewritten after a `vote_fractions` merge (`persist_store.rewrite_vote_figures`). Recipe r3, the "meiste-abweichler" Fakt (version 2; the plan missed this fourth definition), the votes archive and its badge read the columns; the dossier panel keeps calling the same derive functions on the report. The store gate checks `abweichler_count = SUM(abweichung)`. Replay of the reference store (718 sittings): nothing moved. 619 outcomes equal the old SQL snippet (330 accepted, 269 rejected, 20 NULL); 3,720 Abweichungen in both, the same (vote, MdB) pairs; `abweichler_count` NULL on 0 votes; r3 identical without its LIMIT (1,390 rows) and all six recipe CSVs byte-identical; 0 of 1,922 Fakt values moved; the archive and all 718 dossiers byte-identical. On inputs no current vote has, r3 and the Fakt now count nobody in a partial group and nobody in Unbekannt, where the old SQL counted them.

**Deferred from the PR A code review (2026-11-15), none a wrong figure today:**
1. ~~**Replay comparer.** `scripts/compare_store_values.py` compares r3's rows but not `votes.application_result`, `votes.abweichler_count` or `vote_members.abweichung`, so the README recipe "Validate a data correction" cannot show these columns moving (PR C, the T4 sittings). Add them, old and new per vote.~~ **Done in v0.46.3.0 (2026-11-17):** the comparison has a section for the three columns (the outcome mix, the Abweichler sum and NULL count, the member flags), then each vote both stores hold whose outcome, count or member Abweichungen moved, old and new, with the members (by `mps.identity_key`) whose flag changed. It follows `--cohort`.
2. **Registry fold.** `persist_vote` counts Abweichler from the report's members keyed by `derive.vote_member_identity`, but `registry.bind` can keep two identity keys on one `mps` record; `ON CONFLICT(vote_id, mp_id)` then folds them into one row and the gate check `abweichler_count_matches_members` refuses the store. The ship's Codex pass (2026-11-15) found the quieter variant: when the folded members all agree, the count is 0 = SUM(abweichung), so the gate passes, yet the stored group no longer adds up to its counts and a re-derive from the stored rows gives NULL. 0 such votes on the replayed store: re-deriving all 619 votes from their stored rows gives every persisted count and flag. Fix: derive the figures from the rows after the fold (or refuse a fold that merges two members of one vote), not in the gate.
3. **Badge source by key presence.** `features.votes.render_result_badge` reads `application_result` only where the dict has the key, else recomputes; a store reader that forgets the column silently recomputes. Pass the source explicitly once the dossier panel reads the store (A4 slice 4).
4. **Two stored-vote readers.** `persist_store.stored_vote_groups` re-reads totals, fraction rows and members in the derive shape, as `features.votes.stored_votes` does for the archive; share one reader.
5. ~~**Facts fixture.** `tests/_facts_fixture.py` writes `abweichler_count = sum(flag or 0)` even where a member's group has no fraction row (flag None), where `derive.vote_abweichler_count` gives NULL; compute it with the derive function.~~ **Done 2026-11-17:** the fixture writes each group's fraction counts from its seeded members (optional `abstain`/`absent` totals per vote) and `votes.abweichler_count` from `derive.vote_abweichler_count` over the stored rows. `MeisteAbweichlerTests.VOTE` and the thin-count test now carry member lists whose totals add up (they relied on the old sum: a Treue/Abweichler tie has no Mehrheitsvotum in derive, and totals that do not equal the members give NULL). The fixture's `abweichung` flags still come from the spec's `leading`, not from derive; a vote whose `leading` disagrees with its member counts therefore has flags that differ from the stored rows (no test seeds one).
6. ~~**Plan wording.** `docs/plans/vote-links-and-figures.md` part 2 calls 423 / 176 / 20 the "Outcome mix"; that is `result_raw`. The persisted `application_result` is 330 / 269 / 20 (93 of the 94 `proposition` inversions flip; one has no `result_raw`).~~ **Done 2026-11-18:** the plan labels 423 / 176 / 20 as the `result_raw` mix and gives the persisted 330 / 269 / 20.

**Effort:** S
**Priority:** P2
**Depends on:** None. Needed before A4 slice 2

### Design hand-over leftovers

**What:**
- ~~The re-scope review in `docs/plans/a4-site-from-release.md` still reads as approved ("Approval readiness: PASS"). Only the status line at the top says R10 to R16 are not applied. Add a banner under its heading.~~ **Done 2026-11-18:** a banner under the re-scope heading says its PASS and R10 to R16 are not applied. (The PASS the entry cited at `:1054` belongs to the first review, R1 to R9, which stays in force; the re-scope's own PASS is at `:1746`.)
- ~~`docs/designs/gesetzesvorhaben.md:300` names the removed TODO "DESIGN.md, tokens and a typeface decision".~~ **Done 2026-11-17:** it names "Apply DESIGN.md to the site".
- ~~`README.md:509` and `docs/project-documentation.md:21,329` link to `docs/design/bundestag-pulse-design.md`, deleted in ad389bf.~~ **Done 2026-11-17:** both point at `PRODUCT.md` and `DESIGN.md`; the "Builds on:" lines of `docs/designs/puls-wochenradar.md` and `docs/designs/daten-page.md` name `PRODUCT.md` and say the old file was deleted. Still open: the comment above `scripts/render_html.py:1405` ("The design decision behind this is recorded in docs/design/bundestag-pulse-design.md"), left alone because Stage 2 render work owns that file; point it at `PRODUCT.md` there.

**Why:** none of these moves a figure or misleads a site reader, but each can send a later reader the wrong way.

**Context:** found by the v0.32.1.0 reviews and deferred under CLAUDE.md "Review findings". The `PRODUCT.md` sentence predates that release.

**Effort:** S
**Priority:** P3
**Depends on:** None

## Publication

### Site hosting plan

**What:** Pick the host and make the pages deployable to it. Decided 2026-11-06 (`docs/plans/v1-scope-review.md` Q8): the pages go to a German host with SSH; the data files go to GitHub Releases, and stable releases also to Zenodo. Open: the provider and plan (check prices on the vendor's own page; scope review E16 lists secondary figures only). Pieces:
- (a) Pick the provider.
- (b) The link scheme. `data/` is not deployed wholesale, so every page link into `data/` either points at a release asset or goes. `generation_file_href` changes, because GitHub release assets are flat (see "Write the release script", open decision (b)).
- (c) The deploy step: copy the output without `data/` to the host, plus the deploy gate below.
- (d) `README.md:455-461` still tells a deployer to `rsync` the whole output and says `data/` "ships alongside the pages … the whole cache becomes public". Rewrite it with (c): the report JSONs (`data/plenarprotokoll-*.json`) hold the text of parser-refused Reden and every procedural diagnostic, and the build store holds withheld text, so neither may be deployed (eng review of `docs/plans/text-free-withholding.md`, finding 6, 2026-11-28).

**Size is no longer the problem.** This item started as fitting a capped static host such as GitHub Pages (1 GB). Measured after A3 (2026-10-29, `~/agent-runs/a3/full`, 716 Sitzungen): 5.4 GB total, `data/` 4.1 GB, and 1.35 GB of pages in 6,750 HTML files (`bills/` 664 MB, `protocols/` 519 MB, `abgeordnete/` 139 MB). Two decisions shrink the pages to about 670 MB (scope review E8): both raw dumps are dropped (Q7, 633 MB) and the restyled pages share one stylesheet instead of inline `<style>` (`docs/plans/render-layer-and-order.md` L2, 96 MB). The only German host the scope review priced, Hetzner Webhosting, offers 10 to 300 GB, with SSH from plan L (E16, secondary figures). So hosting needs no size work, provided the chosen plan has room for about 1 GB.

**Why:** The site cannot go public without a host, and the host decides what the Datenschutz page has to say, so it comes before the Impressum and Datenschutz values (scope review Q8).

**Deploy gate (eng review of `docs/plans/impressum-datenschutz-licence.md`, D6, 2026-11-01):** the deploy step this item adds must refuse to publish while any generated page carries `data-operator-missing`, and must name the missing fields. That marker means the Impressum or Datenschutz page still shows "Angabe folgt." where the operator's address, e-mail, host or supervisory authority belongs (§ 18 MStV).

**Effort:** L
**Priority:** P1
**Depends on:** None (absorbs the former "base URL for report JSON" item)

### Scheduled data-release workflow

**What:** A GitHub Actions workflow on a schedule: online build → export → immutable dated release tag → upload assets → `--offline` rebuild with the release's `--data-base-url` → deploy.

**Why:** The design doc's own constraint is "must stay current automatically"; a manual `scripts/publish_release.sh` is upkeep a solo maintainer will eventually miss. The user's explicit decision at the Final Gate keeps PR2 manual for now; this is the follow-up once that has been exercised a few times.

**Effort:** M
**Priority:** P2
**Depends on:** **Blocked** — the release script exists since v0.26.0.0 (dry run by default; since 2026-11-01 every export carries `LICENSE-DATA.md` and the item-10 P1 findings of "Release pipeline: deferred /ship review findings" are fixed, so `--publish` is reachable), but no release has been made and `.github/workflows/` holds only `ci.yml` (2026-10-31); a `GITHUB_TOKEN` with release-upload scope as a repo secret.

### Add atomic/versioned publication promotion

**What:** Build a complete static publication in a staging directory, validate it, and atomically promote the validated version with a documented rollback path.

**Why:** The current in-place writer can leave a partial output tree after a late failure. The fixed-public release makes this safe by treating output as disposable and deployable only after exit 0 plus validation, but atomic promotion would prevent readers or deployment tooling from observing a mixed version at all.

**Context:** Start from `scripts/build_site.py`, which writes many HTML/JSON files directly while SQLite alone uses temporary replacement. Design this together with the real deployment target: staging location, same-filesystem rename requirements, retained versions, cleanup, concurrent-build locking, and rollback semantics. Trigger this work when a deployment pipeline is added, the output directory is served while builds run, or concurrent writers become possible.

**Effort:** L
**Priority:** P3
**Depends on:** A concrete deployment/serving lifecycle

## Community

### Contribution governance: the half that needs the domain

**What:** The parts of ADR 0003 D5 that need no domain shipped in v0.28.0.0 (2026-11-01): `SECURITY.md`, `CODE_OF_CONDUCT.md` (linked from `CONTRIBUTING.md`), the „Datenfehler" and „Fehler auf der Seite" issue forms with triage labels, `config.yml` with `blank_issues_enabled: false` and a security contact link, and the documented `issues_url` that pre-fills the page in the Datenfehler form. Left:
- ~~Switch on GitHub private vulnerability reporting when the repository goes public.~~ Done 2026-11-06 (owner); the repository is public. SECURITY.md said it was not until 2026-11-14.
- `/.well-known/security.txt` on the site.
- A `config.yml` contact link to the Impressum e-mail for private matters (GDPR, corrections from the people concerned, press).

Done when `security.txt` is served by the preview and the private-matters contact link is in the chooser.

**Why:** Private requests need a non-public channel; vulnerability reports need the GitHub channel SECURITY.md names.

**Context:** Decided 2026-09-29 ([ADR 0003](docs/adr/0003-licences-and-impressum.md), D5, amended 2026-11-01). `security.txt` and the contact link need the final domain and the dedicated e-mail address, both also needed by the Impressum item.

**Effort:** S
**Priority:** P3
**Depends on:** Domain and contact address (Impressum item)

### Contribution governance (batch 8): deferred review findings

**What:** The /gstack-review of `fix/todo-batch-8-governance` (2026-11-01) found three things. (1) The page shows the release notation `Release 2026.10.31`, but the Datenfehler `datenstand` placeholder is `data-2026.10.31`, the tag name. SECURITY.md's `data-<YYYY.MM.DD>` also omits the `.N` same-day suffix. Pick one notation. (2) ~~`tests/test_issue_forms.py` checks only ids, labels, quoting and URL drift. Negative controls passed with these breaks: a missing field `label`, `type: textfield`, `body:` renamed, a label typo, broken `config.yml` indentation, a duplicate field label, and a plain scalar ending in `:` (which Psych rejects). Add dependency-free checks for each.~~ **Done 2026-11-17:** `form_problems`, `config_problems` and `plain_scalar_problems`, each with a negative-control test that breaks the committed file the listed way (and a few more: duplicate or missing id, tab indentation, a markdown item without `value`). (3) ~~`ID_LINE` also matches an `id:` line inside a markdown block. Scope it to field indentation.~~ **Done 2026-11-17:** four spaces. (4) ~~From the v0.28.0.0 /ship red team: the Daten footer link always reads „Datenfehler melden (GitHub)", but `--data-issues-url` also accepts `mailto:` and a site-relative path.~~ **Done 2026-11-17:** `issues_link_label` shows „(GitHub)" only for an `https://github.com` host (look-alike hosts, a host behind userinfo such as `github.com@evil.example`, and `http://` do not; see the Impressum/licence review item 14 for the backslash case); `docs/project-documentation.md` says so. ADR 0003 line 112 and the plans still describe the always-GitHub label as it was decided.

**Why:** These are wording and test hygiene. Real schema validity stays an owner check on GitHub (below).

**Effort:** S
**Priority:** P4
**Depends on:** None

### Owner checks after the v0.28.0.0 merge

**What:** Checks that need main or the real store, accepted as pending at the v0.28.0.0 /ship (2026-11-01):
1. GitHub (needs main): the chooser at `/issues/new/choose` lists Datenfehler first, then „Fehler auf der Seite", plus the security link, and blank issues are off; both forms render with no template error; SECURITY.md shows on the Security tab; a Daten page built with the documented `--data-issues-url` opens the Datenfehler form with `seite` filled and the labels applied (the repository is public). The three labels exist (checked with `gh label list`).
2. ~~Real store (with A3's owed rebuild): batch 5's replay on main vs. the branch (equal `_content_digests`, mode, gid and lock path, no staged leftovers; with `--force-export` identical file hashes except table CSV modes 0600→0644); batch 6's panel hashes on `a3/full` and `b4-local` (expect 0 of 556 and 0 of 217 to change); batch 7's `--offline` build before and after with the same `--today` (differences only in `feeds/`, the cache file and the puls.html line plus script), and one online persisting build logging a single `[sitzungskalender]` line with about 22 weeks for 2026.~~ **Closed 2026-11-12, by the fresh online build of the reference store.**
   - The online check passes. Its bootstrap build logged exactly one line, `[sitzungskalender] angelegt: 43 Sitzungswochen aus 2 Dateien`, and `data/sitzungskalender.json` holds 22 weeks for 2026 and 21 for 2027.
   - The batch 5, 6 and 7 before/after comparisons can no longer run as written. `a3/full` and `b4-local` are not on this machine, and later merges move the same outputs. The fresh store's gate covers the code they checked, all at 28799ac: unchanged replay, export match, link audit and publication. Planner decision D8 in `docs/plans/e4-repersist.md`; the owner can reopen it.
3. A look at the ▸/▾ vote-context toggles in Safari and VoiceOver.

**Why:** The v0.28.0.0 /ship could run only the demo build (puls.html byte-identical to main without the cache), the abstract replay (0 of 8,737 change) and the browser checks (25/25); every batch measurement predates A3.

**Effort:** S
**Priority:** P2
**Depends on:** v0.28.0.0 merged; A3's post-merge store rebuild

## Plenarwatch-Lücken

Gap list against [plenarwatch.de](https://plenarwatch.de/) (Plenarwatch GbR, München; 169 posts for WP 21 as of 2026-09-19). Their counting rules live on [/methodik/](https://plenarwatch.de/methodik/); read it before touching any item below rather than re-deriving the rule here. Coverage audit of our code on 2026-09-19: their vote tallies, per-sitting summaries, MP pages and bill tracking we already have (`scripts/features/votes.py`, `summaries.py`, `mp-pages`, `bills`); everything else in their nav (Feed, Zwischenrufe, Präsenz, Muster, Bundestag, Methodik) is a gap or partial. Excluded on purpose: Telegram/YouTube/Instagram and the "Unterstützen" page (distribution, not product).

### A tally-less neighboring decision with no document number of its own can still steal the official badge

**What:** `official_vote_result`'s document-number cross-check (this item's own commit) only refuses when the attributed text names a *different*, specific document number. A neighboring, tally-less decision (e.g. a unanimous show-of-hands item, which needs no "Gesamt"/"Ja: N" marker) that names NO number at all is indistinguishable from this vote's own legitimate number-less outcome sentence, and its outcome word can still be adopted as this vote's official result. Done when a fixture or live page demonstrating this shape is found and a fix (e.g. requiring positional/structural confirmation, not just absence-of-mismatch) is verified against it without regressing the fixture or any of the 8 real votes already pinned in the test suite.

**Why:** Found by the /ship red-team review (2026-09-27), same family as the Beschlussempfehlung-inversion badge caveat already shipped in 85411a4 ("acceptable only while the site is not public"). Latent: every real "Beschluss" narration checked so far — the project's own fixture and every live bundestag.de page fetched during this and the prior review round — attaches a document number to every decision it mentions, including tally-less ones, so this specific shape has not been observed on real data. A cheap fix was explored and rejected: requiring a document-number match whenever the lookahead line starts with a proposition keyword (Gesetzentwurf/Beschlussempfehlung/Entschließungsantrag/...) also rejects the fixture's own legitimate "Gesetzentwurf angenommen" case, which has the identical shape.

**Context:** The badge already discloses "(berechnet)" for any non-official result, so a bleed here would show a false-confidence "Laut Beschluss auf bundestag.de" label with the wrong outcome rather than the honest derived caveat — worse than the inversion caveat, which at least states the right raw counts.

**Update (2026-09-28):** narrowed: the outcome is now only read from the line directly under the tally (a blank "<br/><br/>" line ends the block), which closes the blank-line-separated shape. Still open: two decisions with no blank line between them.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Fraktionsblöcke: what each Fraktion argued, per Tagesordnungspunkt

**What:** Under every debated TOP, a block per Fraktion in the fixed order CDU/CSU, AfD, SPD, Bündnis 90/Die Grünen, Die Linke, fraktionslos (plus Bundesregierung when a minister spoke), each with up to three arguments paraphrased in indirect speech, each argument tied to a verbatim protocol quote ≤125 characters with a page anchor; a Fraktion without a speech gets the explicit line "kein Redebeitrag im Protokoll", never an empty block. Done when the order is enforced in code, every quote passes the verbatim check from the validators item, and the block renders on a full-week offline rebuild.

**Why:** Our summary is one neutral 2–3 sentence paragraph per TOP (`generate_top_summary`, `scripts/validate_dip_protocol.py:915-976`) with up to five receipt chunks; it says what was debated, never who stood where. Plenarwatch's "Was gesagt wurde" section is the part readers quote.

**Context:** The receipts pipeline already carries `speaker.fraktion`, `source_page` and 900-char chunks (`summary_source_chunks`, line 794), so the selection is a grouping over existing chunks: first verified mention per speaker, max three per Fraktion, sorted by protocol page; only the paraphrase is an LLM step. Render next to `render_llm_summary` (`scripts/render_html.py:2241`), gated by `summaries`. The fixed order is a rule, never a prompt instruction.

**Effort:** L
**Priority:** P2
**Depends on:** Deterministic validators

### Deterministic validators that block LLM output before it renders

**What:** Four checks run on every generated summary/Fraktionsblock and fail the build item (falls back to "keine Zusammenfassung") when any fails: (1) vote-sum check, per-fraction `yes+no+abstain+absent == total_count` and fractions sum to the vote totals; (2) verbatim check, every quoted string is a substring of its cited chunk; (3) name check, MP surnames from `mps` appear in generated prose only inside an attributed quote; (4) link check, every generated or derived URL is well-formed and its Drucksache/protocol number matches the vote it sits under. Done when each check has a failing fixture test and the build log counts rejections per check.

**Why:** `parse_summary_response` (`scripts/validate_dip_protocol.py:846-873`) checks JSON shape and that cited chunk ids exist; nothing compares text to source, sums a vote, or looks for names. Plenarwatch lists exactly these as blocking checks on `/methodik/` and it is the basis of their "no interpretation" claim; the Fraktionsblöcke item is unsafe without (2) and (3).

**Context:** Pure functions in `validate_dip_protocol.py` next to `parse_summary_response`; (1) is independent of the LLM and can run at persist time on `vote_fractions`. Plenarwatch also splits writer and validator into two model calls with published prompts; keep that as a follow-up, the deterministic checks come first.

**Effort:** M
**Priority:** P2
**Depends on:** None

### Zwischenrufe: parse `<kommentar>` and count reactions per Fraktion

**What:** Persist every `<kommentar>` element of the protocol XML (the parenthesised "(Beifall bei der SPD)", "(Lachen bei der AfD)", "(Zuruf des Abg. …)", "(Widerspruch …)", "(Unruhe)") as rows in a `reactions` table: sitting, speech, kind (Beifall / Lachen / Heiterkeit / Zuruf / Widerspruch / Unruhe / other), source Fraktion(en) parsed from the text, page. A `zwischenrufe.html` page then shows per-Fraktion counts with four views: absolut, kumulativ, pro Sitz, gleitender Schnitt over sittings, plus totals since a named cabinet date. Done when the reactions CSV is on the Daten page and the page's totals match a SQL recipe.

**Why:** Speech text no longer includes `<kommentar>` (`speech_text_and_paragraphs`, `scripts/validate_dip_protocol.py`, since the Rede-text fix; 6 of 34,771 stored Reden contain "(Beifall bei", checked 2026-09-30), so the signal is dropped entirely rather than typed and counted. It is the data behind the long-term question "who interrupts the debate most" (PRODUCT.md). Plenarwatch's Zwischenrufe tracker is their most-shared page.

**Context:** Element name per the Bundestag DTD `dbtplenarprotokoll.dtd` (`kommentar` inside `rede`); verify against a live cached protocol before writing the parser, since no XML is cached in `.context/` today. Fraktion attribution is a regex over a small closed vocabulary ("bei der", "bei Abgeordneten der", "des Abg."), keep an `unattributed` bucket rather than guessing. 

**Effort:** L
**Priority:** P2 (raised 2026-09-30: long-term angle, PRODUCT.md)
**Depends on:** Fraktion seat counts in the store

### Präsenz: excused MPs from the protocol Anlage, participation per Fraktion over time

**What:** Parse the "Entschuldigte Abgeordnete" Anlage of each protocol into an `excused` table (sitting, mp, Fraktion), then a `praesenz.html` page with: share of each Fraktion that cast at least one roll-call vote per sitting (rolling average across WP 21), the latest vote split into abgestimmt / entschuldigt / weder noch, and the WP average. Done when every sitting with a roll-call vote has a row per Fraktion and the three buckets sum to the seat count.

**Why:** `parse_protocol_xml` (`scripts/validate_dip_protocol.py:1665`) walks `sitzungsverlauf/tagesordnungspunkt` only; no parser reads the list ("entschuldigt" appears only in the `MISTITLED_ZU_PROTOKOLL` comments, E8). Absent counts already sit in `vote_fractions`, so the page is the Anlage parser plus one query. Plenarwatch states the limit plainly ("weder noch" cannot separate absent from present-but-not-voting); copy that caveat onto the page.

**Context:** Anlage lives under `<anlagen>` in the same XML; verify the exact markup on a live protocol first (same caveat as Zwischenrufe). Sittings without a roll-call vote produce no data point, by design, say so on the page.

**Effort:** M
**Priority:** P3
**Depends on:** Fraktion seat counts in the store, Vote outcome badge

### Muster: agreement matrix, coalition patterns and Geschlossenheit

**What:** Three aggregates over all roll-call votes of WP 21: (1) Fraktion × Fraktion matrix, share of votes where both majorities voted alike (diagonal 100 %); (2) per-vote coalition pattern, which Fraktionen sided with the outcome, with "Koalition" meaning CDU/CSU + SPD; (3) Geschlossenheit per Fraktion, share of votes with a single vote value across all its members (one deviating member = "geteilt"). Ship first as three SQL recipes on the Daten page, then as `muster.html`. Done when the recipes run in the build and the page numbers equal the recipe output.

**Why:** The only adjacent metric is recipe `r3-abweichler` (`scripts/build_site.py:3664`), per-MP dissent counts. All three aggregates are queries over `vote_fractions`/`vote_members` that already exist; the page is a renderer.

**Context:** Recipes-first is the tracer bullet: the Daten page already executes SQL at build time and shows the result rows, so the numbers are public and checkable before any chart exists. Fraktionslose are excluded from the matrix and the coalition label, as on plenarwatch.

**Effort:** M
**Priority:** P3
**Depends on:** Vote outcome badge

### Debattenberichte: off-agenda topic mentions across a sitting week

**What:** A detector over speech text that, for a configurable term list, counts mentions per speaker, Fraktion and TOP, and emits a Debattenbericht row when a topic clears the threshold (≥10 speakers from ≥3 Fraktionen across ≥2 TOPs) while being on no TOP title; the report shows total / verified / unverified mention counts, first quote per speaker (max three per Fraktion, sorted by page) and the search terms used. Done when a fixture week with a planted off-agenda term produces exactly one report and a week without produces none ("a missing report is also a data point").

**Why:** Nothing counts topic mentions outside their TOP today (audit 2026-09-19). It is plenarwatch's distinctive post type, but a small share of their output (the Sachsen-Anhalt-Wahl report is the headline case), so it comes after the vote and Fraktion work above.

**Context:** Term list is data, not code (`data/debate-terms.json`); verification = the quote passes the verbatim validator. Reuse the Fraktionsblöcke quote-selection rule. Consider it a week-radar row type on `puls.html` rather than a new page.

**Effort:** L
**Priority:** P4
**Depends on:** Fraktionsblöcke, Deterministic validators

## Recht und Lizenz

### Impressum, Datenschutz and licence files before the site goes public

**Done in v0.30.0.0 (#129)** ([ADR 0003](docs/adr/0003-licences-and-impressum.md), plan `docs/plans/impressum-datenschutz-licence.md`):
- `LICENSE` (MIT).
- The root `LICENSE-DATA.md`, the one licence source, shipped in every export. Its short string is the default `--data-license`.
- `impressum.html` and `datenschutz.html`, rendered from `--operator-file`.
- "Impressum · Datenschutz" in every footer.
- The four-layer licence table on `sources.html#lizenz`.
- A test that pins the AI label.

**What is left (owner inputs):**
- The postal address, after question 1 to the lawyer.
- The dedicated Impressum e-mail address (D5: not a personal address).
- The host and its log retention, after the hosting decision.
- The supervisory authority: the Landesdatenschutzbehörde of the operator's Land.

Until then both pages render these values as `data-operator-missing` placeholders. ~~Also open for the lawyer: § 25 TDDDG on the two localStorage entries (ADR 0003, question 8).~~ Answered 2026-11-21: both moved to `sessionStorage`, and `datenschutz.html` names § 25 Abs. 2 Nr. 2 TDDDG.

Done when no generated page carries `data-operator-missing`. The deploy gate in "Site hosting plan" refuses to publish until then.

**Why:** Name and address are required for any non-private Telemedium (§ 18 Abs. 1 MStV). The DIP terms require naming the source and marking changes on redistribution. Hosting can't ship without either.

**Context:**
- Decisions are made (ADR 0003).
- Before launch, the ADR's open questions go to a lawyer, first of all whether a c/o address is enough under § 18 MStV. That answer decides which address goes in `impressum.html`.
- Re-check § 5 DDG and DIP no. 4d if donations are added.
- Blocks the hosting item, not the other way round.

**Effort:** S (fill in the operator file once the inputs exist)
**Priority:** P2
**Depends on:** Lawyer answer on the address (ADR 0003, question 1)

### Settle the roll-call source for redistribution

**What:**
- Check whether the Plenarprotokoll's „Endgültiges Ergebnis" also lists non-voters, or only Ja/Nein/Enthalten. **Answered 2026-10-31:** 0 of the 232 „Endgültiges Ergebnis" blocks in the cached WP 20/21 protocol XML list non-voters, so only the XLSX roll-call lists carry them.
- Ask parlamentsdokumentation@bundestag.de whether the roll-call XLSX lists may be redistributed. **Sent by the owner on 2026-11-21** (owner decision 1 of the owner-decisions session; the owner worded it from a draft). One e-mail asks three things: (1) whether the per-member results (Ja, Nein, Enthaltung and „nicht abgegeben“) of the roll-call pages and XLSX lists may be redistributed in processed form, on what terms and with what source line; (2) the MdB-Stammdaten rows ("Settle the MdB-Stammdaten redistribution terms"); (3) the test excerpts ("Public repository: follow-ups"). The first `--publish` waits for the answer; other Stage 1 work goes on meanwhile. No reply by 2026-12-12: send a reminder. Record the answer here, in the two entries named, and as an amendment to ADR 0003 that closes open question 5.
- If the answer is no, or only the XLSX carries the non-voters, source per-member votes from the protocol XML or from abgeordnetenwatch (CC0) instead.

**Why:** bundestag.de's default terms are private use only. The Open Data page calls the XLSX lists open data but names no licence (ADR 0003, open question 5).

**Effort:** S (check and e-mail); M if the source must change
**Priority:** P2
**Depends on:** None

### ADR 0003 legal questions: what the research leaves to do

**What:** The owner decided on 2026-11-21 (ADR 0003, amendment 2026-11-21) to answer the open legal questions by research instead of a lawyer: `docs/research/adr-0003-legal-questions-2026-11.md`, research, not legal advice. Left:
- **Before the first `--publish`, question 4.** Write to the Cyber Law Clinic of Universität Hamburg (https://www.jura.uni-hamburg.de/studium/lehrprojekte/law-clinics/cyber-law-clinic/beratung.html; free, not liable, „Bedürftigkeit“ is a step with no stated criteria). Bring the note's proposed bases (Art. 6 Abs. 1 lit. f, Art. 9 Abs. 2 lit. e, Art. 85 with § 23 MStV for third parties named in speeches), a one-page record of processing (Art. 30; the small-organisation exemption does not apply to Art. 9 data) with a DPIA threshold note (Art. 35), and a takedown process (withhold one Rede on a justified request with a reason, as refused Reden are withheld; correct in the next main release; ask Zenodo to restrict a stable version). Ask whether they hold. If the clinic declines, ask the Landesdatenschutzbeauftragte of the operator's Land. Record the answer in ADR 0003. The owner writes the inquiry; an agent can draft it. **Packet drafted 2026-11-22** in `docs/legal/clinic-2026-11/` (German: cover letter, Art. 30 record, Art. 35 threshold note, takedown process, README); sending stays the owner's, after every `OFFEN:` line is settled. **Gap the draft found:** a reviewed `withhold` entry takes a Rede out of `speeches` and every count but keeps its words in `withheld_units.text` and `withheld_turns.text`, which the export ships, so it cannot meet an erasure request; building a text-free kind of withholding (own reason code, NULL text, gate check, ADR 0005/DATA.md wording) comes before the process is offered as existing. **Built 2026-11-29** (ADR 0007, `docs/plans/text-free-withholding.md`): kind `erase`, reason `erased`, any unit, gate and export guard; the takedown draft's „Was fehlt“ points 1 and 2 say so. Zenodo's pages describe withdrawal (DOI kept, record preserved, tombstone) but no way to restrict a published version: ask its support before the first upload. **Left by the review of the packet (2026-11-22), wording only:** whether any of the 88 XML files in `tests/fixtures/` (85 with a Plenarprotokoll root, many shortened) holds a real third party's name is unchecked. The Art. 35 note's WP 248 criteria list is from memory and the cover letter's BGH citation (VI ZR 426/24, 29.07.2025) rests on the note's source link at curia.europa.eu: check both against the originals before sending. **Left by the v0.46.44.0 ship review (Codex), wording only:** (a) `04-takedown-verfahren.md` „Was fehlt“, point 3 says even a marked omission of a name contradicts the marking rule; the note's „Engineering way out“ says a marked omission is acceptable, so separate the fidelity objection from the marking rule. (b) The fixes of that review (commit „fix: pre-landing review fixes“) were read by Claude reviewers only: Codex hit its usage limit before re-reading them, so give them one Codex read before sending.
- **Before the first data release (owner, 2026-11-23):** ~~keep paragraph breaks in `speeches.text` and `contributions.text` (question 7; a speech-text cleaner of its own, a replay, `char_count` moves by one per extra break)~~ **Done 2026-11-23,** with no move of `char_count` (one line feed instead of a space). ~~Say in `LICENSE-DATA.md` that the quoted wording in `documents.forderung`, `vote_passages` and `votes.inversion_excerpt` stays under the DIP layer, and reword „The DIP terms, in particular no. 5, continue to apply to any reuse“ so it reads as the source's notice, not a term (question 2).~~ **Done 2026-11-22:** `LICENSE-DATA.md` passes clause 5 on as „the source's notice, … not a term this file adds“ and says the quoted wording of `documents.forderung` and `votes.inversion_excerpt` stays under the DIP layer; `vote_passages` holds only ids and order (its quoted text is `documents.forderung`), so it is named as pointing there. Left: `votes.inversion_excerpt` still carries the dictionary layer `eigene-auswertung` (its text says source terms stay), where `documents.forderung` carries `eigene-auswertung-uebernommene-quelldaten`; move it only with a `LICENSE_LAYER_SOURCES` check.
- **Before the public site:** home address in the Impressum (question 1); an order-processing agreement with the host (Art. 28 DSGVO, with "Site hosting plan"). When the surface cuts drop the AI summaries, drop `bundestag-pulse-ai-summaries-v1` from `DATENSCHUTZ_STORAGE_KEYS` with them (the demo test fails until both go together); today 4,424 pages of the reference build carry the toggle, so the page is true.
- **Done 2026-11-21 (owner-decisions branch):** `LICENSE-DATA.md` and the data dictionary say that `speeches.text` and `contributions.text` hold only the speaker's own words, without applause, Zwischenrufe or chair text (question 7; 13 of 61,559 stored Reden carry "(Beifall" printed inline in a paragraph, the rest none); `datenschutz.html` names the legal bases, recipients, the archive and Art. 21 (question 4), and the two settings moved to `sessionStorage` with § 25 Abs. 2 Nr. 2 TDDDG named (question 8, checked in a browser on the demo build); the root `LICENSE` names the source and terms of the Bundestag material held in the repository (question 2).
- ~~**Merge the research note to main** (a docs PR from its branch).~~ **Done 2026-11-22:** the note is on main as `docs/research/adr-0003-legal-questions-2026-11.md`. It was read against main that day; statements the owner decisions and PR #204 made false carry an *Update 2026-11-22* line and a "Status on main" section, and its conclusions are unchanged.
- **Left by the review of the owner-decisions PR (2026-11-22), wording only:** ~~(a) `datenschutz.html` says the settings hold "nur in dem Tab"; a duplicated tab copies `sessionStorage`, so add "oder in einer Kopie dieses Tabs".~~ **Done 2026-11-22.** ~~(b) `LICENSE-DATA.md` and the codebook could name the 13 Reden that keep "(Beifall" printed inline in a paragraph.~~ **Done 2026-11-22:** `LICENSE-DATA.md` names every stored Rede whose text keeps a reaction printed inside a paragraph: 18 Reden and one Beitrag, by kind (13 Reden and the Beitrag 21/49 with „(Beifall …)“; 18/127, 18/231, 18/233, 19/76 and 19/112 with a Zuruf or a named Zwischenruf; 19/182 with „(Abg. … meldet sich zu einer Zwischenfrage)“). The two `text` entries of the dictionary point to it. The ship review of this change found the Zwischenrufe and the remark; the first list had only the Beifall cases. Query, read-only on `.context/site/data/open-parlament.sqlite` (806 sittings, 61,637 Reden): run the Python regex `\((?:Beifall|Zuruf|Abg\.)[^()]{0,120}\)|\([^()]{0,60}\[[^\]]{1,40}\]:[^()]{0,200}\)` over `speeches.text` and `contributions.text` (joined to `protocols.document_number`), and read the hits; nested parentheses (19/182) need a `like '%(Abg.%'` check, and a „(Beifall …)“ longer than 120 characters (18/122, 20/163) a `like '%(Beifall%'` check. **Re-run it on the store the release is built from** and update the list if a later sitting adds one. Left by the reviews of this change: (1) nothing checks the hard-coded list or the „18“ in the `speeches.text` dictionary entry against the store a release is built from; make the publish step run the query and refuse on a mismatch, or generate the list into `LICENSE-DATA.md` at export. (2) The long German line in `render_datenschutz_page` (the „oder in einer Kopie dieses Tabs“ edit) is not wrapped like its neighbours. (3) The `votes.inversion_excerpt` bullet of the change notice (v0.46.46.0 ship review, wording only; no stored row contradicts it): the „Drucksache N:“ prefix of a DIP remark is added after the 300-character cut, so a stored excerpt can be longer than 300; the „…“ ends only a text that was cut; `vote_heading` is quoted whole too but not named. (c) `docs/project-documentation.md:505` still says `DATENSCHUTZ_STORAGE_KEYS` lists localStorage keys; `docs/designs/fixed-public-experience.md` still says localStorage (`docs/architecture.*`: **done** v0.46.47.0, 2026-11-22). (d) Re-check the Datenschutz sentences on Art. 85 / § 23 MStV and on releases that never change once the clinic answers question 4. (e) TODOS item 17 under the Impressum/licence ship findings: the people in the data now have a stated basis; server logs and e-mail contact still do not.

**Why:** The data release publishes personal data and DIP-derived text; a release cannot be changed once cited.

**Effort:** S (inquiry and record), M with the paragraph breaks
**Priority:** P1 (question 4), P2 (the rest)
**Depends on:** None

### Settle the MdB-Stammdaten redistribution terms (`bundestag-stammdaten` layer)

**What:** The seat tables (`mdb_zugehoerigkeiten`, `party_seats`, `mdb_stammdaten_stand`) carry the licence layer `bundestag-stammdaten` (C1, D7). The Open Data page gives "© Deutscher Bundestag" and says the data "können zur maschinellen Weiterverarbeitung genutzt werden", with no licence. Then:
- ask, together with the roll-call question, whether the derived Zugehörigkeit rows (id, name, dates, group) may be redistributed; **asked in the owner's e-mail of 2026-11-21** (question 2; see "Settle the roll-call source for redistribution"), answer awaited;
- write the layer's terms into `LICENSE-DATA.md` (which `DATA.md` quotes; it says only that they are open), its attribution short string and ADR 0003, neither of which names the MdB-Stammdaten yet.

~~Also: DATA.md's sources paragraph (`_codebook_sources_and_citation`) names the open redistribution question for the roll-call data only; name the MdB-Stammdaten there too until the terms are settled (ship adversarial pass 3).~~ **Done 2026-11-18:** the sentence now reads "der namentlichen Abstimmungsdaten (ADR 0003) und der MdB-Stammdaten" (the ADR is cited for the roll-call data only, since it does not name the MdB-Stammdaten yet); the terms and LICENSE-DATA.md work below stay open.

The answer also reaches two tables outside this layer. Since E4 (2026-11-05), 100 rows of `vote_members.party_id` and 146 rows of `vote_fractions` counts rest partly on the Stammdaten, while the dictionary still tags those columns `bundestag-abstimmungen` alone. If the file can't be redistributed, dropping the seat tables does not remove these rows: decide then whether a correction may stay, and tag the columns to match.

Done when the layer has written terms and DATA.md's attribution names the file.

**Why:** It is a release blocker under track D, not an implementation blocker. The zip itself stays in the private directory, never in OUTPUT (D9).

**Effort:** S
**Priority:** P2
**Depends on:** Settle the roll-call source for redistribution (same e-mail)

### Impressum/licence build: deferred polish (2026-11-01)

**What:** Non-correctness findings from building `docs/plans/impressum-datenschutz-licence.md`: (1) ~~the Datenschutz drift test reads localStorage keys only from `page_head()`/`page_scripts()`; a key written by a page-specific inline script (dossier runtime, Fakt pages) would slip past, so scan the built HTML for `localStorage`/`sessionStorage`/`document.cookie` instead.~~ **Done 2026-11-17:** the test scans every inline `<script>` of the demo build's pages (also `getItem`/`setItem` literals); it covers the 16 demo pages only, so dossier, Fakt and bill-detail runtimes are not in it (see item 4). (2) In the placeholder state the legal pages show doubled punctuation („Angabe folgt.., Anschrift wie oben“); gone once the operator file is complete. (3) On `sources.html#lizenz` the row labels of the licence table inherit the page's uppercase table-header style. (4) The D5 footer comparison covers the 16 pages the demo builds; Abgeordnete detail, Fakt week/month and bill detail footers are checked only by the reference-store footer walk, not by a unit test.

**Why:** Deferred under the CLAUDE.md fix-now-or-defer rule: none changes what a page says today.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Impressum/licence branch: deferred /gstack-review findings (2026-11-01)

**What:** Non-correctness findings from the pre-landing review of `claude/pre-public-items-plan-e8d01d` (specialists, Claude adversarial, red team; Codex found nothing):
1. `test_the_legal_span_is_the_only_footer_change` (`tests/test_demo_site.py`) compares two renders of the same tree, one with `render_legal_links` patched to "". A footer sentence or link lost while editing would be missing from both, so the test cannot catch the regression D5 asked for. Compare against a golden of the pre-change footers (or main's build), or drop the second build and keep the database-unavailable assertions.
2. `previous_manifest_problem` (`scripts/publish_release.py`): the `protocols`/`votes` shape and `total_rows` branches (bool included) have no test rows, and the docstring says it checks "the fields release_changes reads" although `release_changes` tolerates their absence and reads `tag`, which is not checked.
3. ~~The release gate ties `LICENSE-DATA.md` to the commit but not `manifest["license"]` to its short string.~~ **Done 2026-11-18:** `verify_export` compares the manifest string with `license_short_string` of the commit's blob and refuses any mismatch, a deliberate `--data-license` override included (decision: release strings equal the committed short string); the unreachable "no licence string" refusal and dry-run notice are gone.
4. ~~`--operator-file ""` or an empty `$OPEN_PARLAMENT_OPERATOR_FILE` (an unset CI secret) is read as "not set" and builds placeholder pages with exit 0; the operator file is also resolved before `--fetch-xml`, so a stale variable blocks runs that render nothing.~~ **Done 2026-11-05:** an empty or blank value is an error (owner decision), and the operator is resolved after the early-exit modes and `--fetch-xml`.
5. ~~The operator e-mail regex accepts `?`, `&`, `%` and `=` in the local part, so `mailto:` can carry header parameters; operator URLs accept whitespace.~~ **Done 2026-11-17:** both refused, with a test row per character and for a space in the path and in the host.
6. Nothing keeps the operator file out of git: ~~no `.gitignore` entry for a conventional name~~ (**done 2026-11-17:** `operator.json` and `operator.local.json`, pinned by `tests/test_repo_hygiene.py`), and `resolve_operator` accepts a path inside the work tree (open).
7. `sources.html#lizenz` states the roll-call layer without the caveat DATA.md and `docs/data-methods.md` carry (redistribution of the named votes is still open, ADR 0003). The four layers are authored in `render_sources_page` beside `LICENSE-DATA.md` with no drift test; „Luca Veh“ is a literal there, in `LICENSE-DATA.md`, the dictionary and `CITATION.cff`.
8. The Impressum says errors are reported publicly via GitHub Issues, but no link renders while `--data-issues-url` is unset. The repository is public now; pass the issues URL when the site is built.
9. ~~A release `--data-tag` with `$OPEN_PARLAMENT_DATA_MANIFEST` is refused only after `run_facts_engine` wrote the facts tables (idempotent, a wasted pass); move the check before it.~~ **Done 2026-11-05:** refused at the head of `main()`.
10. ~~A blob committed with CRLF is exported as LF, so the shipped `LICENSE-DATA.md` is not byte-identical to "the one that commit holds" (docstring and docs); add `.gitattributes` `eol=lf` for the three codebook inputs or soften the claim.~~ **Done 2026-11-17:** `.gitattributes` sets `text eol=lf` on the three codebook inputs (pinned by `tests/test_repo_hygiene.py`). It governs checkouts and `git add`; a CRLF blob already committed would still be exported as LF (none is).
11. Smaller: `_read_codebook_inputs` normalises CRLF and `text_sha256` normalises again; the `os.chdir` in `test_relative_directories_reach_gh_as_absolute_paths_and_a_hash_is_refused` should be `contextlib.chdir`.
12. ~~Not run in the review: the reference-store export replay.~~ **Done 2026-11-01** in the /gstack-ship run: a clone of the reference store, repersisted with this branch, then offline builds. 290 protocols, every row count, vote, Rede character sum, Sprechrolle and Beitrag count and all 710 stored Fakten unchanged; the store's SQLite hash unchanged by the offline build; a format-12 export listing `LICENSE-DATA.md` with the default short string; a further build on identical inputs printed `export: reused data/exports (unchanged)`.
13. Browser check (375px, dark, 2026-11-01, demo build plus both legal pages rendered from a dummy operator file): no horizontal scroll, dark tokens apply, links and the `cdn.example.net` host sentence correct, no operator marker left when the file is complete. Cosmetic only:
    - ~~the Impressum heading wraps between „§“ and „18“ (use `&nbsp;` after each `§`);~~ done 2026-11-03 (a no-break space after each `§` in the Impressum headings);
    - the placeholder state reads „Angabe folgt., Anschrift wie oben.“ and „Angabe folgt..“ (doubled punctuation; only the deploy gate planned under "Site hosting plan" will refuse these pages: `validate_publication_directory` accepts them, since CI validates the placeholder demo build);
    - Datenschutz grammar breaks on some operator values: „erhält dessen Server“ after a feminine provider („die … GmbH“) and „etwa bei Berliner Beauftragte für …“ (needs a dative article/ending); rephrase so the inserted names stand alone („Server des Hosters“, „Aufsichtsbehörde: …“);
    - the footer Impressum/Datenschutz links are 14px tall, below the 24px touch-target minimum;
    - in `sources.html#lizenz` the intro sentence renders at 16px while the layer texts render at 14px.
    The demo build has no export, so its Daten page lacks the `LICENSE-DATA.md` link that sources.html mentions; a build with an export renders it (`render_daten_downloads`), and the release gate never publishes without one.
14. From the 0.46.19.0 ship review (latent or below the floor): the operator e-mail still accepts `#` in the local part, and `_operator_link` writes `href="mailto:{value}"` unencoded, so a mail client reads the rest as a fragment and writes to the wrong recipient; the item 5 refusal also stops an RFC-valid address such as `contact=legal@example.org` that was accepted before. Percent-encode URI-sensitive characters when building the `mailto:` href instead of refusing them, with positive rows for valid local parts. `issues_link_label` takes the host from `urllib.parse`, so `https://evil.example\@github.com/issues` (a browser treats the backslash as a path separator and goes to evil.example) and a userinfo URL on github.com are labelled GitHub; refuse a backslash or userinfo before the label. The operator-URL error still says "an https:// URL without credentials" though whitespace is refused too. `https://www.github.com/...` gets the plain label. `tests/test_repo_hygiene.py` fails instead of skipping outside a git checkout.

**Why:** Deferred under the CLAUDE.md fix-now-or-defer rule. The review fixed the crashes (operator-file lone surrogate, deep nesting and unparseable URL host; a malformed or host-less `--data-base-url`), the Datenschutz download host for a protocol-relative base URL, the Datenschutz source sentence (roll-call results were credited to abgeordnetenwatch.de too), „LICENSE-DATA.md in jedem Download“ (only the export carries it), and two stale claims.

**Effort:** M
**Priority:** P2 (items 3 and 6 before the site goes public), P3 (rest)
**Depends on:** None

### Impressum/licence branch: deferred /gstack-ship findings (2026-11-01)

**What:** Non-correctness findings from the /gstack-ship review of `claude/pre-public-items-plan-e8d01d` (merged specialists, red team, functional QA), not already listed above:
1. ~~The release run's follow-up × `--publish` cell has no test: every `--publish` test in `tests/test_publish_release.py` passes `--initial`. Add a `FollowUpReleaseTests` case running `--previous-manifest <file> --changes <file> --publish` with `Runner(gh_tags=[<previous tag>])` that asserts exit 0, one `gh release create`, `changes.json` `previous_version`, and that the previous tag does not block.~~ **Done 2026-11-05:** `FollowUpReleaseTests.test_a_follow_up_release_is_published_although_gh_lists_the_previous_tag`.
2. ~~`test_a_release_tag_that_exports_nothing_stops_the_build` (`tests/test_data_pipeline_cli.py`) does not clear `$OPEN_PARLAMENT_DATA_MANIFEST`; with that variable exported, the manifest refusal fires first and the test fails. Wrap it in `mock.patch.dict(os.environ)` without the variable.~~ **Done 2026-11-05:** the test clears the variable.
3. ~~`_operator_authority`'s half-filled branch (only `supervisory_authority.name` or only `.url`) has no test row.~~ **Done 2026-11-05:** `LegalPagesTests.test_a_half_filled_supervisory_authority_marks_the_missing_half`.
4. ~~`test_the_default_licence_string_is_the_short_string_of_license_data` pins the live prefix „Quelldaten: Deutscher Bundestag/Bundesrat – DIP“, so rewording the short string fails it; keep the `endswith("Details in LICENSE-DATA.md.")` check (`render_daten_downloads` links that mention) and use `tempfile.TemporaryDirectory` instead of `__import__("shutil")`.~~ **Done 2026-11-05:** the live prefix is gone and the test uses `tempfile.TemporaryDirectory`.
5. ~~`verify_export`'s `licence["bytes"] == 0` clause cannot decide the outcome.~~ **Done 2026-11-18:** dropped, message reads "is not the LICENSE-DATA.md of commit X".
6. `render_datenschutz_page`'s `except ValueError` is unreachable from the CLI (`resolve_data_base_url` refuses such bases first).
7. ~~`load_operator` echoes the e-mail value into its error message; once a scheduled build reads the operator file from a repository secret, a malformed address would print into public CI logs. Drop the value from the message before that workflow exists.~~ **Done 2026-11-05:** the message names the field only.
8. ~~The `--data-base-url` and `--data-issues-url` refusals run inside `run_data_pipeline`, after fetch, persist and facts; a typo wastes a whole online update. Resolve both at the top of `main()` beside `resolve_operator`.~~ **Done 2026-11-05:** both are resolved at the head of `main()`, after the early-exit modes.
9. ~~The footer of the legal pages and of the database-unavailable page reads „Quellen und Methode Impressum · Datenschutz“ with no separator before „Impressum“.~~ **Done 2026-11-03:** `render_legal_links` brings its own leading `&middot;`, so every footer (not only these) sets the links off.
10. ~~Predates this branch: in dark mode the two hint boxes on `abgeordnete/index.html` („Der vollständige Abgeordnetenkader wurde nicht abgerufen“) show pale text on a pale background.~~ **Done 2026-11-03:** `.mp-notice` takes the dark warning colours.
11. ~~`resolve_data_base_url` still accepts bases a browser misreads or cannot use: a scheme without `//` (`javascript:x` becomes the prefix of every download href; `https:/host/`, `https:host`), a bad port (`https://h:abc/`, `https://h:99999/`), whitespace in the host, a leading space or tab before `//host` (it takes the relative-path branch, so the host and credential checks never run; browsers strip the whitespace), and a query or fragment (`https://h/?x` becomes `https://h/?x/`). Refuse any `scheme:` other than `https://`/`http://`, touch `parsed.port` inside the existing `try`, and refuse whitespace, control characters, `?` and `#`. Owner-supplied input; the datenschutz host sentence can disagree with the hrefs for some of these.~~ **Done 2026-11-05:** every listed form is refused; relative paths, `https://`, `http://` and `//host/x` stay accepted.
12. ~~The credential refusal promises not to echo the value, but the test rows only assert `ValueError`; assert the userinfo and host are absent from the message.~~ **Done 2026-11-05:** the rows assert the userinfo and host are absent.
13. ~~The operator file: duplicate JSON keys pass silently (the last one wins, so a pasted-twice `email` changes the Impressum without an error; refuse them with an `object_pairs_hook`); there is no size or file-type check, so a FIFO, `/dev/zero` or a huge file hangs or exhausts memory (stat for a regular file, read at most about 64 KiB).~~ **Done 2026-11-05:** duplicate keys, a non-regular file and anything over 64 KiB are refused. Still open: the e-mail regex accepts a digit-only TLD and refuses IDN domains (punycode works).
14. `previous_manifest_problem` refuses a previous `datenstand.json` that lacks any of `release_changes.SCHEMA_FIELDS`, although `release_changes.assemble` reads them with `.get()`. No release exists yet; decide before the second release whether such a manifest is refused or tolerated.
15. ~~Predates this branch: `publish_release._read_json` catches `JSONDecodeError` but not a plain `ValueError`, so a `--previous-manifest` or `--changes` file with an integer past 4300 digits ends in a traceback (`load_operator` got the same fix on this branch).~~ **Done 2026-11-03:** `_read_json` and, for `--changes`, `release_changes.load_authored` catch `ValueError` and `RecursionError`; five refusal rows in `test_publish_release.py`.
16. `default_license_text` reads `LICENSE-DATA.md` a second time, apart from `_read_codebook_inputs`; an edit between the two reads gives `manifest["license"]` from another revision than the shipped copy. Derive the default from `CodebookInputs.license` (the consequence is item 3 of the section above). **Partly done 2026-11-18:** `verify_export` now refuses a manifest string that is not the commit blob's short string, so a release can no longer ship the other revision's string; the second read in `default_license_text` itself stays.
17. For the lawyer: the Datenschutz page states purposes but no legal basis (Art. 6 DSGVO) for the server logs, the e-mail contact or the people in the data; ADR 0003 open question 8 asks this only for localStorage.

**Why:** Deferred under the CLAUDE.md fix-now-or-defer rule. The ship review fixed the three correctness defects it found: `--data-base-url` now refuses a backslash (browsers read `/\host/` as another site while the privacy page named no host) and credentials, `datenschutz.html` names a download host only when the build renders a manifest, and an operator file with an integer past 4300 digits is refused instead of ending in a traceback. Codex could not run in this session (it must write `~/.codex`, and the out-of-sandbox run was refused), so the outside review is missing.

**Effort:** S
**Priority:** P2 (item 17 before the site goes public), P3 (rest)
**Depends on:** None

## Zitierfähiger Datensatz

PRODUCT.md (2026-09-30) makes the dataset a product in its own right: a source researchers and journalists cite. Citable means a reader can name a version, get exactly those rows back later, and look up what changed since. Stable ids are complete; the release script, release changelog and DOI remain. The licence files and the roll-call redistribution question (both under Plenarwatch-Lücken) block any public release that contains votes.

When the first release goes out, the "Project stage: pre-release" section of CLAUDE.md has to become a stability policy: what may change between releases, and how a change is recorded. The text is written (`docs/release-policy.md`, 2026-11-20); the swap happens in the first PR after the first `--publish`.

### Write the release script: versioned, immutable data releases

**Done in v0.26.0.0 (#123):**
- `scripts/publish_release.py` (with a thin `.sh` wrapper) builds an immutable `data-<version>/` directory from a release-tagged export. It writes CHANGES.md, changes.json and SHA256SUMS, and under `--publish` it runs one `gh release create`.
- Versions are calendar dates `YYYY.MM.DD` (`scripts/release_version.py`).
- What it refuses is listed in the script and in CHANGELOG 0.26.0.0.

Since v0.30.0.0 every export carries `LICENSE-DATA.md`, and items 6 and 10 of "Release pipeline: deferred /ship review findings" are fixed, so `--publish` is reachable.

**What is left:**
- The first real `--publish`. It waits for the roll-call source decision ("Settle the roll-call source for redistribution") and the rest of stage 1 in the roadmap. Items 1–5 of "Release pipeline: deferred /ship review findings" are done (2026-11-17). It does not wait for a site host (owner, 2026-11-23): GitHub and Zenodo carry the data release.
- Open owner decisions:
  - (a) The version scheme is a default. Change `release_version.py` to switch to semver.
  - (b) The hosting layout. GitHub release assets are flat, but the site links `<base><generation>/<file>`. So no GitHub release URL works as `--data-base-url` until the site's link scheme (`generation_file_href`) or the host changes. The dry run says so. See "Site hosting plan".
  - (c) `docs/designs/daten-page.md` planned `gh release upload --clobber`, which overwrites. This script creates each version once and never overwrites.
- Only this script enforces immutability. Anyone with write access can still edit a GitHub release.

**Why:** Without a release, "the dataset" is whatever the last local build produced. Nothing can be cited or downloaded twice with the same result. "Scheduled data-release workflow" and the Daten items are blocked on this.

**Effort:** S (the run itself, once the dependencies are settled)
**Priority:** P1
**Depends on:** "Settle the roll-call source for redistribution" (before votes are released)

### Release pipeline: deferred /ship review findings (lane/release, 2026-10-31)

**What:** The v1 release /ship review fixed four defects (dangling „Geändert laut Manifest: .“ in CHANGES.md, tracebacks on a non-object `--previous-manifest`, a non-file in the generation and a missing git/gh or full disk, `--data-tag` accepting any token). These remained, none reached by a current input, deferred under the CLAUDE.md fix-now-or-defer rule. Items 1–5 are done (2026-11-17, branch `claude/cool-jennings-f5dbcb`, one test each in `tests/test_publish_release.py` / `tests/test_build_revision.py`):
1. ~~Workflow dead ends: …~~ Done: a later run reuses an existing `data-<version>/` only when its files equal the ones it builds (dry run then `--publish` the same day, or the retry after a failed `gh release create`), and otherwise refuses with „remove it or use a fresh --output-dir“ naming the differing files; a failed `gh release create` names the tag and release to check on origin and how to delete what it left. A dry run on another day differs in `changes.json` (`released`) and is refused, by design.
2. ~~Existing remote tag without a release~~ Done: `--publish` asks `git ls-remote --tags origin refs/tags/<tag>` before gh and refuses an existing tag (naming `git push origin :refs/tags/<tag>`) or a failed lookup. It asks `origin`; gh resolves its repository from `gh repo set-default` or an `upstream` remote first, so a clone where that is not `origin` is not covered (this repository has only `origin`); see item 12a.
3. ~~`full_commit` lets a ref named like the digits win~~ Done: `full_commit` lists object ids with `rev-parse --disambiguate=<hex>` and requires exactly one commit among them.
4. ~~`--previous-manifest` not tied to the latest release~~ Done: its `tag` must equal the newest published release, the newest `data-*` tag on origin (`git ls-remote --tags origin`, asked in a dry run too) and under `--publish` also gh's newest release; local tags no longer count (owner decision 2026-11-17, branch `claude/release-script-batch-45ef0a`, which replaced #170's local-tags-plus-gh rule; gh's releases stay in after Codex showed that dropping them lets an older predecessor through when gh publishes to another repository than origin). It is refused when no release is published. Validation stays `previous_manifest_problem` (the fields `release_changes` reads), not `validate_manifest`, per item 10a: `validate_manifest` refuses every export format but the current one, so the first release after a format bump could never name its predecessor.
5. ~~TOCTOU between `verify_export` and the copy~~ Done: `verify_export` returns the sha256 of the `datenstand.json` bytes it checked, and `build_release_directory` re-checks the staged `datenstand.json` and every staged file's size and sha256 before the rename (or before comparing against an existing directory).
6. ~~`LICENSE-DATA.md` is copied from the working tree, not from the manifest commit, and an empty file passes the `--publish` gate.~~ Done 2026-11-01 (branch `claude/pre-public-items-plan-e8d01d`): every export carries `LICENSE-DATA.md` (manifest kind `license`, the codebook input's bytes); the release script copies nothing from the working tree and refuses a listed file that is empty or not the one the manifest commit holds.
7. Release directory mode is 0700 (mkdtemp), which a web host copy cannot read; `SHA256SUMS` lists `g-<hash>/<file>` paths that cannot be checked against flat GitHub assets, and its filter skips any file named SHA256SUMS at any depth; generation files are hard-linked (shared inodes) and symlinks are not refused.
8. ~~`build_revision._PINNED_CONFIG` leaves~~ **Done 2026-11-18, narrowed at ship:** four keys pinned (`diff.suppressBlankEmpty`, `diff.srcPrefix`, `diff.dstPrefix`, `diff.ignoreSubmodules`); release revisions unaffected. `core.fileMode` and `core.autocrlf` stay unpinned: they decide whether a file counts as changed, and git sets them for the checkout's file system, so pinning them made a clean checkout on exFAT/SMB (`fileMode=false`, every file with the exec bit) resolve as `-dirty-` (reproduced in the ship review; `test_a_checkout_that_ignores_exec_bits_stays_clean`). Only `diff.suppressBlankEmpty` has a test row that fails without its pin (checked by mutation): `diff.srcPrefix`, `diff.dstPrefix` and `diff.ignoreSubmodules` are pinned but unproven, because `diff-index` (plumbing) does not read them; their rows in `test_same_edit_same_revision_under_more_diff_settings` stay as cheap guards, drop them with their pins if the file wants trimming. Original: it left `diff.suppressBlankEmpty` (reproduced: another `-dirty-` hash), `diff.srcPrefix`/`dstPrefix`, `core.autocrlf`, `core.fileMode` and `diff.ignoreSubmodules` unpinned, so a dirty revision can differ between machines (release revisions are bare commits, unaffected). Pin them or narrow the docstring.
9. Smaller (done 2026-11-18: Unicode digits, NaN, the Daten page `"-" in commit` test, the duplicated `{12}`, the dead `import subprocess`; the dry-run licence notice is gone with item 3 of the Impressum entry): `_sha256` duplicates `_hash_file`; release files are hashed twice; the export undo uses `rmtree(ignore_errors=True)`, so a partial removal skips the aside restore; tests: `--publish` x staging failure untested, `_link_or_copy` copy fallback, `render_markdown` minor lines, the `docs/data-changelog.md` example not parsed by a test, one long multi-scenario test in `test_build_revision.py` and a duplicated `git()` helper.

10. ~~**P1, fix before the first real `--publish`**~~ **Done 2026-11-01** (branch `claude/pre-public-items-plan-e8d01d`, each with a test): (a) a `--previous-manifest` must be an object with the fields `release_changes` reads (`null`, numbers and lists refused; the site's `validate_manifest` is not used because it refuses every export format but the current one, which the release after a format bump needs); (b) both directories are resolved before gh sees them and an `--output-dir` with `#` is refused; (c) a release `--data-tag` refuses `--data-manifest` in `parse_args` (`--no-persist` no longer exists since 0.29.0.0), and `run_data_pipeline` stops when no export carries it (no store, `DataExportUnavailable`, `$OPEN_PARLAMENT_DATA_MANIFEST`); (d) the exporter and `blob_sha256` both hash with CRLF read as LF (`build_revision.text_sha256`). Original finding (adversarial review, adjudicated defer 2026-10-31 because `--publish` refuses until LICENSE-DATA.md exists): (a) a `--previous-manifest` file holding JSON `null` passes the object check, so a follow-up release is labelled „Erste Veröffentlichung“, needs no changes file and skips the existing-release check (Codex reproduced it against an existing remote release); require an object whenever the option is given. (b) A relative `--output-dir`/`--exports-dir` run from outside the repository root: gh runs with `cwd=repo_root`, so the asset and `--notes-file` paths point elsewhere and can upload stale same-named files; `.resolve()` them (and refuse `#`, gh's label separator). (c) `--data-tag <version>` with `--data-manifest` (or a missing store / `DataExportUnavailable`) exports nothing yet exits 0, leaving an older release-tagged export for the script; `parser.error` on those combinations and require the export's tag to equal the requested one. (d) With `core.autocrlf=true` the exporter hashes CRLF working-tree bytes while `blob_sha256` hashes the committed LF blob, so a clean checkout builds an export the release script refuses; normalise one side.
11. Cycle-2 and adversarial deferrals: the `main` comment says the release directory „was already rolled back“, true only for failures inside `build_release_directory`; CHANGES.md states „Keine Korrekturen veröffentlichter Werte.“ as fact when the author lists none (say „angegeben“, or check `source_sha256`/`inputs_hash` against the previous manifest); a `--changes` file holding `null` reads as no file; `--next-version` reads local tags only (fetch tags or ask gh); ~~CITATION.cff's title „poliwatch“ differs from the CC BY attribution name „Bundestag-Puls“~~ (done 2026-11-30, the rename's PR B: both read open-parlament, and a test keeps the attribution's copies equal); CHANGES.md, changes.json and LICENSE-DATA.md are not run through the publication denylist; `ValueError` (lone surrogate, a 5000-digit integer) still escapes `main`; files flagged assume-unchanged/skip-worktree are invisible to the clean-revision and authored-input checks; `committed = True` is set one statement after the manifest rename (interrupt window); the schema-change guard accepts any entry, corrections name unchecked tables/columns, count drops need no note, and a type change („1“ to 1) renders as no change in CHANGES.md; the dry run's `--initial` check sees local tags only; the printed `--data-manifest` path is not shell-quoted.
11a. From the review of the release-citation change (2026-11-22, `claude/release-citation-858819`): (a) ~~a release's DATA.md names `CITATION.cff`'s repository while `gh release create` publishes to the repository gh resolves~~ **Fixed in the same PR** (Codex, ship review): every gh call now carries `--repo github.com/<owner>/<name>` from `CITATION.cff`'s `repository-code` at the export's commit (a non-GitHub one is refused), the recovery message's `gh release view`/`delete` carry it too, and a run that asks origin (`--publish`, `--previous-manifest`) refuses unless origin's URL names that repository, so the origin-tag checks ask the release's own repository. ~~`docs/project-documentation.md` still says gh "may publish to another repository than origin".~~ (done 2026-11-30 with (d)) ~~(b) The rename to open-parlament edits `CITATION.cff`, a codebook input: build every release export after the rename commit, not before, or its DATA.md names the old URL (GitHub redirects a renamed repository, so it still resolves); a test could assert `repository-code` equals the `origin` URL.~~ **Done 2026-11-30** (the rename's PR B): `test_citation_file` asserts the literal `repository-code: "https://github.com/LucaAlv/open-parlament"` (not origin, which names the fork in an outside clone; `origin_problem` checks origin at publish time), and every release export is built after PR B. (c) `_repository_url` accepts an unquoted `repository-code`, the test helper `repository_code` only a double-quoted one, and a URL ending in `.git` is named with the suffix. ~~(d) Stale docs the branch did not edit: `docs/project-documentation.md` (export format "currently `21`" with no v22 or v23 entry; `codebook_inputs` described as three files, there are five) and `docs/data-methods.md` (embedded in DATA.md; its citation section still reads as if DATA.md rarely names a release reference and says CITATION.cff names no version; update it with the open-parlament rename). `tests/test_repo_hygiene.py` says "three authored codebook inputs".~~ **Done 2026-11-30** (the rename's PR B): `docs/project-documentation.md` names the five inputs and says every gh call carries `--repo` from `CITATION.cff` while origin must name it; `docs/data-methods.md`'s citation paragraph is rewritten; the hygiene test's comment no longer counts the inputs.
12. Deferred from the /ship review of items 1–5 (2026-11-17, adversarial pass; none reached by a current input): (a) the origin-tag check asks `git ls-remote origin`, while `gh release create` (no `--repo`) publishes to the repository gh resolves (`GH_REPO`, `gh repo set-default`, then the `upstream`/`github`/`origin` remotes); a tag on that repository but not on origin passes and gh attaches to it, ignoring `--target`. Ask gh itself (`gh api repos/{owner}/{repo}/git/matching-refs/tags/<tag>`, exact ref) or resolve the repository once and pass `--repo` to every gh call; (b) `--previous-manifest` is matched by its `tag` label, not its bytes: a local re-export with the same tag passes; compare its sha256 with the published release's `datenstand.json` asset (`gh release download`); (c) `withheld_export_problem` reads the live export, not the re-verified staging copy (needs two swaps in one run); run it on the staging generation after `staging_problem`; (d) `gh release list` includes drafts, so a draft counts as the latest release (fails closed with a misleading message); read `isDraft`; (e) the `git ls-remote` call has no timeout and `clean_env` drops `GIT_SSH_COMMAND`/`GIT_ASKPASS`; (f) reusing a release directory hashes the existing and the staged copy in full on top of `verify_export`, `staging_problem` and `SHA256SUMS` (about five reads of the SQLite file); reuse the staged digests; (g) from the code-review of PR #170: a tag a failed `gh release create` left on origin (no release behind it) counts as the latest release, so the real latest release's manifest is refused, naming the stray tag (fails closed). Local tags no longer count (item 4 now asks origin); delete the stray tag as the failed run's message says; (h) `full_commit` runs one `git cat-file -t` per `--disambiguate` candidate; one `cat-file --batch-check` would do. (i) from the fix-check of the origin-tag change (branch `claude/release-script-batch-45ef0a`): a dry run of a follow-up release does not warn when its own `data-<version>` tag already exists on origin but not locally (origin's tags no longer count as existing releases, and the origin-tag check runs only under `--publish`, which still refuses it); have the dry run print `--publish would refuse` when `origin_versions` holds the version.
13. Notes from the /ship review of the release hardening (2026-11-20, Codex and adversarial pass; none reached by a current input, all fail closed): (a) `verify_export` reports a `blob_text` failure (git timeout, git missing, a non-UTF-8 blob) as "has no blockquote under ## Short string"; give it its own "cannot read LICENSE-DATA.md at commit X" message. (b) `license_short_string`'s refusal starts "default licence string:" on the release path too; move that prefix into `default_license_text`'s wrapper. (c) `blob_text` folds CRLF only, while `default_license_text` reads with universal newlines, so a LICENSE-DATA.md with lone CR line endings has a short string for the build and none for the release (no committed file has lone CRs; `.gitattributes` keeps the file LF). (d) A short or upper-case `commit` from a `--data-manifest` override gets `REVISION_SUFFIX_NOTE`, which explains only `-dirty-`/`-unverified`. (e) A global `core.attributesFile` marking paths `-diff`/`binary`, or `core.precomposeUnicode`, still moves the `-dirty-` hash across machines; pin `core.attributesFile=/dev/null`. (f) The dry run stops at a licence-string mismatch instead of printing "--publish would refuse" and rehearsing on, unlike the coverage bars; intended by the release-hardening decision, open for the owner to overrule. Pass 2 on the fix: (g) a non-finite count in `--previous-manifest` (read with plain `json.loads`; `previous_manifest_problem` checks only `total_rows` as an int) now stops the run with an uncaught ValueError from the `allow_nan=False` dump, nothing written, instead of a ReleaseError; require ints for `protocols.count`, `votes.count` and `votes.members`. (h) `_finite_float` accepts an underflow: `1e-999` reads as 0.0. (i) Its refusal echoes the whole literal. (j) With `core.fileMode`/`core.autocrlf` unpinned, a dirty tree whose only change is an exec bit or CRLF content hashes differently across machines (dirty revisions only, the accepted trade-off).

**Why:** First release pipeline; the reviewed paths fail closed or need hand-crafted input today. Items 1–6 and 10, the ones that mattered before the first real `--publish`, are done; 7–9, 11 and 12 remain.

**Effort:** M
**Priority:** P2 (items 6 and 10 done 2026-11-01, items 1–5 done 2026-11-17)
**Depends on:** Write the release script (above)

### Public data changelog per release

**Done in v0.26.0.0 (#123):** each release carries `CHANGES.md` and `changes.json` ([format](docs/data-changelog.md)). They are derived from the previous and current manifests plus an authored file (summary, schema changes, coverage added, corrections with old and new value). A schema change without authored `schema_changes` refuses the release.

**What is left:**
- Show CHANGES.md on the Daten page. The release script does not render it there.
- A person has to write the corrections for each release.

**Why:** A researcher who cited version N must be able to see whether a later fix touched their numbers. The Fakt der Woche publication ledger covers cards only, and CHANGELOG.md covers code.

**Effort:** S
**Priority:** P2
**Depends on:** The release script

### A DOI per release and a citation file

**Done:** `CITATION.cff` at the repository root (v0.26.0.0, #123), guarded by `tests/test_citation_file.py`. It claims no DOI, version or date. `repository-code` is in since 2026-11-14; `url` waits for the site's host (the rename updates both). The root `LICENSE` (MIT, code only) exists since v0.30.0.0.

**What is left:**
- Archive each release's data files through Zenodo's upload API from the release script. Zenodo's GitHub integration archives only the source zip, not the release assets. The upload gives a concept DOI plus one DOI per version.
- Show "Zitieren als …" with the version DOI on the Daten page and in the codebook.
- ~~This needs a Zenodo account and token.~~ **Set up by the owner on 2026-11-21:** a Zenodo account and a sandbox account (sandbox.zenodo.org, for building and testing the upload with test DOIs), each with a personal access token scoped `deposit:write` and `deposit:actions`. The tokens are in the owner's macOS keychain under the service names `zenodo-token` and `zenodo-sandbox-token` (both checked present on 2026-11-21; read with `security find-generic-password -a "$USER" -s <name> -w`), never in a file or the repository. Creator on the record: Veh, Adrian Luca, ORCID 0009-0004-1222-5378. ~~`CITATION.cff` still names "Luca" as given name and carries no ORCID: add `given-names: "Adrian Luca"` and `orcid: "https://orcid.org/0009-0004-1222-5378"` in the rename PR~~ (done 2026-11-30, the rename's PR B); use the same in the Zenodo metadata.

**Why:** A DOI is what journals and editors accept as a stable reference, and it survives a change of host or name. The product name is still open, which matters little here: the DOI stays.

**Effort:** S
**Priority:** P2
**Depends on:** The release script; the product name (for the record's title, which can be updated later)

## Analysen

The long-term angle of the site (PRODUCT.md, 2026-09-30). None of it exists yet. Every series here counts Reden, so it waits for the Rede-counting items (#68, #70, Zwischenfragen and Gastansprachen, zu Protokoll gegebene Reden) and the v1 coverage backfill. Each recount moves every point of every series.

### Diskursanalyse: precomputed term series per Zusammenschluss and month

**What:** An `analysen/` page, and a Daten recipe that produces the same numbers. For a published, fixed list of topics, each defined by a term list (`data/terms.json`, reviewed like code): mentions per 10,000 words of Reden, by Zusammenschluss and by month (or quarter), across all covered Wahlperioden. Rules to fix before building:
- **Matching:** German compounds need an explicit rule, for example prefix match on word stems (`klima*` catches Klimaschutz and Klimawandel), plus a list of exclusions. Case-insensitive, on word boundaries. The rule is printed on the page.
- **Unit:** Reden only, per ADR 0001 and 0002. Zwischenrufe, Sitzungsleitung, Kurzinterventionen and Befragung are excluded, or later shown as their own series.
- **Normalisation:** per 10,000 words, because raw counts mostly track how much was debated.
- **Coverage:** only periods whose Sitzungen are complete, or every point labelled as covering Sitzungen mit Dossier only.
- **Reproducibility:** the chart is the recipe's result. The page says plainly that free search over any term is possible with the SQLite download, and links a ready-made query for it.
- **Traceability:** each point links to the Reden it counts.

Done when the chart and the recipe give the same numbers on the same release, and a test pins the matching rule on a handful of compounds.

**Why:** Decided 2026-09-30: precomputed series instead of free search on a static site, with free search delegated to the SQLite download. Term lists instead of a topic model are confirmed only provisionally. The user wants to see a preview before deciding, so the first step is a throwaway prototype: three topics, run over the reference store, drawn as a static chart, shown to the user. Build the page only after that decision. Open Discourse's Diskursanalyse, the named reference, uses 73 LDA topics with yearly granularity from 1949 to 2020. Published term lists are weaker at catching synonyms, but anyone can check and recount them, which fits a neutral, research-grade dataset.

**How to draw it (2026-11-04):** as SVG from a small Python module with a small tooltip script, per the frontend go/no-go. A working version of this page, on the full store with provisional terms, is in `~/.gstack/projects/LucaAlv-poliwatch/designs/chart-prototype-20261104/arm-a/build.py`. It covers topic and period links, touch tooltips, point-to-Reden pages and a table. It is not the term-list decision, which is still open.

**Context:** Start with a small set of topics (Klimaschutz, Migration, and a few more) and a neutrality review of the term lists before publishing. A term list that uses one side's vocabulary ("Klimakrise" vs. "Klimawandel") frames the result. Also consider filters that Open Discourse offers and the store can support: gender and age group from the abgeordnetenwatch columns.

**Effort:** L
**Priority:** P2
**Depends on:** The Rede-counting items; v1 coverage; stable ids

### Politikfelder over time: which Zusammenschluss emphasises what

**What:** Using the Politikfeld tags, show per Zusammenschluss and per period the share of its Reden (and of its speaking time by characters) that falls under each Politikfeld, and how the share of each Politikfeld in the whole plenary changes over time. Ship as a recipe first, then as a page next to the term series. The page declares a minimum coverage (decision N9, 2026-11-09) and marks a period below it as thin, not drawn as complete. The owner sets the number once the coverage gate has measured the withheld share by words.

**Why:** This answers "which party has which priorities" and "how does attention to a topic change" (PRODUCT.md) from the agenda side, without depending on vocabulary. The term series answers it from the language side. The two complement each other.

**Effort:** M
**Priority:** P2
**Coverage minimum (N9, owner 2026-11-21):** the analysis declares 98% and marks each period below it, or holding an excluded sitting, as thin ("Coverage gate before the first data release", N9).

**Depends on:** Politikfeld tags; the Rede-counting items; v1 coverage

## Abstimmungen

### E4 /gstack-review: deferred findings (2026-11-05)

Pre-landing review of 23629a5 (specialists, red team, Claude adversarial; Codex gpt-6.1-sol on the tree with the first round of doc fixes: gate PASS, one P2, item 3). No figure moves on today's data: the tip's filing equals the replayed store on all 619 votes. These matter when the Stammdaten file changes or goes missing:
1. ~~**Outside a release, no file still means the correction disappears, with only a warning.** A rebuild without `mdb-stammdaten.*` in the private directory puts all 100 Stimmen back under the page's groups. `data-methods.md`, the warning and the Datenstand line say so. A tagged export and `publish_release.py` refuse this state since the owner's decision of 2026-11-05, so it can't be released, but a local build and its pages stay uncorrected. On the reference store this is settled. The fresh build of 2026-11-12 (`.context/site`, schema 11, 619 votes) has the file in `.context/.site.private`: Stand 2026-04-29, sha256 `29ae4ba1…`, fetched 2026-11-10. Its store holds all 100 moves. The schema-8 and A3 stores this item named are not on this machine. Both refusals ran on real files on e7b06f3: a tagged export of a clone without the Stand row refuses, `publish_release.py` refuses a manifest whose `stammdaten` is null, and a tagged export with the file passes its dry run.~~ Done 2026-11-26, v0.46.55.0: a rebuild with no file cached over a store built with one refuses and names the file and `--without-stammdaten`, which only permits that rebuild (online and `--offline --repersist`); `_data_clone` refuses a source store whose file is not cached.
2. ~~**A lag in the file re-files a correct page row to the old group.** `_proved_group`'s only freshness guard is `day > stand_day`, so a group change the file has not recorded yet, or one made on the Stand day after the Stand instant, re-files a correct page row to the old group (0 votes fall on the Stand day today). Treat a window before the Stand as unproven; `stammdaten.py`'s `after_stand` cause uses the same boundary. It needs a window choice (how many days before the Stand count as unproven). **This must land before any Stammdaten refresh,** because a refreshed file is where it bites (`docs/plans/e4-repersist.md`). The other half of this item (a gap counted as proof of fraktionslos) is done: see Completed, 2026-11-17.~~ Done 2026-11-26, v0.46.55.0 (owner: "Yes, 90 days"): the file proves a group only up to 90 days before its Stand (`derive.STAMMDATEN_LAG_DAYS`, `last_proved_day`) and only on days a Fraktion, Gruppe or Fraktionslos record covers; the cross-check's drift cause is `near_stand`, on the same boundary. No figure moved.
3. ~~**One rebuild reads the zip twice.** `refile_entry_votes` and `rebuild_seat_counts` each call `read_cached_stammdaten`, so a refresh landing between them gives the vote moves of one file and the seat tables and `mdb_stammdaten_stand` of another: read it once per rebuild and pass it on. (The offline-render half is fixed in v0.46.15.0: a plain `--offline` render refuses when the cached file's sha256 is not `mdb_stammdaten_stand.sha256`, or one side has a file and the other none, and the refusals name `--offline --repersist`; the reference store passes, 801 dossiers rendered.)~~ Done 2026-11-26, v0.46.55.0: the rebuild reads the file once and passes it to the refiling and the seat counts; `refile_entry_votes` is gone.
4. ~~**The seat cross-check can't see a wrong Stammdaten row any more.** It compares `vote_fractions.total_count` with seats from the same file the moves came from, so `shift_between_groups` 0 is no independent proof of the moves. It still catches misfilings among the unmatched names. Comparing the page's own counts (read back through `listed_party_id`) would restore the check.~~ Done 2026-11-26, v0.46.55.0: the cross-check compares the page's counts and the filed ones with the seats, files a roll-call the moves explain as `refiled` and lists every re-filed Stimme.
5. **Tests.** `test_hostile_names_end_in_no_key_quickly` asserts a wall-clock bound. The gate still compares only person grouping, so it never sees a re-filed Stimme (E4 leaves grouping alone). ~~Its own replay runs on OUTPUT_DIR, whose private directory the operator clones by hand: a clone without `mdb-stammdaten.zip` beside a store whose `mdb_stammdaten_stand` has a row replays every Stimme back under the page's group with only a warning; the gate could refuse that state before the replay.~~ Done with item 1 (2026-11-26, v0.46.55.0): that rebuild refuses. (`_data_clone` now copies the source's `mdb-stammdaten.*` into each fresh and half clone's private directory and refuses when the copy is missing, 2026-11-17.) The success path of `main`'s offline branch has no test: a readable file marks the entries before the render. The v0.34.0.0 ship covered the other gaps this item listed; reverting `vote_groups_cover_total` is an equivalent mutant, since a move keeps every count's sum.
6. **Small.** `person_name_key` runs three times per member and the zip is parsed per run (measured: 6.3 s and 1.1 s on 425,322 rows). A refused vote shows only on stderr (none today). `filed_fractions` could store a negative `total_count` for a page row whose `total` is under its counts (`parse_fraction_votes` never writes one). The panel note's "dort None" for a member with no faction is fixed (2026-11-18: "dort Unbekannt", `tests/test_refiled_note.py`). `zusammenschluss(faction) or "Unbekannt"` is written out four times; a `listed_group` helper would name it. `refile_entries_from` loops again only to count what `refile_report_votes` could return. The comment on `vote_fractions.rank` in `persist_store.py` and the dictionary's `rank` meaning say the source's order, but `filed_fractions` appends a group the page has no row for (none today: every destination row in the TSV already existed).
7. **The online fresh vs incremental comparison is still owed.** Partly superseded by v0.41.0.0: `validate_store_gate.py` now compares a replay with its input store and with a fresh build that reads the roster from the cached DIP person records; the online-roster half is still owed, and the figures below are from the old A3 store. It needs a DIP key, and only an online build fetches the roster. The offline half ran on e7b06f3 (2026-11-05): a store-less `--offline --repersist` against the gate's upgraded clone of `~/agent-runs/a3/full`. Votes, `vote_members`, `vote_fractions`, Reden, Fakten, Abweichungen (3,720) and all r2, r4, r5 and r6 rows are equal. The differences are timestamps; 17,913 Reden keyed `xml:` on one side and `aw:` on the other, and person keys issued anew (84,301 of 523,968 shared bindings have the same key), with the same grouping (1,942 persons on each side over those bindings, 0 split, 0 merged); the retired-only records; the upgraded store's 1,077 extra `mps` rows, which were already in its input (7,457 before the replay), so E4 did not create them; and everything the roster decides: 0 against 589 listed Abgeordnete, 1,577 against 2,005 Personenseiten, the eyebrow on a Personenseite, the display name in r1 and r3, and in 174 protocol pages whether a member's name links to the Personenseite or to bundestag.de. A store-less offline build has no roster by design, so `docs/agents/review-checklist.md`'s "identical CSVs and pages" can't hold for it. That line should say which comparison it means.
8. **Found by the v0.34.0.0 ship reviews (2026-11-06), none reached by today's data.**
   - `refile_entries_from` only warns about a refused vote, and the release guards check only that the file was loaded. A tagged release could carry a refused vote under the page's group while the Datenstand line and `data-methods.md` describe the correction. Today: 0 refused. Fix: return the refused list and let a tagged export refuse on it.
   - `refile_vote_members` checks that the page's row has a Stimme to give, not that the page's list and chart agreed for that group. If the chart already counted a member in the proved group and only the list misfiled them, the move double-counts. Today: `vote_members` per group equals `vote_fractions` on all 619 votes.
   - `_member_sections_html` (`features/votes.py`) builds its group key from `refiled_to` or the raw `faction`, not `derive.member_group`. A page spelling a group in a variant form would get two headings once a member moves there. All 100 moves land on AfD, SPD or fraktionslos today.
   - ~~`scripts/compare_store_values.py` reads no `vote_members.party_id`, `listed_party_id` or `vote_fractions` counts.~~ Done in v0.46.14.0: a "vote groups" section compares both per (vote, group) and per member.
   - `filed_fractions` trusts a `refiled_to` mark in a cached report; only `refile_vote_members` checks the Stimme is a count. Every loader that feeds persist or render clears and recomputes the marks today, so only a new reader would hit this.
   - `filed_fractions` iterates every member entry, while `vote_abweichler` and `vote_members` dedupe by identity. Two entries with different name text and one identity could both move. Close it with "Persist overwrites a roll-call member row when two members of one vote resolve to one mp".
   - `vote_members.listed_party_id` is `ON DELETE SET NULL`: a party-dedupe path other than `_repoint_party` would make a moved Stimme read as not moved.
9. **Found by the derive-fraktionslos ship review (2026-11-19), none moving a figure today.**
   - ~~`docs/data-methods.md`'s E4 paragraph still gives 100 Stimmen in 55 roll-calls (Stand 2026-11-05, 619 Abstimmungen), and `docs/source-errors.md`'s "Corrected" line the same; since T4 the reference store re-files 157 Stimmen in 87 roll-calls (`docs/source-errors.md`, "Scale after T4"). The figure is dated, so it is not false, but the methods page the site links shows the old scale. Give the post-T4 count with its Stand, or point to the TSV.~~ Done 2026-11-26, v.
   - ~~A gap in the middle or at the end of a Wahlperiode still proves fraktionslos: Fraktion A ends on day X, B starts on X+n, and with no `Fraktionslos` record rule 3 makes X..X+n-1 fraktionslos, so a correct page row on those days moves. The guard covers only the days before the first record. This is the same lag as item 2 (an end date entered before the new group); decide together whether a gap without a `Fraktionslos` record proves anything.~~ Done 2026-11-26, v.
   - ~~`recorded_from` is one day per (Wahlperiode, MdB), the earlier Mandat's when an MdB leaves and comes back. A re-entry Mandat entered before its own Fraktion record has rule-3 fraktionslos lead-in days after that day, so the guard misses them and a correct page row moves into fraktionslos (the case the guard closes for a first Mandat). Before the ship fix the later Mandat's day won and over-guarded the first Mandat; neither keying is right. Key it per Mandat: a (MDBWP_VON, first record day) pair per WAHLPERIODE element, plus a marker for an element with no Fraktion or Gruppe record, and have `_proved_group` check the day against the Mandat covering it (test stub: second Mandat from 01.06.2020, SPD record from 01.09.2020, page SPD on 2020-07-01, no move). No MdB in the Stand 2026-04-29 file has two Mandate in one Wahlperiode.~~ Done 2026-11-26, v.
   - ~~The test helper `source()` in `tests/test_vote_refiling.py` takes `recorded_from` from the earliest `valid_from` of all rows, leading rule-3 fraktionslos rows included, unlike `first_record_days`; tests built through it never reach the new guard (only the `CachedStammdatenTests` ones do). Derive it from the Fraktion and Gruppe rows.~~ Done 2026-11-26, v.

10. **A store filed under older filing rules with the same file** (Codex review of `docs/plans/e4-findings.md`, finding 1, deferred 2026-11-26). The offline render accepts a store whose `mdb_stammdaten_stand.sha256` matches the cached file and re-files the panels under the running code, so after a change to the filing rules (`derive._proved_group`, `STAMMDATEN_LAG_DAYS`) the panels and the store can disagree until a replay; a tagged export checks only that a Stand row exists. No figure is affected today: the 90-day rule moves nothing on the reference store, and the release replays the store once at the end. Fix: a filing-rules version beside `mdb_stammdaten_stand` that the offline render and a tagged export check, like `require_current_speech_rules`.
11. **Code review of the E4 findings branch (`claude/e4-findings-4481dd`, 2026-11-26): minor items, none a correctness defect.**
   - `--without-stammdaten` is accepted silently on a plain `--offline` render, where it does nothing: `main` passes it only to `repersist_cached_reports` and the online `rebuild_database_from_entries`, and refuses it only beside `--enrich mdb-stammdaten`. An operator who reads the mismatch message and runs `--offline --without-stammdaten` without `--repersist` gets the same refusal with no word that the flag was ignored (review checklist class 9). Fix: refuse the flag at argument parsing unless `--repersist` or an online build runs.
   - `tests/code_rules_baseline.json`'s `nullable_comparisons` reason for `stammdaten.crosscheck` (`mdb_zugehoerigkeiten.valid_until = ?`) still says the vote's date was "already compared with stand_day above". That variable is gone: the comparison is now with `last_proved_day`, and a NULL date leaves the loop earlier, at the seat lookup (`without_seat_count`). Fix: reword the reason to say so.
   - `docs/source-errors.md` E4, the "Corrected in poliwatch, 2026-11-05" line: "files these roll-calls as `refiled`" reads as the 55 roll-calls of that bullet, but the cross-check files 87 (the "Scale, 2026-11-26" line below it). Fix: "files the roll-calls with a re-filed Stimme as `refiled`".
   - ~~Items 1 to 4 and the item 9 bullets above, and the release-roadmap line, say "done 2026-11-26, v" with the version blank. Fix: fill in the version ship assigns to the branch.~~ Done at ship: filled in as v0.46.55.0.
   - Ship review of v0.46.55.0 (Claude adversarial pass, 2026-11-26), Low, no current input reaches them: `stammdaten.crosscheck` inner-joins `vote_members.listed_party_id`, whose `ON DELETE SET NULL` would drop a move from `refiled` and the page totals if a listed party were ever deleted (nothing deletes parties); `validate_store_gate._require_stammdaten_of_store` reads the cache with an unwrapped `cache.read_bytes()`, so a permission error escapes as a traceback instead of the gate's ValueError; a rule-3 tail cut short by `mdb_zugehoerigkeiten`'s Nachrücker last day keeps its unshortened end, guarding at most one more day (conservative). Codex's stale-store finding of the same ship is item 10.
   - `docs/plans/e4-findings.md` (item 2's Change) names a public `stammdaten_evidence(mdbs, since_wahlperiode)`; the code builds the rule-3 stretches in the private `derive._zugehoerigkeiten_and_unrecorded`, with one caller (`stammdaten_refiling_source`). Same behaviour; fix the plan's name or leave it.

**Effort:** M
**Priority:** P2 (item 7 before the first release)
**Depends on:** None

### E4 re-filing: what it leaves open

The rule in `derive.refile_vote_members` moved 100 Stimmen in 55 roll-calls (2026-11-05, `docs/plans/e4-refiled-votes-old-new.tsv`). Nothing here moves a known figure:
1. **`data/bills.json` and a bill page's raw block show the page's `fractions`.** They dump the report's vote as it is, with the `refiled_to` marks beside the counts, so a reader summing `fractions` there gets the Bundestag page's figures, not the store's. No bill page renders group counts. Either give the dump `derive.filed_fractions` or say so in the data docs.
2. **27 member names (3,073 rows) find no Stammdaten name, and 10 (927 rows) match a name only in another Wahlperiode** (measured 2026-11-05 on the E4 replay, 425,322 rows; the same on the fresh reference store, 2026-11-12). Examples: Dagdelen/Dağdelen, Özoguz/Özoğuz, Merkel "Angela Dorothea"; Wadephul and Kemmer in the second group, with Breilmann and Zschau, who joined after the Stand. They keep the page's group. The cross-check would show a misfiling among them as `shift_between_groups`, and shows none today. A stored link from a vote member to the MdB id (via the registry) would replace the name match.
3. **`mps.party_id` keeps the page's group on purpose,** because the registry reads it as name-and-party evidence. Passing the corrected group split Pasemann's Reden from his Stimmen and moved Heßenkemper's page in the first replay. So "Fraktion" on a Personenseite can still rest on a misfiled vote row (Kamann, Bülow). Those pages need the Zugehörigkeit from the Stammdaten, which "Link `mdb_zugehoerigkeiten` to the MP pages" covers.
4. **The panel note is plain body text.** Its look belongs to "Apply DESIGN.md to the site".

**Effort:** S
**Priority:** P3
**Depends on:** None

### Abstimmungen for the daily view: what was decided, by topic, with dissenters

**What:** Close the gap to the abgeordnetenwatch.de Abstimmungen (checked 2026-09-30: their vote pages carry a plain-language description of what was decided, topic tags, the committees involved, the source documents and the named dissenters; the list filters by topic and date). For us:
1. A short description of what the vote decided. ~~The DIP abstract.~~ Done in B4: the panel's "Worum es geht" block shows the abstract of each Vorgang the vote's narrow Drucksache numbers resolve to (`politikfelder.vote_vorgang_ids`), and the store keeps it (`proceedings.abstract`, `vote_proceedings`, `votes.context_state`). 64 of 217 votes on the reference store have none (measured 2026-10-20 on a copy, the online refetch of all 86 empty-abstract context Vorgänge filled none, so votes with an abstract stay 153 → 153); those panels say "Keine Beschreibung in DIP". The factual lead and Bundestag report link below are implemented (2026-10-25); the extractive fallback remains open. The labelled AI sentence under the validators item is deferred (decided 2026-10-20).
   - **Done (2026-10-25): lead sentence from stored facts** on every panel, including panels with an abstract: date, recorded subject, interpreted outcome and raw Ja/Nein/Enthaltungen counts, immediately followed by the committee citation. Derived and unavailable outcomes remain labelled. [Implementation plan](docs/plans/b4-vote-lead-and-article.md).
   - **Extractive fallback from the Antrag itself:** quote section II ("Der Deutsche Bundestag fordert die Bundesregierung auf …") verbatim with a source line. A Drucksache is an amtliches Werk (§5 UrhG), so quoting is free. Implemented 2026-10-28 without real-data validation: [plan and status](docs/plans/b4-extractive-antrag.md#implementation-status-2026-10-28). Step 0 on real texts 2026-10-28/29 ([note](docs/research/b4-antrag-extraction.md)): DIP `drucksache-text` keeps list order, so it stays the source (D3); 32 of 37 Fraktion/Gruppe Anträge quoted, none known wrong, 89 % of those with a demands section (gate 90 %). Open items: [B4 extractive fallback: finish validation locally](#b4-extractive-fallback-finish-validation-locally-open-items-from-pr-113) and step 5 (reference-store before/after). Coordinated with A3 so the backfill's Vorgang fill also fetches the Antrag texts.
   - **Done (2026-10-25): “Bericht und Debatte beim Bundestag”** links the whole associated Textarchiv report through the vote’s bounded Debatte association. Repeated copies of one article are allowed; conflicting or missing article IDs omit the link. The nullable scraped `debate_url` survives report replay, schema 7 storage and format 8 export. No editorial body is copied or section-matched; shared articles such as 1005 are valid. Offline replay cannot discover a missing URL; targeted online refresh can.
2. ~~Topic filter on `votes/index.html`, from the Politikfeld tags.~~ Covered by B3 (done).
3. ~~The named Abweichler per Fraktion on the vote panel.~~ Done in B4 (`derive.vote_abweichler`; 632 Abweichler in 95 of 217 votes; archive rows carry the count where every group's Einzelstimmen are complete).
4. ~~The responsible committee, from the Beschlussempfehlung.~~ Done in B4: "Beschlussempfehlung des <Ausschuss> (Drucksache …)" on 190 of 217 panels, recipe `r6-ausschuss`. Mitberatende committees are the follow-up "Mitberatende Ausschüsse on the vote panel".

Done when a vote on the archive can be found by topic and its panel answers "what was decided, who voted how, who broke ranks, where is the source" without leaving the page.

**Why:** PRODUCT.md names this as the votes part of the daily view. The vote panel and archive (v0.7.0.0) already cover tallies, outcome badge and sources. They miss the "what does this mean" layer a citizen needs.

**Context:** Correctness items come first. "Inverted-vote reading for Beschlussempfehlungen" shipped in v0.10.0.0. A plain-language description of a rejected Beschlussempfehlung that doesn't handle the inversion would be wrong. The remaining interpretation and replay defects are fixed in v0.22.0.0: see the completed "Vote reading misses half the inverted votes and never stores it" item. Full analysis of the bundestag.de vote pages (2026-10-20): [docs/research/bundestag-vote-pages.md](docs/research/bundestag-vote-pages.md).

**Effort:** M
**Priority:** P2
**Depends on:** Vote reading misses half the inverted votes and never stores it; deterministic validators (only for the deferred AI fallback in 1)

### B4 extractive fallback: finish validation locally (open items from PR #113)

**What:** Validate quoted-Antrag fallback coverage and fidelity, retaining measured failures as separate extractor follow-ups.

**Status: OPEN — 2026-10-31 follow-up (extractor 9): zero incorrect passages on the saved 91-document corpus, coverage still below 90%.** [Plan](docs/plans/b4-extractive-antrag.md#local-validation-outcome-2026-10-29), [Run 3 evidence](docs/research/b4-antrag-extraction.md#run-3-local-reference-and-mid-period-validation-2026-10-29), [Run 4: fidelity and interposed anchors](docs/research/b4-antrag-extraction.md#run-4-source-fidelity-and-interposed-anchors-2026-10-31-extractor-7-to-9), [91-document audit](docs/research/b4-local-audit-2026-10-29.csv).

**Done 2026-10-29:** the local validation. The canonical cache was preserved. Vote descriptions went from 153/217 to 196/217. 20 mid-period documents were audited. Protected fields were unchanged, and the full checks passed. The details are in the [Run 3 research note](docs/research/b4-antrag-extraction.md#run-3-local-reference-and-mid-period-validation-2026-10-29).

**Done 2026-10-31 (lane/correctness, extractor 7 to 9, offline replay over the saved corpus, no site build):** (a) source fidelity: `18/2742` (lost hard hyphen) and `18/3154` (lost bullet markers) are `no_passage`, `19/16794` is quoted without the printer imprint, each with a real DIP-text fixture; incorrect accepted passages **3 to 0**. (b) The measured interposed-anchor clauses and the `dazu` variant are supported with the whole sentence as the opening: ten reference documents become extractable. Checking them found and fixed two more defects (`20/13415` a)-z) then aa) folded into z); `20/2345` DIP dropped a hyphen and glued `Überoder`, now refused; DIP source defect for a correction request). (c) Re-audit, explicit denominators: reference cohort **50/71 to 60/71** (84.5%; 50/68 to **60/68** = 88.2% with a demands section); wholly abstract-less **43/60 to 53/60** (53/59 = 89.8%); mid-period **16/20 to 14/20** (14/16 = 87.5%, two incorrect-quote documents now refused); all 91 **66/91 to 74/91** (74/84 = 88.1%); incorrect **3 to 0**. Derived from the audit mapping, not site-measured: narrow-cohort descriptions 196/217 would become 206/217.

**Remaining:** no population reaches the 90% gate (reference cohort needs 62/68, i.e. two more of: footnote documents `20/9155`, `21/354`, `21/4750`, `21/2553` (fail closed by design); `möge beschließen` `20/10055`; `fordert` without a Bundesregierung object `20/14699`; direct motion to revoke `20/3596`; the others are `20/2345` (source defect) and the two refused mid-period documents). Each is a separate rule with its own fidelity risk; take one at a time with a real fixture and the PDF-layout check used in Run 4. Cloud inverted cases `20/4666`, `19/30983` are still unsupported: their texts are not in the saved corpus and could not be re-checked offline. Not done: step 5 site-level before/after and the store replay (`--offline --repersist`, now with extractor 10). The historical cloud result (32/36, 89%) does not override the local results; do not close this TODO on the description percentage. Owner decision for the hyphen rule: a lowercase line-end hyphen after a 5+ letter part the text itself uses as a word is refused unless the joined word is spelled elsewhere (cost on this corpus: 1 document, 18/2742); recommendation keep, relax only if a larger corpus shows many false refusals.

**Smallest follow-up:** pick the next rule from the list above (footnote removal is the largest group, 4 of the 10 remaining demand-bearing misses), add its real fixture, check every new quote against `pdftotext -layout` as in Run 4, bump `EXTRACTOR_VERSION`, re-audit. Substantial extraction work belongs in that separate session.

**Review findings deferred (lane/correctness /ship, 2026-10-31; none reached by the saved corpus, all under the CLAUDE.md fix-now-or-defer rule):**
1. The imprint drops in `_LAYOUT_LINE` remove any whole line that starts with `Druck:` (with GmbH or www.) or `Vertrieb:` (with Verlag), wherever it stands; a wrapped content line of that shape inside the operative part would vanish from a quote that still ends in a full stop (red team, synthetic repro). Bound the drop to page-foot matter, or refuse the passage when such a label line sits inside a clause.
2. The imprint patterns are single-line: a `Gesamtherstellung:` line wrapped before the address, or `Druck: Bonner Universitäts-Buchdruckerei, 53113 Bonn` (no GmbH or www.), stays inside the demand (not a regression: extractor 7 kept all of it). The Run 4 note's "dropped like running heads" holds for the 19/16794 single-line shape only.
3. `_GLUED_ODER` catches only a capital-led token: `kurzoder` (lowercase truncated part) is quoted; `und` glue is undetectable by this pattern (comment says so). ~~Its comment's "no German word ends in oder after a capital" is false~~ (comment corrected 2026-11-18; Decoder, Encoder stay refused, a safe loss). The lowercase gap is still open.
4. Tests: the "Hintergrund oder" row in `test_a_conjunction_glued_to_a_truncated_compound_is_not_quoted` cannot match the pattern (it has a space), so it proves nothing about real words; no boundary row for `_WHOLE_WORD_LENGTH` (4 vs 5 letters) or the other `_WORD_ENDINGS`; `test_engine_refuses_a_distribution_copy_and_leaves_it_untouched` imports shutil inside its loop.
5. ~~The comment "A word a line-end hyphen leaves standing" now sits above `_WORD_ENDINGS` instead of `_KEEPS_HYPHEN`, and the `_join` docstring has one over-long line.~~ Done 2026-11-18.

**P1 gate before the fallback runs on any Drucksache cache larger than the saved corpus (resumed /ship of v0.25.2.0, 2026-10-31).** Three review sources (red team, Codex adversarial, Claude adversarial) independently found inputs that would publish a wrong verbatim quote. All of them are synthetic: none occurs in the saved 91 documents, and the only cache on the machine (`.context/b4-local-20261029-163417/working/data/dip-drucksache-text-cache.json.gz`) holds those documents alone. The extractor widened in v0.25.2.0 exposes items 1-3 to more openings: Codex reproduced items 2 and 3 under the new „zum Schutz der … auf,“ opening, which the base refused. Before a larger cache (WP 21, A3 backfill) is extracted, fix these or measure them on that cache. Each new quote should be checked against `pdftotext -layout`, as in Run 4. The A3 store (merged-tree gate, 2026-11-01) has no Drucksache text cache yet. 114 of its 619 votes are `not_fetched` (WP 19: 15, WP 20: 63, WP 21: 36) and 505 are `not_applicable`; no vote quotes a passage. That fill is the online build this gate guards.
6. A lowercase line-end hyphen after a part the text never prints elsewhere joins silently (synthetic `türkisch-` + `syrischen` gives „türkischsyrischen“; `deutsch-` + `französischen` gives „deutschfranzösischen“). Absence from the lexicon proves nothing; candidate rule: refuse a 5+ letter adjective-suffix part (-isch, -lich, -ig) without lexicon support, then re-measure coverage.
7. The dropped-bullet refusal in `_lines` fires only after a line ending in „.“ or „;“. Indented items ending in „,“ or „:“ are flattened into one sentence, and the first dropped bullet after „auf,“ is never caught. Fix: widen the predecessor test, or refuse on two or more indented non-item lines.
8. Fail-closed coverage loss: a Vorabfassung watermark after a full stop leaves a leading space after `_WATERMARK.sub("\n", …)`. A line starting with NBSP does the same. The new dropped-bullet check then refuses a passage that extractor 7 quoted. Measured: 0 of 112 replayed texts change with the fix, and the cached texts contain no watermark. ~~Fix before any WP 21 advance-copy cache: make the substitution swallow trailing `[ \t]*`.~~ Done 2026-11-18 (`_WATERMARK` swallows trailing `[ \t]*`, test added; measured 0 of 112 texts change). The v0.46.25.0 ship bumped `EXTRACTOR_VERSION` 9 to 10 (Codex): the fix changes the result for a mid-line watermark followed by a space (refused at 9, quoted at 10), and the version guards every persisted store, not just the measured corpus, so a store persisted at 9 is refused until `--repersist`.
9. The 5+ letter hyphen rule refuses common compounds whose first part the text also prints alone (`Rahmen-` + `bedingungen` with „Rahmen“ elsewhere, `gleich-` + `zeitig`). The saved corpus prices this at 1 document, but the trigger words are frequent, so expect more refusals on a larger cache. The owner note above („relax only if a larger corpus shows many false refusals“) covers this decision.
10. Tests: ~~the clause cap is pinned at 29/31 words, not 30, and `{0,30}` in `_INTERPOSED` is an unnamed literal~~ (done 2026-11-18: `_MAX_CLAUSE_WORDS`, boundary pinned at 29/30/31). `test_rebuild_refuses_a_distribution_copy_and_leaves_it_untouched` covers only the `user_version` marker, not `datenstand`, and does not assert that no staged files are left over. No break row covers a 5+ letter part absent from the text.
11. A watermark followed on the same line by a space and an in-sequence ordinal (`… bis zum <Vorabfassung …> 2. Quartal 2025 vorzulegen;`) starts a new demand mid-sentence: the passage is quoted with demand 1 cut and the real item 2 merged into the new one. Base (extractor 9) splits it the same way, checked 2026-11-20 (v0.46.25.0 ship, Claude adversarial pass); a watermark at a line end followed by such an ordinal did so before too. Fix: refuse when the text after a removed watermark starts an in-sequence marker while the clause before it is unfinished.

**Why:** The local audit found actual errors in quoted older-period texts. The reference population has now been read; fidelity beyond that population remains unproven until the failing sample documents are fixed or safely refused.

**Context:** PR #113, branch `claude/charming-lovelace-4a229o`; `EXTRACTOR_VERSION` 10 (7 at PR #113). The Drucksache cache rides in the in-memory Vorgang cache under `antrag_text.CACHE_NAMESPACE`; A3 coordination was on the former A3 entry (`git show c932255:TODOS.md`).

**Effort:** M (remaining source fidelity and measured anchor follow-ups)
**Priority:** P2
**Depends on:** Saved local corpus; no new backfill required

### Fill the Drucksache text cache for the WP 18–21 store

**What:** The A3 store has no Drucksache text cache, so the Antrag extractor (`EXTRACTOR_VERSION` 10) quotes no passage on it. On the merged-tree gate store (2026-11-01): 114 votes are `not_fetched`, 505 are `not_applicable`, and 0 passages are quoted. Fill the cache through DIP with A3's request pacing (the third stage of `refresh_vorgang_cache`), then repersist and report quoted passages old/new.

**Why:** Votes on an Antrag get no extractive description until the cache exists. #122's "196 → 206 of 217" applies only to the saved 91-document corpus, not to this store.

**Context:** Owner decision 2026-11-01: left out of the A3 merge. First clear the P1 item in "B4 extractive fallback: finish validation locally" above, which says to gate the fallback before it runs on any cache larger than the saved corpus. Also add the text cache to `validate_store_gate.py`'s replay inputs (see the A3 entry's B4 note). "Gate on the merged tree" in [the Phase 4 record](docs/plans/a3-phase4.md).

**Effort:** M (DIP request time plus the quote audit)
**Priority:** P2
**Depends on:** The P1 extractor gate above; A3 merged

### Mitberatende Ausschüsse on the vote panel

**What:** Keep `ueberweisung` (`ausschuss`, `federfuehrung`) from the 1. Beratung positions, which `compact_position` (`scripts/validate_dip_protocol.py`) drops today, and show "mitberatend: …" next to the Beschlussempfehlung line of the vote panel.

**Why:** abgeordnetenwatch lists the committees involved. B4 cites only the committee that issued the Beschlussempfehlung (D14).

**Pros:** Completes the "committees involved" picture; the data is already in the cached raw positions (1,650 `federfuehrung: true` entries).

**Cons:** `ueberweisung` sits on the 1. Beratung, not on the vote's TOP, so it needs a Vorgang-level join, and one more stored table.

**Context:** `api.raw.positions` in the cached reports; B4's `vote_proceedings` gives the vote→Vorgang link (D17).

**Effort:** S
**Priority:** P3
**Depends on:** B4

### B4 review findings: lower-priority edges

**What:** Edges the B4 `/ship` adversarial passes found (2026-10-22, Codex and a Claude subagent) and left open; the four that could lose stored data or stop a build were fixed on the B4 branch the same day:
1. ~~No per-vote cap on "Worum es geht" blocks.~~ Done in v0.28.0.0 (2026-11-01): the panel shows 3 Vorgang blocks and folds the rest behind "N weitere Vorgänge anzeigen" when 2 or more would be hidden; the not-fetched note stays outside the fold. 0 of 556 panels change (none has more than 3 Vorgänge).
2. ~~`abstract_text` output can differ across Python patch levels (it feeds the content-hashed export).~~ Done 2026-10-31: `abstract_text` no longer uses html.parser. `dip_text` scans markup by its own rule (`_tag_ends`, `_markup_end`), so the 2025 parser changes (end-of-input tags, comment closers, script and CDATA handling) cannot reach it. The 3,922 cached abstracts read alike on 3.11.15, 3.13.2 and 3.13.12 before and after (0 differ between interpreters; 0 of 3,922 changed by the rewrite). The full suite passes on 3.11.15, 3.13.2, 3.13.12 and 3.15.1. Only malformed markup reads differently from before: abstracts the old fallback read as one paragraph now keep their paragraphs, and an unclosed `<!--` with a later `>` ends there.
3. CSV formula injection now reaches free-text DIP columns (`proceedings.abstract`, titles). **Decision pending, recommendation 2026-10-31 (code unchanged):** keep cell values verbatim (SQLite and CSV stay byte-faithful to DIP, DATA.md's „unverändert“ stays true); the risk is a spreadsheet double-click evaluating a cell that starts with `=`, `+`, `-` or `@`, and the source is the official DIP, not user input. Reference store (`~/agent-runs/a3/full`): 45 text cells start with one of those characters, all DIP titles beginning „- “ (e.g. „- Sammelübersicht 730 des Petitionsausschusses…“, 15 values in `proceedings.title`, `proceeding_positions.title`, `documents.title`), 0 in `proceedings.abstract`. DATA.md now warns about this in plain words. Alternative if the owner wants safety over fidelity: prefix such cells with `'` only in the CSVs and say so in DATA.md and the manifest; that alters 45 cells and breaks CSV-to-SQLite equality for them. Recipe CSVs follow whichever choice is made.
4. ~~The teaser can cut after "(Abs.".~~ Done 2026-10-30: an opening bracket or quote is stripped off the token before the abbreviation test. 10 of 3,922 cached abstracts had a teaser ending in "(sog."; they now end at a word with " …" or at an earlier sentence end. For example, "Umsetzung der Erneuerbare-Energie-Richtlinie (sog." became "Umsetzung der Erneuerbare-Energie-Richtlinie (sog. RED III) zur Verkürzung … für Windenergieanlagen an Land …". Render-only, no stored value moves.
5. ~~`derive.vote_identity` uses the raw id while persist cleans it.~~ Done 2026-10-31 (with item 10): `derive.vote_identity` cleans the id with `_clean`, the rule persist uses, and persist's `_vote_id` now calls it, so there is one rule. Two ids equal after cleaning are one vote in `iter_report_votes` (the first copy wins), as in the store. Reference: 246 of 246 vote ids unchanged.
6. One member/count mismatch hides a whole group's Abweichler.
7. ~~`derive.vote_abweichler` dedupes member rows by name~~ Done 2026-10-22 (B4 Codex P2 F3): it dedupes on `derive.vote_member_identity`, the key persist hands `upsert_mp`, vote-wide. The 63 occurrences the old Abstimmung-page "profile URL" folded were unfolded by rebuilding the reference store's registry from scratch (2026-10-22, `vote_members` 154,078). Left: merges `registry.bind` makes later are not seen by derive.
8. ~~`derive.member_profile_url` links an abgeordnetenwatch profile whatever its match kind, so a name-guessed aw match can put an external profile beside a named Abweichler (0 cached Einzelstimmen rows carry an aw URL; B4 ship run 2 adversarial review, 2026-10-22).~~ Done 2026-10-31: the aw profile URL counts only when `trusted_aw_id` accepts the profile (match kind `ext_id`, the Redner-ID join); a name match or an unrecorded kind falls back to the member's own `profile_url`. Reference: 0 of 173,407 Einzelstimmen rows carry an aw URL, so 0 links and 0 `profile:` identities move.
9. ~~An online Vorgang refetch replaces the cached record whole, so an answer without `titel` or `abstract` drops ones the cache had.~~ Done 2026-11-17: `fetch_ids` merges each refetched record into the cached one, and a field the answer gives as None keeps the cached value (the Sachgebiet and Sachbegriff lists, always lists, are replaced). Left: `resolve_numbers` still writes a number lookup's inline Vorgang records whole (`cache["vorgaenge"][record_id] = ...`), so a lookup answer without `titel` can drop a cached one the same way; it only runs for numbers not yet cached. Reference cache: 6,136 of 15,642 Vorgänge are refetch targets (no Sachgebiet), all with a titel, 3,306 with an abstract; offline replays do not fetch, so nothing moves.
10. ~~`derive.vote_identity` turns an id of None into `"None"` when `fetch_targets` reads a fresh report before `require_vote_shape`; `features.votes.dip_vorgang_url` puts a non-digit Vorgang id into the DIP path unchecked.~~ Done 2026-10-31: `vote_identity` raises ValueError for a None or blank id; `dip_vorgang_url` raises for a non-digit id and the panel then shows the label unlinked. Reference: 0 of 246 votes without an id, 0 of 7,511 cached Vorgang ids not digits, so nothing moves.

Found by the B4 ship run 3 adversarial passes (2026-10-23, Codex and a Claude subagent) and deferred by the owner; none occurs on the reference data:
11. ~~A Fraktion missing from both the fraction rows and the Einzelstimmen leaves the other groups "complete", so the panel can say "Niemand stimmt anders …" and the archive show 0 while `vote.total` shows the missing Stimmen. Require the groups' totals to equal the vote total before any vote-wide claim (`build_site.py` `_abweichler_count`, `features/votes.py` `_abweichler_summary_html`). 217 of 217 reference votes have matching totals.~~ Done 2026-10-30: `derive.vote_groups_cover_total` (fraction rows incl. fraktionslos and Unbekannt against `vote.total` on every count; no total, no row or a count that is not a number covers nothing) gates `derive.vote_abweichler_count`, the one vote-wide count the archive and the panel share; the panel shows the gap note instead, once (under the vote only when no short group already carries it). Reference: "Niemand stimmt anders" 122 → 122 votes, archive counts 217 → 217. The Fakt and r3 SQL (item 12) do not use it yet.
12. Pages and the Fakt `meiste-abweichler` / recipe `r3-abweichler` count Abweichler differently on an incomplete vote: `derive.vote_abweichler` withholds a group whose Einzelstimmen do not match its tally and excludes `Unbekannt`, the SQL (`facts.py`, the r3 recipe) does neither. Decide whether the SQL takes the page's completeness rule. 0 partial groups on the reference data.
13. `derive.report_drucksachen` keeps the first TOP's copy of a Drucksache while persist keeps the fullest, so an empty `urheber` first can make the panel say "Ausschuss nicht ermittelt" while `r6-ausschuss` counts the committee. D15 shows 0 of 217 differ.
14. ~~`derive.person_profile_url` accepts a `..` segment (`/abgeordnete/../apps/na/x` resolves to the Abstimmung page it exists to exclude).~~ Done 2026-10-30: a `.` or `..` path segment, also percent-encoded (`%2E%2e`), makes the URL no profile. No reference row carries one, so no stored value moves.
15. ~~The 10,000-character cut in `dip_text.abstract_text` can leave a cut tag or entity (`<a hr`, `&am`) as visible text; the longest reference abstract has 5,111 characters.~~ Done 2026-10-30: on the cut path only, a character reference the cut splits and the one tag the cut splits (opened before the cut, closed after it, read with the scan `_strip_tags` uses: a quote counts only as an attribute value after "=", a comment runs to its "-->") are dropped; a "<" that never closes stays text, as in an abstract that fits. No reference abstract reaches the cut, so 0 of 3,922 texts move. What the 2026-10-31 ship review left open is item 19.
16. html.parser is quadratic on runs like `'<a "'`: 10,000 characters take about 0.9 s per call, paid per persist and per vote panel. Computing the plain text once at cache-write time removes it.
17. ~~Vote ids are not limited to anchor-safe characters, so an id with spaces makes an invalid `id="vote- 7 "` and an archive link that does not scroll (reference ids are numeric).~~ Done 2026-10-31: `features.votes.vote_anchor_id` (used by the panel id and the archive link) writes every character outside `[A-Za-z0-9-]` as `_<hex>_`, so the anchor is safe, injective and equal in both places. Reference: 246 of 246 ids already safe, 0 anchors change.
18. ~~`.vote-context-block:has(…)` hides the teaser with no fallback (a browser without `:has()` shows it twice), and `ul.vote-abweichler-list { display:inline }` drops the list semantics in Safari/VoiceOver.~~ Done 2026-10-31: a long abstract's teaser sits in the details summary and `details[open]` hides it (no `:has()`); both Abweichler lists carry `role="list"`. Render-only: the 3,922 cached abstracts and stored values do not move; the vote panels with a "Ganze Beschreibung" fold change markup. Not checked in Safari/VoiceOver.

Found by the five-more-todos-3 `/ship` review (2026-10-31: red team, Codex adversarial, a Claude subagent) in the item-15 trim, and deferred by the owner; no reference abstract reaches the cut (longest 5,111 characters):
19. ~~The trim reads tags by hand to guess where html.parser ends them, and three review rounds each found a shape it reads differently. Two empty a whole over-limit abstract where main keeps it: an end tag, `<?…?>` or `<!…>` holding `="` before the cut with a quote after it (`'Anfang </p class="x> ' + 'wort ' * 3000 + 'ende "> z'`: 6 characters, main 9,987), and a quote after "=" inside an unquoted value (`'<b data=x=">Anfang ' + 'wort ' * 2500 + '">'`: 0, main 9,988). A trailing `&` plus letters is dropped as a partial reference even when it is none (`GmbH&C|o.` at the cut keeps `GmbH`). The scan reads the whole raw abstract, not 10,000 characters (about 2 s and 16 MB at 2 million). The comment rule copies Python 3.13.2's html.parser (`<!-->` and `--!>` close a comment in later patch levels; see item 2). Candidate fixes: bound it (look 2,000 characters past the cut, drop only a tag that starts within 2,000 before it, check `&x` against real entity names), or revert to main's plain cut and accept the visible fragment. `_strip_tags`, the malformed-markup fallback, shares the quote rule and loses words on the end-tag/PI shapes too ("Anfang Ende"), on main as well.~~ Done 2026-10-31 with item 2: one scanner (`dip_text._tag_ends`, a right-to-left pass, linear) decides where every tag, end tag, `<?…>`, `<!…>` and comment ends, for the cut and for the text alike; a quote opens an attribute value only after "=" and spaces, an end tag, `<?…>` and `<!…>` end at their first ">", a comment at its first "-->". The cut reads only the first 10,000 + 2,000 characters (2 million characters: about 0.4 s before, a few ms now); a tag that starts before the cut and ends after it, or has no end in the window and starts within 2,000 before it, is dropped. A trailing "&" and letters is dropped only when it reads whole as a different character reference (`GmbH&Co.` keeps `GmbH&C`). Both listed reproducers now keep the abstract (6 and 0 characters before; the text after the tag, cut at 10,000, now). One regression test per reproducer. 0 of 3,922 cached texts move. Left, no reference abstract reaches it: a tag that begins more than 2,000 characters before the cut and ends beyond the window shows as text. Malformed markup also reads differently in spacing, found in review: an unclosed `<script>`/`<style>` no longer adds a space (`a<script>x` was `a x`, now `ax`), a `<![` declaration now inserts one, and a self-closing `<script/>` is special-cased; no cached abstract has any of them (0 of 3,922 move).
20. Judgement calls left from the review of item 19's scanner (`dip_text.py`), not defects: the tag `kind` is a bare string ("tag"/"end"/"comment"/"other"/"block"), so an enum or NamedTuple would catch a typo; `(text, cut, truncated)` travel together and `truncated` is derivable from them; `_tag_ends` and the `end = len(text) + 1` sentinel in `_paragraphs` want clearer names. **Priority:** P4, **Effort:** S.
21. Found by the review of the 2026-10-31 vote-panel batch (items 5, 8, 10, 17, 18), deferred (P3/P4, S): (a) when the aw profile is not trusted, `derive.member_profile_url` still links the member's own `profile_url`, and `person_profile_url` accepts an abgeordnetenwatch host there too, so a name-guessed aw URL could arrive through that field; unlikely from the Bundestag source (0 of 173,407 reference rows carry an aw URL in either field). (b) `derive._clean` and `persist_store.clean` repeat the same whitespace body (one returns "", the other None); one should call the other. (c) "First copy wins" (item 5) changes which of two ids equal after cleaning the store keeps within one report (before: the last, via INSERT OR REPLACE); 0 reference cases, all 246 ids numeric and unique per report.
22. Found by the v0.26.1.0 /ship review cycles (2026-11-01), deferred because no cached abstract reaches them (longest 5,111 characters, 0 of 3,922 differ from main). The scanner (`dip_text.py`) still differs from html.parser (Python 3.13.12) on malformed or truncated markup: (a) P2: a `<script>` or `<style>` that starts shortly before the 10,000-character cut and closes beyond the 12,000-character window looks unclosed, so its body stays as text (`"x"*9990 + "<script>" + "y"*2500 + "</script>tail"` keeps the `y`s; html.parser on main drops them). Fix: when truncated, drop to the cut from a skipped tag with no close in the window, or search the close tag in the whole raw text. (b) `_tag_ends` treats an attribute that starts with "=" as the "=" sign, so a following quote swallows text (`A <script ="> z </script> B` shows the tag and `z`; html.parser reads `="` as an attribute name). (c) A quote after "= " with no closing quote makes the tag run to the end in `_tag_ends` and `_self_closing`, where html.parser backtracks to an empty value (`A <b a= "x> B </b> C`). (d) The docstrings of `_markup_end` and `abstract_text` do not say that an unclosed comment ends at its first ">". P2 for (a), P3 for the rest, S. (a) and (d) are done in v0.28.0.0 (2026-11-01): the close tag of a script/style skipped before the cut is searched in the raw text past the window (memoised per tag name, linear), and the docstrings say an unclosed comment ends at its first ">"; 0 of 8,737 cached abstracts change. (b) and (c) stay open.
23. Found by the same review cycles, deferred (P3/P4, S): (a) `validate_dip_protocol.py` (lines ~1616, 1781, 2421) still keys votes on the raw `str(vote["id"])` while derive, persist and the anchors clean it (`derive.vote_identity`); latent while ids are numeric. (b) ~~`.vote-context .vote-context-more > summary { display:block }` removes the disclosure triangle; the blue "Ganze Beschreibung" toggle still marks it.~~ Done in v0.28.0.0 (2026-11-01): the three vote-context toggles carry a ▸/▾ marker with empty alt text. (c) Test hygiene: `test_a_huge_abstract_is_read_in_bounded_time` asserts a 0.5 s wall-clock bound (assert a bounded scan length instead); `test_teaser_hides_on_open_without_has` asserts the whole page CSS has no `:has(` (scope it to the vote-context rules); `tests/test_politikfelder.py` doubles as the radar fixture CLI in its `__main__` (move the writer to a helper both runners import).

**Why:** 3 lets a DIP text run as a formula in a spreadsheet that opens the export. 11 is the one item that can make a public statement false.

**Effort:** M
**Priority:** P2
**Depends on:** None

### Vote panel tail (batch 6): deferred review findings

**What:** The /gstack-review of `fix/todo-batch-6-vote-panel-tail` (2026-11-01) found three things. (1) `test_a_huge_abstract_is_read_in_bounded_time` keeps a 0.5 s wall-clock bound, `self.assertLess(time.perf_counter() - started, 0.5)`, and now covers two 1.8M-character script-close inputs as well. Add a `gstack-timing-ok` reason or bound the operation count. (2) The `@media print` block does not open `details.vote-context-overflow`, or the abstract fold, so folded Vorgänge are missing on paper. (3) A folded block with a record but no abstract and no Antrag text keeps its `CONTEXT_TEXT_NOT_FETCHED` note inside the fold. The DD3 trailing note covers only a missing record. From the v0.28.0.0 /ship (2026-11-01): (4) `render_vote_context`'s docstring does not mention the fold or where the gap note sits; (5) `test_context_toggles_show_their_state_and_folded_blocks_stay_separated` asserts exact CSS strings, so a reformat breaks it; a browser check of the computed `::before` content and the 44 px target would prove the behaviour.

**Why:** (2) and (3) need 5 or more Vorgänge per vote; the maximum today is 3. (1) could flake on a slow CI runner.

**Effort:** S
**Priority:** P4
**Depends on:** None

### Politikfelder: findings deferred from the B3 review

**What:** Nine findings of the /ship review (2026-10-09) that B3 does not fix:
1. A missing lead Vorgang or number makes the tags come from the survivors with the wrong lead, and the source says `sachgebiet` or `drucksache`, not that something was missing. Record a partial flag, or count partial results in the build summary.
2. A non-empty Sachgebiet or resolved number is never refreshed, so a changed DIP label never reaches the tags. Use `aktualisiert` (already cached) to refetch Vorgänge DIP has updated.
3. Pages derive the tags from the cache file at render time, the Daten tables hold the snapshot of the last persist. A plain `--offline` build after the cache changed shows different tags than it exports. Since B4 the same holds for the vote panels' DIP abstracts and their Vorgang selection (`proceedings.abstract`, `vote_proceedings`, `votes.context_state`). Put a cache digest into `datenstand`, or render from the store; one fix covers all three.
4. The cache sits in the published `data/` directory and holds DIP `abstract` and `titel` text, which the vote panels now show (B4), so dropping it is no longer an option. Settle with "Site hosting plan" whether `data/` is deployed wholesale; if so, hosting must exclude `data/dip-vorgang-cache.json` or the cache moves out of `data/`.
5. The week radar's inline filter script is now checked by `tests/radar_browser_check.js` (run by `node tests/run_bills_browser_check.mjs`, 2026-10-31). ~~Still open: the inline filter script on `votes/index.html` is checked only by a headless-Chromium probe run by hand (2026-10-09); add a browser check for it the same way.~~ Done in v0.28.0.0 (2026-11-01): `tests/votes_archive_browser_check.js` checks the filter and the `?politikfeld` preload on desktop and mobile, run by `node tests/run_bills_browser_check.mjs`.
6. A Vorgang DIP does not return, or a number it resolves to nothing, is stored as "fetched, nothing known" and counted as fetched, so an offline repersist stores `untagged`, not `not_fetched`, until the next online build. Empty Sachgebiet records (4,086 of 7,511 cached Vorgänge, most pulled in by numbers with a huge fan-out) and empty lookups are asked again on every online build, about 40 batches and a pause each; bound that with `aktualisiert` or a fetched-at date.
7. A Sachgebiet label the mapping does not know is skipped at tag time, so tagging can fall through to a weaker source; the build summary names the label afterwards. Consider a `not_fetched`-like source for an unmapped label.
8. A TOP that names many specific Drucksachen (a bundled Beratung) is tagged with the three most frequent of up to eight fields, in first-seen order on ties: the plan's cap of 3, not a measure of what the TOP is about (65 of 207 TOPs tagged through their Drucksachen carry more than 3 fields). Decide whether a TOP over some breadth should stay untagged.
9. A Bundesrat Drucksache whose number looks like a Bundestag one is skipped only in `linked_drucksachen` (by its `/brd/` URL), not in a vote's numbers or a heading. `load_cache` leaves a file it could not read in place, but an online build then overwrites it with what it has fetched. A non-empty `dokumentnummern` list is never refreshed, so whether a number is "narrow" depends on when it was fetched.

10. Two online builds on one output directory both fetch before either takes the writer lock: the DIP rate doubles, and the last cache save wins, so the other build's fetches are re-fetched next time (`build_site.py` `refresh_vorgang_cache` call in `main`, before `rebuild_database_from_entries`). Take the writer lock before the fetch, or merge new keys under a lock before each save.
11. The fetch breaker counts any five failed calls in a row, so five permanently failing numbers in a row (a 4xx, an odd body) stop the number pass on every build and leave the rest `not_fetched`; remember per-number failures with a date, or trip only on challenge-like errors (`refresh_vorgang_cache.resolve_numbers`).
12. A non-JSON 200 is retried three times per call (`validate_dip_protocol.ApiClient.get_json`), about 15 extra requests during a bot challenge before the breaker trips.
13. The online rebuild has no guard against storing more `not_fetched` rows than the previous store (an outage during a first fill); only `--offline --repersist` has one (`require_vorgang_cache_for_tags`).
14. Fixed (2026-10-31): the filter script marks the last visible row `is-last`, which drops its bottom border; `tests/radar_browser_check.js` covers it.

**Why:** None of them changes a number in the real store today (0 not_fetched, 0 partial, one empty lookup), and each needs a decision beyond B3's plan. Items 10–14 were deferred in the v0.20.0.0 ship review (2026-10-19).

**Effort:** S each
**Priority:** P3
**Depends on:** B3

### Fill the remaining untagged Tagesordnungspunkte

**What:** The 103 TOPs of the real store whose heading names a Gesetz or Antrag but that have no Vorgangsposition and name no Drucksache, and the 31 "other" ones, stay `untagged` after B3. Tag them from the heading with a model, restricted to the closed list, stored with a source of its own (for example `llm`) so a reader can tell it from a DIP-derived tag. Leave Fragestunde, Befragung, Wahlen and Geschäftsordnung untagged: they have no policy area.

**Why:** B3 stays deterministic on purpose, so the Daten export carries no model output (LICENSE-DATA.md). Measure first how many of the 134 a better deterministic rule can still reach, for example matching the heading against `/vorgang` titles.

**Effort:** S
**Priority:** P3
**Depends on:** Deterministic validators; a data-licence decision on model-written tags in the export

### Persist overwrites a roll-call member row when two members of one vote resolve to one mp

**What:** `persist_vote` (`scripts/persist_store.py`) writes each member with `INSERT … ON CONFLICT(vote_id, mp_id) DO UPDATE`, so when two members of one vote resolve to the same `mps` row the second silently replaces the first: the group loses a Stimme and the surviving row takes the later member's party and vote. Two people of one name in one Zusammenschluss reach this whatever their profile links: `derive.vote_member_key` builds the occurrence id from vote, name and Zusammenschluss alone, so they share one occurrence, and `person_registry.bind` keeps it on the record it is already bound to (reproduced 2026-11-06 through `persist_report`: two "Max Meier"/SPD members with different `/abgeordnete/` links store one row, with the first member's profile URL and the second member's vote). Decide between an occurrence id that tells namesakes apart, which changes a stable id, and a refusal naming the vote and both names, which would stop the build on a real pair of namesakes.

**Why:** The Abstimmung-page fold lost 63 rows in 22 groups of 11 votes this way without any error (Completed, "Store loses roll-call member rows in 22 groups of 11 votes"). v0.21.0.0 stopped new folds; the rows already folded stayed on their records until the store was rebuilt without its registry (review checklist class 3). No input reached it when last measured (2026-11-01, A3 reference store after `--offline --repersist` with that day's main: 425,322 report rows = 425,322 stored rows, 0 duplicate identity or occurrence keys in 619 votes). A real pair of namesakes in one vote would lose a Stimme silently.

**Context:** The same collision is named under "A.2 registry follow-ups from the third review pass" (the `name-party:` clause); close both together. The per-group check in `test_members_linked_to_the_abstimmung_page_stay_one_row_each` compares yes, no and total only, and no group in its fixture has an abstain or absent member; its Value comment cites Completed for the 63 rows, which are in the CHANGELOG for v0.21.0.0.

**Effort:** M
**Priority:** P3
**Depends on:** None

## Architektur

### Audit the or-0 baseline

**What:** `tests/code_rules_baseline.json` froze the 86 `x or 0` expressions (78 entries) that scripts/ had when `tests/test_code_rules.py` arrived on 2026-11-18. For each one, decide what a missing value means. If it was not measured, keep None and let the page say so. If the source leaves zero counts out, use `mapping.get(key, 0)`. If None really means zero, write `0 if value is None else value`. Remove each entry once it's handled. ~~Start with the ones that write into the store, such as `persist_store` storing `char_count`, `word_count` and `paragraph_count`~~ (**done 2026-11-18**: the eight Rede, Beitrag and withheld counts are direct lookups, 70 entries left), then the counts the pages print. Still store-side: `_repoint_party` (`existing[name] or 0` and `duplicate[name] or 0`, both in the one expression that merges the counts of two vote_fractions rows; handle them together).

**Follow-up from the 2026-11-18 change:** a missing count in `persist_speeches`, `persist_contributions` or `persist_withheld` (unit or nested turn) now raises a bare `KeyError`, which `build_site` reports as `<sitting> did not persist: 'char_count'`. That names neither the table (speech, Beitrag, withheld unit or turn) nor the rede_id. Nothing reaches it today: every parser producer sets each count, and none of the 801 reference reports lacks one. A count held as None raises `TypeError` instead, and its message (`int() argument must be ... not 'NoneType'`) names not even the key. `int()` also still accepts a string, a float (truncated) or a bool from a cached report, as it did before the change. If a parser change ever drops a count, read the counts through a small helper that requires `type(value) is int` and raises `ValueError` naming the table, rede_id and key for a missing, None or non-int count (v0.46.32.0 /ship review). Also reword `docs/plans/or-zero-persist-counts.md` section 2, where "None stays in the baseline." reads as None values staying in the baseline (it means no entry stays).

**Why:** Class 5 of the review checklist. `x or 0` publishes an unknown figure as a real 0. The rule stops new ones; the old ones are unchecked.

**Context:** A change that turns a stored 0 into NULL moves figures: replay it with the README recipe "Validate a data correction" and report old and new values.

**Effort:** M
**Priority:** P2
**Depends on:** None

### Code rules: close the detector gaps reviews found

**What:** The detectors in `tests/test_code_rules.py` miss or misread some shapes that `scripts/` does not use today. (1) and (2) are done (2026-11-18): `_ATTACH` also takes `$`, `(`, `@`, a backtick, `[` or a bare name followed by `AS`; the nullable-comparison check and its table references unquote and lowercase identifiers before the schema lookup; `scripts/` had no new hit. (3) `UPDATE t SET a = CASE WHEN … END, b = ?` is misread: `is_comparison` sees the `WHEN` and counts the assignment to `b` as a comparison, a false alarm. (4) Comma joins (`FROM a, b`), a wrapped column (`LOWER(col) = ?`), a reversed comparison (`? = col`), named parameters (`= :p`), `IN (?)` and `BETWEEN` are not checked. (5) An import made through importlib is invisible to the layer rule.

**Why:** Found by the Codex structured review and an adversarial reader of v0.46.16.0 (2026-11-18). A miss lets a new instance of the bug class through; the false alarm in (3) would fail the suite on valid SQL.

**Context:** Each fix goes with a row in `DetectorTests` that shows the miss first. For (3), track the clause while skipping `CASE … END` nesting instead of taking the last keyword. For (2), normalize identifiers before the lookup.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Correct a cached report's XML Drucksache references at the source, not at every reader

**What:** A report cached before `validate_dip_protocol.extract_drucksachen` checked the link host keeps a number read off a quoted URL in `xml_drucksachen` (88/739016 from a syriahr.com link in 20/206), for good: `reparse_report_xml` re-reads Reden and Beiträge from the cached XML but not the Drucksache references. Since v0.23.6.0 every reader filters through `derive.xml_drucksachen` (persist, `item_document_numbers`, the dossier pills, the vote panel's link map), so nothing shows or stores it, but a new reader that reads `item["xml_drucksachen"]` directly brings the bug back. Either refresh `xml_drucksachen` from the cached XML in `--offline --repersist` (then the stored report is right and the filter can go after one replay of every cache), or filter once where reports are loaded (`load_existing_detail_entries`) and drop the per-reader calls.

**Why:** Found by the code review of v0.23.6.0 (2026-10-30). One correction at the source beats a rule every future reader has to remember.

**Context:** Refreshing from XML changes what a repersist writes into the cached reports, and `load_existing_detail_entries` is code `worktree-a3-plan` edits; do it after that branch. Check that `reparse_report_xml` keeps the API's `linked_drucksachen` untouched.

**Effort:** S
**Priority:** P3
**Depends on:** `worktree-a3-plan` merged

### A.2 follow-up ship review: deferred findings

**What:** Findings of the v0.19.0.0 ship review (2026-10-18) deferred by decision, P1 first: (1) **done** (lane/correctness): `run_facts_engine` now applies `pulse_store.require_build_store` (the distribution-copy guard `connect` uses) before computing or staging, so an exported SQLite given as `--database-path` is refused and left byte-identical; the /ship QA of that branch (2026-10-31, probes 004/005) found the rebuild replacing such a file (user_version 1 became 0, new inode), so `_rebuild_database_from_entries` now applies the same guard before staging. The read-only paths are done too (2026-11-18): `open_checked_store` in `build_site.py` applies `require_build_store` and `require_current_schema` at the online pre-check, the mp-pages read, the post-rebuild read and the export source, so a distribution copy is refused up front. (2)–(4) and (6) are done (Done in v0.28.0.0 (2026-11-01), TODO batch 5): the staged copy gets the store's group before persisting (a group the builder cannot set stops the write), the sweep matches only this store's mkstemp names, a `data` directory directly under `/` keeps its private directory beside the store, and `person_registry.ensure_private_dir` refuses a symlinked, non-directory or foreign-owned private directory before any write or sweep; (5) now fails with a message naming the requirement (OUTPUT's parent writable and on the store's file system, docs/stable-ids.md), no override yet. Was: (2) `_replace_store` keeps the file mode but not the group, so a group-shared web root can lose read access after a rebuild or facts write (staging moved out of `data/`, whose group the old temp file inherited); (3) the staging sweep `glob(f"{name}.*.tmp*")` also matches a prefix-named sibling store's temp files and a lock of a store literally named `<name>.x.tmp`; restrict it to this store's mkstemp names; (4) `private_dir` treats any store whose directory is named `data` as `OUTPUT/data`, so an explicit `--database-path ~/stores/data/x.sqlite` stages in `~/.stores.private` and `/data/x.sqlite` in `/..private`; derive it from the real OUTPUT or fall back to the store's own directory; (5) the private directory needs a writable OUTPUT parent on the same file system, so OUTPUT as a mount point (container bind mount, CI volume) or under a read-only parent fails every rebuild, facts write and export; add an override or a fallback; (6) the private directory and its `exports/` are not checked for symlink or foreign owner before the sweep deletes their contents (shared `/tmp`); (7) the Daten export reads the store by path (schema check, stat, hash, backup) without the writer lock, so a concurrent rebuild can mislabel `datenstand.json` until the next export; (8) a forced same-name re-export killed between `published.replace(aside)` and `gen_dir.replace(published)` loses the published generation, and the next sweep deletes the set-aside copy; restore `replaced` on sweep; (9) `require_applied_partitions` catches a partition removed from the corrections file but not one added after the build (offline pages apply it, the registry does not); (10) a store from before DIP-id canonicalization holding `dip:07` splits that person on replay (new `dip:7` record, two pages; the real store has no such id); (11) `REPRESENTATIVE_SQL` orders `is_mdb DESC, xml_redner_id IS NULL, identity_key` but `collect_abgeordnete` orders `is_mdb` rows by `identity_key` only, so r1/r3 and the Personenseite can name a person with two MdB rows differently (0 such persons in the real store); (12) persist skips XML Drucksachen off the bundestag-xml host without a count or warning (all 4,699 real ones pass); (13) smaller: `_write_new_file` unlinks then creates, so a person page is briefly missing; an href-less date-like "21/09" folds into Drucksache 21/9; `document_issuer` falls back to BT without herausgeber or URL; a legacy `-journal` sidecar beside the store is not removed before the swap; `canonical_dip_person_id` raises on a >4,300-digit id; a local `document_id` in persist shadows the imported `stable_ids.document_id`; `tests/test_facts.py` computes two goldens with `facts._id_sort_key` (accepted, D25A).

**Why:** (1) can modify a downloaded distribution file; (2)-(6) break deployments other than the default layout; the rest are latent on the reference cache.

**Context:** Deferred in the v0.19.0.0 /ship run after three review passes, a red team per pass, a Claude adversarial pass and Codex adversarial and structured passes (structured gate passed, no P0/P1); Step 9 had used two of its three fix cycles. Verified false positive, not to re-file: a case-differing OUTPUT spelling shares one writer lock on macOS (same inode, second writer refused).

**Effort:** M
**Priority:** P2 (the P1 item (1) is done)
**Depends on:** None

### Store staging (batch 5): deferred review findings

**What:** The /gstack-review of `fix/todo-batch-5-store-staging` (2026-11-01) and the v0.28.0.0 /ship (2026-11-01) left three findings open; (1) the export work_dir through `ensure_private_dir` with a 0o077 repair, (2) `_write_csv`'s fchmod inside its cleanup, (3) the unused `import glob`, (4) the cross-file-system refusal test and (5) the chown-patched group-keeping test are done (2026-11-17, `todo/staging-vorgang-cache`). (6) A pre-existing private directory owned by another user (an earlier `sudo` run) is now a hard refusal where it was reused before; the message names the fix. (7) `politikfelder.write_atomic` falls back to staging beside the target in `data/` when `ensure_private_dir` refuses. (8) `_staged_store_path`'s sweep raises if a directory matches `_is_staged_copy`. (9) Follow-up of (1): `ensure_private_dir` now repairs any group/other bit but still refuses only when write bits (0o022) stay after the chmod, so a file system that keeps no POSIX modes may leave a private directory group- or world-readable (file names only; staged copies stay 0600). Refusing on 0o077 would be stricter; left as is because it adds a new hard refusal. (10) From the 0.46.20.0 ship review: the refetch merge cannot tell a field DIP's answer lacks from a Vorgang DIP no longer returns (`fetch_vorgaenge` writes an all-None record for it), so a vanished Vorgang keeps its cached titel, abstract, vorgangstyp and aktualisiert, and an abstract DIP withdrew stays; decide whether a missing id should be dropped or marked. The merge also keeps keys an older cache shape had and the current `vorgang_cache_record` no longer writes (limit to the fresh keys). `ensure_private_dir` tightens a deliberately shared 0750 private directory to 0700 without a message (print one line). `export_distribution_data` and `_export_lock` both run the `ensure_private_dir` pair (drop the one in `_export_lock`).

**Why:** These are latent. No figure moves.

**Effort:** S
**Priority:** P3
**Depends on:** None

### Split the dataset from the site: the site builds from a release alone

**What:** Separate the two halves of the project in the code. On one side: acquisition, the store and the export (the dataset). On the other: the renderers, which read only a store or release. Today `scripts/build_site.py` (15.2k lines, 2026-11-14) holds both, and the renderers do not read from the store. Checked 2026-09-30:
- **Read from in-memory report JSON (`entries`):** the Dossiers (`protocols/*.html`), `puls.html` and the bills pages. The votes archive reads the store since A4 slice 1 (v0.32.0.0, `votes_archive_rows`).
- **Read from the store:** only `abgeordnete/*`, `fakt/*` (plus `entries` for completeness) and `database.html`.
- **In the JSON but not the store:** AI summaries and their receipts; acquisition states; validation warnings; per-TOP `xml_drucksachen`, `xml_speakers`, `api.positions` and `api.linked_drucksachen` (the store keeps a subset); raw vote payloads; the DIP API dumps shown in the dev view.
- **The store can't be rebuilt from the JSON alone:** it carries the MP roster over from the previous store.

The real work is therefore to move into the store everything the site shows, then point each renderer at the store. The file split follows from that.

Done when an offline build from a downloaded release SQLite, with no report JSON present, produces the same site as today's build. Dev-view API dumps are exempt.

**Why:** PRODUCT.md principle 6 (one figure, one computation). Today a figure on a Dossier or puls.html comes from the JSON while the release's figure comes from the store, so the two can drift. It also lets the dataset be released on its own schedule, and makes a second site (if one ever happens) a second renderer over the same release.

**Context:** Do it in slices, one page type at a time, behind a comparison test (old output vs. new output). The votes archive is the easiest first slice, because the `votes`, `vote_fractions` and `vote_members` tables already exist. Overlaps with `protocol_acquisition` (Daten), which moves acquisition states into the store.

**Update 2026-10-03 (architecture review):** the Daten export is one slice of this split. It is about 1,600 lines inside `build_site.py`: export machinery, recipe SQL, and the Daten page HTML and styles. `_run_export` takes 16 keyword arguments, and `export_distribution_data` takes `mp_lookup` and `readiness` from page building. Move it into its own module, `export(store, out_dir) -> manifest`, after "One module that counts Reden and Beiträge" and "One Persons module over the person registry" land. Recipes should call those modules, and nothing in the export should read a render artifact. Moving it earlier would only relocate the code.

**Effort:** L
**Priority:** P2
**Depends on:** None; best started before the Analysen pages, so new pages are store-first from the start

### Vote-member occurrence bindings: cost and use

**What:** `persist_vote` binds every roll-call vote member to a durable occurrence (`vote-member` key), about 154k `person_bindings` rows on top of the 35k speech bindings, each through the full `registry.bind` path. Measure and reduce repeat-bind cost while preserving every occurrence binding: B.2 now uses those keys to link dossier member rows to their Personenseite. Page eligibility still comes from MdB status or speaking contributions. Done 2026-10-16 (handoff 07), every binding row kept: `collect_abgeordnete` puts each binding of a page person into the link lookup (the dossier member rows) and the table is exported, so no row could go. A vote upserts each party once instead of once per member, and a repeat bind reuses the record row it already read and skips the binding write when the binding is unchanged: 12.1 SQL statements per vote member become 8.1 on a repeat replay (10.1 to 8.1 on a fresh build); `persist_vote` takes 55-57 s instead of 79-87 s on a repeat replay of the 284-protocol reference cache (75 to 68 s on one fresh build each), and the store's content is unchanged (equal digests in every table, fresh and repeat). Rejected: a per-build memo of `_fold` for repeated vote-member evidence, worth at most about 6 s (40 µs per bind), because it needs per-connection state that `sqlite3.Connection` cannot hold by weak reference and invalidation around reconcile and merge.

**Why:** Roughly 5x the bind work of speeches on a full replay, and the rows are exported in a public table.

**Context:** Deferred from the A.2 review (2026-10-01). The third A.2 ship round already made a repeat bind cheaper (one statement for the touched mark, no rewrite of an unchanged record) and computes the facts once per rebuild.

**Effort:** M
**Priority:** P3
**Depends on:** None

### Reviewed reassignment of a source record

**What:** Redesign the two corrections that place a source record on another person, occurrence `assignments` and `splits`, which `person_corrections.json` refuses since 2026-10-02. A placed record should be keyed by occurrence and owner (not by the printed speaker's identity, so a roster occurrence seen as `dip:` and as `aw:` lands on one record), contribute only its speeches and votes to the owner's page (never name, party, biography, `is_mdb` or profile), and leave the owner's partition and name guesses untouched (a partition record plus a reviewed record on one person is one owner, not two partitions). A split must refuse a `new_person_id` that is already issued to another person.

**Why:** Seven consecutive review passes of the first design reproduced criticals here: a placed record heading or filling the owner's page, an assignment on the Föhr person splitting its roster record into a second page, a `mps.dip_person_id` UNIQUE abort, a split silently absorbing records into an unrelated person. No shipped correction used either feature, so they were cut instead of patched again.

**Context:** Cut in the third A.2 ship round (decision 2026-10-02). The removed code and its tests are in commit history before the cut (`person_registry.bind`/`reconcile`, `ASSIGNMENT_PREFIX`, `_block_profile`, tests `test_an_owner_page_is_headed_by_its_own_record_not_the_assigned_one` and the split/assignment cases). Start with the invariants: a randomized check that adds assignments and splits must keep incremental == fresh, a fixed point, and owner pages built only from the owner's own records.

**Effort:** L
**Priority:** P2
**Depends on:** A real correction that needs it (none today)

### A.2 registry follow-ups from the third review pass

**What:** Findings of the third A.2 ship review that need a design decision and were not patched (2026-10-02): (1) done 2026-10-02: a stale roster record joins a live speaker as a partner only (`person_registry._stale_roster_partners`); (2) done v0.17.1.0 (2026-10-09): evidence is folded order-independently (`person_registry._fold`): the set of (name, party) pairs and of Redner-IDs per record, a separate deterministic representative for the biography; a record in two qualifying name+party buckets joins neither (see docs/stable-ids.md); (3) done 2026-10-16 (handoff 06): the coverage gaps left after the third ship round's generated tests, each an extension of an existing test: `_guess_merges` partitions from live rows only; the offline CLI with all four registry tables dropped; the `-journal`/`-wal`/`-shm` sidecar sweep and `glob.escape`; the `--repersist` DatabaseRebuildError branch (exit 1, hint); `compare_store_values._zusammenfuehrung` totals; the manifest `stable_keys` exact value; (4) done 2026-10-16 (handoff 08) for `occurrence`: it is required in `bind`/`upsert_mp`, and liveness is the build's touched set alone; the vacated flag stays, because the stale-roster-partner rule needs it (third ship round (5)). (5) the durable home person of a new record is allocated from its first persisted occurrence's own Redner-ID (`bind`, `allocate(conn, preferred)`), so a record holding several Redner-IDs gets a home that depends on persist order; found 2026-10-04 by the ship Red Team: build 1 persists the aw:5 record's occurrences a (Redner-ID 1) and b (Redner-ID 2) as [a,b] or [b,a]; build 2 moves b to Redner-ID 9 and adds an unrelated record with Redner-ID 2, which is pooled into the aw:5 person only for [b,a]. Reference cache: 0 records with more than one Redner-ID, so unreached there. Fix options: key the home on the record's identity (`stable_key('person','record',identity)`), or defer the xml/dip-preferred choice to `reconcile`, where `min(xml_redner_ids)` is known; either changes issued person keys and needs its own continuity decision and a two-build test. (6) findings of the ship review of 2026-10-04..09 that were accepted as follow-ups (none is a persist-order bug): the pass-1 durable union on a shared Redner-ID ignores abgeordnetenwatch conflicts (`match_rows`, pass 1; it is the same at the base for single ids and only newly reachable for records holding several Redner-IDs); pass 3 ignores a conflicting name-found aw profile because it blanks the anchor's profile bucket; a second `dip_person_id` on one record is resolved by string order (`_fold`; contradicting trusted aw ids give no trust since 2026-10-14); "Unbekannt" is a name key and can win the shown party over a lowercase party such as "fraktionslos"; `reconcile(full_build=True)` silently matches nothing when the touched table is missing (done 2026-10-16: a connection without a build is refused); `_touched` treats every `sqlite3.OperationalError` as "untouched" (done 2026-10-15: only the missing temp table); a preserved roster row counts as roster authority for biography values that once came from a cached dossier; a stale roster record with two normalised name+party keys never rejoins its speaker; removing a partition correction is refused, done 2026-10-12 (third ship round (1)); roll-call members keyed `name-party:{name}|{party}` collapse two same-name members of one Fraktion in a vote; a wrong multi-Redner-ID merge never heals because `_hard_id_conflict` ignores aw ids; `bind` is about 60 µs slower per call (fold, one more `_touched` lookup), roughly 12 s per full rebuild, which a short-circuit for evidence already contained in the record would remove; tests: no case for two roster occurrences with different biography values (the `roster_bio` smallest-value rule), no seeded property test for `_fold`, the nine biography field names are spelled in three places, `tests/test_registry_evidence.py` takes about 15 s. Measured on the merged tree (2026-10-09, `docs/a2-validation.md`): 23 roll-call records of party-switching MdBs that `main` attached to their person stay separate, because their Bundestag biography links of two legislative periods (same member number, `biografien/` and `biografien20/`) now share a name+party bucket and trigger the profile-conflict rule; comparing roll-call profile links by member number in pass 3 would attach 619 more roll-call records (2,460 persons) and needs a decision on `main`'s matching design. From the final review pass (also none a persist-order bug): pass 2 vetoes a record in two qualifying name+party buckets but not one that also sits in a bucket with three or more records (it joins the clean bucket; pass 3 vetoes the same shape for roll-call records); pass 3 is all-or-none per anchor, so one conflicting namesake voter in one party bucket of a party-switching anchor also keeps the clean voter of the other bucket split (conservative); a record's `record_id`, `identity_key` and `mps.id` come from the first persisted occurrence (a sampled person `dip:X` against a roster upsert `aw:N` of the same DIP person), so a carried-forward store and a fresh build differ in those ids though groupings and pages agree; `_pair_rank` lets name features (title, length) decide the shown party; `mps.xml_redner_id` holds only the smallest Redner-ID, so `mp_keys` over live `mps` rows never emits the second `xml:` key; the baseline of a record created in the same build is NULL, so `bind` compares against already folded evidence in the rare case that one occurrence id is persisted twice with conflicting hard ids; tests: no case for a party-switching anchor with a voter printed under both of its parties, the five `sorted(...)` calls in pass 3 are for stable iteration only.

**Why:** (1) and (2) change which pages exist or how records group in rare, specific situations; (3) and (4) are hygiene and guards that no test pins.

**Context:** Deferred from the third A.2 ship round by the three-fix-cycle cap; the coverage gate was resolved as "list the gaps" (generation allowance spent).

**Effort:** M
**Priority:** P2
**Depends on:** None

### A.2 second-round review leftovers

**What:** Findings of the second A.2 ship round that were deferred by decision (2026-10-01): (1) done 2026-10-16: r1 and r3 pick each person's row once (`REPRESENTATIVE_SQL`: roster, then speaker, then `identity_key`), and `collect_abgeordnete` orders a person's rows the same way, so the label is the Personenseite's; r1 0.26 s to 0.15 s, r3 stays at 0.12 s because its cost is the vote aggregation (the 1.61 s below did not reproduce on SQLite 3.52, and no available store has roster rows); rows and figures are unchanged, 496 r1 labels lose a DIP ", MdB, ..." title or a roll-call "surname, given name", 16 r1 parties move to the speaker row's, all 16 to an older one (Robert Farle fraktionslos to AfD, Klaus Ernst Gruppe BSW to Die Linke), 25 r3 labels change, one page heading ("Özoguz, Aydan" to "Aydan Özoguz"); open: the speaker record's party is the registry's smallest pair, not its newest (`_representative_pair` has no chronology), so the Personenseite and now r1 show those 16 persons under a former party while their DIP row names the current one; was: the r1/r3 Daten recipes choose each person's representative record with a correlated subquery (`JOIN mps m ON m.id = (SELECT m2.id ... ORDER BY m2.is_mdb DESC, m2.id LIMIT 1)`), about 15x slower than a plain join (r3 1.61 s against 0.11 s on the reference store), run at every export and again in `compare_store_values`; precompute a representative column in `mp_canonical` and join on it (the `m2.id` tie-break is now a hash, so choose by a content key); (2) done 2026-10-16: `_content_digests` sums per-row sha256 values modulo 2**256 with the column names and row count, in storage order; 28 s to 16-17 s per repeat replay (two digests); was: `_content_digests` orders every table by its text primary key, about 3 s more per store and 6-7 s per rebuild than rowid order; fold per-row hashes with a commutative sum instead; (3) advisory simplifications: drop `AbgeordneteComponent.after_persist` and call `collect_abgeordnete` directly, build the `collect_abgeordnete` lookup in one pass, replace the `ensure_canonical` temp copy by a view over `mps(id, person_id)`, drop the `mp_canonical` table if it is not a published contract, one `has_page` predicate instead of three, done 2026-10-15: one `valid_person_key` helper for the key checks; (4) done 2026-10-15: `write_abgeordnete_pages` re-checks every page key, removes whatever sits at the target and creates the file with `O_EXCL|O_NOFOLLOW`, so it never writes through a symlink; (5) a person whose only occurrence moved to another identity loses its page without a redirect (decided: accepted, see docs/stable-ids.md).

**Why:** None changes a published figure; (1) and (2) cost seconds per build, (3) to (5) are readability and defence in depth.

**Context:** The user deferred these to keep the final review on code with mutation-checked tests.

**Effort:** M
**Priority:** P3
**Depends on:** None

### A.2 review leftovers

**What:** Small cleanups the A.2 review found and nobody asked for yet: `person_registry.mp_keys` and `_mp_external_ids` repeat the same three-way id extraction; `_load_corrections` uses an `lru_cache` for one file (kept 2026-10-16: keyed by path, one read per build process, so dropping it would not make reloads more deterministic); `rebuild_database_from_entries` forwards every argument to `_rebuild_database_from_entries` only to take the lock and translate errors (left to "The store owns its schema and its rebuild"); the `built = {"votes"} if ... else set()` expression exists in three places (done 2026-10-16: `facts.built_sources`); the offline path reaches `collect_abgeordnete` through the mp-pages component's `after_persist` while the online path calls it directly (left to "Delete the feature-selection axis"); `tests/test_facts.py` goldens that depend on sha256-ordered ids (done 2026-10-16: the two that changed under a salted `stable_key`, the aktivste-abgeordnete full tie and its receipt order, read the expected order from the stored ids; open: that order is itself a content hash, D25A's "lowest mps.id" tie and the ascending speech-id receipts, not a source order); `person_registry.merge` and `reconcile` write into the `mps` table whose schema lives in `persist_store`.

**Why:** Less to read, fewer places to drift.

**Context:** Deferred from the A.2 review (2026-10-01); none changes behaviour.

**Effort:** S
**Priority:** P4
**Depends on:** None

### One module that counts Reden and Beiträge

**What:** Give the counting of Reden one module. It should own which XML records count as a Rede and which are Beiträge (ADR 0001, ADR 0002), with attribution to Zusammenschluss, Sprechrolle and Person. It returns counted rows or aggregates per period and grouping. Today `derive.py` owns attribution but nobody owns counting. Five places count on their own:
- `render_html.item_stats` and `week_stats` use the parser's `xml_speech_count` (falling back to `len(speakers)`).
- `build_site` counts in three spots: the bills tally in `collect_bill_pages`, `speech_count` in `collect_abgeordnete`, and Daten recipes r1, r2 and r5.
- `facts.py` has six speech queries.
- `compare_store_values.py`.

The "corrected speaker, `rede_id`, `occurrence_id` of a Rede" recipe is copied in render, build and `persist_report`. Done when every page, Kennzahl and recipe reads Reden through this module, and no other module decides what a Rede is.

**Why:** Puls counts from the report JSON (`xml_speech_count`) and Fakten count the rows `persist_report` inserted from `xml_speakers`, so a published Puls figure and a Fakt can disagree. The next change to what counts as a Rede (Zwischenfrage credit, Zu Protokoll gegebene Reden, roadmap A1) has to be made in five places.

**Context:** Found by the architecture review of 2026-10-03 (origin/main 2801f1c). This is the read path that "Split the dataset from the site: the site builds from a release alone" needs: once renderers read the store, they should read Reden through this module rather than writing new SQL. Recipe r2 hard-codes the Sprechrolle labels and the Zusammenschluss COALESCE instead of using `derive.SPRECHROLLE_LABELS` and `ZUSAMMENSCHLUSS_SQL`, and `compare_store_values._redeanteil_group_sql` is a third copy. Tests can then seed store rows and assert counts through one interface, instead of building a report, a store and a page.

**Effort:** L
**Priority:** P2
**Depends on:** Best done with or right after the A1 PRs still open, so the counting rule moves once

### Typed completeness gaps instead of reason strings

**What:** Make a Sitzung's acquisition gaps a typed value with an enum reason and structured detail (scan pages used, date), owned by `publication_state.py`. Today the reasons pass through these steps:
- `validate_dip_protocol` creates them as `failure_reasons` and `roll_call_scan_end`.
- `build_site.annotate_report_acquisition` rewrites them.
- `facts.completeness_from_reports` flattens them into display text ("votes partial (source_stale)", "scan_budget_exhausted after N pages").
- `build_site._structural_gap` parses that text back with `text.index("(")` and `_BUDGET_PAGES_RE` to decide whether `--backfill-incomplete` rescans a Sitzung.
- `build_publication_manifest` and `features/votes.py` read the raw dicts again.

Done when the backfill decision, the Completeness basis and the manifest consume the typed gap, and text is produced only for display.

**Why:** Rewording a reason in `facts.py` silently changes which Sitzungen the backfill takes. `publication_state.AcquisitionState` is already typed, but these paths bypass it. The default vote scan budget (`30`) is repeated in `main()` and in the backfill path.

**Context:** Found by the architecture review of 2026-10-03. Overlaps "Persist per-sitting acquisition state in the store (`protocol_acquisition`)". The typed gap is the vocabulary that table would store, so do this first. Several items in "Harden the vote acquisition and catalog completeness paths" ((1), (11), (15)) touch the same code.

**Effort:** M
**Priority:** P2
**Depends on:** None

### One Persons module over the person registry

**What:** Put `person_registry.py` behind one interface that the rest of the code uses for Namensabgleich, Zusammenführung, Personenseite eligibility, page links and the mp-to-Person map. Registry tables become private to it. Today this logic is spread out:
- **Personenkennung keys** (`aw:`, `xml:`, `dip:`) and the trusted-aw rule are built in `persist_store.mp_identity`, `person_registry.mp_keys`/`_mp_external_ids`, `render_html.mp_page_href` and `build_site.speaker_identity`.
- **The mp-to-Person map** is built three times: `facts.ensure_canonical` (a TEMP table), `_run_export`'s `mp_canonical`, and `collect_abgeordnete`.
- **`collect_abgeordnete`** (about 225 lines in the build file) queries `person_records`, `person_bindings` and `person_aliases` directly and parses `evidence_json`.
- **The `mp_lookup` dict** mixes four key namespaces and is threaded through about 50 build call sites.

**Why:** The data export's `mp_canonical.has_page` comes from `mp_lookup`, an HTML link map, so the dataset depends on what the renderer produced. Identity bugs (see the Abgeordnete merge-gap history) have to be fixed in every copy.

**Context:** Found by the architecture review of 2026-10-03. It subsumes the identity items already deferred: "A.2 review leftovers" (`mp_keys`/`_mp_external_ids` duplication, `merge`/`reconcile` writing into `mps`) and "A.2 second-round review leftovers" (3) (one `has_page` predicate instead of three, the `ensure_canonical` temp copy, dropping `mp_canonical` unless it is a published contract). Close those parts there when this lands.

**Effort:** M
**Priority:** P2
**Depends on:** None

### The store owns its schema and its rebuild

**What:** Make `persist_store.py` the one module that owns the SQLite store, with a small interface: open, rebuild from entries, persist a report. Today:
- **Table definitions live in four modules:** `persist.initialize` and its migrations, `person_registry.initialize`, `facts.py`, and the export tables in `build_site._run_export`.
- **The rebuild lifecycle lives in the build file:** `rebuild_database_from_entries` stages the store, copies the registry, restores the roster through about 25 keyword arguments to `upsert_mp`, reconciles, computes facts, validates and swaps. `repersist_cached_reports` and `ingest_mdb_roster` are there too.
- **The facts engine runs from three call sites:** the rebuild, `run_facts_engine`, and the fallback in `run_data_pipeline`.
- **Test fixtures are a third writer:** `tests/_facts_fixture.seed_weeks` and `tests/_daten_fixture.seed_store` write rows through `upsert_*` and have to follow every schema change.

**Why:** A schema change touches four files plus the fixtures. Store tests sit in `test_build_site.py` only because the rebuild lives there.

**Context:** Found by the architecture review of 2026-10-03. Candidates for the same pass: the "`persist_votes` is dead" note in "Stale derived data after `--offline --repersist`", and `rebuild_database_from_entries` forwarding to `_rebuild_database_from_entries` ("A.2 review leftovers"). This is the foundation for the Reden and Persons modules above, and for "Split the dataset from the site". Fixtures should then build stores through `persist(report)`, the path production uses.

**Effort:** L
**Priority:** P3
**Depends on:** None

### Delete the feature-selection axis

**What:** `features.publication_selection()` always returns every component, and `render_site`, `write_report_and_page` and `render_html` overwrite their `features` argument with it. Even so, `features: Selection` is threaded through about 28 build signatures and 2 render signatures, and `if "bills" in features` guards are always true. Remove all of it:
- the Selection parameter;
- `features/loader.py`;
- the pass-through adapters `features/bills.py`, `features/facts.py` and `features/abgeordnete.py`, which call back into build functions through an untyped `ctx` dict;
- the deprecated `--features`, `--enable`, `--disable` and `--list-features` flags with `resolve_from_args` and `warn_deprecated_feature_configuration`.

`render_site` calls its page builders directly. `votes`, `summaries` and `aw_profiles` do real work and stay as plain modules without `ctx`. (A4 slice 1, 2026-11-03, did the votes archive part: `VotesComponent.write_pages` and the `collect_votes_archive`/`write_votes_archive_page` ctx callables are gone, and `render_site` calls `write_votes_archive_page(votes_archive_rows(database_path))`.)

**Why:** It is a seam with only one adapter: nothing varies across it, and every signature pays for it. CLAUDE.md's pre-release rule says to drop compatibility shims rather than carry them.

**Context:** Found by the architecture review of 2026-10-03. ("Global header nav links to a page a build didn't write when its feature is off" is already closed as moot, see Completed.) Several `render_*` functions in `build_site.py` still take a `features` parameter they no longer pass to `render_global_header` (some still use it for `page_head`/`page_scripts`); remove it with this item. Also check the `AbgeordneteComponent.after_persist` path that "A.2 second-round review leftovers" (3) proposes to drop.

**Effort:** S
**Priority:** P3
**Depends on:** None

### A build pipeline module behind `main()`

**What:** Replace the ~680-line `main()` in `build_site.py` with `build(config, source, clock) -> BuildResult` (pages written, manifest, gaps). DIP access goes behind a source seam with two adapters: HTTP for online builds, and cached reports for `--offline` and tests. Today:
- The offline and online branches repeat the same tail: `run_data_pipeline` returns a 5-tuple that is unpacked into `render_site`'s roughly 20 keyword arguments, in both branches.
- `write_report_and_page` takes 21 parameters, builds a fake `argparse.Namespace` for `dip.build_report`, and returns XML through an out-parameter dict.
- `getattr(args, ...)` appears about 40 times.
- `resolve_today` is called five times while other clocks bypass it, including some in `facts.py`.

**Why:** Orchestration can only be tested by patching module globals: `test_build_site.py` has about 158 `patch()` calls (2026-11-14). "Some date checks use the wall clock, not `--today`" (item (11) of "Harden the vote acquisition…") is a symptom.

**Context:** Found by the architecture review of 2026-10-03. Easier after "The store owns its schema and its rebuild" and "Delete the feature-selection axis", which remove most of the parameters threaded through `main()`. `validate_dip_protocol.py` (2.6k lines, imported as `dip`: HTTP client, XML parser, roll-call scraping, three LLM providers, report assembly) is the natural home for the source adapter. `enrich_with_llm_summaries` taking the CLI namespace and the `global _namenslisten_entries` cache should go in the same pass.

**Effort:** L
**Priority:** P3
**Depends on:** Best after the store and feature-axis items above

### The pre-gate's `literals` check reads every Wahlperiode 18 as export format 18

**What:** gstack-pregate's `literals` check (installed gstack 1.99.2, `lib/pregate/checks/literals.ts`) searches every test file that names a changed constant or its module for the constant's old value. For a two-digit value it needs no other context, so a format or schema bump flags every Wahlperiode, Drucksache (`18/84`), date and item number holding that value. On the 18 → 19 / 12 → 13 bump (vote PR A, v0.44.0.0) that was about 420 lines in about 40 test files that import `build_site` or `persist_store`. It reports one line per file per run, has no config switch, and `gstack-ship-release finish` and the push re-run it. PR A sorted the hits by hand: the real format literals (`tests/test_release_changes.py`'s current manifest) now use `EXPORT_FORMAT`; value cards meaning schema 12 carry `# pregate-literal:` markers; the rest is noise, and the PR was pushed and opened by hand outside `finish`. Vote PR B (schema 13 → 14, format 19 → 20) hits the same, worse with every WP 19 line. Fix upstream (require the constant's name or a version-like key such as `export_format`/`schema` on the line for short numeric values), or add a repo-level allowlist to `.gstack/pregate.json` if gstack offers one.

**Why:** Without it every schema or format bump either fails the pre-gate or needs hundreds of marker comments, so a real stale literal is lost in the noise.

**Effort:** S (upstream heuristic)
**Priority:** P2
**Depends on:** gstack upstream

### Read a Tagesordnungspunkt's turns once

**What:** Give "who speaks in a `<rede>`" one module. It reads each Tagesordnungspunkt once into a sequence of turns that nothing edits afterwards. Each turn's speaker is resolved once: Sitzungsleitung, the Rede's owner, another MdB, someone speaking for the Bundesregierung, or unplaced. Each turn also carries its marker ordinal, label tail, paragraphs, and the Rede or split part it belongs to. Reviewed kinds, the Fraktionsrede role strip and roleless chairs become facts on that sequence instead of tree edits. Today (main ccb0aa0, v0.44.0.0):
- Eight walks over a `<rede>` keep their own chair, marker and continuation state: `speech_kinds.py` 361–371, 497–507, 643–680; `validate_dip_protocol.py` 917–931, 1067–1100, 1179–1355, 1776–1784, 2332–2348.
- "Is this marker the Sitzungsleitung" exists in four forms: a raw role regex (`validate_dip_protocol.py` 1039–1042), a name-stripped test through `derive` (`speech_kinds.py` 244–254), a raw `rolle_lang` Vizepräsident test (`validate_dip_protocol.py` 968–988) and a name match against `<name>` chairs (902–935). `derive.py` 408–420 repeats the test on the report.
- The passes talk to each other by editing the tree: `sitzungsleitung="1"` (934), `reviewed_kind` (964), a removed `<rolle>` (988), `top_source` (1027) and inserted split `<rede>`s (1091–1097). So the pass order in `parse_protocol_xml` (1677–1718) is an unwritten invariant, and `parse_vote_recommendations` (2042) reads the edited tree.

**Why:** The open WP 18/19 work is mostly "who is speaking" cases: "WP 18/19: nested Erwiderung, Erklärung and Geschäftsordnung turns", "20/11: the chair's handover exchange…", the `<name>` speakers in "ADR 0004 follow-ups". Each case has to be taught to every walk, and each walk has its own idea of the chair. Tests reach a rule only through a whole sitting's XML. Six test files write their own XML builders: `test_a3_rule5.py`, `test_a3_round2.py`, `test_presidium_kinds.py`, `test_rede_reconciliation.py`, `test_withholding.py` and `test_rede_text.py`.

**Context:** Found by the architecture review of 2026-11-15 (main 0e6def4). In-process, so no adapter is needed. Chair recognition is then tested once, rule tests feed in turns, and the six builders become one. "Decide each nested turn in one place" takes this sequence as its input. Judged fine and left alone: `reconcile_reden`/`raw_rede_inventory`, `fragestunde_turns`, the annex tables in `written_contributions`, `adopt_reden_outside_tops`. A replay of the reference store must move no figure.

**Effort:** L
**Priority:** P2
**Depends on:** None; best before the next WP 18/19 rule round

### Decide each nested turn in one place

**What:** One module takes one Rede's turns (from "Read a Tagesordnungspunkt's turns once") plus its neighbours' labels. It returns exactly one treatment per turn, with its evidence: a Beitrag Kind, procedural, merged into a named Rede, or withheld with a reason code. `parse_protocol_xml` only stores the result. Today:
- Evidence travels from `speech_segments` (`validate_dip_protocol.py` 1193–1383) as an untyped dict of about 14 keys. Pass 1 decides procedural or merged and sets `unsupported_reply` (1800–1850). Pass 2 combines about nine flags into a Zwischenfrage, a Befragung kind or a `LocatedRefusal` (1918–1935).
- The 20/113 and 20/191 Kurzintervention exceptions are coded twice, with the same regexes: `speech_kinds.py` 511–520 and `validate_dip_protocol.py` 1819–1847. If the two copies drift, the Rede is withheld through `unsupported_reply` without a message.
- Located refusals are stored in one pass (1758, 1764, 1854) and raised in the other (1924, 1933). Nothing lists the refusal sites, so `tests/test_withholding.py` 82–87 counts `reason="…"` strings in the source file.
- `speech_text_and_paragraphs` (1387) is a one-line wrapper over `speech_segments(rede)[0]` with no production caller. Its 8 tests in `test_rede_text.py` check raw own text that pass 1 later blanks or extends (1858, 1864–1868).

**Why:** Each queued rule has to be written into `speech_segments`, pass 1 and pass 2, and an exchange-shaped rule into `classify_reden` as well. This is the code with the most churn since October.

**Context:** Found by the architecture review of 2026-11-15. Each rule then becomes a turns-in, treatment-out test, and the source-grep test becomes an assertion on reason codes. When `speech_text_and_paragraphs` goes, repoint "Zwischenrufe: parse `<kommentar>` and count reactions per Fraktion" to `speech_segments`; it cites the wrapper as the place where `<kommentar>` leaves the Rede text.

**Effort:** L
**Priority:** P2
**Depends on:** "Read a Tagesordnungspunkt's turns once"

### One module for the link between a namentliche Abstimmung and its Tagesordnungspunkt

**What:** The link rule itself is now one module (`scripts/vote_links.py`, PR B, see Status). What is left is the fetch side, which still sits inline in `enrich_with_api` (`validate_dip_protocol.py` 4112–4478):
- The candidate scan (`fetch_roll_call_vote_candidates`, called at 4143) and the detail fetch (`fetch_roll_call_vote_detail`, called at 4297) stay inside it, so link tests keep their patches. Move the fetching behind one local-substitutable seam, so a link test is plain data.
- `find_roll_call_xlsx_url` (3107) has no production caller; only `tests/test_roll_call_scraping.py` calls it. Keep it only if "Take namentliche Abstimmungen from the official XLSX instead of the chart markup" will use it, else delete it with its tests.

**Why:** The rule has no interface, so the tested helper is not the rule that ships, and the P1 "Check that vote links are right" cited the helper until 2026-11-15. Checking one link takes a DIP FakeClient, a parsed agenda, patches of `fetch_html`, `fetch_roll_call_vote_detail`, `fetch_roll_call_vote_candidates` and `overlaps`, and a reset of a module global (`tests/test_vote_acquisition.py` 155, 16 patches).

**Context:** Found by the architecture review of 2026-11-15. In-process; the fetcher is local-substitutable. Link tests become plain data: Tagesordnungspunkte plus candidates give links. With each link's reason returned, the N10 review can sample by reason. The scan-state vocabulary stays with "Typed completeness gaps instead of reason strings".

**Effort:** S
**Priority:** P2
**Depends on:** None; best before or with "Check that vote links are right"

**Status (2026-11-15):** PR B (`claude/vote-link-attribution`) delivers the module: `scripts/vote_links.py` takes the Tagesordnungspunkte and the votes and returns each link with its reason (`agenda_item_votes.basis`); `enrich_with_api`, the replay and the carry-forward call it, and `match_roll_call_votes` with its test is gone. Still open here: the candidate scan and detail fetch stay inside `enrich_with_api`, so its tests keep their patches; the decision on `find_roll_call_xlsx_url`.

### One link scheme for pages and anchors

**What:** One module knows where each page lives (Dossier, Abstimmung, Personenseite, Gesetzesvorhaben), which id each anchor carries (Tagesordnungspunkt, Rede, Beitrag, Abstimmung), and the href from any page depth. Pages emit ids and links through it. Whether a Person has a Personenseite stays with "One Persons module over the person registry". Today five partial helpers each own a piece: `report_paths` (`build_site.py` 1236), `resolve_entity_link` (5233, depth 0 only), `dossier_href` (6869), `speech_anchor` (`render_html.py` 1309) and `vote_anchor_id` (`features/votes.py` 429). Around them:
- The Dossier path is written out by hand at 13 places in `build_site.py` (6159, 6262, 6562, 6648–6649, 7095, 7228, 8011, 9953, 10005, 11159, 11513, 12353), plus `week_radar_feed.py` 93 and `build_demo_site.py` 209.
- `render_html.py` 3287 writes the anchor `id="top-N"`, and eleven places rebuild `#top-N` by hand: render 2286, 2993, 3171; build 6158, 6648, 6649, 7058, 7095, 8100; `week_radar_feed.py` 93, 102.
- Page depth travels as strings: `mp_prefix`/`site_prefix` (`features/votes.py` 154–156) and `"../"` literals.
- `week_radar_feed.py` 12–13 says the dossier link function is passed in, yet line 93 writes the formula out itself.
- `_bill_event_href` (`build_site.py` 8868) checks the site's own hrefs against a regex.

**Why:** Renaming a page or an anchor means editing about 30 places in four modules. No test short of a full build proves that an href lands on an id the page emits: `validate_store_gate.audit_links` is the only check. About 77 test lines pin literal link strings.

**Context:** Found by the architecture review of 2026-11-15. A gap in `docs/plans/render-layer-and-order.md`: its `href()` only checks schemes, and `render/common.py` does not name this. Build it before render-layer step 3, or each per-page move copies the formulas into a new module. A round-trip test ("the href for Tagesordnungspunkt X hits the id the Dossier emits") then runs without a build, and `audit_links` stays as the backstop. In-process.

**Effort:** M
**Priority:** P2
**Depends on:** None; before render-layer step 3

### One request module for every outside source

**What:** One module owns outgoing requests per host: pace and budget, which errors are retried, the cut-off after an outage, timeouts and the request log. DIP, bundestag.de, abgeordnetenwatch, the MdB-Stammdaten and the LLM providers ask it for text, bytes or JSON. Production uses a urllib adapter, tests one fake adapter. Today five `urlopen` paths each have their own policy:
- `ApiClient` (`validate_dip_protocol.py` 273): 2 retries, `DipBreaker`, logged.
- `_fetch_page` (363) for bundestag.de and the dserver: 2 retries, logged, no cut-off of its own. The roll-call outage is a `"monotonic|message"` string under `__outage__` in the page-cache dict (352, 3132–3146), and it guards list pages only. Detail and member pages (3299–3300) have no cut-off. The Namenslisten page (2993–2999) is not memoised on failure, so it is requested again for every vote.
- `abgeordnetenwatch.py` `_request`: retries only on 429 (60 s each), does not retry a connection error but counts it, cuts off after 8 failures (`MAX_CONSECUTIVE_FAILURES`), not logged. `measure_aw_match_share.py` 71 has a second cut-off.
- `stammdaten.py` 320: one attempt, not logged.
- `post_json` (`validate_dip_protocol.py` 603) and `build_site.py` 5200.
- `fetch_html` and `fetch_text` (555, 599) are one-line pass-throughs that exist as patch points.

Tests fake HTTP six ways: the global `urllib.request.urlopen` (`test_abgeordnetenwatch.py` 8 times, `test_stammdaten.py`, `test_measure_aw_match_share.py`), `dip.urllib.request.urlopen`, `dip.fetch_html` (39 patches in 6 files), injected callables (the `sitzungskalender` FakeSource, the `XmlPacer` clock and sleep), and resets of `dip._namenslisten_entries` (3 sites).

**Why:** What "this host stopped answering" means, and whether a request reaches `DIP_REQUEST_LOG`, depends on which module asks. TODOS.md lists the symptoms one source at a time, and each fix lands in one copy: "C1 seat counts: deferred findings" items 1 and 32, "A3 /gstack-ship review: deferred findings (2026-11-01)" adversarial pass (a), "A3 item 1.5 review (2026-11-13): deferred findings" item 1 (its items 5 and 6 were fixed in the abgeordnetenwatch copy on 2026-11-17).

**Context:** Found by the architecture review of 2026-11-15. This is not the source seam in "A build pipeline module behind `main()`", which replays DIP data from cached reports; this one is about requests to every host. Two real adapters, live and fake, justify the seam. A data-level seam for all sources is not justified: each source records a different shape (raw XML and zip, parsed profiles, parsed report JSON), so it would have one adapter. `sitzungskalender` and `XmlPacer` already inject their side effects. Close the symptom items above when this lands.

**Effort:** M
**Priority:** P3
**Depends on:** None

### One reader for a Daten export on disk

**What:** The export module owns its layout in both directions. It opens an exports directory through `datenstand.json`, exposes the generation, its listed files and the SQLite copy, and runs one verification that returns typed problems (missing, extra, size, hash), with a cheap mode for reuse. The release checks (tag, commit, licence) stay in `publish_release.py`. Today three places check a generation against `datenstand.json`, each differently, and a fourth reads the export by its own route:
- `_manifest_reusable` (`build_site.py` 4014) checks sizes and hashes only the small files.
- `validate_store_gate.check_export` (224) hashes every listed file and ignores extra files.
- `publish_release.verify_export` (205) hashes every file and refuses extra or missing ones.
- `compare_store_values._distribution_copy` reads the SQLite copy's name from `datenstand.json` (generation and first file), as the export does.
- "Release pipeline: deferred /ship review findings" item 5 asks for one more check (re-verify staging before the rename).
- The SHA-256 helper is copied at `validate_store_gate.py` 216, `publish_release.py` 68 and `build_site.py` 3904.

**Why:** The store gate passes an export with an extra file that the release then refuses. Each consumer knows the layout, and each verifier's tests build a real export and tamper with it on their own (`test_validate_store_gate.py` 525, `test_publish_release.py` 247–265, `test_daten_export.py` 1635ff).

**Context:** Found by the architecture review of 2026-11-15. This is the reading half of the `export(store, out_dir) -> manifest` module that "Split the dataset from the site" proposes, so build both together. Local-substitutable (a temp directory). The tamper cases are then tested once, and the gate and publish tests keep only their own checks.

**Effort:** M
**Priority:** P2
**Depends on:** None; best with the export move in "Split the dataset from the site"

### The reviewed list applied and checked by its own module

**What:** `reviewed_units.py` decides what `reviewed_units.json` says for a Sitzung's units at both grains (a whole `<rede>` before the split, a withheld unit after it) and raises on a stale entry. It also owns the check that a parse is current under the list, which build and persist call. Today the module only loads, validates and digests the list, and tests inject entries two ways (the global `use()` at 104 and a `reviewed=` parameter):
- Matching sits in the parser, at two grains: whole-`<rede>` entries before the split, each checked against its owner (`validate_dip_protocol.py` 941–965), and withhold entries after it, with a second owner check (1891–1901) and an unmatched check (2028–2033).
- Kind names are string literals in `reviewed_units.py` 36, `derive.py` 325, `speech_kinds.py` 472 and `validate_dip_protocol.py` 1063.
- The currency check is written twice: in `build_site.stale_causes` (2011–2024) for cached reports and in `persist_store.require_current_speech_rules` (111–123) for the store. `persist_report` (1949–1954) still stamps the current digest on a report without one, relying on the speech-rule version to refuse such a report.

**Why:** "ADR 0004 follow-ups" still lists a symptom: a candidate flagged on a 6c split part can never be listed, because presidium entries are matched before the split. Listing a split part under a presidium kind today touches five places. PR B of `docs/plans/withheld-before-t4.md` (v0.42/v0.43) closed three more symptoms, the PR 2 ship review P3s in "Coverage gate before the first data release", one at a time, in the parser, in `stale_causes` and in the demo fixture.

**Context:** Found by the architecture review of 2026-11-15. Since PR B made the currency check sound, what remains is mainly the matching at two grains. Local-substitutable. Owner and currency checks become unit tests without XML, and `use()` can go.

**Effort:** M
**Priority:** P4
**Depends on:** None

### One projection from a parsed Plenarprotokoll to its report

**What:** One function owns the report's XML half: protocol stamps, per-Tagesordnungspunkt fields, sitting-level Beiträge, the validation summary and the DIP mismatch warnings. Pre-release, the parser could emit that shape directly. Today:
- The XML half is put together by hand in `build_report` (`validate_dip_protocol.py` 4560–4588, plus 4203, 4364, 4452), in `reparse_report_xml` (4011–4057) and in `extract_demo_fixture.py` 99–153.
- Four test helpers copy it: `test_withholding.py` 46–52, `test_a1_followups.py` 26–31, `test_wp18_19_pipeline.py` 17–24, `test_reden_outside_tops.py` 25–37.
- The parser's shape and the report's shape differ (3830–3874), and readers decode a unit's category from its id prefix (`check_withhold_one.py` 57–125, `render_html.py` 1887).

**Why:** The copies drift, and each drift has been a separate fix. Reparse skips `xml_drucksache_count` ("Reden outside a TOP: what the ship review left open" item 9). The demo fixture dropped `reviewed_digest` until PR B of `docs/plans/withheld-before-t4.md` added it by hand. `test_withholding.py` now carries it too, but the other three test copies still omit it.

**Context:** Found by the architecture review of 2026-11-15. In-process. "Reparse equals a fresh build's XML half" becomes a test, and the four helpers become one call. This is the write side: "Split the dataset from the site" is the read side, and "Correct a cached report's XML Drucksache references at the source" covers one of its fields.

**Effort:** S
**Priority:** P3
**Depends on:** None

### A Publication domain's page notice from its Presentation state

**What:** `publication_state` maps a Publication domain's facts to the notice a page shows (state, wording, source link), and every page renders that notice. Today each domain dict carries both `acquisition_state` and `presentation_state` (`publication_state.py` 240–241), but only the sources page reads `presentation_state` (`build_site.py` 12394, defaulting to "unavailable"). Three places read `acquisition_state` instead, default it to "complete" and keep their own wording:
- votes `_STATUS_COPY` (`features/votes.py` 439, 553);
- `_mp_domain_notice` (`build_site.py` 9749, called at 9859–9860 and 10058–10059);
- the Dossier's profile notice (`render_html.py` 3340–3348, the same strings as build 9754–9756).

None of them goes through `derive_presentation_state` (`publication_state.py` 96), which folds in the record and rejection counts.

**Why:** CONTEXT.md says a Presentation state is derived and never set directly. Today the meaning of each state and its wording live in four places, and a missing state shows as complete. That is latent: the build always fills the state in (`build_site.py` 2996–3066), so only direct render callers and tests reach the default.

**Context:** Found by the architecture review of 2026-11-15. A gap in `docs/plans/render-layer-and-order.md`: L2 names a `provenance` gap component but not what feeds it. This is the display side; "Typed completeness gaps instead of reason strings" covers the reasons used by backfill and the manifest. The wording per state is then tested on one function. In-process.

**Effort:** S
**Priority:** P3
**Depends on:** None; fits render-layer L2

### One module for a versioned source cache file

**What:** One module for "a versioned cache file": one load policy for a damaged or old file, an atomic save, a fetch time per entry. Each source supplies only its record shape and expiry rule. Today each cache treats a damaged or old file differently:
- `dip_cache.py` 33–42, 88–108: an unreadable file reads as empty and is overwritten, through `write_text_atomic` (a fixed temp name and no fsync; `validate_dip_protocol.py` 4059).
- `politikfelder.py` 224–372 and `antrag_text.py` 617–671: another version is refused, a corrupt file is moved aside, the save fsyncs.
- `abgeordnetenwatch.py` 236–270: an unreadable or other-version file is dropped silently and overwritten on save.
- `sitzungskalender.py` 200–215: warns and keeps the file.
- `stammdaten.py` 395–420: its own mkstemp and sweep.
- The roll-call page cache travels as `getattr(args, "roll_call_page_cache")` (`validate_dip_protocol.py` 4531), and the Namenslisten cache is a module global (2990).
- `measure_aw_match_share.py` 284–302 keeps a second answers file with its own atomic write, because the abgeordnetenwatch cache records no failures, candidate counts or fetch time.

**Why:** Whether a damaged cache is refused, kept or lost depends on which source wrote it. Losing the abgeordnetenwatch cache costs about 43 minutes of requests ("A3 item 1.5 review (2026-11-13): deferred findings" item 1).

**Context:** Found by the architecture review of 2026-11-15. Latent: no figure is wrong today. Local-substitutable (a temp directory); the corrupt-file, version and atomicity tests are written once. `dip_cache`'s expiry and closed-Wahlperiode rule earn their keep and become its shape and expiry. Related: the gate and prefetch robustness item in "A3 /gstack-ship review: deferred findings (2026-11-01)", where a build and `prefetch_dip_bulk` rewrite the same `data/dip-*-cache.json` without the writer lock.

**Effort:** M
**Priority:** P3
**Depends on:** None

### One reading of a printed MdB name for every source

**What:** Parse each source's name format (the roll-call "surname, given name", the Plenarprotokoll `<redner>`, abgeordnetenwatch) into given name, surname and title words in one place. Each consumer still builds its own key from the parts. Today one roll-call name is read three ways:
- `derive.person_name_key` (`derive.py` 1146), for E4 re-filing: drops every word ending in a full stop and anything in parentheses, and ignores word order.
- `person_registry._normalized_mp_name` and `_name_words` (853–905), for Namensabgleich: 15 title words, leading ones only, and 10 particles including Freiherr and Graf.
- `build_site._vote_member_name_parts` (1039–1094), for the abgeordnetenwatch name query at 1171: 3 title words, and 23 particles without Freiherr and Graf.
- `measure_aw_match_share.py` 269 imports the private `_name_words`.

**Why:** A title or role rule change lands in one reading only, for example the role words dropped from `_name_words` only (2026-11-17, "Shared Redner-IDs: what the fix leaves open" item 12): `derive.person_name_key` and `_vote_member_name_parts` keep them.

**Context:** Found by the architecture review of 2026-11-15. Speculative: no disagreement between the readings was found in the data. In-process. Test with one table of real spellings across sources.

**Effort:** S
**Priority:** P4
**Depends on:** None

### Architecture review 2026-11-15: smaller findings

**What:**
1. **Page scripts without a home in the render-layer plan.** In `docs/plans/render-layer-and-order.md`, L2 gives `render/assets/site.js` only the theme toggle, the data age and the filter chips. The other inline `<script>` blocks have no target: `render_html.py` 902, 939, 1128, 1161, 1205, 1231 (the Dossier sidebar among them) and `build_site.py` 5496, 6441, 7173, 8258, 8417, 9654, 11572. About 30 test lines match their source text, and L5 has no row for them. Add them to the plan before the per-page moves.
2. **Table descriptions have two sources.** `DATABASE_TABLE_DESCRIPTIONS` (`build_site.py` 144–180, shown on the Daten page at 5591) and the table meanings in `scripts/data_dictionary.json` (DATA.md) describe the same tables in different words. Q10 moves the schema to DATA.md: when the Daten page's schema section goes, merge the richer prose into the dictionary and delete the dict.
3. **`tests/_votes_fixture.panel_for` copies the panel wiring of `render_html`** (`render_html.py` 3142–3153) and leaves out `vote_passages`, so a fixture panel never shows Antrag passages. Give the page and the fixture one constructor.

**Why:** Found by the architecture review of 2026-11-15. None is a correctness defect.

**Effort:** S each
**Priority:** P3 (1), P4 (2, 3)
**Depends on:** None

### publication-guards review: deferred findings

**What:** Non-correctness findings of the review of `todo/publication-guards` (2026-11-18): (1) `load_existing_detail_entries` skips the vote-shape check for `recorded_exclusions(output_dir)`, but an online run with `--include-document-number N` takes N back while the record still lists it, so a stale report of N loads unchecked and is refused only later by `persist_report`'s `require_vote_shape` (after dossiers and roster are fetched; no figure is wrong). Pass the run's effective exclusion set (record plus `--exclude`, minus `--include`) as the skip set, or keep the check for numbers in `included`. (2) `measure_aw_match_share.py` (~147) calls `load_existing_detail_entries` with a temporary `view` directory that has no `coverage-exclusions.json`, so the skip never applies there and a stale report of an excluded sitting still stops it with a `UsageError` (predates the branch; the cache holds 0 of 246 stale votes). Link the record into the view or run the shape check after `without_recorded_exclusions`. (3) Stale comments: the `# Two paths through this function:` comment of `main` now sits above `open_checked_store` (move the helper above it); the `require_build_store` docstring (`persist_store.py`, ~169) should name `open_checked_store`; the `sqlite_open.open_readonly` docstring still says a read-only connection "needs none of the build store's refusals", which the build store read paths now apply through `open_checked_store`. (4) Tests: the mp-pages and post-rebuild reads through `open_checked_store` have no test of their own (a patched `open_checked_store` asserted called on the online post-rebuild path would pin them). Ship review (2026-11-19), below the blocking floor: (5) the `local-path` URL token runs to whitespace, a quote or `<`/`>`, so a path glued to a URL by `)`, `]`, `}`, `,`, `;`, `|` or a backtick is hidden (`(https://x.de)/Users/…`); stop the token at those and update the docstring's "bracket". (6) A protocol-relative `//host.tld/…` token is exempt, so `//nas.local/Users/x` passes (base passed it too; `file://` stays caught by `file-url`). (7) Now flagged without a host check: a scheme-less address such as `spd.de/home/news` or a site path `href="/kontakt/home/"` in a quoted speech fails publication (0 such lines in the reference output); exempt `/home/` after a dotted host token. (8) JSON-escaped separators (`\/Users\/`, `\u002fUsers`) in a scanned JSON file are not matched (`json.dumps` writes neither). (9) A single-backslash `C:\Users\` in HTML or DATA.md is not matched, only the JSON-escaped form (predates the branch). (10) `splitlines` also splits on `\x0b`, `\x0c`, `\x85` and U+2028/9, so reported line numbers can drift (predates the branch). (11) Item (1) also holds for `--exclude-document-number`: a sitting excluded in the same run but not yet on the record still raises on a stale shape. (12) `recorded_exclusions` is re-read for every stale report inside the loop, and a malformed record replaces the shape error (`main` refuses a malformed record before any load); read it once, lazily. The comment "no caller reads its shape" is loose: the `--backfill-incomplete` scan gets the unfiltered entry (it computes gaps over the filtered catalog and renders nothing). (13) A refusal at the mp-pages and post-rebuild opens is not caught there and would print a traceback; the main pre-check or the rebuild guard refuses first, as for `require_current_schema` before.

**Why:** Review lenses correctness, spec, standards and checklist; none changes a figure or output.

**Effort:** S
**Priority:** P4
**Depends on:** None

### The generated architecture diagram fails the design detector

**What:** The ship review of v0.46.47.0 (2026-11-22) ran the design detector on `docs/architecture.html` because the branch changed one label there. It counts 82 findings that predate the change and come from the diagram generator's own styling: 4 text colours below 4.5:1 contrast (`#64748b` on the dark panels), 65 functional labels between 8 and 10.6 px, and a few others (dark glow, a skipped heading). The diagram is a contributor document, not a page of the site.

**Why:** Anyone reading the diagram in the dark theme strains at its smallest labels; it does not follow DESIGN.md.

**Effort:** S if the generator takes a theme or font-size option, M otherwise
**Priority:** P4
**Depends on:** None

## Completed

One line per finished item, giving the version and PR that shipped it, or the date it closed. When you finish an item, replace its entry with one line here. What changed belongs in CHANGELOG.md and the PR. The full entries up to the 2026-11-02 cleanup are in git history (`git show c932255:TODOS.md`).

- erste-reden counts withheld units known not to be Reden: built 2026-12-06 on branch `claude/erste-reden-would-be-e43100`. `withheld_units.would_be` (schema 19, export format 33; `validate_dip_protocol.WOULD_BE_VALUES`), `erste-reden` version 5 counts a withheld unit as an earlier Rede only as `speech` or `unreviewed`. Replay of 806 sittings: two debut rows return, 19/14 `ID191410700` Friedrich Straetmanns (2018-02-22, 2018-W08; withheld Beitrag 19/12 `ID191202900`) and 19/26 `ID192616100` Volker Münz (2018-04-19, 2018-W16; withheld Beitrag 19/14 `ID191411900`); debut rows 1,566 → 1,568, none lost. No Fakt value moved (0 of 1,944): 2018-W08 and 2018-W16 stay `complete = 0`, value NULL, because 19/14 and 19/25 each hold a withheld Beitrag. The 5 withheld units that still rank first for their person are all `speech`. What it leaves open: "Which withheld units count as withheld Reden outside erste-reden (owner question)", "Store gate: compare each stored `withheld_units.would_be` with the report", and additions to "A withheld unit's nested Reden and Beiträge count nowhere" (Korte's false debut in 2013-W51) and "An erase entry loses the reviewed reading of a withheld unit".
- An erase entry loses the reviewed reading of a withheld unit: done 2026-12-06 on branch `claude/reading-guards-bf9c69`. An `erase` entry may carry `reads_as` on a key that can name a Rede of a TOP; the erased unit takes the withheld-Rede path with that reading whatever its label (owner decision D1), under the guards a withhold entry meets (`validate_dip_protocol.withheld_reading`); `apply_erasures` refuses a reading on a Beitrag's key. No figure moved (0 erase entries).
- `reads_as` can override a reviewed presidium kind: done 2026-12-06 on branch `claude/reading-guards-bf9c69`. `withheld_reading` refuses `reads_as` on a presidium `<rede>` a presidium entry reviewed, as `mark_listed_units` does. The TODO's premise that both entries load from the file was wrong (`_check` keys withhold and presidium entries alike by sitting and unit); it was reachable only through a handed list, and, once erase entries carry `reads_as`, through erase + `ansprache` on one id.
- A unit withheld by the reviewed list keeps the parser's reading (cut rule 4 follow-up): v0.48.8.0 (PR #243), 2026-12-04. A `withhold` entry may state `reads_as` (`reviewed_units.WITHHOLD_READINGS`), which sets the withheld record's `would_be` and `kind` (`validate_dip_protocol.WITHHOLD_READING`); new `would_be` "own_words"; `would_be()` refuses a label kind with no status. All 14 entries carry it. Replay of 806 sittings: 10 records moved (18/158: 7 Zwischenfragen speech → beitrag/zwischenfrage, 2 continuations speech → own_words; 19/25 `ID192507100` speech → beitrag/zwischenfrage), `printed_reden` 18/158 113 → 104 (DIP 99) and 19/25 13 → 12 (DIP 11), the reviewed digest of 18/2, 18/83, 18/158, 19/18 and 19/25; withheld `would_be` 87/12 → 77 speech, 20 beitrag, 2 own_words; no store row, cut, mark or Kind warning moved.
- WP 18: ten Reden zu Protokoll printed without a `<rede>` of their own (source-errors E17, P1): built 2026-11-26 on branch `claude/e17-wp18-texts-8bc435`. Twelve entries of kind `annex_rede` in `scripts/reviewed_units.json`, placed by `mark_annex_texts`; an unlisted structural shape refuses its sitting; speech rule 17. `zu_protokoll` 4,164 → 4,174, Lenkert's and Engelmeier's words leave Thews and Steiniger, Freudenstein's and Böhmer's rows get speaker and text; Reden and Fakten unchanged (`docs/plans/e17-wp18-texts.md`, "Outcome"). What it leaves open: "Bullet points of written Reden printed between two `<rede>`s".
- Roster MdB records that never join their speaker (56 empty duplicate Personenseiten): v0.46.53.0, 2026-11-25. 41 pairs by a name rule with a namesake guard, 15 by reviewed `same_person` entries; empty MdB persons 56 → 0, `docs/plans/roster-duplicates/report.md`. What it leaves open: "Roster duplicates: what the build and its code review leave open".
- Paragraph breaks and WP 18 block quotes (owner decision 4 of 2026-11-23, "ADR 0003 legal questions" question 7): v0.46.50.0, 2026-11-23. Printed paragraphs separated by one line feed in the wording, `<zitat>` read; speech rule 15, export format 25. What it leaves open: "Paragraph breaks and block quotes: what the code review left open".
- Turns DIP types otherwise (owner decisions of 2026-11-23, 1 to 3; "Oral Erklärungen nach § 31: Rede or not?"): v0.46.49.0, 2026-11-23. 514 entries of scripts/reviewed_units.json, Kind `erklaerung`, 24 bare motions `procedural`, the DIP row guard (`docs/plans/beitraege-as-reden.md`). What it leaves open: "Turns DIP types otherwise: what the build of 2026-11-23 leaves open".
- Speakers printed as `<name>` who are not the chair (census finding 8): built 2026-11-22 on branch `claude/name-speakers-build` (ADR 0004 amendment 2026-11-22, source-errors E13). 145 entries of kinds `name_*` in `scripts/reviewed_units.json`, generated from `docs/plans/name-tag-speakers.tsv` by `docs/plans/name-tag-speakers/make_entries.py`; speech rule 11, export format 22. Replayed on a copy of the 806-sitting store: Reden 61,555 → 61,637 (WP 18 +80, +73,265 words; WP 19 +2), Beiträge 45,928 → 45,991, withheld Reden 102 → 100, fact values moved in 330 of 1,944 (period, metric) pairs, publishable weeks 211 → 213.
- Comparison and joinable ids in DATA.md (decision N4): v0.46.34.0, 2026-11-20. `docs/data-methods.md` gains "Vergleich mit anderen Datensätzen und Verknüpfung": the table for this dataset, CPP-BT, GermaParl, ParlLawSpeech and BTVote with its sources and date, the join rules for `rede_id` and `xml_redner_id`, what CPP-BT lists and we do not (2,092 of 2,311 ids are § 31 declarations), and the no-affiliation sentence. No stored figure moved. Follow-ups: "Vergleich section in DATA.md: what it leaves open".
- Audit the or-0 baseline, store-writing counts (partly): v0.46.32.0, 2026-11-20. `persist_speeches`, `persist_contributions` and `persist_withheld` look up `paragraph_count`, `char_count`, `word_count` and `nested_word_count` directly and refuse a missing or None one; the `or_zero` baseline goes from 78 to 70 entries. No figure moved: replay of 801 sittings on the merged tree (main 03ac4db against the branch), speeches 61,284, contributions 45,389, withheld_units 102, withheld_turns 170, every count column equal by id, 0 of 1,944 fact values moved; the rest of the entry stays open.
- Parser Inhaltsverzeichnis and rede-id guards (Rede reconciliation items 6, 9; Inhaltsverzeichnis block items 1 to 4): v0.46.30.0, 2026-11-20. A source `<rede>` id with ":" and a Rede listed at two pages refuse; adopted runs compare by label, ignore untitled blocks and no longer scan cubically; the pre-gate maps two more parser test files. No figure moved: the 801 cached XMLs parse to identical output. Reconciliation item 8 stays open; the /ship review left Inhaltsverzeichnis block items 7 to 12.
- Fact citations resolve by id, and two small wording gaps: 2026-11-18. `_fact_agenda_item_citation`, `_fact_proceeding_citation` and the synthetic-id branch of `_fact_speech_citation` look the row up by the receipt's `source_entity_id` (so an agenda item or speech without a printed page resolves; on the reference store all 317 agenda-item receipts resolve, 316 did before (315 on 2026-11-18); no published figure or page moves), the three page entries left `nullable_comparisons`; `facts.gap_note` no longer prints "None Reden zurückgehalten" for a gap handed no count (`period_gaps` still stringifies a missing count; open above); the vote panel's re-filed note prints "dort Unbekannt" for a member with no group. v0.46.31.0.
- Profile check rede id and Redner-ID name check edges ("Shared Redner-IDs: what the fix leaves open" items 20, 21, 22; "Redner-ID name check: what the v0.46.10.0 ship review left open" items 2, 3, 4): v0.46.29.0, 2026-11-20. `attach_speaker_profiles` and `redner_id_profiles` look a reviewed occurrence up by the rede id persist keys it by (`profile_rede_id`, a first-five entry by its `xml_speakers` sequence); `_name_words` keeps an office-only name's words and reads Vizekanzler(in), Staatsrat/Staatsrätin, -beauftragte(r) and -bevollmächtigte(r) as offices; `_same_office_surname` links two names sharing only an office-like surname when their given names agree. On the 801-sitting reference store the check compares 53 of 1,591 Redner-ID records before and after and refuses none; no stored name changes its word set. Item 18 stays open (needs the canonical form of a Redner-ID decided); the /ship review left name check items 8 and 9
- Fraktion check items 2 and 7 (an unknown `<fraktion>` names `derive._SPELLINGS` and `docs/source-errors.md` online and on replay; the `_SPELLINGS` comment): v0.46.28.0, 2026-11-18. Message wording only; no figure moved.
- T4 parser rules items 5 and 7 (unspaced Befragung prefixes as a constant; the 18/158 rule removes only the TOPs it emptied): v0.46.28.0, 2026-11-18. No figure moved: the old and new rule give the same TOP list in all 801 cached sittings.
- Withheld-Reden PR B latent items (online sitting check after the parse; empty `dokumentnummer` message): v0.46.28.0, 2026-11-18. `validate_dip_protocol.build_report` compares the XML root's `wahlperiode`/`sitzung-nr` with `dokumentnummer` before `parse_protocol_xml`, so a wrong-sitting file the parser would refuse with `ReviewedUnitsError` is still a `source_rejected` refusal, and `xml_sitting_mismatch` says "the DIP record has no dokumentnummer" instead of "not of ". No figure moved (an online-only path; no cached sitting is a wrong-sitting file).
- compare_cpp_bt and compare_store_values edges: v0.46.27.0, 2026-11-18 (branch `todo/compare-tools`): an `only_theirs` known-differences row without a `rede_id`, a bad deflate stream and a non-UTF-8 known file now exit 2; compare_store_values docstrings, the `unavailable` vote groups row, the narrower `_recipe_rows` catch and the one-sided member list tails. No figure moved.
- Stammdaten download hardening: v0.46.27.0, 2026-11-18 (branch todo/stammdaten-download) (C1 deferred items 28, 32, 40, 42 and two cells of 44): same-host redirects only, a total download deadline, a size cap on the cached zip, and a rebuild pointer for an unreadable store.
- Store-gate tools stop cleanly (v0.46.27.0): `validate_store_gate`, `measure_aw_match_share` and `build_demo_site` load `reviewed_units` at startup and stop with a message when it is missing; the gate turns a clone OSError into exit 2 (C1 item 41); "Registry fix review" (i) found already satisfied and pinned by a test. 2026-11-18. No figure moved
- Vote-link rule cleanups: v0.46.26.0, 2026-11-18. "Check that vote links are right" items 5 and 7 (placement gate also checks `sitting_votes`; printed Drucksachen through `derive.xml_drucksachen`), and "Move title_matches below the parser" (`norm_title`/`title_matches` now live in `vote_links`, the last import cycle and its `KNOWN_CYCLES` entry are gone). No link moved on the 801-sitting reference store.
- B4 extractive fallback validation, items 3 (comment), 5, 8, 10 (clause cap): v0.46.25.0, 2026-11-18. `_WATERMARK` swallows trailing spaces so a watermark mid-text no longer looks like a dropped bullet, `_MAX_CLAUSE_WORDS` named and pinned at 29/30/31, two comments corrected; no measured figure moves; `EXTRACTOR_VERSION` 9 to 10 in v0.46.25.0, so a store persisted at 9 needs `--repersist`.
- Docs status fixes (Design hand-over leftovers item 1; Persist or prove the vote outcome item 6; Settle the MdB-Stammdaten terms, the "Also" sentence; vote-link entry text): v0.46.25.0, 2026-11-18. The A4 re-scope part carries a not-applied banner, the vote-links plan labels the `result_raw` and `application_result` mixes, DATA.md's sources paragraph names the MdB-Stammdaten as an open redistribution question, and the vote-link entry lists only its remaining fetch-side work. No figure moved; DATA.md bytes (export digests) change.
- Code rules detector gaps (1) ATTACH shapes and (2) quoted/uppercase identifiers in the nullable-comparison check: v0.46.25.0, 2026-11-18, `tests/test_code_rules.py`; (3) to (5) stay open.
- Release-script hardening: v0.46.24.0, 2026-11-20. Release pipeline items 8, 11 (numeric commit) and most of 9; Impressum/licence review item 3 and ship items 5 and 16 (the gate half). `verify_export` refuses a licence string that is not the commit blob's short string; versions are ASCII-only; NaN, Infinity and an overflowing number (`1e999`) refused in the changes file and `changes.json` written without them; four more diff settings pinned. No stored figure moved.
- publication-guards: v0.46.23.0, 2026-11-19. `local-path` flags /Users/ and /home/ anywhere except inside a URL token (`https://` in any case, `//host.` or `www.`, read with HTML entities decoded); `open_checked_store` applies `require_build_store` on the read-only paths of A.2 follow-up item (1); `load_existing_detail_entries` skips the vote-shape check for a sitting on the exclusion record. No figure moves.
- WP 18 Einzelplan 21 mapped: v0.46.21.0, 2026-11-19. `EINZELPLAN_TO_POLITIKFELDER` had no `("18", "21")` key, so the Einzelplan 21 items of 18/138 and 18/201 (Bundesbeauftragte für den Datenschutz) were stored `einzelplan_unknown`; now `Digitales` as in WP 19 to 21. WP 18 agenda items with a Politikfeld: 1,443 to 1,445 of 2,381 (60.6% to 60.7%) on a replay of the tagging over the store.
- Puls outward (batch 7) feed and calendar hardening (items 1 partly, 2 partly, 3, 6 RSS date): 2026-11-17. `week_radar_feed` strips XML-illegal control characters from feed text, `valid_site_url` refuses credentials and whitespace, the description parses `datum[:10]`; `sitzungskalender` merges weeks per ISO week before the minimum and the gap count, treats a future `fetched_at` as due, and its docstring records the verified format. No published figure moved.
- Puls outward (batch 7) item 7, feed text: v0.46.25.0, 2026-11-18. `_cut` turns `\x0b`, `\x0c`, `\x1c`-`\x1f` into a space before splitting, `_XML_ILLEGAL` covers lone surrogates and U+FFFE/U+FFFF, the refused SITE_URL warning prints only scheme and host with userinfo masked. No figure moved. Fixes the RSS text only; the JSON write of a lone-surrogate title stays open (item 7).
- Stammdaten reader and store gate hardening: v0.46.15.0, 2026-11-18. C1 deferred items 11 (hash the parsed buffer; the sweep half stays open), 15, 17 and 37; E4 /gstack-review item 3 (offline render refuses a Stammdaten file the store was not built with; the rebuild's double read stays open) and item 5's `_data_clone` part; Registry fix review (c), (g) and (i)'s second half. No figure moved: the reference store's file and `mdb_stammdaten_stand` share sha256 `29ae4ba1…` and an offline render of its clone passes the check (801 dossiers, 157 Stimmen in 87 Abstimmungen re-filed in the panels)
- compare_store_values review notes 1, 4, 5, 7, 8, 9 and the E4 per-(vote, group) comparison: v0.46.14.0, 2026-11-18, `scripts/compare_store_values.py`; items 2, 3, 6 and the ship review's 10 to 15 stay open in their entry. No stored figure moves; the report gains one-sided vote lines, a member-list line and a "vote groups" section.
- abgeordnetenwatch match-share script ("A3 item 1.5 review (2026-11-13)" items 9, 13, 14, 17, 18): v0.46.27.0, 2026-11-18 (`todo/aw-measure`). Offline request count, partial Mandat table, umask and answers-entry checks; item 18 was already done. No stored figure moved.
- abgeordnetenwatch client and match-share script ("A3 item 1.5 review (2026-11-13)" items 4, 5, 6, 8, 11; "what item 1.5 leaves open" item 4): v0.46.13.0, 2026-11-18. Dropped connections and timeouts are counted failures, a disabled resolver never asks, one 60 s wait per 429, unique temporary files, `name_fallback` saves in `finally`, malformed answers entries exit 2, and speakers are looked up by `derive.first_redner_id`. No stored figure moved (the reference store holds no abgeordnetenwatch data); the script's M5 drops the raw-value lookup
- Roster and replay-profile edges ("Shared Redner-IDs" items 6 and 17, registry fix review (f) and (h), A3 roster rule edge (a)): v0.46.12.0, 2026-11-18. On replay a profile found under a shared Redner-ID is taken from and copied to only its profile owner's occurrences (`registry.redner_id_profile_reaches`); `_read_roster_rows` keeps a superseded-DIP-id row only as an "MdB" roster row; `alias_superseded_dip_keys` aliases partitioned successor keys too; `land_office_wahlperioden` reads only lists of ints and cuts nothing otherwise. Offline replay of the 801-sitting store against main: no figure moved, `abgeordnete.json` identical; 0 of 1,949 cached DIP person records change their Land-office cut; all 91,658 speaker units in the 802 cached reports keep their profile. Left open: "Shared Redner-IDs" items 19 and 20
- Shared Redner-IDs: loader checks, role words, one record load ("Shared Redner-IDs: what the fix leaves open" items 6, 7, 9, 10, 14, 15 and 12 in part; "Registry fix review" item (e)): v0.46.10.0, 2026-11-18. `_load_corrections` refuses an own id named twice, a non-canonical `dip:` own id and a `dip:` own id for a profile owner; `_name_words` drops office words and strips `.,()`; `reconcile` loads the records twice, not three times; `dip_successors()` is a read-only map built once. No figure, person or page moved on the offline replay of the 801-sitting store against main, and the name check refused nothing. Left open: "Redner-ID name check: what the v0.46.10.0 ship review left open"
- "Vote direction: what the 2026-11-07 fix left open", items 11, 15 (in part), 17 and the `tally_of` half of 10: v0.46.9.0, 2026-11-18. `_read_contradicted_official_result` re-scopes an official "Antrag angenommen" only on an inversion from the chair (`bundestag-protocol`) or a DIP decision bound to the ballot (also when a title outranks DIP as the recorded source), never on one read from a title alone; a rival vote whose missing count could equal the tally blocks a tally-only bind; `dip_vote_decisions` skips a non-dict position or a non-list `beschlussfassung`, reads only ASCII digits and returns `DipDecision` NamedTuples; `tally_of` reads a missing count as unknown. No vote figure moved on the offline replay of the 801-sitting reference store against main (727 votes: inversions, outcomes, Abweichler identical; 990 stays `proposition`, `result_scope = application` stays 35)
- Stored Fraktion values that are not Fraktionen: v0.46.9.0, 2026-11-18. `derive.printed_fraktion` checks every `<fraktion>` the parser reads: 18/222's "CDU/CSU: Ich glaube, …" (C6) reads as CDU/CSU, 19/60's "Bremen" beside a Bundesrat member (E7) as no Fraktion, anything else unknown refuses the sitting (none of the 801 cached sittings does; "CDU/ CSU" and "BÜNDNIS90/DIE GRÜNEN", printed where no unit is read yet, are known spellings). Contributions naming CDU/CSU 5,713 → 5,714, Bundesrat Reden with no Fraktion 108 → 109, parties 11 → 9 on the offline replay against main; nothing else moved (the Redeanteil holds: the Rede already counted for the Bundesrat by its Sprechrolle). `speech_kinds._fraktion` (classification only, also reads the Rednerliste and Inhaltsverzeichnis, whose values include "zur Geschäftsordnung" and "CDU/ CSU") is unchanged, and `speech_kinds.VERSION` is not bumped: a store persisted before this keeps the two values until its next `--repersist`
- A repeated Inhaltsverzeichnis title loses the page of Reden, with "Reden outside a TOP" items 2, 4, 5 and 6: 2026-11-17, v0.46.8.0. `parse_toc` keeps every block, so the second of two same-titled blocks no longer hides the first one's pages; offline replay of the 801-sitting store: Reden without a page 1,643 (46 sittings) -> 416 (7), TOPs without a page range 1,810 -> 1,740 (with Reden: 106 -> 36), Beiträge without a page 19,792 -> 19,664, nothing else moved (18/44 `ID1804401300` now 3952 B)
- Check that the identity merge joins the MdBs WP 18/19 prints with an initial: 2026-11-17, read-only query on the reference store (801 sittings). All seven (W. Birkwald, G. Lämmel, G. Wöhrl, S. Neu, M. Huber, E. Fischer, A. Lamers) have their speaker `mps` rows (`xml_redner_id`, name "Vorname I. Nachname") and their roll-call `mps` rows (name "Nachname, Vorname I.") under ONE `person_id` each: `SELECT ... FROM mps m WHERE m.display_name GLOB '*[A-Z]. <Nachname>' OR display_name LIKE '<Nachname>, %'`, grouped by `person_id` with `COUNT(speeches.mp_id)` and `COUNT(vote_members.mp_id)`; Birkwald's four roll-call records, Fischer's, Huber's, Lamers's, Lämmel's, Neu's and Wöhrl's all join their speaker, so no count is halved. The roster-record split is separate and already tracked: Lamers's DIP roster record ("Prof. h.c. Dr. Karl A. Lamers, MdB") sits under its own `person_id` and Axel E. Fischer's roster record carries the Wahlkreis in brackets; see "Roster MdB records that never join their speaker" (P1).
- Store staging (batch 5) items 1, 2, 4, 5 and B4 item 9 (a refetched Vorgang keeps cached fields the answer lacks): 2026-11-17, `todo/staging-vorgang-cache`. The export work_dir goes through `ensure_private_dir`, which repairs 0o077; `_write_csv`'s fchmod sits inside its cleanup; tests for the cross-file-system refusal and a single-group chown variant. No figure moved
- E4 deferred item 2, first half (a Mandat day no record covers counted as proof of fraktionslos): 2026-11-17, branch `todo/derive-fraktionslos`. `_proved_group` proves nothing before an MdB's first Fraktion or Gruppe record of the Wahlperiode (`derive.first_record_days`, `Fraktionslos` records included; of two Mandate in one Wahlperiode the earlier record counts, a ship review find), so a Mandat entered before its Fraktion keeps the page's group. No figure moved: the guard bites on 0 of 2,815 MdB-Wahlperioden of the Stand 2026-04-29 file, and the post-T4 reference store's 157 Stimmen in 87 roll-calls (the E4 100 in 55 among them) are the same under the old and the new rule
- Fresh-store record and E8: four sentences that said something false: 2026-11-14, `docs/plans/release-readiness.md`, item 4. `docs/plans/a3-phase4.md` (by-member join, 996's box) and `docs/source-errors.md` E8 "Scale" (802 sittings of WP 18–21: 718 held, 84 excluded; the 799 annex blocks hold). No figure moved; item 4 was closed by #151
- The carried-forward registry diverges from a fresh build, with "Registry `ever_mdb` evidence still marks 151 Bundesrat members as former MdBs": v0.41.0.0, 2026-11-14, `docs/plans/registry-split-koestering-krampe.md`. The fresh store has no Bundesrat `ever_mdb` record; an offline replay keeps preserved roster rows live, and `dip_successors` joins Köstering/Krampe and Jan Wenzel Schmidt. Persons 1,952 (replay 1,956) → 1,946, Stimmen on pages 417,934 (replay 417,707) → 418,104; the gate checks the replay against its input store and against a fresh build that ingests the cached roster
- One Fraktion rule on both sides of the withheld share (PR 2 ship review P3, and Codex's Gruppe Die Linke reproduction): v0.39.0.0, #152, 2026-11-13. `_withheld_coverage` labels a withheld Rede with `derive.speech_zusammenschluss` by the Sitzung, as persist labels stored Reden; the reproduction moves from Die Linke 0 stored words, share 1.0 to Gruppe Die Linke 3 and 0.5.

- The E4 repersist owed since #138: closed 2026-11-12, replaced by the owner's fresh online build from 28799ac (`.context/site`, 718 Sitzungen, gate `all_passed`). E4, #140 inversions, #141 and #143 match their records, except `result_scope` (34 against 24, "Vote direction: what the 2026-11-07 fix left open", item 18). `docs/plans/e4-repersist.md`, "Outcome"

- Tell official addresses and presidium Reden apart from Fraktionsreden (ADR 0004): v0.40.0.0, 2026-11-13, `docs/plans/adr-0004-presidium-kinds.md`. Ansprache kind, reviewed list of 136 units, oath answers and acceptances procedural: Reden 54,937 → 54,855 in 24 kept sittings. Speech rule 9, export format 18. Open: "ADR 0004 follow-ups".
- Reden the parser drops without refusing: v0.36.0.0, 2026-11-10, `docs/plans/reden-outside-tops.md`. 29 Reden of 18/49 and 18/44 under the item the Inhaltsverzeichnis names, 16 written submissions of 18/133 and 18/134. 21/43 `ID214301700` was never lost: a named rule. The 4 other annex units stay out by rule. Speech rule 7.
- Speaker ids the Bundestag gives to more than one person: v0.35.0.0, 2026-11-09, five ids, 43 units moved to the right person on the A3 store, old and new in `docs/plans/shared-redner-ids-old-new.tsv`; open: "Shared Redner-IDs: what the fix leaves open"
- Correct the WP 19/20 roll-call group misattributions (E4) from the MdB-Stammdaten: v0.34.0.0, 2026-11-06, 100 Stimmen in 55 roll-calls, `shift_between_groups` 55 → 0
- Unmatched roll-call votes never reach the report (`sitting_votes`): fixed by v0.22.0.0 (#109); checked 2026-11-05 on a clone of `~/agent-runs/a3/full` repersisted from main: 619 votes, 63 with no TOP, 41 dossiers with "TOP nicht zugeordnet"
- `documents.url` of BT-Drs. 19/19 is the Bundesrat PDF: closed 2026-11-05, no defect: BT 19/19 (`btd/19/000/1900019.pdf`) and BR 19/19 (`brd/2019/0019-19.pdf`) are two correct rows, 0 rows of either issuer carry the other chamber's url, and `docs/plans/a4-slice1-oracle/t11_measure.py` M2 keyed its lookup on the number alone
- "Validate a data correction" copies no private directory, so `after` loses the seat tables: v0.33.0.0, 2026-11-05
- Textanteil for the r2 Daten recipe, the rest of the ADR 0001 UI half: v0.33.0.0, 2026-11-05: `r2-textanteil-fraktion`, ordered by characters; export format 15; the published rows do not change
- Decide the frontend stack: no-go, the site stays Python-generated HTML; owner, 2026-11-04 ([criteria and measurements](docs/plans/frontend-go-no-go.md); revisit when a real chart cannot reasonably be hand-drawn)
- Stale cached-report error lines: polish: #134, 2026-11-04
- A malformed coverage-exclusions.json ends a build with a traceback: #132, 2026-11-03
- Dossier header: the "Drucksachen" card counts only XML-tagged Drucksachen, and WP 18 prints an empty "verteilt am": #132, 2026-11-03
- Rename `GRUPPE_DIE_LINKE_SINCE`: #132, 2026-11-03
- Dark mode and overflow defects found in the A3 spot checks: #132, 2026-11-03
- `test_help_documents_argument_order_cohort_default_and_exit_codes` fails in a narrow terminal: #132, 2026-11-03
- Validate final merged A1/A2 before the A3 backfill: 2026-10-19 (A3 Phase 0; [gate record](docs/plans/a3-gate-validation.md))
- Stable ids for every row a release publishes: v0.12.0.0 (#81), 2026-10-02 (A.2; [key and backup contract](docs/stable-ids.md))
- Store loses roll-call member rows in 22 groups of 11 votes: fixed by v0.21.0.0 (#107); 0 of 3,866 groups short on the repersisted A3 clone, 2026-11-01 (slice map in `docs/plans/a4-site-from-release.md`)
- Bundesrat members are ingested as MdBs (`_has_mdb_funktion` matches "MdBR"): fixed by v0.24.1.0 (#119), the same fix as "Call only current MdBs" below: `derive.is_mdb_funktion` takes "MdB" as an exact value, and `_has_mdb_funktion` no longer exists
- Cached report 21/50 no longer matches its XML: closed 2026-11-02: the reference store accepts 21/50 (2026-10-19), and the `right-counts-a1/after` cache it was found on no longer exists
- Fraktion seat counts in the store: v0.31.0.0 (#130), 2026-11-02 (C1)
- "Nächste Sitzungswoche" in the puls.html header: v0.28.0.0 (#127), 2026-11-01
- Week radar as data: `data/week-radar.json` and an RSS feed: v0.28.0.0 (#127), 2026-11-01
- v1 coverage: every Sitzung from WP 18 to the present: v0.27.0.0 (#126), 2026-10-29 (A3; 716 Sitzungen of WP 18–21, 85 on the reviewed exclusion list)
- Global header nav links to a page a build didn't write when its feature is off: closed as moot, 2026-10-31
- Make the build revision reproducible before the release script passes a tag: v0.26.0.0 (#123), 2026-10-31
- Fakt cards cut off the caveats of `knappste-abstimmung` and `meiste-abweichler`: v0.25.1.0 (#120), 2026-10-31
- Link the vote panel's "namentlich" wording to `bundestag.html`: v0.25.1.0 (#120), 2026-10-31
- Audit every `data_dictionary.json` definition against the code that writes the column: v0.25.0.0 (#121), 2026-10-31
- Codebook (`DATA.md`) and recipe result CSVs in the release: v0.25.0.0 (#121), 2026-10-29
- Call only current MdBs "Abgeordnete" on the Personenseiten: v0.24.1.0 (#119), 2026-10-30
- "So arbeitet der Bundestag" explainer page: v0.24.1.0 (#119), 2026-10-30
- Fakt der Woche, stop crediting a bundled TOP's Reden to one Vorgang (`meistdiskutierter-vorgang`): v0.24.1.0 (#119), 2026-10-30
- The demo fixture predates the A1 Rede rules (16 Reden in the fixture, 14 from today's parser): v0.24.1.0 (#119), 2026-10-30
- The Bundestag XML gives one Redner-ID to two people (11005304): v0.12.0.0 (#81), 2026-10-02
- `2/3-Mehrheit` phrasing can spuriously trip the document-number mismatch check: v0.23.6.0 (#118), 2026-10-29
- A Drucksache reference can be a URL fragment: v0.23.6.0 (#118), 2026-10-29
- Validate remote-manifest recipes before showing their SQL: v0.23.6.0 (#118), 2026-10-29
- Bill overview polish: same-day step ties: v0.23.5.0 (#116), 2026-10-29
- Combined Antrag titles render as one four-line bold block on puls.html: v0.23.3.0 (#115), 2026-10-29
- Staleness of the "Aktueller Puls" week is only gray meta text: v0.23.2.0 (#114), 2026-10-29
- Say "Woche mit Sitzung", not "Sitzungswoche", for the reporting period: v0.23.2.0 (#114), 2026-10-29
- Bill overview: accent-insensitive search: v0.23.1.0 (#112), 2026-10-28
- Week comparison with no basis still draws every n/a slot: v0.22.1.0, 2026-10-26
- Vote reading misses half the inverted votes and never stores it: v0.22.0.0 (#109), 2026-10-24
- Test the independently loaded historical parser and classifier: v0.21.1.0 (#108), 2026-10-23
- Debattenprofil counts Tagesordnungspunkte, and "Wieder auf der Tagesordnung" replaces "Verfahren, die zurückkehren": 2026-10-23
- Document `--protocol-wahlperiode` in the README: v0.20.6.2 (#104), 2026-10-22
- Fakt der Woche, copy fixes from the glossary review: v0.20.7.0 (#105), 2026-10-23
- Add an accessible role to bill search controls: v0.20.6.1 (#103), 2026-10-22
- Cite protocols as „BT-PlPr." per DIP no. 4c: v0.20.6.0 (#102), 2026-10-22
- Tag the abgeordnetenwatch MP columns with their real source: v0.20.5.1 (#101), 2026-10-22
- Stop calling a Plenarstelle a "Debatte" on the bill pages: v0.20.5.0 (#100), 2026-10-22
- Rename the "Aufmerksamkeitsrang" sidebar and fix its description: v0.20.4.0 (#99), 2026-10-21
- Recipe copy: compare the selection by range, not by text: 2026-10-21
- Keep keyboard focus on reset, and reopen a speech on a repeated link click: v0.20.2.0 (#97), 2026-10-20
- Politikfelder: harden the Vorgang fetch and the repersist guard: v0.20.1.0 (#95), 2026-10-20
- A.2 test follow-ups: v0.19.0.0 (#91), 2026-10-18
- A.2 third ship round: deferred findings: v0.19.0.0 (#91), 2026-10-18
- Politikfeld tags on Tagesordnungspunkte and votes: v0.20.0.0 (#93), 2026-10-19
- Credit a Zwischenfrage to the MdB who asked it, and keep Gastansprachen out of speech counts: v0.15.0.0 (#85), 2026-10-05
- A1 classifier precision: measure and tighten the Kurzintervention and Fragestunde rules: v0.15.0.0 (#85), 2026-10-05
- Stale derived data after `--offline --repersist`: v0.15.0.0 (#85), 2026-10-05
- Regenerate the architecture diagram for the Rede/Beitrag split: v0.15.0.0 (#85), 2026-10-05
- Zu Protokoll gegebene Reden: decide what they are, then store them: v0.15.0.0 (#85), 2026-10-05
- Roll-call member rows link to external profiles, never to our own MP pages: v0.14.0.0 (#84), 2026-10-04
- Detect Kurzinterventionen and Erwiderungen, and stop counting them as Reden → #68; Stop counting the Fragen and Antworten of the Befragung and Fragestunde as Reden → #70: v0.13.0.0 (#80), 2026-10-03
- render_html mutates the report it renders: v0.12.0.0 (#81), 2026-10-02
- Match roll-call votes to a TOP when Drucksache numbers fail: v0.10.0.0 (#79), 2026-09-30
- Inverted-vote reading for Beschlussempfehlungen ("Ja = Antrag ablehnen"): v0.10.0.0 (#79), 2026-09-30
- Majority rule for derived vote outcomes (Art. 79(2), 67, 68 GG): v0.10.0.0 (#79), 2026-09-30
- Vote outcome badge, linked Drucksache and XLSX source on the vote panel: v0.7.0.0 (#73), 2026-09-26
- Votes archive across sittings (`votes/index.html`): v0.7.0.0 (#73), 2026-09-26
- Current-TOP highlight in the ranking sidebar: v0.6.6.0 (#72), 2026-09-26
- Weekday-matched Wochenvergleich when sitting counts differ: v0.6.5.0 (#67), 2026-09-25
- Enforce the Python version floor: v0.6.4.0 (#66), 2026-09-25
- CONTRIBUTING.md: v0.6.4.0 (#66), 2026-09-25
- Regenerate the architecture diagram for the Daten export step: v0.6.4.0 (#66), 2026-09-25
- Move the hidden dev-view API dump below the dossier content: 2026-09-25
- Dossier h1 shows the session, "Bundestag-Puls" moves to the eyebrow: 2026-09-25
- Site-wide `:visited` and `:focus-visible` rules in `global_header_styles`: 2026-09-25
- Stop persisting `speeches.paragraphs_json`: 2026-09-25
- Escape the pre-existing `index` interpolation in the dossier renderer: 2026-09-25
- `agenda_topic()`, the topic line for the Fakten cards: v0.6.0.0, 2026-09-24
- `parties.name` list-repr duplicates: v0.6.0.0, 2026-09-24
- Fakt der Woche, A0: read-only replay and sample cards (the test run): v0.6.0.0, 2026-09-24
- Fakt der Woche, A1: engine in the build, pages, Methodik, export: v0.6.0.0, 2026-09-24
- Fakt der Woche, four more weekly metrics: v0.6.0.0, 2026-09-24
- Fakt der Woche, the monthly post: v0.6.0.0, 2026-09-24
- Guard external payload links with shared source validation: v0.5.0.0, 2026-09-19
- Check that roll-call votes are still being acquired after June 2026: v0.8.0.0 (#75), 2026-09-29
- One Zusammenschluss per `parties` row: v0.9.0.0 (#77), 2026-09-29
- Credit a Rede's text only to its Redner: v0.9.0.0 (#77), 2026-09-29
- Say "nicht abgegeben", never "Abwesend", and stop inventing a Mehrheitsvotum: v0.9.0.0 (#77), 2026-09-29
- One Abweichung rule: exclude fraktionslose MdBs from `r3-abweichler`, drop "Linie" from the wording: v0.9.0.0 (#77), 2026-09-29
- Sprechrolle per Rede, no "Regierung" party (ADR 0001, data half): v0.9.0.0 (#77), 2026-09-29
- Make the Namensabgleich unique, and stop treating name-found ids as proof: v0.9.0.0 (#77), 2026-09-29
- Only Gesetzgebungen on the bills pages, and call them "Gesetzesvorhaben": v0.9.0.0 (#77), 2026-09-29
