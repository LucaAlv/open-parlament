from __future__ import annotations

import contextlib
import gzip
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _support
import visit_totals

FIREFOX = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.6; rv:133.0) Gecko/20100101 Firefox/133.0"
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def line(uri: str, *, at: str = "2026-12-18T13:00:00.000+0100", status: int = 200, agent: str = FIREFOX, method: str = "GET") -> str:
    """One request as Uberspace's access log holds it: the fields, and the empty browser name of a
    request without one, are those of lines read on the server on 2026-12-20. The sample in its
    manual (https://u8manual.uberspace.de/web_logs/, 2026-11-10) has the name in the headers instead."""
    return json.dumps({
        "level": "info", "ts": at, "logger": "http.log.access.log198", "msg": "handled request",
        "request": {"client_ip": "203.0.0.0", "proto": "HTTP/2.0", "method": method, "host": "open-parlament.de", "uri": uri},
        "bytes_read": 0, "user_id": "", "duration": 0.01, "size": 1234, "status": status, "user_agent": agent, "asteroid": "op",
    }) + "\n"


class VisitTotalsTests(unittest.TestCase):
    def setUp(self) -> None:
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        self.logs, self.totals = work / "logs", work / "totals"
        self.logs.mkdir()

    def write(self, *lines: str, name: str = "access.log") -> None:
        (self.logs / name).write_text("".join(lines), encoding="utf-8")

    def run_job(self, expected: int = 0) -> str:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = visit_totals.main(["--logs", str(self.logs), "--totals", str(self.totals)])
        self.assertEqual(code, expected, output.getvalue())
        return output.getvalue()

    def day(self, date: str = "2026-12-18") -> dict:
        return json.loads((self.totals / f"{date}.json").read_text(encoding="utf-8"))

    # Value: protects=the daily views per page; fails_when=one page counts under two names, or a script, a redirect or a failed request counts as a view; why_new=the raw log is gone after seven days, so a wrong total stays wrong; seam=main over a folder of made-up log files; no_claim=that the host's real log looks like these lines
    def test_views_are_counted_per_page(self) -> None:
        self.write(
            line("/"), line("/index.html?utm=x"), line("/votes/"), line("/votes/index.html", status=304), line("/analysen/politikfelder.html"),
            line("/protocols/plenarprotokoll-21-90.html"), line("/protocols/plenarprotokoll%2D21-90.html"),
            line("/assets/site.abc.css"), line("/votes", status=301), line("/puls.html", method="HEAD"), line("/puls.html", status=500),
        )
        self.run_job()
        self.assertEqual(self.day()["views"], {"analysen/politikfelder.html": 1, "index.html": 2, "protocols/plenarprotokoll-21-90.html": 2, "votes/index.html": 2})

    # Value: protects=reader numbers free of the bots that say so; fails_when=a search engine, a script or a request without a browser name raises a page's views; why_new=most traffic on a small site is bots; seam=main over made-up logs; no_claim=that every bot is recognised, since many pose as a browser
    def test_recognisable_bots_are_counted_apart(self) -> None:
        self.write(
            line("/puls.html"), line("/puls.html", agent=GOOGLEBOT), line("/puls.html", agent="curl/8.7.1"),
            line("/puls.html", agent="python-requests/2.32"), line("/puls.html", agent=""),
            line("/votes/alt.html", status=404), line("/votes/alt.html", status=404, agent=GOOGLEBOT),
        )
        self.run_job()
        day = self.day()
        self.assertEqual((day["views"], day["views_by_bots"]), ({"puls.html": 1}, 4))
        self.assertEqual((day["not_found"], day["not_found_by_bots"]), ({"votes/alt.html": 1}, {"votes/alt.html": 1}))

    # Value: protects=the promise of datenschutz.html that the totals hold no visitor data; fails_when=an address, a query, a referrer, a browser name or free text typed into the address bar reaches a totals file; why_new=the totals are kept for good; seam=main over made-up logs, the files read as text; no_claim=that a name someone puts into an address shaped like a page of the site is recognised
    def test_the_totals_hold_no_visitor_data(self) -> None:
        self.write(
            line("/puls.html?mail=erika@example.org"),
            line("/votes/gibt-es-nicht.html?token=geheim", status=404),
            *(line(uri, status=404) for uri in (
                "/votes/198.51.100.7.html", "/votes/198-51-100-7.html", "/erika@example.org", "/votes/erika%40example.org", "/wp-login.php", "/2001:db8::1",
                "/votes/../../etc/passwd", "/votes/" + "a" * 300, "/votes/%0a%00", "/bills/Erika Mustermann")),
        )
        self.run_job()
        day = self.day()
        self.assertEqual((day["not_found"], day["not_found_elsewhere"]), ({"votes/gibt-es-nicht.html": 1}, 10))
        text = (self.totals / "2026-12-18.json").read_text(encoding="utf-8")
        for private in ("203.0", "198.51", "198-51", "example.org", "geheim", "Mozilla", "erika", "Erika"):
            self.assertNotIn(private, text)

    # Value: protects=a totals file stays small whatever a scanner asks for; fails_when=each made-up address gets a line of its own for good; why_new=anyone can send requests; seam=main over made-up logs; no_claim=none
    def test_a_flood_of_made_up_addresses_is_summed_up(self) -> None:
        self.write(line("/votes/echt.html", status=404) * 3, *(line(f"/votes/{number}.html", status=404) for number in range(500)))
        self.run_job()
        day = self.day()
        self.assertEqual(day["not_found"]["votes/echt.html"], 3)
        self.assertEqual(len(day["not_found"]), 200)
        self.assertEqual(sum(day["not_found"].values()) + day["not_found_elsewhere"], 503)

    # Value: protects=each request counts once over all the files the log is cut into; fails_when=a second run adds to the first, a rotated file is left out, or a file that is there plain and packed counts twice; why_new=the job reads the same seven days every time; seam=main run twice over made-up logs, one under the name the server gave a rotated file (read 2026-12-22); no_claim=that the host keeps this name
    def test_rotated_logs_count_once_however_often_the_job_runs(self) -> None:
        older = line("/puls.html", at="2026-12-18T09:00:00.000+0100") + line("/puls.html", at="2026-12-18T10:00:00.000+0100")
        self.write(line("/puls.html", at="2026-12-18T21:00:00.000+0100"))
        self.write(older, name="access.log.1")
        (self.logs / "access.log.1.gz").write_bytes(gzip.compress(older.encode()))
        (self.logs / "access.log.2.gz").write_bytes(gzip.compress(line("/votes/", at="2026-12-18T03:00:00.000+0100").encode()))
        self.write(line("/votes/", at="2026-12-18T02:00:00.000+0100"), name="access-2026-12-18T00-00-00.000-time.log")
        (self.logs / "error.log").write_text("no access log\n")
        for _ in range(2):
            self.run_job()
            self.assertEqual(self.day()["views"], {"puls.html": 3, "votes/index.html": 2})

    # Value: protects=a day's total once its log is gone; fails_when=the half day left in the oldest file replaces the whole day; why_new=the host deletes logs older than seven days; seam=main before and after a log file disappears; no_claim=requests of a day the job never saw
    def test_a_day_whose_log_is_partly_gone_keeps_its_total(self) -> None:
        self.write(line("/puls.html", at="2026-12-18T09:00:00.000+0100"), name="access.log.1")
        self.write(line("/puls.html", at="2026-12-18T21:00:00.000+0100"), line("/puls.html", at="2026-12-19T09:00:00.000+0100"))
        self.run_job()
        (self.logs / "access.log.1").unlink()
        self.write(line("/puls.html", at="2026-12-18T21:00:00.000+0100"), *[line("/puls.html", at="2026-12-19T09:00:00.000+0100")] * 2)
        self.run_job()
        self.assertEqual(self.day()["views"], {"puls.html": 2})
        self.assertEqual(self.day("2026-12-19")["views"], {"puls.html": 2})

    # Value: protects=a day is a German calendar day; fails_when=a visit after midnight falls on the day before; why_new=the log names the offset of its times, which need not be the German one; seam=main over made-up logs; no_claim=none
    def test_a_day_starts_at_german_midnight(self) -> None:
        self.write(line("/puls.html", at="2026-12-18T23:30:00.000+0000"), line("/puls.html", at="2026-07-19T00:30:00.000+0200"))
        self.run_job()
        self.assertEqual(sorted(path.name for path in self.totals.iterdir()), ["2026-07-19.json", "2026-12-19.json"])

    # Value: protects=the log of the chosen host can be read at all; fails_when=the job expects the form of the host's manual, which has the browser's name in the headers, or takes the time for a number; why_new=every line was refused, and the log is gone after seven days, and line() above is our own copy of the form; seam=main over a line copied from the server on 2026-12-20, with another shortened address, account and page; no_claim=that the host keeps this form
    def test_a_line_of_the_real_server_is_read(self) -> None:
        real = ('{"level":"info","ts":"2026-12-20T16:34:04.726+0100","logger":"http.log.access.log198","msg":"handled request","request":{"client_ip":"192.0.0.0",'
                '"proto":"HTTP/2.0","method":"GET","host":"isabell.uber.space","uri":"/puls.html"},"bytes_read":0,"user_id":"","duration":0.009841078,"size":66187,'
                '"status":200,"user_agent":"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15","asteroid":"isabell"}\n')
        self.write(real, real.replace("2026-12-20T16:34:04.726+0100", "2026-12-19T23:30:00.000Z"))
        self.run_job()
        self.assertEqual(self.day("2026-12-20")["views"], {"puls.html": 2})

    # Value: protects=a changed log format is noticed instead of read as a day without visitors; fails_when=lines the job cannot read are dropped without a word, or one broken line loses the day; why_new=the format is another company's; seam=main's exit code, output and files; no_claim=none
    def test_lines_it_cannot_read_are_reported(self) -> None:
        self.write(line("/puls.html"), '{"ts": 1', "\n", '203.0.0.0 - - "GET /"\n', "null\n", '{"ts": "x", "request": {}}\n',
                   line("/puls.html").replace('"uri": "/puls.html"', '"uri": null'), line("/puls.html").replace(": 200", ': "200"'),
                   line("/puls.html").replace('"user_agent"', '"agent"'), line("/puls.html").replace(json.dumps(FIREFOX), "null"))
        output = self.run_job(expected=1)
        self.assertIn("8 lines of access.log", output)
        self.assertNotIn("203.0", output)
        self.assertEqual(self.day()["views"], {"puls.html": 1})

    # Value: protects=a server that logs no browser names is noticed instead of every reader counting as a bot; fails_when=the host leaves that field empty in its log; why_new=the totals would show no reader for good; seam=main's exit code and output; no_claim=none
    def test_a_log_without_browser_names_is_reported(self) -> None:
        self.write(line("/puls.html", agent=""), line("/votes/", agent=""))
        self.assertIn("no request names its browser", self.run_job(expected=1))
        self.assertEqual(list(self.totals.iterdir()), [])

    # Value: protects=a job set up wrong says so; fails_when=a wrong folder or a log that is switched off ends like a day without visitors; why_new=the access log is off until it is switched on; seam=main's exit code and output; no_claim=none
    def test_a_missing_log_or_a_broken_totals_file_is_reported(self) -> None:
        self.assertIn("no access log", self.run_job(expected=1))
        self.totals.mkdir(exist_ok=True)
        (self.totals / "2026-12-18.json").write_text("{")
        (self.logs / "access.log.2.gz").write_bytes(b"not packed")
        self.write(line("/puls.html"), line("/puls.html", at="2026-12-19T09:00:00.000+0100"))
        output = self.run_job(expected=1)
        self.assertIn("2026-12-18.json", output)
        self.assertIn("access.log.2.gz", output)
        self.assertEqual((self.totals / "2026-12-18.json").read_text(), "{")
        self.assertEqual(self.day("2026-12-19")["views"], {"puls.html": 1})

    # Value: protects=one damaged log file costs only its own lines; fails_when=the job stops at it and stores nothing until the host deletes it; why_new=review of 2026-12-19, zlib.error is no OSError; seam=main over a packed log with one wrong byte; no_claim=none
    def test_a_damaged_packed_log_does_not_stop_the_job(self) -> None:
        packed = bytearray(gzip.compress("".join(line(f"/votes/{n}.html", at="2026-12-17T09:00:00.000+0100") for n in range(200)).encode()))
        packed[12] ^= 0xFF
        (self.logs / "access.log.2.gz").write_bytes(packed)
        self.write(line("/puls.html"))
        self.assertIn("access.log.2.gz", self.run_job(expected=1))
        self.assertEqual(self.day()["views"], {"puls.html": 1})

    # Value: protects=the one file that is copied to the server works there by itself; fails_when=it imports another script of this repository; why_new=no other script runs away from its folder; seam=the script as a process from an empty folder; no_claim=the Python version of the server
    def test_the_script_runs_without_the_rest_of_the_repository(self) -> None:
        self.write(line("/puls.html"))
        alone = self.logs.parent / "alone"
        alone.mkdir()
        shutil.copy(_support.SCRIPTS / "visit_totals.py", alone)
        result = subprocess.run([sys.executable, "-I", str(alone / "visit_totals.py"), "--logs", str(self.logs), "--totals", str(self.totals)],
                                capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(self.day()["views"], {"puls.html": 1})


if __name__ == "__main__":
    unittest.main()
