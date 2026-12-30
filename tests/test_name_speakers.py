"""Speakers printed as <name> who are not the chair (ADR 0004 amendment
2026-11-22, docs/plans/name-tag-speakers.md): each is stored as the reviewed
list says, and an unlisted one is withheld or refuses its sitting."""

import json
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import _support
import reviewed_units
import speech_kinds as sk
import validate_dip_protocol as dip
from test_presidium_kinds import entry, redner, rede

HOST = redner('11000001', 'Meier', 'SPD', first='Anna', printed='Anna Meier (SPD):')
OTHER = redner('11000002', 'Gast', 'CDU/CSU', first='Bernd', printed='Bernd Gast (CDU/CSU):')
CHAIR = '<name>Vizepräsidentin Edelgard Bulmahn: </name>'
SPEECH = '<p>Frau Präsidentin! Liebe Kolleginnen und Kollegen! Eine Rede zur Sache mit Inhalt.</p>'


def name(tag):
    return f'<name>{tag} : </name>\n'


def listed(rede_id, tag, kind, redner_id, sitting_='18/30'):
    return {**entry(rede_id, redner_id, kind, sitting_), 'name': tag}


def document(body, wp=18, nr=30, heading='Haushaltsgesetz 2014', beginn=''):
    return (f'<dbtplenarprotokoll wahlperiode="{wp}" sitzung-nr="{nr}"><sitzungsverlauf>'
            f'<sitzungsbeginn>{beginn}</sitzungsbeginn>'
            f'<tagesordnungspunkt top-id="T1"><p klasse="T_NaS">{heading}</p>{body}</tagesordnungspunkt>'
            f'</sitzungsverlauf></dbtplenarprotokoll>')


def parse(body, entries=(), **kwargs):
    reviewed_units.use(list(entries))
    try:
        return dip.parse_protocol_xml(document(body, **kwargs))
    finally:
        reviewed_units.use(_support.DEMO_ENTRIES)


def top(parsed):
    return parsed['agenda_items'][0]


def speeches(parsed):
    return [(s['rede_id'], s['speaker']['xml_redner_id'], s['text']) for s in top(parsed)['speeches']]


class ChairParagraphTests(unittest.TestCase):
    """The chair's label printed as an ordinary paragraph (19/87, 19/135, 20/188): what follows it is the chair's."""

    def _own_words(self, label, klasse=' klasse="O"'):
        after = f'<p{klasse}>{label}</p><p klasse="J">Nächster Redner ist der Kollege Gast.</p>'
        parsed = parse(rede('ID1', HOST, SPEECH + '<name>Vizepräsidentin Edelgard Bulmahn: </name><p>Bitte zum Ende.</p>'
                            + HOST + '<p>Vielen Dank.</p>' + after))
        return speeches(parsed)[0][2].split('\n', 1)[1]

    def test_the_label_and_the_words_after_it_leave_the_rede(self):
        for klasse in (' klasse="O"', ' klasse="J"', ''):
            with self.subTest(klasse):
                self.assertEqual(self._own_words('Vizepräsidentin Edelgard Bulmahn:', klasse), 'Vielen Dank.')

    def test_only_the_whole_label_of_someone_who_chairs_the_sitting_is_one(self):
        for words in ('Vizepräsident hier im Hohen Haus, wörtlich:',  # 20/161
                      'Vizepräsidentin Erika Probe:', 'Vizepräsidentin Edelgard Bulmahn hat gesagt:',
                      'Vizepräsidentin Edelgard Bulmahn: Danke', 'Vizepräsidentin Edelgard Bulmahn',
                      'Und ich darf, Herr Präsident, mit Ihrer Erlaubnis zitieren:'):  # 19/173
            with self.subTest(words):
                self.assertEqual(self._own_words(words), f'Vielen Dank.\n{words}\nNächster Redner ist der Kollege Gast.')

    def test_a_label_inside_a_quotation_stays_with_the_speaker(self):
        self.assertIn('Vizepräsidentin Edelgard Bulmahn:', self._own_words('Vizepräsidentin Edelgard Bulmahn:', ' klasse="Z"'))


class RedeTests(unittest.TestCase):
    def test_a_listed_rede_inside_another_splits_off_as_the_named_speakers_rede(self):
        body = rede('ID1', HOST, SPEECH + CHAIR + '<p>Jetzt hat die Kollegin Sylvia Pantel das Wort.</p>'
                    + name('Sylvia Pantel (CDU/CSU)') + '<p>Sehr geehrte Frau Präsidentin! Meine erste Rede.</p>'
                    + CHAIR + '<p>Herzlichen Glückwunsch. Nun Frau Yüksel.</p>'
                    + name('Gülistan Yüksel (SPD)') + '<p>Danke schön. – Frau Präsidentin! Noch eine Rede.</p>')
        parsed = parse(body, [listed('ID1', 'Sylvia Pantel (CDU/CSU)', 'name_rede', '11004079'),
                              listed('ID1', 'Gülistan Yüksel (SPD)', 'name_rede', '11004461')])
        self.assertEqual([(rid, speaker) for rid, speaker, _ in speeches(parsed)],
                         [('ID1', '11000001'), ('ID1:2', '11004079'), ('ID1:2:2', '11004461')])
        pantel = top(parsed)['speeches'][1]['speaker']
        self.assertEqual((pantel['display_name'], pantel['last_name'], pantel['fraktion']), ('Sylvia Pantel', 'Pantel', 'CDU/CSU'))
        # The opening without a salutation splits too, because the entry says it is a Rede.
        self.assertEqual(speeches(parsed)[2][2], 'Danke schön. – Frau Präsidentin! Noch eine Rede.')
        self.assertEqual(top(parsed)['withheld'], [])

    def test_a_rede_outside_any_rede_is_wrapped_under_its_ordinal(self):
        body = (CHAIR + '<p>Das Wort hat Frau Bundesministerin Schwesig.</p>'
                + name('Manuela Schwesig, Bundesministerin für Familie, Senioren, Frauen und Jugend')
                + '<p>Frau Präsidentin! Meine Damen und Herren! Die Rede der Ministerin.</p>'
                + '<kommentar>(Beifall bei der SPD)</kommentar>'
                + rede('ID2', OTHER, SPEECH))
        parsed = parse(body, [listed('N2', 'Manuela Schwesig, Bundesministerin für Familie, Senioren, Frauen und Jugend',
                                     'name_rede', '999990002')])
        self.assertEqual([(rid, speaker) for rid, speaker, _ in speeches(parsed)], [('N2', '999990002'), ('ID2', '11000002')])
        schwesig = top(parsed)['speeches'][0]['speaker']
        self.assertEqual(schwesig['role'], 'Bundesministerin für Familie, Senioren, Frauen und Jugend')
        self.assertEqual(dip.derive.sprechrolle(schwesig), 'bundesregierung')

    def test_a_speaker_without_a_redner_id_is_bound_by_dip_person(self):
        body = (CHAIR + '<p>Das Wort hat Senatorin Blankau-Rosenfeldt.</p>'
                + name('Jutta Blankau-Rosenfeldt, Senatorin (Hamburg)') + SPEECH)
        parsed = parse(body, [listed('N2', 'Jutta Blankau-Rosenfeldt, Senatorin (Hamburg)', 'name_rede', 'dip:1828')])
        speaker = top(parsed)['speeches'][0]['speaker']
        self.assertEqual((speaker['xml_redner_id'], speaker['dip_person_id']), (None, '1828'))
        self.assertEqual(dip.derive.sprechrolle(speaker), 'bundesrat')


