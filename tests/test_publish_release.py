"""The release script, against a temporary git repository, a real fixture export
and a recorded command runner. No test calls gh, pushes, tags or uploads."""

from __future__ import annotations

import contextlib
import csv
import fnmatch
import gzip
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _support  # noqa: F401
import _daten_fixture
import build_site as b
import data_export
import data_manifest
import persist_store as pulse_store
import publish_release as publish

VERSION = "2026.11.01"
TODAY = date(2026, 11, 1)

WRAPPER = str(data_manifest.REPO_ROOT / "scripts" / "publish_release.sh")
SAME_FILES = "(today, with the export unchanged; otherwise remove the release directory first or use a fresh --output-dir)"


def step_to_publish(stdout: str) -> tuple[str, list[str]]:
    """The last two lines of a dry run: the sentence that names the step, and the step's words as a shell reads them."""
    sentence, step = stdout.splitlines()[-2:]
    return sentence, shlex.split(step)


def git(repo: Path, *args: str) -> str:
    import os

    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True).stdout.strip()


# The repository CITATION.cff names, which the release DATA.md cites: every gh call is pinned to it.
REPOSITORY = "github.com/LucaAlv/open-parlament"


class Runner:
    """Runs git for real in the temporary repository, answers gh from a script, and records everything."""

    def __init__(self, gh_tags=(), gh_list_fails=False, gh_view_exists=(), gh_list_stdout=None, gh_create_fails=False, git_tag_fails=False, missing=(), remote_tags=(), ls_remote_fails=False, ls_remote_stdout=None, origin_url="https://github.com/LucaAlv/open-parlament.git", gh_assets=None, gh_download_fails=False, gh_download_writes_nothing=False, gh_raises=None, real_gh=None, serves_previous=False, ls_remote_raises=None, real_git_ls_remote=None, gh_drafts=()):
        self.origin_url = origin_url
        # The release the --previous-manifest names published exactly that file (ReleaseTestCase.run_script).
        self.serves_previous = serves_previous
        # An exception every gh call raises (gh cannot be run), and (subcommand, script): the one gh call a real
        # process answers, with the very arguments publish passes to run (timeout, encoding).
        self.gh_raises = gh_raises
        self.real_gh = real_gh
        # tag -> the datenstand.json bytes that release published (gh release download).
        self.gh_assets = dict(gh_assets or {})
        self.gh_download_fails = gh_download_fails
        self.gh_download_writes_nothing = gh_download_writes_nothing
        self.calls: list[list[str]] = []
        self.missing = tuple(missing)
        self.gh_tags = list(gh_tags)
        # Tags of draft releases gh release list shows beside the published ones (isDraft true).
        self.gh_drafts = list(gh_drafts)
        self.gh_list_fails = gh_list_fails
        self.gh_list_stdout = gh_list_stdout
        self.gh_create_fails = gh_create_fails
        self.git_tag_fails = git_tag_fails
        self.remote_tags = list(remote_tags)
        self.ls_remote_fails = ls_remote_fails
        self.ls_remote_stdout = ls_remote_stdout
        # An exception every git ls-remote raises (only once it was given a timeout), and a script a real process
        # answers git ls-remote with, run with the very arguments publish passes to run (TODOS (ai)).
        self.ls_remote_raises = ls_remote_raises
        self.real_git_ls_remote = real_git_ls_remote

    def __call__(self, command, **kwargs):
        self.calls.append(list(command))
        if command[0] in self.missing:
            raise FileNotFoundError(2, "No such file or directory", command[0])
        if command[0] == "gh":
            if self.gh_raises is not None:
                raise self.gh_raises
            if self.real_gh and command[1:3] == ["release", self.real_gh[0]]:
                return subprocess.run([str(self.real_gh[1]), *command[1:]], **kwargs)
            if command[1:3] == ["release", "list"]:
                if self.gh_list_fails:
                    return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 401")
                # gh lists the newest first and stops at --limit; gh_list_stdout is returned as given.
                listed = [{"tagName": tag, "isDraft": False} for tag in self.gh_tags] + [{"tagName": tag, "isDraft": True} for tag in self.gh_drafts]
                stdout = self.gh_list_stdout if self.gh_list_stdout is not None else json.dumps(listed[:int(command[command.index("--limit") + 1])])
                return SimpleNamespace(returncode=0, stdout=stdout, stderr="")
            if command[1:3] == ["release", "download"]:
                if self.gh_download_fails:
                    return SimpleNamespace(returncode=1, stdout="", stderr="error connecting to api.github.com")
                if self.gh_download_writes_nothing:
                    return SimpleNamespace(returncode=0, stdout="", stderr="")
                if command[3] not in self.gh_assets:
                    return SimpleNamespace(returncode=1, stdout="", stderr="release not found")
                (Path(command[command.index("--dir") + 1]) / "datenstand.json").write_bytes(self.gh_assets[command[3]])
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            if command[1:3] == ["release", "create"]:
                if self.gh_create_fails:
                    return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 422: Validation Failed")
                return SimpleNamespace(returncode=0, stdout="https://example.invalid/release", stderr="")
            raise AssertionError(f"unexpected gh call {command}")
        if command[:4] == ["git", "remote", "get-url", "origin"]:
            # The temporary repository has no remote; answer as the checkout's origin would.
            if self.origin_url is None:
                return SimpleNamespace(returncode=2, stdout="", stderr="error: No such remote 'origin'")
            return SimpleNamespace(returncode=0, stdout=self.origin_url + "\n", stderr="")
        if command[:2] == ["git", "ls-remote"]:
            # The temporary repository has no remote; answer as origin would.
            if self.ls_remote_raises is not None:
                if "timeout" not in kwargs:
                    raise AssertionError("git ls-remote without timeout= would hang")
                raise self.ls_remote_raises
            if self.real_git_ls_remote:
                return subprocess.run([str(self.real_git_ls_remote), *command[2:]], **kwargs)
            if self.ls_remote_fails:
                return SimpleNamespace(returncode=128, stdout="", stderr="fatal: 'origin' does not appear to be a git repository")
            if self.ls_remote_stdout is not None:
                return SimpleNamespace(returncode=0, stdout=self.ls_remote_stdout, stderr="")
            asked = command[-1]
            lines = [f"{'0' * 40}\t{ref}" for ref in (f"refs/tags/{tag}" for tag in self.remote_tags) if fnmatch.fnmatchcase(ref, asked)]
            return SimpleNamespace(returncode=0, stdout="".join(line + "\n" for line in lines), stderr="")
        if self.git_tag_fails and command[:2] == ["git", "tag"]:
            return SimpleNamespace(returncode=128, stdout="", stderr="fatal: not a git repository")
        return subprocess.run(command, **{**kwargs, "capture_output": True, "text": True})

    def gh(self, *prefix):
        return [call for call in self.calls if call[0] == "gh" and call[1 : 1 + len(prefix)] == list(prefix)]


class ReleaseTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(tempfile.mkdtemp()).resolve()
        cls.repo = cls.root / "repo"
        cls.repo.mkdir()
        git(cls.repo, "init", "-q")
        git(cls.repo, "config", "user.email", "t@example.org")
        git(cls.repo, "config", "user.name", "t")
        for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
            target = cls.repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(data_manifest.REPO_ROOT / relative, target)
        # The synthetic store reuses real sitting numbers (20/101) the shipped
        # review names, so this repository reviews nothing; the export below
        # reads its codebook inputs from here.
        (cls.repo / data_manifest.CODEBOOK_INPUT_FILES["vote_links"]).write_text(cls.vote_links_text(), encoding="utf-8")
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-qm", "inputs")
        cls.head = git(cls.repo, "rev-parse", "HEAD")
        db_path = cls.root / "pulse.sqlite"
        _daten_fixture.seed_store(db_path)
        conn = pulse_store.connect(db_path)
        try:
            # Three withheld Reden in 18/7 (ADR 0005), so the export carries real
            # withheld_units rows for the manifest's list to match.
            import test_withholding as tw

            parsed = b.dip.parse_protocol_xml(
                tw.sitting(tw.rede("R0"), *(tw.rede(f"R{i}", name, tw.REFUSED) for i, name in ((1, "Eins"), (2, "Zwei"), (3, "Drei")))),
                reviewed=[],
            )
            pulse_store.persist_report(conn, tw.report(parsed))
            cls.prepare_store(conn)
        finally:
            conn.close()
        cls.exports = cls.root / "exports"
        with mock.patch.object(b.build_revision, "authored_inputs_problem", return_value=None), \
                mock.patch.object(data_manifest, "REPO_ROOT", cls.repo):
            cls.manifest = data_export.export_distribution_data(
                db_path, cls.exports, tag=VERSION, commit=cls.head[:12], license_text=b.default_license_text()
            )
        (protocols,) = [entry["name"] for entry in cls.manifest["files"] if entry["name"].startswith("protocols-")]
        cls.stored = sorted((row["document_number"], row["date"]) for row in publish._csv_rows(cls.exports / cls.manifest["generation"] / protocols))

    #: The reviewed vote links this class's export and commit carry: raw entries (``vote_link_entry``).
    vote_link_entries: list[dict] = []

    @classmethod
    def vote_links_text(cls) -> str:
        if not cls.vote_link_entries:
            return '{"entries": [\n]}\n'
        return publish.reviewed_vote_links.dump(publish.reviewed_vote_links.check({"entries": cls.vote_link_entries}))

    @classmethod
    def prepare_store(cls, conn) -> None:
        """A subclass's change to the store before it is exported."""

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.root, ignore_errors=True)

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()  # the script resolves its directories
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.out = self.work / "out"
        self.exports_copy = self.work / "exports"
        shutil.copytree(self.exports, self.exports_copy)
        self.runner = Runner()
        self.receipt = self.write_receipt()
        self.write_catalog()
        # What DIP lists when --publish asks it, and the newest Wahlperiode each call named.
        self.dip_answer = [self.protocol(number, day) for number, day in self.stored]
        self.dip_asked = []

    def ask_dip(self, newest_wahlperiode):
        self.dip_asked.append(newest_wahlperiode)
        if isinstance(self.dip_answer, Exception):
            raise self.dip_answer
        return self.dip_answer

    @staticmethod
    def passed(**changes) -> dict:
        """The checks of a store gate that passed, with ``changes``."""
        return {**dict.fromkeys(publish.GATE_CHECKS, True), "all_passed": True, **changes}

    def write_receipt(self, **changes) -> Path:
        """The receipt of a store gate that passed for this class's export (validate_store_gate.run_gate), with ``changes``."""
        path = self.work / "gate.json"
        path.write_text(json.dumps({"commit": self.head, "store_sha256": self.manifest["source_sha256"],
                                    "checks": self.passed(), **changes}), encoding="utf-8")
        return path

    @property
    def typed(self) -> list[str]:
        """The arguments run_script gives every run, before those of the test."""
        return ["--exports-dir", str(self.exports_copy), "--output-dir", str(self.out),
                *(["--gate-receipt", str(self.receipt)] if self.receipt else [])]

    @staticmethod
    def protocol(number, day, xml=True) -> dict:
        """One sitting as DIP lists it."""
        fundstelle = {"pdf_url": "https://dserver.bundestag.de/btp/x.pdf"}
        if xml:
            fundstelle["xml_url"] = f"https://dserver.bundestag.de/btp/{number.replace('/', '')}.xml"
        return {"dokumentnummer": number, "datum": day, "fundstelle": fundstelle}

    def write_catalog(self, extra=(), *, payload=None, path=None) -> Path:
        """The DIP catalog an online build leaves next to the exports directory:
        every stored sitting with its XML, a WP 17 sitting (before v1) and a
        Sonderdruck nobody stores, plus ``extra`` (number, date, has_xml)."""
        if payload is None:
            protocols = [self.protocol(number, day) for number, day in self.stored]
            protocols += [self.protocol("17/250", "2013-09-03"), {"dokumentnummer": "SDr 1981", "datum": "1981-01-01"}]
            protocols += [self.protocol(*row) for row in extra]
            payload = {"authoritative": True, "fetched_at": "2026-11-01T08:00:00Z", "protocols": protocols}
        path = path or self.work / "plenarprotokoll-catalog.json"
        path.write_text(json.dumps(payload) if not isinstance(payload, str) else payload, encoding="utf-8")
        return path

    def run_script(self, *args, runner=None, repo_root=None, exports=None):
        runner = runner or self.runner
        if runner.serves_previous and "--previous-manifest" in args:
            path = Path(args[args.index("--previous-manifest") + 1])
            try:
                runner.gh_assets[f"data-{json.loads(path.read_bytes())['tag']}"] = path.read_bytes()
            except (OSError, ValueError, KeyError, TypeError):
                pass  # a file the script refuses before it asks gh
        argv = [*self.typed, *(["--exports-dir", str(exports)] if exports else []), *args]
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = publish.main(argv, repo_root=repo_root or self.repo, run=runner, today=TODAY, ask_dip=self.ask_dip)
        return code, stdout.getvalue(), stderr.getvalue()

    def edit_manifest(self, **changes):
        path = self.exports_copy / "datenstand.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest.update(changes)
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def assert_refused(self, code, stderr, *fragments):
        self.assertEqual(code, 1, stderr)
        for fragment in fragments:
            self.assertIn(fragment, stderr)
        self.assertFalse((self.out / f"data-{VERSION}").exists(), "a refused release leaves no directory")

    def assert_nothing_dangerous_ran(self):
        for call in self.runner.calls:
            self.assertNotEqual(call[:2], ["git", "push"], call)
            self.assertFalse(call[:2] == ["git", "tag"] and "--list" not in call and "-l" not in call, call)
            self.assertNotIn(call[:3], (["gh", "release", "create"], ["gh", "release", "upload"], ["gh", "release", "edit"]), call)
            self.assertNotEqual(call[:2], ["gh", "api"], call)


