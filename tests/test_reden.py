"""One count of Reden (scripts/reden.py): a report and the store it becomes give
the same Reden, for the same side, under the same ids."""
from __future__ import annotations

import contextlib
import sqlite3
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from typing import Any

import _site_store_fixture as store_fixture
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import data_manifest
import derive
import facts
import build_site
import reden
import render_html
import weekly
from _page import Page

MINISTERIN = {"display_name": "Mia Minister", "fraktion": "SPD", "role": "Bundesministerin der Justiz", "xml_redner_id": "11000003"}


def rede(sequence: int, speaker: dict[str, Any], chars: int, rede_id: str | None = None) -> dict[str, Any]:
    text = "x" * chars
    return {"rede_id": rede_id, "sequence": sequence, "speaker": speaker, "text": text, "paragraphs": [text],
            "paragraph_count": 1, "char_count": chars}


def member(name: str, fraktion: str | None, redner_id: str) -> dict[str, Any]:
    return {"display_name": name, "fraktion": fraktion, "xml_redner_id": redner_id}


def report() -> dict[str, Any]:
    """Two items: a minister and two MdBs, the second Rede withheld (its sequence is
    missing) and one without an id; then a Kurzintervention beside one Rede."""
    items = [
        {"index": 1, "top_id": "Tagesordnungspunkt 1", "heading": "Rente", "xml_speech_count": 3, "xml_speakers": [
            rede(1, MINISTERIN, 30, "ID210200100"),
            rede(3, member("Ada Eins", "SPD", "11000001"), 20),
            rede(4, member("Bo Zwei", "AfD", "11000002"), 10, "ID210200300")]},
        {"index": 2, "top_id": "Tagesordnungspunkt 2", "heading": "Wald", "xml_speech_count": 1,
         "xml_speakers": [rede(1, member("Bo Zwei", "AfD", "11000002"), 5, "ID210200400")],
         "xml_contributions": [{"kind": "kurzintervention", "sequence": 2, "rede_id": "ID210200500", "char_count": 7, "text": "Einwurf",
                                "speaker": member("Ada Eins", "SPD", "11000001")}]},
    ]
    return {"protocol": {"id": "77", "dokumentnummer": "21/2", "datum": "2025-05-14", "titel": "Protokoll der 2. Sitzung"},
            "validation_summary": {"xml_speech_count": 4}, "agenda_items": items}


