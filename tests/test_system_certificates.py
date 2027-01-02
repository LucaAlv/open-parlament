from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import build_site
import prefetch_dip_bulk
import system_certificates

ROOTS = "-----BEGIN CERTIFICATE-----roots"


class CommandTests(unittest.TestCase):
    """The commands that ask the Bundestag, called directly on a Mac."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name) / "site"
        self.seen: list[str | None] = []
        self.enterContext(mock.patch.dict(os.environ, {"DIP_API_KEY": "test"}))
        os.environ.pop("SSL_CERT_FILE", None)
        self.enterContext(mock.patch.object(build_site.dip, "load_local_env"))

    def ask(self, *_args, **_kwargs):
        given = os.environ.get("SSL_CERT_FILE")
        self.seen.append(Path(given).read_text(encoding="utf-8").strip() if given else given)
        raise build_site.dip.DipError("503")

    def run_commands(self, answer: tuple[int, str] = (0, ROOTS), *, between: Callable[[], object] = lambda: None) -> str:
        err = io.StringIO()
        online = ["build_site.py", "--output-dir", str(self.site)]
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(system_certificates, "_system", return_value=answer), \
                mock.patch.object(build_site.dip.ApiClient, "get_json", self.ask), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(sys, "argv", online):
                self.assertEqual(build_site.main(), 1)
            between()
            self.assertEqual(prefetch_dip_bulk.main(["--output-dir", str(self.site), "--wahlperiode", "21", "--persons"]), 1)
        return err.getvalue()

    # Value: protects=an online build and a prefetch called directly reach DIP from uv's Python on a Mac; fails_when=they ask with Python's own list and end in CERTIFICATE_VERIFY_FAILED, as the build did on 2027-01-01, or leave a name of a deleted file behind; why_new=only update_store.py handed the roots on; seam=both mains with ApiClient.get_json replaced
    def test_direct_calls_ask_with_the_certificates_of_the_mac(self) -> None:
        self.run_commands()
        self.assertEqual(self.seen, [ROOTS, ROOTS])
        self.assertNotIn("SSL_CERT_FILE", os.environ)

    # Value: protects=a list the operator named stays; fails_when=the system's roots replace it; why_new=update_store.py hands its own file to the build; seam=both mains
    def test_a_given_list_stays(self) -> None:
        given = self.site.parent / "given.pem"
        given.write_text("given", encoding="utf-8")
        os.environ["SSL_CERT_FILE"] = str(given)
        self.run_commands()
        self.assertEqual((self.seen, os.environ["SSL_CERT_FILE"]), (["given", "given"], str(given)))

    # Value: protects=a list named in .env.local is used as an exported one is; fails_when=the system's roots are set before the file is read, which overrides nothing; why_new=the prefetch read the file second (review of 2027-01-02); seam=both mains, load_local_env faked
    def test_a_list_named_in_the_env_file_stays(self) -> None:
        given = self.site.parent / "given.pem"
        given.write_text("given", encoding="utf-8")
        build_site.dip.load_local_env.side_effect = lambda *_args: os.environ.setdefault("SSL_CERT_FILE", str(given))
        self.run_commands(between=lambda: os.environ.pop("SSL_CERT_FILE"))
        self.assertEqual(self.seen, ["given", "given"])

    # Value: protects=a Python with a working list of its own still asks when the keychain cannot be read, and the run says so; fails_when=the command stops, or is silent; why_new=new dependency on the keychain; seam=both mains
    def test_an_unreadable_keychain_is_a_warning(self) -> None:
        err = self.run_commands((1, "no keychain"))
        self.assertEqual(self.seen, [None, None])
        self.assertIn("warning: could not read the system's root certificates: no keychain", err)


if __name__ == "__main__":
    unittest.main()
