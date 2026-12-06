# Plan: text-free withholding, so an erasure request can be met

Review target: this plan (`/plan-eng-review`). Code read on main `ffbaff1` (v0.46.65.0, speech rule 19, schema 17, export format 29).

Source of the requirement: `docs/legal/clinic-2026-11/04-takedown-verfahren.md`, "Was fehlt", point 1, and TODOS.md "ADR 0003 legal questions: what the research leaves to do". Owner decision 7 of 2026-11-23, amended 2026-11-28: build before the first `--publish`, without waiting for the clinic's answer. If the answer changes the takedown process or the legal bases, this build is adjusted then.

## Why

A reviewed `withhold` entry takes a Rede out of `speeches` and every count, but `withheld_units.text` and `withheld_turns.text` keep its words, and the export ships both tables as SQLite and CSV. For a parser refusal that is right: the dataset says exactly what it holds back. For an erasure request (Art. 17, Art. 21 DSGVO) it does nothing. Until a text-free kind exists, the operator cannot meet such a request, and the takedown draft may only call the process planned.

## What must hold after the build

1. **An erasure entry removes the unit's words from every artefact the project publishes or builds for publishing:** the build store, the distribution SQLite (bytes, not just rows: `VACUUM INTO` already rewrites the file), the CSVs, DATA.md, the site pages, the release manifest and changelog, and the cached report JSONs (`data/plenarprotokoll-*.json`, which today hold `xml_withheld[].text`, `.paragraphs`, `.nested_turns[].text` and `xml_turn_diagnostics[].text` / `.evidence`).
2. **It keeps everything a figure needs and nothing more:** id, Sitzung, TOP, sequence, Redner-ID, speaker name, Fraktion, page, `char_count`, `word_count`, `nested_word_count`, and for each turn inside it the marker, speaker and counts. The Rede counts nowhere, exactly as a withheld one (ADR 0005 "What is withheld", "Facts"); coverage stays right because it reads the stored `word_count`, not the text (`build_dip_pulse_site.py:4779`).
3. **No copy survives elsewhere.** The erased owner's own words must not stay in another unit an earlier rule moved them into (ADR 0005 D7). (Both moving rules, `merged_rede` and `merged_erwiderung`, carry the target speaker's words, not the erased owner's, so neither refuses: amended after the code review, see D7 below.) Text moved *into* the erased unit (`join_own_words`, loose `attach`) leaves with it, as today.
4. **The public trail names no requester.** `reason` in `scripts/reviewed_units.json` is public in git and is exported as `reason_detail`. For an erasure it is a fixed formula with a register number only.
5. **Every other unit is unchanged** (id, text, speaker, kind, sequence), as `check_withhold_one.py` checks for withholding today, except where requirement 3 forces a change, and then only by refusing (see Design, D7).
6. **A gate proves it** on every build: no erased row or turn carries text, and no report holds text for an erased unit.

## Scope

**In:** a new entry kind in `scripts/reviewed_units.json`, a new reason code, the parser and persist paths, the report JSON, the gate, the export guard, `check_withhold_one.py`, the docs that would become false, and the versions.

**Out** (they stay with the clinic's answer or other TODOs, and the takedown draft already names them): an exception to "a release never changes" for GitHub assets; asking Zenodo to restrict a stable version (Zenodo upload is not built); the 88 XML files in `tests/fixtures/` and git history; the private case register; the source XML cache `data/xml/` (the Bundestag's own public record, case D of the draft). The cut-file rule (`protocol_cut.py`) reads `withheld[].would_be` and no text, so it needs nothing.

## Design (as settled by the review, D1 to D10)

The two shapes the plan first offered, the leak check and the `unit_kind` column are in the review record below; this section is the result. Points marked "Beiträge" apply only if owner decision 1 includes them.

### The entry (`scripts/reviewed_units.json`, `reviewed_units.py`)

- New kind `erase` (`KINDS`, the module docstring). Keys: `sitting`, `rede_id` (the parser key, below), `redner_id`, `kind`, `reason`, and `text_sha256` where the key is position-built (D9). The validator gets per-kind type rules (review, Code quality 1): `redner_id` may be empty; `text_sha256` is 16 lower-case hex.
- **Key** (D4, D9): the parser's own key. A TOP `<rede>` by its XML id `ID…` (speaker check alone; a resumed Rede with empty text needs no hash). Position-built keys carry `text_sha256`: a split part `ID…:n`, `nested:<rede>:<marker>`, the annex key, and (Beiträge) a new key `fragestunde:<TOP index>:<sequence>`, which the parser does not emit today. `text_sha256` is the first 16 hex of SHA-256 of the unit's own text as the parser emits it, checked before nulling; a mismatch stops the run and prints the new value for the operator to confirm. Limits: two identical turns of one speaker share a hash; the hash, of public source text, is public in git.
- **Speaker** (D8): `redner_id` equals the unit's own identity, a Redner-ID or a `dip:` identity, or is empty exactly when the unit has none (guest Ansprache, read-out Fragestunde question). Any mismatch stops the run.
- `reason` must match one fixed pattern, e.g. `^Lösch- oder Widerspruchsverlangen nach DSGVO, Az\. [0-9]{4}-[0-9]{3}$`; free text is refused, so no name slips in. An `erase` and a `withhold` entry for one unit are refused.
- The digest covers every field, so a new entry forces the Sitzung's re-parse (`--offline --repersist`), as for `withhold`.

### Where the erasure happens (D6)

```
parse_protocol_xml(xml, reviewed)
  ├─ pass 1 per TOP: procedural, resumed, D7 moves ──► diagnostics (source, target, text)
  ├─ pass 2 per TOP: erase entries for a TOP <rede> / split part join reviewed_entries (:2742)
  │      ──► withheld at :2986-2999 with reason erased, per-marker turns as for withhold,
  │          speaker / hash checks here; a resumed Rede has 0 words and is accepted
  ├─ annex, Fragestunde, Befragung, nested units emitted as today
  └─ apply_erasures(report, erase entries)            ◄── new, last step
        ├─ Beiträge: nested / annex / Fragestunde unit named ──► checks ──► withheld_contributions record
        │      (an erased Kurzintervention / Erwiderung <rede> from pass 2 also goes here, D6)
        ├─ every erased record and its turns ──► text None, paragraphs [] (counts kept from withheld_record)
        ├─ every diagnostic whose source or target is erased ──► text None, evidence None
        ├─ D7: a diagnostic of a MOVED_OUT_TREATMENTS rule (none today) from an erased source whose
        │      target has no erase entry ──► ReviewedUnitsError naming the target
        └─ a key matching nothing ──► ReviewedUnitsError (stale entry)
report JSON written (no erased text) ──► persist ──► store ──► gate ──► export guard
```

- Pass 2 already handles the two cases a post-parse search cannot: a procedural source (21/43 `ID214301700` emits no unit, `:3062`) and same-asker Zwischenfragen (merged only after the withhold branch, `:3040-3049`). A unit a located or presidium refusal already withheld is converted in place (reason `erased`, no text).
- `reparse_report_xml` reuses the output of `parse_protocol_xml` (`:5091`, `:5588`), so one call covers the online parse and the replay.
- The report's `withheld_rede_count` / `withheld_word_count` count Reden only (completeness reads them, `facts.py:1018-1096`); an erased Beitrag is not in them.

### D7: text moved out of the erased unit

`merged_rede` puts a resumed Rede's continuation into the same speaker's previous Rede; `merged_erwiderung` puts a reply printed inside a Kurzintervention into the following Erwiderung. Both are applied to the target before any withholding (`:2958-2962`). Rule: **refuse and name** until the target has its own `erase` entry. Rejected: cutting the segment out of the target (changes a stored unit and breaks ADR 0005 "Ids, text, speaker and kind of every other unit") and erasing the target automatically (a second unit without a recorded decision). `merged_zwischenfrage` carries a target too but stays inside its own Rede (`:3048-3049`) and does not trigger the rule. How often the rule fires is unmeasured (premise P8); the corpus run counts it.

**Amended 2026-11-29 after the code review of `919959b` (owner: "Yes, apply them", then for `merged_rede` "Yes, drop it").** No rule refuses. Both moves carry the target speaker's own words, never the erased owner's: pass 1 builds `merged_erwiderung` only when the segment's speaker is the Erwiderung's speaker (21/66: the reply printed inside the Kurzintervention `ID216607300` is the speaker of `ID216607400`'s), and `merged_rede` only when the segment's speaker is the previous Rede's (21/43: the resumed `<rede>` `ID214301700` is Brandner's, the continuation segments are Frömming's, back in Frömming's `ID214301600`). Refusing made the operator erase another person's unit unasked. An erasure now takes one entry; the target stays stored, unchanged; the diagnostics naming the erased unit lose text and evidence as before. The refusal stays in the parser for a future rule that moves the source owner's own words (`MOVED_OUT_TREATMENTS`, empty today), and the rejected alternatives above still hold for it. Tests: `test_an_erased_kurzintervention_leaves_its_reply_in_the_erwiderung` (21/66), `test_an_erased_resumed_rede_leaves_the_continuation_with_its_speaker` (21/43, which also lists `merged_rede` for the test to show the kept refusal).

