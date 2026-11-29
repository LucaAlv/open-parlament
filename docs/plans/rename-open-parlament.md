# Plan: rename the project to open-parlament

Review target: this plan (`/gstack-plan-eng-review`, 2026-11-29). Review record below the plan.

TODOS.md, "Rename the project to open-parlament" (roadmap Stage 1, item 4). Decision Q11 (`docs/plans/v1-scope-review.md`; PRODUCT.md: "the product name is open-parlament (lower case)"). Trademark register search by the owner 2026-11-21: no live hit. Also does: the `CITATION.cff` bullet of "A DOI per release and a citation file", item 11 ("CITATION.cff's title „poliwatch“ differs from the CC BY attribution name") and item 11a (b) and (d) of "Release pipeline: deferred /ship review findings".

Counted on main 8bbe8fe (v0.47.0.0). Pre-release (root `CLAUDE.md`): every name changes in place, no alias, no fallback, no migration code.

## Why now

Citations copy whatever the first release says. After the first `--publish`, `docs/release-policy.md` applies and every name a reader sees (DATA.md, the attribution string, the asset name, `scripts/…` paths in the codebook) costs a compatibility note. Today it costs only the work. It is the last code change before the final replay, store gate and CPP-BT rerun.

## What carries an old name (real counts)

`git grep` over tracked files, lines that match (a line with two spellings counts once per spelling):

| Spelling | Lines | Where (largest first) |
|---|---:|---|
| `Bundestag-Puls` / `Bundestag Puls` (brand) | 85 | `scripts/` 42 (40 in `build_dip_pulse_site.py`, `render_dip_pulse_html.py`, `data_dictionary.json`, `facts.py`, `week_radar_feed.py`), `docs/plans` 12, `docs/designs` 10, tests 5, TODOS 3, `docs/bundestag-puls-architecture.*` 4, `LICENSE-DATA.md` 2, README 2, `scripts/features` 2, PRODUCT, ADR 0003, `docs/legal` 1 each |
| `Bundestag Pulse` | 1 | `CONTEXT.md` title |
| `Bundestag-Pulse` | 0 | none |
| `poliwatch` (any case) | 287 | `docs/plans` 122, tests 43 (35 are `publish` URL-parser cases), `docs/pi.md` 35, `tests/fixtures` 34 (synthetic `.ics` UIDs), `docs/designs` 17, `docs/source-errors.md` 12, TODOS 6, `.github` 4, `CITATION.cff` 2, README 2, `CLAUDE.md`, `CONTRIBUTING.md`, `DESIGN.md`, `LICENSE-DATA.md`, PRODUCT, `docs/data-methods.md`, `docs/project-documentation.md`, `docs/audit-remediation-plan.md`, `docs/legal`, `scripts/facts.py` 1 each |
| `bundestag-pulse` (store file, asset, sessionStorage keys, User-Agent) | 189 | tests 83, `docs/plans` 33, `scripts/` 31, `docs/designs` 12, README 9, `docs/project-documentation.md` 6, TODOS 5, others ≤ 3 |
| `BUNDESTAG_PULSE_*` (8 env vars) | 131 | tests 47, `scripts/` 23, `docs/plans` 18, `docs/project-documentation.md` 15, CHANGELOG 10, TODOS 7, `docs/designs` 6, README 3, ADR 0003, audit plan |
| `dip_pulse` (5 modules, 4 test files) | 1,632 | tests 608, `docs/plans` 551, TODOS 108, `scripts/` 98, `docs/project-documentation.md` 70, `docs/designs` 67, README 42, `.gstack/pregate.json` 14, `scripts/data_dictionary.json` 27 of the scripts lines, CI 4, `LICENSE-DATA.md` 1, `SECURITY.md` 1, … |
| `dip-pulse` (`.context/dip-pulse-site`, `-demo`) | 160 | `docs/plans` 77, README 22, `docs/project-documentation.md` 17, `scripts/` 15, TODOS 9, tests 7 (3 hard-code `/Users/luca/Projects/poliwatch/.context/dip-pulse-site/data/xml`) |
| `DIP_PULSE_*` (preview script env) | 19 | `docs/project-documentation.md` 7, `scripts/preview_dip_pulse_site.sh` 6, README 5 |

Grouped by PR (below): the file and identifier renames touch 2,098 lines, 1,155 of them in 123 live files; the wording touches 375 lines, 159 of them in 43 live files. The rest is in historical records (next section). `CONTEXT.md` has one hit (its title); `SECURITY.md` one (the publish script path); `docs/data-methods.md` one (the citation paragraph); the issue forms four (`config.yml` 1, `datenfehler.yml` 1, `seitenfehler.yml` 2, all repository URLs).

Not a brand: `puls.html`, „Wochenübersicht“ and „Aktueller Puls“ name the weekly page, which "Apply the v1 surface list" reworks. They stay.

### Historical records stay as written

A record names a file or the project as it was, like a git log. These keep every old name: `CHANGELOG.md` entries, `docs/plans/` (except this file), `docs/designs/`, `docs/research/`, `docs/release-reviews/`, `docs/audit-remediation-plan.md`, `docs/legal/clinic-2026-11/` (sent 2026-11-28, owner question 2). `docs/pi.md` is not historical: it is the Pi's runbook (review D8, below). An agent that greps an old module name lands here and finds the mapping table below.

