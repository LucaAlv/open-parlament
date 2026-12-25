"""Speaker markers in <sitzungsbeginn>, before the first Tagesordnungspunkt (ADR 0004,
amendment of 2026-12-17): the reviewed list gives their Reden an item of their own,
and an unlisted marker refuses its sitting."""

import csv
import importlib.util
import json
import unittest

import _support

import reviewed_units
import validate_dip_protocol as dip
from test_loose_markers import ANNEN, BEYER, CHAIR, LINDNER, SPEECH, loose, speeches
from test_presidium_kinds import rede

GO = 'Zur Geschäftsordnung'


def opening(rede_id, redner_id, page, item=GO):
    return {**loose(rede_id, redner_id, 'loose_rede', 'wrap'), 'item': item, 'page': page}


def document(beginn, verlauf=''):
    return ('<dbtplenarprotokoll wahlperiode="18" sitzung-nr="10"><sitzungsverlauf>'
            f'<sitzungsbeginn>{beginn}</sitzungsbeginn>{verlauf}'
            '<tagesordnungspunkt top-id="Tagesordnungspunkt 1"><p klasse="T_NaS">Beratung des Antrags</p>'
            + rede('ID1', LINDNER, SPEECH) + '</tagesordnungspunkt></sitzungsverlauf></dbtplenarprotokoll>')


def parse(beginn, entries=(), **kwargs):
    reviewed_units.use(list(entries))
    try:
        return dip.parse_protocol_xml(document(beginn, **kwargs))
    finally:
        reviewed_units.use(_support.DEMO_ENTRIES)


# A debate on the day's agenda before the first item, as 20/109 prints it.
DEBATE = (CHAIR + '<p>Die Sitzung ist eröffnet. Das Wort zur Geschäftsordnung hat der Kollege Annen.</p>'
          + '<p klasse="T_NaS">Aktuelle Stunde, um die die Tagesordnung erweitert wird</p>'
          + ANNEN + SPEECH
          + CHAIR + '<p>Kommen Sie bitte zum Schluss.</p>'
          + ANNEN + '<p>Ich komme zum Schluss.</p>'
          + CHAIR + '<p>Nächster Redner zur Geschäftsordnung ist der Kollege Beyer.</p>'
          + BEYER + '<p>Frau Präsidentin! Meine Damen und Herren! Die Gegenrede.</p>'
          + CHAIR + '<p>Wir stimmen ab. Damit ist die Tagesordnung festgestellt. Ich rufe auf:</p>'
          + '<p klasse="T_NaS">Erste Beratung des Gesetzentwurfs</p>')
DEBATE_ENTRIES = [opening('B1', '11000001', '28204B'), loose('B2', '11000001', 'loose_own_words', 'wrap'),
                  opening('B3', '11000003', '28205A')]


class OpeningDebateTests(unittest.TestCase):
    # Value: protects=a debate printed in <sitzungsbeginn> becomes an item before the first TOP, one Rede per speaker, words
    #   after a chair remark joined, each with the page its entry gives; fails_when=the Reden stay unread (19/223, 20/109)
    #   or the item takes a heading the chair read out before or after it; why_new=new rule; seam=reviewed
    def test_the_debate_is_an_item_of_its_own_before_the_first_top(self):
        parsed = parse(DEBATE, DEBATE_ENTRIES)
        self.assertEqual([(i['index'], i['top_id'], i['heading']) for i in parsed['agenda_items']],
                         [(1, GO, ''), (2, 'Tagesordnungspunkt 1', 'Beratung des Antrags')])
        self.assertEqual(speeches(parsed), [
            ('B1', '11000001', SPEECH[3:-4] + '\nIch komme zum Schluss.'),
            ('B3', '11000003', 'Frau Präsidentin! Meine Damen und Herren! Die Gegenrede.')])
        self.assertEqual([s['source_page'] for s in parsed['agenda_items'][0]['speeches']],
                         [{'page': 28204, 'quadrant': 'B'}, {'page': 28205, 'quadrant': 'A'}])

    # Value: protects=the chair's words around the debate stay out of the item, so no speaker markers or Reden are read from
    #   them and a name_* entry's N<ordinal> still counts in print order; fails_when=the debate moves before the <name> tags
    #   are counted (an entry after it would stop the run as stale); why_new=ordering of two passes; seam=reviewed
    def test_a_name_speaker_after_the_debate_keeps_its_printed_ordinal(self):
        beginn = DEBATE + '<name>Gast Beispiel: </name><p>Guten Morgen.</p>'
        remark = {**loose('N5', '', 'name_remark', 'none'), 'name': 'Gast Beispiel'}
        del remark['attach']
        parsed = parse(beginn, DEBATE_ENTRIES + [remark])
        self.assertEqual([rid for rid, _, _ in speeches(parsed)], ['B1', 'B3'])