### No leak check in the build (D5)

The planned refusal on a repeated 12-word window is dropped: 3.17% of units share one within their Sitzung, mostly greeting formulas. The takedown case flow gets a required step instead: after the rebuild, search the export and the site for the person's name and several short passages; every other hit is a case of its own. Residual risk: a future rule that copies text into another unit without a diagnostic is not caught by the build.

### Store, report, export

- **`withheld_contributions`** (D3, Beiträge; schema 18): id (`stable_ids`, namespace `withheld-contribution`, protocol id and parser key), protocol, nullable TOP, `kind`, parser key, `sequence`, reason, reason detail, Redner-ID, `dip_person_id`, speaker, Fraktion, page, `char_count`, `word_count`, `text` (always NULL). `withheld_units` stays Reden only, so `erste-reden`, coverage and completeness read it unchanged.
- **`withheld_units.dip_person_id`** (D8; nullable, schema 18): set on an erased Rede of a DIP-identified speaker; `erste-reden` binds it through the speaker's `mps` row as it binds a Redner-ID, so an erased first Rede cannot make a later one a false debut.
- `text` in `withheld_units` / `withheld_turns` is already nullable, and NULL already means empty (`persist_dip_pulse_store.py:185`), so the reason code is the only marker of erasure.
- **One query, two guards** (D2, review Architecture flag 1): `persist_dip_pulse_store.erased_rows_with_text(conn)` reads the three tables from one tuple; the gate and `_run_export` both call it, and the export refuses on any hit (the export never runs the gate).
- **Cut rule** (D7, Beiträge): `protocol_cut` counts erased written Reden (with and without a TOP) where it counts stored and withheld ones (`protocol_cut.py:275-279`); each erased record keeps its kind and `speaker.display_name`, because the unprinted list (`:280-290`) matches by surname. No cut-rule bump while results without erasures do not change.
- **Release** (D10): an erased unit is in the manifest (`withheld_reden`, and a list for erased Beiträge) and in `CHANGES.md` by key and reason. `withheld_changes` also lists keys whose reason changed to or from `erased` (the previous manifest stores each reason), rendered even when nothing was added or released; `withheld_cap_problem` counts them for `WITHHELD_CAP = 2` and lists them for `--confirm-withheld`, with its "read each in withheld_units" message fixed. `withheld_export_problem`, `compare_store_values.py` and `compare_cpp_bt.py` cover the new table.
- **Site**: the Dossier line for an erased Rede (`render_dip_pulse_html.py:2050-2069`) names speaker, Fraktion and "Text auf Verlangen entfernt", without "Text und Grund in withheld_units". An erased Beitrag gets its own line, "Auf Verlangen entfernt, nicht mitgezählt", naming speaker and kind, in its TOP or the sitting section, and pointing at `withheld_contributions`, which holds the reason and no text.

### The gate (`validate_store_gate.py`)

`erased_rows_with_text` is empty; an erased Beitrag is not also in `contributions`; the no-Redner-ID check (`:360-370`) passes an erased row only when it has `dip_person_id` or its entry's `redner_id` is empty; the receipt lists `erased` under `withheld_reasons`. If the gate reads reports: no erased record and no diagnostic naming an erased unit carries text or evidence.

## Decisions for the owner

**Both answered by the owner on 2026-11-29: yes to both, as recommended.** Beiträge are in scope, so every "(Beiträge)" part of the design and tests is required work; erased units keep speaker, page and counts.

