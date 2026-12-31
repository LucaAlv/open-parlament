from __future__ import annotations

import http.client
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import derive
import speech_kinds
import vote_links
import validate_dip_protocol as dip
from _support import FIXTURES


class PageFetchRetryTests(unittest.TestCase):
    def test_a_reset_while_fetching_a_page_is_retried_then_succeeds(self) -> None:
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return "<html>ok</html>".encode("utf-8")

        calls = [ConnectionResetError(54, "reset"), Response()]

        def urlopen(*args, **kwargs):
            outcome = calls.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        with mock.patch.object(dip.urllib.request, "urlopen", side_effect=urlopen), mock.patch.object(
            dip.time, "sleep"
        ), mock.patch("sys.stderr"):
            self.assertEqual(dip.fetch_html("https://example.test/x"), "<html>ok</html>")
        self.assertEqual(calls, [])

    def test_a_persistent_failure_is_a_dip_error_after_bounded_retries(self) -> None:
        opener = mock.Mock(side_effect=ConnectionResetError(54, "reset"))
        with mock.patch.object(dip.urllib.request, "urlopen", opener), mock.patch.object(
            dip.time, "sleep"
        ), mock.patch("sys.stderr"):
            with self.assertRaises(dip.DipError):
                dip.fetch_text("https://example.test/x.xml")
        self.assertEqual(opener.call_count, dip.PAGE_FETCH_RETRIES + 1)

    def test_a_permanent_http_error_is_not_retried_but_a_busy_server_is(self) -> None:
        import urllib.error

        def http_error(code: int) -> urllib.error.HTTPError:
            return urllib.error.HTTPError("https://example.test/x", code, "err", {}, None)  # type: ignore[arg-type]

        for code, calls in ((404, 1), (403, 1), (503, dip.PAGE_FETCH_RETRIES + 1)):
            with self.subTest(code=code):
                opener = mock.Mock(side_effect=lambda *a, **k: (_ for _ in ()).throw(http_error(code)))
                with mock.patch.object(dip.urllib.request, "urlopen", opener), mock.patch.object(dip.time, "sleep"):
                    with self.assertRaises(dip.DipError):
                        dip.fetch_html("https://example.test/x")
                self.assertEqual(opener.call_count, calls)

    def test_undecodable_bytes_are_not_retried(self) -> None:
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b"\xff\xfe"

        opener = mock.Mock(return_value=Response())
        with mock.patch.object(dip.urllib.request, "urlopen", opener):
            with self.assertRaises(dip.DipError):
                dip.fetch_html("https://example.test/x")
        self.assertEqual(opener.call_count, 1)


class ApiClientRetryTests(unittest.TestCase):
    def client(self) -> "dip.ApiClient":
        return dip.ApiClient(api_key="k", retries=2, retry_delay_seconds=0)

    def test_a_connection_reset_while_reading_is_retried(self) -> None:
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b'{"documents": []}'

        calls = [ConnectionResetError(54, "reset"), http.client.IncompleteRead(b""), Response()]

        def urlopen(*args, **kwargs):
            outcome = calls.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        with mock.patch.object(dip.urllib.request, "urlopen", side_effect=urlopen), mock.patch.object(
            dip.time, "sleep"
        ), mock.patch("sys.stderr"):
            self.assertEqual(self.client().get_json("/x"), {"documents": []})
        self.assertEqual(calls, [])

    # Value: protects=a 200 response that is not JSON (an HTML bot-challenge page, a cut-off body) becomes a DipError the callers handle; fails_when=json.loads errors escape get_json as a ValueError, so a build dies with a traceback and loses a long fetch; why_new=only HTTP and connection failures were covered; seam=none
    def test_a_body_that_is_not_json_becomes_a_dip_error(self) -> None:
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b"<!doctype html><title>Verification</title>"

        with mock.patch.object(dip.urllib.request, "urlopen", return_value=Response()):
            with self.assertRaisesRegex(dip.DipError, "unreadable body"):
                self.client().get_json("/x")

    def test_a_persistent_reset_becomes_a_dip_error_not_a_crash(self) -> None:
        with mock.patch.object(
            dip.urllib.request, "urlopen", side_effect=ConnectionResetError(54, "reset")
        ), mock.patch.object(dip.time, "sleep"), mock.patch("sys.stderr"):
            with self.assertRaises(dip.DipError):
                self.client().get_json("/x")