class DryRunTests(ReleaseTestCase):
    # Value: protects=a dry run writes the complete release directory and prints the exact commands without creating a release; fails_when=a file of the manifest, DATA.md, the changelog or SHA256SUMS is missing, a checksum is wrong, or any gh create/upload, git push or git tag runs; why_new=the release script did not exist; seam=main; no_claim=publish path
    def test_dry_run_writes_the_release_directory_and_runs_nothing_dangerous(self) -> None:
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        names = {path.relative_to(release).as_posix() for path in release.rglob("*")}
        expected = {file["name"] for file in self.manifest["files"]} | {"datenstand.json", "CHANGES.md", "changes.json", "SHA256SUMS"}
        self.assertEqual(names, expected)
        self.assertIn("DATA.md", names)
        self.assertEqual((release / "datenstand.json").read_bytes(), (self.exports_copy / "datenstand.json").read_bytes())
        sums = (release / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        self.assertEqual(sums, sorted(sums, key=lambda line: line.split("  ", 1)[1]))
        listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in sums}
        self.assertEqual(set(listed), expected - {"SHA256SUMS"})
        for name, digest in listed.items():
            self.assertEqual(hashlib.sha256((release / name).read_bytes()).hexdigest(), digest, name)
        changes = json.loads((release / "changes.json").read_text(encoding="utf-8"))
        self.assertTrue(changes["initial_release"])
        self.assertEqual(changes["version"], VERSION)
        self.assertIn("Erste Veröffentlichung", (release / "CHANGES.md").read_text(encoding="utf-8"))
        self.assert_nothing_dangerous_ran()
        self.assertEqual(self.runner.gh(), [])
        self.assertIn("dry run", stdout)

    # Value: protects=the printed instructions name the version, tag, export format, the full site-build flags and the exact gh command with the manifest's commit as target; fails_when=the release's address is wrong or printed without --offline/--data-manifest, a path with a space falls apart, it names another Python or another site than the export came from, the target is HEAD or a short id, or the immutability caveat is missing; why_new=the site build must use this release's manifest and address or every link 404s; seam=main; no_claim=gh behaviour
    def test_dry_run_prints_site_flags_the_gh_command_and_its_caveats(self) -> None:
        self.out = self.work / "a release"
        exports = self.work / "a site" / "data" / "exports"
        shutil.copytree(self.exports, exports)
        self.write_catalog(path=exports.parent / "plenarprotokoll-catalog.json")
        code, stdout, _ = self.run_script("--initial", exports=exports)
        self.assertEqual(code, 0)
        release = self.out / f"data-{VERSION}"
        self.assertIn(f"version: {VERSION}", stdout)
        self.assertIn(f"tag: data-{VERSION}", stdout)
        self.assertIn(f"export format: {self.manifest['export_format']}", stdout)
        fetch = next(line for line in stdout.splitlines() if line.startswith("once published, fetch what the Daten page lists with: "))
        self.assertEqual(shlex.split(fetch.split(": ", 1)[1]), [
            "gh", "release", "download", f"data-{VERSION}", "--repo", REPOSITORY, "--pattern", "changes.json", "--pattern", "datenstand.json",
            "--dir", f".context/published-releases/data-{VERSION}"])
        site = next(line for line in stdout.splitlines() if line.startswith("then build the site with: "))
        self.assertEqual(shlex.split(site.split(": ", 1)[1]), [
            sys.executable, "scripts/build_site.py", "--offline", "--output-dir", str(self.work / "a site"),
            "--data-manifest", str(release / "datenstand.json"),
            "--data-base-url", f"https://{REPOSITORY}/releases/download/data-{VERSION}/", "--data-releases", ".context/published-releases"])
        create = next(line for line in stdout.splitlines() if line.startswith("gh release create"))
        words = shlex.split(create)
        self.assertEqual(words[:4], ["gh", "release", "create", f"data-{VERSION}"])
        self.assertEqual(words[words.index("--target") + 1], self.head)
        self.assertEqual(words[words.index("--notes-file") + 1], str(release / "CHANGES.md"))
        uploaded = words[4 : words.index("--title")]
        self.assertIn(str(release / self.manifest["files"][0]["name"]), uploaded)
        self.assertIn(str(release / "SHA256SUMS"), uploaded)
        self.assertIn("immutability checks: this clone's tags and origin's; --publish also asks gh for existing releases.", stdout)
        self.assertIn("LICENSE-DATA.md", stdout)

    # Value: protects=TODOS "A dry run prints a gh command that skips every --publish gate": the last line of a dry run is
    #   the step to run, the wrapper with this run's own arguments and --publish, under the Python this run used, and the
    #   gh line above it says it is information; fails_when=the gh command is the one offered, an argument with a space
    #   or a repeated flag is lost, or the wrapper is named relative to a directory the operator is not in;
    #   why_new=the dry run printed only the gh command; seam=main; no_claim=that the step succeeds
    def test_a_dry_run_ends_with_the_gated_step_and_marks_gh_as_information(self) -> None:
        self.out = self.work / "a release"
        args = ("--initial", "--confirm-withheld", "18/7:R1", "--confirm-withheld", "18/7:R2")
        code, stdout, stderr = self.run_script(*args)
        self.assertEqual(code, 0, stderr)
        sentence, step = step_to_publish(stdout)
        self.assertEqual(sentence, f"to publish, run this {SAME_FILES}:")
        self.assertEqual(step, [f"PYTHON={sys.executable}", WRAPPER, *self.typed, *args, "--publish"])
        lines = stdout.splitlines()
        (gh,) = [index for index, line in enumerate(lines) if line.startswith("gh release create")]
        self.assertEqual(lines[gh - 1], "for information only, the gh command --publish runs once its checks pass (run by hand, it skips them):")
        self.assertNotIn("would run", stdout)

    # Value: protects=as above: the sentence above the step sends the operator to the refusals first while one is pending
    #   (here an exclusion awaiting a rule), and only then; fails_when=the step reads as ready to run beside a list of
    #   refusals; why_new=as above; seam=main
    def test_the_step_names_the_pending_refusals(self) -> None:
        coverage = self.manifest["coverage"]
        self.edit_manifest(coverage={**coverage, "excluded": [
            *coverage["excluded"], {"document_number": "18/62", "date": None, "reason": "awaiting_rule", "reason_detail": "x"}]})
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("--publish would refuse: 1 exclusions still await", stdout)
        sentence, step = step_to_publish(stdout)
        self.assertEqual(sentence, f'to publish, settle every "--publish would refuse" line above, then run this {SAME_FILES}:')
        self.assertEqual(step[-1], "--publish")

    # Value: protects=the same day, settling a refusal rebuilds the export, so the directory the dry run kept no longer
    #   fits and the sentence says to remove it; fails_when=the sentence offers the step as it stands after a rebuild and
    #   --publish then refuses the kept directory; why_new=review of the gated step, 2026-12-19; seam=main
    def test_after_a_settled_refusal_the_kept_directory_must_go(self) -> None:
        coverage = self.manifest["coverage"]
        self.edit_manifest(coverage={**coverage, "excluded": [
            *coverage["excluded"], {"document_number": "18/62", "date": None, "reason": "awaiting_rule", "reason_detail": "x"}]})
        _, stdout, _ = self.run_script("--initial")
        self.assertIn("with the export unchanged; otherwise remove the release directory first", step_to_publish(stdout)[0])
        self.edit_manifest(coverage=coverage)
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 1)
        self.assertIn("already exists and differs from this release", stderr)
        shutil.rmtree(self.out / f"data-{VERSION}")
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)

    # Value: protects=as above, for the real entry point, which calls main() with no argv; fails_when=the step reads None
    #   or drops the arguments typed at the shell; why_new=as above; seam=main with sys.argv
    def test_the_step_repeats_the_arguments_of_the_command_line(self) -> None:
        typed = [*self.typed, "--initial"]
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["publish_release.py", *typed]), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = publish.main(repo_root=self.repo, run=self.runner, today=TODAY, ask_dip=self.ask_dip)
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertEqual(step_to_publish(stdout.getvalue())[1], [f"PYTHON={sys.executable}", WRAPPER, *typed, "--publish"])

    # Value: protects=the next version is computed from existing data-* tags before the export, so the export can be built with --data-tag; fails_when=an existing tag is ignored or a non-release tag counts; why_new=the export has to be built with the version as its tag; seam=main --next-version; no_claim=remote tags
    def test_next_version_uses_the_local_release_tags(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(publish.main(["--next-version"], repo_root=self.repo, run=self.runner, today=TODAY), 0)
        self.assertEqual(stdout.getvalue().strip(), VERSION)
        git(self.repo, "tag", f"data-{VERSION}")
        git(self.repo, "tag", "v0.1")
        self.addCleanup(git, self.repo, "tag", "-d", f"data-{VERSION}")
        self.addCleanup(git, self.repo, "tag", "-d", "v0.1")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            publish.main(["--next-version"], repo_root=self.repo, run=self.runner, today=TODAY)
        self.assertEqual(stdout.getvalue().strip(), f"{VERSION}.2")

    # Value: protects=a version an earlier release took is not handed out again by a clone that never fetched its tag, so no
    #   gate and export of several hours are built under it; fails_when=only this clone's tags are read, or an origin that
    #   does not answer reads as "no release yet"; why_new=TODOS, release pipeline item 11; seam=main --next-version
    def test_next_version_counts_the_tags_origin_holds(self) -> None:
        for label, runner, code, printed, message in (
                ("origin holds today's", Runner(remote_tags=[f"data-{VERSION}", "data-2026.10.01", "v0.1"]), 0, f"{VERSION}.2\n", ""),
                ("origin does not answer", Runner(ls_remote_fails=True), 1, "", "cannot ask origin for its release tags")):
            stdout, stderr = io.StringIO(), io.StringIO()
            with self.subTest(label), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.assertEqual(publish.main(["--next-version"], repo_root=self.repo, run=runner, today=TODAY), code)
                self.assertEqual(stdout.getvalue(), printed)
                self.assertIn(message, stderr.getvalue())


class WrapperTests(unittest.TestCase):
    # Value: protects=the shell wrapper reaches the Python script and passes its arguments through; fails_when=the wrapper is not executable or drops arguments; why_new=the TODO names scripts/publish_release.sh; seam=the wrapper; no_claim=release logic
    def test_the_shell_wrapper_runs_the_script(self) -> None:
        import os
        import sys

        wrapper = data_manifest.REPO_ROOT / "scripts" / "publish_release.sh"
        self.assertTrue(os.access(wrapper, os.X_OK))
        result = subprocess.run([str(wrapper), "--help"], env={**os.environ, "PYTHON": sys.executable}, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--publish", result.stdout)
        self.assertIn("ADR 0003", result.stdout)


class RefusalTests(ReleaseTestCase):
    # Value: protects=text that cannot be written as UTF-8 (a lone surrogate in the changes file) ends in one error line and
    #   leaves no release directory; fails_when=UnicodeEncodeError, a ValueError, escapes main as a traceback; why_new=
    #   TODOS, release pipeline item 11; seam=main
    def test_a_lone_surrogate_in_the_changes_file_is_refused_in_one_line(self) -> None:
        changes = self.work / "changes.json"
        changes.write_text(json.dumps({"summary": "x \ud800"}), encoding="utf-8")
        code, _, stderr = self.run_script("--initial", "--changes", str(changes))
        self.assert_refused(code, stderr, "surrogates not allowed")
        self.assertEqual(list(self.out.iterdir()) if self.out.exists() else [], [])

    # Value: protects=a release is refused unless it is the initial one or says what it follows; fails_when=missing --initial/--previous-manifest is guessed as initial; why_new=release 2 from a fresh clone sees no local tags and would be labelled initial; seam=main; no_claim=changelog content
    def test_initial_or_previous_manifest_is_required(self) -> None:
        code, _, stderr = self.run_script()
        self.assert_refused(code, stderr, "--initial", "--previous-manifest")
        code, _, stderr = self.run_script("--initial", "--previous-manifest", str(self.exports_copy / "datenstand.json"))
        self.assert_refused(code, stderr, "not both")

    # Value: protects=a release whose export was not built with a release tag, a clean commit that exists, authored inputs of that commit and intact files is refused naming the problem; fails_when=a local export, dirty or unverified revision, unknown commit, inputs differing from the commit, a flipped byte, or an extra or missing file passes; why_new=the script is the release gate; seam=main; no_claim=every manifest rule (validate_manifest does that)
    def test_a_release_is_refused_unless_the_export_is_exactly_the_clean_commit(self) -> None:
        generation = self.exports_copy / self.manifest["generation"]
        sqlite_name = self.manifest["files"][0]["name"]

        def flip():
            data = bytearray((generation / sqlite_name).read_bytes())
            data[-1] ^= 1
            (generation / sqlite_name).write_bytes(bytes(data))

        cases = {
            "local tag": (lambda: self.edit_manifest(tag="local"), "release version"),
            "dirty revision": (lambda: self.edit_manifest(commit=self.head[:12] + "-dirty-01234567"), "clean"),
            "unverified revision": (lambda: self.edit_manifest(commit=self.head[:12] + "-unverified"), "clean"),
            "no revision": (lambda: self.edit_manifest(commit=None), "clean"),
            "unknown commit": (lambda: self.edit_manifest(commit="0123456789ab"), "not a commit of this repository"),
            "inputs differ from the commit": (lambda: self.edit_manifest(codebook_inputs={**self.manifest["codebook_inputs"], "docs/data-methods.md": "0" * 64}), "docs/data-methods.md"),
            "flipped byte": (flip, "sha256"),
            "extra file": (lambda: (generation / "extra.txt").write_text("x"), "extra.txt"),
            "missing file": (lambda: (generation / self.manifest["files"][-1]["name"]).unlink(), f"missing file {self.manifest['files'][-1]['name']}"),
            "unusable manifest": (lambda: self.edit_manifest(files=[]), "not a usable"),
            "no Stammdaten": (lambda: self.edit_manifest(stammdaten=None), "MdB-Stammdaten"),
        }
        for label, (tamper, fragment) in cases.items():
            with self.subTest(label):
                shutil.rmtree(self.exports_copy)
                shutil.copytree(self.exports, self.exports_copy)
                tamper()
                code, _, stderr = self.run_script("--initial")
                self.assert_refused(code, stderr, fragment)
        self.assert_nothing_dangerous_ran()

    # Value: protects=a version that already exists as a tag is never reused, and an existing output directory is never overwritten; fails_when=an existing local data-<version> tag or output directory is accepted; why_new=releases are immutable; seam=main; no_claim=remote tags (see the publish tests)
    def test_an_existing_tag_or_output_directory_is_refused(self) -> None:
        git(self.repo, "tag", f"data-{VERSION}")
        try:
            code, _, stderr = self.run_script("--initial")
            self.assert_refused(code, stderr, f"data-{VERSION}", "already exists")
        finally:
            git(self.repo, "tag", "-d", f"data-{VERSION}")
        release = self.out / f"data-{VERSION}"
        release.mkdir(parents=True)
        (release / "x").write_text("x")
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 1)
        self.assertIn("already exists and differs from this release", stderr)
        self.assertIn("remove it or use a fresh --output-dir", stderr)
        self.assertEqual([path.name for path in release.iterdir()], ["x"], "an existing release directory is left untouched")
        self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"], "no staging directory is left behind")

    # Value: protects=TODOS (ax): the oldest published data release is still found past gh release list's first 1000
    #   entries (code releases count too), so --publish says "releases are immutable" and not the orphan-tag advice;
    #   fails_when=remote_versions reads one --limit 1000 answer; why_new=a list cut at the limit drops the oldest
    #   release; seam=main with a recorded gh release list that honours --limit; no_claim=how gh pages inside one call
    def test_publish_finds_a_data_release_past_the_first_thousand_releases(self) -> None:
        tag = f"data-{VERSION}"
        git(self.repo, "tag", tag)
        try:
            runner = Runner(gh_tags=[*(f"v0.48.{n}.0" for n in range(1000)), tag], remote_tags=[tag])
            code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
            self.assert_refused(code, stderr, f"release {tag} already exists; releases are immutable")
            self.assertNotIn("has no published release", stderr)
            limits = [call[call.index("--limit") + 1] for call in runner.gh("release", "list")]
            self.assertEqual(limits, ["1000", "2000"])
            self.assertEqual(runner.gh("release", "create"), [])
        finally:
            git(self.repo, "tag", "-d", tag)

    # Value: protects=TODOS (an): under --publish a local data-<version> tag with no published gh release is still
    #   refused, with advice for its case (on origin: the orphan-tag message that names gh release view and the
    #   delete; only here: git tag -d), and only a published release reads "releases are immutable"; a dry run, which
    #   does not ask gh for its releases, says it cannot tell the two apart; fails_when=a fetched orphan tag gets "build a new version"
    #   and never the delete advice, or a local tag is dropped and gh release create runs over it; why_new=the local
    #   "already exists" check fired before remote_tag_exists; seam=main with a recorded git ls-remote and gh;
    #   no_claim=how the tag came to be local
    def test_publish_names_the_recovery_for_a_local_tag_without_a_release(self) -> None:
        tag = f"data-{VERSION}"
        git(self.repo, "tag", tag)
        try:
            for label, runner, says, never in (
                ("on origin too", Runner(remote_tags=[tag]),
                 ("already exists on origin but has no published release", f"gh release view {tag} --repo {REPOSITORY}",
                  f"git tag -d {tag}"), "releases are immutable"),
                ("only in this clone", Runner(),
                 ("is in this clone but not on origin", f"github.com/LucaAlv/open-parlament has no published release",
                  f"git tag -d {tag}"), "releases are immutable"),
                ("a published release", Runner(gh_tags=[tag]), ("releases are immutable",), "git tag -d"),
            ):
                with self.subTest(label):
                    code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                    self.assert_refused(code, stderr, *says)
                    self.assertNotIn(never, stderr)
                    self.assertEqual(runner.gh("release", "create"), [])
                    shutil.rmtree(self.out, ignore_errors=True)
            with self.subTest("a dry run"):
                code, _, stderr = self.run_script("--initial")
                # A dry run with --previous-manifest does ask origin (git ls-remote), only never gh's release list.
                self.assert_refused(code, stderr, f"release {tag} already exists as a tag in this clone",
                                    "a dry run does not ask gh for its releases", "--publish asks origin and gh")
                self.assertNotIn("asks no remote", stderr)
        finally:
            git(self.repo, "tag", "-d", tag)

    # Value: protects=--initial is refused while data releases exist locally; fails_when=a clone with release tags can label a release initial; why_new=the initial flag is explicit but must still be true; seam=main; no_claim=remote releases (publish tests)
    def test_initial_is_refused_when_release_tags_exist(self) -> None:
        git(self.repo, "tag", "data-2026.10.01")
        try:
            code, _, stderr = self.run_script("--initial")
        finally:
            git(self.repo, "tag", "-d", "data-2026.10.01")
        self.assert_refused(code, stderr, "--initial", "2026.10.01")

    # Value: protects=a dry run calls no release the first one while origin holds a data tag this clone never fetched;
    #   fails_when=the dry run writes "Erste Veröffentlichung." and only --publish, hours later, refuses; why_new=TODOS,
    #   release pipeline item 11: the dry run's --initial check saw local tags only; seam=main
    def test_a_dry_run_of_a_first_release_asks_origin_for_earlier_ones(self) -> None:
        code, _, stderr = self.run_script("--initial", runner=Runner(remote_tags=["data-2026.10.01"]))
        self.assert_refused(code, stderr, "--initial, but origin holds the data tags data-2026.10.01", "--previous-manifest", "gh release view")

    # Value: protects=without an answer from the release's repository a dry run still rehearses, and says what it could not
    #   check; fails_when=it is refused offline, or keeps silent and reads as checked; why_new=as above; seam=main
    def test_a_dry_run_that_cannot_ask_origin_says_so(self) -> None:
        for label, runner, note in (
                ("no answer", Runner(ls_remote_fails=True), "--publish would refuse: cannot ask origin for its release tags"),
                ("another repository", Runner(origin_url="https://github.com/someone/fork.git"), "--publish would refuse: origin (github.com/someone/fork) is not")):
            with self.subTest(label):
                shutil.rmtree(self.out, ignore_errors=True)
                code, stdout, stderr = self.run_script("--initial", runner=runner)
                self.assertEqual(code, 0, stderr)
                self.assertIn(note, stdout)
                self.assertTrue(step_to_publish(stdout)[0].startswith('to publish, settle every "--publish would refuse" line above'))

    # Value: protects=no text of a release names a path of the machine it was made on; fails_when=the changelog, which only
    #   the release script writes, or the licence file skips the rules every page and DATA.md pass; why_new=TODOS, release
    #   pipeline item 11: CHANGES.md, changes.json and LICENSE-DATA.md were not checked; seam=main, denied_text_problem
    def test_a_text_with_a_local_path_is_refused(self) -> None:
        changes = self.work / "changes.json"
        changes.write_text(json.dumps({"summary": "Erste Veröffentlichung.", "notes": ["Bericht: /Users/jemand/report.md"]}), encoding="utf-8")
        code, _, stderr = self.run_script("--initial", "--changes", str(changes))
        self.assert_refused(code, stderr, "CHANGES.md:", "changes.json:", "local-path")
        self.assertNotIn("jemand", stderr)
        self.assertEqual(list(self.out.iterdir()), [])
        for name in ("LICENSE-DATA.md", "DATA.md", "README.de.md", "README.en.md", "datenstand.json"):
            with self.subTest(name):
                shutil.rmtree(self.out, ignore_errors=True)
                shutil.copytree(self.exports_copy / self.manifest["generation"], self.out)
                shutil.copyfile(self.exports_copy / "datenstand.json", self.out / "datenstand.json")
                self.assertIsNone(publish.denied_text_problem(self.out, self.manifest))
                with (self.out / name).open("a", encoding="utf-8") as text:
                    text.write("\nsiehe file:///tmp/x\n")
                self.assertIn(f"{name}:", publish.denied_text_problem(self.out, self.manifest))

    # Value: protects=the released files are their own: writing into the export afterwards changes no release, and an export
    #   file that is a link reaches the release as a file; fails_when=the release directory shares the export's inodes or
    #   copies a link; why_new=TODOS, release pipeline item 7; seam=main
    def test_a_release_shares_no_file_with_the_export(self) -> None:
        folder = self.exports_copy / self.manifest["generation"]
        (folder / "DATA.md").rename(self.work / "DATA.md")
        (folder / "DATA.md").symlink_to(self.work / "DATA.md")
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        for path in release.iterdir():
            self.assertFalse(path.is_symlink(), path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644, path)
        for source in folder.iterdir():
            with source.open("ab") as handle:
                handle.write(b"later")
        for entry in self.manifest["files"]:
            self.assertEqual(hashlib.sha256((release / entry["name"]).read_bytes()).hexdigest(), entry["sha256"], entry["name"])

    # Value: protects=missing arguments, a bad base URL, an unreadable manifest or previous manifest, and a failing git tag listing each refuse with exit 1 and one message, leaving no release directory and running no gh call; fails_when=any of them is read as an empty value, raises a traceback, or lets the release continue; why_new=the existing refusals cover the export's content, not the script's own inputs; seam=main (git tag via a recorded runner); no_claim=message wording beyond the quoted fragment
    def test_unusable_script_inputs_are_refused_cleanly(self) -> None:
        manifest_path = self.exports_copy / "datenstand.json"
        previous_missing = str(self.work / "no-such-previous.json")
        garbage = self.work / "garbage.json"
        garbage.write_text("{nope", encoding="utf-8")
        not_an_object = self.work / "list.json"
        not_an_object.write_text("[1, 2]", encoding="utf-8")
        # Item 10a: JSON null read as None labelled a follow-up release the first one.
        null_previous = self.work / "null.json"
        null_previous.write_text("null", encoding="utf-8")
        number_previous = self.work / "number.json"
        number_previous.write_text("7", encoding="utf-8")
        # Ship findings item 15: an integer past 4300 digits or a deep nesting ended in a traceback.
        huge_int_previous = self.work / "huge-int.json"
        huge_int_previous.write_text('{"tag": ' + "9" * 5000 + "}", encoding="utf-8")
        deep_previous = self.work / "deep.json"
        deep_previous.write_text("[" * 100_000, encoding="utf-8")
        shapeless_previous = self.work / "shapeless.json"
        shapeless_previous.write_text(json.dumps({"tag": "2026.10.01", "protocols": [], "votes": {"count": 1}}), encoding="utf-8")

        cases = [
            ("missing --exports-dir", lambda: None, ["--initial"], "--exports-dir and --output-dir are required", None, True),
            ("manifest absent", manifest_path.unlink, ["--initial"], "cannot read manifest", None, False),
            ("manifest not JSON", lambda: manifest_path.write_text("{nope", encoding="utf-8"), ["--initial"], "cannot read manifest", None, False),
            ("previous manifest absent", lambda: None, ["--previous-manifest", previous_missing], "cannot read previous manifest", None, False),
            ("previous manifest not JSON", lambda: None, ["--previous-manifest", str(garbage)], "cannot read previous manifest", None, False),
            ("manifest with an integer past 4300 digits", lambda: manifest_path.write_text('{"total_rows": ' + "9" * 5000 + "}", encoding="utf-8"), ["--initial"], "cannot read manifest", None, False),
            ("previous manifest with an integer past 4300 digits", lambda: None, ["--previous-manifest", str(huge_int_previous)], "cannot read previous manifest", None, False),
            ("previous manifest nested too deep", lambda: None, ["--previous-manifest", str(deep_previous)], "cannot read previous manifest", None, False),
            ("git tag listing fails", lambda: None, ["--initial"], "git tag --list failed", Runner(git_tag_fails=True), False),
            # /ship review 2026-10-31: these three ended in a traceback.
            ("previous manifest not an object", lambda: None, ["--previous-manifest", str(not_an_object)], "previous manifest", None, False),
            ("previous manifest null", lambda: None, ["--previous-manifest", str(null_previous)], "is not a datenstand.json (a JSON object)", None, False),
            ("previous manifest a number", lambda: None, ["--previous-manifest", str(number_previous)], "is not a datenstand.json (a JSON object)", None, False),
            ("previous manifest without the changelog fields", lambda: None, ["--previous-manifest", str(shapeless_previous)], "missing export_format", None, False),
            ("git not installed", lambda: None, ["--initial"], "git", Runner(missing=("git",)), False),
        ]
        for label, tamper, extra, fragment, runner, no_dirs in cases:
            with self.subTest(label):
                shutil.rmtree(self.exports_copy)
                shutil.copytree(self.exports, self.exports_copy)
                shutil.rmtree(self.out, ignore_errors=True)
                tamper()
                runner = runner or Runner()
                argv = list(extra) if no_dirs else ["--exports-dir", str(self.exports_copy), "--output-dir", str(self.out), *extra]
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = publish.main(argv, repo_root=self.repo, run=runner, today=TODAY, ask_dip=self.ask_dip)
                err = stderr.getvalue()
                self.assert_refused(code, err, fragment)
                self.assertTrue(err.startswith("error: ") and "error: error:" not in err, err)
                self.assertEqual(runner.gh(), [])

    # Value: protects=a release build that fails part-way (here: writing CHANGES.md) exits 1 with one "error:" line, leaves no .building-* staging directory and no data-<version> directory, and the same command succeeds afterwards; fails_when=the staging directory or a half-written release stays behind, the OS error escapes as a traceback, or blocks the retry as "already exists"; why_new=build_release_directory's rollback was never triggered; seam=main with release_changes.render_markdown failing; no_claim=other failure points or a killed process
    def test_a_failed_release_build_leaves_nothing_behind(self) -> None:
        stderr = io.StringIO()
        with mock.patch.object(publish.release_changes, "render_markdown", side_effect=OSError("disk full")):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
                code = publish.main(["--exports-dir", str(self.exports_copy), "--output-dir", str(self.out), "--initial"], repo_root=self.repo, run=self.runner, today=TODAY)
        self.assertEqual(code, 1)
        self.assertTrue(stderr.getvalue().startswith("error: ") and "disk full" in stderr.getvalue(), stderr.getvalue())
        self.assertEqual(list(self.out.iterdir()), [])
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"])


    # Value: protects=an export file or datenstand.json replaced after verify_export checked it never reaches the release directory: the staging copy is checked against the verified manifest bytes and every file's size and sha256 before the rename; fails_when=build_release_directory re-reads and links whatever the export holds by then (release item 5, TOCTOU); why_new=release item 5; seam=main with verify_export wrapped to swap a file after it returns; no_claim=a swap during the final rename
    def test_a_file_swapped_after_verification_is_refused_before_the_rename(self) -> None:
        real_verify = publish.verify_export

        def swap_manifest(exports_dir: Path) -> None:
            path = exports_dir / "datenstand.json"
            path.write_text(path.read_text(encoding="utf-8").replace('"total_rows":', '"total_rows" :', 1), encoding="utf-8")

        def swap_data_md(exports_dir: Path) -> None:
            target = exports_dir / self.manifest["generation"] / "DATA.md"
            content = target.read_bytes() + b"\nnachtraeglich\n"
            target.unlink()  # a new file, as an export that is replaced writes it
            target.write_bytes(content)

        for label, swap, fragment in (
            ("datenstand.json", swap_manifest, "datenstand.json changed after it was verified"),
            ("a generation file", swap_data_md, "DATA.md changed after it was verified"),
        ):
            with self.subTest(label):
                shutil.rmtree(self.exports_copy)
                shutil.copytree(self.exports, self.exports_copy)
                shutil.rmtree(self.out, ignore_errors=True)

                def verify_then_swap(exports_dir, repo_root, swap=swap):
                    result = real_verify(exports_dir, repo_root)
                    swap(exports_dir)
                    return result

                with mock.patch.object(publish, "verify_export", side_effect=verify_then_swap):
                    code, _, stderr = self.run_script("--initial")
                self.assert_refused(code, stderr, fragment, "export it again")
                self.assertEqual(list(self.out.iterdir()), [], "no staging directory is left behind")

    # Value: protects=the withheld lists are held against the rows that go out, not against what the export held a moment
    #   before; fails_when=an export replaced while the lists are read, and put back before the copy, hides a mismatch;
    #   why_new=TODOS, release pipeline item 12 (c); seam=main with the first read wrapped to swap the file
    def test_the_withheld_lists_are_checked_on_the_copy_that_goes_out(self) -> None:
        folder = self.exports_copy / self.manifest["generation"]
        (name,) = [entry["name"] for entry in self.manifest["files"] if entry["name"].startswith("withheld_units-")]
        rows = gzip.decompress((folder / name).read_bytes())
        self.edit_manifest(withheld_reden=[{**unit, "reason": "reviewed"} for unit in self.manifest["withheld_reden"]])
        real = publish.withheld_export_problem
        calls = []

        def swapped(manifest, directory):
            calls.append(directory)
            if len(calls) > 1:
                return real(manifest, directory)
            (folder / name).write_bytes(gzip.compress(rows.replace(b"refused_nested_contribution", b"reviewed")))
            try:
                return real(manifest, directory)
            finally:
                (folder / name).write_bytes(original)

        original = (folder / name).read_bytes()
        with mock.patch.object(publish, "withheld_export_problem", side_effect=swapped):
            code, _, stderr = self.run_script("--initial")
        self.assert_refused(code, stderr, "withheld_reden does not match the exported withheld_units rows")

    # Value: protects=relative --output-dir/--exports-dir run from outside the repository reach gh as absolute paths, and an output path with "#" is refused before anything is written; fails_when=gh (run with cwd=repo_root) is handed a relative asset path that resolves elsewhere, or "#" splits a path into an asset label; why_new=release item 10b (P1), reachable once --publish opens; seam=main from another cwd; no_claim=gh's own path handling (mocked)
    def test_relative_directories_reach_gh_as_absolute_paths_and_a_hash_is_refused(self) -> None:
        import os

        previous_cwd = os.getcwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, previous_cwd)
        argv = ["--exports-dir", "exports", "--output-dir", "out", "--initial"]
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = publish.main(argv, repo_root=self.repo, run=self.runner, today=TODAY)
        self.assertEqual(code, 0, stderr.getvalue())
        create = shlex.split(next(line for line in stdout.getvalue().splitlines() if line.startswith("gh release create")))
        paths = create[4 : create.index("--title")] + [create[create.index("--notes-file") + 1]]
        release = (self.work / "out" / f"data-{VERSION}").resolve()
        for path in paths:
            self.assertTrue(Path(path).is_absolute(), path)
            self.assertTrue(Path(path).is_relative_to(release), path)
        hashed = self.work / "rel#1"
        argv = ["--exports-dir", str(self.exports_copy), "--output-dir", str(hashed), "--initial"]
        stderr = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
            code = publish.main(argv, repo_root=self.repo, run=Runner(), today=TODAY)
        self.assertEqual(code, 1)
        self.assertIn("'#'", stderr.getvalue())
        self.assertFalse(hashed.exists())