1. **Which units can be erased.** Recommended: any unit (43% of units with text are Beiträge, otherwise out of reach). Alternative: TOP Reden and split parts only, and the takedown draft says that an erasure request against a written Rede, a Fragestunde turn or a Zwischenfrage cannot be met. Cost of the Beiträge half (review): the `withheld_contributions` table and schema 18, the `fragestunde:` key, the manifest list and gate check for it; about a third of the build. D3, D7 and the Beitrag parts of D4, D8 and D10 apply only if this decision includes Beiträge.
2. **Counts stay public.** Recommended: keep speaker, page and word counts of an erased unit (coverage stays honest; a count is not the third party's data). The takedown draft already proposes this.

## Versions (re-check against main right before shipping)

- Speech rule 19 → 20: the parser has a new output path. With no `erase` entry in the list no report changes, so no figure moves.
- Export format 29 → 30: a new reason code in the data dictionary, and the new table.
- Schema 17 → 18: `withheld_units.dip_person_id` (D8) in any case, and `withheld_contributions` if decision 1 includes Beiträge.
- Files beyond the first count: `scripts/protocol_cut.py` (D7), `scripts/release_changes.py` and `scripts/publish_dip_pulse_data.py` (D10), `scripts/facts.py` (D8 binding).
- The speech-rule bump makes `tests/fixtures/demo-report-21-84.json` stale: re-extract it with `scripts/extract_demo_fixture.py` in the same change (review finding 7).

## Text that would become false

- `docs/adr/0005-withhold-refused-reden.md` line 7 ("keeps its text and its reason") and "Moved text (D7)". Recommended: a new **ADR 0007, "Erase a unit's text on request"**, and one sentence in ADR 0005 pointing to it.
- `scripts/data_dictionary.json`: `withheld_units` table meaning ("Text und Grund bleiben hier erhalten"), `reason` `meaning` and `unit` (the `meaning` already lacks `unreviewed_name_speaker`; fix both), `text` of both tables.
- DATA.md (`_codebook_withheld`, `build_dip_pulse_site.py:5028`), Daten page (`:5897-5905`, captions `:164`, `:166`), Dossier fallback (`render_dip_pulse_html.py:3219`).
- `datenschutz.html` (`render_datenschutz_page`, Art. 17 at `:13041-13045`): say that an erasure removes the unit's text in the next version, and that published versions stay unchanged (true today; the clinic may change it).
- `docs/legal/clinic-2026-11/04-takedown-verfahren.md`, "Was fehlt" point 1 and the case flow step 4: built, kind `erase`, with the key, speaker and `text_sha256` rules; and a new required step after the rebuild: search the export and the site for the name and passages (R3, D5).
- `docs/stable-ids.md`: schema 18, export format 30, `withheld_contributions.id`.
- `CONTEXT.md` (withheld Rede), `docs/data-methods.md:63`, TODOS.md line 1962 ("Gap the draft found").
- README's version prose (`README.md:311` already says speech rule 16; fix to the new value).

## Tests (test first)

In `tests/test_withholding.py` or a new `tests/test_erase.py`, on fixtures already in `tests/fixtures/`:
- an `erase` entry on a TOP Rede: the unit leaves `speeches`, the withheld row has reason `erased`, NULL text and all counts, its turns (one per marker) have NULL text, every other unit's report is byte-identical to the run without the entry;
- a split part (the outer Rede stays), with `text_sha256`;
- an erased stored Rede with two same-asker Zwischenfragen (fixture 20/21): the turns keep markers 3, 5 and 7 as withholding does, all text-free;
- D7 (21/43): an entry for the procedural source `ID214301700` alone refuses and names the target `ID214301600`; with both entries it passes and neither text, nor any diagnostic text or evidence, survives;
- a `merged_zwischenfrage` inside an erased Rede does not trigger the D7 refusal;
- an `erase` entry on a unit a located refusal already withholds: one record, reason `erased`, no text;
- a position-built key whose `text_sha256` does not match (a `fragestunde:` key shifted by two onto a turn of the same person) stops the run and prints the new value;
- (Beiträge) a nested Zwischenfrage, an annex Rede and a Fragestunde turn each land in `withheld_contributions`, never in `withheld_units`; `withheld_rede_count` does not move; an erased Kurzintervention `<rede>` goes there too;
- (Beiträge) an erased annex Rede on a whole protocol leaves the cut status unchanged and adds no unprinted entry (D7);
- (D8) a guest Ansprache with an empty `redner_id` entry; a `dip:` speaker's erased first Rede binds `erste-reden`, so the speaker's later Rede is not a debut; an entry with the wrong identity stops the run;
- the validator refuses: a `reason` outside the pattern, an `erase` + `withhold` pair, a position-built key without `text_sha256`, a malformed hash;
- a Rede withheld and the same Rede erased carry identical `char_count`, `word_count` and `nested_word_count`;
- `erased_rows_with_text` finds a text in each of the three tables; the gate fails and the export refuses on it; the gate's no-Redner-ID check passes an erased guest row and fails an erased row with neither identity nor empty entry;
- (D10) `withheld_changes` lists a key whose reason went from `reviewed` to `erased`, and back; `withheld_cap_problem` counts it; `CHANGES.md` renders the section with nothing added or released;
- the dictionary's `reason` meaning names every code of `WITHHELD_REASONS`, beside the existing equality test (`:473-477`); `tests/withheld_assert.py:29` uses the constant and treats `erased` as list-driven.

## Verification on real data

1. Replay a clone of the reference store on this branch's main base (`--offline --repersist`); store gate green; `compare_store_values` against the same replay without the change: nothing moves.
2. `scripts/check_withhold_one.py --kind erase` (new mode): erase one unit per TOP in every held Sitzung, and a Beitrag as well as a Rede where the TOP has one (D2 caveat). Parse each Sitzung once with one erasure per TOP; only a Sitzung that refuses is re-run TOP by TOP, so an expected D7 refusal does not hide the other TOPs (review, Performance 1). Every other unit unchanged, or a named D7 refusal. Report the count of D7 refusals (premise P8).
3. Pick one real Rede and one real Fragestunde turn, add `erase` entries on the clone, replay, export. Take a distinctive sentence from each and search the whole export directory and the site build for it: the SQLite file bytes, every CSV, DATA.md, every HTML page, every report JSON. Zero hits. Also search for the speaker's surname plus two short passages, as the case flow will (R3, D5). `compare_store_values` shows exactly those units moved from stored to withheld.
4. Remove the two entries again before committing; the shipped list holds no `erase` entry.

## Review checklist

Apply `docs/agents/review-checklist.md` to the build; list the checks it names for parser, export and gate changes in the build's record.

# Results

Built on branch `claude/recursing-curie-5e2b80` from main `ffbaff1` (2026-11-29). Speech rule 19 → 20, schema 17 → 18, export format 29 → 30 (checked against `origin/main`, still at `ffbaff1`). The demo fixture `tests/fixtures/demo-report-21-84.json` is re-extracted: only `speech_kinds_version` and an empty `xml_withheld_contributions` changed. Full suite: 3,069 tests green (2 skipped), uv CPython 3.13.18. No `erase` entry ships: `scripts/reviewed_units.json` is unchanged.

## How the build differs from the design

- **A Beitrag `<rede>` with another speaker's turn in it.** The design did not say what an erased Kurzintervention, Erwiderung or Befragung turn does with a turn printed inside it. The first build refused it. The corpus run (below) found 8 such Befragung turns in 806 Sitzungen. Now the host's own words are erased and the inner turn stays the stored Beitrag it is, unchanged (requirement 5); only a host whose inner turn no rule reads, so that a located refusal would withhold it whole with that turn's text, still refuses. Test: `test_an_erased_beitrag_rede_keeps_the_other_speakers_turn_stored` (18/84 `ID1808400600`).
- **`text_sha256` stands exactly on a position-built key**, and is refused on a plain `<rede>` id, so an entry has one shape per key. Position-built is every key but a plain `<rede>` id; `N<n>`, `M<n>` and `A<n>` count as position-built.
- **`dip_person_id`** is written for any withheld Rede whose speaker carries one, not only an erased one. No stored row had one before (the gate required a Redner-ID of every withheld Rede), so nothing moves, and the binding is right for both.
- **`erste-reden` stays at version 4.** The metric binds `withheld_units.dip_person_id` as well as the Redner-ID; no row before schema 18 carries one, so no v4 figure moves, and a bump would have rewritten every stored fact's `metric_version`.
- **The release trail** adds `withheld_reason_changed`, `withheld_beitraege_added` and `withheld_beitraege_released` to `changes.json`; `CHANGES_FORMAT` stays 1 (pre-release, nothing reads an older one).

## Real data (reference store `.context/dip-pulse-site`, 806 Sitzungen)

Clones in the session scratchpad: `base` replayed `--offline --repersist` with main `ffbaff1`, `branch` with this branch, both exit 0.

1. **No entry, nothing moves.** `compare_store_values base branch --cohort all`: every table's row count, every figure, both page counts and all 1,944 fact values are equal. `withheld_contributions` is new and empty (unavailable → 0). Reden 61,104, Beiträge 46,510, withheld units 99 on both sides.
2. **Store gate** (`validate_store_gate.py`) on a clone of `branch`, final code: all 22 checks pass (`all_passed: true`), among them the new `no_erased_text` and `no_erased_beitrag_counted` and the widened `every_withheld_rede_has_a_redner_id`; counts 806 protocols, 61,104 Reden, 99 withheld units (85 `refused_nested_contribution`, 14 `reviewed`), 0 erased Beiträge.
3. **`check_withhold_one.py --kind erase`** over the 806 cached XMLs (8 min 40 s): 6,441 Reden (the middle one of each TOP) and 3,877 Beiträge (one per TOP, plus one outside any TOP) erased, 0 failed checks. **Premise P8:** the D7 rule refused once, 21/66 `ID216607300`, a Kurzintervention whose reply went into the Erwiderung `ID216607400` (`merged_erwiderung`). The first run, before the Befragung change above, also refused the 8 Befragung turns (18/25, 18/35, 18/99, 18/169, 19/106, 19/145, 19/151, 21/107).
4. **Two real erasures** on a clone of `branch` (entries only in a scratch copy of the code, register number 2026-901): the Rede 21/41 `ID214105500` (Dr. Christoph Birghan, AfD, 703 words) and the Fragestunde question 21/33 `fragestunde:3:1` (Tobias Matthias Peterka, AfD, 42 words, `text_sha256` `3f58020284a3bfc8`). Replay exit 0; the run summary named the newly withheld Rede. `compare_store_values branch erased`: exactly these two moved. Reden 61,104 → 61,103 (AfD 7,209 → 7,208), characters of 21/41 299,926 → 294,750 (−5,176, the Rede's own words), `fragestunde_frage` 9,992 → 9,991, `withheld_units` 99 → 100 (reason `erased`, 703 words), `withheld_contributions` 0 → 1 (42 words); no vote, fact value or winner moved.
5. **Search** (`search.py` in the scratchpad: every export file, gz decompressed, the build store's bytes, every report JSON, every HTML page and the other JSON in `data/`), for one distinctive sentence and two short passages of each unit:

   | needle | before | after |
   |---|---|---|
   | Rede, sentence („Geografische Herkunftsangaben sind eine Art kollektives Eigentumsrecht …“) | 10 | **0** |
   | Rede, passage „Schwarzwälder Schinken, Solinger Messer oder Berchtesgadener Holzschnitzerei“ | 10 | **0** |
   | Rede, passage „ein neues Kapitel der Bürokratiegeschichte schreiben“ | 10 | **0** |
   | Frage, sentence („um den Bürger in Anbetracht der … Heizperiode zu entlasten“) | 7 | **0** |
   | Frage, passage „konkrete energiepolitische Maßnahmen auf den Weg“ | 8 | 1 |
   | Frage, passage „Unsicherheit-bei-der-Waermewende“ | 7 | 1 |
   | surname „Birghan“ | 1,397 | 1,394 |
   | surname „Peterka“ | 10,378 | 10,377 |

   Before, the Rede also stood in `bills/bill-324745.html` and `data/bills.json` (the bill pages quote the debate's Reden); both are rebuilt from the reports and hold it no more. The one hit left for each Frage passage is `data/dip-vorgang-cache.json`, DIP's own Vorgang record of the written question (DIP prints it with other wording, so the full sentence does not match): cached source data, case D of the takedown draft, in no export file and on no page. The build store holds none of the passages, not even in free pages. The surnames stay by design (owner decision 2: an erased unit keeps its speaker), in the erased row and in the person's other units. Their counts move both ways: the name leaves the erased text and the pages that showed the unit (site pages 427 → 421 for Birghan) and enters the new rows' speaker field (export files 90 → 93).
6. The two entries existed only in the scratch copy of the code; the shipped list holds no `erase` entry.

## After the code review of `919959b` (2026-11-29, owner approved)

- **Datenschutz page narrowed.** It said a granted erasure removes the text „aus allen Daten und Seiten“; under the documented deploy, `data/xml/` (the source text) and `data/dip-vorgang-cache.json` ship too. It now says: from the published dataset and from the pages of this site, and the Bundestag's own Plenarprotokoll stays public at the source. Deploy setup unchanged (TODOS (d)).
- **D7 refuses nothing** (see D7, "Amended"): `MOVED_OUT_TREATMENTS` is empty. **Premise P8, re-measured:** `check_withhold_one.py --kind erase` over the 806 cached XMLs: 6,441 Reden and 3,878 Beiträge erased, 0 failed checks, 0 named refusals. Before: 3,877 Beiträge and 1 D7 refusal (21/66 `ID216607300`, now erased with one entry, hence +1). No resumed Rede is among the corpus check's picks, so 21/43 is covered by the unit test, not the corpus run.
- **Reason meaning test written:** `test_the_reason_meaning_names_every_code` checks the dictionary's `reason` meaning names every code of `WITHHELD_REASONS` with its text.
- **Deferred to TODOS.md** (section "Text-free withholding (ADR 0007)"): (e) the Redner-ID gate passes any withheld Rede with `dip_person_id`, not only an erased one; (f) the Dossier's Kind notice counts an erased Beitrag against DIP; (g) the codebook unit of `withheld_contributions.reason` lists six codes where only `erased` occurs.

## Review checklist (`docs/agents/review-checklist.md`)

- **1 Sibling path.** The parse covers the online build and the replay in one place (`apply_erasures` inside `parse_protocol_xml`; `build_report` and `reparse_report_xml` both carry `xml_withheld_contributions`). The gate and the export guard read one query (`persist_dip_pulse_store.erased_rows_with_text`). The other readers of report text are rebuilt from the reports (`bills.json`, the Dossier, the a1 diagnostics, which read stored units only), as the real-data search confirms.
- **2 Stale beats fresh.** A replay replaces every XML field of a cached report (`xml_top_fields`, plus the sitting list); an AI summary is built from Reden only and dropped when its source fingerprint changes, which an erased Rede changes.
- **3 Order.** `apply_erasures` visits keys sorted; lists keep their order.
- **4 One key.** The Fragestunde key is built by `validate_dip_protocol.erase_key` and read by `FRAGESTUNDE_POSITION`; `check_withhold_one` uses the builder.
- **5 Absent vs zero.** `dip_person_id` binds only `IS NOT NULL`; the gate's place match uses `IS` for the nullable agenda item.
- **6 Derived columns.** Contribution counts, `withheld_rede_count` and the cut summary are recomputed from the parse; an erased Beitrag is in no Reden count (completeness reads Reden).
- **9 Input shape.** The validator refuses a non-string field, a malformed key, identity or fingerprint, and any reason but the formula (`test_malformed_erase_entries_are_refused`).
- **10 Interrupted run.** No new write path outside the persist transaction; the export guard raises before any file is written.
- **11 Claims.** DATA.md, the Daten captions, `datenschutz.html`, `LICENSE-DATA.md`, ADR 0007, `docs/data-methods.md` and the takedown draft were checked against the code lines above; the figures in this section are from the real-data run.
- **12 Loop cost.** `apply_erasures` is linear in a Sitzung's units and diagnostics and acts only on Sitzungen with an entry; its search over a Sitzung's Beiträge is per entry, and a Sitzung has few.
- 7, 8, 13: not touched (no matcher, no new scanner of source text, no fix commit yet).

# Review record

Target: this plan, `docs/plans/text-free-withholding.md` (`/plan-eng-review`, 2026-11-28), against main `ffbaff1`. The original plan is the text above this heading as committed in `e53ce89`; amendments the review approves are made in place above and listed in the decision ledger.

## Scope record

feature answers: D1 "One PR (recommended)" (adjudicator, 2026-11-28: sequencing only; whether Beiträge are in scope stays the owner's decision 1); structure: A "Original arrangement" (D2, adjudicator, 2026-11-28; caveat: erase mode in `check_withhold_one.py` must isolate each expected refusal per TOP so one refusal does not hide the other TOPs of its Sitzung, and must pick Beiträge too, not only TOP Reden); accepted scope: the plan as written, one PR, export guard and corpus mode kept; pending remedies: R1, R2, R3. Scope Challenge result: scope accepted as-is.

## Scope Challenge

### What already exists

- The `withhold` machinery (ADR 0005): entries in `reviewed_units.json` (`reviewed_units.py:147-250`), digest per Sitzung (`:286-297`) that forces a re-parse, the record builder `withheld_record` (`validate_dip_protocol.py:2621-2643`), `persist_withheld` (`persist_dip_pulse_store.py:1624-1667`), the manifest list and the cap (`release_changes.py:135-191`), the gate checks (`validate_store_gate.py:340-370`) and `check_withhold_one.py`. Erasure reuses all of it; it adds the text-free rule and the closure over moved text.
- D7 is already recorded exactly: every pass-1 move writes a diagnostic with `source_rede_id` and `target_rede_id` (`validate_dip_protocol.py:2833-2840`). A post-parse pass can read the moves from there; it does not need `attachments`, which keeps only the target.

### Findings

1. [CRITICAL] (confidence: 9/10) `scripts/facts.py:407-414`, `scripts/build_dip_pulse_site.py:4777-4785`: every `withheld_units` row is read as a withheld **Rede**. `erste-reden` binds a person's debut to it ("a person's debut is their first Rede in our coverage, stored or withheld"), and coverage divides `w.word_count` by the words of stored Reden ("Withheld own words as a share of all own words of Reden"). The plan's "likely a `unit_kind` column" would put an erased Fragestunde question or Zwischenfrage into both figures unless every reader filters on the column: ADR 0005 rejected exactly that for `speeches` (D2, "every count would have had to filter on it"). Reviewer: Claude (this review).
2. [CRITICAL] (confidence: 9/10) `scripts/stable_ids.py:80`, store probe: Fragestunde turns have no Rede ID (9,907 `fragestunde_antwort` and 9,992 `fragestunde_frage` rows, all with `rede_id` NULL [measured: `.context/dip-pulse-site` store, v0.46.42.0 replay]); their id hashes protocol, TOP index and `sequence`, and `sequence` has moved before (export format 22, `docs/stable-ids.md:3`). The plan keys `erase` "by the id the export publishes", which is a persist-time hash the parser never sees and an operator cannot read. Reviewer: Claude.
3. [CRITICAL] (confidence: 9/10) Plan, "The leak check": a hard refusal on any repeated 12-word window. Measured on the same store: 3,412 of 107,625 units (3.17%) share a 12-word window with another unit of their Sitzung, mostly greeting formulas ("geehrter herr präsident! werte kolleginnen und kollegen! sehr geehrte damen und herren!"); 618 (0.57%) at 16 words, 290 (0.27%) at 20 [measured: `scratchpad/ngram_probe.py`]. The check has no override, so about one erasure in thirty would stop on a formula. One example is a list of victims' names repeated across Reden of 18/... (protocol id 5824): exactly the case where the erased Rede's third party is also named elsewhere, which no automatic closure can decide. Reviewer: Claude.
4. [INFORMATIONAL] (confidence: 8/10) `validate_dip_protocol.py:2986-3059`: a unit can already be in `withheld` when the post-parse pass runs (a located refusal, or a presidium / name refusal). The plan refuses only an `erase` + reviewed `withhold` pair. The pass must also convert a withheld record in place (null its text, paragraphs and turn texts, reason `erased`). Factual correction to shape (b); no behaviour choice.
5. [INFORMATIONAL] (confidence: 8/10) `persist_dip_pulse_store.py:482-501` (`contributions.parent_rede_id`): a stored Rede's nested Beiträge are separate contribution rows. Withholding a Rede today sends them to `withheld_turns` (ADR 0005 "Own words and other speakers' turns apart"). Erasing a stored Rede in the post-parse pass must do the same: its nested Beiträge leave `contributions` and become text-free `withheld_turns`. Factual correction; requirement 2 already says "each turn inside it".
6. [INFORMATIONAL] (confidence: 7/10) `README.md:461` says `data/` ships with the pages and "the whole cache becomes public"; TODOS.md:42 decided `data/` is not deployed wholesale. The report JSONs hold the text of parser-refused Reden and every procedural diagnostic. After this build they hold no erased text, so erasure is safe either way, but a deploy that follows the README would still publish reports and the build store. Belongs to "Site hosting plan"; record it there (TODO, not this PR).
7. [INFORMATIONAL] (confidence: 8/10) A speech-rule bump makes `tests/fixtures/demo-report-21-84.json` stale (Prior learning applied: cut-rule-bump-demo-fixture, confidence 9/10, from 2026-11-27). Add `scripts/extract_demo_fixture.py` to the build's file list if the rule moves.

### Complexity check

Proposed changed files [estimated]: `reviewed_units.py`, `reviewed_units.json` (no entry ships, docstring only if any), `speech_kinds.py`, `validate_dip_protocol.py`, `persist_dip_pulse_store.py` (only with Beiträge), `build_dip_pulse_site.py`, `render_dip_pulse_html.py`, `validate_store_gate.py`, `check_withhold_one.py`, `data_dictionary.json`, `release_changes.py` / `publish_dip_pulse_data.py` (only with Beiträge), demo fixture, 3 to 4 test files, and docs (ADR 0007, ADR 0005, `CONTEXT.md`, `docs/data-methods.md`, `docs/stable-ids.md`, README, the takedown draft, TODOS.md). About 12 code and test files, 8 docs; 1 new function family (the post-parse pass). The gate trips (8+ files).

### Reality rows

| premise | claim | receipt | verdict |
|---|---|---|---|
| P1 | export ships `withheld_units.text` / `withheld_turns.text` | `build_dip_pulse_site.py:5418-5430` (full backup), CSV loop `:5538-5570` | true |
| P2 | `text` is nullable in both tables | `persist_dip_pulse_store.py:439-480` | true |
| P3 | NULL already means empty text | `persist_dip_pulse_store.py:185-189` | true |
| P4 | D7 moves are recorded with source and target | `validate_dip_protocol.py:2833-2840` | true |
| P5 | a `withhold` entry cannot name an annex Rede or Fragestunde turn | `validate_dip_protocol.py:3136-3140` | true |
| P6 | coverage reads stored `word_count`, not text | `build_dip_pulse_site.py:4779-4781` | true |
| P7 | about 40% of units are Beiträge out of reach | store probe: 46,000 of 107,625 units with text | true (43%) |
| P8 | D7 rules fire on "a handful of Sitzungen" | not counted | unverified |

unverified=1

REALITY: premise-table finding P8 unverified (count D7 moves in the build) scripts/validate_dip_protocol.py:2929-2940
REALITY: already-done pass origin/main ffbaff1 has no erase or text-free change in the named files scripts/reviewed_units.py:147
REALITY: surface-check pass `--offline --repersist` and `--confirm-withheld` exist scripts/build_dip_pulse_site.py:2108 scripts/publish_dip_pulse_data.py:597
REALITY: binding-decisions pass owner decision 7 (amended 2026-11-28) and ADR 0005 D2 bind; the plan's unit_kind column reintroduces D2's rejected flag (finding 1) TODOS.md:65
REALITY: numbers finding 12-word repeats 3.17% measured by scratchpad ngram_probe.py over the store tables scripts/persist_dip_pulse_store.py:482-501; Beiträge share 43% from the same store scripts/persist_dip_pulse_store.py:482
REALITY: deferred-asks pass the takedown draft's "Was fehlt" points 2 (reason) and 1 (moved text) are in; points 3 to 7 are out of scope by name docs/legal/clinic-2026-11/04-takedown-verfahren.md:44
REALITY: pr-count pass one PR, default one per wave as no ship policy file exists; commit e53ce89

## 1. Architecture review

### Two shapes

- (a) At emission, per path: six emitting paths each check the entries.
- (b) One post-parse pass `apply_erasures(report, entries)`: one function sees every unit, record and diagnostic of the Sitzung.

Pick: (b). It hides the whole erasure policy (which unit, text-free record, turn handling, diagnostic scrub, D7 rule, Beitrag table) behind one call; (a) spreads the same policy over six paths, each a place an agent would copy from the nearest example. (b) can see the D7 source because the diagnostics carry it (`validate_dip_protocol.py:2833-2840`).

```
parse_protocol_xml(xml, reviewed)
  ├─ pass 1 per TOP: procedural, resumed, D7 moves ──► diagnostics (source, target, text)
  ├─ pass 2 per TOP: emit speeches / contributions / withheld (incl. located refusals)
  ├─ annex, Fragestunde, Befragung units
  └─ apply_erasures(report, erase entries)          ◄── new, last step
        ├─ match key ──► not found ─────────────────► ReviewedUnitsError (stale entry)
        ├─ speaker / word_count differ ─────────────► ReviewedUnitsError (drifted entry)
        ├─ D7: merged_rede / merged_erwiderung diagnostic with this source
        │      and a target with no erase entry ───► ReviewedUnitsError naming the target
        ├─ Rede (stored or already withheld) ──► withheld record, reason erased, text None,
        │      paragraphs [], nested Beiträge ──► turns with text None
        ├─ Beitrag ──► withheld_contributions record, text None
        └─ every diagnostic naming the unit ──► text None, evidence None
report JSON written ──► persist ──► store ──► gate (no text on erased rows)
                                         └──► export (guard: no text on erased rows)
```

`reparse_report_xml` takes the output of `parse_protocol_xml` (`validate_dip_protocol.py:5091`, `:5588`), so one call inside `parse_protocol_xml` covers the online parse and the offline replay; the plan's "and in `reparse_report_xml`" is dropped (factual correction).

### Red flags

1. [INFORMATIONAL] (confidence: 8/10) Hand-synced list (flag 8): "an erased row carries no text" is checked by the gate and by the export guard, over three tables. A fourth table added later would reach one check and not the other. Fix: one function in `persist_dip_pulse_store.py`, the owner of the tables, e.g. `erased_rows_with_text(conn)`, reading the tables from one tuple; the gate and `_run_export` call it. Part of D2's approved arrangement; no new choice.
2. [INFORMATIONAL] (confidence: 7/10) The reason code `erased` appears in `speech_kinds.WITHHELD_REASONS`, the parser's derived copy (`validate_dip_protocol.py:2608-2610`), the dictionary and `tests/withheld_assert.py:29`. The first three are pinned equal by `tests/test_withholding.py:473-477`; the fourth is not. Use the constant, not the string, in `withheld_assert.py`.

No other flag: one owner per table (persist), no pass-through, `erase` and `withhold` are two kinds with different meanings, not two ways to do one task.

### Production failure per new path

- A parser change moves a Fragestunde turn: the speaker or `word_count` check stops the run with the entry named (D4). Clear error.
- A parser change splits a Rede differently (`ID…:n` changes): the entry matches nothing and the run stops (existing stale-entry rule, `:3136-3140`). Clear error.
- An `erase` entry is added but the store is not rebuilt: facts, export and pages refuse a store whose reviewed digest differs (ADR 0005 "The list and the store"). Clear error.

Dispositions: finding 1 accepted (implementation of D2), finding 2 accepted (implementation), the call-site correction recorded.

## 2. Code quality review

1. [INFORMATIONAL] (confidence: 9/10) `scripts/reviewed_units.py:191-197` requires every key of an entry to be a non-empty string; D4 adds `word_count` (a number) and an empty `redner_id` for read-out Fragestunde questions. The validator needs a per-kind type rule for these two, not a blanket string check. Implementation of D4.
2. [INFORMATIONAL] (confidence: 8/10) `scripts/data_dictionary.json:1752`: the `reason` meaning already lacks `unreviewed_name_speaker`; only `unit` is test-pinned. In the plan's docs list; extend the existing test to pin the meaning's code list too, so `erased` cannot drift the same way.
3. [INFORMATIONAL] (confidence: 7/10) `withheld_record` (`validate_dip_protocol.py:2621-2643`) computes counts from the text. The erased record must take its counts from the same function before nulling, not recompute them, so a withheld and an erased record of one Rede carry identical counts. Test in Section 3.

Shared code: the only candidate is red flag 1 (one query for gate and export). Callers: `validate_store_gate.py` (proposed check, near `:340-370`) and `build_dip_pulse_site._run_export` (proposed guard, near `:5418`); both proposed, from requirement 6 and D2. Removed: none; added about 15 lines in one place instead of about 2 x 12; saving about 10 lines and one drift risk [estimated].

Dispositions: 1 to 3 accepted as implementation of approved choices.

## 3. Test review

Framework: Python `unittest`, run as `uv run --python 3.13 python -m unittest discover -s tests` (one file: `-p test_x.py`; Prior learning applied: poliwatch-single-test-file, confidence 9/10, from 2026-11-27).

```
CODE PATHS                                                         
[+] reviewed_units._check (erase kind)                             
  ├── [GAP] reason outside the fixed pattern ──► refused            
  ├── [GAP] erase + withhold on one unit ──► refused                
  ├── [GAP] word_count not a positive int ──► refused               
  └── [GAP] empty redner_id outside a fragestunde: key ──► refused  
[+] apply_erasures                                                 
  ├── [GAP] TOP Rede ──► withheld, text None, counts kept, others byte-identical
  ├── [GAP] split part ──► outer Rede stays                          
  ├── [GAP] stored Rede with nested Zwischenfrage ──► turn, text None
  ├── [GAP] unit already withheld (located refusal) ──► one record, erased
  ├── [GAP] Beitrag (Zwischenfrage, annex, Fragestunde) ──► withheld_contributions; withheld_rede_count unchanged
  ├── [GAP] key not found ──► stale-entry error                     
  ├── [GAP] speaker / word_count differ (shift by two) ──► error     
  ├── [GAP] D7 source, target unlisted ──► error naming target; both listed ──► passes, no text
  ├── [GAP] merged_zwischenfrage inside erased Rede ──► no D7 error  
  ├── [GAP] diagnostics naming the unit ──► text and evidence None   
  └── [★★★ TESTED] no erase entry ──► reports unchanged (existing withholding tests + corpus compare)
[+] persist / store                                               
  ├── [GAP] withheld_contributions rows, text NULL                  
  └── [GAP] withheld record counts == erased record counts (same Rede)
[+] gate + export (shared query)                                   
  ├── [GAP] erased row with text in any of 3 tables ──► gate fails  
  ├── [GAP] same ──► export refuses                                 
  └── [GAP] erased Beitrag also in contributions ──► gate fails      
[+] release                                                       
  └── [GAP] manifest lists erased Beiträge; publish reconciles them with the CSV
[+] dictionary / reasons                                           
  └── [★★ TESTED] WITHHELD_REASONS == parser copy == dictionary unit (:473-477); [GAP] meaning lists every code

OPERATOR FLOWS (no UI; the "user" is the operator running a case)
  ├── [GAP] [→E2E] add entry ──► --offline --repersist ──► export ──► search name + passages ──► zero hits (verification 3)
  └── [GAP] [→E2E] corpus run check_withhold_one --kind erase: refusals isolated per TOP (verification 2)

COVERAGE: 2/24 paths tested  |  QUALITY: ★★★:1 ★★:1  |  GAPS: 22 (2 E2E)
```

Every GAP is in the plan's "Tests (test first)" list after the amendments, except three added here: the validator's type rules (Code quality 1), counts identical between a withheld and an erased record (Code quality 3), and the dictionary meaning pinned (Code quality 2). These are proof of approved behaviour (D3, D4), so they join the list without a new choice.

Regression contract (carried forward, approved in the plan as written, verification step 1): with no `erase` entry, every report and every store row equals the speech-rule-19 output apart from the rule number; `compare_store_values` shows no move. No new question needed.

Value cards for the critical paths are in the Test Plan artifact (`~/.gstack/projects/<slug>/luca-claude-text-free-withholding-eng-review-test-plan-*.md`).

Tests made obsolete: none. `test_moved_text_follows_the_d7_rule` stays (it covers `withhold`, which keeps the moved text by ADR 0005 D7).

Dispositions: the three added tests accepted as required proof.

## 4. Performance review

1. [INFORMATIONAL] (confidence: 7/10) `check_withhold_one.py --kind erase`: D2's caveat (one refusal must not hide the other TOPs) read literally means one parse per TOP. About 6,474 TOPs hold Reden in 806 Sitzungen [measured: reference store], so 6,474 parses instead of 806, at an unmeasured time per parse [estimated: hours]. Fix inside the approved arrangement: parse each Sitzung once with one erasure per TOP; only a Sitzung that refuses is re-run TOP by TOP. Same coverage, about 806 parses plus the refusing Sitzungen.
2. `apply_erasures` is linear in the units and diagnostics of one Sitzung and runs only for Sitzungen with entries; no measurable cost on a normal build.

Dispositions: 1 accepted (implementation of D2's caveat).

## Decision ledger

### R1: where an erased Beitrag is stored
Finding: 1, CRITICAL, 9/10, `scripts/facts.py:407-414` and `scripts/build_dip_pulse_site.py:4777-4785`, Claude.
Plan baseline: "likely a `unit_kind` column and schema 18" in `withheld_units` (original proposal, not approved).
Runtime evidence: `erste-reden` and the coverage share read every `withheld_units` row as a withheld Rede (static read).
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R1 table for erased Beiträge | `unit_kind` column (proposal) | new table `withheld_contributions` (text-free columns as `withheld_units` minus Rede-only ones, plus `kind`), schema 18; `withheld_units` stays Reden only | `unit_kind` column on `withheld_units`; every reader (erste-reden, coverage, completeness, manifest, gate) filters on it |
| R2 key for a Fragestunde turn | pending | pending | pending |
| R3 leak check | pending | pending | pending |
| Decision 1 (owner) | pending | pending | pending |
Question D3:
D3 — Store an erased Beitrag in its own table or in withheld_units?
Header: Beitrag table
Options:
A) Own table (recommended)
New withheld_contributions table, text-free, schema 18; withheld_units stays Reden only.
B) unit_kind column
Add unit_kind to withheld_units and filter in erste-reden, coverage, completeness, manifest and gate.
State: approved
Actual answer: A "Own table (recommended)" (adjudicator, 2026-11-28), conditional on owner decision 1 including Beiträge.
Accepted scope: a `withheld_contributions` table (schema 18) for erased Beiträge, text-free, carrying the Beitrag's `kind` and parser key; `withheld_units` stays Reden only. The gate, the manifest list and its reconciliation, the release cap, `compare_store_values.py` and `compare_cpp_bt.py` cover the new table; erased Beiträge stay out of the report's `withheld_rede_count` (completeness reads that count, not the table).
History: none

### R2: how an `erase` entry names a unit without a Rede ID
Finding: 2, CRITICAL, 9/10, `scripts/stable_ids.py:80`, store probe, Claude.
Plan baseline: "keyed by the id the export publishes" (original proposal).
Runtime evidence: 19,899 Fragestunde turns have `rede_id` NULL; their export id hashes protocol, TOP index and `sequence`, which moved in export format 22.
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R2 key | export id hash | the parser's key: `rede_id` where the unit has one (TOP Rede, split part, `nested:…`, annex key, Kurzintervention, Erwiderung), else `fragestunde:<TOP index>:<sequence>`; the entry's `redner_id` must match the unit's speaker, so a moved position stops the run | the export id hash; the erasure is applied at persist, where the hash exists |
| R1 | pending | pending | pending |
| R3 | pending | pending | pending |
Question D4:
D4 — How does an erase entry name a Fragestunde turn, which has no Rede ID?
Header: Turn key
Options:
A) Parser key (recommended)
rede_id where present, else fragestunde:<TOP index>:<sequence>; redner_id must match the speaker or the run stops.
B) Export hash ID
Name the unit by its exported id and apply the erasure at persist.
State: approved
Actual answer: A "Parser key (recommended)" (adjudicator, 2026-11-28), conditional on owner decision 1 including Beiträge; with two corrections.
Accepted scope: an `erase` entry names a unit by `rede_id` where it has one, else by a new key `fragestunde:<TOP index>:<sequence>` (the parser emits no such key today; it is added for this). Every `erase` entry also carries the unit's `word_count`; the run stops when the speaker or the word count of the named unit differs, because askers and answerers take repeated turns and a two-place shift can land on another turn of the same person. A Fragestunde question read out with no `redner_id` is named with `redner_id` empty and matched on the key and `word_count` alone; the validator allows the empty value only for a `fragestunde:` key.
History: `word_count` superseded by `text_sha256` (D9); the empty-`redner_id` rule widened by D8.

### R3: the 12-word leak check
Finding: 3, CRITICAL, 9/10, plan "The leak check", measured repeat rates, Claude.
Plan baseline: hard refusal on any 12-word window of the erased text found in another unit or diagnostic of the Sitzung (original proposal).
Runtime evidence: 3.17% of units share a 12-word window in their Sitzung, 0.57% at 16, 0.27% at 20; greeting formulas dominate.
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R3 leak check | refuse at 12 words, no override | drop the parse-time check; D7 is caught exactly by the diagnostics rule; the takedown draft's case flow gains a step: search the release for the person's name and the passage, and decide each other hit as a case of its own | refuse at 20 words, with an `allow_repeat` field on the entry naming the other unit |
| R1 | pending | pending | pending |
| R2 | pending | pending | pending |
Question D5:
D5 — Drop the 12-word leak check, or keep it at 20 words with an override?
Header: Leak check
Options:
A) Drop, add search step (recommended)
No parse-time leak check; D7 moves caught by the diagnostics rule; the takedown draft's case flow gains a search step.
B) Refuse at 20 words
Parser refuses on a 20-word repeat unless the entry's allow_repeat names the other unit.
State: approved
Actual answer: A "Drop, add search step (recommended)" (adjudicator, 2026-11-28).
Accepted scope: no parse-time leak check. The D7 refusal reads the diagnostics with a `target_rede_id` whose treatment is `merged_rede` or `merged_erwiderung` (`validate_dip_protocol.py:2931`, `:2939`), not `merged_zwischenfrage`, which also carries a target but stays inside its own Rede (`:3048-3049`). The takedown draft's case flow and the verification make a search a required step on the rebuilt export and site before publishing: the person's name and several short passages of the erased text. Residual risk, recorded under failure modes: a future rule that copies text into another unit without a diagnostic would not be caught by the build.
History: none

