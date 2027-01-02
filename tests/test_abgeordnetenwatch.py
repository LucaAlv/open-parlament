from __future__ import annotations

import http.client
import json
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import abgeordnetenwatch as aw


class AbgeordnetenwatchPartyTests(unittest.TestCase):
    def test_party_tokens_handle_common_variants(self) -> None:
        self.assertEqual(aw._party_tokens("CDU/CSU"), {"cdu", "csu"})
        self.assertEqual(aw._party_tokens("B\u00fcndnis 90/Die Gr\u00fcnen"), {"gruene"})
        self.assertEqual(aw._party_tokens("B\u00fcndnis 90/Die Gr\u00fc\u00adnen"), {"gruene"})
        self.assertEqual(aw._party_tokens("DIE LINKE"), {"linke"})

    def test_party_matches_common_variants(self) -> None:
        self.assertTrue(aw._party_matches("CDU/CSU", "CSU"))
        self.assertTrue(aw._party_matches("B90/Gr\u00fcne", "B\u00fcndnis 90/Die Gr\u00fcnen"))
        self.assertTrue(aw._party_matches("Die Linke", "DIE LINKE"))
        self.assertFalse(aw._party_matches("SPD", "FDP"))


class AbgeordnetenwatchCacheTests(unittest.TestCase):
    def test_cache_round_trip_resolves_ext_id_without_network(self) -> None:
        profile = {
            "id": 77,
            "label": "Ada Lovelace",
            "url": "https://www.abgeordnetenwatch.de/profile/ada-lovelace",
            "party": "SPD",
            "match": "ext_id",
        }

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "aw-cache.json"
            resolver = aw.AbgeordnetenwatchResolver(cache_path=cache_path, sleep_seconds=0)
            resolver._by_ext_id["11001"] = profile
            resolver._dirty = True
            resolver.save()

            reloaded = aw.AbgeordnetenwatchResolver(cache_path=cache_path, sleep_seconds=0)
            self.assertEqual(reloaded.resolve(ext_id="11001"), profile)
            self.assertEqual(reloaded.stats["api_calls"], 0)
            self.assertEqual(reloaded.stats["ext_id"], 1)

    # Value (A3 item 1.5 review, item 14): protects=write_text_atomic gives the file
    # the mode write_text would (0666 minus the umask), so a private umask keeps the
    # cache private; fails_when=a fixed mode is set again; seam=umask round trip;
    # no_claim=Windows modes.
    def test_write_text_atomic_follows_the_umask(self) -> None:
        for umask, mode in ((0o077, 0o600), (0o022, 0o644)):
            with self.subTest(umask=oct(umask)), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "out.json"
                old = os.umask(umask)
                try:
                    aw.write_text_atomic(path, "x")
                finally:
                    os.umask(old)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)


def _politician(politician_id: int, label: str) -> dict:
    return {"id": politician_id, "label": label, "abgeordnetenwatch_url": f"https://aw.example/{politician_id}"}


class _Reply:
    """A urlopen result whose body is ``payload`` as JSON."""

    def __init__(self, payload: object) -> None:
        self.body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "_Reply":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