class ReleaseRepositoryTests(unittest.TestCase):
    # Value: protects=the release is published to the GitHub repository CITATION.cff names, the one a release DATA.md cites, whatever GH_REPO or gh's default says; fails_when=a non-GitHub or malformed repository-code yields a --repo value, or a GitHub URL is not reduced to owner/name; why_new=gh release create resolved its repository itself, so a DATA.md could cite a repository the release is not in (Codex, ship of the release-citation change); seam=none; no_claim=gh's own --repo handling (mocked)
    def test_github_repository_reads_owner_and_name(self) -> None:
        for url, expected in (
            ("https://github.com/LucaAlv/open-parlament", "LucaAlv/open-parlament"),
            ("https://github.com/a-b/c.d.git", "a-b/c.d"),
            ("https://gitlab.com/a/b", None),
            ("https://github.com/a", None),
            ("https://github.com/a/b/c", None),
            ("https://github.com.evil.example/a/b", None),
            ("https://github.com/../b", None),
        ):
            with self.subTest(url=url):
                self.assertEqual(publish.github_repository(url), expected)


    # Value: protects=an origin URL counts as a github.com repository only when its host is github.com, whatever credentials, fragments or queries it carries; fails_when=a crafted origin whose real host is elsewhere is read as the cited repository, so another server answers the tag checks (Codex fix-check); why_new=the origin check is new; seam=none; no_claim=git's own URL parsing beyond these forms
    def test_remote_github_repository_needs_github_as_the_host(self) -> None:
        for url, expected in (
            ("https://github.com/LucaAlv/open-parlament.git", "LucaAlv/open-parlament"),
            ("https://x-access-token:T@github.com/LucaAlv/open-parlament.git", "LucaAlv/open-parlament"),
            ("git@github.com:LucaAlv/open-parlament.git", "LucaAlv/open-parlament"),
            ("ssh://git@github.com/LucaAlv/open-parlament", "LucaAlv/open-parlament"),
            ("https://evil.example#@github.com/LucaAlv/open-parlament.git", None),
            ("https://evil.example?@github.com/LucaAlv/open-parlament.git", None),
            ("https://github.com/LucaAlv/open-parlament.git?x=1", None),
            ("https://github.com/LucaAlv/open-parlament.git#frag", None),
            ("https://github.com:8443/LucaAlv/open-parlament", None),
            ("https://github.com.evil.example/LucaAlv/open-parlament", None),
            ("http://github.com/LucaAlv/open-parlament", None),
            ("https://[bad", None),
            ("ssh://git:secret%40evil.example%2f@github.com/LucaAlv/open-parlament.git", None),
            ("ssh://git:pw@github.com/LucaAlv/open-parlament.git", None),
            ("https://tok%40evil.example%2f@github.com/LucaAlv/open-parlament.git", None),
            ("https://github.com/LucaAlv%2fx/open-parlament", None),
            ("git@github.com:LucaAlv/open-parlament.git?x", None),
            ("https://github.com/LucaAlv/open-parlament.git.git", "LucaAlv/open-parlament.git"),
            ("git@github.com:LucaAlv/open-parlament.git.git", "LucaAlv/open-parlament.git"),
            ("https://GITHUB.COM/LucaAlv/open-parlament.git", "LucaAlv/open-parlament"),
            ("git@GitHub.com:LucaAlv/open-parlament", "LucaAlv/open-parlament"),
            ("https://github.com/./open-parlament", None),
            ("git@g\u0131thub.com:LucaAlv/open-parlament.git", None),
            ("https://g\u0131thub.com/LucaAlv/open-parlament", None),
            ("https://github.com/Luca\u212aAlv/open-parlament", None),
        ):
            with self.subTest(url=url):
                self.assertEqual(publish.remote_github_repository(url), expected)


class LineEndingTests(unittest.TestCase):
    # Value: protects=a core.autocrlf=true checkout (CRLF working tree, LF commit) hashes its authored inputs exactly as the release script hashes the committed blobs; fails_when=the exporter hashes CRLF bytes, so a clean checkout builds an export the release script refuses as "differs from commit"; why_new=release item 10d (P1); seam=_read_codebook_inputs vs build_revision.blob_sha256; no_claim=other git filters (eol attributes, smudge)
    def test_autocrlf_checkout_hashes_the_inputs_like_the_committed_blobs(self) -> None:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        repo = root / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        git(repo, "config", "user.email", "t@example.org")
        git(repo, "config", "user.name", "t")
        git(repo, "config", "core.autocrlf", "true")
        for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
            target = repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(data_manifest.REPO_ROOT / relative, target)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "inputs")
        for relative in data_manifest.CODEBOOK_INPUT_FILES.values():
            (repo / relative).unlink()
        git(repo, "checkout", "--", ".")
        head = git(repo, "rev-parse", "HEAD")
        some = repo / data_manifest.CODEBOOK_INPUT_FILES["methods"]
        self.assertIn(b"\r\n", some.read_bytes(), "the checkout must hold CRLF for this test to mean anything")
        with mock.patch.object(data_manifest, "REPO_ROOT", repo):
            inputs = data_export._read_codebook_inputs()
        self.assertEqual(inputs.sha256, {relative: b.build_revision.blob_sha256(repo, head, relative) for relative in data_manifest.CODEBOOK_INPUT_FILES.values()})
        self.assertNotIn("\r", inputs.methods)


