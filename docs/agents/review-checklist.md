# Pre-ship review checklist

The bug classes `/gstack-ship` kept finding between v0.6 and v0.26 after earlier review sessions had passed the branch.

## When and how to apply it

- **Build session:** when you finish a change, before handing it to `/gstack-ship`.
- **`/land`:** its judge runs the checks no diff review replaces that the diff can reach, and a fresh-eyes subagent answers the diff classes.
- **`mattpocock-skills:code-review`:** run it as a third sub-agent beside Standards and Spec. Paste this file into its prompt and let it report class by class, without the 400-word cap.
- **Start of `/gstack-ship`:** if the "Checks no diff review replaces" or the "Independent review" below have no result that covers this branch's tip, run them before ship's own steps.
- **`/review`:** apply every class to the branch's diff.
- **Fix commits:** apply only class 13 to a commit that fixes a review finding.

Done means every class below is either answered for this diff, with the file and line that answers it, or marked not touched by the diff. A class answered "probably fine" is not answered.

`tests/test_code_rules.py` enforces parts of classes 1 and 5, and the import layers, on every test run. A class it covers is answered by a green run for those parts. Review a diff that changes the file's `SQLITE_OPENERS`, `GROUPS`, `LAYERS` or `KNOWN_CYCLES`, or adds to `tests/code_rules_baseline.json`, as an architecture change: check each new `nullable_comparisons` reason against the code. The `or_zero` baseline only shrinks.

**Small diffs** have under 200 changed lines, counted without the bookkeeping files. Commit everything that will ship, then run `git diff --shortstat origin/main...HEAD -- . ':!VERSION' ':!CHANGELOG.md' ':!TODOS.md'`; a branch stacked on another one names that branch in place of `main`, here and in the Codex pass. Small diffs answer only the classes whose trigger the diff hits, with no list of untouched ones, and need no Codex pass. A diff that changes only documentation answers class 11 alone. Ship's small-fix runs have logged no findings, so the full pass there costs more than it finds.

## Diff classes