class BeitragTests(unittest.TestCase):
    ASKED = (CHAIR + '<p>Frau Kollegin, gestatten Sie eine Zwischenfrage des Kollegen Neu?</p>'
             + redner('11000001', 'Meier', 'SPD', first='Anna', printed='Anna Meier (SPD):') + '<p>Ja, bitte.</p>'
             + CHAIR + '<p>Bitte.</p>'
             + name('Dr. Alexander S. Neu (DIE LINKE)') + '<p>Frau Kollegin, ist das so?</p>'
             + redner('11000001', 'Meier', 'SPD', first='Anna', printed='Anna Meier (SPD):') + '<p>Ja, so ist es.</p>')

    def test_a_listed_zwischenfrage_is_the_named_members_beitrag(self):
        parsed = parse(rede('ID1', HOST, SPEECH + self.ASKED),
                       [listed('ID1', 'Dr. Alexander S. Neu (DIE LINKE)', 'name_zwischenfrage', '11004361')])
        nested = [(c['kind'], c['rede_id'], c['speaker']['xml_redner_id']) for c in top(parsed)['contributions']]
        self.assertEqual(nested, [(sk.ZWISCHENFRAGE, 'nested:ID1:3', '11004361')])
        self.assertNotIn('ist das so', speeches(parsed)[0][2])

    def test_a_listed_kind_the_rules_do_not_read_stops_the_run(self):
        with self.assertRaises(reviewed_units.ReviewedUnitsError) as caught:
            parse(rede('ID1', HOST, SPEECH + self.ASKED),
                  [listed('ID1', 'Dr. Alexander S. Neu (DIE LINKE)', 'name_befragung_frage', '11004361')])
        self.assertIn('listed as befragung_frage, but the rules read a zwischenfrage', str(caught.exception))

    def test_own_words_join_the_owner_and_a_wrong_owner_stops_the_run(self):
        body = rede('ID1', HOST, SPEECH + CHAIR + '<p>Sie müssen zum Schluss kommen.</p>'
                    + name('Anna Meier (SPD )') + '<p>Mein letzter Satz.</p>')
        parsed = parse(body, [listed('ID1', 'Anna Meier (SPD )', 'name_own_words', '11000001')])
        self.assertTrue(speeches(parsed)[0][2].endswith('Mein letzter Satz.'))
        with self.assertRaises(reviewed_units.ReviewedUnitsError):
            parse(body, [listed('ID1', 'Anna Meier (SPD )', 'name_own_words', '11000002')])


class NotStoredTests(unittest.TestCase):
    def test_an_oath_answer_in_a_listed_procedural_rede_stays_procedural(self):
        minister = redner('11002000', 'Maizière', 'CDU/CSU', first='Thomas', printed='Dr. Thomas de Maizière, Bundesminister des Innern:')
        body = rede('ID1', minister, '<p>Ich schwöre es, so wahr mir Gott helfe.</p>' + CHAIR + '<p>Herr Maas.</p>'
                    + name('Heiko Maas, Bundesminister der Justiz und für Verbraucherschutz')
                    + '<p>Herr Präsident, ich schwöre es, so wahr mir Gott helfe.</p>')
        parsed = parse(body, [entry('ID1', '11002000', 'procedural', '18/30'),
                              listed('ID1', 'Heiko Maas, Bundesminister der Justiz und für Verbraucherschutz', 'name_procedural', '')],
                       heading='Eidesleistung der Bundesminister')
        self.assertEqual((top(parsed)['speeches'], top(parsed)['contributions'], top(parsed)['withheld']), ([], [], []))
        oath = [d for d in top(parsed)['xml_turn_diagnostics'] if 'Heiko Maas' in d['speaker']['display_name']]
        self.assertEqual([(d['treatment'], d['text']) for d in oath],
                         [('procedural', 'Herr Präsident, ich schwöre es, so wahr mir Gott helfe.')])

    def test_a_guests_address_in_the_opening_is_one_ansprache_without_a_redner_id(self):
        beginn = ('<name>Präsident Dr. Norbert Lammert:</name><p>Eröffnung.</p><name>Wolf Biermann:</name><p>Erster</p><kommentar>(Beifall)</kommentar><p klasse="O">Teil.</p>'
                  '<name>Präsident Dr. Norbert Lammert:</name><p>Zwischenruf des Präsidenten.</p><name>Wolf Biermann:</name><p>Zweiter Teil.</p>'
                  '<name>Präsident Dr. Norbert Lammert:</name><p>Danke.</p>')
        parsed = parse(rede('ID1', HOST, SPEECH),
                       [listed('N2', 'Wolf Biermann', 'name_ansprache', ''), listed('N4', 'Wolf Biermann', 'name_ansprache', '')],
                       beginn=beginn)
        self.assertEqual([(c['kind'], c['rede_id'], c['speaker'], c['text']) for c in parsed['sitting_contributions']],
                         [(sk.ANSPRACHE, 'N2', {'xml_redner_id': None, 'display_name': 'Wolf Biermann'}, 'Erster Teil.\nZweiter Teil.')])

    def test_a_remark_is_stored_nowhere(self):
        body = CHAIR + '<p>Das Wort hat Bartsch.</p>' + name('Dr. Dietmar Bartsch (DIE LINKE)') + '<p>Ein Zuruf.</p>' + rede('ID1', HOST, SPEECH)
        parsed = parse(body, [listed('N2', 'Dr. Dietmar Bartsch (DIE LINKE)', 'name_remark', '')])
        self.assertEqual([rid for rid, _, _ in speeches(parsed)], ['ID1'])
        self.assertEqual(top(parsed)['contributions'], [])


