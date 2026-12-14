---
status: accepted
---

# Withhold a refused Rede instead of leaving out its whole Sitzung

When the parser cannot read one Rede of a Sitzung, that Rede is withheld and the rest of the Sitzung is kept. The same holds for a Rede the owner has reviewed and put on a list. A withheld Rede keeps its text and its reason in `withheld_units`, except one erased on request, which keeps no text ([ADR 0007](0007-erase-a-units-text-on-request.md)). It counts nowhere: not as a Rede, not as a Beitrag, and not for a Person or a Zusammenschluss. The Sitzung keeps its other Reden, its Tagesordnungspunkte, its Drucksache links and its namentliche Abstimmungen. A Sitzung stays out whole only for a defect of its source, or for a defect that cannot be narrowed to single Reden.

Decided by the owner as N1 B on 2026-11-07. The build's shape was settled in the eng review of 2026-11-09 (decisions D1 to D10 in [v1-scope-review.md](../plans/v1-scope-review.md), "Eng review: the withholding build"). Built in coverage gate PR 2 ([coverage-gate-pr2.md](../plans/coverage-gate-pr2.md)). Until then, the decision of 2026-10-22 applied: one refused unit kept its whole Sitzung out. That left out 85 of 801 catalog Sitzungen, the longest days of WP 18 and 19, with every vote held on them.

## What is withheld

- **A located refusal.** The parser raises it while it emits one Rede: "unresolved nested contribution" or, in a Befragung, "unresolved nested question-format speaker". Both name the Rede and the marker, and both are raised as the typed `LocatedRefusal`. Every other refusal still refuses the Sitzung. That covers classification, Befragung turns, Fragestunde markers, conflicting roles, Rede reconciliation and the reviewed list.
- **A reviewed entry** in `scripts/reviewed_units.json`, kind `withhold`, with a reason. It names the unit as the parser emits it and the first Redner-ID of its owner. An entry the Sitzung does not match stops the run. Its first entries are the known wrong units of 18/2, 18/29, 18/83 and 19/25 (N7). An entry may add `reads_as`, what the unit is, where the parser's label is the misreading the entry was filed against (18/158's Zwischenfragen printed as a `<rede>` of their own are `zwischenfrage`, the rest of a stored Rede printed after one is `own_words`). Without `reads_as`, the label stands. `reads_as` is refused on a procedural or presidium unit, reviewed or not (its kind comes from a presidium entry), on a unit a unit-kind entry lists (that entry decides its kind), on an annex block key `A<n>` or a part `A<n>:<m>` of one, which names no Rede of a TOP (`reviewed_units.READ_REDE_ID_RE`, the rule an `erase` entry's reading meets too), in a Befragung for anything but an Erklärung, and in a Fragestunde TOP altogether (`fragestunde_turns` reads its turns; no entry needs a reading there yet). A reading is applied before the TOP is classified (`mark_read_units`), so the neighbouring units are labelled from it, not from the misreading: a reading of a unit kind (`rede`, `kurzintervention`, `erwiderung`, `erklaerung`, `zu_protokoll`) is read as a unit-kind entry of that kind is (a read Kurzintervention needs the main Redner's reply listed or read, a read Erwiderung names its Redner's own Rede, a read Erklärung leaves a Befragung's opening reports open), and a `zwischenfrage` or `own_words` reading leaves the running state alone, as a presidium unit does, except that it uses up all the chair text before it, top-level chair `<p>` text and text carried across a presidium `<rede>` included: only the chair text after it reaches the next `<rede>`. That assumes the chair text before a read unit introduced it, as in every current case; a grant meant for the speaker after the read unit would be lost. The oath and election-acceptance guard (`procedural_candidate`) runs on every read unit, whatever its label. A `zwischenfrage` or `own_words` reading is checked against the file (`check_withheld_readings`): `own_words` needs the Rede before it in its TOP by the same speaker, a `zwischenfrage` its first nested turn by the Redner of the Rede before it, or, with no nested turn, a Rede before it by another speaker. Speakers are compared by identity, and both must have one: a `zwischenfrage` without a nested turn is refused where its own speaker or the Redner of the Rede before it has none. A `zwischenfrage` reading with nested turns is checked only by its first nested turn being by the Redner of the Rede before it, not by the unit's own speaker or the length of its text, so a real Rede by another member that holds a Zwischenfrage of that Redner passes too; what would prove the swap is left open (owner, 2026-12-09; TODOS.md, `reads_as` item 8). An `erase` entry may carry `reads_as` in place of the `withhold` entry it replaces (ADR 0007).

## The unit

