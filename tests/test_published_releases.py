"""scripts/published_releases.py: which releases exist, and which one is stable."""
from __future__ import annotations

import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import published_releases

BASE = "https://github.com/LucaAlv/open-parlament/releases/download/data-2027.03.14/"


def changes(version: str, previous: str | None, **more) -> dict:
    return {
        "version": version, "released": version.replace(".", "-")[:10], "previous_version": previous,
        "summary": f"Zusammenfassung von {version}.", "corrections": [], **more,
    }


def manifest(version: str) -> dict:
    return {
        "tag": version, "generation": "g-0123456789ab", "commit": "abc123def456",
        "coverage": {"wahlperioden": [{"wp": "21", "date_to": "2027-02-26"}]},
        "files": [
            {"name": f"open-parlament-{version}.sqlite.gz", "kind": "sqlite", "bytes": 1000, "sha256": "a" * 64},
            {"name": f"speeches-{version}.csv.gz", "kind": "table_csv", "bytes": 10, "sha256": "b" * 64},
        ],
    }


class PublishedReleasesTests(unittest.TestCase):
    """Three releases: the first is stable, the newest is the one the site describes."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder, self.reviews = Path(tmp.name) / "releases", Path(tmp.name) / "reviews"
        self.reviews.mkdir()
        (self.reviews / "TEMPLATE.md").write_text("- **Date:**\n- **Verdict:** stable / not stable\n", encoding="utf-8")
        (self.reviews / "README.md").write_text("The verdict is stable or not.\n", encoding="utf-8")
        for version, previous in (("2027.01.10", None), ("2027.02.07", "2027.01.10"), ("2027.03.14", "2027.02.07")):
            self.write(version, changes(version, previous))
        self.write("2027.01.10", manifest("2027.01.10"), "datenstand.json")
        self.review("2027.01.10", "stable", "2027-02-14")

    def write(self, version: str, content: object, name: str = "changes.json") -> None:
        folder = self.folder / f"data-{version}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def review(self, version: str, verdict: str, day: str) -> None:
        (self.reviews / f"{version}.md").write_text(
            f"# Release review: data-{version}\n\n- **Reviewed by:** x\n- **Date:** {day}\n- **Verdict:** {verdict}\n\nstable / not stable\n", encoding="utf-8")

    def read(self, tags=("stable-2027.01.10",), newest="2027.03.14", base=BASE):
        return published_releases.read(self.folder, manifest=manifest(newest), base_url=base, reviews=self.reviews, stable_tags=tags)

    # Value: protects=the Daten page lists every release newest first, each under its own address, and names the one a person reviewed with that day; fails_when=the order, an address or the review is taken from another release; why_new=the site knew one manifest and one address; seam=published_releases.read
    def test_the_releases_come_newest_first_with_their_address_and_review(self) -> None:
        releases = self.read()
        self.assertEqual([item.version for item in releases], ["2027.03.14", "2027.02.07", "2027.01.10"])
        self.assertEqual([item.base_url for item in releases], [BASE.replace("2027.03.14", item.version) for item in releases])
        self.assertEqual([item.reviewed for item in releases], [None, None, "2027-02-14"])
        self.assertEqual([item.manifest and item.manifest["tag"] for item in releases], ["2027.03.14", None, "2027.01.10"])
        self.assertEqual(releases[1].changes["summary"], "Zusammenfassung von 2027.02.07.")

    # Value: protects=a release is called stable only when a person's verdict and the tag agree; fails_when=a verdict before its tag, "not stable" or the template's "stable / not stable" counts; why_new=docs/release-review.md sets the tag later than the verdict; seam=published_releases.read
    def test_stable_needs_the_verdict_and_the_tag(self) -> None:
        self.assertEqual([item.reviewed for item in self.read(tags=())], [None, None, None])
        for verdict in ("not stable", "stable / not stable", "", "Stable, after the next fix"):
            with self.subTest(verdict=verdict):
                self.review("2027.02.07", verdict, "2027-02-20")
                self.assertEqual([item.version for item in self.read() if item.reviewed], ["2027.01.10"])
                with self.assertRaisesRegex(RuntimeError, "stable-2027.02.07.*docs/release-reviews/2027.02.07.md"):
                    self.read(tags=("stable-2027.01.10", "stable-2027.02.07"))

    def test_the_stable_tags_come_from_git(self) -> None:
        root = Path(self.folder).parent / "checkout"
        git = ["git", "-C", str(root), "-c", "user.name=x", "-c", "user.email=x@example.org"]
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        for tag in ("data-2027.01.10", "stable-2027.01.10"):
            subprocess.run([*git, "tag", tag], check=True)
        self.assertEqual(published_releases.stable_tags(root), ["stable-2027.01.10"])
        with self.assertRaisesRegex(RuntimeError, r"cannot read the stable-\* tags"):  # not "no release is stable"
            published_releases.stable_tags(root / "gone")

    def test_the_newest_release_can_be_the_stable_one(self) -> None:
        self.review("2027.03.14", "stable", "2027-03-20")
        releases = self.read(tags=("stable-2027.01.10", "stable-2027.03.14"))
        self.assertEqual([item.version for item in releases if item.reviewed], ["2027.03.14", "2027.01.10"])

    # Value: protects=the README's promise that datenstand.json (11 MB) is needed of the newest stable release alone; fails_when=an older stable release's is asked for, or read into the page; why_new=the folder holds more than one stable release from the second review on; seam=published_releases.read
    def test_only_the_newest_stable_release_needs_its_file_list(self) -> None:
        (self.folder / "data-2027.01.10" / "datenstand.json").unlink()
        self.review("2027.02.07", "stable", "2027-02-20")
        self.write("2027.02.07", manifest("2027.02.07"), "datenstand.json")
        releases = self.read(tags=("stable-2027.01.10", "stable-2027.02.07"))
        self.assertEqual([item.manifest and item.manifest["tag"] for item in releases], ["2027.03.14", "2027.02.07", None])
        self.review("2027.03.14", "stable", "2027-03-20")
        releases = self.read(tags=("stable-2027.01.10", "stable-2027.02.07", "stable-2027.03.14"))
        self.assertEqual([item.manifest and item.manifest["tag"] for item in releases], ["2027.03.14", None, None])

    # Value: protects=a release missing from the folder stops the build, with the command that fetches it, and is never left out of the list of changes in silence; fails_when=a gap in the chain, a newer release than the one described or a stable one without its file list is accepted; why_new=the folder is filled by hand; seam=published_releases.read
    def test_an_incomplete_folder_stops_the_build(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "2027.03.14 is newer"):
            self.read(newest="2027.02.07", base=BASE.replace("2027.03.14", "2027.02.07"))
        with self.assertRaisesRegex(RuntimeError, r"data-2027.04.11.*gh release download data-2027.04.11"):
            self.read(newest="2027.04.11", base=BASE.replace("2027.03.14", "2027.04.11"))
        (self.folder / "data-2027.01.10" / "datenstand.json").unlink()
        with self.assertRaisesRegex(RuntimeError, r"datenstand.json of data-2027.01.10.*gh release download data-2027.01.10 --repo LucaAlv/open-parlament"):
            self.read()
        (self.folder / "data-2027.02.07" / "changes.json").unlink()
        with self.assertRaisesRegex(RuntimeError, r"changes.json of data-2027.02.07.*gh release download data-2027.02.07"):
            self.read()
        for previous in (None, "2027.01.10"):  # the chain ends early, or skips a release
            self.write("2027.02.07", changes("2027.02.07", "2027.01.10"))
            self.write("2027.03.14", changes("2027.03.14", previous))
            with self.subTest(previous=previous), self.assertRaisesRegex(RuntimeError, "data-2027.02.07 is not reached"):
                self.read(tags=() if previous is None else ("stable-2027.01.10",))
            self.write("2027.01.10", manifest("2027.01.10"), "datenstand.json")
        with self.assertRaisesRegex(RuntimeError, "no folder"):
            published_releases.read(self.folder / "x", manifest=manifest("2027.03.14"), base_url=BASE, reviews=self.reviews, stable_tags=())

    # Value: protects=a damaged or swapped file ends in one error that names it, before a page is written; fails_when=a wrong shape reaches the page as a KeyError or as text; why_new=these files come from outside the build; seam=published_releases.read
    def test_an_unusable_file_is_named(self) -> None:
        good, stable = changes("2027.02.07", "2027.01.10"), manifest("2027.01.10")
        correction = {"table": "speeches", "key": "ID1", "column": "word_count", "old": 1, "new": 2, "reason": "Zählfehler."}
        for broken in ("{", [], {**good, "version": "2027.01.10"}, {**good, "released": "gestern"}, {**good, "summary": " "}, {**good, "previous_version": "2027.02.07"},
                       {**good, "previous_version": "../x"}, {**good, "corrections": [{**correction, "old": {}}]}, {**good, "corrections": [{"table": "speeches"}]}):
            with self.subTest(broken=broken), self.assertRaisesRegex(RuntimeError, "data-2027.02.07/changes.json"):
                self.write("2027.02.07", broken)
                self.read()
        self.write("2027.02.07", {**good, "corrections": [correction]})
        self.assertEqual(len(self.read()[1].changes["corrections"]), 1)
        for key, value in (("tag", "2027.02.07"), ("generation", None), ("coverage", {}), ("files", []), ("files", [{"name": "../x", "kind": "sqlite", "bytes": 1, "sha256": "a" * 64}]),
                           ("files", stable["files"][1:])):
            broken = {**copy.deepcopy(stable), key: value}
            with self.subTest(key=key, value=value), self.assertRaisesRegex(RuntimeError, "data-2027.01.10/datenstand.json"):
                self.write("2027.01.10", broken, "datenstand.json")
                self.read()
        self.write("2027.01.10", stable, "datenstand.json")
        self.review("2027.01.10", "stable", "im Februar")
        with self.assertRaisesRegex(RuntimeError, "docs/release-reviews/2027.01.10.md.*Date"):
            self.read()

    def test_a_tag_that_names_no_listed_release_stops_the_build(self) -> None:
        for tag in ("stable-2026.12.01", "stable-next"):
            with self.subTest(tag=tag), self.assertRaisesRegex(RuntimeError, tag):
                self.read(tags=(tag,))

    # Value: protects=a citation leads to the release's page, not to a download; fails_when=the GitHub form is missed or another host gets a made-up address; why_new=CHANGES.md cites the page, the site only had the download address; seam=published_releases.page_address
    def test_the_page_of_a_release(self) -> None:
        self.assertEqual(published_releases.page_address(BASE), "https://github.com/LucaAlv/open-parlament/releases/tag/data-2027.03.14")
        self.assertEqual(published_releases.page_address("https://example.org/data-2027.03.14/"), "https://example.org/data-2027.03.14/")


if __name__ == "__main__":
    unittest.main()
