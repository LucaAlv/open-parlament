# Release policy: main and stable releases

How data releases are cut, which of them count as stable, and what may change between them. Owner decision Q3 (`docs/plans/v1-scope-review.md`, 2026-11-06). Written 2026-11-20, when no release was published yet. It applies from the first release on.

## Before the first publication

Under [ADR 0003, amendment of 2026-12-14](adr/0003-licences-and-impressum.md#amendment-2026-12-14-the-first-release-goes-out-without-an-outside-answer), keep the [processing record and DPIA assessment](legal/clinic-2026-11/README.md) with the operator’s private papers. Check that a test e-mail to the address in `SECURITY.md` arrives and that the confidential form (`SECURITY.md`, „Vertrauliche Anfragen“ in `DATA.md` and `CHANGES.md`) opens from a GitHub account other than the owner’s and shows the project’s own fields. GitHub shows its default form when it cannot read `.github/VULNERABILITY_REPORT.yml`, and shows the owner a different page. Keep the operator’s private details out of Git.

## Two kinds of release

**Main release.** A directory `data-<YYYY.MM.DD>/`, built by `scripts/publish_release.py` from an export that carries a release tag. It holds the export's files, `datenstand.json`, `CHANGES.md`, `changes.json` and `SHA256SUMS` in one folder, as GitHub serves them, so `shasum -a 256 -c SHA256SUMS` works on the downloaded files, and `--publish` creates one GitHub release for it.
- It is published only if every check of the release script passes. One of them asks DIP, at that moment, which sittings it lists: a release waits until every sitting from Wahlperiode 18 on with XML is in the export or on its exclusion record. Another reads the receipt of the store gate (below).
- Every main release is kept, with its date and checksums.
- The first main release is cut by hand (below). From the second on, `scripts/release_job.py` cuts one for each completed Sitzungswoche (README, "Cut the next data release automatically"). It is off until someone turns it on, and a release that changes a published value waits until a person has named it in the changes file.

**Stable release.** A main release the owner has reviewed with `docs/release-review.md`, about every three months.
- It is a marker on that main release, not a second database: the annotated tag `stable-<version>` on the commit of `data-<version>`, and the record `docs/release-reviews/<version>.md` with the verdict "stable".
- The first release is reviewed in full and published as main only. Only stable releases get a Zenodo DOI. The first stable release waits until one month after the first `--publish` with no unresolved removal request or authority inquiry, or until question 4 is answered, whichever comes first (user, 2026-12-14: "One month"). The stop conditions in ADR 0003 still apply.

**The day of a release.** `docs/release-day.md` has every step in order, with what a good result looks like and what to do when one fails.

**The store gate receipt.** The store gate (`scripts/validate_store_gate.py`) replays the whole store with the current code and checks the result. Its receipt names the store it left (`store_sha256`) and the commit it ran at (`commit`). `--publish` refuses without a receipt (`--gate-receipt`), when a check in it failed or is missing, when the export was made from another store (`source_sha256` in `datenstand.json`), or when the export cites another commit; a dry run says so as `--publish would refuse`. So a release cannot cite a commit whose fixes are missing from its data. The gate changes the copy it runs on, so the export is made from that copy afterwards, all at one clean commit. Leave the checkout alone while the gate runs: every replay loads `scripts/` again, so the gate fails when a file there was written during the run, even if it is back as it was.

```bash
rm -rf .context/release-<version> .context/.release-<version>.private
cp -cR .context/site .context/release-<version>
mkdir -p .context/.release-<version>.private && cp .context/.site.private/mdb-stammdaten.* .context/.release-<version>.private/
python3 scripts/validate_store_gate.py .context/release-<version> --receipt .context/release-<version>-gate.json
python3 scripts/build_site.py --offline --output-dir .context/release-<version> --data-tag <version> --today <"today" in the receipt>
scripts/publish_release.sh --exports-dir .context/release-<version>/data/exports --output-dir release --initial --gate-receipt .context/release-<version>-gate.json
```

The first line removes what an earlier try left: `cp` would copy into that directory and leave its old store in place. A `release/data-<version>` of an earlier try that was not published has to go too, because the release script never overwrites one. Outside macOS the copy is `cp -R`. The gate takes half an hour or more, and leaves its working copies in `.context/release-<version>-gate-scratch`; delete that folder once the receipt says that all checks passed. `scripts/publish_release.sh --next-version` prints the version. `--today` keeps the store as the gate left it: in a later month the build can complete the facts of the month before, which rewrites the file. Any commit after the gate asks for a new run, from the first command on. The daily update leaves its own receipt in `.context/store-update/gate.json`; it serves a release too, as long as the store has not changed since and the export is built at the commit it names. Keep the folder and the receipt of each release until it is reviewed: the review reads both. `release_job.py` keeps them in `.context/release-job/releases/<version>`.

**A bug found in review.** The candidate is not patched and does not become stable. The fix goes into a new main release, the change is checked on a copy of the store (README, "Validate a data correction"), and that release becomes stable after the affected review steps have run again. Until then the last stable stays the stable one. The steps are in `docs/release-review.md`, "A bug found in review".

**Why main and stable can differ.** Main is newer: it holds the sittings and corrections since the last review. Stable is older and has been checked by a person. A figure can differ between the two because main added sittings, or because main carries a correction that the next stable will also carry; the `CHANGES.md` of the main releases in between names each one. Cite stable for published work, and main when the newest sittings matter.

## What a release fixes

- **A release never changes.** No release, file or tag is edited or replaced. A fix ships in the next main release. The release script refuses a version that already exists and never overwrites a release directory; nothing stops a person with write access from editing a GitHub release by hand, so this stays a rule.
- **Every moved published figure is recorded.** When a change moves a value that a release has published, the next release's `changes.json` names it under `corrections`: table, key, column, old value, new value and reason. The script checks the shape of each entry and that the table and column, or the file, exist. It cannot find a correction nobody wrote down, so two comparisons catch one: `scripts/release_job.py` compares every value with the last published release and holds the new one until each changed value is named, and step 2 of the review compares the stores.
- **Ids keep their meaning.** Stable keys follow `docs/stable-ids.md`; a retired person key stays as an alias. A change to the export format, the store schema, the key version or the schema hash is allowed only in a release whose changes file describes it under `schema_changes`, with an entry for each table and column that came, went or changed its type; the script refuses the release otherwise.
- **The export format says what a program can expect.** The number goes up when a program that reads the export could trip over the change: a new, renamed or dropped table, column, code, file (a recipe's too) or manifest key, a changed type, unit or key, or a changed CSV layout. It stays when a description is reworded or a value is corrected; `CHANGES.md` names a corrected value under „Korrekturen“. A column that keeps its shape and unit but counts something else gets an entry under `schema_changes` (`meaning`). The number follows changes to the project's code and codebook. New sittings alone can also bring a code that no row held before, such as a document type DIP had not used: the number stays then, and `CHANGES.md` names the code. So a program should expect codes it does not know.
- **Withheld Reden are listed.** Each release lists every Rede it newly withholds or releases. A release that adds more than two newly withheld Reden is refused until the owner has read each one and confirmed it (ADR 0005, "The cap"). A whole Rede of another speaker inside a withheld unit is listed too when it newly or no longer counts as withheld, but it does not count against that limit. The first release lists all of them and has no cap.
- **Accuracy first.** A change that makes a figure more correct goes in, however much it moves. Stability means the change is recorded, not that it is avoided.

## The `CLAUDE.md` section after the first release

Until the first `--publish` nothing is published, and the section "Project stage: pre-release" in `CLAUDE.md` is the true one (owner decision 2026-11-14, `docs/plans/release-readiness.md`, 2d). The first PR after the first successful `--publish`, on the same day, replaces that section with this text:

> ## Project stage: released data, pre-release site
>
> Data releases (`data-<YYYY.MM.DD>`) are published and cited. The site is not public yet. Code, pages and the site's URLs still change in place, with no compatibility shims. What a release says about the data is fixed, by the rules of `docs/release-policy.md`:
>
> - A release never changes. A fix ships in the next main release.
> - When a change moves a value that any release has published, the next release's `changes.json` names it: table, key, column, old value, new value, reason. The commit still reports old and new values.
> - Stable keys keep their meaning (`docs/stable-ids.md`). A change to the export format, the store schema or the key version needs a `schema_changes` entry.
> - A change that makes a figure more correct goes in, however much it moves. Stability means it is recorded, not that it is avoided.
>
> When the site goes public, a second paragraph covers page URLs and the Daten page.

The same PR:
- changes "Review findings: fix now or defer" in `CLAUDE.md`: a correctness defect in a published release becomes a correction in the next main release;
- re-reads the two test comments that cite the pre-release rule (`tests/test_daten_page.py`, "Pre-release: no older manifest shape is rendered", and `tests/test_sitzungskalender.py`, "pre-release rule (no output moves)") and the sentence in `PRODUCT.md`, "Evidence on Hand", that calls the product pre-release;
- removes this section's first paragraph and the block quote, which have then been applied.

## What waits for the site

These parts of Q3 are site work of stage 2 and are tracked in TODOS.md, "Main and stable releases":
- both downloads on the Daten page, the newest main release and the newest stable one, with the last review date and the paragraph "Why main and stable can differ" above;
- each page naming the main release it was built from;
- the site showing the age of its data;
- the site's rebuild after an automatic main release ("Scheduled data-release workflow"; the release itself is built, `scripts/release_job.py`).
