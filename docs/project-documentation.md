# open-parlament Project Documentation

This repository builds a static, local preview of open-parlament: a primary-source view of German Bundestag activity. The pipeline fetches official DIP Plenarprotokoll data and renders one fixed public experience with a sitting catalog, protocol dossiers, votes, laws, MP/profile pages, source links, and an optional labelled AI-summary layer. Operator enrichments control acquisition work, not visitor visibility.

The codebase is intentionally small. There is no package manager or web framework; the scripts use Python standard-library modules plus public HTTP APIs.

## Prerequisites

- Python 3.11 or newer.
- No third-party Python packages are required at runtime.
- `DIP_API_KEY` is required for online fetch/update commands.

## Project Map

```text
.
|-- README.md
|-- CITATION.cff
|-- .env.example
|-- docs/
|   `-- project-documentation.md
|-- tests/
|   |-- fixtures/
|   `-- test_*.py
`-- scripts/
    |-- preview_site.sh
    |-- build_site.py
    |-- validate_dip_protocol.py
    |-- speech_kinds.py
    |-- protocol_text.py             # how the parser reads Protokoll XML text: whitespace rule, paragraph join, page anchors left out
    |-- render_html.py
    |-- persist_store.py   # library; run as a script it refuses
    |-- person_registry.py
    |-- stable_ids.py
    |-- politikfelder.py
    |-- dip_text.py                  # DIP abstracts and committee names as display text
    |-- person_corrections.json
    |-- facts.py
    |-- dip_cache.py                 # cross-run DIP caches (Vorgang Drucksachen, /person records)
    |-- prefetch_dip_bulk.py         # fills those caches for a closed Wahlperiode from a few bulk DIP lists
    |-- validate_store_gate.py       # the merged-store gate: replay (keeps the input store's persons and pages, groups like a fresh build), integrity, order independence, links, export (run on a clone)
    |-- build_revision.py            # the build revision an export cites; the release gate
    |-- publish_release.sh    # wrapper for publish_release.py: versioned data release (dry run by default)
    |-- release_changes.py           # changes.json / CHANGES.md of a release
    |-- release_version.py           # calendar version YYYY.MM.DD[.N] and tag data-<version>
    |-- stammdaten.py                # MdB-Stammdaten (C1): private cache, reader, seat cross-check
    |-- abgeordnetenwatch.py
    |-- measure_aw_match_share.py    # read-only: the abgeordnetenwatch ext_id match share of WP 18/19 Redner
    `-- features/
        |-- __init__.py
        |-- loader.py
        `-- <addon>.py
```

Generated preview data lives under `.context/site/` by default. `.context/` is gitignored and should be treated as local build output/cache, not source.

## How The Pipeline Works

```text
scripts/preview_site.sh
  |
  | calls
  v
scripts/build_site.py
  |
  | fetches catalog/detail data with
  v
scripts/validate_dip_protocol.py
  |
  | optionally enriches speakers through
  v
scripts/abgeordnetenwatch.py
  |
  | writes JSON + HTML detail pages through
  v
scripts/render_html.py
  |
  | optionally rebuilds graph store through (a library; the staged rebuild calls it)
  v
scripts/persist_store.py
```

The build has two modes:

- Offline render: rebuilds HTML from cached JSON/database files and makes no external API calls.
- Online update: fetches or refreshes DIP data, roll-call vote data, abgeordnetenwatch profiles, optional LLM summaries, the optional MdB roster, and the optional MdB-Stammdaten file behind the seat counts.

## Important Files

### `scripts/preview_site.sh`

Primary developer entry point for local previewing. It loads `.env.local`, chooses a port and output paths, calls `build_site.py`, then starts a background `python3 -m http.server` for the generated static site.

Default behavior is intentionally offline:

```bash
scripts/preview_site.sh
```

This renders from cached files in `.context/site/data` and does not call the DIP API. To fetch or refresh data, run one of the online modes:

```bash
scripts/preview_site.sh update --limit 2 --detail-limit 2
scripts/preview_site.sh refresh --document-number 21/87
scripts/preview_site.sh fetch --document-number 21/87 --summary-mode off
```

The aliases `update`, `refresh`, and `fetch` all mean "online build." Everything after that word is forwarded to `build_site.py`.

The script also manages the preview server:

```bash
scripts/preview_site.sh stop
```

The preview server binds to localhost only by default. Set `PREVIEW_BIND=0.0.0.0` when you intentionally want to expose the generated site on the LAN.

Key defaults:

| Setting | Default | Purpose |
|---|---:|---|
| `PORT` | `${CONDUCTOR_PORT}` or `8000` | Local HTTP server port |
| `PREVIEW_BIND` | `127.0.0.1` | HTTP server bind host |
| `OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR` | `.context/site` | Static site output directory |
| `OPEN_PARLAMENT_PREVIEW_PID_FILE` | `.context/site-server.pid` | Background server PID |
| `OPEN_PARLAMENT_PREVIEW_LOG_FILE` | `.context/site-server.log` | Server stdout/stderr |
| `OPEN_BROWSER` | `1` | Opens the preview URL on server start; set `0` to disable |

When the server is already running, the script only rebuilds files and prints a refresh message. The server does not need to restart because `http.server` reads files from disk on each request.

### `scripts/build_site.py`

Main static-site builder. It coordinates fetching protocols, generating dossier JSON/HTML, rebuilding the SQLite graph store, writing index pages, and collecting bill/MP pages.

It creates these directories under the output directory:

```text
.context/site/
|-- index.html
|-- puls.html
|-- overview.html
|-- sources.html
|-- database.html
|-- data/
|   `-- exports/            # distribution SQLite + table/recipe CSVs + DATA.md + datenstand.json
|-- feeds/                  # week-radar.json on every build; week-radar.xml (RSS) only with OPEN_PARLAMENT_SITE_URL
|-- protocols/
|-- bills/                  # always published; honest empty state without matching data
|-- votes/                  # votes/index.html: Abstimmungen archive across all built sittings; always published like bills/
`-- abgeordnete/            # always published; observed MPs remain available without a full roster
```

Important generated files:

| Path | Purpose |
|---|---|
| `index.html` | Homepage with direct entries to the latest generated sitting and the selected sitting week |
| `puls.html` | Wochenübersicht and week radar (docs/designs/puls-wochenradar.md): the newest dated sitting week (or `--week`) with one chip per sitting, "Themen der Woche" ranked by speech count and named by DIP Vorgang titles with a receipt on every row, and the Wochenvergleich band incl. the week's roll-call votes; when `data/sitzungskalender.json` exists, the header also names the next planned Sitzungswoche ("Nächste Sitzungswoche", chosen for the reader's date by a small inline script) |
| `feeds/week-radar.json` | The week radar as data, written on every build: the shown week and the 11 weeks with a Sitzung before it, newest first, with the ranked rows, the Redeanteil as `fraktion`/`sprechrolle` counts and links relative to the site root. `schema_version` 1: fields are only added; a rename or removal raises it. Scanned by the publication check. See README §7 |
| `feeds/week-radar.xml` | RSS 2.0 feed of the same weeks, one item per finished week (GUID like `2026-W43`). Written only when `OPEN_PARLAMENT_SITE_URL` is an absolute `https://` URL ending in `/` with no user or password, whitespace or control character; a build without it, or with an invalid value, deletes an older feed. Scanned by the publication check |
| `overview.html` | Protocol/catalog overview |
| `sources.html` | Sources/method page |
| `database.html` | "Daten" page: download panel, Datenstand, the executed SQL recipes, schema and foreign-key reference, or a clear SQLite-too-old explanation |
| `data/features.json` | Schema-v2 publication manifest with fixed presentation and acquisition states |
| `data/plenarprotokoll-catalog.json` | The whole DIP protocol catalog as of the last online build (`{"authoritative": true, "fetched_at": …, "protocols": […]}`); completeness is judged against it, so only an online build writes it. A build fetches it in full (48 DIP requests) when it is missing or its last full fetch (`full_fetched_at`) is more than 7 days old; otherwise the closed Wahlperioden and the Sonderdrucke come from the cache and only the newest Wahlperiode (plus any closed one whose sittings still disagree on having XML) is fetched, and the merge is used only when it adds up to DIP's total count |
| `data/plenarprotokoll-<slug>.json` | Cached enriched report for one protocol |
| `data/xml/plenarprotokoll-<slug>.xml` | The protocol's Plenarprotokoll XML as fetched; `--offline --repersist` re-reads Reden and Beiträge from it, so a change to what counts as a Rede needs no re-fetch; `--fetch-xml` fills it for reports built before |
| `protocols/plenarprotokoll-<slug>.html` | Dossier page for one protocol. Each vote panel introduces the recorded subject, date, outcome and raw counts, then shows the committee citation when available, an associated Bundestag report link when available, the DIP abstract of each named Vorgang (the first 3 Vorgang blocks open, the rest folded behind "N weitere Vorgänge anzeigen" when at least 2 would be hidden), the tallies, the Abweichler per Zusammenschluss (a vote-wide "Niemand stimmt anders" only when every group's Einzelstimmen are complete, the groups add up to the vote's total and there is no Abweichler; one vote-wide gap note when no group lists its Einzelstimmen, a group lists Einzelstimmen but has no tally row, or the complete groups do not add up to the total; a group with missing Einzelstimmen carries its own note) and the Einzelstimmen; its first panel carries `id="vote-<id>"`, which the archive links to |
| `abgeordnete/index.html` and `abgeordnete/<person_id>.html` | MP index/detail pages with roster data, speeches, and roll-call vote participation; a retired or guess-merged person key is a redirect page to the surviving person (see [docs/stable-ids.md](stable-ids.md)) |
| `votes/index.html` | "Abstimmungen" archive, rendered from the store (`votes_archive_rows` over `features.votes.stored_votes`): every roll-call vote in the store, which holds the sittings with a Dossier, including votes without a TOP assignment, reverse-chronological and grouped by month, with a Fraktion filter and a Politikfeld filter (`?politikfeld=Migration` opens it filtered); each row links to the vote's panel, names the type of its first Drucksache the sitting links (the vote's own TOP first) and, where every group's Einzelstimmen are complete and the groups add up to the vote's total, its Abweichler count |
| `data/open-parlament.sqlite` | SQLite graph store; an online update and `--offline --repersist` rebuild it, and every render reads it (an `--offline` render without a store refuses) |
| `data/exports/datenstand.json` | Manifest the Daten page renders from: file sizes/checksums, Datenstand, coverage, schema data dictionary, executed recipe rows |
| `data/exports/g-<hash>/` | One export generation's files (distribution `.sqlite.gz`, table `.csv.gz` extracts, six plain recipe `.csv` files and `DATA.md`); the previous generation is deleted only after `datenstand.json` switches to point at the new one |
| `data/abgeordnetenwatch-cache.json` | Speaker/profile resolution cache |
| `data/sitzungskalender.json` | The Bundestag's planned Sitzungswochen (first and last day per week, by year), read from the `.ics` files linked on the Sitzungskalender page (`scripts/sitzungskalender.py`). An online build refreshes it when it is more than 7 days old, and from October on daily until next year's calendar is listed; only `https://www.bundestag.de` files are fetched, and a failed refresh keeps the old cache with a warning. `--offline` never fetches. Without the file `puls.html` has no "Nächste Sitzungswoche" line |
| `data/dip-drucksache-text-cache.json.gz` | For votes whose Vorgang has no DIP abstract: the DIP `/drucksache` metadata of each Drucksache number the vote names (type, Urheber, Vorgangsbezug, PDF URL), and the `/drucksache-text` full text of the Anträge and Entschließungsanträge among them. The vote panel and `documents.forderung` quote the Antrag's operative part from it (`scripts/antrag_text.py`, re-extracted on every persist and render, so a rule change needs only `--offline --repersist`). Filled by the online build after the Vorgang cache (skipped when that fetch found DIP down), only for misses and for numbers DIP had no record for or had not yet linked to a Vorgang; saved atomically, only when something was fetched, and byte-identically for unchanged content (gzip without timestamp). An unsupported version or a read error stops the build with the file untouched; corrupt content is moved to a `.corrupt` file and read as empty. `--offline --repersist` refuses if a vote with a known passage (`extracted` or `no_passage` in `votes.passage_state`) would become `not_fetched` |
| `data/dip-vorgang-cache.json` | DIP Vorgang records (Sachgebiet, Sachbegriffe, abstract) and the Vorgang each Drucksache number resolves to, which the Politikfelder are derived from. Only an online build fetches it (batches of 100 ids, then one lookup per Drucksache number; the fetch pauses 0.5 s before every DIP request and a lookup takes two requests, so it stays near 1.5 requests a second and the first fill of about 2,400 numbers takes about 45 minutes; later builds fetch only what is new or has no Sachgebiet yet; a Vorgang fetched again merges into its cached record, so a field DIP's answer gives as empty keeps the cached value, a vote's title and abstract included, while the fields the answer fills are replaced). Drucksache numbers are taken by the store's rules: DIP's `herausgeber` and the XML host decide what is a Bundestag Drucksache, and numbers are in canonical form. The cache is saved atomically, its temporary file staged in the private directory beside OUTPUT (`.OUTPUT.private/`, `person_registry.private_dir`); corrupt JSON is moved to a uniquely named `.corrupt` file, preferably there. Unsupported versions and read errors stop the build before fetch or writes, leaving the cache untouched. `--offline` builds read it and never call DIP; a TOP or vote whose entry is missing is stored as `untagged` with source `not_fetched`, and the build log counts them. `--offline --repersist` refuses if a previously known TOP or vote would become `not_fetched`; already-missing identities may remain missing or recover, and new missing identities do not block replay |
| `data/dip-vorgang-drucksachen-cache.json` | A Vorgang's Drucksache positions, kept only for a Vorgang met in a sitting of a closed Wahlperiode (one before the catalog's newest) and without expiry; a current-Wahlperiode Vorgang is still extended by DIP, so it is cached within one build only. Written by `scripts/dip_cache.py` after every sitting (atomic; an unreadable file is an empty cache) and filled in bulk by `scripts/prefetch_dip_bulk.py`. Delete it to fetch afresh |
| `data/dip-person-cache.json` | DIP `/person` records with their fetch time, used by a build for 30 days (`PERSON_MAX_AGE_DAYS`), then fetched again when needed. An expired record stays in the file until a new answer replaces it, because the store gate rebuilds the MdB list from this file. Only successful fetches are cached. Written like the file above. Delete it to fetch afresh |
| `data/dip-bulk/wp<N>/` | Staging of `scripts/prefetch_dip_bulk.py`: one `drucksachen-<from>_<to>.json` per month chunk of Wahlperiode N, each written only once it matches DIP's own count, plus `total.json` and `vorgaenge.json`, so a run DIP stops resumes at the first chunk not staged. Never read by the build |
| `data/coverage-exclusions.json` | The reviewed exclusion list: sittings kept out of the build whatever the parser says, recorded by `--exclude-document-number` with a reason code and a sentence (`--exclusion-reason`, `--exclusion-detail`; ADR 0005) and counted on the Daten page as "nicht erfasst (ausgeschlossen)". Every later run, online or offline, leaves each recorded sitting out; `--include-document-number` takes one off |

