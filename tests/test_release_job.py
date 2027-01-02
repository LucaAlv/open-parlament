"""The scheduled data release: due, checked, held or published, and off until someone turns it on."""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import io
import json
import plistlib
import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import data_export
import export_moves
import persist_store
import person_registry
import release_changes
import release_job
import update_store
from test_compare_store_values import make_output

MONDAY = datetime(2027, 1, 18, 7, 0, tzinfo=timezone.utc)
PUBLISHED = {"21/110": [("R1", "SPD", 100, None)]}
GROWN = {**PUBLISHED, "21/111": [("R2", "SPD", 80, None)], "21/112": [("R3", "SPD", 70, None)]}
#: The published result of a recipe that reads the term list.
WORDS = {"id": "r14-begriffe-quartal", "sql": "SELECT hits FROM term_mentions", "file": "recipe-r14.csv", "columns": ["hits"], "rows": [{"hits": 8}]}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FakeTools(release_job.Tools):
    """Origin, gh, the gate, the build and the release script. The export holds the store it was made from, and the
    changes file goes through the release script's own rules (``release_changes.assemble``)."""

    def __init__(self, published: Path) -> None:
        self.published = published
        self.versions = {"2027.01.02"}
        self.commands: list[tuple[str, ...]] = []
        self.notices: list[str] = []
        self.exit_codes: dict[str, int] = {}
        self.refusals = ""
        self.commit = "a" * 40
        self.downloads = 0
        #: What a replay with newer code does to the clone.
        self.gate_writes = ""
        #: What the new export's manifest says otherwise.
        self.exported_otherwise: dict[str, object] = {}
        self.on_wait = lambda: None

    def released(self):
        return self.versions

    def next_version(self, today):
        return f"{today:%Y.%m.%d}"

    def full_commit(self):
        return self.commit

    def download(self, version, directory):
        self.downloads += 1
        shutil.copytree(self.published, directory, dirs_exist_ok=True)

    def wait(self):
        self.on_wait()

    def load_key(self):
        pass

    def use_system_certificates(self, cache):
        pass

    def notify(self, text):
        self.notices.append(text)
        return True

    def run(self, command, log):
        step = {"validate_store_gate.py": "gate", "build_site.py": "export"}.get(command[0]) or ("publish" if "--publish" in command else "release")
        self.commands.append((step, *command))
        log.write_text(self.refusals if step == "release" else "", encoding="utf-8")
        if step == "gate":
            site = Path(command[1])
            with contextlib.closing(persist_store.connect(update_store.store_path(site))) as conn, conn:
                conn.executescript(self.gate_writes)
            Path(command[command.index("--receipt") + 1]).write_text(json.dumps(
                {"checks": {"all_passed": True}, "store_sha256": digest(update_store.store_path(site)), "commit": self.commit, "today": "2027-01-18"}), encoding="utf-8")
        if step == "export" and not self.exit_codes.get(step):
            site = Path(command[command.index("--output-dir") + 1])
            write_export(site / "data/exports", update_store.store_path(site), command[command.index("--data-tag") + 1], **self.exported_otherwise)
        if step == "release":
            option = lambda name: Path(command[command.index(name) + 1])
            manifest, previous = (json.loads(path.read_text(encoding="utf-8")) for path in (option("--exports-dir") / "datenstand.json", option("--previous-manifest")))
            try:
                release_changes.assemble(version=manifest["tag"], released=date(2027, 1, 18), manifest=manifest, previous_manifest=previous,
                                         authored=release_changes.load_authored(option("--changes")))
            except release_changes.ChangesError as exc:
                log.write_text(f"error: {exc}\n", encoding="utf-8")
                return 1
        return self.exit_codes.get(step, 0)

    def steps(self):
        return [command[0] for command in self.commands]

    def option(self, step, name):
        command = next(command for command in self.commands if command[0] == step)
        return command[command.index(name) + 1]


