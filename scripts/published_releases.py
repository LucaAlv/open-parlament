"""The data releases published so far, for the Daten page.

A build knows one release, the one its pages describe. The list of changes needs
the others, and the stable one, which a person reviewed, can be older. The build
asks no network for them: it reads a folder (``--data-releases``) with one
``data-<version>/`` per release, filled with ``gh release download`` (README,
section 7). Every release names the one before it in ``changes.json``, so a
missing one is found here and named.

A release is stable once ``docs/release-reviews/<version>.md`` says so and the
tag ``stable-<version>`` exists; the tag can come weeks after the verdict
(``docs/release-review.md``).
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, NamedTuple

import build_revision
import data_manifest
import release_changes
import release_version

STABLE_PREFIX = "stable-"
REVIEWS = data_manifest.REPO_ROOT / "docs" / "release-reviews"

_GITHUB = re.compile(r"(https://github\.com/([^/]+/[^/]+)/releases/)download/([^/]+)/")


class PublishedRelease(NamedTuple):
    version: str
    #: The folder its files are downloaded from, ending in "/".
    base_url: str
    #: Its changes.json.
    changes: Mapping[str, Any]
    #: Its datenstand.json. Only the newest release and the newest stable one need it.
    manifest: Mapping[str, Any] | None
    #: The day of the review that made it stable (ISO), or None.
    reviewed: str | None

    @property
    def page(self) -> str:
        return page_address(self.base_url)


def page_address(base_url: str) -> str:
    """Where a reader finds the release ``base_url`` holds the files of: its page
    on GitHub, elsewhere the folder itself."""
    match = _GITHUB.fullmatch(base_url)
    return base_url if match is None else f"{match[1]}tag/{match[3]}"


def stable_tags(root: Path = data_manifest.REPO_ROOT) -> list[str]:
    """The ``stable-*`` tags of this checkout."""
    try:
        result = subprocess.run(["git", "tag", "--list", f"{STABLE_PREFIX}*"], cwd=root, env=build_revision.clean_env(),
                                capture_output=True, text=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"cannot read the {STABLE_PREFIX}* tags, which say which release is stable: {exc}") from exc
    return result.stdout.split()


def read(
    folder: Path, *, manifest: Mapping[str, Any], base_url: str, reviews: Path = REVIEWS, stable_tags: Iterable[str],
) -> tuple[PublishedRelease, ...]:
    """Every release, newest first. ``manifest`` and ``base_url`` belong to the
    newest, which the site describes. Raises RuntimeError for a folder that is
    not complete or a file that is not usable."""
    newest, tags = manifest["tag"], set(stable_tags)
    if not folder.is_dir():
        raise RuntimeError(f"--data-releases {folder} is no folder")
    later = [name for name in _versions(folder) if release_version.version_key(name) > release_version.version_key(newest)]
    if later:
        raise RuntimeError(f"--data-releases {folder}: release {later[-1]} is newer than {newest}, which this build describes")
    releases: list[PublishedRelease] = []
    version: str | None = newest
    while version is not None:
        address = f"{base_url.removesuffix(f'{release_version.tag_for(newest)}/')}{release_version.tag_for(version)}/"
        changes = _load(folder, version, "changes.json", address, _changes_problem)
        reviewed = None
        if f"{STABLE_PREFIX}{version}" in tags:
            tags.discard(f"{STABLE_PREFIX}{version}")
            reviewed = _review_day(reviews, version)
        own = manifest if version == newest else None
        if own is None and reviewed and not any(item.reviewed for item in releases):
            own = _load(folder, version, "datenstand.json", address, _manifest_problem)
        releases.append(PublishedRelease(version, address, changes, own, reviewed))
        version = changes["previous_version"]
    missed = set(_versions(folder)) - {item.version for item in releases}
    if missed:
        lost = release_version.tag_for(max(missed, key=release_version.version_key))
        raise RuntimeError(f"--data-releases {folder}: {lost} is not reached from {release_version.tag_for(newest)}; the previous_version of a later changes.json is wrong")
    if tags:
        raise RuntimeError(f"tag {sorted(tags)[0]} marks a release as stable that --data-releases {folder} does not know")
    return tuple(releases)


def _versions(folder: Path) -> list[str]:
    found = (release_version.version_of(path.name) for path in folder.iterdir())
    return sorted((version for version in found if version), key=release_version.version_key)


def _load(folder: Path, version: str, name: str, address: str, problem_of: Any) -> dict[str, Any]:
    tag = release_version.tag_for(version)
    path = folder / tag / name
    if not path.is_file():
        match = _GITHUB.fullmatch(address)
        fetch = f"gh release download {tag} --repo {match[2] if match else 'OWNER/REPOSITORY'} --pattern {name} --dir {folder / tag}"
        raise RuntimeError(f"--data-releases {folder} lacks the {name} of {tag}; fetch it with: {fetch}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"{path} cannot be read: {exc}") from exc
    problem = problem_of(value, version) if isinstance(value, dict) else "it is not a JSON object"
    if problem:
        raise RuntimeError(f"{path} is not usable: {problem}")
    return value


def _is_day(value: object) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _changes_problem(changes: dict[str, Any], version: str) -> str | None:
    """A release keeps the format it was published in, so only what the page
    prints is checked."""
    previous, corrections = changes.get("previous_version", ""), changes.get("corrections")
    if changes.get("version") != version:
        return f"it belongs to release {changes.get('version')!r}"
    if not _is_day(changes.get("released")) or not _is_text(changes.get("summary")):
        return "it needs released (an ISO date) and summary"
    if previous is not None and not (release_version.is_version(previous) and release_version.version_key(previous) < release_version.version_key(version)):
        return f"previous_version {previous!r} is no earlier release"
    if not isinstance(corrections, list) or not all(
            isinstance(entry, dict) and all(_is_text(entry.get(key)) for key in ("table", "key", "column", "reason"))
            and all(key in entry and isinstance(entry[key], release_changes.SCALAR) for key in ("old", "new")) for entry in corrections):
        return "corrections must be a list of objects with table, key, column, old, new and reason"
    return None


def _manifest_problem(manifest: dict[str, Any], version: str) -> str | None:
    """What the page reads of an older stable release: its files and its citation."""
    files, coverage = manifest.get("files"), manifest.get("coverage")
    if manifest.get("tag") != version:
        return f"it belongs to release {manifest.get('tag')!r}"
    if not _is_text(manifest.get("generation")) or not _is_text(manifest.get("commit")):
        return "it needs generation and commit"
    if not isinstance(coverage, dict) or not isinstance(coverage.get("wahlperioden"), list) or not all(
            isinstance(row, dict) and "date_to" in row for row in coverage["wahlperioden"]):
        return "coverage.wahlperioden must be a list of objects with date_to"
    if not isinstance(files, list) or not all(
            isinstance(entry, dict) and isinstance(entry.get("name"), str) and data_manifest.EXPORT_FILE_NAME_RE.fullmatch(entry["name"])
            and _is_text(entry.get("kind")) and type(entry.get("bytes")) is int and re.fullmatch("[0-9a-f]{64}", str(entry.get("sha256"))) for entry in files):
        return "files must be a list of objects with name, kind, bytes and sha256"
    if [entry["kind"] for entry in files].count("sqlite") != 1:
        return "files must name one SQLite file"
    return None


def _review_day(reviews: Path, version: str) -> str:
    """The day of the record that says "stable". The tag promises one."""
    shown, path = f"docs/release-reviews/{version}.md", reviews / f"{version}.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    fields = dict(re.findall(r"^- \*\*(Date|Verdict):\*\*[ \t]*(.*?)[ \t]*$", text, re.M))
    if fields.get("Verdict") != "stable":
        raise RuntimeError(f"tag {STABLE_PREFIX}{version} exists, but {shown} has no line \"- **Verdict:** stable\"")
    if not _is_day(fields.get("Date")):
        raise RuntimeError(f"{shown} needs the day of the review as \"- **Date:** YYYY-MM-DD\"")
    return fields["Date"]