`build_site.py` can run directly, but the preview shell script is usually more convenient because it also serves the files:

```bash
python3 scripts/build_site.py --offline
python3 scripts/build_site.py --document-number 21/87
```

### `scripts/build_demo_site.py` and `scripts/extract_demo_fixture.py`

`build_demo_site.py` turns the committed Plenarprotokoll 21/84 TOP 32 a/b fixture into a complete static site without credentials or network access. It is the implementation behind `scripts/preview_site.sh demo`, validates ordinary public output, and prints the exact dossier path plus the next online-update command.

The demo renders from a store, as every build does. It persists the fixture through the production rebuild (`rebuild_database_from_entries`, the path `tests/_site_store_fixture.py` uses) into `OUTPUT/data/open-parlament.sqlite`; the writer lock and staged copies go to `.OUTPUT.private` beside the output directory. The Abgeordnete pages and the dossier's speaker links are read back out of that store (`collect_abgeordnete`), and every page is rendered with it. Without a cached roster or MdB-Stammdaten the store holds the 16 people with a Rede or Beitrag in TOP 32 a/b (14 Redner, 2 with a Beitrag only) as protocol-only records, each with a profile page, and no seat counts. A fixture that does not carry the current speech rule (`speech_kinds.VERSION` in `validation_summary`) stops the demo with exit 1 before anything is staged, and an output directory whose store holds other sittings is refused by the rebuild and left as it was.

`extract_demo_fixture.py` reproducibly rebuilds that fixture from a local copy of the official XML transcript. It deliberately performs no download itself: an operator must explicitly supply the local XML path, and the script refuses an XML of another sitting, an unexpected document set or speech count rather than silently changing the acceptance case. The agenda item comes from the current parser through `validate_dip_protocol.xml_top_fields`, and `validation_summary` from `contribution_summary` over that one item, so the fixture carries the current speech rule and the counts made under it, exactly as a real report does. The output depends only on the XML (no date stamp; `protocol.xml_sha256` names the file), so re-running it on the same XML gives the same bytes. Re-run it whenever the speech rule or the parser's fields change; the demo refuses a fixture under an older rule.

```bash
curl -sSo /tmp/21084.xml https://dserver.bundestag.de/btp/21/21084.xml
python3 scripts/extract_demo_fixture.py \
  --xml /tmp/21084.xml \
  --output tests/fixtures/demo-report-21-84.json
```

### `scripts/publication_state.py`

Shared schema-v2 trust boundary for acquisition facts, presentation-state derivation, allowed source URLs, confined generated paths, and public-artifact validation. Producers and renderers use this module instead of independently guessing whether absent data means “not requested,” “failed,” or a genuine empty result.

## Fixed public presentation and enrichments

Every ordinary static publication has eight stable public destinations: Wochenübersicht, Sitzungen, Gesetzesvorhaben, Abgeordnete, Abstimmungen, Daten, Quellen, and So arbeitet der Bundestag. Below 1024px, the shared header keeps Wochenübersicht and Sitzungen visible and groups the other six links under the native “Weitere Bereiche” disclosure; at wider sizes all eight links are visible. Public components load unconditionally; no gear, `data-feature-*` CSS gate, or general browser preference decides whether they exist.

Votes, profile links, and the full roster have explicit acquisition states: `not_requested`, `complete`, `partial`, or `failed`. Renderers derive contextual public copy from those facts. A successful lookup with zero matching votes is therefore different from a build that never requested vote data. `data/features.json` aggregates those facts and `sources.html#datenstand` explains them.

AI summaries are controlled separately through `reuse`, `off`, `auto`, and `required` modes. A usable summary is expanded by default, permanently labelled `KI-generiert · nicht redaktionell geprüft`, and has 3–5 distinct resolvable citations. The browser stores only the global expanded/collapsed preference under `open-parlament-ai-summaries-v1`.

Online updates preserve previously cached votes, profiles, summaries, and roster rows when their enrichment is omitted. Selecting an enrichment refreshes that source instead. Votes are selected by default (`--no-votes` opts out): a vote scan's result replaces that sitting's cached votes, except that a scan failing for a network or server reason keeps the whole cached dossier when it holds votes.

```bash
# Publish every experience from the current cache.
scripts/preview_site.sh

# Acquire selected optional data during an online update (votes are on by default).
scripts/preview_site.sh update --enrich aw-profiles

# Acquire every non-LLM enrichment and explicitly regenerate summaries.
scripts/preview_site.sh update --enrich all --summary-mode auto
```

`features.json` is the committed enrichment configuration (it lists none; the built-in default is `votes`). Put personal enrichment defaults such as `{"enrich":["aw-profiles"]}` in gitignored `features.local.json`, not `.context/`, because `.context/` contains generated output rather than operator configuration. Legacy feature-selection inputs remain accepted with warnings through `0.5.x`, cannot remove published UI, and are scheduled for removal in `0.6.0`.

### `scripts/validate_dip_protocol.py`

Protocol extraction and enrichment engine. Given a DIP protocol id or document number, it:

- loads `.env.local` without overriding already-exported variables,
- fetches the official DIP Plenarprotokoll metadata,
- downloads the official XML transcript,
- parses agenda items, page ranges, speeches, speakers, and XML-linked Drucksachen; `scripts/speech_kinds.py` decides what in the XML is a Rede and what is a Beitrag of another kind (Zwischenfrage, explicitly typed written submission, Kurzintervention, Erwiderung, mündliche Erklärung (kind `erklaerung`), a question/answer of a Befragung or Fragestunde, or an Ansprache of the presidium or a guest that a reviewed list in `scripts/reviewed_units.json` names; ADR 0004; the same list names what a whole unit is where the wording rules read it otherwise, ADR 0002 amendment 2026-11-23), so only Reden land in `xml_speakers` and the rest in `xml_contributions`; a speaker marker (`<p klasse="redner">`) that stands directly in a non-Fragestunde TOP, outside any `<rede>`, is placed by its reviewed `loose_*` entry in `scripts/reviewed_units.json` (`mark_loose_markers`; a Rede, or a turn joined to the neighbouring `<rede>`; an unlisted one refuses the sitting; ADR 0004); a `<p klasse="N">` presidium label that stands directly in a TOP counts as a tag for `N<ordinal>` with the `<name>` elements (`validate_dip_protocol.name_tags`) and is chair text unless an entry names it, which applies only where another person chairs (20/196 Özoğuz; ADR 0004 amendment 2026-11-28); a Rede the source prints outside any `<tagesordnungspunkt>` (18/44, 18/49) is wrapped in a TOP named by the protocol's Inhaltsverzeichnis (`adopt_reden_outside_tops`, marked `top_source`), and a sitting where that cannot be done is refused; explicitly typed written submissions without a source-supported TOP remain at sitting level. DIP kind differences are retained in a diagnostic artifact and summarized by a warning. The report's `validation_summary.speech_kinds_version` records its parsed rule, while `speech_rule_inputs` records the rule version actually persisted for each protocol,
- fetches related DIP `/vorgangsposition`, `/aktivitaet`, and `/person` records,
- scans Bundestag roll-call vote pages and places each vote of the sitting through `scripts/vote_links.py` (`attribute_votes`): by the six-step rule of `scripts/vote_links.py`: every TOP that shares a Drucksache with it (printed in the XML or held by a DIP Vorgang of the TOP), else the one TOP whose heading or Vorgang title matches; then the section where the chair calls the vote, the vote's Einzelplan, and the dropping of umbrella, neighbouring and non-third-reading TOPs (the rule and `votes.top_link_step` are in `docs/data-methods.md`); a vote with no such TOP remains attached to the Sitzung (`sitting_votes`). The replay of cached reports, the carry-forward of an older report and the run right before persist use the same function. A sample of the links was read against Protokoll and DIP by AI agents; every link of a vote that a later step placed or that sits under several TOPs needs a reviewed entry in `scripts/reviewed_vote_links.json` before a release (loader `scripts/reviewed_vote_links.py`; an entry with action `drop` removes a one-off wrong link, `flag` keeps an unsure one with its note in `agenda_item_votes.review_note`, each is recorded in `vote_link_reviews`, `vote_links.links` applies them on every placement, and a stale entry stops the run),
- scrapes each vote's own detail page for bundestag.de's stated Beschluss result (falling back to a yes/no majority when none is stated) and the associated report link from the Debatte panel; the XLSX Namensliste link comes from a separate Namenslisten list page, matched by date and normalized title,
- optionally generates per-agenda-item LLM summaries.

It prints a validation report JSON to stdout:

```bash
python3 scripts/validate_dip_protocol.py --document-number 21/87 > .context/report.json
```