class PublishTests(ReleaseTestCase):
    # Value: protects=a release refuses an export whose manifest lists no LICENSE-DATA.md, an empty one, or one that is not the file the manifest commit holds, before any gh call and before writing anything; fails_when=a release can be created without the data licence, with an empty one (deferred item 6), or with bytes that differ from the commit; why_new=the licence file moved from a working-tree copy into every export (O3); seam=main; no_claim=licence content
    def test_a_release_refuses_a_missing_empty_or_foreign_licence_file(self) -> None:
        manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
        generation = self.exports_copy / manifest["generation"]
        (licence,) = [entry for entry in manifest["files"] if entry["kind"] == "license"]

        def drop_entry() -> None:
            (generation / "LICENSE-DATA.md").unlink()
            self.edit_manifest(files=[entry for entry in manifest["files"] if entry["kind"] != "license"])

        def rewrite(content: bytes) -> None:
            (generation / "LICENSE-DATA.md").write_bytes(content)
            self.edit_manifest(files=[
                {**entry, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()} if entry is licence else entry
                for entry in manifest["files"]
            ])

        cases = [
            ("not listed", drop_entry, "license needs exactly one typed LICENSE-DATA.md"),
            ("empty", lambda: rewrite(b""), "is not the LICENSE-DATA.md of commit"),
            ("not the commit's", lambda: rewrite(b"# Andere Lizenz\n\n## Short string\n\n> frei\n"), "is not the LICENSE-DATA.md of commit"),
        ]
        for label, tamper, fragment in cases:
            with self.subTest(label):
                shutil.rmtree(self.exports_copy)
                shutil.copytree(self.exports, self.exports_copy)
                runner = Runner()
                tamper()
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assert_refused(code, stderr, fragment)
                self.assertFalse(self.out.exists())
                self.assertEqual(runner.gh("release", "create"), [])

    # Value: protects=the release's LICENSE-DATA.md is the export's (the bytes the manifest commit holds), not a copy of the working tree; fails_when=an edited, uncommitted LICENSE-DATA.md in the checkout reaches the release (deferred item 6); why_new=the release script copied the file from the repository root; seam=main; no_claim=the export's own copy (tested in test_daten_export)
    def test_the_release_licence_comes_from_the_export_not_the_working_tree(self) -> None:
        repo = self.work / "edited"
        shutil.copytree(self.repo, repo)
        (repo / "LICENSE-DATA.md").write_text("# Uncommitted edit\n", encoding="utf-8")
        code, _, stderr = self.run_script("--initial", "--publish", repo_root=repo)
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        self.assertEqual((release / "LICENSE-DATA.md").read_bytes(), (data_manifest.REPO_ROOT / "LICENSE-DATA.md").read_bytes().replace(b"\r\n", b"\n"))

    # Value: protects=with the licence file present --publish checks the remote for existing releases, ships LICENSE-DATA.md in the directory and in SHA256SUMS, and calls gh release create exactly once with exact arguments; fails_when=the licence file is not shipped or checksummed, the gh check is skipped, or the create arguments differ; why_new=the one real-upload path; seam=main with a recorded gh; no_claim=gh's behaviour (mocked)
    def test_publish_with_the_licence_file_creates_the_release_through_gh(self) -> None:
        code, stdout, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        self.assertTrue((release / "LICENSE-DATA.md").is_file())
        self.assertIn("  LICENSE-DATA.md\n", (release / "SHA256SUMS").read_text(encoding="utf-8"))
        (listing,) = self.runner.gh("release", "list")
        self.assertEqual(listing[listing.index("--repo") + 1], REPOSITORY)
        # The first release has no previous one: nothing is fetched, no asset is needed.
        self.assertEqual(self.runner.gh("release", "download"), [])
        (create,) = self.runner.gh("release", "create")
        files = sorted(
            [str(path) for path in release.rglob("*") if path.is_file()],
            key=lambda value: (Path(value).name,),
        )
        self.assertEqual(create[:4], ["gh", "release", "create", f"data-{VERSION}"])
        self.assertEqual(sorted(create[4 : create.index("--title")]), sorted(files))
        tail = create[create.index("--title") :]
        self.assertEqual(tail, ["--title", f"Daten {VERSION}", "--notes-file", str(release / "CHANGES.md"), "--target", self.head, "--repo", REPOSITORY])
        self.assertNotIn("dry run", stdout)
        for call in self.runner.calls:
            self.assertNotEqual(call[:2], ["git", "push"])

    # Value: protects=a failing gh release create exits 1 with gh's message and names the recovery step (check origin for a left-behind tag or release), keeps the finished directory, and the retry publishes that same directory; fails_when=the failure is reported as success, the directory is deleted or half-written, the message leaves the reader at a dead end, or the retry is refused as "already exists" (release item 1); why_new=the retry used to be refused with no way forward; seam=main with a recorded gh; no_claim=gh's real failure modes (mocked)
    def test_a_failed_gh_create_names_the_recovery_and_the_retry_reuses_the_directory(self) -> None:
        runner = Runner(gh_create_fails=True)
        code, stdout, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assertEqual(code, 1)
        self.assertIn("gh release create failed", stderr)
        self.assertIn("HTTP 422", stderr)
        self.assertIn(f"git ls-remote --tags origin refs/tags/data-{VERSION}", stderr)
        self.assertIn(f"gh release view data-{VERSION} --repo {REPOSITORY}", stderr)
        self.assertIn(f"gh release delete data-{VERSION} --cleanup-tag --repo {REPOSITORY}", stderr)
        self.assertIn(f"git tag -d data-{VERSION}", stderr)
        self.assertNotIn("published:", stdout)
        release = self.out / f"data-{VERSION}"
        self.assertIn(str(release), stderr)
        self.assertTrue((release / "SHA256SUMS").is_file() and (release / "LICENSE-DATA.md").is_file())
        self.assertEqual(len(runner.gh("release", "create")), 1)
        before = {path.relative_to(release).as_posix(): path.read_bytes() for path in release.rglob("*") if path.is_file()}
        retry = Runner()
        code, stdout, stderr = self.run_script("--initial", "--publish", runner=retry)
        self.assertEqual(code, 0, stderr)
        self.assertIn("published:", stdout)
        self.assertEqual({path.relative_to(release).as_posix(): path.read_bytes() for path in release.rglob("*") if path.is_file()}, before)
        (create,) = retry.gh("release", "create")
        self.assertEqual(sorted(create[4 : create.index("--title")]), sorted(str(release / name) for name in before))
        self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"], "no staging directory is left behind")

    # Value: protects=the documented flow, a dry run followed by --publish into the same --output-dir, publishes the rehearsed directory, while a dry run from another day (a different changes.json) is refused naming the differing file and the recovery; fails_when=--publish refuses the rehearsed directory as "already exists" (release item 1), or silently publishes a directory whose files differ from this run's release; why_new=release item 1; seam=main with a recorded gh; no_claim=gh behaviour (mocked)
    def test_publish_after_a_dry_run_reuses_a_matching_directory_only(self) -> None:
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        code, stdout, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(self.runner.gh("release", "create")), 1)
        self.assertIn("reusing", stdout)
        shutil.rmtree(self.out)
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        before = sorted(path.relative_to(release).as_posix() for path in release.rglob("*") if path.is_file())
        runner = Runner()
        stderr = io.StringIO()
        argv = [*self.typed, "--initial", "--publish"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
            code = publish.main(argv, repo_root=self.repo, run=runner, today=date(2026, 11, 2), ask_dip=self.ask_dip)
        self.assertEqual(code, 1)
        self.assertIn("already exists and differs from this release", stderr.getvalue())
        self.assertIn("changes.json", stderr.getvalue())
        self.assertIn("remove it or use a fresh --output-dir", stderr.getvalue())
        self.assertEqual(runner.gh("release", "create"), [])
        self.assertEqual(sorted(path.relative_to(release).as_posix() for path in release.rglob("*") if path.is_file()), before)
        self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"])

    # Value: protects=what gh uploads is what the script built: an empty folder put into the kept directory between the dry
    #   run and --publish refuses the run; fails_when=the comparison skips folders and gh gets one as an asset; why_new=
    #   TODOS, release pipeline item 15 (b); seam=main with a recorded gh
    def test_publish_refuses_a_kept_directory_that_gained_an_empty_folder(self) -> None:
        self.assertEqual(self.run_script("--initial")[0], 0)
        (self.out / f"data-{VERSION}" / "notes").mkdir()
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 1)
        self.assertIn("differs from this release (extra notes)", stderr)
        self.assertEqual(self.runner.gh("release", "create"), [])

    # Value: protects=--publish asks origin for the release tag before gh and refuses when it already exists or origin cannot be asked; fails_when=gh release create attaches to a left-behind remote tag and ignores --target (release item 2), or a failed ls-remote reads as "no tag"; why_new=release item 2; seam=main with a recorded git ls-remote and gh; no_claim=the real remote (mocked)
    def test_publish_refuses_a_tag_that_already_exists_on_origin(self) -> None:
        for label, runner, fragments in (
            ("tag on origin", Runner(remote_tags=[f"data-{VERSION}"]), ("already exists on origin", "ignores --target", f"git push origin :refs/tags/data-{VERSION}")),
            ("origin cannot be asked", Runner(ls_remote_fails=True), ("git ls-remote", "not publishing blind")),
        ):
            with self.subTest(label):
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assert_refused(code, stderr, *fragments)
                self.assertEqual(runner.gh("release", "create"), [])
                shutil.rmtree(self.out, ignore_errors=True)
        runner = Runner(remote_tags=["data-2026.10.01"])
        code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assertEqual(code, 0, stderr)
        ls_remote = [i for i, call in enumerate(runner.calls) if call[:2] == ["git", "ls-remote"]]
        create = [i for i, call in enumerate(runner.calls) if call[:3] == ["gh", "release", "create"]]
        self.assertEqual(len(ls_remote), 1)
        self.assertEqual(runner.calls[ls_remote[0]][-1], f"refs/tags/data-{VERSION}")
        self.assertLess(ls_remote[0], create[0])
        self.assertEqual([call for call in self.runner.calls if call[:2] == ["git", "ls-remote"]], [], "a dry run asks no remote")

    # Value: protects=TODOS (ai): both git ls-remote calls (remote_tag_exists under --publish, origin_versions for a
    #   --previous-manifest) read an answer that never comes, one that is not UTF-8 and a git that cannot run as a
    #   refusal naming the call, as the gh calls do; fails_when=a stalled origin hangs a dry run or --publish, or git's
    #   stderr in another encoding escapes main as UnicodeDecodeError; why_new=(ad) gave only gh a timeout;
    #   seam=main with a recorded and a real git ls-remote (a script); no_claim=git's own stall modes
    def test_a_git_ls_remote_that_stalls_or_cannot_run_is_refused(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        script = self.work / "git-ls-remote-stub"
        modes = {"--publish (remote_tag_exists)": ("--initial", "--publish"),
                 "dry run (origin_versions)": ("--previous-manifest", str(previous))}
        for mode, args in modes.items():
            for label, runner_args, says in (
                    ("stub timeout", {"ls_remote_raises": subprocess.TimeoutExpired(["git"], 120)}, "git ls-remote did not answer within 120 s"),
                    ("stub OSError", {"ls_remote_raises": OSError()}, "git ls-remote could not run: no message"),
                    ("not UTF-8", {"real_git_ls_remote": "printf '\\377' >&2; exit 128"}, "git ls-remote failed: \ufffd"),
                    ("no answer", {"real_git_ls_remote": "exec sleep 5"}, "git ls-remote did not answer within 1 s")):
                with self.subTest(f"{mode}: {label}"), contextlib.ExitStack() as timeouts:
                    if "real_git_ls_remote" in runner_args:
                        script.write_text("#!/bin/sh\n" + runner_args["real_git_ls_remote"] + "\n", encoding="utf-8")
                        script.chmod(0o755)
                        runner_args = {"real_git_ls_remote": script}
                    if label == "no answer":
                        # Only the stalled git needs the short timeout.
                        timeouts.enter_context(mock.patch.object(publish, "GIT_TIMEOUT", 1))
                    runner = Runner(**runner_args)
                    code, stdout, stderr = self.run_script(*args, runner=runner)
                    self.assert_refused(code, stderr, says)
                    self.assertNotIn("Traceback", stderr)
                    # None of these is an authentication failure, so none gets the hint (TODOS (ay)).
                    self.assertNotIn("ssh-agent", stderr)
                    self.assertEqual(runner.gh("release", "create"), [])
                    shutil.rmtree(self.out, ignore_errors=True)

    # Value: protects=TODOS (ao), (as): both git ls-remote calls run with no GIT_* variable from the caller's
    #   environment (clean_env), with GIT_TERMINAL_PROMPT=0 and in a session of their own, so neither git nor ssh can
    #   stop at a credential prompt until GIT_TIMEOUT; fails_when=an https origin prompts for a password, an ssh key
    #   asks for its passphrase, or an inherited GIT_DIR points ls-remote at another repository (the hint that says why
    #   a prompt no longer appears: test_the_authentication_hint_comes_only_with_an_authentication_failure);
    #   why_new=Runner.calls records argv only, not env or start_new_session; seam=main with a real git ls-remote
    #   (a script that reports what it was started with); no_claim=git's or ssh's own prompting rules
    def test_git_ls_remote_runs_without_a_terminal_or_the_callers_git_variables(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        script = self.work / "git-ls-remote-stub"
        # exec: without it sh, not the reporting process, leads the new session.
        report = ("import os, sys; env = os.environ; sys.stderr.write(f\"dir={env.get('GIT_DIR', 'unset')} "
                  "prompt={env.get('GIT_TERMINAL_PROMPT', 'unset')} leader={os.getsid(0) == os.getpid()}\"); sys.exit(128)")
        script.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} -c {shlex.quote(report)}\n", encoding="utf-8")
        script.chmod(0o755)
        modes = {"--publish (remote_tag_exists)": ("--initial", "--publish"),
                 "dry run (origin_versions)": ("--previous-manifest", str(previous))}
        for mode, args in modes.items():
            with self.subTest(mode), mock.patch.dict(os.environ, {"GIT_DIR": "/nowhere", "GIT_TERMINAL_PROMPT": "1"}):
                runner = Runner(real_git_ls_remote=script)
                code, _, stderr = self.run_script(*args, runner=runner)
                self.assert_refused(code, stderr, "git ls-remote failed: dir=unset prompt=0 leader=True")
                # That stderr is no authentication failure, so no hint (test_the_authentication_hint_...).
                self.assertNotIn("ssh-agent", stderr)
                self.assertEqual(runner.gh("release", "create"), [])
                shutil.rmtree(self.out, ignore_errors=True)

    # Value: protects=TODOS (ay): the hint that a terminal-less git ls-remote needs ssh-agent or a credential helper
    #   comes only with a failure that reads like an authentication failure, not with an unreachable host or a
    #   missing repository; fails_when=the hint is added to every failure that returned a result, or an
    #   authentication failure loses it; why_new=the hint was unconditional; seam=main with a real git ls-remote (a
    #   script that prints git's stderr); no_claim=git's own wording of these failures (copied from its messages)
    def test_the_authentication_hint_comes_only_with_an_authentication_failure(self) -> None:
        script = self.work / "git-ls-remote-stub"
        hint = "an ssh key needs ssh-agent and https a credential helper"
        for label, stderr_text, hinted in (
                ("ssh key refused", "git@github.com: Permission denied (publickey).", True),
                ("https credentials refused", "fatal: Authentication failed for 'https://github.com/x/y.git/'", True),
                ("https asks for a user name", "fatal: could not read Username for 'https://github.com': terminal prompts disabled", True),
                ("https asks for a password", "fatal: could not read Password for 'https://user@github.com': terminal prompts disabled", True),
                ("the marker in other case", "FATAL: AUTHENTICATION FAILED", True),
                ("repository not found", "fatal: repository 'https://github.com/x/y.git/' not found", False),
                ("host not resolved", "fatal: unable to access 'https://github.com/x/y.git/': Could not resolve host: github.com", False),
                ("no message", "", False)):
            script.write_text(f"#!/bin/sh\nprintf %s {shlex.quote(stderr_text)} >&2; exit 128\n", encoding="utf-8")
            script.chmod(0o755)
            with self.subTest(label):
                runner = Runner(real_git_ls_remote=script)
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assert_refused(code, stderr, "git ls-remote failed")
                (self.assertIn if hinted else self.assertNotIn)(hint, stderr)
                shutil.rmtree(self.out, ignore_errors=True)

    # Value: protects=the origin the tag checks ask is the repository the release goes to (CITATION.cff's, which DATA.md cites); fails_when=origin is a fork or another repository and its tag answers stand in for the destination's, so gh attaches the release to a tag the checks never saw (Codex, ship of the release-citation change); why_new=the release is pinned to CITATION.cff's repository with --repo, origin is not; seam=main with a recorded git remote and gh; no_claim=the real remote (mocked)
    def test_publish_refuses_an_origin_that_is_not_the_cited_repository(self) -> None:
        for label, origin, fragments in (
            ("a fork", "https://github.com/someone/open-parlament.git", ("origin", "someone/open-parlament", "LucaAlv/open-parlament")),
            ("no origin", None, ("origin", "No such remote")),
            ("another host", "https://gitlab.com/LucaAlv/open-parlament.git", ("origin", "gitlab.com")),
        ):
            with self.subTest(label):
                runner = Runner(origin_url=origin)
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assert_refused(code, stderr, *fragments)
                self.assertEqual(runner.gh("release", "create"), [])
                self.assertEqual([call for call in runner.calls if call[:2] == ["git", "ls-remote"]], [])
                shutil.rmtree(self.out, ignore_errors=True)
        # An origin URL with credentials: the token never reaches the message, and a matching one is accepted.
        runner = Runner(origin_url="https://x-access-token:SECRET123@github.com/someone/fork.git")
        code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assert_refused(code, stderr, "someone/fork")
        self.assertNotIn("SECRET123", stderr)
        self.assertNotIn("x-access-token", stderr)
        shutil.rmtree(self.out, ignore_errors=True)
        runner = Runner(origin_url="https://user:SECRET123@gitlab.example/x")
        code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assert_refused(code, stderr, "origin")
        self.assertNotIn("SECRET123", stderr)
        shutil.rmtree(self.out, ignore_errors=True)
        for origin in ("git@github.com:LucaAlv/open-parlament.git", "ssh://git@github.com/lucaalv/open-parlament", "https://github.com/LucaAlv/open-parlament", "https://x-access-token:SECRET123@github.com/LucaAlv/open-parlament.git"):
            with self.subTest(origin=origin):
                runner = Runner(origin_url=origin)
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assertEqual(code, 0, stderr)
                shutil.rmtree(self.out, ignore_errors=True)

    # Value: protects=only a tag whose ref is exactly refs/tags/<tag> (or its peeled ^{} line) counts as already on origin; fails_when=ls-remote lines for other refs are read as the tag (substring match refuses a good release) or the peeled line of an annotated tag is missed; why_new=the origin test's mock only ever answers with the asked ref; seam=main with a scripted git ls-remote; no_claim=the real remote (scripted output)
    def test_origin_tag_match_is_exact_and_sees_peeled_annotated_tags(self) -> None:
        tag = f"refs/tags/data-{VERSION}"
        decoys = f"{'1' * 40}\trefs/tags/data-{VERSION}-rc\n{'2' * 40}\trefs/tags/old/data-{VERSION}\n"
        runner = Runner(ls_remote_stdout=decoys)
        code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assertEqual(code, 0, stderr)
        shutil.rmtree(self.out)
        runner = Runner(ls_remote_stdout=decoys + f"{'3' * 40}\t{tag}^{{}}\n")
        code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assert_refused(code, stderr, "already exists on origin")
        self.assertEqual(runner.gh("release", "create"), [])

    # Value: protects=an existing release directory is reused only when every built file is present as a regular file with equal bytes; fails_when=a missing file, a symlink standing in for a file, or a plain file in place of the directory is accepted as the rehearsed release; why_new=the existing refusal tests cover an extra file and different changes.json only; seam=main; no_claim=more than 6 differences (message truncation)
    def test_an_existing_directory_with_a_missing_file_a_symlink_or_no_directory_is_refused(self) -> None:
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        original = (release / "CHANGES.md").read_bytes()
        (release / "CHANGES.md").unlink()
        mutations = {"missing CHANGES.md": "missing CHANGES.md"}
        for label, fragment in mutations.items():
            with self.subTest(label):
                code, _, stderr = self.run_script("--initial", "--publish")
                self.assertEqual(code, 1, stderr)
                self.assertIn("already exists and differs from this release", stderr)
                self.assertIn(fragment, stderr)
        (release / "CHANGES.md").write_bytes(original)
        (release / "SHA256SUMS").unlink()
        (release / "SHA256SUMS").symlink_to(release / "changes.json")
        with self.subTest("symlinked SHA256SUMS"):
            code, _, stderr = self.run_script("--initial", "--publish")
            self.assertEqual(code, 1, stderr)
            self.assertIn("different SHA256SUMS", stderr)
        shutil.rmtree(release)
        release.write_text("not a directory", encoding="utf-8")
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 1, stderr)
        self.assertIn("not a directory", stderr)
        self.assertEqual(release.read_text(encoding="utf-8"), "not a directory")

    # pregate-literal: VERSION=16 text, not the speech rule
    # Value: protects=a release refuses an export whose licence string (manifest field license) is not the short string of the LICENSE-DATA.md its commit holds, in a dry run and under --publish; fails_when=a leftover $OPEN_PARLAMENT_DATA_LICENSE or a deliberate --data-license override ships another string in datenstand.json, the Daten page and DATA.md than the licence file states; why_new=the gate tied the file to the commit but not the string to the file (Impressum/licence items 3 and 16); seam=verify_export via main; no_claim=string content
    def test_a_release_refuses_a_licence_string_that_is_not_the_commits_short_string(self) -> None:
        for label, string in (("another string", "Quelldaten: frei verwendbar."), ("padded", self.manifest_license() + " "), ("empty", "")):
            with self.subTest(label):
                self.edit_manifest(license=string)
                for args in (("--initial",), ("--initial", "--publish")):
                    runner = Runner()
                    code, _, stderr = self.run_script(*args, runner=runner)
                    self.assert_refused(code, stderr, "licence string", "short string of LICENSE-DATA.md at commit")
                    self.assertEqual(runner.gh("release", "create"), [])
        self.edit_manifest(license=self.manifest_license())
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)

    def manifest_license(self) -> str:
        return b.license_short_string((data_manifest.REPO_ROOT / "LICENSE-DATA.md").read_text(encoding="utf-8"))

    # Value: protects=--publish refuses an export built without a licence string even though it carries LICENSE-DATA.md; fails_when=an empty manifest licence passes; why_new=the project documentation promises the publish step refuses on an empty string; seam=main; no_claim=string content
    def test_publish_refuses_an_export_without_a_licence_string(self) -> None:
        self.edit_manifest(license="")
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "licence string")
        self.assertEqual(self.runner.gh("release", "create"), [])

    # Value: protects=--publish refuses when gh already lists the version, lists any release for --initial, or cannot be asked; fails_when=the remote check is skipped or its failure is read as "no releases"; why_new=local tags miss releases of a clone that has not fetched; seam=main with a recorded gh; no_claim=gh behaviour (mocked)
    def test_publish_checks_the_remote_for_existing_releases(self) -> None:
        cases = {
            "version exists": (Runner(gh_tags=[f"data-{VERSION}"]), "already exists"),
            "initial but releases exist": (Runner(gh_tags=["data-2026.10.01"]), "--initial"),
            "gh fails": (Runner(gh_list_fails=True), "gh release list"),
            "gh output unreadable": (Runner(gh_list_stdout="<html>rate limited</html>"), "unreadable"),
            "gh output not a list of releases": (Runner(gh_list_stdout='{"tagName": "data-2026.10.01"}'), "unreadable"),
        }
        for label, (runner, fragment) in cases.items():
            with self.subTest(label):
                self.runner = runner
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assert_refused(code, stderr, fragment)
                self.assertEqual(runner.gh("release", "create"), [])
                shutil.rmtree(self.out, ignore_errors=True)

    # Value: protects=TODOS (ah), D1: a draft data-* release (a gh release create that timed out leaves one) is never
    #   read as published: --publish refuses it, naming the draft and how to delete it with its tag, before the
    #   draft's tag becomes "already exists" or the latest release a --previous-manifest must be; the advice is the
    #   draft's own (TODOS (au), (av)): check it, delete it (its tag only if one was pushed) and run again, never a
    #   release deleted on purpose; an isDraft gh does not give as a bool, or a tagName that is not a string (TODOS
    #   (at)), is unreadable; fails_when=the draft reaches "releases are immutable" with no advice, the next version's
    #   --previous-manifest is refused against the draft, or a number as tagName escapes main as AttributeError;
    #   why_new=gh release list asked for tagName only;
    #   seam=main with a recorded gh; no_claim=how GitHub keeps a draft's tag
    def test_publish_refuses_a_draft_data_release(self) -> None:
        delete = f"gh release delete data-{VERSION} --cleanup-tag --repo {REPOSITORY}"
        runner = Runner(gh_drafts=[f"data-{VERSION}"])
        code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
        self.assert_refused(code, stderr, f"release data-{VERSION} on {REPOSITORY} is a draft", delete,
                            f"gh release view data-{VERSION} --repo {REPOSITORY}",
                            # TODOS (au), (av): a draft's own advice; a timed-out create's draft may have no tag yet.
                            f"{delete} removes the draft, and its tag if one was pushed", "run this script again")
        self.assertNotIn("releases are immutable", stderr)
        self.assertNotIn("deleted on purpose", stderr)
        self.assertEqual(runner.gh("release", "create"), [])
        (listed,) = runner.gh("release", "list")
        self.assertEqual(listed[listed.index("--json") + 1], "tagName,isDraft")
        with self.subTest("a newer draft beside the published previous release"):
            previous = self.work / "previous.json"
            previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
            runner = Runner(gh_tags=["data-2026.10.01"], gh_drafts=["data-2026.10.20"], remote_tags=["data-2026.10.01"])
            code, _, stderr = self.run_script("--previous-manifest", str(previous), "--publish", runner=runner)
            self.assert_refused(code, stderr, f"release data-2026.10.20 on {REPOSITORY} is a draft",
                                f"gh release delete data-2026.10.20 --cleanup-tag --repo {REPOSITORY}")
            self.assertNotIn("the latest release", stderr)
            self.assertEqual(runner.gh("release", "create"), [])
        for label, stdout in (("no isDraft", '[{"tagName": "data-2026.10.01"}]'),
                              ("isDraft not a bool", '[{"tagName": "data-2026.10.01", "isDraft": "false"}]'),
                              # TODOS (at): read by release_version.version_of, a number would raise AttributeError.
                              ("tagName not a string", '[{"tagName": 7, "isDraft": false}]')):
            with self.subTest(label):
                runner = Runner(gh_list_stdout=stdout)
                code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
                self.assert_refused(code, stderr, "gh release list returned something unreadable")
                self.assertNotIn("Traceback", stderr)
                if label == "tagName not a string":
                    self.assertIn("tagName is not a string", stderr)
                self.assertEqual(runner.gh("release", "create"), [])
        with self.subTest("a draft that is no data release"):
            runner = Runner(gh_drafts=["v1.0"])
            code, _, stderr = self.run_script("--initial", "--publish", runner=runner)
            self.assertEqual(code, 0, stderr)
            self.assertEqual(len(runner.gh("release", "create")), 1)
            shutil.rmtree(self.out, ignore_errors=True)

    def set_exclusions(self, excluded) -> None:
        manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
        self.edit_manifest(coverage={**manifest["coverage"], "excluded": excluded})

    # Value: protects=ADR 0005's bar: --publish refuses while any exclusion still reads awaiting_rule or awaiting_acquisition, the first release included (D6, owner 2026-11-14); fails_when=a release goes out with sittings on their way back; why_new=nothing read coverage.excluded[].reason outside the codebook; seam=main
    def test_publish_refuses_while_an_exclusion_awaits(self) -> None:
        final = [{"document_number": "18/20", "date": None, "reason": "source_defect", "reason_detail": "Datei hält Sitzung 21."},
                 {"document_number": "18/90", "date": None, "reason": "not_narrowable", "reason_detail": "x"}]
        waiting = [{"document_number": "18/62", "date": None, "reason": "awaiting_rule", "reason_detail": "x"},
                   *({"document_number": f"18/{n}", "date": None, "reason": "awaiting_acquisition", "reason_detail": "x"} for n in range(100, 113))]
        self.set_exclusions(final + waiting)
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "--publish refused: 14 exclusions still await acquisition or a rule (ADR 0005",
                            "18/62, 18/100, 18/101", "18/110, …")
        self.assertEqual(self.runner.gh("release", "create"), [])
        # A dry run still builds the directory and says what --publish would do.
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("--publish would refuse: 14 exclusions still await acquisition or a rule (ADR 0005", stdout)
        shutil.rmtree(self.out)
        self.set_exclusions(final)
        code, stdout, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(self.runner.gh("release", "create")), 1)

    # Value: protects=an exclusion record the bar cannot read is refused, never read as none (class 9); fails_when=a missing or malformed coverage.excluded lets --publish through; why_new=D6; seam=main
    def test_an_unreadable_exclusion_record_is_refused(self) -> None:
        manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
        coverage = {k: v for k, v in manifest["coverage"].items() if k != "excluded"}
        for label, edit in (
            ("absent", coverage),
            ("null", {**coverage, "excluded": None}),
            ("an entry without a reason", {**coverage, "excluded": [{"document_number": "18/20"}]}),
            ("an entry that is no object", {**coverage, "excluded": ["18/20"]}),
        ):
            with self.subTest(label):
                self.edit_manifest(coverage=edit)
                code, _, stderr = self.run_script("--initial", "--publish")
                self.assert_refused(code, stderr, "coverage.excluded")


class DownloadTests(ReleaseTestCase):
    """What a reader gets from GitHub: the files gh was given, each under its own name, in no folder."""

    def download(self, *args) -> tuple[Path, Path, str]:
        """A dry run's release directory, the files its gh command names copied into one empty folder, and its output."""
        code, stdout, stderr = self.run_script("--initial", *args)
        self.assertEqual(code, 0, stderr)
        create = shlex.split(next(line for line in stdout.splitlines() if line.startswith("gh release create")))
        folder = self.work / "downloads"
        folder.mkdir()
        for path in map(Path, create[4:create.index("--title")]):
            self.assertFalse((folder / path.name).exists(), path.name)
            shutil.copyfile(path, folder / path.name)
        return self.out / f"data-{VERSION}", folder, stdout

    # Value: protects=the checksums of a release hold for whoever downloads it: every line of SHA256SUMS names a file as
    #   GitHub serves it, every other file has a line, and the command CHANGES.md names passes in that folder;
    #   fails_when=SHA256SUMS lists a file under g-<hash>/, which GitHub does not serve, a file has no line or a digest
    #   is wrong; why_new=TODOS "Release pipeline: deferred /ship review findings" item 7: 43 of the 46 lines of the
    #   2026-12-14 dry run carry the folder; seam=main and shasum, where the machine has it; no_claim=GitHub's own serving
    def test_every_checksum_holds_for_the_downloaded_files(self) -> None:
        _, folder, _ = self.download()
        listed = dict(reversed(line.split("  ", 1)) for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        self.assertEqual(set(listed), {path.name for path in folder.iterdir()} - {"SHA256SUMS"})
        for name, digest in listed.items():
            self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), digest, name)
        if shutil.which("shasum"):
            command = "shasum -a 256 -c SHA256SUMS"
            self.assertIn(f"`{command}`", (folder / "CHANGES.md").read_text(encoding="utf-8"))
            result = subprocess.run(command.split(), cwd=folder, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout.count(": OK\n")), (0, len(listed)), result.stdout + result.stderr)

    # Value: protects=the site built with the printed line offers only files the release holds: build_site accepts the
    #   manifest and the address, and each file of the manifest has its link's name in the release; fails_when=the printed
    #   manifest path or address no longer fits the release directory, so the build stops or its downloads 404;
    #   why_new=the release directory lost its g-<hash> folder; seam=main and build_site's own argument, manifest, address
    #   and link functions; no_claim=the rendered page (test_daten_page)
    def test_the_printed_site_build_finds_every_file_of_the_release(self) -> None:
        release, _, stdout = self.download()
        line = next(line for line in stdout.splitlines() if line.startswith("then build the site with: "))
        with mock.patch.object(sys, "argv", shlex.split(line.split(": ", 1)[1])[1:]):
            args = b.parse_args()
        manifest = data_manifest.validate_manifest(json.loads(Path(args.data_manifest).read_text(encoding="utf-8")), args.data_manifest)
        base = b.resolve_data_base_url(args.data_base_url)
        b.require_release_address(base, manifest["tag"])
        for file in manifest["files"]:
            href = data_manifest.release_file_href(base, file["name"])
            self.assertTrue((release / href.removeprefix(base)).is_file(), href)

    # Value: protects=no file of a release overwrites another, on GitHub or in a reader's folder; fails_when=an export file
    #   named like one the script writes, in any spelling of upper and lower case, replaces it or is replaced silently;
    #   why_new=the folder g-<hash>/ kept the names apart; seam=main with a renamed result CSV; no_claim=names GitHub changes
    #   (validate_manifest allows letters, digits, "_", "-" and "." only)
    def test_two_files_with_one_name_are_refused(self) -> None:
        for name in ("changes.json", "datenstand.json", "Changes.md", "sha256sums"):
            with self.subTest(name):
                shutil.rmtree(self.exports_copy)
                shutil.copytree(self.exports, self.exports_copy)
                manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
                entry = next(file for file in manifest["files"] if file["kind"] == "recipe_csv")
                recipe = next(recipe for recipe in manifest["recipes"] if recipe["file"] == entry["name"])
                generation = self.exports_copy / manifest["generation"]
                (generation / entry["name"]).rename(generation / name)
                entry["name"] = recipe["file"] = name
                self.edit_manifest(files=manifest["files"], recipes=manifest["recipes"])
                code, _, stderr = self.run_script("--initial")
                self.assert_refused(code, stderr, "two files of this release have the name", name)

    # Value: protects=a copy of the release directory can be served and read by another account; fails_when=it keeps the
    #   0700 of the temporary directory it was built in; why_new=as the checksum test, item 7; seam=main
    def test_the_release_directory_is_readable_for_others(self) -> None:
        release, _, _ = self.download()
        self.assertEqual(release.stat().st_mode & 0o777, 0o755)

    # Value: protects=the release text on GitHub tells a reader which file to open first, what the others are, and how to
    #   check and cite the version, with this release's own names; fails_when=it names a file the release does not hold,
    #   leaves a kind of file out, or cites another release, revision or generation than DATA.md; why_new=the release text
    #   named no file; seam=CHANGES.md of a dry run; no_claim=the wording
    def test_the_release_text_guides_through_the_files(self) -> None:
        release, folder, _ = self.download()
        text = (folder / "CHANGES.md").read_text(encoding="utf-8")
        guide = text.split("## Dateien dieser Version\n")[1].split("\n## ")[0]
        self.assertLess(text.index("## Dateien dieser Version"), text.index("## Schemaänderungen"))
        named = {name for name in re.findall(r"`([^` ]+)`", guide) if "*" not in name}
        self.assertLessEqual(named - {"OK", "--ignore-missing"}, {path.name for path in folder.iterdir()})
        self.assertLessEqual({self.manifest["files"][0]["name"], f"speeches-{VERSION}.csv.gz", "DATA.md", "LICENSE-DATA.md", "datenstand.json",
                              "CHANGES.md", "changes.json", "SHA256SUMS"}, named)
        self.assertTrue(list(folder.glob(next(name for name in re.findall(r"`([^` ]+)`", guide) if "*" in name))))
        citation = data_manifest.citation(self.manifest)
        self.assertIn(f"{citation}, https://{REPOSITORY}/releases/tag/data-{VERSION}", guide)
        self.assertIn(f"{citation}.", (folder / "DATA.md").read_text(encoding="utf-8"))