## Outside voice (Codex, `gpt-6.1-sol`, completed)

Six findings, each checked against the code by the parent reviewer:
- O1 High, confirmed: the D7 source `ID214301700` (21/43) is procedural and emits no unit (`validate_dip_protocol.py:3062`); the plan's test named the target as the source. The existing pass-2 `withhold` path can name it (`tests/test_withholding.py:149-153`), the post-parse pass cannot.
- O2 High, confirmed: `protocol_cut.py:275-279` counts written Reden from `contributions` and `withheld` only; an erased annex Rede in `withheld_contributions` would vanish from that count and could mark a whole protocol cut.
- O3 High, confirmed: units without a Redner-ID exist (a `dip:` identity, `tests/test_name_speakers.py:82`; guest Ansprachen, `validate_dip_protocol.py:1353`); the plan's entry contract and the gate (`validate_store_gate.py:360-370`) make them impossible to erase.
- O4 Medium, confirmed in reasoning: a same-speaker turn with an equal word count passes D4's checks.
- O5 Medium, confirmed: `release_changes.withheld_changes` (`:178-191`) compares key sets; `reviewed` → `erased` on one key lists nothing and escapes the cap.
- O6 Medium, confirmed: same-asker Zwischenfragen are merged into one contribution (`:3040-3049`), so converting emitted contributions loses the per-marker turns withholding keeps.