This is the lowest-level command to use when debugging extraction quality for a single protocol.

### `scripts/render_html.py`

Standalone HTML renderer for a single validation report JSON. `build_site.py` imports it for dossier pages, but it can also be used directly:

```bash
python3 scripts/render_html.py .context/report.json .context/report.html
```

The renderer owns the detailed dossier page HTML, shared site header styles, party colors, vote labels, source links, speaker/profile links, summary presentation, the `PARLIAMENTARY_GLOSSARY` of parliamentary terms (shown as hover/focus explanations on bill pages and listed under "Parlamentarische Begriffe" on `sources.html`), the dossier script that opens a speech linked by its URL fragment (`speech_hash_runtime_script()`), and a footer nav whose Daten link is predicted, before the export runs, by `dossier_database_page_href()` in `build_site.py` from the same conditions the SQLite export uses; a build whose export later fails with `DataExportUnavailable` (old SQLite) still shows the link, landing on `database.html`'s own explanation rather than the recipes page.

The dossier's Meiste Reden sidebar lives here too. On desktop it is sticky and its rows scroll inside the panel; at 1120px and below it renders collapsed to `ATTENTION_PREVIEW_ROWS` rows (`ATTENTION_PREVIEW_ROWS_PHONE` at 720px and below) behind an expand button, protocols without agenda items or extracted speeches get a plain notice instead of a ranking, and print output shows every row without controls. Ranking row labels strip recognized procedural boilerplate from the start of the agenda heading and keep the full normalized heading in the link's `title` tooltip. Both row counts are module constants near the top of the file. An `IntersectionObserver` in `attention_runtime_script()` also tracks which ranking row is "current" as the reader scrolls, setting `aria-current="true"` on the matching `.attention-row` and scrolling it into view inside the list; the observer itself switches off wherever the static-layout media query matches (`ATTENTION_STATIC_LAYOUT_QUERY`, shared between the CSS and the script), since there is no rail to mark "you are here" on. The highlight's styling is `@media screen` only, so printing shows no marker even though the observer keeps running.

### `scripts/persist_store.py`

SQLite persistence layer. It turns a validation report JSON into a linked entity graph with tables for parties, MPs, protocols, agenda items, proceedings, documents, speeches (Reden only), contributions (Beiträge), votes, vote fractions, and individual vote members.

MP source records are bound to persons by `person_registry` (`bind` per occurrence, `reconcile` per build): merges that rest on a shared DIP, Redner-ID or abgeordnetenwatch id and reviewed corrections are durable, guarded name+party matches are recomputed on every reconcile; see [stable-ids.md](stable-ids.md). This lets MP detail pages show speeches and roll-call vote participation even when abgeordnetenwatch resolution is disabled or unavailable, while rows with conflicting external IDs remain separate.

It is a library: `build_site.py` persists every report through its staged rebuild. Run as a script it refuses and names `--offline --repersist`, because a single report written into an existing store bypassed that rebuild.

`require_build_store(conn, db_path)` refuses an exported distribution copy (nonzero `user_version` or a `datenstand` table) as the build store. `connect`, the facts engine (`run_facts_engine`) and the staged rebuild (`_rebuild_database_from_entries`) call it before they compute into, stage from or replace a store. Every read-only open of the build store (`open_checked_store`: the export, the offline render and re-persist, the coverage checks after an update) applies it too, followed by `require_current_schema`, and closes the connection when either refuses.

### `scripts/facts.py`

"Fakt der Woche": the metric registry (`laengste-rede`, `knappste-abstimmung`, `laengste-debatte`, `laengste-sitzung`, `meiste-abweichler`, `erste-reden` per sitting week, plus `aktivste-abgeordnete` and `meistdiskutierter-vorgang` per month), the surprise rule as pure functions (percentile against a same-Wahlperiode baseline, falling back to all coverage below `min_history_weeks`), and the persistence engine. `compute_and_store()` runs on every build right before the Daten export, snapshots three tables — `fact_metrics`, `facts`, `fact_sources` — and writes only when they differ from what is already stored. `build_site.py` calls it. The site has no Fakt der Woche pages since Stage 2 step 0 (`docs/plans/render-layer-and-order.md`); the tables stay in the build store and leave the export, until "Rebuild Fakt der Woche" (TODOS.md) decides what returns.

It also has a standalone read-only replay for evaluating the rule against a live store without writing to it, publishing pages, or touching the export:

```bash
python3 scripts/facts.py --replay 30 --cards /tmp/fakt-cards \
  --store .context/site/data/open-parlament.sqlite
```

`--replay N` prints the last N sitting weeks with `week_n` and the pass metrics; `--cards DIR` additionally writes sample SVG cards there.

### `scripts/abgeordnetenwatch.py`

Profile resolver for linking Bundestag speakers and roll-call vote members to abgeordnetenwatch.de politician profiles. It first tries the exact Bundestagsverwaltung speaker id (`ext_id_bundestagsverwaltung`) when available, then falls back to name plus party disambiguation. A merged `<redner id>` that holds two ids (`docs/source-errors.md` C2) is looked up by its first id (`derive.first_redner_id`), as the rest of the build reads it.

It uses a disk cache so repeat builds do not keep querying the API. Network failures degrade gracefully: the build continues without profile links instead of failing the whole site.

Requests keep to the API's fair-use limit: a 2.0 s minimum interval by default (`--abgeordnetenwatch-sleep`), and an HTTP 429 waits 60 s before each of up to 4 retries; a fifth 429 is recorded as a failed request. Only an answer is cached. A request that gets no answer (a refused or dropped connection, a timeout, a reply cut short, a body that is no JSON, an HTTP error, or an error reply from the API) is counted and never cached as "no match"; after 8 connection failures or error replies in a row (HTTP errors, 429 included, do not count) the resolver stops asking for the rest of the run. A resolver built with `enabled=False` never asks: `lookup_ext_id` answers from the cache only. The cache is written to a temporary file of its own beside it (a unique name, mode 0644) and renamed over the old one, so a run stopped mid-write keeps the previous cache and two runs never share a temporary file.

### `scripts/measure_aw_match_share.py`

A read-only measurement of how many WP 18/19 Redner an abgeordnetenwatch `ext_id_bundestagsverwaltung` lookup matches (A3 plan item 1.5, `docs/plans/a3-item-1-5-aw-match-share.md`). It opens the store in `OUTPUT_DIR` read-only, re-parses the cached XML of its WP 18/19 sittings in memory, and looks each distinct Redner-ID up through `AbgeordnetenwatchResolver.lookup_ext_id` (a merged `<redner id>` by its first id only, as the build asks; its M5 check lists the merged raw values with that first id's answer) against a scratch cache given with `--cache`, which a first run seeds from the store's own cache. It writes nothing under `OUTPUT_DIR` or in the store's private directory beside it, and refuses a `--cache` or `--json` path there, or a `--json` path that would overwrite one of its inputs.

```bash
python3 scripts/measure_aw_match_share.py .context/site \
  --cache .context/scratch/aw-cache.json --offline        # bounds and the request count, no requests
python3 scripts/measure_aw_match_share.py .context/site \
  --cache .context/scratch/aw-cache.json --json .context/scratch/aw-share.json
```

The first online run asks about every id, so the figure is as of that run; answers are kept in `<cache>.answers.json`, and a rerun asks only about the ids not yet answered. A run cut short still saves the answers file and the scratch cache, so the ids and `--name-fallback` searches it already answered are kept. An answers file with an entry that is not an answer (`hit`, `miss` or `failed`), that has no `cached_id`, or whose `cached_id` or `candidates` is not an integer or null is refused with exit 2, naming the file and the id; delete it to ask every id again. With `--offline` the printed request count is the number of ids without a `hit` or `miss` answer in the answers file, not every id; it is a lower bound, since an online run also asks again for an answered id whose cache entry is gone. A malformed or missing `scripts/reviewed_units.json` stops the script with exit 2 before anything is read. When the store's `mdb_zugehoerigkeiten` table lacks a Wahlperiode 18 or 19 row (a store built with a narrower `--roster-wahlperiode`), the script uses the MdB-Stammdaten zip instead and exits 2 if there is none. Requests go to abgeordnetenwatch at the pace of `--sleep` (default the resolver's 2.0 s; a smaller value is refused as faster than the fair-use limit). While any id is unanswered, each share is reported as a range (`bounds`), not a figure. Other options: `--stammdaten ZIP`, `--name-fallback`, `--verdicts JSON`. Exit code 0 is a complete result, 1 a lookup had no answer (rerun asks only about the ids not yet answered), 2 bad input. Tests are in `tests/test_measure_aw_match_share.py`.

Direct usage:

```bash
python3 scripts/abgeordnetenwatch.py \
  --ext-id 11005074 \
  --first-name Max \
  --last-name Mustermann \
  --fraktion SPD \
  --cache .context/site/data/abgeordnetenwatch-cache.json
```

### `PRODUCT.md` and `DESIGN.md`

Product intent and the design system. `PRODUCT.md` holds the thesis: a primary-source, receipt-backed civic radar for Bundestag activity. `DESIGN.md` holds the fonts, colors, spacing and aesthetic direction. Use them for product intent and constraints, not command reference.

### `docs/designs/`

Per-feature design docs written by review sessions (`PRODUCT.md` and `DESIGN.md` are the product-level design; `docs/designs/` holds one doc per feature). `puls-wochenradar.md` records the `puls.html` week radar: premises, measured evidence from the cache, the approach chosen, and the gate decisions; `puls-wochenradar-sketch.png` is its real-data wireframe. `fakt-der-woche.md` records the Fakt der Woche pages the same way: the approaches considered, the A0 replay result against the real store, and the feedback that became the A1 spec. `gesetzesvorhaben.md` records the redesign of the `bills/` overview and bill pages: the approved design decisions, the engineering review, and the executed browser and test evidence.

### `.env.example` and `.env.local`

`.env.example` lists supported local secrets:

```bash
DIP_API_KEY=
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
```

Copy the keys you need into `.env.local`. That file is gitignored. `DIP_API_KEY` is required for online DIP fetches. LLM keys are only needed when summaries are generated or refreshed.

## Important Commands

### Running Tests

The automated test suite uses only Python's standard-library `unittest` module. It runs from committed fixtures under `tests/fixtures/` and does not require network access, `.context/`, or `.env.local`.

```bash
python3 -m py_compile scripts/*.py
python3 -m unittest discover -s tests -v
```

GitHub Actions runs the same checks on Python 3.11, 3.12, and 3.13.

### Preview Site Commands

Show help:

```bash
scripts/preview_site.sh --help
```

Render cached data and serve it:

```bash
scripts/preview_site.sh
```

Fetch/update online data, then serve it:

```bash
scripts/preview_site.sh update --limit 2 --detail-limit 2
```

Build one specific protocol:

```bash
scripts/preview_site.sh update --document-number 21/87
```

Regenerate only from cached files into a custom output directory:

```bash
OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR=.context/alternate-site scripts/preview_site.sh
```

Run on a custom port:

```bash
PORT=9000 scripts/preview_site.sh
```

Start without opening the browser:

```bash
OPEN_BROWSER=0 scripts/preview_site.sh
```

Expose the preview on the LAN intentionally:

```bash
PREVIEW_BIND=0.0.0.0 scripts/preview_site.sh
```

Stop the background preview server:

```bash
scripts/preview_site.sh stop
```

### Build Script Options

The preview script forwards render options to:

```bash
python3 scripts/build_site.py [options]
```

Common options:

