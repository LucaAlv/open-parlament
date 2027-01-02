# open-parlament

open-parlament is a dependency-free static-site pipeline for German Bundestag primary sources. Every publication presents one fixed public product: sitting dossiers, speeches, Drucksachen, votes, laws, MP pages, and source links appear wherever validated data exists. Operators may refresh optional data sources; visitors do not have to configure the site. AI summaries are the one separate content preference and are clearly labelled, cited, and globally collapsible.

There is no package manager, no framework, and no build toolchain. Two things happen:

1. `scripts/build_site.py` fetches DIP data (or reads the local cache) and writes plain HTML/JSON/SQLite into `.context/site/`.
2. `scripts/preview_site.sh` runs that build and serves the output with `python3 -m http.server` on localhost.

`.context/` is gitignored: it is build output and cache, never source. One folder in it cannot be built again: `.context/site-deploy/totals/`, the daily totals copied from the web server (section 7). Keep it when you clear the rest.

<!-- covered-range {"first": ["18/1", "2013-10-22"], "last": ["21/119", "2026-12-18"], "wahlperioden": [["18", 244, 245], ["19", 239, 239], ["20", 214, 214], ["21", 119, 119]], "catalog_fetched": "2026-12-31", "without_xml": [], "excluded": ["18/20"], "withheld": {"units": 74, "sittings": 55, "reden": 54, "nested_reden": 2}, "cut": {"sittings": 35, "wahlperioden": ["19", "20", "21"]}} -->
**Covered range (v1):** every Sitzung of Wahlperiode 18 to 21 that the DIP catalog lists with Plenarprotokoll XML, from 18/1 (2013-10-22) on. In the reference store that is 816 of 817 Sitzungen, up to 21/119 (2026-12-18): 244 of 245 in WP 18, all 239 in WP 19, all 214 in WP 20 and all 119 in WP 21. The catalog was last fetched on 2026-12-31. What is missing:
- **One Sitzung, 18/20:** the Bundestag's file of that name holds the 21st Sitzung. It is the only entry of the reviewed exclusion list (`data/coverage-exclusions.json`).
- **74 single units, in 55 Sitzungen,** that the parser cannot read without guessing or that a review found wrong. They are withheld, and the rest of their Sitzung is kept (ADR 0005). 54 of them would be a Rede, and 2 more Reden stand inside withheld units; the others would be Beiträge or the rest of another Rede. The tables `withheld_units` and `withheld_turns` list them.
- **The end of 35 Sitzungen** of WP 19 to 21 whose file is a first edition that stops before the Sitzung ends (`docs/source-errors.md` E16). The table `unprinted_contributions` lists the Reden and Reden zu Protokoll that DIP names after that point.
<!-- /covered-range -->

Wahlperioden 1–17 have no structured XML in the catalog and come after v1 (PRODUCT.md).

## Daten nutzen (für Forschende und Datenjournalisten)

Jede Auswertung dieser Website beruht auf denselben Rohdaten, die als SQLite-Datei und als CSV veröffentlicht werden. Jeder Build schreibt sie nach `.context/site/data/exports/g-<hash>/`: eine gzippte SQLite-Verteilkopie, 55 CSV.gz-Dateien (eine je Tabelle, außer der internen `schema_migrations`), je eine Ergebnis-CSV der SQL-"Rezepte", die Einstiege `README.de.md` und `README.en.md`, das Codebuch `DATA.md` und die Datenlizenz `LICENSE-DATA.md`; `datenstand.json` daneben nennt Größe und sha256 jeder Datei. Die Seite "Daten" (`database.html`) zeigt Datenstand, Abdeckung, Schema und die bei jedem Build ausgeführten Rezepte mit ihren Ergebniszeilen, bei langen Ergebnissen einem Auszug. Downloads bietet sie erst an, wenn der Build zu einem Daten-Release gehört (Abschnitt 7); ohne Release sagt sie das.

Drei Wege, die Dateien eines lokalen Builds zu öffnen:

```bash
# Shell (sqlite3)
cp .context/site/data/exports/g-<hash>/*.gz .
gunzip -k open-parlament-local.sqlite.gz
sqlite3 -header -column open-parlament-local.sqlite
```

```python
# Python stdlib
import gzip, shutil, sqlite3
with gzip.open("open-parlament-local.sqlite.gz", "rb") as src, open("open-parlament.sqlite", "wb") as dst:
    shutil.copyfileobj(src, dst)
conn = sqlite3.connect("open-parlament.sqlite")
```

```python
# pandas, either the SQLite file or a CSV
import pandas as pd
pd.read_sql("SELECT * FROM speeches", conn)
pd.read_csv("speeches-local.csv.gz", keep_default_na=False, dtype={"mp_id": "string"})
```

SQLite ist die maßgebliche Quelle; die CSVs sind ein wörtlicher Export ohne Formel-Escaping (in Tabellenkalkulationen als Text importieren). Einen versionierten Release über GitHub Releases bereitet `scripts/publish_release.sh` vor (Trockenlauf als Voreinstellung; jeder Export enthält die Datenlizenz als `LICENSE-DATA.md`). Bisher wurde kein Release veröffentlicht. Die Daten stehen unter den geschichteten Bedingungen von [LICENSE-DATA.md](LICENSE-DATA.md) (je Quelle eine Schicht: DIP-Nutzungsbedingungen, Deutscher Bundestag, CC0 1.0, CC BY 4.0), der Code unter MIT ([LICENSE](LICENSE)); jeder Export enthält `LICENSE-DATA.md` (mit einem Release verlinkt die Seite „Daten“ die Datei; ein einzeln geladenes CSV enthält sie nicht), und die Seite „Quellen und Methode“ zeigt die Schichten unter „Lizenz und Weiterverwendung“.

### Lizenz

