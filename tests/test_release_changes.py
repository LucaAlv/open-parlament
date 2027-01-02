"""The public data changelog of a release: changes.json and CHANGES.md."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _support  # noqa: F401
import release_changes as rc
from data_manifest import EXPORT_FORMAT


def manifest(**overrides):
    base = {
        "export_format": 10,
        "store_schema": 12,
        "key_version": 3,
        "schema_hash": "a" * 64,
        "total_rows": 1000,
        "protocols": {"count": 285, "first": "18/1", "last": "21/84", "from": "2013-10-22", "to": "2025-11-06"},
        "votes": {"count": 400, "members": 250000},
        "withheld_reden": [],
        "withheld_beitraege": [],
        "withheld_nested_reden": [],
        "tables": [{"name": "votes", "columns": [{"name": "result_source", "codes": ["official"]}, {"name": "yes_count"}]}],
    }
    base.update(overrides)
    return base


AUTHORED = {
    "summary": "Sitzungen 21/85 bis 21/90 ergänzt; zwei Abstimmungsergebnisse korrigiert.",
    "schema_changes": [],
    "coverage_added": [{"description": "Plenarprotokolle 21/85 bis 21/90 der 21. Wahlperiode"}],
    "corrections": [
        {"table": "votes", "key": "v-4711", "column": "yes_count", "old": 301, "new": 310, "reason": "Endgültiges Ergebnis statt vorläufigem Ergebnis"}
    ],
    "notes": ["Hinweis"],
}


class InitialReleaseTests(unittest.TestCase):
    # Value: protects=the first release says it is the first and names no corrections or deltas; fails_when=an initial changelog carries a previous version, old values or an empty summary; why_new=no changelog existed; seam=assemble; no_claim=Markdown layout
    def test_initial_release_changes(self) -> None:
        changes = rc.assemble(version="2026.11.01", released=date(2026, 11, 1), manifest=manifest(), previous_manifest=None, authored=None)
        self.assertEqual(changes["changes_format"], rc.CHANGES_FORMAT)
        self.assertEqual(changes["version"], "2026.11.01")
        self.assertEqual(changes["tag"], "data-2026.11.01")
        self.assertEqual(changes["released"], "2026-11-01")
        self.assertTrue(changes["initial_release"])
        self.assertIsNone(changes["previous_version"])
        self.assertEqual(changes["summary"], "Erste Veröffentlichung.")
        self.assertEqual((changes["schema_changed"], changes["schema_changes"], changes["corrections"], changes["coverage_added"]), (False, [], [], []))
        self.assertEqual(changes["coverage"]["protocols"], {"old": None, "new": 285})
        self.assertEqual(changes["export_format"], 10)
        self.assertEqual(json.loads(json.dumps(changes)), changes)

    def test_an_initial_release_has_nothing_to_correct_or_migrate(self) -> None:
        for key, value in (("corrections", AUTHORED["corrections"]), ("schema_changes", [{"table": "t", "column": None, "change": "added", "description": "d"}])):
            with self.subTest(key=key), self.assertRaisesRegex(rc.ChangesError, "initial release"):
                rc.assemble(version="2026.11.01", released=date(2026, 11, 1), manifest=manifest(), previous_manifest=None, authored={"summary": "x", key: value})

    def test_an_initial_release_may_carry_its_own_summary(self) -> None:
        changes = rc.assemble(version="2026.11.01", released=date(2026, 11, 1), manifest=manifest(), previous_manifest=None, authored={"summary": "Erste Veröffentlichung mit WP 18 bis 21."})
        self.assertEqual(changes["summary"], "Erste Veröffentlichung mit WP 18 bis 21.")


class LaterReleaseTests(unittest.TestCase):
    def assemble(self, new=None, old=None, authored=AUTHORED, version="2026.11.08"):
        return rc.assemble(
            version=version,
            released=date(2026, 11, 8),
            manifest=new or manifest(protocols={"count": 291, "first": "18/1", "last": "21/90", "from": "2013-10-22", "to": "2025-11-20"}),
            previous_manifest={**manifest(), "tag": "2026.11.01"} if old is None else old,
            authored=copy.deepcopy(authored),
        )

    # Value: protects=a later release takes its previous version from the previous manifest and derives the coverage delta itself; fails_when=the delta is authored by hand, the old value is the new one, or the previous version is missing; why_new=a cited figure must be checkable against the release before it; seam=assemble; no_claim=authored text
    def test_coverage_delta_comes_from_the_two_manifests(self) -> None:
        changes = self.assemble()
        self.assertFalse(changes["initial_release"])
        self.assertEqual(changes["previous_version"], "2026.11.01")
        self.assertEqual(changes["coverage"]["protocols"], {"old": 285, "new": 291})
        self.assertEqual(changes["coverage"]["last_protocol"], {"old": "21/84", "new": "21/90"})
        self.assertEqual(changes["coverage"]["votes"], {"old": 400, "new": 400})
        self.assertEqual(changes["corrections"], AUTHORED["corrections"])
        self.assertFalse(changes["schema_changed"])

    # Value: protects=a schema change is detected from the manifests and the release is refused until the changelog calls it out; fails_when=a changed export_format, store_schema, key_version or schema_hash passes with an empty schema_changes; why_new=a schema change breaks every downstream reader and must be explicit; seam=assemble; no_claim=wording
    def test_a_detected_schema_change_must_be_called_out(self) -> None:
        for key, value in (("export_format", 11), ("store_schema", 13), ("key_version", 4), ("schema_hash", "b" * 64)):
            with self.subTest(key=key):
                new = manifest(**{key: value}, protocols={"count": 291, "first": "18/1", "last": "21/90", "from": "2013-10-22", "to": "2025-11-20"})
                with self.assertRaisesRegex(rc.ChangesError, f"schema.*{key}"):
                    self.assemble(new=new)
                called_out = {**AUTHORED, "schema_changes": [{"table": "votes", "column": "yes_count", "change": "meaning", "description": "zählt anders"}]}
                changes = self.assemble(new=new, authored=called_out)
                self.assertTrue(changes["schema_changed"])
                self.assertEqual(changes["detected"][key], {"old": manifest()[key], "new": value})

    # Value: protects=every correction states table, key, column, old value, new value and reason, and a correction that changes nothing is refused; fails_when=a correction without a reason, without old/new, with old == new or with an unknown field is accepted; why_new=the changelog is what lets a researcher check a cited figure; seam=assemble; no_claim=that the old value was ever published
    def test_corrections_are_type_checked(self) -> None:
        good = AUTHORED["corrections"][0]
        bad = {
            "no reason": {k: v for k, v in good.items() if k != "reason"},
            "empty reason": {**good, "reason": "  "},
            "no old": {k: v for k, v in good.items() if k != "old"},
            "no new": {k: v for k, v in good.items() if k != "new"},
            "unchanged": {**good, "new": good["old"]},
            "unknown field": {**good, "oops": 1},
            "table not text": {**good, "table": 5},
            "old is a list": {**good, "old": [1]},
            "not an object": "votes.yes_count",
        }
        for label, correction in bad.items():
            with self.subTest(label), self.assertRaises(rc.ChangesError):
                self.assemble(authored={**AUTHORED, "corrections": [correction]})
        self.assemble(authored={**AUTHORED, "corrections": [{**good, "old": None, "new": "x"}]})

    def test_authored_file_shape_is_checked(self) -> None:
        for label, authored in (
            ("no summary", {k: v for k, v in AUTHORED.items() if k != "summary"}),
            ("blank summary", {**AUTHORED, "summary": " "}),
            ("unknown key", {**AUTHORED, "extra": 1}),
            ("coverage_added not a list", {**AUTHORED, "coverage_added": "WP 21"}),
            ("coverage entry without description", {**AUTHORED, "coverage_added": [{}]}),
            ("notes not text", {**AUTHORED, "notes": [1]}),
            ("schema change without description", {**AUTHORED, "schema_changes": [{"table": "t", "column": None, "change": "added"}]}),
            ("unknown schema change kind", {**AUTHORED, "schema_changes": [{"table": "t", "column": None, "change": "tweaked", "description": "d"}]}),
            ("not an object", ["x"]),
        ):
            with self.subTest(label), self.assertRaises(rc.ChangesError):
                self.assemble(authored=authored)
        with self.assertRaisesRegex(rc.ChangesError, "needs a changes file"):
            self.assemble(authored=None)

    def test_the_previous_manifest_must_be_an_earlier_version(self) -> None:
        with self.assertRaisesRegex(rc.ChangesError, "not earlier"):
            self.assemble(old={**manifest(), "tag": "2026.11.08"})
        with self.assertRaisesRegex(rc.ChangesError, "not earlier"):
            self.assemble(old={**manifest(), "tag": "2026.11.09"})
        self.assemble(version="2026.11.01.2", old={**manifest(), "tag": "2026.11.01"})
        with self.assertRaisesRegex(rc.ChangesError, "release version"):
            self.assemble(old={**manifest(), "tag": "local"})


class SchemaChangeWithoutManifestDeltaTests(unittest.TestCase):
    # Value: protects=an authored schema change that moved no manifest field (a change of meaning) renders without a dangling "Geändert laut Manifest: ." sentence in the public CHANGES.md; fails_when=the manifest sentence is printed whenever schema_changes is non-empty; why_new=/ship review 2026-10-31 (QA probes 004/005) reproduced the broken line; seam=none; no_claim=wording of the other sections
    def test_a_change_of_meaning_renders_no_empty_manifest_sentence(self) -> None:
        changes = rc.assemble(
            version="2026.11.08",
            released=date(2026, 11, 8),
            manifest=manifest(),
            previous_manifest={**manifest(), "tag": "2026.11.01"},
            authored={**AUTHORED, "schema_changes": [{"table": "votes", "column": None, "change": "meaning", "description": "Zählt jetzt nur endgültige Ergebnisse"}]},
        )
        text = rc.render_markdown(changes)
        self.assertIn("- `votes` (meaning): Zählt jetzt nur endgültige Ergebnisse", text)
        self.assertNotIn("Geändert laut Manifest", text)


class RenderTests(unittest.TestCase):
    def changes(self):
        return rc.assemble(
            version="2026.11.08",
            released=date(2026, 11, 8),
            manifest=manifest(export_format=11, tables=[{"name": "votes", "columns": [{"name": "result_source", "codes": ["official"]}, {"name": "yes_count"}, {"name": "inverted"}]}],
                              protocols={"count": 291, "first": "18/1", "last": "21/90", "from": "2013-10-22", "to": "2025-11-20"}),
            previous_manifest={**manifest(), "tag": "2026.11.01"},
            authored={
                **AUTHORED,
                "schema_changes": [{"table": "votes", "column": "inverted", "change": "added", "description": "Neue Spalte"}],
                "corrections": [{**AUTHORED["corrections"][0], "reason": "a | b\nc"}],
            },
        )

    # Value: protects=CHANGES.md shows the version, schema change, coverage delta and each correction's old value, new value and reason, and survives pipes and newlines in text; fails_when=a section is missing or a pipe breaks the correction table; why_new=the page and the release carry this text; seam=render_markdown; no_claim=exact wording
    def test_markdown_states_every_part_of_the_changelog(self) -> None:
        text = rc.render_markdown(self.changes())
        for part in ("Version 2026.11.08", "data-2026.11.08", "Vorherige Version: 2026.11.01", "Schemaänderung", "votes", "inverted", "Neue Spalte",
                     "Plenarprotokolle", "285", "291", "Korrekturen", "v-4711", "yes_count", "301", "310"):
            self.assertIn(part, text)
        self.assertIn("a \\| b c", text)
        self.assertEqual(rc.render_markdown(self.changes()), text)

    def test_initial_markdown_says_so_and_has_no_corrections_table(self) -> None:
        text = rc.render_markdown(rc.assemble(version="2026.11.01", released=date(2026, 11, 1), manifest=manifest(), previous_manifest=None, authored=None))
        self.assertIn("Erste Veröffentlichung", text)
        self.assertNotIn("| Tabelle |", text)
        self.assertIn("Keine Korrekturen", text)

    # Value: protects=the notes of every GitHub release tell a person named in the data how to ask for a correction or erasure without writing in public (ADR 0003, 2026-12-14, condition 2); fails_when=a release's CHANGES.md drops the confidential form or points at public Issues instead; why_new=the only contact named before was an Impressum that does not exist until the site is live; seam=render_markdown; no_claim=that GitHub keeps the form reachable
    def test_every_release_names_the_confidential_route(self) -> None:
        first = rc.assemble(version="2026.11.01", released=date(2026, 11, 1), manifest=manifest(), previous_manifest=None, authored=None)
        for name, changes in (("first", first), ("later", self.changes())):
            with self.subTest(release=name):
                section = rc.render_markdown(changes).split("## Vertrauliche Anfragen\n")[1]
                self.assertIn("(https://github.com/LucaAlv/open-parlament/security/advisories/new)", section)
                for right in ("Auskunft", "Berichtigung", "Löschung", "Widerspruch"):
                    self.assertIn(right, section)
                self.assertIn("kein öffentliches Issue", section)
                self.assertIn("GitHub-Konto", section)
                self.assertIn("[info-open-parlament@proton.me](mailto:info-open-parlament@proton.me)", section)


class WithheldListTests(unittest.TestCase):
    """P2 (ADR 0005, D5/D9): the cap and the changelog read the manifest's
    withheld list, so the list must be there and well formed."""

    UNIT = {"document_number": "18/7", "rede_id": "R1", "reason": "reviewed", "would_be": "speech"}

    def assemble(self, current, previous):
        return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=current,
                           previous_manifest=previous, authored={"summary": "Test."})

    # Value: protects=a current manifest without a usable withheld list is refused, never read as "none withheld"; fails_when=withheld_changes reads a missing, null or malformed list as []; why_new=P2 (Codex at PR 2's ship); seam=assemble
    def test_a_current_manifest_needs_a_well_formed_list(self) -> None:
        previous = manifest(tag="2026.11.01", export_format=EXPORT_FORMAT)
        cases = {
            "absent": {k: v for k, v in manifest(export_format=EXPORT_FORMAT).items() if k != "withheld_reden"},
            "null": manifest(export_format=EXPORT_FORMAT, withheld_reden=None),
            "an object": manifest(export_format=EXPORT_FORMAT, withheld_reden={"18/7": "R1"}),
            "an entry that is no object": manifest(export_format=EXPORT_FORMAT, withheld_reden=["18/7 R1"]),
            "a blank rede_id": manifest(export_format=EXPORT_FORMAT, withheld_reden=[{**self.UNIT, "rede_id": " "}]),
            "a reason that is no text": manifest(export_format=EXPORT_FORMAT, withheld_reden=[{**self.UNIT, "reason": 3}]),
            "a duplicate": manifest(export_format=EXPORT_FORMAT, withheld_reden=[self.UNIT, dict(self.UNIT)]),
        }
        # The manifest being released carries each unit's would_be whatever its export_format: no manifest
        # without it was ever published (TODOS "Store gate: compare each stored withheld_units.would_be").
        without = {k: v for k, v in self.UNIT.items() if k != "would_be"}
        cases["no would_be"] = manifest(export_format=EXPORT_FORMAT, withheld_reden=[without])
        cases["a blank would_be"] = manifest(export_format=EXPORT_FORMAT, withheld_reden=[{**self.UNIT, "would_be": " "}])
        for label, current in cases.items():
            with self.subTest(label), self.assertRaisesRegex(rc.ChangesError, "withheld_reden"):
                self.assemble(current, previous)
        for label, entry in (("no would_be", without), ("a blank would_be", {**self.UNIT, "would_be": " "})):
            with self.subTest(f"{label}, format 17"), self.assertRaisesRegex(rc.ChangesError, r"withheld_reden\[0\]\.would_be"):
                self.assemble(manifest(export_format=17, withheld_reden=[entry]),
                              manifest(tag="2026.11.01", export_format=17, withheld_reden=[]))
        with self.subTest("initial release"), self.assertRaisesRegex(rc.ChangesError, "withheld_reden"):
            rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=cases["absent"],
                        previous_manifest=None, authored=None)

    # Value: protects=a previous manifest of format 17 or later must carry its list; an older one held none; fails_when=a stripped previous list makes every withheld Rede read as newly added, or an old one is refused; why_new=P2; seam=assemble
    def test_a_previous_manifest_needs_its_list_from_format_17(self) -> None:
        stripped = {k: v for k, v in manifest(tag="2026.11.01").items() if k != "withheld_reden"}
        for label, fmt in (("format 17", 17), ("format 18", 18), ("a format that is no integer", "17")):
            with self.subTest(label), self.assertRaisesRegex(rc.ChangesError, "previous manifest .*withheld_reden"):
                self.assemble(manifest(export_format=fmt, withheld_reden=[self.UNIT]), {**stripped, "export_format": fmt})
        changes = self.assemble(manifest(export_format=16, withheld_reden=[self.UNIT]), {**stripped, "export_format": 16})
        self.assertEqual((changes["withheld_reden_added"], changes["withheld_reden_released"]), ([self.UNIT], []))

    # Value: protects=a previous manifest written before would_be was listed (export format 36 or earlier) or a
    #   build summary's store row that carries no export_format still assembles, and a key whose previous entry has no
    #   would_be is in no would_be change; a present one must still be text; fails_when=the previous manifest is read
    #   as strictly as the current one, or an absent would_be reads as a change; why_new=would_be in the manifest;
    #   seam=assemble; no_claim=a previous manifest from format 37 on (test_a_previous_manifest_needs_would_be_from_format_37)
    def test_a_previous_manifest_may_lack_would_be(self) -> None:
        without = {k: v for k, v in self.UNIT.items() if k != "would_be"}
        current = manifest(export_format=36, withheld_reden=[self.UNIT])
        changes = self.assemble(current, manifest(tag="2026.11.01", export_format=36, withheld_reden=[without]))
        self.assertEqual(changes["withheld_would_be_changed"], [])
        self.assertEqual((changes["withheld_reden_added"], changes["withheld_reden_released"]), ([], []))
        changes = self.assemble(current, manifest(tag="2026.11.01", export_format=36,
                                                  withheld_reden=[{**self.UNIT, "would_be": None}]))
        self.assertEqual(changes["withheld_would_be_changed"], [])
        # A store row of the build summary carries no export_format, and a schema-18 store has no would_be.
        unformatted = {k: v for k, v in manifest(withheld_reden=[self.UNIT]).items() if k != "export_format"}
        changes = self.assemble(unformatted, {**unformatted, "tag": "2026.11.01", "withheld_reden": [{**self.UNIT, "would_be": None}]})
        self.assertEqual(changes["withheld_would_be_changed"], [])
        with self.assertRaisesRegex(rc.ChangesError, r"previous manifest withheld_reden\[0\]\.would_be"):
            self.assemble(current, manifest(tag="2026.11.01", export_format=36,
                                            withheld_reden=[{**self.UNIT, "would_be": ""}]))

    # Value: protects=a previous manifest of export format 37 or later must give each withheld_reden entry its would_be; an
    #   older one may lack it; fails_when=a damaged format-37 previous manifest passes and a reclassification goes
    #   unlisted in CHANGES.md, or a format-36 one is refused; why_new=TODOS "A previous manifest may omit would_be at any
    #   export format"; seam=assemble
    def test_a_previous_manifest_needs_would_be_from_format_37(self) -> None:
        without = {k: v for k, v in self.UNIT.items() if k != "would_be"}
        for label, fmt in (("format 37", 37), ("format 38", 38), ("a format that is no integer", "37")):
            with self.subTest(label), self.assertRaisesRegex(rc.ChangesError, r"previous manifest withheld_reden\[0\]\.would_be"):
                self.assemble(manifest(export_format=fmt, withheld_reden=[self.UNIT]),
                              manifest(tag="2026.11.01", export_format=fmt, withheld_reden=[without]))


class NestedListTests(unittest.TestCase):
    """The nested Reden that count as withheld Reden (ADR 0005): whether a list is there, and well formed."""

    TURN = {"document_number": "18/7", "rede_id": "R1", "marker": 2}
    NOT_KNOWN = "- Änderungen nicht bekannt: Das Manifest der vorherigen Version führt diese Liste nicht."
    SCHEMA = {"summary": "Test.", "schema_changes": [
        {"table": "votes", "column": None, "change": "meaning", "description": "x"}]}

    def assemble(self, current, previous):
        return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=current,
                           previous_manifest=previous, authored=self.SCHEMA if previous else None)

    @staticmethod
    def without_list(**overrides):
        return {k: v for k, v in manifest(**overrides).items() if k != "withheld_nested_reden"}

    # Value: protects=a previous manifest from before the list (export format 39) did not say which nested Reden counted,
    #   so the changes are null and CHANGES.md says they are not known; fails_when=the missing list reads as "none", and
    #   every nested Rede of the release reads as newly counted, or as "nothing changed"; why_new=item 14; seam=assemble
    def test_a_previous_manifest_before_the_list_gives_not_known(self) -> None:
        changes = self.assemble(manifest(export_format=40, withheld_nested_reden=[self.TURN]),  # pregate-literal: EXPORT_FORMAT=40 the first format with the list, the input under test
                                self.without_list(tag="2026.11.01", export_format=39))  # pregate-literal: EXPORT_FORMAT=39 the last format before the list, the input under test
        self.assertIsNone(changes["withheld_nested_reden_added"])
        self.assertIsNone(changes["withheld_nested_reden_removed"])
        self.assertIn(f"\nReden anderer Redner in zurückgehaltenen Einheiten (siehe withheld_turns):\n\n{self.NOT_KNOWN}\n",
                      rc.render_markdown(changes))

    # Value: protects=a manifest of export format 40 or later, current or previous, must carry the list; an export_format
    #   that is no integer excuses nothing; fails_when=a damaged manifest ships as "not known" or as "none";
    #   why_new=item 14; seam=assemble
    def test_a_manifest_needs_the_list_from_format_40(self) -> None:
        for fmt in (40, 45,  # pregate-literal: EXPORT_FORMAT=40 the first format with the list, the input under test
                    "39"):  # pregate-literal: EXPORT_FORMAT=39 the last format before the list, the input under test
            for label, lacking in (("absent", self.without_list(export_format=fmt)),
                                   ("null", manifest(export_format=fmt, withheld_nested_reden=None))):
                with self.subTest(f"previous, {label}", fmt=fmt), \
                        self.assertRaisesRegex(rc.ChangesError, "the previous manifest .*withheld_nested_reden"):
                    self.assemble(manifest(export_format=fmt), {**lacking, "tag": "2026.11.01"})
                with self.subTest(f"current, {label}", fmt=fmt), \
                        self.assertRaisesRegex(rc.ChangesError, "the manifest .*withheld_nested_reden"):
                    self.assemble(lacking, manifest(tag="2026.11.01", export_format=fmt))

    # Value: protects=a present list is well formed whatever the export format, in either manifest; fails_when=a blank
    #   key, a marker that is text or true, or a doubled key passes into the changelog; why_new=item 14; seam=assemble
    def test_a_malformed_list_is_refused_in_either_manifest(self) -> None:
        cases = {
            "an object": {"18/7": "R1"},
            "an entry that is no object": ["18/7 R1"],
            "a blank document_number": [{**self.TURN, "document_number": " "}],
            "a rede_id that is no text": [{**self.TURN, "rede_id": 3}],
            "no marker": [{k: v for k, v in self.TURN.items() if k != "marker"}],
            "a marker that is text": [{**self.TURN, "marker": "2"}],
            "a marker that is true": [{**self.TURN, "marker": True}],
            "a duplicate": [self.TURN, dict(self.TURN)],
        }
        for label, turns in cases.items():
            for fmt in (39,  # pregate-literal: EXPORT_FORMAT=39 the last format before the list, the input under test
                        40):  # pregate-literal: EXPORT_FORMAT=40 the first format with the list, the input under test
                with self.subTest(f"previous, {label}", fmt=fmt), \
                        self.assertRaisesRegex(rc.ChangesError, "the previous manifest .*withheld_nested_reden"):
                    self.assemble(manifest(export_format=fmt),
                                  manifest(tag="2026.11.01", export_format=fmt, withheld_nested_reden=turns))
                with self.subTest(f"current, {label}", fmt=fmt), \
                        self.assertRaisesRegex(rc.ChangesError, "the manifest .*withheld_nested_reden"):
                    self.assemble(manifest(export_format=fmt, withheld_nested_reden=turns),
                                  manifest(tag="2026.11.01", export_format=fmt))

    # Value: protects=the first release lists every nested Rede it counts, as it lists every withheld unit;
    #   fails_when=with nothing to compare the changes read as not known, or as none; why_new=item 14; seam=assemble
    def test_the_first_release_lists_every_nested_rede(self) -> None:
        changes = self.assemble(manifest(export_format=40, withheld_nested_reden=[self.TURN]), None)  # pregate-literal: EXPORT_FORMAT=40 the first format with the list, the input under test
        self.assertEqual((changes["withheld_nested_reden_added"], changes["withheld_nested_reden_removed"]), ([self.TURN], []))
        self.assertIn("- als zurückgehaltene Rede gezählt: 18/7 R1, Marker 2\n", rc.render_markdown(changes))

    # Value: protects=the first release calls nothing new, since no version came before it; fails_when=its public CHANGES.md says "neu zurückgehalten" of all 99 units, as the rehearsal of 2026-12-28 did; why_new=text nobody can take back; seam=assemble and render
    def test_the_first_release_calls_no_withheld_unit_new(self) -> None:
        units = [{"document_number": "18/7", "rede_id": "R1", "reason": "reviewed", "would_be": "rede"}]
        current = manifest(export_format=40, withheld_reden=units, withheld_nested_reden=[self.TURN])  # pregate-literal: EXPORT_FORMAT=40 the first format with the nested list
        first = rc.render_markdown(self.assemble(current, None))
        self.assertIn("- zurückgehalten: 18/7 R1 (reviewed)\n", first)
        self.assertNotRegex(first, r"\bneu (zurückgehalten|als zurückgehaltene)")


class LoadAuthoredTests(unittest.TestCase):
    def test_load_authored_refuses_nan_and_infinity(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            for literal in ("NaN", "Infinity", "-Infinity", "1e999", "-1e999"):
                with self.subTest(literal=literal):
                    path = Path(tmp) / "changes-source.json"
                    path.write_text('{"summary": "s", "notes": [%s]}' % literal, encoding="utf-8")
                    with self.assertRaisesRegex(rc.ChangesError, "not valid JSON"):
                        rc.load_authored(path)

    def test_load_authored_reports_unreadable_or_invalid_json(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "changes-source.json"
            with self.assertRaisesRegex(rc.ChangesError, "cannot read"):
                rc.load_authored(path)
            path.write_text("{nope", encoding="utf-8")
            with self.assertRaisesRegex(rc.ChangesError, "not valid JSON"):
                rc.load_authored(path)
            path.write_text(json.dumps(AUTHORED), encoding="utf-8")
            self.assertEqual(rc.load_authored(path), AUTHORED)


class CodeTests(unittest.TestCase):
    """The codes a coded column holds, compared release by release (``tables[].columns[].codes``)."""

    @staticmethod
    def with_codes(codes, *, fmt=EXPORT_FORMAT, **overrides):
        """A manifest whose votes.result_source holds ``codes`` (None: a column without the key), beside a plain column."""
        column = {"name": "result_source"} if codes is None else {"name": "result_source", "codes": codes}
        return manifest(export_format=fmt, tables=[{"name": "votes", "columns": [{"name": "title"}, column]}], **overrides)

    def assemble(self, current, previous):
        return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=current, previous_manifest=previous,
                           authored={"summary": "Test."} if previous else None)

    # Value: protects=a reader learns that a column holds a code it did not hold before, or lost one, although no format
    #   number, column or hash moved; fails_when=the release says "Keine Schemaänderungen." and nothing else, as after
    #   v0.49.37.0 added `dip` to votes.result_source; why_new=the manifest held no codes; seam=assemble + render_markdown
    def test_a_new_and_a_dropped_code_are_named(self) -> None:
        changes = self.assemble(self.with_codes(["dip", "official"]), self.with_codes(["derived", "official"], tag="2026.11.01"))
        self.assertEqual(changes["codes_added"], [{"table": "votes", "column": "result_source", "code": "dip"}])
        self.assertEqual(changes["codes_removed"], [{"table": "votes", "column": "result_source", "code": "derived"}])
        self.assertFalse(changes["schema_changed"])
        text = rc.render_markdown(changes)
        self.assertIn("- `votes.result_source`: `dip` kommt neu vor\n", text)
        self.assertIn("- `votes.result_source`: `derived` kommt nicht mehr vor\n", text)

    # Value: protects=a release that only lost a code, or only gained one, says so; fails_when=render_markdown shows the
    #   section for one of the two lists alone; why_new=the test above moves both at once; seam=assemble + render_markdown
    def test_a_code_that_moved_alone_is_named(self) -> None:
        both, one = ["derived", "official"], ["official"]
        for label, codes, previous in (("kommt neu vor", both, one), ("kommt nicht mehr vor", one, both)):
            with self.subTest(label):
                text = rc.render_markdown(self.assemble(self.with_codes(codes), self.with_codes(previous, tag="2026.11.01")))
                self.assertIn(f"Codes in den Daten:\n\n- `votes.result_source`: `derived` {label}\n", text)

    # Value: protects=the section stands only where a code moved, and a first release compares with nothing;
    #   fails_when=an unchanged list, a new column (named under schema_changes) or the first release prints every code;
    #   why_new=as above; seam=assemble + render_markdown
    def test_nothing_is_named_where_no_code_moved(self) -> None:
        same = self.with_codes(["dip", "official"])
        new_column = self.with_codes(["dip", "official"])
        new_column["tables"][0]["columns"].append({"name": "result_scope", "codes": ["application"]})
        new_column["tables"].append({"name": "sittings", "columns": [{"name": "state", "codes": ["held"]}]})
        before = self.with_codes(["dip", "official"], tag="2026.11.01")
        moved = [("sittings", None, "table-added", "table-removed"), ("votes", "result_scope", "added", "removed")]
        came, went = ([{"table": table, "column": column, "change": change[index], "description": "x"} for table, column, *change in moved] for index in (0, 1))
        for label, current, previous, named in (("unchanged", same, before, []), ("a new column and table", new_column, before, came),
                                                ("a dropped column and table", same, {**new_column, "tag": "2026.11.01"}, went),
                                                ("the first release", same, None, [])):
            with self.subTest(label):
                changes = rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=current, previous_manifest=previous,
                                      authored={"summary": "Test.", "schema_changes": named} if previous else None)
                self.assertEqual((changes["codes_added"], changes["codes_removed"], changes["codes_unknown"]), ([], [], []))
                self.assertNotIn("Codes", rc.render_markdown(changes))

    # Value: protects=a reader learns that the codes of a column could not be compared, which column it is and which of the
    #   two manifests lists none for it; fails_when=the column is passed over and CHANGES.md reads as if no code moved, or
    #   the wrong side is named; why_new=TODOS "Code lists in the manifest" item 1: a reworded unit adds or drops a list
    #   and moves no schema_hash; seam=assemble + render_markdown
    def test_a_column_only_one_manifest_lists_codes_for_is_named_as_not_known(self) -> None:
        def two_columns(scope, **overrides):
            made = self.with_codes(["dip"], **overrides)
            made["tables"][0]["columns"].append({"name": "result_scope", **({"codes": scope} if scope is not None else {})})
            return made

        for label, now, before, missing_in, side in (("gained", ["application"], None, "previous", "der vorherigen Version"),
                                                     ("lost", None, ["application"], "current", "dieser Version"),
                                                     ("gained, and no row holds one", [], None, "previous", "der vorherigen Version")):
            with self.subTest(label):
                changes = self.assemble(two_columns(now), two_columns(before, tag="2026.11.01"))
                self.assertEqual(changes["codes_unknown"], [{"table": "votes", "column": "result_scope", "missing_in": missing_in}])
                self.assertEqual((changes["codes_added"], changes["codes_removed"]), ([], []))
                self.assertIn(f"Codes in den Daten:\n\n- `votes.result_scope`: Änderungen nicht bekannt, denn das Manifest {side} enthält für diese Spalte keine Codeliste.\n",
                              rc.render_markdown(changes))

    # Value: protects=a previous manifest from before the lists (format 49) said nothing about codes, so the changes are
    #   null; fails_when=the missing lists read as "no code moved"; why_new=as above; seam=assemble + render_markdown
    def test_a_previous_manifest_without_code_lists_gives_not_known(self) -> None:
        authored = {"summary": "Test.", "schema_changes": [{"table": "votes", "column": None, "change": "other", "description": "x"}]}
        changes = rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=self.with_codes(["dip"]),
                              previous_manifest=self.with_codes(None, fmt=49, tag="2026.11.01"),  # pregate-literal: EXPORT_FORMAT=49 the last format before the list, the input under test
                              authored=authored)
        self.assertIsNone(changes["codes_added"])
        self.assertIsNone(changes["codes_removed"])
        self.assertIsNone(changes["codes_unknown"])
        self.assertIn("- Änderungen nicht bekannt: Das Manifest der vorherigen Version führt keine Codes.\n", rc.render_markdown(changes))

    # Value: protects=a manifest from format 50 on lists codes, and lists them well formed; fails_when=a damaged one ships
    #   as "no code moved"; why_new=as above; seam=assemble
    def test_a_damaged_code_list_is_refused_in_either_manifest(self) -> None:
        good, before = self.with_codes(["dip"]), {"tag": "2026.11.01"}
        for label, codes in (("no list at all", None), ("text", "dip"), ("a blank code", ["dip", " "]), ("a number", [1]),
                             ("a duplicate", ["dip", "dip"])):
            with self.subTest(f"current, {label}"), self.assertRaisesRegex(rc.ChangesError, "the manifest .*codes"):
                self.assemble(self.with_codes(codes), {**good, **before})
            with self.subTest(f"previous, {label}"), self.assertRaisesRegex(rc.ChangesError, "the previous manifest .*codes"):
                self.assemble(good, self.with_codes(codes, **before))

    # Value: protects=a `--previous-manifest` file whose tables or columns have another shape ends in a refusal, not a
    #   traceback (class 9); fails_when=code_lists reads an entry before it checks that it is an object with a name;
    #   why_new=as above; seam=assemble
    def test_tables_of_another_shape_are_refused_in_either_manifest(self) -> None:
        good = self.with_codes(["dip"])
        named = {"name": "result_source", "codes": ["dip"]}
        for label, tables in (("a number", 5), ("an object", {"votes": {}}), ("a text as table", ["votes"]), ("null as table", [None]),
                              ("a table without columns", [{"name": "votes"}]), ("null as columns", [{"name": "votes", "columns": None}]),
                              ("a table without name", [{"columns": [named]}]), ("null as column", [{"name": "votes", "columns": [None, named]}]),
                              ("a column without name", [{"name": "votes", "columns": [{"codes": ["dip"]}]}]),
                              ("a list as name", [{"name": "votes", "columns": [{"name": [], "codes": ["dip"]}]}])):
            with self.subTest(f"current, {label}"), self.assertRaisesRegex(rc.ChangesError, "^the manifest .*tables"):
                self.assemble({**good, "tables": tables}, manifest(tag="2026.11.01"))
            with self.subTest(f"previous, {label}"), self.assertRaisesRegex(rc.ChangesError, "^the previous manifest .*tables"):
                self.assemble(good, manifest(tag="2026.11.01", tables=tables))


class StructureTests(unittest.TestCase):
    """What the changes file says about tables and columns, held against the two manifests (TODOS, release pipeline item 11)."""

    @staticmethod
    def with_tables(tables, **overrides):
        """A manifest with ``tables`` as {table: {column: type}}; votes.result_source carries the codes a manifest needs."""
        listed = [{"name": name, "columns": [
            {"name": column, "type": kind, "pk": 0, "notnull": 0, "fk": None, **({"codes": ["official"]} if column == "result_source" else {})}
            for column, kind in columns.items()]} for name, columns in tables.items()]
        return manifest(export_format=EXPORT_FORMAT, tables=listed, **overrides)

    VOTES = {"result_source": "TEXT", "yes_count": "INTEGER"}

    def assemble(self, before, now, schema_changes=(), **authored):
        return rc.assemble(version="2026.11.02", released=date(2026, 11, 2),
                           manifest=self.with_tables(now, schema_hash="b" * 64), previous_manifest=self.with_tables(before, tag="2026.11.01"),
                           authored={"summary": "Test.", "schema_changes": list(schema_changes), **authored})

    @staticmethod
    def entry(table, column, change, description="Beschreibung"):
        return {"table": table, "column": column, "change": change, "description": description}

    # Value: protects=each table and column that came, went or changed its type has an entry in the changes file, so
    #   CHANGES.md leaves none out; fails_when=one entry about anything satisfies the guard; why_new=TODOS, release pipeline
    #   item 11: "the schema-change guard accepts any entry"; seam=assemble
    def test_every_table_and_column_that_moved_needs_an_entry_that_names_it(self) -> None:
        before = {"votes": {**self.VOTES, "old_name": "TEXT", "rank": "TEXT"}, "gone": {"id": "TEXT"}}
        now = {"votes": {**self.VOTES, "new_name": "TEXT", "rank": "INTEGER"}, "fresh": {"id": "TEXT"}}
        named = [self.entry("fresh", None, "table-added"), self.entry("gone", None, "table-removed"),
                 self.entry("votes", "new_name", "added"), self.entry("votes", "old_name", "removed"), self.entry("votes", "rank", "retyped")]
        self.assertEqual(self.assemble(before, now, named)["schema_changes"], named)
        for index, missing in enumerate(("fresh", "gone", "votes.new_name", "votes.old_name", "votes.rank")):
            with self.subTest(missing), self.assertRaisesRegex(rc.ChangesError, f"no entry .*{missing}$"):
                self.assemble(before, now, [*named[:index], *named[index + 1:]])

    # Value: protects=the entries the release job drafts for a changed schema are the ones the release script asks for;
    #   fails_when=a dropped or retyped column is drafted as something the script refuses, or left out; why_new=the job's tests
    #   only add a table and a column; seam=schema_entries, its result filled in and given to assemble
    def test_the_drafted_entries_satisfy_the_guard_once_described(self) -> None:
        before = {"votes": {**self.VOTES, "old_name": "TEXT", "rank": "TEXT"}, "gone": {"id": "TEXT"}}
        now = {"votes": {**self.VOTES, "new_name": "TEXT", "rank": "INTEGER"}, "fresh": {"id": "TEXT"}}
        drafted = rc.schema_entries(self.with_tables(before), self.with_tables(now, schema_hash="b" * 64))
        self.assertEqual(drafted, [
            self.entry("fresh", None, "table-added", ""), self.entry("gone", None, "table-removed", ""), self.entry("votes", "new_name", "added", ""),
            self.entry("votes", "old_name", "removed", ""), self.entry("votes", "rank", "retyped", "")])
        filled = [{**entry, "description": "Beschreibung"} for entry in drafted]
        self.assertEqual(self.assemble(before, now, filled)["schema_changes"], filled)
        self.assertEqual(rc.schema_entries(self.with_tables(before), self.with_tables(before)), [])

    # Value: protects=one entry may tell a rename, or several new columns of a table, when its description names them;
    #   fails_when=an author has to write a rename as a removal and an addition; why_new=as above; seam=assemble
    def test_an_entry_may_name_a_column_in_its_description(self) -> None:
        before, now = {"votes": {**self.VOTES, "old_name": "TEXT"}}, {"votes": {**self.VOTES, "new_name": "TEXT"}}
        self.assemble(before, now, [self.entry("votes", "old_name", "renamed", "heißt jetzt `new_name`")])
        self.assemble(before, now, [self.entry("votes", None, "other", "old_name heißt jetzt new_name")])
        with self.assertRaisesRegex(rc.ChangesError, "new_name"):  # part of another word is no name
            self.assemble(before, now, [self.entry("votes", "old_name", "renamed", "heißt jetzt new_name_2")])

    # Value: protects=one entry tells the new name of a whole table, and no entry calls a rename what both releases hold under
    #   that name; fails_when=an author has to write a renamed table as a removal and an addition, or a false rename goes out;
    #   why_new=no test held the rename branches; seam=assemble
    def test_a_renamed_table_needs_one_entry_and_a_rename_has_to_be_one(self) -> None:
        before, now = {"votes": self.VOTES, "old_table": {"id": "TEXT"}}, {"votes": self.VOTES, "new_table": {"id": "TEXT"}}
        renamed = self.entry("old_table", None, "renamed", "heißt jetzt `new_table`")
        self.assertEqual(self.assemble(before, now, [renamed])["schema_changes"], [renamed])
        with self.assertRaisesRegex(rc.ChangesError, "no entry .*new_table$"):  # only a rename tells of another table
            self.assemble(before, now, [{**renamed, "change": "table-removed"}])
        for table, column in (("votes", None), ("votes", "yes_count")):
            with self.subTest(table=table, column=column), self.assertRaisesRegex(rc.ChangesError, r"schema_changes\[1\].*both releases have it under this name"):
                self.assemble(before, now, [renamed, self.entry(table, column, "renamed")])

    # Value: protects=CHANGES.md calls a table or column renamed only when its description names one that the other release
    #   has in its place; fails_when=a dropped column goes out as renamed to a name no release has; why_new=second-model
    #   review of PR 420: the check refused only a name both releases have; seam=assemble
    def test_a_rename_names_what_the_other_release_has_instead(self) -> None:
        wide, slim = {"votes": {**self.VOTES, "old_name": "TEXT"}, "old_table": {"id": "TEXT"}}, {"votes": self.VOTES}
        gone = [self.entry("votes", "old_name", "removed"), self.entry("old_table", None, "table-removed")]
        came = [self.entry("votes", "old_name", "added"), self.entry("old_table", None, "table-added")]
        for before, now, rest in ((wide, slim, gone), (slim, wide, came)):
            for table, column in (("votes", "old_name"), ("old_table", None)):
                for description in ("heißt jetzt nowhere", "heißt jetzt yes_count, votes"):  # no such name; names both releases have
                    with self.subTest(table=table, description=description, gone=rest is gone), \
                            self.assertRaisesRegex(rc.ChangesError, r"schema_changes\[2\].*does not fit the manifests: its description"):
                        self.assemble(before, now, [*rest, self.entry(table, column, "renamed", description)])
        # The entry may stand under the new name as well.
        self.assemble({"votes": {**self.VOTES, "old_name": "TEXT"}}, {"votes": {**self.VOTES, "new_name": "TEXT"}},
                      [self.entry("votes", "new_name", "renamed", "hieß old_name")])

    # Value: protects=CHANGES.md claims no change to a table or column that neither release has, no addition of one the
    #   previous release had, and no removal of one this release has; fails_when=a typing error in the changes file goes out
    #   as a statement about the data; why_new=TODOS, release pipeline item 11; seam=assemble
    def test_an_entry_must_fit_the_two_manifests(self) -> None:
        before = {"votes": {**self.VOTES, "old_name": "TEXT"}, "gone": {"id": "TEXT"}}
        now = {"votes": {**self.VOTES, "new_name": "TEXT"}, "fresh": {"id": "TEXT"}}
        named = [self.entry("fresh", None, "table-added"), self.entry("gone", None, "table-removed"),
                 self.entry("votes", "new_name", "added"), self.entry("votes", "old_name", "removed")]
        for label, wrong in (("unknown table", self.entry("vote", None, "meaning")), ("unknown column", self.entry("votes", "yes_counts", "meaning")),
                             ("added, but there before", self.entry("votes", "yes_count", "added")),
                             ("removed, but still there", self.entry("votes", "yes_count", "removed")),
                             ("table added, but there before", self.entry("votes", None, "table-added")),
                             ("table removed, but still there", self.entry("votes", None, "table-removed")),
                             ("added without a column", self.entry("votes", None, "added")),
                             ("table added with a column", self.entry("fresh", "id", "table-added")),
                             ("a meaning only one release has", self.entry("votes", "old_name", "meaning")),
                             ("retyped, but the same type", self.entry("votes", "yes_count", "retyped"))):
            with self.subTest(label), self.assertRaisesRegex(rc.ChangesError, r"schema_changes\[4\]"):
                self.assemble(before, now, [*named, wrong])
        # A change outside the tables names the file it is in.
        self.assemble(before, now, [*named, self.entry("datenstand.json", None, "other")])

    # Value: protects=a release after one whose manifest lists no tables (before export format 50) is not refused for tables
    #   nobody can compare; fails_when=every table of the new release counts as added; why_new=no test held it; seam=assemble
    def test_nothing_is_held_against_a_manifest_without_tables(self) -> None:
        previous = manifest(tag="2026.11.01", export_format=49)
        del previous["tables"]
        named = [self.entry("datenstand.json", None, "other")]
        changes = rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=self.with_tables({"votes": self.VOTES}),
                              previous_manifest=previous, authored={"summary": "Test.", "schema_changes": named})
        self.assertEqual(changes["schema_changes"], named)

    # Value: protects=a correction names a table and column a reader can look up, in this release or the one before;
    #   fails_when=`votes.yes_counts` goes out as a correction; why_new=TODOS, release pipeline item 11; seam=assemble
    def test_a_correction_must_name_a_column_of_one_of_the_two_releases(self) -> None:
        before, now = {"votes": {**self.VOTES, "old_name": "TEXT"}}, {"votes": {**self.VOTES, "new_name": "TEXT"}}
        schema = [self.entry("votes", "old_name", "renamed", "heißt jetzt new_name")]
        fix = {"table": "votes", "key": "v-1", "column": "yes_count", "old": 1, "new": 2, "reason": "Endergebnis"}
        for column in ("yes_count", "old_name", "new_name"):
            self.assemble(before, now, schema, corrections=[{**fix, "column": column}])
        for wrong in ({"column": "yes_counts"}, {"table": "vote"}):
            with self.subTest(wrong), self.assertRaisesRegex(rc.ChangesError, r"corrections\[1\] names vote"):
                self.assemble(before, now, schema, corrections=[fix, {**fix, **wrong}])

    # Value: protects=a correction can say that a row is gone whose key has several columns, and that a figure moved in a
    #   file beside the tables (a recipe's result, whose SQL was wrong); fails_when=the release is refused until the author
    #   drops the entry, and CHANGES.md then says that no correction was given; why_new=the check above knew single columns
    #   of tables alone; seam=assemble
    def test_a_correction_may_name_a_joined_key_or_a_file_of_the_release(self) -> None:
        tables = {"votes": self.VOTES, "vote_members": {"vote_id": "TEXT", "mp_id": "TEXT"}}

        def assemble(**fix):
            recipes = [{"id": "r1-reden", "file": "recipe-r1-reden-2026.11.02.csv", "columns": ["fraktion", "reden"]}]
            files = [{"name": "recipe-r1-reden-2026.11.02.csv", "kind": "recipe_csv"}, {"name": "DATA.md", "kind": "codebook"}]
            return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=self.with_tables(tables, files=files, recipes=recipes),
                               previous_manifest=self.with_tables(tables, tag="2026.11.01"),
                               authored={"summary": "Test.", "corrections": [{"key": "k", "old": 1, "new": None, "reason": "r", **fix}]})

        for table, column in (("vote_members", "vote_id, mp_id"), ("recipe-r1-reden-2026.11.02.csv", "reden"), ("DATA.md", "Abdeckung"),
                              ("datenstand.json", "coverage")):
            with self.subTest(table):
                self.assertIn(f"| {table} | k | {column} |", rc.render_markdown(assemble(table=table, column=column)))
        for table, column in (("vote_members", "vote_id, mp"), ("recipe-r1-reden-2026.11.02.csv", "rede"), ("recipe-r2.csv", "reden")):
            with self.subTest(f"{table}.{column}"), self.assertRaisesRegex(rc.ChangesError, r"corrections\[0\] names"):
                assemble(table=table, column=column)

    # Value: protects=a correction that names a table by its CSV file is held to the table's columns; fails_when=the typing
    #   error `yes_counts`, refused for `votes`, goes out under `votes-<version>.csv.gz`; why_new=second-model review of PR
    #   420: the file took any column; seam=assemble
    def test_a_correction_may_name_the_csv_of_a_table_but_not_a_column_it_lacks(self) -> None:
        def assemble(release, column):
            def release_manifest(version, **extra):
                return self.with_tables({"votes": self.VOTES}, files=[{"name": f"votes-{version}.csv.gz", "kind": "table_csv"}], **extra)
            return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=release_manifest("2026.11.02"),
                               previous_manifest=release_manifest("2026.11.01", tag="2026.11.01"),
                               authored={"summary": "Test.", "corrections": [{"table": f"votes-{release}.csv.gz", "key": "k", "column": column, "old": 1, "new": 2, "reason": "r"}]})

        for release in ("2026.11.01", "2026.11.02"):
            for column in ("yes_count", "result_source, yes_count"):
                self.assertEqual(assemble(release, column)["corrections"][0]["column"], column)
            with self.subTest(release), self.assertRaisesRegex(rc.ChangesError, r"corrections\[0\] names votes-.*yes_counts"):
                assemble(release, "yes_counts")

    # Value: protects=a damaged datenstand.json of the previous release ends in one line that names the field;
    #   fails_when=a dry run, which reads that file also when its published copy cannot be fetched, ends in a TypeError;
    #   why_new=second-model review of PR 420; seam=assemble
    def test_a_damaged_list_of_the_previous_manifest_is_named(self) -> None:
        files = [{"name": "r.csv", "kind": "recipe_csv"}]
        for field, value in (("files", 5), ("files", ["r.csv"]), ("files", [{"name": ["r.csv"]}]), ("recipes", 7), ("recipes", ["r1"]),
                             ("recipes", [{"file": ["r.csv"], "columns": []}]), ("recipes", [{"file": "r.csv", "columns": 1}]),
                             ("recipes", [{"file": "r.csv", "columns": [["a"]]}]), ("foreign_keys", 5), ("foreign_keys", ["votes.id"])):
            previous = self.with_tables({"votes": self.VOTES}, tag="2026.11.01", files=files)
            (previous["tables"][0] if field == "foreign_keys" else previous)[field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(rc.ChangesError, f"the previous manifest.*{field}"):
                rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=self.with_tables({"votes": self.VOTES}), previous_manifest=previous,
                            authored={"summary": "Test.", "corrections": [{"table": "votes", "key": "k", "column": "yes_count", "old": 1, "new": 2, "reason": "r"}]})

    # Value: protects=a key, NOT NULL or foreign key that changed is told as docs/data-changelog.md says; fails_when=only the
    #   type is compared; why_new=no test held it; seam=assemble
    def test_a_changed_key_needs_an_entry_too(self) -> None:
        for field, value in (("pk", 1), ("notnull", 1), ("fk", "votes.id")):
            before, now = self.with_tables({"votes": self.VOTES}, tag="2026.11.01"), self.with_tables({"votes": self.VOTES}, schema_hash="b" * 64)
            now["tables"][0]["columns"][1][field] = value
            with self.subTest(field), self.assertRaisesRegex(rc.ChangesError, "no entry .*votes.yes_count$"):
                rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=now, previous_manifest=before,
                            authored={"summary": "Test.", "schema_changes": [self.entry("votes", "result_source", "meaning")]})

    # Value: protects=CHANGES.md tells a foreign key that now does something else when its target row is deleted;
    #   fails_when=only the target is compared and an entry about another column satisfies the guard; why_new=second-model
    #   review of PR 420; seam=assemble
    def test_a_foreign_key_with_another_action_needs_an_entry_too(self) -> None:
        def release(action, **overrides):
            held = self.with_tables({"votes": self.VOTES}, **overrides)
            held["tables"][0]["columns"][1]["fk"] = "persons.id"
            held["tables"][0]["foreign_keys"] = [{"from": "yes_count", "to_table": "persons", "to_column": "id", "on_delete": action}]
            return held

        def assemble(*entries):
            return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=release("NO ACTION", schema_hash="b" * 64),
                               previous_manifest=release("CASCADE", tag="2026.11.01"), authored={"summary": "Test.", "schema_changes": list(entries)})

        with self.assertRaisesRegex(rc.ChangesError, "no entry .*votes.yes_count$"):
            assemble(self.entry("votes", "result_source", "meaning"))
        assemble(self.entry("votes", "yes_count", "retyped"))


class CountDropTests(unittest.TestCase):
    def assemble(self, authored, **now):
        return rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=manifest(**now),
                           previous_manifest=manifest(tag="2026.11.01"), authored={"summary": "Test.", **authored})

    # Value: protects=a reader of CHANGES.md learns why a release holds fewer sittings, votes or rows than the one before;
    #   fails_when=rows vanish and the release only prints "400 → 395"; why_new=TODOS, release pipeline item 11: "count
    #   drops need no note"; seam=assemble + render_markdown
    def test_a_count_that_fell_needs_its_reason(self) -> None:
        fewer = {"votes": {"count": 395, "members": 250000}}
        with self.assertRaisesRegex(rc.ChangesError, r"count_drops.*votes \(400 to 395\)"):
            self.assemble({}, **fewer)
        changes = self.assemble({"count_drops": [{"count": "votes", "reason": "Fünf Abstimmungen waren doppelt | erfasst"}]}, **fewer)
        self.assertEqual(changes["count_drops"], [{"count": "votes", "reason": "Fünf Abstimmungen waren doppelt | erfasst"}])
        self.assertIn("- Namentliche Abstimmungen: 400 → 395. Grund: Fünf Abstimmungen waren doppelt \\| erfasst\n", rc.render_markdown(changes))
        self.assertEqual(self.assemble({})["count_drops"], [])
        for count, lower in (("protocols", {"protocols": {**manifest()["protocols"], "count": 284}}),
                             ("vote_members", {"votes": {"count": 400, "members": 249999}}), ("total_rows", {"total_rows": 999})):
            with self.subTest(count), self.assertRaisesRegex(rc.ChangesError, f"count_drops.*for {count} "):
                self.assemble({}, **lower)

    # Value: protects=no reason is printed for a drop that did not happen, and no count has two; fails_when=a stale entry of
    #   an earlier changes file goes out; why_new=as above; seam=assemble
    def test_a_reason_without_a_drop_is_refused(self) -> None:
        entry = {"count": "votes", "reason": "x"}
        for label, entries, now in (("the count did not fall", [entry], {}), ("an unknown count", [{**entry, "count": "speeches"}], {}),
                                    ("named twice", [entry, entry], {"votes": {"count": 395, "members": 250000}}),
                                    ("no reason", [{"count": "votes"}], {"votes": {"count": 395, "members": 250000}})):
            with self.subTest(label), self.assertRaisesRegex(rc.ChangesError, "count_drops"):
                self.assemble({"count_drops": entries}, **now)
        with self.assertRaisesRegex(rc.ChangesError, "initial release"):
            rc.assemble(version="2026.11.01", released=date(2026, 11, 1), manifest=manifest(), previous_manifest=None,
                        authored={"summary": "x", "count_drops": [entry]})


class CorrectionCellTests(unittest.TestCase):
    # Value: protects=the old and the new value of a correction never read the same; fails_when=the text "1" corrected to the
    #   number 1, or a value that lost a space, is printed as "1 | 1"; why_new=TODOS, release pipeline item 11: "a type
    #   change renders as no change"; seam=assemble + render_markdown
    def test_a_correction_shows_what_changed(self) -> None:
        for old, new, shown in (("1", 1, "| 1 (Text) | 1 (Zahl) |"), (None, "leer", "| leer (kein Wert) | leer (Text) |"),
                                (True, "True", "| True (Wahrheitswert) | True (Text) |"),
                                ("a  b", "a b", "| a b | a b (nur Leerraum geändert) |"), (301, 310, "| 301 | 310 |")):
            with self.subTest(shown):
                fix = {"table": "votes", "key": "v-1", "column": "result_source", "old": old, "new": new, "reason": "r"}
                changes = rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=manifest(),
                                      previous_manifest=manifest(tag="2026.11.01"), authored={"summary": "Test.", "corrections": [fix]})
                self.assertIn(shown, rc.render_markdown(changes))


class HonestClaimTests(unittest.TestCase):
    # Value: protects=CHANGES.md claims no more than the author said: a later release without corrections "names" none, for
    #   the script cannot find one nobody wrote down; the first release has nothing to correct; fails_when=both read "Keine
    #   Korrekturen veröffentlichter Werte."; why_new=TODOS, release pipeline item 11; seam=render_markdown
    def test_a_later_release_says_that_no_corrections_were_named(self) -> None:
        def text(previous):
            return rc.render_markdown(rc.assemble(version="2026.11.02", released=date(2026, 11, 2), manifest=manifest(), previous_manifest=previous,
                                                  authored={"summary": "Test."}))
        self.assertIn("\nFür diese Version sind keine Korrekturen veröffentlichter Werte angegeben.\n", text(manifest(tag="2026.11.01")))
        self.assertIn("\nKeine Korrekturen veröffentlichter Werte.\n", text(None))

    # Value: protects=a changes file that holds JSON null is refused; fails_when=it reads as "no file" and a first release
    #   goes out without the summary its author meant to give; why_new=as above; seam=load_authored
    def test_a_changes_file_holding_null_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "changes.json"
            path.write_text("null", encoding="utf-8")
            with self.assertRaisesRegex(rc.ChangesError, "changes.json holds null"):
                rc.load_authored(path)


if __name__ == "__main__":
    unittest.main()