class ValidateDipProtocolHelperTests(unittest.TestCase):
    def test_build_report_fetches_protocol_when_none_is_preloaded(self) -> None:
        protocol = {
            "id": "5805",
            "dokumentnummer": "21/87",
            "fundstelle": {"xml_url": "https://example.test/protocol.xml"},
        }
        args = Namespace(
            api_key="test-key",
            sleep=0,
            protocol_id="5805",
            document_number=None,
            person_limit=0,
            vote_scan_pages=0,
            roll_call_list_id=None,
            limit_tops=None,
        )
        parsed_xml = {"xml_protocol": {"wahlperiode": "21", "sitzung_nr": "87"}, "agenda_items": []}
        enrichment = {
            "agenda_items": [],
            "api_totals": {},
            "warnings": [],
            "sampled_people": [],
            "api_records": {},
            "sitting_votes": [],
        }

        with (
            mock.patch.object(dip, "find_protocol", return_value=protocol) as find_protocol,
            mock.patch.object(dip, "fetch_text", return_value='<dbtplenarprotokoll wahlperiode="21" sitzung-nr="87" />'),
            mock.patch.object(dip, "parse_protocol_xml", return_value=parsed_xml),
            mock.patch.object(dip, "enrich_with_api", return_value=enrichment),
            mock.patch.object(dip, "enrich_with_llm_summaries"),
        ):
            report = dip.build_report(args)

        find_protocol.assert_called_once()
        _, protocol_id, document_number = find_protocol.call_args.args
        self.assertEqual(protocol_id, "5805")
        self.assertIsNone(document_number)
        self.assertEqual(report["protocol"]["id"], "5805")

    def test_build_report_uses_preloaded_protocol_without_refetching_it(self) -> None:
        protocol = {
            "id": "5805",
            "dokumentnummer": "21/87",
            "fundstelle": {"xml_url": "https://example.test/protocol.xml"},
        }
        args = Namespace(
            api_key="test-key",
            sleep=0,
            protocol_id="5805",
            document_number=None,
            person_limit=0,
            vote_scan_pages=0,
            roll_call_list_id=None,
            limit_tops=None,
        )
        parsed_xml = {"xml_protocol": {"wahlperiode": "21", "sitzung_nr": "87"}, "agenda_items": []}
        enrichment = {
            "agenda_items": [],
            "api_totals": {},
            "warnings": [],
            "sampled_people": [],
            "api_records": {},
            "sitting_votes": [],
        }

        with (
            mock.patch.object(dip, "find_protocol") as find_protocol,
            mock.patch.object(dip, "fetch_text", return_value='<dbtplenarprotokoll wahlperiode="21" sitzung-nr="87" />'),
            mock.patch.object(dip, "parse_protocol_xml", return_value=parsed_xml),
            mock.patch.object(dip, "enrich_with_api", return_value=enrichment),
            mock.patch.object(dip, "enrich_with_llm_summaries"),
        ):
            report = dip.build_report(args, protocol=protocol)

        find_protocol.assert_not_called()
        self.assertEqual(report["protocol"]["id"], "5805")

    def test_build_report_hands_the_fetched_xml_to_the_caller_for_a_rule_change_without_a_refetch(self) -> None:
        protocol = {
            "id": "5805",
            "dokumentnummer": "21/87",
            "fundstelle": {"xml_url": "https://example.test/protocol.xml"},
        }
        sink: dict[str, object] = {}
        args = Namespace(
            api_key="test-key",
            sleep=0,
            protocol_id="5805",
            document_number=None,
            person_limit=0,
            vote_scan_pages=0,
            roll_call_list_id=None,
            limit_tops=None,
            xml_sink=sink,
        )
        enrichment = {"agenda_items": [], "api_totals": {}, "warnings": [], "sampled_people": [], "api_records": {}, "sitting_votes": []}
        with (
            mock.patch.object(dip, "fetch_text", return_value='<dbtplenarprotokoll wahlperiode="21" sitzung-nr="87">ä</dbtplenarprotokoll>'),
            mock.patch.object(dip, "enrich_with_api", return_value=enrichment),
            mock.patch.object(dip, "enrich_with_llm_summaries"),
            mock.patch("sys.stderr"),
        ):
            report = dip.build_report(args, protocol=protocol)
        # build_report caches nothing: the caller keeps the XML only once it accepts the report.
        self.assertEqual(sink, {"text": '<dbtplenarprotokoll wahlperiode="21" sitzung-nr="87">ä</dbtplenarprotokoll>', "vote_recommendations": []})
        # A report an online update makes carries the current rule marker, so the A1 warning stays silent.
        self.assertEqual(report["validation_summary"]["speech_kinds_version"], speech_kinds.VERSION)

    def test_build_report_keeps_the_votes_no_top_claimed_where_derive_reads_them(self) -> None:
        protocol = {"id": "5805", "dokumentnummer": "21/87", "fundstelle": {"xml_url": "https://example.test/protocol.xml"}}
        args = Namespace(api_key="test-key", sleep=0, person_limit=0, vote_scan_pages=0, roll_call_list_id=None, limit_tops=None)
        sitting_vote = {"id": "996", "title": "Sitting-level vote", "date": "2026-07-01"}
        enrichment = {"agenda_items": [], "api_totals": {}, "warnings": [], "sampled_people": [],
                      "api_records": {"sitting_votes": [sitting_vote]}, "sitting_votes": [sitting_vote]}
        with (
            mock.patch.object(dip, "fetch_text", return_value='<dbtplenarprotokoll wahlperiode="21" sitzung-nr="87" />'),
            mock.patch.object(dip, "parse_protocol_xml", return_value={"xml_protocol": {"wahlperiode": "21", "sitzung_nr": "87"}, "agenda_items": []}),
            mock.patch.object(dip, "enrich_with_api", return_value=enrichment),
            mock.patch.object(dip, "enrich_with_llm_summaries"),
        ):
            report = dip.build_report(args, protocol=protocol)
        self.assertEqual([vote["id"] for _, vote in derive.iter_report_votes(report)], ["996"])

    def test_vote_helpers(self) -> None:
        counts = dip.vote_counts_from_csv("10, 5, 2, 1")
        self.assertEqual(counts, {"yes": 10, "no": 5, "abstain": 2, "absent": 1})
        self.assertEqual(dip.vote_total(counts), 18)

    def test_text_date_and_faction_helpers(self) -> None:
        self.assertEqual(dip.normalize_faction("B90/GRÜNE"), "BÜNDNIS 90/DIE GRÜNEN")
        self.assertEqual(dip.normalize_faction("LINKE"), "Die Linke")
        self.assertEqual(dip.normalize_faction("Fraktionslose"), "fraktionslos")
        self.assertEqual(dip.iso_date("15.05.2024"), "2024-05-15")
        self.assertEqual(dip.iso_date("2024-05-15"), "2024-05-15")
        self.assertIsNone(dip.iso_date("15/05/2024"))
        self.assertEqual(derive.clamp_text("  eins   zwei drei  ", 9), "eins zwe" + "\u2026")

    def test_title_and_position_matching_helpers(self) -> None:
        self.assertEqual(vote_links.norm_title("Test: Gesetz 20/123!"), "test gesetz 20 123")
        self.assertTrue(vote_links.title_matches("TOP 1 Beratung Testgesetz", "Beratung Testgesetz"))
        self.assertTrue(
            vote_links.title_matches(
                "Gesetz zur Modernisierung der digitalen Verwaltung und Infrastruktur",
                "Modernisierung digitale Verwaltung Infrastruktur",
            )
        )
        self.assertFalse(vote_links.title_matches("Haushalt", "Verkehr Infrastruktur"))

        top = {"page_range": {"start": {"page": 5}, "end": {"page": 7}}}
        self.assertTrue(dip.overlaps(top, {"fundstelle": {"anfangsseite": "7", "endseite": "8"}}))
        self.assertFalse(dip.overlaps(top, {"fundstelle": {"anfangsseite": "8", "endseite": "9"}}))
        self.assertTrue(dip.activity_in_top({"fundstelle": {"seite": "6"}}, top))
        self.assertFalse(dip.activity_in_top({"fundstelle": {"seite": "8"}}, top))


