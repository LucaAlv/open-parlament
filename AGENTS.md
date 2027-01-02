# Agent instructions

## Testing

Use Python 3.11 or newer. Run `python3 -m unittest discover -s tests` from the repository root. Tests live in `tests/` and use Python's standard-library unittest framework with local fixtures. The suite does not require network access.

Some tests also read the XML and reports of the reference store in the main checkout's `.context/site`, which every worktree finds, and skip on a machine without one or with a store of only a few sittings. `OPEN_PARLAMENT_REFERENCE_STORE=<output directory>` points them at another store; a directory without a store fails the run.

See CONTRIBUTING.md and `.github/workflows/ci.yml` for the development and CI checks.

`tests/test_code_rules.py` holds code rules for `scripts/`: how SQLite is opened, absent vs zero, who may query the Reden (`scripts/reden.py`) and the person registry (`scripts/person_registry.py`), where a Personenkennung is built (`scripts/derive.py`), and import layers. When one fails, its message says why the rule exists and how to fix the cause. Fix the cause. The `or_zero` baseline in `tests/code_rules_baseline.json` only shrinks. A `nullable_comparisons` entry is right only when its reason is true of the code, so a reviewer can check it.

On this macOS machine, system `python3` is 3.9; use uv's CPython: `uv run --python 3.13.18 python -m unittest discover -s tests` (3.11.18 is installed too, for the supported floor).

## Claude reviews

Claude's review runner can report an authentication failure inside the sandbox even when the user is logged in. Before declaring Claude reviews unavailable or asking the user to log in again, retry the same runner outside the sandbox using the normal escalation/approval mechanism. Verified on 2026-10-28: the sandboxed smoke test failed authentication; the same invocation outside the sandbox completed successfully.