- **Code:** MIT, siehe [LICENSE](LICENSE). Die MIT-Lizenz gilt nur für den Code.
- **Daten:** [LICENSE-DATA.md](LICENSE-DATA.md) ([deutsche Übersetzung](LICENSE-DATA.de.md)), geschichtet nach Quelle (ADR 0003). Jeder Export legt die Datei neben `DATA.md`; ihr Kurzstring ist der voreingestellte `--data-license`.
- **Impressum und Datenschutz:** `impressum.html` und `datenschutz.html` entstehen bei jedem Build. Name, Anschrift, E-Mail, Hoster und Aufsichtsbehörde kommen aus einer lokalen Datei außerhalb von git (`--operator-file`, siehe [docs/project-documentation.md](docs/project-documentation.md)); ohne sie zeigen beide Seiten markierte Platzhalter („Angabe folgt.“).
- **Vertrauliche Anfragen:** Wer in den Daten vorkommt oder in einer Rede genannt wird, kann per E-Mail an [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me) oder, mit einem GitHub-Konto, über das [vertrauliche Formular](https://github.com/LucaAlv/open-parlament/security/advisories/new) Auskunft, Berichtigung oder Löschung verlangen oder Widerspruch einlegen. Die Anfrage erscheint nicht öffentlich.

## 1. Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | `python3 --version`. Entry-point scripts reject older versions. No third-party packages are needed. |
| bash + git | The preview script is bash. On Windows use WSL, or call `build_site.py` directly. |
| `DIP_API_KEY` | Required for every online fetch. Not needed for offline rebuilds. |
| `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` | Only for generating optional AI summaries. |
| `DIP_REQUEST_LOG` | Optional. A file path: every DIP API, XML and bundestag.de request attempt appends one tab-separated line (UTC time, `dip` or the host, path and query, attempt, status or error, seconds). The API key is never written. Use it to see exactly when a source stopped answering. |

Getting a DIP API key: the Bundestag publishes a shared public key on the [DIP API help page](https://dip.bundestag.de/%C3%BCber-dip/hilfe/api) (no registration), or you can request a personal, permanently valid key by e-mail to `parlamentsdokumentation@bundestag.de`.

## 2. First-time setup

```bash
git clone https://github.com/LucaAlv/open-parlament.git
cd open-parlament
cp .env.example .env.local
```

Edit `.env.local` and fill in the keys you have — at minimum `DIP_API_KEY`:

```bash
DIP_API_KEY=your-key-here
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
```

`.env.local` is gitignored. The preview script loads it, as do the scripts that call DIP: `build_site.py`, `prefetch_dip_bulk.py`, `validate_dip_protocol.py` and `publish_release.py --publish`; `render_dossier.py` never reads it, nor does `persist_store.py`, which is a library whose script mode only refuses. Precedence differs by entry point: the preview script sources the file, so `.env.local` overrides an already-exported variable; the Python scripts skip keys that are already exported, so there the environment wins.

That asymmetry has one sharp edge worth knowing before it bites you. `.env.example` ships `DIP_API_KEY=` with an empty value, so a copied-but-unedited `.env.local` will wipe a key you passed on the command line, and the preview script then aborts with `DIP_API_KEY is not set`. Either fill the key in `.env.local` or delete the empty line before passing one from the environment.

A fresh clone can build and open a representative site immediately, without credentials or network access:

```bash
scripts/preview_site.sh demo
```

The demo uses a committed extract of the official Plenarprotokoll 21/84, TOP 32 a/b, including its 14 Reden, 3 Beiträge (a Kurzintervention, its Erwiderung and a Zwischenfrage) and the linked Drucksachen 21/6354 and 21/4833. It persists that extract into a store under `.context/demo/data/`, renders every page from the store as a real build does, validates the public output, and starts a local server. No credentials or network requests are involved, so it is the quickest way to inspect the product or verify a frontend change.

To work with current Bundestag data, run an online build:

```bash
scripts/preview_site.sh update --limit 5 --detail-limit 2
```

This fetches the 5 newest Bundestag protocols into the catalog, enriches the 2 newest into full dossiers, writes the SQLite store, and starts a background server on `http://localhost:8000/` (or `$CONDUCTOR_PORT` when that is set). On macOS it also opens the browser; elsewhere open the printed URL yourself. Budget roughly half a minute per enriched sitting; refreshing votes, profiles, or the full MdB roster makes it substantially slower.

Verify the install without touching the network at all:

```bash
python3 -m py_compile scripts/*.py
python3 -m unittest discover -s tests
```

The tests run from committed fixtures under `tests/fixtures/` and need no network, no `.context/`, and no API keys. The supported floor is Python 3.11; CI runs the same two checks on Python 3.11, 3.12, and 3.13.

Run every command from the repository root. The preview script `cd`s there itself; the Python scripts resolve `.context/site` relative to the current directory.

## 3. Everyday loop

```bash
scripts/preview_site.sh        # offline rebuild from cache + serve
```

The default mode is offline: it re-renders all HTML from cached JSON/SQLite and makes zero API calls, which is what makes it the right command for UI and rendering work. It is not instant. On the 290-Sitzungen pilot store (2026-10-20), a plain `--offline` render took 335 s and peaked at 1.5 GB, and `--offline --repersist` took 453 s and 2.6 GB (A3 pilot record, `docs/plans/a3-pilot.md`). Both grow with the number of Sitzungen. A repersist with render and export took 1,650 s on the 716-Sitzungen A3 store, and 356 s on the 718-Sitzungen reference store (2026-11-12, on a faster machine; `docs/plans/a3-phase4.md`). For a single dossier, build into a scratch directory (below). The Daten export (`data/exports/`) re-runs only when something its files are made from changed: the store, the recipes, the authored texts, the code the export uses, the tag/licence/issues-URL flags, or the Python, SQLite or zlib version. When only the code revision moved, the data files stay and `DATA.md`, the start guides and `datenstand.json` are written anew (`docs/project-documentation.md`, "When an export is reused").

```bash
scripts/preview_site.sh stop   # stop the background server
```

The server keeps running between rebuilds. `http.server` reads from disk on every request, so a rebuild never needs a restart — just reload the page.

## 4. Refreshing

Three different things get called "refresh". They need different commands.

### 4a. After a rebuild — refresh the browser

Reload the page (Cmd-R / Ctrl-R). Re-running the preview script while the server is up prints `Vorschau aktualisiert` and leaves the same PID serving the new files. If a page still looks stale, hard-reload; if the server itself is wedged:

```bash
scripts/preview_site.sh stop
scripts/preview_site.sh
```

### 4b. After new Bundestag data — refresh the data

`update`, `refresh`, and `fetch` are the same alias for "online build". Everything after that word goes to `build_site.py`.

Pull the current catalog and re-enrich the newest sittings; every dossier already built stays:

```bash
scripts/preview_site.sh update
```

Every online build holds the whole catalog — every Bundestag plenary protocol back to 1949, 4,667 entries in an August 2026 run — and caches it as an *authoritative* catalog (`data/plenarprotokoll-catalog.json`). It fetches all of it (48 DIP requests) when that cache is missing or its last full fetch is more than 7 days old. Otherwise it takes the closed Wahlperioden and the Sonderdrucke from the cache and fetches only the newest Wahlperiode (3 requests in a replay on that catalog: DIP's total count and two list pages), plus any closed one in which some sittings still lack the XML the others have. It uses the merge only when it adds up to DIP's total count, and fetches the whole catalog if it does not. Delete the file to force a full fetch. It is what completeness is judged against: a week or month is complete only when every sitting the catalog lists for it is in the store and fully acquired (§5). Only the newest `--detail-limit` sittings become dossiers; the rest stay in `data/plenarprotokoll-catalog.json` and on no page. Two more DIP caches spare requests across runs; both are saved after every sitting, so a run stopped part-way keeps what it fetched. `data/dip-vorgang-drucksachen-cache.json` holds a Vorgang's Drucksachen, only for a Vorgang met in a sitting of a closed Wahlperiode, with no expiry. `data/dip-person-cache.json` holds `/person` records: a build uses each for 30 days, then asks DIP again, and an expired one stays in the file until the new answer. Delete either file to fetch afresh. Before a long backfill of a closed Wahlperiode, `python3 scripts/prefetch_dip_bulk.py --output-dir .context/site --wahlperiode 18 --drucksachen --persons` fills both from a few bulk lists instead of one request per Vorgang and per person (it stops with exit 2 when a Drucksache list is not yet complete, so re-run it; never run it while a build writes the same directory, and re-run `--persons` when the person records are older than 30 days).

An online build also fills `data/dip-vorgang-cache.json`, the DIP Vorgänge and Drucksache numbers the Politikfelder of each TOP and vote are derived from, and where every stored Vorgang stands (`proceedings.status`). The fetch pauses before every DIP request. A Drucksache lookup usually takes one request, or two for a number up to 400, which sittings and Bundesrat Drucksachen can share. DIP stops answering for an hour or more after a few hundred requests, so a first fill of the reference archive (about 9,300 numbers, then the states of about 15,000 Vorgänge in about 300 requests) does not finish in one build: the cache keeps what was fetched and the next build goes on from there. Later builds fetch only what is new or still incomplete, and ask again for a state that may have moved: an open one of the two newest Wahlperioden after seven days, any once a later sitting deals with the Vorgang. Offline builds read the cache as it is and never call DIP. The same pass fills `data/dip-drucksache-text-cache.json.gz`: for votes whose Vorgang has no DIP abstract, the DIP metadata of the vote's Drucksache numbers, then the full text of the Anträge among them, whose demands the vote panel quotes (`scripts/antrag_text.py`). It fetches only what is missing, plus numbers DIP had no record for or had not yet linked to a Vorgang.

**Acquisition and retention are separate scopes.** The flags below choose which sittings are *acquired* (fetched again and rewritten). The SQLite store and the site are always rebuilt from the whole catalog plus every dossier cached in `data/plenarprotokoll-*.json`, so a narrow update never drops another sitting, speech, vote or page. There is no flag for this.

Acquire exactly one sitting, leaving every other dossier untouched:

```bash
scripts/preview_site.sh update --document-number 21/90
```

Related knobs, in the order you will reach for them:

| Flag | Effect |
|---|---|
| `--limit N` | Acquire only the newest N protocols of `--protocol-wahlperiode`. Default `0` = no cap. The catalog is always fetched whole. |
| `--detail-limit N` | Protocols enriched into dossiers. Default `5`; `0` = all fetched, `-1` = none. |
| `--document-number 21/90` | Acquire only this protocol (repeatable); the catalog and every cached dossier are kept. |
| `--dossier-document-number 21/90` | Also acquire this protocol on top of what `--detail-limit` selects. Repeatable. |
| `--backfill-incomplete` | Acquire exactly the sittings the build reports as incomplete (below). |
| `--protocol-wahlperiode N` | Acquire only sittings of this Wahlperiode: `--limit` counts its newest protocols, `--backfill-incomplete` acquires only its gaps. Default `0` = every Wahlperiode. |
| `--exclude-document-number 18/84` | Keep this sitting out of the build whatever the parser says, and record it in `data/coverage-exclusions.json` so every later run leaves it out too (repeatable, online runs only; a number DIP does not list is refused; add a number only after reading its rejection diagnostic, see below). Needs `--exclusion-reason` (`source_defect`, `not_narrowable`, `awaiting_rule` or `awaiting_acquisition`) and `--exclusion-detail "<one sentence>"`, recorded with each sitting (ADR 0005). A Rede the parser cannot read is withheld, not a reason to exclude its sitting. Any other rejected source of a sitting without a cached report still stops the build. |
| `--include-document-number 18/84` | Take this sitting off the exclusion record again (repeatable; online runs only). |
| `--sleep S` | Seconds between DIP API requests. Default `0`, with `--backfill-incomplete` `2`. |
| `--roster-wahlperiode N` | Wahlperiode whose MdB roster `--enrich mp-roster` fetches (repeatable). Default: every one from 18 to the catalog's newest; the Abgeordnete index falls back to the newest one before its first roll call (`docs/data-methods.md`). |
| `--summary-mode auto` | Regenerate summaries with an LLM. Default `reuse` keeps existing summaries without new calls. |
| `--enrich ID` | Add optional profile, full-roster or MdB-Stammdaten acquisition to this update (`aw-profiles`, `mp-roster`, `mdb-stammdaten`, `all`). Votes are already on by default. |
| `--no-votes` | Skip roll-call vote acquisition for this update. Cached votes and their acquisition state are kept; what each vote was about and, where bundestag.de gave no outcome, how it ended are read again from the sitting's DIP records and XML, as a replay does. |
| `--without-stammdaten` | Rebuild a store that was built with an MdB-Stammdaten file although none is cached now: every re-filed Stimme goes back under the group its roll-call page lists, and the seat tables, `mdb_angaben` and `mdb_mandate` stay empty. Without the flag such a rebuild refuses and names the file to restore. Also with `--offline --repersist`; not with `--enrich mdb-stammdaten`. |

`--protocol-wahlperiode` narrows acquisition only together with `--limit N > 0` or `--backfill-incomplete`; it never narrows the catalog fetch. With the defaults (`--limit 0 --protocol-wahlperiode 0`), acquisition considers all Wahlperioden, and `--detail-limit 5` selects the newest five sittings with XML for dossiers. Setting `--protocol-wahlperiode 20` alone does not restrict a plain update to WP 20.

```bash
# Newest five protocols of WP 21
scripts/preview_site.sh update --limit 5 --protocol-wahlperiode 21
# Newest five protocols of an older Wahlperiode
scripts/preview_site.sh update --limit 5 --protocol-wahlperiode 20
# Newest five protocols across all Wahlperioden (the default)
scripts/preview_site.sh update --limit 5
```

`--detail-limit` still caps dossier enrichment within that selection. To acquire every protocol with XML across all Wahlperioden, use `update --limit 0 --detail-limit 0`. Explicit `--document-number` selections bypass the `--limit` and `--protocol-wahlperiode` selection; `--backfill-incomplete` ignores `--limit` but keeps `--protocol-wahlperiode`.

To iterate on one dossier without touching the rest of a site, build it into its own directory: `scripts/build_site.py --output-dir .context/scratch --document-number 21/90`.

### Keep the store up to date automatically

`scripts/update_store.py` does a whole update in one command and only replaces the store when every check passes:

1. It asks DIP which sittings the store lacks. If there are none, it stops after about 10 seconds.
2. It clones `.context/site` and fetches the missing sittings into the clone (`--backfill-incomplete`), then DIP's current lists of persons and MdBs, and replays every cached report. The sittings come first because DIP often stops answering after about a hundred requests. Only when the cached person records are older than 30 days does it fetch the lists before them. A clone an older schema wrote is replayed once before the fetch too, because the online build refuses it.
3. It checks the clone: no figure of a sitting the store already held has moved (counts; the characters, speaker and Fraktion of each Rede and Beitrag; the reason, word count, `would_be`, speaker and Fraktion of each withheld unit and of each turn nested in one; the date, totals and each Stimme of a vote; the date and times of the sitting; not the wording of a text), the store gate passes (`scripts/validate_store_gate.py`), and a release dry run goes through. Once a data release exists, the dry run is left out: `scripts/release_job.py` makes the one of the next release (next section).
4. If all of that holds, the clone becomes the store. The store before it stays in `.context/store-update/previous`.

It never publishes. `.context/store-update/report.md` says what the last run fetched, how the counts changed and what is left to do before publishing, such as vote links that need a review.

```bash
python3 scripts/update_store.py run
```

**When a check fails,** the store stays as it is, a notification says so, and the report lists what to decide. A speech whose kind differs from DIP's, for example, needs an entry in `scripts/reviewed_units.json`. Commit it (for the daily job, merge it to `main`), and the next run goes on with the held copy, so the sittings in it are not fetched a second time. A held update is also checked again when DIP has a further sitting, and once a day while DIP has not indexed one of its sittings. Otherwise the runs do nothing, and they notify again only if macOS did not take the last notification. If the store or a cached file beside it changed in the meantime, the next run starts over from the store. To put the held copy in place as it is, for example after a replaced protocol file moved figures it should move:

```bash
python3 scripts/update_store.py accept
```

`run --fresh` throws the held copy away and starts again from the store.

A sitting the last fetch left incomplete, such as one whose vote list was late, is fetched again with the next new sitting, or after a week if none comes. What it gains goes in and is named in the report. A value that changed or disappeared holds the update. If the source does not deliver such a sitting this time, or the replaced file of a sitting the store already holds, the other sittings still go in, and the report names it and the reason; it is tried again in the same way. The same holds when the build refuses the file it fetched for such a sitting: the store keeps what it has of it. After an update that went in, a notification names such a sitting: a refused one the first time, one the source does not deliver once that has gone on for three weeks. It comes once until the sitting is fetched again, also when the reason changes. An update held for a decision names the sitting only in its report. If DIP stops answering, if dserver takes over 10 s for a file and a sitting is then missing, or if the build refuses the file of a new sitting, the update stops and the store stays as it is.

**The daily job (macOS).** This sets up a `launchd` job that runs the update every day at 04:00, or when the Mac next wakes:

```bash
python3 scripts/update_store.py schedule
```

Before it asks DIP, each run also asks the Bundestag for the MdB-Stammdaten, with a conditional GET, and keeps a version it has not seen in `stammdaten-versions/` in the store's private directory. The Bundestag serves only the newest file. The store keeps the file it was built with, so no figure moves; `--enrich mdb-stammdaten` is what takes a new version in. A failed try, or a file that cannot be read, is a warning in the log, and a notification once the tries have failed for a week.

`--at 05:30` picks another time, and `unschedule` removes the job. The job runs the code of `origin/main` from its own checkout in `.context/store-update/code`, so edits and branches in your working checkout never reach the store. It reads only `DIP_API_KEY` from `.env.local`. Its log is `.context/store-update/job.log`, and the log of each step is in `.context/store-update/logs/`. A failed update sends a notification and writes the reason to `.context/store-update/failure.md`. If DIP cannot be reached for the daily check, the notification comes only after three days without a successful check. If DIP fails later, during the fetch, it comes at once, and the next run goes on where that one stopped: it asks only for the sittings that are not finished yet, and only for the count of a person list it already fetched that day.

### Cut the next data release automatically

From the second data release on, `scripts/release_job.py` cuts a main release when the week of the store's newest sitting is over and complete, and the store holds something the newest release does not. It clones the store, takes the store gate receipt of the update that made it (or runs the gate again when the store or the code has changed since), exports the clone, compares the export with the published one, drafts the changes file and makes the dry run of `publish_release.py`.

```bash
python3 scripts/release_job.py run              # prepares the release and publishes nothing
```

`.context/release-job/report.md` then holds the one command that publishes it. With `--publish` the job runs that command itself, and a published release cannot be taken back.

**It holds the release and sends a notification** when a published value has changed or the dry run prints a line `--publish would refuse`. It compares every row of the two exports except the tables that only say how a build came about (`UNREAD_TABLES` in `scripts/export_moves.py`). A changed value needs a correction entry in a person's words: `.context/release-job/corrections-<version>.json` lists each one, with the summary and the reasons left to fill in. Run the job again with `--changes <file>`; it still holds a value the file does not name. What goes on after a sitting holds nothing, such as the state of a Vorgang, a member's office or a person's totals (`GOES_ON` and `FILLED_LATER` in the same script); the drafted changes file counts those rows and the rows added to published sittings, votes and Vorgänge in a note. The notification of a hold comes once for each state of the store and the code.

A step that fails sends a notification too and writes the reason to `.context/release-job/failure.md`; the next run tries again. While the daily update is at work, the job waits for it, up to six hours. `.context/release-job/releases/<version>` keeps the store and the gate receipt of each published release; delete it when the release has been reviewed.

**The weekly job (macOS)** is off until you set it up. It runs every Monday at 07:00, after the daily update, with the code of `origin/main`. Without `--publish` it only prepares:

```bash
python3 scripts/release_job.py schedule --publish
```

`unschedule` removes it. The daily update (above) has to be set up first, because the weekly job runs from its checkout. After a release went out, build and deploy the site by hand with the command in the job's log.

### Backfill incomplete sittings

Every build that ran the facts engine prints what is incomplete, for example:

```text
warning: [facts] 4 weeks and 3 months are incomplete: a period counts as complete only with every sitting DIP lists, fully acquired.
  13 listed sittings are not in the store: 21/85, 21/86, 21/87, …
  not acquirable yet (DIP has no XML for them): 21/96, 21/97
  285 sittings are in the store but not fully acquired:
    votes: no acquisition record (report predates it) (285×)
  incomplete weeks (newest 4 of 4): 2026-W39 (missing 21/95, 21/96, 21/97); …
  Fix: python3 scripts/build_site.py --output-dir .context/site --backfill-incomplete   (acquires 296 sittings; every other cached dossier is kept)
  Docs: README.md#backfill-incomplete-sittings
```

A sitting keeps its period incomplete for one of these reasons:

| Reason | Meaning |
|---|---|
| `not_persisted` | DIP lists it, the store has no dossier: never built, cut by `--detail-limit`, or its build failed. |
| `no acquisition record` | The cached report predates the recorded vote state, so nothing says the roll-call list was read. |
| `cached without acquired_at` | Votes were reused from a cache that never stamped them. |
| `not_requested` | The sitting was built with `--no-votes`, `--vote-scan-pages 0` or a `-votes` config entry. |
| `partial (…)` / `failed (…)` | The vote scan ran out of pages (`scan_budget_exhausted`: raise `--vote-scan-pages`), a request failed (`source_unavailable`) or a page of the list held no entries (`source_changed`: changed markup or a maintenance page). |
| `roll-call votes matched no TOP` | The scan found votes that no agenda item claims. A backfill does not close this: it takes a better match rule or, where the XML stops before the vote (20/141), a replaced file. |
| `XML not parsed` | The dossier has no parsed speeches. |
| `withheld_units` | The sitting withheld one or more units (ADR 0005), whatever each would be, so its speeches are not complete. A backfill does not fix it: a parser rule or an entry of `scripts/reviewed_units.json` releases them, then `--offline --repersist`. The backfill leaves a sitting with no other gap alone. |
| `cut_protocol` | The XML is a first edition that stops partway. A backfill fetches it again only once DIP lists a replaced file. |
| `cut_protocol_unindexed` | The same, but DIP had no activities for the sitting when it was fetched. A backfill reads them, and they may show that the file is whole. |
| `no cut check (report predates it)` | The cached report was never checked for a cut file by today's rule. |
| `no_sitting_times` | The head of the XML prints no start or no end of the sitting. A backfill does not change that. |
| `no withheld count (report predates it)` | The cached report records no withheld count, so its speeches are unknown; re-read it with `--offline --repersist`. |
| `no scan-end evidence` | The votes were stamped complete by a build that did not record how the scan ended. |
| `date_changed` | DIP now dates the sitting differently from the store; the backfill refreshes it. |
| `source_stale` | The Bundestag's list shows no roll call for a sitting that may have had one. Either DIP records a namentliche Abstimmung for it, whatever the sitting's age, and the gap stays until the list shows the vote. Or the sitting is of the last two weeks, the list's newest entry is older, and the Protokoll names a namentliche Abstimmung or is a first edition that may stop before it; this case settles by itself after 14 days, or on the next backfill once the list catches up. |
| `scan_budget_exhausted after N pages` | A backfill at the same `--vote-scan-pages` reproduces it, so the backfill leaves the sitting alone and the printed fix raises the budget. |

One recipe fixes the ones a backfill can close; the table names those it cannot:

```bash
python3 scripts/build_site.py --output-dir .context/site --backfill-incomplete
# add --vote-scan-pages 60 when the list names scan_budget_exhausted
```

`--backfill-incomplete` acquires exactly the listed sittings DIP has XML for, ignoring `--limit` and `--detail-limit` (and it cannot be combined with `--document-number`); every other cached dossier is kept. It judges from the first sitting of Wahlperiode 18, where v1 coverage starts (PRODUCT.md), so an empty or WP 20-only store still finds every WP 18 and 19 sitting; the Fakt der Woche periods keep judging from the store's earliest sitting. Before acquiring it prints the judged range and the selected sittings per Wahlperiode; `--protocol-wahlperiode N` limits a run to one Wahlperiode, which is how a long backfill is split. A backfill waits `2` s between DIP requests and scans up to 200 roll-call list pages (each sitting's scan still stops at its date), unless `--sleep` or `--vote-scan-pages` say otherwise.

Every online build ends with a `[summary]` of the sittings it tried and did not acquire, by reason, and exits 1 when one was lost to an outage (`source_unavailable`): re-run the same command once DIP answers. Where DIP stops a run with `--enrich mp-roster` before it gave the roster or the Vorgänge, the summary stands before the `ERROR [rebuild]` line and the store stays as it was. The first dserver answer that takes over 10 s is the last XML a run asks for: it is kept, and the sittings after it count as `source_unavailable`. When the build refuses the XML of a sitting that has a cached report, it keeps that report, goes on with the other sittings, names the sitting as `source_refused` and exits 1; the `Refused` line in the log gives the reason. A sitting without a cached report whose XML is refused stops the build before the store is replaced, with the diagnostic. After reading it you can put that sitting on the reviewed exclusion list with `--exclude-document-number N` (online runs only; a number DIP does not list is refused): a listed sitting is skipped before acquisition, whatever the parser would say, so nothing is fetched or stored for it. It is recorded in `data/coverage-exclusions.json` with the code of `--exclusion-reason` and the sentence of `--exclusion-detail` (both required), and the Daten page counts it as "nicht erfasst (ausgeschlossen)". The record is the list: every later run, online or offline, `--backfill-incomplete` and `--fetch-xml` included, leaves out each recorded sitting without the flag, and a backfill does not count it as missing. A report cached before its sitting was listed does not reach the store either. A sitting already in the store leaves it on the next online build or `--offline --repersist`; a plain `--offline` render refuses while the store still holds it (`the store and the cached reports cover different sittings`, §8), so run `--offline --repersist` to drop it. Only `--include-document-number N` takes a sitting off the list (online runs only); it then counts like any other sitting. Each sitting is a full re-download of its XML and DIP data, so a backfill of many sittings takes a while. A sitting that is still incomplete afterwards stays in the next report with its reason. With votes switched off (`--no-votes`, `--vote-scan-pages 0` or a `-votes` config entry) the backfill skips the sittings held back only by votes, says how many, and the printed fix adds `--enrich votes`, which lifts a config veto.

### Try a fetch or a backfill in a scratch directory

Before an online run rewrites the site you serve, run it into a copy and look at the result. Call `build_site.py` directly with its own `--output-dir`: the preview wrapper always builds into and serves its own `OUTPUT_DIR` (`OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR`, default `.context/site`), so passing `--output-dir` through `update` would build somewhere it does not serve.

```bash
# 1. A copy of the cache (a clone copy, so it is cheap on macOS and APFS; use --reflink=auto elsewhere)
#    (the first line removes what an earlier run left: cp would copy into that directory and leave its old store in place)
rm -rf .context/scratch .context/.scratch.private
cp -cR .context/site .context/scratch
#    and the cached MdB-Stammdaten from the private directory beside it, without which the
#    copy's rebuild leaves the seat tables empty and every Stimme under the group its page lists
#    (or pass --enrich mdb-stammdaten to fetch them)
mkdir -p .context/.scratch.private
cp .context/.site.private/mdb-stammdaten.* .context/.scratch.private/

# 2. The run under test, into the copy only
python3 scripts/build_site.py --output-dir .context/scratch --backfill-incomplete

# 3. Look at it, on another port than the real preview
python3 -m http.server 8001 --directory .context/scratch

# 4. Compare the store with the original
for d in site scratch; do
  sqlite3 .context/$d/data/open-parlament.sqlite "SELECT COUNT(*), MAX(date) FROM votes"
done
```

The copy has its own `data/` (cached reports, catalog, store, abgeordnetenwatch cache) and its own private directory `.context/.scratch.private/` (writer lock, staged stores, export work files, the MdB-Stammdaten cache), so the run reads and writes nothing else. Step 1 copies the Stammdaten cache because every rebuild reads the seat tables from it: without it the copy's `mdb_zugehoerigkeiten` and `party_seats` stay empty, every Stimme counts for the group its page lists, and the build warns; a plain `--offline` render of the copy refuses, because its store was built with the file. Delete it with `rm -rf .context/scratch`, or swap it in with `mv` once the numbers are right. If its private directory takes the place of the store's too, first take the archived MdB-Stammdaten along, because the Bundestag serves only the newest version: `cp -Rn .context/.site.private/stammdaten-versions .context/.scratch.private/`. The build prints its incomplete-sittings report (above) for the copy too, so the run shows which weeks and months it fixed.

### 4c. After pulling code changes — refresh the site

```bash
git pull
python3 -m unittest discover -s tests
scripts/preview_site.sh
```

The offline rebuild regenerates every page from the existing cache, so template, renderer, navigation, and presentation changes land without re-fetching. A store from before schema 28 (no `mdb_angaben` and `mdb_mandate` tables, no `proceeding_positions.page_start_quadrant` and `page_end_quadrant` columns, no `speeches.speaker_name`, `speeches.speaker_role`, `contributions.speaker_role`, `agenda_items.has_procedural_rede`, `agenda_item_positions.placed_by_paper` and `protocols.xml_cut_page` columns, no `agenda_item_heading_paragraphs` and `protocol_warnings` tables, no `votes.vote_heading`, `votes.rank`, `votes.passage_metadata_missing`, `vote_proceedings.fetched`, `vote_members.listed_name` and `documents.own_title` columns, no `protocol_acquisition` table, integer IDs, documents keyed by URL, no Politikfeld tables, no vote context, no `votes.debate_url` column, no quoted Antrag passages, no seat tables, no stored link and fraction order, no `vote_members.listed_party_id` column, no `withheld_units`/`withheld_turns` tables and `speech_rule_inputs.reviewed_digest`, no `votes.application_result`, `votes.abweichler_count` and `vote_members.abweichung` columns, no `agenda_item_votes.basis` column, no `votes.top_link_step` column, or no `protocols.xml_cut` and `protocols.sitting_end_corrected` columns, `unprinted_contributions` table, `speech_rule_inputs.cut_rule_version`, `protocols.xml_cut_unplaced_reden` column, no `withheld_contributions` table and `withheld_units.dip_person_id` column, no `withheld_units.would_be` column, no `withheld_turns.would_be` column, agenda item ids keyed by position, no `sittings`, `sitting_catalog_stand` and `coverage_exclusions` tables, or no `position_decisions` table) requires explicit `--offline --repersist`; plain offline rendering and direct export print the exact upgrade command instead of migrating them.

An offline rebuild does *not* re-derive the rows in that store — it only re-renders. Two cases therefore need more than step 4c:

- **The update changed what gets persisted** (new columns filled during persist, values derived from the cached reports). Re-persist the cached reports without any network access, see [Re-persist the cached reports](#re-persist-the-cached-reports) below.

- **The update changed what is read from the Plenarprotokoll XML** (what counts as a Rede, Redner parsing in `validate_dip_protocol.py` and `speech_kinds.py`, who speaks in a `<rede>` in `rede_turns.py`, what another person's turn inside it is in `nested_turns.py`, how its text is read in `protocol_text.py`, where the page and the Tagesordnungspunkt of a Rede come from, where the heading of a Tagesordnungspunkt is read and which of its paragraphs are kept). The cached XML in `data/xml/` is re-read by `--offline --repersist` without a network, see [Re-persist the cached reports](#re-persist-the-cached-reports) below.

- **The update changed fetching** (DIP records, roll-call scraping, profile resolution). The cached reports predate the fix, so re-fetch with 4b.

Otherwise the offline rebuild is enough.

#### Re-persist the cached reports

```bash
python3 scripts/build_site.py --offline --repersist --output-dir .context/site
```

`--repersist` (only with `--offline`) persists every cached `plenarprotokoll-*.json` into a uniquely staged database. It preserves the person registry independently of roster preservation, keeps roster attributes without inherited speaker IDs, carries previous facts for comparison, keeps the type, date, title, link and Urheber of a Drucksache, and its links to Vorgänge, where the DIP lists staged in `data/dip-bulk/` do not name it, keeps the state, title, type, Sachgebiet and abstract of a Vorgang where the Vorgang cache has no answer or, for the state, an older one (each with a warning), reconciles people, recomputes facts and checks integrity before replacement. Then it renders as usual. A nonblocking writer lock protects the rebuild; the lock and the staged database live in `.OUTPUT.private/` beside the output directory, never inside it (docs/stable-ids.md). Missing evidence for an existing protocol aborts. The new database replaces the old one only when every stage succeeds:

- an unreadable or malformed cached report, a second report of one sitting (a stray copy such as `plenarprotokoll-20-1 copy.json` beside the report; the line names both files), two reports of different sittings that carry one DIP protocol id (the line names both files and both sittings, and its fix re-fetches both; where one of them is excluded, it says to move that sitting's report out of `data/` and re-fetches only the kept one), or a report that fails to persist, prints one `ERROR [repersist]:` line naming the file, exits 1, and leaves the previous database byte for byte as it was (it is opened read-only, so an older schema is not migrated either);
- the Vorgang cache (`data/dip-vorgang-cache.json`, which the Politikfelder are derived from) would make a previously fetched TOP or vote `not_fetched`, or a vote whose context was known (`resolved` or `none` in `votes.context_state`) `not_fetched`: replay stops with the store untouched, names the affected identities, and asks for an online update (which refills the cache) or a restored cache file. Recovering another identity cannot offset that loss. Existing `not_fetched` identities may stay missing or recover, and new missing identities do not block replay;
- an unreadable, locked, corrupt or partially upgraded store prevents the Politikfeld check: replay refuses until read access is restored, the lock is released or a complete healthy store is restored. Legacy schema 1–4 stores with neither Politikfeld table can upgrade; a store missing just one tag table is refused;
- when the rebuilt rows equal the current database's apart from timestamps, and so does its schema (the CREATE text of every table, index, trigger and view), the existing file is kept and the run says so, so running it twice changes nothing. A store whose schema differs, such as one built before a CHECK was added, is replaced even when no row changes.

Every build refuses an unsupported Vorgang cache version or a cache read error before fetching, saving, rebuilding or rendering. The cache file stays untouched: use compatible code or restore a version 1 cache for a version error; restore read access or a readable backup for a read error. An absent cache still allows the first online build. Corrupt JSON is preserved under a unique `.corrupt` filename (preferably in the private directory beside the site); the warning names that copy before an online build refills the cache.

Counting rule version 2 adds nested Zwischenfragen and explicitly typed written submissions (`zu_protokoll`) as separate Beiträge. Neither enters Rede totals, shares or term series. Dossiers show their text, source links and containing contribution; person pages show their separate counts and links. Unassigned written submissions remain visible at sitting level. Historical printed speaker roles, `T_ohne_NaS` headings and uppercase question paragraphs are supported; unresolved question-format turns stop source acceptance.

Rule version 3 rejected unproven nested turns instead of counting them as Zwischenfragen, excluded retrospective thanks from Kurzintervention grants, and associated written submissions with their local annex TOP references. Replay also rejects null agenda-item lists before replacing the store. Rule version 4 adds explicit grant and acknowledgement evidence for nested turns, carries grant evidence across chair interruptions and same-speaker resumptions, limits named group grants to those speakers, and does not treat explicit refusals as grants.

Each persisted protocol records its actual input rule version in `speech_rule_inputs`. Facts, export and the offline render refuse missing/stale versions before writing output. Fresh report JSON cannot certify an old database. Repair with the command above; missing XML requires `--fetch-xml` first. Replay validates the XML/report SHA when present and proves one-to-one TOP associations before updating DIP/vote enrichment. A changed or ambiguous source set requires reacquiring the whole sitting report. Detailed DIP kind differences are retained in `data/a1-classification-diagnostics.json`; one build warning points to that file. See [A1 source and scratch validation](docs/plans/a1-validation.md).

Schema 28 / export format 60 uses stable text row IDs and issued person URLs. Schema 28 / format 60 take what is known about the MdBs from the MdB-Stammdaten: the table `mdb_angaben` holds year of birth, gender and profession per MdB, `mdb_mandate` per MdB and Wahlperiode whether the Mandat was won directly or from a Landesliste, with the Wahlkreis and the Land. The columns `birth_year`, `gender`, `profession`, `wahlkreis` and `bundesland` of `mps`, which only abgeordnetenwatch.de could fill and which stood empty, are gone. `person_overview` gains `gender` and `birth_year`, and the recipe `r20-frauenanteil` gives the share of women in the Mandate and the Reden of each group. Format 59 adds the recipe `r19-sitzungswochen`: Sitzungen, Reden, Tagesordnungspunkte and characters per whole calendar week. The head of `puls.html` shows the first three; its Wochenpuls adds the characters, and counts only the shared weekdays when the two weeks have different numbers of Sitzungen and share at least one. Format 58 adds the recipe r17 (who cast a Stimme, per Sitzung and Fraktion) and changes no table. Format 57 adds `proceeding_overview`, one row per motion or bill. Format 56 adds the term series: the tables `term_patterns` (the word lists), `term_mentions` (hits per Rede, topic and word form) and `speech_words` (words per Rede), and the recipes r14 (hits per 10,000 words, per group and quarter), r15 (the debates behind them) and r16 (the words that carry a group's value). Schema 27 / format 55 add what a Dossier prints and only the cached reports held: the name and the office read for each Rede (`speeches.speaker_name`, `speeches.speaker_role`, `contributions.speaker_role`), the paragraphs of a heading (`agenda_item_heading_paragraphs`), the notes of the evaluation (`protocol_warnings`), whether an item prints a procedural step as a Rede (`agenda_items.has_procedural_rede`), which positions stand under an item because of a printed Drucksache (`agenda_item_positions.placed_by_paper`) and the place where the last Rede of a cut file begins (`protocols.xml_cut_page`, `xml_cut_page_quadrant`, `xml_cut_place_from`). Schema 26 / format 54 add the quarter of the page where a Vorgangsposition begins and ends (`proceeding_positions.page_start_quadrant`, `page_end_quadrant`), and fill link and Urheber of a Drucksache that only the Protokoll or a roll call names from the DIP lists. Format 53 changes no table, column or id: it adds the recipes r12 (the largest debates behind a Politikfeld's share) and r13 (the Reden cut protocol files lack, per period). Schema 25 / format 52 add what a vote panel shows and only the cached reports and DIP answers held: the heading over a roll call (`votes.vote_heading`), its place in the list (`votes.rank`), a member's name as printed where the person's record shows another (`vote_members.listed_name`), the title in the DIP record of a quoted Antrag (`documents.own_title`), and what was not fetched: whether the cache held a Vorgang (`vote_proceedings.fetched`) and the metadata of every Drucksache of a vote (`votes.passage_metadata_missing`). Schema 24 / format 51 add the table `protocol_acquisition`: per sitting and component, how its fetch ended and what is still missing. Format 50 changes no table, column or id: the manifest lists the codes each coded column holds (`tables[].columns[].codes`), and a release names each code that newly or no longer occurs. Format 49 adds the table `regierungsfraktionen` (which Fraktionen governed in which period, with the source). Format 48 adds the stored and missing Reden of cut protocols per Zusammenschluss to the manifest and renames `r2`'s column `anteil_prozent` to `textanteil_prozent`. Format 47 adds the start guides `README.de.md` and `README.en.md` and changes no table. Schema 23 / format 46 say what became of a motion or bill: `proceedings` gains DIP's state with the day it was asked for (`status`, `status_as_of`), the Wahlperiode, the initiators and the date of the last document; `proceeding_promulgations` and `proceeding_effective_dates` hold a law's Verkündung and Inkrafttreten, `position_decisions` and `position_referrals` what the plenary decided and which committees it referred to, `proceeding_documents` the Drucksachen of a Vorgang. Positions of motions, and every position with a decision or referral, are stored without an agenda item too, and `proceeding_positions` names its sitting (`protocol_id`), DIP's note and whether it is a Nachtrag or Fortsetzung. Recipe r11 counts motions and laws by their state. Schema 22 / format 45 add three tables: `sittings` (every Plenarprotokoll DIP lists, with or without a Dossier), `sitting_catalog_stand` (when that list was fetched; empty for a build without the whole list) and `coverage_exclusions` (the sittings kept out whole, with reason). Format 44 adds three tables that read without a join: `person_overview` (one row per person), `speech_overview` (one per Rede, without its text) and `vote_member_overview` (one per person and namentliche Abstimmung). Schema 21 / format 43 keys an agenda item by its `top_id` and occurrence, no longer by its position in the sitting, and lists the agenda items of a DIP position in `agenda_item_positions` instead of naming one of them in `proceeding_positions.agenda_item_id`. Format 39 names the MdB-Stammdaten in the attribution and updates the Bundestag source notices. Format 40 changes no table, column or id: the manifest lists the nested Reden that count as withheld Reden (`withheld_nested_reden`), and a release lists each that newly or no longer counts. Format 41 adds the export-only table `sitting_coverage` (stored and withheld words per sitting, and the excluded sittings), recipe r7 (Politikfelder per Zusammenschluss and year, every row in its CSV) and the `date` of each entry in the manifest's `coverage.excluded`. Format 42 changes no table, column or id: it adds the recipes r8 to r10 (Mehrheitsvotum of two groups, uniform Stimmen, and the groups on the side of the result). Export format 8 added the nullable `votes.debate_url` source link; format 9 added the B4 vote-passage data; format 10 added the generated `DATA.md` codebook, the recipe result CSVs and a typed file inventory; format 11 makes the Daten recipes r1–r6 Wahlperiode-aware; format 12 adds the data licence `LICENSE-DATA.md` to every export as a file of its own; schema 9 / format 13 add the Zugehörigkeit and seat tables `mdb_zugehoerigkeiten` and `party_seats` from the MdB-Stammdaten, with the file's Stand and sha256 in `mdb_stammdaten_stand` and the manifest's `stammdaten`, and recipe r2 gains `sitzanteil_prozent`, the mean seat share over the Wahlperiode's sitting dates; schema 10 / format 14 store the order of a vote's Drucksachen and Fraktionen (`vote_documents.rank`, `vote_fractions.rank`) and each agenda item's own Drucksache url and order (`agenda_item_documents.url`, `.rank`), which `votes/index.html` now renders from, store a missing vote total as NULL rather than 0, and recipe r4 leaves out votes without a Ja or Nein total; format 15 renames recipe r2 to `r2-textanteil-fraktion` (a Textanteil ordered by characters) and takes a vote's first sitting and r5's `erste_drucksache` by sitting number, so 21/99 comes before 21/100; schema 11 / format 16 count a Stimme for the group the MdB-Stammdaten prove on the vote's day where the roll-call page lists another (`docs/source-errors.md` E4), with the page's group in `vote_members.listed_party_id`; schema 12 / format 17 add the withheld Reden of ADR 0005 (`withheld_units`, `withheld_turns`), the reviewed-list digest `speech_rule_inputs.reviewed_digest` and the source position as `speeches.sequence`; format 18 adds the code `ansprache` to `contributions.kind`, an address of the presidium or a guest that counts as no Rede (ADR 0004); schema 13 / format 19 store each vote's outcome (`votes.application_result`), its Abweichler count (`votes.abweichler_count`) and per Stimme whether it is an Abweichung (`vote_members.abweichung`), and recipe r3 counts that column; schema 14 / format 20 record why a vote is linked to a Tagesordnungspunkt (`agenda_item_votes.basis`: a Drucksache printed in the XML, one a DIP Vorgang of the TOP holds, or a unique title match); schema 15 / format 21 add the bases `einzelplan` and `drucksache_call`, the step of the link rule that decided a vote's TOPs (`votes.top_link_step`), and `agenda_item_votes.review_note` and the table `vote_link_reviews` for reviewed one-off links, both empty until vote PR C2; format 22 adds the withheld reason `unreviewed_name_speaker` (a speaker the WP 18 and 19 protocols print in the chair's `<name>` element that `scripts/reviewed_units.json` does not name, ADR 0004); format 23 makes `CITATION.cff` a codebook input and names the release tag `data-<version>` and the repository in the DATA.md of a release export. DATA.md states the vote-link review's figures from `scripts/reviewed_vote_links.json`. Export format 24 adds the kind `erklaerung` (mündliche Erklärungen nach §§ 30 bis 32 GO-BT) to `contributions`; format 25 keeps the printed paragraph breaks in `speeches.text` and `contributions.text` (one `\n` between paragraphs) and makes `speeches.paragraph_count` count those paragraphs. Schema 16 / format 26 mark a Protokoll file that stops partway through its sitting (`protocols.xml_cut`, `xml_final_announced`, `xml_last_rede_id`, `speech_rule_inputs.cut_rule_version`), store the end time a reviewed list corrects from the printed PDF (`protocols.sitting_end_corrected`) and add the table `unprinted_contributions`, the DIP Reden and Reden zu Protokoll the cut part does not print. Format 27 adds `mp_canonical.accented_name`, the person's name with the accents another printing adds, which the Daten recipes r1 and r3 show. Schema 17 / format 28 add `protocols.xml_cut_unplaced_reden`, the DIP Reden a cut can place neither before nor after it (NULL where DIP has not indexed the sitting), `coverage.cut_protocols` to the manifest and a generated table of the cut Protokoll files per Wahlperiode and per sitting to DATA.md, which says „mindestens“ where a count is a floor and „offen“ where DIP has not indexed the sitting. Cut rule 3 (`speech_rule_inputs.cut_rule_version`) counts a withheld Rede as printed, compares a place without a quadrant by page and counts the unplaced DIP Reden. Cut rule 4 counts a withheld unit as printed only where it would be a Rede (one that would be a Rede zu Protokoll counts with those, one not yet reviewed as neither), orders two Reden on one page and quadrant as the sitting ran, and stops a sitting on a DIP Aktivität without an id only where it could become an entry. Format 29 leaves the facts engine's tables `fact_metrics`, `facts` and `fact_sources` out of the export; the build store keeps them, and no site page shows them. Schema 18 / format 30 add units erased on request (ADR 0007): the withheld reason `erased`, which keeps no text, `withheld_units.dip_person_id`, the table `withheld_contributions` for erased Beiträge, and the manifest's `withheld_beitraege`. Format 31 changes no table, column or id: the codebook names the renamed modules (`scripts/persist_store.py`, `scripts/build_site.py`), and the build store is `data/open-parlament.sqlite`. Format 32 changes no table, column or id either: the dataset is named open-parlament in the SQLite asset (`open-parlament-<tag>.sqlite.gz`), the licence string („Namensnennung: open-parlament, Adrian Luca Veh“), the codebook's citation line and its licence layers. Schema 19 / format 33 add `withheld_units.would_be`, what each withheld unit would be if accepted (`speech`, `beitrag`, `zu_protokoll`, `procedural`, `unreviewed`, `own_words`); the Fakt `erste-reden` (version 5) counts a withheld unit as an earlier Rede only as `speech` or `unreviewed`. Format 34 changes no table, column or id: the manifest tags `reason` and `reason_detail` of `withheld_units` and `withheld_contributions` as derived, the project's codes and messages rather than DIP fields, and the export's `withheld_units` refuses a `would_be` outside those six values. Format 35 changes no table, column or id: the codebook licenses `withheld_units.reason` and the `reason`, `reason_detail` and `kind` of `withheld_contributions` as the project's own work, the manifest tags `withheld_contributions.kind` as derived, and the `withheld_units` caption says an erased or withheld unit may be a Beitrag. Format 36 changes no table, column or id: the data dictionary and the `withheld_turns` caption no longer call every withheld unit a Rede (a unit read as a Beitrag holds turns and can be erased too). Format 37 changes no table, column or id: each `withheld_reden` entry of the manifest carries the unit's `would_be`, and a release lists a key whose `would_be` changed (`withheld_would_be_changed`). Schema 20 / format 38 add `withheld_turns.would_be`, what a turn nested in a withheld unit would be where the unit's withhold entry reads it (`turns` in `scripts/reviewed_units.json`); a withheld unit counts as a withheld Rede only as `speech` or `unreviewed`, a nested turn read as a Rede counts as one too, and the Fakt `erste-reden` (version 6) counts such a nested Rede as its speaker's earlier Rede. Speech rules are version 28; since 15 the WP 18 block quotes inside `<zitat>` are read, since 16 a Rede the XML prints as two is one, since 20 an `erase` entry withholds any unit without its text, since 21 a written Rede keeps the text after an inline element in its marker paragraph, since 22 a withhold entry can read each turn nested in its unit, since 23 the speeches printed before the first agenda item (`<sitzungsbeginn>`) are stored from the reviewed list, under an item of their own (ADR 0004, amendment 2026-12-17), since 24 the page of a Rede comes from an Inhaltsverzeichnis entry that names its speaker or from the reviewed list, which holds what the official PDF prints (for seven Reden of WP 18 the place DIP gives), since 25 the text holds no soft hyphens and gets back the spaces the file lost after a punctuation mark, since 26 compounds the file divides after their hyphen are whole, a chair's label printed as a paragraph ends the Rede, and a Vizepräsident(in) whom the chair calls inside another's Rede asks as an MdB (`docs/source-errors.md` E29 to E32, ADR 0004), since 27 an answer printed inside the Kurzintervention it answers is an Erwiderung of its own (ADR 0002), and since 28 what the next Redner says to the chair who has just called them, printed inside the Rede before theirs, is part of the handover (`docs/source-errors.md` E1). See the [key dictionary, correction format and backup requirements](docs/stable-ids.md). Back up the build store with all cached evidence: the registry retains issued keys, aliases and historical occurrence bindings that cannot be reconstructed from current reports alone.

It applies what is derived when persisting, and re-reads the Reden and Beiträge of every report from its cached Plenarprotokoll XML (`data/xml/plenarprotokoll-<sitting>.xml`, written by every online update since A1), so a change to what counts as a Rede needs no re-fetch. It also matches the DIP records each report stores with its agenda items again. That needs the DIP cache to hold every Vorgang the items then name, and the replay asks DIP for nothing: after a change of the matching rule (`dip_match_version`), run an online update first, which matches the kept sittings again and fetches the Vorgänge that are missing. `python3 scripts/update_store.py run` does that only when DIP has a sitting to fetch and stops otherwise; `python3 scripts/build_site.py --output-dir .context/site --backfill-incomplete` always does. The Drucksachen of a Vorgang of the current Wahlperiode, which that cache leaves out, come from the reports and the staged lists in `data/dip-bulk`. A store built before A1 has no cached XML: run `python3 scripts/build_site.py --fetch-xml --output-dir .context/site` once (public bundestag.de files, no API key, about 0.3 s per sitting), then `--offline --repersist`. A report from before A1 with no cached XML stops the re-persist with the store untouched, so old Reden counts never sit next to new ones; a report whose XML cannot be fetched (no `xml_url`) has to be moved out of `data/` and its sitting re-fetched with an online update and `--document-number <its number>` (a plain update re-fetches only the newest sittings; the error prints the command with the number filled in). It does not re-resolve profiles or re-fetch anything else; those need an online update (4b). To prove what a correction moved, compare against a copy of the directory made beforehand (`scripts/compare_store_values.py`, see "Validate a data correction").

The replay also interprets every cached vote again, once per vote id for every copy of it in a report: whether a Ja rejects or accepts an Antrag (read from the chair's announcement of the Beschlussempfehlung in the cached XML, `inversion_source = bundestag-protocol`; where the chair does not settle it, from the wording of the vote listing or a matched Drucksache title, `bundestag-roll-call` or `bundestag-dip`, which can only show a rejection, and failing those from the decision DIP records in the cached Vorgang positions, `bundestag-dip-beschlussfassung`) and, where bundestag.de gives no outcome, the outcome from the decision DIP records on the ballot or else from the final tally (`votes.result_source`). Reports cached before votes were interpreted, or whose votes an older outcome rule judged (`vote_outcome_version`), need this one repersist or an online build, which judges their votes again too. The replay cannot recover what the bundestag.de page printed as the outcome (`result_source = official`) where that was never cached; refresh such a sitting once online, for example `--document-number 21/67` into a scratch copy of the directory, then repersist. An official result and its scope already in a report are kept, except that "Antrag … angenommen" on a Ja majority for rejecting that Antrag is read as the ballot's word where the chair's announcement or DIP's decision says the ballot was on the recommendation (`docs/source-errors.md`, E6). A report without cached XML keeps the direction the XML once gave it; the listing's wording and DIP's decisions still count there, as they do with XML.

#### Validate a data correction

A change that moves a stored value (a parsing rule, a derivation, an identity rule) is checked against the store before it is trusted: keep a copy of the store from before the change, apply the change to another copy, and let `scripts/compare_store_values.py` print what moved.

```bash
# 1. The baseline: a copy of the whole output directory, made before the change (the first line removes what an earlier run left)
rm -rf .context/baseline .context/after .context/.after.private
cp -cR .context/site .context/baseline          # clone copy; use cp -R elsewhere

# 2. Apply the change to a second copy, by the route it needs (4c)
cp -cR .context/baseline .context/after
#    and the cached MdB-Stammdaten from the private directory beside the store, without which the rebuild
#    of `after` leaves the seat tables empty and puts the re-filed Stimmen back under the page's group, and
#    the compare reports both as moved (`baseline` keeps the copied rows; on a machine without the cache,
#    skip this and expect both to read as moved)
mkdir -p .context/.after.private
cp .context/.site.private/mdb-stammdaten.* .context/.after.private/
#    derived from the cached reports (Mehrheitsvotum, Zusammenschluss, Sprechrolle, ...), or from the cached
#    Plenarprotokoll XML (what counts as a Rede, Redner parsing; run `--fetch-xml` first if data/xml/ is empty):
python3 scripts/build_site.py --offline --repersist --output-dir .context/after
#    needs a fresh DIP or profile lookup (match kinds, abgeordnetenwatch profiles): an online run into
#    the copy, e.g. `--document-number 21/84`, or `--backfill-incomplete` (see "Try a fetch or a backfill in a
#    scratch directory"). To re-fetch every cached sitting, name each one (about 30 s per sitting without votes,
#    so 2 to 3 hours for 300 sittings; `--no-votes` keeps the votes already cached):
python3 scripts/build_site.py --output-dir .context/after --no-votes \
  $(ls .context/after/data/plenarprotokoll-2*-*.json | sed -E 's#.*plenarprotokoll-([0-9]+)-([0-9]+)\.json#--document-number \1/\2#')

# 3. Compare, old first
python3 scripts/compare_store_values.py .context/baseline .context/after                 # the fixed cohort (default)
python3 scripts/compare_store_values.py .context/baseline .context/after --cohort all    # whole-store coverage
```

Both arguments are output directories (the store plus the generated pages). The script only reads, and exits 0 once it compared, 2 for a directory that is not an output directory. It prints old, new and the delta for the row counts, `parties` (mps rows, MdB, Reden naming each name; a name that appears or disappears is listed), the Mehrheitsvotum distribution, votes and their newest date, each vote's persisted outcome and Abweichler figures (`votes.application_result`, `votes.abweichler_count`, `vote_members.abweichung`: their distribution, then every vote whose figures moved, old and new, with the members whose Abweichung changed, the member rows found in one store only, and the ids of the votes only one store holds; a member row with no `mps` row counts under its `mp_id`), the vote groups (for every vote both stores hold, each group whose `vote_fractions` Ja, Nein, Enthaltung, nicht abgegeben or total count moved, and each member whose counted group `vote_members.party_id` or listed group `listed_party_id` moved, old and new), the characters of all Reden (with the largest per-protocol moves and the characters no speaker could be found for), the Beiträge per kind (`contributions`), the withheld units per reason, how many withheld units and turns nested in them would be a Rede, the withheld units and nested turns added, released or changed (reason, `would_be`, words, speaker, Fraktion; at most 40 of each are listed), the erased Beiträge added, released or changed (kind, words), the Redeanteil per Zusammenschluss and Sprechrolle, the Reden that fall back to the speaker's party, the Zusammenführung (records, merges per provenance, name buckets left split), the `r3-abweichler` recipe (run on the distribution copy the export's `datenstand.json` names; a copy that is missing, damaged or exported from another state of the store reads `unavailable`), the generated pages, and the stored facts: publishable weeks and months, every period that stopped being complete with its reason, and every changed winner with the identity of the winning speech or vote.

- **Fixed cohort** (default) compares what is parsed from a protocol on the protocols both stores hold, so a sitting an online run acquired does not blur a value fix. **`--cohort all`** shows what a rebuild added or lost. Row counts, parties, pages and facts are always whole-store, and say so in their heading.
- A quantity with no evidence in a store (an older schema without the column, an Abweichler count that no compared vote has, a page directory that was not built, no MdB roster) prints `unavailable`, never 0. A one-sided quantity shows the other side's figures against `unavailable`.
- Quote the output in the commit that changes the value, with one or two examples a reader can check at the source: the protocol, the Rede id or vote id, the page. Say which part the change fixes and which it only measures.

Tests for the script are in `tests/test_compare_store_values.py`; `scripts/compare_store_values.py --help` lists the options.

Hard reset, when the cache itself is suspect:

```bash
scripts/preview_site.sh stop
rm -rf .context/site
scripts/preview_site.sh update --limit 5 --detail-limit 2
```

## 5. Public presentation and operator controls

Every ordinary build publishes the same public destinations and source-backed sections. Missing optional data is explained contextually as not requested, complete with no match, partial, or unavailable. `sources.html#datenstand` shows aggregate state and acquisition time. Old `open-parlament-features` browser data is inert.

In sitting dossiers, names in roll-call member lists link to the matching Personenseite when the identity is unambiguous. Otherwise the row keeps its Bundestag profile link, or shows a plain name when no profile is available.

AI summaries are visible when a usable, structurally validated summary exists. The exact label is `KI-generiert · nicht redaktionell geprüft`. Visitors can expand or collapse all summaries with one control; that single preference uses `open-parlament-ai-summaries-v1`. Structural citation validation proves that cited targets resolve, not that every claim is factually supported or balanced.

Operators control only optional acquisition work. List those controls and their effective provenance without network or build work with:

```bash
python3 scripts/build_site.py --list-capabilities
python3 scripts/build_site.py --explain-config
```

| Enrichment | Network work |
|---|---|
| `votes` | Refresh roll-call totals, fraction results, individual votes, the Angenommen/Abgelehnt outcome, the XLSX Namensliste link, and the associated Bundestag report link where available. **On by default** for every online update. |
| `aw-profiles` | Resolve public abgeordnetenwatch.de profile links |
| `mp-roster` | Refresh the complete MdB roster from DIP. Use it on every update that adds sittings: without it, an MdB whom the last refresh did not list is stored as a speaker without the MdB flag, and the store gate fails (`fresh_build_lists_the_input_roster`). It is fetched before the Vorgänge. When DIP does not give it, or then does not answer for the Vorgänge or Drucksache numbers of the sittings, the build stops and the store stays as it was; when only the states of Vorgänge are missing, the build goes on |
| `mdb-stammdaten` | Refresh the Bundestag's MdB-Stammdaten zip, the source of the seat tables (`mdb_zugehoerigkeiten`, `party_seats`), of year of birth, gender and profession (`mdb_angaben`) and of how each Mandat was won (`mdb_mandate`), with a conditional GET. A file replaces the cache only after it passes every check of a rebuild and only when its Stand is no older than the cached one; a failed fetch or an older file keeps the previous file and warns. The download follows a redirect only to `https://www.bundestag.de/`, stops reading a body of declared length after 5 minutes (a chunked body or a slow header phase is not yet cut off), and is refused above 32 MiB; a cached or hand-placed zip above 32 MiB is refused unread. The cache lives in the store's private directory (`.OUTPUT.private/mdb-stammdaten.zip`), never in the published tree. Every version a refresh or the daily update (`update_store.py run`) downloads, or a refresh reads from the cache, stays there under its Stand and hash (`stammdaten-versions/`), also one the checks refuse, because the Bundestag serves only the newest file and its committee seats cover only the current Wahlperiode. While the cached version cannot be kept there, nothing is fetched and the cached file stays; a download that cannot be kept there is named in a warning. The [data notice](LICENSE-DATA.md) covers the processed records. Every rebuild, `--offline --repersist` included, derives these tables from that cache; without one they are empty and the build says so, and a rebuild over a store built with a file refuses unless `--without-stammdaten` is given. A plain `--offline` render refuses when the cached file is not the one the store was built with (its sha256 against `mdb_stammdaten_stand`); `--offline --repersist` rebuilds the store from it. |

On `puls.html` the week radar ([docs/designs/puls-wochenradar.md](docs/designs/puls-wochenradar.md)) gates three blocks this way: the "namentlich abgestimmt" badge on a radar row and the "Namentliche Abstimmungen" card in the Wochenvergleich band (`votes`), and the KI-Zusammenfassung with its receipts under a radar row (`summaries`). All of them render into every build and are hidden by the visitor's setting, so the page reads correctly either way.

The ordinary offline preview needs no feature arguments:

```bash
scripts/preview_site.sh
```

An online update acquires roll-call votes by default: a sitting fetched without them is recorded as `not_requested`, and the newest votes never reach the store. Use `--enrich` for the enrichments that are not on by default. It is repeatable and accepts `votes`, `aw-profiles`, `mp-roster`, `mdb-stammdaten`, or `all`. `all` expands to every enrichment in the table, `mdb-stammdaten` included, so it also downloads the Stammdaten zip and may replace the cached file (only after it passes the seat checks, and only when its Stand is no older than the cached one):

```bash
scripts/preview_site.sh update --enrich aw-profiles
scripts/preview_site.sh update --enrich all --summary-mode auto
scripts/preview_site.sh update --no-votes     # skip the roll-call scan this time
```

The vote scan reads the Bundestag's roll-call list newest first, at most `--vote-scan-pages` pages (default 30, 200 with `--backfill-incomplete`) per sitting; one build shares the pages between its sittings. A sitting's votes are recorded `complete` only when the scan passed the sitting's date; a list page without entries proves nothing (`source_changed`). When it used every page without passing the date, the sitting is `partial` (or `failed` if no vote was found) with the reason `scan_budget_exhausted`, and the build prints `raise --vote-scan-pages`. A scan's result replaces the cached votes of that sitting; nothing is merged from the cache. A scan that fails for a network or server reason (`source_unavailable`, `source_changed`), or that passes the date without finding any vote, while the cache holds votes for the sitting is treated like any failed dossier refresh: the whole cached dossier stays untouched and the build logs it. Without cached votes the failed scan stands and the sitting's votes are `failed`. A fetched roll-call vote stays attached to its sitting even when it cannot be assigned to one unique agenda item; it appears under “TOP nicht zugeordnet” and does not make the acquisition incomplete. Votes count as verified only when the report also records how the scan ended (`validation_summary.roll_call_scan_end` is `date_passed`); a stamp from an older build has no such evidence and is re-acquired by the backfill.

**Precedence.** Sources speak in this order, later ones winning: the built-in default (`votes`), `features.json`, `features.local.json`, `--features-file`, `OPEN_PARLAMENT_ENRICHMENTS`, then `--enrich` and `--vote-scan-pages N` (N > 0, which selects votes). A config file's `enrich` list replaces the set built up by earlier config layers but never removes the default, so a `features.local.json` that lists only `aw-profiles` still acquires votes. Only a veto switches a default off: `--no-votes` (which beats everything, including `--enrich votes` on the same command line), `--vote-scan-pages 0`, a `-votes` entry in an `enrich` list or in `OPEN_PARLAMENT_ENRICHMENTS`, or the legacy `disable` key. `--explain-config` prints the effective set with the source of each entry and this precedence line.

Without `--summary-mode auto` the default `reuse` carries existing summaries forward and makes no LLM request. Generating summaries needs `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` and may incur provider cost. `--enrich all` deliberately does not imply summary generation.

An update that omits an enrichment reuses already cached votes, profile links, summaries, and roster rows. Only an explicitly requested enrichment refreshes that source.

For durable operator defaults, use the gitignored `features.local.json` next to `features.json`:

```json
{ "enrich": ["aw-profiles", "-votes"] }
```

`OPEN_PARLAMENT_ENRICHMENTS=aw-profiles,-votes` is the environment-variable equivalent. The example adds profile links and vetoes the vote scan; drop `-votes` to keep the default. The old `--features`, `--enable`, `--disable`, `--list-features`, and `OPEN_PARLAMENT_FEATURES` inputs remain accepted with a warning throughout `0.5.x`; they no longer remove published UI and are scheduled for removal in `0.6.0`.

Developer payloads are separate from presentation and enrichment. Use `--include-dev-view` only with a dedicated output directory such as `.context/site-dev`; the builder rejects attempts to mix it into the ordinary public output. A dev-view build also writes `dev/komponenten.html`, which shows every component of the shared render layer (`scripts/render/`) in its states on invented data; every other build deletes an older copy.

## 6. Server settings

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `$CONDUCTOR_PORT` or `8000` | HTTP port |
| `PREVIEW_BIND` | `127.0.0.1` | Bind host; set `0.0.0.0` to expose on the LAN deliberately |
| `OPEN_BROWSER` | `1` | Set `0` to not open a browser on start |
| `OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR` | `.context/site` | Static output directory |
| `OPEN_PARLAMENT_PREVIEW_PID_FILE` | `.context/site-server.pid` | Background server PID |
| `OPEN_PARLAMENT_PREVIEW_LOG_FILE` | `.context/site-server.log` | Server log |

```bash
PORT=9000 OPEN_BROWSER=0 scripts/preview_site.sh
```

`--today`, `SOURCE_DATE_EPOCH`, and `--week` pin the build clock and sitting week for `puls.html` and the homepage's weekly entry. The selected week on the homepage now matches `puls.html`; the weekly page uses the date to label a running week, state the age of an older week ("Letzte Woche mit Dossier: vor 3 Wochen", or past four weeks a "Nicht aktuell" flag after the heading; for a week chosen with `--week` while a newer one has a Dossier, from two weeks on and without that flag, "Ausgewählte Woche: vor N Wochen"), and print the "Auswertung vom" date. Pin them so two builds of the same cache are byte-identical:

| Input | Effect |
|---|---|
| `--today YYYY-MM-DD` | Build date: decides running vs. past week; `puls.html` prints it as "Auswertung vom" |
| `SOURCE_DATE_EPOCH` | Fallback when `--today` is absent: an integer Unix timestamp, read as UTC (a CI build with a pinned epoch shows that UTC date) |
| neither | The current date at build time |
| `--week YYYY-WW` | The ISO sitting week shown by `puls.html` and the homepage; without it, the newest dated week. A week the build cannot hold is refused before any file is written (offline: no cached dossier; online: none of the dossiers this run builds, per `--detail-limit`/`--dossier-document-number`, or keeps: every cached dossier stays) and the message lists the available weeks. Online, if every dossier of that week then fails to build, the build stops after the reports are cached, before the store is rebuilt or any page is written |

```bash
python3 scripts/build_site.py --offline --today 2026-09-15 --week 2026-24
```

Stop the server before changing `PORT`, `PREVIEW_BIND`, or `OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR`. The script only checks whether *a* server is alive, not which port or directory it serves, so changing these while it runs rebuilds the files, leaves the old server in place, and prints the new URL even though nothing is listening there.

## 7. Putting the site online

`scripts/deploy_site.py` uploads the built site to a web server over SSH. The host is Uberspace (decided 2026-12-19); the script uses nothing only Uberspace has, so another host needs only other settings, plus a few lines in the totals job if its log looks different.

```bash
python3 scripts/deploy_site.py
```

```bash
python3 scripts/deploy_site.py --publish
```

Without `--publish` it is a dry run. It checks the site, asks the server what is online, lists what would be new, changed and removed, and changes nothing. With `--publish`:

1. It collects the files on a list of public ones (`PUBLIC` in the script): the pages, `assets/` and the week radar in `feeds/`. Everything else stays on this computer and is named in the output. **`data/` is never uploaded:** the cached reports (`data/plenarprotokoll-*.json`) and the build store hold text that is withheld from publication. Never copy the output directory to a server by hand.
2. It refuses while a page lacks the operator's details (`data-operator-missing`) and names the missing fields. Build the site with `--operator-file` ([docs/project-documentation.md](docs/project-documentation.md), "Operator file").
3. It refuses while a page links to a file that would not be there. A build without a data release has no link into `data/`; its Daten page says that there are no files to download and what a release holds. The check covers links within the site, not links to GitHub.
4. It refuses what `build_site.py --validate-publication` refuses, for example a build made with `--include-dev-view`, a build whose data export failed, or a page that shows a path of this computer. This check takes about two minutes over all sittings. It also refuses when the last build stopped halfway, because old and new pages then lie side by side: a finished build writes `data/build-finished` last, and no page may be newer than that file.
5. It uploads into a new folder beside the web folder (`<web folder>-versions/`). Only files whose content changed are sent; the others are shared with the version online, so a second version takes little space.
6. When the new version is complete, the web folder, a symlink, is pointed at it in one step. Visitors see the old version until then (on the very first upload, the site is missing for a moment). If the connection drops before the switch, run it again, and it goes on where it stopped. If it drops after the switch, the new version is online, and a version that should have been deleted stays until the next upload that changes something.
7. It keeps the version before and deletes older ones, then copies the daily totals here (below). If the site is the same as the one online, nothing is uploaded and both versions stay; the totals are copied all the same. If the web folder was not a link to a version, for example after a typing mistake in the command below, it deletes no version in that run.

To go back to the version before, log in to the server and point the link at it (`ls` the `-versions` folder for the name; `html` is the name of the web folder):

```bash
cd /var/www/virtual/NAME && ln -sfn html-versions/20261220T090000Z html
```

**Download links.** They point to the files of a data release on GitHub. Build the site from that release's `datenstand.json` with its address. The last part of the address is the release's tag, and the build refuses it if the manifest is a local export or belongs to another release. `scripts/publish_release.sh` prints the line with both values filled in:

```bash
python3 scripts/build_site.py --offline --data-manifest release/data-2026.12.20/datenstand.json --data-base-url https://github.com/LucaAlv/open-parlament/releases/download/data-2026.12.20/ --data-releases .context/published-releases
```

The Daten page also names every earlier release and the newest stable one. It reads them from the folder after `--data-releases`, which holds two files of each published release. Fill it before the build; what is there is not fetched again:

```bash
git fetch --tags && for tag in $(gh release list --exclude-drafts --limit 1000 --json tagName --jq '.[].tagName | select(startswith("data-"))'); do [ -d ".context/published-releases/$tag" ] || gh release download "$tag" --pattern changes.json --pattern datenstand.json --dir ".context/published-releases/$tag"; done
```

A release counts as stable once its review in `docs/release-reviews/` has the verdict "stable" and the tag `stable-<version>` exists. The build stops if a release is missing from the folder or a tag has no review.

Leave all three options out, and the pages offer no downloads. The build cannot tell whether the release is online, so publish the release first.

**Settings.** The script reads `deploy.json` in the main checkout (gitignored; `--settings` names another file):

```json
{
  "host": "HOSTNAME.uberspace.de",
  "user": "NAME",
  "web_folder": "/var/www/virtual/NAME/html"
}
```

`HOSTNAME` is the server the account is on, as the datasheet in Uberspace's dashboard names it; `NAME.uber.space` is the web address every account comes with, which here only forwards ("Other names of the site" below). `port` (default 22; Hetzner uses 222) and `job_folder` (default `open-parlament`, in the home folder on the server) are optional. The server must accept your SSH key, and you must have logged in once by hand (`ssh NAME@HOSTNAME.uberspace.de`) so that the Mac knows it; the script never asks for a password. `~/.bashrc` on the server must print nothing for commands, or neither the script nor rsync can work. A plain web folder that is already there is renamed to `<web folder>-before` on the first upload. A link the script did not make is refused. The web folder must not lie inside another public folder, because the version before lies beside it and would be readable there. `job_folder` must lie outside the web folder, which the script checks.

**Daily totals.** The server writes an access log and deletes it after seven days. `scripts/visit_totals.py` turns it into one small file per day. The file holds the views of each page, the addresses that were not found, and how many views came from programs that say they are one, such as search engines, or that name no browser. An address that was not found is kept by name only if it lies in one of the site's folders (such as `votes/`) or names an HTML file beside them, whether or not such a page ever existed, and only the 200 most frequent a day, for readers and for programs each; the others are one number. The file holds no visitor's IP address, no browser name, query or referrer. A kept address stands as it was typed, so it can hold a name or a number someone put in it. Bots that pose as a browser count as readers, so treat the numbers as a rough guide. Every upload puts the script on the server and copies the totals to `.context/site-deploy/totals/`. They are the only lasting record, and between uploads they exist only on the server. On Uberspace, switch the log on once:

```bash
uberspace web log enable caddy-access
```

Then let the server run the job every day. Enter this line after `crontab -e` there.

```
17 3 * * * python3 $HOME/open-parlament/visit_totals.py --logs $HOME/logs/caddy --totals $HOME/open-parlament/totals >> $HOME/open-parlament/totals.log 2>&1
```

Running it more often does no harm, because a day is always counted from the start and never added twice. Keep it daily. The log goes back only seven days, so after a longer pause some days are missing or counted only in part, and the job cannot tell. It needs Python 3.9 or newer with time zone data. `datenschutz.html` describes the log and the totals (`scripts/render/pages/datenschutz.py`); change the text there if the host or the totals change.

Every link from one page of the site to another is relative, so the pages do not depend on the domain.

**Other names of the site.** Every name except `open-parlament.de` leads to the same page there. On Uberspace each name is a link in `/var/www/virtual/NAME/`; those of the other names point to the folder `weiterleitung`, whose `.htaccess` holds `Redirect 301 / https://open-parlament.de/`. The upload script does not touch that folder.

`assets/` ships beside the pages and holds the stylesheet `site.<hash>.css`, the script `site.<hash>.js` and, under `assets/fonts/`, the four WOFF2 fonts with their licence texts (`scripts/render/static.py`). Every build writes them, then deletes the hashed copies and fonts it no longer has. Before that, a build that wrote a Dossier for every Sitzung of the store deletes the other `protocols/plenarprotokoll-<number>-<number>.html` (an excluded Sitzung, for example) and prints their names; their files under `data/` stay. An update that exits 1 because a Sitzung was not acquired does so too; the Dossier of a Sitzung the store holds always stays. A hashed name changes whenever the file's bytes do; the fonts keep stable names. `votes/index.html`, `overview.html`, the pages under `abgeordnete/` and `analysen/`, `bundestag.html`, `impressum.html` and `datenschutz.html` link them, and so does the dev view's `dev/komponenten.html`; every other page still carries its own CSS (`docs/plans/render-layer-and-order.md`).

`feeds/` ships beside the pages as well and is the stable place for machine-readable output of the week radar:

- `feeds/week-radar.json` is written on every build: the newest 12 weeks with a Sitzung (the shown week and the 11 before it), newest first, with the ranked rows, the Redeanteil as `fraktion`/`sprechrolle` counts, and links relative to the site root. `sprechrolle` holds the release's codes (`bundesregierung`, `bundesrat`, `weitere`, as in `speeches.sprechrolle`), for example `{"fraktion": null, "sprechrolle": "bundesregierung", "speech_count": 3}`. A Rede in a Sprechrolle is counted on that side only, so a row need not equal `GROUP BY fraktion, sprechrolle` on the release (the store also tags some role speeches with the speaker's fraktion). An interrupted and resumed Tagesordnungspunkt counts once in `top_count` and is one row per Sitzung with the Reden of all its parts, which are separate `agenda_items` on the release; `top_index` is its first part with a Rede. Schema 2: fields are only added; a rename or removal raises `schema_version`.
- `feeds/week-radar.xml` (RSS 2.0, one item per finished week, GUID like `2026-W43`) needs absolute links, so it is written only when `OPEN_PARLAMENT_SITE_URL` is set to an absolute `https://` URL ending in `/` (for example `https://example.org/puls/`) with no user or password, whitespace or control character. Without it, or with an invalid value, the build writes no feed and deletes an older one, so a stale feed is never deployed.
- `data/sitzungskalender.json` caches the Bundestag's planned Sitzungswochen for the "Nächste Sitzungswoche" line of `puls.html`. An online build refreshes it when it is more than 7 days old, and from October on daily until next year's calendar is listed (one request for the calendar page and one per `.ics` file) and never fails because of it: an error leaves the old cache in place with a warning. `--offline` never fetches. Without the file the line is left out.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `error: DIP_API_KEY is not set.` | Online mode without a key. Put it in `.env.local`. A `DIP_API_KEY=... scripts/preview_site.sh update ...` prefix only works when `.env.local` does not define the key at all — an empty `DIP_API_KEY=` line overwrites it (§2). |
| `error: No cached protocols found in .context/site/data.` | Offline build on an empty cache. Run one online update first (§2). |
| `warning: [documents] N Drucksachen lack a type, date, title or link and … is not there to fill them from` or `warning: [documents] N Drucksachen keep the type, date, title, link or Urheber of the previous store …` | A Drucksache that only the protocol or a roll call names gets these values from the DIP lists staged in `data/dip-bulk/`. The first warning says there are no lists, so the cells stay empty unless the previous store had them (it does not count a Drucksache that lacks only its Urheber, because DIP names none for many papers of the Bundesrat); the second that the lists do not name these Drucksachen, so their old values stay. Run `python3 scripts/prefetch_dip_bulk.py --output-dir .context/site --wahlperiode N --drucksachen` for their Wahlperiode until it stages every month, then `--offline --repersist`. The newest Wahlperiode of the catalog also needs `--overlap-only`; without it the script refuses. A month already staged is not asked again. |
| `warning: [proceedings] N Vorgänge keep the state, title, type, Sachgebiet or abstract of the previous store …` | `data/dip-vorgang-cache.json` is older than the store or lacks these Vorgänge. Nothing is lost. Restore the newest copy of the file; an online update asks DIP only for the Vorgänge without an answer, still open or dealt with since. |
| `warning: [documents] N links between a Vorgang and a Drucksache stay as in the previous store …` | The staged DIP lists do not name these Drucksachen. Run `scripts/prefetch_dip_bulk.py --drucksachen` for their Wahlperiode, then an `--offline --repersist` build. |
| The build warns that weeks or months are incomplete | Their sittings are missing, not fully acquired, or hold withheld units (ADR 0005). The build prints which, and for the first two the command that fixes it: see "Backfill incomplete sittings" in §4b. Withheld units come back only through a parser rule or `scripts/reviewed_units.json`, then `--offline --repersist`. |
| Port already in use | `PORT=9000 scripts/preview_site.sh` |
| Votes or profile links are unavailable | Check `sources.html#datenstand` for whether acquisition was skipped, partial, or failed. Votes are acquired by default, so `not_requested` means `--no-votes`, `--vote-scan-pages 0` or a `-votes` config entry was in effect, or the cached reports predate the recorded state: run an online update without those settings. `partial` or `failed` with `scan_budget_exhausted` means the roll-call scan ran out of pages before reaching the sitting's date: raise `--vote-scan-pages`. Profile links need `--enrich aw-profiles` (§5). |
| `warning:` about roll-call votes | The Bundestag list markup or filterlist id changed. Pass `--roll-call-list-id NEW-ID` or set `BT_ROLL_CALL_LIST_ID`. |
| `warning:` about the Namenslisten page | "0 rows" means the id rotated or the markup drifted — set `BT_NAMENSLISTEN_LIST_ID` (no CLI flag exists for it). "returned N rows (the request limit)" is informational, not fixable by that variable: the page's window is a fixed 200 rows, so an older vote gets no link this build, but keeps one a previous build already found. The outcome badge is unaffected either way. |
| abgeordnetenwatch 429s / timeouts | The resolver keeps 2 s between requests, and an HTTP 429 waits 60 s before each of up to 4 retries. A timeout, a dropped connection or a reply cut short is not retried: it counts as a failure, and after 8 in a row the resolver stops asking for the rest of the run. The update continues either way, and a lookup that got no answer is not cached, so the next update asks again. Omit `--enrich aw-profiles` for debug runs. |
| `ERROR [store replaced]: … was replaced by another process while this build was running …` (from the facts step: `error: … was replaced …`) | Another build or the daily update put a newer store or site in place after this build had begun to read. The build stops instead of writing its older reports over it, or at the end of the render, when its pages are already written and older than the store. Run the same command again. |
| `ERROR [data export]: the pages are written, but the data export failed: …` | The last line of a build whose data export failed; it gives the reason. The build exits 1. Every page is there, but the Daten page offers no data, and the deploy refuses the site. Remove the cause and run the same build again. |
| `another build holds …/.lock (pid N)` | Another build is exporting to the same output directory. The build stops before it writes its pages. Wait for the other one to finish, then run the same command again. |
| `Another writer holds …/open-parlament.sqlite.writer.lock; retry after that rebuild finishes` | Another build or the daily update is writing into this site right now. An online build can meet it at any sitting; what it saved before stays. Wait for the other one to finish, then run the same command again. |
| `error: another build is writing to … (it holds …/build.lock); wait until it ends, then run this again` | One output directory takes one build at a time, from its first page to its last. The refused build wrote nothing. |
| `ERROR [sprechrolle]: N speaker role(s) map to no Sprechrolle: …` | A speaker's `<rolle_lang>` in a cached or fetched protocol is one no rule in `SPRECHROLLE_RULES` maps. The message lists every such role with the protocol and Rede id; the store keeps what it holds of the sitting. Add each role to the rules, see [Sprechrolle rules](#sprechrolle-rules), then re-run. |
| `Missing/stale persisted speech rules` | The store contains missing or old per-protocol rule versions. Facts, export and store-consuming rendering stop before writes; repair with `--fetch-xml` if needed, then `--offline --repersist`. Current report JSON alone does not repair the store. |
| `warning: N of M cached reports are stale and keep their older classifications (… predate the current speech-counting rule …; … were parsed under other entries of scripts/reviewed_units.json …)` | The warning names each cause that applies and the sittings it hits: an older speech-counting rule, other entries of `scripts/reviewed_units.json` than the file holds now (a report with no reviewed digest counts here), older inputs of the vote-link rule, a vote's Drucksache number read wrongly from a misprint, an older rule for cut Protokoll files, missing or older heading paragraphs (`heading_paragraphs`), votes judged by an older rule for the outcome (`vote_outcome_version`), a budget debate without its DIP positions (`docs/plans/budget-debates.md`), a debated reading of a Gesetz, a motion or a report without its DIP position (`docs/plans/spoken-readings.md`), or DIP records matched with the Tagesordnungspunkte by an older rule (`dip_match_version`). Reden counts, Redeanteil and facts may mix rule versions. The last five causes do not change which units count as Reden, although the warning's text says so for every cause. Missing DIP positions, and an older matching rule, can leave the Reden of a debate off the page of its Gesetz and the Tagesordnungspunkt without a Politikfeld or under a wrong one. An older outcome rule can leave a vote with a wrong or missing outcome. Older heading paragraphs can leave a Tagesordnungspunkt without its heading, a vote without its link to one, and a Tagesordnungspunkt under a wrong Politikfeld, so the figures per Politikfeld and the facts can be wrong too. The warning appears on an `--offline` render without `--repersist`; a warned report the store does not hold then stops the render (next row). Re-read cached XML with `--offline --repersist` (§4c); if a report has no cached XML, run `build_site.py --fetch-xml` first. |
| `error: the store and the cached reports cover different sittings …` | Every render reads the store and the cached reports side by side, so both must hold the same sittings (matched on the protocol id, recorded exclusions left out). The message names up to 5 sittings per direction. A cached report the store does not hold (one copied into `data/`, or a report from before the current rule): run `--offline --repersist`; if that refuses a report, follow the Fix it prints, or move a report the store does not hold out of `data/` (a stored one has to stay: the repersist refuses a stored sitting without its report), or keep the sitting out with `--exclude-document-number` in an online run. A stored sitting whose report is gone: restore the report in `data/` (or exclude the sitting with `--exclude-document-number` in an online run), then `--offline --repersist`. A sitting recorded as excluded that the store still holds (a record edited by hand; an online run writes the record only after its rebuild): `--offline --repersist` drops it. `error: … sitting(s) have another date in the store than in their cached report`: the same check, because `--week` is checked against the reports' dates while `index.html` and `puls.html` take their week from the store; `--offline --repersist` takes the report's date in. `error: coverage-exclusions.json was changed since the store was built (…)`: the pages and the export read the store's copy of the exclusion record, so it must match the file; `--offline --repersist` takes the file's record in. An `--offline` render runs the check before it writes any page. While an online update into the same directory is still running, an `--offline` render can see this gap or the next message: the update writes its reports before its staged rebuild replaces the store, and its exclusion record right after. Wait for it to finish, then re-run the render. An online run checks after its staged rebuild, so the reports of the sittings it fetched are already written by then; no page is. |
| `error: an online update saved the reports of N sitting(s) (…) and did not rebuild the store from them …` | The update failed, was killed, or is still running. Until the store is rebuilt, `data/rebuild-pending.txt` names each report it saved, and a plain `--offline` render stops before any page or export is written. Run `--offline --repersist`, which takes the reports into the store and removes the file; the next online update that finishes does so too. With `--database-path`, each store needs its own replay, and the file stays until the store the update was for has had one. If the update is still running, wait for it. |
| `error: N cached report(s) record another fetch than the store …` | Those reports are not the ones the store was built from, and no update marked them (the message above): one was copied into `data/`, or fetched by a version from before the mark. Run `--offline --repersist`, which rebuilds the store from the cached reports. |
| `error: no store at …; the offline render reads it` | An `--offline` render found no SQLite store. If a store was there before, restore it from a backup ([Backup and recovery](docs/stable-ids.md#backup-and-recovery)): a rebuilt store issues its person keys anew, so person keys and page URLs can change. Otherwise build one: `--offline --repersist` builds it from the cached reports without the MdB roster; an online update with `--enrich mp-roster` fetches the roster too. No page is written. |
| `ERROR [cached input]: the cached MdB-Stammdaten file (Stand …) is not the file the store was built with …`, `… a MdB-Stammdaten file is cached …, but the store was built without one …` or `… no MdB-Stammdaten file is cached, but the store was built with one …` | A plain `--offline` render files the votes of the cached reports from the cached MdB-Stammdaten file in the store's private directory (`.OUTPUT.private/mdb-stammdaten.zip`), so it must be the file the store was built with (the sha256 in `mdb_stammdaten_stand`). They differ after an `--enrich mdb-stammdaten` refresh whose rebuild then failed, or in a copy of the output directory made without its private directory. Run `--offline --repersist` to rebuild the store from the cached file (or, with `--without-stammdaten`, without one), or put the store's own file back and re-run. No page is written. |
| `ERROR [repersist]` or `ERROR [persist]: N cached reports have no cached XML in data/xml/ to re-read them from: …` | A store-writing build refuses stale reports (any cause of the `cached reports are stale` warning above, as the message says per cause, except a misread vote number or votes judged by an older outcome rule, which are put right without the XML) when their XML is unavailable, and names them; the store is left untouched. Run `--fetch-xml`, then `--offline --repersist`. A named report whose XML cannot be fetched (no `xml_url`) has to be moved out of `data/`, then its sitting re-fetched with an online update and `--document-number <its number>`, as the printed Fix says. |
| `ERROR [repersist]: … is not the Plenarprotokoll XML of …` | A file in `data/xml/` is not the protocol of its sitting (a maintenance page, another sitting, no agenda items). The store is left untouched. Delete the named file and run `--fetch-xml` again. |
| `ERROR [repersist]: rede reconciliation failed for …` | The XML is a valid protocol, but a `<rede>` in it ends with no status: it stands where the parser does not read, repeats an id, prints an id with a colon (the mark of a part the parser split), sits in an annex whose title no `ANNEX_EXCLUSIONS` rule names, or a Fragestunde marker opens no turn. The store is left untouched. Read the message, then fix the parser or add a named rule; do not delete the file (see `docs/data-methods.md`). An online build marks the sitting as a rejected source instead. |
| `ERROR [repersist]: … of N/M: unknown Fraktion '…'` (online: `protocol source rejected: unknown Fraktion '…'`) | The XML is a valid protocol, but a `<fraktion>` in it names no Zusammenschluss we know. The file is not corrupt and a re-fetch returns the same XML, so do not delete it. Add the spelling to `derive._SPELLINGS` if it names a known Zusammenschluss, and record the source error in `docs/source-errors.md`, as the printed Fix says. |
| Builds feel slow | Narrow with `--document-number`, lower `--detail-limit`, and request only the enrichments you need. |
| `error: --week 2030-01 ist nicht im Archiv` | The requested week has no cached dossier; the message lists the weeks that do (§6). |
| `warning: [puls] N Sitzungen ohne Datum ausgeschlossen (21/82, …)` | The store holds no date for those sittings, so they cannot be placed in a sitting week; the radar renders from the dated ones and the page header notes the count. Re-fetch the named sittings with `update --document-number …`. With no dated sitting at all the page shows only "Die erzeugten Sitzungen tragen kein Datum". |
| Radar shows no rows (`warning: [puls] KW …: keine Reden extrahiert`) | Every agenda item of that week has zero extracted speeches, so there is nothing to rank; the page says so in one note. Usually the XML speeches were not fetched or the extraction was empty — re-run `update --document-number …` for the week's sittings and check the dossier's validation warnings. |

### Sprechrolle rules

A Rede in a Sprechrolle ([CONTEXT.md](CONTEXT.md); `<rolle>` in the protocol XML) counts for one of three sides and for no Fraktion or Gruppe (ADR 0001): `bundesregierung`, `bundesrat` or `weitere`. The side is stored per speech in `speeches.sprechrolle`, derived when persisting and when rendering from the speaker's `<rolle_lang>` by `SPRECHROLLE_RULES` in `scripts/derive.py`: an ordered list of `(pattern that must match the whole role text, side)` where the first match wins.

- A role that names a Land in brackets ("Ministerpräsident (Bayern)", "Staatsminister (Hessen)") is the Bundesrat.
- The Bundeskanzler, Bundesminister, Parlamentarische Staatssekretäre, Staatsminister beim Bund, Beauftragte and Koordinatoren der Bundesregierung are the Bundesregierung.
- The Wehrbeauftragte des Deutschen Bundestages and the Polizeibeauftragte des Bundes are `weitere`.

A role no rule maps stops the persist step (`ERROR [sprechrolle]`), so a new title never lands in a Fraktion's numbers unnoticed. To fix it, add a line to `SPRECHROLLE_RULES` with the side it belongs to, then apply it to the cached reports with `--offline --repersist` (§4c). An online build checks the roles of a sitting before it saves anything of it, so a sitting refused there has no new report to replay: run the online build or the update again instead. `tests/test_sprechrolle.py` lists every role the cached reports contained when it was written; add the new one there as well.

## 9. More documentation

- [docs/project-documentation.md](docs/project-documentation.md) — full command, flag, and environment reference, pipeline internals, SQLite schema.
- [A1 source and scratch validation](docs/plans/a1-validation.md), [A1/A2 coordination contract](docs/plans/a1-a2-contract.md), and [ADR 0002](docs/adr/0002-kurzinterventionen-are-not-reden.md) — source coverage, persistence/replay boundaries, and the Rede/Beitrag counting decision.
- [Politikfelder fetch and replay hardening](docs/plans/politikfelder-hardening.md) — implementation scope and verification record.
- [B4 vote lead and Bundestag report link](docs/plans/b4-vote-lead-and-article.md) — implementation scope; [source validation](docs/research/b4-vote-lead-validation.md) records the acquisition, replay, export, and browser checks.
- [Quoted Antrag context fallback](docs/plans/b4-extractive-antrag.md) — implementation and open acceptance gate; its [research note](docs/research/b4-antrag-extraction.md) records coverage, quotation-fidelity findings, and reproduction details.
- [ADR 0003 legal research note](docs/research/adr-0003-legal-questions-2026-11.md) — research, not legal advice, on the open licence and data-protection questions; [docs/legal/clinic-2026-11/](docs/legal/clinic-2026-11/README.md) holds the German processing record and DPIA assessment for the first release alongside the unsent clinic drafts (ADR 0003, 2026-12-14).
- [Runtime architecture diagram](docs/architecture.html) — generated overview of the build, data, and served-site flow.
- [PRODUCT.md](PRODUCT.md) and [DESIGN.md](DESIGN.md) — product intent and the design system.
- [docs/designs/](docs/designs/) — per-feature design docs from review sessions, e.g. [puls-wochenradar.md](docs/designs/puls-wochenradar.md) for the `puls.html` week radar or [fakt-der-woche.md](docs/designs/fakt-der-woche.md) for the Fakt der Woche pages (no longer built).
- [LICENSE-DATA.md](LICENSE-DATA.md) — the data licence, layered per source, including which SQLite columns are DIP-sourced vs. derived; every export carries it. The code is under [LICENSE](LICENSE) (MIT).
- [docs/data-changelog.md](docs/data-changelog.md) — format of the public per-release data changelog (`CHANGES.md`, `changes.json`) that `scripts/publish_release.sh` writes. [CITATION.cff](CITATION.cff) — citation metadata (author with ORCID, repository; no DOI or version yet).
- [CHANGELOG.md](CHANGELOG.md) — release history. [TODOS.md](TODOS.md) — tracked follow-up work.
- [CONTRIBUTING.md](CONTRIBUTING.md) — development checks and how to report errors; [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — rules for issues and pull requests; [SECURITY.md](SECURITY.md) — how to report a vulnerability or send a data-protection request privately.

## Why is this project mostly in English?

The website is in German, but the code and most of the documentation are in English. The reason is mostly habit: I am German, but I do most of my work in English. When I started using AI more heavily for my projects, I also felt that English gave better results. That was only a feeling and may not have been true, but the habit stuck.

A welcome side effect is that people outside the German-speaking world, for example elsewhere in the EU, can evaluate the project too.