class CompactDrucksachePositionTests(unittest.TestCase):
    # Value: protects=a DIP Drucksache position keeps its issuer (herausgeber) next to the number in the cached report; fails_when=the field is dropped, so persist reads every Bundesrat paper as a Bundestag one; why_new=persist tests inject herausgeber into reports by hand; seam=none; no_claim=DIP field names
    def test_the_issuer_travels_with_the_number_and_url(self) -> None:
        position = {
            "id": "p1", "vorgang_id": "v1", "vorgangsposition": "1. Beratung", "titel": "T",
            "fundstelle": {"dokumentnummer": "40/23", "herausgeber": "BR", "drucksachetyp": "Gesetzentwurf",
                           "datum": "2023-02-03", "pdf_url": "https://dserver.bundestag.de/brd/2023/0040-23.pdf"},
        }
        compact = dip.compact_drucksache_position(position)
        self.assertEqual(
            {key: compact[key] for key in ("vorgang_id", "vorgangsposition_id", "dokumentnummer", "herausgeber", "drucksachetyp", "datum", "url")},
            {"vorgang_id": "v1", "vorgangsposition_id": "p1", "dokumentnummer": "40/23", "herausgeber": "BR",
             "drucksachetyp": "Gesetzentwurf", "datum": "2023-02-03", "url": "https://dserver.bundestag.de/brd/2023/0040-23.pdf"},
        )
        self.assertIsNone(dip.compact_drucksache_position({"id": "p2"})["herausgeber"])


