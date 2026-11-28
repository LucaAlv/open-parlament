# Plan: text-free withholding, so an erasure request can be met

Review target: this plan (`/plan-eng-review`). Code read on main `ffbaff1` (v0.46.65.0, speech rule 19, schema 17, export format 29).

Source of the requirement: `docs/legal/clinic-2026-11/04-takedown-verfahren.md`, "Was fehlt", point 1, and TODOS.md "ADR 0003 legal questions: what the research leaves to do". Owner decision 7 of 2026-11-23, amended 2026-11-28: build before the first `--publish`, without waiting for the clinic's answer. If the answer changes the takedown process or the legal bases, this build is adjusted then.

## Why

A reviewed `withhold` entry takes a Rede out of `speeches` and every count, but `withheld_units.text` and `withheld_turns.text` keep its words, and the export ships both tables as SQLite and CSV. For a parser refusal that is right: the dataset says exactly what it holds back. For an erasure request (Art. 17, Art. 21 DSGVO) it does nothing. Until a text-free kind exists, the operator cannot meet such a request, and the takedown draft may only call the process planned.

## What must hold after the build

1. **An erasure entry removes the unit's words from every artefact the project publishes or builds for publishing:** the build store, the distribution SQLite (bytes, not just rows: `VACUUM INTO` already rewrites the file), the CSVs, DATA.md, the site pages, the release manifest and changelog, and the cached report JSONs (`data/plenarprotokoll-*.json`, which today hold `xml_withheld[].text`, `.paragraphs`, `.nested_turns[].text` and `xml_turn_diagnostics[].text` / `.evidence`).
2. **It keeps everything a figure needs and nothing more:** id, Sitzung, TOP, sequence, Redner-ID, speaker name, Fraktion, page, `char_count`, `word_count`, `nested_word_count`, and for each turn inside it the marker, speaker and counts. The Rede counts nowhere, exactly as a withheld one (ADR 0005 "What is withheld", "Facts"); coverage stays right because it reads the stored `word_count`, not the text (`build_dip_pulse_site.py:4779`).
3. **No copy survives elsewhere.** Text that an earlier rule moved out of the erased unit into another one (ADR 0005 D7: `merged_rede`, `merged_erwiderung`) must not stay at its target. Text moved *into* the erased unit (`join_own_words`, loose `attach`) leaves with it, as today.
4. **The public trail names no requester.** `reason` in `scripts/reviewed_units.json` is public in git and is exported as `reason_detail`. For an erasure it is a fixed formula with a register number only.
5. **Every other unit is unchanged** (id, text, speaker, kind, sequence), as `check_withhold_one.py` checks for withholding today, except where requirement 3 forces a change, and then only by refusing (see Design, D7).
6. **A gate proves it** on every build: no erased row or turn carries text, and no report holds text for an erased unit.

## Scope

**In:** a new entry kind in `scripts/reviewed_units.json`, a new reason code, the parser and persist paths, the report JSON, the gate, the export guard, `check_withhold_one.py`, the docs that would become false, and the versions.

**Out** (they stay with the clinic's answer or other TODOs, and the takedown draft already names them): an exception to "a release never changes" for GitHub assets; asking Zenodo to restrict a stable version (Zenodo upload is not built); the 88 XML files in `tests/fixtures/` and git history; the private case register; the source XML cache `data/xml/` (the Bundestag's own public record, case D of the draft). The cut-file rule (`protocol_cut.py`) reads `withheld[].would_be` and no text, so it needs nothing.

## Design (recommended; the review checks it)

### The entry

- New kind `erase` in `reviewed_units.py` (`KINDS`, the docstring), same keys as `withhold` (`ENTRY_KEYS`). An entry naming a unit already named by a `withhold` entry is refused (one decision per unit).
- `reason` must match one fixed pattern, checked by the validator, for example `^Lösch- oder Widerspruchsverlangen nach DSGVO, Az\. [0-9]{4}-[0-9]{3}$`. Free text is refused, so a name cannot slip in.
- The digest (`reviewed_units.digest`) already covers every field, so a new entry makes the affected Sitzung's reports stale and forces `--offline --repersist`, as for `withhold`.

### Which units an entry can name (decision for the owner, below)

