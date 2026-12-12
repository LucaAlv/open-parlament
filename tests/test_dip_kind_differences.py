"""The census of the last DIP kind differences
(docs/plans/dip-kind-differences/census.py → census.tsv) and the per-unit Kind
diff of a replay (docs/plans/dip-kind-differences/unit_diff.py)."""

import collections
import contextlib
import csv
import importlib.util
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import _support
import reviewed_units

PLAN = _support.ROOT / 'docs/plans/dip-kind-differences'
CENSUS = _support.ROOT / 'docs/plans/dip-kind-differences/census.py'
UNIT_DIFF = _support.ROOT / 'docs/plans/dip-kind-differences/unit_diff.py'


def load(path, name):
    """Load a plan script without leaving its sys.path entries or the
    beitraege-as-reden ``census`` module behind for other tests."""
    saved_path, saved_census = list(sys.path), sys.modules.get('census')
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = saved_path
        if saved_census is None:
            sys.modules.pop('census', None)
        else:
            sys.modules['census'] = saved_census


def census_rows():
    with (PLAN / 'census.tsv').open(encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle, delimiter='\t'))


class CensusTsvTest(unittest.TestCase):
    # Value: protects=the README's tally (39 rows, 46 units; recorded 16/18, cut 8/13, dip_error 2/2, owner 13/13) and its claim that every row balances and every unit has an identity are what census.tsv holds; fails_when=a rerun of census.py or a hand edit changes the TSV and the README is not updated, or a diagnostics row's units stop summing to dip - xml; why_new=the census asserts these only when run against the reference store, which no test has; seam=the committed census.tsv; no_claim=whether the TSV matches today's store
    def test_tally_and_balance_match_the_readme(self):
        census = load(CENSUS, 'dip_kind_census')
        rows = census_rows()
        self.assertEqual(list(rows[0]), census.COLUMNS)
        groups = collections.defaultdict(list)
        for row in rows:
            self.assertIn(row['side'], {'dip_only', 'store_only'})
            self.assertIn(row['identity'], {'exact', 'near', 'pinned', 'read'})
            groups[(row['sitting'], row['kind'])].append(row)
        for key, units in groups.items():
            with self.subTest(row=key):
                signed = sum(1 if unit['side'] == 'dip_only' else -1 for unit in units)
                self.assertEqual(signed, int(units[0]['dip']) - int(units[0]['xml']))
                self.assertEqual(len({unit['cause'] for unit in units}), 1)
        tally = collections.Counter()
        for units in groups.values():
            tally[(units[0]['cause'], 'rows')] += 1
            tally[(units[0]['cause'], 'units')] += len(units)
        self.assertEqual(len(groups), 39)
        self.assertEqual(len(rows), 46)
        self.assertEqual(dict(tally), {
            ('recorded', 'rows'): 16, ('recorded', 'units'): 18,
            ('cut', 'rows'): 8, ('cut', 'units'): 13,
            ('dip_error', 'rows'): 2, ('dip_error', 'units'): 2,
            ('owner', 'rows'): 13, ('owner', 'units'): 13,
        })

    # Value: protects=each DIP error the census names is listed in scripts/reviewed_units.json with the Kind the rules store, as the README and docs/source-errors.md C9 say; fails_when=an entry is dropped or names another Kind or unit; why_new=no test ties the census rows to the reviewed list; seam=census.tsv and reviewed_units.json; no_claim=that the readers were right
    def test_dip_errors_are_listed_as_stored(self):
        errors = [row for row in census_rows() if row['cause'] == 'dip_error']
        listed = {(entry['sitting'], entry['rede_id']): entry['kind']
                  for sitting in {row['sitting'] for row in errors} for entry in reviewed_units.load().get(sitting, [])}
        self.assertEqual({(row['sitting'], row['rede_id']) for row in errors},
                         {('18/231', 'ID1823100600'), ('20/41', 'ID204106100')})
        for row in errors:
            with self.subTest(unit=row['rede_id']):
                self.assertEqual(listed.get((row['sitting'], row['rede_id'])), row['kind'])


