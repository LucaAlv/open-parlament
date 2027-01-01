"""The page of a Rede whose Inhaltsverzeichnis entry does not name its Rede-ID: WP 18 and 19
print entries with no ``<xref>`` ("Kerstin Kassner (DIE LINKE) 11097 A", 18/115) and entries
whose ``rid`` is the id of no ``<rede>`` in the file (18/26 ``ID1802602900``)."""

import json
import re
import unittest

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path

import build_site
import reviewed_units
import validate_dip_protocol as dip
from test_presidium_kinds import entry, redner, rede

HEIN = redner('11000001', 'Hein', 'DIE LINKE', first='Rosemarie', printed='Rosemarie Hein (DIE LINKE):')
BECK = redner('11000002', 'Beck', 'BÜNDNIS 90/DIE GRÜNEN', first='Volker', printed='Volker Beck (BÜNDNIS 90/DIE GRÜNEN):')
OTHER = redner('11000003', 'Gast', 'CDU/CSU', first='Bernd', printed='Bernd Gast (CDU/CSU):')
CHAIR = '<name>Vizepräsidentin Petra Pau: </name>'
SPEECH = '<p>Frau Präsidentin! Liebe Kolleginnen und Kollegen! Eine Rede zur Sache mit Inhalt.</p>'


def anchor(page):
    number, quadrant = page.split()
    return f'<a href="S{number}" typ="druckseitennummer"><seite>{number}</seite> <seitenbereich>{quadrant}</seitenbereich></a>'


def listed(text, page, rid=None, redner_id=None, tagged=None):
    """One ``<ivz-eintrag>`` as WP 18 and 19 print it; ``tagged`` is the name inside its ``<redner>``."""
    tag = f'<redner id="{redner_id}"><name><nachname>{tagged or text.split(" (")[0]}</nachname></name></redner>' if redner_id else ''
    place = anchor(page)
    if rid:
        number, quadrant = page.split()
        place = f'<xref ref-type="rede" rid="{rid}" pnr="{number}" div="{quadrant}">{place}</xref>'
    return f'<ivz-eintrag><ivz-eintrag-inhalt>{tag}{text} </ivz-eintrag-inhalt>{place}</ivz-eintrag>'


def block(title, *entries):
    return f'<ivz-block><ivz-block-titel>{title}:</ivz-block-titel>{"".join(entries)}</ivz-block>'


def top(top_id, *body):
    return f'<tagesordnungspunkt top-id="{top_id}"><p klasse="T_NaS">Beratung des Antrags</p>{"".join(body)}</tagesordnungspunkt>'


def parse(blocks, tops, entries=()):
    return parse_source(
        '<dbtplenarprotokoll wahlperiode="18" sitzung-nr="26"><vorspann><inhaltsverzeichnis>' + ''.join(blocks)
        + '</inhaltsverzeichnis></vorspann><sitzungsverlauf>' + ''.join(tops) + '</sitzungsverlauf></dbtplenarprotokoll>', entries)


def parse_source(source, entries=()):
    reviewed_units.use(list(entries))
    try:
        return dip.parse_protocol_xml(source)
    finally:
        reviewed_units.use(_support.DEMO_ENTRIES)


def pages(parsed):
    return {speech['rede_id']: speech['source_page'] for item in parsed['agenda_items'] for speech in item['speeches']}


T5 = 'Tagesordnungspunkt 5'
REST = rede('ID2', OTHER, SPEECH)
REST_LISTED = listed('Bernd Gast (CDU/CSU)', '2044 B', rid='ID2')