Today a `withhold` entry can name only a TOP `<rede>` or a split part `ID…:n`; `validate_dip_protocol.py:3136-3140` refuses an annex Rede (zu Protokoll) and a Fragestunde turn, and a nested Beitrag (Zwischenfrage, Befragung turn) has no way to be named. In the 806-sitting reference store that leaves out zu Protokoll (about 4,000), Fragestunde (about 19,900), Befragung (about 15,700) and Zwischenfragen (about 3,600): roughly 40% of all units with text. An erasure request against a written Rede or a Fragestunde question is plausible, so the recommendation is that `erase` names **any unit with a stable id**, speeches and Beiträge alike, keyed by the id the export publishes (`docs/stable-ids.md`).

Two shapes for the review to choose between:
- **(a) At emission, per path.** Each emitting path (TOP Rede, split part, nested Beitrag, annex Rede, Fragestunde, Befragung) checks the erase entries and diverts the unit into `withheld_units` text-free. Matches how `withhold` works; touches every path; `withheld_units` would need to hold Beiträge (today it holds Reden: `UNIQUE(agenda_item_id, sequence)`, `agenda_item_id NOT NULL`), so likely a `unit_kind` column and schema 18.
- **(b) One pass after the parser.** After `parse_protocol_xml` has emitted all units and diagnostics for a Sitzung, a single function moves each named unit to `withheld_units` with reason `erased`, nulls its text, nulls the text and evidence of every diagnostic whose source or target is that unit, and runs the leak check below. One place to read and test; ids and sequences are already final, so requirement 5 holds by construction. Same table question as (a).

Recommendation: (b), because the guarantee then lives in one function the gate can mirror, and the six emitting paths stay as they are. If the review finds (b) cannot see what it needs (for example the D7 source of an attachment, which `attachments` drops at `:2839`), it records why and takes (a).

### D7: text moved out of the erased unit

