## Project stage: pre-release

Nothing is published. No reader, citation, or downstream user depends on any current figure, ranking, URL, export format, or schema. Judge every decision on accuracy and quality alone: a change that shifts figures, renames fields, or reworks a whole feature costs only the work itself. Change things in place and drop the old shape rather than carrying compatibility shims or migration paths. When a fix moves a number, report the old and new values and why the new one is more correct.

This section holds until the first data release is published. The first PR after the first `--publish` replaces it with the section in `docs/release-policy.md`, which also says what main and stable releases are.

## Review findings: fix now or defer

During a review or a /gstack-ship run, fix now only correctness defects: a figure or row that is wrong or would move, a false statement or broken link in DATA.md, the site or other user-facing output, or a crash on input the code can actually receive. Record everything else in TODOS.md with enough context to act on later: cosmetic or wording-only output, test hygiene, code comments, latent issues no current input reaches, and defects that predate the change. From the second fix cycle of a /gstack-ship run on, defer anything that is not a correctness defect, so the run reaches its PR. The pre-release rule above decides how a fix is made, not whether a non-correctness finding is worth another review round.

## Review checklist

`docs/agents/review-checklist.md` holds the bug classes ship kept finding late, plus the replay and browser checks no diff review replaces. Apply it when you finish a change, at the start of `/gstack-ship`, in every `code-review`, in `/land`, and in `/gstack-review` inside ship; the file says how for each.

## Landing

`docs/agents/landing.md` holds what `/land` needs in this repo: the test steps, the diff review, the small-diff threshold, and the ship steps for a small diff. A branch `/land` handed over keeps its landing note in `$(git rev-parse --git-dir)/landing-note.md`; when `/gstack-ship` opens its PR, the body starts with that note under `## Landing note`.

## Skill routing

Route by request type:
- Product ideas/brainstorming → /gstack-office-hours
- Strategy/scope → /gstack-plan-ceo-review
- Architecture → /gstack-plan-eng-review
- New design system → /gstack-design-consultation; review a design plan → /gstack-plan-design-review
- Full review pipeline → /gstack-autoplan
- Bugs/errors → diagnosing-bugs
- QA/testing site behavior → /gstack-qa (fixes) or /gstack-qa-only (report)
- Diff review before landing → code-review; pre-PR ship review → /gstack-review
- Visual polish → /gstack-design-review
- Ship/deploy/PR → /gstack-ship or /gstack-land-and-deploy
- Backlog-ready spec/issue → /gstack-spec

## Agent skills

### Issue tracker

GitHub Issues (LucaAlv/open-parlament) hold specced work; TODOS.md holds gstack's small/deferred items. Before opening an issue, grep TODOS.md and promote the match (`→ #NN`) instead of duplicating. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `CONTEXT.md` + `docs/adr/`. See `docs/agents/domain.md`.

## graphify

This project can have a local knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships. The directory is gitignored and must be initialized on each machine.

Rules:
- For codebase questions, first run `graphify query "<question>"` when `command -v graphify` succeeds and graphify-out/graph.json exists; otherwise use source search. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` only when the CLI is available and the graph is initialized: `if command -v graphify >/dev/null 2>&1 && [ -f graphify-out/graph.json ]; then graphify update .; fi` (AST-only, no API cost). Otherwise skip graph maintenance.

To initialize on another machine, install the CLI with `uv tool install graphifyy` (or `pipx install graphifyy`; Python 3.10+ required), ensure `graphify` is on PATH, then run `graphify extract . --code-only` from the repository root. This creates graphify-out/graph.json using local AST extraction without an API key. For a full graph including documentation and semantic relationships, follow the [graphify setup guide](https://github.com/Graphify-Labs/graphify#install) and run `/graphify .` in your configured AI assistant.

## Design System
Read DESIGN.md before visual or UI work: it defines the fonts, colors, spacing, and
aesthetic direction. Ask the user before departing from it. When reviewing or QA-ing
UI, flag code that doesn't match DESIGN.md.
