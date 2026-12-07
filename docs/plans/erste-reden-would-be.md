# erste-reden counts withheld units known not to be Reden

TODOS.md "erste-reden counts withheld units known not to be Reden" (P2). Base: main 79b6fe8 (v0.48.9.0+). Branch: `claude/erste-reden-would-be-e43100`.

## Problem

`erste-reden` (`scripts/facts.py`, version 4) ranks every `withheld_units` row bound to a person (by Redner-ID, or by DIP person for an erased unit) as an earlier Rede of that person. A withheld unit that would be a Beitrag (a Befragung question, a Zwischenfrage printed as a `<rede>`), a procedural unit, a Rede zu Protokoll or the rest of a Rede stored elsewhere (`own_words`) is no Rede, yet it suppresses the debut of its speaker when it ranks first. The parser knows what each withheld unit would be (`withheld_record["would_be"]`, cut rule 4), but the store drops it: `persist_withheld` writes no `would_be` and the `withheld_units` DDL has no column.

ADR 0005 counts withheld Reden so that a debut is dropped, never posted falsely. So the fix excludes only the units known not to be Reden and keeps the undecided ones:

| `would_be` | counted by erste-reden | why |
|---|---|---|
| `speech` | yes | a withheld Rede (ADR 0005) |
| `unreviewed` | yes | a kind ADR 0004 says must be reviewed first; undecided, so it may be a Rede and must not let a false debut through |
| `beitrag` | no | a Zwischenfrage, Kurzintervention, Erwiderung, Befragung or Fragestunde turn; no Rede |
| `zu_protokoll` | no | the other branches of the speaker set never count a Rede zu Protokoll (`speeches` holds none; `unprinted_contributions` only kind `rede`) |
| `procedural` | no | a procedural `<rede>` is stored nowhere as a Rede |
| `own_words` | no | the rest of a Rede the file prints as another unit; that Rede counts where it begins (18/158 Gall `ID1815821800`, Warken `ID1815822200`) |

## Measured before the change (live store, read-only, 2026-12-06)