class RefusalTests(unittest.TestCase):
    def test_an_unlisted_speaker_inside_a_rede_withholds_that_rede_and_keeps_the_sitting(self):
        body = rede('ID1', HOST, SPEECH + CHAIR + '<p>Frau Pantel.</p>' + name('Sylvia Pantel (CDU/CSU)') + SPEECH) + rede('ID2', OTHER, SPEECH)
        parsed = parse(body)
        self.assertEqual([(w['rede_id'], w['reason']) for w in top(parsed)['withheld']], [('ID1', 'unreviewed_name_speaker')])
        self.assertEqual([rid for rid, _, _ in speeches(parsed)], ['ID2'])
        self.assertIn('unreviewed_name_speaker', sk.WITHHELD_REASONS)

    def test_an_unlisted_speaker_outside_any_rede_refuses_the_sitting(self):
        with self.assertRaisesRegex(dip.UnlistedNameSpeakerError, r'outside any <rede> has no entry') as caught:
            parse(CHAIR + '<p>Frau Pantel.</p>' + name('Sylvia Pantel (CDU/CSU)') + SPEECH)
        self.assertIsInstance(caught.exception, ValueError)
        self.assertNotIsInstance(caught.exception, reviewed_units.ReviewedUnitsError)

    # Value: protects=a sitting refused for an unlisted outside speaker names the reviewed-list fix, online and on replay;
    #   fails_when=it reads as corrupt XML ("--fetch-xml", "re-fetch"), whose re-fetch returns the same XML;
    #   why_new=code review of claude/name-speakers-build; seam=fetch_text stubbed
    def test_a_sitting_refused_for_an_unlisted_outside_speaker_names_the_reviewed_list(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import build_site as build
        xml = document(CHAIR + '<p>Frau Pantel.</p>' + name('Sylvia Pantel (CDU/CSU)') + SPEECH)
        protocol = {"id": "p1", "dokumentnummer": "18/30", "fundstelle": {"xml_url": "https://dserver.bundestag.de/btp/18/18030.xml"}}
        reviewed_units.use(_support.DEMO_ENTRIES)
        try:
            with patch.object(dip, "fetch_text", return_value=xml), patch.object(dip, "enrich_with_api") as enrich, \
                    self.assertRaises(dip.DipError) as online:
                dip.build_report(SimpleNamespace(api_key="test", sleep=0), protocol)
            enrich.assert_not_called()
            with tempfile.TemporaryDirectory() as tmp:
                output_dir = Path(tmp)
                (output_dir / "data" / "xml").mkdir(parents=True)
                (output_dir / "data" / "xml" / "plenarprotokoll-18-30.xml").write_text(xml, encoding="utf-8")
                report = {"protocol": {"id": "p1", "dokumentnummer": "18/30"}, "agenda_items": []}
                (output_dir / "data" / "plenarprotokoll-18-30.json").write_text(json.dumps(report), encoding="utf-8")
                entries = build.load_existing_detail_entries(output_dir, [{"dokumentnummer": "18/30"}])
                with self.assertRaises(build.CachedReportError) as replay:
                    build.reparse_cached_xml(output_dir, entries)
        finally:
            reviewed_units.use(_support.DEMO_ENTRIES)
        self.assertTrue(online.exception.source_rejected)
        self.assertIn("scripts/reviewed_units.json with a name_* kind", str(online.exception))
        printed_replay = f"{replay.exception}. {build.cached_report_fix(replay.exception)}"
        self.assertIn("scripts/reviewed_units.json with a name_* kind", printed_replay)
        self.assertNotIn("not the Plenarprotokoll XML", printed_replay)
        self.assertNotIn("--fetch-xml", printed_replay)

    def test_a_stale_entry_stops_the_run(self):
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, r'ID1 <name>Sylvia Pantel \(CDU/CSU\)</name>'):
            parse(rede('ID1', HOST, SPEECH), [listed('ID1', 'Sylvia Pantel (CDU/CSU)', 'name_rede', '11004079')])

    def test_a_kind_that_cannot_stand_there_stops_the_run(self):
        body = rede('ID1', HOST, SPEECH + CHAIR + '<p>Bitte.</p>' + name('Sylvia Pantel (CDU/CSU)') + SPEECH)
        with self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, r'cannot stand inside a <rede>'):
            parse(body, [listed('ID1', 'Sylvia Pantel (CDU/CSU)', 'name_ansprache', '')])

    def test_chair_forms_are_never_read_as_speakers(self):
        body = rede('ID1', HOST, SPEECH
                    + '<name>Vizepräsident Wolfgang Kubicki:</name><p>Bitte schön.</p>'
                    + '<name>Wolfgang Kubicki:</name><p>Herr Kollege, Ihre Zeit.</p>'
                    + '<name>Alterspräsident Dr. Hermann Otto Solms:</name><p>Weiter.</p>'
                    + HOST + '<p>Ich komme zum Schluss.</p>'
                    + '<name>(Vizepräsident Wolfgang Kubicki räuspert sich)</name>'
                    + '<p>Mein Schluss.</p>')
        parsed = parse(body)
        self.assertEqual(top(parsed)['withheld'], [])
        self.assertTrue(speeches(parsed)[0][2].endswith('Mein Schluss.'))


