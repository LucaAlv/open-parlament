# Release day: the first data release, step by step

These are the commands of the release day, in order, each with what a good result looks like and what to do when it fails. The rules behind them are in [the release policy](release-policy.md). Everything up to step 9 can be repeated and leaves nothing outside this computer. **Step 10 publishes, and a published version cannot be taken back or changed.**

Plan about three hours. The store gate (step 4) takes half an hour to an hour and needs nobody beside it.

**One rule for the whole day:** the gate, the export and the release must come from the same commit, and the commit must be on GitHub. So nothing is merged, committed, pulled or switched in this checkout between step 4 and step 10. A fix found after step 4 is merged first, and then the day starts again at step 1.

## Before the day

Each of these is a decision or a check only the owner can make. The release waits for all of them.

- [ ] Every pull request that should be in the release is merged. `TODOS.md`, "Roadmap to v1", stage 1, has nothing open that the owner wants in it.
- [ ] The version scheme stays calendar dates (`2027.01.15`). Another scheme is a change in `scripts/release_version.py`, and after the first release it is too late.
- [ ] The rule under `TODOS.md`, "The export format stays the same when a column gets a new code", is decided. "A nested reading changed to or from `own_words` moves the withheld word share without a changelog line" can wait for the second release, unless such a change should get a line in `CHANGES.md`: that needs a record in the first release.
- [ ] The processing record and the DPIA assessment are signed (`docs/legal/clinic-2026-11/`, papers 02 and 03; ADR 0003, amendment of 2026-12-14).
- [ ] The confidential form was opened from a GitHub account other than the owner's: `https://github.com/LucaAlv/open-parlament/security/advisories/new` shows „Worum geht es?“. One test report and one test e-mail arrived.

### Once, after the last merge that changes the store: mint the person registry anew

A store that was replayed many times keeps person keys of rows that are long gone, and the export would publish them. One build without a store issues them anew. It changes the address of most person pages, so it belongs before the first release and never after it. Do it after the replay that the last merged change needs; a replay after it keeps the new keys.

Tried on 2027-01-02 on a copy: 21 minutes, 7 requests to DIP, 20,932 of 643,025 rows of `person_bindings` gone and none added. No vote, Rede, Beitrag or Fakt changed, and one Rede moved to the right person (Christian Kühn).

```bash
rm -rf .context/mint .context/.mint.private && cp -cR .context/site .context/mint && cp -cR .context/.site.private .context/.mint.private && rm .context/mint/data/open-parlament.sqlite
```

```bash
"$(uv python find 3.13.18)" scripts/build_site.py --output-dir .context/mint --backfill-incomplete --enrich mp-roster --sleep 5; echo "exit $?"
```

```bash
"$(uv python find 3.13.18)" scripts/compare_store_values.py .context/site .context/mint --cohort all
```

```bash
for s in site mint; do sqlite3 -readonly ".context/$s/data/open-parlament.sqlite" "SELECT (SELECT COUNT(*) FROM documents WHERE document_type IS NULL), (SELECT COUNT(*) FROM documents WHERE title IS NULL), (SELECT COUNT(*) FROM documents WHERE origin_json = '[]'), (SELECT COUNT(*) FROM proceedings WHERE status IS NULL)"; done
```

**Good:** `exit 0`, the comparison names no changed vote, Rede or Fakt, and the last command prints the same line twice. A replay fills a gap in the cached DIP lists from the store before it, and a build without a store cannot, so a higher number in the second line is lost data. Then put the copy in place, and keep the old store until the release is out. No update or build may run meanwhile. If the command stops midway, run the remaining `mv` commands one by one:

```bash
mv .context/site .context/site-before-mint && mv .context/.site.private .context/.site-before-mint.private && mv .context/mint .context/site && mv .context/.mint.private .context/.site.private
```

**If not:** the store in use is unchanged until the last command. If DIP stops answering or the second line is higher, delete `.context/mint` and `.context/.mint.private` and try on another day.

## 1. Set up the terminal

Work in the main checkout, not in a worktree: the store, the MdB-Stammdaten and the DIP key (`.env.local`) are only there. Every later command uses the names set here, so stay in this one terminal window.

```bash
git switch main && git pull --ff-only && git status --short
```

```bash
export PYTHON="$(uv python find 3.13.18)"
```

```bash
V="$(scripts/publish_release.sh --next-version)"; R=".context/release-$V"; echo "$V $R"; git log --oneline -1
```

