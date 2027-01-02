"""DIP request budget (a3-pilot.md, second attempt 2026-10-23): DIP stops answering
after about a hundred requests, so no request may be spent on what is already
known."""

from __future__ import annotations

import json
import unittest
from unittest import mock

import _support  # noqa: F401
import build_site as build
import dip_cache
import validate_dip_protocol as dip


def paged(pages: list[dict]) -> mock.Mock:
    return mock.Mock(side_effect=[dict(page) for page in pages])


class NumFoundStopTests(unittest.TestCase):
    def list_all(self, pages: list[dict]) -> tuple[list[dict], int]:
        get_json = paged(pages)
        with mock.patch.object(dip.ApiClient, "get_json", get_json):
            documents = dip.ApiClient(api_key="k").list_all("/vorgangsposition", {"f.vorgang": "1"})
        return documents, get_json.call_count

    # Value: protects=a list that fits in one page costs one request; fails_when=list_all asks
    # for the next cursor page only to learn the list has ended (23 of 46 requests in the
    # 2026-10-23 pilot); seam=ApiClient.list_all with get_json stubbed.
    def test_a_list_complete_on_its_first_page_costs_one_request(self) -> None:
        documents, calls = self.list_all([
            {"documents": [{"id": "1"}, {"id": "2"}], "cursor": "a", "numFound": 2},
            {"documents": [], "cursor": "a", "numFound": 2},
        ])
        self.assertEqual([d["id"] for d in documents], ["1", "2"])
        self.assertEqual(calls, 1)

    # Value: protects=a repeated document across pages does not end the list early;
    # fails_when=the stop counts documents, not distinct ids; seam=ApiClient.list_all.
    def test_a_duplicate_across_pages_keeps_paging(self) -> None:
        documents, calls = self.list_all([
            {"documents": [{"id": "1"}, {"id": "2"}], "cursor": "a", "numFound": 3},
            {"documents": [{"id": "2"}, {"id": "3"}], "cursor": "b", "numFound": 3},
            {"documents": [], "cursor": "b", "numFound": 3},
        ])
        self.assertEqual(calls, 2)
        self.assertEqual(sorted({d["id"] for d in documents}), ["1", "2", "3"])

    def test_without_a_count_the_cursor_still_ends_the_list(self) -> None:
        for count in (None, True, "2"):
            with self.subTest(numFound=count):
                pages = [{"documents": [{"id": "1"}, {"id": "2"}], "cursor": "a"}, {"documents": [], "cursor": "a"}]
                if count is not None:
                    for page in pages:
                        page["numFound"] = count
                _, calls = self.list_all(pages)
                self.assertEqual(calls, 2)

    # Value: protects=the catalog fetch also stops once DIP's count is reached;
    # fails_when=fetch_protocols pays for an end-of-list page each run; seam=fetch_protocols
    # with the client stubbed.
    def test_the_catalog_stops_once_the_count_is_reached(self) -> None:
        client = mock.Mock()
        client.get_json.side_effect = [
            {"documents": [{"id": "1"}, {"id": "2"}], "cursor": "a", "numFound": 3},
            {"documents": [{"id": "3"}], "cursor": "b", "numFound": 3},
            {"documents": [], "cursor": "b", "numFound": 3},
        ]
        self.assertEqual(len(build.fetch_protocols(client, 0, [], None)), 3)
        self.assertEqual(client.get_json.call_count, 2)



def protocol(number: str, *, xml: bool = True) -> dict:
    wp, _, n = number.partition("/")
    return {"id": f"{wp}{int(n):04d}", "dokumentnummer": number, "datum": f"{2000 + int(wp)}-01-{int(n):02d}",
            "fundstelle": {"xml_url": f"https://dserver.bundestag.de/btp/{wp}/{wp}{int(n):03d}.xml" if xml else ""}}


