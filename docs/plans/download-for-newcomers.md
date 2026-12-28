# A download a newcomer can use

2026-12-28. Three pull requests, stacked in this order, each on its own export format number. Task: make the download usable by someone who has never seen the project, and make what it says about itself true.

## Where it stands

- `DATA.md` (422 KB in the export of 2026-12-27) opens with revisions, hashes and a file table of about 55 rows. The three tables a reader needs first come about 250 KB into the file, after the column descriptions.
- Everything is in German. Nothing in the download is written for a first visit.
- Two limits have a warning but no size: only roll-calls are stored, and 22 of the 116 sittings of WP 21 stop early.
- Government or opposition on a date stands only in the SQL of `r10` (`REGIERUNGSFRAKTIONEN` in `build_site.py`).

## PR 1: start guides (export format 47)

- Sources `docs/start-guide.de.md` and `docs/start-guide.en.md`, about one page each. The export writes them as `README.de.md` and `README.en.md`, kind `guide`. They are codebook inputs, so their bytes are hashed and a release checks them against its commit.
- Content, the same in both: what is in the download, how to open it, which table answers which question, three queries with their results, what not to conclude, how to cite. The publication check reads both files for internal text, as it reads the pages.
- **No figure is typed.** `{{name}}` takes a value from the manifest, `{{result}}` after a `sql` block is replaced by the result of that block on the exported snapshot. An unknown marker, a query without its result, a failing query and different SQL in the two languages stop the export. A query without rows says so.
- `DATA.md` opens with a title, two lines on the export, a list of contents and the German guide. Then coverage, recipes, tables, methods, sources and citation, and last "Dateien und Verwendung" with hashes, inputs and build. "Drei Tabellen für den Einstieg" leaves `docs/data-methods.md`, because the guide says it.
- The release text (`release_changes.file_guide`) and the download panel of the Daten page name the guides.

## PR 2: the size of the two limits (export format 48)

- **WP 21:** `coverage.cut_protocols.by_zusammenschluss`, computed at export: per Wahlperiode with a cut file and per Zusammenschluss the stored Reden, the Reden DIP lists after the cut, and the share missing. Where DIP prints "MdB", a Rede counts for the group the speaker belonged to on that day (`mdb_zugehoerigkeiten`), else for the Fraktion DIP prints; without "MdB" it counts for no group, as a stored Rede of an office does. A table in `DATA.md`; one generated, neutral sentence in the caveats of `r1`, `r2` and `r5`, and in the guides. `r7` marks thin years itself.
- The caveats are the same text in the export and on the Daten page, so the cut coverage is computed before the recipes and handed to `recipe_caveat` in both places.
- **What the size says:** on the baseline 7.3 % of the Reden of WP 21 are missing, between 5.0 % (SPD) and 9.0 % (Die Linke), and no group's share of all Reden moves by more than about 0.4 points. So the text says that counts are too low, not that shares are wrong.
- **Roll-calls:** the share of the plenary decisions DIP records that were taken by roll-call. The export does not hold the decisions, so this is a dated measurement in `docs/data-methods.md` with its denominator spelled out, quoted in the shared caveat of `r8` to `r10`. No committed script: once `position_decisions` (format 46) is merged, the export can compute it, which `TODOS.md` records. Runner-up: stack on that branch now, which would tie three pull requests to it.
- The assessment's show-of-hands comparison comes from a prototype and stays out.

## PR 3: government periods (export format 49)

- Table `regierungsfraktionen` (`wahlperiode`, `zusammenschluss`, `valid_from`, `valid_until`, `source_url`), written at export from `REGIERUNGSFRAKTIONEN`, like `sitting_coverage`. It holds the name and no `party_id`: a store without a row for the FDP would otherwise fail the foreign key check. Not in the build store: no page reads it, and it needs no schema number.
- `r10` joins the table instead of listing the periods in its SQL. Its CSV stays the same byte for byte.
- Every text that says the periods are in no table, or listed in the SQL, is corrected (`CONTEXT.md`, the methods, the caveat of `r10`).

## Checks

- Each query and each generated figure on the baseline of 2026-12-28; every recipe CSV compared with the baseline's.
- A fresh subagent that is given only the exported files answers three questions; what stops it gets fixed.
