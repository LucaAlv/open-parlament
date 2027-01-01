"""The build revision an export cites, and the gate a release passes.

A revision is a fixed-length commit id, ``<commit>-dirty-<hash>`` when tracked
files differ from it, or ``<commit>-unverified[-<hash>]`` when git could not
say, or was told not to look at a file (``unwatched_files``). Only the bare 12-digit form is a release revision. The bytes that get
hashed come from git plumbing with every output-changing setting pinned and the
repository-locating ``GIT_*`` variables removed, so one edit gives one revision
on any machine; untracked files are not counted, which ``authored_inputs_problem``
covers for the files an export is built from.
"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Sequence

REVISION_LENGTH = 12
_RELEASE_REVISION_RE = re.compile(rf"[0-9a-f]{{{REVISION_LENGTH}}}")

# Settings that change the bytes of a patch, pinned on the command line so a
# user's gitconfig cannot move the hash (command-line -c beats every config file).
# core.fileMode and core.autocrlf stay unpinned: they decide whether a file
# counts as changed at all, and git sets them for the checkout's file system, so
# pinning them would mark a clean checkout on exFAT or with CRLF files dirty.
_PINNED_CONFIG = (
    "core.abbrev=40",
    "core.quotepath=true",
    "color.ui=never",
    "diff.noprefix=false",
    "diff.mnemonicPrefix=false",
    "diff.algorithm=default",
    "diff.indentHeuristic=true",
    "diff.context=3",
    "diff.interHunkContext=0",
    "diff.renames=false",
    "diff.orderFile=/dev/null",
    "diff.suppressBlankEmpty=false",
    "diff.srcPrefix=a/",
    "diff.dstPrefix=b/",
    "diff.ignoreSubmodules=none",
)
_DIFF_FLAGS = (
    "diff-index",
    "-p",
    "--binary",
    "--full-index",
    "--no-ext-diff",
    "--no-textconv",
    "--no-color",
    "--no-renames",
    "--unified=3",
)


def clean_env() -> dict[str, str]:
    """The environment without GIT_*: GIT_DIR, GIT_WORK_TREE and GIT_INDEX_FILE
    would point git at another repository, and GIT_EXTERNAL_DIFF and
    GIT_DIFF_OPTS would change the patch."""
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(repo_root: Path, *args: str, timeout: int) -> bytes:
    command = ["git", "--no-optional-locks"]
    for setting in _PINNED_CONFIG:
        command += ["-c", setting]
    return subprocess.run(
        [*command, *args],
        cwd=repo_root,
        env=clean_env(),
        capture_output=True,
        timeout=timeout,
        check=True,
    ).stdout


def _stat_digest(repo_root: Path) -> str | None:
    """A hash of every tracked file's path, size and mtime: not portable, but it
    moves with every local edit, which a constant fallback would not."""
    try:
        names = _git(repo_root, "ls-files", "-z", timeout=10).split(b"\0")
    except (OSError, subprocess.SubprocessError):
        return None
    digest = hashlib.sha256()
    for raw in sorted(name for name in names if name):
        try:
            stat = (repo_root / os.fsdecode(raw)).stat()
        except OSError:
            continue  # a tracked file deleted from the tree: its absence is the edit
        digest.update(raw + b"\0" + f"{stat.st_size}:{stat.st_mtime_ns}".encode() + b"\0")
    return digest.hexdigest()[:8]


def unwatched_files(repo_root: Path, *relative_paths: str) -> list[str]:
    """The tracked files git was told not to look at (``git update-index
    --assume-unchanged`` or ``--skip-worktree``): it reports no edit to them."""
    entries = _git(repo_root, "ls-files", "-v", "-z", "--", *relative_paths, timeout=10).split(b"\0")
    # "<letter> <path>": S is skip-worktree, any small letter assume-unchanged.
    return [os.fsdecode(entry[2:]) for entry in entries if entry and (entry[:1] == b"S" or entry[:1].islower())]


def resolve_commit(repo_root: Path) -> str | None:
    """The cited revision of the checkout at ``repo_root``, or None when it is
    no git checkout (or git is missing)."""
    try:
        head = _git(repo_root, "rev-parse", "HEAD", timeout=5).decode("ascii").strip()
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return None
    commit = head[:REVISION_LENGTH]
    if not _RELEASE_REVISION_RE.fullmatch(commit):
        return None
    try:
        diff = None if unwatched_files(repo_root) else _git(repo_root, *_DIFF_FLAGS, "HEAD", timeout=30)
    except (OSError, subprocess.SubprocessError):
        diff = None
    if diff is None:
        digest = _stat_digest(repo_root)
        return f"{commit}-unverified-{digest}" if digest else f"{commit}-unverified"
    return f"{commit}-dirty-{hashlib.sha256(diff).hexdigest()[:8]}" if diff else commit


def unwatched_text(names: Sequence[str]) -> str:
    """What to tell whoever wants to release past ``unwatched_files``."""
    # Two commands: given both flags at once, git clears only the first.
    clear = " && ".join(shlex.join(["git", "update-index", flag, "--", *names]) for flag in ("--no-assume-unchanged", "--no-skip-worktree"))
    return f"git was told not to look for edits in {', '.join(names)}; run {clear} and check git status"


def is_release_revision(commit: str | None) -> bool:
    """Only a bare 12-digit commit id: no suffix, no other length."""
    return isinstance(commit, str) and _RELEASE_REVISION_RE.fullmatch(commit) is not None


def authored_inputs_problem(repo_root: Path, relative_paths: Sequence[str]) -> str | None:
    """Why a release cannot cite its revision for these authored files, or None.
    The revision ignores untracked files, so a release also needs each file
    tracked and equal to what HEAD holds."""
    try:
        listed = _git(repo_root, "ls-files", "-z", "--", *relative_paths, timeout=10).split(b"\0")
        tracked = {os.fsdecode(name) for name in listed if name}
        untracked = [path for path in relative_paths if path not in tracked]
        if untracked:
            return f"not tracked by git: {', '.join(untracked)}"
        if unwatched := unwatched_files(repo_root, *relative_paths):
            return unwatched_text(unwatched)
        # A patch, not --name-only: plumbing does not refresh the index, so a
        # file that was only touched lists as changed but has an empty patch.
        patch = _git(repo_root, *_DIFF_FLAGS, "HEAD", "--", *relative_paths, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"git could not check them: {exc}"
    if patch:
        changed = sorted({os.fsdecode(m) for m in re.findall(rb"^diff --git a/(.+?) b/", patch, re.M)})
        return f"differ from HEAD: {', '.join(changed) or ', '.join(relative_paths)}"
    return None


def full_commit(repo_root: Path, commit: str) -> str | None:
    """The 40-digit id of the one commit whose id starts with ``commit``, or None.
    Only object ids are searched (``--disambiguate``): a branch or tag named like
    the digits would win a plain ``rev-parse <hex>``."""
    if not is_release_revision(commit):
        return None
    try:
        candidates = _git(repo_root, "rev-parse", f"--disambiguate={commit}", timeout=5).decode("ascii").split()
        commits = [
            candidate for candidate in candidates
            if re.fullmatch(r"[0-9a-f]{40}", candidate)
            and _git(repo_root, "cat-file", "-t", candidate, timeout=5).decode("ascii").strip() == "commit"
        ]
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return None
    return commits[0] if len(commits) == 1 else None


def text_sha256(content: bytes) -> str:
    """SHA-256 of an authored text file with CRLF read as LF. Under
    ``core.autocrlf=true`` the working tree holds CRLF while the commit holds
    LF, so the exporter and the release check both hash this form."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def blob_text(repo_root: Path, commit: str, relative_path: str) -> str | None:
    """The file as ``commit`` holds it, CRLF read as LF, or None when it holds
    none or not UTF-8 text."""
    try:
        content = _git(repo_root, "show", f"{commit}:{relative_path}", timeout=30)
        return content.replace(b"\r\n", b"\n").decode("utf-8")
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return None


def blob_sha256(repo_root: Path, commit: str, relative_path: str) -> str | None:
    """``text_sha256`` of the file as ``commit`` holds it, or None when it holds none."""
    try:
        content = _git(repo_root, "show", f"{commit}:{relative_path}", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return text_sha256(content)
