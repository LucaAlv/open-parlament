"""Stable public references and durable registry contracts across rebuilds."""
from __future__ import annotations
import contextlib
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import _support
import _site_store_fixture as store_fixture
import build_site as build
import data_export
import derive
import member_rows
import persist_store as store
import person_registry as registry
from render.pages import dossier as dossier_page
import facts
import speech_kinds
from stable_ids import stable_key
import protocol_cut
import vote_links


def report(pid='s1', names=('Ada Example',)):
    return {'protocol': {'id':pid,'dokumentnummer':f'21/{pid[-1]}','datum':'2026-06-10',  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
                         'reviewed_digest':_support.reviewed_units.sitting_digest(f'21/{pid[-1]}')},  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
            'xml_reactions': _support.NO_REACTIONS, 'validation_summary':{'speech_kinds_version': speech_kinds.VERSION, 'vote_inputs_version': vote_links.INPUTS_VERSION, 'heading_paragraphs_version': build.dip.HEADING_PARAGRAPHS_VERSION, 'cut_rule_version': protocol_cut.CUT_RULE_VERSION, 'protocol_cut': None},
            # pregate-literal: HEADING_PARAGRAPHS_VERSION=1 the 1 is the TOP's index; the version comes from the constant
            'agenda_items':[{'index':1,'heading':'Debatte','xml_speakers':[  # pregate-literal: INPUTS_VERSION=1 the 1 is the TOP's index; the version comes from the constant
                {'rede_id':f'{pid}-r{index}', 'speaker':{'display_name':name,'xml_redner_id':str(index+1),'fraktion':'SPD'},
                 # pregate-literal: VERSION=19 a fixture value, not the speech rule
                 'paragraph_count':1,'char_count':19,'text':'Ein geprüfter Text.'} for index,name in enumerate(names)]}]}

class StableIDsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/"data").mkdir();self.db=self.root/'store.sqlite'

    def entries(self, reports):
        return [{'report':r,'report_path':self.root/f'{r["protocol"]["id"]}.json'} for r in reports]

    def rebuild(self, reports, **kwargs):
        with contextlib.redirect_stderr(io.StringIO()):
            return build.rebuild_database_from_entries(self.db,self.entries(reports),**kwargs)

    def rows(self, table):
        with sqlite3.connect(self.db) as conn:
            conn.row_factory=sqlite3.Row
            return [dict(r) for r in conn.execute(f'SELECT * FROM {table} ORDER BY 1')]

    def test_keys_are_namespaced_versioned_and_canonical(self):
        self.assertEqual(stable_key('x',{'a':1,'b':2}),stable_key('x',{'b':2,'a':1}))
        self.assertNotEqual(stable_key('x','1'),stable_key('x',1))
        self.assertNotEqual(stable_key('x',1),stable_key('y',1))
        self.assertRegex(stable_key('x',1),r'^x-v1-[a-f0-9]{64}$')

    # Value: protects=stable_key output is frozen for known inputs, including Unicode and the type distinction, and non-finite numbers are refused; fails_when=separators, ensure_ascii, payload shape, key version or hash change so every table key, person URL and fact id is silently re-minted; why_new=every other test computes its expectations through stable_key itself; seam=none
    def test_key_output_is_frozen_for_known_inputs(self):
        self.assertEqual(stable_key('x',1),'x-v1-3917d754158d271f418a7d083033d60dc40f1e82541c209ca972b85bfd82a35a')
        self.assertEqual(stable_key('person','xml','11005304'),'person-v1-cd689b2db95ea8e4e75f592d31361c7adf20c8a73b631060e2fba9396a92d5df')
        self.assertEqual(stable_key('party','Föhr'),'party-v1-d07fc77cfe7d1febe015d8ee917ec788ade61a037601d936c0d8770cba3314a9')
        with self.assertRaises(ValueError):stable_key('x',float('nan'))

    # Value: protects=two namesake members of different Fraktionen in one roll call get different occurrence keys; fails_when=party is dropped from vote_member_occurrence_id so they collapse into one mps row, one person and one vote_members row; why_new=the only test computed its expectation through the function itself; seam=none
    def test_vote_member_key_is_frozen_and_separates_namesakes_by_party(self):
        from stable_ids import vote_member_occurrence_id
        self.assertEqual(vote_member_occurrence_id('v1','Michael Müller','SPD'),'vote-member-v1-f65793eb91bbc3de162d308884da162b58893743ab9259460cf8fa080fa0c86d')
        self.assertEqual(vote_member_occurrence_id('v1','Michael Müller','CDU/CSU'),'vote-member-v1-89cd236d3e9f784ee39ce29e638bf5278b7f1f59553ee122960752c330a8e883')

    # Value: protects=store, renderer and bill pages derive the same rede id and occurrence key, including whitespace normalisation and the synthetic fallback; fails_when=speech_rede_id stops cleaning the id or the synthetic format changes; why_new=the shared helper had no direct test; seam=none
    def test_speech_rede_id_cleans_and_falls_back_to_the_synthetic_id(self):
        from stable_ids import speech_rede_id,speech_occurrence_id,synthetic_rede_id
        self.assertEqual(speech_rede_id('p1',3,2,'\xa0 r1 '),'r1')
        self.assertEqual(speech_rede_id('p1',3,2,None),'p1:3:2')
        self.assertEqual(speech_rede_id('p1',3,2,'  '),synthetic_rede_id('p1',3,2))
        self.assertEqual(speech_occurrence_id(7,'r1'),stable_key('speech','7','r1'))

    # Value: protects=a withheld Rede's and an erased Beitrag's id is one value whether the caller passes the parser's raw key (the renderer) or the cleaned one (persist_store), so a page anchor equals its stored row id; a blank key is the id persist made before; fails_when=the id functions stop normalising NBSP and whitespace runs, or a blank key gets a new id; why_new=TODOS "The erased-Beitrag anchor uses raw keys, the stored row cleaned ones"; seam=none; no_claim=the renderers call these functions (test_erase.StoreTests)
    def test_withheld_ids_normalise_their_keys_as_the_stored_row_does(self):
        from stable_ids import withheld_contribution_id,withheld_occurrence_id
        for function,ns in ((withheld_occurrence_id,'withheld'),(withheld_contribution_id,'withheld-contribution')):
            with self.subTest(ns):
                cleaned=stable_key(ns,'18/7','R 1')
                for protocol in ('18/7',' 18/7\xa0'):
                    for key in ('R\xa01',' R  1 ','R 1','R\xa0 1\t'):
                        self.assertEqual(function(protocol,key),cleaned)
                for blank in (None,'',' \xa0 '):
                    self.assertEqual(function('18/7',blank),stable_key(ns,'18/7',None))
                self.assertEqual(function(None,'R 1'),stable_key(ns,'None','R 1'))

    # Value: protects=a nested Beitrag's key names the unit that prints it, also where that is a split part R:2;
    #   fails_when=the key is cut at its first colon, and a Beitrag of R:2 reads as one of R; why_new=printed_in replaces
    #   parent_rede_id, which an Erwiderung printed in a Kurzintervention (18/42) points elsewhere; seam=none
    def test_a_nested_key_names_the_unit_that_prints_it(self):
        from stable_ids import printed_in
        for key,unit in (('nested:R:3','R'),('nested:R:2:3','R:2'),('nested:M4:2','M4'),('R:2',None),('',None),(None,None)):
            with self.subTest(key):
                self.assertEqual(printed_in(key),unit)

    # Value: protects=the store's clean(), the rede-id helper and the DIP person id read a source key by one whitespace rule, so a page anchor and its stored row id cannot drift apart through a copy of the rule; fails_when=one of the copies stops reading NBSP as a space, collapsing runs or reading blank as None; why_new=TODOS "The key whitespace rule is hand-copied four times"; seam=none
    def test_one_key_rule_backs_clean_the_rede_id_and_the_dip_person_id(self):
        from stable_ids import canonical_dip_person_id,key_text,speech_rede_id
        for value,expected in ((None,None),('',None),(' \xa0 ',None),('R\xa01','R 1'),(' R  1 ','R 1'),(7,'7')):
            with self.subTest(value=value):
                self.assertEqual(key_text(value),expected)
                self.assertEqual(store.clean(value),expected)
                self.assertEqual(speech_rede_id('p',3,2,value),expected or 'p:3:2')
        self.assertEqual(canonical_dip_person_id(' 07 '),'7')
        self.assertIsNone(canonical_dip_person_id('\xa0'))
        self.assertEqual(canonical_dip_person_id('a\xa0 b'),'a b')

    # Value: protects=every occurrence id reads its protocol id and source key by the store's rule, so the renderer's raw report value and persist's cleaned one give one id, and a blank protocol id hashes as 'None' in every function; fails_when=an id function hashes a raw key or protocol id again, or a blank protocol id gets a second id; why_new=TODOS "`withheld_turn_id` does not normalise its keys as its two siblings now do"; seam=none
    def test_every_occurrence_id_normalises_its_protocol_id_and_key(self):
        import stable_ids as ids
        self.assertEqual(ids.withheld_turn_id(' 18/7\xa0','R\xa01',2),ids.withheld_turn_id('18/7','R 1',2))
        self.assertEqual(ids.withheld_turn_id('18/7','R 1',2),stable_key('withheld-turn','18/7','R 1',2))
        functions=(lambda p:ids.speech_occurrence_id(p,'r1'),lambda p:ids.contribution_occurrence_id(p,ids.AgendaKey('TOP 1',1),2,'R1'),
                   lambda p:ids.contribution_occurrence_id(p,ids.AgendaKey('TOP 1',1),2,None),lambda p:ids.withheld_occurrence_id(p,'R1'),
                   lambda p:ids.withheld_turn_id(p,'R1',1),lambda p:ids.withheld_contribution_id(p,'R1'),
                   lambda p:ids.unprinted_contribution_id(p,42))
        for n,function in enumerate(functions):
            with self.subTest(n):
                self.assertEqual(function(' 18/7\xa0'),function('18/7'))
                self.assertEqual(function(''),function(None))
                self.assertEqual(function(' \xa0'),function(None))
        self.assertEqual(ids.speech_occurrence_id(None,'r1'),stable_key('speech','None','r1'))
        self.assertEqual(ids.speech_occurrence_id('p',' r\xa01 '),ids.speech_occurrence_id('p','r 1'))
        self.assertEqual(ids.synthetic_rede_id(' 18/7\xa0',3,2),'18/7:3:2')
        self.assertEqual(ids.speech_rede_id(' 18/7\xa0',3,2,None),'18/7:3:2')
        self.assertEqual(ids.synthetic_rede_id(None,3,2),'None:3:2')
        import facts
        for protocol in (' 18/7\xa0','18/7',None):
            with self.subTest(protocol=protocol):
                self.assertTrue(facts.is_synthetic_rede_id(ids.synthetic_rede_id(protocol,3,2),protocol))
                self.assertFalse(facts.is_synthetic_rede_id('ID1807100',protocol))
        key=ids.AgendaKey('TOP 1',1)
        self.assertEqual(ids.contribution_occurrence_id('18/7',key,2,' R\xa01 '),ids.contribution_occurrence_id('18/7',key,2,'R 1'))
        self.assertEqual(ids.contribution_occurrence_id('18/7',key,2,' \xa0'),stable_key('contribution','18/7','TOP 1',1,2))

    def test_reordering_and_new_sitting_preserve_shared_rows_and_references(self):
        r=report();self.rebuild([r]);before={t:self.rows(t) for t in ('agenda_items','speeches','mps','person_bindings')}
        self.rebuild([report('s2'),r])
        for table,rows in before.items():
            current={row['id']:row for row in self.rows(table)}
            for row in rows:
                for field,value in row.items():
                    if field not in ('created_at','updated_at'):
                        self.assertEqual(current[row['id']][field],value,(table,field))
        with sqlite3.connect(self.db) as conn:self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    # Value: protects=a Tagesordnungspunkt and a Beitrag without a Rede-ID (Fragestunde) keep their stored id when the source gains an item before them, so a citation keeps naming the same item; fails_when=an id is minted from the item's position in the sitting again, or two items with one top_id share an id; why_new=speech rule 23 moved 210 items and 360 Beiträge onto ids that named others before; seam=none; no_claim=a second item with the same top_id inserted before an existing one takes its number
    def test_an_inserted_agenda_item_leaves_every_other_id_unchanged(self):
        def turn(sequence):
            return {'kind':'fragestunde_frage','rede_id':None,'sequence':sequence,'char_count':5,'text':'Frage',
                    'speaker':{'display_name':'Ada Example','xml_redner_id':'1','fraktion':'SPD'}}
        r=report();first=r['agenda_items'][0]
        first.update(top_id='Tagesordnungspunkt 1',xml_contributions=[turn(2)])
        r['agenda_items']+=[{'index':n,'top_id':top_id,'heading':heading,'xml_contributions':[turn(1),turn(2)]}
                            for n,top_id,heading in ((2,'Tagesordnungspunkt 2','Fragestunde'),(3,'Tagesordnungspunkt 2','Fortsetzung'))]
        def ids():
            items={row['id']:(row['top_id'],row['heading']) for row in self.rows('agenda_items')}
            return {i:name for i,name in items.items()},{row['id']:(items[row['agenda_item_id']],row['sequence']) for row in self.rows('contributions')}
        self.rebuild([r]);items,turns=ids()
        self.assertEqual((len(items),len(turns)),(3,5))
        for item in r['agenda_items']:item['index']+=1
        r['agenda_items'].insert(0,{'index':1,'top_id':'Vor der Tagesordnung','heading':'Zur Geschäftsordnung','xml_contributions':[turn(1)]})
        self.rebuild([r]);items_after,turns_after=ids()
        self.assertEqual({i:items_after.get(i) for i in items},items)
        self.assertEqual({i:turns_after.get(i) for i in turns},turns)
        self.assertEqual((len(items_after),len(turns_after)),(4,6))

    # Value: protects=the agenda item's key is its top_id by the store's whitespace rule and its place among the items of that top_id in source-index order, whatever order the list has, and the two ids built on it are frozen; fails_when=the count follows the list order, a raw top_id is hashed, or the payload changes and re-mints every id; why_new=the ids were minted from the item index before; seam=none
    def test_agenda_keys_count_a_repeated_top_id_in_source_order(self):
        import stable_ids as ids
        items=[{'index':'3','top_id':'Einzelplan\xa004'},{'index':1,'top_id':' Einzelplan  04 '},{'index':2,'top_id':'TOP 1'},{'index':4}]
        keys=ids.agenda_keys(items)
        self.assertEqual(keys,[('Einzelplan 04',2),('Einzelplan 04',1),('TOP 1',1),(None,1)])
        self.assertEqual(ids.agenda_occurrence_id(' 5806\xa0',keys[0]),stable_key('agenda','5806','Einzelplan 04',2))
        self.assertEqual(ids.contribution_occurrence_id('5806',keys[0],7,None),stable_key('contribution','5806','Einzelplan 04',2,7))
        self.assertEqual(ids.contribution_occurrence_id('5806',keys[0],7,'R1'),stable_key('contribution','5806','R1'))
        # A Beitrag outside every agenda item and without a Rede-ID shares no id with one under an item.
        self.assertNotEqual(ids.contribution_occurrence_id('5806',None,7,None),ids.contribution_occurrence_id('5806',keys[3],7,None))

    def test_synthetic_rede_uses_source_item_index(self):
        r=report();r['agenda_items'][0]['xml_speakers'][0].pop('rede_id');self.rebuild([r])
        self.assertEqual(self.rows('speeches')[0]['rede_id'],'s1:1:1')
        self.rebuild([r,report('s2')]);self.assertIn('s1:1:1',[s['rede_id'] for s in self.rows('speeches')])

    def test_occurrence_survives_attribute_and_enrichment_changes(self):
        r=report();self.rebuild([r]);before=self.rows('mps')[0]
        speaker=r['agenda_items'][0]['xml_speakers'][0]['speaker'];speaker.update(display_name='Dr. Ada Example',abgeordnetenwatch={'id':17,'match':'ext_id'})
        self.rebuild([r]);after=self.rows('mps')[0]
        self.assertEqual((before['id'],before['person_id']),(after['id'],after['person_id']))
        self.assertEqual(after['aw_politician_id'],17)

    def test_registry_survives_empty_input_and_reappearance_independent_of_roster(self):
        r=report();self.rebuild([r]);before=self.rows('persons');bindings=self.rows('person_bindings')
        # Removing source rows explicitly simulates disappearance; rebuilds refuse missing evidence for existing protocols.
        with sqlite3.connect(self.db) as conn:
            conn.execute('DELETE FROM speeches');conn.execute('DELETE FROM agenda_items');conn.execute('DELETE FROM protocols')
        self.rebuild([],preserve_roster=False)
        self.assertEqual(self.rows('persons'),before);self.assertEqual(self.rows('person_bindings'),bindings)
        conn=facts.open_readonly(self.db)
        try:
            mps,lookup=member_rows.collect_abgeordnete(conn)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM mps').fetchone()[0],0)
            build.write_abgeordnete_pages(self.root,mps)
            self.assertTrue((self.root/'abgeordnete'/f'{before[0]["id"]}.html').exists())
        finally:conn.close()
        self.rebuild([r],preserve_roster=False);self.assertEqual(self.rows('persons'),before)

    def correction_file(self,data):
        # A distinct filename per call: corrections() caches on inode, mtime and size.
        self.corrections_written=getattr(self,'corrections_written',0)+1
        path=self.root/f'corrections-{self.corrections_written}.json';path.write_text(json.dumps({'version':1,'partitions':[],'assignments':[],'merges':[],'splits':[],'dip_successors':[],'same_person':[],**data}))
        return mock.patch.object(registry,'CORRECTIONS_PATH',path)

    def test_merge_keeps_oldest_and_emits_resolvable_alias_redirect(self):
        r=report(names=('Ada Example','Bea Example'));self.rebuild([r]);people=sorted(self.rows('persons'),key=lambda r:r['ordinal'])
        with self.correction_file({'merges':[{'persons':[p['id'] for p in people]}]}):self.rebuild([r])
        self.assertEqual(self.rows('person_aliases'),[{'id':people[1]['id'],'person_id':people[0]['id']}])
        conn=store.connect(self.db)
        try:
            mps,_=member_rows.collect_abgeordnete(conn);build.write_abgeordnete_pages(self.root,mps)
        finally:conn.close()
        redirect=self.root/'abgeordnete'/f'{people[1]["id"]}.html'
        self.assertIn(f'{people[0]["id"]}.html',redirect.read_text())

    def test_explicit_merge_survivor_can_override_oldest_allocation(self):
        r=report(names=('Ada Example','Bea Example'));self.rebuild([r]);people=sorted(self.rows('persons'),key=lambda row:row['ordinal'])
        ids=[p['id'] for p in people]
        with self.correction_file({'merges':[{'persons':ids}]}):self.rebuild([r])
        with self.correction_file({'merges':[{'persons':ids,'survivor':ids[1]}]}):self.rebuild([r])
        self.assertEqual({m['person_id'] for m in self.rows('mps')},{ids[1]})
        self.assertEqual(self.rows('person_aliases'),[{'id':ids[0],'person_id':ids[1]}])

    def test_project_allocation_does_not_reuse_an_explicit_reserved_key(self):
        conn=store.connect(self.db)
        try:
            store.initialize(conn);first=registry.allocate(conn,'p-000002');second=registry.allocate(conn)
            self.assertNotEqual(first,second)
        finally:conn.close()

    def test_invalid_corrections_preserve_database_bytes(self):
        r=report();self.rebuild([r]);before=self.db.read_bytes()
        with self.correction_file({'merges':[{'persons':['missing']}]}):
            with self.assertRaisesRegex(build.DatabaseRebuildError,'unknown persons'):self.rebuild([r])
        self.assertEqual(before,self.db.read_bytes())

    def test_alias_cycle_and_unreadable_registry_fail_without_replacement(self):
        r=report(names=('Ada Example','Bea Example'));self.rebuild([r]);people=self.rows('persons')
        with sqlite3.connect(self.db) as conn:
            conn.executemany('INSERT INTO person_aliases VALUES (?,?)',[(people[0]['id'],people[1]['id']),(people[1]['id'],people[0]['id'])])
        before=self.db.read_bytes()
        with self.assertRaisesRegex(build.DatabaseRebuildError,'Alias cycle'):self.rebuild([r])
        self.assertEqual(before,self.db.read_bytes())
        with sqlite3.connect(self.db) as conn:
            conn.execute('DELETE FROM person_aliases');conn.execute("UPDATE person_records SET evidence_json='bad'")
        before=self.db.read_bytes()
        with self.assertRaisesRegex(build.DatabaseRebuildError,'Unreadable registry'):self.rebuild([r])
        self.assertEqual(before,self.db.read_bytes())

    def test_writer_overlap_and_crash_recovery_preserve_history(self):
        r=report();self.rebuild([r]);before=self.db.read_bytes();lock=registry.writer_lock_path(self.db)
        proc=subprocess.Popen([sys.executable,'-c','import fcntl,sys,time; f=open(sys.argv[1],"a"); fcntl.flock(f,fcntl.LOCK_EX); print("locked",flush=True); time.sleep(30)',str(lock)],stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),'locked')
            with self.assertRaisesRegex(build.DatabaseRebuildError,'Another writer'):self.rebuild([r])
            self.assertEqual(before,self.db.read_bytes())
        finally:proc.terminate();proc.wait();proc.stdout.close()
        issued=self.rows('persons');self.rebuild([r]);self.assertEqual(issued,self.rows('persons'))

    def test_failed_fact_write_and_missing_evidence_leave_store_intact(self):
        r=report();self.rebuild([r]);before=self.db.read_bytes()
        with mock.patch.object(facts,'compute_and_store',side_effect=facts.FactsError('failed metric')):
            with self.assertRaisesRegex(build.DatabaseRebuildError,'failed metric'):self.rebuild([r])
        self.assertEqual(before,self.db.read_bytes())
        with self.assertRaisesRegex(build.DatabaseRebuildError,'Missing cached evidence'):self.rebuild([])
        self.assertEqual(before,self.db.read_bytes())
        self.assertEqual(list(self.root.glob('.store.sqlite.*.tmp')),[])

    def test_foehr_mende_occurrences_persist_and_link_separately(self):
        r=report(names=('Alexander Föhr','Dirk-Ulrich Mende'))
        for s in r['agenda_items'][0]['xml_speakers']:
            s['speaker'].update(xml_redner_id='11005304',abgeordnetenwatch={'id':123,'match':'ext_id'})
        self.rebuild([r]);conn=store.connect(self.db)
        try:mps,lookup=member_rows.collect_abgeordnete(conn)
        finally:conn.close()
        self.assertEqual(len(mps),2);self.assertEqual(len({m['person_id'] for m in self.rows('mps')}),2)
        markup=store_fixture.dossier(r,mp_lookup=lookup)
        for mp in mps:self.assertIn(f'../abgeordnete/{mp["id"]}.html',markup)

    def test_repeat_replay_keeps_semantic_store_and_export_generation(self):
        r=report();self.rebuild([r],keep_if_unchanged=True);before=self.db.stat().st_mtime_ns
        first=data_export.export_distribution_data(self.db,self.root/'exports')
        self.assertFalse(self.rebuild([r],keep_if_unchanged=True).replaced);self.assertEqual(before,self.db.stat().st_mtime_ns)
        second=data_export.export_distribution_data(self.db,self.root/'exports')
        self.assertEqual(first['generation'],second['generation'])
        for table in second['tables']:
            self.assertTrue(any(c['pk'] for c in table['columns']),table['name'])
            self.assertTrue(table['stable_keys'],table['name'])
            for column in table['columns']:
                if column['pk'] and column['type'] == 'TEXT':
                    self.assertTrue(column['notnull'],(table['name'],column['name']))

    def test_receipt_keys_survive_reordering_and_distinguish_same_page_speeches(self):
        r=report(names=('Ada Example','Bea Example'))
        for speech in r['agenda_items'][0]['xml_speakers']:
            speech.pop('rede_id');speech['source_page']={'page':10}
        self.rebuild([r]);conn=store.connect(self.db)
        try:
            speeches=[dict(row) for row in conn.execute('SELECT s.*,p.document_number FROM speeches s JOIN protocols p ON p.id=s.protocol_id ORDER BY s.id')]
            metric=facts.REGISTRY[0]
            row=dict(metric_id=metric['id'],metric_version=1,period_kind='week',period_key='2026-W24',wahlperiode=21,complete=1,eligible=1,publishable=1,rank=1,  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
                     receipts=[facts._speech_receipt(speech,index) for index,speech in enumerate(speeches)])
            facts.write_snapshot(conn,facts.snapshot_from_rows([metric],[row]))
            first={r['source_entity_id']:r['id'] for r in conn.execute('SELECT * FROM fact_sources')}
            self.assertEqual(set(first),{speech['id'] for speech in speeches})
            for index,receipt in enumerate(reversed(row['receipts'])):receipt['position']=index
            facts.write_snapshot(conn,facts.snapshot_from_rows([metric],[row]))
            second={r['source_entity_id']:r['id'] for r in conn.execute('SELECT * FROM fact_sources')}
            self.assertEqual(first,second)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])
        finally:conn.close()

    def test_person_page_collection_only_reads_persisted_assignments(self):
        r=report();self.rebuild([r]);before=self.db.read_bytes()
        conn=facts.open_readonly(self.db)
        try:
            with mock.patch.object(registry,'reconcile',side_effect=AssertionError('renderer must not reconcile')):
                mps,_=member_rows.collect_abgeordnete(conn)
            self.assertEqual(len(mps),1)
            assignments=dict(conn.execute('SELECT id,person_id FROM mps'))
            facts.ensure_canonical(conn)
            self.assertEqual(dict(conn.execute('SELECT mp_id,canonical_id FROM mp_canonical')),assignments)
        finally:conn.close()
        self.assertEqual(before,self.db.read_bytes())

    def test_legacy_cli_requires_explicit_replay_then_builds_pages_facts_and_exports(self):
        site=self.root/'site';data=site/'data';data.mkdir(parents=True);db=data/'open-parlament.sqlite'
        r=report();r['protocol']['reviewed_digest']=_support.shipped_digest('21/1')  # the CLI runs in a subprocess  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
        (data/'plenarprotokoll-21-1.json').write_text(json.dumps(r))  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
        with sqlite3.connect(db) as conn:
            conn.executescript('CREATE TABLE parties(id INTEGER PRIMARY KEY,name TEXT); CREATE TABLE mps(id INTEGER PRIMARY KEY,display_name TEXT); CREATE TABLE protocols(id TEXT PRIMARY KEY,document_number TEXT);')
            conn.execute('CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT)')
            conn.execute("INSERT INTO schema_migrations VALUES (1, 'legacy fixture')")
            conn.execute("INSERT INTO protocols VALUES ('s1','21/1')")  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
        before=db.read_bytes();cmd=[sys.executable,str(_support.ROOT/'scripts/build_site.py'),'--offline','--output-dir',str(site)]
        plain=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(plain.returncode,1);self.assertIn(store.UPGRADE_INSTRUCTION,plain.stderr);self.assertEqual(db.read_bytes(),before)
        with self.assertRaisesRegex(RuntimeError,'--offline --repersist'):data_export.export_distribution_data(db,site/'exports')
        upgraded=subprocess.run(cmd+['--repersist'],capture_output=True,text=True);self.assertEqual(upgraded.returncode,0,upgraded.stderr)
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])
            person=conn.execute('SELECT person_id FROM mps').fetchone()[0]
            self.assertGreater(conn.execute('SELECT COUNT(*) FROM fact_metrics').fetchone()[0],0)
        self.assertTrue((site/'abgeordnete'/f'{person}.html').exists());self.assertTrue((data/'exports/datenstand.json').exists())


