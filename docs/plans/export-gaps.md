# Export gaps: what a reuse depends on, and what a failed export shows

Status: built 2026-12-31 on `claude/export-gaps` (stacked on `claude/export-reader` at 0e67758b).
Covers two entries of TODOS.md: "Export robustness gaps found by the codebook review" (items 1, 2, 3, 5) and
"Export cache key: too broad with git, too narrow without". No change to the store schema or to `EXPORT_FORMAT`.

## 1. The cache key

Today `inputs_hash` holds the commit, which carries a hash of the whole tracked diff, so any edit writes the export
anew; and it hashes five modules by a list kept by hand, so without git an edit elsewhere reuses a stale one.
`mp_lookup`, which sets `mp_canonical.has_page`, is in no key at all.

**Code.** The key hashes `data_export.py` and every module of `scripts/` it imports, directly or not, found by
reading the import statements (`scripts/import_closure.py`). The bytes are read when `data_export` is loaded, so an
edit during a long build cannot be credited to the code that ran. Today that is 40 of 98 files; `build_site.py` and
`render/pages/` are not among them.

**Arguments.** Every argument of `export_distribution_data` that shapes a file is in the key by value: recipes, tag,
licence text and issues URL. (Until 2027-01-02 also readiness and the person ids with a page; the export reads both from
the store now, whose bytes are in the key.) `build_site.py` reaches the export through
arguments alone, so it needs no place in the key.

**Files.** The store, the seven authored inputs, and `scripts/person_corrections.json`: `person_overview` pools persons
as it says. No list had it; the test that watches a whole export found it. `reviewed_units.json` and
`reviewed_end_times.json` are read too, but only to refuse a store built with another version of them, before every
export and every reuse, so they stay out.

**Runtime.** Python, SQLite and zlib versions: the SQLite copy and the gzip files hold bytes that depend on them, and
the accent rules read Python's Unicode tables. A generation's name then stands for its bytes.

**Commit.** It stays in `inputs_hash`, because DATA.md, both guides and the citation print it and the generation's
name has to differ when they do. When the hash computed with the *previous* manifest's commit equals the previous
`inputs_hash`, only the revision moved. Then a new generation is made from the old one: the SQLite copy, the CSVs and
the licence file are checked against their hashes and hard-linked, DATA.md, the guides and `datenstand.json` are
written anew by the code a full export uses, and the folder is published by the same renames. The result differs from
a full export at that revision in `generated_at` alone.

```
inputs_hash(now) == previous.inputs_hash ............ files intact? -> reuse
inputs_hash(now, commit=previous.commit) == previous  files intact? -> restate the revision (new g-<hash>, data linked)
otherwise, or --force-export, or a damaged file ...................... full export
```

## 2. A failed export

`run_data_pipeline` turns a failure of the export itself (`RuntimeError`, `OSError`, `ValueError`, `sqlite3.Error`)
into `data_export_error`. The pages are rendered; the Daten page says that the export failed and that no older one is
offered; the reason goes to stderr, again as the last line; the build exits 1; `--validate-publication`, and with it
the deploy and the store gate, refuse the site by a mark the page carries.

It still stops the build when the pages must not be written either: the store is unfit (wrong schema, stale speech
rules, words of an erased or withheld unit, a broken reference between tables, a damaged file), another build holds the export's lock or the store was replaced, or a
release was asked for.

## 3. Checks before the copy

The export builds its tables in one function. That function runs first on an empty database with the store's schema,
and the dictionary is checked against the result. The check on the finished tables stays.

## 4. Recipe columns, setext headings

The repeated column name is refused at the cursor, before rows become dicts. `_demote_headings` turns a setext heading
into a demoted `#` heading.

## Tests (seams)

- `export_distribution_data`: one test per input of the key; a revision that moves alone; damage found on that path;
  a dictionary gap found before the copy; a repeated recipe column.