### R4: how a TOP Rede or split part is erased (O1, O6)
Finding: O1 and O6, High/Medium, Codex, confirmed by the parent.
Plan baseline: D-chosen shape (b), the post-parse pass finds the Rede among emitted records (Architecture, not separately approved beyond the plan text).
Runtime evidence: procedural sources emit no record; merged Zwischenfragen lose markers.
Comparison grid:
| Choice | Current | A Apply | B Keep | C Investigate | D Defer |
|---|---|---|---|---|---|
| R4 mechanism for TOP Reden and split parts | post-parse pass finds the emitted record | `erase` entries for a TOP `<rede>` or split part join the pass-2 reviewed path (`:2742`, `:2986-2999`) and are withheld there with reason `erased`, per-marker turns as today; the post-parse pass then nulls text, scrubs diagnostics, applies D7 and handles Beiträge | as planned | bounded: trace both paths on 21/43 and 20/21, no build | leave O1/O6 open |
Question D6:
D6 — Erase TOP Reden through the existing withhold path instead of the post-parse pass?
Header: Reden path
Options:
A) Apply (recommended)
Erase entries for TOP Reden and split parts join the pass-2 reviewed path with reason erased; the post-parse pass nulls text, scrubs diagnostics, applies D7, handles Beiträge.
B) Keep
Post-parse pass finds every erased unit among emitted records, as written.
C) Investigate
Trace both paths on 21/43 and 20/21 with a scratch parse, then return to this choice; no build.
D) Defer
Leave O1 and O6 open in the plan.
State: approved
Actual answer: A "Apply (recommended)" (adjudicator, 2026-11-28).
Accepted scope: `erase` entries naming a TOP `<rede>` or split part join `reviewed_entries` in pass 2 (`validate_dip_protocol.py:2742`) and are withheld at `:2986-2999` with reason `erased`, before same-asker merging, so per-marker turns are built as today; the speaker and count checks run there. A resumed Rede's own text is emptied (`:2956`), so its count is 0 and must be accepted. A Kurzintervention or Erwiderung `<rede>` withheld this way is a Beitrag: with Beiträge in scope its erased record goes to `withheld_contributions` (D3), never to `withheld_units`; a procedural source stays in `withheld_units`, as a withheld one does today. `apply_erasures` then nulls text and paragraphs of every `erased` record and its turns, scrubs diagnostics, applies the D7 rule, and handles Beiträge outside TOP `<rede>` elements (nested, annex, Fragestunde).
History: none

