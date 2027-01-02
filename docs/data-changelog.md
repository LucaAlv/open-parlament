# Data changelog per release

Every data release carries two files that say what changed since the previous release:

- `CHANGES.md`: the text a reader sees (German, like `DATA.md`). After the summary, „Dateien dieser Version“ (`release_changes.file_guide`) names the file to start with and what each file is for, how to check the downloads against `SHA256SUMS` and how to cite the version, in the words `DATA.md` uses (`data_export.export_citation`). It ends with „Vertrauliche Anfragen“, the confidential routes of ADR 0003 D5, because it is also the text of the GitHub release.
- `changes.json`: the same content for a program. A researcher checks with it whether a figure they cited from version N was touched by a later release.

Both are produced by `scripts/release_changes.py`; the release script (`scripts/publish_release.py`) writes them into the release directory and lists them in `SHA256SUMS`. The version scheme is in `scripts/release_version.py`.

## Two sources

What the two manifests (`datenstand.json` of this and of the previous release) say is **derived**, so it cannot be forgotten: the previous version, `export_format`, `store_schema`, `key_version`, `schema_hash`, the old and new value of the protocol, vote, vote-member and row counts, the codes a column newly or no longer holds, and the columns whose codes cannot be compared.

What only a person knows is **authored** in a JSON file passed as `--changes`. From the second release on, `scripts/release_job.py` drafts this file: complete when the release only adds, otherwise with an entry for each changed value, count that fell and schema change, and a note naming each recipe that is gone, or whose result differs while its SQL or the term lists changed; a person writes the summary, the reasons and the descriptions (README, "Cut the next data release automatically").

```json
{
  "summary": "Sitzungen 21/85 bis 21/90 ergänzt; zwei Abstimmungsergebnisse korrigiert.",
  "schema_changes": [
    {"table": "votes", "column": "inverted", "change": "added", "description": "neue Spalte"}
  ],
  "coverage_added": [
    {"description": "Plenarprotokolle 21/85 bis 21/90 der 21. Wahlperiode"}
  ],
  "count_drops": [
    {"count": "votes", "reason": "Eine Abstimmung war doppelt erfasst"}
  ],
  "corrections": [
    {"table": "votes", "key": "v-4711", "column": "yes_count", "old": 301, "new": 310,
     "reason": "Endgültiges Ergebnis statt vorläufigem Ergebnis"}
  ],
  "notes": ["optional free text"]
}
```

- `summary` is required. `schema_changes`, `coverage_added`, `count_drops`, `corrections` and `notes` default to empty. Unknown fields are refused.
- `schema_changes[].change` is one of `added`, `removed`, `renamed`, `retyped`, `meaning`, `table-added`, `table-removed`, `other`; `column` may be `null` for a whole table. An entry must fit the two manifests: `added` and `table-added` name what the previous release lacks, `removed` and `table-removed` what this one lacks, `renamed` the old or the new name (the `description` names the other one, which only the other release has), `meaning` and `retyped` what both have. `other` may also name a file of the export, such as `datenstand.json`, with `column` `null`.
- `count_drops[].count` is one of `protocols`, `votes`, `vote_members`, `total_rows`. Each of them that is lower than in the previous release needs its `reason`, and no other may have one; `CHANGES.md` prints it behind the two counts.
- A correction names the `table`, the stable row `key`, the `column` (table and column must exist in this or the previous release; the script does not look the key up). For a row that is gone, `column` names its whole primary key, joined by `, `. For a figure outside the tables, `table` is the name of the file, such as `recipe-<id>-<version>.csv` or `datenstand.json`, and `column` a column of that recipe result or the place in the file; the CSV file of a table, `<table>-<version>.csv.gz`, takes only that table's columns. It gives the `old` and `new` value (text, number, true/false or `null`; they must differ; a number must be finite, so `NaN`, `Infinity` and `1e999` are refused when the file is read) and the `reason`. Every correction that moved a figure published in an earlier release belongs here. It is the public form of the old/new report the project writes into commit messages. The script cannot find a correction nobody wrote down, so without one `CHANGES.md` of a later release says „Für diese Version sind keine Korrekturen veröffentlichter Werte angegeben.“

## Rules the release script enforces

