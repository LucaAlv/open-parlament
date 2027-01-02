from __future__ import annotations

import contextlib
import gzip
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build_demo_site as demo  # noqa: E402
import build_site as site  # noqa: E402
import data_export  # noqa: E402
import facts  # noqa: E402
import member_rows  # noqa: E402
import sqlite_open  # noqa: E402
from render.pages import dossier  # noqa: E402

#: Written at the second of the build.
TIMES = re.compile(r"<time [^>]*>[^<]*</time>|\d{4}-\d{2}-\d{2}T[\d:.]+(?:Z|[+-]\d{2}:\d{2})")


class SiteFromReleaseTests(unittest.TestCase):
    def render(self, store: Path, output_dir: Path, manifest: dict, *, reports_of: Path | None = None) -> dict[str, str]:
        """Every page, built from ``store`` and the manifest of its export: no report, catalog or cache,
        unless ``reports_of`` names a build, whose cached files then lie beside the pages and are handed over."""
        for folder in ("data", "protocols", "bills", "abgeordnete"):
            (output_dir / folder).mkdir(parents=True)
        entries = []
        for cached in sorted((reports_of / "data").glob("*.json")) if reports_of else ():
            shutil.copy(cached, output_dir / "data")
            if cached.name.startswith("plenarprotokoll-"):
                report = json.loads(cached.read_text(encoding="utf-8"))
                # The store holds none of these: a page that shows one reads the report.
                report["warnings"] = ["nur im Bericht"] * 3
                report_path, page_path, slug = site.report_paths(output_dir, report["protocol"]["dokumentnummer"])
                entries.append({"report": report, "report_path": report_path, "page_path": page_path, "slug": slug})
        self.assertEqual(bool(entries), reports_of is not None)
        with contextlib.closing(facts.open_readonly(store)) as conn:
            abg_mps, mp_lookup = member_rows.collect_abgeordnete(conn)
        for sitting in site.StoredDossiers(store).values():
            page_path = site.report_paths(output_dir, sitting.sitting["protocol"]["dokumentnummer"])[1]
            page_path.write_text(dossier.page(sitting, mp_lookup=mp_lookup), encoding="utf-8")
        site.render_site(output_dir=output_dir, database_path=store,
                         protocols=[entry["report"]["protocol"] for entry in entries], entries=entries,
                         abg_mps=abg_mps, mp_lookup=mp_lookup, manifest=manifest, summary_mode="off")
        return {str(path.relative_to(output_dir)): TIMES.sub("", path.read_text(encoding="utf-8")) for path in output_dir.rglob("*.html")}

    # Value: protects=a page built from the SQLite file of a release says what the same page says in a normal build, so the dataset stands for the site (A4, slice 10); fails_when=a renderer reads a table or column the export drops, or takes something from the cached reports again; why_new=each page's own tests use the build store; seam=export_distribution_data + render_site; no_claim=the next Sitzungswoche, the fetch time of the roster and the KI-Zusammenfassungen, which no release holds
    def test_the_release_file_gives_the_same_pages_as_a_build_with_its_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            root = Path(tmp)
            demo.build_demo(root / "normal")
            store = root / "normal" / sqlite_open.STORE_RELATIVE
            manifest = data_export.export_distribution_data(store, root / "exports", commit="abc123")
            release = root / "release.sqlite"
            with gzip.open(root / "exports" / manifest["generation"] / manifest["files"][0]["name"]) as packed, release.open("wb") as plain:
                shutil.copyfileobj(packed, plain)
            from_build = self.render(store, root / "from-build", manifest, reports_of=root / "normal")
            from_release = self.render(release, root / "from-release", manifest)
        self.assertEqual(set(from_release), set(from_build))
        self.assertTrue({"index.html", "puls.html", "overview.html", "sources.html", "database.html", "votes/index.html",
                         "abgeordnete/index.html", "bills/index.html", "protocols/plenarprotokoll-21-84.html"} <= set(from_build))
        for page, markup in from_build.items():
            with self.subTest(page):
                self.assertEqual(from_release[page], markup)


if __name__ == "__main__":
    unittest.main()