class RedenTests(unittest.TestCase):
    def stored(self, source: dict[str, Any]) -> tuple[list[reden.Rede], list[reden.Beitrag]]:
        with tempfile.TemporaryDirectory() as tmp:
            path = store_fixture.build_site_store(Path(tmp) / "site", store_fixture.persistable([{"report": source}]))
            with contextlib.closing(facts.open_readonly(path)) as conn:
                return reden.stored(conn), reden.beitraege(conn)

    # Value: protects=a figure read from a report and the same figure read from the store agree, per item; fails_when=one side counts
    #   a Beitrag, credits a minister to the Fraktion, or gives a Rede another id than the row it became; seam=reden
    def test_a_report_and_its_store_hold_the_same_reden(self) -> None:
        source = report()
        rows, _ = self.stored(source)
        expected = {1: (3, 60, {"Bundesregierung": 1, "SPD": 1, "AfD": 1}), 2: (1, 5, {"AfD": 1})}
        for item in source["agenda_items"]:
            with self.subTest(item=item["index"]):
                parsed = reden.in_report(item, source["protocol"])
                kept = [row for row in rows if row.item_index == item["index"]]
                self.assertEqual([row.id for row in kept], [entry.id for entry in parsed])
                self.assertEqual([row.rede_id for row in kept], [entry.rede_id for entry in parsed])
                self.assertEqual(reden.tally(kept), reden.tally(parsed))
                count, chars, groups = expected[item["index"]]
                self.assertEqual(reden.tally(kept), reden.Tally(count, chars, Counter(groups)))

    # Value: protects=the stored rows come in the order of the sitting, so a legend of equal counts keeps its order; fails_when=rows
    #   follow the ids or the table; seam=reden.stored
    def test_stored_reden_stand_in_the_order_of_the_sitting(self) -> None:
        rows, _ = self.stored(report())
        self.assertEqual([(row.item_index, row.sequence, row.name) for row in rows],
                         [(1, 1, "Mia Minister"), (1, 3, "Ada Eins"), (1, 4, "Bo Zwei"), (2, 1, "Bo Zwei")])

    # Value: protects=a Kurzintervention stays beside the Reden and never among them; fails_when=beitraege misses it or stored holds it
    def test_a_beitrag_is_kept_apart_with_its_kind(self) -> None:
        rows, others = self.stored(report())
        self.assertEqual([(other.item_index, other.kind, other.rede_id) for other in others], [(2, "kurzintervention", "ID210200500")])
        self.assertNotIn("ID210200500", [row.rede_id for row in rows])

    # Value: protects=a stored Rede names its speaker as the Dossier prints them, with their office; fails_when=the store gives the
    #   name of the person's record ("Ulrich Grötsch" for a Rede printed under "Uli Grötsch"; the two differ on 1,305 Reden), keeps the doubled name of
    #   a merged record, or drops the office; why_new=the name and the office were only in the cached reports; seam=reden.stored
    def test_a_stored_rede_keeps_the_printed_name_and_the_office(self) -> None:
        source = report()
        first, second = source["agenda_items"]
        first["xml_speakers"][1]["speaker"]["display_name"] = "Dr. AdaAda EinsEins"
        second["xml_speakers"].append(rede(3, member("Ada Eins", "SPD", "11000001"), 5, "ID210200600"))
        first["xml_speakers"][2]["speaker"].update(role=None, role_short="Beauftragter  der Bundesregierung für Wald")
        rows, _ = self.stored(source)
        self.assertEqual([(row.speaker_name, row.speaker_role) for row in rows], [
            ("Mia Minister", "Bundesministerin der Justiz"), ("Dr. Ada Eins", None),
            ("Bo Zwei", "Beauftragter der Bundesregierung für Wald"), ("Bo Zwei", None), ("Ada Eins", None)])

    # Value: protects=a Beitrag keeps the office it was given in, which the card of an Ansprache prints (ADR 0004), and the name of an
    #   asker without a person; fails_when=the role of a contribution is not stored; why_new=see above; seam=reden.beitraege
    def test_a_stored_beitrag_keeps_the_printed_name_and_the_office(self) -> None:
        source = report()
        source["agenda_items"][1]["xml_contributions"] += [
            {"kind": "ansprache", "sequence": 3, "rede_id": "ID210200700", "char_count": 7, "text": "Hallo",
             "speaker": {"display_name": "Gast Redner", "role": "Präsident der Republik", "xml_redner_id": "11000009"}},
            {"kind": "fragestunde_frage", "sequence": 4, "rede_id": "ID210200800", "char_count": 7, "text": "Warum?",
             "speaker": {"display_name": "Nur Name"}}]
        _, others = self.stored(source)
        self.assertEqual([(other.speaker_name, other.speaker_role) for other in others],
                         [("Ada Eins", None), ("Gast Redner", "Präsident der Republik"), ("Nur Name", None)])

    # Value: protects=a Beitrag outside every Tagesordnungspunkt is counted; fails_when=beitraege joins the items strictly, which
    #   would lose 1,202 of the 46,743 Beiträge of the store of 2026-12-30; seam=reden.beitraege
    def test_a_beitrag_outside_every_tagesordnungspunkt_is_kept(self) -> None:
        source = report()
        source["xml_contributions"] = [{"kind": "ansprache", "sequence": 1, "rede_id": "ID210200900", "char_count": 3, "text": "Tag",
                                        "speaker": member("Ada Eins", "SPD", "11000001")}]
        _, others = self.stored(source)
        self.assertEqual([(other.item_index, other.kind) for other in others], [(None, "ansprache"), (2, "kurzintervention")])

    # Value: protects=a Rede of someone without a Fraktion, a Sprechrolle or a party on record counts under "Unbekannt" in the store as
    #   on a page; fails_when=stored hands out no side at all; seam=reden.stored
    def test_a_rede_without_any_side_counts_as_unknown(self) -> None:
        source = report()
        source["agenda_items"][1]["xml_speakers"] = [rede(1, member("Cem Ohne", None, "11000004"), 5, "ID210200400")]
        rows, _ = self.stored(source)
        self.assertEqual([row.group for row in rows if row.item_index == 2], ["Unbekannt"])
        self.assertEqual([entry.group for entry in reden.in_report(source["agenda_items"][1], source["protocol"])], ["Unbekannt"])

    # Value: protects=the Beiträge of a Personenseite stand newest sitting first and within a sitting as spoken, and are counted per
    #   kind; fails_when=member_rows passes on another order of the rows of reden.beitraege; seam=member_rows.collect_abgeordnete
    def test_beitraege_of_a_person_stand_newest_first(self) -> None:
        def sitting(number: str, day: str) -> dict[str, Any]:
            ada = member("Ada Eins", "SPD", "11000001")
            return {"report": {"protocol": {"id": number, "dokumentnummer": f"21/{number}", "datum": day, "titel": f"Sitzung {number}"},
                               "agenda_items": [{"index": 1, "top_id": "Tagesordnungspunkt 1", "heading": "Rente", "xml_speech_count": 1,
                                                 "xml_speakers": [rede(1, ada, 9)],
                                                 "xml_contributions": [
                                                     {"kind": kind, "sequence": sequence, "rede_id": f"ID21{number}00{sequence}", "char_count": 7,
                                                      "text": "Einwurf", "speaker": ada}
                                                     for sequence, kind in ((2, "kurzintervention"), (3, "erwiderung"))]}]}}
        entries = [sitting("2", "2025-05-14"), sitting("9", "2025-06-25")]
        with tempfile.TemporaryDirectory() as tmp:
            people, _ = store_fixture.store_people(store_fixture.build_site_store(Path(tmp) / "site", store_fixture.persistable(entries)))
        ada = next(person for person in people if person["name"] == "Ada Eins")
        self.assertEqual([(link["document_number"], link["kind"]) for link in ada["contribution_links"]],
                         [("21/9", "kurzintervention"), ("21/9", "erwiderung"), ("21/2", "kurzintervention"), ("21/2", "erwiderung")])
        self.assertEqual(ada["contribution_counts"], {"kurzintervention": 2, "erwiderung": 2})

    # Value: protects=a person who spoke once for each of two sides is named with the newest first on the Personenseite; fails_when=the
    #   Reden reach the count in another order than newest sitting first; seam=member_rows.collect_abgeordnete
    def test_equal_sprechrollen_stand_newest_first(self) -> None:
        def sitting(number: str, day: str, sequence: int, role: str) -> dict[str, Any]:
            speaker = {"display_name": "Mia Minister", "fraktion": None, "role": role, "xml_redner_id": "11000003"}
            return {"report": {"protocol": {"id": number, "dokumentnummer": f"21/{number}", "datum": day, "titel": f"Sitzung {number}"},
                               "agenda_items": [{"index": 1, "top_id": "Tagesordnungspunkt 1", "heading": "Rente", "xml_speech_count": 1,
                                                 "xml_speakers": [rede(sequence, speaker, 9)]}]}}
        entries = [sitting("2", "2025-05-14", 1, "Ministerpräsidentin (Bayern)"), sitting("9", "2025-06-25", 5, "Bundesministerin der Justiz")]
        with tempfile.TemporaryDirectory() as tmp:
            people, _ = store_fixture.store_people(store_fixture.build_site_store(Path(tmp) / "site", store_fixture.persistable(entries)))
        self.assertEqual([person["sprechrollen"] for person in people if person["name"] == "Mia Minister"], [["Bundesregierung", "Bundesrat"]])

    # Value: protects=every page counts the Reden listed, as the store does; fails_when=a cached count that disagrees with the list
    #   reaches the Dossier header, a Tagesordnungspunkt or the week of Puls, where the export would hold another number
    def test_a_cached_count_that_disagrees_is_not_shown(self) -> None:
        source = report()
        source["agenda_items"][0]["xml_speech_count"] = 40
        source["validation_summary"]["xml_speech_count"] = 57
        self.assertEqual(render_html.item_stats(source["agenda_items"][0], source["protocol"])["speech_count"], 3)
        week = weekly.iso_week_key(source["protocol"]["datum"])
        self.assertEqual(render_html.week_stats(week, [{"report": source}])["speech_count"], 4)
        [figures] = Page(store_fixture.dossier(source)).select("dl.figures")
        self.assertEqual(dict(zip((term.text() for term in figures.select("dt")), (count.text() for count in figures.select("dd"))))["Reden"], "4")

    # Value: protects=the Dossier links a Redner-ID two persons share to the one who spoke, as the store does; fails_when=a Rede hands
    #   out the speaker as printed; seam=reden.ReportRede.speaker
    def test_the_dossier_links_a_shared_redner_id_to_the_one_who_spoke(self) -> None:
        source = report()
        source["agenda_items"][1]["xml_speakers"] = [rede(1, member("Olaf in der Beek", "FDP", "10000"), 5, "ID210200400")]
        [entry] = store_fixture.persistable([{"report": source}])
        with tempfile.TemporaryDirectory() as tmp:
            path = store_fixture.build_site_store(Path(tmp) / "site", [entry])
            _, mp_lookup = store_fixture.store_people(path)
            [stored] = build_site.StoredDossiers(path).values()
        hrefs = [link.attrs.get("href") or "" for link in Page(build_site.dossier_page.page(stored, mp_lookup=mp_lookup)).select("a")]
        self.assertTrue(any(href.endswith(f'/{mp_lookup["xml:11004667"]}.html') for href in hrefs), hrefs)
        self.assertEqual(source["agenda_items"][1]["xml_speakers"][0]["speaker"]["xml_redner_id"], "10000")

    # Value: protects=DATA.md counts Reden and Beiträge under the Wahlperiode of their sitting; fails_when=a coverage source joins the
    #   protocols by another column, which leaves every row under "unbekannt" with the total unchanged; seam=data_manifest.COVERAGE_SOURCES
    def test_the_coverage_counts_stand_under_their_sitting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = store_fixture.build_site_store(Path(tmp) / "site", store_fixture.persistable([{"report": report()}]))
            with contextlib.closing(facts.open_readonly(path)) as conn:
                for table, count in (("speeches", 4), ("contributions", 1)):
                    with self.subTest(table=table):
                        rows = conn.execute(f"SELECT p.document_number, COUNT(*) FROM {data_manifest.COVERAGE_SOURCES[table]} GROUP BY 1")
                        self.assertEqual([tuple(row) for row in rows], [("21/2", count)])

    # Value: protects=SQL and pages name the sides alike; fails_when=a Sprechrolle is added to derive.SPRECHROLLE_LABELS and the
    #   published recipes still count its Reden for a Fraktion; seam=reden.GROUP_SQL
    def test_the_sql_and_the_pages_name_every_side_alike(self) -> None:
        with contextlib.closing(sqlite3.connect(":memory:")) as conn:
            for side, label in derive.SPRECHROLLE_LABELS.items():
                row = conn.execute(f"SELECT {reden.GROUP_SQL} FROM (SELECT ? AS sprechrolle, 'SPD' AS fraktion) s, (SELECT 'SPD' AS name) pa", (side,))
                self.assertEqual(row.fetchone()[0], label)
                self.assertEqual(reden.group({"sprechrolle": side, "fraktion": "SPD"}), label)


if __name__ == "__main__":
    unittest.main()