class CatalogReuseTests(unittest.TestCase):
    """Owner decision 2026-10-23: a closed Wahlperiode's catalog comes from the cache;
    the whole catalog is fetched when the cache is missing, older than 7 days since
    its last full fetch, or does not add up to DIP's total."""

    NOW = build.datetime(2026, 10, 23, 12, 0, tzinfo=build.timezone.utc)

    def setUp(self) -> None:
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output_dir = build.Path(tmp.name)
        (self.output_dir / "data").mkdir()
        self.cached = [protocol("21/2"), protocol("21/1"), protocol("20/2"), protocol("20/1"), protocol("19/1")]

    def write_cache(self, protocols: list[dict], *, full: str = "2026-10-20T00:00:00Z") -> None:
        payload = {"authoritative": True, "fetched_at": "2026-10-22T00:00:00Z", "full_fetched_at": full,
                   "protocols": protocols}
        (self.output_dir / "data" / build.facts.CATALOG_FILENAME).write_text(build.json.dumps(payload), encoding="utf-8")

    def client(self, total: int, by_wp: dict[int, list[dict]]) -> mock.Mock:
        def get_json(path, params):
            wp = params.get("f.wahlperiode")
            if wp is None:
                return {"documents": [protocol("21/3")], "cursor": "x", "numFound": total}
            documents = by_wp[int(wp)]
            return {"documents": documents, "cursor": "c", "numFound": len(documents)}
        client = mock.Mock()
        client.get_json.side_effect = get_json
        return client

    def fetch(self, client: mock.Mock) -> tuple[list[str], str, mock.Mock]:
        full = mock.Mock(return_value=[protocol("21/3"), *self.cached])
        with mock.patch.object(build, "fetch_protocols", full):
            protocols, full_fetched_at = build.fetch_catalog(client, self.output_dir, now=self.NOW)
        self.order = [p["dokumentnummer"] for p in protocols]
        return sorted(p["dokumentnummer"] for p in protocols), full_fetched_at, full

    # Value: protects=a run pays for the current Wahlperiode and one count, not 48 catalog pages;
    # fails_when=closed Wahlperioden are fetched again, or the merged catalog drops or repeats
    # a sitting; seam=fetch_catalog with the client stubbed.
    def test_a_fresh_cache_supplies_the_closed_wahlperioden(self) -> None:
        self.write_cache(self.cached)
        client = self.client(6, {21: [protocol("21/3"), protocol("21/2"), protocol("21/1")]})
        numbers, full_fetched_at, full = self.fetch(client)
        self.assertEqual(numbers, ["19/1", "20/1", "20/2", "21/1", "21/2", "21/3"])
        # In DIP's order, newest first, like a full fetch: the list is written to the
        # catalog file every offline run reads.
        self.assertEqual(self.order, ["21/3", "21/2", "21/1", "20/2", "20/1", "19/1"])
        self.assertEqual(full_fetched_at, "2026-10-20T00:00:00Z")
        full.assert_not_called()
        self.assertEqual(client.get_json.call_count, 2)

    # Value: protects=a catalog file written before full_fetched_at existed counts from its
    # fetched_at, which until then was always a full fetch; fails_when=such a file forces a
    # 48-request fetch; seam=fetch_catalog.
    def test_a_file_without_full_fetched_at_counts_from_fetched_at(self) -> None:
        payload = {"authoritative": True, "fetched_at": "2026-10-20T00:00:00Z", "protocols": self.cached}
        (self.output_dir / "data" / build.facts.CATALOG_FILENAME).write_text(build.json.dumps(payload), encoding="utf-8")
        _, full_fetched_at, full = self.fetch(self.client(6, {21: [protocol("21/3"), protocol("21/2"), protocol("21/1")]}))
        full.assert_not_called()
        self.assertEqual(full_fetched_at, "2026-10-20T00:00:00Z")

    # Value: protects=a DIP that does not answer the count is not sent the 48 requests of a
    # full fetch; fails_when=a timeout falls back to the full fetch; seam=fetch_catalog.
    def test_a_dip_failure_is_raised_not_answered_with_a_full_fetch(self) -> None:
        self.write_cache(self.cached)
        client = mock.Mock()
        client.get_json.side_effect = dip.DipError("timed out")
        full = mock.Mock()
        with mock.patch.object(build, "fetch_protocols", full), self.assertRaises(dip.DipError):
            build.fetch_catalog(client, self.output_dir, now=self.NOW)
        full.assert_not_called()

    # Value: protects=the merged catalog is only used when it adds up to DIP's total, so a new
    # Wahlperiode or a gap in the cache forces the full fetch; seam=fetch_catalog.
    def test_a_count_mismatch_falls_back_to_the_full_fetch(self) -> None:
        self.write_cache(self.cached)
        numbers, full_fetched_at, full = self.fetch(self.client(7, {21: [protocol("21/3"), protocol("21/2"), protocol("21/1")]}))
        full.assert_called_once()
        self.assertEqual(full_fetched_at, "2026-10-23T12:00:00Z")
        self.assertEqual(len(numbers), 6)

    def test_a_missing_or_old_cache_falls_back_to_the_full_fetch(self) -> None:
        for case in ("missing", "old", "not authoritative"):
            with self.subTest(case=case):
                path = self.output_dir / "data" / build.facts.CATALOG_FILENAME
                path.unlink(missing_ok=True)
                if case == "old":
                    self.write_cache(self.cached, full="2026-10-15T11:59:00Z")
                elif case == "not authoritative":
                    path.write_text(build.json.dumps({"protocols": self.cached}), encoding="utf-8")
                client = self.client(6, {})
                _, _, full = self.fetch(client)
                full.assert_called_once()
                client.get_json.assert_not_called()

    # Value: protects=a closed Wahlperiode whose sitting has no XML yet is fetched fresh, so the
    # sitting becomes acquirable once DIP lists its XML; seam=fetch_catalog.
    def test_a_closed_wahlperiode_with_a_sitting_without_xml_is_fetched_fresh(self) -> None:
        self.cached[2] = protocol("20/2", xml=False)
        self.write_cache(self.cached)
        client = self.client(6, {21: [protocol("21/3"), protocol("21/2"), protocol("21/1")],
                                 20: [protocol("20/2"), protocol("20/1")]})
        numbers, _, full = self.fetch(client)
        full.assert_not_called()
        self.assertEqual(client.get_json.call_count, 3)
        self.assertEqual(numbers, ["19/1", "20/1", "20/2", "21/1", "21/2", "21/3"])

    # Value: protects=the real catalog's shape still reuses the cache: Wahlperioden 1-17 list no
    # XML for any sitting, and Sonderdrucke ("SDr 1981") carry no Wahlperiode; fails_when=either
    # forces a full fetch or a fresh fetch every run (found on the 4,677-entry catalog);
    # seam=fetch_catalog.
    def test_wahlperioden_without_any_xml_and_sonderdrucke_come_from_the_cache(self) -> None:
        self.cached += [protocol("17/1", xml=False), protocol("17/2", xml=False),
                        {"id": "sdr81", "dokumentnummer": "SDr 1981", "fundstelle": {}}]
        self.write_cache(self.cached)
        client = self.client(9, {21: [protocol("21/3"), protocol("21/2"), protocol("21/1")]})
        numbers, _, full = self.fetch(client)
        full.assert_not_called()
        self.assertEqual(client.get_json.call_count, 2)
        self.assertEqual(len(numbers), 9)

    # Value: protects=the age counts from the last full fetch, not the last merge, so a run every
    # day still refetches the whole catalog weekly; seam=render_site's catalog file.
    def test_a_merged_catalog_keeps_its_full_fetch_time(self) -> None:
        payload = build.catalog_payload([protocol("21/1")], full_fetched_at="2026-10-20T00:00:00Z")
        self.assertEqual(payload["full_fetched_at"], "2026-10-20T00:00:00Z")
        self.assertTrue(payload["authoritative"])

    # Value: protects=the cached list says what DIP lists, not what one run did with it; fails_when=an outcome is written into the file, or one an older build left there comes back with the closed Wahlperioden; why_new=a sitting taken back stayed "excluded" for up to 7 days; seam=catalog_payload, fetch_catalog
    def test_a_runs_outcome_is_neither_cached_nor_read_back(self) -> None:
        marked = {**protocol("20/1"), "dossier_failure_reasons": ["excluded"]}
        self.assertEqual(build.catalog_payload([marked], full_fetched_at=None)["protocols"], [protocol("20/1")])
        self.assertIn("dossier_failure_reasons", marked)  # the run itself goes on reading it
        self.cached = [marked if p["dokumentnummer"] == "20/1" else p for p in self.cached]
        self.write_cache(self.cached)
        with mock.patch.object(build, "fetch_protocols", side_effect=AssertionError("full fetch")), mock.patch("sys.stderr"):
            protocols, _ = build.fetch_catalog(self.client(len(self.cached), {21: [p for p in self.cached if p["dokumentnummer"].startswith("21/")]}),
                                               self.output_dir, now=self.NOW)
        self.assertEqual([p for p in protocols if "dossier_failure_reasons" in p], [])

    # Value: protects=the store and the cached list carry one fetch time, so a repersist that changes nothing keeps the store;
    #   fails_when=the file is stamped when the build writes it, at its end; seam=catalog_payload
    def test_the_cached_catalog_keeps_the_time_dip_answered(self) -> None:
        payload = build.catalog_payload([protocol("21/1")], full_fetched_at=None, fetched_at="2026-12-17T10:08:54Z")
        self.assertEqual((payload["fetched_at"], payload["full_fetched_at"]), ("2026-12-17T10:08:54Z", "2026-12-17T10:08:54Z"))


