"""The term series in the export: the counts per Rede, and the recipes r14, r15 and r16 over them."""
from __future__ import annotations

import contextlib
import dataclasses
import gzip
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _daten_fixture
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as b
import data_export
import data_manifest
import data_recipes
import member_rows
import persist_store
import terms
from render.pages import begriffe, daten

R14, R15, R16 = "r14-begriffe-quartal", "r15-begriffe-debatten", "r16-begriffe-woerter"


class TermSeriesExport(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = self.tmp / "pulse.sqlite"
        self.ids = _daten_fixture.seed_store(self.db_path)
        with contextlib.closing(persist_store.connect(self.db_path)) as conn:
            _mps, self.lookup = member_rows.collect_abgeordnete(conn)
            conn.execute("UPDATE speeches SET text = 'Redetext vier' WHERE text = 'Rente vier'")  # these tests say every word themselves
            conn.commit()
        patcher = mock.patch.object(b.build_revision, "authored_inputs_problem", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def export(self) -> dict:
        return data_export.export_distribution_data(
            self.db_path, self.tmp / "exports", mp_lookup=self.lookup, license_text="", commit="abc123",
            readiness={"votes": "ready", "aw-profiles": "unavailable", "mp-roster": "ready"})

    def recipe(self, recipe: str) -> list[dict]:
        return next(r for r in self.export()["recipes"] if r["id"] == recipe)["rows"]

    def table(self, name: str) -> list[tuple]:
        manifest = self.export()
        packed = self.tmp / "exports" / manifest["generation"] / manifest["files"][0]["name"]
        copy = self.tmp / "copy.sqlite"
        copy.write_bytes(gzip.decompress(packed.read_bytes()))
        with contextlib.closing(sqlite3.connect(copy)) as conn:
            return conn.execute(name).fetchall()

    def add(self, number: str, day: str | None, *reden: tuple[str, str, str | None], tops: tuple[tuple[str | None, str | None], ...] = (("T1", "TOP 1"),)) -> str:
        """A sitting with ``tops`` (label, heading) and one Rede per (id of the TOP and Fraktion or Sprechrolle, text)."""
        protocol = "p-" + number.replace("/", "-")
        now = persist_store.utc_now()
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            conn.execute("INSERT INTO protocols(id, document_number, date, title, xml_header_json, created_at, updated_at)"
                         " VALUES (?, ?, ?, 'Zusatz', '{}', ?, ?)", (protocol, number, day, now, now))
            for index, (label, heading) in enumerate(tops, 1):
                conn.execute("INSERT INTO agenda_items(id, protocol_id, item_index, top_id, heading, created_at, updated_at)"
                             " VALUES (?, ?, ?, ?, ?, ?, ?)", (f"{protocol}-{index}", protocol, index, label, heading, now, now))
            for sequence, (top, side, text) in enumerate(reden, 1):
                role = side if side in ("bundesregierung", "bundesrat", "weitere") else None
                conn.execute("INSERT INTO speeches(id, protocol_id, agenda_item_id, rede_id, sequence, mp_id, char_count, text, fraktion,"
                             " sprechrolle, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                             (f"s-{number}-{sequence}", protocol, f"{protocol}-{top}", f"R-{number}-{sequence}", sequence, self.ids["other_mp"],
                              len(text or ""), text, None if role else side, role, now, now))
            conn.execute("INSERT OR REPLACE INTO speech_rule_inputs SELECT id, ?, ?, ? FROM protocols",
                         (persist_store.speech_kinds.VERSION, persist_store.reviewed_units.digest([]), persist_store.protocol_cut.CUT_RULE_VERSION))
        return protocol

    # Value: protects=the download holds each hit by Rede, topic and word form, the words of each Rede as sitting_coverage
    #   counts them, and the rule itself; fails_when=a reader cannot leave a word out and count again; why_new=export format
    #   56; seam=the exported SQLite file
    def test_the_download_holds_hits_words_and_the_rule(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "Klimaschutz jetzt: Klimaschutz und die Miete."), ("1", "AfD", "Kein EU-Klimaziel."), ("1", "SPD", None))
        self.assertEqual(self.table("SELECT speech_id, topic, word, hits FROM term_mentions WHERE speech_id LIKE 's-20/110%' ORDER BY 1, 2, 3"),
                         [("s-20/110-1", "klima", "klimaschutz", 2), ("s-20/110-1", "wohnen", "miete", 1), ("s-20/110-2", "klima", "klimaziel", 1)])
        self.assertEqual(self.table("SELECT speech_id, words FROM speech_words WHERE speech_id LIKE 's-20/110%' ORDER BY 1"),
                         [("s-20/110-1", 6), ("s-20/110-2", 2), ("s-20/110-3", 0)])
        self.assertEqual(self.table("SELECT document_number FROM sitting_coverage c WHERE words_stored IS NOT (SELECT SUM(w.words) FROM"
                                    " speech_words w JOIN speeches s ON s.id = w.speech_id WHERE s.protocol_id = c.protocol_id) AND words_stored > 0"), [])
        shipped = terms.parse(terms.PATH.read_text(encoding="utf-8"))
        self.assertEqual(sorted(self.table("SELECT topic, label, pattern, excluded FROM term_patterns")), sorted(
            (t.id, t.label, p, int(out)) for t in shipped.topics for out, patterns in ((False, t.include), (True, t.without)) for p in patterns))

    # Value: protects=r14: hits per 10,000 words of the group, a role on its own, 0 where a group says none of the words, no
    #   row for a group without a Rede; fails_when=words of other groups enter, a topic without a hit loses its row, or the
    #   join over word forms multiplies the words; why_new=recipe r14; seam=export; no_claim=the real store's figures
    def test_r14_counts_hits_per_ten_thousand_words_of_the_group(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "Klimaschutz und Klimakrise und Klimaschutz"), ("1", "SPD", "ganz ohne ein Wort davon"),
                 ("1", "bundesregierung", "Die Klimapolitik"))
        rows = {(row["thema"], row["fraktion"]): row for row in self.recipe(R14) if row["quartal"] == "2023-Q1"}
        spd = rows["Klima", "SPD"]
        self.assertEqual((spd["wahlperiode"], spd["treffer"], spd["woerter_gruppe"], spd["je_10000_woerter"], spd["reden_mit_treffer"], spd["reden_gruppe"]),
                         (20, 3, 10, 3000.0, 1, 2))
        # 4 hits in the 12 words of the plenary.
        self.assertEqual((spd["plenum_je_10000_woerter"], spd["wenig_text"]), (3333.33, 1))
        self.assertEqual((rows["Klima", "Bundesregierung"]["treffer"], rows["Klima", "Bundesregierung"]["je_10000_woerter"]), (1, 5000.0))
        self.assertEqual((rows["Rente", "SPD"]["treffer"], rows["Rente", "SPD"]["je_10000_woerter"]), (0, 0.0))
        self.assertEqual({fraktion for _thema, fraktion in rows}, {"SPD", "Bundesregierung"})

    # Value: protects=the query a topic page prints lists every Rede behind one value of r14, so that its rows give the value;
    #   fails_when=it leaves out the Reden without a hit, whose words are in the rate, repeats the words of a Rede per word form,
    #   or takes another topic, another group or the other Wahlperiode of a quarter two share; why_new=Codex on PR 414, 2027-01-01;
    #   seam=the exported SQLite file
    def test_the_query_on_the_page_lists_the_reden_behind_one_value(self) -> None:
        self.add("20/110", "2024-11-06", ("1", "SPD", "Klimaschutz und Klimaschutz und Klimaziel und Rente"), ("1", "AfD", "Klimaziel"),
                 ("1", "SPD", "Klimakrise"), ("1", "SPD", "ganz ohne ein Wort davon"))
        self.add("21/910", "2024-12-20", ("1", "SPD", "Klimawandel"))
        self.add("20/111", "2025-01-15", ("1", "SPD", "Klimawandel"))
        rows = self.table(begriffe.single_reden_sql("Klima"))
        self.assertEqual([(row[0], row[3], row[4], row[6]) for row in rows],
                         [("20/110", 3, 7, "s-20/110-1"), ("20/110", 1, 1, "s-20/110-3"), ("20/110", 0, 5, "s-20/110-4")])
        self.assertEqual([sorted((row[5] or "").split(", ")) for row in rows], [["klimaschutz (2)", "klimaziel (1)"], ["klimakrise (1)"], [""]])
        [value] = [row for row in self.recipe(R14) if (row["wahlperiode"], row["quartal"], row["thema"], row["fraktion"]) == (20, "2024-Q4", "Klima", "SPD")]
        self.assertEqual((len(rows), value["je_10000_woerter"]), (value["reden_gruppe"], 3076.92))  # 4 hits in 13 words
        self.assertEqual(round(10000 * sum(row[3] for row in rows) / sum(row[4] for row in rows), 2), 3076.92)

    # Value: protects=the published limit of wenig_text; fails_when=the number is printed as 10,000, which reads as ten in German;
    #   why_new=landing review, 2026-12-31; seam=the manifest's column definitions
    def test_r14_states_the_limit_of_a_thin_group_in_german(self) -> None:
        definitions = next(r for r in self.export()["recipes"] if r["id"] == R14)["column_definitions"]
        meaning = definitions["wenig_text"]
        self.assertTrue(meaning.startswith("1, wenn woerter_gruppe unter 10.000 liegt:"), meaning)

    # Value: protects=a reader of r15 and r16 learns that Reden are missing where a Protokoll file is cut; fails_when=a count of
    #   Reden is published as complete; why_new=landing review, 2027-01-01; seam=the published caveats
    def test_r15_and_r16_say_that_cut_files_leave_reden_out(self) -> None:
        cut = {"by_wahlperiode": [{"wp": "21", "sittings": 2, "unindexed": 0, "reden": 10, "zu_protokoll": 0, "unplaced_reden": 0}], "by_sitting": [],
               "by_zusammenschluss": [{"wp": "21", "zusammenschluss": "SPD", "reden_stored": 90, "reden_missing": 10}]}
        self.assertIn("fehlen die letzten Debatten dieses Tages (r13-fehlende-reden)", data_recipes.recipe_caveat(data_recipes.RECIPES_BY_ID[R15], None))
        self.assertIn("laut DIP 10 von 100 (10,0 %) in der 21. Wahlperiode", data_recipes.recipe_caveat(data_recipes.RECIPES_BY_ID[R16], None, cut))

    # Value: protects=the Daten page says what each new table holds and that the store has none of them; fails_when=a table falls
    #   back to "Persistierte Tabelle"; why_new=landing review, 2026-12-31; seam=the captions of the Daten page
    def test_the_daten_page_describes_the_tables(self) -> None:
        for table in ("term_patterns", "term_mentions", "speech_words"):
            self.assertTrue(daten.DATABASE_TABLE_DESCRIPTIONS.get(table, "").endswith("Nur in der Verteilkopie."), table)

    # Value: protects=a quarter two Wahlperioden share gives a period each, the marks are the quarter's own and a sitting
    #   without a date keeps its rows; fails_when=2025-Q1 pools two Bundestage, or a cut file marks the whole year;
    #   why_new=recipe r14; seam=export
    def test_r14_periods_and_marks_are_the_quarters_within_a_wahlperiode(self) -> None:
        self.add("20/210", "2025-02-11", ("1", "SPD", "Klimaschutz"))
        self.add("21/1", "2025-03-25", ("1", "SPD", "die Wohnung"))
        cut = self.add("21/20", "2025-07-01", ("1", "SPD", "die Rente"))
        self.add("21/2", None, ("1", "SPD", "die Rente"))
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE protocols SET xml_cut = 1 WHERE id = ?", (cut,))
        rows = [row for row in self.recipe(R14) if row["thema"] == "Klima" and row["fraktion"] == "SPD"]
        self.assertEqual([(row["wahlperiode"], row["quartal"], row["treffer"], row["duenn"], row["sitzungen"], row["sitzungen_abgebrochen"]) for row in rows][:4],
                         [(21, "2025-Q3", 0, 1, 1, 1), (21, "2025-Q1", 0, 0, 1, 0), (21, None, 0, 0, 1, 0), (20, "2025-Q1", 1, 0, 1, 0)])

    def change_store(self, statement: str, *values) -> None:
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            conn.execute(statement, values)

    # Value: protects=the published limit of wenig_text: 10,000 words are enough, one fewer is not; fails_when=the limit moves or the
    #   comparison takes 10,000 in; why_new=the landing review broke it and no test failed; seam=export
    def test_r14_marks_a_group_under_ten_thousand_words(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "wort " * 10_000), ("1", "AfD", "wort " * 9_999))
        marks = {(row["fraktion"], row["woerter_gruppe"], row["wenig_text"]) for row in self.recipe(R14) if row["quartal"] == "2023-Q1"}
        self.assertEqual(marks, {("SPD", 10_000, 0), ("AfD", 9_999, 1)})

    # Value: protects=duenn for an excluded sitting, which marks its own quarter, and every quarter of its Wahlperiode without a date;
    #   fails_when=the gap marks no quarter, or another one; why_new=r7 has the test for years only; seam=export
    def test_r14_marks_the_quarter_of_an_excluded_sitting(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "Klima"))
        self.add("20/111", "2023-05-10", ("1", "SPD", "Klima"))
        self.add("21/1", "2025-03-25", ("1", "SPD", "Klima"))
        for day, first, second in (("2023-03-01", 1, 0), ("2023-08-01", 0, 0), (None, 1, 1)):
            with self.subTest(date=day):
                with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
                    conn.execute("DELETE FROM coverage_exclusions")
                    persist_store.persist_coverage_exclusions(conn, b.exclusion_rows([
                        {"document_number": "20/112", "date": day, "reason": "source_defect", "reason_detail": "Die Datei enthält eine andere Sitzung."}]))
                marks = {row["quartal"]: (row["duenn"], row["sitzungen_ausgeschlossen"], row["sitzungen"]) for row in self.recipe(R14)}
                self.assertEqual([marks[quarter] for quarter in ("2023-Q1", "2023-Q2", "2025-Q1")], [(first, first, 1), (second, second, 1), (0, 0, 1)])

    # Value: protects=duenn for withheld words: 2 % is complete, more is thin, compared before rounding; fails_when=the comparison is
    #   >=, or reads the rounded share; why_new=r7 has the test for years only; seam=export
    def test_r14_marks_a_quarter_above_two_percent_withheld_words(self) -> None:
        import test_withholding as tw
        with contextlib.closing(persist_store.connect(self.db_path)) as conn, conn:
            persist_store.persist_report(conn, tw.report(tw.dip.parse_protocol_xml(
                tw.sitting(tw.rede("R1"), tw.rede("R2", "Zwei", tw.REFUSED)), reviewed=[])))
        for stored, withheld, mark in ((147, 3, (0, 2.0)), (146, 3, (1, 2.01)), (1469, 30, (1, 2.0))):
            with self.subTest(stored=stored):
                self.change_store("UPDATE speeches SET text = ? WHERE protocol_id = '18/7'", "wort " * stored)
                self.change_store("UPDATE withheld_units SET word_count = ?", withheld)
                self.assertEqual({(row["duenn"], row["zurueckgehalten_prozent"]) for row in self.recipe(R14) if row["wahlperiode"] == 18}, {mark})

    # Value: protects=the hits of a sitting without a date and of a Rede without a group; fails_when=a join compares with = and NULL
    #   matches nothing, so r14 shows 0 hits and r16 no row; why_new=the landing review broke both joins and no test failed; seam=export
    def test_hits_without_a_date_or_a_group_are_counted(self) -> None:
        self.change_store("UPDATE mps SET party_id = NULL WHERE id = ?", self.ids["other_mp"])
        self.add("21/2", None, ("1", "SPD", "Klima Klima"), ("1", None, "Klima"))
        self.assertEqual([(row["fraktion"], row["treffer"]) for row in self.recipe(R14) if row["wahlperiode"] == 21 and row["thema"] == "Klima"],
                         [("SPD", 2), (None, 1)])
        self.assertEqual([(row["fraktion"], row["wort"], row["treffer"]) for row in self.recipe(R16) if row["wahlperiode"] == 21],
                         [(None, "klima", 1), ("SPD", "klima", 2)])

    # Value: protects=the order r14's method states; fails_when=a key of ORDER BY is lost or turned; why_new=the landing review
    #   turned it and no test failed; seam=export
    def test_r14_stands_in_the_order_its_method_states(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "ein Wort"), ("1", "AfD", "ein Wort"), ("1", "FDP", "drei Worte mehr"))
        self.add("20/111", "2023-05-10", ("1", "SPD", "ein Wort"))
        self.add("21/1", "2025-03-25", ("1", "SPD", "ein Wort"))
        rows = [row for row in self.recipe(R14) if row["quartal"] in ("2023-Q1", "2023-Q2", "2025-Q1")]
        themes = ["Digitalisierung", "Kernenergie", "Klima", "Migration und Asyl", "Rente", "Wohnen und Mieten"]
        self.assertEqual([(row["quartal"], row["thema"], row["fraktion"]) for row in rows],
                         [(quarter, theme, group) for quarter, groups in (("2025-Q1", ["SPD"]), ("2023-Q2", ["SPD"]), ("2023-Q1", ["FDP", "AfD", "SPD"]))
                          for theme in themes for group in groups])

    # Value: protects=of two debates with as many hits the earlier stands first, and two sittings of one day stand by number, not by
    #   its text; fails_when=the tie hangs on the store's order; why_new=the landing review broke it and no test failed; seam=export
    def test_r15_breaks_a_tie_between_sittings_by_day_and_number(self) -> None:
        for number, day in (("20/111", "2023-02-02"), ("20/110", "2023-02-01"), ("20/99", "2023-02-01")):
            self.add(number, day, ("1", "SPD", "Klima"))
        self.assertEqual([(row["rang"], row["sitzung"]) for row in self.recipe(R15)], [(1, "20/99"), (2, "20/110"), (3, "20/111")])

    # Value: protects=a broken list stops the export with its path, and nothing is published; fails_when=the export ships tables without
    #   the topic, or the error names no file; why_new=terms.parse is tested alone, not through the export; seam=export
    def test_a_broken_list_stops_the_export_and_names_the_file(self) -> None:
        broken = dataclasses.replace(data_export._read_codebook_inputs(), terms='{"version": "1", "topics": []}')
        with mock.patch.object(data_export, "_read_codebook_inputs", return_value=broken), \
                self.assertRaisesRegex(RuntimeError, r"scripts/term_lists\.json: .*there is no topic"):
            self.export()
        self.assertFalse((self.tmp / "exports" / "datenstand.json").exists())

    # Value: protects=the debates behind a point are the group's own, a resumed TOP is one debate, and three are listed;
    #   fails_when=another group's debates fill the places, sections of one TOP stand apart, or a tie hangs on the store's
    #   order; why_new=recipe r15 (second reader, 2026-12-31); seam=export
    def test_r15_lists_the_groups_own_debates(self) -> None:
        tops = (("T1", "Eins"), ("T2", "Zwei"), ("T1", "Eins (Fortsetzung der Aussprache)"), ("T3", "Drei"), ("T4", "Vier"), ("T5", "Fünf"))
        self.add("20/110", "2023-02-01",
                 ("1", "SPD", "Klima"), ("3", "SPD", "Klima Klima"), ("2", "SPD", "Klima Klimakrise"), ("4", "SPD", "Klima"), ("5", "SPD", "Klima"),
                 ("6", "AfD", "Klima " * 9), ("2", "AfD", "Rente"), tops=tops)
        rows = [row for row in self.recipe(R15) if row["quartal"] == "2023-Q1"]
        spd = [(row["rang"], row["agenda_item_id"], row["treffer"], row["anteil_an_treffern_prozent"], row["tops_mit_treffern"]) for row in rows
               if (row["thema"], row["fraktion"]) == ("Klima", "SPD")]
        self.assertEqual(spd, [(1, "p-20-110-1", 3, 42.9, 4), (2, "p-20-110-2", 2, 28.6, 4), (3, "p-20-110-4", 1, 14.3, 4)])
        self.assertEqual([(row["thema"], row["agenda_item_id"], row["treffer"]) for row in rows if row["fraktion"] == "AfD"],
                         [("Klima", "p-20-110-6", 9), ("Rente", "p-20-110-2", 1)])

    # Value: protects=the link of an interrupted debate lands on a part with a hit of the group; fails_when=r15 names the first
    #   part, where the group may have said nothing; why_new=the review found it in r12, which shares the rule; seam=export
    def test_r15_names_the_first_part_with_a_hit(self) -> None:
        tops = (("T1", "Eins"), ("T2", "Zwei"), ("T1", "Eins (Fortsetzung der Aussprache)"))
        protocol = self.add("20/110", "2023-02-01", ("1", "SPD", "Danke"), ("1", "AfD", "Klima"), ("3", "SPD", "Klima"), ("3", "AfD", "Klima"), tops=tops)
        self.assertEqual([(row["fraktion"], row["position"], row["ueberschrift"], row["treffer"], row["agenda_item_id"]) for row in self.recipe(R15)],
                         [("AfD", 1, "Eins", 2, f"{protocol}-1"), ("SPD", 3, "Eins", 1, f"{protocol}-3")])

    # Value: protects=the subject of a heading, which stands behind the names of whoever tabled the Antrag; fails_when=the
    #   heading is cut to save room; why_new=a cut at 120 characters lost two subjects of three; seam=export
    def test_r15_keeps_the_whole_heading(self) -> None:
        heading = "Beratung des Antrags der Abgeordneten " + ", ".join(["Dr. Erika Mustermann"] * 6) + " und der Fraktion der SPD Klimaschutz in den Städten"
        self.add("20/110", "2023-02-01", ("1", "SPD", "Klimaschutz"), tops=(("T1", heading),))
        self.assertEqual([row["ueberschrift"] for row in self.recipe(R15)], [heading])

    # Value: protects=which words carry a group's value, over its Reden of a Wahlperiode, with the ten most frequent; fails_when=words of
    #   other groups or topics enter, or a tie hangs on the store's order; why_new=recipe r16, the split the neutrality review
    #   promises; seam=export
    def test_r16_names_the_words_that_carry_a_groups_value(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "Klimawandel Klimakrise Klimawandel und die Rente"), ("1", "AfD", "Klimahysterie"))
        self.add("21/1", "2025-03-25", ("1", "SPD", "Klimakrise Klima Klimaschutz"))
        rows = [(row["wahlperiode"], row["thema"], row["fraktion"], row["rang"], row["wort"], row["treffer"], row["anteil_an_treffern_prozent"], row["wortformen"]) for row in self.recipe(R16)]
        self.assertEqual(rows, [
            (21, "Klima", "SPD", 1, "klima", 1, 33.3, 3), (21, "Klima", "SPD", 2, "klimakrise", 1, 33.3, 3), (21, "Klima", "SPD", 3, "klimaschutz", 1, 33.3, 3),
            (20, "Klima", "AfD", 1, "klimahysterie", 1, 100.0, 1),
            (20, "Klima", "SPD", 1, "klimawandel", 2, 66.7, 2), (20, "Klima", "SPD", 2, "klimakrise", 1, 33.3, 2),
            (20, "Rente", "SPD", 1, "rente", 1, 100.0, 1)])
        words = " ".join(f"Klima{ending}" for ending in "abcdefghijkl")
        self.add("20/111", "2023-02-02", ("1", "FDP", words))
        fdp = [row for row in self.recipe(R16) if row["fraktion"] == "FDP"]
        self.assertEqual([(row["rang"], row["wort"]) for row in fdp], [(n, f"klima{ending}") for n, ending in enumerate("abcdefghij", 1)])
        # One hit each in the twelve words of its only Rede.
        self.assertEqual({(row["je_10000_woerter"], row["wortformen"]) for row in fdp}, {(833.33, 12)})

    # Value: protects=an export whose store says none of the words is valid; fails_when=a pattern without a hit stops a
    #   fixture store or the demo; why_new=second reader, 2026-12-31; seam=export
    def test_a_store_without_any_of_the_words_exports(self) -> None:
        self.assertEqual({row["treffer"] for row in self.recipe(R14)}, {0})
        self.assertEqual(self.recipe(R15), [])

    # Value: protects=an edited list makes a new export without git, and the counts come from the bytes that were hashed;
    #   fails_when=an old generation is reused after an edit; why_new=second reader, 2026-12-31; seam=export
    def test_an_edited_list_makes_a_new_export(self) -> None:
        self.add("20/110", "2023-02-01", ("1", "SPD", "Sondervermögen"))
        before = self.export()
        read = data_export._read_codebook_inputs()
        payload = json.loads(read.terms)
        payload["topics"] = [{"id": "haushalt", "label": "Haushalt", "include": ["sondervermögen*"], "except": []}]
        path = data_manifest.CODEBOOK_INPUT_FILES["terms"]
        edited = dataclasses.replace(read, terms=json.dumps(payload), sha256={**read.sha256, path: "0" * 64})
        with mock.patch.object(data_export, "_read_codebook_inputs", return_value=edited):
            after = self.export()
        self.assertNotEqual(before["generation"], after["generation"])
        rows = next(r for r in after["recipes"] if r["id"] == R14)["rows"]
        self.assertEqual({row["thema"] for row in rows}, {"Haushalt"})
        self.assertEqual([row["treffer"] for row in rows if row["quartal"] == "2023-Q1"], [1])


if __name__ == "__main__":
    unittest.main()
