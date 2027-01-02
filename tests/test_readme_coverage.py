"""README.md, "Covered range (v1)": the generated block and the facts it is written from."""

from __future__ import annotations

import contextlib
import gzip
import io
import json
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import readme_coverage as rc

FACTS = {
    "first": ["18/1", "2013-10-22"],
    "last": ["21/116", "2026-12-11"],
    "wahlperioden": [["18", 244, 245], ["19", 239, 239]],
    "catalog_fetched": "2026-12-17",
    "without_xml": ["21/117", "21/118", "21/119"],
    "excluded": ["18/20"],
    "withheld": {"units": 99, "sittings": 71, "reden": 68, "nested_reden": 4},
    "cut": {"sittings": 34, "wahlperioden": ["19", "20", "21"]},
}


def manifest() -> dict:
    """The parts of datenstand.json the block is written from."""
    return {
        "generation": "g-1", "files": [{"name": "protocols-local.csv.gz", "kind": "table_csv"}],
        "protocols": {"count": 3, "first": "18/1", "last": "19/2", "from": "2013-10-22", "to": "2017-11-21"},
        "coverage": {
            "wahlperioden": [{"wp": "18", "sittings": 1}, {"wp": "19", "sittings": 2}],
            "excluded": [{"document_number": "18/20", "reason": "source_defect"}],
            "withheld": {"unit_count": 3, "unit_rede_count": 2},
            "cut_protocols": {"by_wahlperiode": [{"wp": "18", "sittings": 1}, {"wp": "19", "sittings": 2}]},
        },
        "withheld_reden": [{"document_number": "18/1"}, {"document_number": "18/1"}, {"document_number": "19/1"}],
        "withheld_nested_reden": [{"document_number": "18/1"}],
    }


CATALOG = {"18/1": True, "18/20": True, "19/1": True, "19/2": True, "19/3": False}