**Good:** `git status --short` prints nothing, and the last command prints a version with today's date (`2027.01.15 .context/release-2027.01.15`) and the newest commit of `main`.

**If not:** "cannot ask origin for its release tags" means GitHub did not answer: check the connection and run both lines again. A line from `git status` is a changed or new file: move it away or commit it through a pull request first. "Python 3.11 or newer is required" means `PYTHON` is not set in this window. If a new terminal window becomes necessary later, set `PYTHON` as above and type the same version by hand (`V=2027.01.15; R=".context/release-$V"`): after midnight `--next-version` prints another one.

## 2. Bring the store up to date

```bash
"$PYTHON" scripts/update_store.py run
```

**Good:** exit code 0, and the command prints "nothing to fetch" (it writes no new report then) or has updated the store. After an update, read "Before publishing" in `.context/store-update/report.md`: every line there is one that step 10 would refuse.

**If not:**
- *Held* (exit 3, or exit 0 with "still waits for a decision"): the report lists what to decide. An entry in a reviewed list is a commit, so it goes through a pull request; then start again at step 1.
- *Failed* (exit 2): the store is unchanged. "DIP stopped answering" or "timed out": the Bundestag's server is down, which happened for hours on 2026-12-28. Wait for it. Step 10 asks the same server and refuses without an answer, so a release needs a day on which it works.

## 3. Check that the README tells this store's figures

```bash
"$PYTHON" scripts/build_site.py --offline --output-dir .context/site
```

```bash
"$PYTHON" scripts/readme_coverage.py --exports-dir .context/site/data/exports --check
```

**Good:** both end with exit code 0. The build leaves „Angabe folgt.“ in Impressum and Datenschutz, because the release does not need the operator's details. Step 11, item 4, builds the site for the deploy.

**If not:** the check names the figures that differ. Run it with `--write` in place of `--check`, merge the changed `README.md` through a pull request, and start again at step 1. This comes before the gate because every commit after the gate costs a new gate.

## 4. Copy the store and run the gate on the copy

```bash
rm -rf "$R" ".context/.release-$V.private" "$R-gate.json" "$R-gate-scratch"
```

```bash
cp -cR .context/site "$R" && mkdir -p ".context/.release-$V.private" && cp .context/.site.private/mdb-stammdaten.* ".context/.release-$V.private/"
```

```bash
caffeinate -i "$PYTHON" scripts/validate_store_gate.py "$R" --receipt "$R-gate.json" > "$R-gate.log" 2>&1; echo "exit $?"
```

`caffeinate` keeps the Mac awake. Leave this checkout alone until the command ends, and close programs that need the processor or much memory: on 2026-12-28, beside other builds, it took 91 minutes. `tail "$R-gate.log"` in a second window shows how far it is.

```bash
"$PYTHON" -c "import json,sys; r=json.load(open(sys.argv[1])); print('all passed:', r['checks']['all_passed']); print('failed:', [n for n, ok in r['checks'].items() if not ok]); print('commit:', r['commit'][:12], ' today:', r['today'])" "$R-gate.json"
```

**Good:** `exit 0`, `all passed: True`, `failed: []`, and the commit of step 1. Then the work copies can go: `rm -rf "$R-gate-scratch"`.

**If not:**
- The printed names say which check failed, and the receipt holds the details under the same subject. A failed check is a finding about the store or the code: no release today. Write it into `TODOS.md` as P1.
- `code_unchanged_during_run` alone: a file under `scripts/` was written during the run. Start this step again.
- No receipt at all: the gate stopped. The reason is at the end of `$R-gate.log`; "No space left on device" needs about 10 GB free.

## 5. Export the release from the checked copy

```bash
TODAY="$("$PYTHON" -c "import json,sys; print(json.load(open(sys.argv[1]))['today'])" "$R-gate.json")"; "$PYTHON" scripts/build_site.py --offline --output-dir "$R" --data-tag "$V" --today "$TODAY"; echo "exit $?"
```

`--today` is the day of the gate. With another one the build may rewrite the store, and the receipt no longer fits it.

**Good:** `exit 0`, and the file `$R/data/exports/datenstand.json` names the version: `grep -m1 '"tag"' "$R/data/exports/datenstand.json"`.

**If not:** "was not exported: the build started at commit …" means that the checkout moved. Start again at step 1. Any other "release … was not exported" names its reason; nothing is lost, and step 5 can be repeated after the cause is gone.

## 6. Compare with CPP-BT

