"""Backfill pacing for dserver XML (decision 9, docs/plans/a3-rule5-wp18-19-round2.md):
2 s spacing, about 50 XML per window, a 60-minute pause, a stop on the first answer over 10 s."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401
import build_site as build
import validate_dip_protocol as dip


class FakeClock:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def pacer(clock, **kwargs):
    return dip.XmlPacer(clock=clock.clock, sleep=clock.sleep, **kwargs)


class XmlPacerTests(unittest.TestCase):
    def fetch(self, p, clock, took=0.5, url='https://dserver.bundestag.de/btp/18/18001.xml'):
        def fake(_url):
            clock.now += took
            return '<xml/>'
        with mock.patch.object(dip, 'fetch_text', side_effect=fake):
            return p.fetch(url)

    def test_defaults_are_the_decided_pacing(self):
        p = dip.XmlPacer()
        self.assertEqual((p.spacing, p.window_size, p.window_pause, p.slow_stop), (2.0, 50, 3600.0, 10.0))

    def test_requests_are_spaced_two_seconds_apart(self):
        clock = FakeClock()
        p = pacer(clock)
        self.assertEqual(self.fetch(p, clock), '<xml/>')
        self.assertEqual(clock.sleeps, [])
        clock.now += 0.5
        self.fetch(p, clock)
        self.assertEqual(clock.sleeps, [1.5])
        clock.now += 5
        self.fetch(p, clock)
        self.assertEqual(clock.sleeps, [1.5])

    def test_a_full_window_pauses_an_hour_before_the_next_request(self):
        clock = FakeClock()
        p = pacer(clock, window_size=3)
        for _ in range(3):
            self.fetch(p, clock)
        self.assertNotIn(3600.0, clock.sleeps)
        with mock.patch('sys.stderr'):
            self.fetch(p, clock)
        self.assertEqual(clock.sleeps[-1], 3600.0)
        self.assertEqual(p.in_window, 1)

    # Value: protects=a complete XML that came slowly is kept, and nothing more is asked of dserver; fails_when=the slow answer is thrown away, or the next request still goes out; why_new=the pacer raised from finally and discarded the body; seam=XmlPacer.fetch
    def test_a_slow_answer_is_delivered_and_stops_the_next_request(self) -> None:
        clock = FakeClock()
        p = pacer(clock)
        self.fetch(p, clock, took=9.9)
        self.assertEqual(self.fetch(p, clock, took=10.5), '<xml/>')
        with mock.patch.object(dip, 'fetch_text', side_effect=AssertionError('asked again')), \
                self.assertRaisesRegex(dip.SourceSlowError, '18001.xml took 10.5 s'):
            p.fetch('https://dserver.bundestag.de/btp/18/18002.xml')

    # Value: protects=a run whose last answer was slow is not taken for a stopped one; fails_when=the pacer says it stopped requests when it turned none away, so the update job drops what the run fetched; why_new=review of claude/failed-update-guards (2027-01-01), point (a); seam=XmlPacer.stopped
    def test_a_slow_last_answer_stopped_nothing(self) -> None:
        clock = FakeClock()
        p = pacer(clock)
        self.fetch(p, clock, took=10.5)
        self.assertEqual(p.stopped, "")
        with self.assertRaises(dip.SourceSlowError):
            p.fetch('https://dserver.bundestag.de/btp/18/18002.xml')
        self.assertIn("18001.xml took 10.5 s", p.stopped)

    # Value: protects=a request that failed slowly reports its own cause, and still stops the next one; fails_when=SourceSlowError replaces the DipError, or the timeout does not count as slow; why_new=raising from finally hid the error in flight; seam=XmlPacer.fetch
    def test_a_slow_failure_keeps_its_own_error_and_stops_the_next_request(self) -> None:
        clock = FakeClock()
        p = pacer(clock)

        def timeout(_url):
            clock.now += 60
            raise dip.DipError('timed out')
        with mock.patch.object(dip, 'fetch_text', side_effect=timeout) as asked:
            with self.assertRaisesRegex(dip.DipError, 'timed out'):
                p.fetch('https://dserver.bundestag.de/btp/18/18001.xml')
            with self.assertRaisesRegex(dip.SourceSlowError, '60.0 s'):
                p.fetch('https://dserver.bundestag.de/btp/18/18002.xml')
        asked.assert_called_once()

    def test_build_report_fetches_through_the_runs_pacer(self):
        args = mock.Mock(api_key='k', sleep=0, xml_pacer=dip.XmlPacer())
        with mock.patch.object(dip.XmlPacer, 'fetch', side_effect=RuntimeError('paced')) as fetch, \
                mock.patch.object(dip, 'fetch_text', side_effect=AssertionError('unpaced fetch')):
            with self.assertRaisesRegex(RuntimeError, 'paced'):
                dip.build_report(args, protocol={'id': 1, 'dokumentnummer': '18/1',
                                                 'fundstelle': {'xml_url': 'https://dserver.bundestag.de/btp/18/18001.xml'}})
        fetch.assert_called_once_with('https://dserver.bundestag.de/btp/18/18001.xml')

    # Value: protects=--fetch-xml keeps the slow file, asks dserver for no other and counts the rest as failed; fails_when=the stop ends in a traceback, the slow file is lost, or the files not tried pass as cached; why_new=nothing caught the stop; seam=fetch_missing_xml with a real pacer
    def test_fetch_missing_xml_stops_after_a_slow_answer_and_counts_the_rest(self) -> None:
        clock = FakeClock()
        entries = [{'report': {'protocol': {'dokumentnummer': f'18/{n}',
                                            'xml_url': f'https://dserver.bundestag.de/btp/18/1800{n}.xml'}}} for n in (1, 2, 3, 4)]

        def slow(url):
            clock.now += 11
            return ('<dbtplenarprotokoll wahlperiode="18" sitzung-nr="2"><sitzungsverlauf><tagesordnungspunkt/>'
                    '</sitzungsverlauf></dbtplenarprotokoll>')
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(dip, 'fetch_text', side_effect=slow) as asked, \
                mock.patch('sys.stderr', new_callable=io.StringIO) as stderr:
            for n in (1, 4):  # cached already
                path = build.xml_cache_path(Path(tmp), f'18/{n}')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('<cached/>', encoding='utf-8')
            self.assertEqual(build.fetch_missing_xml(Path(tmp), entries, pacer=pacer(clock)), (1, 1))
            self.assertTrue(build.xml_cache_path(Path(tmp), '18/2').exists())
        asked.assert_called_once()
        self.assertIn('18002.xml took 11.0 s', stderr.getvalue())

    def test_backfill_dip_api_spacing_is_two_seconds(self):
        self.assertEqual(build.BACKFILL_SLEEP_SECONDS, 2.0)


if __name__ == '__main__':
    unittest.main()