### R5: the cut rule and erased written Reden (O2)
Comparison grid:
| Choice | Current | A Apply | B Keep | C Investigate | D Defer |
|---|---|---|---|---|---|
| R5 cut reconciliation | reads contributions + withheld | `protocol_cut` counts erased written Reden too (from the report's erased-Beiträge list), test with an erased annex Rede on a whole protocol | plan says cut needs nothing | bounded trace | open |
Question D7:
D7 — Make the cut rule count erased written Reden?
Header: Cut rule
Options:
A) Apply (recommended)
protocol_cut counts erased written Reden from the report's erased-Beiträge list; test with an erased annex Rede on a whole protocol.
B) Keep
Plan's statement that the cut rule needs nothing stands.
C) Investigate
Trace the cut rule's inputs, bounded to reading; then return to this choice.
D) Defer
Leave O2 open in the plan.
State: approved
Actual answer: A "Apply (recommended)" (adjudicator, 2026-11-28), conditional on owner decision 1 including Beiträge.
Accepted scope: `protocol_cut` counts erased written Reden (from the report's erased-Beiträge records, with and without a TOP) where it counts stored and withheld ones (`protocol_cut.py:275-279`). Each erased record keeps its kind (`would_be` or `kind` = `zu_protokoll`) and `speaker.display_name`, because the unprinted list (`:280-290`) matches by surname. Test: an erased annex Rede on a whole protocol leaves the cut status unchanged and adds no unprinted entry. No cut-rule bump while results without erasures do not change.
History: none

### R6: units without a Redner-ID (O3)
Comparison grid:
| Choice | Current | A Apply | B Keep | C Investigate | D Defer |
|---|---|---|---|---|---|
| R6 identity contract | `redner_id` required, empty only for `fragestunde:`; gate fails on an erased Rede with no Redner-ID | the entry's `redner_id` must equal the unit's own identity, `dip:…` included, and may be empty exactly when the unit has none (guest, read-out question); the gate's no-Redner-ID check exempts an `erased` row whose unit had none, which binds no one correctly since such a speaker has no Person | as planned | bounded | open |
Question D8:
D8 — Let erase entries name speakers who have no Redner-ID?
Header: No Redner-ID
Options:
A) Apply (recommended)
Entry's redner_id equals the unit's own identity (dip: included) or is empty exactly when the unit has none; gate exempts an erased row whose unit had none.
B) Keep
redner_id required (empty only for fragestunde: keys); gate unchanged.
C) Investigate
Count units without a Redner-ID in the reference store, then return to this choice.
D) Defer
Leave O3 open in the plan.
State: approved
Actual answer: A "Apply (recommended)" (adjudicator, 2026-11-28), with one addition.
Accepted scope: the entry's `redner_id` equals the unit's own identity (a Redner-ID or a `dip:` identity) or is empty exactly when the unit has none (guest Ansprache, read-out Fragestunde question); this replaces D4's "empty only for a `fragestunde:` key". An erased Rede of a DIP-identified speaker stores that identity (`dip_person_id` on the erased row: a new nullable column, in the schema 18 change) and `erste-reden` binds it through the speaker's `mps` row, as it binds a Redner-ID, so the erasure cannot post a later Rede as a false debut; test that case. The gate passes an erased row with no Redner-ID only when it carries `dip_person_id` or its entry's `redner_id` is empty (the unit had no identity). Guest Ansprachen and read-out questions apply only if decision 1 includes Beiträge.
History: none

