"""The one reader of a Daten export on disk (``data_manifest``): what the manifest lists, against what the folder holds."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import data_manifest
from data_manifest import FileProblem


class FileProblemsTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "g-0123456789ab"
        self.folder.mkdir()
        self.files = []
        for name, kind, content in (("copy.sqlite.gz", "sqlite", b"store"), ("votes.csv.gz", "table_csv", b"rows"), ("DATA.md", "codebook", b"words")):
            (self.folder / name).write_bytes(content)
            self.files.append({"name": name, "kind": kind, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})

    def problems(self, **options) -> list[FileProblem]:
        return data_manifest.file_problems(self.folder, self.files, **options)

    # Value: protects=every way a published file can differ from the manifest is found once, for the gate, the release
    #   script and the export's own reuse; fails_when=a missing, extra, resized or changed file, or a folder in a file's
    #   place, is not reported, or is reported as another kind; why_new=three checks differed and the gate passed an
    #   export the release refused; seam=file_problems(folder, files)
    def test_each_kind_of_tampering_is_named(self) -> None:
        def folder_in_place() -> None:
            (self.folder / "DATA.md").unlink()
            (self.folder / "DATA.md").mkdir()

        cases = {
            "missing": (lambda: (self.folder / "votes.csv.gz").unlink(), FileProblem("votes.csv.gz", "missing")),
            "extra": (lambda: (self.folder / "notes.txt").write_text("x"), FileProblem("notes.txt", "extra")),
            "size": (lambda: (self.folder / "votes.csv.gz").write_bytes(b"row"), FileProblem("votes.csv.gz", "size")),
            "hash": (lambda: (self.folder / "votes.csv.gz").write_bytes(b"ROWS"), FileProblem("votes.csv.gz", "hash")),
            "no file": (folder_in_place, FileProblem("DATA.md", "no file")),
        }
        self.assertEqual(self.problems(), [])
        for label, (tamper, expected) in cases.items():
            with self.subTest(label):
                self.setUp()
                tamper()
                self.assertEqual(self.problems(), [expected])

    def test_a_missing_folder_misses_every_file(self) -> None:
        self.folder = self.folder / "nowhere"
        self.assertEqual({(p.name, p.kind) for p in self.problems()}, {(entry["name"], "missing") for entry in self.files})

    # Value: protects=the build's reuse check stays cheap: it compares every size but reads only the kinds it is given;
    #   fails_when=a changed file of another kind is hashed (minutes on the full copy), or one of a given kind is not;
    #   seam=file_problems(hashed_kinds=...)
    def test_only_the_given_kinds_are_hashed(self) -> None:
        (self.folder / "copy.sqlite.gz").write_bytes(b"STORE")
        self.assertEqual(self.problems(hashed_kinds=("codebook",)), [])
        (self.folder / "DATA.md").write_bytes(b"WORDS")
        self.assertEqual(self.problems(hashed_kinds=("codebook",)), [FileProblem("DATA.md", "hash")])


    # Value: protects=the operator reads which file is wrong and how, in the gate's receipt and the release's refusal;
    #   fails_when=a kind has no sentence or another kind's; seam=str(FileProblem)
    def test_each_problem_reads_as_a_sentence_with_the_file(self) -> None:
        self.assertEqual(
            [str(FileProblem("a.csv", kind)) for kind in ("missing", "extra", "no file", "size", "hash")],
            ["missing file a.csv", "extra file a.csv", "a.csv is not a regular file", "a.csv has another size than the manifest lists",
             "a.csv has another sha256 than the manifest lists"],
        )


class OpenExportTests(unittest.TestCase):
    # Value: protects=a manifest that is absent, damaged or of a wrong shape is refused with one RuntimeError naming it,
    #   which the gate and the release script turn into their own message; fails_when=another exception escapes;
    #   why_new=the callers' tests cover some of these inputs, each for itself; seam=open_export(exports dir)
    def test_an_unusable_manifest_is_a_runtime_error_naming_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "datenstand.json"
            with self.assertRaisesRegex(RuntimeError, "cannot read manifest .*datenstand.json"):
                data_manifest.open_export(Path(tmp))
            for label, content in {
                "not JSON": b"{nope", "not UTF-8": b"\xff\xfe", "nested too deep": b"[" * 200_000,
                "an integer past 4300 digits": b'{"total_rows": ' + b"9" * 5000 + b"}", "not an object": b"[1]", "no fields": b"{}",
            }.items():
                with self.subTest(label):
                    path.write_bytes(content)
                    with self.assertRaisesRegex(RuntimeError, "datenstand.json"):
                        data_manifest.open_export(Path(tmp))


class DistributionCopyTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.exports = Path(tmp.name)
        (self.exports / "g").mkdir()
        (self.exports / "outside.gz").write_bytes(b"x")
        (self.exports / "g" / "copy.gz").write_bytes(b"x")

    def copy_for(self, text: str) -> Path | None:
        (self.exports / "datenstand.json").write_text(text, encoding="utf-8")
        return data_manifest.distribution_copy(self.exports)

    # Value: protects=a missing or unusable datenstand.json, or one naming an absent copy, reads as no copy instead of
    #   raising or guessing a file; an export of an older format still resolves; fails_when=a manifest error escapes, or
    #   the current validator is applied; seam=distribution_copy(exports dir)
    def test_none_unless_the_manifest_names_an_existing_file(self) -> None:
        self.assertIsNone(data_manifest.distribution_copy(self.exports))
        for text in ("not json", "[1]", json.dumps({"generation": "g"}), json.dumps({"generation": "g", "files": []}),
                     json.dumps({"generation": "g", "files": [{"name": "absent.gz"}]})):
            self.assertIsNone(self.copy_for(text), text)
        old = {"export_format": 3, "generation": "g", "files": [{"name": "copy.gz"}]}
        self.assertEqual(self.copy_for(json.dumps(old)), self.exports / "g" / "copy.gz")

    # Value: protects=a generation or file name that is not a plain name finds no copy, so the read cannot leave the
    #   exports directory; fails_when=the plain-name check is dropped; seam=distribution_copy
    def test_none_for_a_name_that_leaves_the_exports_directory(self) -> None:
        for generation, name in (("g", "../outside.gz"), ("..", "outside.gz"), ("g/", "copy.gz"), ("g", "/etc/hosts"), ("", "copy.gz"), (".", "g")):
            self.assertIsNone(self.copy_for(json.dumps({"generation": generation, "files": [{"name": name}]})), (generation, name))


if __name__ == "__main__":
    unittest.main()