CPP-BT is another project's corpus of the same speeches. `CPP_BT` is the newest `CPP-BT_<date>_DE_CSV_Reden_Metadaten.zip` ([Zenodo](https://doi.org/10.5281/zenodo.4542661)); the owner's copy lies in `~/agent-runs/t4/cpp-bt/`.

```bash
CPP_BT="$(ls ~/agent-runs/t4/cpp-bt/CPP-BT_*_DE_CSV_Reden_Metadaten.zip | tail -1)"; "$PYTHON" scripts/compare_cpp_bt.py --export "$R/data/exports/$("$PYTHON" -c "import json,sys; m=json.load(open(sys.argv[1])); print(m['generation']+'/'+m['files'][0]['name'])" "$R/data/exports/datenstand.json")" --xml-dir "$R/data/xml" --cpp-bt "$CPP_BT" --out "$R-cpp-bt.tsv"; echo "exit $?"
```

```bash
grep -E '^ids_only_ours|read_by_hand' "$R-cpp-bt.tsv" | grep -v "$(printf '\tratio\t')"
```

**Good:** `exit 0`, `ids_only_ours` is 0, and no other line is printed. The command leaves out the `ratio` rows (1,699 on 2026-12-28): they compare word counts, are a lead and no error, and belong to the review of the release.

**If not:** each printed row is a difference that nobody has explained. Read it in the protocol. An error of ours stops the release (a P1 entry in `TODOS.md`). A difference that is right, such as a spelling, goes into `scripts/cpp_bt_known_differences.tsv` with its reason; that is a commit, so it can also wait for the review of the release (`docs/release-review.md`, step 4), as long as our value is the right one. If the zip is missing, download it first: the comparison belongs to the gate before the first release (`TODOS.md`, "Coverage gate before the first data release"), and no script checks that it ran.

## 7. Dry run

```bash
rm -rf "release/data-$V"
```

```bash
scripts/publish_release.sh --exports-dir "$R/data/exports" --output-dir release --initial --gate-receipt "$R-gate.json" | tee "$R-dry-run.log"
```

**Good:** the output names the version and the release directory `release/data-<version>`, says "dry run: nothing was published.", and ends with the step to publish. This prints nothing:

```bash
grep 'would refuse' "$R-dry-run.log"
```

The output also holds a very long `gh release create` line "for information only". Skip it and never run it by hand, because it skips the checks. The command printed last is the one of step 10 with absolute paths.

**If not:** each `--publish would refuse:` line says what is missing.
- *vote links* or *sittings*: that is work on the store. Do it, then start again at step 1.
- *store gate*: the receipt does not fit. Step 4 or 5 ran at another commit or date; start again at step 4.
- *cannot ask origin*: GitHub did not answer. Check the connection and run this step again.
- `error: … already exists`: a tag of this version is in this clone. The message says how to look at it.
- `error: --initial, but origin holds the data tags …`: GitHub already has a data tag, from a release or from a failed try. The message says how to tell.
- `error: the texts of this release hold what may not be published`: the message names each file, line and rule. Correct the source through a pull request and start again at step 1.

## 8. Read what will be public

```bash
(cd "release/data-$V" && shasum -a 256 -q -c SHA256SUMS && echo "checksums fit"; ls | wc -l; du -sh .)
```

```bash
gunzip -c "release/data-$V"/*.gz | grep -a -c "$HOME"; grep -l "$HOME" "release/data-$V"/*.json "release/data-$V"/*.md
```

```bash
open "release/data-$V/CHANGES.md" "release/data-$V/DATA.md"
```

**Good:** the first command prints "checksums fit", then the number of files and their size (59 files and about 600 MB on 2026-12-28); the second prints `0` and no file name (no path of this computer is in the files). `CHANGES.md` is the text of the release page. Read it as a stranger would: the version, the number of Plenarprotokolle and Abstimmungen, the pointer to `LICENSE-DATA.md` for the licence, the two ways to send a confidential request.

**If not:** no wording can be fixed by hand here, since every file is generated and checked. Fix the source through a pull request and start again at step 1.

## 9. Last look

```bash
git status --short; git fetch origin && git log --oneline -1 origin/main && git log --oneline -1; gh auth status; date
```

**Good:** no changed file, both commits are the one of step 1, `gh` is logged in to the account that owns the repository, and it is still the day of step 7. And no authority inquiry, no removal request that the takedown path cannot meet and no objection from the Bundestag is open: each of them stops a release (ADR 0003, "What would reverse this"), and no script checks it.