- **First release:** no authored file is needed; the changelog says "Erste Veröffentlichung." (an authored file may give another summary, but no corrections, schema changes or count drops). The release script needs `--initial` for this; it never guesses "initial" from missing tags.
- **Later release:** `--changes` and `--previous-manifest` are required. The previous manifest must be the latest published release (the newest `data-*` tag on origin; with `--publish` also the newest release gh lists; local tags do not count), and its version must be earlier than this one. Its bytes must equal the `datenstand.json` that release published (fetched with `gh release download`, compared by SHA-256): every run refuses a mismatch, a re-formatted copy of the same JSON included, and `--publish` also refuses when the asset cannot be fetched.
- **Newly withheld Reden (ADR 0005, D5, D9):** the script derives from the two manifests' `withheld_reden` every withheld Rede this release adds and every one it releases (a key the list gained or lost), and lists them in `CHANGES.md`: an added one with its reason, a released one with the reason it had, as `unter diesem Schlüssel nicht mehr zurückgehalten: 18/7 R1 (zuvor: reviewed)`, which speaks of the key: the Rede may still be withheld under a renumbered key, or its sitting may have left the export. One that was erased, or that moved to the erased Beiträge, reads as under "Units erased on request" below. A previous manifest without the list (export format 16 or older) counts as holding none; from export format 17 on, a missing, malformed or duplicate-holding list in either manifest is refused. A release that adds more than `WITHHELD_CAP = 2` is refused unless every newly withheld Rede is named with `--confirm-withheld WP/NR:REDE_ID` after the owner has checked it: a withheld Rede by its text in `withheld_units`, an erased one, which has no text, by its case in the register. The first release lists every withheld Rede as `zurückgehalten`, not `neu zurückgehalten`, and has no cap. A change of the cap is recorded here and in the release's `notes`. From export format 37 each entry also carries the unit's `would_be` (what it would be if accepted, which `erste-reden` reads), and the manifest being released must carry it on every entry, and so must a previous manifest from export format 37 on (a manifest before format 37 may lack it and then counts as having none). An edited `reads_as` can change `would_be` (say `speech` to `beitrag`) while the key stays withheld for the same reason; `CHANGES.md` then lists `Einordnung geändert: 18/7 R1 (speech → beitrag)` under the withheld units. It is listed only where both manifests carry `would_be`, and it does not count against `WITHHELD_CAP`, since it withholds no new text.
- **Nested Reden (ADR 0005):** a withheld unit can hold whole Reden of other speakers, which count as withheld Reden where the unit's entry reads them so (`turns` in `scripts/reviewed_units.json`, stored as `withheld_turns.would_be`). From export format 40 the manifest lists each as `withheld_nested_reden` (`document_number`, `rede_id` of the unit, `marker` of the turn), and the list must match the exported `withheld_turns` rows. A reading that makes a turn a whole Rede, or stops it being one, moves the count of withheld Reden with no unit added or released, so `CHANGES.md` lists each key that joined or left the list under „Reden anderer Redner in zurückgehaltenen Einheiten“: `unter diesem Schlüssel neu als zurückgehaltene Rede gezählt: 18/7 R1, Marker 3` or `unter diesem Schlüssel nicht mehr als zurückgehaltene Rede gezählt: 18/7 R1, Marker 2`. The lines speak of the key, because a renumbered marker moves the key without a new reading. They do not count against `WITHHELD_CAP` (owner, 2026-12-19). The first release lists every nested Rede, as `als zurückgehaltene Rede gezählt: 18/7 R1, Marker 3`, because no version came before it. A previous manifest before format 40 does not say which nested Reden counted: `CHANGES.md` then says the changes are not known, and both fields of `changes.json` are `null`. From format 40 on, a missing list is refused in either manifest; a malformed or duplicate-holding one is refused whatever the format.
- **Units erased on request (ADR 0007, D10):** from export format 30 the manifest also lists every erased Beitrag (`withheld_beitraege`, matching the exported `withheld_contributions` rows), and a previous manifest before format 30 counts as holding none. `CHANGES.md` lists every erased Beitrag a release adds or releases and every withheld key whose reason turned to or from `erased`, even when nothing was added or released. Newly withheld Reden, reason changes from or to `erased`, released erased Reden and added or released erased Beiträge count together against `WITHHELD_CAP`, once per Sitzung and key. Over the cap, each is named once, to be confirmed with `--confirm-withheld` (owner, 2026-11-29). A released Rede withheld for another reason does not count. The refusal names the keys no longer listed as erased on their own, because withdrawing an `erase` entry ships the text again. A key can also leave a list while the unit stays erased or ships nothing: it moved between `withheld_reden` and `withheld_beitraege` because the parser now reads the unit as the other (e.g. a `rede` Kind entry removed while the `erase` entry stays), a position-built key was renumbered, or the sitting left the export. In `CHANGES.md` a key that left one list and is newly listed as erased in the other reads `jetzt als entfernter Beitrag geführt: 21/66 ID216604700 (zuvor: erased)`, with whatever reason the Rede had, or `jetzt als entfernte Einheit geführt: 21/66 ID216604700` (a Rede or a unit read as a Beitrag kind; the line says Einheit until the owner decides which withheld units count as Reden), beside the added line of the list it joined (`Beitrag entfernt: …` or `neu zurückgehalten: … (erased)`). Every other erased key that left its list reads `unter diesem Schlüssel nicht mehr als entfernt geführt: …` (a Rede with `(zuvor: erased)`), also a Beitrag now withheld as a Rede for another reason. That line does not say the text is back. Before a release, publish checks each `withheld_reden` entry's `reason` and `would_be`, and each `withheld_beitraege` entry's `reason`, against the exported `withheld_units` and `withheld_contributions` rows.
- **Schema change:** if `export_format`, `store_schema`, `key_version` or `schema_hash` differ between the two manifests, the release is refused until `schema_changes` describes them. Each table and column that came, went or changed its type, primary key, NOT NULL or foreign key (its target or its `ON DELETE`) needs an entry that names it: a column in `column`, or in the `description` of an entry for its table, so that one entry can tell a rename or several columns. The columns of a new or dropped table need none. A schema change does not change the version scheme; it is named in the changelog and in `changes.json` (`schema_changed`, `detected`).
- **New and dropped codes:** from export format 50 on the manifest lists, for every column that holds codes, the codes its rows hold (`tables[].columns[].codes`; NULL is no code). A column holds codes when its unit in the codebook says so or its schema holds it to a list of texts (`data_export.coded_columns`); the closed vocabularies DIP and abgeordnetenwatch assign (`proceedings.proceeding_type`, `documents.document_type`, `mps.gender`) count, names and freely worded texts such as `position_decisions.tenor` do not. `CHANGES.md` names each code that a column newly or no longer holds, under „Schemaänderungen“: `votes.result_source`: `dip` kommt neu vor. The list says what the data holds, so a code the codebook described before any row had it counts as new when the first row has it. Where both manifests have a column and only one lists codes for it (its unit was reworded), `CHANGES.md` names the column, says that its changes are not known and which manifest lacks the list. A new or dropped column is a schema change and is not listed here. A previous manifest before format 50 says nothing about codes: `CHANGES.md` then says the changes are not known, and the three `codes_*` fields of `changes.json` are `null`. From format 50 on, a manifest without any list is refused; a malformed list is refused whatever the format.