### R7: content check for positional keys (O4; reopens D4's `word_count`)
Comparison grid:
| Choice | Current | A Apply | B Keep | C Investigate | D Defer |
|---|---|---|---|---|---|
| R7 drift check | speaker + `word_count` (D4) | for a positional key (`fragestunde:`, split `:n`) the entry carries `text_sha256`, the first 16 hex of SHA-256 of the unit's own text as the parser emits it, checked before nulling; `word_count` dropped; a text-changing rule then stops the run and the error prints the new value for the operator to confirm | speaker + `word_count` | bounded | open |
Question D9:
D9 — Check a text fingerprint instead of the word count for position-based keys?
Header: Fingerprint
Options:
A) Apply (recommended)
Positional keys (fragestunde:, split :n) carry text_sha256 (16 hex) of the unit's own text, checked before nulling; word_count dropped; the error prints the new value.
B) Keep word count
D4 stands: speaker plus word_count.
C) Investigate
Count same-speaker, equal-word-count turns per sitting, then return to this choice.
D) Defer
Leave O4 open in the plan.
State: approved
Actual answer: A "Apply (recommended)" (adjudicator, 2026-11-28), widened to every position-built key.
Accepted scope: an `erase` entry whose key the parser builds from positions (`fragestunde:<TOP>:<sequence>`, `nested:<rede>:<marker>`, the annex key, a split part `ID…:n`) carries `text_sha256`, the first 16 hex of SHA-256 of the unit's own text as the parser emits it, checked before the text is nulled; a mismatch stops the run and the error prints the new value. `word_count` is dropped from the entry (D4 superseded on this point). A key taken from the XML (`ID…` of a TOP `<rede>`) keeps the speaker check alone, so a resumed Rede with empty text needs no hash. Limits, recorded: two identical turns of one speaker share a hash; the hash, of public source text, is public in git.
History: D4 approved speaker + `word_count` (adjudicator, 2026-11-28); reopened for O4: equal word counts on the same speaker pass.

### R8: release trail for a change of reason (O5)
Comparison grid:
| Choice | Current | A Apply | B Keep | C Investigate | D Defer |
|---|---|---|---|---|---|
| R8 changelog and cap | key-set diff | `withheld_changes` also lists keys whose reason changed to or from `erased` ("erased" section in `CHANGES.md` / `changes.json`), and they count against `WITHHELD_CAP` | key-set diff | bounded | open |
Question D10:
D10 — List a change of reason to or from 'erased' in the release changelog and count it against the cap?
Header: Release trail
Options:
A) Apply (recommended)
withheld_changes also lists keys whose reason changed to or from erased (own section in CHANGES.md and changes.json); they count against WITHHELD_CAP.
B) Keep
Key-set comparison stays as it is.
C) Investigate
Read release_changes.py for other reason transitions, then return to this choice.
D) Defer
Leave O5 open in the plan.
State: approved
Actual answer: A "Apply (recommended)" (adjudicator, 2026-11-28).
Accepted scope: `release_changes.withheld_changes` also returns the keys whose reason changed to or from `erased` against the previous manifest (which stores each reason); `CHANGES.md` and `changes.json` render that section even when nothing was added or released; `publish_dip_pulse_data.withheld_cap_problem` counts those keys and lists them for `--confirm-withheld`, and its "read each in withheld_units" message changes, since an erased row has no text. The erased-Beiträge list is covered the same way if decision 1 includes Beiträge.
History: none

## TODOS.md

- D11 "Add to TODOS.md (recommended)" (answered 2026-11-28): item (d) under "Site hosting plan": the stale deploy sentence in `README.md:455-461` and what the report JSONs and the build store hold. Added on this branch.