class ValidateDipProtocolParserTests(unittest.TestCase):
    def test_parse_protocol_xml_extracts_agenda_speeches_and_pages(self) -> None:
        parsed = dip.parse_protocol_xml((FIXTURES / "protocol.xml").read_text(encoding="utf-8"))

        self.assertEqual(parsed["xml_protocol"]["wahlperiode"], "20")
        self.assertEqual(len(parsed["agenda_items"]), 2)

        first = parsed["agenda_items"][0]
        self.assertEqual(first["top_id"], "T1")
        self.assertEqual(first["heading"], "TOP 1 Beratung Testgesetz")
        self.assertEqual(first["page_range"]["start"], {"page": 101, "quadrant": "A"})
        self.assertEqual(first["page_range"]["end"], {"page": 102, "quadrant": "C"})
        self.assertEqual(len(first["speeches"]), 2)
        self.assertEqual(first["speeches"][0]["speaker"]["display_name"], "Dr. Ada Lovelace")
        self.assertEqual(first["speeches"][0]["paragraph_count"], 2)
        self.assertIn("Zweiter Absatz", first["speeches"][0]["text"])

        second = parsed["agenda_items"][1]
        self.assertEqual(second["page_range"]["start"], {"page": 103, "quadrant": "B"})
        self.assertEqual(second["speeches"][0]["speaker"]["last_name"], "Kontrolle")

    def test_extract_drucksachen_ignores_external_urls_that_look_like_numbers(self) -> None:
        # Protocol 20/206 quotes these verbatim in a Fragestunde question; the
        # percent-encoded and dated paths matched the NN/NNNNNN regex and the
        # external hosts later failed the publication allowlist.
        syriahr = "https://www.syriahr.com/%D8%A7%D9%84%D9%85%D9%88/739016/"
        dated = "http://www.jmwiarda.de/2024/12/06/so-soll-der-digitalpakt-2-0-aussehen/"
        top = dip.ET.fromstring(
            "<top>"
            f'<p>vergleiche <a href="{syriahr}">www.syriahr.com/%D9%88/739016/</a> '
            f'und <a href="{dated}">www.jmwiarda.de/2024/12/06/</a></p>'
            '<p>Drucksache <a href="https://dserver.bundestag.de/btd/20/141/2014189.pdf">20/14189</a> '
            "und <a>20/999</a></p>"
            "</top>"
        )

        self.assertEqual(
            dip.extract_drucksachen(top),
            [
                {"dokumentnummer": "20/14189", "url": "https://dserver.bundestag.de/btd/20/141/2014189.pdf"},
                {"dokumentnummer": "20/999", "url": None},
            ],
        )

    def test_a_fractional_majority_in_the_teaser_is_no_document_number(self) -> None:
        html = (FIXTURES / "roll_call_list.html").read_text(encoding="utf-8").replace(
            "20/123 und 20/456.", "20/123 und 20/456 mit der erforderlichen 2/3-Mehrheit (3/4 im Bundesrat)."
        )
        self.assertEqual(dip.parse_roll_call_list_page(html)[0]["document_numbers"], ["20/123", "20/456"])

    # Value: protects=a vote's document_numbers come out as the distinct numbers in ascending text order ("20/10000" before "20/9999"), the order DATA.md gives for vote_documents.rank; fails_when=the list is sorted numerically, left in page order, or keeps a number the teaser prints twice; why_new=the other list tests use numbers of equal length, where text and numeric order agree; seam=none; no_claim=that text order is the right display order (it pins the documented one)
    def test_document_numbers_of_a_vote_are_distinct_and_sorted_as_text(self) -> None:
        # The fixture's heading also names 20/123, so it takes part in the order.
        html = (FIXTURES / "roll_call_list.html").read_text(encoding="utf-8").replace(
            "20/123 und 20/456.", "20/9999, 20/10000 und 20/9999."
        )
        self.assertEqual(dip.parse_roll_call_list_page(html)[0]["document_numbers"], ["20/10000", "20/123", "20/9999"])

    # Value: protects=a number the list prints with its Wahlperiode twice is read as the Drucksache meant (vote 746: "Drucksache 19/19/30398"); fails_when=the page's text is scanned as printed, so the vote names 19/19, another Drucksache, and cites and links that one, or the first of two different Wahlperioden is dropped ("18/19/300"); why_new=no test had a garbled number; seam=none
    def test_a_wahlperiode_printed_twice_does_not_name_another_drucksache(self) -> None:
        html = (FIXTURES / "roll_call_list.html").read_text(encoding="utf-8").replace(
            "20/123 und 20/456.", "20/20/30398, 20/456 und 20/20."
        )
        self.assertEqual(dip.parse_roll_call_list_page(html)[0]["document_numbers"], ["20/123", "20/20", "20/30398", "20/456"])
        self.assertEqual(
            dip.parse_roll_call_list_page(html.replace(" und 20/20.", "."))[0]["document_numbers"], ["20/123", "20/30398", "20/456"])
        two = (FIXTURES / "roll_call_list.html").read_text(encoding="utf-8").replace("20/123 und 20/456.", "18/19/300.")
        self.assertNotIn("19/300", dip.parse_roll_call_list_page(two)[0]["document_numbers"])

    # Value: protects=the Protokoll says whether anybody spoke of a namentliche Abstimmung, across a page mark and as a verb; fails_when=the phrase is searched per paragraph node or in one inflection only, so a sitting with votes reads as vote-free; why_new=new parsed field; seam=parse_protocol_xml
    def test_the_protokoll_says_whether_it_names_a_roll_call_vote(self) -> None:
        xml = (FIXTURES / "protocol.xml").read_text(encoding="utf-8")
        for words, named in (("", False), ("Wir kommen zur namentlichen Abstimmung.", True), ("Wir werden namentlich abstimmen.", True),
                             ("Es folgt die zweite namentliche <a id=\"S5\"/>Abstimmung.", True),
                             ("Über den Antrag wird namentlich abgestimmt.", True), ("Darüber ist namentlich abzustimmen.", True),
                             ("Wir werden namentlich über den Antrag auf Drucksache 21/90 abstimmen.", True),
                             ("Über den Antrag stimmen wir jetzt namentlich ab.", True),
                             ('Es folgt die namentliche <a typ="druckseitennummer"><seite>2082</seite> <seitenbereich>C</seitenbereich></a> Abstimmung.', True),
                             ("Ich nenne namentlich die Kollegin. Sie haben zugestimmt.", False)):
            with self.subTest(words):
                changed = xml.replace("</sitzungsverlauf>", f'<tagesordnungspunkt top-id="Zusatzpunkt 9"><p klasse="J">{words}</p></tagesordnungspunkt></sitzungsverlauf>')
                self.assertIs(dip.parse_protocol_xml(changed)["names_roll_call_vote"], named)

    def test_parse_roll_call_list_page(self) -> None:
        entries = dip.parse_roll_call_list_page((FIXTURES / "roll_call_list.html").read_text(encoding="utf-8"))

        self.assertEqual(len(entries), 1)
        vote = entries[0]
        self.assertEqual(vote["id"], "12345")
        self.assertEqual(vote["date"], "2024-05-15")
        self.assertEqual(vote["document_numbers"], ["20/123", "20/456"])
        self.assertEqual(vote["total"], {"yes": 10, "no": 5, "abstain": 2, "absent": 1})

    # Value: protects=a listing without chart values gives no total and a partial one keeps its missing counts as None, so persist stores NULL and r4 leaves the vote out; fails_when=the listing pads with 0 again (a 0:0 vote ranks first in r4 and DATA.md's "NULL, wenn die Quelle keine Gesamtzahl nennt" is false); why_new=0.32 ship review; seam=none
    def test_a_listing_without_chart_values_gives_no_total(self) -> None:
        html = (FIXTURES / "roll_call_list.html").read_text(encoding="utf-8")
        start = html.index('data-chart-values="')
        end = html.index('"', start + len('data-chart-values="'))
        self.assertEqual(dip.parse_roll_call_list_page(html[:start] + html[end + 1:])[0]["total"], {})
        partial = html[:start] + 'data-chart-values="10,5"' + html[end + 1:]
        self.assertEqual(
            dip.parse_roll_call_list_page(partial)[0]["total"], {"yes": 10, "no": 5, "abstain": None, "absent": None}
        )
        self.assertEqual(dip.vote_counts_from_csv("3,1")["abstain"], 0)  # the Fraktion rows keep their 0 padding

    def test_fetch_html_wraps_a_malformed_response_body_as_dip_error(self) -> None:
        # A response that is not valid utf-8 used to crash the build with a raw
        # UnicodeDecodeError; fetch_html's except clause now widened to also
        # catch this and convert it into the same DipError callers expect.
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *exc: object) -> None:
                return None

            def read(self) -> bytes:
                return b"\xff\xfe not valid utf-8"

        with mock.patch.object(dip.urllib.request, "urlopen", return_value=FakeResponse()):
            with self.assertRaises(dip.DipError) as ctx:
                dip.fetch_html("https://example.test/page.html")
        self.assertIn("Failed to fetch HTML", str(ctx.exception))

    def test_fetch_text_wraps_an_http_client_exception_as_dip_error(self) -> None:
        # http.client exceptions (e.g. a truncated chunked response) are not
        # OSError/URLError subclasses; fetch_text's except clause now widened
        # to also catch these rather than letting them propagate raw.
        def fake_urlopen(*args: object, **kwargs: object) -> object:
            raise http.client.IncompleteRead(b"")

        with mock.patch.object(dip.urllib.request, "urlopen", side_effect=fake_urlopen), mock.patch.object(
            dip.time, "sleep"
        ), mock.patch("sys.stderr"):
            with self.assertRaises(dip.DipError) as ctx:
                dip.fetch_text("https://example.test/protocol.xml")
        self.assertIn("Failed to fetch XML", str(ctx.exception))

    def test_parse_member_votes_maps_vote_keys(self) -> None:
        members = dip.parse_member_votes((FIXTURES / "member_votes.html").read_text(encoding="utf-8"))

        self.assertEqual(
            {member["name"]: member["vote"] for member in members},
            {
                "Ada Lovelace": "yes",
                "Bruno Beispiel": "no",
                "Clara Kontrolle": "abstain",
                "Dora Abwesend": "absent",
            },
        )
        self.assertEqual(members[0]["faction"], "SPD")
        self.assertTrue(members[0]["profile_url"].endswith("/abgeordnete/ada-lovelace"))

    # Value: protects=a member card that links back to the Abstimmung (an MP without a biography) gets no profile URL; fails_when=any first <a href> is taken as the profile and later folds distinct MPs into one identity; why_new=77 such rows on the reference cache (2026-10-22); seam=none
    def test_a_link_back_to_the_abstimmung_is_no_profile(self) -> None:
        card = (
            '<div class="col-xs-4 col-sm-3 col-md-2 bt-slide">'
            '<a href="/parlament/plenum/abstimmung/abstimmung?id=853"><h3>Ada Ohnebio</h3></a>'
            '<p class="bt-person-fraktion">SPD</p><p class="bt-person-abstimmung bt-abstimmung-ja">Ja</p></div>'
        )
        self.assertIsNone(dip.parse_member_votes(card)[0]["profile_url"])