class CensusMatchingTest(unittest.TestCase):
    # Value: protects=the census pairs a unit with DIP's Aktivität at the exact page, a blank quadrant on either side matching any, and within one page only in its wide pass; fails_when=near() pairs another quadrant or page exactly, or pairs a page-less unit; why_new=the pairing rule decides which units become rows; seam=census.near; no_claim=person matching
    def test_near(self):
        near = load(CENSUS, 'dip_kind_census').near
        self.assertTrue(near((100, 'A'), (100, 'A'), wide=False))
        self.assertTrue(near((100, ''), (100, 'C'), wide=False))
        self.assertFalse(near((100, 'A'), (100, 'B'), wide=False))
        self.assertFalse(near((100, 'A'), (101, 'A'), wide=False))
        self.assertTrue(near((100, 'A'), (101, 'D'), wide=True))
        self.assertFalse(near((100, 'A'), (102, 'A'), wide=True))
        self.assertFalse(near((None, ''), (100, 'A'), wide=True))


def make_store(site, speeches=(), contributions=(), withheld=(), withheld_contributions=()):
    data = site / 'data'
    data.mkdir(parents=True)
    db = sqlite3.connect(data / 'open-parlament.sqlite')
    db.executescript("""
        create table protocols (id integer primary key, document_number text);
        create table speeches (protocol_id integer, rede_id text);
        create table contributions (protocol_id integer, rede_id text, kind text);
        create table withheld_units (protocol_id integer, rede_id text);
        create table withheld_contributions (protocol_id integer, rede_id text, kind text);
        insert into protocols values (1, '20/41'), (2, '18/231');
    """)
    db.executemany('insert into speeches values (?, ?)', speeches)
    db.executemany('insert into contributions values (?, ?, ?)', contributions)
    db.executemany('insert into withheld_units values (?, ?)', withheld)
    db.executemany('insert into withheld_contributions values (?, ?, ?)', withheld_contributions)
    db.commit()
    db.close()
    return site


class UnitDiffTest(unittest.TestCase):
    # Value: protects=the README's "0 units change Kind" rests on unit_diff listing every unit whose Kind differs between two stores, withheld units included, and no unchanged one; fails_when=a moved, added, removed or newly withheld unit is not printed, or an unchanged one is; why_new=compare_store_values sums kinds and cannot show a unit; seam=unit_diff.main over two built stores; no_claim=the replay itself
    def test_lists_exactly_the_units_that_moved(self):
        unit_diff = load(UNIT_DIFF, 'dip_kind_unit_diff')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = make_store(root / 'before', speeches=[(1, 'ID1'), (1, 'ID2')],
                                contributions=[(2, 'ID3', 'zwischenfrage'), (2, 'ID4', 'erwiderung')],
                                withheld=[(1, 'ID6')])
            after = make_store(root / 'after', speeches=[(1, 'ID1')],
                               contributions=[(2, 'ID3', 'kurzintervention'), (2, 'ID4', 'erwiderung'),
                                              (2, 'ID5', 'erwiderung')],
                               withheld=[(1, 'ID6')], withheld_contributions=[(1, 'ID2', 'erwiderung')])
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                unit_diff.main(before, after)
        self.assertEqual(out.getvalue().splitlines(), [
            '18/231\tID3\tzwischenfrage\tkurzintervention',
            '18/231\tID5\t-\terwiderung',
            '20/41\tID2\trede\twithheld:erwiderung',
        ])
        self.assertEqual(err.getvalue().strip(), '3 units moved')

    # Value: protects=two stores with the same units give an empty diff, as the replay of this branch reported; fails_when=unit_diff reports a unit whose Kind did not change; why_new=see above; seam=unit_diff.main; no_claim=none
    def test_identical_stores_print_nothing(self):
        unit_diff = load(UNIT_DIFF, 'dip_kind_unit_diff')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = dict(speeches=[(1, 'ID1')], contributions=[(2, 'ID3', 'kurzintervention')])
            before, after = make_store(root / 'a', **rows), make_store(root / 'b', **rows)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                unit_diff.main(before, after)
        self.assertEqual(out.getvalue(), '')
        self.assertEqual(err.getvalue().strip(), '0 units moved')


if __name__ == '__main__':
    unittest.main()