class ShortTurnTests(unittest.TestCase):
    # Value: protects=a turn listed as going nowhere that stands inside the debate is in no Rede's words and is recorded once, in
    #   the debate's own item; fails_when=its words join the Rede before it, or the motion is recorded a second time;
    #   why_new=only turns outside a debate were tested; seam=reviewed; no_claim=no held sitting prints one
    def test_a_turn_that_is_no_rede_inside_the_debate_is_recorded_once(self):
        beginn = (CHAIR + '<p>Das Wort hat der Kollege Annen.</p>' + ANNEN + SPEECH
                  + CHAIR + '<p>Herr Lindner.</p>' + LINDNER + '<p>Wir beantragen eine Unterbrechung.</p>'
                  + CHAIR + '<p>Nächster Redner ist der Kollege Beyer.</p>' + BEYER + SPEECH)
        parsed = parse(beginn, [opening('B1', '11000001', '28204B'), loose('B2', '11000004', 'loose_procedural', 'none'),
                                opening('B3', '11000003', '28205A')])
        self.assertEqual(speeches(parsed), [('B1', '11000001', SPEECH[3:-4]), ('B3', '11000003', SPEECH[3:-4])])
        self.assertEqual([[d['text'] for d in item['xml_turn_diagnostics'] if d['treatment'] == 'procedural']
                          for item in parsed['agenda_items']], [['Wir beantragen eine Unterbrechung.'], []])

    # Value: protects=a birthday wish is stored nowhere and a bare motion is a diagnostic of the first item, with no item made
    #   for either; fails_when=an empty item "Zur Geschäftsordnung" appears (18/2, 20/48) or the motion leaves no trace;
    #   why_new=new rule; seam=reviewed
    def test_turns_that_are_no_rede_make_no_item(self):
        beginn = (CHAIR + '<p>Dazu gibt es eine Wortmeldung.</p>' + BEYER + '<p>Herzlichen Glückwunsch!</p>'
                  + CHAIR + '<p>Danke. Zur Geschäftsordnung: Kollege Annen.</p>'
                  + ANNEN + '<p>Wir beantragen, die Tagesordnung zu erweitern.</p>' + CHAIR + '<p>Wer stimmt dafür?</p>')
        parsed = parse(beginn, [loose('B1', '11000003', 'loose_remark', 'none'), loose('B2', '11000001', 'loose_procedural', 'none')])
        [item] = parsed['agenda_items']
        self.assertEqual((item['top_id'], [s['rede_id'] for s in item['speeches']]), ('Tagesordnungspunkt 1', ['ID1']))
        self.assertEqual([(d['speaker']['xml_redner_id'], d['text'], d['treatment']) for d in item['xml_turn_diagnostics']],
                         [('11000001', 'Wir beantragen, die Tagesordnung zu erweitern.', 'procedural')])


class RefusalTests(unittest.TestCase):
    # Value: protects=an unlisted marker before the first TOP refuses its sitting; fails_when=61 Reden of 19 sittings can go
    #   missing again with no sign of it; why_new=the gap this closes; seam=none
    def test_an_unlisted_marker_refuses_the_sitting(self):
        for entries in ([], DEBATE_ENTRIES[:-1]):
            with self.subTest(len(entries)), self.assertRaises(dip.UnlistedLooseMarkerError) as caught:
                parse(DEBATE, entries)
            self.assertIn('18/10 <sitzungsbeginn> B', str(caught.exception))

    # Value: protects=a marker anywhere else in the Sitzungsverlauf outside a <rede> is refused, not dropped; fails_when=the
    #   next unseen place repeats this gap; why_new=new guard; seam=none; no_claim=no held sitting prints one
    def test_a_marker_no_rule_reads_refuses_the_sitting(self):
        for stray in (ANNEN + SPEECH, f'<sitzungsende>{ANNEN}{SPEECH}</sitzungsende>'):
            with self.subTest(stray[:14]), self.assertRaisesRegex(ValueError, '18/10: the speaker marker .*Annen.* no rule reads it'):
                parse(CHAIR + '<p>Guten Morgen.</p>', verlauf=stray)

    # Value: protects=an entry whose marker, Redner-ID, owner or item does not fit stops the run; fails_when=a stale entry
    #   binds words to the wrong speaker or splits one debate over two items; why_new=new entries; seam=reviewed
    def test_an_entry_that_does_not_fit_stops_the_run(self):
        cases = {
            'stale': DEBATE_ENTRIES + [opening('B9', '11000001', '28204B')],
            'other id': [opening('B1', '11000009', '28204B')] + DEBATE_ENTRIES[1:],
            'other owner': DEBATE_ENTRIES[:1] + [loose('B2', '11000002', 'loose_own_words', 'wrap')] + DEBATE_ENTRIES[2:],
            'two items': DEBATE_ENTRIES[:2] + [opening('B3', '11000003', '28205A', 'Glückwünsche')],
            'no rede opens': [loose('B1', '11000001', 'loose_own_words', 'wrap')] + DEBATE_ENTRIES[1:],
            'no rede at all': [loose(f'B{n}', rid, 'loose_own_words', 'wrap') for n, rid in ((1, '11000001'), (2, '11000001'), (3, '11000003'))],
        }
        for label, entries in cases.items():
            with self.subTest(label), self.assertRaises(reviewed_units.ReviewedUnitsError):
                parse(DEBATE, entries)

    # Value: protects=the list refuses a B entry with no item or page, a wrong page, or a place it cannot go to;
    #   fails_when=a Rede is stored with no page or under a blank item; why_new=new keys; seam=none
    def test_the_list_checks_opening_entries(self):
        good = opening('B1', '11000001', '28204B')
        self.addCleanup(reviewed_units.use, _support.DEMO_ENTRIES)
        reviewed_units.use([good])
        for bad in ({k: v for k, v in good.items() if k != 'item'}, {k: v for k, v in good.items() if k != 'page'},
                    {**good, 'page': '28204'}, {**good, 'page': ''}, {**good, 'item': 'Zur Geschäftsordnung:'},
                    {**good, 'item': ' '}, {**good, 'rede_id': 'M1'}, {**good, 'rede_id': 'B0'},
                    loose('B1', '11000001', 'loose_own_words', 'next')):
            with self.subTest(bad), self.assertRaises(reviewed_units.ReviewedUnitsError):
                reviewed_units.use([bad])

    # Value: protects=words are never dropped unread where a protocol opens twice; fails_when=a marker in a second
    #   <sitzungsbeginn> gets a key that no pass looks up; why_new=only the first one is read; seam=reviewed
    def test_a_marker_in_a_second_opening_refuses_the_sitting(self):
        with self.assertRaisesRegex(ValueError, 'no rule reads it'):
            parse('', verlauf='<sitzungsbeginn>' + ANNEN + SPEECH + '</sitzungsbeginn>')