class GateReceiptTests(ReleaseTestCase):
    # Value: protects=no release goes out on a store the gate did not pass at the commit the release cites (the reference
    #   store of 2026-12-19 still held vote 883 as before #324 and passed every other check): --publish refuses before it
    #   asks gh or DIP, and a dry run names the same refusal, still builds the directory and sends the operator to it
    #   first; fails_when=a missing, unreadable, malformed, failed, foreign or old receipt passes in either mode, or only
    #   the first of two mismatches is named; why_new=the release script never asked for the gate; seam=main with a
    #   recorded gh; no_claim=what the gate checks
    def test_a_release_needs_a_passed_store_gate_for_its_store_and_commit(self) -> None:
        other = "f" * 64
        store = self.manifest["source_sha256"]
        failed = self.passed(no_erased_text=False, sqlite_integrity_ok=False, all_passed=False)
        cases = {
            "no receipt": (None, ["no store gate receipt", "--gate-receipt", "validate_store_gate.py"]),
            "no such file": (self.work / "gone.json", ["cannot read store gate receipt", "gone.json"]),
            "not JSON": ("{", ["cannot read store gate receipt"]),
            "null": ("null", ["is not a store gate receipt"]),
            "a list": ("[]", ["is not a store gate receipt"]),
            "no checks": ({"checks": {}}, ["is not a store gate receipt"]),
            "no verdict": ({"checks": {"replay_exit_0": True}}, ["is not a store gate receipt"]),
            "a failed check": ({"checks": failed}, ["the store gate failed: sqlite_integrity_ok, no_erased_text"]),
            "a gate that stopped at its first check": ({"checks": {"replay_exit_0": False, "all_passed": False}}, ["the store gate failed: replay_exit_0 ("]),
            "a verdict that is no true": ({"checks": self.passed(replay_exit_0="yes")}, ["the store gate failed: replay_exit_0"]),
            "a verdict its checks do not explain": ({"checks": self.passed(all_passed=False)}, ["the store gate failed: all_passed"]),
            "a receipt cut down to its verdict": ({"checks": {"all_passed": True}}, ["does not hold every check of the store gate", "replay_exit_0"]),
            "one check gone": ({"checks": {name: True for name in self.passed() if name != "no_erased_text"}},
                               ["does not hold every check of the store gate (missing: no_erased_text)"]),
            "another store": ({"store_sha256": other}, [f"the store gate checked the store {other[:12]}", f"made from {store[:12]}"]),
            "no store": ({"store_sha256": None}, ["the store gate checked the store none"]),
            "another commit": ({"commit": "e" * 40}, ["the store gate ran at commit eeeeeeeeeeee", f"cites {self.head[:12]}"]),
            "a short commit": ({"commit": self.head[:7]}, [f"the store gate ran at commit {self.head[:7]},"]),
            "changed files": ({"commit": f"{self.head[:12]}-dirty-00000000"}, [f"ran at commit {self.head[:12]}-dirty-00000000,"]),
            "a commit that is no text": ({"commit": 7}, ["the store gate ran at commit 7,"]),
            "another store and commit": ({"store_sha256": other, "commit": "e" * 40}, ["checked the store ffffffffffff", "ran at commit eeeeeeeeeeee"]),
        }
        for label, (content, fragments) in cases.items():
            if isinstance(content, dict):
                self.receipt = self.write_receipt(**content)
            elif isinstance(content, str):
                self.receipt = self.write_receipt()
                self.receipt.write_text(content, encoding="utf-8")
            else:
                self.receipt = content
            with self.subTest(label, mode="dry run"):
                code, stdout, stderr = self.run_script("--initial")
                self.assertEqual(code, 0, stderr)
                (line,) = [line for line in stdout.splitlines() if line.startswith("--publish would refuse: ")]
                for fragment in fragments:
                    self.assertIn(fragment, line)
                self.assertNotIn("store gate: passed", stdout)
                self.assertIn('settle every "--publish would refuse" line above', step_to_publish(stdout)[0])
                self.assertTrue((self.out / f"data-{VERSION}" / "SHA256SUMS").is_file())
            shutil.rmtree(self.out)
            with self.subTest(label, mode="--publish"):
                code, _, stderr = self.run_script("--initial", "--publish")
                self.assert_refused(code, stderr, "--publish refused: ", *fragments)
                self.assertEqual((self.runner.gh(), self.dip_asked), ([], []))

    # Value: protects=the checks a receipt must hold are the ones the gate writes; fails_when=the gate gains or renames a check
    #   and the release script goes on asking for the old list; why_new=TODOS, release pipeline item 15 (c); seam=the source
    #   of validate_store_gate.run_gate
    def test_the_required_checks_are_the_ones_the_gate_writes(self) -> None:
        source = (Path(publish.__file__).with_name("validate_store_gate.py")).read_text(encoding="utf-8")
        written = re.findall(r'^    +checks\["(\w+)"\] = ', source, flags=re.M)
        self.assertEqual([name for name in written if name != "all_passed"], list(publish.GATE_CHECKS))

    # Value: protects=a manifest that names no store is no match for a receipt that names none; fails_when=null equals null
    #   and the release passes ungated, or the missing field ends in a traceback; why_new=validate_manifest does not
    #   require source_sha256; seam=main with an edited manifest
    def test_a_manifest_without_its_store_matches_no_receipt(self) -> None:
        self.edit_manifest(source_sha256=None)
        self.receipt = self.write_receipt(store_sha256=None)
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "--publish refused: the store gate checked the store none, the export was made from none")

    # Value: protects=the operator reads in the dry run that the gate passed, and for which store; fails_when=a passing
    #   receipt goes unmentioned, or reads as a refusal; why_new=as above; seam=main
    def test_a_dry_run_names_the_receipt_that_passed(self) -> None:
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn(f"store gate: passed for this export's store ({self.manifest['source_sha256'][:12]}) and commit ({self.receipt})", stdout)
        self.assertNotIn("would refuse", stdout)


class ReleasePolicyCommandsTests(unittest.TestCase):
    # Value: protects=the release commands of docs/release-policy.md start from today's store on every run: any commit after
    #   the gate asks for a second one; fails_when=cp finds the copy of the run before and puts the new one inside it, so
    #   gate, export and --publish all pass on the old store; why_new=review finding 6.1; seam=the block's own lines before
    #   the gate, run by the shell in a folder that holds only the store
    def test_a_second_run_copies_the_store_of_today(self) -> None:
        policy = (data_manifest.REPO_ROOT / "docs" / "release-policy.md").read_text(encoding="utf-8")
        (block,) = re.findall(r"^```bash\n(.*?)^```$", policy, re.S | re.M)
        copying, gate_line, _ = block.replace("<version>", VERSION).partition(f"python3 scripts/validate_store_gate.py .context/release-{VERSION} ")
        self.assertTrue(gate_line)
        if sys.platform != "darwin":
            copying = copying.replace("cp -cR ", "cp -R ")  # as the block says
        with tempfile.TemporaryDirectory() as tmp:
            context = Path(tmp) / ".context"
            (context / "site" / "data").mkdir(parents=True)
            (context / ".site.private").mkdir()
            for day in ("yesterday", "today"):
                (context / "site" / "data" / "open-parlament.sqlite").write_text(day, encoding="utf-8")
                (context / ".site.private" / "mdb-stammdaten.json").write_text(day, encoding="utf-8")
                subprocess.run(["sh", "-e", "-c", copying], cwd=tmp, check=True, capture_output=True)
                self.assertEqual((context / f"release-{VERSION}" / "data" / "open-parlament.sqlite").read_text(encoding="utf-8"), day)
                self.assertEqual((context / f".release-{VERSION}.private" / "mdb-stammdaten.json").read_text(encoding="utf-8"), day)
                self.assertEqual([path.name for path in (context / f"release-{VERSION}").iterdir()], ["data"])


class NestedRedenExportTests(ReleaseTestCase):
    """The manifest's list of nested Reden against the rows a reader downloads (ADR 0005)."""

    KEYS = [{"document_number": "18/8", "rede_id": "R5", "marker": marker} for marker in (2, 3)]

    @classmethod
    def prepare_store(cls, conn) -> None:
        # Unit R5 of 18/8 holds three turns of other speakers; two count as whole Reden, the third is unread, as is
        # the one turn each unit of 18/7 holds.
        import test_withholding as tw

        nested = tw.REFUSED + tw.THIRD + "<p>Eine ganze Rede von Dritt.</p>" + tw.ASKER + "<p>Und noch etwas.</p>"
        parsed = b.dip.parse_protocol_xml(tw.sitting(tw.rede("R4"), tw.rede("R5", "Fünf", nested), number="8"), reviewed=[])
        pulse_store.persist_report(conn, tw.report(parsed, "18/8"))
        conn.execute("UPDATE withheld_turns SET would_be = 'speech' WHERE marker IN (2, 3) AND withheld_unit_id IN "
                     "(SELECT id FROM withheld_units WHERE rede_id = 'R5')")
        conn.commit()

    # Value: protects=ADR 0005: the manifest's withheld_nested_reden equals the withheld_turns rows that count as whole
    #   Reden, compared by marker, since the next release reads the list and a reader the rows; fails_when=a hand-edited
    #   list passes into the changelog, or two turns of one unit are compared as one key; why_new=item 14 of TODOS
    #   "Withheld Reden and nested readings"; seam=main
    def test_the_nested_list_must_match_the_exported_rows(self) -> None:
        self.assertEqual(self.manifest["withheld_nested_reden"], self.KEYS)
        cases = (
            ("one marker removed", self.KEYS[:1], "only in the export: 18/8 R5 marker 3"),
            ("every marker removed", [], "only in the export: 18/8 R5 marker 2, 18/8 R5 marker 3"),
            ("an unread turn listed", [*self.KEYS, {**self.KEYS[0], "marker": 4}], "only in the manifest: 18/8 R5 marker 4"),
            ("another unit's turn listed", [*self.KEYS, {"document_number": "18/7", "rede_id": "R1", "marker": 2}],
             "only in the manifest: 18/7 R1 marker 2"),
        )
        for label, turns, fragment in cases:
            with self.subTest(label):
                self.edit_manifest(withheld_nested_reden=turns)
                code, _, stderr = self.run_script("--initial")
                self.assert_refused(code, stderr, "withheld_nested_reden does not match the exported withheld_turns rows", fragment,
                                    "export it again")
        with self.subTest("no list"):
            self.edit_manifest(withheld_nested_reden=None)
            code, _, stderr = self.run_script("--initial")
            self.assert_refused(code, stderr, "the manifest carries no withheld_nested_reden list")
        self.edit_manifest(withheld_nested_reden=self.KEYS)
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("- als zurückgehaltene Rede gezählt: 18/8 R5, Marker 3",
                      (self.out / f"data-{VERSION}" / "CHANGES.md").read_text(encoding="utf-8"))

    # Value: protects=a nested list that cannot be compared is refused, never passed as "nothing to compare" (class 9);
    #   fails_when=withheld_export_problem returns None when withheld_turns is missing or listed twice, or a marker that
    #   is no number escapes as a traceback; why_new=as above; seam=none
    def test_an_unreadable_turns_export_is_refused(self) -> None:
        generation = self.exports_copy / self.manifest["generation"]
        (turns,) = [entry for entry in self.manifest["files"] if entry["name"].startswith("withheld_turns-")]
        others = [entry for entry in self.manifest["files"] if entry is not turns]
        self.assertIsNone(publish.withheld_export_problem(self.manifest, generation))
        for label, files, fragment in (
                ("missing", others, "lists 0 withheld_turns tables, not one"),
                ("doubled", [*self.manifest["files"], {**turns, "name": "withheld_turns-other.csv.gz"}],
                 "lists 2 withheld_turns tables, not one")):
            with self.subTest(label):
                self.assertIn(fragment, publish.withheld_export_problem({**self.manifest, "files": files}, generation) or "")
        path = generation / turns["name"]
        rows = gzip.decompress(path.read_bytes()).decode("utf-8")
        row = next(line for line in rows.splitlines() if ",speech," in line)
        for label, broken in (("a marker that is no number", row.replace(",3,", ",x,").replace(",2,", ",x,")),
                              ("a turn of no exported unit", row.replace(",withheld-v1-", ",withheld-v1-0"))):
            with self.subTest(label):
                self.assertNotEqual(broken, row)
                path.write_bytes(gzip.compress(rows.replace(row, broken).encode("utf-8")))
                self.assertIn("cannot read the exported withheld_turns table",
                              publish.withheld_export_problem(self.manifest, generation) or "")


def vote_link_entry(**fields) -> dict:
    """A reviewed entry for v1 of the seed (20/100, T1), right and made by the rule unless ``fields`` say otherwise."""
    return {"protocol": "20/100", "vote_id": "v1", "top_id": "T1", "top_occurrence": 1, "heading_starts": "TOP 1 Haushalt",
            "page_start": None, "verdict": "right", "pattern": "-", "action": "none", "note": "", "evidence": "",
            "reviewer": "", "source": "plan vote-pr-c", **fields}


def contest_v1(conn) -> None:
    """v1 under TOP 1 of 20/100, placed by its Einzelplan: a contested vote."""
    with conn:
        conn.execute("UPDATE votes SET protocol_id = '5801', top_link_step = 'einzelplan' WHERE id = 'v1'")


class ExportedLinksTestCase(ReleaseTestCase):
    """A release test case that can commit other reviewed vote links than its export holds."""

    def commit_entries(self, entries: list[dict] | None) -> str:
        """A commit of the test repository whose scripts/reviewed_vote_links.json holds ``entries``
        (None: no such file). The file and the branch are put back, so the next test sees them unchanged."""
        path = self.repo / "scripts" / "reviewed_vote_links.json"
        relative = "scripts/reviewed_vote_links.json"
        original = path.read_text(encoding="utf-8")
        try:
            if entries is None:
                git(self.repo, "rm", "-q", relative)
            else:
                path.write_text(publish.reviewed_vote_links.dump(publish.reviewed_vote_links.check({"entries": entries})), encoding="utf-8")
            git(self.repo, "commit", "-qam", "entries", "--allow-empty")
            return git(self.repo, "rev-parse", "HEAD")
        finally:
            path.write_text(original, encoding="utf-8")
            git(self.repo, "add", relative)
            git(self.repo, "commit", "-qam", "restore", "--allow-empty")

    @property
    def generation(self) -> Path:
        return self.exports_copy / self.manifest["generation"]

    def check_links(self, entries: list[dict] | None, *, manifest: dict | None = None) -> dict:
        return publish.vote_link_review(manifest or self.manifest, self.generation, self.repo, self.commit_entries(entries))


class VoteLinkReviewGateTests(ExportedLinksTestCase):
    """Owner decision 6, amended 2026-11-21 (docs/plans/vote-pr-c.md, section 5):
    --publish refuses a contested vote link without a right entry."""

    @classmethod
    def prepare_store(cls, conn) -> None:
        contest_v1(conn)

    def entries_commit(self, **fields) -> str:
        """A commit of the test repository whose scripts/reviewed_vote_links.json holds one entry for v1."""
        return self.commit_entries([vote_link_entry(**fields)])

    # Value: protects=a contested vote link (a later rule step decided it) cannot be published unreviewed, and a dry run names every one; fails_when=run_release skips the review gate or gates only votes on two or more TOPs; why_new=owner decision of 2026-11-21; seam=main
    def test_publish_refuses_an_unreviewed_contested_vote_and_a_dry_run_names_it(self) -> None:
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "--publish refused: 1 vote link(s) need a review before release",
                            "20/100 vote v1 T1 #1: contested link (einzelplan, 1 TOP(s)) has no reviewed entry")
        self.assertEqual(self.runner.gh("release", "create"), [])
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("--publish would refuse: 1 vote link(s) need a review before release", stdout)
        self.assertIn("  20/100 vote v1 T1 #1: contested link (einzelplan, 1 TOP(s)) has no reviewed entry", stdout)

    # Value: protects=the dry run says how many reviewed entries the gate checked and how many it skipped, next to the refusal, also when nothing is skipped (TODOS item 21); fails_when=the skipped count is dropped or printed only with a refusal; why_new=item 21; seam=main
    def test_a_dry_run_prints_the_checked_and_skipped_entries_beside_the_refusal(self) -> None:
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        lines = stdout.splitlines()
        count = "vote links: 0 reviewed entries checked, 0 skipped (their sitting is not in the export)"
        self.assertIn(count, lines)
        self.assertTrue(lines[lines.index(count) + 1].startswith("--publish would refuse: 1 vote link(s) need a review"))

    def test_a_reviewed_link_passes_and_a_wrong_or_moved_entry_is_refused(self) -> None:
        def refusals(**fields) -> list[str]:
            return publish.vote_link_review(self.manifest, self.generation, self.repo, self.entries_commit(**fields))["refusals"]

        self.assertEqual(refusals(), [])
        self.assertIn("20/100 vote v1 T1 #1: contested link is reviewed wrong", refusals(verdict="wrong", pattern="A", action="rule"))
        self.assertEqual(refusals(page_start=5), ["20/100 vote v1 T1 #1: the TOP starts on page None, not 5"])
        self.assertEqual(refusals(heading_starts="TOP 1"), ["20/100 vote v1 T1 #1: the TOP's heading starts 'TOP 1 Haushalt', not 'TOP 1'"])


class PrintedNumberLinkTests(ExportedLinksTestCase):
    """v1 under TOP 1 of 20/100 by the plain match, on a number the protocol prints without a link."""

    @classmethod
    def prepare_store(cls, conn) -> None:
        with conn:
            conn.execute("UPDATE votes SET protocol_id = '5801', top_link_step = 'match' WHERE id = 'v1'")
            [item] = conn.execute("SELECT agenda_item_id FROM agenda_item_votes WHERE vote_id = 'v1'").fetchone()
            conn.execute("DELETE FROM agenda_item_documents WHERE agenda_item_id = ?", (item,))
            conn.execute("DELETE FROM vote_documents WHERE vote_id = 'v1'")
            [document] = conn.execute("SELECT id FROM documents ORDER BY id LIMIT 1").fetchone()
            conn.execute("INSERT INTO vote_documents(vote_id, document_id, rank) VALUES ('v1', ?, 1)", (document,))
            conn.execute("INSERT INTO agenda_item_documents(agenda_item_id, document_id, source, url, rank) VALUES (?, ?, 'xml', NULL, 1)", (item, document))

    # Value: protects=the release refuses an unreviewed link that rests on a printed number alone, read from the exported CSVs; fails_when=the export's document rows are not passed on or an empty url reads as a link; why_new=TODOS item 55; seam=vote_link_review
    def test_an_unreviewed_link_on_a_printed_number_is_refused(self) -> None:
        self.assertEqual(self.check_links([])["refusals"],
                         ["20/100 vote v1 T1 #1: link on a printed Drucksache number alone has no reviewed entry"])
        self.assertEqual(self.check_links([vote_link_entry()])["refusals"], [])