- **The refused part, not the whole source element (D4).** When the parser has split a `<rede>` because another member's Rede is printed inside it, a refusal in a split part `ID…:n` withholds that part. The outer Rede stays stored. Example: 18/10 `ID1801002600:2`.
- **The whole Rede, with an opening nobody questioned.** No refused marker is a Rede's first. So each withheld Rede includes its speaker's opening, which by itself would have counted. The costliest example is 18/1: the Alterspräsident's opening speech `ID1800100100` is withheld because the one-sentence acceptance of the elected Präsident inside it matches no rule. A withheld host Rede also takes its speaker's own words along when the reviewed list names it for a Rede-shaped Zwischenfrage inside (18/2, 18/83).
- **Own words and other speakers' turns apart.** `withheld_units.text` holds the Redner's own words, formed as `speeches.text` is. The turns of other speakers inside it go to `withheld_turns`, one row per marker, so no word is filed under the wrong name.

## Moved text (D7)

- An earlier rule can move text before the refusal. A resumed Rede's words go back to the same speaker's previous Rede (`merged_rede`), and a reply goes to its Erwiderung (`merged_erwiderung`). That text stays where the rule put it, also when the Rede it came from is withheld later. The withheld record holds what was left.
- Text another Rede gave to a withheld Rede goes with it.
- The same holds for an erased unit (ADR 0007): both rules move the target speaker's own words, never the source owner's, so the target stays stored, unchanged.
- The source Rede reconciles as `withheld`. Its moved segments are recorded in the diagnostics, which name their target. That is how "partly merged into X, rest withheld" is carried: one status plus the diagnostics. Turns a rule treated as procedural (Sitzungsleitung, an election acceptance) are not speech and are in neither field.

## What stays the same

- **Ids, text, speaker and kind of every other unit.** Each Rede emits its units and diagnostics into lists of its own, which join the Tagesordnungspunkt only when the Rede finishes. So a withheld Rede leaves nothing behind.
- **Sequence of every speech and Rede-based Beitrag (D3).** `speeches.sequence` is the Rede's position among the Tagesordnungspunkt's `<rede>` elements after the split and the join (ADR 0004, "split Reden"); a joined-away `<rede>` leaves no gap. A withheld or procedural Rede leaves a gap. Nested and Zu-Protokoll Beiträge follow and may shift; their ids do not.
- **The page range of the Tagesordnungspunkt.** It still spans the withheld Rede, because the page range describes the printed source.
- `scripts/check_withhold_one.py` withholds one Rede per Tagesordnungspunkt in every held Sitzung and checks all of this (D6).

## Facts