class MarkerTests(unittest.TestCase):
    def fields(self, tag):
        marker = dip.name_tag_marker(tag, '1', None)
        speaker = dip.parse_redner(marker.find('redner'))
        return speaker['display_name'], speaker['last_name'], speaker['fraktion'], speaker['role']

    def test_the_tag_gives_the_name_fields(self):
        self.assertEqual(self.fields('Christian Kühn ( Tübingen) (BÜNDNIS 90/DIE GRÜNEN)'),
                         ('Christian Kühn', 'Kühn', 'BÜNDNIS 90/DIE GRÜNEN', None))
        self.assertEqual(self.fields('Dr. Alexander S. Neu (DIE LINKE)'), ('Dr. Alexander S. Neu', 'Neu', 'DIE LINKE', None))
        self.assertEqual(self.fields('Bodo Ramelow, Ministerpräsident (Thüringen)'),
                         ('Bodo Ramelow', 'Ramelow', None, 'Ministerpräsident (Thüringen)'))

    # Value: protects=a presidium label's role word is no first name, its title stays a title, and the label stays as printed;
    #   fails_when=„Vizepräsidentin“ becomes part of her name, or the „Dr.“ is swallowed with the role (_NAME_TAG_CHAIR_NAME);
    #   why_new=TODOS item 8; seam=none
    def test_a_presidium_label_drops_its_role_word(self):
        self.assertEqual(self.fields('Vizepräsidentin Aydan Özoğuz'), ('Aydan Özoğuz', 'Özoğuz', None, None))
        self.assertEqual(self.fields('Vizepräsident Dr. Hermann Otto Solms'), ('Dr. Hermann Otto Solms', 'Solms', None, None))
        self.assertEqual(dip.name_tag_marker('Vizepräsidentin Aydan Özoğuz', '1', None).find('redner').tail,
                         'Vizepräsidentin Aydan Özoğuz: ')

    # Value: protects=the colon after a presidium role word is no part of the given name; fails_when=the vorname is
    #   ": Petra" (the role word is dropped but not its colon); why_new=TODOS "Turns DIP types otherwise" item 15 (colon
    #   form); seam=none
    def test_a_colon_after_the_role_word_is_no_part_of_the_name(self):
        self.assertEqual(self.fields('Vizepräsidentin: Petra Pau'), ('Petra Pau', 'Pau', None, None))
        self.assertEqual(self.fields('Alterspräsident : Dr. Hermann Otto Solms'), ('Dr. Hermann Otto Solms', 'Solms', None, None))
        marker = dip.name_tag_marker('Vizepräsidentin: Petra Pau', '1', None)
        self.assertEqual(marker.find('redner').find('name').find('vorname').text, 'Petra')
        self.assertEqual(marker.find('redner').tail, 'Vizepräsidentin: Petra Pau: ')

    # Value: protects=a reviewed name that is a role word and colon only names no person and stops with ValueError;
    #   fails_when=the colon outlives the role word and the marker names a speaker ":" (as on main); why_new=no test reaches
    #   the "names no person" branch; seam=none; no_claim=how the build reports the error
    # Value: protects=a dash or quote between the role word and the name is no part of the given name, with or without a colon;
    #   fails_when=only spaces and colons are dropped after the role word (vorname "– Petra"); why_new=the colon test above has
    #   no dash; seam=none; no_claim=labels a reviewed entry does not name
    def test_a_dash_after_the_role_word_is_no_part_of_the_given_name(self):
        for tag in ('Vizepräsidentin: – Petra Pau', 'Vizepräsidentin – Petra Pau', 'Vizepräsidentin: „Petra Pau'):
            with self.subTest(tag):
                name = dip.name_tag_marker(tag, '1', None).find('redner').find('name')
                self.assertEqual((name.find('vorname').text, name.find('nachname').text), ('Petra', 'Pau'))

    def test_a_role_word_and_colon_alone_name_no_person(self):
        for tag in ('Vizepräsidentin:', 'Präsident : '):
            with self.subTest(tag), self.assertRaisesRegex(ValueError, 'names no person'):
                dip.name_tag_marker(tag, '1', None)

    # Value: protects=a tag with a long run of spaces is read fast (checklist class 8); fails_when=the lazy fullmatch of the
    #   bracket at the end rescans the run from each start, quadratic (22.2 s on the first tag here, 43.8 s on
    #   the second, before 2026-12-12); why_new=TODOS item
    #   15 name-key-hygiene leftovers; seam=none; no_claim=what the marker holds for such a tag
    def test_a_long_run_in_a_tag_is_read_fast(self):
        for tag in ('Präsident' + ' ' * 200_000 + '-', 'Petra' + ' ' * 200_000 + '(SPD', '(' * 200_000 + 'a)'):
            with self.subTest(tag[:5]):
                started = time.monotonic()
                try:
                    dip.name_tag_marker(tag, '1', None)
                except ValueError:
                    pass
                # gstack-timing-ok: the bound is the contract; the lazy fullmatch took 22.2 s and 43.8 s on the first two tags, the scan milliseconds
                self.assertLess(time.monotonic() - started, 1.0)

    # Value: protects=the linear scan of a closing bracket gives exactly what the two lazy fullmatch patterns gave (the name
    #   fields of every reviewed unit stay as stored); fails_when=the scan differs on a newline (which "." does not match), a
    #   whitespace character re's \s takes, an inner ")" or several "(" ; why_new=TODOS item 15 name-key-hygiene leftovers
    #   (the rewrite must move no stored value); seam=none; no_claim=tags with a comma (the Fraktion pattern does not run)
    def test_the_closing_bracket_scan_agrees_with_the_old_pattern(self):
        import itertools
        import random
        import re

        old = re.compile(r"(?P<rest>.*?)\s*\(\s*(?P<inner>[^()]*?)\s*\)")
        alphabet = "() \n,a\xa0\x1c"
        texts = ["".join(chars) for length in range(7) for chars in itertools.product(alphabet, repeat=length)]
        pick = random.Random(15)
        texts += ["".join(pick.choice(alphabet + "Pau") for _ in range(pick.randrange(7, 40))) for _ in range(20_000)]
        texts += ['Christian Kühn ( Tübingen) (BÜNDNIS 90/DIE GRÜNEN)', 'Dr. Alexander S. Neu (DIE LINKE)', 'Kühn ( Tübingen)']
        for text in texts:
            match = old.fullmatch(text)
            expected = (match.group("rest"), match.group("inner")) if match else None
            if dip.closing_bracket(text) != expected:
                self.fail(f"{text!r}: {dip.closing_bracket(text)!r}, old pattern {expected!r}")

    def test_every_tag_of_the_shipped_list_reads_as_a_person_with_a_side(self):
        for item in (e for entries in reviewed_units.load().values() for e in entries
                     if e['kind'] in reviewed_units.NAME_KINDS and e['redner_id']):
            with self.subTest(item['sitting'], tag=item['name']):
                speaker = dip.parse_redner(dip.name_tag_marker(item['name'], item['redner_id'], None).find('redner'))
                self.assertTrue(speaker['last_name'])
                if dip.NAME_TAG_CHAIR_ROLE.match(item['name']):
                    # A presidium member speaking as an MdB (20/196): the label prints no side, and none is
                    # invented; the reader falls back to the person's party.
                    self.assertEqual((speaker['fraktion'], speaker['role']), (None, None), item['name'])
                    continue
                self.assertTrue(speaker['fraktion'] or dip.derive.sprechrolle(speaker), item['name'])



