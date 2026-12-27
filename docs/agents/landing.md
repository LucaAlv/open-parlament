# Landing

The rules `/land` and `/open-pr` follow in this repo. `/land` has a finished branch judged and fixed in a clean context, then `/open-pr` opens its PR, whatever the size of the diff. A branch goes to `/gstack-ship` only when a revert would not undo it, or when its brief says that the user ships it.

Source: user, 2026-12-11: "Yes, build it", to a plan that named these rules and the 200-line limit; 2026-12-27: "yes, go ahead", to splitting `/land` into a judge and a short ship step, with `/gstack-ship` kept for what a revert cannot undo.

Source: user, 2026-12-11: "Yes, build it", to a plan that named these rules and the 200-line limit.

- **Tests:** every step of `.github/workflows/ci.yml` the diff can reach, run with the interpreter `AGENTS.md` names, because system `python3` is too old. Always run the compile step and the unit suite. Also run the browser check and the zero-network demo build when the diff touches the site or the build.
- **Diff review:** the built-in `code-review` skill at `high` on the branch, whatever its size. A diff that is not small also gets the Codex pass of `docs/agents/review-checklist.md`, "Independent review". The fresh-eyes subagent gets the same checklist, whose small-diff rules apply to a small diff.
- **Checks no diff review replaces:** the checklist section of that name. A diff that can move a figure gets the replay, and the landing note reports every moved figure with its old and new value. A worktree has no reference store, because `.context/` is gitignored. Take the replay's baseline from the main checkout's `.context/site` (the first path `git worktree list` prints), cloning it with `cp -cR` as the README recipe does.
- **Fix now or defer:** `CLAUDE.md`, "Review findings: fix now or defer". Deferred findings go to `TODOS.md`.
- **Small diff:** as the checklist defines it under "Small diffs", with the command that counts it. It decides how much review a diff gets, not who opens the PR.
- **A revert does not undo:** publishing a data release, uploading the site, or anything else that readers may already have fetched or cited.
- **Ship steps**:
  1. **VERSION:** raise the base's version by MICRO (the fourth number) for under 50 changed lines, else by PATCH (the third number, with the fourth reset to 0), as `/gstack-ship` does. Another open PR may claim the same number; `/merge-prs` renumbers at merge.
  2. **CHANGELOG.md:** a new entry on top, `## [<version>] - <YYYY-MM-DD>`, shaped like the latest entry. It opens with a paragraph that says in plain language what a reader of the data or the site now meets differently, with the old and new value of every moved figure, or "No figure moves". Then come `### Added`, `### Changed` or `### Fixed` bullets, each with a bold lead a reader understands without the repo's coined terms.
  3. **TODOS.md:** record the finished item the way the file's header says finished items are recorded.
  4. **Commit** the three files as `v<version> <title>`, with the `Todo:` trailer.
  5. **Lint** the new changelog lines with `~/.claude/skills/gstack/bin/gstack-prose-lint CHANGELOG.md --base origin/main --gate`, and the PR body (written to a scratch file) with `gstack-prose-lint <file> --gate`. Rewrite each line it names until it prints `PROSE_LINT: ok`.
  6. **PR title:** `v<version> <title>`, in the plain language of the recent merged PRs.
- **Hand over to:** `/gstack-ship`, for the two kinds of branch named at the top; every other branch goes to `/open-pr`. The independent review is done before either.
