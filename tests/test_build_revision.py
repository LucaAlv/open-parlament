"""The cited build revision, against real git in temporary repositories."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import build_revision as rev


def git(repo: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True).stdout.strip()


def make_repo(files: dict[str, str]) -> Path:
    repo = Path(tempfile.mkdtemp())
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@example.org")
    git(repo, "config", "user.name", "t")
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    return repo


class ResolveCommitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = make_repo({"a.txt": "one\ntwo\nthree\n", "docs/b.md": "text\n"})
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)

    # Value: protects=a clean tree is cited by the first 12 hex digits of HEAD, whatever core.abbrev says; fails_when=the length floats with git config or an ambiguous short id; why_new=--short=12 can return more than 12 digits; seam=resolve_commit; no_claim=dirty trees
    def test_clean_tree_is_the_twelve_digit_head_prefix(self) -> None:
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(rev.resolve_commit(self.repo), head[:12])
        git(self.repo, "config", "core.abbrev", "4")
        self.assertEqual(rev.resolve_commit(self.repo), head[:12])

    # Value: protects=touching a tracked file without changing it does not make the revision dirty; fails_when=diff-index reports stat-dirty files; why_new=plumbing diff-index skips porcelain's stat refresh; seam=resolve_commit; no_claim=content changes
    def test_touched_but_unchanged_file_is_clean(self) -> None:
        os.utime(self.repo / "a.txt", (1, 1))
        self.assertRegex(rev.resolve_commit(self.repo), r"^[0-9a-f]{12}$")

    # Value: protects=no clean commit is cited while git is told to look away from a file: an edit there would go into an
    #   export that names a commit without it; fails_when=assume-unchanged or skip-worktree hides an edit and the revision
    #   reads as clean, or two such edits share one revision; why_new=TODOS, release pipeline item 11; seam=resolve_commit
    def test_a_file_git_is_told_to_ignore_leaves_the_revision_unverified(self) -> None:
        clean = rev.resolve_commit(self.repo)
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag):
                git(self.repo, "update-index", f"--{flag}", "a.txt")
                revisions = []
                for text in ("one\nTWO\nthree\n", "one\nTWO\nthree and four\n"):
                    (self.repo / "a.txt").write_text(text, encoding="utf-8")
                    revisions.append(rev.resolve_commit(self.repo))
                    self.assertRegex(revisions[-1], rf"^{clean}-unverified-[0-9a-f]{{8}}$")
                self.assertNotEqual(*revisions)
                (self.repo / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
                git(self.repo, "update-index", f"--no-{flag}", "a.txt")
                self.assertEqual(rev.resolve_commit(self.repo), clean)

    # Value: protects=the same edit gives the same revision whatever the reader's git config or inherited GIT_* variables say; fails_when=colour, prefix, abbrev, algorithm, external-diff settings or GIT_DIR/GIT_INDEX_FILE change the hash; why_new=resolve_commit hashed the bytes of a porcelain diff; seam=resolve_commit; no_claim=the hash value itself
    def test_same_edit_same_revision_under_hostile_git_config(self) -> None:
        (self.repo / "a.txt").write_text("one\nTWO\nthree\n", encoding="utf-8")
        baseline = rev.resolve_commit(self.repo)
        self.assertRegex(baseline, r"^[0-9a-f]{12}-dirty-[0-9a-f]{8}$")
        other = make_repo({"x": "elsewhere\n"})
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        for key, value in (
            ("color.ui", "always"),
            ("diff.noprefix", "true"),
            ("diff.mnemonicPrefix", "true"),
            ("core.abbrev", "4"),
            ("diff.algorithm", "patience"),
            ("diff.context", "9"),
            ("diff.external", "false"),
            ("diff.renames", "copies"),
        ):
            git(self.repo, "config", key, value)
        hostile_env = {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other), "GIT_INDEX_FILE": str(other / "no-such-index")}
        with mock.patch.dict(os.environ, hostile_env):
            self.assertEqual(rev.resolve_commit(self.repo), baseline)

    # Value: protects=different edits give different revisions, and a staged edit counts as an edit; fails_when=two edits share a suffix or the index hides one; why_new=the cache key and DATA.md cite this suffix; seam=resolve_commit; no_claim=untracked files
    def test_different_edits_give_different_revisions(self) -> None:
        (self.repo / "a.txt").write_text("one\nTWO\nthree\n", encoding="utf-8")
        first = rev.resolve_commit(self.repo)
        (self.repo / "a.txt").write_text("one\ntwo\nTHREE\n", encoding="utf-8")
        second = rev.resolve_commit(self.repo)
        self.assertNotEqual(first, second)
        git(self.repo, "add", "a.txt")
        self.assertEqual(rev.resolve_commit(self.repo), second)

    # Value: protects=a diff git cannot produce in time still gives a revision that moves with edits, and never one a release accepts; fails_when=the fallback is a constant or passes the release gate; why_new=a timeout gave the constant -unverified; seam=resolve_commit; no_claim=timeout length
    def test_timeout_fallback_moves_with_edits_and_is_not_a_release_revision(self) -> None:
        real_run = subprocess.run

        def slow_diff(command, *args, **kwargs):
            if "diff-index" in command:
                raise subprocess.TimeoutExpired(command, 30)
            return real_run(command, *args, **kwargs)

        with mock.patch.object(rev.subprocess, "run", side_effect=slow_diff):
            clean = rev.resolve_commit(self.repo)
            (self.repo / "a.txt").write_text("one\nTWO\nthree\n", encoding="utf-8")
            first = rev.resolve_commit(self.repo)
            (self.repo / "a.txt").write_text("one\ntwo\nTHREE!\n", encoding="utf-8")
            second = rev.resolve_commit(self.repo)
        for value in (clean, first, second):
            self.assertRegex(value, r"^[0-9a-f]{12}-unverified-[0-9a-f]{8}$")
            self.assertFalse(rev.is_release_revision(value))
        self.assertNotEqual(first, second)
        self.assertNotEqual(clean, first)

    # Value: protects=deleting a tracked file makes the revision dirty (differently from an edit) and blocks the input gate, and when git cannot diff, the unverified fallback skips the deleted file and still moves; fails_when=a deletion leaves the revision clean, or the fallback crashes on or ignores a tracked file missing from the tree; why_new=only edits were tried, and _stat_digest's deleted-file branch and its no-git result were never reached; seam=resolve_commit; no_claim=renames or untracked files
    def test_a_deleted_tracked_file_is_an_edit_and_the_fallback_survives_it(self) -> None:
        head = git(self.repo, "rev-parse", "HEAD")[:12]
        (self.repo / "a.txt").write_text("one\nTWO\nthree\n", encoding="utf-8")
        edited = rev.resolve_commit(self.repo)
        git(self.repo, "checkout", "--", "a.txt")
        (self.repo / "docs/b.md").unlink()
        deleted = rev.resolve_commit(self.repo)
        self.assertRegex(deleted, rf"^{head}-dirty-[0-9a-f]{{8}}$")
        self.assertNotEqual(deleted, edited)
        git(self.repo, "checkout", "--", "docs/b.md")
        # the release input gate is the same: a deleted input blocks, it is not skipped
        (self.repo / "docs/b.md").unlink()
        self.assertRegex(rev.authored_inputs_problem(self.repo, ("a.txt", "docs/b.md")), r"^differ from HEAD: docs/b\.md$")
        (self.repo / "docs/b.md").unlink(missing_ok=True)
        real_run = subprocess.run

        def no_diff(command, *args, **kwargs):
            if "diff-index" in command:
                raise subprocess.TimeoutExpired(command, 30)
            return real_run(command, *args, **kwargs)

        def no_diff_no_listing(command, *args, **kwargs):
            if "ls-files" in command:
                raise subprocess.TimeoutExpired(command, 10)
            return no_diff(command, *args, **kwargs)

        with mock.patch.object(rev.subprocess, "run", side_effect=no_diff):
            gone = rev.resolve_commit(self.repo)
            (self.repo / "docs/b.md").write_text("text\n", encoding="utf-8")
            os.utime(self.repo / "docs/b.md", (1, 1))
            back = rev.resolve_commit(self.repo)
        self.assertRegex(gone, rf"^{head}-unverified-[0-9a-f]{{8}}$")
        self.assertNotEqual(gone, back)
        with mock.patch.object(rev.subprocess, "run", side_effect=no_diff_no_listing):
            self.assertEqual(rev.resolve_commit(self.repo), f"{head}-unverified")
        self.assertFalse(rev.is_release_revision(f"{head}-unverified"))

    # Value: protects=no usable git means no revision, not a crash; fails_when=a non-repository directory or a missing git binary raises; why_new=local builds run from source archives; seam=resolve_commit; no_claim=message text
    def test_no_repository_or_no_git_gives_none(self) -> None:
        plain = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, plain, ignore_errors=True)
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(plain.parent)}):
            self.assertIsNone(rev.resolve_commit(plain))
        with mock.patch.object(rev.subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertIsNone(rev.resolve_commit(self.repo))

    # Value: protects=only a bare 12-digit id passes the release gate; fails_when=a dirty, unverified, short, long, upper-case or empty revision is accepted; why_new=the gate looked only for a hyphen; seam=is_release_revision; no_claim=whether the id exists
    def test_release_gate_accepts_only_a_bare_twelve_digit_id(self) -> None:
        self.assertTrue(rev.is_release_revision("0123456789ab"))
        for bad in (None, "", "abc123", "0123456789abc", "0123456789AB", "0123456789ab-dirty-01234567", "0123456789ab-unverified", "0123456789ab\n", 123456789012, b"0123456789ab", ["0123456789ab"]):
            with self.subTest(bad=bad):
                self.assertFalse(rev.is_release_revision(bad))
        self.assertEqual(rev._RELEASE_REVISION_RE.pattern, "[0-9a-f]{%d}" % rev.REVISION_LENGTH)

    # Value: protects=a dirty revision does not move with the reader's blank-line, prefix or submodule diff settings; fails_when=one of those settings is left unpinned and changes the patch bytes; why_new=_PINNED_CONFIG lacked them (release item 8); seam=resolve_commit; no_claim=release revisions (bare commits, never hashed)
    def test_same_edit_same_revision_under_more_diff_settings(self) -> None:
        repo = make_repo({"a.txt": "one\n\ntwo\n\nthree\n", "run.sh": "echo\n"})
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        (repo / "a.txt").write_text("one\n\nTWO\n\nthree\n", encoding="utf-8")
        os.chmod(repo / "run.sh", 0o755)
        baseline = rev.resolve_commit(repo)
        self.assertRegex(baseline, r"^[0-9a-f]{12}-dirty-[0-9a-f]{8}$")
        for key, value in (
            ("diff.suppressBlankEmpty", "true"),
            ("diff.srcPrefix", "x/"),
            ("diff.dstPrefix", "y/"),
            ("diff.ignoreSubmodules", "all"),
        ):
            with self.subTest(key=key):
                git(repo, "config", key, value)
                self.assertEqual(rev.resolve_commit(repo), baseline)
                git(repo, "config", "--unset", key)

    # Value: protects=a checkout git itself calls clean resolves to the bare commit, so a release export is possible from it; fails_when=core.fileMode is pinned over the checkout's own fileMode=false (exFAT, SMB, WSL /mnt/c) and every exec-bit file reads as a mode change; why_new=a pin added for hash portability marked such checkouts dirty (ship review); seam=resolve_commit; no_claim=core.autocrlf=true checkouts (same mechanism, needs CRLF files)
    def test_a_checkout_that_ignores_exec_bits_stays_clean(self) -> None:
        repo = make_repo({"a.txt": "one\n", "run.sh": "echo\n"})
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        git(repo, "config", "core.fileMode", "false")
        os.chmod(repo / "a.txt", 0o755)
        os.chmod(repo / "run.sh", 0o755)
        self.assertEqual(rev.resolve_commit(repo), git(repo, "rev-parse", "HEAD")[:12])


class CommitLookupTests(unittest.TestCase):
    # Value: protects=a release names its commit in full and checks file content as that commit holds it; fails_when=a short id that names no commit, a non-hex string or a missing path is accepted; why_new=the release script targets the manifest's commit, not HEAD; seam=full_commit, blob_sha256 and blob_text (CRLF as LF, None for a missing or non-UTF-8 blob); no_claim=ambiguous prefixes
    def test_full_commit_and_blob_hash(self) -> None:
        import hashlib

        repo = make_repo({"a.txt": "one\n"})
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        head = git(repo, "rev-parse", "HEAD")
        (repo / "a.txt").write_text("two\n", encoding="utf-8")  # the working file moves on; the commit does not
        self.assertEqual(rev.full_commit(repo, head[:12]), head)
        self.assertIsNone(rev.full_commit(repo, "0123456789ab"))
        self.assertIsNone(rev.full_commit(repo, "HEAD"))
        self.assertIsNone(rev.full_commit(repo, head[:12] + "-dirty-01234567"))
        self.assertEqual(rev.blob_sha256(repo, head, "a.txt"), hashlib.sha256(b"one\n").hexdigest())
        self.assertIsNone(rev.blob_sha256(repo, head, "missing.txt"))
        # blob_text: the commit's text with CRLF read as LF; None for a missing path or bytes that are not UTF-8.
        (repo / "crlf.txt").write_bytes(b"a\r\nb\r\n")
        (repo / "latin.txt").write_bytes(b"caf\xe9\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "more")
        head = git(repo, "rev-parse", "HEAD")
        self.assertEqual(rev.blob_text(repo, head, "crlf.txt"), "a\nb\n")
        self.assertEqual(rev.blob_text(repo, head, "a.txt"), "two\n")
        self.assertIsNone(rev.blob_text(repo, head, "latin.txt"))
        self.assertIsNone(rev.blob_text(repo, head, "missing.txt"))

    # Value: protects=a 12-hex release revision resolves to the one commit whose id starts with those digits, never to a branch or tag that happens to carry that name; fails_when=rev-parse resolves the refname first (release item 3, reproduced) so the release targets and hashes another commit, or a ref named like digits no object has passes as a commit; why_new=release item 3; seam=full_commit; no_claim=prefixes shared by two commits (needs a hash collision at 12 digits)
    def test_full_commit_ignores_refs_named_like_the_digits(self) -> None:
        repo = make_repo({"a.txt": "one\n"})
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        first = git(repo, "rev-parse", "HEAD")
        (repo / "a.txt").write_text("two\n", encoding="utf-8")
        git(repo, "commit", "-qam", "second")
        second = git(repo, "rev-parse", "HEAD")
        git(repo, "branch", second[:12], first)  # a branch named like the second commit, pointing at the first
        git(repo, "tag", first[:12], second)  # a tag named like the first commit, pointing at the second
        git(repo, "branch", "0123456789ab", first)  # digits no object has
        self.assertEqual(rev.full_commit(repo, second[:12]), second)
        self.assertEqual(rev.full_commit(repo, first[:12]), first)
        self.assertIsNone(rev.full_commit(repo, "0123456789ab"))
        blob = git(repo, "rev-parse", "HEAD:a.txt")
        self.assertIsNone(rev.full_commit(repo, blob[:12]), "a blob is not a commit")


class AuthoredInputsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = make_repo({"docs/m.md": "m\n", "d.json": "{}\n"})
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        self.paths = ("docs/m.md", "d.json")

    # Value: protects=a release export is refused while an authored input is untracked, edited or staged-but-uncommitted; fails_when=the gate passes an input the commit does not contain; why_new=the revision ignores untracked files; seam=authored_inputs_problem; no_claim=message wording beyond the path
    def test_inputs_must_be_tracked_and_unmodified(self) -> None:
        self.assertIsNone(rev.authored_inputs_problem(self.repo, self.paths))
        (self.repo / "docs/m.md").write_text("changed\n", encoding="utf-8")
        self.assertIn("docs/m.md", rev.authored_inputs_problem(self.repo, self.paths))
        git(self.repo, "checkout", "--", "docs/m.md")
        (self.repo / "new.md").write_text("new\n", encoding="utf-8")
        self.assertIn("new.md", rev.authored_inputs_problem(self.repo, (*self.paths, "new.md")))
        git(self.repo, "add", "new.md")
        self.assertIn("new.md", rev.authored_inputs_problem(self.repo, (*self.paths, "new.md")))
        self.assertIn("missing.md", rev.authored_inputs_problem(self.repo, (*self.paths, "missing.md")))

    # Value: protects=an authored input whose edits git was told to ignore is named; fails_when=the release refuses the
    #   revision and nobody learns which file and flag it is, or accepts the edited input; why_new=as in ResolveCommitTests;
    #   seam=authored_inputs_problem
    def test_an_input_git_is_told_to_ignore_is_a_problem(self) -> None:
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag):
                git(self.repo, "update-index", f"--{flag}", "docs/m.md")
                problem = rev.authored_inputs_problem(self.repo, self.paths)
                self.assertIn("docs/m.md", problem)
                command = re.search(r"; run (.*) and check git status", problem)[1]
                env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
                subprocess.run(["/bin/sh", "-c", command], cwd=self.repo, env=env, check=True)  # what the message says clears it
                self.assertIsNone(rev.authored_inputs_problem(self.repo, self.paths))

    # Value: protects=a checkout or rebase that only touches an authored input does not block a release the revision calls clean; fails_when=the input check reports stat-dirty files that resolve_commit treats as clean; why_new=plumbing diff-index --name-only does not compare content; seam=authored_inputs_problem; no_claim=content edits
    def test_a_touched_but_unchanged_input_is_not_a_problem(self) -> None:
        os.utime(self.repo / "docs/m.md", (1, 1))
        self.assertIsNone(rev.authored_inputs_problem(self.repo, self.paths))
        self.assertRegex(rev.resolve_commit(self.repo), r"^[0-9a-f]{12}$")

    # Value: protects=unrelated tracked edits do not block a release by themselves (the revision gate covers them) and no git blocks it; fails_when=an edit to another file trips the input check or git failure passes it; why_new=the two gates are separate; seam=authored_inputs_problem; no_claim=revision gate
    def test_other_edits_are_not_this_gates_business_but_missing_git_is(self) -> None:
        (self.repo / "other.txt").write_text("x\n", encoding="utf-8")
        self.assertIsNone(rev.authored_inputs_problem(self.repo, self.paths))
        with mock.patch.object(rev.subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertIn("git", rev.authored_inputs_problem(self.repo, self.paths))


if __name__ == "__main__":
    unittest.main()
