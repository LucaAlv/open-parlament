## Project stage: pre-release

Nothing is published. No reader, citation, or downstream user depends on any current figure, ranking, URL, export format, or schema. Judge every decision on accuracy and quality alone: a change that shifts figures, renames fields, or reworks a whole feature costs only the work itself. Change things in place and drop the old shape rather than carrying compatibility shims or migration paths. When a fix moves a number, report the old and new values and why the new one is more correct.

This section holds until the first data release is published. The first PR after the first `--publish` replaces it with the section in `docs/release-policy.md`, which also says what main and stable releases are.

## Review findings: fix now or defer

During a review or a /gstack-ship run, fix now only correctness defects: a figure or row that is wrong or would move, a false statement or broken link in DATA.md, the site or other user-facing output, or a crash on input the code can actually receive. Record everything else in TODOS.md with enough context to act on later: cosmetic or wording-only output, test hygiene, code comments, latent issues no current input reaches, and defects that predate the change. The pre-release rule above decides how a fix is made, not whether a non-correctness finding is worth another review round.

Source: user, 2026-12-08: "fix the critical finding make sure the rest are in TODOS.md".

## Review checklist

`docs/agents/review-checklist.md` holds the bug classes ship kept finding late, the replay and browser checks no diff review replaces, and the independent review a large diff needs before `/gstack-ship`. Apply it when you finish a change, at the start of `/gstack-ship`, in every `code-review` or `/review`, and in `/land`; the file says how for each.

## Landing

`docs/agents/landing.md` holds what `/land` and `/open-pr` need in this repo: the test steps, the diff review, the small-diff threshold, and the ship steps. A branch `/land` judged keeps its landing note in `$(git rev-parse --git-dir)/landing-note.md`; whether `/open-pr` or `/gstack-ship` opens its PR, the body starts with that note under `## Landing note`.

## Skill routing

Route by request type:
- Product ideas/brainstorming → /office-hours
- Strategy/scope → /plan-ceo-review
- Architecture → /plan-eng-review
- Full review pipeline → /autoplan
- Bugs/errors → diagnosing-bugs
- Diff review before landing → code-review
- Visual design, critique or polish → /impeccable
- Land a finished branch → /land, which opens the PR; ship what a revert cannot undo → /gstack-ship
- Backlog-ready spec/issue → /to-spec or /to-tickets, which only the user can start

## Agent skills

### Issue tracker

TODOS.md is the main issue tracker: open work of every size goes there. GitHub Issues (LucaAlv/open-parlament) are for readers and contributors; the set written for them opens at the first data release. Before opening an issue, grep TODOS.md and promote the match (`→ #NN`) instead of duplicating. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `CONTEXT.md` + `docs/adr/`. See `docs/agents/domain.md`.

## Design System
Read DESIGN.md before visual or UI work: it defines the fonts, colors, spacing, and
aesthetic direction. Ask the user before departing from it. When reviewing or QA-ing
UI, flag code that doesn't match DESIGN.md.
