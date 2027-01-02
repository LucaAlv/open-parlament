"""Which modules a module's code comes from (``import_closure``)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import import_closure

TREE = {
    "entry.py": "import plain\nimport json\nfrom names import VALUE\nfrom pack.inner import thing\n\ndef late():\n    import lazy\n",
    "plain.py": "import second as other\n",
    "second.py": "import plain\n",
    "names.py": "VALUE = 1\n",
    "lazy.py": "",
    "pack/__init__.py": "",
    "pack/inner.py": "from .sibling import x\nfrom . import cousin\n",
    "pack/sibling.py": "",
    "pack/cousin.py": "",
    "pack/stranger.py": "",
    "stranger.py": "import entry\n",
}


class ImportClosureTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, text in TREE.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)

    # Value: protects=every way a module is imported leads to its file (alias, from, package, relative, inside a function,
    #   in a circle), and a module nobody imports stays out; fails_when=one form is not followed, so an edit there reuses
    #   a stale export; seam=import_closure.closure
    def test_every_form_of_import_is_followed(self) -> None:
        found = import_closure.closure("entry", import_closure.read_sources(self.root))
        self.assertEqual(found, sorted(set(TREE) - {"stranger.py", "pack/stranger.py"}))

    # Value: protects=the digest moves with an edit to an imported file, a moved one included, and with no other;
    #   fails_when=it leaves out a file, or hashes the whole tree; seam=import_closure.digest
    def test_the_digest_moves_with_imported_files_alone(self) -> None:
        def digest() -> str:
            return import_closure.digest("entry", import_closure.read_sources(self.root))

        first = digest()
        (self.root / "stranger.py").write_text("# an edit\n")
        self.assertEqual(digest(), first)
        (self.root / "pack" / "cousin.py").write_text("# an edit\n")
        self.assertNotEqual(digest(), first)

    # Value: protects=an editor's lock file beside the modules (Emacs: a link ".#name.py" to nowhere) does not end every
    #   command that imports the exporter; fails_when=the link is read; seam=import_closure.read_sources
    def test_a_link_to_nowhere_is_no_source(self) -> None:
        (self.root / ".#entry.py").symlink_to("someone@host.123")
        self.assertEqual(set(import_closure.read_sources(self.root)), set(TREE))

    def test_an_entry_that_is_no_module_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "nowhere"):
            import_closure.closure("nowhere", import_closure.read_sources(self.root))


if __name__ == "__main__":
    unittest.main()