| Option | Default | Effect |
|---|---:|---|
| `--enrich ID` | `votes` | Acquire `votes`, `aw-profiles`, `mp-roster`, `mdb-stammdaten`, or `all` during an online update; repeatable. `votes` is on unless vetoed. `mdb-stammdaten` fetches the Bundestag's MdB-Stammdaten zip into the store's private directory (see "SQLite Store") |
| `--no-votes` | off | Skip the roll-call scan; beats `--enrich votes` and `--vote-scan-pages`. Cached votes and their state are kept |
| `--without-stammdaten` | off | Let a rebuild (online or `--offline --repersist`) go on with no MdB-Stammdaten file cached over a store built with one: the re-filed Stimmen go back under the page's groups and the seat tables stay empty. A cached file is still used; refused together with `--enrich mdb-stammdaten` |
| `--features-file PATH` | none | Read `{"enrich":[...]}` from another JSON file; legacy selection keys are deprecated |
| `--enable`, `--disable`, `--features` | deprecated | Accepted for one release; data selections map to enrichments but published UI is unaffected |
| `--list-capabilities` | off | Print operator enrichments and summary/developer controls, then exit before build work |
| `--explain-config` | off | Print effective enrichment configuration with provenance, then exit |
| `--list-features` | deprecated | Compatibility alias for `--list-capabilities` through `0.5.x` |
| `--include-dev-view` | off | Include developer markup only in a separate, explicit output directory |
| `--validate-publication PATH` | none | Validate a completed output tree's manifest and presentation surfaces |
| `--api-key KEY` | `DIP_API_KEY` | DIP API key for online fetches |
| `--limit N` | `0` | Acquire only the newest N protocols of `--protocol-wahlperiode`; `0` means no cap. The catalog is always fetched whole |
| `--protocol-wahlperiode N` | `0` | Acquire only sittings of this Wahlperiode: `--limit` counts its newest protocols and `--backfill-incomplete` acquires only its gaps; `0` means every Wahlperiode. A plain update with `--limit 0` is not narrowed by it. The catalog is always fetched whole |
| `--detail-limit N` | `5` | Number of fetched protocols to enrich into detail pages; `0` means all, `-1` means none |
| `--document-number NUM` | none | Acquire only this protocol; can be repeated. The catalog and every cached dossier are kept |
| `--dossier-document-number NUM` | none | Generate/regenerate an extra dossier without restricting the catalog; can be repeated |
| `--output-dir PATH` | `.context/site` | Static site output directory |
| `--offline` | off | Render only from cached files; makes no DIP/XML/vote/profile/LLM requests |
| `--fetch-xml` | off | Download the Plenarprotokoll XML of every cached report that has none in `OUTPUT_DIR/data/xml/` (public bundestag.de files, no API key), then exit; not combinable with `--offline`, `--repersist` or `--backfill-incomplete`. `--offline --repersist` re-reads Reden and Beiträge from those files |
| `--repersist` | off | With `--offline`: persist every cached report into a fresh SQLite store (MdB roster rows and stored facts kept), re-reading Reden and Beiträge where cached XML exists. A report with stale counting rules and no XML is refused; fetch its XML first with `--fetch-xml`. The new store replaces the old one only when every report persisted; any failure exits 1 and leaves the previous store untouched. It is also refused, with the store untouched, if the Vorgang cache (`data/dip-vorgang-cache.json`) would make any previously known TOP or vote `not_fetched`, or a vote whose context was known (`resolved` or `none` in `votes.context_state`) `not_fetched`; run an online update or restore the cache. Already-`not_fetched` identities may stay missing or recover, and new missing identities do not block replay. Legacy schemas 1–4 upgrade when both Politikfeld tag tables are absent; a missing single tag table or an unreadable store refuses replay. See README "Re-persist the cached reports" |
| `--today YYYY-MM-DD` | `SOURCE_DATE_EPOCH` (UTC) or the current date | Build date: `puls.html` decides running vs. past week from it, states the age of an older week, and prints it as "Auswertung vom"; the homepage uses the same date to label its selected week |
| `--week YYYY-WW` | newest dated week | ISO sitting week, validated against the archive; refused before any file is written when it is not among the cached dossiers (offline) or the dossiers this run builds or preserves (online); online, a week whose dossiers all fail to build stops the run after the dossiers, before `puls.html`. Both `puls.html` and the homepage use that week |
| `--database-path PATH` | `OUTPUT_DIR/data/open-parlament.sqlite` | SQLite output path. A downloaded distribution copy (an exported release SQLite, marked by a nonzero `user_version` or a `datenstand` table) is refused as the store before anything is computed, staged or replaced, and the file is left as it was |
| `--backfill-incomplete` | off | Acquire exactly the sittings the build reports as incomplete (missing, or votes/speeches not fully acquired), except a sitting whose only gap is withheld units (ADR 0005: a parser rule or the reviewed list releases them, not a backfill); ignores `--limit` and `--detail-limit` but keeps `--protocol-wahlperiode`; not combinable with `--document-number`. Judged from the first sitting of Wahlperiode 18 (v1 coverage), prints the judged range and the selected sittings per Wahlperiode before acquiring, and by default waits 2 s between DIP requests and scans up to 200 roll-call pages. Every cached dossier is kept whatever an update acquires |
| `--exclude-document-number NUM` | none | Keep this sitting out of the build whatever the parser says (repeatable, online runs only; a number DIP does not list is refused) and record it in `data/coverage-exclusions.json` with `--exclusion-reason` and `--exclusion-detail` (both required); add a number only after reading its rejection diagnostic. Any other rejected source still stops the build before the store is replaced |
| `--exclusion-reason CODE`, `--exclusion-detail TEXT` | none | Why the sittings of `--exclude-document-number` stay out: `source_defect`, `not_narrowable`, `awaiting_rule` or `awaiting_acquisition`, and one sentence (ADR 0005) |
| `--include-document-number NUM` | none | Take this sitting off the exclusion record (repeatable; needs an online run) |
| `--person-limit N` | `0` | Number of distinct person records fetched per dossier; `0` means all seen people |
| `--vote-scan-pages N` | `30` (`200` with `--backfill-incomplete`) | Roll-call list pages scanned per sitting. `0` turns votes off (like `--no-votes`); a sitting older than the window is `partial` (`scan_budget_exhausted`) |
| `--roll-call-list-id ID` | `BT_ROLL_CALL_LIST_ID` or `484422-484422` | Bundestag roll-call vote filterlist id used for list-page scraping |
| `--sleep SECONDS` | `0.0` (`2.0` with `--backfill-incomplete`) | Delay between DIP API requests |
| `--no-abgeordnetenwatch` | deprecated | Explicitly veto profile resolution during the compatibility window |
| `--abgeordnetenwatch-cache PATH` | `OUTPUT_DIR/data/abgeordnetenwatch-cache.json` | Profile cache location |
| `--abgeordnetenwatch-sleep SECONDS` | `2.0` | Minimum delay between abgeordnetenwatch API requests (its fair-use limit: 30 requests a minute, at most one a second) |
| `--roster-wahlperiode N` | every period from 18 to the catalog's newest | Legislative period whose full MdB roster `--enrich mp-roster` fetches; repeatable. The Abgeordnete index lists the members of the newest |
| `--no-roster` | deprecated | Explicitly veto full-roster acquisition during the compatibility window |

