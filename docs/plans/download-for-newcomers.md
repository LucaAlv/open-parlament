# A download a newcomer can use

2026-12-28. Three pull requests, stacked in this order, each on its own export format number. Task: make the download usable by someone who has never seen the project, and make what it says about itself true.

## Where it stands

- `DATA.md` (422 KB in the export of 2026-12-27) opens with revisions, hashes and a file table of about 55 rows. The three tables a reader needs first come after about 270 KB of column descriptions.
- Everything is in German. Nothing in the download is written for a first visit.
- Two limits have a warning but no size: only roll-calls are stored, and 22 of the 116 sittings of WP 21 stop early.
- Government or opposition on a date stands only in the SQL of `r10` (`REGIERUNGSFRAKTIONEN` in `build_site.py`).

## PR 1: start guides (export format 47)

- Sources `docs/start-guide.de.md` and `docs/start-guide.en.md`, about one page each. The export writes them as `README.de.md` and `README.en.md`, kind `guide`. They are codebook inputs, so their bytes are hashed and a release checks them against its commit.
- Content, the same in both: what is in the download, how to open it, which table answers which question, three queries with their results, what not to conclude, how to cite.
- **No figure is typed.** `{{name}}` takes a value from the manifest, `{{result}}` after a `sql` block is replaced by the result of that block on the exported snapshot. An unknown or unused marker, a failing query and different SQL in the two languages stop the export. A query without rows says so.
- `DATA.md` opens with a title, two lines on the export, a list of contents and the German guide. Then coverage, recipes, tables, methods, sources and citation, and last "Dateien und Verwendung" with hashes, inputs and build. "Drei Tabellen für den Einstieg" leaves `docs/data-methods.md`, because the guide says it.
- The release text (`release_changes.file_guide`) and the download panel of the Daten page name the guides.

## PR 2: the size of the two limits (export format 48)

- **WP 21:** `coverage.cut_protocols.by_zusammenschluss`, computed at export: per Wahlperiode with a cut file and per Zusammenschluss the stored Reden, the Reden DIP lists after the cut, the share missing, and the group's share of all Reden with and without them. A Rede counts for the group the speaker belonged to on that day (`mdb_zugehoerigkeiten`) where DIP prints "MdB", else for no Fraktion. A table in `DATA.md`; one generated sentence in the caveats of `r1`, `r2`, `r5` and `r7`, and in the guides.
- **Roll-calls:** the share of the plenary decisions DIP records that were taken by roll-call. The export does not hold the decisions, so this is a dated measurement in `docs/data-methods.md`, made by `scripts/measure_roll_call_share.py` from the cached reports, and quoted in the shared caveat of `r8` to `r10`.
- The assessment's show-of-hands comparison comes from a prototype and stays out.

## PR 3: government periods (export format 49)

- Table `regierungsfraktionen` (`wahlperiode`, `party_id`, `valid_from`, `valid_until`, `source_url`), written at export from `REGIERUNGSFRAKTIONEN`, like `sitting_coverage`. Not in the build store: no page reads it, and it needs no schema number.
- `r10` joins the table instead of listing the periods in its SQL. Its CSV stays the same byte for byte.
- `CONTEXT.md` defines the term and stays as it is: before the first government formed in a Wahlperiode there is no Regierungsfraktion, and the table's description says so.

## Checks

- Each query and each generated figure on the baseline of 2026-12-28; every recipe CSV compared with the baseline's.
- A fresh subagent that is given only the exported files answers three questions; what stops it gets fixed.