class WahlperiodeTests(unittest.TestCase):
    # Value: protects=a protocol number is read from ASCII digits only; fails_when="²¹/9" raises in int() or "٢١/9" passes as 21; seam=none
    def test_only_ascii_digits_name_a_wahlperiode(self) -> None:
        import stable_ids as ids
        self.assertEqual([ids.parse_wahlperiode(value) for value in ("21/94", " 18/1 ", "²¹/9", "٢١/9", "21/٩", "21", None)],
                         [21, 18, None, None, None, None, None])


if __name__=='__main__':unittest.main()


def documents_report():
    """The fixture sitting: TOP 1 cites BT 20/123 in the XML and in its vote,
    and DIP links BT 20/456."""
    r = json.loads((_support.FIXTURES / 'report.json').read_text(encoding='utf-8'))
    r.setdefault('validation_summary', {})['speech_kinds_version'] = speech_kinds.VERSION
    r.setdefault('validation_summary', {})['cut_rule_version'] = protocol_cut.CUT_RULE_VERSION
    r.setdefault('validation_summary', {}).setdefault('protocol_cut', None)
    r['validation_summary']['vote_inputs_version'] = vote_links.INPUTS_VERSION
    r['validation_summary']['cut_rule_version'] = protocol_cut.CUT_RULE_VERSION
    r['validation_summary']['protocol_cut'] = None
    return r