def count(store: Path, table: str) -> int:
    with contextlib.closing(persist_store.connect(store)) as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def tables(store: Path) -> list[dict[str, object]]:
    """The manifest's tables. One column lists codes, because the release script refuses a manifest without any."""
    with contextlib.closing(persist_store.connect(store)) as conn:
        names = [name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return [{"name": name, "columns": [{"name": column[1], "type": column[2], **({"codes": ["yes"]} if column[1] == "leading_vote" else {})}
                                           for column in conn.execute(f"PRAGMA table_info({name})")]} for name in names]


def write_export(directory: Path, store: Path, version: str, **otherwise: object) -> None:
    generation = directory / "g-1"
    generation.mkdir(parents=True, exist_ok=True)
    name = f"open-parlament-{version}.sqlite.gz"
    (generation / name).write_bytes(gzip.compress(store.read_bytes()))
    (directory / "datenstand.json").write_text(json.dumps(
        {"tag": version, "generation": "g-1", "source_sha256": digest(store), **data_export.authored_inputs(),
         "protocols": {"count": count(store, "protocols")}, "votes": {"count": 0, "members": 0}, "total_rows": count(store, "speeches"),
         "files": [{"name": name, "kind": "sqlite", "sha256": digest(generation / name)},
                   *({"name": recipe["file"], "kind": "recipe_csv"} for recipe in otherwise.get("recipes", [WORDS]))],
         "recipes": [WORDS], "tables": tables(store), "withheld_reden": [], "withheld_beitraege": [], "withheld_nested_reden": [], **otherwise}), encoding="utf-8")


class ReleaseJobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.site = make_output(self.work / "context/site", protocols=GROWN, sprechrolle=True)
        private = update_store.private_dir(self.site)
        private.mkdir()
        (private / "mdb-stammdaten.zip").write_text("Stand 1")
        self.root = self.work / "context/release-job"
        self.publish_a_release(PUBLISHED)

    def publish_a_release(self, protocols, published_otherwise: str = "") -> None:
        old = make_output(Path(tempfile.mkdtemp(dir=self.work)) / "old", protocols=protocols, sprechrolle=True)
        with contextlib.closing(persist_store.connect(update_store.store_path(old))) as conn, conn:
            conn.executescript(published_otherwise)
        published = Path(tempfile.mkdtemp(dir=self.work))
        write_export(published, update_store.store_path(old), "2027.01.02")
        for path in (published / "g-1").iterdir():
            path.rename(published / path.name)  # GitHub serves the files side by side
        (published / "g-1").rmdir()
        self.tools = FakeTools(published)

    def published_from_this_store(self, **other_inputs: str) -> None:
        """Say so in the published manifest; ``other_inputs`` were otherwise then."""
        path = self.tools.published / "datenstand.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["source_sha256"] = digest(update_store.store_path(self.site))
        manifest["codebook_inputs"] = {**manifest["codebook_inputs"], **other_inputs}
        path.write_text(json.dumps(manifest), encoding="utf-8")

    def main(self, *args, now=MONDAY):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = release_job.main([*args, "--output-dir", str(self.site)], tools=self.tools, now=now)
        return code, out.getvalue()

    # Value: protects=nothing is published unless the person who set the job up said so: a plain run checks everything and
    #   names the one command left; fails_when=run hands --publish on by itself; why_new=TODOS, "Scheduled data-release
    #   workflow"; seam=main with origin, gh, the gate, the build and the release script faked; no_claim=what those do
    def test_a_run_prepares_the_release_and_publishes_nothing(self) -> None:
        store = digest(update_store.store_path(self.site))
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["gate", "export", "release"])
        self.assertNotIn("--publish", [word for command in self.tools.commands for word in command])
        self.assertEqual(len(self.tools.notices), 1)
        self.assertIn("2027.01.18 is ready", self.tools.notices[0])
        self.assertIn("--publish", (self.root / "report.md").read_text(encoding="utf-8"))
        self.assertEqual(digest(update_store.store_path(self.site)), store)
        self.assertFalse([command for command in self.tools.commands if str(self.site) in command], "every step works on the clone")
        drafted = json.loads(Path(self.tools.option("release", "--changes")).read_text(encoding="utf-8"))
        self.assertEqual(drafted["summary"], "2 Sitzungen ergänzt: 21/111, 21/112. Kein Wert der zuvor veröffentlichten Sitzungen hat sich geändert.")
        self.assertEqual(json.loads(Path(self.tools.option("release", "--previous-manifest")).read_text(encoding="utf-8"))["tag"], "2027.01.02")
        self.assertEqual(self.tools.option("export", "--today"), "2027-01-18")

    # Value: protects=with --publish the same checked release goes out, after its dry run refused nothing; fails_when=the
    #   publishing run is made without the dry run, or with other inputs; why_new=as above; seam=as above
    def test_a_run_with_publish_publishes_what_the_dry_run_checked(self) -> None:
        code, output = self.main("run", "--publish")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools.steps(), ["gate", "export", "release", "publish"])
        rehearsed, published = self.tools.commands[2:]
        self.assertEqual(published[1:], (*rehearsed[1:], "--publish"))
        self.assertIn("2027.01.18 is published", self.tools.notices[0])

    # Value: protects=a moved figure of a published sitting never goes out without a person's correction entry; fails_when=
    #   the draft claims nothing moved, or the job publishes it; why_new=docs/release-policy.md, "Every moved published
    #   figure is recorded"; seam=as above, with the published SQLite holding another word count
    def test_a_moved_value_of_a_published_sitting_holds_the_release(self) -> None:
        self.publish_a_release({"21/110": [("R1", "SPD", 90, None)]})
        code, output = self.main("run", "--publish")
        self.assertEqual(code, release_job.HELD, output)
        self.assertEqual(self.tools.steps(), ["gate", "export"])
        self.assertIn("21/110", (self.root / "report.md").read_text(encoding="utf-8"))
        self.assertIn("needs a decision", self.tools.notices[0])
        with self.subTest("the same store asks once"):
            self.assertEqual(self.main("run", "--publish")[0], 0)
            self.assertEqual((len(self.tools.notices), len(self.tools.commands)), (1, 2))

    # Value: protects=a release goes out only with an entry for every value it moves; fails_when=a changes file with a summary
    #   alone, or one written before a further value moved, switches the comparison off; why_new=--changes skipped it;
    #   seam=as above, the person filling in the draft the job wrote
    def test_a_changes_file_has_to_name_every_moved_value(self) -> None:
        self.publish_a_release({"21/110": [("R1", "SPD", 90, None)]}, "UPDATE speeches SET page = '12A'")
        self.assertEqual(self.main("run")[0], release_job.HELD)
        draft = json.loads((self.root / "corrections-2027.01.18.json").read_text(encoding="utf-8"))
        self.assertEqual({(entry["column"], entry["old"], entry["new"]) for entry in draft["corrections"] if entry["table"] == "speeches"},
                         {("char_count", 90, 100), ("page", "12A", None)})
        self.assertEqual((draft["summary"], {entry["reason"] for entry in draft["corrections"]}), ("", {""}))
        changes = self.work / "changes.json"
        filled = {**draft, "summary": "Korrigiert.", "corrections": [{**entry, "reason": "Neu gezählt."} for entry in draft["corrections"]]}
        for label, authored in (("a summary alone", {"summary": "Korrigiert."}),
                                ("one value left out", {**filled, "corrections": filled["corrections"][1:]}),
                                ("another new value", {**filled, "corrections": [{**entry, "new": 7} for entry in filled["corrections"]]})):
            with self.subTest(label):
                changes.write_text(json.dumps(authored), encoding="utf-8")
                code, output = self.main("run", "--publish", "--changes", str(changes))
                self.assertEqual(code, release_job.HELD, output)
                self.assertNotIn("release", self.tools.steps())
        with self.subTest("the draft as it is"):
            steps = len(self.tools.steps())
            code, output = self.main("run", "--changes", str(self.root / "corrections-2027.01.18.json"))
            self.assertEqual((code, len(self.tools.steps())), (2, steps), output)
        with self.subTest("all of them"):
            changes.write_text(json.dumps(filled), encoding="utf-8")
            code, output = self.main("run", "--publish", "--changes", str(changes))
            self.assertEqual(code, 0, output)
            self.assertEqual(self.tools.option("release", "--changes"), str(changes))

    # Value: protects=the draft asks for everything the release script asks for; fails_when=a person fills in the draft after a lost
    #   row and the release script refuses it for a count that fell; why_new=count_drops came with the stricter release checks;
    #   seam=as above
    def test_the_draft_names_every_count_that_fell(self) -> None:
        self.publish_a_release({**GROWN, "21/110": [("R1", "SPD", 100, None), ("R9", "SPD", 50, None)]})
        code, output = self.main("run")
        self.assertEqual(code, release_job.HELD, output)
        draft = json.loads((self.root / "corrections-2027.01.18.json").read_text(encoding="utf-8"))
        self.assertEqual(draft["count_drops"], [{"count": "total_rows", "reason": ""}])
        self.assertIn("total_rows: 4 to 3", (self.root / "report.md").read_text(encoding="utf-8"))
        filled = {**draft, "summary": "Korrigiert: 21/110.", "corrections": [{**entry, "reason": "Doppelt."} for entry in draft["corrections"]]}
        changes = self.work / "changes.json"
        for drops, expected in (([], release_job.HELD), ([{"count": "total_rows", "reason": "Eine Rede war doppelt."}], 0)):
            changes.write_text(json.dumps({**filled, "count_drops": drops}), encoding="utf-8")
            code, output = self.main("run", "--changes", str(changes))
            self.assertEqual(code, expected, output)

    # Value: protects=a sitting that gained a Rede goes out only when the changes file speaks of it; fails_when=an added Rede,
    #   which no correction entry can name, passes unseen; why_new=as above; seam=as above
    def test_a_changes_file_has_to_name_a_sitting_that_gained_a_rede(self) -> None:
        self.publish_a_release(PUBLISHED, "DELETE FROM speeches")
        changes = self.work / "changes.json"
        for summary, expected in (("Ergänzt: 21/1101.", release_job.HELD), ("Ergänzt: 21/110.", 0)):
            changes.write_text(json.dumps({"summary": summary}), encoding="utf-8")
            code, output = self.main("run", "--changes", str(changes))
            self.assertEqual(code, expected, output)

    # Value: protects=a person finds every moved value, also after a later run failed; fails_when=the report shows 40 of 60 and
    #   the rest is nowhere, or a failure takes the report's place; why_new=both happened; seam=as above
    def test_the_whole_list_of_moved_values_stays(self) -> None:
        self.publish_a_release({"21/110": [(f"R{number}", "SPD", 100, None) for number in range(60)]})
        self.site.rename(self.work / "old-site")
        make_output(self.site, protocols={"21/110": [(f"R{number}", "SPD", 101, None) for number in range(60)]}, sprechrolle=True)
        self.assertEqual(self.main("run")[0], release_job.HELD)
        draft = json.loads((self.root / "corrections-2027.01.18.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(entry["table"] == "speeches" for entry in draft["corrections"]), 60)
        held = (self.root / "report.md").read_text(encoding="utf-8")
        with mock.patch.object(self.tools, "released", side_effect=release_job.UpdateError("no network")):
            self.assertEqual(self.main("run")[0], 2)
        self.assertEqual((self.root / "report.md").read_text(encoding="utf-8"), held)
        self.assertIn("no network", (self.root / "failure.md").read_text(encoding="utf-8"))
        self.assertRegex(held, r"\n- and \d+ more\n")
        with self.subTest("a run that finishes takes the failure away"):
            self.tools.commit = "b" * 40
            self.assertEqual(self.main("run")[0], release_job.HELD)
            self.assertFalse((self.root / "failure.md").exists())

    # Value: protects=no empty release; fails_when=the gate rewrote the published copy, so its hash is never the store's, and
    #   each Monday publishes "Keine neue Sitzung"; why_new=the hash was the only test; seam=as above, the gate writing
    def test_a_store_that_only_the_gate_rewrote_is_not_released_again(self) -> None:
        self.publish_a_release(GROWN, "UPDATE protocols SET updated_at = 'spaeter'")
        self.tools.gate_writes = "UPDATE protocols SET updated_at = 'spaeter'"
        code, output = self.main("run", "--publish")
        self.assertEqual((code, self.tools.steps(), self.tools.notices), (0, ["gate", "export"], []), output)
        self.assertIn("holds nothing new", output)
        with self.subTest("and is not checked again"):
            self.assertEqual(self.main("run", "--publish")[0], 0)
            self.assertEqual(self.tools.steps(), ["gate", "export"])

    # Value: protects=a word added to our term lists reaches the readers without a new sitting, and CHANGES.md names the list;
    #   fails_when=the store's hash alone decides whether there is something to release; why_new=Codex on the pull requests
    #   of 2027-01-01; seam=as above, the published manifest naming another hash of the list, the export one more word
    def test_a_changed_term_list_is_released_without_a_new_sitting(self) -> None:
        self.publish_a_release(GROWN)
        self.published_from_this_store(**{"scripts/term_lists.json": "0" * 64})
        code, output = self.main("run")
        self.assertEqual((code, self.tools.steps()), (0, ["gate", "export", "release"]), output)
        drafted = json.loads(Path(self.tools.option("release", "--changes")).read_text(encoding="utf-8"))
        self.assertEqual(drafted["notes"], ["Geändert ist, woraus der Export entsteht: `scripts/term_lists.json`."])

    # Value: protects=a changed review list, recipe text or term list that moves no published result goes out by itself, through
    #   the release script's own rules; fails_when=one of them is no reason to release, or its draft is refused;
    #   why_new=only the term list had a test; seam=as above
    def test_each_changed_input_is_released_and_named(self) -> None:
        for label, otherwise, named in (
            ("vote links", {"codebook_inputs": {**data_export.authored_inputs()["codebook_inputs"], "scripts/reviewed_vote_links.json": "0" * 64}},
             "`scripts/reviewed_vote_links.json`"),
            ("recipes", {"recipes_hash": "0" * 64, "recipes": [WORDS, {**WORDS, "id": "r99-neu"}]}, "die Auswertungen")):
            with self.subTest(label):
                self.publish_a_release(GROWN)
                self.published_from_this_store()
                self.tools.exported_otherwise = otherwise
                with mock.patch.object(data_export, "authored_inputs", return_value={**data_export.authored_inputs(), **otherwise}):
                    code, output = self.main("run")
                self.assertEqual((code, self.tools.steps()), (0, ["gate", "export", "release"]), output)
                drafted = json.loads(Path(self.tools.option("release", "--changes")).read_text(encoding="utf-8"))
                self.assertEqual(drafted["notes"], [f"Geändert ist, woraus der Export entsteht: {named}."])

    # Value: protects=a figure a recipe published does not move without a person's words; fails_when=a word added to the term
    #   list or other SQL moves r14 for past quarters, and the job publishes "Kein Wert … hat sich geändert"; why_new=the job
    #   compared tables only, and "energiewende*" moves 433 of 2,664 rows of r14; seam=as above
    def test_a_moved_recipe_result_holds_the_release_until_it_is_named(self) -> None:
        moved = {**WORDS, "rows": [{"hits": 9}]}
        other, gone = ("Andere Ergebnisse veröffentlichter Auswertungen: r14-begriffe-quartal.", "Nicht mehr enthaltene Auswertungen: r14-begriffe-quartal.")
        for label, note, otherwise in (("term list", other, {"codebook_inputs": {**data_export.authored_inputs()["codebook_inputs"], "scripts/term_lists.json": "0" * 64}, "recipes": [moved]}),
                                 ("its SQL", other, {"recipes_hash": "0" * 64, "recipes": [{**moved, "sql": "SELECT 9 AS hits"}]}),
                                 ("dropped", gone, {"recipes_hash": "0" * 64, "recipes": []})):
            with self.subTest(label):
                self.publish_a_release(PUBLISHED)
                self.tools.exported_otherwise = otherwise
                code, output = self.main("run", "--publish")
                self.assertEqual((code, self.tools.steps()), (release_job.HELD, ["gate", "export"]), output)
                self.assertIn("r14-begriffe-quartal", (self.root / "report.md").read_text(encoding="utf-8"))
                draft = json.loads((self.root / "corrections-2027.01.18.json").read_text(encoding="utf-8"))
                self.assertEqual((draft["summary"], draft["notes"][-1]), ("", note))
                changes = self.work / "changes.json"
                for authored, expected in (({"summary": "Ein Wort mehr."}, release_job.HELD), ({**draft, "summary": "Ein Wort mehr."}, 0)):
                    changes.write_text(json.dumps(authored), encoding="utf-8")
                    code, output = self.main("run", "--changes", str(changes))
                    self.assertEqual(code, expected, output)

    # Value: protects=a person may name a moved recipe result by a correction entry of its file, and what they left out comes
    #   back alone; fails_when=only a note counts, or the second file asks again for what the first one named; why_new=the
    #   tests above name recipes in notes alone; seam=as above
    def test_a_correction_entry_names_its_recipe(self) -> None:
        self.publish_a_release(PUBLISHED)
        path = self.tools.published / "datenstand.json"
        other = {**WORDS, "id": "r15-begriffe-debatten", "file": "recipe-r15.csv"}
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "recipes": [WORDS, other]}), encoding="utf-8")
        moved = {**WORDS, "file": "recipe-r14-begriffe-quartal-2027.01.18.csv", "sql": "SELECT 9 AS hits", "rows": [{"hits": 9}]}
        self.tools.exported_otherwise = {"recipes_hash": "0" * 64, "recipes": [moved]}
        correction = {"table": moved["file"], "key": "2027-Q1", "column": "hits", "old": 8, "new": 9, "reason": "Ein Wort mehr."}
        authored = {"summary": "Ein Wort mehr.", "corrections": [correction]}
        changes = self.work / "changes.json"
        changes.write_text(json.dumps(authored), encoding="utf-8")
        code, output = self.main("run", "--changes", str(changes))
        self.assertEqual(code, release_job.HELD, output)
        asked = json.loads((self.root / "unnamed-2027.01.18.json").read_text(encoding="utf-8"))["notes"]
        self.assertEqual([note for note in asked if "r14" in note or "r15" in note], ["Nicht mehr enthaltene Auswertungen: r15-begriffe-debatten."])
        changes.write_text(json.dumps({**authored, "notes": asked}), encoding="utf-8")
        code, output = self.main("run", "--changes", str(changes))
        self.assertEqual(code, 0, output)

    # Value: protects=the job asks about a recipe only where its published result moved for a reason a person has to give;
    #   fails_when=another term list holds a recipe that reads no words, or reworded SQL with the same result holds the release;
    #   why_new=the tests above only hold; seam=moved_results
    def test_a_recipe_is_asked_about_only_when_its_sql_or_its_words_moved_it(self) -> None:
        before = {"codebook_inputs": {"scripts/term_lists.json": "old"}, "recipes": [WORDS]}
        other_words = {"codebook_inputs": {"scripts/term_lists.json": "new"}}
        speeches = {**WORDS, "sql": "SELECT hits FROM speeches"}
        nine = {"rows": [{"hits": 9}]}
        for label, was, now, expected in (
                ("other words", before, {**other_words, "recipes": [{**WORDS, **nine}]}, {WORDS["id"]: release_job.ANOTHER}),
                ("other words, a recipe without words", {**before, "recipes": [speeches]}, {**other_words, "recipes": [{**speeches, **nine}]}, {}),
                ("other words, the same result", before, {**other_words, "recipes": [WORDS]}, {}),
                ("other SQL, the same result", before, {**before, "recipes": [speeches]}, {})):
            with self.subTest(label):
                self.assertEqual(release_job.moved_results(was, now), expected)

    # Value: protects=a weekly release holds nothing for a recipe that only counted the new sittings; fails_when=another result
    #   of an unchanged recipe reads as a moved figure; why_new=as above; seam=as above
    def test_a_recipe_that_counts_new_sittings_holds_nothing(self) -> None:
        self.tools.exported_otherwise = {"recipes": [{**WORDS, "rows": [{"hits": 9}]}]}
        code, output = self.main("run")
        self.assertEqual((code, self.tools.steps()), (0, ["gate", "export", "release"]), output)

    # Value: protects=a changed export format reaches the readers with a person's description; fails_when=the release script
    #   refuses the draft and the job fails with an alert each Monday; why_new=the fakes never ran that script's rules;
    #   seam=as above, the person filling in the draft the job wrote
    def test_a_changed_format_holds_the_release_until_it_is_described(self) -> None:
        self.publish_a_release(GROWN)
        self.published_from_this_store()
        new_format = {"export_format": data_export.authored_inputs()["export_format"] + 1}
        here = tables(update_store.store_path(self.site))
        table = here[0]["name"]
        wider = [{**here[0], "columns": [*here[0]["columns"], {"name": "neu", "type": "TEXT"}]}, *here[1:], {"name": "neue_tabelle", "columns": []}]
        changes = self.work / "changes.json"
        for label, otherwise, asked in (
                ("the number alone", new_format, [("datenstand.json", None, "other")]),
                ("a table and a column", {**new_format, "tables": wider}, [("neue_tabelle", None, "table-added"), (table, "neu", "added")])):
            with self.subTest(label), mock.patch.object(data_export, "authored_inputs", return_value={**data_export.authored_inputs(), **new_format}):
                self.tools.exported_otherwise = otherwise
                self.tools.commit = label[0] * 40
                self.assertEqual(self.main("run", "--publish")[0], release_job.HELD)
                self.assertNotIn("release", self.tools.steps())
                alerts = len(self.tools.notices)
                self.assertEqual((self.main("run", "--publish")[0], len(self.tools.notices)), (0, alerts), "it asks once")
                draft = json.loads((self.root / "corrections-2027.01.18.json").read_text(encoding="utf-8"))
                self.assertEqual([(entry["table"], entry["column"], entry["change"]) for entry in draft["schema_changes"]], asked)
                filled = {**draft, "summary": "Neues Format.", "schema_changes": [{**entry, "description": "Neu."} for entry in draft["schema_changes"]]}
                for authored, expected in (({"summary": "Neues Format."}, release_job.HELD),
                                           *([({**filled, "schema_changes": filled["schema_changes"][:1]}, release_job.HELD)] if len(asked) > 1 else []),
                                           (filled, 0)):
                    changes.write_text(json.dumps(authored), encoding="utf-8")
                    code, output = self.main("run", "--changes", str(changes))
                    self.assertEqual(code, expected, output)
                self.tools.commands.clear()

    # Value: protects=what the export adds to a published Rede is counted in CHANGES.md; fails_when=a table that hangs on a
    #   Rede, such as `term_mentions`, is no addition to what was published; why_new=as above; seam=export_moves.compare
    def test_rows_added_to_a_published_rede_count_as_added(self) -> None:
        sides = []
        for name, words in (("old", ["Pflege"]), ("new", ["Pflege", "Pflegegrad"])):
            path = self.work / f"{name}.sqlite"
            with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE speeches (id TEXT PRIMARY KEY)")
                conn.execute("CREATE TABLE term_mentions (speech_id TEXT, word TEXT, hits INTEGER, PRIMARY KEY (speech_id, word))")
                conn.executemany("INSERT INTO speeches VALUES (?)", [("s1",), *([("s2",)] if name == "new" else [])])
                conn.executemany("INSERT INTO term_mentions VALUES ('s1', ?, 1)", [(word,) for word in words])
                if name == "new":
                    conn.execute("INSERT INTO term_mentions VALUES ('s2', 'Pflege', 1)")
            sides.append(path)
        self.assertEqual(export_moves.compare(*sides), export_moves.Changes([], {}, {"term_mentions": 1}))

    # Value: protects=one release for each completed Sitzungswoche; fails_when=a sitting of that week has no XML yet and the
    #   release goes out without it; why_new=docs/release-policy.md; seam=as above, the store's calendar naming the sitting
    def test_a_week_with_a_sitting_the_store_lacks_is_not_over(self) -> None:
        with contextlib.closing(persist_store.connect(update_store.store_path(self.site))) as conn, conn:
            conn.execute("INSERT INTO sittings(id, document_number, date) VALUES ('9', '21/113', '2026-03-06')")
        code, output = self.main("run", "--publish")
        self.assertEqual((code, self.tools.commands), (0, []), output)
        self.assertIn("21/113", output)
        with self.subTest("a sitting on the exclusion record holds nothing"):
            with contextlib.closing(persist_store.connect(update_store.store_path(self.site))) as conn, conn:
                conn.execute("INSERT INTO coverage_exclusions VALUES ('21/113', '2026-03-06', 'no_xml', '')")
            self.assertEqual(self.main("run")[0], 0)
            self.assertIn("release", self.tools.steps())

    # Value: protects=the store a published release was made from, and its receipt, stay for the review; fails_when=the next
    #   release takes their place; why_new=docs/release-policy.md, "Keep the folder and the receipt"; seam=as above
    def test_a_published_release_keeps_its_store_and_receipt(self) -> None:
        self.assertEqual(self.main("run", "--publish")[0], 0)
        kept = self.root / "releases/2027.01.18"
        self.tools.versions = {"2027.01.02", "2027.01.18"}
        with contextlib.closing(persist_store.connect(update_store.store_path(self.site))) as conn, conn:
            conn.execute("UPDATE mps SET title = 'Dr.'")
        for day in (25, 26):  # the first try is not published, so the second takes its place
            self.assertEqual(self.main("run", now=MONDAY.replace(day=day))[0], 0)
        self.assertTrue((kept / "gate.json").is_file() and update_store.store_path(kept / "site").is_file())
        self.assertEqual({path.name for path in (self.root / "releases").iterdir()}, {"2027.01.18", "2027.01.26"})

    # Value: protects=the store is checked once, by the update that made it, and only that store at that commit; fails_when=
    #   the receipt of another store, another commit or a failed gate passes for this one, or a fitting one is not used;
    #   why_new=/open-pr found no test for it; seam=as above, with a receipt in the update's place
    def test_the_receipt_of_the_update_serves_only_the_store_and_commit_it_names(self) -> None:
        receipt = self.site.parent / "store-update/gate.json"
        receipt.parent.mkdir(exist_ok=True)
        fits = {"checks": {"all_passed": True}, "store_sha256": digest(update_store.store_path(self.site)), "commit": "a" * 40, "today": "2027-01-15"}
        for label, made, steps in (("fits", fits, ["export", "release"]),
                                   ("another store", {**fits, "store_sha256": "0" * 64}, ["gate", "export", "release"]),
                                   ("another commit", {**fits, "commit": "b" * 40}, ["gate", "export", "release"]),
                                   ("a failed gate", {**fits, "checks": {"all_passed": False}}, ["gate", "export", "release"]),
                                   ("malformed", [], ["gate", "export", "release"])):
            with self.subTest(label):
                self.tools.commands.clear()
                receipt.write_text(json.dumps(made), encoding="utf-8")
                code, output = self.main("run")
                self.assertEqual((code, self.tools.steps()), (0, steps), output)
                self.assertEqual(self.tools.option("export", "--today"), "2027-01-15" if label == "fits" else "2027-01-18")

    # Value: protects=the reasons a person has filled in survive a further run; fails_when=the run writes its new list over
    #   them; why_new=/open-pr found no test for it; seam=as above
    def test_a_filled_in_list_is_kept_when_the_job_writes_a_new_one(self) -> None:
        self.publish_a_release({"21/110": [("R1", "SPD", 90, None)]})
        self.assertEqual(self.main("run")[0], release_job.HELD)
        (self.root / "corrections-2027.01.18.json").write_text("meine Gründe", encoding="utf-8")
        self.tools.commit = "b" * 40  # another commit, so the job looks again
        self.assertEqual(self.main("run")[0], release_job.HELD)
        self.assertEqual((self.root / "corrections-2027.01.18.old.json").read_text(encoding="utf-8"), "meine Gründe")
        self.assertTrue(json.loads((self.root / "corrections-2027.01.18.json").read_text(encoding="utf-8"))["corrections"])

    # Value: protects=the release holds the store whose hash the run took; fails_when=a store replaced before the copy goes on
    #   under the old hash; why_new=/open-pr found no test for it; seam=as above, the copy changing the store
    def test_a_store_that_changes_while_the_run_begins_stops_it(self) -> None:
        clone = update_store.clone_site

        def changed(site, target):
            clone(site, target)
            with contextlib.closing(persist_store.connect(update_store.store_path(target))) as conn, conn:
                conn.execute("UPDATE mps SET title = 'Dr.'")

        with mock.patch.object(update_store, "clone_site", changed):
            code, output = self.main("run", "--publish")
        self.assertEqual((code, self.tools.commands), (2, []), output)
        self.assertIn("the store changed", self.tools.notices[0])

    # Value: protects=the comparison reads the release GitHub holds; fails_when=a cached file that was cut short stops every
    #   later run, or is compared; why_new=only the manifest's presence was looked at; seam=as above
    def test_a_damaged_download_is_fetched_again(self) -> None:
        self.assertEqual(self.main("run")[0], 0)
        next((self.root / "published").rglob("*.sqlite.gz")).write_bytes(b"")
        code, output = self.main("run")
        self.assertEqual((code, self.tools.downloads), (0, 2), output)
        with self.subTest("a release that arrives damaged is not compared"):
            for archive in (self.tools.published, next((self.root / "published").iterdir())):
                next(archive.glob("*.sqlite.gz")).write_bytes(b"")
            self.tools.commands.clear()
            code, output = self.main("run")
            self.assertEqual((code, self.tools.commands), (2, []), output)
            self.assertIn("is not the one its manifest names", output)

    # Value: protects=the drafted changelog says that no published value changed only when none did; fails_when=a Rede keeps
    #   its length and gets another text or page, and the job publishes "Kein Wert … hat sich geändert"; why_new=the job
    #   compared counts and totals only; seam=as above, with the published SQLite holding another page
    def test_a_moved_value_no_figure_shows_holds_the_release_too(self) -> None:
        self.publish_a_release(PUBLISHED, "UPDATE speeches SET page = '12A'")
        code, output = self.main("run", "--publish")
        self.assertEqual(code, release_job.HELD, output)
        self.assertNotIn("publish", self.tools.steps())
        self.assertIn("speeches speech-p-21/110-R1, page: '12A' -> None", (self.root / "report.md").read_text(encoding="utf-8"))

    # Value: protects=what goes on after a sitting is told to the reader and holds nothing; fails_when=a Vorgang that moved on
    #   stops every weekly release, or changes without a word in CHANGES.md; why_new=as above; seam=as above
    def test_what_goes_on_after_a_sitting_is_a_note_of_the_draft(self) -> None:
        self.publish_a_release(PUBLISHED, "UPDATE mps SET title = 'Dr.'")
        code, output = self.main("run")
        self.assertEqual(code, 0, output)
        drafted = json.loads(Path(self.tools.option("release", "--changes")).read_text(encoding="utf-8"))
        self.assertEqual(drafted["notes"], ["Fortgeschrieben, weil diese Angaben den Stand der Veröffentlichung zeigen: `mps` (1 Zeile)."])

    # Value: protects=what the release script says --publish would refuse holds the release; fails_when=the job reads exit
    #   0 of the dry run as a pass; why_new=a dry run exits 0 on those lines by design; seam=as above
    def test_a_dry_run_that_names_a_refusal_holds_the_release(self) -> None:
        self.tools.refusals = "--publish would refuse: 1 vote link is unreviewed.\n"
        code, output = self.main("run", "--publish")
        self.assertEqual(code, release_job.HELD, output)
        self.assertNotIn("publish", self.tools.steps())
        self.assertIn("1 vote link is unreviewed", (self.root / "report.md").read_text(encoding="utf-8"))
        with self.subTest("the same refusal is announced once"):
            self.assertEqual((self.main("run", "--publish")[0], len(self.tools.notices)), (release_job.HELD, 1))
        with self.subTest("a refusal that has passed, such as GitHub being away, holds nothing"):
            self.tools.refusals = ""
            self.assertEqual(self.main("run", "--publish")[0], 0)
            self.assertIn("publish", self.tools.steps())

    # Value: protects=no release without a reason, and never the first one; fails_when=the job cuts a release of an
    #   unchanged store every week, one in the middle of a Sitzungswoche, or the first release; why_new=release policy, one
    #   main release per completed Sitzungswoche, and the first by hand; seam=as above
    def test_a_release_that_is_not_due_runs_nothing(self) -> None:
        def unchanged():
            self.publish_a_release(GROWN)
            self.published_from_this_store()

        for label, prepare, said in (("no release yet", lambda: self.tools.versions.clear(), "the first release is made by hand"),
                                     ("the store is the published one", unchanged, "holds nothing new")):
            with self.subTest(label):
                prepare()
                code, output = self.main("run", "--publish")
                self.assertEqual((code, self.tools.commands, self.tools.notices), (0, [], []), output)
                self.assertIn(said, output)
        with self.subTest("the Sitzungswoche is not over"):
            self.publish_a_release(PUBLISHED)
            code, output = self.main("run", "--publish", now=datetime(2026, 3, 5, 7, 0, tzinfo=timezone.utc))  # the fixture's sittings are of 2026-03-04
            self.assertEqual((code, self.tools.commands, self.tools.notices), (0, [], []), output)
            self.assertIn("is not over", output)

    # Value: protects=a failed step reaches a person; fails_when=an unattended failure stays in a log file; why_new=TODOS
    #   asks for an alert; seam=as above, each step failing once
    def test_a_failed_step_sends_an_alert_and_publishes_nothing(self) -> None:
        for step in ("gate", "export", "release"):
            with self.subTest(step):
                self.publish_a_release(PUBLISHED)
                self.tools.exit_codes = {step: 1}
                code, output = self.main("run", "--publish")
                self.assertEqual(code, 2, output)
                self.assertNotIn("publish", self.tools.steps())
                self.assertIn("failed", self.tools.notices[0])
        with self.subTest("publish"):
            self.publish_a_release(PUBLISHED)
            self.tools.exit_codes = {"publish": 1}
            self.assertEqual(self.main("run", "--publish")[0], 2)
            self.assertIn("may have left", self.tools.notices[0])

    # Value: protects=the daily update and the release never work on one store at a time, and no week is lost when both start as
    #   the Mac wakes; fails_when=the release clones a store that is being replaced, or gives up without a word; why_new=two
    #   jobs, one site directory; seam=the update's own run lock
    def test_it_waits_for_a_running_update(self) -> None:
        with update_store.Update(self.site, self.tools, MONDAY).locked():
            code, output = self.main("run")
            self.assertEqual((code, self.tools.commands, len(self.tools.notices)), (2, [], 1), output)
            self.assertIn("another run is at work", output)
        update = contextlib.ExitStack()
        update.enter_context(update_store.Update(self.site, self.tools, MONDAY).locked())
        self.tools.on_wait = update.close
        code, output = self.main("run")
        self.assertEqual((code, self.tools.steps()), (0, ["gate", "export", "release"]), output)

    # Value: protects=a clone is one state of the store; fails_when=a build by hand writes while the release copies; why_new=
    #   only the update's lock was taken; seam=the store's writer lock
    def test_a_build_at_work_on_the_store_stops_the_release(self) -> None:
        with person_registry.writer_lock(update_store.store_path(self.site)):
            code, output = self.main("run")
        self.assertEqual((code, self.tools.commands), (2, []), output)
        self.assertIn("Another writer", self.tools.notices[0])

    # Value: protects=the job exists only after `schedule`, publishes only when that call said --publish, runs origin/main's
    #   code and finds gh under launchd's bare PATH; fails_when=a default turns publishing on, or the first unattended run
    #   dies on a missing gh; why_new=TODOS; seam=main with launchctl faked and LaunchAgents in a scratch directory
    def test_the_schedule_publishes_only_when_told_to(self) -> None:
        code_dir = self.site.parent / "store-update/code"
        with mock.patch.object(release_job, "LAUNCH_AGENTS", self.work / "agents"), mock.patch.object(release_job.shutil, "which", return_value="/opt/x/bin/gh"):
            self.tools.system = mock.Mock(return_value=(0, ""))
            code, output = self.main("schedule")
            self.assertEqual(code, 2, output)
            self.assertIn("update_store.py schedule", output)
            self.assertFalse((self.work / "agents").exists())
            (code_dir / "scripts").mkdir(parents=True)
            (code_dir / "scripts/release_job.py").touch()
            for extra, publishes in ((), False), (("--publish",), True):
                self.assertEqual(self.main("schedule", *extra)[0], 0)
                plist = plistlib.loads((self.work / "agents" / f"{release_job.JOB_LABEL}.plist").read_bytes())
                self.assertEqual("--publish" in plist["ProgramArguments"][-1], publishes)
                self.assertIn(str(code_dir / "scripts/release_job.py"), plist["ProgramArguments"][-1])
                self.assertIn(f"[ -f {code_dir / 'scripts/release_job.py'} ] &&", plist["ProgramArguments"][-1])  # Python's exit code for a missing script reads as handled
                self.assertIn("/opt/x/bin", plist["EnvironmentVariables"]["PATH"].split(":"))
                self.assertEqual(plist["StartCalendarInterval"], {"Weekday": 1, "Hour": 7, "Minute": 0})
            self.assertEqual(self.main("unschedule")[0], 0)
            self.assertEqual(list((self.work / "agents").iterdir()), [])

    # Value: protects=whoever turns the job on learns when it is not on; fails_when=a missing gh or a refusal of launchd ends
    #   in "every Monday", or setting it up stops a run at work; why_new=/open-pr found no test for it; seam=as above
    def test_a_schedule_that_did_not_take_says_so(self) -> None:
        script = self.site.parent / "store-update/code/scripts/release_job.py"
        script.parent.mkdir(parents=True)
        script.touch()
        self.tools.system = mock.Mock(return_value=(5, "Input/output error"))
        with mock.patch.object(release_job, "LAUNCH_AGENTS", self.work / "agents"), mock.patch.object(release_job.shutil, "which") as which:
            which.return_value = None
            code, output = self.main("schedule")
            self.assertEqual((code, self.tools.system.called), (2, False), output)
            self.assertIn("gh is not on the PATH", output)
            which.return_value = "/opt/x/bin/gh"
            with update_store.Update(self.site, self.tools, MONDAY).locked():
                code, output = self.main("schedule")
            self.assertEqual((code, self.tools.system.called), (2, False), output)
            code, output = self.main("schedule")
            self.assertEqual(code, 2, output)
            self.assertIn("launchd did not take the job", output)
            self.assertNotIn("every Monday", output)


if __name__ == "__main__":
    unittest.main()
