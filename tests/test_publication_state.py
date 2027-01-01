from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401
import publication_state as publication
from _votes_fixture import vote_summary


class PublicationStateContractTests(unittest.TestCase):
    def test_state_mapping_distinguishes_empty_skipped_partial_and_failed(self) -> None:
        self.assertEqual(
            publication.derive_presentation_state("votes", "complete", records=0),
            publication.PresentationState.DOMAIN_EMPTY,
        )
        self.assertEqual(
            publication.derive_presentation_state("votes", "not_requested", records=0),
            publication.PresentationState.UNAVAILABLE,
        )
        self.assertEqual(
            publication.derive_presentation_state("votes", "partial", records=2),
            publication.PresentationState.PARTIAL,
        )
        self.assertEqual(
            publication.derive_presentation_state("votes", "failed", records=0),
            publication.PresentationState.UNAVAILABLE,
        )

    def test_complete_empty_roster_is_invalid(self) -> None:
        with self.assertRaisesRegex(publication.PublicationStateError, "complete roster"):
            publication.DomainFacts(
                domain="roster",
                acquisition_state="complete",
                source="bundestag-dip",
                records=0,
            )

    def test_timestamps_attempts_and_summary_counters_are_validated(self) -> None:
        with self.assertRaisesRegex(publication.PublicationStateError, "attempted_at"):
            publication.DomainFacts(
                domain="votes",
                acquisition_state="complete",
                source="bundestag-roll-call",
                records=0,
                attempted=True,
            )
        with self.assertRaisesRegex(publication.PublicationStateError, "outcomes"):
            publication.DomainFacts(
                domain="summaries",
                acquisition_state="partial",
                source="llm-with-bundestag-citations",
                records=1,
                rejected=1,
                failure_reasons=("invalid_citations",),
                counters={"eligible": 3, "generated": 1, "omitted": 0, "failed": 1, "fallbacks": 0},
            )

    def test_manifest_round_trip_preserves_schema_v2(self) -> None:
        domains = [
            publication.DomainFacts("catalog", "complete", "bundestag-dip", 1),
            publication.DomainFacts(
                "dossiers",
                "complete",
                "bundestag-xml",
                1,
                items=(
                    publication.DossierItem(
                        "21/84", "ready", "data/plenarprotokoll-21-84.json", "protocols/plenarprotokoll-21-84.html"
                    ),
                ),
            ),
            publication.DomainFacts("votes", "complete", "bundestag-roll-call", 0),
            publication.DomainFacts("profiles", "complete", "abgeordnetenwatch", 0),
            publication.DomainFacts("roster", "complete", "bundestag-dip", 630),
            publication.DomainFacts("bills", "complete", "derived-dip", 0),
            publication.DomainFacts(
                "summaries",
                "not_requested",
                "llm-with-bundestag-citations",
                0,
                counters={"eligible": 2, "generated": 0, "omitted": 2, "failed": 0, "fallbacks": 0},
            ),
        ]
        payload = publication.manifest(
            generated_at="2026-09-17T10:00:00Z",
            version="0.3.0",
            development_output=False,
            domains=domains,
        )
        self.assertEqual(publication.validate_manifest(payload), payload)
        self.assertEqual(payload["domains"]["votes"]["presentation_state"], "domain_empty")

    # Value (D2): protects=a sitting skipped by --exclude-document-number publishes as an
    # unavailable dossier and survives the manifest read-back; fails_when="excluded" is not
    # in the failure vocabulary, so the render after a long backfill raises; seam=manifest.
    def test_an_excluded_dossier_is_an_unavailable_item(self) -> None:
        item = publication.DossierItem("18/245", "unavailable", failure_reasons=("excluded",))
        domains = [
            publication.DomainFacts("catalog", "complete", "bundestag-dip", 2),
            publication.DomainFacts(
                "dossiers",
                "complete",
                "bundestag-xml",
                1,
                items=(
                    publication.DossierItem(
                        "21/84", "ready", "data/plenarprotokoll-21-84.json", "protocols/plenarprotokoll-21-84.html"
                    ),
                    item,
                ),
            ),
            publication.DomainFacts("votes", "complete", "bundestag-roll-call", 0),
            publication.DomainFacts("profiles", "complete", "abgeordnetenwatch", 0),
            publication.DomainFacts("roster", "complete", "bundestag-dip", 630),
            publication.DomainFacts("bills", "complete", "derived-dip", 0),
            publication.DomainFacts("summaries", "not_requested", "llm-with-bundestag-citations", 0,
                                    counters={"eligible": 0, "generated": 0, "omitted": 0, "failed": 0, "fallbacks": 0}),
        ]
        payload = publication.manifest(
            generated_at="2026-10-22T10:00:00Z", version="0.3.0", development_output=False, domains=domains
        )
        self.assertEqual(publication.validate_manifest(payload), payload)
        self.assertEqual(payload["domains"]["dossiers"]["items"][1]["failure_reasons"], ["excluded"])
        self.assertEqual(payload["domains"]["dossiers"]["presentation_state"], "ready")

    def test_output_paths_reject_traversal_and_platform_separators(self) -> None:
        for value in ("../secret", "%2e%2e/secret", "data\\secret.json", "/absolute"):
            with self.subTest(value=value):
                with self.assertRaises(publication.PublicationStateError):
                    publication.validate_relative_output_path(value)

    def test_source_urls_require_https_allowlisted_hosts_and_no_credentials(self) -> None:
        self.assertEqual(
            publication.validate_external_url("https://www.bundestag.de/parlament", "bundestag-roll-call"),
            "https://www.bundestag.de/parlament",
        )
        for url in (
            "http://www.bundestag.de/parlament",
            "https://user:secret@www.bundestag.de/parlament",
            "https://example.test/parlament",
        ):
            with self.subTest(url=url):
                with self.assertRaises(publication.PublicationStateError):
                    publication.validate_external_url(url, "bundestag-roll-call")

    def test_public_output_validator_scans_presentation_surfaces_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "index.html").write_text("<p>public</p>", encoding="utf-8")
            (root / "data" / "raw-report.json").write_text('{"build_command":"/Users/example"}', encoding="utf-8")
            self.assertEqual(publication.validate_public_output(root), [])
            (root / "index.html").write_text('<section class="dev-only">/Users/example</section>', encoding="utf-8")
            findings = publication.validate_public_output(root)
            self.assertTrue(any("developer-class" in finding for finding in findings))
            self.assertTrue(any("local-path" in finding for finding in findings))
            (root / "index.html").write_text('<section data-feature="votes">public</section>', encoding="utf-8")
            self.assertTrue(
                any("retired-feature-state" in finding for finding in publication.validate_public_output(root))
            )

    def test_local_path_rule_ignores_url_segments_in_quoted_speech(self) -> None:
        # 19/41: a Fragestunde question quotes www.sr.de/sr/home/nachrichten/...
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for text in (
                "<p>( www.sr.de/sr/home/nachrichten/politik_wirtschaft/rag_grubenwasser102.html )?</p>",
                '<a href="https://example.test/Users/list">x</a>',
                "<p>https://example.test/x?p=/Users/y</p>",
                # A scheme in capitals and a protocol-relative link are URLs too (ship review, Codex).
                "<p>HTTPS://www.sr.de/sr/home/nachrichten/</p>",
                '<a href="//www.sr.de/sr/home/nachrichten/">Quelle</a>',
                '<a href="https://example.test/?a=1&amp;b=/home/x">x</a>',
            ):
                with self.subTest(text=text):
                    (root / "index.html").write_text(text, encoding="utf-8")
                    self.assertEqual(publication.validate_public_output(root), [])
            for text in (
                "<p>/home/runner/work/open-parlament</p>",
                '<a href="file:///Users/example/site">x</a>',
                '<code>"/Users/example"</code>',
                r"<p>C:\\Users\\example</p>",
                "<p>/Volumes/Data/Users/example/site</p>",
                "<p>/mnt/c/Users/example/site</p>",
                "<p>/System/Volumes/Data/home/example</p>",
                "<p>see https://example.test/a and then /Users/example</p>",
                '<a href="https://dserver.bundestag.de/btp/21/21106.pdf">/Users/luca/cache/21106.pdf</a>',
                "<p>/srv/www.site/home/x</p>",
                # An encoded separator ends the URL as the browser shows it (ship review, Codex).
                "<p>https://example.test/a&nbsp;/Users/example</p>",
                "<p>&quot;https://example.test/a&quot;/home/example</p>",
                "<p>see //Users/example</p>",
            ):
                with self.subTest(text=text):
                    (root / "index.html").write_text(text, encoding="utf-8")
                    findings = publication.validate_public_output(root)
                    self.assertTrue(any("local-path" in finding for finding in findings))


    # Value: protects=a local path or developer marker pasted into an authored export document ships with CI red, not green; fails_when=data/exports/**/DATA.md or data/exports/datenstand.json stops being scanned, or an unrelated exports file starts to be; why_new=the validator scanned only HTML and three presentation JSON files; seam=validate_public_output; no_claim=CSV and SQLite content
    def test_public_output_validator_also_scans_the_export_documents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generation = root / "data" / "exports" / "g-0123456789ab"
            generation.mkdir(parents=True)
            (generation / "DATA.md").write_text("# DATA\n\nKlar.\n", encoding="utf-8")
            (root / "data" / "exports" / "datenstand.json").write_text('{"license": ""}\n', encoding="utf-8")
            (generation / "notes.md").write_text("/Users/example", encoding="utf-8")
            self.assertEqual(publication.validate_public_output(root), [])
            (generation / "DATA.md").write_text("# DATA\n\nSiehe /Users/example/open-parlament/docs.\n", encoding="utf-8")
            self.assertEqual(
                publication.validate_public_output(root),
                ["data/exports/g-0123456789ab/DATA.md:3: local-path"],
            )
            (generation / "README.en.md").write_text("See /Users/example/open-parlament.\n", encoding="utf-8")
            self.assertIn("data/exports/g-0123456789ab/README.en.md:1: local-path", publication.validate_public_output(root))
            (generation / "README.en.md").unlink()
            (generation / "LICENSE-DATA.md").write_text("Siehe /Users/example/open-parlament.\n", encoding="utf-8")
            self.assertEqual(
                publication.validate_public_output(root),
                ["data/exports/g-0123456789ab/DATA.md:3: local-path", "data/exports/g-0123456789ab/LICENSE-DATA.md:1: local-path"],
            )
            (generation / "LICENSE-DATA.md").unlink()
            (generation / "DATA.md").write_bytes(b"\xff\xfe")
            self.assertEqual(
                publication.validate_public_output(root), ["data/exports/g-0123456789ab/DATA.md: undecodable-text"]
            )
            (generation / "DATA.md").write_text("# DATA\n", encoding="utf-8")
            (root / "data" / "exports" / "datenstand.json").write_text('{"issues_url": "file:///tmp/x"}\n', encoding="utf-8")
            self.assertEqual(
                publication.validate_public_output(root), ["data/exports/datenstand.json:1: file-url"]
            )


class VoteStateCopyTests(unittest.TestCase):
    def test_empty_vote_copy_reflects_pipeline_truth(self) -> None:
        expected = {
            "complete": "Zu diesem TOP ist keine namentliche Abstimmung verzeichnet.",
            "not_requested": "Abstimmungsdaten wurden für diese Veröffentlichung nicht abgerufen.",
            "partial": "Abstimmungsdaten sind unvollständig.",
            "failed": "Abstimmungsdaten konnten nicht abgerufen werden.",
        }
        for state, copy in expected.items():
            with self.subTest(state=state):
                markup = vote_summary({}, state)
                self.assertIn(copy, markup)


if __name__ == "__main__":
    unittest.main()