class VoteLinkReviewedReleaseTests(ExportedLinksTestCase):
    """A release whose contested link is reviewed goes out; entries of sittings the export lacks are counted."""

    vote_link_entries = [vote_link_entry(), vote_link_entry(protocol="18/1", vote_id="gone", top_id="T9", heading_starts="")]

    @classmethod
    def prepare_store(cls, conn) -> None:
        contest_v1(conn)

    # Value: protects=--publish passes with every contested link reviewed, and a dry run says one entry was skipped for its sitting; fails_when=the gate refuses a reviewed export, or the skipped count is lost; why_new=every earlier --publish test ran with an unreviewed or empty file (TODOS items 21, 22); seam=main
    def test_publish_passes_when_every_contested_link_is_reviewed(self) -> None:
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("vote links: 1 reviewed entries checked, 1 skipped (their sitting is not in the export)", stdout.splitlines())
        self.assertNotIn("vote link(s) need a review", stdout)
        shutil.rmtree(self.out)
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(self.runner.gh("release", "create")), 1)

    def test_the_counts_come_back_with_the_refusals(self) -> None:
        result = self.check_links(self.vote_link_entries)
        self.assertEqual({key: result[key] for key in ("refusals", "contested", "reviewed", "skipped")},
                         {"refusals": [], "contested": 1, "reviewed": 1, "skipped": 1})


class VoteLinkDropAndFlagReleaseTests(ExportedLinksTestCase):
    """A flag and a drop travel through the exported CSVs: the note column, the review table, the reverse check."""

    NOTE = "Aufruf unklar"
    FLAG = vote_link_entry(action="flag", note=NOTE, source="sheet 2026-12-01")
    DROP = vote_link_entry(protocol="20/101", vote_id="v2", heading_starts="TOP 1 Zweite Sitzung", verdict="wrong", action="drop",
                           note="gehört zu TOP 2", source="sheet 2026-12-01")
    vote_link_entries = [FLAG, DROP]

    @classmethod
    def prepare_store(cls, conn) -> None:
        now = "2026-12-01T00:00:00Z"
        with conn:
            # v1: a link the review flagged, with its note and record.
            conn.execute("UPDATE votes SET protocol_id = '5801', top_link_step = 'match' WHERE id = 'v1'")
            conn.execute("UPDATE agenda_item_votes SET review_note = ? WHERE vote_id = 'v1'", (cls.NOTE,))
            conn.execute("INSERT INTO vote_link_reviews(vote_id, protocol, top_id, top_occurrence, heading, action, note, reviewed_on) "
                         "VALUES ('v1', '20/100', 'T1', 1, 'TOP 1 Haushalt', 'flag', ?, '2026-12-01')", (cls.NOTE,))
            # v2: a link the review dropped, so the vote has none left.
            conn.execute("UPDATE votes SET protocol_id = '5802', top_link_step = 'none' WHERE id = 'v2'")
            conn.execute("DELETE FROM agenda_item_votes WHERE vote_id = 'v2'")
            conn.execute("INSERT INTO vote_link_reviews(vote_id, protocol, top_id, top_occurrence, heading, action, note, reviewed_on) "
                         "VALUES ('v2', '20/101', 'T1', 1, 'TOP 1 Zweite Sitzung', 'drop', 'gehört zu TOP 2', '2026-12-01')")
            # v3: a plain link nothing reviewed.
            conn.execute("INSERT INTO votes(id, date, topic, title, description, detail_url, yes_count, no_count, abstain_count, "
                         "absent_count, top_link_step, protocol_id, created_at, updated_at) "
                         "VALUES ('v3', '2024-05-15', 'Topic 3', 'Dritte Abstimmung', 'desc', 'https://example.test/v3', 1, 1, 0, 0, "
                         "'match', '5801', ?, ?)", (now, now))
            conn.execute("INSERT INTO agenda_item_votes(agenda_item_id, vote_id, basis) VALUES ('ai-5801', 'v3', 'title')")

    # Value: protects=the release gate reads a flag (note column, review row) and a drop (no link, review row) from the exported CSVs, and refuses an entry that is gone or has another note; fails_when=the int parse of top_occurrence, the empty note read as "" or the reverse "no acting entry names it" check breaks on CSV text; why_new=VoteLinkReviewGateTests covered only none and rule entries (TODOS item 46); seam=vote_link_review
    def test_a_flag_and_a_drop_pass_through_the_exported_csvs(self) -> None:
        result = self.check_links([self.FLAG, self.DROP])
        self.assertEqual((result["refusals"], result["reviewed"], result["skipped"]), ([], 2, 0))
        gone = self.check_links([])["refusals"]
        self.assertEqual(len(gone), 2, gone)
        self.assertTrue(any("20/100 vote v1 T1 #1: the store holds a reviewed flag, but no acting entry" in line for line in gone))
        self.assertTrue(any("20/101 vote v2 T1 #1: the store holds a reviewed drop, but no acting entry" in line for line in gone))
        other = self.check_links([{**self.FLAG, "note": "anders"}, self.DROP])["refusals"]
        self.assertEqual(len(other), 1, other)
        self.assertIn("the flagged link carries the note 'Aufruf unklar', not the entry's", other[0])

    def test_the_whole_release_goes_out_with_a_flag_and_a_drop(self) -> None:
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)


class VoteLinkExportReadTests(ExportedLinksTestCase):
    """What the gate does with an export or a commit it cannot read: a ReleaseError that says so, never a traceback."""

    def table(self, name: str) -> Path:
        [entry] = [file for file in self.manifest["files"] if file["name"].startswith(f"{name}-")]
        return self.generation / entry["name"]

    def edit_table(self, name: str, edit) -> None:
        path = self.table(name)
        rows = publish._csv_rows(path)
        fields = list(rows[0])
        fields, rows = edit(fields, rows)
        with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def refused(self, message: str, **kwargs) -> None:
        with self.assertRaisesRegex(publish.ReleaseError, message):
            self.check_links([], **kwargs)

    def test_a_commit_without_the_file_is_one_refusal_with_no_counts(self) -> None:
        result = self.check_links(None)
        self.assertEqual(len(result["refusals"]), 1)
        self.assertIn("holds no scripts/reviewed_vote_links.json", result["refusals"][0])
        self.assertEqual((result["contested"], result["reviewed"], result["skipped"]), (0, 0, 0))

    def test_a_broken_entries_file_is_a_release_error(self) -> None:
        path = self.repo / "scripts" / "reviewed_vote_links.json"
        original = path.read_text(encoding="utf-8")
        try:
            path.write_text("{", encoding="utf-8")
            git(self.repo, "commit", "-qam", "broken")
            commit = git(self.repo, "rev-parse", "HEAD")
        finally:
            path.write_text(original, encoding="utf-8")
            git(self.repo, "commit", "-qam", "restore")
        with self.assertRaisesRegex(publish.ReleaseError, "is not valid JSON"):
            publish.vote_link_review(self.manifest, self.generation, self.repo, commit)

    def test_a_missing_or_doubled_table_is_a_release_error(self) -> None:
        files = self.manifest["files"]
        [entry] = [file for file in files if file["name"].startswith("agenda_items-")]
        self.refused("lists 0 agenda_items tables, not one", manifest={**self.manifest, "files": [f for f in files if f is not entry]})
        self.refused("lists 2 agenda_items tables, not one", manifest={**self.manifest, "files": [*files, dict(entry)]})

    def test_an_unreadable_table_is_a_release_error(self) -> None:
        self.table("votes").write_bytes(b"not gzip at all")
        self.refused("cannot read the exported votes table")

    def test_a_table_without_a_needed_column_is_a_release_error(self) -> None:
        self.edit_table("agenda_items", lambda fields, rows: ([f for f in fields if f != "heading"], [{k: v for k, v in r.items() if k != "heading"} for r in rows]))
        self.refused("cannot read the exported agenda_items table")

    def test_a_link_to_an_unknown_agenda_item_is_a_release_error(self) -> None:
        self.edit_table("agenda_item_votes", lambda fields, rows: (fields, [*rows, {**rows[0], "agenda_item_id": "nowhere"}]))
        self.refused("do not fit their agenda items")

    # Value: protects=an export with a blank item_index or an unknown top_link_step is a ReleaseError naming the item or the vote, not a TypeError traceback or a step the rule never writes (TODOS items 21, 38); fails_when=the sort compares None or the step goes unchecked; why_new=items 21, 38; seam=vote_link_review
    def test_a_blank_item_index_is_a_release_error(self) -> None:
        self.edit_table("agenda_items", lambda fields, rows: (fields, [{**rows[0], "item_index": ""}, *rows[1:]]))
        self.refused("agenda item .* has no item_index")

    def test_an_unknown_link_step_is_a_release_error(self) -> None:
        self.edit_table("votes", lambda fields, rows: (fields, [{**rows[0], "top_link_step": "guess"}, *rows[1:]]))
        self.refused(r"exported vote v1 has top_link_step 'guess', not one of none, match")


class MissingSittingTests(ReleaseTestCase):
    """Owner decision 6 of docs/plans/t4-acquire.md: --publish refuses while a v1
    catalog sitting with XML is neither in the export nor on its exclusion record."""

    def set_exclusions(self, excluded) -> None:
        manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
        self.edit_manifest(coverage={**manifest["coverage"], "excluded": excluded})

    # Value: protects=a v1 sitting DIP lists with XML that is neither stored nor excluded blocks --publish, named, while a dry run still builds and says so, and an exclusion record entry for it lifts the refusal; fails_when=a T4 run DIP stopped partway (update_coverage_exclusions dropped the sitting from the record without storing it) or a sitting DIP added after the build goes out unnoticed; why_new=run_release read coverage.excluded only; seam=main with the build's catalog file; no_claim=a sitting DIP added since that file (test_publish_refuses_a_sitting_dip_lists_since_the_build)
    def test_publish_refuses_a_v1_sitting_neither_stored_nor_excluded(self) -> None:
        self.write_catalog([("21/107", "2026-11-11", True)])
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "--publish refused: 1 v1 sitting DIP lists with XML is neither in the export nor on its exclusion record (21/107)")
        self.assertEqual(self.runner.gh("release", "create"), [])
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("--publish would refuse: 1 v1 sitting DIP lists with XML is neither in the export nor on its exclusion record (21/107)", stdout)
        shutil.rmtree(self.out)
        self.set_exclusions([{"document_number": "21/107", "date": None, "reason": "source_defect", "reason_detail": "XML leer."}])
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(self.runner.gh("release", "create")), 1)

    # Value: protects=the refusal names many missing sittings in sitting order and cuts the list after twelve; fails_when=a long list floods the message or sorts 21/9 after 21/10; why_new=new refusal; seam=main
    def test_many_missing_sittings_are_counted_and_shown_in_order(self) -> None:
        self.write_catalog([(f"21/{n}", "2026-10-01", True) for n in range(20, 4, -1)])
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "16 v1 sittings DIP lists with XML are neither", "(21/5, 21/6, 21/7, 21/8, 21/9, 21/10,", "21/16, …)")

    # Value: protects=a sitting DIP lists without XML yet (incomplete_sitting_protocols' "waiting") and a sitting before WP 18 never block --publish; fails_when=the release waits for an XML DIP has not published or for sittings outside v1; why_new=new refusal; seam=main
    def test_a_sitting_without_xml_or_before_wp_18_is_not_refused(self) -> None:
        self.write_catalog([("21/108", "2026-11-12", False), ("17/251", "2013-09-04", True)])
        code, stdout, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(self.runner.gh("release", "create")), 1)

    # Value: protects=a catalog entry that is not an object, or whose fundstelle is not an object, is skipped or read as "no XML" instead of crashing or blocking; fails_when=the isinstance guards in catalog_v1_sittings are dropped (AttributeError traceback on --publish); why_new=the other catalog tests carry only well-formed entries; seam=main
    def test_a_malformed_catalog_entry_is_skipped_not_a_crash(self) -> None:
        path = self.write_catalog([("21/108", "2026-11-12", False)])
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["protocols"] += ["21/109", None, {"dokumentnummer": "21/110", "datum": "2026-11-13", "fundstelle": "kein Objekt"}]
        self.write_catalog(payload=payload)
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(self.runner.gh("release", "create")), 1)

    # Value: protects=a sitting DIP lists twice, once without XML and once with, counts as having XML and is named once; fails_when=the later duplicate overwrites the XML flag so the sitting is read as waiting, or it is listed twice; why_new=the other catalog tests list each sitting once; seam=main
    def test_a_sitting_listed_twice_counts_as_having_xml_once(self) -> None:
        self.write_catalog([("21/107", "2026-11-11", True), ("21/107", "2026-11-11", False)])
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "1 v1 sitting DIP lists with XML is neither in the export nor on its exclusion record (21/107)")

    # Value: protects=a catalog the check cannot read, one not fetched in full, or one older than the export is never read as "nothing missing" (class 9); fails_when=a missing or narrowed catalog file lets --publish through; why_new=new input; seam=main
    def test_an_unreadable_partial_or_stale_catalog_is_refused(self) -> None:
        stale = {"authoritative": True, "protocols": [{"dokumentnummer": n, "datum": d, "fundstelle": {"xml_url": "x"}} for n, d in self.stored[1:]]}
        cases = (
            ("absent", None, "cannot read catalog"),
            ("not JSON", "{nope", "cannot read catalog"),
            ("null", "null", "not a complete DIP catalog"),
            ("not authoritative", {"authoritative": False, "protocols": []}, "not a complete DIP catalog"),
            ("protocols not a list", {"authoritative": True, "protocols": {}}, "not a complete DIP catalog"),
        )
        for label, payload, fragment in cases:
            with self.subTest(label):
                shutil.rmtree(self.out, ignore_errors=True)
                catalog = self.work / "plenarprotokoll-catalog.json"
                if payload is None:
                    catalog.unlink()
                else:
                    self.write_catalog(payload=payload)
                # Every run reads it, the dry run included: it is the release's input.
                code, _, stderr = self.run_script("--initial")
                self.assert_refused(code, stderr, fragment, "--catalog")
        self.write_catalog(payload=stale)
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, f"lacks 1 sitting the export holds ({self.stored[0][0]})", "older than the export")
        self.assertEqual(self.runner.gh("release", "create"), [])
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertIn("--publish would refuse: the catalog", stdout)

    # Value: protects=--catalog names the catalog file when it is not next to the exports directory, and the default location is then not read; fails_when=the flag is ignored; why_new=new flag; seam=main
    def test_the_catalog_flag_names_another_file(self) -> None:
        elsewhere = self.write_catalog([("21/107", "2026-11-11", True)], path=self.work / "elsewhere.json")
        (self.work / "plenarprotokoll-catalog.json").unlink()
        code, _, stderr = self.run_script("--initial", "--publish", "--catalog", str(elsewhere))
        self.assert_refused(code, stderr, "(21/107)")

    # Value: protects=a sitting DIP gave an XML after the build saved its catalog blocks --publish, named, although store and saved catalog agree; fails_when=the bar reads only the saved catalog, as on 2026-12-17, when seven sittings were missing and --publish would have passed; why_new=the saved catalog was the only evidence; seam=main with DIP's answer injected; no_claim=what DIP answers (test_dip_is_asked_for_every_v1_wahlperiode)
    def test_publish_refuses_a_sitting_dip_lists_since_the_build(self) -> None:
        self.dip_answer += [self.protocol("21/110", "2026-11-24"), self.protocol("21/117", "2026-12-16", xml=False)]
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, "--publish refused: 1 v1 sitting DIP lists with XML is neither in the export nor on its exclusion record (21/110)")
        self.assertEqual(self.runner.gh("release", "create"), [])

    # Value: protects=a dry run needs no DIP key or network and says from when its sitting list is, so a clean dry run on an old list does not read as "nothing is missing"; fails_when=the dry run asks DIP, or stays silent about the list's date; why_new=the dry run of 2026-12-14 passed on a list of 2026-11-21 without a word; seam=main
    def test_a_dry_run_names_the_date_of_its_sitting_list_and_asks_dip_nothing(self) -> None:
        code, stdout, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.dip_asked, [])
        self.assertIn("sitting list: as DIP gave it to the last online build (fetched 2026-11-01T08:00:00Z); --publish asks DIP again", stdout)

    # Value: protects=DIP's list lacking a sitting the export holds is refused, not read as "nothing missing"; fails_when=a short or changed answer passes because only missing sittings are looked for; why_new=new evidence source; seam=main
    def test_publish_refuses_when_dip_no_longer_lists_a_stored_sitting(self) -> None:
        self.dip_answer = self.dip_answer[1:]
        code, _, stderr = self.run_script("--initial", "--publish")
        self.assert_refused(code, stderr, f"--publish refused: DIP's current list lacks 1 sitting the export holds ({self.stored[0][0]})")
        self.assertEqual(self.runner.gh("release", "create"), [])

    def publish_through_dip(self, get_json, key="test-key", local_env=None, certificates="/given.pem"):
        """--publish with the real DIP reader, only its HTTP call replaced. ``local_env``
        stands for this machine's .env.local, so a real one never decides a test."""
        environ = {"DIP_API_KEY": key} if key else {}
        self.ask_dip = publish.dip_v1_protocols

        def load_local_env():
            for name, value in (local_env or {}).items():
                publish.os.environ.setdefault(name, value)

        with mock.patch.dict("os.environ", environ), mock.patch.object(b.dip.ApiClient, "get_json", autospec=True, side_effect=get_json), \
                mock.patch.object(b.dip, "load_local_env", load_local_env):
            if not key:
                publish.os.environ.pop("DIP_API_KEY", None)
            publish.os.environ.pop("SSL_CERT_FILE", None)
            if certificates is not None:
                publish.os.environ["SSL_CERT_FILE"] = certificates
            result = self.run_script("--initial", "--publish")
            self.environ_after = dict(publish.os.environ)
            return result

    # Value: protects=--publish finds the DIP key where the README says to put it, .env.local, and an exported key still wins; fails_when=only the environment is read, so a set-up clone is refused for a missing key, or .env.local overrides the exported key
    def test_publish_reads_the_dip_key_from_env_local(self) -> None:
        asked_with = []

        def get_json(client, path, params):
            asked_with.append(client.api_key)
            raise b.dip.DipError("DIP API HTTP 503 for /plenarprotokoll: busy")

        for key, expected in ((None, "key-from-file"), ("exported-key", "exported-key")):
            with self.subTest(key=key):
                asked_with.clear()
                code, _, stderr = self.publish_through_dip(get_json, key, {"DIP_API_KEY": "key-from-file"})
                self.assert_refused(code, stderr, "cannot read from DIP which sittings it lists now (DIP API HTTP 503")
                self.assertEqual(asked_with, [expected])

    # Value: protects=an answer DIP has not given so far (no object, no list, a row that is none) refuses --publish in one
    #   line; fails_when=it ends in an AttributeError traceback; why_new=TODOS, 21/110 to 21/116 item 1; seam=main with
    #   ApiClient.get_json replaced
    def test_a_malformed_answer_from_dip_is_refused_cleanly(self) -> None:
        for page in ([], None, {"numFound": 1, "documents": None}, {"numFound": 1, "documents": ["21/1"]}):
            with self.subTest(page=page):
                code, _, stderr = self.publish_through_dip(lambda client, path, params: page)
                self.assert_refused(code, stderr, "cannot read from DIP which sittings it lists now (DIP API returned")

    # Value: protects=--publish reaches DIP from uv's Python on a Mac, whose own list of certificates lacks the root DIP needs; fails_when=DIP is asked with Python's own list, so the release day ends in CERTIFICATE_VERIFY_FAILED, or the setting outlives the question and its file; why_new=only a real --publish asks DIP, so no dry run shows it; seam=main with ApiClient.get_json replaced
    def test_publish_asks_dip_with_the_certificates_of_the_mac(self) -> None:
        seen = []

        def get_json(client, path, params):
            seen.append(Path(publish.os.environ["SSL_CERT_FILE"]).read_text(encoding="utf-8"))
            raise b.dip.DipError("DIP API HTTP 503 for /plenarprotokoll: busy")

        def ask(answer, certificates=None):
            with mock.patch.object(publish.sys, "platform", "darwin"), mock.patch.object(publish, "_system", return_value=answer):
                return self.publish_through_dip(get_json, certificates=certificates)

        code, _, stderr = ask((0, "-----BEGIN CERTIFICATE-----roots"))
        self.assert_refused(code, stderr, "cannot read from DIP which sittings it lists now (DIP API HTTP 503")
        self.assertEqual(seen, ["-----BEGIN CERTIFICATE-----roots\n"])
        self.assertNotIn("SSL_CERT_FILE", self.environ_after)
        code, _, stderr = ask((0, "-----BEGIN CERTIFICATE-----roots"), "")  # set but empty counts as unset, and stays empty
        self.assertEqual((len(seen), self.environ_after["SSL_CERT_FILE"]), (2, ""))
        code, _, stderr = ask((1, "no keychain"))
        self.assert_refused(code, stderr, "could not read the system's root certificates: no keychain")
        self.assertEqual(len(seen), 2)

    # Value: protects=DIP is asked for every Wahlperiode from 18 to one past the newest known, over all pages, so the first sitting of a new Wahlperiode blocks the release; fails_when=the list stops at the saved catalog's newest Wahlperiode or at the first page; why_new=new request; seam=main with ApiClient.get_json replaced; no_claim=DIP's handling of the filter (817 sittings on 2026-12-17)
    def test_dip_is_asked_for_every_v1_wahlperiode_and_the_next(self) -> None:
        self.write_catalog([("21/120", "2026-12-18", False)])
        stored, asked = list(self.dip_answer), []
        for index, protocol in enumerate(stored):
            protocol["id"] = str(index)

        def get_json(client, path, params):
            asked.append((path, dict(params)))
            if "cursor" not in params:
                return {"numFound": len(stored) + 1, "documents": stored, "cursor": "next"}
            return {"numFound": len(stored) + 1, "documents": [{**self.protocol("22/1", "2029-03-27"), "id": "new"}], "cursor": "next"}

        code, _, stderr = self.publish_through_dip(get_json)
        self.assert_refused(code, stderr, "1 v1 sitting DIP lists with XML is neither in the export nor on its exclusion record (22/1)")
        self.assertEqual(asked[0], ("/plenarprotokoll", {"f.zuordnung": "BT", "f.wahlperiode": [18, 19, 20, 21, 22]}))
        self.assertEqual(len(asked), 2)

    # Value: protects=--publish without a key, with DIP down, or with a list shorter than DIP's own count refuses in one error line and creates nothing; fails_when=an unanswered question counts as "nothing is missing", or the DIP error escapes as a traceback; why_new=new request; seam=main with ApiClient.get_json replaced
    def test_publish_refuses_when_dip_gives_no_complete_list(self) -> None:
        def down(client, path, params):
            raise b.dip.DipError("DIP API HTTP 503 for /plenarprotokoll: busy")

        def short(client, path, params):
            return {"numFound": 99, "documents": self.dip_answer, "cursor": None}

        for label, get_json, key, fragment in (
            ("no key", down, None, "needs DIP_API_KEY"),
            ("down", down, "test-key", "cannot read from DIP which sittings it lists now (DIP API HTTP 503"),
            ("short", short, "test-key", "cannot read from DIP which sittings it lists now (DIP listed"),
        ):
            with self.subTest(label):
                code, _, stderr = self.publish_through_dip(get_json, key)
                self.assert_refused(code, stderr, fragment)
                self.assertTrue(stderr.startswith("error: "), stderr)
                self.assertNotIn("test-key", stderr)
                self.assertEqual(self.runner.gh("release", "create"), [])