KUBICKI = '<name>Vizepräsident Wolfgang Kubicki:</name>'
BEISPIEL = '<p klasse="N">Vizepräsidentin Dr. Anna Beispiel: </p>'
ERKLAERUNG = '<p klasse="J_1">Liebe Kolleginnen und Kollegen! Meine persönliche Erklärung.</p>'


class PresidiumLabelTests(unittest.TestCase):
    """A presidium label outside any <rede> that prints someone speaking as an MdB, not chairing (20/196 Özoğuz, ADR 0004
    amendment 2026-11-22 on name speakers)."""

    # Value: protects=a <p klasse="N"> standing directly in a TOP is a tag an N<ordinal> entry can name, counted in document order
    #   with the <name> tags; fails_when=it is left out, so no entry can reach 20/196's Erklärung, or counted out of order, so
    #   ordinals shift; why_new=TODOS item 8; seam=none
    def test_a_label_paragraph_in_a_top_is_a_tag_in_document_order(self):
        root = dip.ET.fromstring(document(
            KUBICKI + '<p>Bitte.</p>' + rede('ID1', HOST, SPEECH + CHAIR + '<p>Danke.</p>')
            + BEISPIEL + ERKLAERUNG + KUBICKI + '<p>Weiter.</p>',
            beginn='<p klasse="N">Präsident Dr. Norbert Lammert: </p>'))
        self.assertEqual([dip.name_tag(tag) for tag in dip.name_tags(root)],
                         ['Vizepräsident Wolfgang Kubicki', 'Vizepräsidentin Edelgard Bulmahn',
                          'Vizepräsidentin Dr. Anna Beispiel', 'Vizepräsident Wolfgang Kubicki'])

    BODY = (KUBICKI + '<p>Bitte.</p>' + rede('ID1', HOST, SPEECH + KUBICKI + '<p>Frau Beispiel hat um das Wort gebeten.</p>')
            + BEISPIEL + ERKLAERUNG + '<kommentar>(Beifall)</kommentar>'
            + KUBICKI + '<p>Weiter.</p>' + rede('ID2', OTHER, SPEECH))
    ENTRIES = (listed('N3', 'Vizepräsidentin Dr. Anna Beispiel', 'name_rede', '11000099'),
               entry('N3', '11000099', 'erklaerung', '18/30'))

    # Value: protects=a listed presidium label, while another person chairs, is that person speaking as an MdB: an Erklärung of
    #   the entry's Redner-ID with the printed title, no role and no Fraktion (none is printed), ending at the next chair label;
    #   fails_when=chair_tag skips it before the entry is read, the role word becomes a first name, or the turn runs on into the
    #   chair's words; why_new=TODOS item 8 (20/196 Özoğuz); seam=reviewed
    def test_a_listed_label_while_another_person_chairs_is_an_erklaerung(self):
        parsed = parse(self.BODY, self.ENTRIES)
        self.assertEqual([rid for rid, _, _ in speeches(parsed)], ['ID1', 'ID2'])
        [unit] = top(parsed)['contributions']
        speaker = unit['speaker']
        self.assertEqual((unit['rede_id'], unit['kind'], unit['parent_rede_id'], unit['text']),
                         ('N3', 'erklaerung', None, 'Liebe Kolleginnen und Kollegen! Meine persönliche Erklärung.'))
        self.assertEqual((speaker['xml_redner_id'], speaker['display_name'], speaker['last_name'], speaker['role'],
                          speaker['fraktion']), ('11000099', 'Dr. Anna Beispiel', 'Beispiel', None, None))
        self.assertIsNone(dip.derive.sprechrolle(speaker))
        self.assertEqual(top(parsed)['withheld'], [])

    # Value: protects=an entry on a presidium label where that person chairs stops the run, as a stale entry does (D3), and so does
    #   one with no chair label before it; fails_when=a mis-numbered entry turns one of her chair turns into a Beitrag in silence;
    #   why_new=plan review D3; seam=reviewed
    def test_an_entry_on_the_chairs_own_label_stops_the_run(self):
        own = '<name>Vizepräsidentin Dr. Anna Beispiel:</name>'
        for name_, body in (
            ('she chairs', own + '<p>Bitte.</p>' + rede('ID1', HOST, SPEECH + own + '<p>Danke.</p>') + BEISPIEL + ERKLAERUNG
             + rede('ID2', OTHER, SPEECH)),
            ('no chair label before it', rede('ID1', HOST, SPEECH) + rede('ID9', OTHER, SPEECH) + '<p>Bitte.</p>'
             + BEISPIEL + ERKLAERUNG + rede('ID2', OTHER, SPEECH)),
        ):
            entries = (listed('N3' if name_ == 'she chairs' else 'N1', 'Vizepräsidentin Dr. Anna Beispiel', 'name_rede', '11000099'),)
            with self.subTest(name_), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError,
                                                             r"<name>Vizepräsidentin Dr\. Anna Beispiel</name>: the label is the chair's own"):
                parse(body, entries)

    # Value: protects=the listed label's turn ends where the next speaker or chair label starts: a <name>, another N label, a
    #   marker or a <rede>; fails_when=the wrap runs on into the chair's or the next speaker's words; why_new=TODOS item 8; seam=reviewed
    def test_the_turn_ends_at_the_next_label_or_rede(self):
        endings = {
            'name': KUBICKI + '<p>Weiter.</p>' + rede('ID2', OTHER, SPEECH),
            'N label': '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Weiter.</p>' + rede('ID2', OTHER, SPEECH),
            'rede': rede('ID2', OTHER, SPEECH),
        }
        for name_, ending in endings.items():
            with self.subTest(name_):
                body = (KUBICKI + '<p>Bitte.</p>' + rede('ID1', HOST, SPEECH + KUBICKI + '<p>Frau Beispiel, bitte.</p>')
                        + BEISPIEL + ERKLAERUNG + ending)
                [unit] = top(parse(body, self.ENTRIES))['contributions']
                self.assertEqual(unit['text'], 'Liebe Kolleginnen und Kollegen! Meine persönliche Erklärung.')
        # A listed guest's address outside any <rede> ends at an N label too.
        body = (KUBICKI + '<p>Unser Gast.</p><name>Wolf Biermann:</name><p>Ein Lied.</p>'
                + '<p klasse="N">Vizepräsident Wolfgang Kubicki: </p><p>Danke.</p>' + rede('ID1', HOST, SPEECH))
        parsed = parse(body, [listed('N2', 'Wolf Biermann', 'name_ansprache', '')])
        self.assertEqual([c['text'] for c in top(parsed)['contributions'] + parsed['sitting_contributions']
                          if c['kind'] == sk.ANSPRACHE], ['Ein Lied.'])

    # Value: protects=an unlisted presidium label in a TOP stays chair text, stored nowhere, as before (20/1 Bas, 21/1 Klöckner,
    #   ADR 0004 O16); fails_when=counting N labels as tags refuses those sittings as unlisted speakers; why_new=TODOS item 8; seam=reviewed
    def test_an_unlisted_label_stays_chair_text(self):
        parsed = parse(self.BODY)
        self.assertEqual([rid for rid, _, _ in speeches(parsed)], ['ID1', 'ID2'])
        self.assertEqual((top(parsed)['contributions'], top(parsed)['withheld']), ([], []))