class ReplayTests(unittest.TestCase):
    # Value: protects=replaying a report cached before these Reden were read adds their item first, and the old item keeps its
    #   DIP fields; fails_when=the new item is not marked top_source, so the replay refuses the sitting ("agenda item set changed",
    #   19/121, 19/133); why_new=the replay tests cover only items adopt_reden_outside_tops makes; seam=reviewed;
    #   no_claim=a real cached report (synthetic report of one item)
    def test_replaying_an_older_report_adds_the_item(self):
        # The parser before this change read nothing from <sitzungsbeginn>, as from an empty one.
        [old] = parse('')['agenda_items']
        report = {'protocol': {'dokumentnummer': '18/10'}, 'validation_summary': {'xml_top_count': 1},
                  'agenda_items': [{'index': 1, **dip.xml_top_fields(old), 'api': {'positions': [{'id': 'P1'}]}, 'votes': [{'id': 'V1'}]}]}
        parsed = parse(DEBATE, DEBATE_ENTRIES)
        self.assertEqual([i['top_source'] for i in parsed['agenda_items']], ['reviewed', None])
        dip.reparse_report_xml(report, parsed)
        self.assertEqual([(i['index'], i['top_id'], [s['rede_id'] for s in i['xml_speakers']], i['api']['positions'], i['votes'])
                          for i in report['agenda_items']],
                         [(1, GO, ['B1', 'B3'], [], []), (2, 'Tagesordnungspunkt 1', ['ID1'], [{'id': 'P1'}], [{'id': 'V1'}])])


class ReviewTableTests(unittest.TestCase):
    # Value: protects=the review script, its table and the reviewed list name the same kind, item and page for every marker;
    #   fails_when=one of the three is edited alone (19/184 changed in all three); why_new=three copies of one review; seam=none
    def test_the_list_is_the_review_table(self):
        folder = _support.ROOT / 'docs/plans/opening-debates'
        spec = importlib.util.spec_from_file_location('opening_entries', folder / 'entries.py')
        entries = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(entries)
        with (folder / 'opening-debates.tsv').open(encoding='utf-8', newline='') as handle:
            table = [(r['sitting'], r['marker'], r['redner_id'], r['kind'], r['item'], r['page'])
                     for r in csv.DictReader(handle, delimiter='\t')]
        listed = json.loads((_support.ROOT / 'scripts/reviewed_units.json').read_text(encoding='utf-8'))['entries']
        self.assertEqual(table, [(e['sitting'], e['rede_id'], e['redner_id'], e['kind'], e.get('item', ''), e.get('page', ''))
                                 for e in listed if e['kind'].startswith('loose_') and e['rede_id'].startswith('B')])
        self.assertEqual({sitting: kind for sitting, _, _, kind, _, _ in table if kind in ('loose_remark', 'loose_procedural')},
                         {sitting: kind for sitting, (kind, _) in entries.NOT_A_REDE.items()})


if __name__ == '__main__':
    unittest.main()