def sitting_xml(top_body: str, number: str = "18/999") -> str:
    """The fixture sitting with ``top_body`` as an extra TOP, under another number."""
    wahlperiode, sitting = number.split("/")
    xml = (FIXTURES / "protocol.xml").read_text(encoding="utf-8")
    xml = xml.replace('wahlperiode="20" sitzung-nr="999"', f'wahlperiode="{wahlperiode}" sitzung-nr="{sitting}"')
    return xml.replace("  </sitzungsverlauf>",
                       f'    <tagesordnungspunkt top-id="Zusatzpunkt 3">{top_body}</tagesordnungspunkt>\n  </sitzungsverlauf>')


class PrintedDrucksachenTests(unittest.TestCase):
    """A TOP's Drucksachen printed as plain text in its heading lines (WP 18, 19 and most of WP 20)."""

    LINK = "https://dserver.bundestag.de/btd/18/012/1801234.pdf"

    def printed(self, top_body: str, number: str = "18/999") -> list[tuple[str, str | None]]:
        top = dip.parse_protocol_xml(sitting_xml(top_body, number))["agenda_items"][-1]
        self.assertEqual(top["top_id"], "Zusatzpunkt 3")
        return [(doc["dokumentnummer"], doc["url"]) for doc in top["drucksachen"]]

    # Value: protects=a TOP of WP 18, 19 and early WP 20 keeps the Drucksachen its Protokoll prints as plain text; fails_when=only <a> elements are read; why_new=600 sittings had no xml row (TODOS "Printed Drucksachen are read only from links"); seam=parse_protocol_xml
    def test_a_heading_line_gives_its_numbers_without_a_url(self) -> None:
        self.assertEqual(self.printed('<p klasse="T_NaS">Beratung</p><p klasse="T_Drs">Drucksachen 18/1234, 18/1235</p>'
                                      '<p klasse="T_fett">Drucksache 18/1300</p>'),
                         [("18/1234", None), ("18/1235", None), ("18/1300", None)])
        # Printed again in a later line, in another spelling: still one entry.
        self.assertEqual(self.printed('<p klasse="T_Drs">Drucksachen 18/1234, 18/1235</p><p klasse="T_Drs">Drucksache 18/01234</p>'),
                         [("18/1234", None), ("18/1235", None)])

    # Value: protects=a Drucksache a TOP both prints and links is one entry with its link, wherever under the TOP the link stands; fails_when=the plain number is kept beside or instead of a link in a later line or directly under the TOP; why_new=the coverage audit of the ship run removed the rule and no test failed; seam=parse_protocol_xml
    def test_a_number_both_linked_and_printed_is_one_entry_with_the_link(self) -> None:
        self.assertEqual(self.printed(f'<p klasse="T_Drs">Drucksachen <a href="{self.LINK}">18/1234</a>, 18/1235</p>'
                                      '<p klasse="T_Drs">Drucksache 18/01234</p>'),
                         [("18/1234", self.LINK), ("18/1235", None)])
        # Printed first, linked later in a line that is no heading; and a link that stands directly under the TOP.
        self.assertEqual(self.printed('<p klasse="T_Drs">Drucksachen 18/1234, 18/1235</p>'
                                      f'<p klasse="J">Zu <a href="{self.LINK}">18/1234</a>.</p>'),
                         [("18/1235", None), ("18/1234", self.LINK)])
        self.assertEqual(self.printed(f'<p klasse="T_Drs">Drucksache 18/1235</p><a href="{self.LINK}">18/1234</a>'),
                         [("18/1235", None), ("18/1234", self.LINK)])

    # Value: protects=a TOP's Drucksachen stand in the order the Protokoll names them, which agenda_item_documents.rank and the Dossier show; fails_when=the linked numbers are listed before the printed ones (21/86 TOP 9 had its first number last); why_new=six TOPs hold both kinds; seam=parse_protocol_xml
    def test_linked_and_printed_numbers_keep_the_order_of_the_protokoll(self) -> None:
        other = self.LINK.replace("1801234", "1801236")
        self.assertEqual(self.printed('<p klasse="T_Drs">Drucksache 18/1300</p>'
                                      f'<p klasse="T_Drs">Drucksachen 18/1233, <a href="{self.LINK}">18/1234</a>, 18/1235, <a href="{other}">18/1236</a></p>'
                                      f'<p klasse="J">Zu <a href="{other}">18/1236</a> und <a href="{self.LINK}#seite=2">18/1234</a>.</p>'
                                      '<p klasse="T_Drs">Drucksache 18/1301</p>'),
                         [("18/1300", None), ("18/1233", None), ("18/1234", self.LINK), ("18/1235", None), ("18/1236", other),
                          ("18/1234", f"{self.LINK}#seite=2"), ("18/1301", None)])

    def test_the_forms_a_printed_line_takes(self) -> None:
        for text, expected in (
            ("Drucksache 18/1234 (neu)", ["18/1234"]),
            ("Drucksachen 18/1234 Nr. 1.2, 18/1235", ["18/1234", "18/1235"]),
            ("Drucksache 18/ 1234", ["18/1234"]),
            ("Drucksache18/1234", ["18/1234"]),
            ("– Drucksache 18/1234 –", ["18/1234"]),
            ("zu Drucksache 18/1234", ["18/1234"]),
            ("Drucksach e 19/2509", ["19/2509"]),  # 19/37, Zusatzpunkt 5
            ("Drucksachen 447/26, 18/1234", ["18/1234"]),
            ("Drucksache 447/26", []),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.printed(f'<p klasse="T_Drs">{text}</p>'), [(number, None) for number in expected])

    # Value: protects=no number is filed under a TOP that does not print it as its own: a line inside a Rede mostly announces another TOP, a J paragraph is the chair speaking, a case number is no Drucksache; fails_when=every descendant paragraph or every NN/NNNN is read; why_new=the main failure the plan guards against; seam=parse_protocol_xml
    def test_a_line_that_is_not_the_tops_own_heading_line_gives_nothing(self) -> None:
        for body in (
            '<rede id="R9"><p klasse="redner"><redner id="11001"><name><vorname>Ada</vorname><nachname>Lovelace</nachname>'
            '<fraktion>SPD</fraktion></name></redner>Ada Lovelace (SPD):</p><p klasse="J">Danke.</p>'
            '<p klasse="T_Drs">Drucksache 18/1234</p></rede>',
            '<p klasse="J">Drucksache 18/1234 liegt vor.</p>',
            '<p klasse="T_fett">Streitverfahren vor dem Bundesverfassungsgericht 2 BvE 2/16</p>',
            '<p klasse="T_fett">Änderung der Verordnung (EG) Nr. 861/2007 auf Drucksache 18/1234</p>',
        ):
            with self.subTest(body=body):
                self.assertEqual(self.printed(body), [])

    def test_the_listed_misprints_are_corrected_in_their_sitting_only(self) -> None:
        for number, text, expected in (("18/146", "8/6940", "18/6940"), ("20/208", "22/13168", "20/13168"),
                                       ("18/37", "18/148", "18/1489"), ("19/46", "19/242", "19/2425"),
                                       ("19/166", "19/20017", "19/20107"), ("19/210", "19/19/26544", "19/26544"),
                                       ("19/230", "19/2881 2", "19/28812"),
                                       ("18/147", "8/6940", "8/6940"), ("20/207", "22/13168", "22/13168"),
                                       ("18/38", "18/148", "18/148"), ("19/231", "19/2881", "19/2881")):
            with self.subTest(number=number):
                self.assertEqual(self.printed(f'<p klasse="T_Drs">Drucksache {text}</p>', number), [(expected, None)])

    # Value: protects=no TOP gets a real but foreign Drucksache cut out of a garbled number; fails_when=the first two parts of "19/19/26544" are read as 19/19; why_new=19/210 Zusatzpunkt 13 stored 19/19, a Darfur mandate; seam=parse_protocol_xml
    def test_a_number_with_a_second_slash_gives_nothing_unless_it_is_listed(self) -> None:
        self.assertEqual(self.printed('<p klasse="T_Drs">Drucksachen 19/19/26544, 19/26545</p>', "19/211"), [("19/26545", None)])

    # Value: protects=the Politikfelder can tell a collective paper from a TOP's own bill; fails_when=the parser drops "Nr. 1.3" or "Buchstabe a" and keeps the bare number, or marks a number the TOP also cites whole; why_new=18/228 TOP 27 took two fields from bills that are not on it; seam=parse_protocol_xml
    def test_a_number_cited_only_in_part_is_marked(self) -> None:
        def marked(body: str) -> list[str]:
            top = dip.parse_protocol_xml(sitting_xml(body, "18/999"))["agenda_items"][-1]
            return [doc["dokumentnummer"] for doc in top["drucksachen"] if doc.get("in_part")]

        for tail in ("Nr. 1.3", "Nr.\u00a01.3", "Nr 1.2", "Nr. A.22", "A.6", "(neu) Nr. 2.3", "Buchstabe a", "Buchstaben a bis d"):
            with self.subTest(tail=tail):
                self.assertEqual(marked(f'<p klasse="T_Drs">Drucksachen 18/1233, 18/1234 {tail}, 18/1235</p>'), ["18/1234"])
        for text in ("18/1234 (neu)", "18/1234 (v. 12.05.21)", "18/1234 und 18/1235", "18/1234 Beschlussfassung"):
            with self.subTest(text=text):
                self.assertEqual(marked(f'<p klasse="T_Drs">Drucksachen {text}</p>'), [])
        # A linked number is marked by its line too; one the TOP also cites whole is not.
        self.assertEqual(marked(f'<p klasse="T_Drs">Drucksachen <a href="{self.LINK}">18/1234</a> Nr. 1.3, 18/1235</p>'), ["18/1234"])
        self.assertEqual(marked('<p klasse="T_Drs">Drucksache 18/1234 Buchstabe a</p><p klasse="T_Drs">Drucksache 18/01234</p>'), [])

    # Value: protects=20/208 keeps no row for a Drucksache of a Wahlperiode 22; fails_when=the correction reaches plain text only, so the linked 22/13168 stays beside 20/13168; why_new=20/208 prints its misprint as a link to a file of that wrong number; seam=parse_protocol_xml
    def test_a_linked_misprint_is_corrected_and_loses_its_wrong_link(self) -> None:
        line = ('<p klasse="T_Drs">Drucksachen <a href="https://dserver.bundestag.de/btd/20/127/2012773.pdf">20/12773</a>, '
                '<a href="https://dserver.bundestag.de/btd/22/131/2213168.pdf">22/13168</a></p>')
        right = ("20/12773", "https://dserver.bundestag.de/btd/20/127/2012773.pdf")
        self.assertEqual(self.printed(line, "20/208"), [right, ("20/13168", None)])
        self.assertEqual(self.printed(line, "20/207"),
                         [right, ("22/13168", "https://dserver.bundestag.de/btd/22/131/2213168.pdf")])

    # Value: protects=an online build and a replay give a TOP the same DIP positions: a replay assigns positions again only where a section was split, so a number only printed must not decide one; fails_when=api_fields counts a number without a URL; why_new=printed numbers entered top["drucksachen"]; seam=enrich_with_api
    def test_only_a_linked_number_assigns_a_dip_position(self) -> None:
        class FakeClient:
            def list_all(self, path, params):
                if path != "/vorgangsposition":
                    return []
                if "f.vorgang" in params:
                    return [{"id": "d1", "vorgang_id": "v1", "dokumentart": "Drucksache",
                             "fundstelle": {"dokumentnummer": "18/1234", "herausgeber": "BT"}}]
                return [{"id": "p1", "vorgang_id": "v1", "titel": "Ganz anderer Titel",
                         "fundstelle": {"anfangsseite": 104, "endseite": 104}}]

            def get_json(self, path):
                raise AssertionError(path)

        def assigned(line: str) -> list[str]:
            parsed = dip.parse_protocol_xml(sitting_xml(f'<p klasse="T_NaS">Beratung</p><p klasse="T_Drs">Drucksache {line}</p>'))
            parsed["agenda_items"][-1]["page_range"] = {"start": {"page": 104}, "end": {"page": 104}}
            with mock.patch("sys.stderr"):
                enriched = dip.enrich_with_api(FakeClient(), {"id": "x", "dokumentnummer": "18/999", "datum": "2016-01-14"},
                                               parsed, person_limit=0)
            return [position["vorgang_id"] for position in enriched["agenda_items"][-1]["api"]["positions"]]

        self.assertEqual(assigned(f'<a href="{self.LINK}">18/1234</a>'), ["v1"])
        self.assertEqual(assigned("18/1234"), [])