class VorgangDrucksachenCacheTests(unittest.TestCase):
    """A Vorgang's Drucksachen cost two requests (2026-10-23 pilot: 23 Vorgänge, 46 requests
    for one sitting); a Vorgang met again costs none."""

    def setUp(self) -> None:
        self.parsed = dip.parse_protocol_xml((_support.FIXTURES / "protocol.xml").read_text(encoding="utf-8"))
        self.requests: list[str] = []
        requests = self.requests

        class FakeClient:
            def list_all(self, path, params):
                if path == "/vorgangsposition" and "f.plenarprotokoll" in params:
                    return [{"id": "pp1", "vorgang_id": "v1", "titel": "Beratung Testgesetz",
                             "fundstelle": {"anfangsseite": "101", "endseite": "101"}}]
                if path == "/vorgangsposition":
                    requests.append(params["f.vorgang"])
                    return [{"id": "d1", "vorgang_id": "v1", "dokumentart": "Drucksache", "titel": "Testgesetz",
                             "fundstelle": {"dokumentnummer": "21/100", "herausgeber": "BT"}},
                            {"id": "d2", "vorgang_id": "v1", "dokumentart": "Plenarprotokoll", "fundstelle": {}}]
                return []

            def get_json(self, path):
                return {}

        self.client = FakeClient()

    def enrich(self, cache: dict, number: str = "21/43", wahlperiode: int = 21) -> dict:
        with mock.patch("sys.stderr"):
            return dip.enrich_with_api(
                self.client, {"id": number, "dokumentnummer": number, "wahlperiode": wahlperiode, "datum": "2025-12-10"},
                self.parsed, person_limit=0, vorgang_drucksachen_cache=cache,
            )

    # Value: protects=a Vorgang's Drucksachen are fetched once per cache, and a cached Vorgang
    # links the same Drucksachen as a fetched one; fails_when=the cache is ignored, or it holds
    # what the derivation does not read; seam=enrich_with_api(vorgang_drucksachen_cache=...).
    def test_a_vorgang_met_again_costs_no_request(self) -> None:
        cache: dict = {}
        first = self.enrich(cache)
        second = self.enrich(cache, "21/44")
        self.assertEqual(self.requests, ["v1"])
        self.assertEqual(first["agenda_items"], second["agenda_items"])
        self.assertEqual(cache["v1"]["wahlperiode"], 21)
        self.assertEqual([d["dokumentnummer"] for d in cache["v1"]["drucksachen"]], ["21/100"])