Approval readiness: PASS. Checked: R1 (D3), R2 (D4, superseded in part by D8 and D9), R3 (D5), R4 (D6), R5 (D7), R6 (D8), R7 (D9), R8 (D10), D11; scope D1, D2. Every accepted remedy cites its adjudicated answer of 2026-11-28. The regression contract (no `erase` entry, no report or row changes) is carried forward from the plan as written, verification step 1. Owner decisions 1 and 2 are product decisions outside this ledger; both answered yes on 2026-11-29.

## NOT in scope

- An exception to "a release never changes" for published GitHub assets: waits for the clinic's answer (takedown draft "Was fehlt" 4).
- Asking Zenodo to restrict a stable version: the Zenodo upload is not built.
- `tests/fixtures/` XML and git history: case by case, only with an Art. 9 / Art. 10 link (draft "Was fehlt" 6).
- The private case register: outside the repository by design.
- The source XML cache `data/xml/`: the Bundestag's own public record.
- A build check for repeated passages: dropped by D5; the search is a case-flow step.
- The README deploy sentence: TODO (d) under "Site hosting plan" (D11).

## What already exists

Reused, not rebuilt: the `withhold` entry, digest and stale-entry machinery (`reviewed_units.py`); the pass-2 withhold branch with per-marker turns (`validate_dip_protocol.py:2986-2999`, D6); `withheld_record` for counts; the D7 diagnostics with source and target; `persist_withheld`; the manifest list, the cap and `--confirm-withheld`; `check_withhold_one.py`. New: the `erase` kind and its checks, `apply_erasures`, `withheld_contributions`, `withheld_units.dip_person_id`, `erased_rows_with_text`, the reason-transition section of the release changes.

## Failure modes

| New path | Realistic failure | Covered by | Seen by the operator |
|---|---|---|---|
| Entry matching | parser change shifts a position-built key | `text_sha256` check (D9), test | yes: run stops, prints new hash |
| Entry matching | a Rede is split differently, key matches nothing | stale-entry error (existing), test | yes: run stops |
| Pass-2 erase | resumed Rede with 0 words rejected as malformed | D6 note, test on 21/43 | yes: test fails before ship |
| D7 | target left with the moved words | refuse-and-name, test on 21/43 | yes: run stops naming the target |
| D7 | a future rule copies text without a diagnostic | case-flow search (D5) only | **no build error**: residual risk, recorded; not a critical gap because the required search step checks the rebuilt export |
| Persist | erased row stored with text | gate + export guard via one query, tests | yes: gate fails, export refuses |
| Release | reviewed → erased on one key ships silently | D10 transition section, test | yes: changelog section, cap |
| Cut rule | erased written Rede flips a sitting to cut | D7, test | yes: test; in production the cut status stays |
| Facts | erased first Rede of a `dip:` speaker posts a false debut | D8 binding, test | yes: test |

Critical gaps: 0.

## Worktree parallelization strategy

| Step | Modules touched | Depends on |
|---|---|---|
| Entry kind and validator | `scripts/` (reviewed_units), `tests/` | — |
| Parser: pass 2 + `apply_erasures` | `scripts/` (validate_dip_protocol, speech_kinds) | entry kind |
| Store, gate, export guard | `scripts/` (persist, validate_store_gate, build_dip_pulse_site) | parser |
| Facts, cut rule, release | `scripts/` (facts, protocol_cut, release_changes, publish) | store |
| Docs and versions | `docs/`, README, dictionary | all |

Sequential implementation, no parallelization opportunity: every step reads the record shape the step before it defines, and most touch `scripts/` files the others read.

## Implementation Tasks
Synthesized from this review's findings. Each task derives from a specific finding above. Run with Claude Code or Codex; checkbox as you ship.

- [ ] **T1 (P1, human: ~3h / CC: ~15min)** — reviewed_units — `erase` kind, key/speaker/hash/reason rules, per-kind types
  - Surfaced by: D4, D8, D9; Code quality 1
  - Files: `scripts/reviewed_units.py`, `tests/test_withholding.py` or `tests/test_erase.py`
  - Verify: validator tests in the Tests list
- [ ] **T2 (P1, human: ~1d / CC: ~45min)** — parser — erase TOP Reden in pass 2; `apply_erasures` for nulling, diagnostics, D7, Beiträge; `fragestunde:` key
  - Surfaced by: D6 (O1, O6), D5, D3; Scope Challenge findings 4, 5
  - Files: `scripts/validate_dip_protocol.py`, `scripts/speech_kinds.py`, tests
  - Verify: 21/43 and 20/21 tests; `uv run --python 3.13 python -m unittest discover -s tests`
- [ ] **T3 (P1, human: ~1d / CC: ~40min)** — store — `withheld_contributions`, `withheld_units.dip_person_id`, schema 18, `erased_rows_with_text`, gate checks, export guard
  - Surfaced by: D3, D8, D2; Architecture flag 1
  - Files: `scripts/persist_dip_pulse_store.py`, `scripts/validate_store_gate.py`, `scripts/build_dip_pulse_site.py`, `scripts/stable_ids.py`, tests
  - Verify: gate and export tests
- [ ] **T4 (P1, human: ~4h / CC: ~20min)** — facts, cut, release — `erste-reden` binds `dip_person_id`; cut rule counts erased written Reden; reason transitions in changes and cap
  - Surfaced by: D8, D7 (O2), D10 (O5)
  - Files: `scripts/facts.py`, `scripts/protocol_cut.py`, `scripts/release_changes.py`, `scripts/publish_dip_pulse_data.py`, `scripts/compare_store_values.py`, `scripts/compare_cpp_bt.py`, tests
  - Verify: false-debut, cut and release tests
- [ ] **T5 (P1, human: ~3h / CC: ~20min)** — corpus check — `check_withhold_one.py --kind erase`, one parse per Sitzung, per-TOP rerun on refusal, Beiträge picked
  - Surfaced by: D2 caveat; Performance 1; premise P8
  - Files: `scripts/check_withhold_one.py`
  - Verify: run on a replayed clone; report the D7 refusal count
- [ ] **T6 (P1, human: ~4h / CC: ~20min)** — versions and docs — speech rule 20, export format 30, demo fixture, ADR 0007, ADR 0005 pointer, dictionary, DATA.md, Daten page, Dossier, datenschutz, takedown draft, CONTEXT, data-methods, stable-ids, README
  - Surfaced by: "Text that would become false"; finding 7; Code quality 2
  - Files: as listed in the plan
  - Verify: full test suite; demo build
- [ ] **T7 (P1, human: ~3h / CC: ~30min)** — real-data proof — replay, gate, compare, two real erasures, search export and site for passages and name, remove the entries
  - Surfaced by: verification steps 1 to 4; D5
  - Files: none committed (entries removed)
  - Verify: zero hits; `compare_store_values` shows only the two units moved

Effort ratios assumed: features ~30x, tests ~50x, docs ~20x.

## Unresolved decisions

None. Owner decisions 1 and 2 answered 2026-11-29: Beiträge in scope, counts stay public.

## Completion summary

- Step 0: Scope Challenge — scope accepted as-is
- Reality rows: 7/7 applicable rows emitted (`PLAN_REALITY: phase=eng rows=7/7 missing=none verdict=complete`), 1 unverified premise (P8, measured in T5)
- Architecture Review: 2 issues found
- Code Quality Review: 3 issues found
- Test Review: diagram produced, 22 gaps identified (all in the Tests list)
- Performance Review: 1 issue found
- NOT in scope: written
- What already exists: written
- TODOS.md updates: 1 item proposed to user (added)
- Failure modes: 0 critical gaps flagged
- Unresolved decisions: 0 in this review
- Outside voice: Codex (`gpt-6.1-sol`), completed, 6 findings, all confirmed and resolved (D6 to D10)
- Parallelization: 1 lane, 0 parallel / 5 sequential
- Lake Score: 4/5 = answers picking a 10/10 option / answers scored for Completeness (D1 to D4 picked 10/10; D5 picked 9/10)

## Suppressed findings

None below confidence 5.

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Outside Review | Codex `gpt-6.1-sol`, default-on in `/plan-eng-review` | Independent 2nd opinion | 1 | completed | 6 findings (3 High, 3 Medium), all resolved |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 1 | issues_open | 28 issues, 0 critical gaps |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

- **OUTSIDE COVERAGE:** Codex, plan-review phase, completed, 6 findings; each checked against the code and resolved through D6 to D10.
- **CROSS-MODEL:** Claude and Codex agreed on the post-parse pass's reach for emitted units; Codex found what the Claude review missed (procedural D7 source, merged Zwischenfragen, cut rule, units without Redner-ID, equal word counts, reason transitions). No disagreement remains.
- **VERDICT:** no review CLEAR; eng review required. The Eng Review's open issues are mapped work (T1 to T7), not unresolved choices; the plan is ready to implement (owner decisions answered 2026-11-29).

NO UNRESOLVED DECISIONS
