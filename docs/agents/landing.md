# Landing

The rules `/land` follows in this repo. `/land` takes a finished branch, checks and reviews it, then opens the PR for a small diff, or hands a large one over to `/gstack-ship`.

- **Tests:** every step of `.github/workflows/ci.yml` the diff can reach, run with the interpreter `AGENTS.md` names, because system `python3` is too old. Always run the compile step and the unit suite. Also run the browser check and the zero-network demo build when the diff touches the site or the build.
- **Diff review:** the built-in `code-review` skill at `high` on the branch. The fresh-eyes subagent gets `docs/agents/review-checklist.md`; under the threshold below, its small-diff rules apply.
- **Checks no diff review replaces:** the checklist section of that name. A diff that can move a figure gets the replay, and the landing note reports every moved figure with its old and new value. A worktree has no reference store, because `.context/` is gitignored. Take the replay's baseline from the main checkout's `.context/site` (the first path `git worktree list` prints), cloning it with `cp -cR` as the README recipe does.
- **Fix now or defer:** `CLAUDE.md`, "Review findings: fix now or defer". Deferred findings go to `TODOS.md`.
- **Small diff:** under 200 changed lines, the checklist's red-team threshold, counted without the bookkeeping files: `git diff --shortstat origin/main...HEAD -- . ':!VERSION' ':!CHANGELOG.md' ':!TODOS.md'`.
- **Ship steps**, for a small diff:
  1. **VERSION:** raise the base's version by MICRO (the fourth number) for under 50 changed lines, else by PATCH (the third number, with the fourth reset to 0), as `/gstack-ship` does. Another open PR may claim the same number; `/merge-prs` renumbers at merge.
  2. **CHANGELOG.md:** a new entry on top, `## [<version>] - <YYYY-MM-DD>`, shaped like the latest entry. It opens with a paragraph that says in plain language what a reader of the data or the site now meets differently, with the old and new value of every moved figure, or "No figure moves". Then come `### Added`, `### Changed` or `### Fixed` bullets, each with a bold lead a reader understands without the repo's coined terms.
  3. **TODOS.md:** record the finished item the way the file's header says finished items are recorded.
  4. **Commit** the three files as `v<version> <title>`, with the `Todo:` trailer.
  5. **Lint** the new changelog lines with `~/.claude/skills/gstack/bin/gstack-prose-lint CHANGELOG.md --base origin/main --gate`, and the PR body (written to a scratch file) with `gstack-prose-lint <file> --gate`. Rewrite each line it names until it prints `PROSE_LINT: ok`.
  6. **PR title:** `v<version> <title>`, in the plain language of the recent merged PRs.
- **Hand over to:** `/gstack-ship`. It runs the adversarial lenses and the docs audit that a large or high-stakes diff needs.