The live store (`~/Projects/open-parlament/.context/site/data/open-parlament.sqlite`, schema 18, applied 2026-11-30, before #243's `reads_as` re-read) holds 7 withheld units that are their speaker's earliest unit in erste-reden's order (by Redner-ID): 18/2 `ID1800202300` Beyer, 18/3 `ID1800301600` Bär, 18/3 `ID1800305900` Lehrieder, 18/8 `ID1800803100` Steffen, 18/26 `ID1802603000` Müller, 19/12 `ID191202900` Straetmanns, 19/14 `ID191411900` Münz. The TODO's replay of 2026-11-27 reads the last two as would-be Beiträge, so their debuts (first stored Rede 2018-02-22 and 2018-04-19, weeks 2018-W08 and 2018-W16) should return. Both weeks are `complete = 0` in the live `facts` table (value NULL), so the debut rows return in the metric's row set, but no published week value need move. The replay measures it.

## Steps (TDD: each red test first, then the code that turns it green)

Test comments follow the repo's `# Value: protects=...; fails_when=...; why_new=...; seam=...` convention.

### 1. The store keeps `would_be` (schema 19)

Red tests:
- `tests/test_withholding.py` (beside `test_a_withheld_rede_is_stored_apart_and_bound_to_no_person`): a parsed sitting with a withheld Rede (`speech`) and a withheld unit read as `beitrag` (a reviewed entry with `reads_as: "zwischenfrage"`, or the Befragung fixture of `test_a_withheld_befragung_question_is_no_printed_rede`) persists both, and `SELECT rede_id, would_be FROM withheld_units` returns each record's report `would_be`.
- `tests/test_erase.py`: an erased Rede persists with the `would_be` its record carries (today the parser's label; see "Interactions").
- `tests/test_persist_store.py` (or wherever the schema-17 guard is tested; grep `dip_person_id` and `UPGRADE_INSTRUCTION` in tests): a store whose `withheld_units` has `dip_person_id` but no `would_be` (schema 18) is refused with `UPGRADE_INSTRUCTION`.
- A report record without `would_be` is not stored as NULL: `persist_withheld` fails loudly. First check every path that reaches `persist_withheld` (online run, `--offline`, `--offline --repersist`, backfill) and whether the cut-rule version check (`cut_rule_version`, rule 4 added `would_be`) already refuses any report that could lack it. If it does on every path, a strict `unit["would_be"]` (KeyError) is unreachable and a test that the column is `NOT NULL` suffices; if any path can hand an old report through, raise a `RuntimeError` naming the sitting and `rede_id` and asking for `--offline --repersist`, and test that.
- Every value `would_be` can take is accepted by the store: the test builds the set from the code (`speech_kinds.REDE_STATUS` values, `"procedural"`, `validate_dip_protocol.WOULD_BE_UNREVIEWED`, `WOULD_BE_OWN_WORDS`, and the first item of each `WITHHOLD_READING` value) and inserts each.

Green (`scripts/persist_store.py`, outside `erased_beitraege_also_counted`):
- `withheld_units` gets `would_be TEXT NOT NULL CHECK (would_be IN ('speech', 'beitrag', 'zu_protokoll', 'procedural', 'unreviewed', 'own_words'))`, with a DDL comment: what the unit would be if accepted (`validate_dip_protocol.would_be`, or the withhold entry's `reads_as`); erste-reden counts `speech` and `unreviewed`. The CHECK makes a new value fail at insert instead of being silently left out by erste-reden's allow-list.
- `persist_withheld` writes `unit["would_be"]`.
- `SCHEMA_VERSION` 18 → 19. Old-schema guard after the schema-17 one: `if withheld and "would_be" not in withheld:` raise `RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)`, with a comment "Schema 18: no `would_be` on a withheld unit, so erste-reden counted a withheld Beitrag as a first Rede; the cached reports are read again."
- Update the schema pins (`tests/test_vote_links.py:587`, `tests/test_a1_followups.py:626`, and any other `SCHEMA_VERSION, 18`; grep). Leave their `pregate-literal` comments alone (TODOS.md "Text-free withholding" (d) owns those).
- Fix the two DDL comments that are false now: the `withheld_units` header ("Reden the parser withheld" → withheld units: a refused Rede, a unit on the reviewed list, an erased Rede; `would_be` says what each would be) and the `withheld_contributions` header line "withheld_units holds Reden only, so erste-reden and coverage read it alone" (it also holds units read as `beitrag` or `own_words`; erste-reden reads it by `would_be`).
- `tests/_facts_fixture.py` and the other direct `INSERT INTO withheld_units` sites in tests (`test_compare_store_values.py:521`; `test_compare_cpp_bt.py:80` builds its own table and needs nothing) pass `would_be`, default `"speech"`, overridable per entry.

### 2. erste-reden version 5 counts only `speech` and `unreviewed`

Red tests (`tests/test_facts.py`, beside `test_a_withheld_first_rede_removes_the_person_from_every_debut_count`):
- A withheld unit of Ada with `would_be` `beitrag` before her first stored Rede leaves her debut standing (debut values `[1, 2]` as without it). Subtests for `zu_protokoll`, `procedural` and `own_words`.
- The same unit with `unreviewed` removes her debut, as `speech` does (the existing test keeps covering `speech`).
- An erased unit bound by DIP person (no Redner-ID, `reason = 'erased'`) with `would_be` `beitrag` leaves the debut; with `speech` it removes it. This pins that the filter covers both arms of the join's `OR`.
- The metric's version is 5.

Green (`scripts/facts.py`):
- In the `withheld_units` branch of the `speaker` CTE add `WHERE w.would_be IN ('speech', 'unreviewed')`, as a WHERE, not inside the `ON ... OR ...`, so both binding arms obey it. Build the list from constants rather than literals: `facts` sits above `parse` in `LAYERS`, so it may import `validate_dip_protocol.WOULD_BE_UNREVIEWED`; take "speech" from `speech_kinds` if a constant exists, else define `ERSTE_REDEN_WITHHELD = ("speech", WOULD_BE_UNREVIEWED)` in `facts.py` and interpolate it.
- `"version": 4` → 5, and a `v5` paragraph in the comment block: a withheld unit counts only where it would be a Rede (`speech`) or is undecided (`unreviewed`); a unit read as a Beitrag, Rede zu Protokoll, procedural unit or the rest of another Rede (`own_words`) no longer suppresses a debut (19/12 Straetmanns, 19/14 Münz).

### 3. Codebook, data dictionary, methods, ADR 0005

- `scripts/data_dictionary.json`: a `would_be` column entry in `withheld_units` (meaning, unit, source, license as its neighbours; source `validate_dip_protocol.would_be` and the withhold entry's `reads_as`, license `eigene-auswertung`). Meaning in German: what the unit would be, were it accepted: `speech` (Rede), `beitrag`, `zu_protokoll` (Rede zu Protokoll), `procedural` (Sitzungsleitung oder Verfahren), `own_words` (Rest einer Rede, die als andere Einheit beginnt und dort zählt), `unreviewed` (Art erst zu prüfen, ADR 0004); *Erste Reden* zählt `speech` und `unreviewed`. Adjust the table's meaning: it holds withheld units, most of them Reden; `would_be` says which. Check that a data-dictionary test enforces column coverage (`tests/test_daten_export.py`, `tests/test_build_site.py`); the new column without an entry should be red there first.
- `scripts/build_site.py:162` (the codebook table text, not the overview): "Zurückgehaltene Reden" → withheld units, mostly Reden, with `would_be`; keep "Sie stehen in keiner Zählung"; add that *Erste Reden* ranks only those that would be a Rede or are undecided. Check every claim against the code (review checklist class 11).
- `docs/data-methods.md:63`: one sentence on `would_be` and what *Erste Reden* reads, if the paragraph describes the metric's use of withheld units; else nothing.
- `docs/adr/0005-withhold-refused-reden.md`: the *Erste Reden* bullet in "Facts" says a withheld unit counts as a first Rede where it would be a Rede or is undecided (`would_be` `speech` or `unreviewed`), not where it is known to be a Beitrag, Rede zu Protokoll, procedural unit or the rest of another Rede. Consequences: a line "`erste-reden` version 5" beside the version-3 line.
- `TODOS.md` item and CHANGELOG are not codebook claims; see step 5.

### 4. Replay: old → new debut rows

Per README "Validate a data correction", in this worktree's `.context/` (gitignored):
1. Before any code change, `cp -cR ~/Projects/open-parlament/.context/site .context/baseline` and the private stammdaten (`~/Projects/open-parlament/.context/.site.private/mdb-stammdaten.*` → `.context/.baseline.private/`), then run main's code (this branch before step 1) `python3 scripts/build_site.py --offline --repersist --output-dir .context/baseline` in the background, so the baseline already carries #243's readings and the moved rows are this change's alone.
2. After the change: `cp -cR .context/baseline .context/after` (+ private dir), `--offline --repersist --output-dir .context/after`, in the background.
3. `python3 scripts/compare_store_values.py .context/baseline .context/after` (and `--cohort all`).
4. Run the erste-reden metric SQL (`facts.REGISTRY` entry) on both stores and diff the debut rows by person: list each row that appears or disappears (person, Sitzung, `rede_id`, date, ISO week). Expected: Straetmanns and Münz return; any other unit now read as `beitrag` or `own_words` that was a person's earliest unit moves too. Also diff the `facts` rows of `erste-reden` (period, value, complete, publishable, percentile) old → new.
5. Sanity counts from `after`: `SELECT would_be, reason, COUNT(*) FROM withheld_units GROUP BY 1, 2`, against the report JSON's `xml_withheld` totals.

### 5. TODOS.md

- The item: mark done with the measured debut rows old → new and the week values that moved.
- New entry, owner question: which `would_be` values should `build_site._codebook_withheld` (its "Reden zurückgehalten" column from `withheld_rede_count`), the `xml_withheld` message in `render_html.render_speech_details`, `build_site.render_daten_datenstand` and `facts.gap_note` count; today they count every withheld unit as a Rede. ADR 0005's completeness counts stay as they are. Give the current totals per `would_be` from the replay.
- New entry, follow-up: the store gate (`validate_store_gate.py`) compares each stored `withheld_units.would_be` with the report's record, as it does for unprinted rows (item 16d). Not done here: sessions #5 and a later one edit that file.
- Append to "An erase entry loses the reviewed reading of a withheld unit": erste-reden now reads `would_be`, so an erased 18/158 Zwischenfrage whose `would_be` falls back to the parser's `speech` would also suppress its speaker's debut until that item lands.
- Append to "A withheld unit's nested Reden and Beiträge count nowhere", measured on the live store (2026-12-06): erste-reden does not see a Rede nested in a withheld unit. Jan Korte (`11003790`) speaks a whole Rede nested in 18/2 `ID1800202300` (2013-11-18, marker 3, 772 words); his first counted Rede is 18/6 `ID1800600100` (2013-12-19), which erste-reden posts as his debut in 2013-W51 (cited in that week's Fakt, value 36): a false debut. Haßelmann (first stored 18/1), Weinberg (18/6, nested in 18/83) and Dröge (18/14, nested in 19/18) have earlier stored Reden and are unaffected; Tempel's and Mihalic's nested turns in 18/83 are Beiträge. Counting nested Reden as withheld Reden of their speakers (or storing them, per the Dröge floor form) would drop Korte's 2013-W51 debut row.
- Append to "`reads_as` ... the same swap is withheld by refusal in 9 more units" (TODOS.md ~226, item 2): those units stay `speech`, so they still count in erste-reden; none is its person's earliest unit on the live store, so no debut moves today.

### 6. Finish

- `docs/agents/review-checklist.md`: classes 1 (every path that persists withheld units), 5 (NULL `would_be`, zero rows), 6 (derived figures: erste-reden only; `printed_reden` already reads the report), 11 (every new sentence in the dictionary, codebook, ADR, methods), 13. The figures check is step 4.
- Full suite green: `/build-check` if available, else `uv run --python 3.13.18 python -m unittest discover -s tests` (AGENTS.md).
- `graphify update .` if graphify is set up.
- Commits on this branch, each message ending with `Todo: TODOS.md "erste-reden counts withheld units known not to be Reden"`. No push, no PR.

## Out of scope

`validate_store_gate.py`, `reviewed_units.py`, `validate_dip_protocol.py`'s reviewed and erase branches, `render_html.py`, `publish_release.py`, `release_changes.py`; in `build_site.py` the overview, votes footer, `newly_withheld_lines` and `_run_export`; in `persist_store.py` `erased_beitraege_also_counted`. The other readers of withheld counts (owner question above).

## Eng review (/plan-eng-review, 2026-12-06)

Target: this file, `docs/plans/erste-reden-would-be.md`, as first drafted above (base 79b6fe8). The plan above is the original; approved changes are folded in under "Final plan" at the end, and the steps above stay as drafted.

### Scope record

feature answers: none (no cuts proposed); structure: A "Original arrangement" (adjudicator, D1); accepted scope: the plan's file set (persist_store.py, facts.py, one would_be constant, data dictionary, codebook line, ADR 0005, TODOS.md, forced test and fixture edits; about 15 files, 0 new classes); pending remedies: D2, D3.

### Reality rows

| premise | claim | file:line receipt | verdict |
|---|---|---|---|
| P1 | `persist_withheld` writes no `would_be` | `scripts/persist_store.py:1674-1688` | true |
| P2 | `withheld_units` DDL has no `would_be` | `scripts/persist_store.py:448-470` | true |
| P3 | erste-reden is version 4 and joins every withheld unit by Redner-ID or (erased) DIP person | `scripts/facts.py:395`, `:446-449` | true |
| P4 | `would_be` takes speech, beitrag, zu_protokoll (REDE_STATUS), procedural, unreviewed, own_words | `scripts/speech_kinds.py:72-81`, `scripts/validate_dip_protocol.py:2869-2905` | true |
| P5 | no stored Rede zu Protokoll is in `speeches` | `scripts/validate_dip_protocol.py:2629-2631` (emitted as `contribution_unit(ZU_PROTOKOLL, ...)`; outside voice) | true |
| P6 | the schema-17 guard is the pattern to copy | `scripts/persist_store.py:111-115` | true |
| P7 | schema pins at `tests/test_vote_links.py:587`, `tests/test_a1_followups.py:626` | grep | true |
| P8 | `facts` may import the parse layer | `tests/test_code_rules.py:393-400` (LAYERS: facts above parse) | true |
| P9 | a report without `would_be` cannot reach persist | `scripts/build_site.py:2297` (`stale_causes` re-reads a report whose `cut_rule_version` differs), `scripts/persist_store.py:158-165` (store refused while any sitting has a stale cut rule); cut rule 4 added `would_be` | true |
| P10 | 7 withheld units are their person's earliest; Straetmanns 19/12 and Münz 19/14 among them | live store query, 2026-12-06 [measured: live store] | true |
| P11 | 2018-W08 and 2018-W16 erste-reden rows are `complete = 0`, value NULL | live store `facts` [measured: live store] | true |
| P12 | Korte's nested 18/2 Rede makes 18/6 `ID1800600100` his posted debut in 2013-W51 | live store `fact_sources` [measured: live store] | true |
| P13 | the facts engine still computes into the store after #238 | `scripts/build_site.py:13725-13735`, commit 71c8828 message | true |

unverified=0 (P5 was unverified at first and closed by the outside voice).

REALITY: premise-table pass 13 premises, unverified=0 (P5 closed by the outside voice) scripts/validate_dip_protocol.py:2629-2631
REALITY: already-done pass origin/main has no would_be column or erste-reden v5 since 2026-11-27 (last: b271dc9 #243 reads_as) scripts/persist_store.py:40
REALITY: surface-check finding `python3` is 3.9 here; `build_site.py --offline --repersist --output-dir` and `compare_store_values.py --cohort` exist under `uv run --python 3.13.18` scripts/build_site.py:13602
REALITY: binding-decisions finding #238 removed *Erste Reden* from the codebook and data dictionary (facts tables out of the download); the plan's codebook wording reintroduces it (D3) scripts/build_site.py:162
REALITY: numbers pass every count above is [measured: live store] or cites TODOS.md's replay of 2026-11-27; the debut-row diff is [re-measure before gate] TODOS.md:167
REALITY: deferred-asks pass the brief's owner question, gate follow-up and two interactions are step 5 entries; nothing it asks is left out TODOS.md:173
REALITY: pr-count pass no .gstack/ship-policy.json, default one PR per wave; this session opens none (brief) CLAUDE.md:1

### Scope Challenge findings

1. [INFORMATIONAL] (confidence: 9/10) plan step 4 and step 6 — system `python3` is 3.9 and cannot import `scripts/`; every replay command runs as `uv run --python 3.13.18 python scripts/...`. Prior learning applied: macos-python-for-parser (9/10, 2026-11-30). Factual correction, folded in.
2. [INFORMATIONAL] (confidence: 9/10) plan step 4.2 — the `after` clone needs `.context/.after.private` beside it, as `baseline` needs `.context/.baseline.private`, or the offline build refuses. Prior learning applied: scratch-site-build-needs-private-dir (9/10, 2026-11-30). Factual correction, folded in.
3. [INFORMATIONAL] (confidence: 8/10) plan step 1, fourth red test — the investigation is answered (P9): a report without `would_be` cannot reach `persist_withheld` on the build paths, so `persist_withheld` reads `unit["would_be"]` strictly and the column is `NOT NULL`; no extra refusal and no test for it. The implementer still lists every caller of `persist_store.persist_report` (`scripts/persist_store.py:2206`) and confirms each passes reports through `stale_causes` or the store's cut-rule refusal. Factual correction, folded in.
4. [INFORMATIONAL] (confidence: 9/10) plan step 1 green, `CHECK (would_be IN (...))` and the "every value is accepted" test — the value list would live in three places (DDL literal, test, data dictionary): hand-synced list (red flag 8). The repo's precedent for `reason` derives the dictionary's code list from one constant and tests it (`tests/test_withholding.py:565-569`, "red flag 8"). D2.
5. [INFORMATIONAL] (confidence: 9/10) plan step 3, `scripts/build_site.py:162` and `data_dictionary.json` — the drafted wording names *Erste Reden*. Commit 71c8828 (#238) removed every *Erste Reden* and Fakt sentence from the codebook and data dictionary because the Fakten pages and tables are no longer published (#225). D3.
6. [INFORMATIONAL] (confidence: 7/10) plan step 1 red tests — extend the existing tests rather than add near-duplicates: the parse side is `test_a_withheld_unit_records_what_it_would_be` (`tests/test_withholding.py:178`), the store side `test_a_withheld_rede_is_stored_apart_and_bound_to_no_person` (`:478`). Test value bar item 3; folded in.

Dispositions: 1, 2, 3, 6 accepted as factual corrections (no behavior choice). 4 → D2, 5 → D3 (pending).

### 1. Architecture review

Data flow (unchanged except the two marked writes and one read):

```
cached XML ─▶ parse_protocol_xml ─▶ withheld_record(..., would_be, kind)      validate_dip_protocol.py:2699
                  │   would_be(): unreviewed │ procedural │ REDE_STATUS[kind]   :2889
                  │   reads_as entry: WITHHOLD_READING[reads_as][0]           :3274
                  │   erase branch: would_be(label, ...)  (parser label)       :3251
                  ▼
report JSON: agenda_items[].xml_withheld[] (would_be kept)                    :5221
                  ▼  build_site.stale_causes re-reads any report with an old cut_rule_version   build_site.py:2297
persist_withheld ─▶ withheld_units.would_be  [NEW, NOT NULL]                  persist_store.py:1661
                  ▼
facts erste-reden v5: speaker CTE, withheld branch
   JOIN mps ON (Redner-ID) OR (erased AND DIP person)
   WHERE w.would_be IN WOULD_BE_COUNTED  [NEW]                                facts.py:446
                  ▼
first_speech: rank 1 withheld ⇒ no debut row
```

Design-twice: no new module, service or boundary (a column, a constant and a WHERE clause); not applicable.

Red flags: 8 (hand-synced list) found and resolved by D2. 2 (information leakage): the counted subset (`speech`, `unreviewed`) lives only in `facts.py`, built from `WOULD_BE_VALUES`' members; no other module decides it. None other.

Failure mode per new path: (a) a report record without `would_be` reaches `persist_withheld`: KeyError; unreachable on build paths (P9), so no handling; (b) a unit whose stored `would_be` is wrong (erased unit before session #3's fix; the 9 swap units read as `speech`): counted or not counted silently. Both are recorded in TODOS.md (step 5), and the gate follow-up would catch a stored/report mismatch, not a wrong reading.

Findings: No issues found beyond Scope 4 (D2).

Dispositions: none new.

### 2. Code quality review

1. [INFORMATIONAL] (confidence: 8/10) plan step 1 red tests, the schema-18 guard test — the precedent `test_a_schema_17_store_is_refused` (`tests/test_erase.py:650-656`: `ALTER TABLE withheld_units DROP COLUMN dip_person_id`, then `require_current_schema` raises "Old build-store schema.*--offline --repersist") is the test to copy, beside it, as `test_a_schema_18_store_is_refused` dropping `would_be`. Not `tests/test_persist_store.py`. Factual correction, folded in.
2. [INFORMATIONAL] (confidence: 8/10) `scripts/facts.py:416-421` — the v4 comment's last paragraph says "No row before schema 18 carried one, so no v4 figure moves and the version stays"; the v5 paragraph goes after it and names the moved debuts (filled from the replay). Folded in.

Shared-code rubric: no extraction proposed; `WOULD_BE_VALUES` is one constant (D2), not a helper.

Dispositions: 1, 2 accepted as factual corrections.

### 3. Test review

Framework: Python stdlib unittest (AGENTS.md:5); run one module with `PYTHONPATH=tests uv run --python 3.13.18 python -m unittest test_x` or `discover -s tests -p test_x.py -k name` (prior learnings run-single-test-module, single-test-needs-discover).

```
CODE PATHS
[+] validate_dip_protocol.WOULD_BE_VALUES (new, D2)
  ├── [GAP→planned ★★★] would_be() and WITHHOLD_READING produce only its values — test_withholding (derive from REDE_STATUS kinds, both flags, every reads_as)
  └── [GAP→planned ★★★] dictionary unit/meaning name exactly its codes — test_withholding OutputTests, beside test_reason_codes_match_the_data_dictionary
[+] persist_store
  ├── persist_withheld writes would_be
  │   ├── [GAP→planned ★★] speech + beitrag (reads_as) records stored as reported — extend test_a_withheld_rede_is_stored_apart_and_bound_to_no_person (:478)
  │   └── [GAP→planned ★★] erased Rede stores its label's would_be — test_erase, beside the dip_person_id assertion (:647)
  └── require_current_schema: schema-18 store refused
      └── [GAP→planned ★★★] test_a_schema_18_store_is_refused, beside test_a_schema_17_store_is_refused (test_erase.py:652)
[+] facts erste-reden v5 withheld branch
  ├── [★★★ TESTED] speech before first stored Rede removes the debut — test_facts:810 (fixture default "speech")
  ├── [GAP→planned ★★★] beitrag / zu_protokoll / procedural / own_words leave the debut (subtests)
  ├── [GAP→planned ★★] unreviewed removes the debut
  ├── [GAP→planned ★★★] erased DIP-person arm obeys the filter (beitrag leaves, speech removes) — beside test_facts:904-923
  └── [GAP→planned ★] version is 5 — fold into an existing registry assertion if one pins versions; else drop (fails the value bar alone)
COVERAGE after plan: 9/9 behaviour paths with a ★★ or better test; version pin is not counted.
```

Regression rule: existing behaviour at risk is the `speech` and erased-DIP-person binding of erste-reden; covered by `test_facts.py:810-923`, which keep passing with the fixture's default `would_be = "speech"`. Intended difference: units read otherwise stop counting. No separate regression contract needed beyond those tests (carried, not new).

Tests made obsolete: none. The plan's "every value is accepted by the store" test is replaced by the D2 tests (no CHECK to exercise).

Test Plan artifact: written to the gstack project directory (see Completion summary).

### 4. Performance review

The new WHERE filters `withheld_units` (99 rows on the live store) inside a CTE that already scans it; persist writes one more column per withheld unit. No loops, no new queries. No issues found.

## Decision ledger

### D2: one source for the would_be value list
Finding: Scope 4, INFORMATIONAL, 9/10, plan step 1 green (`CHECK` literal) and `tests/test_withholding.py:565-569`, reviewer: plan-eng-review (Claude)
Plan baseline: original proposal: literal `CHECK (would_be IN ('speech','beitrag','zu_protokoll','procedural','unreviewed','own_words'))` in the DDL, plus a test that inserts each value built from code.
Runtime evidence: `reason` has no CHECK; its codes live in `speech_kinds.WITHHELD_REASONS`, and `test_reason_codes_match_the_data_dictionary` derives the dictionary's unit text from that constant (`tests/test_withholding.py:565-569`). No `would_be` constant exists today; the values come from `speech_kinds.REDE_STATUS`, `"procedural"`, `WOULD_BE_UNREVIEWED`, `WOULD_BE_OWN_WORDS` (`scripts/validate_dip_protocol.py:2869-2905`).
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| D2 value list owner | DDL literal + test list + dictionary (proposed) | one constant `validate_dip_protocol.WOULD_BE_VALUES`, derived from REDE_STATUS values + procedural + unreviewed + own_words; dictionary unit/meaning tests derive from it; column `NOT NULL`, no CHECK | as drafted: literal CHECK in the DDL, test builds the set from code and inserts each |
| D3 codebook wording | pending | pending | pending |
| Column NOT NULL | proposed | yes | yes |
Question D2:
D2 — Where the list of `would_be` values lives (red flag 8: hand-synced list). ELI10: the six `would_be` values would be written out in the DDL, a test and the data dictionary; adding a value later means editing three places, and missing one fails only at insert time. The repo already solved this for `reason`: one constant, and a test that the dictionary's code list equals it. Recommendation: A because it follows the `reason` precedent and keeps one owner. Pros / cons: ✅ A one owner, dictionary test fails on drift ❌ A no database-level refusal of an unknown value; ✅ B the database refuses a bad value ❌ B three hand-kept copies. Net: A.
Header: Value list
Options:
A) One derived constant (recommended)
`validate_dip_protocol.WOULD_BE_VALUES` derived from REDE_STATUS values, "procedural", WOULD_BE_UNREVIEWED, WOULD_BE_OWN_WORDS; `would_be()` and `WITHHOLD_READING` produce only its values (test); data dictionary unit "Einer der Codes ..." and meaning tested against it as for `reason`; column NOT NULL, no CHECK. Human ~1h / CC ~10min; low risk; one place to edit.
B) Literal CHECK as drafted
DDL `CHECK (would_be IN (...))` literal; a test builds the set from code and inserts each; dictionary text kept by hand. Human ~1h / CC ~10min; three copies to keep in step.

State: approved
Actual answer: A) One derived constant (adjudicator, 2026-12-06: follows the `reason` precedent, one owner, dictionary test fails on drift; `would_be()` is the only writer and a test pins its outputs to the constant)
Accepted scope: `validate_dip_protocol.WOULD_BE_VALUES` derived from REDE_STATUS values, "procedural", WOULD_BE_UNREVIEWED, WOULD_BE_OWN_WORDS; a test that `would_be()` and `WITHHOLD_READING` produce only its values; data dictionary `would_be` unit "Einer der Codes ..." and meaning tested against it as for `reason`; column NOT NULL, no CHECK.
History: outside voice finding 4 (2026-12-06): `unprinted_contributions.kind` has a literal CHECK (`scripts/persist_store.py:321`), so the runtime evidence above understated the precedent. Not reopened: the answer rests on one owner and drift tests, and the outputs test covers the erase branch (it calls `would_be()`) and the `reads_as` branch (it reads `WITHHOLD_READING`).
History: 2026-12-07 (erste-reden-check, TODOS.md "erste-reden's withheld filter is an allow-list, and `would_be` has no CHECK"): D2 reopened in part. The single owner stands, and the CHECK is now interpolated from `WOULD_BE_VALUES` (`_sql_list`, as `forderung_state` takes `antrag_text.DOCUMENT_STATES`), so it adds no hand-kept list; the declined literal CHECK was the objection. No schema bump: a schema-19 store holds no value outside the list, and the next schema bump rebuilds every store with the CHECK. A test places every `WOULD_BE_VALUES` member on one side of erste-reden's filter.

### D3: does the codebook name Erste Reden
Finding: Scope 5, INFORMATIONAL, 9/10, `scripts/build_site.py:162`, `scripts/data_dictionary.json:1719`, commit 71c8828, reviewer: plan-eng-review (Claude)
Plan baseline: original proposal: the dictionary's `would_be` meaning and the codebook line say *Erste Reden* counts `speech` and `unreviewed`.
Runtime evidence: #238 removed "nur Erste Reden bindet sie ..." from the codebook line and the *Erste Reden* exception from the dictionary; the download leaves the facts tables out (#225). ADR 0005 "Facts" still holds the erste-reden rule.
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| D3 codebook / dictionary | names Erste Reden (proposed) | describe `would_be` and its codes only; the erste-reden rule lives in ADR 0005 and the facts.py comment | as drafted: also say Erste Reden counts speech and unreviewed |
| D2 value list owner | pending | pending | pending |
Question D3:
D3 — Should the data dictionary and codebook mention *Erste Reden*? ELI10: on 2026-11-30 (#238) every sentence about *Erste Reden* and the Fakt der Woche was taken out of the codebook and data dictionary, because those figures are no longer published. The drafted plan would put one back. Recommendation: A because the dictionary describes published data, and the rule belongs in ADR 0005, which the brief also requires. Pros / cons: ✅ A consistent with #238 ❌ A a reader of the CSV does not learn which units a debut ignores; ✅ B one more pointer ❌ B names an unpublished metric. Net: A.
Header: Codebook text
Options:
A) Column only, no Erste Reden (recommended)
Dictionary and codebook describe `would_be` and its codes (what the unit would be if accepted) and adjust "Zurückgehaltene Reden" to withheld units; no *Erste Reden* sentence. ADR 0005 "Facts" and the facts.py v5 comment state the erste-reden rule. Human ~20min / CC ~5min.
B) Also name Erste Reden
As drafted: the dictionary meaning and codebook line also say *Erste Reden* counts `speech` and `unreviewed`. Reverses part of #238's wording. Human ~20min / CC ~5min.

State: approved
Actual answer: A) Column only, no Erste Reden (adjudicator, 2026-12-06: #238 removed every Erste Reden sentence from codebook and dictionary; the dictionary describes published data; ADR 0005 and the facts.py v5 comment carry the rule)
Accepted scope: dictionary and codebook describe `would_be` and its codes and call the table's rows withheld units; no *Erste Reden* sentence there. ADR 0005 "Facts" and the facts.py v5 comment state the erste-reden rule.
History: none

Approval readiness: PASS (D1 adjudicator answer "Original arrangement"; D2 answer A; D3 answer A; Scope 1-3, 6, Code quality 1-2 and Outside voice 1-8 are factual corrections that change no approved behaviour; the brief's TODOS.md entries are prior approval from the dispatching session).

### Outside voice

Codex (`gpt-6.1-sol`, plan-review role): timed out at the 300 s limit (exit 124), no review; missing coverage, logged `unavailable`.

OUTSIDE VOICE (Claude subagent, native fallback, read-only Plan agent, completed in 73 s):
1. Medium, `tests/test_facts.py:871-872`: `test_erste_reden_is_at_version_4` already pins version 4; edit it to 5 (renamed), neither add a second pin nor drop it.
2. Medium, `scripts/validate_dip_protocol.py:3238-3252`: an erased unit reaches `withheld_units` only when its label is not a contribution kind, so its `would_be` is `speech`, `procedural` or `unreviewed`; the planned erased-arm subtest with `beitrag` is a state the parser cannot produce. Use `procedural`.
3. Medium, plan "Measured before": name who reads `erste-reden` today; the Fakten pages and tables are unpublished (#225, #238), so the value is data correctness in the build store.
4. Low, `scripts/persist_store.py:321`: `unprinted_contributions.kind` has a literal CHECK, so a DB-level refusal was already a pattern; does not overturn D2, but the outputs test must cover the erase and `reads_as` branches.
5. Low, plan step 3: no test walks `PRAGMA table_info(withheld_units)` against the data dictionary; the D2 code-list test is the enforcement. Drop the "should be red first" claim or check it.
6. Low, plan Problem table: REDE_STATUS also maps Erklärung and Ansprache to `beitrag`; ADR wording should name the codes, not a hand list of kinds.
7. Low, `tests/test_erase.py:650-656`: DROP COLUMN works because there is no CHECK (D2).
8. Low, plan step 4: check `compare_store_values.py` tolerates a column only one store has.
P5 closed: a Rede zu Protokoll is emitted as `contribution_unit(ZU_PROTOKOLL, ...)` (`validate_dip_protocol.py:2629-2631`), never into `speeches`. P9 confirmed: every caller goes through `persist_report` (`build_site.py:2138`).
Recommendation: proceed after amending the plan. VERDICT: FINDINGS

Cross-model tension, verified by the parent reviewer:
- 1 true (`tests/test_facts.py:871-872` reads `assertEqual(facts.REGISTRY_BY_ID[ERSTE]["version"], 4)`): factual correction, folded in.
- 2 true (`validate_dip_protocol.py:3238`: `if label.kind in speech_kinds.CONTRIBUTION_KINDS and rid not in procedural_reden:` sends Beiträge to `erased_contribution`): folded in, the erased-arm subtest uses `procedural` (non-counted) and `speech` (counted).
- 3 accepted as a stated fact: the facts engine still writes `facts` into the build store (`build_site.py:13725-13735`); no page or download reads it. The fix is data correctness for the store's metric, as the dispatching session asked. No scope change.
- 4 noted, D2 not reopened: the CHECK precedent is real, but the D2 answer rests on one owner and drift tests; the erase branch calls `would_be()` and the `reads_as` branch reads `WITHHOLD_READING`, so the D2 outputs test covers both. Recorded in D2 History.
- 5 accepted: the plan no longer claims an existing column-coverage test goes red; the D2 dictionary test is the enforcement.
- 6 accepted: ADR 0005 names the `would_be` codes.
- 7 no action (D2 keeps no CHECK; the schema-17 precedent uses DROP COLUMN).
- 8 checked, no action: `compare_store_values` guards every optional column with `store.has(table, *columns)` (`scripts/compare_store_values.py:91-93`).

## Final plan (after review)

This section is the plan the implementing session follows. It supersedes the draft steps at the top of this file where they differ.

**Goal.** `withheld_units` stores each withheld unit's `would_be`; `erste-reden` (version 5) counts a withheld unit as an earlier Rede only where `would_be` is `speech` or `unreviewed`. Excluded: `beitrag` (REDE_STATUS kinds Kurzintervention, Erwiderung, Erklärung, Befragung Frage/Antwort, Ansprache, and `reads_as` "zwischenfrage"), `zu_protokoll` (a Rede zu Protokoll is a contribution unit, never in `speeches`, `validate_dip_protocol.py:2629-2631`), `procedural`, `own_words`. `unreviewed` stays counted: ADR 0005 drops a debut rather than posting a false one.

**Who reads it.** The facts engine still computes `erste-reden` into the build store's `facts` tables on every build (`build_site.py:13725-13735`); since #225 and #238 no page or download shows them. The fix is data correctness in the store.

**Environment.** System `python3` is 3.9. Run everything as `uv run --python 3.13.18 python ...`. One test module: `PYTHONPATH=tests uv run --python 3.13.18 python -m unittest test_x`, or `uv run --python 3.13.18 python -m unittest discover -s tests -p test_x.py -k name`. Test comments follow `# Value: protects=...; fails_when=...; why_new=...; seam=...`.

**Step 0. Baseline replay (start first, in the background).** Before any code change, on this branch at its base:
```
cp -cR ~/Projects/open-parlament/.context/site .context/baseline
mkdir -p .context/.baseline.private && cp ~/Projects/open-parlament/.context/.site.private/mdb-stammdaten.* .context/.baseline.private/
uv run --python 3.13.18 python scripts/build_site.py --offline --repersist --output-dir .context/baseline
```
The live store is schema 18 from before #243's `reads_as` re-read, so the baseline must be repersisted with this base's code; the moved rows are then this change's alone.

**Step 1. `WOULD_BE_VALUES` (D2).**
- Red: in `tests/test_withholding.py`, (a) every `would_be()` output (each `speech_kinds.REDE_STATUS` kind, `procedural=True`, an `UnreviewedUnitError` refusal) and the first item of every `WITHHOLD_READING` value is in `dip.WOULD_BE_VALUES`, and the tuple holds nothing else; (b) beside `test_reason_codes_match_the_data_dictionary` (`:565-569`), the dictionary's `withheld_units.would_be` unit equals `"Einer der Codes " + ", ".join(dip.WOULD_BE_VALUES) + "."` and its meaning names every code.
- Green: `scripts/validate_dip_protocol.py`, next to `WOULD_BE_UNREVIEWED`/`WOULD_BE_OWN_WORDS`: `WOULD_BE_VALUES: tuple[str, ...] = (*dict.fromkeys(speech_kinds.REDE_STATUS.values()), "procedural", WOULD_BE_UNREVIEWED, WOULD_BE_OWN_WORDS)` with a comment. Only a constant; the reviewed and erase branches stay as they are (out of scope).

**Step 2. The store keeps `would_be` (schema 19).**
- Red: extend `test_a_withheld_rede_is_stored_apart_and_bound_to_no_person` (`tests/test_withholding.py:478`) or its fixture so the persisted sitting holds a withheld `speech` unit and a unit read as `beitrag` (a reviewed entry with `reads_as: "zwischenfrage"`), and assert `SELECT rede_id, would_be FROM withheld_units` equals each report record's `would_be`. In `tests/test_erase.py`, beside the `dip_person_id` assertion (`:647`), assert the erased Rede stores its record's `would_be`. Add `test_a_schema_18_store_is_refused` beside `test_a_schema_17_store_is_refused` (`tests/test_erase.py:650-656`): `ALTER TABLE withheld_units DROP COLUMN would_be`, then `require_current_schema` raises "Old build-store schema.*--offline --repersist".
- Green (`scripts/persist_store.py`, never inside `erased_beitraege_also_counted`): column `would_be TEXT NOT NULL` in `withheld_units` (no CHECK) with a comment (what the unit would be if accepted, `validate_dip_protocol.would_be` or the withhold entry's `reads_as`; one of `WOULD_BE_VALUES`; erste-reden counts `speech` and `unreviewed`). `persist_withheld` inserts `unit["would_be"]` (strict: a report without it cannot reach persist, since `build_site.stale_causes` re-reads any report with an old `cut_rule_version` and the store refuses a stale cut rule). `SCHEMA_VERSION` 18 → 19. Guard after the schema-17 one: `if withheld and "would_be" not in withheld: raise RuntimeError("Old build-store schema. " + UPGRADE_INSTRUCTION)`, comment "Schema 18: no would_be on a withheld unit, so erste-reden counted a withheld Beitrag as a first Rede; the cached reports are read again." Fix the two false DDL comments: the `withheld_units` header (withheld units: a refused Rede, a unit on the reviewed list, an erased Rede; `would_be` says what each would be) and the `withheld_contributions` line "withheld_units holds Reden only, so erste-reden and coverage read it alone" (it also holds units read as `beitrag` or `own_words`; erste-reden reads it by `would_be`).
- Forced edits: schema pins `tests/test_vote_links.py:587`, `tests/test_a1_followups.py:626` and any other `SCHEMA_VERSION, 18` (grep; leave their `pregate-literal` comments, TODOS "Text-free withholding" (d) owns them). `tests/_facts_fixture.py:345-360` inserts `would_be` (default `"speech"`, overridable per entry); `tests/test_compare_store_values.py:521` passes one. `tests/test_compare_cpp_bt.py:80` builds its own table and needs nothing.

**Step 3. erste-reden version 5.**
- Red (`tests/test_facts.py`): beside `test_a_withheld_first_rede_removes_the_person_from_every_debut_count` (`:810`), subtests: Ada's withheld unit before her first stored Rede with `would_be` `beitrag`, `zu_protokoll`, `procedural`, `own_words` leaves her debut (`[1, 2]`); with `unreviewed` it removes it as `speech` does. Beside `test_only_an_erased_rede_binds_by_dip_identity` (`:904-923`): an erased unit bound by DIP person with `would_be` `procedural` leaves the debut, with `speech` removes it (pins the filter on both arms of the join's `OR`; `procedural` is the one non-counted value an erased unit can carry). Rename `test_erste_reden_is_at_version_4` (`:871`) to `..._version_5` and assert 5.
- Green (`scripts/facts.py`): `ERSTE_REDEN_WITHHELD = ("speech", validate_dip_protocol.WOULD_BE_UNREVIEWED)` (facts may import the parse layer, `tests/test_code_rules.py:393-400`), interpolated into the withheld branch as `WHERE w.would_be IN ('speech', 'unreviewed')` after the `JOIN mps ... OR ...` and before the other joins' end, so both binding arms obey it. `"version": 4` → 5 and a `v5` paragraph after the v4 one: a withheld unit counts only where it would be a Rede (`speech`) or is undecided (`unreviewed`); a unit read as a Beitrag, Rede zu Protokoll, procedural unit or the rest of another Rede (`own_words`) no longer suppresses a debut; name the moved debuts from step 5.

**Step 4. Docs (D3).**
- `scripts/data_dictionary.json`: `withheld_units.would_be` entry beside its neighbours (meaning, unit "Einer der Codes ...", source `scripts/validate_dip_protocol.py` (would_be, reads_as of the geprüfte Liste), license `eigene-auswertung`). Meaning in German, one sentence per code: what the unit would be, were it accepted: `speech` Rede; `beitrag` Beitrag (Kurzintervention, Erwiderung, Erklärung, Frage oder Antwort einer Befragung, Ansprache, Zwischenfrage); `zu_protokoll` Rede zu Protokoll; `procedural` Sitzungsleitung oder Verfahren; `unreviewed` Art erst zu prüfen (ADR 0004); `own_words` Rest einer Rede, die als andere Einheit beginnt und dort zählt. The table meaning calls its rows withheld units, most of them Reden, with `would_be` saying which. No *Erste Reden* sentence (D3, #238).
- `scripts/build_site.py:162` (codebook table text only): withheld units, mostly Reden, each with `would_be`; keep "Sie stehen in keiner Zählung"; no *Erste Reden*.
- `docs/data-methods.md:63`: one clause that each withheld unit carries what it would be (`would_be`), if the paragraph lists the table's fields; nothing about Erste Reden.
- `docs/adr/0005-withhold-refused-reden.md`: the *Erste Reden* bullet in "Facts": a withheld unit counts as a first Rede where its `would_be` is `speech` or `unreviewed`, not where it is `beitrag`, `zu_protokoll`, `procedural` or `own_words`. Consequences: "`erste-reden` version 5" beside the version-3 line.
- Each new sentence is checked against the code line that makes it true (review checklist class 11).

**Step 5. After replay and measured figures.** When step 0 has finished and steps 1-4 are green:
```
cp -cR .context/baseline .context/after
mkdir -p .context/.after.private && cp ~/Projects/open-parlament/.context/.site.private/mdb-stammdaten.* .context/.after.private/
uv run --python 3.13.18 python scripts/build_site.py --offline --repersist --output-dir .context/after
uv run --python 3.13.18 python scripts/compare_store_values.py .context/baseline .context/after
uv run --python 3.13.18 python scripts/compare_store_values.py .context/baseline .context/after --cohort all
```
Then run `facts.REGISTRY_BY_ID["erste-reden"]["sql"]` on both stores and list every debut row that appears or disappears (person, Sitzung, `rede_id`, date, ISO week); expected: Straetmanns (first stored Rede 2018-02-22) and Münz (2018-04-19) return, plus any person whose earliest unit is now read as `beitrag` or `own_words`. Diff the `facts` rows of `erste-reden` (period, value, complete, publishable, percentile) old → new; 2018-W08 and 2018-W16 were `complete = 0`, value NULL on the live store. Sanity: `SELECT would_be, reason, COUNT(*) FROM withheld_units GROUP BY 1, 2` on `after`, against the report JSON's `xml_withheld` totals. Report every moved figure old → new with why.

**Step 6. TODOS.md.**
- The item "erste-reden counts withheld units known not to be Reden": mark done with the measured debut rows and week values old → new.
- New entry (owner question): which `would_be` values should `build_site._codebook_withheld` (its "Reden zurückgehalten" column, `withheld_rede_count`), the `xml_withheld` message in `render_html.render_speech_details`, `build_site.render_daten_datenstand` and `facts.gap_note` count; today each counts every withheld unit as a Rede. ADR 0005's completeness counts stay. Give the replay's totals per `would_be`.
- New entry (follow-up): the store gate (`validate_store_gate.py`) compares each stored `withheld_units.would_be` with the report's record, as it does for unprinted rows (item 16d). Not done here: other sessions edit that file.
- Append to "An erase entry loses the reviewed reading of a withheld unit": erste-reden now reads `would_be`, so an erased unit whose withhold entry read it as a Zwischenfrage falls back to the parser's `speech` and would suppress its speaker's debut until that item lands.
- Append to "A withheld unit's nested Reden and Beiträge count nowhere" (measured on the live store, 2026-12-06): erste-reden does not see a Rede nested in a withheld unit. Jan Korte (`11003790`) speaks a whole Rede nested in 18/2 `ID1800202300` (2013-11-18, marker 3, 772 words); his first counted Rede is 18/6 `ID1800600100` (2013-12-19), which erste-reden takes as his debut in 2013-W51 (a source of that week's row, value 36): a false debut. Haßelmann (first stored 18/1), Weinberg (18/6; nested in 18/83) and Dröge (18/14; nested in 19/18) have earlier stored Reden and are unaffected; Tempel's and Mihalic's nested turns in 18/83 are Beiträge. Counting a nested Rede as a withheld Rede of its speaker, or storing it (Dröge floor form), would drop Korte's 2013-W51 debut row.
- Append to the `reads_as` item's point 2 (the 9 swap units withheld by refusal, read as `speech`): they still count in erste-reden; none is its person's earliest unit on the live store, so no debut moves today.

**Step 7. Finish.** Apply `docs/agents/review-checklist.md` (classes 1, 5, 6, 11, 13 at least; the figures check is step 5). Full suite green: `/build-check` if available, else `uv run --python 3.13.18 python -m unittest discover -s tests`. `graphify update .` if graphify is set up. Commit on this branch; each message ends with `Todo: TODOS.md "erste-reden counts withheld units known not to be Reden"`. No push, no PR.

**Out of scope.** `validate_store_gate.py`, `reviewed_units.py`, `validate_dip_protocol.py`'s reviewed and erase branches (only the new constant is added), `render_html.py`, `publish_release.py`, `release_changes.py`; in `build_site.py` the overview, votes footer, `newly_withheld_lines` and `_run_export`; in `persist_store.py` `erased_beitraege_also_counted`; the other readers of withheld counts (owner question).

## Review outputs

### NOT in scope
- The other readers of withheld counts (`_codebook_withheld`, `render_speech_details`, `render_daten_datenstand`, `gap_note`): an owner question (step 6).
- A store-gate check of stored vs report `would_be`: `validate_store_gate.py` belongs to other sessions (step 6).
- The erase branch's `would_be` fallback and nested Reden of withheld units: other items (session #3, wave 2); recorded in step 6.
- A DB-level CHECK on `would_be`: declined in D2.

### What already exists
- `would_be` in the report (`validate_dip_protocol.withheld_record`, cut rule 4) and its reader `protocol_cut.printed_reden`: reused, the store only keeps it.
- The schema guard pattern (`persist_store.py:111-115`) and its test (`tests/test_erase.py:650-656`): copied.
- The dictionary code-list test (`tests/test_withholding.py:565-569`): copied for `would_be` (D2).
- `compare_store_values.py` and the README recipe "Validate a data correction": the replay route.

### Failure modes
- A report without `would_be` reaching persist: unreachable (P9), KeyError if it did; not silent.
- A wrong stored `would_be` (erased fallback, the 9 swap units): silent, recorded in TODOS.md with the gate follow-up; not new with this change (they were counted before as well).
- A new `would_be` value added later: `WOULD_BE_VALUES` derives it, the dictionary test fails until documented; erste-reden excludes it unless `ERSTE_REDEN_WITHHELD` names it.
Critical gaps: 0.

### Worktree parallelization strategy
Sequential implementation, no parallelization opportunity (one store column feeds one metric; every step touches the same fixtures).

## Implementation Tasks
Synthesized from this review's findings. Each task derives from a specific finding above.

- [ ] **T1 (P1, human: ~1h / CC: ~10min)** — validate_dip_protocol — add `WOULD_BE_VALUES` and its outputs/dictionary tests
  - Surfaced by: Scope 4 / D2
  - Files: scripts/validate_dip_protocol.py, tests/test_withholding.py, scripts/data_dictionary.json
  - Verify: `PYTHONPATH=tests uv run --python 3.13.18 python -m unittest test_withholding`
- [ ] **T2 (P1, human: ~2h / CC: ~20min)** — persist_store — store `would_be`, schema 19, schema-18 guard, fix DDL comments, forced pins and fixtures
  - Surfaced by: Scope 3, Code quality 1
  - Files: scripts/persist_store.py, tests/test_withholding.py, tests/test_erase.py, tests/_facts_fixture.py, tests/test_compare_store_values.py, tests/test_vote_links.py, tests/test_a1_followups.py
  - Verify: `uv run --python 3.13.18 python -m unittest discover -s tests`
- [ ] **T3 (P1, human: ~1h / CC: ~15min)** — facts — erste-reden v5 filter, edit the version pin, `procedural` erased-arm subtest
  - Surfaced by: Outside voice 1, 2; Code quality 2
  - Files: scripts/facts.py, tests/test_facts.py
  - Verify: `PYTHONPATH=tests uv run --python 3.13.18 python -m unittest test_facts`
- [ ] **T4 (P2, human: ~30min / CC: ~5min)** — docs — dictionary/codebook without Erste Reden, ADR 0005 with the codes
  - Surfaced by: Scope 5 / D3, Outside voice 6
  - Files: scripts/data_dictionary.json, scripts/build_site.py (line 162 only), docs/data-methods.md, docs/adr/0005-withhold-refused-reden.md
  - Verify: review checklist class 11
- [ ] **T5 (P1, human: ~3h / CC: ~30min + replay time)** — replay — baseline before the change, after store, debut rows old → new
  - Surfaced by: Scope 1, 2; Outside voice 3, 8
  - Files: none (`.context/` is gitignored); figures go into TODOS.md and the facts.py v5 comment
  - Verify: compare_store_values output and the debut-row diff
- [ ] **T6 (P2, human: ~30min / CC: ~10min)** — TODOS.md — done entry, owner question, gate follow-up, two interaction notes
  - Surfaced by: brief; Reality row deferred-asks
  - Files: TODOS.md
  - Verify: each entry names files and measured figures

### Unresolved decisions
None.

### Completion summary
- Step 0: Scope Challenge — scope accepted as-is
- Reality rows: 7/7 applicable rows emitted (`PLAN_REALITY` below), 0 unverified premises after the outside voice closed P5
- Architecture Review: 0 issues found
- Code Quality Review: 2 issues found (both factual corrections)
- Test Review: diagram produced, 7 gaps identified (all planned)
- Performance Review: 0 issues found
- NOT in scope: written
- What already exists: written
- TODOS.md updates: 0 new items proposed to user (the six step-6 entries come from the brief)
- Failure modes: 0 critical gaps flagged
- Unresolved decisions: 0 in this review
- Outside voice: codex unavailable (timeout 300 s); native Claude subagent completed, 8 findings, all folded in or answered
- Parallelization: 1 lane, 0 parallel / 1 sequential
- Lake Score: 2/2 (D2, D3 picked the complete option); D1 is a structure choice, not scored

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Outside Review | codex (auto, plan-review) / native Claude subagent fallback | Independent 2nd opinion | 2 | codex unavailable (timeout); native completed (in-host, outside_status unavailable) | 8 findings (native), all folded in or answered |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 1 | issues_open | 9 issues (2 code quality, 7 planned test gaps), 0 critical gaps |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

**OUTSIDE COVERAGE:** codex, plan-review phase: unavailable (300 s timeout, exit 124); native Claude subagent fallback completed with 8 findings. No completed external coverage.

**VERDICT:** No review CLEAR; eng review issues are mapped into the final plan's tasks (T1-T6), no decision open. Eng review required.

NO UNRESOLVED DECISIONS
