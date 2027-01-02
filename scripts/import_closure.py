"""Which files of a source tree a module's code comes from: the module and
every module of the tree it imports, directly or not, read from the import
statements. A cache hashes them, so an edit to code its content is made by
moves the key. Imports made at run time by name (``importlib``) are not seen."""
from __future__ import annotations

import ast
import hashlib
from collections.abc import Iterator, Mapping
from pathlib import Path


def read_sources(root: Path) -> dict[str, bytes]:
    """The bytes of every Python file below ``root``, by its path there. An
    editor's lock file, a link to nowhere, is none."""
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*.py") if path.is_file()}


def _files(name: str, sources: Mapping[str, bytes]) -> Iterator[str]:
    """The files that run when the dotted ``name`` is imported: each package on
    the way and the module. A name that is no module (``from x import y``) ends it."""
    parts = name.split(".")
    for end in range(1, len(parts) + 1):
        path = "/".join(parts[:end])
        yield from (file for file in (f"{path}.py", f"{path}/__init__.py") if file in sources)


def _imported(file: str, source: bytes) -> Iterator[str]:
    package = file.split("/")[:-1]
    for node in ast.walk(ast.parse(source, filename=file)):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            base = [*base, *([node.module] if node.module else [])]
            yield from (".".join([*base, alias.name]) for alias in node.names)


def closure(module: str, sources: Mapping[str, bytes]) -> list[str]:
    """The files of ``sources`` that ``module`` runs, itself included, sorted."""
    waiting = list(_files(module, sources))
    if not waiting:
        raise ValueError(f"no module {module} in the sources")
    found: set[str] = set()
    while waiting:
        file = waiting.pop()
        if file not in found:
            found.add(file)
            waiting += [imported for name in _imported(file, sources[file]) for imported in _files(name, sources)]
    return sorted(found)


def digest(module: str, sources: Mapping[str, bytes]) -> str:
    """One SHA-256 over the names and bytes of ``closure``."""
    files = {file: hashlib.sha256(sources[file]).hexdigest() for file in closure(module, sources)}
    return hashlib.sha256("\n".join(f"{file} {sha256}" for file, sha256 in files.items()).encode("utf-8")).hexdigest()