`merged_rede` puts a resumed Rede's continuation into the same speaker's previous Rede; `merged_erwiderung` puts a reply printed inside a Kurzintervention into the following Erwiderung (another person's words). Both are applied to the target's text before any withholding (`:2958-2962`), and the pass-1 diagnostics that record them keep the moved words (`:2833-2840`).

Recommendation: **refuse and name.** If an erased unit gave text to another unit, the run stops and names the target, until the list also holds an `erase` entry for the target. Rejected: cutting the moved segment out of the target (changes a stored unit's text and counts, needs the source tracked through `attachments`, and breaks ADR 0005 "Ids, text, speaker and kind of every other unit"); erasing the target automatically (removes a second unit without a recorded decision). The refusal keeps `reviewed_units.json` the single, complete record of what is erased. Cases are rare: the D7 rules fire on a handful of Sitzungen (count them in the build).

### The leak check (at parse, before persisting)

The parser still holds the erased text when it nulls it. It refuses the Sitzung if any other emitted unit's text, or any remaining diagnostic, contains a window of 12 consecutive words of the erased text (window length for the review to set; a quote of a whole sentence by another speaker would trip it, and that is a case the operator should see). This catches D7 paths the refusal above misses and any rule added later.

### Store, report, export

- `withheld_units` / `withheld_turns`: `text` is already nullable. NULL already means "empty" (`clean_wording`, `persist_dip_pulse_store.py:185`; a withheld resumed Rede stores NULL today), so the reason code is the only marker of erasure, never NULL alone.
- The report record for an erased unit carries `text: null`, `paragraphs: []`, each nested turn `text: null`; counts are computed before nulling.
- `_run_export` refuses a store with an `erased` row or turn whose text is not NULL (second guard behind the gate). `publish_dip_pulse_data.withheld_export_problem` keeps working unchanged (it compares keys and reasons).
- Release: an erased unit is a newly withheld one, so it appears in `withheld_reden`, in `CHANGES.md` by key and reason, and counts against `WITHHELD_CAP = 2`. That is intended: the operator confirms it with `--confirm-withheld`.
- Site: the Dossier line for a withheld Rede (`render_dip_pulse_html.py:2050-2069`) names speaker, Fraktion and the reason label and ends "Text und Grund in withheld_units". For `erased` it says the text was removed on request, without the second sentence.

### The gate (`validate_store_gate.py`)

New checks: every `erased` row and each of its turns has NULL text; every `erased` row has a Redner-ID (existing check covers it); the receipt lists `erased` under `withheld_reasons`. If the gate reads reports, also: no `xml_withheld` record with reason `erased` and no diagnostic naming an erased unit carries text or evidence.

## Decisions for the owner

1. **Which units can be erased.** Recommended: any unit with a stable id (about 40% of units are otherwise unreachable). Alternative: TOP Reden and split parts only, and the takedown draft says that an erasure request against a written Rede, a Fragestunde turn or a Zwischenfrage cannot be met. The review gives the cost of each.
2. **Counts stay public.** Recommended: keep speaker, page and word counts of an erased unit (coverage stays honest; a count is not the third party's data). The takedown draft already proposes this.

## Versions (re-check against main right before shipping)

- Speech rule 19 → 20: the parser has a new output path. With no `erase` entry in the list no report changes, so no figure moves.
- Export format 29 → 30: a new reason code in the data dictionary, and possibly a new column.
- Schema 17 → 18 only if `withheld_units` gains a column for Beiträge (shape (a) or (b) with decision 1 as recommended).

## Text that would become false

- `docs/adr/0005-withhold-refused-reden.md` line 7 ("keeps its text and its reason") and "Moved text (D7)". Recommended: a new **ADR 0007, "Erase a unit's text on request"**, and one sentence in ADR 0005 pointing to it.
- `scripts/data_dictionary.json`: `withheld_units` table meaning ("Text und Grund bleiben hier erhalten"), `reason` `meaning` and `unit` (the `meaning` already lacks `unreviewed_name_speaker`; fix both), `text` of both tables.
- DATA.md (`_codebook_withheld`, `build_dip_pulse_site.py:5028`), Daten page (`:5897-5905`, captions `:164`, `:166`), Dossier fallback (`render_dip_pulse_html.py:3219`).
- `datenschutz.html` (`render_datenschutz_page`, Art. 17 at `:13041-13045`): say that an erasure removes the unit's text in the next version, and that published versions stay unchanged (true today; the clinic may change it).
- `docs/legal/clinic-2026-11/04-takedown-verfahren.md`, "Was fehlt" point 1 and the case flow step 4: built, kind `erase`.
- `CONTEXT.md` (withheld Rede), `docs/data-methods.md:63`, TODOS.md line 1962 ("Gap the draft found").
- README's version prose (`README.md:311` already says speech rule 16; fix to the new value).

## Tests (test first)

In `tests/test_withholding.py` or a new `tests/test_erase.py`, on fixtures already in `tests/fixtures/`:
- an `erase` entry on a TOP Rede: the unit leaves `speeches`, the withheld row has NULL text and all counts, its turns have NULL text, every other unit's report is byte-identical to the run without the entry;
- the same for a split part, a nested Beitrag, an annex Rede and a Fragestunde turn (if decision 1 holds);
- a D7 source (the fixture of `test_moved_text_follows_the_d7_rule`, `ID214301600`): the run refuses and names the target; with a second entry for the target it passes and neither text survives;
- the leak check refuses a Sitzung where another unit repeats 12 words of the erased one;
- no diagnostic in the report carries text or evidence of an erased unit;
- the validator refuses an `erase` reason outside the pattern, and an `erase` + `withhold` pair for one unit;
- the gate fails on an `erased` row with text; the export refuses one;
- `WITHHELD_REASONS`, the derived parser copy and the dictionary's `unit` stay equal (existing test, `:473-477`); `tests/withheld_assert.py:29` treats `erased` as list-driven, not a located refusal.

## Verification on real data

1. Replay a clone of the reference store on this branch's main base (`--offline --repersist`); store gate green; `compare_store_values` against the same replay without the change: nothing moves.
2. `scripts/check_withhold_one.py --kind erase` (new mode): erase one unit per TOP in every held Sitzung; every other unit unchanged, or a named D7 refusal. Report the count of D7 refusals.
3. Pick one real Rede and one real Fragestunde turn, add `erase` entries on the clone, replay, export. Take a distinctive sentence from each and search the whole export directory and the site build for it: the SQLite file bytes, every CSV, DATA.md, every HTML page, every report JSON. Zero hits. `compare_store_values` shows exactly those units moved from stored to withheld.
4. Remove the two entries again before committing; the shipped list holds no `erase` entry.

## Review checklist

Apply `docs/agents/review-checklist.md` to the build; list the checks it names for parser, export and gate changes in the build's record.
