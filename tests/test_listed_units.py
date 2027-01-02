"""The reviewed list's unit kinds (ADR 0002, amendment 2026-11-23): what a whole
unit is where the wording rules read it as something else, and the check of the
stored Reden against DIP's types."""

import itertools
import json
import random
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import _support  # noqa: F401  (puts scripts/ on the path)

import build_site as build
import reviewed_units
import speech_kinds as sk
import validate_dip_protocol as dip
import validate_store_gate as gate
from test_presidium_kinds import entry, parse, redner, rede, sitting, top_of

HIRTE = redner('11000001', 'Hirte', 'CDU/CSU', first='Heribert', printed='Dr. Heribert Hirte (CDU/CSU):')
DEMASI = redner('11000002', 'De Masi', 'DIE LINKE', first='Fabio', printed='Fabio De Masi (DIE LINKE):')
MAIER = redner('11000003', 'Maier', 'AfD', first='Lothar', printed='Dr. Lothar Maier (AfD):')
NEXT = redner('11000004', 'Sitte', 'DIE LINKE', first='Petra', printed='Dr. Petra Sitte (DIE LINKE):')
CHAIR = '<name>Vizepräsidentin Petra Pau: </name>'
MAIN = '<p>Frau Präsidentin! Liebe Kolleginnen und Kollegen! Eine Rede zur Sache.</p>'
REMARK = '<p>Herr Kollege, Sie haben mich angesprochen.</p>'


def body(grant='Herr De Masi, bitte.'):
    return (rede('ID1', HIRTE, MAIN + CHAIR + f'<p>{grant}</p>')
            + rede('ID2', DEMASI, REMARK + CHAIR + '<p>Sie möchten antworten?</p>')
            + rede('ID3', HIRTE, '<p>Das tue ich gerne.</p>' + CHAIR + '<p>Nächste Rednerin ist Dr. Petra Sitte.</p>')
            + rede('ID4', NEXT, MAIN))


def kinds(parsed):
    top = top_of(parsed)
    return ([s['rede_id'] for s in top['speeches']],
            [(c['rede_id'], c['kind'], c['parent_rede_id']) for c in top['contributions']])


def own_words(rede_id, redner_id, page=''):
    return {**entry(rede_id, redner_id, 'own_words'), 'page': page}


def parse_with_pages(body, pages, entries):
    """``parse``, with an Inhaltsverzeichnis that names each ``rede`` id's page."""
    listed = ''.join(f'<ivz-eintrag><xref ref-type="rede" rid="{rid}" pnr="{page[:-1]}" div="{page[-1]}"/></ivz-eintrag>'
                     for rid, page in pages.items())
    xml = sitting(body).replace('<sitzungsverlauf>', '<vorspann><inhaltsverzeichnis><ivz-block><ivz-block-titel>T1</ivz-block-titel>'
                                f'{listed}</ivz-block></inhaltsverzeichnis></vorspann><sitzungsverlauf>', 1)
    return dip.parse_protocol_xml(xml, reviewed=list(entries))


def place(page_ref):
    return f"{page_ref['page']}{page_ref['quadrant']}"


class OwnWordsTests(unittest.TestCase):
    """A ``<rede>`` that goes on with the Rede before it (ADR 0004, amendment 2026-11-23 on split Reden)."""

    ASKED = CHAIR + '<p>Frau Kollegin, gestatten Sie eine Zwischenfrage?</p>'
    REST = '<p>Ja, gerne.</p>' + DEMASI + '<p>Ist Ihnen das bekannt?</p>' + NEXT + '<p>Ja. Und damit zum Schluss.</p>'
    ENTRY = own_words('ID2', '11000004')

    def two(self, between=''):
        return rede('ID1', NEXT, MAIN + self.ASKED) + between + rede('ID2', NEXT, self.REST) + rede('ID3', HIRTE, MAIN)

    def split(self):
        return (rede('ID1', HIRTE, MAIN + CHAIR + '<p>Das Wort hat die Kollegin Dr. Petra Sitte.</p>' + NEXT + MAIN + self.ASKED)
                + rede('ID2', NEXT, self.REST))

    # Value: protects=the two parts are one Rede under the first id, the Zwischenfrage in the second is its Beitrag, and the part
    #   joined away has a status; fails_when=the rest counts as a Rede, loses its text or its Zwischenfrage; why_new=new kind; seam=reviewed
    def test_the_rest_joins_the_rede_before_it(self):
        self.assertEqual([s['rede_id'] for s in top_of(parse(self.two()))['speeches']], ['ID1', 'ID2', 'ID3'])
        parsed = parse(self.two(), [self.ENTRY])
        self.assertEqual(kinds(parsed), (['ID1', 'ID3'], [('nested:ID1:3', 'zwischenfrage', 'ID1')]))
        self.assertEqual(top_of(parsed)['speeches'][0]['text'], MAIN[3:-4] + '\nJa, gerne.\nJa. Und damit zum Schluss.')
        self.assertEqual([(d['source_rede_id'], d['treatment'], d['target_rede_id']) for d in top_of(parsed)['xml_turn_diagnostics']
                          if d['treatment'] == 'joined_rede'], [('ID2', 'joined_rede', 'ID1')])

    # Value: protects=where the first part is one the parser split off another Rede, the Rede keeps the id the Inhaltsverzeichnis
    #   names; fails_when=it goes by the made-up id, which no other dataset has; why_new=7 of the 13; seam=reviewed
    def test_a_split_parts_rede_keeps_the_listed_id(self):
        self.assertEqual([s['rede_id'] for s in top_of(parse(self.split()))['speeches']], ['ID1', 'ID1:2', 'ID2'])
        parsed = parse_with_pages(self.split(), {'ID1': '10B', 'ID2': '13C'}, [own_words('ID2', '11000004', '12A')])
        self.assertEqual([s['rede_id'] for s in top_of(parsed)['speeches']], ['ID1', 'ID2'])
        self.assertEqual(top_of(parsed)['speeches'][1]['text'], MAIN[3:-4] + '\nJa, gerne.\nJa. Und damit zum Schluss.')

    # Value: protects=a joined Rede begins where its first part does, and the TOP still reaches the rest's page; fails_when=the
    #   Rede takes the page the Inhaltsverzeichnis gives its rest (18/98), or the TOP ends before it (18/88); why_new=review; seam=reviewed
    def test_the_rede_begins_where_its_first_part_does(self):
        top = top_of(parse_with_pages(self.split(), {'ID1': '10B', 'ID2': '13C'}, [own_words('ID2', '11000004', '12A')]))
        self.assertEqual([place(s['source_page']) for s in top['speeches']], ['10B', '12A'])
        self.assertEqual([place(top['page_range'][end]) for end in ('start', 'end')], ['10B', '13C'])
        top = top_of(parse_with_pages(self.two(), {'ID1': '10B', 'ID2': '13C', 'ID3': '13A'}, [self.ENTRY]))
        self.assertEqual([place(s['source_page']) for s in top['speeches']], ['10B', '13A'])
        self.assertEqual([place(top['page_range'][end]) for end in ('start', 'end')], ['10B', '13C'])

    # Value: protects=the page is given exactly where the source has none, and lies between the two it has; fails_when=a typed page
    #   is stored unread; why_new=new key; seam=reviewed
    def test_a_page_that_does_not_fit_stops_the_run(self):
        for case, body, page in (('missing on a split part', self.split(), ''), ('given where the first part has its own', self.two(), '12A'),
                                 ('before the Rede it was split off', self.split(), '10A'), ('after the rest', self.split(), '13D')):
            with self.subTest(case), self.assertRaises(reviewed_units.ReviewedUnitsError):
                parse_with_pages(body, {'ID1': '10B', 'ID2': '13C'}, [own_words('ID2', '11000004', page)])
        # Codex (ship, 2026-11-24): a bound the Inhaltsverzeichnis does not give is not dropped; all 7 held entries have both.
        for case, pages in (('no page of the Rede split off', {'ID2': '13C'}), ('no page of the rest', {'ID1': '10B'}), ('neither', {})):
            with self.subTest(case), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'Inhaltsverzeichnis'):
                parse_with_pages(self.split(), pages, [own_words('ID2', '11000004', '12A')])
        for case, bad in (('no page key', entry('ID2', '11000004', 'own_words')), ('no quadrant', own_words('ID2', '11000004', '12')),
                          ('page on another kind', {**entry('ID2', '11000004', 'rede'), 'page': '12A'}),
                          ('number', {**own_words('ID2', '11000004'), 'page': 12}),
                          ('page 0', own_words('ID2', '11000004', '0A')), ('quadrant beyond D', own_words('ID2', '11000004', '12E'))):
            with self.subTest(case), self.assertRaises(reviewed_units.ReviewedUnitsError):
                reviewed_units._check({'entries': [bad]}, Path('list.json'))

    # Value: protects=no words move to another person, over another turn, or on a stale entry; fails_when=a guard is dropped;
    #   why_new=new kind; seam=reviewed
    def test_an_entry_that_does_not_fit_stops_the_run(self):
        for case, body, listed in (
                ('another owner', self.two(), own_words('ID2', '11000001')),
                ('another speaker before', self.two(), own_words('ID3', '11000001')),
                ('nothing before', self.two(), own_words('ID1', '11000004')),
                ('text between', self.two('<p>Wir kommen zur Abstimmung.</p>'), self.ENTRY),
                ('another Rede between', rede('ID1', NEXT, MAIN) + rede('ID9', HIRTE, MAIN) + rede('ID2', NEXT, self.REST), self.ENTRY),
                ('no such rede', self.two(), own_words('ID7', '11000004'))):
            with self.subTest(case), self.assertRaises(reviewed_units.ReviewedUnitsError):
                parse(body, [listed])
        chair = redner('11000009', 'Pau', role='Vizepräsidentin', first='Petra', printed='Petra Pau, Vizepräsidentin:')
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "ADR 0004's kinds"):
            parse(rede('ID1', chair, MAIN + self.ASKED) + rede('ID2', chair, self.REST), [own_words('ID2', '11000009')])

    # Value: protects=a first part whose id the parser made from a speaker marker (N<n>, M<n>, B<n>) is refused, not kept in place of a
    #   Bundestag id; fails_when=a joined Rede is stored under a made-up id no other dataset has (TODOS item 11); why_new=code
    #   review 2026-11-24; seam=reviewed
    def test_a_made_up_first_part_is_refused(self):
        for made_up in ('M1', 'N3', 'B1'):
            with self.subTest(made_up), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'made from a speaker marker'):
                parse(rede(made_up, NEXT, MAIN + self.ASKED) + rede('ID2', NEXT, self.REST), [self.ENTRY])


