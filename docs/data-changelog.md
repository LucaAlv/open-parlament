# Data changelog per release

Every data release carries two files that say what changed since the previous release:

- `CHANGES.md`: the text a reader sees (German, like `DATA.md`).
- `changes.json`: the same content for a program. A researcher checks with it whether a figure they cited from version N was touched by a later release.

Both are produced by `scripts/release_changes.py`; the release script (`scripts/publish_release.py`) writes them into the release directory and lists them in `SHA256SUMS`. The version scheme is in `scripts/release_version.py`.

## Two sources

What the two manifests (`datenstand.json` of this and of the previous release) say is **derived**, so it cannot be forgotten: the previous version, `export_format`, `store_schema`, `key_version`, `schema_hash`, and the old and new value of the protocol, vote, vote-member and row counts.

What only a person knows is **authored** in a JSON file passed as `--changes`:

```json
{
  "summary": "Sitzungen 21/85 bis 21/90 ergänzt; zwei Abstimmungsergebnisse korrigiert.",
  "schema_changes": [
    {"table": "votes", "column": "inverted", "change": "added", "description": "neue Spalte"}
  ],
  "coverage_added": [
    {"description": "Plenarprotokolle 21/85 bis 21/90 der 21. Wahlperiode"}
  ],
  "corrections": [
    {"table": "votes", "key": "v-4711", "column": "yes_count", "old": 301, "new": 310,
     "reason": "Endgültiges Ergebnis statt vorläufigem Ergebnis"}
  ],
  "notes": ["optional free text"]
}
```

- `summary` is required. `schema_changes`, `coverage_added`, `corrections` and `notes` default to empty. Unknown fields are refused.
- `schema_changes[].change` is one of `added`, `removed`, `renamed`, `retyped`, `meaning`, `table-added`, `table-removed`, `other`; `column` may be `null` for a whole table.
- A correction names the `table`, the stable row `key`, the `column`, the `old` and `new` value (text, number, true/false or `null`; they must differ; a number must be finite, so `NaN`, `Infinity` and `1e999` are refused when the file is read) and the `reason`. Every correction that moved a figure published in an earlier release belongs here. It is the public form of the old/new report the project writes into commit messages.

## Rules the release script enforces

- **First release:** no authored file is needed; the changelog says "Erste Veröffentlichung." (an authored file may give another summary, but no corrections or schema changes). The release script needs `--initial` for this; it never guesses "initial" from missing tags.
- **Later release:** `--changes` and `--previous-manifest` are required. The previous manifest must be the latest published release (the newest `data-*` tag on origin; with `--publish` also the newest release gh lists; local tags do not count), and its version must be earlier than this one. Its bytes must equal the `datenstand.json` that release published (fetched with `gh release download`, compared by SHA-256): every run refuses a mismatch, a re-formatted copy of the same JSON included, and `--publish` also refuses when the asset cannot be fetched.
- **Newly withheld Reden (ADR 0005, D5, D9):** the script derives from the two manifests' `withheld_reden` every withheld Rede this release adds and every one it releases, and lists them in `CHANGES.md` with the reason. A previous manifest without the list (export format 16 or older) counts as holding none; from export format 17 on, a missing, malformed or duplicate-holding list in either manifest is refused. A release that adds more than `WITHHELD_CAP = 2` is refused unless every newly withheld Rede is named with `--confirm-withheld WP/NR:REDE_ID` after the owner has read it in `withheld_units`. The first release lists every withheld Rede and has no cap. A change of the cap is recorded here and in the release's `notes`.
- **Units erased on request (ADR 0007, D10):** from export format 30 the manifest also lists every erased Beitrag (`withheld_beitraege`, matching the exported `withheld_contributions` rows), and a previous manifest before format 30 counts as holding none. `CHANGES.md` lists every erased Beitrag a release adds or releases and every withheld key whose reason turned to or from `erased`, even when nothing was added or released. Each of these, and every erased Rede a release releases (its text comes back), counts against `WITHHELD_CAP` and is named with `--confirm-withheld` (owner, 2026-11-29). A released Rede withheld for another reason does not count.
- **Schema change:** if `export_format`, `store_schema`, `key_version` or `schema_hash` differ between the two manifests, the release is refused until `schema_changes` describes them. A schema change does not change the version scheme; it is named in the changelog and in `changes.json` (`schema_changed`, `detected`).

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
coverage         {protocols, first_protocol, last_protocol, last_protocol_date,
                  votes, vote_members, total_rows}: each {old, new}; old is null for the initial release
coverage_added   authored
withheld_reden_added     derived: [{document_number, rede_id, reason}] withheld in this release, not in the previous one
withheld_reden_released  derived: [{document_number, rede_id, reason}] withheld in the previous release, not in this one
withheld_reason_changed  derived: withheld in both releases with the reason turned to or from `erased`, each with previous_reason
withheld_beitraege_added     derived: erased Beiträge in this release, not in the previous one (ADR 0007)
withheld_beitraege_released  derived: erased Beiträge in the previous release, not in this one
corrections      authored
notes            authored
```

A change of `changes_format` is itself a schema change of the changelog and is called out in the release that makes it.