Live documents change: README, `CONTEXT.md`, PRODUCT.md, DESIGN.md, `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`, `LICENSE-DATA.md`, `CITATION.cff`, `docs/project-documentation.md`, `docs/data-methods.md`, `docs/source-errors.md` („Effect on poliwatch“ → „Effect on open-parlament“, it is cited from DATA.md), `docs/stable-ids.md`, `docs/release-policy.md`, `docs/release-review.md`, `docs/data-changelog.md`, `docs/agents/*`, ADRs (paths and env names in place; ADR 0003's quoted attribution string gets an „Amended“ line, as that ADR does for every change), `.github/`, `.gstack/pregate.json`, TODOS.md (paths in open items by `sed`; prose that records history stays), and `docs/pi.md` (script names and env vars in PR A; the hostname `poliwatch`, `/home/luca/apps/poliwatch`, `/srv/poliwatch/site` and `poliwatch-update.service` name the machine and stay).

## The new names

| Old | New | Why this shape |
|---|---|---|
| Bundestag-Puls, poliwatch, Bundestag Pulse (prose, titles, attribution) | `open-parlament` | Decided, lower case also at sentence start and in `<title>` |
| `scripts/build_dip_pulse_site.py` | `scripts/build_site.py` | Brand-free: the next name change never touches a module. `dip` was the source, not the scope (XML, bundestag.de and abgeordnetenwatch feed it too) |
| `scripts/persist_dip_pulse_store.py` | `scripts/persist_store.py` | same |
| `scripts/render_dip_pulse_html.py` | `scripts/render_html.py` | same; no clash with the planned `scripts/render/` package |
| `scripts/publish_dip_pulse_data.py` / `.sh` | `scripts/publish_release.py` / `.sh` | It builds and publishes a release directory |
| `scripts/preview_dip_pulse_site.sh` | `scripts/preview_site.sh` | |
| `tests/test_{build_dip_pulse_site,persist_dip_pulse_store,render_dip_pulse_html,publish_dip_pulse_data}.py` | `tests/test_{build_site,persist_store,render_html,publish_release}.py` | follow their module |
| `docs/bundestag-puls-architecture.{html,json}` | `docs/architecture.{html,json}` | |
| `data/bundestag-pulse.sqlite` (build store, the site's download link) | `data/open-parlament.sqlite` | A file a reader downloads names its project |
| `bundestag-pulse-<tag>.sqlite.gz` (export and release asset) | `open-parlament-<tag>.sqlite.gz` | same |
| `.context/dip-pulse-site`, `-site-dev`, `-demo`, `.context/.dip-pulse-site.private`, `.context/dip-pulse{,-demo}-server.{pid,log}` | `.context/site`, `site-dev`, `demo`, `.context/.site.private`, `.context/{site,demo}-server.{pid,log}` | Operator-only; the private directory follows the output directory's name (`person_registry.private_dir`) |
| `BUNDESTAG_PULSE_{DATA_BASE_URL,DATA_ISSUES_URL,DATA_LICENSE,DATA_MANIFEST,ENRICHMENTS,FEATURES,OPERATOR_FILE,SITE_URL}` | `OPEN_PARLAMENT_…` (same suffixes) | Env vars need a namespace |
| `DIP_PULSE_{OUTPUT_DIR,PID_FILE,LOG_FILE}` | `OPEN_PARLAMENT_PREVIEW_…` | one prefix for every variable |
| sessionStorage `bundestag-pulse-theme`, `bundestag-pulse-ai-summaries-v1` | `open-parlament-theme`, `open-parlament-ai-summaries-v1` | Nobody holds a saved choice before launch; the Datenschutz page lists the keys |
| abgeordnetenwatch User-Agent `bundestag-pulse/1.0 (…)` | `open-parlament/1.0 (…)` | |
| `ATTRIBUTION_NAME = "Bundestag-Puls"` and the short string „Namensnennung: Bundestag-Puls, Luca Veh“ | `open-parlament` and „Namensnennung: open-parlament, Adrian Luca Veh“ | Owner answer to question 1 (2026-11-29): the person's name matches `CITATION.cff` and the Zenodo record |
| GitHub `LucaAlv/poliwatch` | `LucaAlv/open-parlament` | owner action, step 0 |

The local checkout folder `~/Projects/poliwatch` keeps its name (owner answer to question 4, 2026-11-29): Claude's memory directory and every worktree path are keyed on it, and nothing in the repository depends on it except three tests that hard-code the reference store's absolute path and skip when it is missing.

## `CITATION.cff`

- `title: "open-parlament"`.
- `authors`: `family-names: "Veh"`, `given-names: "Adrian Luca"`, `orcid: "https://orcid.org/0009-0004-1222-5378"` (the Zenodo creator record, TODOS "A DOI per release"). `orcid` is a person key in CFF 1.2.0, not top-level, so `CFF_1_2_0_KEYS` in the test stays as it is.
- `repository-code: "https://github.com/LucaAlv/open-parlament"`, quoted, no `.git`, no trailing slash (`citation_repository_url` requires `https://`; `github_repository` turns it into the owner/name gh gets).
- `abstract`: drop „The product name is not final; the title will change.“
- Still no `doi`, `version`, `date-released`, `url` (the test keeps asserting their absence; `url` waits for the host).

`CITATION.cff` is a codebook input (`CODEBOOK_INPUT_FILES["citation"]`). TODOS 11a (b): a release's DATA.md names `repository-code` at the export's commit, so every release export is built after PR B merges. The final replay and the first `--publish` come after it anyway.

**Test for 11a (b):** `test_citation_file` asserts the literal `repository-code: "https://github.com/LucaAlv/open-parlament"`. Not a test that reads `git remote get-url origin`: in a contributor's fork origin names the fork, so it would fail for every outside clone. The runtime check exists already: `publish_dip_pulse_data.origin_problem` refuses `--publish` and `--previous-manifest` unless origin names the repository `CITATION.cff` names.

## The GitHub rename (owner action) and the order

0. **Owner, before the build session of PR A starts. Done 2026-11-29** (owner question 3): the repository is `LucaAlv/open-parlament` (`gh repo view` reads it), origin in `~/Projects/poliwatch` is `https://github.com/LucaAlv/open-parlament.git`, and `gstack-slug` still prints `LucaAlv-poliwatch`, so the branch below that leaves the three `~/.gstack/projects/LucaAlv-poliwatch/…` references applies. The steps as planned: GitHub → Settings → General → Repository name `open-parlament`. Then once, in `~/Projects/poliwatch` (worktrees share this config):
   ```bash
   git remote set-url origin https://github.com/LucaAlv/open-parlament.git
   gh repo view --json nameWithOwner
   ```
   What it changes:
   - GitHub redirects the old web, API and git URLs, so open PRs, old links and stale clones keep working. The old name must not be reused for a new repository, or the redirect ends.
   - `origin`'s URL: `set-url` is required, not cosmetic. `origin_problem` compares the owner/name parsed from origin's URL with `CITATION.cff`'s; after PR B, an origin still reading `poliwatch` refuses `--publish`.
   - The publish script's `--repo github.com/<owner>/<name>` comes from `CITATION.cff` at the export's commit (`release_repository`), so after PR B every gh call names `LucaAlv/open-parlament`. Nothing to change in the script.
   - CI (`actions/checkout`) checks out under the new name from the next run.
   - gstack: `gstack-slug` caches the slug per git common dir, so it may keep `LucaAlv-poliwatch`. Run `~/.claude/skills/gstack/bin/gstack-slug`; if it now prints `LucaAlv-open-parlament`, merge the old bucket with `gstack-slug --adopt-legacy --from LucaAlv-poliwatch` (plain `--adopt-legacy` only lists it) and fix the three `~/.gstack/projects/LucaAlv-poliwatch/…` references (DESIGN.md, `scripts/facts.py`, `tests/test_facts.py`) in PR A; if it still prints `LucaAlv-poliwatch`, leave them.
   - Unaffected: secret scanning and push protection (repository settings move with it), Zenodo (upload API with a token, not the GitHub integration), the Cyber Law Clinic letter (names the old URL, which redirects).

   Why first: every later PR, CI run and dry run sees the final name, and PR B's literal `repository-code` is true the moment it merges. Between step 0 and PR B, `CITATION.cff` on main names the old URL, which redirects; no release happens in that window.
1. **PR A** (files and identifiers), started only after `claude/erased-rede-release-cap` has merged (PR LucaAlv/open-parlament#234, v0.47.1.0, open on 2026-11-29; it edits `scripts/publish_dip_pulse_data.py`, which PR A renames), shipped and merged. Then the operator migration below, on the reference store.
2. **PR B** (wording, citation, format), with the replay proof. Shipped and merged.
3. Final replay, store gate and CPP-BT rerun on main (roadmap Stage 1, item 1).
4. The first `--publish`.

**The Raspberry Pi (review D8), whenever it comes back online** (owner answer to question 5, 2026-11-29: the Pi is offline, so nothing is due now). Its service does not pull (`docs/pi.md:28-34` deploys by hand), so merging PR A breaks nothing there. At the first Pi pull after PR A: stop `poliwatch-update.timer`, `git pull`, change `ExecStart` to `scripts/build_site.py` and any renamed variable in `.env.local` to `OPEN_PARLAMENT_*`, `sudo systemctl daemon-reload`, rename `/srv/poliwatch/site/data/bundestag-pulse.sqlite` to `open-parlament.sqlite` before any run of the new code (otherwise it starts an empty store; the private directory `/srv/poliwatch/.site.private` keeps its name because the output directory does), then start the timer again. PR A updates `docs/pi.md:129-131` and `:301` and adds this procedure there.

## PR slicing

Two PRs, in this order. One would be ~1,300 changed lines of which ~1,150 are mechanical; the ~160 lines a reader sees would drown in them.

### PR A: rename files, modules, keys and paths (mechanical)

Every row of the table above except the brand words, the attribution, `CITATION.cff`, the asset name and the User-Agent and sessionStorage keys (those are PR B).

- `git mv` the 6 scripts, 4 test files and 2 architecture docs. One `sed` script, committed in the PR description, does the identifiers (`build_dip_pulse_site` → `build_site`, `persist_dip_pulse_store` → `persist_store`, `render_dip_pulse_html` → `render_html`, `publish_dip_pulse_data` → `publish_release`, `preview_dip_pulse_site` → `preview_site`, `bundestag-puls-architecture` → `architecture`), the store file, the output directories and the env vars, over live files only (the historical list above is excluded by path).
- Imports: scripts and tests import the modules by name (`import build_dip_pulse_site`, also the lazy one in the publish script's `_site()`), and tests patch them by dotted string (`mock.patch("build_dip_pulse_site.…")`). The `sed` covers both; the full suite proves it.
- `.github/workflows/ci.yml`: script names and `/tmp/bundestag-puls-demo*` → `/tmp/open-parlament-demo*`.
- `.gstack/pregate.json`: keys and test lists.
- `scripts/data_dictionary.json` names `scripts/persist_dip_pulse_store.py` 27 times in column definitions, and `LICENSE-DATA.md` names `scripts/build_dip_pulse_site.py` once. Both are codebook inputs, so DATA.md changes: **`EXPORT_FORMAT` +1** (30 → 31 on 8bbe8fe; read the number on main when the build starts, a parallel ship may take 31) („the codebook names the renamed modules; the build store is `data/open-parlament.sqlite`“), listed in `docs/project-documentation.md` with v29 and v30.
- The 3 tests with an absolute store path: `.context/site/data/xml`.
- One store path (review D5): `scripts/sqlite_open.py` gets `STORE_RELATIVE = Path("data") / "open-parlament.sqlite"`; it replaces the literal in `compare_store_values.py:60`, `validate_store_gate.py:106`, `:278` and the glob at `:796`, `vote_link_review.py:93`, `measure_aw_match_share.py:66`, `build_demo_site.py:121` (one new import, permitted: `sqlite_open` is the lowest layer), `build_dip_pulse_site.py:15548` (the `--database-path` default) and `facts.DEFAULT_STORE` (output dir / constant). The published `database_href` defaults (`build_dip_pulse_site.py:7925`, `:11856`) derive from it with `.as_posix()`. The Daten page download recipe (`:6487-6494`) names the release asset and stays with PR B. Tests keep literal fixture paths.
- Hygiene test (written first, red on main): no live tracked file holds `dip_pulse`, `dip-pulse`, `DIP_PULSE`, `BUNDESTAG_PULSE`, `bundestag-puls-architecture` or the store name `bundestag-pulse.sqlite` (the pattern must not catch `bundestag-pulse-<tag>.sqlite.gz`, `bundestag-pulse-theme`, `bundestag-pulse-ai-summaries-v1` or the User-Agent, which PR B renames); historical paths and the test itself are allowlisted by path prefix. PR B widens it to every `bundestag-pulse` (review decision D2).

**Proof (no figure can move; check the plumbing):** full suite; the demo build (`build_demo_site.py`) before and after into two directories, `diff -r`: only the database link, the script names in page text and the build time/generation id differ; `validate_store_gate.py` on a migrated clone of the reference store (proves the gate finds the renamed store file).

**Operator migration after PR A merges** (the reference store, once; the clones used for proofs do the same):
```bash
cd ~/Projects/poliwatch
# a preview server started before the rename keeps the old PID file, which preview_site.sh no longer reads
[ -f .context/dip-pulse-server.pid ] && kill "$(cat .context/dip-pulse-server.pid)" 2>/dev/null; rm -f .context/dip-pulse-server.pid
( set -e
  for p in .context/site .context/.site.private; do
    if [ -e "$p" ]; then echo "refused: $p exists (a build ran with the new default?); move it aside first, nothing was moved" >&2; exit 1; fi
  done
  test -f .context/dip-pulse-site/data/bundestag-pulse.sqlite || { echo "refused: no store at .context/dip-pulse-site/data" >&2; exit 1; }
  mv .context/dip-pulse-site .context/site
  mv .context/.dip-pulse-site.private .context/.site.private
  mv .context/site/data/bundestag-pulse.sqlite .context/site/data/open-parlament.sqlite
  test -f .context/site/data/open-parlament.sqlite && echo "migrated" )
```
Guarded (review D4): plain `mv SRC DIR` moves SRC *into* an existing DIR, and `.context/site` exists as soon as anyone runs a build with the new default output directory before migrating. The subshell keeps a refusal from closing the shell it was pasted into. Without the store file, a build pointed at `.context/site` starts an empty store and rebuilds the person registry fresh, which is what "The carried-forward registry diverges from a fresh build" warned against. Nothing downstream catches a misplaced store: the PR B proof copies `.context/site` for both baseline and candidate, so both would start from the same wrong store. The guard is the check. No repository code (no migration code, pre-release). The memory files that name `.context/dip-pulse-site` are updated in the same step.

### PR B: name the project open-parlament

- `ATTRIBUTION_NAME`, every `<title>`, `<h1>`, eyebrow and footer (literals in place, review D6; check the comment at `week_radar_feed.py:42`), the facts card (`facts.py`), `week_radar_feed.CHANNEL_TITLE`, `features/__init__.py` and `loader.py` docstrings, `build_demo_site.py`, `publication_state.py`, `preview_site.sh`'s message, the two sentences on the votes page that say „Bundestag-Puls zeigt/nennt …“, the Quellen subtitle, the „Feste öffentliche Ansicht“ page text.
- DATA.md: „Bundestag-Puls (Arbeitstitel; der Produktname ist nicht festgelegt), Release …“ → „open-parlament, Release …“.
- `scripts/data_dictionary.json`: the four licence-layer texts „CC BY 4.0 (Bundestag-Puls, Luca Veh)“ → „CC BY 4.0 (open-parlament, Adrian Luca Veh)“ (owner question 1).
- `LICENSE-DATA.md`: „data of Bundestag-Puls (working title)“ → „data of open-parlament“; the short string's attribution „Namensnennung: Bundestag-Puls, Luca Veh“ → „Namensnennung: open-parlament, Adrian Luca Veh“ (owner question 1).
- The Quellen page's licence line (`build_dip_pulse_site.py:13207`, Namensnennung „{ATTRIBUTION_NAME}, Luca Veh“): the person becomes „Adrian Luca Veh“. `default_license_text` reads the short string from this file, so the manifest's `license` and the export's `datenstand.license` follow.
- `CITATION.cff` as above.
- Export asset `open-parlament-<tag>.sqlite.gz` and the Daten page's Python recipe (`urlretrieve(url, "open-parlament.sqlite.gz")` …). **`EXPORT_FORMAT` +1** (31 → 32 if PR A took 31) („the dataset is named open-parlament: the SQLite asset name, the licence string, the codebook's title line and licence layers“).
- sessionStorage keys (scripts, the Datenschutz list, DESIGN.md), the User-Agent.
- `docs/data-methods.md` citation paragraph, rewritten (11a (d)): the dataset is open-parlament; `CITATION.cff` names author, ORCID and repository; a release's DATA.md names its tag and the repository its release is published in; a local export names neither; a DOI per release comes with the Zenodo upload and does not exist yet. Drop „führt nur den Arbeitstitel „poliwatch““.
- 11a (d), the rest: `docs/project-documentation.md` describes `codebook_inputs` as three files (there are five: add `scripts/reviewed_vote_links.json` and `CITATION.cff`) and says gh „may publish to another repository than origin“ (now every gh call carries `--repo` from `CITATION.cff` and origin must name it); `tests/test_repo_hygiene.py` says „three authored codebook inputs“. The „export format currently `21`“ claim is already fixed (it reads `30`).
- README (title, intro, clone URL `https://github.com/LucaAlv/open-parlament.git` and `cd open-parlament`), `CONTEXT.md` title, PRODUCT.md (the „still appears … until the name is applied“ sentence becomes past), `CLAUDE.md` („GitHub Issues (LucaAlv/open-parlament)“), `CONTRIBUTING.md` and the issue forms (repository URLs), `docs/source-errors.md`, ADR 0003 (an „Amended“ line naming the new attribution „open-parlament, Adrian Luca Veh“, owner answer of 2026-11-29, plus the quoted short string at `:55`), synthetic `.ics` fixture UIDs (`@open-parlament.test`), the publish test's URL-parser cases (`LucaAlv/open-parlament`; the cases test parsing, the name only has to be consistent).
- TODOS.md: strike the rename item, item 11's title-vs-attribution clause, 11a (b) and (d), and the `CITATION.cff` bullet of "A DOI per release"; PRODUCT.md and the roadmap item 4.
- Hygiene test widened to `(?i)poliwatch|bundestag[- ]?pulse?\b` and every `bundestag-pulse` (`puls.html` does not match). Allowlist (review D10), by path unless said otherwise:
  - the historical records listed above, `CHANGELOG.md`, and the test file itself;
  - `TODOS.md` (history prose such as quoted old messages; its open items' paths are renamed by PR A's `sed`);
  - `docs/adr/0003-licences-and-impressum.md` (its „Amended“ line quotes the old attribution name);
  - `docs/pi.md` for `poliwatch` only (hostname `poliwatch`/`poliwatch.local`, `/home/luca/apps/poliwatch`, `/srv/poliwatch`, `/etc/nginx/sites-available/poliwatch`, `poliwatch-update.*`, review D8);
  - anywhere, the two literal prefixes `/Users/luca/Projects/poliwatch/` (three tests) and `~/.gstack/projects/LucaAlv-poliwatch/` (DESIGN.md, `scripts/facts.py`, `tests/test_facts.py`, while the gstack slug stays). Bare `poliwatch` outside these is a failure.

**Tests first (red on main):** `test_citation_file` (title, `given-names`, `orcid`, literal `repository-code`, no „not final“); `test_daten_export` (codebook line „open-parlament, Release v-test“, no „Arbeitstitel“; asset `open-parlament-v-test.sqlite.gz`); one consistency test: the attribution „open-parlament, Adrian Luca Veh“ is the same in `LICENSE-DATA.md`'s short string, each `data_dictionary.json` licence-layer text and the Quellen page's licence line, with `ATTRIBUTION_NAME` as its project part, so they cannot drift again (item 11 was exactly that drift); `test_global_header` eyebrow; `test_week_radar_feed` channel title. `test_demo_site.py:177` already ties the storage keys to the Datenschutz list; it must stay green.

## Proof that no figure moves (PR B's ship, covers A and B)

Stored tables cannot move by design: no brand string is in any `CREATE` statement or stored row (grep of `persist_store.py` and the store schema), and the person registry is carried forward. The replay proves it:

```bash
cd ~/Projects/poliwatch
# baseline: the last main commit without the rename, BASE (review D9): the first parent of PR A's merge
# commit on main (8bbe8fe only if nothing merged before PR A). Record its full hash in PR A's
# description and carry it into PR B's.
BASE=<full hash>
git worktree add .context/wt-base "$BASE"
cp -cR .context/site .context/rn-base && cp -cR .context/.site.private .context/.rn-base.private
mv .context/rn-base/data/open-parlament.sqlite .context/rn-base/data/bundestag-pulse.sqlite
(cd .context/wt-base && python3.13 scripts/build_dip_pulse_site.py --offline --repersist --output-dir ../rn-base)
mv .context/rn-base/data/bundestag-pulse.sqlite .context/rn-base/data/open-parlament.sqlite
# candidate: PR B's head, copied from the REPLAYED baseline (review D11), the same day
cp -cR .context/rn-base .context/rn-after && cp -cR .context/.rn-base.private .context/.rn-after.private
shasum -a 256 .context/rn-after/data/open-parlament.sqlite > .context/rn-after-store.sha256
python3.13 scripts/build_site.py --offline --repersist --output-dir .context/rn-after
shasum -a 256 -c .context/rn-after-store.sha256   # the candidate replay must keep the store
python3.13 scripts/compare_store_values.py .context/rn-base .context/rn-after --cohort all
```

(If the migration has not happened yet, start from `.context/dip-pulse-site` and do its three `mv`s on the copies.) Why the candidate copies `rn-base` and not `.context/site` (review D11): a rebuilt store gets new `created_at`/`updated_at` values and so a new `source_sha256` in `datenstand`; the replay keeps the old store when nothing but timestamps would change. Copying the replayed baseline lets the candidate keep its store byte for byte, so every export difference is the rename's. Run both replays the same day (the facts step reads today's date). A replaced store (the `shasum -c` line fails) is a finding.

Any main commit in `$BASE..<PR B head>` other than PR A and PR B's own (merged into either PR, or landed between them) is mixed into the comparison: list each in PR B's description and explain every difference it makes in the checks below, or there must be none (review D9). Pass:

1. `compare_store_values --cohort all`: no stored value moved.
2. Export (local tag in both; review D11 lists every allowed difference): the table and recipe CSVs decompress byte-identical, except `datenstand-local.csv.gz`, which may differ only in `export_format` and `license`; `source_sha256` equal; `schema_hash` equal (predicted: `CREATE` statements carry no name; the `datenstand` table is created after the hash); `total_rows`, `tables`, `relationships` equal; `export_format` up by two from BASE's `EXPORT_FORMAT` (30 → 32 if BASE is 8bbe8fe); `codebook_inputs` differ for exactly `LICENSE-DATA.md`, `docs/data-methods.md`, `scripts/data_dictionary.json`, `CITATION.cff`; `license` differs only in the name; the SQLite asset name differs.
3. DATA.md diff: only the title line, the licence-layer texts, the module paths, the citation paragraph, the export format, the revision, the generation and the input and file hashes. Anything else is a finding.
4. Site: `diff -r` of the two output trees outside `data/`: only titles, brand text, attribution, sessionStorage keys, the database link, the build time and generation id. Any other line is a finding.
4b. Published JSON under `data/` (review D3): diff `data/*.json` of the two trees, `plenarprotokoll-*.json`, `abgeordnete.json` and `bills.json` included; leave out the store, `exports/`, `xml/` and the local caches (`dip-*-cache*`, `dip-bulk/`). Build times and generation ids are expected; any other difference is a finding to explain (prior learning page-only-figures-need-report-diff).
5. `validate_store_gate.py` on `rn-after` passes.
6. A dry run of `scripts/publish_release.sh --initial` on a `--data-tag` export of `rn-after` built at PR B's head commit: DATA.md names `https://github.com/LucaAlv/open-parlament` and the printed gh command carries `--repo github.com/LucaAlv/open-parlament`. Shows step 0 and PR B agree.

Record the old/new values of 2 (schema hash, format, licence string) in PR B's description.

## Rejected

- Keeping the module names. They are in DATA.md through the data dictionary (27 lines), so they are citation-visible; after the release a rename costs a format note and a compatibility line, today nothing.
- Naming modules after the brand (`build_open_parlament_site.py`). A third rename would touch them again.
- One PR. See slicing.
- A shim or a fallback that finds `bundestag-pulse.sqlite` when `open-parlament.sqlite` is missing. Pre-release rule; one store to move, and the replay catches a mistake.
- A test that compares `repository-code` with `git remote get-url origin`. Fails in every fork; `origin_problem` already checks at publish time.
- Rewriting historical records. They describe what was.

## Owner questions

1. ~~**The person in the attribution string**~~ **Answered by the owner (2026-11-29): „Adrian Luca Veh“.** The short string becomes „Namensnennung: open-parlament, Adrian Luca Veh“, matching `CITATION.cff` and Zenodo; applied above (the name table, PR B, ADR 0003). The answer covers the attribution only: the MIT copyright line in `LICENSE` and the operator named in ADR 0003 (`:80`) are not attribution strings and are not part of this plan.
2. ~~**The clinic letter**~~ **Answered: sent on 2026-11-28**, so `docs/legal/clinic-2026-11/` stays as written, a historical record.
3. ~~**Step 0**~~ **Answered by the owner (2026-11-29): yes, and done the same day**: the repository is `LucaAlv/open-parlament`, origin is set, the gstack slug stays `LucaAlv-poliwatch`.
4. ~~**The local folder**~~ **Answered by the owner (2026-11-29): keep `~/Projects/poliwatch`.** The hygiene test's `/Users/luca/Projects/poliwatch/` allowance (D10) stays.
5. ~~**The Raspberry Pi**~~ **Answered by the owner (2026-11-29): the Pi is offline**; it does not run `poliwatch-update.timer`, so no Pi migration happens now. PR A still updates `docs/pi.md` with the procedure, for whenever the Pi comes back. Hostname, paths and service name stay.

All five owner questions are answered.

---

# Eng review record (`/gstack-plan-eng-review`, 2026-11-29)

Target: this plan, `docs/plans/rename-open-parlament.md` (the report file is the plan itself). Evidence: main 8bbe8fe, the reference store `.context/dip-pulse-site` (read-only), `git grep`.

## Scope record

feature answers: D1 keep the module/file renames (adjudicator, auto-decided: the pre-release rule counts a rename as work only, and the old paths reach DATA.md through `scripts/data_dictionary.json`); structure: D2 A, original arrangement (two PRs; adjudicator); accepted scope: the plan as written, with the PR A hygiene pattern narrowed to what PR A renames (D2 adjudicator note, applied above); pending remedies: R1 to R5 below.

Scope Challenge result: scope accepted as-is.

## Scope Challenge findings

1. [CRITICAL] (confidence: 9/10) main checkout `/Users/luca/Projects/poliwatch` is on `claude/erased-rede-release-cap` with uncommitted edits to `scripts/publish_dip_pulse_data.py`, `docs/data-changelog.md`, ADR 0007, `tests/test_erase.py` (`git status`, 2026-11-29). PR A renames that script; a parallel ship may also take export format 31 and the next version. Correction, no behaviour change: the order now says PR A starts after that work merges, and both format bumps read the current number at build time. Applied.
2. [CRITICAL] (confidence: 9/10) plan "PR A" hygiene bullet banned every `bundestag-pulse`, while PR A leaves `bundestag-pulse-theme`, `-ai-summaries-v1`, the User-Agent and the asset name to PR B: PR A's own test would fail. Found by the D2 adjudicator. Applied under D2: PR A bans the store name only, PR B widens.
3. [INFORMATIONAL] (confidence: 9/10) surface-check: `gstack-slug --help` prints "`--adopt-legacy` list the old bucket's files" and "`--adopt-legacy --from S` merge bucket S into this project's". The plan said plain `--adopt-legacy` adopts. Corrected.
4. [INFORMATIONAL] (confidence: 8/10) The D1 adjudicator notes `docs/release-policy.md` asks a `schema_changes` note for format, schema or key changes, not a format bump for a module-path rename. The plan bumps anyway because `docs/project-documentation.md:478` says the format "is bumped whenever that CSV layout, transformation or provenance changes, including authored metadata", and `scripts/data_dictionary.json` is authored metadata. Kept; no change.

## Reality rows

Premise table (unverified=1):

| premise | claim | receipt | verdict |
|---|---|---|---|
| store schema carries no name | no `CREATE` statement mentions puls/poliwatch | `sqlite3 -readonly .context/dip-pulse-site/data/bundestag-pulse.sqlite`: 0 of 34 tables | true |
| persist writes no brand string | no brand literal in the store writers | `grep -i 'puls\|poliwatch'` over `persist_dip_pulse_store.py`, `person_registry.py`, `stable_ids.py`: module names only | true |
| schema hash ignores `datenstand` | hash taken before `CREATE TABLE datenstand` | `scripts/build_dip_pulse_site.py:5483-5493` | true |
| codebook names modules | `data_dictionary.json` names `persist_dip_pulse_store` 27 times, `LICENSE-DATA.md` `build_dip_pulse_site.py` once | `grep -c` | true |
| private dir follows output dir | `.OUTPUT.private` beside OUTPUT | `scripts/person_registry.py:44-50` | true |
| origin check compares parsed owner/name | refuses unless origin names CITATION's repository | `scripts/publish_dip_pulse_data.py:388-403` | true |
| GitHub redirects a renamed repository's web, API and git URLs until the old name is reused | GitHub documentation, not probed | — | unverified |

REALITY: premise-table pass 6 of 7 verified, 1 documented-only (GitHub redirect) scripts/build_dip_pulse_site.py:5483
REALITY: already-done pass `git log 8bbe8fe..origin/main` empty; nothing touched the named files since the ask CITATION.cff:2
REALITY: surface-check finding `gstack-slug --adopt-legacy` needs `--from` to merge (Scope finding 3); `compare_store_values --cohort`, build `--offline`/`--repersist`/`--data-tag`, publish `--initial` exist scripts/compare_store_values.py:1124
REALITY: binding-decisions pass Q11 name `open-parlament` lower case (PRODUCT.md:77); pre-release no-shim rule (CLAUDE.md:3); D1, D2 PRODUCT.md:77
REALITY: numbers pass every count re-derived by `git grep` on 8bbe8fe [measured: git grep]; replay duration [estimated, unknown] docs/plans/rename-open-parlament.md:15
REALITY: deferred-asks pass no linked issue; every TODOS ask covered (CITATION given-names/orcid, 11a (b), 11a (d), item 11) TODOS.md:2130
REALITY: pr-count finding two PRs against the default one per wave (no `.gstack/ship-policy.json`); cost one extra ship gate and version, justified in D2; no user-facing reference crosses the split (PR B owns every reader-visible word) docs/plans/rename-open-parlament.md:97

## Section 1: Architecture

Design-twice: no new module, service or boundary; the plan renames existing ones. Second shape not applicable.

Red flags on the chosen shape:
- Flag 8, hand-synced list: the project name lives in `ATTRIBUTION_NAME`, the short string of `LICENSE-DATA.md` and four licence texts in `data_dictionary.json`. The plan already adds a consistency test (TODOS item 11 was this drift). Covered.
- Flag 8, hand-synced list: the store path `Path("data") / "bundestag-pulse.sqlite"` is spelled out in `compare_store_values.py:60`, `validate_store_gate.py:106`, `vote_link_review.py:93`, `measure_aw_match_share.py:66`, `build_demo_site.py:121`, `build_dip_pulse_site.py:15548`, `facts.py:84`. Finding A2 below.

Findings:
- A1 [CRITICAL] (confidence: 9/10) plan "Proof", step 4 diffs the site "outside `data/`". Prior learning applied: page-only-figures-need-report-diff (confidence 9/10, from 2026-11-29): `validation_summary` notices live in `data/plenarprotokoll-*.json` and Dossier pages, which `compare_store_values` does not read; `data/abgeordnete.json` and the other `data/*.json` are published too (prior learning abgeordnete-json-serializes-collect-dicts). A rename that touched a JSON key or a report field would pass all six checks. → R1.
- A2 [INFORMATIONAL] (confidence: 8/10) store path in seven modules (flag above). → R3.
- A3 [CRITICAL] (confidence: 8/10) plan "Operator migration": `mv .context/dip-pulse-site .context/site` nests the old directory inside `.context/site` when that exists, which happens as soon as anyone runs a build with the new default output directory before migrating (an empty fresh store there). The three commands then leave the real store at `.context/site/dip-pulse-site` and the build keeps using the empty one. → R2.

## Section 2: Code quality

- Q1 [INFORMATIONAL] (confidence: 7/10) 25 page titles and headings spell the name as a literal in `build_dip_pulse_site.py` and `render_dip_pulse_html.py` (e.g. `:6448`, `:7485`, `render_dip_pulse_html.py:2468`). A shared `SITE_NAME` constant would make the next rename one line, but no shared page shell exists yet (each page writes its own head; the templates are already f-strings, corrected by the D6 adjudicator), and Stage 2's page shell (`scripts/render/`, `docs/plans/render-layer-and-order.md` step 1) rewrites every title. → R4.
- Q2 [INFORMATIONAL] (confidence: 8/10) the three tests with `/Users/luca/Projects/poliwatch/...` (`tests/test_annex_texts.py:639`, `test_name_speakers.py:397`, `test_presidium_kinds.py:776`) hard-code one machine's path; they skip elsewhere. Predates this change; TODOS candidate, not this PR.

## Section 3: Tests

Framework: `unittest` (`python3.13 -m unittest`, `tests/run_pregate.py`). Prior learning applied: pregate-policy-pinned-to-base (confidence 9/10, from 2026-11-28): `gstack-checks` reads `.gstack/pregate.json` from origin/main, so every file PR A renames is UNMAPPED on its branch; PR A's ship runs the full suite and says so. Added to Implementation Tasks.

```
CODE PATHS                                              USER FLOWS
[+] PR A  renames (no behaviour)                        [+] Operator
  ├── imports / mock.patch strings ── [★★★] full suite    ├── [guarded, D4] migrate store before first build
  ├── store path in 7 modules ─────── [★★ ] gate/compare  ├── [★★ ] replay + compare on migrated clone
  │                                     tests use fixture  └── [★★ ] demo build in CI (ci.yml)
  ├── default output dir .context/site [GAP] no test
  │     (low value: argparse default) → drop
  └── old tokens gone ─────────────── [NEW] hygiene test (narrow)
[+] PR B  wording                                       [+] Reader / citer
  ├── CITATION.cff ─────────────────── [★★ ] test_citation_file, extended  ├── [★★ ] DATA.md title line (test_daten_export)
  ├── ATTRIBUTION_NAME = LICENSE short ─ [NEW] consistency test            ├── [★★ ] asset name open-parlament-<tag>
  │     string = data_dictionary texts                                     ├── [★★ ] page eyebrow (test_global_header)
  ├── export asset name ────────────── [★★ ] test_daten_export             └── [★★★] Datenschutz list = keys pages set (existing)
  ├── sessionStorage keys ──────────── [★★★] test_demo_site.py:177 (keys = Datenschutz list)
  ├── week radar channel title ─────── [★★ ] test_week_radar_feed:235
  └── old tokens gone ─────────────── [NEW] hygiene test (widened)
[+] Figures (replay)                                    COVERAGE: 18/20 planned checks ★★+
  ├── stored tables ───────────────── [★★★] compare_store_values --cohort all
  ├── export CSVs / schema hash ────── [★★ ] proof step 2 (manual)
  └── report JSON + data/*.json ────── [★★ ] proof step 4b (D3)
```

Legend: ★★★ behavior + edge + error | ★★ happy path | ★ smoke | [GAP] no check.

Proposed tests (value cards):
- Hygiene test, `tests/test_repo_hygiene.py`. Value: protects=no live file names the old project; fails_when=a doc, script or test reintroduces an old name or a sed misses a file; why_new=nothing scans names; seam=none; no_claim=prose quality of the new wording.
- Name consistency test, `tests/test_daten_export.py`. Value: protects=attribution name is one value in code, LICENSE-DATA.md and the dictionary; fails_when=one of the three is edited alone (TODOS item 11); why_new=no test ties them; seam=none; no_claim=the name is the right one.
- `test_citation_file` extended. Value: protects=CITATION.cff names open-parlament, the ORCID and the renamed repository; fails_when=a field is dropped or the old URL returns; why_new=extends the existing literal check; seam=none; no_claim=origin equals the URL (origin_problem checks that at publish).
- Datenschutz key test: not needed; `test_datenschutz_names_every_stored_key_and_every_loaded_host` (`tests/test_demo_site.py:177-195`) already requires the sessionStorage keys of every built page to equal `DATENSCHUTZ_STORAGE_KEYS` and fails on any `localStorage` (D7). PR B keeps it green.

Tests made obsolete: none (the renamed test files keep their tests).

## Section 4: Performance

No issues found. The replay (two offline repersists of an 806-sitting clone) is the only slow step; its duration is not measured here [unknown]; run it in the background.

## Decision ledger

### R1: proof covers published `data/*.json` and report JSON
Finding: A1, CRITICAL, 9/10, plan "Proof" step 4, reviewer: native (prior learning page-only-figures-need-report-diff)
Plan baseline: site `diff -r` outside `data/`; `compare_store_values` for stored tables (original proposal)
Runtime evidence: `compare_store_values` reads store tables only (learning, PR #233: 10 sittings moved in report JSON that it missed)
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R1 proof depth | site diff excludes `data/` | add `diff` of `data/*.json` (incl. `plenarprotokoll-*.json`), excluding the store and `exports/`; expected: no difference | keep as planned |
| R2–R5 | pending | pending | pending |
Question D3:
D3 — Should PR B's replay proof also diff the published JSON under data/?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: The proof compares stored tables and the HTML pages, but skips data/, where the site also publishes JSON (each sitting's report with its validation notices, abgeordnete.json, bills.json). A past PR moved notices in 10 sittings that only this JSON showed. A rename should change none of it, and a diff proves that in seconds.
Stakes if we pick wrong: a renamed key or a script-path string inside published JSON ships unseen.
Recommendation: A because it closes a known blind spot for one extra diff command.
Completeness: A=10/10, B=7/10
Pros / cons:
A) Diff data/*.json too (recommended)
  ✅ Catches any change in report JSON and the published JSON files, which the store compare cannot see
  ✅ One more diff command over trees the replay already wrote (human: ~10 min / CC: ~1 min)
  ❌ Report JSON may carry build times; the diff needs those fields filtered
B) Keep the planned proof
  ✅ No extra step, the store compare and page diff already cover most of what a rename can touch
  ❌ Leaves the blind spot the 2026-11-29 learning recorded
Net: one diff command buys coverage of every published file.
Header: JSON diff
Options:
A) Diff data/*.json too (recommended)
Add a diff of data/*.json, plenarprotokoll-*.json included, store and exports/ excluded, to proof step 4; expected no difference beyond build-time fields.
B) Keep the planned proof
Store compare, export checks and page diff outside data/ only.

State: approved
Actual answer: A) Diff data/*.json too, auto-decided by the adjudicator (D3, 2026-11-29): include only published JSON, leave out the store, exports/, XML and local caches; build times and generation ids are expected differences, anything else is a finding to explain.
Accepted scope: proof step 4b added to the plan.
History: none

### R2: guard the operator migration
Finding: A3, CRITICAL, 8/10, plan "Operator migration", reviewer: native
Plan baseline: three bare `mv` commands, "all three or none" (original proposal)
Runtime evidence: POSIX `mv SRC DIR` moves SRC into an existing DIR; `build_dip_pulse_site.py:15540-15548` creates `OUTPUT/data` and the store when missing
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R2 migration commands | 3 bare `mv` | one guarded block: refuse if `.context/site` or `.context/.site.private` exists, `set -e`, then the three `mv`s, then `test -f .context/site/data/open-parlament.sqlite` | keep 3 bare `mv` |
| R1, R3–R5 | pending | pending | pending |
Question D4:
D4 — Guard the store migration commands against an existing .context/site?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: After PR A the build writes to .context/site by default. If anyone builds before moving the old store, an empty .context/site appears, and the planned mv then tucks the real store inside it as .context/site/dip-pulse-site. The next replay would rebuild the person registry from nothing. A guarded block refuses instead of nesting.
Stakes if we pick wrong: the 806-sitting reference store is hidden one level down and the build silently uses an empty one.
Recommendation: A because a five-line guard removes the one silent failure in the migration; no code change in the repository.
Completeness: A=10/10, B=6/10
Pros / cons:
A) Guarded block (recommended)
  ✅ Refuses loudly when .context/site exists instead of nesting the store inside it
  ✅ Ends by checking the store file is where the new code looks (human: ~5 min / CC: ~1 min)
  ❌ A few more lines in the plan and in the PR description to copy
B) Keep three bare mv commands
  ✅ Shortest instructions; correct whenever nobody built in between
  ❌ Silent nesting if a build ran first; only the later replay compare would notice
Net: five lines of shell against a silent misplacement of the reference store.
Header: Migration guard
Options:
A) Guarded block (recommended)
Replace the three mv lines with one block that refuses if .context/site or .context/.site.private exists, runs the moves under set -e and checks the store file afterwards.
B) Keep three bare mv commands
As planned; rely on the replay compare to notice a misplaced store.

State: approved
Actual answer: A) Guarded block, auto-decided by the adjudicator (D4, 2026-11-29): run it in a subshell `( set -e; ... )` and print why it refused; correct the plan's claim that the replay proof would catch a misplaced store (both proof copies start from `.context/site`).
Accepted scope: the guarded block and the corrected sentence in "Operator migration".
History: none

### R3: one constant for the store path
Finding: A2, INFORMATIONAL, 8/10, red flag 8, reviewer: native
Plan baseline: `sed` the literal in seven modules (original proposal)
Runtime evidence: `Path("data") / "bundestag-pulse.sqlite"` at `compare_store_values.py:60`, `validate_store_gate.py:106`, `vote_link_review.py:93`, `measure_aw_match_share.py:66`, `build_demo_site.py:121`, `build_dip_pulse_site.py:15548`, `facts.py:84`; all six helper scripts already import `sqlite_open` (lightweight, standard library only)
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R3 store path | literal in 7 modules | `sqlite_open.STORE_RELATIVE = Path("data") / "open-parlament.sqlite"`, the 7 modules import it (tests keep literal fixture paths) | literal replaced by `sed` in 7 modules |
| R1, R2, R4, R5 | pending | pending | pending |
Question D5:
D5 — Define the store path once (sqlite_open.STORE_RELATIVE) instead of in seven scripts?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: Seven scripts each spell data/bundestag-pulse.sqlite. The rename changes all seven by search-and-replace. One shared constant in sqlite_open.py, which all helper scripts already import, would make the gate, the compare and the build agree by construction, now and at any later rename.
Stakes if we pick wrong: a later edit to one copy makes the store gate or the compare open a missing file and fail, or a new script copies the old spelling.
Recommendation: A because the callers are proven (7 sites, same contract) and the module is already imported everywhere it is needed.
Completeness: A=10/10, B=8/10
Pros / cons:
A) One constant in sqlite_open (recommended)
  ✅ Seven copies become one; a script cannot open a different store name than the build writes
  ✅ No new import edge: every helper already imports sqlite_open (human: ~30 min / CC: ~5 min)
  ❌ Touches seven modules beyond the plain rename; a small behaviour-neutral refactor inside PR A
B) Search-and-replace the seven literals
  ✅ Purely mechanical; PR A stays a rename with nothing else in it
  ❌ The hand-synced list survives; the hygiene test catches the old name, not drift between copies
Net: a few lines of refactor inside a rename PR against keeping seven copies of one path.
Header: Store path
Options:
A) One constant in sqlite_open (recommended)
Add STORE_RELATIVE to scripts/sqlite_open.py and import it in the seven modules; tests keep their literal fixture paths.
B) Search-and-replace the seven literals
Rename the literal in place in all seven modules.

State: approved
Actual answer: A) One constant in sqlite_open, auto-decided by the adjudicator (D5, 2026-11-29). Correction to the brief: `build_demo_site.py` does not import `sqlite_open` yet and gets one new import. Also covers `validate_store_gate.py:278` and `:796`, `facts.DEFAULT_STORE`, the `--database-path` default, and `database_href` via `.as_posix()`; the download recipe stays with PR B.
Accepted scope: the "One store path" bullet in PR A.
History: none

### R4: a shared site-name constant for page titles
Finding: Q1, INFORMATIONAL, 7/10, reviewer: native
Plan baseline: replace the 25 title literals in place (original proposal)
Runtime evidence: literals at e.g. `build_dip_pulse_site.py:6448`, `:7485`, `render_dip_pulse_html.py:2468`; several sit in non-f-string HTML blocks with CSS/JS braces
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R4 page titles | 25 literals | replace literals in place; Stage 2 page shell owns the name | add `SITE_NAME` and convert the 25 sites, f-strings where needed |
| R1–R3, R5 | pending | pending | pending |
Question D6:
D6 — Replace the 25 page-title literals in place, or introduce a SITE_NAME constant now?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: The site name appears as plain text in 25 page titles and headings. A constant would make a future rename one line, but many of these titles sit inside big HTML templates full of CSS and JavaScript braces, where turning them into formatted strings risks breaking a page. Stage 2 rebuilds the page shell anyway and will own the name there.
Stakes if we pick wrong: converting templates now can break a page's CSS or JS; leaving literals means a future rename touches 25 lines again (the hygiene test still catches a miss).
Recommendation: A because Stage 2's shared page shell replaces these titles, so a constant now is work done twice.
Note: options differ in kind, not coverage — no completeness score.
Pros / cons:
A) Replace in place (recommended)
  ✅ Mechanical and safe; no template becomes an f-string, no brace escaping
  ✅ The hygiene test guards against a missed or reintroduced old name
  ❌ The name stays repeated 25 times until Stage 2's page shell lands
B) Add SITE_NAME now
  ✅ One place to change; consistent titles by construction
  ❌ Converting brace-heavy templates risks broken CSS/JS for a structure Stage 2 rewrites (human: ~2h / CC: ~20 min)
Net: safe literal edits now versus a constant that Stage 2 makes redundant.
Header: Title name
Options:
A) Replace in place (recommended)
Change the 25 literals to open-parlament in PR B; Stage 2's page shell takes over the name.
B) Add SITE_NAME now
Introduce one constant and route all 25 titles through it in PR B.

State: approved
Actual answer: A) Replace in place, auto-decided by the adjudicator (D6, 2026-11-29). Correction: all 19 `<!doctype html>` templates in the builder are already f-strings, so brace breakage is not a reason; the reason is that no shared page shell exists yet and Stage 2 step 1 adds one that owns the name. Update the "one place to change on a rename" comment at `week_radar_feed.py:42` if it no longer fits.
Accepted scope: literals replaced in PR B (as planned) plus the comment check.
History: none

### R5: test that the Datenschutz list names every key the pages set
Finding: Section 3 gap, INFORMATIONAL, 7/10, reviewer: native
Plan baseline: rename the keys in scripts, the Datenschutz list (`DATENSCHUTZ_STORAGE_KEYS`, `build_dip_pulse_site.py:12904`) and DESIGN.md (original proposal)
Runtime evidence: keys set in `render_dip_pulse_html.py:906`, `:1132`, `:1165`; listed at `build_dip_pulse_site.py:12905-12906`; tests check each literal separately (`test_features.py:54`, `test_daten_page.py:296`), none ties the two
Comparison grid:
| Choice | Current | A | B |
|---|---|---|---|
| R5 key test | none | test: every `localStorage` key in rendered page scripts appears in `DATENSCHUTZ_STORAGE_KEYS` and vice versa | no new test |
| R1–R4 | pending | pending | pending |
Question D7:
D7 — Add a test that the Datenschutz page lists exactly the browser storage keys the pages set?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: The pages save two choices in the browser (theme, summaries open or closed) under named keys, and the Datenschutz page must name those keys. The rename changes the names in both places by hand. Nothing checks that the two lists agree, so a privacy statement could name a key the site no longer uses, or miss one it does.
Stakes if we pick wrong: the Datenschutz page states the wrong storage key, a false statement on a legal page.
Recommendation: A because it turns a hand-synced pair into a checked one for one small test.
Completeness: A=10/10, B=7/10
Pros / cons:
A) Add the test (recommended)
  ✅ The Datenschutz page cannot drift from the keys the pages actually write
  ✅ Small: scan the rendered scripts for localStorage keys, compare sets (human: ~30 min / CC: ~5 min)
  ❌ One more test that reads rendered HTML, slightly coupled to how the scripts name keys
B) No new test
  ✅ Nothing to build; the rename edits both lists in the same commit
  ❌ Future key changes can leave the legal page wrong without any test failing
Net: one small test against a possible false statement on the Datenschutz page.
Header: Storage keys
Options:
A) Add the test (recommended)
In PR B, a test that the localStorage keys in rendered page scripts equal DATENSCHUTZ_STORAGE_KEYS.
B) No new test
Rename both lists by hand as planned.

State: approved
Actual answer: B) No new test, auto-decided by the adjudicator (D7, 2026-11-29). The finding was wrong: `tests/test_demo_site.py:177-195` already ties the keys of every built page to `DATENSCHUTZ_STORAGE_KEYS` and to the Datenschutz page, and the keys are sessionStorage (`render_dip_pulse_html.py:910`, `:1146`), not localStorage; the plan body was corrected accordingly.
Accepted scope: none (keep the existing test green in PR B; wording corrected to sessionStorage).
History: none

### R6: the Raspberry Pi deployment
Finding: O1, High, 8/10, docs/pi.md:290-303, reviewer: Codex outside voice (gpt-6.1-sol), verified by the native reviewer
Plan baseline: docs/pi.md treated as historical; Pi left as is (owner question 5)
Runtime evidence: docs/pi.md documents a systemd unit poliwatch-update.service running ExecStart=/usr/bin/python3 scripts/build_dip_pulse_site.py from /home/luca/apps/poliwatch after git pull; last edited 2026-09-29 (v0.8.0.0); whether the Pi still runs it is unknown
Comparison grid:
| Choice | Current | A | B | C | D |
|---|---|---|---|---|---|
| R6 | docs/pi.md treated as historical; Pi left as is (owner question 5) | docs/pi.md becomes a live doc (script names, env vars); add a conditional Pi step to the order: if the timer still runs, stop it before PR A merges, then update ExecStart, .env.local vars (OPEN_PARLAMENT_*) and move its store file after; owner question 5 asks whether it still runs | keep current | investigate (bounded, no change) | defer this change only |
| other rows | approved or pending as above | unchanged | unchanged | unchanged | unchanged |
Question D8:
D8 — Treat the Raspberry Pi deployment as live in the rename plan?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: docs/pi.md describes a Pi that pulls the repository and runs scripts/build_dip_pulse_site.py from a systemd timer. PR A deletes that script name and renames the store file and env vars, so if the Pi still runs, its next update fails or starts an empty store. The plan had filed the doc as historical.
Stakes if we pick wrong: if the Pi still runs, its scheduled update breaks the day PR A merges, silently unless someone reads the service log.
Recommendation: A because a conditional step costs a paragraph and covers the case the plan missed; the owner says whether it applies.
Note: options differ in kind, not coverage — no completeness score.
Pros / cons:
A) Apply this change (recommended)
  ✅ Covers the one deployment outside the laptop that runs the renamed script
  ✅ Keeps hostname and paths as they are (owner question 5) while fixing what actually breaks
  ❌ A conditional step the owner must act on if the Pi is live (human: ~20 min on the Pi)
B) Keep this row's current value
  ✅ No edit to the plan; the build session follows the plan as written today
  ❌ A live Pi's timer fails after PR A with a missing script
C) Investigate before choosing
  ✅ Settles the open fact first, within one bounded check, without changing the plan
  ❌ Delays the decision for a check whose outcome the recommendation already covers
D) Defer this proposed change only
  ✅ Leaves the row unresolved for the build session or ship review to settle
  ❌ The build session starts from a plan known to have this gap
Net: a paragraph in the plan against a broken scheduled build on the Pi.
Header: Pi deployment
Options:
A) Apply this change (recommended)
docs/pi.md becomes a live doc (script names, env vars); add a conditional Pi step to the order: if the timer still runs, stop it before PR A merges, then update ExecStart, .env.local vars (OPEN_PARLAMENT_*) and move its store file after; owner question 5 asks whether it still runs
B) Keep this row's current value
The plan stays as written for this row.
C) Investigate before choosing
One bounded check, no plan change; the row stays pending.
D) Defer this proposed change only
Row stays unresolved; nothing else changes.

State: approved
Actual answer: A) Apply this change, auto-decided by the adjudicator (D8, 2026-11-29). Correction to the brief: the service never pulls (`docs/pi.md:28-34` is a manual deploy), so the timer need not stop before the merge; the procedure runs at the next Pi pull and renames the store before any new-code run. The machine names in `docs/pi.md` stay, so PR B's widened hygiene pattern must exempt them (see R8).
Accepted scope: `docs/pi.md` moved to the live list, updated in PR A; the Pi step in the order; owner question 5 reworded.
History: none

### R7: replay baseline is main just before PR A
Finding: O2, Medium, 9/10, plan Proof (git worktree add .context/wt-base 8bbe8fe), reviewer: Codex outside voice (gpt-6.1-sol), verified by the native reviewer
Plan baseline: baseline pinned to 8bbe8fe
Runtime evidence: the plan's order requires claude/erased-rede-release-cap to merge before PR A; any commit between 8bbe8fe and PR A lands in an 8bbe8fe baseline comparison
Comparison grid:
| Choice | Current | A | B | C | D |
|---|---|---|---|---|---|
| R7 | baseline pinned to 8bbe8fe | baseline = the main commit PR A branches from (recorded in PR A's description), not 8bbe8fe; expected format delta stated relative to that commit's EXPORT_FORMAT | keep current | investigate (bounded, no change) | defer this change only |
| other rows | approved or pending as above | unchanged | unchanged | unchanged | unchanged |
Question D9:
D9 — Pin the replay baseline to the main commit PR A starts from instead of 8bbe8fe?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: The proof compares a replay of the old code with a replay of the renamed code. If other PRs merge before the rename starts (the plan requires one to), a baseline at 8bbe8fe also contains their changes, and any figure they move would look like the rename moved it.
Stakes if we pick wrong: a moved figure is blamed on the rename, or a rename defect hides behind another PR's change.
Recommendation: A because the proof must isolate the rename, and recording one commit hash costs nothing.
Note: options differ in kind, not coverage — no completeness score.
Pros / cons:
A) Apply this change (recommended)
  ✅ Isolates exactly the rename: any moved figure is the rename's
  ✅ Format delta is stated against the real starting number, not a guess
  ❌ One more value to record in PR A's description
B) Keep this row's current value
  ✅ No edit to the plan; the build session follows the plan as written today
  ❌ The comparison mixes in every PR merged since 8bbe8fe
C) Investigate before choosing
  ✅ Settles the open fact first, within one bounded check, without changing the plan
  ❌ Delays the decision for a check whose outcome the recommendation already covers
D) Defer this proposed change only
  ✅ Leaves the row unresolved for the build session or ship review to settle
  ❌ The build session starts from a plan known to have this gap
Net: one recorded hash against a proof that cannot tell whose change moved a figure.
Header: Baseline commit
Options:
A) Apply this change (recommended)
baseline = the main commit PR A branches from (recorded in PR A's description), not 8bbe8fe; expected format delta stated relative to that commit's EXPORT_FORMAT
B) Keep this row's current value
The plan stays as written for this row.
C) Investigate before choosing
One bounded check, no plan change; the row stays pending.
D) Defer this proposed change only
Row stays unresolved; nothing else changes.

State: approved
Actual answer: A) Apply this change, auto-decided by the adjudicator (D9, 2026-11-29), widened: also cover main commits arriving after PR A branches (merged into PR A or PR B or landed between), since the proof runs at PR B's head; list and explain them, or there are none. Record BASE's full hash in PR A's description and carry it into PR B's; update `git worktree add`, its comment and the format numbers.
Accepted scope: Proof section: BASE instead of 8bbe8fe, the intervening-commits rule, format delta relative to BASE.
History: none

### R8: hygiene test exempts the retained machine paths
Finding: O3, Medium, 9/10, tests/test_annex_texts.py:639, tests/test_name_speakers.py:397, tests/test_presidium_kinds.py:776, reviewer: Codex outside voice (gpt-6.1-sol), verified by the native reviewer
Plan baseline: PR B hygiene pattern bans every poliwatch in live files, while the plan keeps ~/Projects/poliwatch and possibly ~/.gstack/projects/LucaAlv-poliwatch
Runtime evidence: the three tests hard-code /Users/luca/Projects/poliwatch/.context/...; DESIGN.md, scripts/facts.py:10, tests/test_facts.py:5 name ~/.gstack/projects/LucaAlv-poliwatch/ (kept if the gstack slug stays)
Comparison grid:
| Choice | Current | A | B | C | D |
|---|---|---|---|---|---|
| R8 | PR B hygiene pattern bans every poliwatch in live files, while the plan keeps ~/Projects/poliwatch and possibly ~/.gstack/projects/LucaAlv-poliwatch | the hygiene test allows only the machine names the plan keeps, as literal strings: the prefixes /Users/luca/Projects/poliwatch/ and ~/.gstack/projects/LucaAlv-poliwatch/, and in docs/pi.md the Pi's hostname, /home/luca/apps/poliwatch, /srv/poliwatch and poliwatch-update.* (D8); nothing else | keep current | investigate (bounded, no change) | defer this change only |
| other rows | approved or pending as above | unchanged | unchanged | unchanged | unchanged |
Question D10:
D10 — Let the hygiene test allow the machine names the plan keeps?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: The plan keeps the laptop folder ~/Projects/poliwatch, maybe the gstack folder LucaAlv-poliwatch, and the Pi's machine names in docs/pi.md (D8); six files plus the Pi runbook point into them. PR B's hygiene test bans the word poliwatch in every live file, so as planned it would fail on paths the plan deliberately keeps.
Stakes if we pick wrong: PR B's own test fails, or the build session 'fixes' it by breaking the paths that point at real folders.
Recommendation: A because a few literal allowances make the test agree with decisions already taken; anything else stays banned.
Note: options differ in kind, not coverage — no completeness score.
Pros / cons:
A) Apply this change (recommended)
  ✅ The hygiene test passes with the folders kept as decided (owner question 4)
  ✅ Still bans every other poliwatch, so a missed rename fails as intended
  ❌ Hard-coded allowances to remove if the folders or the Pi are ever renamed
B) Keep this row's current value
  ✅ No edit to the plan; the build session follows the plan as written today
  ❌ PR B's hygiene test cannot pass as specified
C) Investigate before choosing
  ✅ Settles the open fact first, within one bounded check, without changing the plan
  ❌ Delays the decision for a check whose outcome the recommendation already covers
D) Defer this proposed change only
  ✅ Leaves the row unresolved for the build session or ship review to settle
  ❌ The build session starts from a plan known to have this gap
Net: a few literal allowances against a test that fails on the plan's own choices.
Header: Hygiene paths
Options:
A) Apply this change (recommended)
the hygiene test allows only the machine names the plan keeps, as literal strings: the prefixes /Users/luca/Projects/poliwatch/ and ~/.gstack/projects/LucaAlv-poliwatch/, and in docs/pi.md the Pi's hostname, /home/luca/apps/poliwatch, /srv/poliwatch and poliwatch-update.* (D8); nothing else
B) Keep this row's current value
The plan stays as written for this row.
C) Investigate before choosing
One bounded check, no plan change; the row stays pending.
D) Defer this proposed change only
Row stays unresolved; nothing else changes.

State: approved
Actual answer: A) Apply this change, auto-decided by the adjudicator (D10, 2026-11-29), widened: the `docs/pi.md` allowance covers the whole file for `poliwatch` (incl. `/etc/nginx/sites-available/poliwatch`, `poliwatch.local`); TODOS.md history prose and ADR 0003's amendment are allowlisted explicitly; bare `poliwatch` elsewhere stays banned.
Accepted scope: the allowlist under PR B's hygiene bullet.
History: payload revised before asking, to add the Pi names kept under D8.

### R9: export proof expects the provenance changes
Finding: O4, Medium, 9/10, scripts/build_dip_pulse_site.py:5495 (datenstand row), plan Proof steps 2-3, reviewer: Codex outside voice (gpt-6.1-sol), verified by the native reviewer
Plan baseline: every table CSV byte-identical; DATA.md diff limited to name lines
Runtime evidence: datenstand holds export_format and license and is exported as datenstand-local.csv.gz (present in the reference store's export g-2d9c49f5aa02); DATA.md also prints the export format, revision and input hashes
Comparison grid:
| Choice | Current | A | B | C | D |
|---|---|---|---|---|---|
| R9 | every table CSV byte-identical; DATA.md diff limited to name lines | data-table and recipe CSVs byte-identical except datenstand; datenstand-local.csv.gz may differ only in export_format and license; DATA.md may differ in the name lines, the module paths, the citation paragraph, the export format, revision, generation and input/file hashes; anything else is a finding | keep current | investigate (bounded, no change) | defer this change only |
| other rows | approved or pending as above | unchanged | unchanged | unchanged | unchanged |
Question D11:
D11 — Make the export proof expect the provenance changes the rename makes on purpose?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: The proof says every exported table must come out byte-identical, but one exported table, datenstand, records the export format and licence string, which the rename changes on purpose. DATA.md also prints the format, revision and file hashes. As written, a correct rename fails its own proof.
Stakes if we pick wrong: the build session either fails a correct change or waves through differences without a rule for which are expected.
Recommendation: A because the proof should list exactly what may differ, so everything else is a real finding.
Note: options differ in kind, not coverage — no completeness score.
Pros / cons:
A) Apply this change (recommended)
  ✅ A correct rename passes, and every allowed difference is named in advance
  ✅ Data tables and recipes stay byte-exact, which is what proves no figure moved
  ❌ Slightly longer acceptance criteria in the plan
B) Keep this row's current value
  ✅ No edit to the plan; the build session follows the plan as written today
  ❌ The proof fails on a correct implementation and invites ad-hoc exceptions
C) Investigate before choosing
  ✅ Settles the open fact first, within one bounded check, without changing the plan
  ❌ Delays the decision for a check whose outcome the recommendation already covers
D) Defer this proposed change only
  ✅ Leaves the row unresolved for the build session or ship review to settle
  ❌ The build session starts from a plan known to have this gap
Net: an explicit allowed-difference list against a proof that fails when the rename is right.
Header: Proof criteria
Options:
A) Apply this change (recommended)
data-table and recipe CSVs byte-identical except datenstand; datenstand-local.csv.gz may differ only in export_format and license; DATA.md may differ in the name lines, the module paths, the citation paragraph, the export format, revision, generation and input/file hashes; anything else is a finding
B) Keep this row's current value
The plan stays as written for this row.
C) Investigate before choosing
One bounded check, no plan change; the row stays pending.
D) Defer this proposed change only
Row stays unresolved; nothing else changes.

State: approved
Actual answer: A) Apply this change, auto-decided by the adjudicator (D11, 2026-11-29), with a precondition: the candidate copies `rn-base` (and its private directory) after the baseline replay, not `.context/site`; both replays run the same day; the candidate replay must leave the store bytes unchanged, and a replaced store is a finding.
Accepted scope: Proof commands and pass criteria 2-3 rewritten.
Runtime check of the precondition (native, 2026-11-29): `--offline --repersist` calls `rebuild_database_from_entries(..., keep_if_unchanged=True)` (`scripts/build_dip_pulse_site.py:3013`), which keeps the store when `_same_content` holds (`:2224`).
History: none

### R10: TODO for the machine-bound test paths
Finding: Q2, INFORMATIONAL, 8/10, `tests/test_annex_texts.py:639`, `tests/test_name_speakers.py:397`, `tests/test_presidium_kinds.py:776`, reviewer: native
Plan baseline: PR A updates the three absolute paths to `.context/site`; nothing more
Runtime evidence: each reads `Path('/Users/luca/Projects/poliwatch/.context/dip-pulse-site/data/xml')` and `skipUnless(STORE_XML.is_dir())`, so on any other machine or folder name they skip silently
Comparison grid:
| Choice | Current | A | B | C |
|---|---|---|---|---|
| R10 | not in TODOS | add a TODOS entry (derive the store path from one env var or `REPO_ROOT`'s main checkout, say when the tests skip) | skip | build it in PR A |
| R1–R9 | approved | unchanged | unchanged | unchanged |
Question D12:
D12 — Add a TODO for the three tests that hard-code the laptop's store path?
Project/branch/task: plan review of docs/plans/rename-open-parlament.md on claude/charming-goldwasser-8e54ee.
ELI10: Three tests check real sittings against the reference store at a fixed path on this laptop (/Users/luca/Projects/poliwatch/.context/...). Anywhere else, or after a folder rename, they quietly skip. The rename only updates the path; making it portable is separate work that predates this change.
Stakes if we pick wrong: the real-sitting checks keep skipping in CI and in any other checkout without anyone noticing.
Recommendation: A because it predates the change, CLAUDE.md says to defer non-correctness findings to TODOS, and the rename PRs stay focused.
Note: options differ in kind, not coverage — no completeness score.
Pros / cons:
A) Add to TODOS.md (recommended)
  ✅ Recorded with context, where the owner's backlog keeps small deferred items
  ✅ Keeps PR A a mechanical rename, as decided in D2
  ❌ The tests keep skipping off this laptop until someone takes it up
B) Skip
  ✅ No backlog entry for a test-hygiene issue nobody has hit yet
  ❌ The silent skip stays unrecorded and is found again by the next review
C) Build it in PR A
  ✅ Fixed now, while the paths are touched anyway (human: ~1h / CC: ~10 min)
  ❌ Adds non-rename behaviour to the mechanical PR and widens its review
Net: a backlog line versus a small fix inside a PR meant to be purely mechanical.
Header: Test paths TODO
Options:
A) Add to TODOS.md (recommended)
What: derive the reference-store path in the three tests from one place (env var or the main checkout) and report the skip. Why: they skip silently off this laptop. Context: tests/test_annex_texts.py:639 and two siblings. Depends on: nothing.
B) Skip
No entry.
C) Build it in PR A
Do it in PR A.

State: approved
Actual answer: A) Add to TODOS.md, auto-decided by the adjudicator (D12, 2026-11-29): word it as "these checks only run where this laptop path exists" (the skips carry a reason), note PR A's path change and that the fix lets PR B's `/Users/luca/Projects/poliwatch/` allowance go.
Accepted scope: TODOS.md entry "Reference-store tests bound to one laptop path" (added on this branch).
History: none

Approval readiness: PASS. Checked R1 (D3 A), R2 (D4 A), R3 (D5 A), R4 (D6 A), R5 (D7 B), R6 (D8 A), R7 (D9 A), R8 (D10 A), R9 (D11 A), R10 (D12 A); scope D1 A, D2 A. Every accepted remedy cites its own adjudicated answer; no pending record.

## Outside voice

Codex (`gpt-6.1-sol`, plan-review role), completed, plan body truncated to 30 KB (the ledger D3–D7 cut). Four findings, all verified against the repository and all resolved: O1 the Pi runbook still runs the renamed script (D8 A), O2 the baseline pinned to 8bbe8fe contradicts the merge order (D9 A), O3 the widened hygiene pattern rejects machine paths the plan keeps (D10 A), O4 the export proof demanded byte equality for `datenstand`, which changes on purpose (D11 A). No remaining disagreement.

## NOT in scope

- Renaming the local folder `~/Projects/poliwatch`: orphans Claude's memory directory and open worktrees (owner question 4).
- Renaming the Pi's hostname, paths and service: they name a machine, not the project (D8, owner question 5).
- A shared `SITE_NAME` for page titles: Stage 2's page shell owns the name (D6).
- Making the three reference-store tests portable: TODOS "Reference-store tests bound to one laptop path" (D12).
- The DOI and Zenodo upload: TODOS "A DOI per release"; only the `CITATION.cff` author fields come along.
- TODOS 11a (c) (`_repository_url` quoting, `.git` suffix): stays in TODOS; the new `repository-code` is quoted and has no suffix.

## What already exists

- `publish_dip_pulse_data.origin_problem` (`:388-403`) and `release_repository` (`:405-418`): the origin and `--repo` checks follow `CITATION.cff` with no code change.
- `rebuild_database_from_entries(keep_if_unchanged=True)` on `--offline --repersist` (`build_dip_pulse_site.py:3013`, `:2224`): the replay keeps an unchanged store, which the D11 proof relies on.
- `test_datenschutz_names_every_stored_key_and_every_loaded_host` (`tests/test_demo_site.py:177-195`): already ties storage keys to the Datenschutz list (D7).
- `scripts/sqlite_open.py`: the lowest-layer module every helper imports; home of `STORE_RELATIVE` (D5).
- README "Validate a data correction" and `compare_store_values.py --cohort all`: the replay recipe the proof extends.

## Failure modes

| Path | Realistic failure | Covered by | Visible? |
|---|---|---|---|
| PR A imports and `mock.patch` strings | a missed module reference | full suite (pregate cannot map renamed files, prior learning) | loud |
| Store migration | `.context/site` exists, store nests inside | guarded block (D4) | loud refusal |
| Pi next pull | service runs a missing script or an empty store | Pi step (D8) | service log only; owner action |
| Replay proof | baseline mixes other PRs | BASE rule (D9) | listed in PR B |
| Export proof | rebuilt store changes `source_sha256` | candidate copies `rn-base`, `shasum -c` (D11) | loud |
| Citation | `repository-code` out of step with origin | literal test + `origin_problem` at publish | loud |
| Attribution drift | one of three name copies edited alone | consistency test | loud |

Critical gaps (no test, no handling, silent): 0.

## Worktree parallelization strategy

Sequential implementation, no parallelization opportunity: PR B edits the files PR A renames, and PR A waits on `claude/erased-rede-release-cap`.

## Implementation Tasks
Synthesized from this review's findings. Each task derives from a specific
finding above. Run with Claude Code or Codex; checkbox as you ship.

- [ ] **T1 (P1, human: ~10 min / CC: ~2 min)** — order — wait for `claude/erased-rede-release-cap` to merge; read `EXPORT_FORMAT` and VERSION on main; record BASE
  - Surfaced by: Scope finding 1, D9
  - Files: PR A description
  - Verify: `git log origin/main -1`; `grep '^EXPORT_FORMAT' scripts/build_dip_pulse_site.py`
- [ ] **T2 (P1, human: ~1 day / CC: ~1h)** — PR A — `git mv` and `sed` renames, narrow hygiene test, `STORE_RELATIVE`, `docs/pi.md` runbook
  - Surfaced by: D1, D2, D5, D8
  - Files: `scripts/`, `tests/`, `docs/`, `.github/workflows/ci.yml`, `.gstack/pregate.json`, README, CONTRIBUTING
  - Verify: full `python3.13 -m unittest` (pregate maps renamed files as UNMAPPED); demo build `diff -r`; `validate_store_gate.py` on a migrated clone
- [ ] **T3 (P1, human: ~5 min / CC: ~1 min)** — operator — run the guarded migration on the reference store after PR A merges; update the memory files' paths
  - Surfaced by: D4
  - Files: `.context/` (local), `~/.claude/projects/-Users-luca-Projects-poliwatch/memory/`
  - Verify: the block prints `migrated`
- [ ] **T4 (P1, human: ~half a day / CC: ~45 min)** — PR B — wording, `CITATION.cff`, attribution, asset name, format bump, widened hygiene test with the D10 allowlist, consistency test
  - Surfaced by: plan PR B, D6, D10, item 11, 11a (b) (d)
  - Files: `scripts/build_site.py`, `scripts/render_html.py`, `scripts/data_dictionary.json`, `LICENSE-DATA.md`, `CITATION.cff`, `docs/data-methods.md`, `docs/project-documentation.md`, tests
  - Verify: tests first red on main, then green
- [ ] **T5 (P1, human: ~2h wall / CC: ~20 min plus replay time)** — PR B proof — replay from BASE, candidate from `rn-base`, checks 1–6 with 4b
  - Surfaced by: D3, D9, D11
  - Files: none (PR B description)
  - Verify: the pass list in "Proof that no figure moves"
- [ ] **T6 (P3, owner)** — Pi — at the next Pi pull, the D8 procedure, if the Pi still runs
  - Surfaced by: O1, D8
  - Files: Pi only
  - Verify: `systemctl status poliwatch-update.service` after one run

## Unresolved decisions

None in this review. The owner questions in the plan (attribution name, clinic letter, step 0, local folder, the Pi) are owner inputs, not review decisions.

## Completion summary

- Step 0: Scope Challenge — scope accepted as-is
- Reality rows: 7/7 applicable rows emitted (`PLAN_REALITY: phase=eng rows=7/7 missing=none verdict=complete`), 1 unverified premise (GitHub redirect, documented only)
- Architecture Review: 3 issues found (A1, A2, A3)
- Code Quality Review: 2 issues found (Q1, Q2)
- Test Review: diagram produced, 1 gap identified (R5, withdrawn: existing test covers it)
- Performance Review: 0 issues found
- NOT in scope: written
- What already exists: written
- TODOS.md updates: 1 item proposed to user (added: "Reference-store tests bound to one laptop path")
- Failure modes: 0 critical gaps flagged
- Unresolved decisions: 0 in this review
- Outside voice: Codex, completed, 4 findings, all resolved
- Parallelization: 0 lanes, 0 parallel / 6 sequential
- Lake Score: 4/5 (D1, D3, D4, D5 picked the 10/10 option; D7 picked B at 7/10 because the test already existed)

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Outside Review | Codex (`codex exec`, plan-review) | Independent 2nd opinion | 1 | completed | 4 findings, all resolved (D8–D11) |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 1 | issues_open | 6 issues, 0 critical gaps (all resolved by D3–D7; open = mapped work) |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

- **OUTSIDE COVERAGE:** Codex, plan-review phase, completed; 4 findings (1 High, 3 Medium), all verified and resolved.
- **VERDICT:** ENG reviewed with every finding resolved into the plan; status issues_open because findings were mapped to work, not left open. Ready to implement once the owner answers the owner questions and step 0 is done.

NO UNRESOLVED DECISIONS