- **A Sitzung with a withheld Rede is not complete for speeches.** Every Fakt whose basis is speeches, in every week and month that holds it, reads *unvollständig erfasst* and names the Sitzung and the number of withheld Reden ("Sitzung 18/3: 2 Reden zurückgehalten"). A report that records no withheld count is unknown, and unknown is not complete. **Amended 2026-12-14 (owner):** any withheld unit makes its Sitzung incomplete, whatever it would be (the report's `withheld_unit_count`), but only a unit whose `would_be` is `speech` or `unreviewed` counts as a withheld Rede (`withheld_rede_count`, `validate_dip_protocol.WOULD_BE_REDE`), on every page that says how many Reden are withheld. A Sitzung whose withheld units hold no Rede reads "Sitzung 18/3: 2 Einheiten zurückgehalten, keine Rede". The release manifest's list, the cap and the store gate's Redner-ID check stay on every unit.
- ***Erste Reden*** counts a person's first Rede in our coverage, stored or withheld, in the metric's own order: Sitzung, Tagesordnungspunkt, position in it (D3). When that first Rede is withheld, the person is not counted in any week. A withheld unit counts as a first Rede where its `would_be` is `speech` or `unreviewed` (undecided, so a debut is dropped rather than posted falsely), not where it is `beitrag`, `zu_protokoll`, `procedural` or `own_words`. The store refuses any other value (a CHECK from `validate_dip_protocol.WOULD_BE_VALUES`), and a test places every value on one side. A withheld Rede binds every person who shares its Redner-ID. The store gate fails on a withheld Rede with no Redner-ID, which would bind no one.
- **A backfill does not re-acquire a Sitzung for its withheld Reden.** Re-fetching never releases one; a parser rule or a change of the reviewed list does, through `--offline --repersist`. A Sitzung with withheld Reden and another gap is still acquired for that gap.

## Releases (D5, D9)

- **The run summary** names every Rede a rebuild newly withholds or no longer withholds.
- **The release manifest** lists every withheld Rede (`withheld_reden`). A release refuses a manifest without the list, with a malformed one, or with one that differs from the exported `withheld_units` rows; a previous manifest needs it from export format 17 on.
- **The changelog** names the ones a release adds and releases.
- **The cap.** A weekly release goes out with up to `WITHHELD_CAP = 2` newly withheld Reden. Above that, the release is refused until the owner has read each one and names it with `--confirm-withheld`, because a pile-up points to parser drift. The first release lists every withheld Rede and has no cap. A change of the cap is recorded in the data changelog.

## The list and the store

- **A store must match the reviewed list it was persisted under (R3).** The store keeps a digest of each Sitzung's reviewed entries. A cached report without a digest counts as parsed under another list, and the refusal names which input made a report stale: the speech rule or the reviewed list. A missing `scripts/reviewed_units.json` stops every run; it is never read as empty. The list is keyed by the XML's own Sitzung number and the store by `dokumentnummer`, so every parse, the online one included, refuses an XML whose number differs. Facts, export and pages refuse a store whose digest differs from the current file, until `--offline --repersist` has re-read those Sitzungen. An online run re-reads them by itself.

## Coverage and the bar (N9, gate step 4)

- **Coverage.** DATA.md and the Daten page publish coverage per year, by Sitzungen and by Reden. They give the withheld share by own words per year, per Fraktion and year, and per Sitzung. Withheld own words are divided by own words of all Reden, stored or withheld. Since 2026-12-14 (owner) the withheld words are those of units that would be a Rede or the rest of one (`would_be` `speech`, `unreviewed`, `own_words`), the words `speeches` holds for a stored Rede.
- **The minimum for analyses (N9, owner 2026-11-21).** No sitting is kept out for its coverage. Each analysis on the site declares a minimum coverage, 98% of own words by default, and marks a period below it as thin, at the analysis's own grain; a period that holds an excluded Sitzung is thin whatever its share. On the 806-sitting store that marks the year 2013 and five months (2013-11, 2013-12, 2014-03, 2015-08, 2021-09).
- **The exclusion record.** Every entry of `coverage-exclusions.json` carries a reason code and a sentence. A Sitzung may stay out for good only with `source_defect` or `not_narrowable`. The codes `awaiting_rule` and `awaiting_acquisition` name Sitzungen on their way back. A bare "excluded" is refused.
- **The release enforces the bar.** `--publish` refuses while any exclusion reads a code other than `source_defect` or `not_narrowable`, the first release included; a dry run names those Sitzungen. The gate does not refuse them, because T4's own builds must pass it while the codes are still on the record (owner decision D6, 2026-11-14).

## Considered Options

- **Withhold the refused Rede (chosen, N1 B).** Every vote, Tagesordnungspunkt and link of the Sitzung stays, and the dataset says exactly what it holds back.
- **Keep the whole-Sitzung rule (rejected).** It left the longest days of WP 18/19 out, with 0 of their votes. A trend over those years would have compared unlike coverage.
- **The whole source `<rede>` with every split part (rejected, D4).** It would withhold the correctly parsed Rede of a second member.
- **A flag on `speeches` (rejected, D2).** Every count would have had to filter on it, and one that forgot would count a withheld Rede silently.

## Consequences

- **Speech rule 8, store schema 12, export format 17.**
- **`erste-reden` version 3** (the "Facts" section): its SQL ranks withheld Reden beside stored ones.
- **`erste-reden` version 5** (the "Facts" section, store schema 19): `withheld_units.would_be` says what each withheld unit would be, and only a would-be Rede or an unreviewed unit counts as a first Rede; the store refuses any other value (CHECK, 2026-12-07).
- **`erste-reden` version 6** (store schema 20, owner decision 2026-12-14): a withhold entry can read each turn nested in its unit (`turns`), stored as `withheld_turns.would_be`; a nested turn read as a Rede counts as its speaker's first Rede.
- **`audit_offline_turns.py` is retired (D10).** The parser now withholds by itself. The W1 preflight tool that used it is kept in git history at 36bfd08.
- **The 85 Sitzungen stay on the exclusion record until T4** acquires their votes, Tagesordnungspunkte and links. At the W1 XML, 71 parse once their refused Reden are withheld (90 Reden), and 4 parse with their reviewed entries applied. Twelve wait on ADR 0004's kinds for presidium and guest Reden, and 18/20 is a source defect.
- **ADR 0004's presidium kinds land after this decision** and extend it. Their refusal for an unreviewed presidium `<rede>` becomes a third located class. Their kinds join `reviewed_units.json`. Their statuses join the reconciliation.