class BlockTests(unittest.TestCase):
    # Value: protects=the figures a visitor of the repository reads first are the ones measured, not typed: README.md's block
    #   says what the facts in its marker say; fails_when=someone edits a figure or a sentence of the block by hand;
    #   why_new=no test read the paragraph; seam=README.md; no_claim=that the facts are today's store, which --check says
    def test_the_readme_block_says_what_its_facts_say(self) -> None:
        text = (Path(rc.__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        facts, block = rc.read_block(text)
        self.assertEqual(block, rc.render(facts))
        self.assertEqual(sum(1 for line in text.splitlines() if line.startswith("**Covered range (v1):**")), 1)

    # Value: protects=the sums and names in the sentence come from the facts; fails_when=a total is typed, a run of sittings
    #   is shortened wrongly, or a full Wahlperiode reads as an incomplete one; why_new=as above; seam=render
    def test_render_words_the_facts(self) -> None:
        text = rc.render(FACTS)
        self.assertIn("that is 483 of 484 Sitzungen, up to 21/116 (2026-12-11): 244 of 245 in WP 18 and all 239 in WP 19.", text)
        self.assertIn("counted against the DIP catalog of 2026-12-17; it then listed 21/117 to 21/119 without XML.", text)
        self.assertIn("- **One Sitzung, 18/20:** the Bundestag's file of that name holds the 21st Sitzung.", text)
        self.assertIn("- **99 single units, in 71 Sitzungen,**", text)
        self.assertIn("68 of them would be a Rede, and 4 more Reden stand inside withheld units", text)
        self.assertIn("- **The end of 34 Sitzungen** of WP 19 to 21 ", text)

    # Value: protects=a store with nothing missing, or with another gap than today's, is described truly; fails_when=the block
    #   names 18/20 or a cut that is gone, or drops a new one; why_new=as above; seam=render
    def test_render_leaves_out_what_is_not_there_and_names_what_is_new(self) -> None:
        text = rc.render({**FACTS, "without_xml": [], "excluded": [], "cut": {"sittings": 0, "wahlperioden": []}})
        for gone in ("without XML", "18/20", "The end of"):
            self.assertNotIn(gone, text)
        text = rc.render({**FACTS, "without_xml": ["21/117", "21/119", "21/120"], "excluded": ["18/20", "20/7"],
                          "cut": {"sittings": 1, "wahlperioden": ["20"]}})
        self.assertIn("it then listed 21/117 and 21/119 to 21/120 without XML.", text)
        self.assertIn("- **2 Sitzungen, 18/20 and 20/7:** the Bundestag's file of the name 18/20 holds the 21st Sitzung. "
                      "`data/coverage-exclusions.json` gives the reason for 20/7.", text)
        self.assertIn("- **The end of one Sitzung** of WP 20 ", text)
        text = rc.render({**FACTS, "excluded": ["20/7"], "withheld": {"units": 0, "sittings": 0, "reden": 0, "nested_reden": 0},
                          "cut": {"sittings": 5, "wahlperioden": ["18", "20", "21"]}})
        self.assertIn("- **One Sitzung, 20/7:** `data/coverage-exclusions.json` gives the reason for 20/7. It is the only entry", text)
        self.assertNotIn("single units", text)
        self.assertIn("- **The end of 5 Sitzungen** of WP 18, 20 and 21 ", text)


class FactsTests(unittest.TestCase):
    # Value: protects=each figure is read from the field that defines it: sittings with XML from DIP's list, units and the
    #   sittings they stand in from the withheld list; fails_when=a sitting without XML counts as missing, or an excluded one
    #   drops out of the total; why_new=as above; seam=measure
    def test_measure_reads_the_manifest_and_dips_list(self) -> None:
        self.assertEqual(rc.measure(manifest(), CATALOG, "2026-12-17T11:55:05Z"), {
            "first": ["18/1", "2013-10-22"], "last": ["19/2", "2017-11-21"],
            "wahlperioden": [["18", 1, 2], ["19", 2, 2]], "catalog_fetched": "2026-12-17", "without_xml": ["19/3"],
            "excluded": ["18/20"], "withheld": {"units": 3, "sittings": 2, "reden": 2, "nested_reden": 1},
            "cut": {"sittings": 3, "wahlperioden": ["18", "19"]}})

    # Value: protects=sittings are named in the order they were held, so a run of neighbours reads as one; fails_when=they are
    #   sorted as text, 21/100 before 21/99; why_new=as above; seam=measure
    def test_sittings_are_ordered_by_number(self) -> None:
        data = manifest()
        data["coverage"]["excluded"] = [{"document_number": number} for number in ("19/100", "19/99", "18/20")]
        facts = rc.measure(data, {"21/100": False, "21/99": False, **CATALOG}, "2026-12-17T11:55:05Z")
        self.assertEqual(facts["without_xml"], ["19/3", "21/99", "21/100"])
        self.assertEqual(facts["excluded"], ["18/20", "19/99", "19/100"])

    # Value: protects=a Wahlperiode of which the export holds no sitting yet is still in the total; fails_when=the count is
    #   led by the export, so a whole missing Wahlperiode goes unnamed; why_new=as above; seam=measure
    def test_a_wahlperiode_without_a_stored_sitting_counts_as_missing(self) -> None:
        facts = rc.measure(manifest(), {**CATALOG, "20/1": True}, "2026-12-17T11:55:05Z")
        self.assertEqual(facts["wahlperioden"], [["18", 1, 2], ["19", 2, 2], ["20", 0, 1]])
        self.assertIn("none of 1 in WP 20", rc.render(facts))


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "site" / "data"
        (self.data / "exports").mkdir(parents=True)
        self.readme = Path(tmp.name) / "README.md"
        self.readme.write_text("before\n\n" + rc.block({**FACTS, "excluded": []}) + "\n\nafter\n", encoding="utf-8")
        (self.data / "exports" / "datenstand.json").write_text(json.dumps(manifest()), encoding="utf-8")
        (self.data / "exports" / "g-1").mkdir()
        with gzip.open(self.data / "exports" / "g-1" / "protocols-local.csv.gz", "wt", encoding="utf-8") as handle:
            handle.write("id,document_number\n1,18/1\n2,19/1\n3,19/2\n")
        self.write_listed(CATALOG)

    def write_listed(self, listed: dict[str, bool]) -> None:
        protocols = [{"dokumentnummer": number, "wahlperiode": int(number[:2]), "datum": "2017-01-01",
                      "fundstelle": {"xml_url": f"https://dserver.bundestag.de/btp/{number}.xml"} if has_xml else {}}
                     for number, has_xml in listed.items()]
        self.write_catalog({"authoritative": True, "fetched_at": "2026-12-17T11:55:05Z", "protocols": protocols})

    def write_catalog(self, payload) -> None:
        import facts
        (self.data / facts.CATALOG_FILENAME).write_text(json.dumps(payload), encoding="utf-8")

    def run_main(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = rc.main(["--exports-dir", str(self.data / "exports"), "--readme", str(self.readme), *args])
        return code, out.getvalue()

    # Value: protects=on the release day --check says whether the block fits the store that is released, and --write makes it
    #   fit, touching nothing around it; fails_when=a stale block passes, or the rewrite eats the text beside it; why_new=
    #   roadmap step 4 asked for a measurement by hand; seam=main
    def test_check_names_a_stale_block_and_write_replaces_it_alone(self) -> None:
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("wahlperioden", out)
        self.assertEqual(self.run_main("--write")[0], 0)
        self.assertEqual(self.run_main("--check")[0], 0)
        text = self.readme.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("before\n\n<!-- covered-range "))
        self.assertTrue(text.endswith("\n\nafter\n"))
        self.assertIn("that is 3 of 4 Sitzungen", text)

    # Value: protects=--check judges the text a visitor reads, not only the marker, and never writes; fails_when=a figure edited
    #   by hand under unchanged facts passes on the release day; why_new=the comparison of the facts alone was tested; seam=main
    def test_check_refuses_a_text_edited_under_facts_that_fit(self) -> None:
        self.assertEqual(self.run_main("--write")[0], 0)
        edited = self.readme.read_text(encoding="utf-8").replace("that is 3 of 4", "that is 2 of 4")
        self.readme.write_text(edited, encoding="utf-8")
        self.assertEqual(self.run_main("--check")[0], 1)
        self.assertEqual(self.readme.read_text(encoding="utf-8"), edited)

    # Value: protects=a store built online after the README was written needs no README commit when no figure moved;
    #   fails_when=the day of the catalog alone fails --check, so the release day starts again after a pull request, or a
    #   store older than the README passes; why_new=the rehearsal of 2027-01-02 stopped here after the mint of the person
    #   registry; seam=main
    def test_check_takes_a_later_catalog_with_the_same_figures(self) -> None:
        self.assertEqual(self.run_main("--write")[0], 0)
        later = json.loads((self.data / "plenarprotokoll-catalog.json").read_text(encoding="utf-8"))
        self.write_catalog({**later, "fetched_at": "2027-01-15T08:00:00Z"})
        code, out = self.run_main("--check")
        self.assertEqual(code, 0, out)
        self.assertIn("fits this export", out)
        with self.subTest("an older catalog than the README's"):
            self.write_catalog({**later, "fetched_at": "2026-12-16T08:00:00Z"})
            code, out = self.run_main("--check")
            self.assertEqual(code, 1)
            self.assertIn("catalog_fetched", out)

    # Value: protects=a later catalog excuses its own day and nothing else; fails_when=--check passes every README older than
    #   the store, so a changed figure or a text edited by hand is released; why_new=the landing review of 2027-01-02 found
    #   that no test pairs a later catalog with either; seam=main
    def test_check_with_a_later_catalog_still_refuses_a_changed_figure_or_text(self) -> None:
        self.assertEqual(self.run_main("--write")[0], 0)
        fitting = self.readme.read_text(encoding="utf-8")
        facts, _ = rc.read_block(fitting)
        later = json.loads((self.data / "plenarprotokoll-catalog.json").read_text(encoding="utf-8"))
        self.write_catalog({**later, "fetched_at": "2027-01-15T08:00:00Z"})
        with self.subTest("a changed figure"):
            stale = {**facts, "withheld": {**facts["withheld"], "units": facts["withheld"]["units"] + 1}}
            self.readme.write_text(rc.block(stale), encoding="utf-8")
            code, out = self.run_main("--check")
            self.assertEqual(code, 1)
            self.assertIn("withheld", out)
            self.assertNotIn("catalog_fetched", out)
        with self.subTest("a text edited by hand"):
            edited = fitting.replace("that is 3 of 4", "that is 2 of 4")
            self.assertNotEqual(edited, fitting)
            self.readme.write_text(edited, encoding="utf-8")
            self.assertEqual(self.run_main("--check")[0], 1)

    # Value: protects="What is missing" never leaves a missing Sitzung out: an export that lacks one DIP lists with XML, or a
    #   list older than the export, is refused; fails_when=an update DIP stopped partway is written as "2 of 3 in WP 19" with
    #   only 18/20 named; why_new=the review of this branch found it; seam=main
    def test_an_export_that_lacks_a_listed_sitting_is_refused_and_named(self) -> None:
        before = self.readme.read_text(encoding="utf-8")
        for listed, named in (({**CATALOG, "19/3": True}, "19/3"), ({**CATALOG, "20/1": True}, "20/1"),
                              ({number: xml for number, xml in CATALOG.items() if number != "19/2"}, "19/2")):
            self.write_listed(listed)
            for mode in ("--write", "--check"):
                with self.subTest(named=named, mode=mode):
                    code, out = self.run_main(mode)
                    self.assertEqual((code, named in out), (2, True), out)
        self.assertEqual(self.readme.read_text(encoding="utf-8"), before)

    # Value: protects=an input the command cannot judge by ends in one line and exit 2, never in a figure; fails_when=a
    #   traceback, or a README without the block read as current; why_new=as above; seam=main
    def test_an_unusable_input_is_exit_2(self) -> None:
        self.write_catalog({"authoritative": False, "protocols": []})
        code, out = self.run_main("--check")
        self.assertEqual((code, "not a complete DIP catalog" in out), (2, True), out)
        self.setUp()
        for text in ("no block here\n", "<!-- covered-range {broken -->\nx\n<!-- /covered-range -->\n",
                     "<!-- covered-range {} -->\nno end\n", rc.block(FACTS) + "\n\n" + rc.block(FACTS) + "\n"):
            with self.subTest(text):
                self.readme.write_text(text, encoding="utf-8")
                code, out = self.run_main("--check")
                self.assertEqual(code, 2, out)
                self.assertIn("covered-range", out)
        self.setUp()
        (self.data / "exports" / "datenstand.json").write_text("[]", encoding="utf-8")
        self.assertEqual(self.run_main("--check")[0], 2)
        for name in ("datenstand.json", "README.md"):
            with self.subTest(missing=name):
                self.setUp()
                missing = self.readme if name == "README.md" else self.data / "exports" / "datenstand.json"
                missing.unlink()
                code, out = self.run_main("--check")
                self.assertEqual((code, out.startswith("error: ")), (2, True), out)


if __name__ == "__main__":
    unittest.main()