class LookupExtIdTests(unittest.TestCase):
    # Value (A3 item 1.5): protects=the measured ext_id match share counts an API
    # error as no answer, never as "no match", and a build caches no false
    # negative; fails_when=a non-ok reply or a stopped resolver reads as a miss, or
    # refresh serves the cache; seam=lookup_ext_id over _request; no_claim=the
    # live API's reply shapes.
    def resolver(self) -> aw.AbgeordnetenwatchResolver:
        return aw.AbgeordnetenwatchResolver(sleep_seconds=0)

    def test_each_state(self) -> None:
        resolver = self.resolver()
        with mock.patch.object(resolver, "_get", return_value=[_politician(7, "Ada Lovelace")]):
            hit = resolver.lookup_ext_id("11001")
        self.assertEqual((hit.state, hit.profile["id"], hit.profile["match"], hit.candidates), ("hit", 7, "ext_id", 1))
        self.assertEqual(hit.cached_state, "not_cached")
        with mock.patch.object(resolver, "_get", return_value=[]):
            miss = resolver.lookup_ext_id("11002")
        self.assertEqual((miss.state, miss.profile, miss.candidates), ("miss", None, 0))
        with mock.patch.object(resolver, "_get", return_value=None):
            failed = resolver.lookup_ext_id("11003")
        self.assertEqual((failed.state, failed.profile), ("failed", None))
        self.assertNotIn("11003", resolver._by_ext_id)
        with mock.patch.object(resolver, "_get") as get:
            self.assertEqual(resolver.lookup_ext_id("11004", network=False).state, "not_cached")
            self.assertEqual(resolver.lookup_ext_id("11001", network=False).state, "hit")
            self.assertEqual(resolver.lookup_ext_id("11002").state, "miss")
        get.assert_not_called()
        with self.assertRaises(ValueError):
            resolver.lookup_ext_id(" ")

    def test_several_politicians_take_the_first_and_report_the_count(self) -> None:
        resolver = self.resolver()
        reply = [_politician(7, "Ada Lovelace"), _politician(8, "Ada Byron")]
        with mock.patch.object(resolver, "_get", return_value=reply):
            found = resolver.lookup_ext_id("11001")
        self.assertEqual((found.state, found.profile["id"], found.candidates), ("hit", 7, 2))

    def test_refresh_asks_again_and_reports_the_cached_answer(self) -> None:
        resolver = self.resolver()
        resolver._by_ext_id.update({"11001": {"id": 7, "match": "ext_id"}, "11002": None})
        with mock.patch.object(resolver, "_get", return_value=[_politician(9, "Grace Hopper")]) as get:
            changed = resolver.lookup_ext_id("11001", refresh=True)
            filled = resolver.lookup_ext_id("11002", refresh=True)
        self.assertEqual(get.call_count, 2)
        self.assertEqual((changed.state, changed.profile["id"], changed.cached_state, changed.cached_profile["id"]),
                         ("hit", 9, "hit", 7))
        self.assertEqual((filled.state, filled.cached_state, filled.cached_profile), ("hit", "miss", None))
        self.assertEqual(resolver._by_ext_id["11002"]["id"], 9)
        # A failed refresh keeps the cached answer.
        with mock.patch.object(resolver, "_get", return_value=None):
            failed = resolver.lookup_ext_id("11001", refresh=True)
        self.assertEqual((failed.state, failed.cached_profile["id"]), ("failed", 9))
        self.assertEqual(resolver._by_ext_id["11001"]["id"], 9)
        with mock.patch.object(resolver, "_get") as get:
            self.assertEqual(resolver.lookup_ext_id("11001", network=False, refresh=True).state, "hit")
        get.assert_not_called()

    def test_network_false_sends_nothing(self) -> None:
        resolver = self.resolver()
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertEqual(resolver.lookup_ext_id("11001", network=False).state, "not_cached")
        urlopen.assert_not_called()
        self.assertEqual(resolver.stats["api_calls"], 0)

    def test_the_failure_cut_off_gives_failed_not_miss(self) -> None:
        resolver = self.resolver()
        error = aw.urllib.error.URLError("down")
        with mock.patch("urllib.request.urlopen", side_effect=error) as urlopen:
            states = [resolver.lookup_ext_id(str(11000 + n)).state for n in range(aw.MAX_CONSECUTIVE_FAILURES + 2)]
        self.assertEqual(set(states), {"failed"})
        self.assertEqual(urlopen.call_count, aw.MAX_CONSECUTIVE_FAILURES)
        self.assertEqual(resolver._by_ext_id, {})

    def test_a_non_ok_reply_is_a_failure_and_caches_nothing(self) -> None:
        for payload in ({"meta": {"status": "error"}, "data": []}, {"meta": None}, ["not", "an", "object"]):
            with self.subTest(payload=payload):
                resolver = self.resolver()
                with mock.patch("urllib.request.urlopen", return_value=_Reply(payload)):
                    self.assertEqual(resolver.lookup_ext_id("11001").state, "failed")
                    # resolve: no cached negative, and the name search's own
                    # error reply caches nothing either.
                    self.assertIsNone(resolver.resolve(ext_id="11002", first_name="Ada", last_name="Lovelace"))
                self.assertEqual(resolver._by_ext_id, {})
                self.assertEqual(resolver._by_name, {})
                self.assertEqual(resolver.stats["errors"], 3)

    def test_error_replies_count_toward_the_cut_off(self) -> None:
        resolver = self.resolver()
        reply = {"meta": {"status": "error"}, "data": []}
        with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: _Reply(reply)) as urlopen:
            states = [resolver.lookup_ext_id(str(11000 + n)).state for n in range(aw.MAX_CONSECUTIVE_FAILURES + 2)]
        self.assertEqual(set(states), {"failed"})
        self.assertEqual(urlopen.call_count, aw.MAX_CONSECUTIVE_FAILURES)
        self.assertTrue(resolver.last_error.startswith("not asked"))
        resolver = self.resolver()
        with mock.patch("urllib.request.urlopen", return_value=_Reply(reply)):
            resolver.lookup_ext_id("11001")
        self.assertEqual(resolver.last_error, "reply status 'error'")
        # An answer in between resets the count.
        resolver = self.resolver()
        replies = [_Reply(reply)] * (aw.MAX_CONSECUTIVE_FAILURES - 1) + [_Reply({"meta": {"status": "ok"}, "data": []})] + [_Reply(reply)] * 2
        with mock.patch("urllib.request.urlopen", side_effect=replies) as urlopen:
            for n in range(len(replies)):
                resolver.lookup_ext_id(str(12000 + n))
        self.assertEqual(urlopen.call_count, len(replies))

    # Value: protects=an HTTP 429 or 500 or a non-JSON body is no answer: never cached as a miss, and only the body failure counts toward the cut-off; fails_when=a 429 loses its 60 s wait, a 500 trips the cut-off, or a bad body reads as a miss; why_new=_request's HTTP and JSON branches had no test; seam=none; no_claim=the live API's rate limits. Generated by gstack /ship coverage pass
    def test_http_errors_and_bad_bodies_are_failures_that_cache_nothing(self) -> None:
        ok = _Reply({"meta": {"status": "ok"}, "data": [_politician(7, "Ada Lovelace")]})

        def http(code: int) -> aw.urllib.error.HTTPError:
            return aw.urllib.error.HTTPError("https://aw.example", code, "x", {}, None)

        bad_body = _Reply({})
        bad_body.body = b"<html>"
        cases = [
            ("429 then success", [http(429), ok], "hit", None, 0, [aw.HTTP_429_WAIT_SECONDS], 2),
            # Each retry waits the same 60 s, and the last 429 is the recorded reason.
            ("429 every retry", [http(429)] * (aw.MAX_RETRIES + 1), "failed", "HTTP 429", 0,
             [60.0] * aw.MAX_RETRIES, aw.MAX_RETRIES + 1),
            ("HTTP 500", [http(500)], "failed", "HTTP 500", 0, [], 1),
            ("invalid JSON", [bad_body], "failed", None, 1, [], 1),
        ]
        for name, replies, state, error, counted, sleeps, calls in cases:
            with self.subTest(name):
                resolver = self.resolver()
                with mock.patch("urllib.request.urlopen", side_effect=replies) as urlopen, \
                        mock.patch.object(aw.time, "sleep") as sleep:
                    found = resolver.lookup_ext_id("11001")
                self.assertEqual(found.state, state)
                self.assertEqual(urlopen.call_count, calls)
                self.assertEqual([c.args[0] for c in sleep.call_args_list], sleeps)
                self.assertEqual(resolver._consecutive_failures, counted)
                if state == "hit":
                    self.assertEqual(found.profile["id"], 7)
                    self.assertEqual(resolver.stats["errors"], 0)
                    continue
                self.assertEqual(resolver._by_ext_id, {})
                self.assertEqual(resolver.stats["errors"], 1)
                if error:
                    self.assertEqual(resolver.last_error, error)
                else:
                    self.assertTrue(resolver.last_error.startswith("JSONDecodeError"), resolver.last_error)

    # Value (A3 item 1.5 review, item 6): protects=a dropped connection or read
    # timeout is one counted failure with no answer, never a traceback that aborts
    # a build or a measurement run; fails_when=_request lets OSError or an
    # http.client error escape, or does not count it toward the cut-off;
    # seam=urlopen stub; no_claim=which errors the live API produces.
    def test_a_dropped_connection_or_timeout_is_a_counted_failure(self) -> None:
        cases = [
            TimeoutError("timed out"),
            ConnectionResetError(54, "Connection reset by peer"),
            http.client.RemoteDisconnected("Remote end closed connection without response"),
            http.client.IncompleteRead(b"{", 100),
        ]
        for error in cases:
            with self.subTest(type(error).__name__):
                resolver = self.resolver()
                with mock.patch("urllib.request.urlopen", side_effect=error):
                    found = resolver.lookup_ext_id("11001")
                    self.assertIsNone(resolver.resolve(ext_id="11002", first_name="Ada", last_name="Lovelace"))
                self.assertEqual(found.state, "failed")
                self.assertEqual(resolver._by_ext_id, {})
                self.assertEqual(resolver._by_name, {})
                self.assertEqual(resolver._consecutive_failures, 3)
                self.assertTrue(resolver.last_error.startswith(type(error).__name__), resolver.last_error)
        # A failure raised by read() inside the reply counts the same way.
        resolver = self.resolver()
        broken = _Reply({})
        broken.read = mock.Mock(side_effect=http.client.IncompleteRead(b"", 10))
        with mock.patch("urllib.request.urlopen", return_value=broken):
            self.assertEqual(resolver.lookup_ext_id("11001").state, "failed")
        self.assertEqual(resolver._consecutive_failures, 1)
        # Repeated, they stop the resolver asking.
        resolver = self.resolver()
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")) as urlopen:
            for n in range(aw.MAX_CONSECUTIVE_FAILURES + 2):
                resolver.lookup_ext_id(str(11000 + n))
        self.assertEqual(urlopen.call_count, aw.MAX_CONSECUTIVE_FAILURES)

    # Value (A3 item 1.5 review, item 4): protects=a disabled resolver sends no
    # request, whichever public method is called; fails_when=lookup_ext_id asks
    # the API although enabled is False; seam=urlopen stub; no_claim=none.
    def test_a_disabled_resolver_never_asks(self) -> None:
        resolver = aw.AbgeordnetenwatchResolver(sleep_seconds=0, enabled=False)
        resolver._by_ext_id["11001"] = {"id": 7, "match": "ext_id"}
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertEqual(resolver.lookup_ext_id("11002").state, "not_cached")
            self.assertEqual(resolver.lookup_ext_id("11002", refresh=True).state, "not_cached")
            self.assertEqual(resolver.lookup_ext_id("11001", refresh=True).profile["id"], 7)
        urlopen.assert_not_called()
        self.assertEqual(resolver.stats["api_calls"], 0)
        self.assertNotIn("11002", resolver._by_ext_id)

    # Value (A3 item 1.5 review, item 11): protects=two processes saving one cache
    # never collide on a shared temporary name, and a failed save leaves no
    # temporary file; fails_when=save writes a fixed <cache>.tmp or leaks its
    # temporary file; seam=a directory squatting on the old fixed name;
    # no_claim=locking between writers (the last save wins).
    def test_save_writes_through_a_unique_temporary_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aw-cache.json"
            (Path(tmp) / "aw-cache.json.tmp").mkdir()  # another writer's fixed-name temporary file
            resolver = aw.AbgeordnetenwatchResolver(path, sleep_seconds=0)
            resolver._by_ext_id["11001"] = {"id": 7, "match": "ext_id"}
            resolver._dirty = True
            resolver.save()
            self.assertEqual(aw.AbgeordnetenwatchResolver(path)._by_ext_id, {"11001": {"id": 7, "match": "ext_id"}})
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["aw-cache.json", "aw-cache.json.tmp"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            resolver._by_ext_id["11002"] = None
            resolver._dirty = True
            with mock.patch.object(Path, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
                resolver.save()
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["aw-cache.json", "aw-cache.json.tmp"])

    def test_a_save_cut_short_keeps_the_previous_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aw-cache.json"
            resolver = aw.AbgeordnetenwatchResolver(path, sleep_seconds=0)
            resolver._by_ext_id["11001"] = {"id": 7, "match": "ext_id"}
            resolver._dirty = True
            resolver.save()
            resolver._by_ext_id["11002"] = None
            resolver._dirty = True
            with mock.patch.object(Path, "replace", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                resolver.save()
            self.assertEqual(aw.AbgeordnetenwatchResolver(path)._by_ext_id, {"11001": {"id": 7, "match": "ext_id"}})

    def test_an_ok_reply_without_politicians_is_a_cached_miss(self) -> None:
        resolver = self.resolver()
        with mock.patch("urllib.request.urlopen", return_value=_Reply({"meta": {"status": "ok"}, "data": []})):
            self.assertEqual(resolver.lookup_ext_id("11001").state, "miss")
        self.assertEqual(resolver._by_ext_id, {"11001": None})
        self.assertEqual(resolver.stats["errors"], 0)

    def test_resolve_uses_the_lookup_and_falls_back_to_the_name(self) -> None:
        resolver = self.resolver()
        replies = {"ext_id_bundestagsverwaltung": [], "last_name": [_politician(5, "Ada Lovelace")]}

        def get(params: dict) -> list:
            return replies["last_name" if "last_name" in params else "ext_id_bundestagsverwaltung"]

        with mock.patch.object(resolver, "_get", side_effect=get):
            profile = resolver.resolve(ext_id="11001", first_name="Ada", last_name="Lovelace", fraktion="SPD")
        self.assertEqual((profile["id"], profile["match"]), (5, "name"))
        self.assertEqual(resolver._by_ext_id, {"11001": None})
        resolver._by_ext_id["11003"] = {"id": 6, "match": "ext_id"}
        with mock.patch.object(resolver, "_get") as request:
            self.assertEqual(resolver.resolve(ext_id="11003")["id"], 6)
        request.assert_not_called()


class AbgeordnetenwatchCacheTests(unittest.TestCase):
    # Value: protects=a cache filled before schema 28, whose profiles carry a birth year, a profession and mandate lookups, still
    #   resolves without a request, and a fresh profile holds the link and what it was matched by, nothing about the person;
    #   fails_when=an upgrade asks the API again for every Redner, or the site stores abgeordnetenwatch.de's biographies again;
    #   why_new=the fields come from the MdB-Stammdaten; seam=AbgeordnetenwatchResolver
    def test_an_old_cache_still_loads_and_a_new_profile_is_the_link_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "aw-cache.json"
            old = {"id": 4711, "url": "https://www.abgeordnetenwatch.de/profile/ada", "match": "ext_id", "year_of_birth": 1958, "profession": "Ärztin"}
            cache_path.write_text(json.dumps({"version": 2, "bio_version": 2, "by_ext_id": {"11001": old}, "by_name": {},
                                              "by_bio": {"4711": {"wahlkreis": "174 - Fulda", "bundesland": "Hessen"}}}), encoding="utf-8")
            resolver = aw.AbgeordnetenwatchResolver(cache_path=cache_path, sleep_seconds=0)
            politician = {"id": 12, "label": "Bo Beispiel", "abgeordnetenwatch_url": "https://www.abgeordnetenwatch.de/profile/bo", "party": {"label": "SPD"},
                          "year_of_birth": 1970, "sex": "m", "occupation": "Lehrer", "residence": "Fulda"}
            with mock.patch.object(resolver, "_request", return_value=[politician]) as request:
                self.assertEqual(resolver.resolve(ext_id="11001")["url"], old["url"])
                request.assert_not_called()
                fresh = resolver.resolve(ext_id="11002")
            self.assertEqual(fresh, {"id": 12, "label": "Bo Beispiel", "url": "https://www.abgeordnetenwatch.de/profile/bo", "party": "SPD", "match": "ext_id"})
            resolver.save()
            self.assertEqual(set(json.loads(cache_path.read_text(encoding="utf-8"))), {"version", "by_ext_id", "by_name"})


if __name__ == "__main__":
    unittest.main()