class DipCacheFileTests(unittest.TestCase):
    """Owner decisions 2026-10-23: a closed Wahlperiode's Vorgang Drucksachen are kept across
    runs with no expiry; a /person record for 30 days."""

    NOW = build.datetime(2026, 10, 23, 12, 0, tzinfo=build.timezone.utc)

    def setUp(self) -> None:
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output_dir = build.Path(tmp.name)
        (self.output_dir / "data").mkdir()

    # Value: protects=a restarted backfill pays nothing for what an earlier run fetched,
    # while a current-Wahlperiode Vorgang, which DIP still extends, is fetched fresh;
    # fails_when=current-WP entries persist, closed ones do not, or the files do not
    # round-trip; seam=dip_cache.DipCache load/save.
    def test_closed_wahlperiode_vorgaenge_and_persons_round_trip(self) -> None:
        cache = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW)
        cache.vorgang_drucksachen["v19"] = {"wahlperiode": 19, "drucksachen": [{"dokumentnummer": "19/1"}]}
        cache.vorgang_drucksachen["v21"] = {"wahlperiode": 21, "drucksachen": []}
        cache.vorgang_drucksachen["vx"] = {"wahlperiode": None, "drucksachen": []}
        cache.persons["p1"] = {"id": "p1"}
        cache.save()
        again = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW)
        self.assertEqual(sorted(again.vorgang_drucksachen), ["v19"])
        self.assertEqual(again.vorgang_drucksachen["v19"]["drucksachen"], [{"dokumentnummer": "19/1"}])
        self.assertEqual(again.persons, {"p1": {"id": "p1"}})

    # Value: protects=a person record older than 30 days is fetched again, keeping its first
    # fetch time while it lives (a re-save must not make it young); seam=DipCache load/save.
    def test_a_person_expires_30_days_after_its_fetch(self) -> None:
        cache = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW)
        cache.persons["p1"] = {"id": "p1"}
        cache.save()
        later = self.NOW + build.timedelta(days=29)
        kept = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=later)
        self.assertIn("p1", kept.persons)
        kept.save()
        expired = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW + build.timedelta(days=31))
        self.assertEqual(expired.persons, {})

    # Value: protects=the store gate's fresh build lists every MdB the store was built with ("whatever its age",
    # validate_store_gate.cached_roster); fails_when=an online build 31 days later drops the expired /person
    # records from the file (2026-12-17: 1,949 records became 453), or writes them back as fresh, or over a new answer;
    # seam=DipCache load/save, read back through cached_roster.
    def test_an_expired_person_stays_in_the_file_and_is_never_served(self) -> None:
        import validate_store_gate as gate

        cache = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW)
        cache.persons["11"] = {"id": "11", "nachname": "Alt"}
        cache.persons["12"] = {"id": "12", "nachname": "Alt"}
        cache.save()
        for days in (31, 40):  # twice: a second build must not lose or renew what the first one kept
            later = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW + build.timedelta(days=days))
            self.assertNotIn("11", later.persons)
            later.persons["12"] = {"id": "12", "nachname": f"Neu {days}"}
            later.save()
        self.assertEqual(gate.cached_roster(self.output_dir).records,
                         [{"id": "11", "nachname": "Alt"}, {"id": "12", "nachname": "Neu 40"}])

    def test_an_unreadable_file_is_an_empty_cache(self) -> None:
        for name in (dip_cache.VORGANG_FILENAME, dip_cache.PERSON_FILENAME):
            (self.output_dir / "data" / name).write_text("{not json", encoding="utf-8")
        with mock.patch("sys.stderr"):
            cache = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW)
        self.assertEqual((cache.vorgang_drucksachen, cache.persons), ({}, {}))


    # Value: protects=a sitting that fails part-way still leaves what it fetched in the cache
    # files (the 2026-10-23 run ended on SIGTERM after DIP stopped); fails_when=the caches are
    # saved only at the end of the run, or not after a failed sitting; seam=fetch_report
    # with dip.build_report stubbed.
    def test_the_caches_are_saved_after_each_sitting_even_a_failed_one(self) -> None:
        saved = mock.Mock()
        seen: dict = {}

        def build_report(args, protocol):
            seen.update(person=args.person_cache, vorgang=args.vorgang_drucksachen_cache)
            raise dip.DipError("DIP API request failed for /person/309: timed out")

        caches = ({"p": {}}, {"v": {}})
        with mock.patch.object(build.dip, "build_report", side_effect=build_report), \
                self.assertRaises(dip.DipError):
            build.fetch_report(
                protocol={"id": "1", "dokumentnummer": "19/238"}, output_dir=self.output_dir, api_key="k", sleep=0,
                person_limit=0, vote_scan_pages=0, roll_call_list_id=None, summary_mode="off",
                summary_provider="anthropic", anthropic_api_key=None, gemini_api_key=None, summary_model=None,
                existing_report=None, person_cache=caches[0], vorgang_drucksachen_cache=caches[1],
                save_dip_caches=saved,
            )
        saved.assert_called_once()
        self.assertIs(seen["person"], caches[0])
        self.assertIs(seen["vorgang"], caches[1])



