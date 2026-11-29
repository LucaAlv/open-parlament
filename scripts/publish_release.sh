#!/usr/bin/env bash
# Thin wrapper: the release logic and its tests live in publish_release.py.
# Dry run by default; --publish refuses an export without a licence string (ADR 0003).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON:-python3}" "$HERE/publish_release.py" "$@"