class ListedUnitTests(unittest.TestCase):
    # Value: protects=a listed Kurzintervention leaves the Reden, names the Rede it answers, and the main Redner's answer to it
    #   becomes its Erwiderung although no wording grants either; fails_when=the entry is ignored, or the running main Rede moves to
    #   the Kurzintervention so the answer stays a Rede; why_new=new entry kinds; seam=reviewed
    def test_a_listed_kurzintervention_takes_its_place(self):
        self.assertEqual(kinds(parse(body())), (['ID1', 'ID2', 'ID3', 'ID4'], []))
        parsed = parse(body(), [entry('ID2', '11000002', 'kurzintervention'), entry('ID3', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID4'],
                                         [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'erwiderung', 'ID1')]))

    # Value: protects=the main Redner's reply to a listed Kurzintervention is only what its own entry says, since the chair's words
    #   that left the Kurzintervention unsettled leave its pair unsettled too (20/210 Steiniger); fails_when=an unlisted reply is
    #   stored as an Erwiderung in silence, which the DIP guard cannot see where the Rede has no page; why_new=TODOS item 7; seam=reviewed
    def test_the_reply_to_a_listed_kurzintervention_needs_its_own_entry(self):
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                    r'^scripts/reviewed_units\.json: 19/1 T1 ID3 \(Redner-ID 11000001\): .*'
                                    r'list it as erwiderung or rede') as caught:
            parse(body(), [entry('ID2', '11000002', 'kurzintervention')])
        self.assertIn('the main Redner answers', str(caught.exception))
        parsed = parse(body(), [entry('ID2', '11000002', 'kurzintervention'), entry('ID3', '11000001', 'rede')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID3', 'ID4'], [('ID2', 'kurzintervention', 'ID1')]))

    # Value: protects=a parsed Kurzintervention after a listed one leaves the reply as unsettled as before (the C wording: any listed
    #   one in the open run), while a run of parsed ones alone keeps the pair the chair's words give; fails_when=only the
    #   Kurzintervention right before the reply is looked at; why_new=TODOS item 7; seam=reviewed
    def test_a_parsed_kurzintervention_after_a_listed_one_still_needs_the_entry(self):
        text = (rede('ID1', HIRTE, MAIN + CHAIR + '<p>Herr De Masi, bitte.</p>')
                + rede('ID2', DEMASI, REMARK + CHAIR + '<p>Zu einer weiteren Kurzintervention erhält Dr. Lothar Maier das Wort.</p>')
                + rede('ID3', MAIER, REMARK + CHAIR + '<p>Sie möchten antworten?</p>')
                + rede('ID4', HIRTE, '<p>Das tue ich gerne.</p>') + rede('ID5', NEXT, MAIN))
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, r'19/1 T1 ID4 .*list it as erwiderung or rede'):
            parse(text, [entry('ID2', '11000002', 'kurzintervention')])
        self.assertEqual(kinds(parse(text, [entry('ID2', '11000002', 'kurzintervention'), entry('ID4', '11000001', 'erwiderung')]))[1],
                         [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'kurzintervention', 'ID1'), ('ID4', 'erwiderung', 'ID1')])
        granted = text.replace('Herr De Masi, bitte.', 'Zu einer Kurzintervention erhält Herr De Masi das Wort.')
        self.assertEqual(kinds(parse(granted))[1],
                         [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'kurzintervention', 'ID1'), ('ID4', 'erwiderung', 'ID1')])

    # Value: protects=an Erwiderung closes the listed Kurzintervention's exchange, so a further Kurzintervention the chair grants
    #   is answered as the chair's words say, with no entry (19/23 Binding, 20/211 Baerbock, 21/33 Moll); fails_when=the open run
    #   reaches back to the last Rede and stops those sittings; why_new=found by the 806-file parse of this build; seam=reviewed
    def test_an_erwiderung_closes_the_listed_exchange(self):
        text = (rede('ID1', HIRTE, MAIN + CHAIR + '<p>Herr De Masi, bitte.</p>')
                + rede('ID2', DEMASI, REMARK + CHAIR + '<p>Sie möchten antworten?</p>')
                + rede('ID3', HIRTE, '<p>Das tue ich gerne.</p>' + CHAIR
                       + '<p>Zu einer weiteren Kurzintervention erhält Dr. Lothar Maier das Wort.</p>')
                + rede('ID4', MAIER, REMARK) + rede('ID5', HIRTE, '<p>Auch Ihnen antworte ich.</p>') + rede('ID6', NEXT, MAIN))
        parsed = parse(text, [entry('ID2', '11000002', 'kurzintervention'), entry('ID3', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID6'], [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'erwiderung', 'ID1'),
                                                          ('ID4', 'kurzintervention', 'ID1'), ('ID5', 'erwiderung', 'ID1')]))

    # Value: protects=an Erklärung keeps its text as a Beitrag with no parent, and a listed answer to it names the last Rede;
    #   fails_when=the Erklärung stays a Rede, loses its text, or becomes the Rede the next turn answers; why_new=new Kind; seam=reviewed
    def test_an_erklaerung_is_a_beitrag_with_its_text(self):
        parsed = parse(body(), [entry('ID2', '11000002', 'erklaerung'), entry('ID3', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID4'],
                                         [('ID2', 'erklaerung', None), ('ID3', 'erwiderung', 'ID1')]))
        self.assertEqual(top_of(parsed)['contributions'][0]['text'], 'Herr Kollege, Sie haben mich angesprochen.')

    # Value: protects=an Erwiderung after another Redner's Rede names its Redner's own Rede, and so does the Kurzintervention it answers
    #   (19/3 Buchholz, 19/61 Möller); fails_when=both point at the Rede in between; why_new=found by the replay; seam=reviewed
    def test_a_late_exchange_belongs_to_the_answering_redners_rede(self):
        text = (rede('ID1', HIRTE, MAIN) + rede('ID2', NEXT, MAIN) + rede('ID3', DEMASI, REMARK) + rede('ID4', HIRTE, REMARK)
                + rede('ID5', MAIER, MAIN))
        parsed = parse(text, [entry('ID3', '11000002', 'kurzintervention'), entry('ID4', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID2', 'ID5'],
                                         [('ID3', 'kurzintervention', 'ID1'), ('ID4', 'erwiderung', 'ID1')]))

    # Value: protects=where two Redner answer one Kurzintervention, each Erwiderung names its own Rede and the Kurzintervention the
    #   last one; fails_when=it is moved to whichever answers first (19/212); why_new=found by the replay; seam=reviewed
    def test_two_answers_leave_the_kurzintervention_at_the_last_rede(self):
        text = (rede('ID1', HIRTE, MAIN) + rede('ID2', NEXT, MAIN) + rede('ID3', DEMASI, REMARK)
                + rede('ID4', HIRTE, REMARK) + rede('ID5', NEXT, REMARK))
        parsed = parse(text, [entry('ID3', '11000002', 'kurzintervention'), entry('ID4', '11000001', 'erwiderung'),
                              entry('ID5', '11000004', 'erwiderung')])
        self.assertEqual(kinds(parsed)[1], [('ID3', 'kurzintervention', 'ID2'), ('ID4', 'erwiderung', 'ID1'),
                                            ('ID5', 'erwiderung', 'ID2')])

    # Value: protects=an Erwiderung whose Redner holds no Rede in the TOP names the Rede the Kurzintervention before it answers
    #   (18/85 Straubinger), and without one names none (20/196 Hoffmann answers an Erklärung the XML prints as chair text);
    #   fails_when=it points at a Rede nobody answered; why_new=found by the review; seam=reviewed
    def test_an_erwiderung_without_a_rede_of_its_own(self):
        text = rede('ID1', HIRTE, MAIN) + rede('ID2', DEMASI, REMARK) + rede('ID3', MAIER, REMARK) + rede('ID4', NEXT, MAIN)
        reply = entry('ID3', '11000003', 'erwiderung')
        self.assertEqual(kinds(parse(text, [entry('ID2', '11000002', 'kurzintervention'), reply]))[1],
                         [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'erwiderung', 'ID1')])
        self.assertEqual(kinds(parse(text, [entry('ID2', '11000002', 'erklaerung'), reply]))[1],
                         [('ID2', 'erklaerung', None), ('ID3', 'erwiderung', None)])

    # Value: protects=an Erklärung given in a Befragung is one, and the opening report, Frage and Antwort around it keep their kinds;
    #   fails_when=19/191 Brandner's § 31 Erklärung counts as a Frage or the turns after it change; why_new=found by the review; seam=reviewed
    def test_an_erklaerung_in_a_befragung(self):
        minister = redner('11000009', 'Heil', role='Bundesminister für Arbeit und Soziales', first='Hubertus',
                          printed='Hubertus Heil, Bundesminister für Arbeit und Soziales:')
        text = (rede('ID1', minister, MAIN) + rede('ID2', HIRTE, '<p>Was tun Sie?</p>') + rede('ID3', minister, MAIN)
                + rede('ID4', DEMASI, REMARK) + rede('ID5', NEXT, '<p>Und wann?</p>'))
        frage, antwort = sk.BEFRAGUNG_FRAGE, sk.BEFRAGUNG_ANTWORT
        heading = {'heading': 'Befragung der Bundesregierung'}
        self.assertEqual(kinds(parse(text, [entry('ID4', '11000002', 'erklaerung')], **heading)),
                         (['ID1'], [('ID2', frage, None), ('ID3', antwort, None), ('ID4', 'erklaerung', None), ('ID5', frage, None)]))
        # Before the first Frage it leaves the opening reports open.
        text = rede('ID1', minister, MAIN) + rede('ID2', DEMASI, REMARK) + rede('ID3', minister, MAIN) + rede('ID4', HIRTE, '<p>Was tun Sie?</p>')
        self.assertEqual(kinds(parse(text, [entry('ID2', '11000002', 'erklaerung')], **heading)),
                         (['ID1', 'ID3'], [('ID2', 'erklaerung', None), ('ID4', frage, None)]))

    # Value: protects=a Rede zu Protokoll printed inside a TOP is stored as one, under its TOP and id; fails_when=it stays a Rede or is
    #   refused for lack of a status; why_new=owner decision 2026-11-23; seam=reviewed
    def test_a_written_rede_inside_a_top(self):
        parsed = parse(body(), [entry('ID4', '11000004', 'zu_protokoll')])
        self.assertEqual(kinds(parsed)[1], [('ID4', 'zu_protokoll', None)])

    # Value: protects=a `rede` entry overrules the wording rules; fails_when=a Rede the rules read as a Kurzintervention (19/59 Kühn)
    #   cannot be corrected; why_new=new entry kinds; seam=reviewed
    def test_a_rede_entry_overrules_the_wording(self):
        granted = body('Zu einer Kurzintervention erhält Herr De Masi das Wort.')
        self.assertEqual(kinds(parse(granted))[1], [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'erwiderung', 'ID1')])
        parsed = parse(granted, [entry('ID2', '11000002', 'rede')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID2', 'ID3', 'ID4'], []))

    # Value: protects=an entry that names no unit, another owner, a question format or a presidium <rede> stops the run;
    #   fails_when=a stale or misapplied entry is skipped in silence; why_new=new entry kinds; seam=reviewed
    def test_a_stale_or_misapplied_entry_stops_the_run(self):
        chair = redner('11000009', 'Pau', role='Vizepräsidentin', first='Petra', printed='Petra Pau, Vizepräsidentin:')
        for text, entries, kwargs, message in (
            (body(), [entry('ID9', '11000002', 'erklaerung')], {}, 'ID9, which names no Rede'),
            (body(), [entry('ID2', '11000001', 'erklaerung')], {}, 'owned by Redner-ID 11000002'),
            (rede('ID1', HIRTE, MAIN), [entry('ID1', '11000001', 'kurzintervention')],
             {'heading': 'Befragung der Bundesregierung'}, 'question format'),
            (rede('ID1', chair, MAIN), [entry('ID1', '11000009', 'erklaerung')], {}, "ADR 0004's kinds"),
        ):
            with self.subTest(message), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                parse(text, entries, **kwargs)

    # Value: protects=a split part can be listed by its own id; fails_when=only whole source <rede>s match, so 18/29's Groth (a part
    #   of a part) cannot be; why_new=new entry kinds; seam=reviewed
    def test_a_split_part_can_be_listed(self):
        text = rede('ID1', HIRTE, MAIN + CHAIR + '<p>Das Wort hat die Kollegin Dr. Petra Sitte.</p>' + NEXT + MAIN)
        self.assertEqual(kinds(parse(text)), (['ID1', 'ID1:2'], []))
        self.assertEqual(kinds(parse(text, [entry('ID1:2', '11000004', 'erklaerung')])),
                         (['ID1'], [('ID1:2', 'erklaerung', None)]))

    # Value: protects=a turn of another MdB the XML prints inside a <rede> becomes a unit of its own where an entry names it, also a
    #   part of a part, and the Rede around it is stored (18/89 Schlecht and Groth); fails_when=only the chair's Rednerliste wording
    #   splits, so an Erklärung withholds the Rede it stands in; why_new=new entry kind; seam=reviewed
    def test_a_nested_turn_an_entry_names_is_a_unit_of_its_own(self):
        text = rede('ID1', HIRTE, MAIN + CHAIR + '<p>Herr Kollege.</p>' + HIRTE + '<p>Ich komme zum Ende.</p>'
                    + CHAIR + '<p>Es gibt zwei Wünsche auf Abgabe einer mündlichen Erklärung.</p>' + DEMASI + '<p>Ich stimme zu.</p>'
                    + CHAIR + '<p>Herr Kollege.</p>' + DEMASI + '<p>Das ist mein Grund.</p>'
                    + CHAIR + '<p>Bitte schön, Frau Sitte.</p>' + NEXT + '<p>Ich enthalte mich.</p>')
        self.assertEqual(kinds(parse(text)), ([], []))
        listed = [entry('ID1:3', '11000002', 'nested_rede'), entry('ID1:3', '11000002', 'erklaerung'),
                  entry('ID1:3:3', '11000004', 'nested_rede'), entry('ID1:3:3', '11000004', 'erklaerung')]
        parsed = parse(text, listed)
        self.assertEqual(kinds(parsed), (['ID1'], [('ID1:3', 'erklaerung', None), ('ID1:3:3', 'erklaerung', None)]))
        self.assertEqual([c['text'] for c in top_of(parsed)['contributions']],
                         ['Ich stimme zu.\nDas ist mein Grund.', 'Ich enthalte mich.'])
        self.assertEqual(kinds(parse(text, [listed[0], listed[2]]))[0], ['ID1', 'ID1:3', 'ID1:3:3'])

    # Value: protects=an entry for a nested turn that names no such turn, or another person's, stops the run; fails_when=it is passed
    #   over, or splits off the wrong words; why_new=new entry kind; seam=reviewed
    def test_an_entry_for_a_nested_turn_must_match_the_source(self):
        text = rede('ID1', HIRTE, MAIN + CHAIR + '<p>Bitte.</p>' + DEMASI + REMARK + CHAIR + '<p>Danke.</p>' + HIRTE + '<p>Weiter.</p>')
        for rede_id, redner_id in (('ID1:2', '11000004'), ('ID1:3', '11000001'), ('ID1:4', '11000002'), ('ID9:2', '11000002'), ('ID1:2:1', '11000002')):
            with self.subTest(rede_id=rede_id), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, rede_id):
                parse(text, [entry(rede_id, redner_id, 'nested_rede')])

    # Value: protects=a debate can open with a Rede that only a nested_rede entry splits off; fails_when=mark_nested_reden runs after
    #   split_sections, which then finds no Rede of that id; why_new=the suite stayed green with the two swapped; seam=reviewed
    def test_a_debate_can_open_with_a_nested_turn_an_entry_names(self):
        text = rede('ID1', HIRTE, MAIN + CHAIR + '<p>Wir kommen zum zweiten Punkt. Bitte.</p>' + DEMASI + REMARK)
        nested = entry('ID1:2', '11000002', 'nested_rede')
        section = {**entry('ID1:2', '11000002', 'section'), 'item': 'Tagesordnungspunkt 2', 'begins': 'Wir kommen zum zweiten Punkt.'}
        items = dip.parse_protocol_xml(sitting(text), reviewed=[nested, section])['agenda_items']
        self.assertEqual([[s['rede_id'] for s in item['speeches']] for item in items], [['ID1'], ['ID1:2']])

    # Value: protects=a nested turn's entry stands beside the one that says what it is, once, and names a part; fails_when=the list
    #   refuses the pair, or takes a whole <rede>; why_new=new entry kind; seam=none
    def test_a_nested_turn_and_its_unit_are_two_entries(self):
        nested, unit = entry('ID1:2', '11000002', 'nested_rede', '18/23'), entry('ID1:2', '11000002', 'erklaerung', '18/23')
        reviewed_units.use([nested, unit])
        reviewed_units.use(_support.DEMO_ENTRIES)
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'listed twice'):
            reviewed_units.use([nested, nested])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'names a part'):
            reviewed_units.use([entry('ID1', '11000002', 'nested_rede', '18/23')])

    # Value: protects=the eight mündliche Erklärungen printed inside another's <rede> stay split off as their own speaker's, each at the
    #   place DIP and the Inhaltsverzeichnis print; fails_when=an entry is dropped or names another person, or a place is wrong in `page`
    #   and `dip` alike; why_new=the suite stayed green with 8430C for 8430D; seam=reviewed list
    def test_the_eight_nested_erklaerungen_are_listed_at_their_places(self):
        places = {('18/26', 'ID1802600400:2', '11003839'): '2009B', ('18/89', 'ID1808901500:3', '11004144'): '8430A',
                  ('18/89', 'ID1808901500:3:3', '11004047'): '8430D', ('18/97', 'ID1809705600:2', '11004361'): '9229D',
                  ('18/98', 'ID1809802700:2', '11003867'): '9373A', ('18/112', 'ID1811200600:2', '11004183'): '10704D',
                  ('18/117', 'ID1811702000:2', '11004093'): '11387A', ('18/118', 'ID1811801700:2', '11003602'): '11485D'}
        listed = {kind: {(sitting, e['rede_id'], e['redner_id']): e for sitting, entries in reviewed_units.load().items()
                         for e in entries if e['kind'] == kind} for kind in ('nested_rede', 'page', 'erklaerung')}
        self.assertEqual({unit: listed['page'][unit]['page'] for unit in places if unit in listed['page']}, places)
        for kind in ('nested_rede', 'erklaerung'):
            self.assertEqual([unit for unit in places if unit not in listed[kind]], [], kind)

    # Value: protects=one M<ordinal> can carry the marker's entry and what its Rede is, and nothing else twice; fails_when=#213's § 31
    #   Erklärungen cannot change Kind, or one unit is withheld and typed at once; why_new=new entry kinds; seam=none
    def test_a_loose_marker_and_its_unit_are_two_entries(self):
        loose = {**entry('M1', '11000001', 'loose_rede', '18/23'), 'attach': 'wrap'}
        unit = entry('M1', '11000001', 'erklaerung', '18/23')
        reviewed_units.use([loose, unit])
        reviewed_units.use(_support.DEMO_ENTRIES)
        for repeated in ([loose, loose], [unit, unit], [unit, entry('M1', '11000001', 'withhold', '18/23')]):
            with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'listed twice'):
                reviewed_units.use(repeated)

    # Value: protects=every unit kind but `rede` is a stored Kind with a status and a label; fails_when=a listed kind reaches persist
    #   or a page with no status or wording; why_new=new Kind; seam=none
    def test_every_unit_kind_has_a_status_and_a_label(self):
        for kind in reviewed_units.UNIT_KINDS - {'rede'}:
            self.assertIn(kind, sk.CONTRIBUTION_KINDS)
            self.assertIn(kind, sk.REDE_STATUS)
            self.assertIn(kind, sk.KIND_LABELS)
        self.assertLessEqual(set(sk.DIP_UNIT_KINDS.values()), reviewed_units.UNIT_KINDS)

    # Value: protects=every reading a withhold entry may state (reads_as) has a would_be and a Kind in the parser, and the
    #   parser maps no reading the list refuses; fails_when=a new reading loads and the parse raises KeyError, or the
    #   two vocabularies drift; why_new=reads_as; seam=none
    def test_every_withhold_reading_has_a_would_be(self):
        self.assertEqual(set(dip.WITHHOLD_READING), reviewed_units.WITHHOLD_READINGS)

    # Value: protects=the architecture docs name every Kind the contributions table holds; fails_when=a new Kind ships and the docs
    #   still list the old set (erklaerung and ansprache were missing, TODOS item 10); why_new=hand-synced list; seam=none
    def test_the_architecture_docs_name_every_kind(self):
        for name in ('architecture.json', 'architecture.html'):
            text = (_support.ROOT / 'docs' / name).read_text(encoding='utf-8')
            for kind in (sk.KURZINTERVENTION, sk.ERWIDERUNG, sk.ERKLAERUNG, sk.ZWISCHENFRAGE, sk.ZU_PROTOKOLL, sk.ANSPRACHE):
                with self.subTest(name=name, kind=kind):
                    self.assertIn(kind if kind in ('zu_protokoll', 'erklaerung', 'ansprache') else kind.capitalize(), text)