Daten export options (`data/exports/`, the Daten page's download panel, Datenstand and recipes):

| Option | Default | Effect |
|---|---:|---|
| `--data-base-url URL` | `data/exports/` or `$OPEN_PARLAMENT_DATA_BASE_URL` | Where the page's download links point; absolute only for `https://`, `http://` or a leading `/`. Refused at the start of the build (the modes that render nothing, `--fetch-xml` included, do not check it), together with a malformed `--data-issues-url` and a release `--data-tag` beside `$OPEN_PARLAMENT_DATA_MANIFEST`: a host that does not parse, a port that is no number or past 65535, a base with no host, any other `scheme:` (also `https:/host/` and `https:host`), a backslash (browsers read `/\host/` as another site), whitespace or a control character anywhere, a query or fragment, and a URL with credentials. A refusal never prints a value that holds `@`, `?`, `#` or a non-ASCII character, since it may carry credentials or a token |
| `--data-manifest PATH\|URL` | `OUTPUT_DIR/data/exports/datenstand.json` or `$OPEN_PARLAMENT_DATA_MANIFEST` | Which manifest the Daten page renders from; a URL is an explicit opt-in fetch (10 s timeout, 32 MB cap) and is rejected under `--offline`. The local export is skipped while an override is given (unless `--force-export`) |
| `--force-export` | off | Re-run the export even when its inputs (store, recipe SQL/metadata, codebook input bytes, build revision, export format, tag, licence, issues URL, coverage counts) are unchanged, or when `--data-manifest` would otherwise skip it |
| `--data-tag TAG` | `local` | Tag of the export; it ends every file name of the generation and shows as "Release <tag>". Either `local` or a release version `YYYY.MM.DD[.N]` (`scripts/publish_release.sh --next-version` prints it); the parser refuses anything else. A release tag also requires a bare 12-digit build revision and committed authored inputs |
| `--data-license TEXT` | the short string of `LICENSE-DATA.md`, or `$OPEN_PARLAMENT_DATA_LICENSE` | Licence string recorded in the manifest and shown on the page. A release (`publish_release.sh`) refuses any string other than the default, so an override is for local exports only |
| `--operator-file PATH` | none or `$OPEN_PARLAMENT_OPERATOR_FILE` | Local JSON file (outside git) with the operator's values for `impressum.html` and `datenschutz.html`; see "Operator file" below |
| `--data-issues-url URL` | none or `$OPEN_PARLAMENT_DATA_ISSUES_URL` | Optional "Datenfehler melden" footer link on the Daten page, labelled "(GitHub)" only for an `https://github.com` URL; must start with `https://`, `http://`, `mailto:` or `/`. Use `https://github.com/LucaAlv/open-parlament/issues/new?template=datenfehler.yml&seite=database.html` (the repository has been public since 2026-11-06): it opens the Datenfehler form with the page filled in |

The export writes a distribution copy of the store (`speeches.paragraphs_json` dropped, the facts engine's tables `fact_metrics`, `facts` and `fact_sources` left out, `mp_canonical` and `datenstand` tables added, requires SQLite ≥ 3.35) plus one CSV.gz per table (except `schema_migrations`, which remains in SQLite) and executes the `RECIPES` SQL statements against it; `export_format` (currently `38`; v2 made every row id a stable text key, v3 added `contributions.csv.gz` and kept only Reden in `speeches`, v4 keys `documents` by issuer and number with one row per Drucksache and adds `documents.herausgeber`, v5 added the two Politikfeld tables `agenda_item_politikfelder` and `vote_politikfelder` and `proceedings.sachgebiet`, v6 corrected the abgeordnetenwatch MP column source tags, v7 added `vote_proceedings`, `votes.context_state` and `proceedings.abstract`, v8 added the nullable scraped `votes.debate_url` source link, v9 added `documents.forderung`, `forderung_state`, `forderung_version`, `vote_passages` and `votes.passage_state`; v10 added the codebook, recipe CSVs and typed artifact inventory, v11 makes recipes r1–r6 Wahlperiode-aware: each carries a `wahlperiode` column and r1, r2, r3, r5 and r6 group by it, v12 adds `LICENSE-DATA.md` (kind `license`) to every generation, v13 adds the MdB-Stammdaten tables `mdb_zugehoerigkeiten`, `party_seats` and `mdb_stammdaten_stand`, the manifest key `stammdaten` and r2's `sitzanteil_prozent`, v14 adds `vote_documents.rank`, `vote_fractions.rank`, `agenda_item_documents.url` and `agenda_item_documents.rank`, stores a missing vote total as NULL and leaves such votes out of r4, v15 renames r2 to `r2-textanteil-fraktion`, a Textanteil ordered by characters, and takes a vote's first sitting and r5's `erste_drucksache` by sitting number, so 21/99 comes before 21/100, v16 counts a Stimme for the group the MdB-Stammdaten prove on the vote's day where the roll-call page lists another and adds `vote_members.listed_party_id`, v17 adds the withheld Reden of ADR 0005 (`withheld_units`, `withheld_turns`) and makes `speeches.sequence` the source position, v18 adds the code `ansprache` to `contributions.kind` (ADR 0004), v19 adds `votes.application_result`, `votes.abweichler_count` and `vote_members.abweichung`, and r3 counts `vote_members.abweichung = 1`, v20 adds `agenda_item_votes.basis`, why a vote is linked to a TOP, v21 adds the bases `einzelplan` and `drucksache_call`, `votes.top_link_step`, `agenda_item_votes.review_note` and the empty table `vote_link_reviews`; v22 to v28 are listed in `README.md`, v29 leaves the three facts tables out of the export, and v30 adds `withheld_contributions`, `withheld_units.dip_person_id`, the withheld reason `erased` and the manifest list `withheld_beitraege` for units erased on request, ADR 0007, v31 names the renamed modules in the codebook (`scripts/persist_store.py`, `scripts/build_site.py`); the build store is `data/open-parlament.sqlite`, and v32 names the dataset open-parlament: the SQLite asset `open-parlament-<tag>.sqlite.gz`, the licence string, the codebook's citation line and its licence layers, v33 adds `withheld_units.would_be`, what each withheld unit would be if accepted, and v34 tags `withheld_units` and `withheld_contributions` `reason` and `reason_detail` as derived (the project's codes and messages, not DIP fields) and holds `withheld_units.would_be` to its values with a CHECK, and v35 licenses `withheld_units.reason` and `withheld_contributions` `reason`, `reason_detail` and `kind` as the project's own work, tags that `kind` as derived and says in the `withheld_units` caption that an erased or withheld unit may be a Beitrag; v36 words the data dictionary and the `withheld_turns` caption for a withheld unit read as a Beitrag, not a Rede, v37 gives each manifest `withheld_reden` entry the unit's `would_be` and lists a key whose `would_be` changed as `withheld_would_be_changed`, v38 adds `withheld_turns.would_be`, what a turn nested in a withheld unit would be where the unit's withhold entry reads it) is bumped whenever that CSV layout, transformation or provenance changes, including authored metadata and recipe output contracts.

Format 10, and 11 to 20 after it, keeps every artifact in the same generation. `files[]` is the only artifact inventory: `kind` is `sqlite`, `table_csv`, `recipe_csv`, `codebook` or (since format 12) `license`; every entry has a plain URL-safe basename `name`, nonnegative `bytes` and a SHA-256 `sha256`. SQLite stays first and retains `unpacked_bytes`/`unpacked_sha256`. Both CSV kinds have `rows`; table CSVs retain `id_columns` and `replacements`. There is exactly one codebook (`DATA.md`) and exactly one licence file (`LICENSE-DATA.md`, the bytes of the codebook input of that name, so its `sha256` equals `codebook_inputs["LICENSE-DATA.md"]`), and each `recipes[]` entry names its result file in `file`. Recipe `columns` and CSV headers follow the SQL cursor, including hidden IDs and header-only empty results. In particular r5's machine order is `proceeding_id, wahlperiode, title, typ, reden, sitzungen, erste_drucksache`; the HTML shows `erste_drucksache` before `reden` and `sitzungen`. LIMITs are unchanged. Since format 11 every recipe selects the Wahlperiode of its sitting (the prefix of `protocols.document_number`; for a vote, the first sitting whose TOP claims it, else `votes.protocol_id`) as its second column, or first where there is no hidden key. r1, r2, r5 and r6 group by it and sort by it first, so with `LIMIT 5` they show the newest Wahlperiode; r2's share is per Wahlperiode; r3 groups per person, Wahlperiode and Fraktion (`GROUP BY mc.canonical_id, wahlperiode, pa.name`) with a full tie-break, so a member who switched Fraktion appears once per Fraktion; r4 still ranks across all Wahlperioden and, since format 14, leaves out a vote without a Ja or Nein total (NULL). Recipe metadata also records `column_definitions`, `caveat` and `method` (the counting rule and row order, written only to the manifest and `DATA.md`).

`store_schema`, `key_version` and `codebook_inputs` identify the schema/key versions and, keyed by repository path, the SHA-256 hashes of the five authored inputs: the dictionary (`scripts/data_dictionary.json`), the methods (`docs/data-methods.md`), the layered data licence (`LICENSE-DATA.md`), the reviewed vote links (`scripts/reviewed_vote_links.json`) and the citation metadata (`CITATION.cff`). Each is hashed with CRLF read as LF, as the release script hashes the committed blob, so a `core.autocrlf=true` checkout gives the same hashes. These files are captured once per attempt, then the captured bytes feed hashing and rendering. Build revision and the exported recipe metadata (id, title, SQL, caveat, method, dependency, column names and definitions) enter cache identity too; the HTML-only column keys do not. The build revision (`scripts/build_revision.py`) is the 12-character commit id. When tracked files differ from it (untracked files do not count) it becomes `<commit>-dirty-<first 8 hex of the SHA-256 of the patch>`, where the patch is the output of `git diff-index -p --binary --full-index --no-ext-diff --no-textconv --no-renames --unified=3 HEAD` with the patch-shaping git settings pinned on the command line and every `GIT_*` environment variable removed, so one edit gives one revision on any machine, and every local edit changes both the cited revision and the cache identity. When git cannot produce the patch (it fails or exceeds 30 s) the suffix is `-unverified-<first 8 hex of the SHA-256 of every tracked path with its size and mtime>` (not portable between machines, but it still moves with every local edit); when git cannot even list the tracked files it is a bare `-unverified`; with no git checkout the revision is unknown. An export with a release tag (anything but `local`) needs a bare 12-digit revision, so it refuses a dirty, unverified or unknown one, and it also needs every authored codebook input (the `codebook_inputs` files) to be tracked and equal to what HEAD holds, because untracked files do not move the revision. Its citation must name a commit anyone can check out. It also refuses a store without the MdB-Stammdaten (no `mdb_stammdaten_stand` row), where the seat tables are empty and every roll-call Stimme is back under the page's group, and `publish_release.py` refuses a manifest with `stammdaten: null`. Each dictionary column names a licence layer key from the dictionary's `licenses` map, expanded to its text in `DATA.md`; that layer is the column's licence, and `LICENSE_LAYER_SOURCES` lists the manifest `source` tags each layer may carry, so the export fails when `DATA.md` and `datenstand.json` would give one column different terms. `DATA.md` names the latest stored sitting, not the build time (`generated_at` stays in `datenstand.json`), so a forced rebuild of the same inputs gives the same `DATA.md` bytes. The exporter runs `validate_manifest` on every new manifest before publishing it and refuses a `tag` that cannot end a file name. Recipe CSVs record `replacements` like table CSVs. The generated German `DATA.md` combines authored meanings with actual SQLite types, keys, relationships, row counts, recipe SQL and snapshot-only per-Wahlperiode coverage (`coverage.wahlperioden`). It contains the methods text and the licence notice itself (from the licence file's first `##` heading on, so its maintainer notes stay out; embedded headings move one level down), so a downloaded generation is readable without the website; repository paths identify its sources. It omits its own checksum to avoid a circular hash. Missing authored table/column metadata, entries for tables or columns no export has (the facts tables excepted, which exist only after the facts engine ran), placeholder text (TODO/TBD/FIXME/XXX, `??`, under eight characters) and one meaning shared by several columns of a table fail with a named error before publication, as does a table whose name cannot be a CSV file name. Acquired-period completeness remains unknown without acquisition evidence; catalog/dossier build counts are separate context.

**Operator file.** `impressum.html` and `datenschutz.html` (ADR 0003 D4) are written by every build. Their personal values come from a JSON file that is kept outside git, because an address committed to a public repository cannot be taken back (ADR 0003 amendment, 2026-11-01); a scheduled build later reads it from a repository secret. Pass it as `--operator-file PATH` or `$OPEN_PARLAMENT_OPERATOR_FILE`. Every field is optional, and every value is a string; an empty string counts as missing. Example, placeholder values only:

```json
{
  "name": "Vorname Nachname",
  "street": "Straße 1",
  "postal_code": "00000",
  "city": "Ort",
  "email": "impressum@example.org",
  "hosting": {
    "provider": "Name des Hosters",
    "address": "Anschrift des Hosters",
    "privacy_url": "https://hoster.example.org/datenschutz",
    "log_retention": "7 Tage"
  },
  "supervisory_authority": {
    "name": "Landesbeauftragte für den Datenschutz …",
    "url": "https://datenschutz.example.org/"
  }
}
```

A field the file does not give renders as `<span data-operator-missing="<field>">Angabe folgt.</span>` (nested fields as `hosting.provider` and so on), and so does every field when neither the flag nor the variable is set; the site must not go public while any page carries `data-operator-missing` (TODOS, hosting item, "Deploy gate"). A path that is set but cannot be read stops the build naming it, and so does an empty value (`--operator-file ""` or an empty `$OPEN_PARLAMENT_OPERATOR_FILE`, which is what an unset CI secret expands to): only leaving both out gives placeholders. A file that is not a regular file (a directory, a FIFO, a device) or is larger than 64 KiB, and a field written twice, stop it too. The file is read only by runs that render pages, not by `--validate-publication`, `--list-capabilities`, `--explain-config` or `--fetch-xml`. No error message prints a field's value; an unknown or repeated field is named by its key. Invalid JSON, non-UTF-8 bytes, a non-object, unknown fields, a non-string value, a value over 300 characters, a control character, an e-mail that is no address (a local part with `?`, `&`, `%` or `=` is refused, since the address becomes a `mailto:` link), or a URL that is not `https://` without credentials or that contains whitespace stop it with a clear error. The values are escaped, not exported and not part of the export's `inputs_hash`. The Datenschutz text states only what the code does; `DATENSCHUTZ_STORAGE_KEYS` and `DATENSCHUTZ_LOADED_HOSTS` list the sessionStorage keys and the hosts anything is loaded from, and `tests/test_demo_site.py` fails when the scripts or the demo build stop matching them. Every footer carries `render_legal_links(depth)` (Impressum · Datenschutz), and `validate_publication_directory` requires both pages.

**The data licence file.** `LICENSE-DATA.md` at the repository root is the one source of the data licence (ADR 0003, decided 2026-09-28). It is a codebook input: everything from its first `##` heading („Short string“) on is embedded unchanged, headings one level down, in each export's `DATA.md` (`_license_notice`), and the whole file is written into every generation. Its preamble above the first `##` says what the file is to someone who opens it in a download and stays out of `DATA.md`; keep all other researcher-facing text below the first `##` heading. Each column's licence layer is authored in `scripts/data_dictionary.json` and checked against its source tag (`LICENSE_LAYER_SOURCES`). The manifest field `license` holds `--data-license` (or `$OPEN_PARLAMENT_DATA_LICENSE`) and defaults to the blockquote under „Short string“ in `LICENSE-DATA.md` (`default_license_text`; a file without it stops the build). The Daten page's download panel shows it with its „LICENSE-DATA.md“ mention linked to the generation's copy; the placeholder „Lizenzhinweis: siehe Quellen und Methode“ remains only for a manifest that carries no licence.

The page links table extracts by kind, the codebook and the licence file in its download panel and each result CSV beside its recipe. `validate_manifest` rejects any manifest whose `export_format` is not the current one (pre-release: no older shape is rendered). It requires the complete typed inventory, rejects unsafe/duplicate names, invalid kinds/sizes/hashes/row counts, and missing, duplicate, mistyped or dangling recipe references. This is structural validation and does not fetch remote assets or authenticate remote SQL. Cache reuse also requires this structure, the existence/recorded size of every listed asset and, for `DATA.md`, `LICENSE-DATA.md` and the recipe CSVs, a matching SHA-256; a SHA-256 of the exporter module itself is part of the cache identity, so an edit to the code that writes the codebook re-exports even without a git revision. Failed dictionary/CSV/codebook generation leaves the previous publication intact.

`scripts/publish_release.sh` (a wrapper for `publish_release.py`; version scheme in `scripts/release_version.py`, changelog assembly in `scripts/release_changes.py`, format in [data-changelog.md](data-changelog.md)) turns an existing export built with a release tag into an immutable release directory `<output-dir>/data-<version>/`: `datenstand.json`, every `files[]` artifact under its `g-<hash>/` directory (it does not assume all entries after SQLite are table CSVs), `changes.json`, `CHANGES.md` and `SHA256SUMS`. The export's own `g-<hash>/LICENSE-DATA.md` is the release's licence file; the script copies nothing from the working tree. Build the export with `--data-tag <version>` (`scripts/publish_release.sh --next-version` prints the next calendar version). The script refuses unless the manifest validates, its tag is a release version, its commit is a bare 12-digit prefix of exactly one commit of this repository (object ids only, so a branch or tag named like the digits cannot stand in), every authored codebook input equals the blob that commit holds, the listed `LICENSE-DATA.md` is equal to the one that commit holds, the manifest's licence string equals that file's short string (so a `--data-license` override is refused too), and the generation directory holds exactly the listed files with matching sizes and SHA-256. It never overwrites a release directory: a later run reuses an existing one only when its files are exactly the ones that run builds (`--publish` after a same-day dry run, or after a failed `gh release create`, whose message names the tag and release to check on origin) and otherwise refuses, saying to remove it or use a fresh `--output-dir`. Before the staged copy becomes the release directory it is checked again against the verified `datenstand.json` bytes and every file's size and SHA-256. It refuses a version a local `data-*` tag already names (with `--publish` also one `gh release list` shows, or a tag that already exists on origin, which `gh release create` would attach to while ignoring `--target`). `--publish` also refuses a draft `data-*` release `gh release list` shows, which a timed-out create leaves. The refusal for a draft says to check it with `gh release view <tag>`, delete it with `gh release delete <tag> --cleanup-tag` (which removes the draft, and its tag if one was pushed) and run again; it never says to publish a draft by hand, because one a timed-out create left may lack assets and one made by hand has passed none of the script's checks. The refusal for a `data-*` tag on origin without a release says to check first with `gh release view <tag>` what the tag belongs to, then names `gh release delete <tag> --cleanup-tag` or `git push origin :refs/tags/<tag>`. Under `--publish`, a local `data-<version>` tag that no published release matches gets that same refusal when origin holds the tag, and otherwise one saying the tag is only in this clone, which names `git tag -d <tag>` (check first with `git show <tag>`) or a new version; a dry run, which does not ask gh for its releases, says it cannot tell a published release from a left-over tag and that `--publish` names the fix. The script needs `--initial` or `--previous-manifest` (plus `--changes` for every release but the first). A `--previous-manifest` must be the latest published release: the newest `data-*` tag on origin (`git ls-remote --tags origin`, asked in a dry run too) and, with `--publish`, also the newest release `gh release list` shows (asked for 1,000 releases, code releases included, and again with a doubled `--limit` while the answer is full, so the oldest data release is not cut off). Its bytes must also equal that release's `datenstand.json` asset, fetched with `gh release download` and compared by SHA-256 (`publish_release.published_manifest_problem`), because the changelog and the withheld cap count against it: a local copy with the right tag that leaves out a withheld or erased unit would lower the cap's count. Every run refuses a mismatch (a re-formatted copy of the same JSON too), a dry run included, because it would build the release directory's changelog from the wrong file; the refusal names a `gh release download … --output <tag>-datenstand.json --clobber` command that fetches the right one. `--publish` also refuses an asset it cannot fetch, which a dry run names as `--publish would refuse` before any later refusal. Every gh call carries `--repo github.com/<owner>/<name>`, the repository `CITATION.cff` names at the export's commit, and `--publish` and `--previous-manifest` refuse unless origin names that same repository, because the tag checks ask origin. Every gh call and every `git ls-remote` has a time limit (120 s; an hour for `gh release create`, which uploads every file) and refuses when it passes instead of hanging, and their output that is not UTF-8 is read with replacement characters instead of ending the run. `git ls-remote` runs without the caller's `GIT_*` variables, with `GIT_TERMINAL_PROMPT=0` and in a session of its own (no controlling terminal), so it cannot wait at a credential or passphrase prompt: an ssh origin needs its key in ssh-agent and an https origin a credential helper, which a failing call's message says when git's error reads like a refused login ("permission denied", "authentication failed", "could not read Username" or "could not read Password"; not an unreachable host, a timeout or "Repository not found"). Local tags do not count, so a clone that has not fetched or holds an unpushed tag cannot decide it; it is refused when no release is published. The default is a dry run that writes the release directory and prints the `gh release create` command, except when it cannot fetch the published `datenstand.json`: then it builds the directory in a throwaway directory under `--output-dir` and removes it, so the staging check, `CHANGES.md` and the checksums are rehearsed without leaving a directory built from the unchecked file, which would block the later `--publish` in the same `--output-dir` (a throwaway directory it cannot remove is named, to be removed by hand); it names an existing `data-<version>/` that differs, or notes one it cannot read, and prints the version, tag, export format, commit and what `--publish` would refuse, but no site-build line or `gh release create` command; a rehearsal that refuses still prints those lines, then exits with its refusal, as `--publish` would refuse; `--publish` runs that one command, which creates the tag at the manifest's commit and uploads every file as a flat release asset, and refuses while any `coverage.excluded` entry reads a reason other than `source_defect` or `not_narrowable` (ADR 0005, "Coverage and the bar"), or while a sitting from Wahlperiode 18 on that the build's DIP catalog lists with an XML URL is neither in the export's `protocols` table nor on `coverage.excluded` (a sitting DIP lists without XML yet does not count); the dry run names those sittings. The catalog is the `plenarprotokoll-catalog.json` an online build writes next to the exports directory (`--catalog` names another); every run refuses one that is unreadable or not fetched in full, and `--publish` refuses one that lacks a sitting the export holds, because it is older than the export. That file is as old as the store, so it cannot show a sitting DIP added since. `--publish` therefore also asks DIP itself (about nine requests, `DIP_API_KEY`) for every sitting from Wahlperiode 18 to one past the newest known, and refuses for the same reasons, or when DIP gives no complete list. A dry run asks DIP nothing and prints when its sitting list was fetched. Every run refuses a manifest whose `withheld_reden` list is missing, malformed or differs from the exported `withheld_units` rows (from export format 30 the same holds for `withheld_beitraege` and the `withheld_contributions` rows), and a `--previous-manifest` from export format 17 on without that list, or from export format 37 on with a `withheld_reden` entry without `would_be`. It also refuses a `--previous-manifest` that is not an object holding the fields the changelog reads (`null` included), and hands gh absolute paths only, refusing an `--output-dir` that contains `#`. On the build side, a release `--data-tag` refuses `--data-manifest` and stops the build when no export carries the tag (no store, `DataExportUnavailable`, `$OPEN_PARLAMENT_DATA_MANIFEST`). Status: no release has been made. GitHub release assets are flat, but the Daten page links `<base URL><generation>/<file>`, so a GitHub release URL as `--data-base-url` does not resolve until the site's link scheme or the host changes; the dry run says so, and the hosting choice is an open owner decision (TODOS "Site hosting plan"). Generation itself still does not settle redistribution rights, mint a DOI or invent a release URL. Those roadmap items remain open.

Summary options:

| Option | Default | Effect |
|---|---:|---|
| `--summary-mode reuse` | yes | Reuse existing summaries and do not call an LLM API |
| `--summary-mode off` | no | Do not use or generate LLM summaries |
| `--summary-mode auto` | no | Generate summaries when a provider key is available |
| `--summary-mode required` | no | Require summary generation and fail if it cannot complete |
| `--refresh-summaries` | no | Equivalent to `--summary-mode auto` |
| `--summary-provider auto` | yes | Prefer Anthropic when both Anthropic and Gemini keys are set |
| `--summary-provider anthropic` | no | Use Anthropic |
| `--summary-provider gemini` | no | Use Gemini |
| `--anthropic-api-key KEY` | `ANTHROPIC_API_KEY` | Anthropic key |
| `--gemini-api-key KEY` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Gemini key |
| `--summary-model IDS` | provider defaults | Comma-separated model ids to try |

Useful build examples:

```bash
# Fast local rebuild from existing cache.
python3 scripts/build_site.py --offline

# Fetch two recent protocols and generate two detailed dossiers without optional enrichments.
python3 scripts/build_site.py --limit 2 --detail-limit 2

# Generate one specific protocol and no LLM summaries.
python3 scripts/build_site.py --document-number 21/87 --summary-mode off

# Refresh cached summaries with Gemini.
python3 scripts/build_site.py --document-number 21/87 \
  --refresh-summaries \
  --summary-provider gemini

# Preview one sitting without touching the site you serve: build into a copy of
# the output directory (README "Try a fetch or a backfill in a scratch directory").
# This is an online run: it needs DIP_API_KEY, rebuilds the copy's whole store from
# every cached report, recomputes the facts and runs the Daten export step, so on a
# full-size copy it takes many minutes, not one sitting's worth.
# cp -c is a macOS/APFS clone copy; elsewhere use: cp -R --reflink=auto ...
cp -cR .context/site .context/scratch
# The cached MdB-Stammdaten live in the private directory beside the output
# directory; without them the copy's seat tables stay empty.
mkdir -p .context/.scratch.private
cp .context/.site.private/mdb-stammdaten.* .context/.scratch.private/
python3 scripts/build_site.py --output-dir .context/scratch --document-number 21/87
```

### Validation/Debug Commands

The validation script accepts the same roll-call scraping controls as the site builder:

| Option | Default | Effect |
|---|---:|---|
| `--vote-scan-pages N` | `30` | Bundestag roll-call vote list pages scanned for same-day matches |
| `--roll-call-list-id ID` | `BT_ROLL_CALL_LIST_ID` or `484422-484422` | Bundestag roll-call vote filterlist id used for list-page scraping |

Fetch and inspect one protocol as JSON:

```bash
python3 scripts/validate_dip_protocol.py --document-number 21/87 > .context/report.json
```

Fetch by DIP protocol id:

```bash
python3 scripts/validate_dip_protocol.py --protocol-id 5799 > .context/report.json
```

Limit agenda items while debugging:

```bash
python3 scripts/validate_dip_protocol.py --document-number 21/87 --limit-tops 3
```

Fetch only a limited number of person records:

```bash
python3 scripts/validate_dip_protocol.py --document-number 21/87 --person-limit 10
```

Generate summaries at validation level:

```bash
python3 scripts/validate_dip_protocol.py --document-number 21/87 \
  --summary-mode auto \
  --summary-provider anthropic
```

Render a single validation JSON to HTML:

```bash
python3 scripts/render_html.py .context/report.json .context/report.html
```

Persist every cached report into the build store (the only supported write path):

```bash
python3 scripts/build_site.py --offline --repersist --output-dir .context/site
```

Resolve one speaker profile:

```bash
python3 scripts/abgeordnetenwatch.py \
  --first-name Max \
  --last-name Mustermann \
  --fraktion SPD \
  --cache .context/site/data/abgeordnetenwatch-cache.json
```

## Environment Variables

| Variable | Used by | Required? | Purpose |
|---|---|---:|---|
| `DIP_API_KEY` | preview/build/validation, `prefetch_dip_bulk`, `publish_release --publish` | Online fetches, publishing a release | DIP API key |
| `ANTHROPIC_API_KEY` | build/validation | Only Anthropic summaries | Anthropic summary generation |
| `GEMINI_API_KEY` | build/validation | Only Gemini summaries | Gemini summary generation |
| `GOOGLE_API_KEY` | validation | Optional Gemini fallback | Alternative Gemini key name |
| `BT_ROLL_CALL_LIST_ID` | build/validation | No | Bundestag roll-call vote filterlist id override; `--roll-call-list-id` wins when both are set |
| `BT_NAMENSLISTEN_LIST_ID` | build/validation | No | Bundestag Namenslisten (XLSX export) list id override; no CLI flag equivalent |
| `DIP_REQUEST_LOG` | build/validation/prefetch, `publish_release --publish` | No | A file path: every DIP API, XML and bundestag.de request attempt appends one tab-separated line (UTC time, `dip` or the host, path and query, attempt, status or error, seconds); the API key is never written |
| `SOURCE_DATE_EPOCH` | build | No | Integer Unix timestamp read as UTC; pins the build clock for puls.html (`--today` wins when both are set) |
| `PORT` | preview script | No | HTTP server port |
| `PREVIEW_BIND` | preview script | No | HTTP server bind host; defaults to localhost-only |
| `CONDUCTOR_PORT` | preview script | No | Port fallback inside Conductor |
| `OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR` | preview script | No | Static output directory |
| `OPEN_PARLAMENT_PREVIEW_PID_FILE` | preview script | No | Preview server PID file |
| `OPEN_PARLAMENT_PREVIEW_LOG_FILE` | preview script | No | Preview server log file |
| `OPEN_BROWSER` | preview script | No | Set `0` to avoid opening browser |
| `OPEN_PARLAMENT_OPERATOR_FILE` | build | Before the site goes public | Path of the operator file for `impressum.html` and `datenschutz.html`; `--operator-file` wins when both are set; an empty value stops the build |
| `OPEN_PARLAMENT_ENRICHMENTS` | build | No | Comma-separated update enrichments such as `votes,aw-profiles` |
| `OPEN_PARLAMENT_FEATURES` | build | Deprecated | Accepted through `0.5.x`; use `OPEN_PARLAMENT_ENRICHMENTS` |
| `OPEN_PARLAMENT_SITE_URL` | build | No | Absolute `https://` URL of the deployed site, ending in `/` (for example `https://example.org/puls/`), with no user or password, whitespace or control character. Turns on `feeds/week-radar.xml`, whose links must be absolute; unset or invalid, the build writes no RSS feed and deletes an older one (an invalid value also prints a warning that shows only `scheme://host/`, with `***@host` where the netloc has a user or password, `***` where an `@` stands elsewhere in the value, and `ungueltig` where no host can be read; query, fragment and path are never shown) |

## Offline vs Online Behavior

Offline commands are safe for quick UI iteration. They never call external APIs, but they require cached data:

```bash
scripts/preview_site.sh
python3 scripts/build_site.py --offline
```

An offline render always reads the store: it opens it read-only, refuses a distribution copy (`require_build_store`) and checks it with `require_current_schema` before reading MP data. Without a store it exits 1 with `error: no store at …; the offline render reads it` before any page is written. If a store was there before, restore it from a backup ([Backup and recovery](stable-ids.md#backup-and-recovery)): a rebuilt store issues its person keys anew. Otherwise build one with `--offline --repersist` (no MdB roster) or an online update with `--enrich mp-roster`. The check never writes: it does not create tables, add columns or migrate. A store from before the current schema (14), including one without `agenda_item_votes.basis`, `votes.abweichler_count`, `votes.debate_url`, the quoted Antrag-passage fields, the seat tables or `vote_members.listed_party_id`, or one with an incomplete person registry, is refused. For an old schema the error names the `--offline --repersist` upgrade, which rebuilds the store from the cached reports ([docs/stable-ids.md](stable-ids.md)). A plain offline render files the vote panels from the cached MdB-Stammdaten file, so it also refuses (`ERROR [cached input]`, before any page is written) when that file is not the one the store was built with (its sha256 against `mdb_stammdaten_stand`), when a file is cached for a store built without one, or when none is cached for a store built with one (`stammdaten_store_mismatch`); `--offline --repersist` rebuilds the store from the cached file. A rebuild with no file cached over a store built with one refuses unless `--without-stammdaten` says to drop the store's re-filed Stimmen and seat counts; the flag never hides a cached file and cannot be combined with `--enrich mdb-stammdaten`.

A vote with no attributable official result uses a derived ordinary majority only when the procedure allows it. Grundgesetz amendments, Vertrauensfragen, constructive no-confidence votes and Kanzlerwahlen remain unknown without an official result because their threshold depends on membership totals. For a confirmed recommendation to reject an Antrag, `result_raw` still describes the voted recommendation; the separate nullable `inverted` field records the interpretation evidence, and the Antrag outcome reverses `result_raw` unless `result_scope = 'application'` says the official result already describes the Antrag. A page saying "Antrag … angenommen" on a Ja majority for rejecting that Antrag contradicts itself and is stored with `result_scope = 'proposition'` when the rejection rests on the chair's announcement or DIP's decision; one read only from a listing or Drucksache title leaves the page's word on the Antrag (`docs/source-errors.md`, E6). The evidence for a rejection is, in this order, the chair's announcement in the Plenarprotokoll, the wording of the vote listing or a matched DIP Drucksache title, and the decision DIP records on the Vorgang position, bound to the vote by its exact tally and a shared Drucksache (a vote with no document numbers: by a tally that occurs once in the sitting). `result_raw`, `result_source`, `result_scope`, `inverted`, `inversion_source` and `inversion_excerpt` are exported with `votes`.

The result badge names its subject where a bare word would read as the outcome of the Antrag or topic in the row's title: "Antrag: …" where the outcome is the Antrag's, "Beschlussempfehlung: …" on any other Beschlussempfehlung. A vote on the Vorlage itself, or one whose listing names neither, keeps the bare word. Every vote panel regenerates a factual lead from the stored vote label, date, interpreted result and raw Ja/Nein/Enthaltungen counts, followed by the committee citation when available and existing DIP context. The prose is not stored. The optional `votes.debate_url` is supplementary context from the vote page’s Debatte panel: its `showItContainer_<articleId>_<videoId>` association must identify one article. Explicit matching Textarchiv links take precedence; the verified `/dokumente/textarchiv/<articleId>` route resolves to its canonical article. Missing or conflicting associations produce no link. The editorial body is neither retained nor used as result evidence.

Legacy reports without `debate_url` still render the lead. `--offline --repersist` adds the nullable column without discovering links; use the existing targeted online vote refresh for those. A completed detail fetch explicitly clears an old link when no unambiguous association remains; failed acquisition keeps the cached report under the existing retention rule.

The Antrag outcome is stored beside the source result:

```sql
SELECT id, result_raw, application_result FROM votes
```

`application_result` is written at persist by `derive.vote_outcome`, the function the result badge reads: `result_raw` reversed where `inverted = 1` and `result_scope` is not `application`, else `result_raw`; NULL where `result_raw` is NULL. The Abweichler figures are stored the same way: `vote_members.abweichung` (`derive.vote_member_abweichungen`; 1, 0, or NULL where the member's group's list does not add up to its counts, or the member is fraktionslos or Unbekannt) and `votes.abweichler_count` (`derive.vote_abweichler_count`, their sum, NULL unless every group is complete and the groups cover the total). Recipe r3, the "meiste-abweichler" Fakt and the votes archive read these columns; a `vote_fractions` merge in `initialize` rewrites them (`persist_store.rewrite_vote_figures`).

A vote without an agenda-item assignment remains tied to its sitting through `votes.protocol_id`; `agenda_item_votes` is an optional topic link. The dossier lists these votes under “TOP nicht zugeordnet”, and the archive links to that sitting section. Sitting-wide counts, MP vote histories, and vote facts include them once; topic-dependent output has no inferred TOP.

If no cached protocols exist, offline mode fails with:

```text
error: No cached protocols found in .context/site/data. Run an online update first.
```

Online commands require `DIP_API_KEY` and can call several external services:

- DIP API for Plenarprotokolle, Vorgangspositionen, Aktivitaeten, Personen, and Drucksachen links.
- Bundestag web pages for roll-call vote list/detail pages, plus the Namenslisten (XLSX export) list page, unless `--no-votes`.
- abgeordnetenwatch.de API only with `--enrich aw-profiles`.
- The Bundestag's MdB-Stammdaten zip (`https://www.bundestag.de/resource/blob/472878/MdB-Stammdaten.zip`, a conditional GET) only with `--enrich mdb-stammdaten`.
- Anthropic or Gemini APIs only when summaries are generated/refreshed.

For fast development, prefer:

```bash
scripts/preview_site.sh update --document-number 21/87
```

Then iterate offline with:

```bash
scripts/preview_site.sh
```

## SQLite Store

An online build, like `--offline --repersist`, always stages a fresh `data/open-parlament.sqlite` from the current detail entries under a writer lock (both in `.OUTPUT.private/` beside the output directory, never published) and swaps it in only when every stage succeeds (a rebuild that fails or is interrupted before the swap, a Ctrl-C included, removes the staged copy, which holds the full speech text); the person registry (below) is carried forward from the previous store, and a store of an older schema needs an explicit `--offline --repersist` ([docs/stable-ids.md](stable-ids.md)). The schema is managed in `persist_store.py` and currently includes:

- `schema_migrations`
- `parties`
- `mps` (one row per source record, with its current `person_id`)
- `persons`, `person_aliases`, `person_records`, `person_bindings` (the durable person registry)
- `protocols`
- `agenda_items`
- `proceedings`
- `proceeding_positions`
- `documents`
- `agenda_item_documents`
- `speeches` (Reden only)
- `contributions` (Beiträge that are no Rede: Zwischenfragen, written submissions, Kurzinterventionen, Erwiderungen, mündliche Erklärungen, questions/answers of a Befragung or Fragestunde, and Ansprachen of the presidium or a guest (a reviewed list names them), typed by `kind`; classified by `scripts/speech_kinds.py`)
- `speech_rule_inputs` (the counting-rule version actually persisted for each protocol, and from schema 16 the cut-rule version (`cut_rule_version`); consumers reject missing or stale versions)
- `unprinted_contributions` (schema 16, E16: what DIP lists in the part of a sitting its cut Protokoll file does not print, as `rede` or `zu_protokoll` rows keyed by protocol and DIP Aktivität, bound to an `mps` row by DIP person where one has it; no text, in no count)
- `votes`
- `agenda_item_votes`
- `agenda_item_politikfelder` and `vote_politikfelder` (the 1 to 3 Politikfelder of each TOP and vote, or one `untagged` row, with `rank` and `source`; derived by `scripts/politikfelder.py` from the DIP Sachgebiet labels in `proceedings.sachgebiet`, never by a model; see "Politikfelder" in CONTEXT.md)
- `vote_proceedings` (the DIP Vorgänge a vote is about, ranked: the Vorgänge its Drucksache numbers name narrowly, at most two per number, narrowed to its TOPs' Vorgänge where they meet; `votes.context_state` says `resolved`, `none` or `not_fetched`; derived by `politikfelder.vote_vorgang_ids`)
- `vote_documents`
- `vote_passages` (ranked candidate Antrag documents per vote; extraction state is stored on the document)
- `vote_fractions`
- `vote_members`
- `mdb_zugehoerigkeiten` (C1, schema 9: each MdB's Fraktion or Gruppe membership per Wahlperiode, with `valid_from` and an exclusive `valid_until`, NULL while open at the Stand)
- `party_seats` (C1, schema 9: the seats of each Zusammenschluss per Wahlperiode and interval, counted from `mdb_zugehoerigkeiten`; the source of r2's `sitzanteil_prozent`)
- `mdb_stammdaten_stand` (C1, schema 9: one row with the Stand and sha256 of the MdB-Stammdaten file both tables came from; empty without a cached file)
- `withheld_contributions` (schema 18, ADR 0007: Beiträge erased on request, with kind, parser key, speaker, page and counts and never any text; `withheld_units` holds every other withheld unit, mostly Reden, and an erased Beitrag only where its `erase` entry carries the `reads_as` of the `withhold` entry it replaces, held there with that reading; its `would_be` says what each would be)
- schema 10 (A4 slice 1) adds `vote_documents.rank`, `vote_fractions.rank`, `agenda_item_documents.url` and `agenda_item_documents.rank`, the order and per-item urls `votes/index.html` renders from, and stores a vote total the source did not give as NULL instead of 0
- schema 11 adds `vote_members.listed_party_id`: a Stimme counts for the group the MdB-Stammdaten prove on the vote's day where the roll-call page lists another (`derive.refile_vote_members`), and this column keeps the page's group for those rows. The cached report keeps what the page printed plus a `refiled_to` mark, recomputed on every rebuild and offline render; `derive.member_group` and `derive.filed_fractions` work out the group and the counts from it. The persist and the panel use them, and read the mark themselves only to name the page's group and to head the panel's member lists, so the store and the dossier agree. `data/bills.json` and the raw block of a bill page dump the report's vote as it is: the page's `fractions`, with the marks beside them.
- schema 12 (coverage gate PR 2, ADR 0005) adds `withheld_units` and `withheld_turns`, the Reden the parser withholds and the other speakers' turns inside them, and `speech_rule_inputs.reviewed_digest`; `speeches.sequence` becomes the Rede's position among the TOP's `<rede>` elements
- schema 13 adds `votes.application_result`, `votes.abweichler_count` and `vote_members.abweichung`, written at persist by `derive.vote_outcome`, `derive.vote_abweichler_count` and `derive.vote_member_abweichungen` and rewritten after a `vote_fractions` merge, so recipe r3, the Fakt *Die meisten Abweichler der Woche* and the votes archive read the figures the vote panel shows
- schema 14 adds `agenda_item_votes.basis` (`drucksache_xml`, `drucksache_vorgang` or `title`): why `vote_links` linked the vote to that TOP. The online build, the re-parse and the carry-forward of cached reports place votes through the same rule, and persist refuses a report whose placement disagrees with it, or that holds one vote both under a TOP and in `sitting_votes`
- schema 15 (vote PR C1) adds the bases `einzelplan` and `drucksache_call` and `votes.top_link_step` (`none`, `match`, `call`, `einzelplan`, `narrowed`): which step of the six-step rule decided the vote's TOPs. Every report is placed by the rule right before persist, so a rule change reaches the store without a re-read. `agenda_item_votes.review_note` and `vote_link_reviews` are created empty; vote PR C2 fills them for the one-off drops and flags (`scripts/reviewed_vote_links.py`)
- schema 16 (cut Protokoll files, E16) adds `protocols.xml_cut`, `xml_final_announced` and `xml_last_rede_id`, the mark of a first-edition file that stops partway through its sitting (`scripts/protocol_cut.py`), `protocols.sitting_end_corrected`, the end time `scripts/reviewed_end_times.json` gives from the printed PDF where the XML head differs (`xml_header_json` stays as printed), the table `unprinted_contributions` and `speech_rule_inputs.cut_rule_version`. A store persisted under another cut-rule version, or whose corrected end times differ from the reviewed file, is refused until `--offline --repersist`
- schema 17 adds `protocols.xml_cut_unplaced_reden`: how many DIP Reden a cut file's cut can place neither before nor after its last printed Rede (`protocol_cut.unplaced`). 0 makes the count of Reden in `unprinted_contributions` exact, more makes it a floor, and NULL means DIP has not indexed the sitting, so the count is open; DATA.md, the Daten page, the dossier, the Puls week and person pages say „mindestens“ or „offen“ accordingly
- schema 18 (text-free withholding, ADR 0007) adds the table `withheld_contributions` and `withheld_units.dip_person_id`, and the withheld reason `erased`: a unit erased on request keeps speaker, page and counts but no text, in `withheld_units`, `withheld_turns` or `withheld_contributions`. Persist, the store gate and the export refuse an erased unit that still holds text. The speech rule is version 20: an `erase` entry in `scripts/reviewed_units.json` withholds any unit without its text. A turn inside a Rede that is already withheld cannot be erased alone; such a request erases the whole Rede
- schema 19 adds `withheld_units.would_be`, what each withheld unit would be if accepted (`validate_dip_protocol.would_be`, or the `reads_as` of its withhold entry; one of `WOULD_BE_VALUES`). The Fakt `erste-reden` (version 5) counts a withheld unit as an earlier Rede only where it is `speech` or `unreviewed`. A CHECK from `WOULD_BE_VALUES` refuses any other value (2026-12-07, no schema bump). A store built before it lacks the CHECK until a rebuild rewrites it: every rebuild stages a fresh store, and a `--repersist` keeps the old one only when its rows and its DDL both equal the rebuild's (2026-12-08)
- schema 20 adds `withheld_turns.would_be`, what a turn nested in a withheld unit would be where the unit's withhold entry reads it (`turns` in `scripts/reviewed_units.json`, `validate_dip_protocol.turn_readings`), NULL where it does not. A withheld unit counts as a withheld Rede only as `speech` or `unreviewed` (`validate_dip_protocol.WOULD_BE_REDE`, owner decision 2026-12-14); a nested turn read as a Rede counts as one too, in the report's `withheld_rede_count`, in `protocol_cut.printed_reden` and in the Fakt `erste-reden` (version 6), and a nested turn read as a Beitrag counts in `printed_kind_counts`. Completeness and the backfill cause still read every unit (`withheld_unit_count`). A schema-19 store is refused until `--offline --repersist`
- `fact_metrics`
- `facts`
- `fact_sources`

The database is a graph-shaped local cache for connected views: protocols link to agenda items, agenda items link to speeches/documents/votes, votes link to fractions and individual MPs. The three `fact_*` tables are the exception: they are derived by `scripts/facts.py` from the tables above rather than persisted from a DIP/Bundestag/abgeordnetenwatch source (see `LICENSE-DATA.md`). They stay in the build store: since export format 29 the export leaves them out.

The three seat tables are recomputed on every rebuild, `--offline --repersist` included, from the cached MdB-Stammdaten zip; `scripts/stammdaten.py` reads it. Without a cached file they stay empty and the build warns. The file's redistribution terms are still open, so everything it touches lives in the store's private directory (`.OUTPUT.private/`, see `person_registry.private_dir`), never in the published tree: the zip (`mdb-stammdaten.zip`, written by `--enrich mdb-stammdaten`), a sidecar beside it (`mdb-stammdaten.json`, the ETag for the conditional GET and the fetch time, kept out of the store so a repersist stays byte-identical) and the seat cross-check report (`seat-crosscheck.json`). Every online or offline build compares the stored seat counts with the group totals of every stored roll-call after the rebuild, both the re-filed totals (`vote_fractions`) and the page's (with the re-filed Stimmen put back from `vote_members.listed_party_id`), writes each disagreement to that report with a cause and both totals, lists every re-filed Stimme there, (or deletes an older report when no file is loaded) and prints a summary line to stderr. The check never fails the build: a report that cannot be written (a private directory that is a symlink, has a foreign owner or keeps group or other write bits after a repair, a full disk) is one note on stderr. `--enrich mdb-stammdaten` checks that directory before it reads or writes anything there and, when it is refused, fetches nothing and leaves the cached file as it is; an unreadable cached zip is named as unreadable, and the next rebuild stops until a fetch succeeds or the file is removed (over a store built with a file, a rebuild without one then needs `--without-stammdaten`). A rebuild reads the cached file once, so the re-filed Stimmen, the seat tables and the Stand come from one file. A download replaces the cached zip only when it passes the seat checks and its Stand is no older than the cached file's; otherwise the cached file stays and the build warns. The download follows a redirect only to `https://www.bundestag.de/`, stops reading a body of declared length after 5 minutes (a chunked body or a slow header phase is not yet cut off), and is refused above 32 MiB; a cached or hand-placed zip above 32 MiB is refused unread. A file whose Stand (`VERSION`) lies before 2017 or more than a day in the future is refused like an unreadable one. Each read parses and hashes one buffer of the file's bytes, so the stored sha256 names the bytes the seat tables came from. The export carries the three tables (each with its own CSV) and the manifest's `stammdaten` (Stand and sha256); the zip, the sidecar and the cross-check report are never exported. See `docs/data-methods.md` "Sitzzahlen".

## Common Troubleshooting

### `DIP_API_KEY is not set`

Online preview mode checks `DIP_API_KEY` before calling the builder:

```bash
cp .env.example .env.local
# then edit .env.local and set DIP_API_KEY
```

Passing the key for one command only works when `.env.local` does not define `DIP_API_KEY` at all:

```bash
DIP_API_KEY=... scripts/preview_site.sh update --document-number 21/87
```

The preview script sources `.env.local` after it inherits the environment, so the empty `DIP_API_KEY=` line copied from `.env.example` overwrites the value passed on the command line and the script aborts with the same error. Either fill the key in `.env.local` or delete that line.

### Offline mode has no cached protocols

Run one online update first:

```bash
scripts/preview_site.sh update --document-number 21/87
```

After that, offline rebuilds can use the generated files in `.context/site/data`.

### The browser still shows old content

The preview server does not restart on every rebuild. Reload the page in the browser. If the server seems stuck, stop and start it:

```bash
scripts/preview_site.sh stop
scripts/preview_site.sh
```

### The chosen port is busy

Use another port:

```bash
PORT=9000 scripts/preview_site.sh
```

### Builds are slow

Use a narrower online build:

```bash
scripts/preview_site.sh update --document-number 21/87
```

Useful speed levers:

- `--document-number` instead of a broad catalog fetch.
- `--detail-limit 1` or `--detail-limit 2`.
- Omit `--enrich` to skip full-roster and profile acquisition; add `--no-votes` to skip vote acquisition too.
- Keep the default `--summary-mode reuse` to preserve cached summaries without making an LLM request.
- Offline mode after a first successful update.

### abgeordnetenwatch rate limits or outages

The resolver keeps to a 2.0 s interval between requests and waits 60 s before each of up to 4 retries of an HTTP 429. A timeout, a dropped connection or a reply cut short is not retried: it counts as a failure, and after 8 in a row the resolver stops asking for the rest of the run, while the build continues. Nothing is cached for a lookup that got no answer, so the next update asks again. If profile links are not needed for a debug run, skip them:

```bash
scripts/preview_site.sh update --document-number 21/87
```

### Summary generation fails

Use `--summary-mode off` or the default build behavior (`reuse`) while debugging. Use `required` only when a failed summary should fail the whole command.

### Roll-call vote scraping warnings

Roll-call votes are scraped from Bundestag HTML list/detail pages. If the list page returns HTML but no parseable vote entries, the build prints a `warning:` line and adds a German warning to the validation report. This usually means the Bundestag page markup changed or the filterlist id rotated.

Try the current Bundestag filterlist id with either the CLI flag or environment variable:

```bash
python3 scripts/build_site.py --document-number 21/87 \
  --roll-call-list-id NEW-ID

BT_ROLL_CALL_LIST_ID=NEW-ID python3 scripts/validate_dip_protocol.py --document-number 21/87
```

The separate Namenslisten (XLSX export) list page warns the same way, but the two warnings need different responses. `warning: Namenslisten page parsed to 0 rows; no XLSX links this time` means the page returned no parseable rows — a rotated list id or drifted markup — so try `BT_NAMENSLISTEN_LIST_ID` (no CLI flag exists for it). `warning: Namenslisten page returned N rows (the request limit); votes older than the last row get no XLSX link` is informational, not fixable that way: `NAMENSLISTEN_PAGE_LIMIT` (200) is a fixed request parameter independent of the list id, so a different id cannot widen the window. A vote that ages out of it simply gets no link in this build; `carry_forward_vote_provenance` keeps a link a previous build already found, so this only affects a vote whose link was never found while still in-window.

## Recommended Development Workflow

1. Put secrets in `.env.local`.

   ```bash
   cp .env.example .env.local
   ```

2. Fetch one protocol without expensive enrichment.

   ```bash
   scripts/preview_site.sh update --document-number 21/87
   ```

3. Iterate on rendering offline.

   ```bash
   scripts/preview_site.sh
   ```

4. Inspect the generated site at the printed URL, usually:

   ```text
   http://localhost:8000/
   ```

5. Stop the server when done.

   ```bash
   scripts/preview_site.sh stop
   ```