1. **Sibling path.** A new guard, refusal or invariant was added to one entry point. Grep every other caller and write path that reaches the same state, and state why each is covered: online, `--offline`, `--repersist`, facts engine, release script. _Example: `run_facts_engine` skipped the distribution-copy refusal that `persist_store.connect` applies (PR #91)._ Enforced for SQLite opens: only the openers in `SQLITE_OPENERS` may call `sqlite3.connect`, and only `persist_store.connect` writes to an existing database. Every other guard still needs the grep.

2. **Stale beats fresh.** A carry-forward, cache or merge can restore an old value over a freshly computed one, or a refetch replaces a record whole and drops fields the old one had. When the fresh value is absent or different, decide whether that means missing data or a changed truth. _Example: `carry_forward_vote_provenance` reverted parser fixes (PR #73). A refetched Vorgang once replaced the cached record whole and dropped its titel (fixed 2026-11-17)._

3. **Order and history.** Output must depend only on the current inputs. Look for dict order, first occurrence wins, or a previously stored row (bindings, durable merges) that a fresh build would not have. _Example: order-dependent `person_registry._fold` (PR #89); `registry.bind` kept old bindings, so a replay gave 154,015 vote_members where a fresh build gave 154,078._

4. **One key, one function.** Every identity key (vote id, person id, document number, profile URL) is defined by exactly one function that parser, persist, SQL and renderer all use. Try blank, `None`, duplicate and URL-shaped values. _Example: `derive.vote_identity` used the raw id, persist the cleaned one, and `None` became `"None"`; an Abstimmung-page link stored as profile URL folded 63 rows in 11 votes into one person per vote._

5. **Absent vs zero.** For every new query or aggregate, work through NULL, zero rows, a real zero and a missing source. SQL `= ?` never matches NULL (`IS ?`); `x or 0` turns unknown into zero. _Example: NULL `page_quadrant` silently broke citations, and a zero-debut week was dropped from the baseline (9edb6a5)._ Enforced: no new `or 0`, and no `= ?` / `!= ?` on a store column that can be NULL without a listed reason. Zero rows, aggregates and a missing source still need review.

6. **Derived columns.** When a merge or migration touches stored counts, list every column and page rule derived from them and recompute each. Page logic and SQL logic must count the same way. _Example: `_repoint_party` merged `vote_fractions` but left `leading_vote` stale (9edb6a5)._

7. **Neighbour binding.** A matcher that uses text proximity, a normalized title or a tolerance can bind the adjacent vote, Vorgang or document. Name the proof of identity (number, tally) and what happens when it is absent; refuse on a proven mismatch only. A vote's document number need not appear in its outcome text, so its absence proves nothing. Run the matcher over all real votes and the fixtures and report false-positive and false-negative counts. _Example: a tally-less neighbouring decision stealing the official badge (TODOS P1)._

8. **Hostile text.** Every new scanner, regex or truncation of source text gets adversarial strings: unbalanced quotes, partial entities, the cut boundary, very long runs. Time them. This applies to the fix too. _Example: the charref fix e3028b2 crashed `int()` on more than 4,300 zeros._

9. **Input shape.** Every new CLI flag, JSON file, URL or id that reaches a path, a DIP request or a label gets null, wrong type, blank, `..`, backslash, userinfo and over-long values. Each must end in a clear refusal, never a traceback or silent acceptance. _Example: a `--previous-manifest` of JSON `null` once labelled the release "Erste Veröffentlichung"; `previous_manifest_problem` in `scripts/publish_release.py` now refuses anything that is not an object holding the fields the changelog reads._

10. **Interrupted run.** For each write, rename, swap or cleanup, state what is left on disk if the process stops right after it. Check that no cleanup runs in a mode that keeps no new output (`--offline`, missing store). _Example: `write_facts_pages` deleted the previous build's pages after a `--no-persist` run (6578a1a)._

11. **Claims.** For every new or changed sentence in DATA.md, the codebook, recipe texts, UI copy, the CHANGELOG or the PR body, cite the code line that makes it true. Where the sentence states a figure, also cite the real-store value. Check each table separately; a rule that holds for one table is not proof for another. When DATA.md or `docs/data-methods.md` changed, audit every touched definition against the writing code before any other review. _Example: this ended the codebook loop of PR #121, where 20 false statements were fixed in one commit (16a3509) and review then converged in 2 cycles._

12. **Loop cost.** Work done per vote, receipt or person inside a render or persist loop gets measured on the reference store's full data. Count its `votes` and `vote_members` there rather than assuming a size.

13. **Last commit.** After every fix, diff the fix commit against its tests, TODOS.md and the PR body, and run the sibling-path class on the fix itself. _Example: the charref fix in class 8._

## Independent review

A diff of 200 changed lines or more, counted as for "Small diffs" above, gets two reviews before its PR opens (user, 2026-12-26: "code-review + Codex"; 2026-12-27: "the codex reviews were usually worth it"). Run each once, on the finished branch:

1. The built-in `code-review` skill at `high`.
2. One Codex pass: `git fetch origin`, then `codex review --base origin/main` in the background, with its output in a file: it prints its whole run, and the findings stand at the end. If Codex cannot run, name the missing pass in the landing note or the PR body.

`/land`'s judge runs both in its review step. A branch that goes to `/gstack-ship` without `/land` gets both before ship's own steps. Put the result of each, with the commit it read, in the landing note or the PR body. Commits after that one are covered if they fix review findings, merge the base, touch the bookkeeping files alone, or are what `/open-pr` adds: doc corrections, which answer class 11, and tests, which change no shipped code; after any other commit, run both again.

They have to run here because `/open-pr` does not review code, and since gstack 1.115 `/gstack-ship` gives a change that a revert can undo only tests, a scan for loosened checks, and CI. For harm a revert cannot undo it still asks for a second look on the open PR; that comes on top of these two. The Codex pass is the one that pays most: in this repo's gstack review logs up to 2026-12-26, the second model raised about two thirds of the critical findings (62 of 95, by the reviewers' own severities).

## Checks no diff review replaces

Run these before the PR opens whenever the diff can reach them:

- **Figures:** replay the change with the README recipe "Validate a data correction" (a `cp -cR` baseline of `.context/site`, the change applied to a second copy, `scripts/compare_store_values.py`) and report the figures that moved, with old and new values (CLAUDE.md pre-release rule). Diff reviews have missed figure bugs that only a replay showed: the stale `registry.bind` bindings in class 3 surfaced as a replay count that differed from a fresh build.
- **Fresh vs incremental:** a from-scratch build and an incremental build give identical CSVs and pages.
- **Inline JS and layout:** open the page in a browser and click through it, at 375px and in dark mode. String-assertion tests missed that a running smooth scroll made Chrome drop 13 of 17 rapid sidebar clicks; a live DevTools check caught it (PR #72).
- **Python patch level:** html.parser behaviour changed in 2025 patch releases. CI installs the newest patch of 3.11, 3.12 and 3.13, so the local suite has to run on the same 3.13 patch: the one `AGENTS.md` names (3.13.18 there and in CI on 2026-12-27). When CI's setup-python step reports a newer one, raise it in `AGENTS.md` and run the suite on it.

## Settled, do not re-file

- DIP plenarprotokoll API order is datum-desc (measured).
- The D10 `protocol_acquisition` completeness gap is known and tracked as an open item (TODOS.md "Persist per-sitting acquisition state in the store"); it is not a new finding.
- OUTPUT spellings that differ only in case share one writer lock on macOS: `person_registry.private_dir` names the lock directory from the spelling, and the case-insensitive file system resolves both spellings to one directory.
- Pregate flags in this repo are mostly false positives: `key` identifiers, bare numbers, `u:p@` test URLs, and the gstack-redact phone rule on large numeric literals. Check the matched text before acting on one.
