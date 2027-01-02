"""Coverage for the CLI/pipeline glue added around the Daten export:

resolve_data_export_options() (CLI > env > default precedence),
resolve_commit(), load_remote_manifest(), the new parse_args() validation
branches, run_data_pipeline() (the function both the offline and the online
path in main() call after their respective --week checks), and the
renamed "Daten" label wired into the page-specific links of overview.html,
sources.html and the area of index.html, the
card (the ship-audit REGRESSION RULE: nav label rename + render_site's
manifest=None branch).
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import os
import signal
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _support  # noqa: F401
import _daten_fixture
import build_site as b
import data_export
import member_rows
import data_manifest
import data_recipes
from _sittings import landing, overview
import facts
import persist_store as pulse_store
from render.pages import quellen


def _pipeline_args(**overrides) -> SimpleNamespace:
    base = dict(
        data_base_url=None,
        data_releases=None,
        data_manifest=None,
        force_export=False,
        data_license=None,
        data_issues_url=None,
        offline=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class ResolveDataExportOptionsTests(unittest.TestCase):
    def test_cli_flags_take_precedence_over_env(self) -> None:
        args = _pipeline_args(
            data_base_url="https://cli.example/",
            data_manifest="cli-manifest.json",
            data_license="CLI licence",
            data_issues_url="https://cli.example/issues",
        )
        env = {
            "OPEN_PARLAMENT_DATA_BASE_URL": "https://env.example/",
            "OPEN_PARLAMENT_DATA_MANIFEST": "env-manifest.json",
            "OPEN_PARLAMENT_DATA_LICENSE": "ENV licence",
            "OPEN_PARLAMENT_DATA_ISSUES_URL": "https://env.example/issues",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            result = b.resolve_data_export_options(args)
        self.assertEqual(
            result,
            ("https://cli.example/", "cli-manifest.json", "CLI licence", "https://cli.example/issues"),
        )

    def test_env_fallback_used_when_cli_absent(self) -> None:
        args = _pipeline_args()
        env = {
            "OPEN_PARLAMENT_DATA_BASE_URL": "https://env.example/",
            "OPEN_PARLAMENT_DATA_MANIFEST": "env-manifest.json",
            "OPEN_PARLAMENT_DATA_LICENSE": "ENV licence",
            "OPEN_PARLAMENT_DATA_ISSUES_URL": "https://env.example/issues",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            result = b.resolve_data_export_options(args)
        self.assertEqual(
            result,
            ("https://env.example/", "env-manifest.json", "ENV licence", "https://env.example/issues"),
        )

    def test_issues_url_with_an_unsupported_scheme_is_rejected(self) -> None:
        for bad in ("javascript:alert(1)", "ftp://x", "  ", "data:text/html,x"):
            with self.subTest(url=bad):
                args = _pipeline_args(data_issues_url=bad)
                if bad.strip():
                    with self.assertRaises(ValueError):
                        b.resolve_data_export_options(args)
                else:
                    self.assertIsNone(b.resolve_data_export_options(args)[3])
        for ok in ("https://example.org/issues", "http://example.org", "mailto:x@example.org", "/issues.html"):
            with self.subTest(url=ok):
                self.assertEqual(b.resolve_data_export_options(_pipeline_args(data_issues_url=ok))[3], ok)

    def test_defaults_when_neither_cli_nor_env_set(self) -> None:
        # Covers both a fully-populated-but-None namespace and a bare
        # SimpleNamespace() lacking these attributes entirely - main() is
        # tested elsewhere with such a bare stub that predates these flags,
        # so resolve_data_export_options must not raise via getattr().
        env_keys = (
            "OPEN_PARLAMENT_DATA_BASE_URL",
            "OPEN_PARLAMENT_DATA_MANIFEST",
            "OPEN_PARLAMENT_DATA_LICENSE",
            "OPEN_PARLAMENT_DATA_ISSUES_URL",
        )
        for args in (_pipeline_args(), SimpleNamespace()):
            with self.subTest(args=args):
                with mock.patch.dict(os.environ, {}, clear=False):
                    for key in env_keys:
                        os.environ.pop(key, None)
                    result = b.resolve_data_export_options(args)
                self.assertEqual(result, (None, None, b.default_license_text(), None))

    # Value: protects=with no --data-license the export records the short string, read from the blockquote under "## Short string" in LICENSE-DATA.md, and a file without that section stops with a clear error; fails_when=the default stays empty (the Daten page shows only the placeholder), the string is written a second time in code, or a missing section yields "" or a traceback; why_new=step 4 of the Impressum/licence plan; seam=default_license_text; no_claim=the string's legal content
    def test_the_default_licence_string_is_the_short_string_of_license_data(self) -> None:
        text = b.default_license_text()
        # The mention the Daten page links; the wording around it is the owner's to change.
        self.assertTrue(text.endswith("Details in LICENSE-DATA.md."), text)
        self.assertIn(f"> {text}", (data_manifest.REPO_ROOT / "LICENSE-DATA.md").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, content in (
                ("no section", "# Datenlizenz\n\n## Terms per layer\n\n> not the short string\n"),
                ("section without a quote", "# Datenlizenz\n\n## Short string\n\nNur Fließtext.\n\n## Terms per layer\n"),
            ):
                with self.subTest(label):
                    (root / "LICENSE-DATA.md").write_text(content, encoding="utf-8")
                    with mock.patch.object(data_manifest, "REPO_ROOT", root), self.assertRaisesRegex(RuntimeError, "Short string.*pass --data-license"):
                        b.default_license_text()
                    # The release gate reuses the helper, where a --data-license override is refused: no advice to pass one.
                    with self.assertRaises(RuntimeError) as caught:
                        b.license_short_string(content, "LICENSE-DATA.md at commit x")
                    self.assertNotIn("--data-license", str(caught.exception))
            (root / "LICENSE-DATA.md").unlink()
            with mock.patch.object(data_manifest, "REPO_ROOT", root), self.assertRaisesRegex(RuntimeError, "cannot read"):
                b.default_license_text()


class OperatorFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def write(self, content, name: str = "operator.json") -> Path:
        path = self.tmp / name
        path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode("utf-8"))
        return path

    # Value: protects=a complete operator file loads into the flattened fields the pages read, and absent or empty fields are left out (placeholders); fails_when=a nested value is lost, a field is renamed, or an empty string counts as given; why_new=O1 A, the operator data comes from a local file outside git; seam=load_operator; no_claim=page wording
    def test_a_complete_file_loads_flattened_and_partial_fields_stay_missing(self) -> None:
        complete = {
            "name": " Erika Muster ", "street": "Musterstraße 1", "postal_code": "12345", "city": "Musterstadt",
            "email": "impressum@example.org",
            "hosting": {"provider": "Hoster", "address": "Hostweg 2", "privacy_url": "https://h.example.org/ds", "log_retention": "7 Tage"},
            "supervisory_authority": {"name": "LfD", "url": "https://lfd.example.org/"},
        }
        operator = b.load_operator(self.write(complete))
        self.assertEqual(operator["name"], "Erika Muster")
        self.assertEqual(operator["hosting.log_retention"], "7 Tage")
        self.assertEqual(set(operator), set(b.OPERATOR_FIELDS) | {f"{k}.{f}" for k, fs in b.OPERATOR_OBJECTS.items() for f in fs})
        self.assertEqual(b.load_operator(self.write({"name": "Erika Muster", "city": "", "hosting": {"provider": "Hoster"}})), {"name": "Erika Muster", "hosting.provider": "Hoster"})

    # Value: protects=every malformed operator file stops with an OperatorFileError naming the path and the problem, never a traceback or a page carrying the bad value; fails_when=null/list/number, a non-string or nested non-object, an over-long value, a control character, an address that is no e-mail, a javascript: or http URL, invalid JSON, non-UTF-8 bytes or an unknown field get through; why_new=checklist class 9, eng review A3; seam=load_operator; no_claim=deliverability of the address
    def test_malformed_operator_files_are_refused_naming_the_path(self) -> None:
        cases = [
            ("null", None, "must hold a JSON object"),
            ("list", ["Erika"], "must hold a JSON object"),
            ("number", 7, "must hold a JSON object"),
            ("non-string field", {"name": 42}, "name must be a string"),
            ("hosting not an object", {"hosting": "Hoster"}, "hosting must be an object"),
            ("over-long value", {"street": "x" * (b.OPERATOR_MAX_LENGTH + 1)}, "street is longer than"),
            ("control character", {"name": "Erika\nMuster"}, "name contains a control character"),
            ("bidi control", {"name": "Erika\u202eMuster"}, "name contains a control character"),
            ("bad e-mail", {"email": "kein-at-zeichen"}, "is not an e-mail address"),
            ("e-mail with markup", {"email": "a<b>@example.org"}, "is not an e-mail address"),
            # A mailto: link takes header parameters after "?" and "&": "to?cc=x", "to&bcc=x"; "%" and "=" escape or assign.
            ("e-mail local part with ?", {"email": "impressum?cc=x@example.org"}, "is not an e-mail address"),
            ("e-mail local part with &", {"email": "impressum&bcc=x@example.org"}, "is not an e-mail address"),
            ("e-mail local part with %", {"email": "impressum%0Abcc@example.org"}, "is not an e-mail address"),
            ("e-mail local part with =", {"email": "impressum=x@example.org"}, "is not an e-mail address"),
            ("URL with a space", {"hosting": {"privacy_url": "https://hosting.example.org/daten schutz"}}, "hosting.privacy_url must be an https:// URL"),
            ("URL with a space in the host", {"supervisory_authority": {"url": "https://lfd example.org/"}}, "supervisory_authority.url must be an https:// URL"),
            ("javascript: URL", {"hosting": {"privacy_url": "javascript:alert(1)"}}, "hosting.privacy_url must be an https:// URL"),
            ("http URL", {"supervisory_authority": {"url": "http://lfd.example.org/"}}, "supervisory_authority.url must be an https:// URL"),
            # Split so the pre-push credential scanner does not flag this fake value.
            ("credentials in URL", {"supervisory_authority": {"url": "https://u:p" + "@lfd.example.org/"}}, "must be an https:// URL"),
            ("invalid JSON", b"{nope", "is not valid JSON"),
            # /gstack-ship adversarial review 2026-11-01: ended in a traceback.
            ("integer past the digit limit", b'{"name": 1' + b"0" * 5000 + b"}", "is not valid JSON"),
            ("not UTF-8", b"\xff\xfe{}", "is not UTF-8"),
            ("unknown field", {"phone": "123"}, "unknown field(s) phone"),
            ("unknown nested field", {"hosting": {"ip": "1.2.3.4"}}, "unknown field(s) hosting.ip"),
            # /gstack-review 2026-11-01: these three ended in a traceback.
            ("lone surrogate", b'{"name": "Erika\\ud800"}', "name contains a control character"),
            ("nested too deeply", b"[" * 50_000, "nested too deeply"),
            # The page's link check refuses these too; the operator must hear it here, not in a traceback.
            ("empty credentials in URL", {"supervisory_authority": {"url": "https://@lfd.example.org/"}}, "must be an https:// URL"),
            ("URL with an impossible port", {"hosting": {"privacy_url": "https://h.example.org:99999/ds"}}, "hosting.privacy_url must be an https:// URL"),
            ("URL with a backslash", {"hosting": {"privacy_url": "https://h.example.org\\ds"}}, "hosting.privacy_url must be an https:// URL"),
            ("unparseable URL host", {"hosting": {"privacy_url": "https://[::1"}}, "hosting.privacy_url must be an https:// URL"),
        ]
        for label, content, fragment in cases:
            with self.subTest(label):
                path = self.write(content)
                with self.assertRaises(b.OperatorFileError) as caught:
                    b.load_operator(path)
                self.assertIn(str(path), str(caught.exception))
                self.assertIn(fragment, str(caught.exception))

    # Value: protects=the operator file's e-mail never reaches an error message (a scheduled build prints it into public CI logs once the file comes from a repository secret), and a field written twice is refused naming the field instead of letting the last one win; fails_when=the e-mail value is echoed again, or a duplicate key at the top level or inside hosting/supervisory_authority passes; why_new=TODOS "Impressum/licence branch: deferred /gstack-ship findings" items 7 and 13; seam=load_operator; no_claim=the e-mail regex (a digit-only TLD is accepted and an IDN refused, left as it is)
    def test_the_email_is_not_echoed_and_duplicate_fields_are_refused(self) -> None:
        path = self.write({"email": "geheim-lokal" + "@example.org?x=1"})
        with self.assertRaises(b.OperatorFileError) as caught:
            b.load_operator(path)
        self.assertIn("email is not an e-mail address", str(caught.exception))
        self.assertNotIn("geheim", str(caught.exception))
        self.assertNotIn("example.org", str(caught.exception))
        for label, content, field in (
            ("top level", b'{"email": "a@example.org", "name": "N", "email": "b@example.org"}', "'email'"),
            ("nested", b'{"hosting": {"provider": "A", "provider": "B"}}', "'provider'"),
            ("unknown key twice", b'{"phone": "1", "phone": "2"}', "'phone'"),
        ):
            with self.subTest(label):
                path = self.write(content)
                with self.assertRaises(b.OperatorFileError) as caught:
                    b.load_operator(path)
                self.assertIn(str(path), str(caught.exception))
                self.assertIn(f"the field {field} appears twice", str(caught.exception))

    # Value: protects=a wrong path (a directory, a device, a FIFO, a huge file) ends in a named refusal instead of a hang or an out-of-memory kill, and a file at the size cap still loads; fails_when=load_operator opens before it stats (a FIFO blocks the build) or reads without a bound; why_new=TODOS "Impressum/licence branch: deferred /gstack-ship findings" item 13; seam=load_operator
    def test_only_a_regular_file_within_the_size_cap_is_read(self) -> None:
        def stuck(*_args):
            raise AssertionError("load_operator blocked on a file that is not a regular file")

        fifo = self.tmp / "operator.fifo"
        os.mkfifo(fifo)
        previous = signal.signal(signal.SIGALRM, stuck)
        self.addCleanup(signal.signal, signal.SIGALRM, previous)
        for label, path in (("directory", self.tmp), ("device", Path("/dev/null")), ("fifo", fifo)):
            with self.subTest(label):
                signal.alarm(10)
                try:
                    with self.assertRaises(b.OperatorFileError) as caught:
                        b.load_operator(path)
                finally:
                    signal.alarm(0)
                self.assertIn("is not a regular file", str(caught.exception))
        body = b'{"name": "Erika"}'
        at_cap = self.write(body + b" " * (b.OPERATOR_FILE_MAX_BYTES - len(body)), "at-cap.json")
        self.assertEqual(b.load_operator(at_cap), {"name": "Erika"})
        over = self.write(body + b" " * (b.OPERATOR_FILE_MAX_BYTES - len(body) + 1), "over.json")
        with self.assertRaisesRegex(b.OperatorFileError, "is larger than 64 KiB"):
            b.load_operator(over)

    # Value: protects=--operator-file "" or an empty $OPEN_PARLAMENT_OPERATOR_FILE (an unset CI secret expands to nothing) is an error naming its source, not "not set", while None stays "not set"; fails_when=an empty value builds placeholder legal pages with exit 0, or the flag's empty value falls through to the variable; why_new=TODOS "Impressum/licence branch: deferred /gstack-review findings" item 4 (owner decision); seam=resolve_operator
    def test_an_empty_operator_path_is_an_error_not_unset(self) -> None:
        good = self.write({"name": "Aus der Datei"})
        with mock.patch.dict(os.environ):
            os.environ.pop("OPEN_PARLAMENT_OPERATOR_FILE", None)
            for empty in ("", "  "):
                with self.subTest(flag=empty), self.assertRaisesRegex(b.OperatorFileError, r"--operator-file is set but empty"):
                    b.resolve_operator(_pipeline_args(operator_file=empty))
            os.environ["OPEN_PARLAMENT_OPERATOR_FILE"] = str(good)
            with self.assertRaisesRegex(b.OperatorFileError, r"--operator-file is set but empty"):
                b.resolve_operator(_pipeline_args(operator_file=""))  # an empty flag is not "unset": the variable does not rescue it
            self.assertEqual(b.resolve_operator(_pipeline_args(operator_file=None)), {"name": "Aus der Datei"})
            for empty in ("", "  "):
                os.environ["OPEN_PARLAMENT_OPERATOR_FILE"] = empty
                with self.subTest(env=empty), self.assertRaisesRegex(b.OperatorFileError, r"\$OPEN_PARLAMENT_OPERATOR_FILE is set but empty"):
                    b.resolve_operator(SimpleNamespace())
            os.environ.pop("OPEN_PARLAMENT_OPERATOR_FILE")
            self.assertIsNone(b.resolve_operator(SimpleNamespace()))

    # Value: protects=the operator file is read only by a run that renders pages, so a stale or empty $OPEN_PARLAMENT_OPERATOR_FILE does not block --validate-publication, the listing modes or --fetch-xml, and stops every other run before DIP is asked; fails_when=resolve_operator runs before those modes return again, or an empty variable builds a placeholder site; why_new=TODOS "Impressum/licence branch: deferred /gstack-review findings" item 4; seam=main (argv)
    def test_the_operator_file_blocks_only_the_runs_that_render_pages(self) -> None:
        for value in ("", str(self.tmp / "tippfehler.json")):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"OPEN_PARLAMENT_OPERATOR_FILE": value}):
                site = self.tmp / "site"
                base = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(site)]
                for mode in ("--list-capabilities", "--explain-config"):
                    with mock.patch.object(sys, "argv", [*base, mode]), mock.patch.object(b.dip, "load_local_env"), \
                            mock.patch.object(sys, "stdout", new_callable=io.StringIO), contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(b.main(), 0, mode)
                (site / "data").mkdir(parents=True, exist_ok=True)
                with (
                    mock.patch.object(sys, "argv", [*base, "--fetch-xml"]), mock.patch.object(b.dip, "load_local_env"),
                    mock.patch.object(b, "load_cached_protocols", return_value=[]),
                    mock.patch.object(b, "load_existing_detail_entries", return_value=[]),
                    mock.patch.object(b, "fetch_missing_xml", return_value=(0, 0)),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    self.assertEqual(b.main(), 0)
                for mode in ((), ("--offline",)):
                    with (
                        mock.patch.object(sys, "argv", [*base, *mode]), mock.patch.object(b.dip, "load_local_env"),
                        mock.patch.object(b, "fetch_protocols", side_effect=AssertionError("DIP was asked")),
                        mock.patch.object(b, "render_site") as render, contextlib.redirect_stderr(io.StringIO()) as err,
                    ):
                        self.assertEqual(b.main(), 1)
                    render.assert_not_called()
                    self.assertIn("OPEN_PARLAMENT_OPERATOR_FILE is set but empty" if not value else "tippfehler.json", err.getvalue())

    # Value: protects=with neither --operator-file nor $OPEN_PARLAMENT_OPERATOR_FILE there is no operator data (placeholders), the flag beats the env, and a set path that does not exist stops main() with exit 1 naming the path before any page is written; fails_when=a mistyped path renders an Impressum of placeholders with exit 0, or the env var is ignored; why_new=eng review D3 A; seam=resolve_operator, main; no_claim=what the pages say
    def test_operator_resolution_and_a_missing_path_stops_the_build(self) -> None:
        good = self.write({"name": "Aus der Datei"})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OPEN_PARLAMENT_OPERATOR_FILE", None)
            self.assertIsNone(b.resolve_operator(SimpleNamespace()))
            self.assertIsNone(b.resolve_operator(_pipeline_args(operator_file=None)))
            os.environ["OPEN_PARLAMENT_OPERATOR_FILE"] = str(good)
            self.assertEqual(b.resolve_operator(SimpleNamespace()), {"name": "Aus der Datei"})
            other = self.write({"name": "Vom Flag"}, "flag.json")
            self.assertEqual(b.resolve_operator(_pipeline_args(operator_file=str(other))), {"name": "Vom Flag"})
        missing = self.tmp / "tippfehler.json"
        args = SimpleNamespace(validate_publication=None, operator_file=str(missing), output_dir=self.tmp / "site")
        with mock.patch.object(b, "parse_args", return_value=args), mock.patch.object(b, "render_site") as render, mock.patch.object(b.dip, "load_local_env"), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(b.main(), 1)
        render.assert_not_called()
        self.assertIn(str(missing), err.getvalue())
        self.assertIn("cannot be read", err.getvalue())
        self.assertFalse((self.tmp / "site").exists())


class MainDataOptionRefusalTests(unittest.TestCase):
    """The data options are refused at the head of main(), after the modes that
    render nothing and before any network or store work."""

    ENV_KEYS = (
        "OPEN_PARLAMENT_DATA_BASE_URL", "OPEN_PARLAMENT_DATA_MANIFEST", "OPEN_PARLAMENT_DATA_RELEASES", "OPEN_PARLAMENT_DATA_LICENSE",
        "OPEN_PARLAMENT_DATA_ISSUES_URL", "OPEN_PARLAMENT_OPERATOR_FILE",
    )

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.output_dir = Path(self._tmp.name) / "site"
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for key in self.ENV_KEYS:
            os.environ.pop(key, None)

    def run_main(self, *extra: str, env: dict[str, str] | None = None):
        os.environ.update(env or {})
        argv = ["build", "--api-key", "k", "--no-abgeordnetenwatch", "--output-dir", str(self.output_dir), *extra]
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(b.dip, "load_local_env"),
            mock.patch.object(b, "fetch_protocols", side_effect=AssertionError("DIP was asked")) as fetch,
            mock.patch.object(b, "render_site", return_value=self.output_dir / "index.html"),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            code = b.main()
        return code, stderr.getvalue(), fetch

    # Value: protects=a typo in --data-base-url, --data-issues-url, their environment variables, or a release tag beside $OPEN_PARLAMENT_DATA_MANIFEST ends an online run before the catalog is fetched and before anything is written, in the offline run too; fails_when=the refusal waits for run_data_pipeline (after fetch, persist and the facts engine) or for the export; why_new=TODOS "Impressum/licence branch: deferred /gstack-ship findings" item 8 and "/gstack-review findings" item 9; seam=main (argv), DIP stubbed to fail
    def test_a_bad_data_option_stops_main_before_any_work(self) -> None:
        cases = (
            (("--data-base-url", "javascript:x"), {}, "unsupported scheme"),
            ((), {"OPEN_PARLAMENT_DATA_BASE_URL": "https://h:abc/"}, "not a valid URL"),
            (("--data-issues-url", "ftp://example.org/x"), {}, "--data-issues-url"),
            (("--data-tag", "2026.11.01"), {"OPEN_PARLAMENT_DATA_MANIFEST": "elsewhere/datenstand.json"},
             "$OPEN_PARLAMENT_DATA_MANIFEST skips the export"),
            (("--data-base-url", "https://example.org/data-2026.11.01/"), {}, "a local export"),
            ((), {"OPEN_PARLAMENT_DATA_BASE_URL": "https://example.org/data-2026.11.01/"}, "a local export"),
            (("--data-tag", "2026.11.01", "--data-base-url", "https://example.org/data-2026.11.02/"), {}, "data-2026.11.01/"),
            # The Daten page could not say which release is stable, nor what changed.
            (("--data-tag", "2026.11.01", "--data-base-url", "https://example.org/data-2026.11.01/"), {}, "needs --data-releases"),
            # Every link would carry the second slash.
            (("--data-tag", "2026.11.01", "--data-base-url", "https://example.org/data-2026.11.01//"), {}, "does not end in data-2026.11.01/"),
        )
        for extra, env, fragment in cases:
            for mode in ((), ("--offline",)):
                with self.subTest(extra=extra, env=env, mode=mode):
                    code, stderr, fetch = self.run_main(*extra, *mode, env=env)
                    self.assertEqual(code, 1, stderr)
                    self.assertIn(fragment, stderr)
                    self.assertNotIn("Traceback", stderr)
                    fetch.assert_not_called()
                    self.assertFalse(self.output_dir.exists(), "a refused run writes nothing")
                    for key in env:
                        os.environ.pop(key, None)

    # Value: protects=the modes that render nothing keep working while a data option is wrong, and --fetch-xml, which never exports, is not stopped by it; fails_when=the check runs before --validate-publication, --list-capabilities or --explain-config returns, or before the --fetch-xml branch; why_new=moving the refusal to the head of main must not start failing these; seam=main (argv)
    def test_the_modes_that_export_nothing_ignore_a_bad_data_option(self) -> None:
        bad = ("--data-base-url", "javascript:x")
        for mode in (("--list-capabilities",), ("--explain-config",)):
            with self.subTest(mode=mode):
                code, stderr, _ = self.run_main(*mode, *bad)
                self.assertEqual(code, 0, stderr)
        (self.output_dir / "data").mkdir(parents=True)
        with (
            mock.patch.object(b.publication, "validate_publication_directory") as validate,
            mock.patch.object(sys, "argv", ["build", "--validate-publication", str(self.output_dir), *bad]),
            mock.patch.object(b.dip, "load_local_env"),
            mock.patch.object(sys, "stdout", new_callable=io.StringIO),
        ):
            self.assertEqual(b.main(), 0)
        validate.assert_called_once()
        with (
            mock.patch.object(b, "load_cached_protocols", return_value=[]),
            mock.patch.object(b, "load_existing_detail_entries", return_value=[]),
            mock.patch.object(b, "fetch_missing_xml", return_value=(0, 0)) as fetch_xml,
        ):
            code, stderr, _ = self.run_main("--fetch-xml", *bad)
        self.assertEqual(code, 0, stderr)
        fetch_xml.assert_called_once()


class ResolveCommitTests(unittest.TestCase):
    # Value: protects=the site build cites the revision of its own checkout through build_revision; fails_when=resolve_commit stops delegating or points at another directory; why_new=the git logic moved to scripts/build_revision.py (tested there against real git); seam=none; no_claim=git behaviour
    def test_delegates_to_build_revision_for_this_checkout(self) -> None:
        with mock.patch.object(b.build_revision, "resolve_commit", return_value="0123456789ab") as resolve:
            self.assertEqual(b.resolve_commit(), "0123456789ab")
        resolve.assert_called_once_with(data_manifest.REPO_ROOT)


class LoadRemoteManifestTests(unittest.TestCase):
    def test_returns_the_parsed_json_on_success(self) -> None:
        payload = json.dumps({"generation": "g-abc"}).encode("utf-8")
        response = mock.MagicMock()
        response.read.return_value = payload
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with mock.patch.object(b.urllib.request, "urlopen", return_value=response):
            manifest = b.load_remote_manifest("https://example.org/datenstand.json")
        self.assertEqual(manifest, {"generation": "g-abc"})

    def test_raises_runtime_error_on_network_failure(self) -> None:
        with mock.patch.object(
            b.urllib.request, "urlopen", side_effect=urllib.error.URLError("no route")
        ):
            with self.assertRaises(RuntimeError) as ctx:
                b.load_remote_manifest("https://example.org/datenstand.json")
        self.assertIn("could not fetch", str(ctx.exception))

    def test_raises_runtime_error_on_invalid_json(self) -> None:
        response = mock.MagicMock()
        response.read.return_value = b"{not json"
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with mock.patch.object(b.urllib.request, "urlopen", return_value=response):
            with self.assertRaises(RuntimeError) as ctx:
                b.load_remote_manifest("https://example.org/datenstand.json")
        self.assertIn("did not return valid JSON", str(ctx.exception))

    def test_refuses_a_response_larger_than_the_cap(self) -> None:
        response = mock.MagicMock()
        response.read.return_value = b"x" * (b.MAX_REMOTE_MANIFEST_BYTES + 1)
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with mock.patch.object(b.urllib.request, "urlopen", return_value=response):
            with self.assertRaises(RuntimeError) as ctx:
                b.load_remote_manifest("https://example.org/datenstand.json")
        self.assertIn("exceeds 32 MB", str(ctx.exception))
        response.read.assert_called_once_with(b.MAX_REMOTE_MANIFEST_BYTES + 1)


class ParseArgsValidationTests(unittest.TestCase):
    # Value: protects=R1 (A4) removed --no-persist, since every page renders from a store; fails_when=the flag comes back and a run skips the store the pages read; seam=none
    def test_no_persist_is_no_longer_an_option(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["build", "--no-persist"]),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
        ):
            with self.assertRaises(SystemExit) as ctx:
                b.parse_args()
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("unrecognized arguments: --no-persist", stderr.getvalue())

    # Value: protects=--fetch-xml downloads and exits, so it refuses --offline, --repersist and --backfill-incomplete with a parser error naming it, and alone it parses;
    #   fails_when=parse_args drops one of the three refusals (the run would silently ignore the other flag) or also refuses --fetch-xml alone;
    #   why_new=the fetch-xml tests call main() with --fetch-xml alone; the flag combinations are a separate parse_args branch; seam=none
    def test_fetch_xml_cannot_be_combined_with_offline_repersist_or_backfill_incomplete(self) -> None:
        for other in (["--offline"], ["--offline", "--repersist"], ["--backfill-incomplete"]):
            with self.subTest(other=other):
                with (
                    mock.patch.object(sys, "argv", ["build", "--fetch-xml", *other]),
                    mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
                ):
                    with self.assertRaises(SystemExit) as ctx:
                        b.parse_args()
                self.assertEqual(ctx.exception.code, 2)
                # The usage line lists every option; the error itself names --fetch-xml.
                self.assertIn("error: --fetch-xml downloads the missing XML files and exits", stderr.getvalue())
        with mock.patch.object(sys, "argv", ["build", "--fetch-xml"]):
            self.assertTrue(b.parse_args().fetch_xml)

    def test_offline_with_a_remote_data_manifest_is_rejected(self) -> None:
        with (
            mock.patch.object(
                sys,
                "argv",
                ["build", "--offline", "--data-manifest", "https://example.org/datenstand.json"],
            ),
            mock.patch.object(sys, "stderr", new_callable=io.StringIO) as stderr,
        ):
            with self.assertRaises(SystemExit) as ctx:
                b.parse_args()
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("cannot fetch --data-manifest", stderr.getvalue())

    def test_offline_with_a_local_data_manifest_path_is_accepted(self) -> None:
        with mock.patch.object(sys, "argv", ["build", "--offline", "--data-manifest", "local/datenstand.json"]):
            args = b.parse_args()
        self.assertEqual(args.data_manifest, "local/datenstand.json")

    def test_data_tag_flag_is_parsed(self) -> None:
        with mock.patch.object(sys, "argv", ["build", "--data-tag", "2026.11.01"]):
            self.assertEqual(b.parse_args().data_tag, "2026.11.01")
        with mock.patch.object(sys, "argv", ["build"]):
            self.assertIsNone(b.parse_args().data_tag)
        with mock.patch.object(sys, "argv", ["build", "--data-tag", "local"]):
            self.assertEqual(b.parse_args().data_tag, "local")

    # Value: protects=--data-tag takes only "local" or a release version, so the site and DATA.md never say "Release <typo>"; fails_when=any file-name-safe token passes as a release tag; why_new=/ship red team 2026-10-31: --data-tag draft labelled the export "Release draft"; seam=none; no_claim=export content
    def test_data_tag_must_be_local_or_a_release_version(self) -> None:
        for bad in ("draft", "v1", "2026.13.01", "2026.11.1"):
            with self.subTest(tag=bad), mock.patch.object(sys, "argv", ["build", "--data-tag", bad]), contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit):
                    b.parse_args()
                self.assertIn("--data-tag", err.getvalue())

    # Value: protects=a release --data-tag cannot be combined with --data-manifest, which skips the export; fails_when=the build accepts it and exits 0 with no export carrying the tag; why_new=release item 10c (P1); seam=parse_args; no_claim=the local tag
    def test_a_release_tag_refuses_a_data_manifest(self) -> None:
        argv = ["build", "--data-tag", "2026.11.01", "--data-manifest", "elsewhere/datenstand.json"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit):
                b.parse_args()
            self.assertIn("--data-manifest", err.getvalue())
        with mock.patch.object(sys, "argv", ["build", "--data-tag", "local", "--data-manifest", "elsewhere/datenstand.json"]):
            self.assertEqual(b.parse_args().data_manifest, "elsewhere/datenstand.json")

class RunDataPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.output_dir = self.tmp / "site"
        (self.output_dir / "data").mkdir(parents=True)
        self.database_path = self.output_dir / "data" / "open-parlament.sqlite"
        _daten_fixture.seed_store(self.database_path)
        conn = pulse_store.connect(self.database_path)
        try:
            self.mps, self.lookup = member_rows.collect_abgeordnete(conn)
        finally:
            conn.close()

    def _run(self, **overrides):
        args = _pipeline_args(**overrides)
        return b.run_data_pipeline(
            args=args,
            output_dir=self.output_dir,
            database_path=self.database_path,
            entries=[],
            protocols=[],
            abg_mps=self.mps,
            mp_lookup=self.lookup,
            catalog=None,
        )

    def test_exports_when_the_store_exists(self) -> None:
        manifest, data_export_error, bill_slugs, data_base_url = self._run()
        self.assertIsNotNone(manifest)
        self.assertIsNone(data_export_error)
        self.assertEqual(bill_slugs, {"bill-vg-1"})  # the law of the seeded store, which gets a page
        self.assertIsNone(data_base_url)
        self.assertTrue((self.output_dir / "data" / "exports" / "datenstand.json").exists())

    def test_the_facts_engine_runs_before_the_export(self) -> None:
        # D1A/D3A: the engine sits between the finalised store and the export,
        # so the three tables are part of what the export copies and hashes.
        self._run()
        conn = pulse_store.connect(self.database_path)
        try:
            self.assertTrue(facts.tables_exist(conn))
            self.assertEqual(
                [metric["id"] for metric in facts.load_metrics(conn)],
                [metric["id"] for metric in facts.ALL_REGISTRY],
            )
            self.assertTrue(facts.load_facts(conn))
        finally:
            conn.close()

    def test_skips_export_when_the_database_is_missing(self) -> None:
        missing_db = self.output_dir / "data" / "does-not-exist.sqlite"
        cases = {
            "missing_database": dict(args=_pipeline_args(), database_path=missing_db),
        }
        for label, kwargs in cases.items():
            with self.subTest(case=label):
                with mock.patch.object(data_export, "export_distribution_data") as export_mock:
                    manifest, data_export_error, _bill_slugs, _base = b.run_data_pipeline(
                        args=kwargs["args"],
                        output_dir=self.output_dir,
                        database_path=kwargs["database_path"],
                        entries=[],
                        protocols=[],
                        abg_mps=self.mps,
                        mp_lookup=self.lookup,
                        catalog=None,
                    )
                export_mock.assert_not_called()
                self.assertIsNone(manifest)
                self.assertIsNone(data_export_error)

    def _override_manifest(self, **changes) -> Path:
        # A real manifest (exported once into a scratch dir) with a distinct
        # tag so the override is recognisable; shape-valid by construction.
        scratch = self.tmp / "scratch-exports"
        with mock.patch.object(b.build_revision, "authored_inputs_problem", return_value=None):
            exported = data_export.export_distribution_data(
                self.database_path, scratch, tag="override", commit="0123456789ab"
            )
        exported.update(changes)
        override_path = self.tmp / "override-manifest.json"
        override_path.write_text(json.dumps(exported), encoding="utf-8")
        return override_path

    def test_local_data_manifest_overrides_and_skips_the_export(self) -> None:
        override_path = self._override_manifest()
        with mock.patch.object(data_export, "export_distribution_data") as export_mock:
            manifest, _data_export_error, _bill_slugs, _base = self._run(data_manifest=str(override_path))
        export_mock.assert_not_called()
        self.assertEqual(manifest["tag"], "override")

    # Value: protects=--data-tag reaches the export as its tag and --data-tag-less builds stay local; fails_when=the tag is dropped, or a release tag is exported with a revision other than resolve_commit's; why_new=no production caller passed a tag before the release script; seam=none; no_claim=export content
    def test_data_tag_becomes_the_export_tag_and_defaults_to_local(self) -> None:
        for given, expected in ((None, "local"), ("2026.11.01", "2026.11.01")):
            with self.subTest(tag=given), mock.patch.object(data_export, "export_distribution_data", side_effect=RuntimeError("stop")) as export_mock, mock.patch.object(b, "resolve_commit", return_value="0123456789ab"):
                if given is None:
                    self._run(data_tag=given)
                else:
                    with self.assertRaises(RuntimeError):
                        self._run(data_tag=given, start_commit="0123456789ab")
            self.assertEqual(export_mock.call_args.kwargs["tag"], expected)
            self.assertEqual(export_mock.call_args.kwargs["commit"], "0123456789ab")

    # Value: protects=a release --data-tag that exports nothing (store missing, old SQLite, a $OPEN_PARLAMENT_DATA_MANIFEST override) stops the build instead of exiting 0 beside an older release-tagged export; fails_when=any of the three is reported as a warning and the build succeeds; why_new=release item 10c (P1), reachable once --publish opens; seam=run_data_pipeline; no_claim=the local tag (unchanged: a warning)
    def test_a_release_tag_that_exports_nothing_stops_the_build(self) -> None:
        missing_db = self.output_dir / "data" / "does-not-exist.sqlite"
        # A $OPEN_PARLAMENT_DATA_MANIFEST left in the developer's shell would turn these into the third case.
        with mock.patch.dict(os.environ):
            os.environ.pop("OPEN_PARLAMENT_DATA_MANIFEST", None)
            with self.assertRaisesRegex(RuntimeError, "release 2026.11.01 was not exported: there is no store"):
                b.run_data_pipeline(
                    args=_pipeline_args(data_tag="2026.11.01"), output_dir=self.output_dir, database_path=missing_db,
                    entries=[], protocols=[], abg_mps=self.mps, mp_lookup=self.lookup, catalog=None,
                )
            with mock.patch.object(data_export, "export_distribution_data", side_effect=RuntimeError("SQLite too old")), \
                    mock.patch.object(b, "resolve_commit", return_value="0123456789ab"):
                with self.assertRaisesRegex(RuntimeError, "release 2026.11.01 was not exported: SQLite too old"):
                    self._run(data_tag="2026.11.01", start_commit="0123456789ab")
        override_path = self._override_manifest()
        # Value: protects=a release tag beside a manifest override is refused before the facts engine writes its tables into the store; fails_when=the refusal moves back after run_facts_engine, which would pass every other assertion here; why_new=the store exists in this class, so only a call check on the engine tells the two orders apart; seam=none; no_claim=what the engine writes
        with mock.patch.dict(os.environ, {"OPEN_PARLAMENT_DATA_MANIFEST": str(override_path)}), \
                mock.patch.object(data_export, "export_distribution_data") as export_mock, \
                mock.patch.object(b, "run_facts_engine") as engine_mock:
            with self.assertRaisesRegex(RuntimeError, "OPEN_PARLAMENT_DATA_MANIFEST"):
                self._run(data_tag="2026.11.01")
        export_mock.assert_not_called()
        engine_mock.assert_not_called()

    def test_force_export_still_exports_under_a_data_manifest_override(self) -> None:
        override_path = self._override_manifest()
        manifest, _data_export_error, _bill_slugs, _base = self._run(
            data_manifest=str(override_path), force_export=True
        )
        self.assertEqual(manifest["tag"], "override")
        self.assertTrue((self.output_dir / "data" / "exports" / "datenstand.json").exists())

    def test_wrong_shaped_data_manifest_fails_with_a_named_error(self) -> None:
        cases = {
            "empty object": {},
            "files empty": {"files": []},
            # The release address is compared with the tag, so a manifest without one must not get that far.
            "no tag": {"tag": None},
            "path in file name": {"files": [{"name": "../x.gz", "bytes": 1, "unpacked_bytes": 1, "sha256": "a"}]},
            "bad generation": {"generation": "../../etc"},
            # re.match's $ also matches before a final newline, which would split the page's curl line.
            "generation with trailing newline": {"generation": "g-0123456789ab\n"},
            "not an object": [],
        }
        for label, payload in cases.items():
            with self.subTest(case=label):
                if isinstance(payload, dict) and label != "empty object":
                    full = json.loads(self._override_manifest().read_text(encoding="utf-8"))
                    full.update(payload)
                    payload = full
                override_path = self.tmp / f"bad-{label.replace(' ', '-')}.json"
                override_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(RuntimeError) as ctx:
                    self._run(data_manifest=str(override_path))
                self.assertIn("--data-manifest", str(ctx.exception))
                self.assertIn(str(override_path), str(ctx.exception))

    # Value: protects=an override manifest can only show this build's recipes, with this build's SQL, next to its rows; fails_when=validate_manifest accepts an unknown recipe id, altered SQL (e.g. a sqlite3 dot-command the copy button would paste), a missing recipe or a reordered list, or a recipe without empty_reason; why_new=TODOS "Validate remote-manifest recipes before showing their SQL"; seam=none
    def test_an_override_with_other_recipes_fails_naming_the_recipe(self) -> None:
        full = json.loads(self._override_manifest().read_text(encoding="utf-8"))
        recipes = full["recipes"]
        cases = {
            "unknown id": ([{**recipes[0], "id": "r9-erfunden"}, *recipes[1:]], "'r9-erfunden' is not a recipe of this build"),
            "altered sql": (
                [{**recipes[0], "sql": recipes[0]["sql"] + "\n.shell rm -rf ~"}, *recipes[1:]],
                f"({recipes[0]['id']}) SQL differs from this build's",
            ),
            "missing recipe": (recipes[1:], "differ from this build's"),
            "swapped order": ([recipes[1], recipes[0], *recipes[2:]], "differ from this build's"),
            "empty_reason not text": ([{**recipes[0], "empty_reason": 5}, *recipes[1:]], "empty_reason"),
            "row not an object": ([{**recipes[0], "rows": [[1, 2]]}, *recipes[1:]], "a list of objects"),
        }
        for label, (changed, message) in cases.items():
            with self.subTest(case=label):
                override_path = self.tmp / f"recipes-{label.replace(' ', '-')}.json"
                override_path.write_text(json.dumps({**full, "recipes": changed}), encoding="utf-8")
                with self.assertRaises(RuntimeError) as ctx:
                    self._run(data_manifest=str(override_path))
                self.assertIn("is not a usable Daten manifest", str(ctx.exception))
                self.assertIn(message, str(ctx.exception))
        retitled = self.tmp / "recipes-retitled.json"
        retitled.write_text(json.dumps({**full, "recipes": [{**recipes[0], "title": "Anders"}, *recipes[1:]]}), encoding="utf-8")
        manifest, *_ = self._run(data_manifest=str(retitled))
        self.assertEqual(manifest["recipes"][0]["title"], "Anders")

    def test_changing_the_issues_url_reexports(self) -> None:
        first, *_ = self._run(data_issues_url="https://example.org/a")
        reused, *_ = self._run(data_issues_url="https://example.org/a")
        self.assertEqual(first["generation"], reused["generation"])
        changed, *_ = self._run(data_issues_url="https://example.org/b")
        self.assertNotEqual(first["generation"], changed["generation"])
        self.assertEqual(changed["issues_url"], "https://example.org/b")

    # Value: protects=the download links name the files of the release the page describes; fails_when=a local export, whose file names no release has, or another release's manifest is rendered with a release's address; why_new=every link would be dead on GitHub, where the upload script cannot look; seam=run_data_pipeline; no_claim=that the release is online
    def test_the_release_address_must_fit_the_manifest(self) -> None:
        base = "https://github.com/LucaAlv/open-parlament/releases/download/data-2026.11.01"
        for tag, refusal in (("local", "a local export"), ("2026.11.02", "data-2026.11.02/"), ("2026.11.01", None)):
            manifest = str(self._override_manifest(tag=tag))
            with self.subTest(tag=tag):
                if refusal:
                    with self.assertRaisesRegex(ValueError, re.escape(refusal)):
                        self._run(data_manifest=manifest, data_base_url=base)
                else:
                    *_, resolved = self._run(data_manifest=manifest, data_base_url=base)
                    self.assertEqual(resolved, base + "/")

    # Value: protects=the releases reach the Daten page from the folder the build was given, and a local export never asks for one; fails_when=the option or its variable is not read, or a build without an address needs the folder; why_new=--data-releases is new; seam=read_data_releases
    def test_the_releases_come_from_the_folder_of_the_option(self) -> None:
        folder = self.tmp / "published" / "data-2026.11.01"
        folder.mkdir(parents=True)
        (folder / "changes.json").write_text(json.dumps(
            {"version": "2026.11.01", "released": "2026-11-01", "previous_version": None, "summary": "Erste Veröffentlichung.", "corrections": []}), encoding="utf-8")
        manifest, base = {"tag": "2026.11.01"}, "https://example.org/data-2026.11.01/"
        with mock.patch.object(b.published_releases, "stable_tags", return_value=[]):
            (item,) = b.read_data_releases(_pipeline_args(data_releases=str(folder.parent)), manifest, base)
            self.assertEqual((item.version, item.base_url, item.reviewed), ("2026.11.01", base, None))
            with mock.patch.dict(os.environ, {"OPEN_PARLAMENT_DATA_RELEASES": str(folder.parent)}):
                self.assertEqual(len(b.read_data_releases(_pipeline_args(), manifest, base)), 1)
        self.assertEqual(b.read_data_releases(_pipeline_args(), manifest, None), ())
        self.assertEqual(b.read_data_releases(_pipeline_args(), None, base), ())

    def test_a_releases_folder_that_does_not_exist_is_refused_before_the_build(self) -> None:
        options = {"data_base_url": "https://example.org/data-2026.11.01/", "data_manifest": "x.json"}
        with self.assertRaisesRegex(ValueError, "--data-releases .*typo is no folder"):
            b.validate_data_export_options(_pipeline_args(data_releases=str(self.tmp / "typo"), **options))
        b.validate_data_export_options(_pipeline_args(data_releases=str(self.tmp), **options))

    def test_remote_data_manifest_delegates_to_load_remote_manifest(self) -> None:
        remote = json.loads(self._override_manifest(tag="remote").read_text(encoding="utf-8"))
        with mock.patch.object(b, "load_remote_manifest", return_value=remote) as remote_mock:
            manifest, _data_export_error, _bill_slugs, _base = self._run(
                data_manifest="https://example.org/datenstand.json"
            )
        remote_mock.assert_called_once_with("https://example.org/datenstand.json")
        self.assertEqual(manifest["tag"], "remote")

    def test_remote_manifest_is_shape_validated_too(self) -> None:
        with mock.patch.object(b, "load_remote_manifest", return_value={"generation": "g-remote"}):
            with self.assertRaises(RuntimeError) as ctx:
                self._run(data_manifest="https://example.org/datenstand.json")
        self.assertIn("https://example.org/datenstand.json", str(ctx.exception))

    def test_a_failed_export_is_caught_and_surfaced_as_data_export_error(self) -> None:
        with mock.patch.object(sqlite3, "sqlite_version_info", (3, 34, 0)):
            manifest, data_export_error, _bill_slugs, _base = self._run()
        self.assertIsNone(manifest)
        self.assertIsNotNone(data_export_error)
        self.assertIn("SQLite 3.35", data_export_error)


class DatenLabelRenameAcrossPagesTests(unittest.TestCase):
    """Every page-specific link (not just the shared nav) must say "Daten"."""

    def test_overview_and_sources_pages_use_the_new_label(self) -> None:
        cases = (
            (overview, dict(sittings=[])),
            (quellen.page, dict(database_page_href="database.html")),
        )
        for renderer, kwargs in cases:
            with self.subTest(renderer=renderer.__name__):
                markup = renderer(**kwargs)
                self.assertIn(">Daten<", markup)
                self.assertNotIn("Datenbank", markup)


class RenderLandingPageDatenCardTests(unittest.TestCase):
    def test_daten_card_present_with_meta_or_absent_by_database_page_href(self) -> None:
        with_page = landing(
            [],
            recipe_count=data_recipes.recipe_count_word(),
            database_page_href="database.html",
            data_stand="Stand 15.09.2026, 12:00 MESZ · 42 Protokolle",
        )
        self.assertIn(">Daten<", with_page)
        self.assertIn("Stand 15.09.2026, 12:00 MESZ · 42 Protokolle", with_page)
        self.assertNotIn("Datenbank erkunden", with_page)
        self.assertRegex(with_page, r'<li><h3><a href="database.html">Daten</a></h3>')
        # Value: protects=the landing card counts the recipes the Daten page runs ("sechs geprüfte SQL-Abfragen" for six); fails_when=the card's count word is hard-coded again and stays "fünf" after a recipe is added; why_new=the Daten page test counts its own eyebrow, nothing read the landing card's number; seam=none; no_claim=German wording beyond the count word
        word = {7: "sieben", 8: "acht", 9: "neun", 10: "zehn", 11: "elf", 12: "zwölf", 13: "dreizehn", 14: "vierzehn", 15: "fünfzehn", 16: "sechzehn", 17: "siebzehn", 18: "achtzehn", 19: "neunzehn"}[len(data_recipes.RECIPES)]
        self.assertIn(f"{word} geprüfte SQL-Abfragen", with_page)

        # The global header nav always links to database.html regardless (a
        # separate, always-on NAV_ITEMS entry), and a second, unrelated
        # source row also links to its destination, so identify the optional
        # data row by its unique description text.
        without_page = landing([], database_page_href=None, data_stand=None)
        self.assertNotIn("geprüfte SQL-Abfragen", without_page)


class RenderSiteUnavailablePageWiringTests(unittest.TestCase):
    def test_render_site_writes_the_unavailable_page_and_says_the_export_failed_when_manifest_is_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            (output_dir / "data").mkdir()
            b.render_site(
                output_dir=output_dir,
                database_path=output_dir / "data" / "open-parlament.sqlite",
                protocols=[],
                entries=[],
                abg_mps=[],
                mp_lookup={},
                manifest=None,
                data_export_error="data export needs SQLite 3.35+ (found 3.30.0)",
            )
            content = (output_dir / "database.html").read_text(encoding="utf-8")
        self.assertIn("Der Datenexport dieses Builds ist fehlgeschlagen", content)
        self.assertNotIn("SQLite 3.35", content)
        self.assertIn("Datenexport fehlgeschlagen", content)

    # Value: protects=the query tables on the Daten page link a Sitzung because the store holds its Dossier; fails_when=the links wait for cached reports, which a site built from a release does not have; why_new=the numbers came from the reports; seam=render_site
    def test_the_daten_page_links_the_sittings_of_the_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            output_dir = Path(tmp) / "site"
            database_path = output_dir / "data" / "open-parlament.sqlite"
            database_path.parent.mkdir(parents=True)
            _daten_fixture.seed_store(database_path)
            manifest = data_export.export_distribution_data(database_path, output_dir / "data" / "exports")
            b.render_site(output_dir=output_dir, database_path=database_path, protocols=[], entries=[], abg_mps=[],
                          mp_lookup={}, manifest=manifest)
            content = (output_dir / "database.html").read_text(encoding="utf-8")
        self.assertIn('href="protocols/plenarprotokoll-20-100.html"', content)


if __name__ == "__main__":
    unittest.main()