class ListedPageTests(unittest.TestCase):
    # Value: protects=the page the Inhaltsverzeichnis prints for a Rede in an entry that names no Rede-ID; fails_when=only
    #   <xref rid> entries are read; why_new=new rule; seam=none
    def test_an_entry_without_a_rede_id_gives_the_rede_of_that_person_its_page(self):
        parsed = parse([block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 A'), REST_LISTED)],
                       [top(T5, rede('ID1', HEIN, SPEECH), REST)])
        self.assertEqual(pages(parsed), {'ID1': {'page': 2043, 'quadrant': 'A'}, 'ID2': {'page': 2044, 'quadrant': 'B'}})
        self.assertEqual(parsed['agenda_items'][0]['page_range'],
                         {'start': {'page': 2043, 'quadrant': 'A'}, 'end': {'page': 2044, 'quadrant': 'B'}})

    # Value: protects=the form of 18/26, where the entry's rid is the id of no <rede>, and the marker one page before it
    #   does not overrule the entry; fails_when=such an entry counts as another Rede's, or the marker's page is stored;
    #   why_new=new rule; seam=none
    def test_an_entry_whose_rede_id_no_rede_has_gives_its_page_even_one_page_after_the_marker(self):
        marked = SPEECH.replace('Eine Rede', '<a id="S2042" name="S2042" typ="druckseitennummer"/>Eine Rede')
        parsed = parse([block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 A', rid='ID1802602900', redner_id='11000001'), REST_LISTED)],
                       [top(T5, rede('ID0', BECK, marked), rede('ID1', HEIN, SPEECH), REST)])
        self.assertEqual(pages(parsed), {'ID0': None, 'ID1': {'page': 2043, 'quadrant': 'A'}, 'ID2': {'page': 2044, 'quadrant': 'B'}})

    # Value: protects=a minister's entry, which prints the role short, and a role that ran into the page anchor (18/33);
    #   fails_when=only Fraktionen are compared, or the anchor's page is read from its <seite>; why_new=new rule; seam=none
    def test_a_speaker_listed_with_a_role_is_matched_by_name_and_role(self):
        minister = redner('999990001', 'Gabriel', role='Bundesminister für Wirtschaft und Energie', first='Sigmar',
                          printed='Sigmar Gabriel, Bundesminister für Wirtschaft und Energie:')
        run_in = ('<ivz-eintrag><ivz-eintrag-inhalt>Sigmar Gabriel, Bundesminister  </ivz-eintrag-inhalt><a href="SBMWi" '
                  'typ="druckseitennummer"><seite>BMWi</seite> <seitenbereich>. . . .  2697 C</seitenbereich></a></ivz-eintrag>')
        for entry_, page in ((listed('Sigmar Gabriel, Bundesminister BMWi', '2697 C'), {'page': 2697, 'quadrant': 'C'}),
                             (run_in, {'page': 2697, 'quadrant': 'C'}),
                             (listed('Sigmar Gabriel, Staatsminister BK', '2697 C'), None),
                             (listed('Sigmar Gabriel (SPD)', '2697 C'), None)):
            with self.subTest(entry_):
                parsed = parse([block(T5, entry_, REST_LISTED)], [top(T5, rede('ID1', minister, SPEECH), REST)])
                self.assertEqual(pages(parsed)['ID1'], page)

    # Value: protects=no page from an entry that belongs to another Rede of the same person; fails_when=an entry with the id of a
    #   <rede> counts as unclaimed; why_new=new rule; seam=none
    def test_an_entry_that_names_another_rede_is_never_used(self):
        parsed = parse([block(T5, listed('Rosemarie Hein (DIE LINKE)', '2044 B', rid='ID2'))],
                       [top(T5, rede('ID1', HEIN, SPEECH), rede('ID2', HEIN, SPEECH))])
        self.assertEqual(pages(parsed), {'ID1': None, 'ID2': {'page': 2044, 'quadrant': 'B'}})

    # Value: protects=no guess between a person's entries, Reden and other turns in one TOP: an entry with no Rede-ID may
    #   be a Zwischenfrage's; fails_when=the first of several is taken; why_new=new rule; seam=none
    def test_only_one_entry_for_a_persons_only_turn_gives_a_page(self):
        hein = listed('Rosemarie Hein (DIE LINKE)', '2043 A')
        question = (CHAIR + '<p>Erlauben Sie eine Zwischenfrage der Kollegin Hein?</p>' + OTHER + '<p>Ja, bitte.</p>'
                    + HEIN + '<p>Herr Kollege, warum hat die Bundesregierung dazu nichts gesagt?</p>' + OTHER + '<p>Weil es so ist.</p>')
        first = rede('ID1', HEIN, SPEECH)
        for name, blocks, tops in (
                ('two entries', [block(T5, hein, listed('Rosemarie Hein (DIE LINKE)', '2045 D'), REST_LISTED)], [top(T5, first, REST)]),
                ('two Reden', [block(T5, hein, REST_LISTED)], [top(T5, first, REST, rede('ID3', HEIN, SPEECH))]),
                ('a Zwischenfrage', [block(T5, hein, REST_LISTED)], [top(T5, first, rede('ID2', OTHER, SPEECH + question))]),
                ('a turn in the other TOP of the block', [block(T5, hein, REST_LISTED, listed('Bernd Gast (CDU/CSU)', '2046 B', rid='ID4'))],
                 [top(T5, first, REST), top('Zusatzpunkt 1', rede('ID3', HEIN, SPEECH), rede('ID4', OTHER, SPEECH))])):
            with self.subTest(name):
                got = pages(parse(blocks, tops))
                self.assertIsNone(got['ID1'])
                self.assertIsNone(got.get('ID3'))
                self.assertEqual(got['ID2'], {'page': 2044, 'quadrant': 'B'})

    # Value: protects=the person's identity: the Redner-ID where the entry has one, else full name and Fraktion;
    #   fails_when=a namesake's page is taken; why_new=new rule; seam=none
    def test_a_namesake_is_not_the_person(self):
        for name, entry_ in (('surname only', listed('Hein (DIE LINKE)', '2043 A')), ('first name', listed('Anna Hein (DIE LINKE)', '2043 A')),
                             ('Fraktion', listed('Rosemarie Hein (SPD)', '2043 A')),
                             ('Redner-ID', listed('Rosemarie Hein (DIE LINKE)', '2043 A', redner_id='11009999'))):
            with self.subTest(name):
                parsed = parse([block(T5, entry_, REST_LISTED)], [top(T5, rede('ID1', HEIN, SPEECH), REST)])
                self.assertIsNone(pages(parsed)['ID1'])

    # Value: protects=the page of a Rede from an entry that is none, in every form WP 18 to 21 print beside the speaker's
    #   name; fails_when=the name is searched in the entry instead of being all of it; why_new=new rule; seam=none
    def test_an_entry_that_is_no_rede_gives_no_page(self):
        for text in ('Rosemarie Hein (DIE LINKE) (Erklärung nach § 31 GO)', 'Rosemarie Hein (DIE LINKE) ( § 30 GO)',
                     'Rosemarie Hein (DIE LINKE) (zur Geschäftsordnung)', 'Rosemarie Hein (DIE LINKE) Antwort',
                     'Zusatzfrage Rosemarie Hein (DIE LINKE)', 'Rosemarie Hein (DIE LINKE) Heike Hänsel (DIE LINKE)',
                     'Volker Beck (Köln) (BÜNDNIS 90/DIE GRÜNEN) Rosemarie Hein (DIE LINKE)',
                     'Erklärung nach § 31 GO der Abgeordneten Rosemarie Hein (DIE LINKE) zu den Abstimmungen über',
                     'Neuabdruck der Kurzintervention der Abgeordneten Rosemarie Hein (DIE LINKE) (38. Sitzung, Tagesordnungspunkt 1)',
                     'Antrag der Abgeordneten Rosemarie Hein, Sigrid Hupach, weiterer Abgeordneter und der Fraktion DIE LINKE: '
                     'Kooperationsverbot abschaffen Drucksache 18/588', 'Rosemarie Hein', ''):
            with self.subTest(text):
                parsed = parse([block(T5, listed(text, '2043 A'), REST_LISTED)], [top(T5, rede('ID1', HEIN, SPEECH), REST)])
                self.assertIsNone(pages(parsed)['ID1'])

    # Value: protects=a page from the Rede's own TOP: the block that lists its other Reden, else the block of its title;
    #   fails_when=the sitting is searched for the name, or a TOP whose Reden the block lists under no id gets no page (18/7 to 18/83);
    #   why_new=new rule; seam=none
    def test_only_the_block_of_the_redes_own_top_is_read(self):
        hein = listed('Rosemarie Hein (DIE LINKE)', '2043 A')
        page = {'page': 2043, 'quadrant': 'A'}
        for name, blocks, tops, want in (
                ('another TOP', [block(T5, REST_LISTED), block('Tagesordnungspunkt 6', hein)], [top(T5, rede('ID1', HEIN, SPEECH), REST)], None),
                ('by its title', [block(T5, hein)], [top(T5, rede('ID1', HEIN, SPEECH))], page),
                ('a title two blocks print', [block(T5, hein), block(T5)], [top(T5, rede('ID1', HEIN, SPEECH))], page),
                ('its Reden under another title', [block('Einzelplan 17', hein, REST_LISTED), block(T5)],
                 [top(T5, rede('ID1', HEIN, SPEECH), REST)], page)):
            with self.subTest(name):
                self.assertEqual(pages(parse(blocks, tops))['ID1'], want)

    # Value: protects=no page where the Sitzungsverlauf contradicts the entry; fails_when=an entry more than one page from
    #   the last page marker before the Rede is used; why_new=new rule; seam=none
    def test_a_page_marker_more_than_one_page_away_refuses_the_entry(self):
        for number, want in ((2041, None), (2042, 2043), (2043, 2043), (2044, 2043), (2045, None)):
            with self.subTest(number):
                before = REST.replace('Eine Rede', f'<a id="S{number}" name="S{number}" typ="druckseitennummer"/>Eine Rede')
                parsed = parse([block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 A'), REST_LISTED)],
                               [top(T5, before, rede('ID1', HEIN, SPEECH))])
                self.assertEqual((pages(parsed)['ID1'] or {}).get('page'), want)

    # Value: protects=a reviewed join of two <rede> is checked against pages listed by Rede-ID alone; fails_when=a page matched
    #   by name lets join_own_words accept an entry it refuses today; why_new=new rule; seam=reviewed
    def test_a_page_matched_by_name_does_not_open_a_reviewed_join(self):
        host = rede('ID1', OTHER, SPEECH + CHAIR + '<p>Das Wort hat die Kollegin Rosemarie Hein.</p>' + HEIN + SPEECH
                    + CHAIR + '<p>Frau Kollegin, kommen Sie bitte zum Schluss.</p>')
        rest = rede('ID2', HEIN, '<p>Ja, gerne. Und damit zum Schluss.</p>')
        join = {**entry('ID2', '11000001', 'own_words', '18/26'), 'page': '2043A'}
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'the Inhaltsverzeichnis gives no page'):
            parse([block(T5, listed('Bernd Gast (CDU/CSU)', '2042 B'), listed('Rosemarie Hein (DIE LINKE)', '2044 A', rid='ID2'))],
                  [top(T5, host, rest)], [join])

    # Value: protects=the start of a Rede printed as two <rede>, where the Inhaltsverzeichnis can print the place of the second
    #   half alone (18/98 Valerie Wilms); fails_when=that place is taken for the start; why_new=new rule; seam=reviewed
    def test_a_rede_joined_from_two_takes_no_page_by_name(self):
        parts = [rede('ID1', HEIN, SPEECH + CHAIR + '<p>Frau Kollegin, bitte.</p>'), rede('ID2', HEIN, '<p>Ja, gerne. Und damit zum Schluss.</p>')]
        for joined, want in (([{**entry('ID2', '11000001', 'own_words', '18/26'), 'page': ''}], {'ID1': None}), ([], {'ID1': None, 'ID2': None})):
            with self.subTest(joined):
                parsed = parse([block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 A'))], [top(T5, *parts)], joined)
                self.assertEqual(pages(parsed), want)


GAST_ID, BECK_ID, HEIN_ID = '11000003', '11000002', '11000001'


class OtherPersonsEntryTests(unittest.TestCase):
    """An entry whose ``rid`` is the id of a ``<rede>`` somebody else gives (19/33, 19/162: the ids shifted by one)."""

    def one(self, speaker, entry, body=SPEECH):
        return pages(parse([block(T5, entry)], [top(T5, rede('ID1', speaker, body))]))['ID1']

    # Value: protects=Kerstin Radomski's page in 19/33, printed under the id of the Rede before hers; fails_when=an entry stays with
    #   the id it carries; why_new=her Rede had none; seam=none
    def test_an_entry_under_another_redes_id_gives_its_speaker_the_page(self):
        parsed = parse([block(T5, listed('Rosemarie Hein (DIE LINKE)', '2044 B', rid='ID2', redner_id=HEIN_ID))],
                       [top(T5, rede('ID2', OTHER, SPEECH), rede('ID1', HEIN, SPEECH))])
        self.assertEqual(pages(parsed), {'ID2': None, 'ID1': {'page': 2044, 'quadrant': 'B'}})

    # Value: protects=each Rede has the page of the entry that names its speaker where the ids are shifted by one, and the first
    #   one, which no entry names, has none; fails_when=the page goes by the rid alone; why_new=67 wrong pages; seam=none
    def test_a_rede_takes_the_page_of_the_entry_that_names_its_speaker(self):
        entries = [listed('Volker Beck (BÜNDNIS 90/DIE GRÜNEN)', '2043 A', rid='ID1', redner_id=BECK_ID),
                   listed('Bernd Gast (CDU/CSU)', '2044 B', rid='ID2', redner_id=GAST_ID)]
        parsed = parse([block(T5, *entries)], [top(T5, rede('ID1', HEIN, SPEECH), rede('ID2', BECK, SPEECH), rede('ID3', OTHER, SPEECH))])
        self.assertEqual(pages(parsed), {'ID1': None, 'ID2': {'page': 2043, 'quadrant': 'A'}, 'ID3': {'page': 2044, 'quadrant': 'B'}})
        self.assertEqual(parsed['agenda_items'][0]['page_range'],
                         {'start': {'page': 2043, 'quadrant': 'A'}, 'end': {'page': 2044, 'quadrant': 'B'}})

    # Value: protects=somebody else is told by the Redner-ID, a shared surname or not (18/237 lists Sebastian Hartmann for Michael
    #   Hartmann), and with no id by the full name and Fraktion; fails_when=the surname decides; why_new=new rule; seam=none
    def test_a_namesake_is_somebody_else(self):
        for case, entry_ in (('another id', listed('Rainer Hein (DIE LINKE)', '2043 A', rid='ID1', redner_id=BECK_ID)),
                             ('no id, another first name', listed('Rainer Hein (DIE LINKE)', '2043 A', rid='ID1')),
                             ('no id, another Fraktion', listed('Rosemarie Hein (SPD)', '2043 A', rid='ID1'))):
            with self.subTest(case):
                self.assertIsNone(self.one(HEIN, entry_))

    # Value: protects=a right page is not lost to a name printed another way, a merged record, one person under two Redner-IDs
    #   (19/1 Buschmann), or an entry that names nobody; fails_when=any difference counts; why_new=the scan's variants; seam=none
    def test_another_spelling_of_the_same_speaker_keeps_the_page(self):
        aken = redner('11000001', 'Aken', 'DIE LINKE', first='Jan', printed='Jan van Aken (DIE LINKE):')
        bayaz = redner('11000001', 'Özoğuz', 'SPD', first='Aydan', printed='Aydan Özoğuz (SPD):')
        merged = redner('11000001 999990074', 'SchulzeSchulze', 'SPDSPD', first='SvenjaSvenja', printed='Svenja Schulze (SPD):')
        for case, speaker, entry_ in (
                ('particle', aken, listed('Jan van Aken (DIE LINKE)', '2043 A', rid='ID1', redner_id=HEIN_ID)),
                ('no diacritic, no space', bayaz, listed('AydanÖzoguz (SPD)', '2043 A', rid='ID1', redner_id=HEIN_ID)),
                ('merged record', merged, listed('Svenja Schulze (SPD)', '2043 A', rid='ID1', redner_id='999990074')),
                ('another first name under the same id', HEIN, listed('Rainer Hein (DIE LINKE)', '2043 A', rid='ID1', redner_id=HEIN_ID)),
                ('two ids', HEIN, listed('Rosemarie Hein (DIE LINKE)', '2043 A', rid='ID1', redner_id='11009999')),
                ('no name', HEIN, listed('(152. Sitzung, Tagesordnungspunkt 14)', '2043 A', rid='ID1')),
                ('no text', HEIN, listed('', '2043 A', rid='ID1')),
                ('unclosed Fraktion', HEIN, listed('Rosemarie Hein (DIE', '2043 A', rid='ID1', redner_id=HEIN_ID))):
            with self.subTest(case):
                self.assertEqual(self.one(speaker, entry_), {'page': 2043, 'quadrant': 'A'})

    # Value: protects=an entry that carries one person's Redner-ID and prints another's name gives neither a page: the place is
    #   the first one's in 21/6 and the second one's in 21/30; fails_when=either half is believed; why_new=25 entries; seam=none
    def test_an_entry_that_contradicts_itself_gives_no_page(self):
        entry_ = listed('Volker Beck (BÜNDNIS 90/DIE GRÜNEN)', '2043 A', rid='ID1', redner_id=HEIN_ID, tagged='Hein')
        parsed = parse([block(T5, entry_)], [top(T5, rede('ID1', HEIN, SPEECH), rede('ID2', BECK, SPEECH))])
        self.assertEqual(pages(parsed), {'ID1': None, 'ID2': None})


class SplitRedePageTests(unittest.TestCase):
    """A Rede printed inside another person's ``<rede>``, which the parser splits off (``<id>:<n>``)."""

    HOST = rede('ID1', OTHER, SPEECH + CHAIR + '<p>Das Wort hat die Kollegin Rosemarie Hein.</p>' + HEIN + SPEECH)

    # Value: protects=the page of a Rede that begins later than the <rede> it is printed in; fails_when=it takes the page of
    #   the <rede> around it, as 124 stored Reden did; why_new=wrong pages; seam=none
    def test_a_split_off_rede_takes_the_page_of_its_own_entry(self):
        entries = [listed('Bernd Gast (CDU/CSU)', '2042 B', rid='ID1'), listed('Rosemarie Hein (DIE LINKE)', '2043 A')]
        parsed = parse([block(T5, *entries)], [top(T5, self.HOST)])
        self.assertEqual(pages(parsed), {'ID1': {'page': 2042, 'quadrant': 'B'}, 'ID1:2': {'page': 2043, 'quadrant': 'A'}})
        self.assertEqual(parsed['agenda_items'][0]['page_range'],
                         {'start': {'page': 2042, 'quadrant': 'B'}, 'end': {'page': 2043, 'quadrant': 'A'}})

    # Value: protects=no page rather than another person's where the Inhaltsverzeichnis has no entry for the split-off Rede;
    #   fails_when=the page of the <rede> around it stands in; why_new=wrong pages; seam=none
    def test_a_split_off_rede_with_no_entry_has_no_page(self):
        parsed = parse([block(T5, listed('Bernd Gast (CDU/CSU)', '2042 B', rid='ID1'))], [top(T5, self.HOST)])
        self.assertEqual(pages(parsed), {'ID1': {'page': 2042, 'quadrant': 'B'}, 'ID1:2': None})


def reviewed_page(rede_id, redner_id, page, printed='', **fields):
    """A ``page`` entry: where the PDF of the Protokoll prints the beginning of a Rede."""
    return {**entry(rede_id, redner_id, 'page', '18/26'), 'page': page, 'printed': printed, 'source': 'pdf', 'dip': page, **fields}


class ReviewedPageTests(unittest.TestCase):
    """``page`` entries of scripts/reviewed_units.json (owner decision of 2026-12-23)."""

    UNLISTED = [block(T5, listed('Bernd Gast (CDU/CSU)', '2044 B', rid='ID2'))]
    TWO = [top(T5, rede('ID1', HEIN, SPEECH), REST)]

    # Value: protects=a Rede the Inhaltsverzeichnis gives no page has the one read in the PDF, and its TOP begins there;
    #   fails_when=the entry is not applied, or the range misses it; why_new=new kind; seam=reviewed
    def test_an_entry_gives_a_rede_its_page(self):
        parsed = parse(self.UNLISTED, self.TWO, [reviewed_page('ID1', HEIN_ID, '2043A')])
        self.assertEqual(pages(parsed), {'ID1': {'page': 2043, 'quadrant': 'A'}, 'ID2': {'page': 2044, 'quadrant': 'B'}})
        self.assertEqual(parsed['agenda_items'][0]['page_range']['start'], {'page': 2043, 'quadrant': 'A'})

    # Value: protects=a place the Inhaltsverzeichnis misprints gives way to the PDF's, printed by id or by name (E22: 18/7,
    #   18/74); fails_when=the misprint stands; why_new=new kind; seam=reviewed
    def test_an_entry_corrects_the_place_it_says_is_misprinted(self):
        for case, printed in (('by id', listed('Rosemarie Hein (DIE LINKE)', '2043 D', rid='ID1')),
                              ('by name', listed('Rosemarie Hein (DIE LINKE)', '2043 D'))):
            with self.subTest(case):
                parsed = parse([block(T5, printed, REST_LISTED)], self.TWO, [reviewed_page('ID1', HEIN_ID, '2043B', '2043D')])
                self.assertEqual(pages(parsed)['ID1'], {'page': 2043, 'quadrant': 'B'})

    # Value: protects=a Rede zu Protokoll in an annex has the place the PDF prints (18/133 Wagner, 13057 D, listed 13058 A), and a
    #   stale entry for one stops the run; fails_when=only the Reden of a TOP are corrected; why_new=such an entry stopped the
    #   sitting; seam=reviewed
    def test_an_entry_corrects_a_rede_zu_protokoll(self):
        source = ('<dbtplenarprotokoll wahlperiode="18" sitzung-nr="26"><vorspann><inhaltsverzeichnis>'
                  + block(T5, listed('Rosemarie Hein (DIE LINKE)', '2050 A', rid='ID1')) + '</inhaltsverzeichnis></vorspann><sitzungsverlauf>'
                  + top(T5, REST) + '</sitzungsverlauf><anlagen><anlage><anlagen-text anlagen-typ="Zu Protokoll gegebene Reden">'
                  + rede('ID1', HEIN, SPEECH) + '</anlagen-text></anlage></anlagen></dbtplenarprotokoll>')
        for case, entries, want in (('listed', [], {'page': 2050, 'quadrant': 'A'}),
                                    ('corrected', [reviewed_page('ID1', HEIN_ID, '2049D', '2050A')], {'page': 2049, 'quadrant': 'D'})):
            with self.subTest(case):
                unit, = parse_source(source, entries)['sitting_contributions']
                self.assertEqual((unit['kind'], unit['source_page']), ('zu_protokoll', want))
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'gives 2050A, the entry says 2050B'):
            parse_source(source, [reviewed_page('ID1', HEIN_ID, '2049D', '2050B')])

    # Value: protects=an item whose Reden get another page has the DIP records of that page after a replay (19/118 repeats page
    #   14524 for 60 Reden); fails_when=a replay moves the page range and keeps the positions of the old one; why_new=only a split
    #   section and a restored heading were matched again; seam=reviewed
    def test_a_replay_matches_the_dip_records_of_an_item_whose_pages_move(self):
        item = top(T5, rede('ID1', HEIN, SPEECH))
        listed_wrong = [block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 B', rid='ID1'))]
        before, after = (parse(listed_wrong, [item], entries) for entries in ([], [reviewed_page('ID1', HEIN_ID, '2051B', '2043B')]))
        records = [{'id': number, 'titel': 'Beratung des Antrags', 'fundstelle': {'seite': f'{page}B', 'anfangsseite': page, 'endseite': page}}
                   for number, page in (('1', 2043), ('2', 2051))]
        report = {'protocol': {'dokumentnummer': '18/26', 'reviewed_digest': before['reviewed_digest']},
                  'agenda_items': [{'index': before['agenda_items'][0]['index'], **dip.xml_top_fields(before['agenda_items'][0]),
                                    'api': dip.api_fields(before['agenda_items'][0], records, [], lambda _: []), 'votes': []}],
                  'api_records': {'vorgangspositionen': records, 'aktivitaeten': []}}
        self.assertEqual([p['id'] for p in report['agenda_items'][0]['api']['positions']], ['1'])
        dip.reparse_report_xml(report, after)
        self.assertEqual([p['id'] for p in report['agenda_items'][0]['api']['positions']], ['2'])

    # Value: protects=such an item gets the Drucksachen of a Vorgang the DIP cache holds only at a later replay, as one replay with
    #   the full cache gives them (20/80 Zusatzpunkt 15), also after the reviewed list changed in between; fails_when=the later replay
    #   sees the range unmoved and drops the note of the missing Vorgang; why_new=the test above replays once; seam=reviewed
    def test_a_vorgang_cached_later_reaches_an_item_whose_pages_moved(self):
        item = top(T5, rede('ID1', HEIN, SPEECH))
        listed_wrong = [block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 B', rid='ID1'))]
        before, after = (parse(listed_wrong, [item], entries) for entries in ([], [reviewed_page('ID1', HEIN_ID, '2051B', '2043B')]))
        record = {'id': '2', 'vorgang_id': 'V2', 'titel': 'Beratung des Antrags', 'fundstelle': {'seite': '2051B', 'anfangsseite': 2051, 'endseite': 2051}}
        report = {'protocol': {'dokumentnummer': '18/26', 'reviewed_digest': before['reviewed_digest']},
                  'agenda_items': [{'index': before['agenda_items'][0]['index'], **dip.xml_top_fields(before['agenda_items'][0]),
                                    'api': dip.api_fields(before['agenda_items'][0], [record], [], lambda _: []), 'votes': []}],
                  'api_records': {'vorgangspositionen': [record], 'aktivitaeten': []}}
        dip.reparse_report_xml(report, after)
        self.assertEqual(report['protocol']['uncached_vorgaenge'], ['V2'])
        dip.reparse_report_xml(report, {**after, 'reviewed_digest': 'another list'})
        self.assertEqual(report['protocol']['uncached_vorgaenge'], ['V2'])
        paper = {'dokumentnummer': '18/477', 'vorgang_id': 'V2'}
        dip.reparse_report_xml(report, {**after, 'reviewed_digest': 'another list'}, {'V2': {'drucksachen': [paper]}})
        self.assertEqual(report['agenda_items'][0]['api']['linked_drucksachen'], [paper])
        self.assertNotIn('uncached_vorgaenge', report['protocol'])

    # Value: protects=an entry that no longer fits stops the run: another speaker, no such Rede, or the Inhaltsverzeichnis now
    #   prints a place the entry does not know of; fails_when=it is passed over or applied; why_new=new kind; seam=reviewed
    def test_an_entry_that_no_longer_fits_stops_the_run(self):
        now_listed = [block(T5, listed('Rosemarie Hein (DIE LINKE)', '2043 A', rid='ID1'), REST_LISTED)]
        for case, blocks, entry_, message in (
                ('another speaker', self.UNLISTED, reviewed_page('ID1', BECK_ID, '2043A'), 'Redner-ID 11000001'),
                ('no such Rede', self.UNLISTED, reviewed_page('ID9', HEIN_ID, '2043A'), 'ID9'),
                ('printed now', now_listed, reviewed_page('ID1', HEIN_ID, '2043A'), 'gives 2043A, the entry says nothing'),
                ('printed otherwise', now_listed, reviewed_page('ID1', HEIN_ID, '2043B', '2043D'), 'gives 2043A, the entry says 2043D'),
                ('misprint gone', self.UNLISTED, reviewed_page('ID1', HEIN_ID, '2043B', '2043D'), 'gives nothing, the entry says 2043D')):
            with self.subTest(case), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, message):
                parse(blocks, self.TWO, [entry_])

    # Value: protects=a Rede the XML files under the wrong item stands, counts and gives its page under the one the PDF prints
    #   it in (21/30 Gottschalk); fails_when=the next item begins on a page of the one before; why_new=TOP 6 of 21/30 began on
    #   3182 D, two pages before it is called; seam=reviewed
    def test_an_entry_that_names_the_item_moves_the_rede_there(self):
        blocks = [block(T5, REST_LISTED), block('Tagesordnungspunkt 6', listed('Volker Beck (BÜNDNIS 90/DIE GRÜNEN)', '2047 C', rid='ID3'))]
        tops = [top(T5, REST, '<p klasse="J">Ich schließe die Aussprache.</p>'),
                top('Tagesordnungspunkt 6', rede('ID3', BECK, SPEECH), rede('ID1', HEIN, SPEECH))]
        parsed = parse(blocks, tops, [reviewed_page('ID1', HEIN_ID, '2045A', item=T5)])
        self.assertEqual([[speech['rede_id'] for speech in item['speeches']] for item in parsed['agenda_items']], [['ID2', 'ID1'], ['ID3']])
        self.assertEqual([item['page_range'] for item in parsed['agenda_items']],
                         [{'start': {'page': 2044, 'quadrant': 'B'}, 'end': {'page': 2045, 'quadrant': 'A'}},
                          {'start': {'page': 2047, 'quadrant': 'C'}, 'end': {'page': 2047, 'quadrant': 'C'}}])
        for case, rede_id, item in (('no such item', 'ID1', 'Tagesordnungspunkt 7'), ('already there', 'ID1', 'Tagesordnungspunkt 6'),
                                    ('no such Rede', 'ID9', T5)):
            with self.subTest(case), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, f'18/26 {rede_id} .*{item}'):
                parse(blocks, tops, [reviewed_page(rede_id, HEIN_ID, '2045A', item=item)])

    # Value: protects=Reden on an item that was called, without a debate, before the one the XML files them in stand there, in
    #   order, and keep the page both print (20/54 Boehringer and Ulrich on the elections of Tagesordnungspunkt 11);
    #   fails_when=only an item with a Rede can take one, or a right page counts as a misprint; why_new=two misfiled Reden;
    #   seam=reviewed
    def test_an_entry_moves_reden_to_an_item_that_had_none(self):
        blocks = [block('Tagesordnungspunkt 6', listed('Volker Beck (BÜNDNIS 90/DIE GRÜNEN)', '2047 C', rid='ID3'),
                        listed('Rosemarie Hein (DIE LINKE)', '2045 A', rid='ID1'), REST_LISTED)]
        tops = [top(T5, '<p klasse="J">Wir kommen zu den Wahlen.</p>'),
                top('Tagesordnungspunkt 6', rede('ID1', HEIN, SPEECH), REST, rede('ID3', BECK, SPEECH))]
        entries = [reviewed_page('ID1', HEIN_ID, '2045A', '2045A', item=T5), reviewed_page('ID2', '11000003', '2044B', '2044B', item=T5)]
        parsed = parse(blocks, tops, entries)
        self.assertEqual([[speech['rede_id'] for speech in item['speeches']] for item in parsed['agenda_items']], [['ID1', 'ID2'], ['ID3']])
        self.assertEqual(pages(parsed)['ID1'], {'page': 2045, 'quadrant': 'A'})
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, '2 such items'):
            parse(blocks, [tops[0], *tops], entries)

    # Value: protects=the two Reden of 20/54 on the elections of the Tagesordnungspunkte 11 to 13 do not count for the
    #   Steuergesetz of Tagesordnungspunkt 16; fails_when=an entry is dropped; why_new=two misfiled Reden; seam=reviewed list
    def test_the_two_reden_of_20_54_go_to_the_elections(self):
        moved = {e['rede_id']: (e['item'], e['page']) for e in reviewed_units.load()['20/54'] if e['kind'] == 'page'}
        self.assertEqual(moved, {'ID205410500': ('Tagesordnungspunkt 11', '5887B'), 'ID205410600': ('Tagesordnungspunkt 11', '5887D')})

    # Value: protects=the rule of docs/data-methods.md for a name on the line between two quadrants, two of three (label, PDF
    #   list, DIP); fails_when=the PDF's list wins alone, as for 20/97 Stegner (label and DIP 11733 D, list 11733 C);
    #   why_new=a wrong quadrant; seam=reviewed list
    def test_the_label_and_dip_outvote_the_list_of_the_pdf(self):
        stegner, = [e for e in reviewed_units.load()['20/97'] if e['rede_id'] == 'ID209713400']
        self.assertEqual((stegner['page'], stegner['dip']), ('11733D', '11733D'))

    # Value: protects=the places of 27 units whose Inhaltsverzeichnis entry is wrong, as read in the PDFs of 19 sittings on
    #   2026-12-25 and 26 (18/83 Otte: page 7902, listed 7802); fails_when=an entry is dropped, or one of the two places changes;
    #   why_new=wrong pages in the store; seam=reviewed list
    def test_the_places_the_pdf_disproves_are_corrected(self):
        listed_and_printed = {
            ('18/2', 'ID1800202200'): '63B 63A', ('18/10', 'ID1801001300'): '598D 598C', ('18/17', 'ID1801702200'): '1231D 1231C',
            ('18/22', 'ID1802201500'): '1723D 1723C', ('18/26', 'ID1802601700'): '2023B 2023A', ('18/26', 'ID1802602000'): '2028B 2028A',
            ('18/27', 'ID1802704100'): '2216D 2216C', ('18/39', 'ID1803909000'): '3434C 3434A', ('18/39', 'ID1803909300'): '3437D 3437B',
            ('18/43', 'ID1804303300'): '3891B 3891A', ('18/57', 'ID1805701700'): '5247D 5247C', ('18/63', 'ID1806306800'): '5888D 5888C',
            ('18/66', 'ID1806602800'): '6143B 6143A', ('18/66', 'ID1806610800'): '6250S 6250A', ('18/83', 'ID1808300500'): '7802C 7902C',
            ('18/91', 'ID1809109000'): '8692D 8692C', ('18/94', 'ID1809403500'): '8934C 8934D', ('18/94', 'ID1809406900'): '8977B 8977A',
            ('18/121', 'ID1812105900'): '11800D 11798C', ('18/121', 'ID1812106200'): '11806B 11802B',
            ('18/121', 'ID1812106300'): '11807B 11805A',
            ('18/121', 'ID1812106000'): '11735C 11799D', ('18/133', 'ID1813313700'): '13058A 13057D', ('19/18', 'ID191803200'): '1548FFF 1548A',
            ('20/85', 'ID208507900'): '10136C 10136D', ('20/85', 'ID208510000'): '10159C 10159D', ('21/30', 'ID213017200'): '3192C 3192D'}
        stored = {(sitting, e['rede_id']): f"{e['printed']} {e['page']}" for sitting, entries in reviewed_units.load().items()
                  for e in entries if e['kind'] == 'page'}
        self.assertEqual({unit: stored.get(unit) for unit in listed_and_printed}, listed_and_printed)

    # Value: protects=the six Wortmeldungen zur Geschäftsordnung printed inside another's <rede> are split off as Reden of
    #   their own speaker, each at the place DIP and the Inhaltsverzeichnis print; fails_when=an entry is dropped, or a
    #   place is wrong in `page` and `dip` alike; why_new=the suite stayed green with 6341C for 6340C; seam=reviewed list
    def test_the_reden_zur_geschaeftsordnung_are_split_off_at_their_places(self):
        places = {('18/2', 'ID1800202300:2', '11003764'): '66B', ('18/2', 'ID1800202300:2:2', '11003790'): '67C',
                  ('18/3', 'ID1800301600:2', '11003764'): '98A', ('18/3', 'ID1800301600:2:2', '11003820'): '98C',
                  ('18/3', 'ID1800301600:2:2:2', '11003848'): '99A', ('18/67', 'ID1806700200:2', '11003547'): '6340C'}
        listed = {kind: {(sitting, e['rede_id'], e['redner_id']): e for sitting, entries in reviewed_units.load().items()
                         for e in entries if e['kind'] == kind} for kind in ('nested_rede', 'page', 'erklaerung')}
        self.assertEqual({unit: listed['page'][unit]['page'] for unit in places if unit in listed['page']}, places)
        self.assertEqual([unit for unit in places if unit not in listed['nested_rede']], [])
        self.assertEqual([unit for unit in places if unit in listed['erklaerung']], [])

    # Value: protects=two entries of one unit do not name two places, and Oppermann's in 18/2 says what the PDF lists;
    #   fails_when=a reason keeps the place its page entry disproves (19/33: 3125D against 3125C); why_new=two wrong reasons;
    #   seam=reviewed list
    def test_the_reasons_agree_with_the_places(self):
        for sitting, entries in reviewed_units.load().items():
            page = {e['rede_id']: e['page'] for e in entries if e['kind'] == 'page'}
            for e in entries:
                cited = re.search(r'\(p\. (\d+[A-D])\b', e['reason'])
                if cited and e['rede_id'] in page:
                    with self.subTest(sitting, rede_id=e['rede_id'], kind=e['kind']):
                        self.assertEqual(cited[1], page[e['rede_id']])
        oppermann, = [e for e in reviewed_units.load()['18/2'] if e['rede_id'] == 'ID1800202300:2:2:2']
        self.assertIn('lists the same place', oppermann['reason'])

    # Value: protects=a malformed entry stops before any sitting is read, and one Rede can have a page beside another entry;
    #   fails_when=a typo is stored or the second entry counts as a double; why_new=new kind; seam=reviewed
    def test_the_file_check(self):
        good = reviewed_page('ID1', HEIN_ID, '2043A')
        for case, bad in (('no quadrant', {**good, 'page': '2043'}), ('no page', {**good, 'page': ''}), ('source', {**good, 'source': 'xml'}),
                          ('dip', {**good, 'dip': 'S. 2043'}), ('missing key', {k: v for k, v in good.items() if k != 'printed'}),
                          ('page equals the misprint', {**good, 'printed': '2043A'}), ('no DIP place for source dip', {**good, 'source': 'dip', 'dip': '2044B'}),
                          ('blank item', {**good, 'item': ' '}), ('item of a split part', {**good, 'rede_id': 'ID1:2', 'item': T5})):
            with self.subTest(case), self.assertRaises(reviewed_units.ReviewedUnitsError):
                reviewed_units.use([bad])
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, 'twice'):
            reviewed_units.use([good, {**good, 'page': '2043B'}])
        parsed = parse(self.UNLISTED, self.TWO, [good, entry('ID1', HEIN_ID, 'erklaerung', '18/26')])
        self.assertEqual(parsed['agenda_items'][0]['contributions'][0]['source_page'], {'page': 2043, 'quadrant': 'A'})


class StatedSourceTests(unittest.TestCase):
    # Value: protects=sources.html names the PDF as a source of page numbers with the count DATA.md gives, so the two pages of one release never disagree; fails_when=the sentence is dropped or one of the two counts changes alone; why_new=sources.html said every page but seven is from the XML; seam=none
    def test_the_sources_page_and_data_methods_give_the_same_number_of_pages_from_the_pdf(self) -> None:
        methods = (_support.SCRIPTS.parent / 'docs' / 'data-methods.md').read_text(encoding='utf-8')
        count = re.search(r'\*\*Amtliche PDF \((\d+) Reden\)', methods)[1]
        page = build_site.render_sources_page([], features=build_site.publication_selection())
        self.assertIn(f'Bei {count} Reden, für die das XML keine oder eine falsche Seite druckt, stammt sie aus der amtlichen PDF des Protokolls', page)

    # Value: protects=DATA.md and the methods page give the same number of pages from the PDF, and it is the number of `page` entries that correct one; fails_when=entries are added and one of the texts keeps the old count; why_new=the dictionary still said 456 and five after 24 more entries; seam=reviewed list
    def test_the_data_dictionary_gives_the_number_of_pages_from_the_pdf(self) -> None:
        methods = (_support.SCRIPTS.parent / 'docs' / 'data-methods.md').read_text(encoding='utf-8')
        reden = re.search(r'\*\*Amtliche PDF \((\d+) Reden\)', methods)[1]
        beitraege, withheld, turns = re.search(r'gelten für (\d+) Beiträge, (\w+) zurückgehaltene Einheiten und (\w+) Wortmeldungen', methods).groups()
        number = {'zwei': 2, 'drei': 3, 'vier': 4, 'fünf': 5, 'sechs': 6, 'sieben': 7, 'acht': 8, 'neun': 9}
        corrected = [e for entries in reviewed_units.load().values() for e in entries if e['kind'] == 'page' and e['source'] == 'pdf' and e['page'] != e['printed']]
        self.assertEqual(int(reden) + int(beitraege) + number[withheld] + number[turns], len(corrected))
        tables = json.loads((_support.SCRIPTS / 'data_dictionary.json').read_text(encoding='utf-8'))['tables']
        for table, column, stated in (('speeches', 'page', f'Bei {reden} Reden, für die'), ('speeches', 'page_quadrant', f'Bei {reden} Reden, für die'),
                                      ('contributions', 'page', f'Bei {beitraege} Beiträgen die amtliche PDF')):
            with self.subTest(table=table, column=column):
                self.assertIn(stated, tables[table]['columns'][column]['source'])
        words = {count: word for word, count in number.items()}
        from_dip = [(sitting, e['rede_id']) for sitting, entries in reviewed_units.load().items() for e in entries if e['kind'] == 'page' and e['source'] == 'dip']
        erklaerungen = {(sitting, e['rede_id']) for sitting, entries in reviewed_units.load().items() for e in entries if e['kind'] == 'erklaerung'}
        given, reden_from_dip = words[len(erklaerungen.intersection(from_dip))], words[len(set(from_dip) - erklaerungen)]
        self.assertIn(f'Bei {given} mündlichen Erklärungen und {reden_from_dip} Reden zur Geschäftsordnung', methods)
        self.assertIn(f'bei {given} mündlichen Erklärungen DIP', tables['contributions']['columns']['page']['source'])
        for column in ('page', 'page_quadrant'):
            self.assertIn(f'Bei {reden_from_dip} Reden zur Geschäftsordnung DIP', tables['speeches']['columns'][column]['source'])
        # Four of the eight and Sitte's Rede in 18/3 begin later than anything else in their TOP, so page_end is DIP's place there.
        self.assertIn('Bei je einem TOP in 18/3, 18/89, 18/98, 18/117 und 18/118', tables['agenda_items']['columns']['page_end']['source'])
        for column in ('page_end', 'page_end_quadrant'):
            with self.subTest(table='agenda_items', column=column):
                self.assertIn('DIP', tables['agenda_items']['columns'][column]['source'])
        # The sources page and the list of sources in the methods name them too.
        self.assertIn(f'Bei {reden_from_dip} Reden zur Geschäftsordnung', build_site.render_sources_page([], features=build_site.publication_selection()))
        self.assertIn(f'**DIP ({reden_from_dip} Reden', methods)



if __name__ == '__main__':
    unittest.main()