class ChairLabelKeyTests(unittest.TestCase):
    """Two printings of one chair's label name one person (TODOS item 15 (a)): the guard on a listed presidium label compares
    who the labels name, not how they print it."""

    #: Pairs the held sittings print for one chair: the label before, then the label an entry names.
    ONE_CHAIR = (
        ('19/124 split role word', 'Vizepräsidentin Claudia Roth', 'Vizepräsident in Claudia Roth'),
        ('19/124 the other order', 'Vizepräsident in Claudia Roth', 'Vizepräsidentin Claudia Roth'),
        ('19/101 split given name', 'Präsident Dr. Wolfgang Schäuble', 'Präsident Dr. Wo lfgang Schäuble'),
        ('19/167 colon and dash', 'Vizepräsidentin Petra Pau', 'Vizepräsidentin Petra Pau: –'),
        ('18/230 words after the colon', 'Präsident Dr. Norbert Lammert',
         'Präsident Dr. Norbert Lammert: Es gibt eine weitere Frage des Kollegen Beck.'),
        ('19/176 a chair only through sitting_chairs', 'Vizepräsident Dr. Hans-Peter Friedrich',
         'Vizepräsiden t Dr. Hans-Peter Friedrich'),
        ('21/76 leading comma', 'Vizepräsident Bodo Ramelow', ',Vizepräsident Bodo Ramelow'),
        ('20/187 no given name', 'Vizepräsidentin Yvonne Magwas', 'Vizepräsidentin Magwas'),
        ('more titles', 'Vizepräsidentin Edelgard Bulmahn', 'Vizepräsidentin Dr. h. c. Edelgard Bulmahn'),
        ('19/24 last letter missing', 'Vizepräsident Thomas Oppermann', 'Vizepräsident Thomas Opperman'),
        ('20/11 last letter missing', 'Vizepräsidentin Katrin Göring-Eckardt', 'Vizepräsidentin Katrin Göring-Eckard'),
        # The 19/24 pair in reverse, so the shorter surname may come in either label.
        ('19/24 reversed, the short one first', 'Vizepräsident Thomas Opperman', 'Vizepräsident Thomas Oppermann'),
        # No held label prints a colon after the role word; chair_tag still takes it for the chair's.
        ('role word then colon', 'Vizepräsidentin Petra Pau', 'Vizepräsidentin: Petra Pau'),
        ('role word then colon, reversed', 'Vizepräsidentin: Petra Pau', 'Vizepräsidentin Petra Pau'),
        # No held label prints a bracket inside a bracket; the outer one goes with the inner.
        ('nested brackets', 'Vizepräsidentin Petra Pau', 'Vizepräsidentin Petra Pau (Berlin (Nord), Wahlkreis)'),
        ('nested brackets, reversed', 'Vizepräsidentin Petra Pau (Berlin (Nord) Mitte)', 'Vizepräsidentin Petra Pau'),
    )

    # Value: protects=an entry on the chair's own label stops the run however that label is printed; fails_when=the guard compares
    #   the printed strings, so a split word, a typo, an added title or text after a colon turns a chair turn into a speaker's
    #   in silence; why_new=TODOS item 15 (a); seam=reviewed
    def test_an_entry_on_the_chairs_label_stops_the_run_however_it_is_printed(self):
        for case, first, second in self.ONE_CHAIR:
            body = (f'<name>{first}:</name><p>Bitte.</p>' + rede('ID1', HOST, SPEECH) + f'<p klasse="N">{second}: </p>'
                    + ERKLAERUNG + rede('ID2', OTHER, SPEECH))
            with self.subTest(case), self.assertRaisesRegex(reviewed_units.ReviewedUnitsError, "the label is the chair's own"):
                parse(body, [listed('N2', second, 'name_rede', '11000099')])

    # Value: protects=two chairs stay two, so 20/196's entry still applies; fails_when=the comparison widens past one missing
    #   last letter, or keys on a role word or given name; why_new=TODOS item 15 (a); seam=none
    def test_two_chairs_stay_two(self):
        for first, second in (
            ('Vizepräsidentin Petra Pau', 'Präsidentin Bärbel Bas'),
            ('Vizepräsident Wolfgang Kubicki', 'Vizepräsidentin Aydan Özoğuz'),
            ('Vizepräsident Thomas Oppermann', 'Vizepräsident Thomas Opperma'),
            ('Vizepräsidentin Claudia Roth', 'Vizepräsidentin Claudia Rota'),
            ('Vizepräsidentin: Petra Pau', 'Vizepräsident Wolfgang Kubicki'),
        ):
            with self.subTest(second):
                self.assertFalse(dip.same_chair(first, second))
                self.assertFalse(dip.same_chair(second, first))

    # Value: protects=a chair label with no name keeps its printed text as its key, and a bare role word ("Vizepräsidentin:")
    #   names no chair; fails_when=the key is read from the missing name and the parse crashes, or the separator after the role
    #   word turns all-optional (``\s*:?\s*``), so "Vizepräsidentin" reads "in" as a name and every tag ending in "in" is
    #   taken for the chair's; why_new=TODOS item 15 (a); the bare role word from the ship coverage audit (2026-12-08);
    #   seam=none
    def test_a_label_with_no_name_keys_on_its_text(self):
        self.assertEqual(dip.chair_person('Dr. h. c.'), 'Dr. h. c.')
        self.assertFalse(dip.same_chair('Dr. h. c.', 'Vizepräsidentin Aydan Özoğuz'))
        self.assertEqual(dip.chair_person('Vizepräsidentin'), 'vizeprasidentin')
        self.assertEqual(dip.sitting_chairs([ET.fromstring('<name>Vizepräsidentin:</name>')]), set())

    # Value: protects=a colon after the role word keys the label on the name, in chair_person and in sitting_chairs alike;
    #   fails_when=the pattern needs a space after the role word, so the label keys on the role word and a mis-keyed entry on
    #   the chair's own label passes, or a space must stand on one given side of the colon, or a title after the colon stays in
    #   the name; why_new=TODOS "Turns DIP types otherwise" item 15 (colon form); the spacing and title rows from the ship
    #   coverage audit (2026-12-08); seam=none
    def test_a_colon_after_the_role_word_keys_on_the_name(self):
        for label in ('Vizepräsidentin: Petra Pau', 'Vizepräsidentin:Petra Pau', 'Vizepräsidentin : Petra Pau'):
            with self.subTest(label):
                self.assertEqual(dip.chair_person(label), 'pau')
        tags = [ET.fromstring(f'<name>{label}</name>') for label in (
            'Vizepräsidentin: Petra Pau', 'Präsident Dr. Norbert Lammert', 'Alterspräsident: Dr. Hermann Otto Solms')]
        self.assertEqual(dip.sitting_chairs(tags), {'Petra Pau', 'Norbert Lammert', 'Hermann Otto Solms'})

    # Value: protects=a colon label with nothing or a dash after it keys on its role word like the bare role word, as
    #   chair_person's docstring says; fails_when=the name group takes the space or the dash after the colon, so the label keys
    #   on "" or "–" and two such labels compare as one chair, or a mis-keyed entry on one passes; why_new=TODOS "Turns DIP
    #   types otherwise" item 15 (colon form, ship coverage audit 2026-12-08); seam=none
    def test_a_colon_label_with_no_name_keys_on_its_role_word(self):
        for label in ('Vizepräsidentin: ', 'Vizepräsidentin: –', 'Vizepräsidentin:', 'Präsident : -'):
            with self.subTest(label):
                self.assertEqual(dip.chair_person(label), dip.chair_person(label.split(':')[0].strip()))
        self.assertEqual(dip.chair_person('Vizepräsidentin: '), 'vizeprasidentin')
        self.assertEqual(dip.chair_person('Vizepräsidentin: Petra Pau'), 'pau')
        self.assertEqual(dip.sitting_chairs([ET.fromstring('<name>Vizepräsidentin: Petra Pau</name>')]), {'Petra Pau'})

    #: Printings of one chair under chair_person's one rule: the role word and the run of spaces, colons, dashes and quotes
    #: after it drop, the rest is cut at its first colon and keys on its surname, and with no surname left the label keys on
    #: its role word. Each group keys alike.
    ONE_KEY = (
        ('vizeprasidentin', ('Vizepräsidentin –', 'Vizepräsidentin: –', 'Vizepräsidentin:', 'Vizepräsidentin',
                             'Vizepräsidentin (Berlin)')),
        ('prasident', ('Präsident –', 'Präsident: –')),
        ('pau', ('Präsident: 2 Pau', 'Präsident Pau')),
        ('lammert', ('Präsident–Lammert', 'Präsident Dr. Norbert Lammert')),
    )

    # Value: protects=every printing of one chair keys alike: a dash with or without a colon, a nameless label, a bracket after
    #   the role word, a name starting with a digit and a dash with no space; fails_when="Präsident –" keys "–" while
    #   "Präsident: –" keys "prasident" (two keys for one chair), "Präsident: 2 Pau" keys on the role word, "Präsident–Lammert"
    #   keys "prasident–lammert", or "Vizepräsidentin (Berlin)" keys on "(Berlin)"; why_new=TODOS item 15 name-key-hygiene
    #   leftovers (ship review 2026-12-12 (1) to (3)); seam=none; no_claim=a split role word with no name ("Vizepräsident in"
    #   keys "in", ADR 0004)
    def test_every_printing_of_one_chair_keys_alike(self):
        for key, labels in self.ONE_KEY:
            for label in labels:
                with self.subTest(label):
                    self.assertEqual(dip.chair_person(label), key)
                    self.assertTrue(dip.same_chair(label, labels[0]))
        self.assertEqual(dip.chair_person('Dr. h. c.'), 'Dr. h. c.')

    # Value: protects=sitting_chairs reads the name after the same role-word run chair_person drops, and a bracket after the
    #   role word names no chair; fails_when="Vizepräsidentin (Berlin)" names the chair "Berlin)" and chair_tag takes any tag
    #   ending in "Berlin)" for the chair's without a mark, a dash with no space hides "Lammert", or a name starting with a
    #   digit is read; why_new=TODOS item 15 name-key-hygiene leftovers (ship review 2026-12-12 (1), (3)); seam=none
    def test_sitting_chairs_reads_the_name_after_the_role_word_run(self):
        for label, expected in (
            ('Vizepräsidentin (Berlin)', set()),
            ('Präsident–Lammert', {'Lammert'}),
            ('Vizepräsidentin – Petra Pau', {'Petra Pau'}),
            ('Vizepräsidentin: – Petra Pau', {'Petra Pau'}),
            ('Präsident: 2 Pau', set()),
        ):
            with self.subTest(label):
                self.assertEqual(dip.sitting_chairs([ET.fromstring(f'<name>{label}</name>')]), expected)
        chairs = dip.sitting_chairs([ET.fromstring('<name>Vizepräsidentin (Berlin)</name>')])
        self.assertFalse(dip.chair_tag('Abgeordnete Berlin)', chairs))

    # Value: protects=a colon label whose name follows a dash still keys on the surname, so the guard sees one chair; fails_when=
    #   the letter-start name group rejects the label and it keys on the role word (HEAD: "vizeprasidentin"; main: "pau");
    #   why_new=regression of name-key-hygiene; seam=none; no_claim=sitting_chairs, which read "– Petra Pau" on main
    def test_a_colon_label_with_a_dash_before_the_name_keys_on_the_name(self):
        label = 'Vizepräsidentin: – Petra Pau'
        self.assertEqual(dip.chair_person(label), 'pau')
        self.assertTrue(dip.same_chair('Vizepräsidentin Petra Pau', label))

    # Value: protects=a chair label with a long run of unclosed "(" is keyed fast (checklist class 8); fails_when=the bracket
    #   scan in speech_kinds.person_name backtracks over the run (7.2 s for 200,000, measured 2026-12-12); why_new=TODOS "Turns DIP types
    #   otherwise" item 15 (parentheses); seam=none
    def test_a_long_unclosed_run_in_a_label_is_keyed_fast(self):
        started = time.monotonic()
        dip.chair_person('Vizepräsidentin ' + '(' * 200_000)
        # gstack-timing-ok: the bound is the contract; the old `\([^)]*\)` scan took 7.2 s here (2026-12-12), the linear pass 0.03 s
        self.assertLess(time.monotonic() - started, 1.0)