**If not:** after midnight, run step 7 again (the version may keep yesterday's date; only the release directory is made anew). If `origin/main` has moved on, that is fine as long as this checkout has not: the release cites the commit that was checked.

## 10. Publish

Only the owner runs this. It uploads about 600 MB and creates the tag `data-<version>` and the release. It cannot be undone: somebody may have downloaded the files a minute later.

```bash
scripts/publish_release.sh --exports-dir "$R/data/exports" --output-dir release --initial --gate-receipt "$R-gate.json" --publish
```

**Good:** the last line starts with `published:`.

**If not:**
- "--publish refused" or "cannot read from DIP": nothing was uploaded. The message says why; when DIP does not answer, run the same command again later the same day. "which sittings it lists now" with a new sitting means that the Bundestag published one since step 2: start again at step 1.
- "gh release create failed": something may have arrived. Look first: `gh release view "data-$V" --repo github.com/LucaAlv/open-parlament`. If there is no release, or it is a draft, remove what is left with the commands the message names, and run step 10 again. If the release is published, even with files missing, do not delete it, whatever the message says: somebody may have it already. Cut a new version instead.

## 11. After publishing, on the same day

1. Download the files once as a reader would, and check them:

   ```bash
   mkdir "$R-check" && gh release download "data-$V" --dir "$R-check" && (cd "$R-check" && shasum -a 256 -q -c SHA256SUMS && echo "checksums fit")
   ```

   Good: "checksums fit".
2. Open the pull request that `docs/release-policy.md` describes under "The `CLAUDE.md` section after the first release". From now on a moved figure is a correction.
3. Keep `$R`, `$R-gate.json`, `$R-cpp-bt.tsv` and `release/data-<version>`: the review of the release reads them (`docs/release-review.md`). Copy the CPP-BT result to `docs/release-reviews/<version>-cpp-bt.tsv` with that review.
4. With the next deploy, not necessarily today, build the site so that its Daten page links to the files of the release (README.md, section 7, "Download links"). The site works without it until then:

   ```bash
   "$PYTHON" scripts/build_site.py --offline --data-manifest "release/data-$V/datenstand.json" --data-base-url "https://github.com/LucaAlv/open-parlament/releases/download/data-$V/" --operator-file /path/to/operator.json
   ```

   ```bash
   grep -l data-operator-missing .context/site/impressum.html .context/site/datenschutz.html
   ```

   Good: the build ends with exit code 0 and the second command prints nothing. Put the path of your own operator file into the first. The operator file holds the name, address and hosting details for Impressum and Datenschutz (`docs/project-documentation.md`, "Operator file"). Without it the build succeeds too, but it writes „Angabe folgt.“ into both pages, and the deploy refuses the site. The same goes for every later build of `.context/site`, so build it right before the deploy.

   The dry run printed this command after "once published, build the site with:", but with `--output-dir "$R"` and without the operator file. Leave `--output-dir` out: `$R` stays as the gate checked it, and the deploy sends `.context/site`.
5. Open the issues for readers and contributors. `docs/release-day-issues/README.md` says what to check first and holds the milestones. `DATA.md` links the label `data-quality`, so do this the same day:

   ```bash
   gh label create data-quality --description "A published figure, row or label that is wrong or missing" --color D93F0B
   ```

   ```bash
   for f in docs/release-day-issues/data-quality/*.md; do tail -n +3 "$f" | gh issue create --title "$(sed -n '1s/^# //p' "$f")" --label data-quality --body-file - || break; done
   ```

   ```bash
   for f in docs/release-day-issues/contributor/*.md; do tail -n +3 "$f" | gh issue create --title "$(sed -n '1s/^# //p' "$f")" --label "good first issue" --body-file - || break; done
   ```

   ```bash
   gh api repos/LucaAlv/open-parlament/milestones -f title="Website" -f description="The public site: find a sitting, a person, a law or a vote, and see where each figure comes from."
   gh api repos/LucaAlv/open-parlament/milestones -f title="Further analyses" -f description="Terms over time, reactions in the chamber, and participation in roll-call votes."
   gh api repos/LucaAlv/open-parlament/milestones -f title="Before 2013" -f description="Wahlperioden 1 to 17, which the Bundestag does not publish as structured files."
   ```

   Good: one link for each file, and an answer with the title for each milestone. If a loop stops, open only the files after the last link. Then put `→ #NN` in place of the `TODOS.md` entries they cover.