class PersonListsTests(unittest.TestCase):
    """The /person lists of the roster, 39 requests for the Wahlperioden 18 to 21."""

    NOW = DipCacheFileTests.NOW
    setUp = DipCacheFileTests.setUp

    def lists(self, answers: dict, *, hours: float = 0, count: int | None = None) -> dip_cache.PersonLists:
        """The lists as a run ``hours`` after NOW sees them; DIP answers ``answers``, one person a page,
        and says that each list holds ``count`` persons, by default as many as it does."""
        self.asked: list[tuple] = []

        def get_json(path, params):
            wahlperiode, cursor = params["f.wahlperiode"], params.get("cursor", 0)
            self.asked.append((wahlperiode, cursor))
            answer = answers[wahlperiode]
            if isinstance(answer, Exception):
                raise answer
            return {"documents": answer[cursor:cursor + 1], "cursor": cursor + 1, "numFound": len(answer) if count is None else count}

        return dip_cache.PersonLists(mock.Mock(get_json=get_json), dip_cache.DipCache.load(
            self.output_dir, newest_wahlperiode=21, now=self.NOW + build.timedelta(hours=hours)))

    def ask(self, lists: dip_cache.PersonLists, wahlperiode: int) -> list[str]:
        return [person["id"] for person in lists.list_all("/person", {"f.wahlperiode": wahlperiode})]

    # Value: protects=a run that DIP cut off in the middle of the lists leaves the finished ones to the next run of the day, each with exactly its own persons; fails_when=the lists are saved only at the end, or answered from all cached persons; why_new=three updates on 2026-12-28 and 2026-12-30 fetched them anew each time; seam=PersonLists over the file
    def test_a_list_fetched_today_is_not_asked_for_again(self) -> None:
        first = self.lists({20: [{"id": "1"}, {"id": "2"}], 21: dip.DipError("timed out")})
        self.assertEqual(self.ask(first, 20), ["1", "2"])
        with self.assertRaises(dip.DipError):
            self.ask(first, 21)
        again = self.lists({20: [{"id": "1"}, {"id": "2"}], 21: [{"id": "2"}, {"id": "3"}]}, hours=9)
        self.assertEqual(self.ask(again, 20), ["1", "2"])
        self.assertEqual(self.ask(again, 21), ["2", "3"])
        self.assertEqual(self.asked, [(20, 0), (21, 0), (21, 1)])  # of 20 only the count
        joined = self.lists({20: [{"id": "1"}, {"id": "2"}, {"id": "4"}]}, hours=9)
        self.assertEqual(self.ask(joined, 20), ["1", "2", "4"])  # DIP counts one more by now

    # Value: protects=the daily run sees who left or joined since yesterday; fails_when=a list is served as long as a single person record (30 days); seam=PersonLists over the file
    def test_the_list_of_yesterday_is_fetched_anew(self) -> None:
        self.ask(self.lists({21: [{"id": "1", "fraktion": "SPD"}, {"id": "2"}]}), 21)
        next_day = self.lists({21: [{"id": "1", "fraktion": "fraktionslos"}]}, hours=24)
        self.assertEqual(self.ask(next_day, 21), ["1"])
        later = dip_cache.DipCache.load(self.output_dir, newest_wahlperiode=21, now=self.NOW + build.timedelta(days=30, hours=12))
        self.assertEqual(later.persons, {"1": {"id": "1", "fraktion": "fraktionslos"}})  # 2 expired, 1 is as of the second list

    # Value: protects=a list shorter than DIP says it is never becomes the roster; fails_when=it is kept as the whole list and served for the rest of the day; why_new=the lists the update fetched first were counted, those of the roster were not (review, 2026-12-30); seam=PersonLists over the file
    def test_a_list_shorter_than_dips_count_is_refused(self) -> None:
        with self.assertRaises(dip.DipError):
            self.ask(self.lists({21: [{"id": "1"}]}, count=2), 21)
        self.assertEqual(self.ask(self.lists({21: [{"id": "1"}, {"id": "2"}]}), 21), ["1", "2"])

    # Value: protects=a file whose lists cannot be read, or name a person it does not hold, costs requests and drops nobody from the roster; fails_when=such a list ends the build or is served short; seam=PersonLists over a file written here
    def test_a_list_that_cannot_be_served_whole_is_fetched(self) -> None:
        stamp = self.NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
        for lists in ([], {"21": None}, {"21": {"ids": ["1"]}}, {"21": {"fetched_at": "gestern", "ids": ["1"]}},
                      {"21": {"fetched_at": stamp}}, {"21": {"fetched_at": stamp, "ids": ["1", "2"]}}):
            with self.subTest(lists=lists):
                (self.output_dir / "data" / dip_cache.PERSON_FILENAME).write_text(json.dumps(
                    {"version": 1, "persons": {"1": {"fetched_at": stamp, "record": {"id": "1"}}}, "lists": lists}))
                self.assertEqual(self.ask(self.lists({21: [{"id": "1"}, {"id": "2"}]}), 21), ["1", "2"])


