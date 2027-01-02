# Daten, restyled

Step 10 of `render-layer-and-order.md`, second half. `database.html` moves onto the shared layer and takes the order `DESIGN.md` ("Daten.") gives. Covers the site half of "Main and stable releases", "Public data changelog per release", the Daten line of "Apply the v1 surface list", and item 4 of "Politikfelder over time" (long SQL blocks).

## What the page is for

A researcher or journalist decides here whether the dataset covers what they need, downloads it, and cites it. Today the page opens with four figure tiles, 47 schema rows with their CREATE TABLE and 18 open SQL blocks; the download is one panel, and nothing says what main and stable are.

## Order

1. **Page head.** "Daten", Stand line. The page reads the export's manifest, so the line names its release, or "lokaler Build".
2. **One sentence** on what the dataset is.
3. **The two releases**, side by side from 761 px: stable first. Then one sentence on why they differ (`docs/release-policy.md`).
4. **Zitieren.** The citation DATA.md prints, as a block that wraps, with a copy button; one note on citing a single vote or Sitzung. No DOI is named or promised.
5. **Abdeckung je Jahr.** Table, newest first: year, Sitzungen in the record, Sitzungen left out; link to Sitzungen for the reasons. Below it a fact list with what the page says today and a reader needs to judge a count: scope, withheld Reden, cut protocol files, Sitzzahlen source, what was not fetched, origin (format, commit).
6. **Änderungen.** One row per release, newest first: date, `main` or `stable`, the summary, a link to its `CHANGES.md`; each correction of a published value with old and new value.
7. **Rezepte.** One folded group each: result table first line of sight, SQL in a block that scrolls in itself (at most 24rem high), copy button, CSV link, caveat.
8. **Schema und Codebook.** Links to DATA.md, both start guides and the licence. The schema leaves the page: DATA.md has every table and column. The three code samples leave too: both start guides have them.

## Four states, each a fixture in the tests

| State | Releases | Citation | Changes |
|---|---|---|---|
| No release yet (today) | One gap in the place of the downloads: what will come and that nothing can be downloaded. Main and stable are explained in the future tense | Gap: there is no fixed version to cite yet | "Noch keine" |
| Main only (the first releases) | Main takes the primary control, because it is the only download; stable's place says that none has been reviewed by hand yet | Cites main | Rows |
| Main and an older stable | Stable first and primary, with its review date; main outlined | Cites stable | Rows |
| The newest main is the stable one | Both blocks, and the sentence says they are the same | Cites stable | Rows |

And as before: a build without an export, and one whose export failed (keeps `FAILED_EXPORT_MARK`, so the publication check refuses it).

## Where the releases come from

Today the build knows one manifest (`--data-manifest`, or its own export) and one address (`--data-base-url`). New: `--data-releases DIR` (or `OPEN_PARLAMENT_DATA_RELEASES`), a folder with one `data-<version>/` per published release as the release script writes it (`datenstand.json`, `changes.json`). `published_releases.py` reads it:
- main is the release the build describes; it must be the newest in the folder, or the build stops;
- a release is stable when `docs/release-reviews/<version>.md` has the verdict "stable"; its date is the review date. The record is in the repository, so no network is asked and the page cannot call something stable that has no record;
- an older release may have another export format and other recipes, so only the fields the page prints are checked, and each file name against the rule the export uses.

Without the folder but with an address, the page offers main and links its `CHANGES.md`.

## Components (new, `render/components/releases.py`)

Release, CSV control, citation, changes, and the code block with its copy button. Rules in one block of `site.css`; the copy script moves into `site.js`. All on `dev/komponenten.html`.

## Checks

- Tests per state; names and addresses of hostile manifests; every recipe's anchor (`recipe-<id>-title`, linked by the analyses) still resolves and opens its group.
- `compare_page_content.py` against the page before: every figure that leaves the page is listed in the PR with where it stands now.
- Browser: 375 and 1280 px, light and dark, no sideways scroll, 44 px targets, folds open from a link, copying works.
- No figure of the dataset moves; no export format change.

## Not in scope

The Zitieren line on other pages (needs the per-record comparison with stable), the rebuild when a release is marked stable, the overdue gap.