- A fresh interpreter running a whole export: the modules it loads are in the closure, the repo files it opens are the
  authored inputs. This is the guard for an input added later.
- The signature of `export_distribution_data`: an argument nobody sorted into "in the key" or "shapes no file" fails.
- `import_closure`: imports of every form, on a small tree.
- `main()`: exit code, pages written, Daten page, publication check, for a failed export and for an unfit store.
- Real data: the baseline of 2026-12-30, CSVs and SQLite byte-identical to the render with 0e67758b; reuse, unrelated
  edit, edit to an input.

## Order

Closure and key; revision; failed export; early dictionary check; recipe columns; headings; docs and TODOS. One commit
per concern.

## Engineering review, 2026-12-31

Target: this plan. The user was away, so the questions were settled here; each names the runner-up.

| # | Question | Decision and reason | Runner-up |
|---|---|---|---|
| D1 | How are the code inputs found? | Whole modules, by the import statements. A module nobody needs is hashed too, which costs an export too many, never a stale one. | Only the functions the exporter calls, found in the syntax tree. Narrower (a page helper in `render_html.py` would not count), but a call through a dict or an attribute would be missed in silence. |
| D2 | When is the code read? | At the import of `data_export`. | At the export: an edit during a 25-minute build would be hashed though the old code ran. |
| D3 | What happens to the revision? | A new generation with linked data files, published as a full export is. | Commit out of the generation's name, DATA.md rewritten in place: two different DATA.md under one cited generation, and a kill between two writes leaves a manifest that does not fit its files. |
| D4 | How is "only the revision moved" recognised? | The key computed with the previous commit equals the previous key. Needs no new manifest field, so no new format. | A second hash in the manifest: a field more for every reader. |
| D5 | How is DATA.md rewritten? | Rendered again by the full export's function, on the unpacked SQLite copy. | Replacing the citation strings in the old text: faster by seconds, wrong as soon as a sentence depends on the revision in another way. |
| D6 | `generated_at` after a revision alone? | New: the generation and its manifest are made now, by that revision. | The old time: the manifest would name a revision younger than itself. |
| D7 | Which failures still stop the build? | Those that say the store or the output folder must not be read or written now, and any failed release. An unfit store feeds the pages too. | Render after every failure: pages would show what the export had just refused as erased. |
| D8 | How does the publication check see it? | A mark on the Daten page, the file that is wrong. Written anew by each build, so it cannot go stale. | A field in `features.json` (a new version of its schema) or no `build-finished` file (the deploy would name the wrong cause). |
| D9 | Does the page print the reason? | No, a fixed German sentence. The reason can hold paths, SQL and English, and goes to stderr. | The escaped reason. |
| D10 | A forced export beside `--data-manifest` fails? | The pages show the override as asked, the exit code is 1, the page carries no mark: what it offers did not come from the failed export. | Mark it too. |
| D11 | Setext headings: turn or refuse? | Turn into `#` headings. | Refuse: a failed export over a way of writing Markdown. |

Architecture: one new module (`import_closure.py`, group base: two functions over source text, no knowledge of the
export). Second shape considered: the closure inside `data_export.py`; rejected because its tests would then need the
real tree. No other new boundary.

Failure modes: a link that the file system refuses (copy instead); a data file damaged since the last export (hashes on
the revision path find it, full export); a kill between the two renames (as today: the next build finds no valid
manifest for the folder and exports). No critical gap.

What already exists: `_link_or_copy` in `publish_release.py` (moves to `data_manifest.py`), the publishing renames,
`file_problems` with full hashing, `validate_publication_directory`.

Not in scope: items 6 to 8 except where the changed code reads the previous manifest; function-level inputs (D1);
recipes r1, r2, r5, r7 and `_write_speech_overview`, which another branch changes.

Not run: the review skill's outside voice (Codex). `docs/agents/review-checklist.md` places the Codex pass on the
finished branch, at landing.

NO UNRESOLVED DECISIONS
