"""The root certificates of macOS for a Python that lacks them.

uv's Python reads /etc/ssl/cert.pem, which lacks the root of bundestag.de's chain
(docs/plans/coverage-gate-w1-w2.md), so each request ends in CERTIFICATE_VERIFY_FAILED.
Checks stay on: the system's own roots are used in its place.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

KEYCHAIN = "/System/Library/Keychains/SystemRootCertificates.keychain"


class CertificateError(RuntimeError):
    """The system did not give its root certificates."""


def _system(*command: str) -> tuple[int, str]:
    result = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return result.returncode, (result.stdout or result.stderr).strip()


def use(directory: Path, system: Callable[..., tuple[int, str]] | None = None) -> None:
    """On macOS, write the system's roots to a file in ``directory`` and name it in
    SSL_CERT_FILE, for this process and the ones it starts. One given already stays."""
    if sys.platform != "darwin" or os.environ.get("SSL_CERT_FILE"):
        return
    code, roots = (system or _system)("security", "find-certificate", "-a", "-p", KEYCHAIN)
    if code or "BEGIN CERTIFICATE" not in roots:
        raise CertificateError(f"could not read the system's root certificates: {roots[:200]}")
    path = directory / "system-roots.pem"
    path.write_text(roots + "\n", encoding="utf-8")
    os.environ["SSL_CERT_FILE"] = str(path)


@contextmanager
def for_command() -> Iterator[None]:
    """``use`` for the time of one command, and the environment as it was after it. Without
    the system's roots it warns and goes on: Python's own may do."""
    given = os.environ.get("SSL_CERT_FILE")
    with tempfile.TemporaryDirectory() as directory:
        try:
            use(Path(directory))
        except (CertificateError, OSError) as exc:
            print(f"warning: {exc}", file=sys.stderr)
        try:
            yield
        finally:
            if given is None:
                os.environ.pop("SSL_CERT_FILE", None)
            else:
                os.environ["SSL_CERT_FILE"] = given