class DocumentKeyTests(unittest.TestCase):
    """A Drucksache is keyed by issuer and number; its URL is an attribute."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.db = self.root / 'store.sqlite'

    def rebuild(self, reports, **kwargs):
        entries = [{'report': r, 'report_path': self.root / f'{r["protocol"]["id"]}.json'} for r in reports]
        with contextlib.redirect_stderr(io.StringIO()):
            return build.rebuild_database_from_entries(self.db, entries, **kwargs)

    def persisted(self, *reports):
        conn = sqlite3.connect(':memory:'); conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        for r in reports:
            with contextlib.redirect_stderr(io.StringIO()):
                store.persist_report(conn, r)
        self.addCleanup(conn.close)
        return conn

    @staticmethod
    def documents(conn):
        return [dict(row) for row in conn.execute(
            'SELECT id, herausgeber, document_number, url, document_type, date, title, origin_json FROM documents ORDER BY id')]

    @staticmethod
    def links(conn):
        return (sorted(tuple(row) for row in conn.execute('SELECT agenda_item_id, document_id, source FROM agenda_item_documents')),
                sorted(tuple(row) for row in conn.execute('SELECT vote_id, document_id FROM vote_documents')))

    def vote_receipt_sources(self, store_conn):
        """Fact receipts citing the vote's Drucksachen, as facts.receipts writes
        them, on a copy so the store's own facts stay the engine's."""
        conn = sqlite3.connect(':memory:'); store_conn.backup(conn); conn.row_factory = sqlite3.Row
        self.addCleanup(conn.close)
        metric = facts.REGISTRY_BY_ID['knappste-abstimmung']
        receipts = [{'entity_kind': 'document', 'source_entity_id': doc['id'], 'document_number': doc['document_number'],
                     'rede_id': None, 'page': None, 'page_quadrant': None, 'official_url': doc['url'] or None, 'position': position}
                    for position, doc in enumerate(facts.vote_documents(conn, '12345'))]
        row = dict(metric_id=metric['id'], metric_version=metric['version'], period_kind='week', period_key='2024-W20',
                   wahlperiode=20, complete=1, eligible=1, publishable=1, rank=1, receipts=receipts)
        facts.write_snapshot(conn, facts.snapshot_from_rows([metric], [row]))
        return sorted(tuple(r) for r in conn.execute('SELECT id, source_entity_id, official_url FROM fact_sources'))

    # Value: protects=a DIP URL rewrite for the same Drucksache keeps documents.id, both junctions and fact_sources.id, and a third identical replay reuses the store; fails_when=the URL is part of the document key again (stable_key('document', number, url)); why_new=no test rebuilt a store with a changed document URL; seam=none
    def test_a_url_rewrite_keeps_document_keys_junctions_and_receipts(self):
        first = documents_report()
        self.assertTrue(self.rebuild([first], keep_if_unchanged=True).replaced)
        conn = store.connect(self.db)
        try:
            before, before_links = self.documents(conn), self.links(conn)
            before_receipts = self.vote_receipt_sources(conn)
        finally:
            conn.close()
        rewritten = documents_report()
        item = rewritten['agenda_items'][0]
        item['xml_drucksachen'][0]['url'] = 'https://dserver.bundestag.de/btd/20/001/2000123.pdf'
        item['api']['linked_drucksachen'][0]['url'] = 'https://dserver.bundestag.de/btd/20/004/2000456.pdf'
        self.assertTrue(self.rebuild([rewritten], keep_if_unchanged=True).replaced)
        conn = store.connect(self.db)
        try:
            after = self.documents(conn)
            self.assertEqual([d['id'] for d in after], [d['id'] for d in before])
            self.assertEqual({d['url'] for d in after}, {'https://dserver.bundestag.de/btd/20/001/2000123.pdf',
                                                        'https://dserver.bundestag.de/btd/20/004/2000456.pdf'})
            self.assertEqual(self.links(conn), before_links)
            after_receipts = self.vote_receipt_sources(conn)
            self.assertEqual([r[:2] for r in after_receipts], [r[:2] for r in before_receipts])
            self.assertEqual([r[2] for r in after_receipts], ['https://dserver.bundestag.de/btd/20/001/2000123.pdf'])
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
        finally:
            conn.close()
        self.assertFalse(self.rebuild([rewritten], keep_if_unchanged=True).replaced)

    # Value: protects=a Bundestag and a Bundesrat Drucksache printing the same number stay two documents, and a roll-call number joins the Bundestag one; fails_when=the key drops the issuer; why_new=only the URL kept them apart before; seam=none
    def test_bundestag_and_bundesrat_documents_of_one_number_stay_apart(self):
        r = documents_report()
        r['agenda_items'][0]['api']['linked_drucksachen'] = [
            {'dokumentnummer': '20/123', 'url': 'https://dserver.bundestag.de/brd/2020/0020-23.pdf', 'titel': 'BR'},
            {'dokumentnummer': '20/123', 'herausgeber': 'BR', 'url': 'https://dip.bundestag.de/moved.pdf', 'titel': 'BR'},
            {'dokumentnummer': '20/123', 'herausgeber': 'BT', 'url': 'https://dserver.bundestag.de/btd/20/001/2000123.pdf'},
        ]
        conn = self.persisted(r)
        rows = {d['herausgeber']: d for d in self.documents(conn)}
        self.assertEqual(set(rows), {'BT', 'BR'})
        self.assertEqual(rows['BT']['url'], 'https://dserver.bundestag.de/btd/20/001/2000123.pdf')
        self.assertEqual(self.links(conn)[1], [('12345', rows['BT']['id'])])

    # Value: protects=the URL and DIP metadata of a Drucksache seen in several representations do not depend on persist order, a news-site URL fragment never becomes a document, and number spellings are one document; fails_when=the last upsert wins, the fragment filter or the number canonicalisation goes; why_new=keyed by URL, each representation used to be its own row; seam=none
    def test_representations_fold_into_one_document_in_any_persist_order(self):
        def variant(order):
            r = documents_report()
            item = r['agenda_items'][0]
            docs = [
                # DIP once filed 20/11710 under another Drucksache's PDF.
                {'dokumentnummer': '20/11710', 'url': 'https://dserver.bundestag.de/btd/20/095/2009522.pdf',
                 'drucksachetyp': 'Antrag', 'titel': 'B'},
                {'dokumentnummer': '20/11710', 'url': 'https://dserver.bundestag.de/btd/20/117/2011710.pdf',
                 'drucksachetyp': 'Antrag', 'titel': 'A', 'datum': '2024-05-01'},
                {'dokumentnummer': ' 20/011710 ', 'url': 'https://dserver.bundestag.de/btd/>20/117/2011710.pdf'},
            ]
            item['api']['linked_drucksachen'] = [docs[i] for i in order]
            item['xml_drucksachen'] = [{'dokumentnummer': '20/11710', 'url': None},
                                       {'dokumentnummer': '11/09', 'url': 'https://de.euronews.com/2022/11/09/x'}]
            item['votes'][0]['document_numbers'] = ['20/11710']
            return r
        results = []
        for order in ((0, 1, 2), (2, 1, 0), (1, 2, 0)):
            conn = self.persisted(variant(order))
            results.append((self.documents(conn), self.links(conn)))
        self.assertEqual(results[0], results[1]); self.assertEqual(results[0], results[2])
        (document,) = results[0][0]
        self.assertEqual((document['herausgeber'], document['document_number']), ('BT', '20/11710'))
        self.assertEqual(document['url'], 'https://dserver.bundestag.de/btd/20/117/2011710.pdf')
        self.assertEqual((document['title'], document['date']), ('A', '2024-05-01'))
        self.assertEqual(len(results[0][1][0]), 2)  # one xml and one api link to the one document

    # Value: protects=a Bundesrat Drucksache keeps the PDF whose path encodes its number, whichever persist order DIP's misfiled URL arrives in; fails_when=_encodes_document_number stops matching /brd/ paths, so the smallest text wins; why_new=only Bundestag URLs were ranked; seam=none; no_claim=zu-/three-part numbers have no checkable path
    def test_a_bundesrat_document_keeps_the_pdf_that_encodes_its_number_in_any_order(self):
        right, misfiled = 'https://dserver.bundestag.de/brd/2023/0041-23.pdf', 'https://dserver.bundestag.de/brd/2023/0040-23.pdf'
        docs = [{'dokumentnummer': '41/23', 'herausgeber': 'br', 'url': misfiled},
                {'dokumentnummer': ' 41/23 ', 'herausgeber': 'BR', 'url': right},
                {'dokumentnummer': 'zu41/23', 'herausgeber': 'BR', 'url': 'https://dserver.bundestag.de/brd/2023/0041-23.pdf'}]
        results = []
        for order in ((0, 1, 2), (2, 1, 0), (1, 2, 0)):
            r = documents_report()
            r['agenda_items'][0]['api']['linked_drucksachen'] = [docs[i] for i in order]
            r['agenda_items'][0]['xml_drucksachen'] = []
            vote = r['agenda_items'][0]['votes'][0]
            vote['document_numbers'] = []
            r['agenda_items'][0]['votes'] = []  # a vote without numbers is a sitting vote (vote_links)
            r['sitting_votes'] = [vote]
            results.append(self.documents(self.persisted(r)))
        self.assertEqual(results[0], results[1]); self.assertEqual(results[0], results[2])
        by_number = {d['document_number']: d for d in results[0]}
        self.assertEqual(set(by_number), {'41/23', 'zu41/23'})  # Bundesrat forms stay as printed
        self.assertEqual({d['herausgeber'] for d in results[0]}, {'BR'})
        self.assertEqual(by_number['41/23']['url'], right)

    # Value: protects=a store whose documents are still keyed by URL is refused with the replay instruction; fails_when=require_current_schema stops checking the documents table, so render and export read stale keys; why_new=schema 4 changes the documents key; seam=none
    def test_a_schema_3_documents_table_requires_the_explicit_replay(self):
        conn = sqlite3.connect(':memory:')
        conn.execute("CREATE TABLE documents (id TEXT PRIMARY KEY NOT NULL, document_number TEXT NOT NULL, url TEXT NOT NULL DEFAULT '')")
        with self.assertRaisesRegex(RuntimeError, '--offline --repersist'):
            store.require_current_schema(conn)
        conn.close()


class SourceIdNormalisationTests(unittest.TestCase):
    # Value: protects=a DIP person id given as 7, "7" or " 07 " is one roster occurrence and one identity, while a missing id stays missing; fails_when=roster_occurrence_id hashes the raw value (7 and "7" differ under stable_key's type rule); why_new=deferred from handoff 03; seam=none
    def test_roster_ids_given_as_number_or_text_are_one_occurrence(self):
        from stable_ids import roster_occurrence_id, canonical_dip_person_id
        self.assertEqual(roster_occurrence_id(7), roster_occurrence_id('7'))
        self.assertEqual(roster_occurrence_id(' 07 '), roster_occurrence_id('7'))
        self.assertEqual(roster_occurrence_id('7'), stable_key('roster', '7'))  # issued keys unchanged
        for missing in (None, '', '  ', 0, '0', True, 7.0):
            self.assertIsNone(roster_occurrence_id(missing), missing)
            self.assertIsNone(canonical_dip_person_id(missing), missing)
        self.assertEqual(derive.mp_identity(dip_person_id=7), 'dip:7')
        conn = sqlite3.connect(':memory:'); conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON'); store.initialize(conn)
        for pid, person_id in (('a', 7), ('b', '7')):
            r = {'protocol': {'id': pid, 'dokumentnummer': {'a': '21/1', 'b': '21/2'}[pid], 'datum': '2026-06-10'},  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
                 'xml_reactions': _support.NO_REACTIONS, 'validation_summary': {'speech_kinds_version': speech_kinds.VERSION, 'vote_inputs_version': vote_links.INPUTS_VERSION, 'heading_paragraphs_version': build.dip.HEADING_PARAGRAPHS_VERSION, 'cut_rule_version': protocol_cut.CUT_RULE_VERSION, 'protocol_cut': None}, 'agenda_items': [],
                 'sampled_people': [{'id': person_id, 'titel': 'Ada Example', 'fraktion': 'SPD'}]}
            store.persist_report(conn, r)
        self.assertEqual([tuple(r) for r in conn.execute('SELECT identity_key, dip_person_id FROM mps')], [('dip:7', '7')])
        self.assertEqual([r[0] for r in conn.execute('SELECT id FROM person_bindings')], [stable_key('roster', '7')])
        conn.close()

    # Value: protects=an agenda source index given as 1 or "1" keys the same agenda item and synthetic rede id in persist, render and bills, and malformed ones are refused; fails_when=a consumer goes back to int(x or 0) or the raw value; why_new=persist int()-ed while render and bills did not; seam=none
    def test_source_index_forms(self):
        from stable_ids import source_index, speech_rede_id
        for value, expected in ((3, 3), ('3', 3), (' 03 ', 3), (0, 0)):
            self.assertEqual(source_index(value), expected)
        self.assertEqual(source_index(None), 0)  # a fixture without one; the loader refuses it
        for invalid in (True, -1, '-1', '3a', 3.0, '', '²'):
            with self.assertRaises(ValueError, msg=repr(invalid)):
                source_index(invalid)
        self.assertEqual(speech_rede_id('p', source_index('03'), 1, None), speech_rede_id('p', 3, 1, None))
        keys = []
        for index in (1, '01'):
            r = report(names=('Ada Example', 'Bea Example'))
            r['agenda_items'][0]['index'] = index
            for speech in r['agenda_items'][0]['xml_speakers']:
                speech.pop('rede_id')
            conn = sqlite3.connect(':memory:'); conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA foreign_keys = ON'); store.persist_report(conn, r)
            keys.append((sorted(tuple(row) for row in conn.execute('SELECT id, item_index FROM agenda_items')),
                         sorted(row[0] for row in conn.execute('SELECT id FROM speeches'))))
            # The renderer finds each stored occurrence: a person link per speech.
            lookup = {row[0]: f'person-{n}' for n, row in enumerate(conn.execute('SELECT id FROM speeches ORDER BY id'))}
            conn.close()
            markup = store_fixture.dossier(r, mp_lookup=lookup)
            self.assertIn('id="top-1"', markup)
            for person in lookup.values():
                self.assertIn(f'../abgeordnete/{person}.html', markup)
        self.assertEqual(keys[0], keys[1])

    # Value: protects=the cached-report load accepts an index written as text and refuses a malformed or repeated one; fails_when=the loader goes back to isinstance(int) or stops checking duplicates (persist would abort on UNIQUE instead); why_new=the loader was the only index check; seam=none
    def test_the_cached_report_load_refuses_malformed_and_repeated_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp); (out / 'data').mkdir()
            r = report()
            protocols = [{'id': 's1', 'dokumentnummer': '21/1', 'datum': '2026-06-10'}]  # pregate-literal: VERSION=21 the Wahlperiode, not the speech rule
            path = out / 'data' / 'plenarprotokoll-21-1.json'
            for items, ok in (([{'index': '1'}], True), ([{'index': 'x'}], False), ([{}], False),
                              ([{'index': 1}, {'index': '1'}], False)):
                r['agenda_items'] = items
                path.write_text(json.dumps(r), encoding='utf-8')
                with self.subTest(items=items):
                    if ok:
                        self.assertEqual(len(build.load_existing_detail_entries(out, protocols, strict=True)), 1)
                    else:
                        with self.assertRaises(build.CachedReportError):
                            build.load_existing_detail_entries(out, protocols, strict=True)
