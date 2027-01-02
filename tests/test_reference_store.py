"""Where the tests that read the reference store's real XML look for it (tests/_support.py)."""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import _support

import build_revision


def _repository(folder: Path) -> Path:
    """A repository with one commit and a linked worktree; returns the worktree."""
    main, linked = folder / "main", folder / "linked"
    run = lambda *args: subprocess.run(["git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@example.test", *args], check=True, capture_output=True, env=build_revision.clean_env())  # noqa: E731
    main.mkdir()
    run("init", "-q")
    run("commit", "-q", "--allow-empty", "-m", "x")
    run("worktree", "add", "-q", str(linked))
    return linked


def _fill(store: Path, sittings: int) -> None:
    """The protocol XML of so many sittings; only the file names count here."""
    (store / "data" / "xml").mkdir(parents=True, exist_ok=True)
    for nr in range(1, sittings + 1):
        (store / "data" / "xml" / f"plenarprotokoll-20-{nr}.xml").touch()


class ReferenceStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()

    # Value: protects=the checks on real XML find the store from any worktree and whatever the checkout is called;
    #   fails_when=the path is tied to a folder name again, or read from the linked worktree, which has no .context;
    #   why_new=TODOS "Reference-store tests bound to one laptop path": all of them skipped after the folder's rename; seam=none
    def test_a_linked_worktree_reads_the_main_checkouts_store(self) -> None:
        linked = _repository(self.tmp)
        store = self.tmp / "main" / ".context" / "site"
        self.assertIsNone(_support.reference_store(linked, {}))
        _fill(store, 813)
        self.assertEqual(_support.reference_store(linked, {}), store)
        self.assertEqual(_support.reference_store(self.tmp / "main", {}), store)

    # Value: protects=the suite stays green for a contributor whose .context/site holds the few sittings the README's first
    #   update fetches; fails_when=any store counts, and the checks on 18/17 or 20/196 raise FileNotFoundError;
    #   why_new=both reviews of the change that made these checks run; seam=none
    def test_a_store_of_a_few_sittings_is_not_the_reference_store(self) -> None:
        linked = _repository(self.tmp)
        _fill(self.tmp / "main" / ".context" / "site", 5)
        self.assertIsNone(_support.reference_store(linked, {}))

    # Value: protects=the store of this repository is read when git runs the suite from a hook or a rebase, where GIT_DIR is
    #   set; fails_when=GIT_DIR sends the lookup to another repository and every check skips; why_new=as above; seam=none
    def test_an_inherited_git_dir_does_not_move_the_store(self) -> None:
        linked = _repository(self.tmp)
        store = self.tmp / "main" / ".context" / "site"
        _fill(store, 813)
        with unittest.mock.patch.dict(os.environ, {"GIT_DIR": str(self.tmp / "elsewhere")}):
            self.assertEqual(_support.reference_store(linked, {}), store)

    # Value: protects=a named store is the one read, and a name that leads nowhere stops the run; fails_when=a typo in the
    #   variable turns the checks into skips and the run stays green; why_new=as above; seam=none
    def test_a_named_store_is_read_or_refused(self) -> None:
        linked = _repository(self.tmp)
        (self.tmp / "main" / ".context" / "site" / "data" / "xml").mkdir(parents=True)
        named = self.tmp / "copy"
        with self.assertRaisesRegex(RuntimeError, "OPEN_PARLAMENT_REFERENCE_STORE"):
            _support.reference_store(linked, {"OPEN_PARLAMENT_REFERENCE_STORE": str(named)})
        (named / "data" / "xml").mkdir(parents=True)
        self.assertEqual(_support.reference_store(linked, {"OPEN_PARLAMENT_REFERENCE_STORE": str(named)}), named)

    # Value: protects=a source archive without git, or a machine without the store, skips these checks and runs the rest;
    #   fails_when=importing a test module raises there; why_new=as above; seam=none
    def test_outside_a_repository_there_is_no_store(self) -> None:
        self.assertIsNone(_support.reference_store(self.tmp, {}))
        with unittest.mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertIsNone(_support.reference_store(self.tmp, {}))

    # Value: protects=an empty variable, as a CI file or shell sets it, means the main checkout's store; fails_when=the empty
    #   string is taken for a path and stops the run, or reads the current directory; why_new=as above; seam=none
    def test_an_empty_variable_names_no_store(self) -> None:
        linked = _repository(self.tmp)
        store = self.tmp / "main" / ".context" / "site"
        _fill(store, 813)
        self.assertEqual(_support.reference_store(linked, {"OPEN_PARLAMENT_REFERENCE_STORE": ""}), store)


if __name__ == "__main__":
    unittest.main()
