# Daten, restyled

Step 10 of `render-layer-and-order.md`, second half. `database.html` moves onto the shared layer and takes the order `DESIGN.md` ("Daten.") gives. Covers the site half of "Main and stable releases", "Public data changelog per release", the Daten line of "Apply the v1 surface list", and item 4 of "Politikfelder over time" (long SQL blocks).

## What the page is for

A researcher or journalist decides here whether the dataset covers what they need, downloads it, and cites it. Today the page opens with four figure tiles, 47 schema rows with their CREATE TABLE and 18 open SQL blocks; the download is one panel, and nothing says what main and stable are.

## Order

1. **Page head.** "Daten", Stand line. The page reads the export's manifest, so the line names its release, or "lokaler Build".
2. **One sentence** on what the dataset is.
3. **The two releases**, side by side from 761 px: stable first. Then one sentence on why they differ (`docs/release-policy.md`).
4. **Zitieren.** `data_export.export_citation` of the cited release plus the address of its release page, as `CHANGES.md` prints it (`publish_release.py`, `file_guide`); DATA.md's own form names only the tag. A block that wraps, with a copy button; one note on citing a single vote or Sitzung. No DOI is named or promised: none exists, and nothing in a release or a record gives the page one yet. `DESIGN.md` asks for it, so its text gets "once there is one", and the DOI stays with "A DOI per release" in TODOS.md.
5. **Abdeckung je Jahr.** Table, newest first: year, Sitzungen in the record, Sitzungen left out; link to Sitzungen for the reasons. The rows come from the manifest (`coverage.withheld.by_year`, `coverage.excluded[].date`), so no export change is needed. `validate_manifest` does not check `year`, `sittings` or the excluded `date` today, so it learns them, or a wrong file ends in a traceback after other pages are written. A year whose every Sitzung is left out still gets a row. Below it a fact list with what the page says today and a reader needs to judge a count: scope, withheld Reden, cut protocol files, Sitzzahlen source, what was not fetched, origin (format, commit).
6. **Änderungen.** One row per release, newest first: date, `main` or `stable`, the summary, a link to its `CHANGES.md`; each correction of a published value with old and new value, in the form `CHANGES.md` prints it (text "1" against number 1 stays readable). `corrections` has no upper limit, so a release shows its first 10 and says how many more `CHANGES.md` has.
7. **Rezepte.** One folded group each: result table first line of sight, SQL in a block that scrolls in itself (at most 24rem high), copy button, CSV link, caveat. `site.js` opens a group only when the link's target is the `details.fold` itself, so `recipe-<id>-title` is the id of the `<details>`, not of a heading in it.
8. **Schema und Codebook.** Links to DATA.md, both start guides and the licence. The schema leaves the page: DATA.md has every table and column, with type, key and target. What it does not have is `CREATE TABLE` itself, the CHECK rules and ON DELETE; the SQLite file does. The captions in `DATABASE_TABLE_DESCRIPTIONS` are merged into `data_dictionary.json` where they say more, then deleted (TODOS.md, "Table descriptions have two sources"). The three code samples leave too, but the start guides do **not** have them: they name `gunzip` and Python and show R only. Both guides get the short Python and pandas lines first, with `keep_default_na=False, dtype={"mp_id": "string"}`, which no file of a release says today.

Before the first release none of these files has an address (DATA.md is not in the repository, the guides there are templates, `data/` is never deployed). The section then says that they come with it and links only the licence on `sources.html#lizenz`.

## The states, each a fixture in the tests

| State | Releases | Citation | Changes |
|---|---|---|---|
| No release yet (today) | One gap in the place of the downloads: what will come and that nothing can be downloaded. Main and stable are explained in the future tense | Gap: there is no fixed version to cite yet | "Noch keine" |
| Main only (the first releases) | Main keeps its outline control (`DESIGN.md`); a gap behind it says that none has been reviewed by hand yet | Cites main | Rows |
| Main and an older stable | Stable first and primary, with its review date; main outlined | Cites stable | Rows |
| Main only, and a record says "stable" but the tag is missing | As "Main only": the promotion is not done | Cites main | Rows |
| The newest main is the stable one | Both blocks, and the sentence says they are the same | Cites stable | Rows |