class MakeEntriesTests(unittest.TestCase):
    """The script that wrote the 145 entries reads the plan TSV's proposed ids
    as the owner decided (docs/plans/name-tag-speakers.md, section 4)."""

    def test_proposed_ids_become_redner_ids(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'make_entries', _support.ROOT / 'docs/plans/name-tag-speakers/make_entries.py')
        make = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(make)
        cases = [
            ('rede', '999990003 (of 999990003, 999990030: the id of her 2014 sittings)', '999990003'),
            ('rede', '11003836 (her MdB-Stammdaten id, mdb_zugehoerigkeiten; no WP 18 XML prints one)', '11003836'),
            ('rede', 'none: bind by DIP person 1828', 'dip:1828'),
            ('own_words', "host owner's", '11000001'),
            ('oath_answer', '- (not stored)', ''),
            ('ansprache', 'none (guest; Ansprache)', ''),
            ('remark', '- (not stored)', ''),
        ]
        for kind, proposed, expected in cases:
            with self.subTest(proposed):
                row = {'kind': kind, 'proposed_redner_id': proposed, 'sitting': '18/30', 'name_tag': 'X'}
                self.assertEqual(make.redner_id(row, '11000001'), expected)
        with self.assertRaises(SystemExit):
            make.redner_id({'kind': 'rede', 'proposed_redner_id': 'unknown', 'sitting': '18/30', 'name_tag': 'X'}, None)