class FollowUpReleaseTests(ReleaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        # The previous manifests below are release 2026.10.01's, so this clone and origin know that release, which
        # published the file each test gives (a dry run that cannot check it keeps no directory, TODOS (z), (al)).
        git(self.repo, "tag", "data-2026.10.01")
        self.addCleanup(git, self.repo, "tag", "-d", "data-2026.10.01")
        self.runner = Runner(remote_tags=["data-2026.10.01"], serves_previous=True)

    # Value: protects=--previous-manifest must be the latest published release (origin's tags via git ls-remote, and under --publish also gh's releases; owner decision 2026-11-17), in a dry run too, and is refused when origin holds no release tag or cannot be asked; fails_when=an older previous manifest gives false deltas and can hide a schema change from the authored schema_changes guard (release item 4), a clone that has not fetched (or holds an unpushed tag) decides which release is latest, or a follow-up release is assembled against a release nobody published; why_new=release item 4 took the latest from local tags; seam=main with local tags and a recorded origin; no_claim=whether the previous manifest's bytes are the published asset's (test_a_previous_manifest_that_is_not_the_published_one_is_refused)
    def test_the_previous_manifest_must_be_the_latest_release_on_origin(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        args = ("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}))
        for label, runner, searched in (
            ("dry run", Runner(remote_tags=["data-2026.10.01", "data-2026.10.20"]), "origin's tags"),
            ("--publish", Runner(remote_tags=["data-2026.10.01", "data-2026.10.20"], gh_tags=["data-2026.10.01"]), "origin's tags and gh's releases"),
            # gh may publish to another repository than origin: its newer release counts too (Codex review).
            ("--publish, newer release only in gh", Runner(remote_tags=["data-2026.10.01"], gh_tags=["data-2026.10.01", "data-2026.10.20"]), "origin's tags and gh's releases"),
        ):
            with self.subTest(label):
                extra = ("--publish",) if label.startswith("--publish") else ()
                code, _, stderr = self.run_script(*args, *extra, runner=runner)
                self.assert_refused(code, stderr, f"is release 2026.10.01, but the latest release ({searched}) is 2026.10.20", "datenstand.json of 2026.10.20")
                self.assertEqual(runner.gh("release", "create"), [])
                self.assertIn(["git", "ls-remote", "--tags", "origin", "refs/tags/data-*"], runner.calls)
        # A local tag origin does not hold (not pushed, or a fetch from elsewhere) does not decide the latest release.
        git(self.repo, "tag", "data-2026.10.15")
        try:
            code, _, stderr = self.run_script(*args, runner=Runner(remote_tags=["data-2026.10.01"], serves_previous=True))
        finally:
            git(self.repo, "tag", "-d", "data-2026.10.15")
        self.assertEqual(code, 0, stderr)
        shutil.rmtree(self.out)
        # A peeled annotated tag and a non-release tag on origin are read as one release and none.
        stdout = f"{'1' * 40}\trefs/tags/data-2026.10.01\n{'2' * 40}\trefs/tags/data-2026.10.01^{{}}\n{'3' * 40}\trefs/tags/data-latest\n"
        code, _, stderr = self.run_script(*args, runner=Runner(ls_remote_stdout=stdout, serves_previous=True))
        self.assertEqual(code, 0, stderr)
        shutil.rmtree(self.out)
        # The clone knows the release, origin does not: no release has been published.
        code, _, stderr = self.run_script(*args, runner=Runner())
        self.assert_refused(code, stderr, "no data release is published (origin's tags", "--initial")
        code, _, stderr = self.run_script(*args, runner=Runner(ls_remote_fails=True))
        self.assert_refused(code, stderr, "cannot ask origin for its release tags", "git ls-remote failed")

    # Value: protects=a follow-up --publish whose tag a failed gh run left on origin (no release behind it) is refused with remote_tag_exists' message naming how to delete the tag; fails_when=origin's tags count as existing releases, so the message falsely says the release exists and drops the recovery step; why_new=code review of the origin-tag change (owner decision 4b); seam=main with a recorded origin; no_claim=gh behaviour (mocked)
    def test_a_follow_up_tag_left_on_origin_names_its_recovery(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        runner = Runner(gh_tags=["data-2026.10.01"], remote_tags=["data-2026.10.01", f"data-{VERSION}"])
        code, _, stderr = self.run_script("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}), "--publish", runner=runner)
        self.assert_refused(code, stderr, f"tag data-{VERSION} already exists on origin but has no published release", f"git push origin :refs/tags/data-{VERSION}")
        self.assertNotIn("releases are immutable", stderr)
        self.assertEqual(runner.gh("release", "create"), [])

    # Value: protects=an export whose version is older than the latest known release is refused, local tag or gh release; fails_when=a stale export goes out after a newer release and its changelog is computed backwards from that release's manifest; why_new=code-review of release item 4 (the latest-release check assumed the export is newer); seam=main; no_claim=clock skew between machines
    def test_an_export_older_than_the_latest_release_is_refused(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.11.05"}), encoding="utf-8")
        args = ("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}))
        git(self.repo, "tag", "data-2026.11.05")
        try:
            code, _, stderr = self.run_script(*args)
        finally:
            git(self.repo, "tag", "-d", "data-2026.11.05")
        self.assert_refused(code, stderr, f"release {VERSION} is older than the latest known release 2026.11.05")
        runner = Runner(gh_tags=["data-2026.10.01", "data-2026.11.05"], remote_tags=["data-2026.10.01", "data-2026.11.05"])
        code, _, stderr = self.run_script(*args, "--publish", runner=runner)
        self.assert_refused(code, stderr, "older than the latest known release 2026.11.05")
        self.assertEqual(runner.gh("release", "create"), [])

    # Value: protects=a later release assembles its changelog from the previous manifest and the authored file and is refused without them; fails_when=a missing --changes passes, the previous version is not recorded, or the corrections do not reach changes.json and CHANGES.md; why_new=a researcher must be able to check a cited figure against the release before; seam=main; no_claim=changelog rules (tested in test_release_changes)
    def test_a_later_release_needs_and_uses_the_changes_file(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01", "protocols": {**self.manifest["protocols"], "count": 1}}), encoding="utf-8")
        code, _, stderr = self.run_script("--previous-manifest", str(previous))
        self.assert_refused(code, stderr, "changes file")
        changes = self.work / "changes-source.json"
        changes.write_text(
            json.dumps({"summary": "Zwei Sitzungen ergänzt.", "corrections": [{"table": "votes", "key": "v1", "column": "yes_count", "old": 1, "new": 2, "reason": "Endergebnis"}]}),
            encoding="utf-8",
        )
        # An integer past 4300 digits or a deep nesting in the changes file is refused, not a traceback.
        for label, text in (("huge integer", '{"summary": ' + "9" * 5000 + "}"), ("deep nesting", "[" * 100_000)):
            with self.subTest(label):
                broken = self.work / "broken-changes.json"
                broken.write_text(text, encoding="utf-8")
                code, _, stderr = self.run_script("--previous-manifest", str(previous), "--changes", str(broken))
                self.assert_refused(code, stderr, "is not valid JSON")
        code, _, stderr = self.run_script("--previous-manifest", str(previous), "--changes", str(changes))
        self.assertEqual(code, 0, stderr)
        release = self.out / f"data-{VERSION}"
        result = json.loads((release / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual(result["previous_version"], "2026.10.01")
        self.assertEqual(result["corrections"][0]["new"], 2)
        self.assertEqual(result["coverage"]["protocols"]["old"], 1)
        self.assertIn("Endergebnis", (release / "CHANGES.md").read_text(encoding="utf-8"))
        self.assert_nothing_dangerous_ran()

    # Value: protects=D9 at the entry point: a follow-up release adding more newly withheld Reden than the cap is refused naming each, and --confirm-withheld lets it through; fails_when=run_release skips the cap or the flag is not read; why_new=the cap function is tested alone, not through main; seam=main; no_claim=which Reden are worth releasing
    def test_a_release_with_too_many_new_withheld_reden_needs_each_confirmed(self) -> None:
        self.assertEqual([u["rede_id"] for u in self.manifest["withheld_reden"]], ["R1", "R2", "R3"])
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01", "withheld_reden": []}), encoding="utf-8")
        changes = self.work / "changes-source.json"
        changes.write_text(json.dumps({"summary": "Drei Reden zurückgehalten."}), encoding="utf-8")
        args = ("--previous-manifest", str(previous), "--changes", str(changes))
        code, _, stderr = self.run_script(*args)
        self.assert_refused(code, stderr, "--confirm-withheld", "18/7:R1, 18/7:R2, 18/7:R3")
        code, _, stderr = self.run_script(*args, "--confirm-withheld", "18/7:R1", "--confirm-withheld", "18/7:R2", "--confirm-withheld", "18/7:R3")
        self.assertEqual(code, 0, stderr)
        added = json.loads((self.out / f"data-{VERSION}" / "changes.json").read_text(encoding="utf-8"))["withheld_reden_added"]
        self.assertEqual([unit["rede_id"] for unit in added], ["R1", "R2", "R3"])

    # Value: protects=the manifest's withheld list matches the withheld_units rows a reader downloads (P2); fails_when=a hand-edited list (rows removed, added or re-reasoned) passes the cap and the changelog; why_new=Codex's repro at PR 2's ship; seam=main
    def test_the_withheld_list_must_match_the_exported_rows(self) -> None:
        git(self.repo, "tag", "-d", "data-2026.10.01")  # these runs are --initial
        self.addCleanup(git, self.repo, "tag", "data-2026.10.01")
        self.runner = Runner()
        listed = self.manifest["withheld_reden"]
        cases = (
            ("every row removed", [], "only in the export: 18/7 R1, 18/7 R2, 18/7 R3"),
            ("one row missing", listed[:2], "only in the export: 18/7 R3"),
            ("an extra row", [*listed, {"document_number": "18/7", "rede_id": "R9", "reason": "reviewed", "would_be": "speech"}],
             "only in the manifest: 18/7 R9"),
            ("a changed reason", [{**listed[0], "reason": "reviewed"}, *listed[1:]],
             "18/7 R1: reason reviewed in the manifest, refused_nested_contribution in the export"),
            # An edited reads_as flips would_be with the reason kept; the list the changelog reads must equal the rows.
            ("a changed would_be", [{**listed[0], "would_be": "beitrag"}, *listed[1:]],
             "18/7 R1: would_be beitrag in the manifest, speech in the export"),
        )
        self.assertEqual({unit["would_be"] for unit in listed}, {"speech"})
        for label, units, fragment in cases:
            with self.subTest(label):
                self.edit_manifest(withheld_reden=units)
                code, _, stderr = self.run_script("--initial")
                self.assert_refused(code, stderr, "withheld_reden does not match", fragment)
        self.edit_manifest(withheld_reden=listed)
        code, _, stderr = self.run_script("--initial")
        self.assertEqual(code, 0, stderr)

    # Value: protects=a withheld-list check that cannot read the export is refused with its own message, never passed as "nothing to compare" (class 9); fails_when=withheld_export_problem returns None when a table is missing, listed twice, or unreadable; why_new=the mismatch test only reaches the row comparison of a well-formed export; seam=none; no_claim=verify_export's hash check, which runs first in a release
    def test_an_unreadable_withheld_export_is_refused(self) -> None:
        manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
        tables = [entry for entry in manifest["files"] if entry["kind"] == "table_csv"]
        withheld = next(e for e in tables if e["name"].startswith("withheld_units"))
        protocols = next(e for e in tables if e["name"].startswith("protocols"))
        generation = self.exports_copy / manifest["generation"]
        cases = (
            ("no protocols table", {**manifest, "files": [e for e in manifest["files"] if e is not protocols and e["name"] != protocols["name"]]},
             "lists 0 protocols tables, not one"),
            ("two withheld tables", {**manifest, "files": [*manifest["files"], {**withheld, "name": "withheld_units-other.csv.gz"}]},
             "lists 2 withheld_units tables, not one"),
        )
        for label, edited, fragment in cases:
            with self.subTest(label):
                problem = publish.withheld_export_problem(edited, generation)
                self.assertIsNotNone(problem)
                self.assertIn(fragment, problem)
        with self.subTest("a table that is no gzip"), tempfile.TemporaryDirectory() as tmp:
            for entry in (withheld, protocols):
                (Path(tmp) / entry["name"]).write_bytes(b"not gzip")
            problem = publish.withheld_export_problem(manifest, Path(tmp))
            self.assertIn("cannot read the exported protocols table", problem or "")

    # Value: protects=ADR 0007: an export before ERASED_LIST_FORMAT has neither the withheld_contributions table nor the
    #   withheld_beitraege list and is still reconciled on its Reden; a current export without the table is refused;
    #   fails_when=the format gate is dropped (every older generation is refused) or inverted (a current export with no
    #   table passes); why_new=the daten_export test reconciles a current export only; seam=none; no_claim=row comparison
    def test_an_export_before_the_erased_list_is_reconciled_without_it(self) -> None:
        manifest = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))
        generation = self.exports_copy / manifest["generation"]
        files = [e for e in manifest["files"] if not e["name"].startswith("withheld_contributions")]
        self.assertLess(len(files), len(manifest["files"]))
        older = {**manifest, "files": files, "export_format": publish.release_changes.ERASED_LIST_FORMAT - 1}
        older.pop("withheld_beitraege", None)
        self.assertIsNone(publish.withheld_export_problem(older, generation))
        current = {**older, "export_format": publish.release_changes.ERASED_LIST_FORMAT}
        self.assertIn("lists 0 withheld_contributions tables", publish.withheld_export_problem(current, generation) or "")

    # Value: protects=a previous manifest whose export_format is not an integer is refused (class 9); fails_when=previous_manifest_problem only checks the field is present, so "17" decides whether the withheld list may be absent; why_new=P2; seam=main
    def test_a_previous_manifest_needs_an_integer_export_format(self) -> None:
        for value in ("17", None, True, 17.0):
            with self.subTest(value=value):
                previous = self.work / "previous.json"
                previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01", "export_format": value}), encoding="utf-8")
                code, _, stderr = self.run_script("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}))
                self.assert_refused(code, stderr, "export_format is not an integer")

    # Value: protects=a follow-up release published through gh is not blocked by the previous release's own tag, which gh lists, and creates exactly one release for the new version; fails_when=the remote check counts any listed release as blocking (the --initial rule leaks into follow-ups) or --publish drops the previous version from changes.json; why_new=every other --publish test passes --initial, so the follow-up x --publish cell had no test; seam=main with a recorded gh; no_claim=changelog rules (tested in test_release_changes)
    def test_a_follow_up_release_is_published_although_gh_lists_the_previous_tag(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        runner = Runner(
            gh_tags=[publish.release_version.tag_for("2026.10.01")], remote_tags=[publish.release_version.tag_for("2026.10.01")],
            gh_assets={"data-2026.10.01": previous.read_bytes()},
        )
        code, stdout, stderr = self.run_script("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "Zwei Sitzungen ergänzt."}), "--publish", runner=runner)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(runner.gh("release", "list")), 1)
        (download,) = runner.gh("release", "download")
        self.assertEqual(download[:7], ["gh", "release", "download", "data-2026.10.01", "--pattern", "datenstand.json", "--dir"])
        self.assertEqual(download[8:], ["--repo", REPOSITORY])
        (create,) = runner.gh("release", "create")
        self.assertEqual(create[:4], ["gh", "release", "create", f"data-{VERSION}"])
        result = json.loads((self.out / f"data-{VERSION}" / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual(result["previous_version"], "2026.10.01")
        self.assertNotIn("dry run", stdout)

    # Value: protects=a previous manifest that differs from the published asset never heads the changelog, the withheld cap or a release directory, under --publish and in a dry run, and the refusal names a download command that works where a datenstand.json already lies; fails_when=the comparison is dropped, compares parsed JSON instead of bytes, runs after assemble, or a dry run writes a release directory from the wrong file (which then blocks the corrected --publish); why_new=TODOS (m); seam=main with a recorded gh; no_claim=GitHub serving the asset unchanged (gh mocked)
    def test_a_previous_manifest_that_is_not_the_published_one_is_refused(self) -> None:
        self.assertEqual([u["rede_id"] for u in self.manifest["withheld_reden"]], ["R1", "R2", "R3"])
        published = {**self.manifest, "tag": "2026.10.01"}
        # The local file carries the right tag but leaves out a withheld Rede the published release holds.
        local = {**published, "withheld_reden": self.manifest["withheld_reden"][:2]}
        runner_args = {"gh_tags": ["data-2026.10.01"], "remote_tags": ["data-2026.10.01"], "gh_assets": {"data-2026.10.01": json.dumps(published).encode("utf-8")}}
        previous = self.work / "previous.json"
        changes = self.write_changes({"summary": "x"})
        fix = f"gh release download data-2026.10.01 --pattern datenstand.json --output data-2026.10.01-datenstand.json --clobber --repo {REPOSITORY}"
        for label, text, mode in (
            ("a withheld Rede left out", json.dumps(local), ("--publish",)),
            ("same JSON, other formatting", json.dumps(published, indent=2), ("--publish",)),
            ("dry run", json.dumps(local), ()),
            # Value: protects=the comparison runs before withheld_cap_problem, so a wrong file that pushes the count over WITHHELD_CAP is refused for what it is; fails_when=published_manifest_problem moves below the withheld cap (before build_release_directory), and the operator is sent to --confirm-withheld for units the published release already withheld; why_new=TODOS (q): the subtests above leave out one Rede, under the cap of 2, and stay green after that move; seam=none (main with a recorded gh); no_claim=the cap's own count (withheld cap tests)
            ("every withheld Rede left out, over the cap", json.dumps({**published, "withheld_reden": []}), ()),
        ):
            with self.subTest(label):
                previous.write_text(text, encoding="utf-8")
                self.runner = Runner(**runner_args)
                code, _, stderr = self.run_script("--previous-manifest", str(previous), "--changes", changes, *mode)
                self.assert_refused(code, stderr, f"the previous manifest {previous} (sha256 ", "is not the datenstand.json published with release data-2026.10.01", fix)
                self.assertEqual(self.runner.gh("release", "create"), [])
                self.assert_nothing_dangerous_ran()

    # Value: protects=a fetch failure (gh failing, missing, or exiting 0 without the file) refuses --publish and only warns in a dry run, and the warning is printed before any later refusal can hide it; fails_when=a failed or impossible download is read as "matches", a missing file is reported as a gh failure, or a withheld-cap refusal in a dry run hides that the previous manifest was never checked; why_new=TODOS (m) plus class 9; seam=main with a recorded gh; no_claim=gh's real error texts
    def test_a_previous_manifest_that_cannot_be_checked_is_refused(self) -> None:
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        args = ("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}))
        cannot = "cannot fetch the datenstand.json published with release data-2026.10.01"
        tags = {"gh_tags": ["data-2026.10.01"], "remote_tags": ["data-2026.10.01"]}
        for label, runner, stderr_text in (
            ("offline", Runner(**tags, gh_download_fails=True), "gh release download failed: error connecting to api.github.com"),
            ("no datenstand.json asset", Runner(**tags), "gh release download failed: release not found"),
            ("gh exits 0 without the file", Runner(**tags, gh_download_writes_nothing=True), "gh release download exited 0 but wrote no datenstand.json"),
        ):
            with self.subTest(label):
                self.runner = runner
                code, _, stderr = self.run_script(*args, "--publish")
                self.assert_refused(code, stderr, cannot, stderr_text)
                if label == "gh exits 0 without the file":
                    self.assertNotIn("failed", stderr)
                self.assertEqual(runner.gh("release", "create"), [])
        with self.subTest("dry run with gh not installed"):
            self.runner = Runner(missing=("gh",), remote_tags=["data-2026.10.01"])
            code, stdout, stderr = self.run_script(*args)
            self.assertEqual(code, 0, stderr)
            self.assertNotIn("error:", stderr)
            self.assertIn(f"--publish would refuse: {cannot}", stdout)
            self.assertIn("gh release download could not run", stdout)
        with self.subTest("dry run refused by the withheld cap still names the unchecked file"):
            previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01", "withheld_reden": []}), encoding="utf-8")
            self.runner = Runner(remote_tags=["data-2026.10.01"], gh_download_fails=True)
            code, stdout, stderr = self.run_script(*args)
            self.assert_refused(code, stderr, "--confirm-withheld")
            self.assertIn(f"--publish would refuse: {cannot}", stdout)

    def gh_script(self, body: str) -> Path:
        """An executable that stands in for gh and runs the shell ``body``."""
        path = self.work / "gh-stub"
        path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def follow_up(self, *mode, **runner_args):
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        self.runner = Runner(gh_tags=["data-2026.10.01"], remote_tags=["data-2026.10.01"],
                             gh_assets={"data-2026.10.01": previous.read_bytes()}, **runner_args)
        return self.run_script("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}), *mode)

    # Value: protects=TODOS (ad): every gh call (release list, download, create) reads an answer that is not UTF-8 and
    #   one that never comes as a refusal naming the call, never as a traceback or a hang; a create that times out keeps
    #   the recovery text; fails_when=a stalled network hangs a dry run or --publish, or gh's stderr in another encoding
    #   escapes main as UnicodeDecodeError; why_new=no gh call had a timeout and all read text=True; seam=main with a real
    #   gh process (a script); no_claim=gh's own encodings and stall modes
    def test_a_gh_answer_that_is_not_utf8_or_never_comes_is_refused(self) -> None:
        calls = {"list": "cannot ask gh for existing releases (gh release list ",
                 "download": f"cannot fetch the datenstand.json published with release data-2026.10.01 from {REPOSITORY} (gh release download ",
                 "create": "gh release create "}
        for call, context in calls.items():
            for label, body, says in (("not UTF-8", "printf '\\377' >&2; exit 1", "failed: \ufffd"),
                                      ("no answer", "exec sleep 5", "did not answer within 1 s")):
                with self.subTest(f"{call}: {label}"), contextlib.ExitStack() as timeouts:
                    if label == "no answer":
                        # Only the stalled gh needs short timeouts. With them, a gh that answers
                        # but starts slowly on a loaded machine reads as no answer.
                        timeouts.enter_context(mock.patch.object(publish, "GH_TIMEOUT", 1))
                        timeouts.enter_context(mock.patch.object(publish, "GH_CREATE_TIMEOUT", 1))
                    shutil.rmtree(self.out, ignore_errors=True)
                    code, stdout, stderr = self.follow_up("--publish", real_gh=(call, self.gh_script(body)))
                    self.assertEqual(code, 1, stderr)
                    self.assertIn(context + says, stderr)
                    self.assertNotIn("Traceback", stderr)
                    self.assertNotIn("published:", stdout)
                    if call == "create":
                        self.assertIn("gh may have left a tag or a release behind", stderr)

    # Value: protects=TODOS (ab): an OSError without a message reads "no message", not an empty parenthesis, for each
    #   gh call; fails_when=the fallback tests the exception's truth (always true) instead of its text; why_new=(m) code
    #   review; seam=main with a recorded gh; no_claim=which OSErrors gh raises
    def test_a_gh_that_cannot_run_without_a_message_says_so(self) -> None:
        code, stdout, stderr = self.follow_up(gh_raises=OSError())
        self.assertEqual(code, 0, stderr)
        self.assertIn("(gh release download could not run: no message)", stdout)
        shutil.rmtree(self.out, ignore_errors=True)
        code, _, stderr = self.follow_up("--publish", gh_raises=OSError())
        self.assert_refused(code, stderr, "(gh release list could not run: no message)")

    # Value: protects=TODOS (ac): when the latest data-* tag on origin has no release (gh: "release not found"), the
    #   refusal says so and names how to delete it, as the refusal for the tag being created does; fails_when=the
    #   operator learns only that a download failed; why_new=(m) made the orphan tag the previous release;
    #   seam=main with a recorded gh; no_claim=gh's wording beyond "release not found".
    #   TODOS (ah), (am): the advice first sends the owner to gh release view, since gh says "release not found" for a
    #   release deleted on purpose without --cleanup-tag too, and names gh release delete --cleanup-tag for the draft a
    #   timed-out create leaves; fails_when=the owner deletes a tag that still marks a deleted release, or deletes only
    #   the tag and the draft stays the latest release
    def test_an_orphan_previous_tag_names_how_to_delete_it(self) -> None:
        advice = ("tag data-2026.10.01 is on origin but has no release on github.com/LucaAlv/open-parlament; check first "
                  "with gh release view data-2026.10.01 --repo github.com/LucaAlv/open-parlament what the tag belongs to: "
                  "a release deleted on purpose without --cleanup-tag leaves its tag too, and that tag still marks it. If "
                  "a failed run left it, delete it (gh release delete data-2026.10.01 --cleanup-tag --repo "
                  "github.com/LucaAlv/open-parlament removes a draft release with its tag; with no release, git push "
                  "origin :refs/tags/data-2026.10.01; and git tag -d data-2026.10.01 if a fetch brought it here) and run "
                  "again")
        previous = self.work / "previous.json"
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01"}), encoding="utf-8")
        args = ("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}), "--publish")
        self.runner = Runner(remote_tags=["data-2026.10.01"])
        code, _, stderr = self.run_script(*args)
        self.assert_refused(code, stderr, "gh release download failed: release not found", advice)
        self.runner = Runner(remote_tags=["data-2026.10.01"], gh_download_fails=True)
        code, _, stderr = self.run_script(*args)
        self.assert_refused(code, stderr, "error connecting to api.github.com")
        self.assertNotIn("has no release", stderr)
        # The tag being created gives the same advice.
        self.runner = Runner(gh_tags=["data-2026.10.01"], remote_tags=["data-2026.10.01", f"data-{VERSION}"])
        code, _, stderr = self.run_script(*args)
        self.assert_refused(code, stderr, "has no published release: gh release create attaches to it",
                            f". Check first with gh release view data-{VERSION} --repo {REPOSITORY} what the tag belongs to",
                            f"gh release delete data-{VERSION} --cleanup-tag --repo {REPOSITORY} removes a draft release",
                            f"git push origin :refs/tags/data-{VERSION}; and git tag -d data-{VERSION} if a fetch brought it here")
        self.assertLess(stderr.index("gh release view"), stderr.index("gh release delete"))

    # Value: protects=TODOS (z), (al): a dry run that cannot check the --previous-manifest rehearses the release
    #   directory (staging check, CHANGES.md, checksums) in a throwaway directory under --output-dir and keeps none, says
    #   so, names an existing data-<version>/ that differs without touching it, and prints no site-build or gh create
    #   line for a directory it did not keep; so the following --publish with the right file is not refused by the
    #   reuse check; fails_when=the unchecked file's directory blocks the corrected --publish until the operator deletes
    #   it, or a staging problem first shows at --publish; why_new=(z) skipped the build, so the dry run rehearsed none
    #   of it; seam=main with a recorded gh; no_claim=gh's real failures
    def test_a_dry_run_that_cannot_check_the_previous_manifest_rehearses_the_release_directory_and_keeps_none(self) -> None:
        previous = self.work / "previous.json"
        published = json.dumps({**self.manifest, "tag": "2026.10.01"}).encode("utf-8")
        previous.write_text(json.dumps({**self.manifest, "tag": "2026.10.01", "withheld_reden": self.manifest["withheld_reden"][:2]}),
                            encoding="utf-8")
        args = ("--previous-manifest", str(previous), "--changes", self.write_changes({"summary": "x"}))
        self.runner = Runner(remote_tags=["data-2026.10.01"], gh_download_fails=True)
        rehearsed = ("release directory: rehearsed in a temporary directory under --output-dir and removed: the "
                     "--previous-manifest is unchecked (see above); a dry run that can fetch the published datenstand.json "
                     "builds it")
        code, stdout, stderr = self.run_script(*args)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(list(self.out.iterdir()), [], "no release directory, rehearsal or staging copy is kept")
        self.assertIn(rehearsed, stdout)
        self.assertIn(f"version: {VERSION}", stdout)
        self.assertNotIn("site build:", stdout)
        self.assertNotIn("gh release create", stdout)
        self.assertNotIn("note:", stdout)
        self.assertIn("--publish would refuse: cannot fetch the datenstand.json", stdout)
        # Value: protects=this dry run names a missing store gate too; fails_when=its _would_refuse call is handed no gate
        #   problem and the operator learns of it at --publish; why_new=TODOS, release pipeline item 15 (a); seam=as above
        receipt, self.receipt = self.receipt, None
        code, ungated, stderr = self.run_script(*args)
        self.receipt = receipt
        self.assertEqual(code, 0, stderr)
        self.assertIn("--publish would refuse: no store gate receipt is given", ungated)
        # It kept no directory, so the step to run has no note about a later day (TODOS "A dry run prints a gh command").
        sentence, step = step_to_publish(stdout)
        self.assertEqual(sentence, 'to publish, settle every "--publish would refuse" line above, then run this:')
        self.assertEqual(step, [f"PYTHON={sys.executable}", WRAPPER, *self.typed, *args, "--publish"])
        # Value: protects=TODOS (aw), (az): a rehearsal that refuses (a staging problem, or an OSError such as a full
        #   disk) still refuses the dry run as it would --publish, and the dry run first prints its header, a
        #   release-directory line pointing at the error and every other refusal --publish would meet (here an
        #   exclusion awaiting a rule); a refusal whose rehearsal directory also cannot be removed names it, and one
        #   whose directory is gone does not; fails_when=the ReleaseError escapes before the notes, so the operator
        #   meets the next refusal only in a later run, the refusal turns into exit 0, an OSError escapes as a
        #   traceback, or the "could not be removed: remove it" suffix is dropped or always printed; why_new=463aee0
        #   pinned only the bare refusal; seam=main with staging_problem patched or render_markdown failing, and
        #   shutil.rmtree failing for the rehearsal only; no_claim=why the removal fails
        real_rmtree = shutil.rmtree

        def keep_rehearsal(path, *rest, **kwargs):
            if not Path(path).name.startswith(".rehearsal-"):
                real_rmtree(path, *rest, **kwargs)

        coverage = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))["coverage"]
        for label, cause, error, keeps in (
                ("a staging problem", mock.patch.object(publish, "staging_problem", return_value="the export's x changed after it was checked"),
                 "the export's x changed after it was checked", False),
                ("an OSError", mock.patch.object(publish.release_changes, "render_markdown", side_effect=OSError("disk full")),
                 "disk full", False),
                ("a staging problem and a rehearsal that cannot be removed",
                 mock.patch.object(publish, "staging_problem", return_value="the export's x changed after it was checked"),
                 "the export's x changed after it was checked", True)):
            with self.subTest(f"{label} refuses the dry run as it would --publish, after its notes"), contextlib.ExitStack() as patches:
                self.edit_manifest(coverage={**coverage, "excluded": [
                    *coverage["excluded"], {"document_number": "18/62", "date": None, "reason": "awaiting_rule", "reason_detail": "x"}]})
                patches.enter_context(cause)
                if keeps:
                    patches.enter_context(mock.patch.object(publish.shutil, "rmtree", keep_rehearsal))
                code, stdout, stderr = self.run_script(*args)
                self.edit_manifest(coverage=coverage)
                self.assert_refused(code, stderr, error)
                self.assertEqual(stderr.count(error), 1, stderr)
                for line in (f"version: {VERSION}", "release directory: the rehearsal under --output-dir refused (see the "
                             "error: line); --publish refuses the same way", "dry run: nothing was published.",
                             "--publish would refuse: 1 exclusions still await acquisition or a rule (ADR 0005"):
                    self.assertIn(line, stdout)
                self.assertNotIn(rehearsed, stdout)
                # A run that would refuse again names no step, neither the script's nor gh's.
                self.assertNotIn("to publish", stdout)
                self.assertNotIn("publish_release.sh", stdout)
                self.assertNotIn("gh release create", stdout)
                if keeps:
                    (left,) = self.out.iterdir()
                    self.assertTrue(left.name.startswith(".rehearsal-"))
                    self.assertIn(f"; {left} could not be removed: remove it", stdout)
                    real_rmtree(left)
                else:
                    self.assertEqual(list(self.out.iterdir()), [])
                    self.assertNotIn("could not be removed", stdout)
        # Value: protects=TODOS (ap): a rehearsal directory that cannot be removed is named, not reported as removed;
        #   fails_when=the dry run says "and removed" while a .rehearsal-* directory holding a copy of the export stays
        #   under --output-dir; why_new=rmtree ran with ignore_errors and nothing checked it; seam=main with
        #   shutil.rmtree failing for the rehearsal only; no_claim=why the removal fails
        with self.subTest("a rehearsal that cannot be removed is named"):
            real_rmtree = shutil.rmtree

            def rmtree(path, *rest, **kwargs):
                if not Path(path).name.startswith(".rehearsal-"):
                    real_rmtree(path, *rest, **kwargs)

            with mock.patch.object(publish.shutil, "rmtree", rmtree):
                code, stdout, stderr = self.run_script(*args)
            self.assertEqual(code, 0, stderr)
            (left,) = self.out.iterdir()
            self.assertTrue(left.name.startswith(".rehearsal-"))
            self.assertIn(f"release directory: rehearsed in {left}, which could not be removed (remove it): the "
                          "--previous-manifest is unchecked", stdout)
            self.assertNotIn("and removed", stdout)
            real_rmtree(left)
        # Value: protects=TODOS (ar): an existing data-<version>/ the rehearsal cannot read to compare is a note, not
        #   an abort, and is left untouched; fails_when=a PermissionError from the comparison, which only feeds a note,
        #   makes the dry run exit 1 and drops its other notes; why_new=directory_difference ran unguarded; seam=main
        #   with an unreadable file; no_claim=--publish, which refuses such a directory (its reuse check)
        with self.subTest("an existing release directory that cannot be read is named and left alone"):
            if os.geteuid() == 0:
                self.skipTest("root reads a file of mode 000")
            existing = self.out / f"data-{VERSION}"
            existing.mkdir(parents=True)
            locked = existing / "locked.txt"
            locked.write_bytes(b"kept")
            locked.chmod(0o000)
            try:
                code, stdout, stderr = self.run_script(*args)
            finally:
                locked.chmod(0o600)
            self.assertEqual(code, 0, stderr)
            self.assertIn(f"note: {existing} already exists but could not be read to compare it with this rehearsal (", stdout)
            self.assertIn("--publish reads it again and refuses it if it differs or stays unreadable: remove it or use a "
                          "fresh --output-dir", stdout)
            self.assertIn("dry run: nothing was published.", stdout)
            self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"])
            self.assertEqual(locked.read_bytes(), b"kept")
            shutil.rmtree(existing)
        # Value: protects=TODOS (as): a file or a symlink at data-<version> is named "not a directory", and an existing
        #   directory identical to the rehearsal gets no note; fails_when=a non-directory is compared (a traceback) or
        #   skipped, or a matching directory is reported as differing; why_new=only a differing directory was tested;
        #   seam=main; no_claim=a symlink to a matching directory (it is refused the same way)
        for label, make in (("a file", lambda path: path.write_bytes(b"x")),
                            ("a symlink", lambda path: path.symlink_to(self.work))):
            with self.subTest(f"{label} at the release directory's place is not a directory"):
                self.out.mkdir(parents=True, exist_ok=True)
                existing = self.out / f"data-{VERSION}"
                make(existing)
                code, stdout, stderr = self.run_script(*args)
                self.assertEqual(code, 0, stderr)
                self.assertIn(f"note: {existing} already exists and differs from this rehearsal (not a directory)", stdout)
                self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"])
                existing.unlink()
        with self.subTest("an existing release directory that matches gets no note"):
            built = Runner(remote_tags=["data-2026.10.01"], serves_previous=True)
            code, stdout, stderr = self.run_script(*args, runner=built)
            self.assertEqual(code, 0, stderr)
            self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"])
            code, stdout, stderr = self.run_script(*args)
            self.assertEqual(code, 0, stderr)
            self.assertIn(rehearsed, stdout)
            self.assertNotIn("note:", stdout)
            shutil.rmtree(self.out / f"data-{VERSION}")
        with self.subTest("an existing release directory that differs is named and left alone"):
            existing = self.out / f"data-{VERSION}"
            existing.mkdir(parents=True)
            (existing / "extra.txt").write_bytes(b"kept")
            code, stdout, stderr = self.run_script(*args)
            self.assertEqual(code, 0, stderr)
            self.assertIn(f"note: {existing} already exists and differs from this rehearsal (extra extra.txt, missing ", stdout)
            self.assertIn("--publish refuses it unless the published datenstand.json builds the same files: remove it or "
                          "use a fresh --output-dir", stdout)
            self.assertLess(stdout.index(rehearsed), stdout.index("note:"))
            self.assertEqual([path.name for path in self.out.iterdir()], [f"data-{VERSION}"])
            self.assertEqual([path.name for path in existing.iterdir()], ["extra.txt"])
            self.assertEqual((existing / "extra.txt").read_bytes(), b"kept")
            shutil.rmtree(existing)
        # Value: protects=TODOS (z): the dry run that keeps nothing still names every other refusal --publish would
        #   meet (here an exclusion awaiting a rule), as the dry run that builds does; fails_when=the early return drops
        #   _would_refuse, so the operator fixes the fetch and meets the next refusal only at --publish;
        #   why_new=the assertions above hold with no other refusal pending; seam=none; no_claim=the vote-link and
        #   missing-sitting notes, which share _would_refuse
        coverage = json.loads((self.exports_copy / "datenstand.json").read_text(encoding="utf-8"))["coverage"]
        self.edit_manifest(coverage={**coverage, "excluded": [
            *coverage["excluded"], {"document_number": "18/62", "date": None, "reason": "awaiting_rule", "reason_detail": "x"}]})
        code, stdout, stderr = self.run_script(*args)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertIn(rehearsed, stdout)
        self.assertIn("--publish would refuse: 1 exclusions still await acquisition or a rule (ADR 0005", stdout)
        self.edit_manifest(coverage=coverage)
        previous.write_bytes(published)
        self.runner = Runner(gh_tags=["data-2026.10.01"], remote_tags=["data-2026.10.01"], gh_assets={"data-2026.10.01": published})
        code, stdout, stderr = self.run_script(*args, "--publish")
        self.assertEqual(code, 0, stderr)
        self.assertIn("published:", stdout)

    # Value: protects=the release that follows an export-format bump accepts the older previous manifest and reports the format change in its changelog, while a previous manifest with unusable counts is refused naming the field; fails_when=previous_manifest_problem demands the current export format (the first release after any bump is refused), lets a boolean or text total_rows through, or lets a votes block without members through; why_new=the shapeless-file row only pins the first message of a manifest that is wrong everywhere; seam=main with a previous datenstand.json file; no_claim=changelog rules (tested in test_release_changes)
    def test_an_older_format_previous_manifest_is_usable_and_unusable_counts_are_named(self) -> None:
        def previous_with(**changes) -> str:
            path = self.work / "previous-variant.json"
            path.write_text(json.dumps({**self.manifest, "tag": "2026.10.01", **changes}), encoding="utf-8")
            return str(path)

        refusals = (
            ("protocols without count", {"protocols": {"first": "21/1"}}, "protocols needs count"),
            ("votes without members", {"votes": {"count": 1}}, "votes needs count/members"),
            ("boolean total_rows", {"total_rows": True}, "total_rows is not an integer"),
            ("text total_rows", {"total_rows": "12"}, "total_rows is not an integer"),
            ("text protocols.count", {"protocols": {**self.manifest["protocols"], "count": "1"}}, "protocols needs count as an integer"),
            ("text votes.members", {"votes": {**self.manifest["votes"], "members": "1"}}, "votes needs count/members as integers"),
        )
        for label, changes, fragment in refusals:
            with self.subTest(label):
                code, _, stderr = self.run_script("--previous-manifest", previous_with(**changes), "--changes", str(self.work / "unused.json"))
                self.assert_refused(code, stderr, "is not a usable datenstand.json", fragment)
        older = previous_with(export_format=self.manifest["export_format"] - 1, schema_hash="0" * 64)
        code, _, stderr = self.run_script("--previous-manifest", older, "--changes", self.write_changes({"summary": "Formatwechsel."}))
        self.assert_refused(code, stderr, "the schema changed since 2026.10.01", "export_format")
        changes = {"summary": "Formatwechsel.", "schema_changes": [{"table": "votes", "column": None, "change": "other", "description": "Neue Tabelle."}]}
        code, _, stderr = self.run_script("--previous-manifest", older, "--changes", self.write_changes(changes))
        self.assertEqual(code, 0, stderr)
        result = json.loads((self.out / f"data-{VERSION}" / "changes.json").read_text(encoding="utf-8"))
        self.assertEqual(result["previous_version"], "2026.10.01")
        self.assertEqual(result["schema_changes"][0]["description"], "Neue Tabelle.")

    def write_changes(self, content: dict) -> str:
        path = self.work / "changes-variant.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        return str(path)


if __name__ == "__main__":
    unittest.main()