## `changes.json`

```
changes_format   1
version, tag     "2026.11.08", "data-2026.11.08"
released         ISO date
previous_version null for the initial release
initial_release  true/false
export_format, store_schema, key_version, schema_hash   of this release
summary
schema_changed   true when a manifest field above differs
detected         {field: {old, new}} for each such field
schema_changes   authored, see above
codes_added      derived: [{table, column, code}] a coded column holds in this release and did not in the previous one; empty for the
                 initial release, null where the previous manifest (before export format 50) lists no codes
codes_removed    derived: the reverse; null together with codes_added
codes_unknown    derived: [{table, column, missing_in}] a column both releases have and only one lists codes for; missing_in is
                 "previous" or "current"; null together with codes_added
coverage         {protocols, first_protocol, last_protocol, last_protocol_date,
                  votes, vote_members, total_rows}: each {old, new}; old is null for the initial release
coverage_added   authored
count_drops      authored, see above
withheld_reden_added     derived: [{document_number, rede_id, reason, would_be}] in this release's withheld_reden, not in the previous one's
withheld_reden_released  derived: [{document_number, rede_id, reason, would_be}] in the previous release's withheld_reden, not in this one's;
                         copied from the previous manifest, so without would_be where that manifest (before export format 37) had none;
                         from export format 37 on a previous entry without would_be is refused
withheld_reason_changed  derived: withheld in both releases with the reason turned to or from `erased`, each with previous_reason
                         (and the current would_be)
withheld_would_be_changed  derived: withheld in both releases, both carrying would_be, with would_be changed, each with
                         previous_would_be; not counted against WITHHELD_CAP. A key whose reason turned to or from
                         `erased` and whose would_be changed is in both lists
withheld_nested_reden_added    derived: [{document_number, rede_id, marker}] in this release's withheld_nested_reden, not in the previous one's;
                         not counted against WITHHELD_CAP. null where the previous manifest (before export format 40) has no list
withheld_nested_reden_removed  derived: in the previous release's withheld_nested_reden, not in this one's: no longer counted under this key,
                         which does not say the text is out. null together with withheld_nested_reden_added
withheld_beitraege_added     derived: erased Beiträge in this release's withheld_beitraege, not in the previous one's (ADR 0007)
withheld_beitraege_released  derived: erased Beiträge in the previous release's withheld_beitraege, not in this one's
corrections      authored
notes            authored
```

Each `_added` and `_released` (or `_removed`) field is the key difference of one list. A key that moved between `withheld_reden` and `withheld_beitraege` is in the `_released` field of the list it left, although the unit is still withheld, and in the `_added` field of the list it joined.

A change of `changes_format` is itself a schema change of the changelog and is called out in the release that makes it.