def read(rede_id, redner_id, reading):
    """A withhold entry that states what the unit is (``reads_as``)."""
    return {**entry(rede_id, redner_id, 'withhold'), 'reads_as': reading}


def withheld_ids(parsed):
    return [w['rede_id'] for w in top_of(parsed)['withheld']]


class ReadUnitTests(unittest.TestCase):
    """A withhold or erase entry's reading (``reads_as``) is applied before classification, so the neighbouring
    units are labelled as they are around a listed unit (TODOS.md "reads_as: what the review of 2026-11-30 leaves
    open", item 1)."""

    # Value: protects=a `rede` reading makes the next unit read as it does after a `rede` unit-kind entry; fails_when=the
    #   reading is applied after classification, so the main Redner's next Rede stays an Erwiderung to the unit the
    #   reading says is a Rede (the 21/66 fixture's ID216604800); why_new=item 1; seam=reviewed
    def test_a_rede_reading_overrules_the_wording(self):
        granted = body('Zu einer Kurzintervention erhält Herr De Masi das Wort.')
        self.assertEqual(kinds(parse(granted))[1], [('ID2', 'kurzintervention', 'ID1'), ('ID3', 'erwiderung', 'ID1')])
        parsed = parse(granted, [read('ID2', '11000002', 'rede')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID3', 'ID4'], []))
        self.assertEqual(withheld_ids(parsed), ['ID2'])

    # Value: protects=a read Kurzintervention takes its place as a listed one does: the main Redner's reply needs an entry
    #   or a reading of its own (the 20/210 rule), and with one it is the Erwiderung to the Rede the Kurzintervention
    #   answers; fails_when=the reply stays a Rede in silence; why_new=item 1; seam=reviewed
    def test_a_kurzintervention_reading_takes_its_place(self):
        reading = read('ID2', '11000002', 'kurzintervention')
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, r'19/1 T1 ID3 .*list it as erwiderung or rede'):
            parse(body(), [reading])
        parsed = parse(body(), [reading, entry('ID3', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID4'], [('ID3', 'erwiderung', 'ID1')]))
        parsed = parse(body(), [reading, read('ID3', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID4'], []))
        self.assertEqual(withheld_ids(parsed), ['ID2', 'ID3'])

    # Value: protects=a read Erwiderung joins the parent rewrite as a listed one does, so the Kurzintervention before it
    #   names the answering Redner's own Rede (19/3, 19/61); fails_when=it names the Rede in between; why_new=item 1;
    #   seam=reviewed
    def test_an_erwiderung_reading_joins_the_parent_rewrite(self):
        text = (rede('ID1', HIRTE, MAIN) + rede('ID2', NEXT, MAIN) + rede('ID3', DEMASI, REMARK) + rede('ID4', HIRTE, REMARK)
                + rede('ID5', MAIER, MAIN))
        parsed = parse(text, [entry('ID3', '11000002', 'kurzintervention'), read('ID4', '11000001', 'erwiderung')])
        self.assertEqual(kinds(parsed), (['ID1', 'ID2', 'ID5'], [('ID3', 'kurzintervention', 'ID1')]))

    # Value: protects=in a Befragung a read Erklärung before the first Frage leaves the opening reports open, as a listed
    #   one does; fails_when=the Erklärung is taken for a Frage and the minister's next report is stored as a
    #   befragung_antwort (Codex's reproduction, item 1); why_new=item 1; seam=reviewed
    def test_an_erklaerung_reading_in_a_befragung_leaves_the_opening_report(self):
        minister = redner('11000009', 'Heil', role='Bundesminister für Arbeit und Soziales', first='Hubertus',
                          printed='Hubertus Heil, Bundesminister für Arbeit und Soziales:')
        text = rede('ID1', minister, MAIN) + rede('ID2', DEMASI, REMARK) + rede('ID3', minister, MAIN) + rede('ID4', HIRTE, '<p>Was tun Sie?</p>')
        parsed = parse(text, [read('ID2', '11000002', 'erklaerung')], heading='Befragung der Bundesregierung')
        self.assertEqual(kinds(parsed), (['ID1', 'ID3'], [('ID4', sk.BEFRAGUNG_FRAGE, None)]))

    # Value: protects=a Zwischenfrage or own-words reading leaves the running state alone, as a presidium <rede> does, so
    #   a Kurzintervention the chair grants after it answers the Rede before it; fails_when=the read unit becomes the
    #   Rede the Kurzintervention answers; why_new=item 1; seam=reviewed
    def test_a_zwischenfrage_or_own_words_reading_leaves_the_state_alone(self):
        grant = CHAIR + '<p>Zu einer Kurzintervention erhält Dr. Lothar Maier das Wort.</p>'
        for reading, owner, redner_id in (('zwischenfrage', DEMASI, '11000002'), ('own_words', HIRTE, '11000001')):
            text = rede('ID1', HIRTE, MAIN) + rede('ID2', owner, '<p>Ist Ihnen das bekannt?</p>' + grant) + rede('ID3', MAIER, REMARK)
            with self.subTest(reading):
                self.assertEqual(kinds(parse(text))[1], [('ID3', 'kurzintervention', 'ID2')])
                parsed = parse(text, [read('ID2', redner_id, reading)])
                self.assertEqual(kinds(parsed), (['ID1'], [('ID3', 'kurzintervention', 'ID1')]))
                self.assertEqual(withheld_ids(parsed), ['ID2'])
        # Value: protects=between a Kurzintervention and its reply such a unit leaves the open run open: the main
        #   Redner's reply still needs an entry (the 20/210 rule), and a listed Erwiderung still names its Redner's own
        #   Rede as the Kurzintervention's parent (19/3, 19/61); fails_when=the read unit takes the listed path and ends
        #   the run (`previous` set to it), or the parent rewrite counts it as a break; why_new=the rows above put it
        #   before the Kurzintervention only; seam=reviewed
        for reading, owner, redner_id in (('zwischenfrage', MAIER, '11000003'), ('own_words', NEXT, '11000004')):
            def run(reply):
                return (rede('ID1', HIRTE, MAIN) + rede('ID2', NEXT, MAIN) + rede('ID3', DEMASI, REMARK)
                        + rede('ID4', owner, '<p>Ist Ihnen das bekannt?</p>') + rede('ID5', reply, REMARK))
            listed = [entry('ID3', '11000002', 'kurzintervention'), read('ID4', redner_id, reading)]
            with self.subTest(reading, between='kurzintervention and reply'):
                parsed = parse(run(HIRTE), listed + [entry('ID5', '11000001', 'erwiderung')])
                self.assertEqual(kinds(parsed), (['ID1', 'ID2'], [('ID3', 'kurzintervention', 'ID1'), ('ID5', 'erwiderung', 'ID1')]))
                with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, r'19/1 T1 ID5 .*list it as erwiderung or rede'):
                    parse(run(NEXT), listed)

    # Value: protects=a Zwischenfrage or own-words reading uses up the chair text before it, because the grant there
    #   introduced the read unit: only the chair text after it reaches the next <rede>, so an ordinary Rede after a read
    #   unit stays a Rede; fails_when=the grant before the read unit is used again and the next Rede becomes a
    #   Kurzintervention (Codex's reproduction, TODOS item 9a); why_new=item 9a; seam=reviewed
    def test_a_zwischenfrage_or_own_words_reading_uses_up_the_grant_before_it(self):
        grant = CHAIR + '<p>Zu einer Kurzintervention erhält Herr De Masi das Wort.</p>'
        for reading, owner, redner_id in (('zwischenfrage', DEMASI, '11000002'), ('own_words', HIRTE, '11000001')):
            text = rede('ID1', HIRTE, MAIN + grant) + rede('ID2', owner, REMARK) + rede('ID3', NEXT, MAIN)
            with self.subTest(reading):
                self.assertEqual(kinds(parse(text)), (['ID1', 'ID3'], [('ID2', 'kurzintervention', 'ID1')]))
                parsed = parse(text, [read('ID2', redner_id, reading)])
                self.assertEqual(kinds(parsed), (['ID1', 'ID3'], []))
                self.assertEqual(withheld_ids(parsed), ['ID2'])

    # Value: protects=a reading in a Fragestunde TOP (or the merged Befragung/Fragestunde heading of 20/136) stops the run
    #   before classification, as no entry needs one there yet; fails_when=a reading is applied to a turn
    #   fragestunde_turns reads; why_new=item 1 ("Fragestunde TOPs have no guard like the Befragung one"); seam=reviewed
    def test_a_reading_in_a_fragestunde_is_refused_before_classification(self):
        text = rede('ID1', HIRTE, MAIN) + rede('ID2', DEMASI, REMARK)
        for heading in ('Fragestunde', 'Befragung der Bundesregierung Fragestunde'):
            for reading in ('rede', 'erklaerung'):
                with self.subTest(heading=heading, reading=reading), \
                        mock.patch.object(sk, 'classify_reden', side_effect=AssertionError('classified')), \
                        self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, r'19/1 ID2 stands in a Fragestunde'):
                    parse(text, [read('ID2', '11000002', reading)], heading=heading)

    # Value: protects=the oath and election-acceptance guard runs on every read unit, not only one the parser labels a
    #   Rede, so a reading cannot settle what ADR 0004 says must be reviewed (owner decision A3, 2026-12-09);
    #   fails_when=a read unit's label hides an oath answer from procedural_candidate; why_new=item 1; seam=reviewed
    def test_a_read_unit_keeps_the_procedural_guard(self):
        text = (rede('ID1', HIRTE, MAIN + CHAIR + '<p>Zu einer Kurzintervention erhält Herr De Masi das Wort.</p>')
                + rede('ID2', DEMASI, '<p>Ich schwöre es, so wahr mir Gott helfe.</p>') + rede('ID3', NEXT, MAIN))
        self.assertEqual(kinds(parse(text))[1], [('ID2', 'kurzintervention', 'ID1')])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'procedural or presidium unit'):
            parse(text, [read('ID2', '11000002', 'erwiderung')])

    # Value: protects=every reading takes one path through classify_reden: a unit kind's (the listed path) or the one
    #   that leaves the state alone; fails_when=a reading is added to WITHHOLD_READINGS and neither path knows it;
    #   why_new=hand-synced list; seam=none
    def test_every_reading_takes_one_path(self):
        self.assertEqual(reviewed_units.UNIT_KINDS | sk.READ_PASSED_OVER, reviewed_units.WITHHOLD_READINGS)
        self.assertFalse(reviewed_units.UNIT_KINDS & sk.READ_PASSED_OVER)


class DelegatedReplyRefusalTests(unittest.TestCase):
    """The refusal of an unlisted reply says who answers: the main Redner, or another Abgeordnete the chair lets answer."""

    def classify(self, delegated=True, delegate_rede=''):
        """A listed Kurzintervention ID2 on ID1, answered by Maier. With ``delegated``, ID1's Redner asks for that and the
        chair agrees; ``delegate_rede`` stands before ID1."""
        consent = '<p>Sind Sie einverstanden, dass der Abgeordnete Maier antwortet? – Gut.</p>' if delegated else ''
        ki = rede('ID2', DEMASI, REMARK + HIRTE + '<p>Darf auch Herr Maier antworten?</p>' + CHAIR + consent)
        top = dip.ET.fromstring('<tagesordnungspunkt top-id="T1">' + delegate_rede
                                + rede('ID1', HIRTE, MAIN + CHAIR + '<p>Herr De Masi, bitte.</p>')
                                + ki + rede('ID3', MAIER, REMARK) + '</tagesordnungspunkt>')
        top.find("rede[@id='ID2']").set('listed_unit', 'kurzintervention')
        return sk.classify_reden(top, frozenset(), sitting='19/1')

    def refusal(self, **kwargs):
        with self.assertRaises(reviewed_units.ReviewedUnitsError) as caught:
            self.classify(**kwargs)
        return str(caught.exception)

    # Value: protects=the refusal of a delegated reply says it is one and what to list; fails_when=it says the main Redner answers,
    #   which sends the reviewer to the wrong person; why_new=TODOS item 15 (b); seam=reviewed
    def test_a_delegated_reply_is_named_as_one(self):
        message = self.refusal()
        self.assertRegex(message, r'^scripts/reviewed_units\.json: 19/1 T1 ID3 \(Redner-ID 11000003\): a delegated reply.*'
                                  r'list it as erwiderung or rede')
        self.assertNotIn('the main Redner answers', message)
        # Without the chair's consent it is no reply at all, so the refusal above came from the delegated path.
        self.classify(delegated=False)

    # Value: protects=where the delegate already holds a Rede of the agenda item, the refusal does not advise an entry that would
    #   silently give the reply and the Kurzintervention that Rede as parent, and says the error stops the whole run, unless an
    #   online build can keep a cached report; fails_when=it advises erwiderung or rede there, or tells the reviewer to leave the sitting refused; why_new=plan
    #   review D4, TODOS "Turns DIP types otherwise" item 15 (advice); seam=reviewed
    def test_a_delegate_with_an_earlier_rede_gets_no_erwiderung_advice(self):
        message = self.refusal(delegate_rede=rede('ID0', MAIER, MAIN))
        self.assertRegex(message, r'ID3 \(Redner-ID 11000003\): a delegated reply.*already holds Rede ID0.*'
                                  r'no entry can record it yet.*record the case in TODOS\.md.*stops the whole run, except an online build that has a cached report')
        self.assertNotIn('list it as erwiderung or rede', message)
        self.assertNotIn('leave the sitting refused', message)


class WithholdOneTests(unittest.TestCase):
    """The D6 check (scripts/check_withhold_one.py) parses with every reviewed entry of the sitting."""

    def check(self, text, entries):
        import check_withhold_one
        reviewed_units.use(list(entries))
        try:
            return check_withhold_one.check_sitting(sitting(text))
        finally:
            reviewed_units.use(_support.DEMO_ENTRIES)

    # Value: protects=the exchange picks reach a listed Kurzintervention and the Erwiderung it makes, and withholding a listed unit
    #   leaves the rest as it was; fails_when=the check parses without unit entries and never withholds a listed one (TODOS item 10);
    #   why_new=TODOS items 10 and 11; seam=reviewed
    def test_the_exchange_picks_reach_listed_units(self):
        result = self.check(body(), [entry('ID2', '11000002', 'kurzintervention'), entry('ID3', '11000001', 'erwiderung')])
        self.assertEqual(result['exchange-kurzintervention'], {'withheld': 1, 'problems': []})
        self.assertEqual(result['exchange-erwiderung'], {'withheld': 1, 'problems': []})

    # Value: protects=a Rede joined from two printed parts is withheld whole, its joined-away part appearing nowhere; fails_when=the
    #   check withholds the parts singly and never a joined one (TODOS item 11); why_new=plan review R2; seam=reviewed
    def test_a_joined_rede_is_withheld_whole(self):
        result = self.check(OwnWordsTests().two(), [OwnWordsTests.ENTRY])
        self.assertEqual(result['joined-target'], {'withheld': 1, 'problems': []})


class WithholdOneJoinRoundTests(unittest.TestCase):
    """A TOP with more than one joined Rede: the D6 check takes each in a round of its own."""

    # Value: protects=each further join of one TOP is withheld in a round of its own, and no round runs past the last; fails_when=
    #   _pick_sets stops at PICK_SETS, or picks gives every joined-target round the TOP's first join, which check_sitting's
    #   results alone cannot show; why_new=TODOS item 12 (ship review of the guard cleanup, 2026-11-28); seam=reviewed
    def test_each_further_join_gets_its_own_round(self):
        import check_withhold_one

        def rest(owner):
            return '<p>Ja, gerne.</p>' + DEMASI + '<p>Ist Ihnen das bekannt?</p>' + owner + '<p>Ja. Und damit zum Schluss.</p>'

        joins = ''.join(rede(f'ID{n}', o, MAIN + OwnWordsTests.ASKED) + rede(f'ID{n + 1}', o, rest(o))
                        for n, o in ((1, NEXT), (3, HIRTE), (5, MAIER)))
        # A first TOP without a join: the rounds count the joins of any TOP, not of the first.
        first_top = '<tagesordnungspunkt top-id="T0"><p klasse="T_NaS">Wahl</p>' + rede('ID9', HIRTE, MAIN) + '</tagesordnungspunkt>'
        xml = sitting(joins).replace('<tagesordnungspunkt', first_top + '<tagesordnungspunkt', 1)
        entries = [own_words('ID2', '11000004'), own_words('ID4', '11000001'), own_words('ID6', '11000003')]
        reviewed_units.use(entries)
        try:
            result = check_withhold_one.check_sitting(xml)
        finally:
            reviewed_units.use(_support.DEMO_ENTRIES)
        for name in ('joined-target', 'joined-target-2', 'joined-target-3'):
            with self.subTest(name):
                self.assertEqual(result[name], {'withheld': 1, 'problems': []})
        self.assertNotIn('joined-target-4', result)
        base = dip.parse_protocol_xml(xml, reviewed=entries)
        self.assertEqual([check_withhold_one.picks(base['agenda_items'][1], name)
                          for name in ('joined-target', 'joined-target-2', 'joined-target-3', 'joined-target-4')],
                         ['ID1', 'ID3', 'ID5', None])


def activity(art, name, page):
    return {'aktivitaetsart': art, 'titel': f'{name}, MdB, SPD', 'fundstelle': {'seite': page}}


def speech(rede_id, last, page=100, quadrant='A', first=None, redner='11000004', display=None):
    return {'rede_id': rede_id, 'speaker': {'last_name': last, 'first_name': first, 'xml_redner_id': redner,
                                            'display_name': last if display is None else display},
            'source_page': {'page': page, 'quadrant': quadrant}}


def contribution(rede_id, kind, last, page=100, quadrant='A', first=None, display=None):
    return {**speech(rede_id, last, page, quadrant, first, display=display), 'kind': kind}


def report(activities, speeches, number='21/900', contributions=(), formats=()):
    return {'protocol': {'dokumentnummer': number}, 'api_records': {'aktivitaeten': activities},
            'agenda_items': [{'xml_speakers': speeches, 'xml_contributions': list(contributions),
                              'question_formats': list(formats)}]}


def named(rows):
    return [(row['rede_id'], row['problem']) for row in rows]


def where(row):
    """A row's ``dip_at`` as (Kind, page) pairs, or None."""
    return None if row['dip_at'] is None else [(place['kind'], place['page']) for place in row['dip_at']]


def store_holding(path, *numbers):
    """A store at ``path`` that holds the sittings ``numbers``: the ``protocols`` table, which is all check 7 reads of
    it. Replaces the file, so a step of a test can change what the store holds."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE protocols (id TEXT, document_number TEXT)')
    conn.executemany('INSERT INTO protocols VALUES (?, ?)', [(number, number) for number in numbers])
    conn.commit()
    conn.close()
    return path


class DipTypedRedenTests(unittest.TestCase):
    # Value: protects=a stored Rede DIP types as a Kurzintervention, Erwiderung or Erklärung at its place is named, through a Wahlkreis
    #   in brackets and a dropped accent; fails_when=the match misses it (18/203 Dağdelen); why_new=new guard; seam=none
    def test_names_a_rede_dip_types_otherwise(self):
        for art, kind in sk.DIP_UNIT_KINDS.items():
            [row] = sk.dip_typed_reden(report([activity(art, 'Sevim Dagdelen (Bochum)', '100A')], [speech('ID1', 'Dağdelen')]))
            self.assertEqual((row['rede_id'], row['page'], row['dip']), ('ID1', '100A', [kind]))

    # Value: protects=no false alarm where DIP also lists the Rede, where the person differs, where DIP's type stays a Rede, or where
    #   the list says Rede; fails_when=a release stops on a correct store; why_new=new guard; seam=none
    def test_stays_silent_where_dip_explains_the_rede(self):
        kurz = activity('Kurzintervention', 'Petra Sitte', '100A')
        for name, activities, speeches, listed in (
            ('DIP lists the Rede too', [kurz, activity('Rede', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')], ()),
            ('another person', [kurz], [speech('ID1', 'Pau')], ()),
            ('Geschäftsordnung stays a Rede', [activity('Zur Geschäftsordnung BT', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')], ()),
            ('listed as a Rede', [kurz], [speech('ID1', 'Sitte')], {'ID1'}),
            ('nothing stored, nothing in DIP (20/5)', None, [], ()),
        ):
            with self.subTest(name):
                self.assertEqual(sk.dip_typed_reden(report(activities, speeches), listed), [])

    # Value: protects=two stored Reden of one person at one place, of which DIP explains one, are both named; fails_when=the extra one
    #   hides behind the other; why_new=new guard; seam=none
    def test_names_both_candidates_of_one_place(self):
        rows = sk.dip_typed_reden(report(
            [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A')],
            [speech('ID1', 'Sitte'), speech('ID2', 'Sitte')]))
        self.assertEqual([row['rede_id'] for row in rows], ['ID1', 'ID2'])

    # Value: protects=one DIP Aktivität explains one stored unit, however the person's given name is printed; fails_when=a Rede
    #   printing "Petra" and one printing no given name each take DIP's single Rede and a Kurzintervention passes; why_new=Codex
    #   (ship, 2026-11-28); seam=none
    def test_one_aktivitaet_explains_one_unit_across_name_variants(self):
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A')]
        rows = sk.dip_typed_reden(report(dip, [speech('ID1', 'Sitte', first='Petra'), speech('ID2', 'Sitte')]))
        self.assertEqual(named(rows), [('ID1', 'dip_types_otherwise'), ('ID2', 'dip_types_otherwise')])
        # A namesake's Rede at the same place is not named for Petra's Kurzintervention.
        dip = [activity('Rede', 'Hans Sitte', '100A'), activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A')]
        rows = sk.dip_typed_reden(report(dip, [speech('ID1', 'Sitte', first='Hans'), speech('ID2', 'Sitte', first='Petra'),
                                               speech('ID3', 'Sitte', first='Petra')]))
        self.assertEqual(named(rows), [('ID2', 'dip_types_otherwise'), ('ID3', 'dip_types_otherwise')])

    # Value: protects=only an oral Kind DIP gives explains a stored Kurzintervention, Erwiderung or Erklärung; fails_when=the person's
    #   Rede zu Protokoll at the place clears a Beitrag DIP types "Rede"; why_new=Codex (ship, 2026-11-28); seam=none
    def test_a_written_aktivitaet_explains_no_oral_beitrag(self):
        stored = [contribution('ID3', sk.KURZINTERVENTION, 'Sitte'), contribution('ID4', sk.ZU_PROTOKOLL, 'Sitte')]
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Rede (zu Protokoll gegeben)', 'Petra Sitte', '100A')]
        self.assertEqual(named(sk.dip_typed_reden(report(dip, [], contributions=stored))), [('ID3', 'dip_types_rede')])

    # Value: protects=only DIP types stored as Reden explain a stored Rede; fails_when=a Zwischenfrage, Frage or written § 31
    #   Erklärung of the person at the place hides a Kurzintervention stored as a Rede; why_new=TODOS item 7 (review 2026-11-23); seam=none
    def test_only_types_stored_as_reden_explain_a_rede(self):
        for art in ('Zwischenfrage', 'Frage', 'Antwort', 'Zusatzfrage', 'Schriftliche Erklärung gem. § 31 Geschäftsordnung BT'):
            with self.subTest(art):
                rows = sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A'), activity(art, 'Petra Sitte', '100A')],
                                                 [speech('ID1', 'Sitte')]))
                self.assertEqual(named(rows), [('ID1', 'dip_types_otherwise')])
        for art in ('Zur Geschäftsordnung BT', 'Einleitende Ausführungen und Beantwortung', 'Berichterstattung',
                    'Erklärung zum Vermittlungsverfahren (§ 90 GO-BT, § 10 GO-VermA)'):
            with self.subTest(art):
                self.assertEqual(sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A'),
                                                            activity(art, 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')])), [])

    # Value: protects=a Rede listed as `rede` uses up one explaining Aktivität and is never named, every other Rede of the place
    #   still is; fails_when=listing one silences the other, or a listed Rede lets a Kurzintervention at its place pass;
    #   why_new=TODOS item 7; seam=reviewed
    def test_a_listed_rede_uses_up_its_place(self):
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A')]
        two = [speech('ID1', 'Sitte'), speech('ID2', 'Sitte')]
        self.assertEqual(named(sk.dip_typed_reden(report(dip, two), {'ID1'})), [('ID2', 'dip_types_otherwise')])
        self.assertEqual(sk.dip_typed_reden(report(dip, two), {'ID1', 'ID2'}), [])
        self.assertEqual(named(sk.dip_typed_reden(report(dip[1:] * 2, two), {'ID1'})), [('ID2', 'dip_types_otherwise')])

    # Value: protects=a Rede DIP gives zu Protokoll is named as zu_protokoll; fails_when=18/46's two Reden zu Protokoll go unseen;
    #   why_new=TODOS item 7 (/ship review 2026-11-23); seam=none
    def test_a_rede_dip_gives_zu_protokoll(self):
        for art in ('Rede (zu Protokoll gegeben)', 'Berichterstattung (zu Protokoll gegeben)'):
            with self.subTest(art):
                [row] = sk.dip_typed_reden(report([activity(art, 'Christina Jantz', '100A')], [speech('ID1', 'Jantz')]))
                self.assertEqual(row['dip'], ['zu_protokoll'])

    # Value: protects=a Befragung unit DIP types as an Erklärung is named, with `erklaerung` as the only entry offered, and Frage or
    #   Antwort explain it; fails_when=19/191 and 20/105 go unseen again, or the refusal offers a `rede` entry the parser refuses;
    #   why_new=TODOS item 7, plan review R3; seam=none
    def test_a_befragung_unit_dip_types_as_an_erklaerung(self):
        erklaerung = activity('Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT', 'Petra Sitte', '100A')
        frage = [contribution('ID5', sk.BEFRAGUNG_FRAGE, 'Sitte')]
        other = activity('Frage', 'Hans Meier', '200A')  # the sitting is indexed
        [row] = sk.dip_typed_reden(report([erklaerung, other], [], contributions=frage, formats=['befragung']))
        self.assertEqual((row['rede_id'], row['stored'], row['dip']), ('ID5', sk.BEFRAGUNG_FRAGE, ['erklaerung']))
        self.assertIn('erklaerung', row['remedy'])
        self.assertNotIn('or as rede', row['remedy'])
        self.assertIn('no entry yet confirms', row['remedy'])
        self.assertEqual(sk.dip_typed_reden(report([erklaerung, activity('Frage', 'Petra Sitte', '100A')], [], contributions=frage,
                                                   formats=['befragung'])), [])
        self.assertEqual(sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A'), other], [], contributions=frage,
                                                   formats=['befragung'])), [])
        # A Rede in a Befragung TOP takes no `rede` entry either.
        [row] = sk.dip_typed_reden(report([erklaerung], [speech('ID1', 'Sitte')], formats=['befragung']))
        self.assertIn('no entry yet confirms', row['remedy'])

    # Value: protects=a Rede whose XML prints no <nachname> is matched by its shown name, and one with no name at all by its place;
    #   fails_when=19/69 and six other Reden are skipped; why_new=TODOS item 7 (/ship review 2026-11-23); seam=none
    def test_a_rede_without_a_printed_surname(self):
        kurz = activity('Kurzintervention', 'Petra Sitte', '100A')
        shown = speech('ID1', None, display='Petra Sitte')
        self.assertEqual(named(sk.dip_typed_reden(report([kurz], [shown]))), [('ID1', 'dip_types_otherwise')])
        nameless = speech('ID1', None, display='Dr. h. c.')
        self.assertEqual(named(sk.dip_typed_reden(report([kurz], [nameless]))), [('ID1', 'dip_types_otherwise')])
        self.assertEqual(sk.dip_typed_reden(report([kurz, activity('Rede', 'Hans Meier', '100A')], [nameless])), [])

    # Value: protects=a namesake's Aktivität neither explains nor names a Rede where both print a given name, as census.py compares;
    #   fails_when=Heinz Wiese's Rede hides Dirk Wiese's Kurzintervention, or Heinz's Kurzintervention names Dirk's Rede (PR 214);
    #   why_new=TODOS item 7; seam=none
    def test_a_namesake_is_another_person(self):
        dirk = [speech('ID1', 'Wiese', first='Dirk')]
        self.assertEqual(named(sk.dip_typed_reden(report([activity('Rede', 'Heinz Wiese (Ehingen)', '100A'),
                                                          activity('Kurzintervention', 'Dirk Wiese', '100A')], dirk))),
                         [('ID1', 'dip_types_otherwise')])
        self.assertEqual(sk.dip_typed_reden(report([activity('Kurzintervention', 'Heinz Wiese', '100A')], dirk)), [])
        self.assertEqual(named(sk.dip_typed_reden(report([activity('Kurzintervention', 'Dr. Dirk Wiese', '100A')], dirk))),
                         [('ID1', 'dip_types_otherwise')])

    # Value: protects=a sitting with more stored units than DIP Aktivitäten (none at all included) is refused as unchecked, also
    #   where it holds no Rede; fails_when=a sitting DIP has not indexed passes in silence; why_new=TODOS item 7, plan review R1; seam=none
    def test_a_sitting_dip_has_not_indexed_is_unchecked(self):
        for name, activities, speeches, contributions in (
                ('no Aktivitäten', None, [speech('ID1', 'Sitte')], ()),
                ('fewer than Reden', [activity('Rede', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte'), speech('ID2', 'Pau')], ()),
                ('only a Kurzintervention', [], [], [contribution('ID3', sk.KURZINTERVENTION, 'Sitte')])):
            with self.subTest(name):
                [row] = sk.dip_typed_reden(report(activities, speeches, contributions=contributions))
                self.assertEqual((row['rede_id'], row['problem']), (None, 'unchecked'))
        # DIP lists a Befragung's turns sparsely (20/140: 118 turns, 105 Aktivitäten; 20/10: 60 and 16), so its turns need one
        # Aktivität of a Befragung type, not one each.
        turns = [contribution(f'ID{n}', sk.BEFRAGUNG_FRAGE, 'Sitte', 100 + n) for n in range(3)]
        self.assertEqual(sk.dip_typed_reden(report([activity('Frage', 'Petra Sitte', '100A')], [], contributions=turns,
                                                   formats=['befragung'])), [])
        [row] = sk.dip_typed_reden(report([activity('Rede', 'Hans Meier', '200A')] * 3, [], contributions=turns, formats=['befragung']))
        self.assertEqual(row['problem'], 'unchecked')

    # Value: protects=a stored Kurzintervention, Erwiderung or Erklärung DIP types "Rede" at its place is named, and an entry of any
    #   unit kind clears it; fails_when=a Rede stored as a Beitrag loses its count unseen; why_new=TODOS item 7; seam=reviewed
    def test_a_beitrag_dip_types_as_a_rede(self):
        rede_act = activity('Rede', 'Petra Sitte', '100A')
        for kind in (sk.KURZINTERVENTION, sk.ERWIDERUNG, sk.ERKLAERUNG):
            with self.subTest(kind):
                [row] = sk.dip_typed_reden(report([rede_act], [], contributions=[contribution('ID3', kind, 'Sitte')]))
                self.assertEqual((row['rede_id'], row['problem'], row['stored'], row['dip']), ('ID3', 'dip_types_rede', kind, ['rede']))
                self.assertIn(f'or as {kind}', row['remedy'])
                self.assertEqual(sk.dip_typed_reden(report([rede_act], [], contributions=[contribution('ID3', kind, 'Sitte')]), {'ID3'}), [])
        both = [rede_act, activity('Kurzintervention', 'Petra Sitte', '100A')]
        self.assertEqual(sk.dip_typed_reden(report(both, [speech('ID1', 'Sitte')],
                                                   contributions=[contribution('ID3', sk.KURZINTERVENTION, 'Sitte')])), [])
        self.assertEqual(sk.dip_typed_reden(report([rede_act], [], contributions=[contribution('nested:ID1:2', sk.ZWISCHENFRAGE, 'Sitte')])), [])

    # Value: protects=the entry the remedy offers for a Beitrag DIP calls a Rede is one the parser accepts and leaves the Kind as it
    #   is; fails_when=confirming 19/165 Bystron's Kurzintervention stops the run or moves it; why_new=new remedy; seam=reviewed
    def test_an_entry_confirming_the_rules_kind_changes_nothing(self):
        granted = body('Zu einer Kurzintervention erhält Herr De Masi das Wort.')
        self.assertEqual(kinds(parse(granted, [entry('ID2', '11000002', 'kurzintervention'), entry('ID3', '11000001', 'erwiderung')])),
                         kinds(parse(granted)))

    # Value: protects=the refusal names each row with what an entry can say for it; fails_when=a reader is told to list a `rede`
    #   entry the parser refuses (a speaker without a Bundestag Redner-ID); why_new=TODOS item 7; seam=none
    def test_the_refusal_says_what_can_be_listed(self):
        [row] = sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A')], [speech('N1', 'Sitte', redner=None)]))
        self.assertIn('no Bundestag Redner-ID', row['remedy'])
        entries = [{'report': report([activity('Kurzintervention', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')])}]
        with self.assertRaisesRegex(RuntimeError, r'21/900 ID1 \(kurzintervention\): list it as kurzintervention, or as rede'):
            build.refuse_release_with_unlisted_dip_typed_reden('2026.12.01', entries)

    # Value: protects=a tagged export refuses such a Rede naming it, a local build does not, and a `rede` entry clears it;
    #   fails_when=a release ships a Kurzintervention counted as a Rede; why_new=new guard; seam=reviewed
    def test_a_release_export_refuses_and_a_rede_entry_clears(self):
        entries = [{'report': report([activity('Erwiderung', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')])}]
        with self.assertRaisesRegex(RuntimeError, r'21/900 ID1 \(erwiderung\)'):
            build.refuse_release_with_unlisted_dip_typed_reden('2026.12.01', entries)
        build.refuse_release_with_unlisted_dip_typed_reden('local', entries)
        reviewed_units.use([entry('ID1', '11000004', 'rede', '21/900')])
        try:
            build.refuse_release_with_unlisted_dip_typed_reden('2026.12.01', entries)
        finally:
            reviewed_units.use(_support.DEMO_ENTRIES)

    # Value: protects=the diagnostics file and the store gate name the same rows from the cached reports; fails_when=either reads
    #   something else or skips a report; why_new=new guard; seam=none
    def test_diagnostics_and_gate_name_the_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            found = report([activity('Erwiderung', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')])
            (data / 'plenarprotokoll-21-900.json').write_text(json.dumps(found), encoding='utf-8')
            (data / 'plenarprotokoll-catalog.json').write_text('{}', encoding='utf-8')
            audit = build.write_classification_diagnostics(Path(tmp), [{'report': found}])
            self.assertEqual([row['rede_id'] for row in audit['reden_dip_types_otherwise']], ['ID1'])
            store = store_holding(Path(tmp) / 'store.sqlite', '21/900')
            self.assertEqual(gate.dip_typed_check(Path(tmp), store),
                             {'reports': 1, 'rows': audit['reden_dip_types_otherwise'], 'problems': []})

    # Value: protects=the gate reads only the reports the store holds, and a run that reads none fails; fails_when=an excluded
    #   sitting's report fails the gate, a report of a sitting the store does not hold is read, or goes unnamed, or an empty directory passes
    #   check 7; why_new=TODOS item 7 and "Cut rule 4 and gate check 8" item 12; seam=none
    def test_the_gate_reads_the_stored_sittings_and_fails_on_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            store = Path(tmp) / 'store.sqlite'
            store_holding(store)
            self.assertEqual(gate.dip_typed_check(Path(tmp), store), {'reports': 0, 'rows': [], 'problems': []})
            self.assertFalse(gate.dip_typed_check_passes(gate.dip_typed_check(Path(tmp), store)))
            found = report([activity('Erwiderung', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')], number='18/20')
            (data / 'plenarprotokoll-18-20.json').write_text(json.dumps(found), encoding='utf-8')
            (data / 'plenarprotokoll-catalog.json').write_text('{}', encoding='utf-8')
            # The store does not hold 18/20: its report is not read, but named.
            unstored = gate.dip_typed_check(Path(tmp), store)
            self.assertEqual((unstored['reports'], unstored['rows']), (0, []))
            self.assertEqual(len(unstored['problems']), 1)
            self.assertIn('plenarprotokoll-18-20.json: a cached report of 18/20, a sitting the store does not hold', unstored['problems'][0])
            store_holding(store, '18/20')
            self.assertEqual(len(gate.dip_typed_check(Path(tmp), store)['rows']), 1)
            (data / 'coverage-exclusions.json').write_text(json.dumps({'exclusions': [
                {'document_number': '18/20', 'reason': 'source_defect', 'reason_detail': 'test'}]}), encoding='utf-8')
            self.assertEqual(gate.dip_typed_check(Path(tmp), store), {'reports': 0, 'rows': [], 'problems': []})
            clean = report([activity('Rede', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')], number='21/900')
            (data / 'plenarprotokoll-21-900.json').write_text(json.dumps(clean), encoding='utf-8')
            store_holding(store, '18/20', '21/900')
            self.assertTrue(gate.dip_typed_check_passes(gate.dip_typed_check(Path(tmp), store)))


class DipTypedGuardGapTests(unittest.TestCase):
    """Branches of the DIP guard, and the store gate's use of it, that ``DipTypedRedenTests`` leaves open."""

    # Value: protects=a release refusal prints a sitting DIP has not indexed as "unchecked" with its counts; fails_when=the row is
    #   labelled with the Rede form, which reads its missing rede_id as "None ()"; why_new=TODOS item 12; seam=reviewed
    def test_a_release_refusal_prints_an_unindexed_sitting_as_unchecked(self):
        entries = [{'report': report([], [speech('ID1', 'Sitte')])}]
        with self.assertRaisesRegex(RuntimeError,
                                    r'21/900 unchecked: 1 Reden and Beiträge and 0 Befragung turns, 0 DIP Aktivitäten'):
            build.refuse_release_with_unlisted_dip_typed_reden('2026.12.01', entries)

    # Value: protects=a sitting whose only stored units are Reden zu Protokoll counts them, so it is unchecked until DIP lists as
    #   many Aktivitäten; fails_when=the written group is left out of the count and an unindexed sitting passes; why_new=TODOS
    #   item 12; seam=none
    def test_a_written_only_sitting_is_unchecked_until_dip_lists_it(self):
        stored = [contribution('ID9', sk.ZU_PROTOKOLL, 'Sitte')]
        [row] = sk.dip_typed_reden(report([], [], contributions=stored))
        self.assertEqual((row['rede_id'], row['problem']), (None, 'unchecked'))
        self.assertRegex(row['remedy'], r'^1 Reden and Beiträge and 0 Befragung turns')
        dip_lists = [activity('Rede (zu Protokoll gegeben)', 'Petra Sitte', '100A')]
        self.assertEqual(sk.dip_typed_reden(report(dip_lists, [], contributions=stored)), [])

    # Value: protects=a unit that took an Aktivität hands it on to one that fits no other and takes another, so two Reden DIP
    #   explains stay silent; fails_when=_explained keeps its first assignment and both units are named for the Kurzintervention;
    #   why_new=TODOS item 12; seam=none
    def test_a_taken_aktivitaet_is_handed_on_where_the_unit_has_another(self):
        # The order matters: the unit with no given name comes first and takes Hans's Rede.
        stored = [speech('ID1', 'Sitte'), speech('ID2', 'Sitte', first='Hans')]
        hans = activity('Rede', 'Hans Sitte', '100A')
        others = [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Hans Sitte', '100A')]
        self.assertEqual(sk.dip_typed_reden(report([hans, *others], stored)), [])
        # Without Hans's Rede, Petra's explains ID1 in every largest matching: only Hans's Rede is short.
        self.assertEqual([rede_id for rede_id, _ in named(sk.dip_typed_reden(report(others, stored)))], ['ID2'])

    # Value: protects=stage 1 names a unit only where some largest matching of its place leaves it unexplained, so a unit DIP lists
    #   no Aktivität of its person at (stage 2's to compare) never makes a correctly explained neighbour look short;
    #   fails_when=Meier's Rede at 100A, which DIP prints at 101A, gets Sitte's explained Rede named for her Kurzintervention, or
    #   Meier's Kurzintervention names Sitte's Rede too; why_new=TODOS item 5 (x), plan test 7 (eng review D1); seam=none
    def test_stage_one_names_only_a_unit_some_matching_leaves_unexplained(self):
        stored = [speech('ID1', 'Sitte'), speech('ID2', 'Meier')]
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A'),
               activity('Rede', 'Hans Meier', '101A')]
        self.assertEqual(sk.dip_typed_reden(report(dip, stored, contributions=[contribution('ID3', sk.KURZINTERVENTION, 'Sitte')])), [])
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A'),
               activity('Kurzintervention', 'Hans Meier', '100A')]
        self.assertEqual(named(sk.dip_typed_reden(report(dip, stored))), [('ID2', 'dip_types_otherwise')])

    # Value: protects=stage 1 matches every unit of one place at once, so the DIP "Rede" that explains a Rede there does not also
    #   name a Beitrag of the same person, and a DIP "Rede" that explains no unit at all still does; fails_when=the Rede and
    #   Beitrag groups are matched apart and Müller's Erwiderung is named for the "Rede" that explains his Rede, or the
    #   `i in acts_over` filter goes and the explaining "Rede" names it anyway; why_new=TODOS item 5 (xxii), (xvi), owner decision D2
    #   (2026-12-12), plan test 8; seam=none
    def test_one_matching_per_place_lets_a_rede_keep_its_aktivitaet_from_a_beitrag(self):
        dip = [activity('Rede', 'Max Müller', '100A'), activity('Kurzintervention', 'Eva Weber', '100A'),
               activity('Rede', 'Ida Fischer', '110A')]
        stored = [contribution('ID2', sk.ERWIDERUNG, 'Müller'), contribution('ID3', sk.KURZINTERVENTION, 'Weber')]
        self.assertEqual(sk.dip_typed_reden(report(dip, [speech('ID1', 'Müller')], contributions=stored)), [])
        # Without his Rede, DIP's "Rede" explains no unit there and names the Erwiderung.
        self.assertEqual(named(sk.dip_typed_reden(report(dip, [speech('ID4', 'Fischer', 110)], contributions=stored))),
                         [('ID2', 'dip_types_rede')])

    # Value: protects=a Befragung turn at a place competes with the Rede of its person there for DIP's one "Rede", so DIP's
    #   Erklärung there names the turn; fails_when=the Rede and Befragung groups are matched apart, the turn takes the "Rede" the
    #   Rede needs and the Erklärung names nothing; why_new=TODOS item 5 (xv), owner decision D2 (2026-12-12), plan test 9;
    #   seam=none
    def test_one_matching_per_place_names_a_turn_the_rede_leaves_short(self):
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT', 'Petra Sitte', '100A'),
               activity('Frage', 'Hans Meier', '300A')]  # Meier: the sitting's turns are indexed
        rows = sk.dip_typed_reden(report(dip, [speech('ID1', 'Sitte')], contributions=[contribution('ID5', sk.BEFRAGUNG_FRAGE, 'Sitte')],
                                         formats=['befragung']))
        self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], [('ID5', ['erklaerung'], None)])

    # Value: protects=a Rede zu Protokoll at a place takes DIP's "Rede (zu Protokoll gegeben)" there in stage 1, as it does in
    #   stage 2, so the person's oral Rede there is not named zu_protokoll for it; fails_when=Reden zu Protokoll stay out of the
    #   place's matching; why_new=owner decision D2 (2026-12-12), plan test 10; seam=none
    def test_a_rede_zu_protokoll_takes_its_aktivitaet_at_its_place(self):
        dip = [activity('Rede (zu Protokoll gegeben)', 'Petra Sitte', '100A'), activity('Rede', 'Hans Meier', '200A')]
        stored = report(dip, [speech('ID1', 'Sitte')], contributions=[contribution('ID3', sk.ZU_PROTOKOLL, 'Sitte')])
        self.assertEqual(sk.dip_typed_reden(stored), [])

    # Value: protects=at one place a Befragung turn never takes what a Beitrag of its person needs to be named: DIP's one "Rede"
    #   there explains Sitte's Frage and still names her Kurzintervention dip_types_rede, in either order of the two; fails_when=
    #   stage 1 matches the Beitrag with the turns (the mutant that passes the place's groups with "beitrag" read as "befragung"),
    #   the Frage keeps the "Rede" from the Kurzintervention and the release blocker goes unnamed, or a kept unit's position in the
    #   kept-only matching is read as its index at the place; why_new=TODOS item 5 (xxviii), /land review 2026-12-13: owner
    #   decision D3 held in stage 1 untested (stage 2's test is DipTypedUnseenTests.test_a_befragung_turn_takes_only_what_reden_and_
    #   beitraege_leave); seam=none; no_claim=what a turn takes from a Rede at its place (test_one_matching_per_place_names_a_turn_the_
    #   rede_leaves_short), nameless units
    def test_a_turn_at_a_beitrags_place_leaves_it_dip_s_rede(self):
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Frage', 'Hans Meier', '300A'), activity('Rede', 'Otto Lang', '400A')]
        kurz = [contribution('ID3', sk.KURZINTERVENTION, 'Sitte')]
        frage = [contribution('ID5', sk.BEFRAGUNG_FRAGE, 'Sitte')]
        for name, contributions in (('Beitrag first', kurz + frage), ('turn first', frage + kurz)):
            with self.subTest(name):
                rows = sk.dip_typed_reden(report(dip, [], contributions=contributions, formats=['befragung']))
                self.assertEqual([(row['rede_id'], row['problem'], row['dip'], row['page'], where(row)) for row in rows],
                                 [('ID3', 'dip_types_rede', ['rede'], '100A', None)])

    def gate_receipt(self, found, **overrides):
        """``run_gate`` over one cached report, with every collaborator but check 7 (and any in ``overrides``)
        answering "passed"."""
        ok = lambda *a, **k: []
        passing = {
            # A fresh dict per call: run_gate adds keys to it.
            'replay': lambda *a, **k: {'exit_code': 0, 'store_kept': True},
            'integrity': lambda *a: {'integrity_ok': True, 'foreign_key_violations': 0},
            'withheld_also_counted': ok, 'withheld_without_redner_id': ok, 'erased_rows_with_text': ok,
            'erased_beitrag_also_counted': ok, 'abweichler_count_mismatches': ok,
            'reviewed_vote_link_check': lambda *a: {'stale_count': 0},
            'cut_protocol_check': lambda *a: {'problems': []}, 'end_time_check': lambda *a: {'problems': []},
            'withheld_would_be_check': lambda *a: {'problems': []}, 'official_result_check': lambda *a: {'problems': []},
            'store_counts': lambda *a: dict.fromkeys(gate.REFERENCE_2026_10_05, 0), 'grouping_fingerprint': lambda *a: 'g',
            'replay_vs_input': lambda *a: {'equal': True},
            'order_independence': lambda *a: {'equal': True, 'fresh': {'grouping': 'g'}},
            'replay_vs_fresh': lambda *a: {'equal': True, 'roster': {'equal': True}},
            'audit_links': lambda *a: {'broken': []},
            'check_export': lambda *a: {'problems': []}, '_run': lambda *a: {'exit_code': 0},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            (out / 'data').mkdir(parents=True)
            (out / 'data' / 'plenarprotokoll-21-900.json').write_text(json.dumps(found), encoding='utf-8')
            store_holding(out / gate.STORE_RELATIVE, '21/900')  # check 7 reads the sittings the store holds
            with mock.patch.multiple(gate, **{**passing, **overrides}):
                return gate.run_gate(out, Path(tmp) / 'scratch', '2026-11-30')

    # Value: protects=the store gate runs check 7 and fails on a row it names; fails_when=run_gate drops the check, or sets it
    #   passed without reading the result; why_new=TODOS item 12 (dip_typed_check was tested, its wiring was not); seam=none
    def test_the_gate_run_applies_check_7(self):
        for art, passes in (('Rede', True), ('Erwiderung', False)):
            with self.subTest(art):
                receipt = self.gate_receipt(report([activity(art, 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')]))
                self.assertIs(receipt['checks']['no_unlisted_dip_typed_rede'], passes)
                self.assertIs(receipt['checks']['all_passed'], passes)
                self.assertEqual((receipt['dip_typed_reden']['reports'],
                                  [row['rede_id'] for row in receipt['dip_typed_reden']['rows']]), (1, [] if passes else ['ID1']))

    # Value: protects=the store gate runs check 10 and fails on a problem it names; fails_when=run_gate drops the
    #   would_be check, or sets it passed without reading the result; why_new=TODOS "Store gate: compare each stored
    #   `withheld_units.would_be` with the report"; seam=none
    def test_the_gate_run_applies_check_10(self):
        found = report([activity('Rede', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')])
        for problems, passes in (([], True), (['1 withheld units ...: 18/7 R2'], False)):
            with self.subTest(passes=passes):
                receipt = self.gate_receipt(found, withheld_would_be_check=lambda *a, p=problems: {'problems': p})
                self.assertIs(receipt['checks']['withheld_would_be_matches_reports'], passes)
                self.assertIs(receipt['checks']['all_passed'], passes)

    # Value: protects=the store gate runs check 11 and fails on a printed result DIP contradicts; fails_when=run_gate drops the
    #   check, or sets it passed without reading the result; why_new=the check was tested, its wiring was not; seam=none
    def test_the_gate_run_applies_check_11(self):
        found = report([activity('Rede', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte')])
        for problems, passes in (([], True), (['21/900: vote 1: bundestag.de prints accepted, DIP records rejected'], False)):
            with self.subTest(passes=passes):
                receipt = self.gate_receipt(found, official_result_check=lambda *a, p=problems: {'problems': p})
                self.assertIs(receipt['checks']['official_results_agree_with_dip'], passes)
                self.assertIs(receipt['checks']['all_passed'], passes)



class DipTypedUnseenTests(unittest.TestCase):
    """Stage 2 of the DIP guard: a unit at whose place no Aktivität of its person stands, or with no place, is compared with its
    person's free Aktivitäten anywhere in the sitting."""

    # Value: protects=a Rede with no page that DIP types as a Kurzintervention elsewhere is named, with the place DIP prints;
    #   fails_when=a page-less Rede (20/97, 20/210, 19/161) passes unseen; why_new=TODOS item 5; seam=none
    def test_names_a_page_less_rede(self):
        [row] = sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte', None, None)]))
        self.assertEqual((row['rede_id'], row['problem'], row['dip'], row['page']), ('ID1', 'dip_types_otherwise', ['kurzintervention'], None))
        self.assertEqual(row['dip_at'], [{'page': '100A', 'kind': 'kurzintervention'}])
        self.assertNotIn('DIP lists it', row['remedy'])
        self.assertIn('list it as kurzintervention', row['remedy'])

    # Value: protects=a Rede one page or one quadrant off from DIP's Kurzintervention is named at its stored place; fails_when=a
    #   page off hides the turn; why_new=TODOS item 5; seam=none
    def test_names_a_rede_off_page_or_quadrant(self):
        for name, page, quadrant in (('another page', 101, 'A'), ('another quadrant', 100, 'B')):
            with self.subTest(name):
                [row] = sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte', page, quadrant)]))
                self.assertEqual((row['rede_id'], row['page'], row['dip']), ('ID1', f'{page}{quadrant}', ['kurzintervention']))
                self.assertEqual(where(row), [('kurzintervention', '100A')])

    # Value: protects=in a sitting whose pages all differ from DIP's, a Rede DIP types otherwise is named and the others stay silent;
    #   fails_when=the guard is empty for 20/80, 19/118 and 21/109; why_new=TODOS item 5; seam=none
    def test_a_whole_sitting_shifted(self):
        dip = [activity('Rede', 'Petra Sitte', '9610B'), activity('Rede', 'Hans Meier', '9611A'), activity('Kurzintervention', 'Eva Pau', '9612C')]
        stored = [speech('ID1', 'Sitte', 9469, 'A'), speech('ID2', 'Meier', 9470, 'B'), speech('ID3', 'Pau', 9471, 'C')]
        self.assertEqual(named(sk.dip_typed_reden(report(dip, stored))), [('ID3', 'dip_types_otherwise')])

    # Value: protects=a page-less Kurzintervention DIP types "Rede" elsewhere is named dip_types_rede; fails_when=a Rede stored as a
    #   Beitrag without a page loses its count unseen; why_new=TODOS item 5; seam=none
    def test_names_a_page_less_beitrag_dip_types_as_a_rede(self):
        stored = [contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)]
        [row] = sk.dip_typed_reden(report([activity('Rede', 'Petra Sitte', '100A')], [], contributions=stored))
        self.assertEqual((row['rede_id'], row['problem'], row['dip'], row['page']), ('ID3', 'dip_types_rede', ['rede'], None))

    # Value: protects=units whose pages run off DIP's pair with DIP's Aktivitäten by type, not by the nearest page; fails_when=19/26
    #   Rouenhoff's Rede is named for the Erwiderung DIP prints next to it; why_new=TODOS item 5 (option b's artefact); seam=none
    def test_shifted_pages_pair_by_type(self):
        dip = [activity('Rede', 'Petra Sitte', '2431D'), activity('Erwiderung', 'Petra Sitte', '2433C')]
        stored = [speech('ID1', 'Sitte', 2433, 'A')]
        self.assertEqual(sk.dip_typed_reden(report(dip, stored, contributions=[contribution('ID2', sk.ERWIDERUNG, 'Sitte', 2434, 'D')])), [])

    # Value: protects=one Aktivität explains one unit, so DIP's one Rede does not also name the person's Erwiderung; fails_when=20/140
    #   Wagner's Erwiderung is named for the Rede that explains her Rede; why_new=TODOS item 5; seam=none
    def test_one_aktivitaet_explains_one_unseen_unit(self):
        dip = [activity('Rede', 'Petra Sitte', '17753D'), activity('Rede', 'Hans Meier', '200A')]  # Meier: the sitting is indexed
        stored = [speech('ID1', 'Sitte', 17753, 'C')]
        self.assertEqual(sk.dip_typed_reden(report(dip, stored, contributions=[contribution('ID2', sk.ERWIDERUNG, 'Sitte', 17754, 'D')])), [])

    # Value: protects=an Aktivität another unit of the person stands at is taken, so the unseen Rede meets only DIP's Erwiderung and
    #   is named; fails_when=18/54 Tauber's Rede 4912B passes because DIP's "Rede" at 4915B seems free; why_new=TODOS item 5; seam=reviewed
    def test_a_rede_beside_a_seen_twin(self):
        dip = [activity('Erwiderung', 'Petra Sitte', '4911B'), activity('Rede', 'Petra Sitte', '4915B')]
        stored = report(dip, [speech('ID1', 'Sitte', 4912, 'B')], contributions=[contribution('ID2', sk.ERWIDERUNG, 'Sitte', 4915, 'B')])
        [row] = sk.dip_typed_reden(stored, {'ID2'})
        self.assertEqual((row['rede_id'], row['problem'], row['dip'], row['page']), ('ID1', 'dip_types_otherwise', ['erwiderung'], '4912B'))
        self.assertEqual(where(row), [('erwiderung', '4911B')])
        self.assertEqual(sorted(named(sk.dip_typed_reden(stored))), [('ID1', 'dip_types_otherwise'), ('ID2', 'dip_types_rede')])
        self.assertEqual(sk.dip_typed_reden(stored, {'ID1', 'ID2'}), [])

    # Value: protects=a Rede zu Protokoll takes DIP's "Rede (zu Protokoll gegeben)" at its place; fails_when=the person's unseen oral
    #   Rede is named zu_protokoll for her written one; why_new=TODOS item 5; seam=none
    def test_a_rede_zu_protokoll_takes_its_aktivitaet(self):
        dip = [activity('Rede (zu Protokoll gegeben)', 'Petra Sitte', '100A'), activity('Rede', 'Hans Meier', '200A')]
        stored = report(dip, [speech('ID1', 'Sitte', 105, 'A')], contributions=[contribution('ID3', sk.ZU_PROTOKOLL, 'Sitte')])
        self.assertEqual(sk.dip_typed_reden(stored), [])

    # Value: protects=a unit with no name is not compared across the sitting; fails_when=19/69's "Dr. h. c." Rede meets every
    #   Aktivität of the sitting and is named for anyone's Kurzintervention; why_new=TODOS item 5; seam=none
    def test_a_nameless_unit_is_not_compared_across_the_sitting(self):
        for name, place in (('placed', (105, 'A')), ('page-less', (None, None))):
            with self.subTest(name):
                nameless = speech('ID1', None, *place, display='Dr. h. c.')
                self.assertEqual(sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A')], [nameless])), [])

    # Value: protects=a unit with no name takes no Aktivität from stage 2, so another person's Aktivität at its place stays free for
    #   that person's unseen units; fails_when=19/69's "Dr. h. c." Rede hides Sitte's Kurzintervention at its place and her Rede
    #   elsewhere passes; why_new=TODOS item 5 (vii), plan test 4; seam=none
    def test_a_nameless_unit_leaves_another_persons_aktivitaet_free(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Rede', 'Hans Meier', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A')]
        rows = sk.dip_typed_reden(report(dip, [nameless, speech('ID1', 'Sitte', None, None)]))
        self.assertEqual([(row['rede_id'], row['dip']) for row in rows], [('ID1', ['kurzintervention'])])

    # Value: protects=the only Aktivität stage 1 can give a nameless unit at its place is its own in every try, so it is not freed
    #   for its person's units elsewhere and one Aktivität never explains two units; fails_when=19/69's "Dr. h. c." Rede and
    #   Weiler's page-less Rede both take his one DIP "Rede" and his Kurzintervention at 200A goes unnamed; why_new=TODOS item 5
    #   (xi), ship review 2026-12-12; seam=none
    def test_a_nameless_unit_keeps_the_aktivitaet_that_explains_it(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Rede', 'Eva Weiler', '100A'), activity('Kurzintervention', 'Eva Weiler', '200A')]
        rows = sk.dip_typed_reden(report(dip, [nameless, speech('ID1', 'Weiler', None, None)]))
        self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], [('ID1', ['kurzintervention'], [('kurzintervention', '200A')])])

    # Value: protects=a Beitrag is not named for a DIP "Rede" that already explains a nameless Rede at its place;
    #   fails_when=Sitte's page-less Kurzintervention is named dip_types_rede for the Rede the nameless unit at 100A holds;
    #   why_new=TODOS item 5 (xi), ship review 2026-12-12; seam=none
    def test_a_nameless_units_aktivitaet_names_no_beitrag_elsewhere(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Rede', 'Hans Meier', '300A'), activity('Rede', 'Otto Lang', '400A')]
        stored = report(dip, [nameless, speech('ID7', 'Meier', 300, 'A')],
                        contributions=[contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)])
        self.assertEqual(sk.dip_typed_reden(stored), [])

    # Value: protects=an Aktivität at a nameless unit's place that may be its own is tried as its own, so it cannot hide a
    #   contradiction: in that try it explains nothing elsewhere (in the other it explains Sitte's page-less Kurzintervention);
    #   fails_when=Sitte's Kurzintervention at the nameless Rede's place is free in every try, explains her page-less
    #   Kurzintervention and her DIP "Rede" at 200A names nothing; why_new=TODOS item 5 (xviii), ship review 2026-12-12; owner
    #   decision D1 rule A (2026-12-12); seam=reviewed
    def test_an_aktivitaet_a_nameless_unit_may_own_is_tried_as_its_own(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Kurzintervention', 'Petra Sitte', '100A'), activity('Rede', 'Petra Sitte', '200A')]
        stored = report(dip, [nameless], contributions=[contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)])
        for listed, expected in (({'ID9'}, [('ID3', ['rede'], [('rede', '200A')])]),
                                 (set(), [('ID9', ['kurzintervention'], None), ('ID3', ['rede'], [('rede', '200A')])])):
            with self.subTest(listed=listed):
                rows = sk.dip_typed_reden(stored, listed)
                self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], expected)

    # Value: protects=where a nameless unit may own DIP's Kurzintervention at its place, the try in which it does leaves Sitte's
    #   Erklärung to her Erklärung and her Frage over with DIP's Erklärung, so the Frage is named; fails_when=an Aktivität at the
    #   nameless unit's place is barred from explaining and pushes the Erklärung onto DIP's Erklärung, and the Frage it
    #   contradicts goes unnamed (main and 3a660f9's successor); why_new=TODOS item 5 (xix), owner decision D1 rule A
    #   (2026-12-12), plan test 1; seam=reviewed
    def test_a_try_in_which_the_nameless_unit_owns_its_place_names_a_turn(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Kurzintervention', 'Petra Sitte', '100A'), activity('Mündliche Erklärung gem. § 31 Geschäftsordnung BT', 'Petra Sitte', '200A'),
               activity('Frage', 'Hans Meier', '300A')]
        stored = [contribution('ID3', sk.ERKLAERUNG, 'Sitte', None, None), contribution('ID5', sk.BEFRAGUNG_FRAGE, 'Sitte', None, None)]
        rows = sk.dip_typed_reden(report(dip, [nameless], contributions=stored, formats=['befragung']), {'ID9'})
        self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], [('ID5', ['erklaerung'], [('erklaerung', '200A')])])

    # Value: protects=an Aktivität at a nameless unit's place that stage 1 can never give it is its person's like any other, so
    #   it explains that person's Rede elsewhere and names nothing; fails_when=Müller's DIP "Rede" at the nameless
    #   Kurzintervention's place may name but not explain, his misplaced Rede takes nothing, and his Kurzintervention is named
    #   dip_types_rede (main); why_new=TODOS item 5 (xx), owner decision D1 rule A (2026-12-12), plan test 2; seam=none
    def test_an_aktivitaet_a_nameless_unit_cannot_own_explains_elsewhere(self):
        nameless = contribution('ID9', sk.KURZINTERVENTION, None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Rede', 'Max Müller', '100A'), activity('Kurzintervention', 'Eva Weber', '100A'), activity('Rede', 'Ida Fischer', '110A')]
        stored = report(dip, [speech('ID1', 'Müller', 103)], contributions=[nameless, contribution('ID2', sk.KURZINTERVENTION, 'Müller', 104)])
        self.assertEqual(sk.dip_typed_reden(stored), [])

    # Value: protects=where either of two explaining Aktivitäten at a nameless Rede's place may be its own, the try in which it
    #   owns Meier's leaves Sitte's "Rede" there free, and her page-less Kurzintervention is named for it; fails_when=the nameless
    #   unit takes every explaining Aktivität at its place and the Kurzintervention passes; why_new=TODOS item 5 (xi, open part),
    #   owner decision D1 rule A (2026-12-12), plan test 3; seam=none
    def test_a_nameless_unit_may_own_either_explaining_aktivitaet(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Rede', 'Hans Meier', '100A'), activity('Rede', 'Petra Sitte', '100A')]
        rows = sk.dip_typed_reden(report(dip, [nameless], contributions=[contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)]))
        self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], [('ID3', ['rede'], [('rede', '100A')])])

    # Value: protects=a nameless unit's tries follow stage 1: where some largest matching of its place leaves it unexplained, any
    #   Aktivität there may be its own, so Sitte's Kurzintervention there may be and her page-less Kurzintervention is named for
    #   her "Rede" at 200A; fails_when=only the Aktivitäten that explain it are tried, Sitte's Kurzintervention always explains
    #   hers and the "Rede" names nothing; why_new=owner decision D1 rule A (2026-12-12), plan test 4; seam=reviewed
    def test_a_nameless_unit_stage_one_may_leave_unexplained_may_own_any(self):
        nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Rede', 'Hans Meier', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A'), activity('Rede', 'Petra Sitte', '200A')]
        rows = sk.dip_typed_reden(report(dip, [nameless, speech('ID7', 'Meier')],
                                         contributions=[contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)]), {'ID9'})
        self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], [('ID3', ['rede'], [('rede', '200A')])])

    # Value: protects=a nameless unit stage 1 must give an explaining Aktivität owns only one some largest matching of its place
    #   gives it, and two nameless units never own one Aktivität in one try; fails_when=every explaining Aktivität at the place
    #   is tried, the try in which Meier's "Rede" is the nameless unit's frees Sitte's (Meier's own Rede holds it in every
    #   largest matching), and her page-less Kurzintervention is named; or two nameless Reden both own one of Sitte's two "Rede"
    #   and free the other; why_new=owner decision D1 rule A (2026-12-12), plan test 5; seam=none
    def test_a_nameless_unit_owns_only_what_stage_one_can_give_it(self):
        kurz = [contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)]
        lang = activity('Rede', 'Otto Lang', '400A')  # the sitting is indexed
        for name, speeches, dip in (
                ("Meier's Rede beside it", [speech('ID7', 'Meier')], [activity('Rede', 'Hans Meier', '100A'), activity('Rede', 'Petra Sitte', '100A')]),
                ('two nameless Reden', [speech('ID8', None, 100, 'A', display='Dr. h. c.')], [activity('Rede', 'Petra Sitte', '100A')] * 2)):
            with self.subTest(name):
                nameless = speech('ID9', None, 100, 'A', display='Dr. h. c.')
                self.assertEqual(sk.dip_typed_reden(report([*dip, lang], [nameless, *speeches], contributions=kurz)), [])

    # Value: protects=a nameless Beitrag or Befragung turn owns what explains its own Kind, not what explains a Rede: DIP's
    #   Kurzintervention at a nameless Kurzintervention's place, DIP's Frage at a nameless Frage's; fails_when=a nameless unit's
    #   place is judged by the Rede rule, so the Kurzintervention (or the Frage) is left unexplained, may own anything, and Sitte's
    #   page-less Rede is named for her Kurzintervention, or her Kurzintervention for her "Rede" at 200A; why_new=TODOS item 5
    #   (xxiii), coverage audit 2026-12-12, plan tests 6 and 7; seam=none
    def test_a_nameless_beitrag_or_turn_owns_what_explains_its_kind(self):
        kurzintervention = contribution('ID9', sk.KURZINTERVENTION, None, 100, 'A', display='Dr. h. c.')
        rows = sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A'), activity('Rede', 'Hans Meier', '300A')],
                                         [speech('ID1', 'Sitte', None, None)], contributions=[kurzintervention]))
        self.assertEqual(rows, [])
        frage = contribution('ID9', sk.BEFRAGUNG_FRAGE, None, 100, 'A', display='Dr. h. c.')
        dip = [activity('Frage', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A'), activity('Rede', 'Petra Sitte', '200A')]
        rows = sk.dip_typed_reden(report(dip, [], contributions=[frage, contribution('ID3', sk.KURZINTERVENTION, 'Sitte', None, None)],
                                         formats=['befragung']))
        self.assertEqual(rows, [])

    # Value: protects=a listed unit is never named by stage 2; fails_when=a reviewed Rede is refused again; why_new=TODOS item 5;
    #   seam=reviewed
    def test_an_unseen_listed_rede_is_not_named(self):
        self.assertEqual(sk.dip_typed_reden(report([activity('Kurzintervention', 'Petra Sitte', '100A')], [speech('ID1', 'Sitte', 101)]), {'ID1'}), [])

    # Value: protects=an unseen Befragung Antwort is named only for an Erklärung, as at its place; fails_when=a Kurzintervention of the
    #   person elsewhere names every Antwort DIP does not list; why_new=TODOS item 5; seam=none
    def test_an_unseen_befragung_turn_stays_silent_for_a_kurzintervention(self):
        antwort = [contribution('ID5', sk.BEFRAGUNG_ANTWORT, 'Sitte', 105, 'A')]
        dip = [activity('Kurzintervention', 'Petra Sitte', '100A'), activity('Frage', 'Hans Meier', '200A')]
        self.assertEqual(sk.dip_typed_reden(report(dip, [], contributions=antwort, formats=['befragung'])), [])
        erklaerung = activity('Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT', 'Petra Sitte', '100A')
        [row] = sk.dip_typed_reden(report([erklaerung, dip[1]], [], contributions=antwort, formats=['befragung']))
        self.assertEqual((row['rede_id'], row['dip']), ('ID5', ['erklaerung']))

    # Value: protects=naming does not hang on the order of the units: each unit is named that some largest matching leaves over with a
    #   contradicting Aktivität, as stage 1 names both at one place; fails_when=the first unit takes DIP's Rede and only the second
    #   is named, or listing one silences the other; why_new=TODOS item 5 (plan review D1, D4); seam=reviewed
    def test_naming_does_not_hang_on_the_order(self):
        dip = [activity('Rede', 'Petra Sitte', '100A'), activity('Kurzintervention', 'Petra Sitte', '100A')]
        two = [speech('ID1', 'Sitte', 101), speech('ID2', 'Sitte', 102, first='Petra')]
        expected = [('ID1', 'dip_types_otherwise'), ('ID2', 'dip_types_otherwise')]
        self.assertEqual(sorted(named(sk.dip_typed_reden(report(dip, two)))), expected)
        self.assertEqual(sorted(named(sk.dip_typed_reden(report(dip, two[::-1])))), expected)
        self.assertEqual(named(sk.dip_typed_reden(report(dip, two), {'ID1'})), [('ID2', 'dip_types_otherwise')])
        self.assertEqual(named(sk.dip_typed_reden(report(dip, two), {'ID2'})), [('ID1', 'dip_types_otherwise')])

    # Value: protects=a page-less Rede zu Protokoll explains DIP's "Rede (zu Protokoll gegeben)", so the person's page-less oral Rede
    #   is not named for it; fails_when=written units are left out of the matching; why_new=TODOS item 5 (plan review D5); seam=none
    def test_a_page_less_written_unit_takes_part_in_the_matching(self):
        written = [contribution('ID3', sk.ZU_PROTOKOLL, 'Sitte', None, None)]
        oral = [speech('ID1', 'Sitte', None, None)]
        zu_protokoll = activity('Rede (zu Protokoll gegeben)', 'Petra Sitte', '100A')
        for name, dip in (('DIP lists both', [zu_protokoll, activity('Rede', 'Petra Sitte', '101A')]),
                          ('DIP lists only the written one', [zu_protokoll, activity('Rede', 'Hans Meier', '200A')])):
            with self.subTest(name):
                self.assertEqual(sk.dip_typed_reden(report(dip, oral, contributions=written)), [])

    # Value: protects=a unit DIP contradicts at several places gets one row with each Kind once in `dip` and, in `dip_at`, each Kind
    #   with the place DIP prints it at, in page order and by Kind within a page, each pair once; fails_when=dip_at keeps one
    #   place, sorts "1000A" before "999B", repeats a pair, or lists Kinds and places apart so a reader pairs them wrongly;
    #   why_new=multi-hit untested; TODOS item 5 (xxi), plan test 11; seam=none
    def test_an_unseen_unit_names_every_place_dip_prints(self):
        dip = [activity('Kurzintervention', 'Petra Sitte', '1001C'), activity('Erwiderung', 'Petra Sitte', '1000A'),
               activity('Kurzintervention', 'Petra Sitte', '999B'), activity('Erwiderung', 'Petra Sitte', '999B'),
               activity('Kurzintervention', 'Petra Sitte', '1001C')]
        [row] = sk.dip_typed_reden(report(dip, [speech('ID1', 'Sitte', None, None)]))
        self.assertEqual((row['rede_id'], row['dip']), ('ID1', ['erwiderung', 'kurzintervention']))
        self.assertEqual(row['dip_at'], [{'page': '999B', 'kind': 'erwiderung'}, {'page': '999B', 'kind': 'kurzintervention'},
                                         {'page': '1000A', 'kind': 'erwiderung'}, {'page': '1001C', 'kind': 'kurzintervention'}])

    # Value: protects=an unseen Befragung turn takes only an Aktivität no Rede, Beitrag or Rede zu Protokoll of its surname needs, so
    #   it neither leaves a Rede short nor hides DIP's "Rede" for a Beitrag; fails_when=Pau's unindexed Frage takes DIP's "Rede" and
    #   her page-less Rede is named for her Kurzintervention, or the Frage keeps a Kurzintervention stored where DIP says Rede
    #   unseen, or `_left_with` reads kept-only positions as unit indices (the turn-first order), or the turns are matched
    #   without the Reden and the Frage keeps DIP's "Rede" and goes unnamed for DIP's Erklärung; why_new=TODOS item 5
    #   (vi), plan test 3; the turn-first order closes item 5 (xvii); the Beitrag keeps DIP's "Rede" from the turn by owner
    #   decision D3 (2026-12-12, item 5 (xii)); seam=none
    def test_a_befragung_turn_takes_only_what_reden_and_beitraege_leave(self):
        meier = activity('Frage', 'Hans Meier', '200A')  # the sitting's turns are indexed
        frage = [contribution('ID5', sk.BEFRAGUNG_FRAGE, 'Pau', None, None)]
        for name, place in (('page-less', (None, None)), ('off its page', (105, 'A'))):
            with self.subTest(name):
                turn = [contribution('ID5', sk.BEFRAGUNG_FRAGE, 'Pau', *place)]
                dip = [activity('Rede', 'Petra Pau', '100A'), activity('Kurzintervention', 'Petra Pau', '120B'), meier]
                self.assertEqual(sk.dip_typed_reden(report(dip, [speech('ID1', 'Pau', None, None)], contributions=turn,
                                                           formats=['befragung'])), [])
        kurz = [contribution('ID3', sk.KURZINTERVENTION, 'Pau', None, None)]
        # Both orders: with the turn listed first, a kept unit's position in the kept-only matching differs from its index.
        for name, contributions in (('Beitrag first', kurz + frage), ('turn first', frage + kurz)):
            with self.subTest(name):
                rows = sk.dip_typed_reden(report([activity('Rede', 'Petra Pau', '100A'), meier], [], contributions=contributions,
                                                 formats=['befragung']))
                self.assertEqual(named(rows), [('ID3', 'dip_types_rede')])
        # The Rede keeps DIP's "Rede", so the turn is left over with DIP's Erklärung and named for it.
        erklaerung = activity('Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT', 'Petra Pau', '120B')
        rows = sk.dip_typed_reden(report([activity('Rede', 'Petra Pau', '100A'), erklaerung, meier], [speech('ID1', 'Pau', None, None)],
                                         contributions=frage, formats=['befragung']))
        self.assertEqual([(row['rede_id'], row['dip'], where(row)) for row in rows], [('ID5', ['erklaerung'], [('erklaerung', '120B')])])

    # Value: protects=a stage-2 row carries the places DIP prints its Aktivitäten at in `dip_at`, a stage-1 row and the unchecked row
    #   carry None, the refusal prints each Kind with its place, and a Befragung turn's remedy ends with its one bracket;
    #   fails_when=the diagnostics tell the stages apart only by remedy text, the turn's remedy reads "(TODOS.md) (DIP lists it
    #   at p. X)", or a label prints Kinds and places apart and reads a Kurzintervention at 120B as an Erwiderung there;
    #   why_new=TODOS item 5 (ix), plan test 6; (xxi), plan test 11; seam=reviewed
    def test_a_stage_two_row_says_where_dip_lists_it(self):
        kurz = activity('Kurzintervention', 'Petra Sitte', '100A')
        [seen] = sk.dip_typed_reden(report([kurz], [speech('ID1', 'Sitte')]))
        [unchecked] = sk.dip_typed_reden(report([], [speech('ID1', 'Sitte')]))
        self.assertEqual((seen['dip_at'], unchecked['dip_at']), (None, None))
        [unseen] = sk.dip_typed_reden(report([kurz], [speech('ID1', 'Sitte', 101)]))
        self.assertEqual(build.dip_typed_row_label({'document_number': '21/900', **unseen}),
                         '21/900 ID1 (DIP lists it as kurzintervention at p. 100A): list it as kurzintervention, or as rede where DIP is wrong')
        self.assertEqual(build.dip_typed_row_label({'document_number': '21/900', **seen}),
                         '21/900 ID1 (kurzintervention): list it as kurzintervention, or as rede where DIP is wrong')
        entries = [{'report': report([kurz], [speech('ID1', 'Sitte', None, None)])}]
        with self.assertRaisesRegex(RuntimeError, r'21/900 ID1 \(DIP lists it as kurzintervention at p\. 100A\): list it as'):
            build.refuse_release_with_unlisted_dip_typed_reden('2026.12.01', entries)
        two = [activity('Kurzintervention', 'Petra Sitte', '120B'), activity('Erwiderung', 'Petra Sitte', '130C')]
        [row] = sk.dip_typed_reden(report(two, [speech('ID1', 'Sitte', 101)]))
        self.assertEqual(build.dip_typed_row_label({'document_number': '21/900', **row}),
                         '21/900 ID1 (DIP lists it as kurzintervention at p. 120B, erwiderung at p. 130C): '
                         'list it as erwiderung or kurzintervention, or as rede where DIP is wrong')
        erklaerung = activity('Erklärung zur Aussprache gem. § 30 Geschäftsordnung BT', 'Petra Sitte', '100A')
        antwort = [contribution('ID5', sk.BEFRAGUNG_ANTWORT, 'Sitte', 105, 'A')]
        [turn] = sk.dip_typed_reden(report([erklaerung, activity('Frage', 'Hans Meier', '200A')], [], contributions=antwort,
                                           formats=['befragung']))
        self.assertEqual(where(turn), [('erklaerung', '100A')])
        self.assertTrue(turn['remedy'].endswith('(TODOS.md)'), turn['remedy'])
        self.assertEqual((turn['remedy'].count('('), turn['remedy'].count(')')), (1, 1))

    # Value: protects=stage 2 never names a Rede zu Protokoll, whatever Kind DIP gives the person elsewhere; fails_when=the written
    #   skip goes and _alarm again lets an Erklärung name any non-Beitrag, as stage 1 once did; why_new=written skip untested; seam=none
    def test_an_unseen_rede_zu_protokoll_is_never_named(self):
        written = [contribution('ID3', sk.ZU_PROTOKOLL, 'Sitte', None, None)]
        for art in ('Kurzintervention', 'Mündliche Erklärung gem. § 31 Geschäftsordnung BT', 'Rede'):
            with self.subTest(art):
                self.assertEqual(sk.dip_typed_reden(report([activity(art, 'Petra Sitte', '100A')], [], contributions=written)), [])

def explained_before(fits, drop_unit=None, drop_act=None):
    """``speech_kinds._explained`` as PR 269 left it, the reference ``_left_over`` must agree with."""
    owner = {}

    def take(unit, seen):
        for act in fits[unit]:
            if act != drop_act and act not in seen:
                seen.add(act)
                if act not in owner or take(owner[act], seen):
                    owner[act] = unit
                    return True
        return False

    return sum(take(unit, set()) for unit in range(len(fits)) if unit != drop_unit)


def best_matchings(fits, first):
    """Every matching of ``fits`` that matches as many ``first`` units as any does and, among those, as many units:
    (units matched, Aktivitäten matched) of each, by enumerating all matchings. With no ``first`` units: every largest
    matching."""
    edges = [(unit, act) for unit, fit in enumerate(fits) for act in fit]
    found = []
    for size in range(len(edges) + 1):
        for chosen in itertools.combinations(edges, size):
            units, acts = {u for u, _ in chosen}, {a for _, a in chosen}
            if len(units) == len(acts) == size:
                found.append(((len(units & first), size), units, acts))
    best = max(value for value, _, _ in found)
    return [(units, acts) for value, units, acts in found if value == best]


def random_fits(rng, max_units=6, max_acts=6):
    units, acts = rng.randint(1, max_units), rng.randint(1, max_acts)
    return [sorted(rng.sample(range(acts), rng.randint(0, min(acts, 3)))) for _ in range(units)], acts


class DipTypedMatchingTests(unittest.TestCase):
    """``speech_kinds._left_over``, the matching both stages of the DIP guard name units by."""

    # Value: protects=a unit and an Aktivität it does not fit are both reported left over exactly where some largest matching leaves
    #   both unmatched; fails_when=the reachability misses a unit or an Aktivität; why_new=TODOS item 5 (viii), plan test 1; (xiii)
    #   dropped `first`; seam=none
    def test_left_over_agrees_with_every_best_matching(self):
        rng = random.Random(269)
        for case in range(2500):
            fits, acts = random_fits(rng)
            units, free = sk._left_over(fits, acts)
            best = best_matchings(fits, set())
            for unit in range(len(fits)):
                for act in range(acts):
                    if act not in fits[unit]:
                        want = any(unit not in matched and act not in taken for matched, taken in best)
                        self.assertEqual(unit in units and act in free, want, (fits, acts, unit, act))

    # Value: protects=a Befragung turn read from one matching of every unit is left over with exactly the Aktivitäten some
    #   kept-first best matching (as many Reden, Beiträge and Reden zu Protokoll as any, then as many units) leaves with it, so
    #   the guard needs no `first` priority; fails_when=a turn is named for an Aktivität a kept unit needs, or kept silent where
    #   the kept units leave one free; why_new=TODOS item 5 (xiii), plan test 12; seam=none
    def test_turns_read_from_all_units_as_kept_first_would_leave_them(self):
        rng = random.Random(1305)
        cases = [([[2, 4], [2], [2, 4], []], 5, {0, 1, 3})]  # the eng review's case: turn 2 must not keep Aktivität 4 from unit 0
        for case in range(2500):
            fits, acts = random_fits(rng)
            cases.append((fits, acts, {unit for unit in range(len(fits)) if rng.random() < 0.5}))
        for fits, acts, kept in cases:
            units, free = sk._left_over(fits, acts)
            best = best_matchings(fits, kept)
            for unit in set(range(len(fits))) - kept:
                for act in range(acts):
                    if act not in fits[unit]:
                        want = any(unit not in matched and act not in taken for matched, taken in best)
                        self.assertEqual(unit in units and act in free, want, (fits, acts, kept, unit, act))

    # Value: protects=an Aktivität no unit fits is always left over; fails_when=the Aktivität count is read from the edges and the
    #   contradiction sought (which fits no unit) vanishes; why_new=Codex (eng review), plan test 7; seam=none
    def test_an_aktivitaet_no_unit_fits_is_left_over(self):
        self.assertEqual(sk._left_over([[0], [0]], 2), ({0, 1}, {1}))
        self.assertEqual(sk._left_over([], 3), (set(), {0, 1, 2}))

    # Value: protects=with no Befragung turns the new matching names exactly the units the recursive one of PR 269 named: a unit with
    #   a non-adjacent Aktivität whose removal together leaves the largest matching as large; fails_when=the rewrite moves a row
    #   of a Rede, Beitrag or written unit; why_new=TODOS item 5 (viii), plan test 2; seam=none
    def test_left_over_names_what_the_recursive_matching_named(self):
        rng = random.Random(1805401600)
        for case in range(3000):
            fits, acts = random_fits(rng, 7, 7)
            largest = explained_before(fits)
            units, free = sk._left_over(fits, acts)
            for unit in range(len(fits)):
                for act in range(acts):
                    if act not in fits[unit]:
                        self.assertEqual(unit in units and act in free,
                                         explained_before(fits, drop_unit=unit, drop_act=act) == largest, (fits, unit, act))

    # Value: protects=a surname group of 1,000 unseen Reden runs without RecursionError and in well under a second, and names all
    #   1,000 for the one free Kurzintervention; fails_when=the recursive matching overflows the stack or the per-pair reruns
    #   (about n³) take minutes; why_new=TODOS item 5 (viii), plan test 5; seam=none
    def test_a_surname_group_of_a_thousand_units(self):
        dip = [activity('Rede', 'Petra Sitte', f'{1000 + n}A') for n in range(999)] + [activity('Kurzintervention', 'Petra Sitte', '999B')]
        stored = report(dip, [speech(f'ID{n}', 'Sitte', None, None) for n in range(1000)])
        # CPU time, not wall time: on a busy machine the wall time passed the bound (1.4 s against 0.3 s of CPU, 2026-12-23).
        started = time.process_time()
        rows = sk.dip_typed_reden(stored)
        # gstack-timing-ok: the bound is the contract; the recursive matching overflows here, the iterative one takes about 0.3 s
        self.assertLess(time.process_time() - started, 1.0)
        self.assertEqual(len(rows), 1000)
        self.assertEqual({tuple(row['dip']) for row in rows}, {('kurzintervention',)})


def load_census():
    import importlib.util
    path = _support.ROOT / 'docs' / 'plans' / 'beitraege-as-reden' / 'census.py'
    spec = importlib.util.spec_from_file_location('beitraege_census', path)
    census = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(census)
    return census


class CensusTests(unittest.TestCase):
    # Value: protects=a person shown under a later name or listed under a second DIP id is matched, another person of the surname is not;
    #   fails_when=a name change hides a turn again (18/46 Jantz, 21/10 dos Santos-Wintz), or two persons of one surname are paired
    #   (18/17 Wiese, 20/79 Hahn without a stored id); why_new=found by the ship review and on PR 214; seam=none
    def test_the_same_person_is_matched_and_a_namesake_is_not(self):
        census = load_census()
        for dip_ids, shown, printed, person_id, titel, expected in (
                ({'1691'}, 'Christina Jantz-Herrmann', 'Christina Jantz', '1691', 'Christina Anders, MdB, SPD', True),
                (set(), 'Christina Jantz-Herrmann', 'Christina Jantz', '', 'Christina Jantz, MdB, SPD', True),
                ({'615'}, 'Henning Otte', 'Henning Otte', '8226', 'Henning Otte, MdB, CDU/CSU', True),
                (set(), 'Matthias W. Birkwald', 'Matthias W. Birkwald', '', 'Matthias W. Birkwald, MdB, DIE LINKE', True),
                ({'1792'}, 'Dirk Wiese', 'Dirk Wiese', '1651', 'Heinz Wiese (Ehingen), MdB, CDU/CSU', False),
                (set(), 'Florian Hahn', 'Florian Hahn', '7811', 'Dr. André Hahn, MdB, DIE LINKE', False),
                ({'7471'}, 'Dr. Till Steffen', 'Dr. Till Steffen', '8188', 'Dr. Thomas Steffen, Staatssekr.', False),
                (set(), '', '', '', '', False)):
            with self.subTest(shown=shown, titel=titel):
                unit = {'dip_ids': dip_ids, 'names': {census.full_name(shown), census.full_name(printed)}}
                act = {'person_id': person_id, 'name': census.full_name(titel)}
                self.assertEqual(census.same_person(unit, act), expected)

    # Value: protects=the census proposes DIP's decided kind, flags a row a reader must read, and proposes nothing for a kind the owner left
    #   a Rede; fails_when=a later census (a new sitting) lists doubtful rows as clear; why_new=new script; seam=none
    def test_the_proposal_flags_what_must_be_read(self):
        census = load_census()
        unit = {'stored': 'rede', 'match': 'exact', 'chars': 900, 'speaker': 'Petra Sitte', 'text': 'Herr Kollege, nein.'}
        grant = 'Zu einer Kurzintervention hat Frau Sitte das Wort.'
        self.assertEqual(census.proposal(unit, 'kurzintervention', grant, 'Hirte'), ('kurzintervention', ''))
        self.assertEqual(census.proposal(unit, 'erklaerung_31', 'Eine Erklärung nach § 31.', 'Hirte'), ('erklaerung', ''))
        for changed, chair, previous, reason in (({'match': 'near'}, grant, 'Hirte', 'page'), ({'chars': 9000}, grant, 'Hirte', 'long'),
                                                 ({}, grant, 'Sitte', 'same speaker'), ({}, 'Nächste Rednerin ist Frau Sitte.', 'Hirte', 'next speaker'),
                                                 ({}, 'Eine Erklärung zur Aussprache.', 'Hirte', 'erklaerung_30')):
            with self.subTest(reason):
                kind, read = census.proposal({**unit, **changed}, 'kurzintervention', chair, previous)
                self.assertEqual(kind, 'kurzintervention')
                self.assertIn(reason, read)
        self.assertEqual(census.proposal(unit, 'geschaeftsordnung', '', 'Hirte')[0], '')


if __name__ == '__main__':
    unittest.main()