A local export after the first release is not a state of its own: the build refuses the release options for it, as it refuses `--data-base-url` today (`require_release_address`). Without them the page must not say that no release exists, because it cannot know: its gap says that this is a local build and offers no files.

And as before: a build without an export, and one whose export failed (keeps `FAILED_EXPORT_MARK`, so the publication check refuses it).

## Where the releases come from

Today the build knows one manifest (`--data-manifest`, or its own export) and one address (`--data-base-url`). Nothing in the repository holds the releases together, and no plan has another source: A4 slice 10 (`--from-release`) reads one SQLite file. GitHub holds every release; the record and the tag in the repository say which are stable.

The folders the release script leaves behind are not a source:
- they lie in different places: `release/data-<version>/` for the first, `.context/release-job/releases/<version>/release/` from the second on;
- README tells the owner to delete the second kind once the release is reviewed, which is when it becomes stable;
- a dry run leaves a complete folder for a release nobody published.

So: README section 7 has a command that fills `.context/published-releases/data-<version>/` from GitHub (`gh release download`; a step in code would only wrap it, and the release script prints it filled in): `changes.json` of every release, `datenstand.json` (11 MB, of which 8 MB are recipe rows) only of the newest stable one. A release never changes, so what is there is not fetched again. The build itself asks no network and reads the folder with `--data-releases DIR` (or `OPEN_PARLAMENT_DATA_RELEASES`):
- main is the release the build describes; it must be the newest in the folder, or the build stops;
- `previous_version` in each `changes.json` must be in the folder too, down to the initial release, or the build stops and names the missing one;
- a release is stable when `docs/release-reviews/<version>.md` has the verdict "stable" **and** the tag `stable-<version>` exists. `docs/release-review.md` step 6 sets the tag only after the verdict and once ADR 0003 permits it, so for the first stable a month can lie between them. A tag without a record stops the build. The verdict line must read exactly "stable": the template's "stable / not stable" and "not stable" contain the word too. Only files named after a version are read. The date shown is the record's, and one that is no date stops the build;
- the addresses of the other releases come from `--data-base-url` with the last folder replaced;
- an older release may have another export format and other recipes, so only the fields the page prints are checked, and each file name against the rule the export uses.

`--data-base-url` without the folder is refused: the page would have to say "none reviewed yet" without knowing it. The build command in `publish_release.py`, README section 7 and `docs/release-day.md` step 11 change with it.

Known limit, older than this plan: `validate_manifest` takes only the checkout's own `EXPORT_FORMAT` and recipes. Once `main` has moved past the newest release, the site cannot be rebuilt from it, not even to show a new stable mark, until the next release.

## Components (new, `render/components/releases.py`)

Release, CSV control, citation, changes, and the code block with its copy button. Rules in one block of `site.css`; the copy script moves into `site.js`. All on `dev/komponenten.html`.

## Checks

- Tests per state; names and addresses of hostile manifests; every recipe's anchor (`recipe-<id>-title`, linked by the analyses) still resolves and opens its group.
- `compare_page_content.py` against the page before: every figure that leaves the page is listed in the PR with where it stands now.
- Browser: 375 and 1280 px, light and dark, no sideways scroll, 44 px targets, folds open from a link, copying works.
- No figure of the dataset moves; no export format change.

## Not in scope

The Zitieren line on other pages (needs the per-record comparison with stable), the rebuild when a release is marked stable, the overdue gap, the DOI.

## Review, 2027-01-02

One pass over product, design, engineering and developer experience. Decided without the owner: stable needs the record and the tag; releases are fetched from GitHub, not read from the release script's folders; the folder is required with an address; at most 10 corrections per release on the page; no DOI yet, which `DESIGN.md` ("Daten.") now says. Main's download keeps the outline control while it is the only one: the primary control belongs to stable (`DESIGN.md`), and changing that is the user's decision.