class LoaderTests(unittest.TestCase):
    def test_name_entries_are_checked(self):
        good = listed('ID1', 'Sylvia Pantel (CDU/CSU)', 'name_rede', '11004079')
        cases = {
            'no name': {k: v for k, v in good.items() if k != 'name'},
            'name on another kind': {**good, 'kind': 'withhold'},
            'tag with colon': {**good, 'name': 'Sylvia Pantel (CDU/CSU):'},
            'split part': {**good, 'rede_id': 'ID1:2'},
            'speaker on a remark': {**good, 'kind': 'name_remark'},
            'no speaker on a rede': {**good, 'redner_id': ''},
            'bad dip id': {**good, 'redner_id': 'dip:x'},
        }
        with tempfile.TemporaryDirectory() as tmp:
            for index, (label, data) in enumerate(cases.items()):
                with self.subTest(label):
                    path = Path(tmp) / f'case{index}.json'
                    path.write_text(json.dumps({'entries': [data]}), encoding='utf-8')
                    with self.assertRaises(reviewed_units.ReviewedUnitsError):
                        reviewed_units.load(path)
            path = Path(tmp) / 'good.json'
            two = [good, {**good, 'name': 'Gülistan Yüksel (SPD)', 'redner_id': 'dip:1828'},
                   entry('ID1', '11000001', 'procedural', '18/30'), listed('N3', 'Wolf Biermann', 'name_ansprache', '')]
            path.write_text(json.dumps({'entries': two}), encoding='utf-8')
            self.assertEqual(len(reviewed_units.load(path)['18/30']), 4)


STORE_XML = Path('/Users/luca/Projects/poliwatch/.context/site/data/xml')


def store_root(number):
    wp, nr = number.split('/')
    return dip.ET.parse(STORE_XML / f'plenarprotokoll-{wp}-{nr}.xml').getroot()


@unittest.skipUnless(STORE_XML.is_dir(), 'reference store XML not present')
class StoreLabelTests(unittest.TestCase):
    # Value: protects=20/196's § 32 Erklärung is stored as printed: her six paragraphs, from the first to the interruption
    #   sentence printed under her label, with her Redner-ID and no Fraktion, before Hoffmann's Erwiderung; fails_when=the wrap
    #   takes the chair's words after it or stops early, or her label binds to the chair; why_new=TODOS item 8; seam=reviewed
    def test_oezoguz_erklaerung_in_20_196(self):
        with _support.shipped_reviewed_units():
            parsed = dip.parse_protocol_xml((STORE_XML / 'plenarprotokoll-20-196.xml').read_text(encoding='utf-8'))
        [zp1] = [t for t in parsed['agenda_items'] if t['top_id'] == 'Zusatzpunkt 1']
        units = {c['rede_id']: c for c in zp1['contributions']}
        unit, reply = units['N150'], units['ID2019611800']
        paragraphs = unit['text'].split('\n')
        self.assertEqual((unit['kind'], unit['parent_rede_id'], unit['speaker']['xml_redner_id'], unit['speaker']['fraktion'],
                          unit['speaker']['role'], len(paragraphs)), ('erklaerung', None, '11004124', None, None, 6))
        self.assertTrue(paragraphs[0].startswith('Liebe Kolleginnen und Kollegen! Am 16. Oktober habe ich'))
        self.assertEqual(paragraphs[-1], 'Jetzt unterbrechen wir die Sitzung für zwei Minuten.')
        self.assertEqual((reply['kind'], reply['parent_rede_id'], reply['sequence']), ('erwiderung', None, unit['sequence'] + 1))

    # Value: protects=counting the TOP-level N labels as tags moves no N<ordinal> a shipped entry names: each still names the
    #   element it named when only <name> elements counted, or the N label it was written for; fails_when=an N label before a
    #   listed tag shifts its ordinal and the entry goes stale or names another tag; why_new=TODOS item 8; seam=none
    def test_no_shipped_ordinal_moves(self):
        for number, entries in sorted(reviewed_units.load().items()):
            ordinals = {int(e['rede_id'][1:]) for e in entries
                        if e['kind'] in reviewed_units.NAME_KINDS and e['rede_id'].startswith('N')}
            if not ordinals:
                continue
            root = store_root(number)
            tags = dip.name_tags(root)
            names = [n for n in root.find('sitzungsverlauf').iter('name') if len(n) == 0]
            for ordinal in sorted(ordinals):
                with self.subTest(number, ordinal=ordinal):
                    self.assertTrue(dip.label_paragraph(tags[ordinal - 1]) or tags[ordinal - 1] is names[ordinal - 1])


if __name__ == '__main__':
    unittest.main()
