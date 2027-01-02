"""Guards for repository files that keep operator data and shipped bytes right."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

import _support  # noqa: F401
import build_site as b
import data_manifest

ROOT = Path(__file__).resolve().parent.parent


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


class RepoHygieneTests(unittest.TestCase):
    # Value: protects=the authored codebook inputs are checked out with LF on every machine, so the exported LICENSE-DATA.md (LF-normalised) is byte-identical to the file the release commit holds; fails_when=a codebook input loses its eol=lf attribute in .gitattributes; why_new=a CRLF checkout made the shipped LICENSE-DATA.md differ from "the one that commit holds" (TODOS "Impressum/licence branch: deferred /gstack-review findings" item 10); seam=git check-attr
    def test_codebook_inputs_are_checked_out_with_lf(self) -> None:
        for path in data_manifest.CODEBOOK_INPUT_FILES.values():
            with self.subTest(path=path):
                result = _git("check-attr", "eol", "--", path)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertTrue(result.stdout.strip().endswith(": eol: lf"), result.stdout)

    # Value: protects=the shared stylesheet, script and font files hold the same bytes in every checkout, so the hash in an asset's name and the pinned font hashes do not depend on the machine; fails_when=a file under scripts/render/assets loses its attribute in .gitattributes, or a file of a new kind arrives there without one; why_new=the asset names carry a hash of the bytes; seam=git check-attr
    def test_the_shared_assets_have_the_same_bytes_in_every_checkout(self) -> None:
        paths = [path for path in sorted((ROOT / "scripts" / "render" / "assets").rglob("*")) if path.is_file() and not path.name.startswith(".")]
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(path=path.name):
                attribute, value = ("text", "unset") if path.suffix == ".woff2" else ("eol", "lf")
                result = _git("check-attr", attribute, "--", path.relative_to(ROOT).as_posix())
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertTrue(result.stdout.strip().endswith(f": {attribute}: {value}"), result.stdout)

    # Value: protects=the conventional operator-file names stay out of git, so a name and postal address in a local operator.json is never committed by "git add ."; fails_when=.gitignore loses the operator.json entry; why_new=nothing kept the operator file out of git (TODOS "Impressum/licence branch: deferred /gstack-review findings" item 6); seam=git check-ignore; no_claim=an operator file under another name or a path inside the work tree is still the owner's care
    def test_the_conventional_operator_file_names_are_ignored(self) -> None:
        for name in ("operator.json", "operator.local.json", "site/operator.json"):
            with self.subTest(name=name):
                result = _git("check-ignore", "--no-index", "-q", "--", name)
                self.assertEqual(0, result.returncode, f"{name} is not ignored")

    # Value: protects=LICENSE-DATA.md passes DIP clause 5 on as the source's notice (not a term the project imposes) and says the wording that documents.forderung and votes.inversion_excerpt quote stays under the source's layer, with vote_passages named as pointing to it; fails_when=the sentence "continue to apply to any reuse" returns, the notice stops saying it adds no term of ours, or a quoting column drops out of the sentence; why_new=ADR 0003 research question 2 (docs/research/adr-0003-legal-questions-2026-11.md) found the old sentence read like a term and the three quoting columns unplaced; seam=LICENSE-DATA.md text; no_claim=legal sufficiency
    def test_license_data_passes_clause_5_on_as_a_notice_and_places_the_quoted_wording(self) -> None:
        text = (ROOT / "LICENSE-DATA.md").read_text(encoding="utf-8")
        self.assertNotIn("continue to apply to any reuse", text)
        self.assertIn("the source's notice", text)
        self.assertIn("not a term this file adds", text)
        self.assertIn("carries no such condition", text)
        quoted = next(p for p in text.split("\n\n") if "`documents.forderung`" in p and "`votes.inversion_excerpt`" in p)
        self.assertIn("`vote_passages`", quoted)
        self.assertIn("stays under the DIP layer", quoted)
        # The change notice ("What we changed") follows the layer table, so the sentence must not point "above" for it.
        self.assertIn("the change notice below", quoted)
        self.assertNotIn("change notice above", quoted)
        # The short string is the default --data-license and is copied verbatim into DATA.md: this change leaves it alone.
        self.assertIn("(Nutzungsbedingungen DIP)", b.default_license_text())

    # Value: protects=LICENSE-DATA.md names every stored Rede (and the one Beitrag) whose text keeps a reaction the protocol prints inside a paragraph, so its sentence that speeches.text holds only the speaker's own words does not stand without its exceptions; fails_when=the list loses a Rede, gains one the store does not carry, drops the Beitrag, or the dictionary's count disagrees with the list; why_new=review of the owner-decisions PR (TODOS "ADR 0003 legal questions", item b) and the ship review of this branch, which found named Zwischenrufe beyond Beifall; seam=LICENSE-DATA.md text; no_claim=that the list matches a later store (the query is recorded in TODOS)
    def test_license_data_names_the_reden_that_keep_an_inline_reaction(self) -> None:
        text = (ROOT / "LICENSE-DATA.md").read_text(encoding="utf-8")
        beifall = {
            "18/92": "ID1809200100", "18/122": "ID1812201600", "18/124": "ID1812400200", "18/127": "ID1812705400",
            "18/174": "ID1817401100", "19/89": "ID198905400", "19/110": "ID1911000200", "19/130": "ID1913005300",
            "19/137": "ID1913713700", "19/146": "ID1914613800", "19/155": "ID1915509200", "20/45": "ID204504800",
            "20/163": "ID2016309300",
        }
        # Read-only on the reference store: a Zuruf or a named Zwischenruf „(Name [Fraktion]: …)“, in WP 20 with the
        # Fraktion in round brackets (18/127 also keeps a Beifall), and two stage remarks.
        zwischenruf = {"18/127": "ID1812705400", "18/231": "ID1823110000", "18/233": "ID1823307900",
                       "19/76": "ID197608000", "19/112": "ID1911205300", "20/141": "ID2014106200",
                       "20/163": "ID2016309200", "20/182": "ID2018202900"}
        remark = {"19/182": "ID1918209300", "19/165": "ID1916509500"}
        paragraph = next(p for p in text.split("\n") if "22 Reden and one Beitrag" in p)
        named = set(re.findall(r"\b\d{2}/\d+ (ID\d+)", paragraph))
        expected = set(beifall.values()) | set(zwischenruf.values()) | set(remark.values()) | {"ID214902800"}
        closing_line = {"ID1824502300"}  # a Beitrag that ends with „(Schluss: 14.21 Uhr)“, no reaction
        self.assertEqual(expected | closing_line, named)
        german = (ROOT / "LICENSE-DATA.de.md").read_text(encoding="utf-8")
        self.assertEqual(sorted(re.findall(r"\b\d{2}/\d+ ID\d+", text)), sorted(re.findall(r"\b\d{2}/\d+ ID\d+", german)))
        self.assertEqual(22, len(expected) - 1)
        self.assertIn("21/49 ID214902800", paragraph)
        self.assertIn("(Zuruf", paragraph)
        self.assertIn("[Fraktion]", paragraph)
        # The dictionary entries of both text columns carry the exception and point to the list; the count matches it.
        tables = json.loads((ROOT / "scripts" / "data_dictionary.json").read_text(encoding="utf-8"))["tables"]
        for table in ("speeches", "contributions"):
            with self.subTest(table=table):
                meaning = tables[table]["columns"]["text"]["meaning"]
                self.assertIn("LICENSE-DATA.md", meaning)
        self.assertIn("22 im Stand vom 2027-01-02", tables["speeches"]["columns"]["text"]["meaning"])
        for kept in ("„(Beifall …)“", "„(Schluss: … Uhr)“", "die zwei betroffenen Beiträge"):
            self.assertIn(kept, tables["contributions"]["columns"]["text"]["meaning"])

    # Value: protects=the change notice LICENSE-DATA.md points to for the quoted wording says how votes.inversion_excerpt differs from its source (whitespace normalised, cut to 300 characters with an ellipsis); fails_when=the bullet is dropped or stops naming the cut; why_new=Codex review of this branch: the new paragraph pointed to a notice that did not cover the excerpt; seam=LICENSE-DATA.md text; no_claim=that 300 matches clamp_text's callers (scripts/validate_dip_protocol.py)
    def test_license_data_change_notice_covers_the_inversion_excerpt(self) -> None:
        text = (ROOT / "LICENSE-DATA.md").read_text(encoding="utf-8")
        notice = text.split("## What we changed (DIP no. 4b)")[1].split("\n## ")[0]
        bullet = next(line for line in notice.split("\n") if line.startswith("- `votes.inversion_excerpt`"))
        self.assertIn("300 characters", bullet)
        self.assertIn("…", bullet)

    # Value: protects=both licence files name every table the export adds to the store, as our own work and in the change notice, with the script that makes them; fails_when=a new export table is missing from one of the lists, or an overview table is not counted; why_new=regierungsfraktionen and proceeding_overview were missing for two export formats; seam=LICENSE-DATA.md and LICENSE-DATA.de.md against the CREATE TABLE statements of data_export.py
    def test_license_data_names_every_table_the_export_makes(self) -> None:
        made = set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", (ROOT / "scripts" / "data_export.py").read_text(encoding="utf-8")))
        self.assertEqual(len([name for name in made if name.endswith("_overview")]), 4, made)
        for name, made_by, overviews in (
            ("LICENSE-DATA.md", " are created by `scripts/data_export.py` during export", "Apart from the four `*_overview` tables"),
            ("LICENSE-DATA.de.md", " erzeugt `scripts/data_export.py` beim Export", "Abgesehen von den vier Tabellen `*_overview`"),
        ):
            with self.subTest(file=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                bullet = next(line for line in text.split("\n") if made_by in line)
                self.assertEqual(made, set(re.findall(r"`(\w+)`", bullet.split(made_by)[0])))
                own_work = next(line for line in text.split("\n") if line.startswith("| `derived` |"))
                self.assertEqual(made - set(re.findall(r"`(\w+)`", own_work)), set())
                self.assertIn(overviews, text)

    # Value: protects=a German translation is never left describing terms its English original no longer states; fails_when=LICENSE-DATA.md or SECURITY.md changes and the hash in its .de.md is not renewed, or the German licence carries another attribution string; why_new=the licence text changes often and nothing tied the translation to it; seam=the two files' text; no_claim=that the translation is right, only that someone looked at it for this English text
    def test_german_translations_name_the_english_text_they_translate(self) -> None:
        for name in ("LICENSE-DATA", "SECURITY"):
            with self.subTest(name=name):
                digest = hashlib.sha256((ROOT / f"{name}.md").read_text(encoding="utf-8").encode("utf-8")).hexdigest()
                german = (ROOT / f"{name}.de.md").read_text(encoding="utf-8")
                # assertTrue, not assertIn: a failure should name the fix, not print the whole licence.
                self.assertTrue(
                    f"<!-- Übersetzt aus {name}.md, SHA-256: {digest} -->" in german,
                    f"{name}.md changed: update the translation in {name}.de.md, then put SHA-256 {digest} in its comment",
                )
        german = (ROOT / "LICENSE-DATA.de.md").read_text(encoding="utf-8")
        self.assertIn(f"\n> {b.default_license_text()}\n", german)

    # Value: protects=no live tracked file names the project, a module, test, doc, env var, output directory, build store, export asset, sessionStorage key or User-Agent by a pre-rename name, so a reader meets one name (open-parlament) and an agent who follows a path lands on a file that exists; fails_when=a doc, script or test reintroduces poliwatch, Bundestag-Puls/Pulse or a bundestag-pulse key, or the rename missed a file; why_new=nothing scanned names (docs/plans/rename-open-parlament.md, PR A narrow, PR B widened per review D2 with the D10 allowlist); seam=git grep over tracked files; no_claim=the machine names the plan keeps: the gstack slug as a literal path prefix, the Raspberry Pi's hostname and paths in docs/pi.md (D8)
    def test_no_live_file_carries_a_pre_rename_name(self) -> None:
        old = re.compile(r"(?i)poliwatch|bundestag[-_ ]?puls|dip[-_]pulse")
        # The gstack folder that keeps its name (the gstack slug; D10).
        machine_paths = re.compile(r"~/\.gstack/projects/LucaAlv-poliwatch/")
        historical = (
            "CHANGELOG.md", "docs/plans/", "docs/designs/", "docs/research/", "docs/release-reviews/",
            "docs/audit-remediation-plan.md", "docs/legal/clinic-2026-11/",
            # History prose (quoted old messages, backup folder names) and the ADR's „Amended“ line quote the old names.
            "TODOS.md", "docs/adr/0003-licences-and-impressum.md",
        )
        self.assertEqual([], [p for p in _git("ls-files").stdout.splitlines() if old.search(p)])
        # Bytes, not text=True: universal newlines would split a line at a bare CR (the .ics fixtures carry CRLF and a CR mid-line).
        found = subprocess.run(["git", "grep", "-n", "-I", "-i", "-E", r"poliwatch|bundestag[-_ ]?puls|dip[-_]pulse"], cwd=ROOT, capture_output=True, check=False)
        self.assertIn(found.returncode, (0, 1), found.stderr)
        # The Pi runbook's one-time migration must name what it renames, inside its marked block only.
        pi = (ROOT / "docs" / "pi.md").read_text(encoding="utf-8").splitlines()
        start = next(i for i, text in enumerate(pi, 1) if text.startswith("<!-- pre-rename names: start"))
        end = next(i for i, text in enumerate(pi, 1) if text.startswith("<!-- pre-rename names: end"))
        self.assertLess(end - start, 20, "the docs/pi.md migration block grew; keep it to the migration commands")
        hits = []
        # split on newlines only: str.splitlines also breaks at a form feed or U+2028 inside a line
        for line in found.stdout.decode("utf-8", "replace").split("\n"):
            if not line:
                continue
            path, lineno, text = line.split(":", 2)
            # A script kept beside a historical record runs against the current store, so it follows the rename.
            code = path.endswith((".py", ".sh"))
            if path == "tests/test_repo_hygiene.py" or (path.startswith(historical) and not code) or (path == "docs/pi.md" and start < int(lineno) < end):
                continue
            text = machine_paths.sub("", text)
            if path == "docs/pi.md":
                # The Pi keeps its hostname, paths and service names (review D8); only the project name must go.
                text = re.sub(r"(?i)poliwatch", "", text)
            if old.search(text):
                hits.append(line[:200])
        self.assertEqual([], hits)

if __name__ == "__main__":
    unittest.main()