class PersonCacheTests(unittest.TestCase):
    # Value (D5): protects=a backfill pays one /person request per person, not one per sitting,
    # and never keeps a failed lookup; fails_when=a repeat person is fetched again or a failure
    # is cached; seam=enrich_with_api(person_cache=...); no_claim=live DIP person records.
    def test_a_person_is_fetched_once_per_build_and_a_failure_is_retried(self) -> None:
        requests: list[str] = []

        class FakeClient:
            def list_all(self, path, params):
                if path == "/aktivitaet":
                    return [{"id": "a1", "person_id": "p1"}, {"id": "a2", "person_id": "p2"}]
                return []

            def get_json(self, path):
                requests.append(path)
                if path == "/person/p2" and requests.count(path) == 1:
                    raise dip.DipError("DIP answered 503")
                return {"id": path.rsplit("/", 1)[1], "nachname": "N", "vorname": "V"}

        parsed = dip.parse_protocol_xml((FIXTURES / "protocol.xml").read_text(encoding="utf-8"))
        cache: dict = {}
        with mock.patch("sys.stderr"):
            first = dip.enrich_with_api(FakeClient(), {"id": "x", "dokumentnummer": "21/43", "datum": "2025-12-10"},
                                        parsed, person_limit=0, person_cache=cache)
            second = dip.enrich_with_api(FakeClient(), {"id": "y", "dokumentnummer": "21/43", "datum": "2025-12-10"},
                                         parsed, person_limit=0, person_cache=cache)
        self.assertEqual(requests, ["/person/p1", "/person/p2", "/person/p2"])
        self.assertEqual([p["id"] for p in first["sampled_people"]], ["p1"])
        self.assertEqual(sorted(p["id"] for p in second["sampled_people"]), ["p1", "p2"])

    # Value (A3 pilot, docs/plans/a3-pilot.md): protects=a DIP /person stall costs one sitting
    # three failed lookups, not three timed-out attempts per remaining person (51 minutes for
    # 18/154 in the pilot); fails_when=lookups continue after consecutive failures, or the
    # skipped persons are not counted as failures; seam=enrich_with_api.
    def test_person_lookups_stop_for_the_sitting_after_consecutive_failures(self) -> None:
        requests: list[str] = []

        class FakeClient:
            def list_all(self, path, params):
                if path == "/aktivitaet":
                    return [{"id": f"a{n}", "person_id": f"p{n}"} for n in range(6)]
                return []

            def get_json(self, path):
                requests.append(path)
                if path == "/person/p0":
                    return {"id": "p0"}
                raise dip.DipError("timed out")

        parsed = dip.parse_protocol_xml((FIXTURES / "protocol.xml").read_text(encoding="utf-8"))
        with mock.patch("sys.stderr"):
            result = dip.enrich_with_api(FakeClient(), {"id": "x", "dokumentnummer": "21/43", "datum": "2025-12-10"},
                                         parsed, person_limit=0, person_cache={})
        self.assertEqual(requests, ["/person/p0", "/person/p1", "/person/p2", "/person/p3"])
        self.assertEqual(result["api_totals"]["person_record_fetch_error_count"], 5)


if __name__ == "__main__":
    unittest.main()
