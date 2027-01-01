"""What the sittings' own DIP answers leave empty (a Drucksache only the protocol XML
names, a Vorgang no position names) is filled from the DIP lists and the Vorgang
cache on disk, once every report is persisted. A filled cell never changes."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import build_site as build
from _support import FIXTURES


def listed(number: str, titel: str, typ: str = "Antrag", datum: str = "2024-05-02", herausgeber: str = "BT", **more: object) -> dict:
    """A Drucksache as one Vorgangsposition of the staged DIP list names it."""
    return {"id": f"{number}-{titel}", "datum": datum, "compact": {
        "dokumentnummer": number, "herausgeber": herausgeber, "drucksachetyp": typ, "datum": datum, "titel": titel, **more}}


def pdf(number: str) -> str:
    wahlperiode, _, rest = number.partition("/")
    return f"https://dserver.bundestag.de/btd/{wahlperiode}/{int(rest) // 100:03}/{wahlperiode}{int(rest):05}.pdf"


class MissingMetadataTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)
        self.report = json.loads((FIXTURES / "report.json").read_text())
        self.report["validation_summary"] = {"speech_kinds_version": build.pulse_store.speech_kinds.VERSION, "protocol_cut": None,
                                             "cut_rule_version": build.pulse_store.protocol_cut.CUT_RULE_VERSION}
        self.report["agenda_items"][0]["xml_drucksachen"] = [
            {"dokumentnummer": number, "url": None} for number in ("20/7", "20/8", "20/9", "20/456")
        ]

    def stage(self, wahlperiode: int, *positions: dict) -> None:
        folder = self.output / "data" / "dip-bulk" / f"wp{wahlperiode}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"drucksachen-2024-05-0{len(list(folder.iterdir())) + 1}_x.json").write_text(json.dumps({"positions": list(positions)}))

    def rebuilt(self, vorgang_cache: dict | None = None) -> tuple[sqlite3.Connection, str]:
        path = self.output / "data" / "open-parlament.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            build.rebuild_database_from_entries(path, [{"report": self.report}], vorgang_cache=vorgang_cache,
                                                dip_bulk_dir=self.output / "data" / "dip-bulk")
        conn = sqlite3.connect(path)
        self.addCleanup(conn.close)
        return conn, stderr.getvalue()

    def documents(self, conn: sqlite3.Connection) -> dict[str, tuple]:
        return {row[0]: row[1:] for row in conn.execute("SELECT document_number, document_type, date, title FROM documents")}

    # Value: protects=a Drucksache only the XML names gets type, date and title from the staged DIP lists, a title DIP words in several ways stays empty while its one type and date are filled, and what a sitting's own answer filled stays; fails_when=the first candidate title is taken (a Drucksache of 48 Fragen would carry the title of one), the lists overwrite a filled cell, or a Bundesrat number fills the Bundestag Drucksache of the same number; why_new=1,550 Drucksachen had no type although the lists on disk name 1,501; seam=rebuild_database_from_entries to SQL
    def test_a_drucksache_only_the_xml_names_is_filled_from_the_staged_lists(self) -> None:
        self.stage(20, listed("20/7", "Antrag A"), listed("20/8", "Frage 1", "Fragen"),
                   listed("20/456", "Ein anderer Titel", "Bericht", "2020-01-01"))
        self.stage(19, listed("20/7", "Antrag A"), listed("20/8", "Frage 2", "Fragen"),
                   listed("20/9", "Gesetzesbeschluss", "Beschluss", herausgeber="BR"))
        conn, stderr = self.rebuilt()
        documents = self.documents(conn)
        self.assertEqual(documents["20/7"], ("Antrag", "2024-05-02", "Antrag A"))
        self.assertEqual(documents["20/8"], ("Fragen", "2024-05-02", None))
        self.assertEqual(documents["20/9"], (None, None, None))
        self.assertEqual(documents["20/456"], ("Beschlussempfehlung", "2024-05-14", "Beschlussempfehlung zum Testgesetz"))
        self.assertNotIn("dip-bulk", stderr)

    def sources(self, conn: sqlite3.Connection) -> dict[str, tuple]:
        return {row[0]: (row[1], json.loads(row[2])) for row in conn.execute("SELECT document_number, url, origin_json FROM documents")}

    # Value: protects=a Drucksache a Protokoll names without a link has the link and the Urheber DIP's lists give it, one whose lists disagree or say nothing stays empty, and a link or Urheber the sitting's own answer gave stays; fails_when=the lists fill only a Drucksache no sitting names, as they did for 4,354 links and 5,549 Urheber; why_new=type, date and title were filled and the other two not; seam=rebuild_database_from_entries to SQL
    def test_link_and_urheber_are_filled_from_the_staged_lists(self) -> None:
        self.report["agenda_items"][0]["xml_drucksachen"][1]["url"] = pdf("20/8")
        own = self.sources(self.rebuilt()[0])["20/456"]
        self.stage(20, listed("20/7", "Antrag A", url=pdf("20/7"), urheber=["Fraktion der SPD", "Fraktion der FDP"]),
                   listed("20/8", "Antrag B", url="https://dserver.bundestag.de/other.pdf", urheber=["Bundesregierung"]),
                   listed("20/9", "Antrag C", url=pdf("20/9"), urheber=[]),
                   listed("20/456", "Antrag D", url="https://dserver.bundestag.de/other.pdf", urheber=["Bundesrat"]))
        self.stage(20, listed("20/9", "Antrag C", url="https://dserver.bundestag.de/other.pdf"))
        sources = self.sources(self.rebuilt()[0])
        self.assertEqual(sources["20/7"], (pdf("20/7"), ["Fraktion der SPD", "Fraktion der FDP"]))
        self.assertEqual(sources["20/8"], (pdf("20/8"), ["Bundesregierung"]))
        self.assertEqual(sources["20/9"], ("", []))
        self.assertTrue(own[0] and own[1], own)
        self.assertEqual(sources["20/456"], own)

    # Value: protects=a Drucksache whose lists name different Urheber keeps none, and an entry without Urheber does not count against one that names them; fails_when=the first or the last Urheber is taken, or an empty list counts as a value; why_new=the codebook promises [] for it, and only links that disagree were tested; seam=rebuild_database_from_entries to SQL
    def test_urheber_the_lists_disagree_on_stay_empty(self) -> None:
        self.stage(20, listed("20/7", "Antrag A", urheber=["Bundesregierung"]), listed("20/7", "Antrag A", urheber=["Bundesrat"]),
                   listed("20/8", "Antrag B", urheber=[]), listed("20/8", "Antrag B", urheber=["Bundesrat"]))
        sources = self.sources(self.rebuilt()[0])
        self.assertEqual((sources["20/7"][1], sources["20/8"][1]), ([], ["Bundesrat"]))

    # Value: protects=the warning about missing lists counts only what they would fill, not a paper DIP names no Urheber for; fails_when=every Beschluss of the Bundesrat raises it on each rebuild; why_new=an empty Urheber is a normal answer of DIP, an empty type is not; seam=rebuild_database_from_entries, its stderr
    def test_the_warning_does_not_count_a_drucksache_that_lacks_only_its_urheber(self) -> None:
        self.report["agenda_items"][0]["xml_drucksachen"] = []
        self.report["agenda_items"][0]["api"]["linked_drucksachen"].append(
            {"dokumentnummer": "20/24", "herausgeber": "BR", "drucksachetyp": "Beschluss", "datum": "2024-05-02", "titel": "Beschluss",
             "url": "https://dserver.bundestag.de/brd/2024/0020-24.pdf"})
        conn, stderr = self.rebuilt()
        self.assertEqual(self.sources(conn)["20/24"], ("https://dserver.bundestag.de/brd/2024/0020-24.pdf", []))
        lacking = [row[0] for row in conn.execute("SELECT document_number FROM documents WHERE document_type IS NULL OR date IS NULL OR title IS NULL OR url = ''")]
        self.assertEqual(lacking, ["20/123"])  # the paper of the fixture's roll call
        self.assertIn("warning: [documents] 1 Drucksachen lack a type, date, title or link", stderr)

    # Value: protects=a rebuild without the lists keeps link and Urheber as it keeps the type; fails_when=the carry-over reads three columns and the rebuild empties the other two in silence; why_new=the carry-over named its columns; seam=rebuild_database_from_entries, its stderr
    def test_a_rebuild_without_the_lists_keeps_link_and_urheber(self) -> None:
        self.stage(20, listed("20/7", "Antrag A", url=pdf("20/7"), urheber=["Bundesregierung"]))
        self.rebuilt()
        shutil.rmtree(self.output / "data" / "dip-bulk")
        conn, stderr = self.rebuilt()
        self.assertEqual(self.sources(conn)["20/7"], (pdf("20/7"), ["Bundesregierung"]))
        self.assertRegex(stderr, r"warning: .*\b1 Drucksachen keep .*previous store")

    # Value: protects=a Drucksache of a Vorgang on no Tagesordnungspunkt keeps its link, with number, type and Urheber, when the staged lists are gone, and the run says so; fails_when=proceeding_documents falls by the 11,000 rows the lists alone give without a word; why_new=the carry-over kept cells, no rows; seam=rebuild_database_from_entries to SQL, its stderr
    def test_a_rebuild_without_the_lists_keeps_the_papers_of_a_vorgang(self) -> None:
        self.report.setdefault("api_records", {})["vorgangspositionen"] = [{
            "id": "p900", "vorgang_id": "900", "vorgangstyp": "Antrag", "vorgangsposition": "Beratung", "titel": "Antrag A", "dokumentart": "Plenarprotokoll",
            "fundstelle": {"dokumentnummer": self.report["protocol"]["dokumentnummer"], "anfangsseite": 1, "endseite": 1}}]
        papers = "SELECT l.proceeding_id, d.document_number, d.document_type, d.origin_json FROM proceeding_documents l JOIN documents d ON d.id = l.document_id WHERE l.proceeding_id = '900' ORDER BY 2"
        self.stage(20, listed("20/77", "Antrag A", vorgang_id="900", urheber=["Fraktion der FDP"]))
        self.stage(20, listed("20/78", "Antrag A", vorgang_id="900", urheber=["Fraktion der FDP"]))
        filled = self.rebuilt()[0].execute(papers).fetchall()
        self.assertEqual([row[1] for row in filled], ["20/77", "20/78"])
        folder = self.output / "data" / "dip-bulk"
        shutil.rmtree(folder)
        for _rebuild in range(2):
            conn, stderr = self.rebuilt()
            self.assertEqual(conn.execute(papers).fetchall(), filled)
            self.assertRegex(stderr, r"warning: .*\b2 links .*previous store.*prefetch_dip_bulk\.py")
        # A list that names the Drucksache says which Vorgänge it belongs to.
        self.stage(20, listed("20/77", "Antrag A", vorgang_id="901", urheber=["Fraktion der FDP"]))
        conn, stderr = self.rebuilt()
        self.assertEqual([row[1] for row in conn.execute(papers)], ["20/78"])
        self.assertRegex(stderr, r"\b1 links ")

    # Value: protects=a store built where nobody ran the bulk prefetch still builds, and the run says why the types stay empty; fails_when=the missing folder raises, or the cells stay empty without a word; why_new=the folder is optional and gitignored; seam=rebuild_database_from_entries, its stderr
    def test_a_missing_folder_warns_and_leaves_the_cells_empty(self) -> None:
        conn, stderr = self.rebuilt()
        self.assertEqual(self.documents(conn)["20/7"], (None, None, None))
        self.assertRegex(stderr, r"warning: .*dip-bulk.*prefetch_dip_bulk\.py")

    # Value: protects=a rebuild where the staged lists are gone keeps the type, date and title the previous store holds, and says so, while a Drucksache no store knew stays empty; fails_when=the fresh store replaces the filled one with empty cells and the run still succeeds; why_new=every rebuild starts from an empty store; seam=rebuild_database_from_entries; no_claim=a list DIP changed
    def test_a_rebuild_without_the_lists_keeps_what_the_previous_store_knew(self) -> None:
        self.stage(20, listed("20/7", "Antrag A"), listed("20/8", "Frage 1", "Fragen"), listed("20/8", "Frage 2", "Fragen"))
        filled = self.documents(self.rebuilt()[0])
        shutil.rmtree(self.output / "data" / "dip-bulk")
        self.report["agenda_items"][0]["xml_drucksachen"].append({"dokumentnummer": "20/10", "url": None})
        for _rebuild in range(2):
            conn, stderr = self.rebuilt()
            self.assertEqual(self.documents(conn), {**filled, "20/10": (None, None, None)})
            self.assertRegex(stderr, r"warning: .*\b2 Drucksachen keep .*previous store.*prefetch_dip_bulk\.py")
        self.assertEqual(filled["20/7"], ("Antrag", "2024-05-02", "Antrag A"))

    # Value: protects=the previous store fills only what the staged lists do not name, so a prefetch DIP stopped half-way or an unreadable chunk empties no cell, while a value the lists no longer agree on goes; fails_when=the carry-over asks for the wp folder, which exists before its first chunk does, or every known value is carried over; why_new=the lists are staged one month at a time; seam=rebuild_database_from_entries
    def test_the_previous_store_fills_only_what_the_lists_do_not_name(self) -> None:
        self.report["agenda_items"][0]["xml_drucksachen"].append({"dokumentnummer": "20/10", "url": None})
        self.stage(20, listed("20/7", "Antrag A"))
        self.stage(20, listed("20/8", "Antrag B"))
        self.stage(20, listed("20/10", "Antrag C"))
        self.rebuilt()
        lost, unreadable = sorted((self.output / "data" / "dip-bulk" / "wp20").iterdir())[1:]
        lost.write_text(json.dumps({"positions": [listed("20/7", "Antrag A, neu gefasst")]}))
        unreadable.write_text("{")
        conn, stderr = self.rebuilt()
        documents = self.documents(conn)
        self.assertEqual(documents["20/7"], ("Antrag", "2024-05-02", None))
        self.assertEqual(documents["20/8"], ("Antrag", "2024-05-02", "Antrag B"))
        self.assertEqual(documents["20/10"], ("Antrag", "2024-05-02", "Antrag C"))
        self.assertRegex(stderr, r"\b2 Drucksachen keep .*previous store")

    # Value: protects=a value DIP corrected between two downloads of the newest month is filled as DIP has it now; fails_when=the open list of that month, which the prefetch leaves beside the dated one, still counts, so old and new value disagree and the cell stays empty; why_new=the newest month is staged twice; seam=rebuild_database_from_entries
    def test_a_finished_month_replaces_its_open_list(self) -> None:
        folder = self.output / "data" / "dip-bulk" / "wp20"
        folder.mkdir(parents=True)
        for name, *positions in (("2024-05-01_open", listed("20/7", "Alter Titel"), listed("20/8", "Antrag B")),
                                 ("2024-05-01_2024-05-31", listed("20/7", "Neuer Titel")),
                                 ("2024-06-01_open", listed("20/8", "Antrag B"))):
            (folder / f"drucksachen-{name}.json").write_text(json.dumps({"positions": positions}))
        documents = self.documents(self.rebuilt()[0])
        self.assertEqual((documents["20/7"][2], documents["20/8"][2]), ("Neuer Titel", "Antrag B"))

    # Value: protects=while a run DIP stopped leaves the open lists of two months side by side, a value DIP corrected in the newer one is filled, and what only the older month lists stays; fails_when=the older open list still counts for the days of the newer one, so old and new value disagree and the cell stays empty, or the whole older list is dropped; why_new=only the dated list of the same month replaced an open one; seam=rebuild_database_from_entries
    def test_an_older_open_list_ends_where_the_next_list_begins(self) -> None:
        folder = self.output / "data" / "dip-bulk" / "wp20"
        folder.mkdir(parents=True)
        for name, *positions in (("2024-05-01_open", listed("20/7", "Alter Titel", datum="2024-06-03"), listed("20/8", "Antrag B")),
                                 ("2024-06-01_open", listed("20/7", "Neuer Titel", datum="2024-06-03"))):
            (folder / f"drucksachen-{name}.json").write_text(json.dumps({"positions": positions}))
        documents = self.documents(self.rebuilt()[0])
        self.assertEqual((documents["20/7"][2], documents["20/8"][2]), ("Neuer Titel", "Antrag B"))

    # Value: protects=an open list ends at the first day of the very next list, whatever follows that one, and the list of the first month, whose name starts with no day, ends there too; fails_when=the start of the last list counts instead, the next list's first day still counts, or the name "open_open" sorts after every date, so old and new value disagree and the cell stays empty; why_new=the test above has two lists and a day in the middle of the month; seam=rebuild_database_from_entries
    def test_an_open_list_ends_at_the_start_of_the_very_next_one(self) -> None:
        folder = self.output / "data" / "dip-bulk" / "wp20"
        for older, day, *newer in (("2024-05-01_open", "2024-06-03", "2024-06-01_2024-06-30", "2024-07-01_open"),
                                   ("2024-05-01_open", "2024-06-01", "2024-06-01_open"),
                                   ("open_open", "2024-06-03", "2024-06-01_open")):
            with self.subTest(older=older, day=day, newer=newer):
                shutil.rmtree(self.output / "data", ignore_errors=True)  # no previous store to keep a value from
                folder.mkdir(parents=True)
                lists = {older: [listed("20/7", "Alter Titel", datum=day), listed("20/8", "Antrag B")],
                         **{name: [] for name in newer}, newer[0]: [listed("20/7", "Neuer Titel", datum=day)]}
                for name, positions in lists.items():
                    (folder / f"drucksachen-{name}.json").write_text(json.dumps({"positions": positions}))
                documents = self.documents(self.rebuilt()[0])
                self.assertEqual((documents["20/7"][2], documents["20/8"][2]), ("Neuer Titel", "Antrag B"))

    # Value: protects=a build says how many Drucksachen of which Wahlperiode still have no type and which of those Wahlperioden have no staged list; fails_when=a folder that is missing for one Wahlperiode, or staged half-way, leaves cells empty that no store ever filled without a word, a folder without a list counts as staged, or a Bundesrat Drucksache counts; why_new=only the missing dip-bulk folder as a whole was reported; seam=rebuild_database_from_entries, its stderr
    def test_the_drucksachen_left_without_a_type_are_counted_per_wahlperiode(self) -> None:
        self.report["agenda_items"][0]["xml_drucksachen"] += [{"dokumentnummer": number, "url": None} for number in ("17/5", "9/4", "9/5")]
        self.report["agenda_items"][0]["api"]["linked_drucksachen"].append({"dokumentnummer": "9/6", "herausgeber": "BR"})
        self.stage(20, listed("20/7", "Antrag A"))
        (self.output / "data" / "dip-bulk" / "wp17").mkdir()
        conn, stderr = self.rebuilt()
        self.assertEqual(conn.execute("SELECT document_type FROM documents WHERE herausgeber = 'BR'").fetchall(), [(None,)])
        self.assertRegex(stderr, r"\[documents\] without a type after the fill: WP 9: 2, WP 17: 1, WP 20: 3\. No staged list for WP 9, 17\.")

    # Value: protects=a Vorgang only a roll call or a linked Drucksache names gets its Vorgangstyp and title from the Vorgang cache, and a Vorgang a Tagesordnungspunkt lists keeps its own; fails_when=the type stays NULL (423 Vorgänge, 251 of them Entschließungsanträge), or the cache overwrites what the position said; why_new=the vote path left the type empty, the linked Drucksache (363 Vorgänge) the title too; seam=rebuild_database_from_entries to SQL
    def test_a_vorgang_without_a_type_gets_it_from_the_cache(self) -> None:
        cache = {"version": 1, "dokumentnummern": {"20/123": ["vote-only", "vorgang-1"]}, "vorgaenge": {
            "vote-only": {"sachgebiet": [], "titel": "Entschließung", "vorgangstyp": "Entschließungsantrag BT", "abstract": None},
            "vorgang-1": {"sachgebiet": [], "titel": "Cache-Titel", "vorgangstyp": "Antrag", "abstract": None},
        }}
        self.report["agenda_items"][0]["api"]["linked_drucksachen"].append({"dokumentnummer": "20/457", "vorgang_id": "linked-only"})
        cache["vorgaenge"]["linked-only"] = {"sachgebiet": [], "titel": "Mitberatener Antrag", "vorgangstyp": "Antrag", "abstract": None}
        conn, _stderr = self.rebuilt(cache)
        self.assertEqual(conn.execute("SELECT id, title, proceeding_type FROM proceedings ORDER BY id").fetchall(),
                         [("linked-only", "Mitberatener Antrag", "Antrag"), ("vorgang-1", "Testgesetz", "Gesetzgebung"), ("vote-only", "Entschließung", "Entschließungsantrag BT")])


if __name__ == "__main__":
    unittest.main()