class DipBreakerTests(unittest.TestCase):
    """2026-10-23: a blocked DIP times out every attempt at 60 s, and the run kept asking.
    After DIP_FAILURE_LIMIT consecutive failed requests the run stops asking DIP."""

    def get(self, client: dip.ApiClient, opener: mock.Mock) -> object:
        with mock.patch.object(dip.urllib.request, "urlopen", opener), mock.patch.object(dip.time, "sleep"), \
                mock.patch("sys.stderr"):
            try:
                return client.get_json("/person/1")
            except dip.DipError as exc:
                return exc

    # Value: protects=once DIP has failed DIP_FAILURE_LIMIT requests in a row, no further
    # request is sent in this run, and the error names the stop; fails_when=every later
    # request still waits out three 60 s timeouts; seam=ApiClient.get_json with a DipBreaker.
    def test_consecutive_failures_open_the_breaker_and_stop_requests(self) -> None:
        breaker = dip.DipBreaker()
        client = dip.ApiClient(api_key="k", retries=1, breaker=breaker)
        opener = mock.Mock(side_effect=TimeoutError("timed out"))
        for _ in range(dip.DIP_FAILURE_LIMIT):
            self.assertIsInstance(self.get(client, opener), dip.DipError)
        sent = opener.call_count
        self.assertEqual(sent, dip.DIP_FAILURE_LIMIT * 2)
        stopped = self.get(dip.ApiClient(api_key="k", breaker=breaker), opener)  # a later sitting's client
        self.assertIsInstance(stopped, dip.DipUnavailable)
        self.assertIn("stopped answering", str(stopped))
        self.assertEqual(opener.call_count, sent)
        with self.assertRaises(dip.DipUnavailable):
            breaker.check()

    # Value: protects=only consecutive failures count, and an answer that is a refusal (404)
    # is an answer; fails_when=failures spread over a long run add up, or a missing person
    # stops the run; seam=ApiClient.get_json with a DipBreaker.
    def test_an_answer_resets_the_count_and_a_404_is_an_answer(self) -> None:
        import urllib.error
        breaker = dip.DipBreaker()
        client = dip.ApiClient(api_key="k", retries=0, breaker=breaker)
        fail = mock.Mock(side_effect=TimeoutError("timed out"))
        ok = mock.Mock(return_value=_Response('{"id": "1"}'))
        not_found = mock.Mock(side_effect=urllib.error.HTTPError("u", 404, "nf", {}, None))
        for _ in range(3):
            self.get(client, fail)
            self.assertEqual(self.get(client, ok), {"id": "1"})
        for _ in range(dip.DIP_FAILURE_LIMIT + 1):
            self.get(client, not_found)
        self.assertEqual(self.get(client, ok), {"id": "1"})

    # Value: protects=after the stop, a remaining sitting costs no request at all, not even its
    # dserver XML; fails_when=each sitting builds a fresh client without the run's breaker, or
    # downloads its XML before the first DIP call fails; seam=fetch_report -> build_report.
    def test_a_sitting_after_the_stop_sends_nothing(self) -> None:
        import tempfile
        breaker = dip.DipBreaker()
        for _ in range(dip.DIP_FAILURE_LIMIT):
            breaker.failed(TimeoutError("timed out"))
        opener = mock.Mock()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(dip.urllib.request, "urlopen", opener), \
                mock.patch("sys.stderr"), self.assertRaises(dip.DipUnavailable):
            build.fetch_report(
                protocol={"id": "1", "dokumentnummer": "19/237",
                          "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/19/19237.xml"}},
                output_dir=build.Path(tmp), api_key="k", sleep=0, person_limit=0, vote_scan_pages=0,
                roll_call_list_id=None, summary_mode="off", summary_provider="anthropic", anthropic_api_key=None,
                gemini_api_key=None, summary_model=None, existing_report=None, dip_breaker=breaker,
            )
        opener.assert_not_called()

    # Value: protects=the run's summary says DIP stopped and that the remaining sittings were
    # not asked, so the operator waits instead of re-running at once; seam=acquisition_summary_lines.
    def test_the_summary_names_the_stop(self) -> None:
        protocols = [{"dokumentnummer": "19/237", "dossier_failure_reasons": ["source_unavailable"]}]
        lines, failing = build.acquisition_summary_lines(protocols, dip_stopped="timed out")
        self.assertTrue(failing)
        self.assertTrue(any("DIP stopped answering" in line and "timed out" in line for line in lines), lines)
        self.assertIn("once DIP answers;", lines[-1])
        self.assertFalse(any("DIP stopped" in line for line in build.acquisition_summary_lines(protocols)[0]))

    # Value: protects=the summary blames dserver only where a sitting was lost to an outage; fails_when=the line stands beside a refused or excluded sitting alone, and the update job reads a finished build as a stopped one;
    #   why_new=the condition had no test; seam=acquisition_summary_lines
    def test_the_summary_names_a_slow_dserver_only_beside_an_outage(self) -> None:
        for reason, named in (("source_unavailable", True), ("source_refused", False), ("excluded", False)):
            with self.subTest(reason):
                lines, _ = build.acquisition_summary_lines(
                    [{"dokumentnummer": "19/237", "dossier_failure_reasons": [reason]}], xml_stopped="x.xml took 11.0 s")
                self.assertEqual(any("dserver answered too slowly: x.xml took 11.0 s" in line for line in lines), named, lines)

    def test_without_a_breaker_nothing_stops(self) -> None:
        client = dip.ApiClient(api_key="k", retries=0)
        opener = mock.Mock(side_effect=TimeoutError("timed out"))
        for _ in range(dip.DIP_FAILURE_LIMIT + 2):
            self.get(client, opener)
        self.assertEqual(opener.call_count, dip.DIP_FAILURE_LIMIT + 2)


class _Response:
    status = 200

    def __init__(self, body: str) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body.encode("utf-8")


if __name__ == "__main__":
    unittest.main()
