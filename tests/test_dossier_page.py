"""The Dossier of one full Sitzung (tests/_dossier_fixture.py), as a reader finds it: its words and where they stand."""
from __future__ import annotations

import contextlib
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _dossier_fixture as fixture
import _site_store_fixture as store_fixture
import build_site
import derive
import persist_store
import site_store
from _page import Page
from stable_ids import agenda_keys, contribution_occurrence_id


def dossier(sitting: dict[str, Any] | None = None, *, seats: dict[tuple[str, int], int] | None = None, profile: tuple[str, str] | None = None, **options: Any) -> Page:
    """The page as a build writes it. ``seats``: (Zusammenschluss, Wahlperiode) -> seats in the MdB-Stammdaten.
    ``profile``: the id of a Beitrag in the Protokoll and its speaker's page on abgeordnetenwatch.de."""
    with tempfile.TemporaryDirectory() as tmp:
        path = store_fixture.build_site_store(Path(tmp) / "site", store_fixture.persistable([{"report": sitting or fixture.sitting()}]))
        with contextlib.closing(persist_store.connect(path)) as conn, conn:
            for (name, wahlperiode), count in (seats or {}).items():
                conn.execute("INSERT OR IGNORE INTO parties VALUES (?, ?, '2025-01-01', '2025-01-01')", (f"test-{name}", name))
                conn.execute("INSERT INTO party_seats (party_id, wahlperiode, valid_from, seats) SELECT id, ?, '2025-03-25', ? FROM parties WHERE name = ?",
                             (wahlperiode, count, name))
            if profile:
                person, = conn.execute("SELECT id FROM mps LIMIT 1").fetchone()
                conn.execute("UPDATE mps SET profile_url = ? WHERE id = ?", (profile[1], person))
                conn.execute("UPDATE contributions SET mp_id = ? WHERE rede_id = ?", (person, profile[0]))
        [stored] = build_site.StoredDossiers(path).values()
    # Two elements side by side are two words here, however the page lays them out.
    return Page(str(build_site.dossier_page.page(stored, **options)).replace("><", "> <"))


class DossierWordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.page = dossier()
        cls.text = cls.page.text()

    # Value: protects=dates and places of the Protokoll stand as a reader writes and cites them; fails_when=an ISO date, "101A-110D" or a
    #   second "Seite" comes back; why_new=the page was the last to print the store's raw forms; seam=dossier.page
    def test_dates_and_pages_are_written_as_they_are_cited(self) -> None:
        self.assertIn("Sitzung vom 05.06.2025 · verteilt am 10.06.2025", self.text)
        self.assertIn("S. 101 A bis 110 D", self.text)
        self.assertIn("Bundesministerin für Wald · S. 107 C", self.text)
        self.assertNotIn("2025-06-05", self.text)
        self.assertNotRegex(self.text, r"\d[A-D]\b(?<!\d \w)")

    # Value: protects=an item on one page names that page once, and one without a page says so; fails_when=it reads "S. 101 A bis 101 A",
    #   "None" stands for a missing quadrant, or the place is left empty; why_new=only a range was tested; seam=dossier.page_range_text
    def test_the_place_of_an_item(self) -> None:
        a, d, whole = {"page": 101, "quadrant": "A"}, {"page": 110, "quadrant": "D"}, {"page": 112, "quadrant": None}
        for start, end, said in ((a, d, "S. 101 A bis 110 D"), (a, a, "S. 101 A"), (whole, whole, "S. 112"), (a, None, "keine Seitenangabe"), (None, None, "keine Seitenangabe")):
            with self.subTest(said):
                self.assertEqual(build_site.dossier_page.page_range_text({"page_range": {"start": start, "end": end}}), said)

    # Value: protects=the tile counts namentliche Abstimmungen and says so; fails_when=it reads "Abstimmungen", so a 0 says nothing was
    #   voted on; why_new=plan dossier-restyle, section 2 item 5; seam=dossier.page
    def test_the_tile_counts_namentliche_abstimmungen(self) -> None:
        self.assertIn("Namentliche Abstimmungen 1", self.text)

    # Value: protects=the share of an item is a sentence with both numbers, and a part of an interrupted item says what the whole has;
    #   fails_when=a number is swapped, the part claims the Reden of the whole, or "extrahiert" comes back; seam=dossier.page
    def test_the_shares_of_an_item_stand_in_words(self) -> None:
        first, resumed = (self.page.select(f'section[id="top-{index}"]')[0].text() for index in (1, 4))
        self.assertIn("3 von 6 Reden der Sitzung (50 %)", first)
        self.assertRegex(first, r"\d+ Zeichen, \d+ % des Redetextes der Sitzung")
        self.assertIn("2 von 6 Reden der Sitzung (33 %) · 2 in diesem Teil, 3 im ganzen Tagesordnungspunkt", resumed)
        self.assertNotIn("im ganzen Tagesordnungspunkt", first)
        said = [self.page.select(f'section[id="top-{index}"]')[0].select(".note")[0].text().rsplit(" · ", 1)[-1] for index in (1, 2, 3)]
        self.assertEqual(said, ["3 Reden", "1 Rede", "0 Reden"])
        self.assertNotIn("extrahiert", self.text)

    # Value: protects=a title an Antrag gave itself never stands in the ranking without the procedure it was on for; fails_when=the row
    #   prints the title alone or cuts it; why_new=Sitzungen got the rule in 2026-12, the Dossier did not; seam=dossier.page
    def test_the_ranking_names_subject_and_procedure(self) -> None:
        first, second = (row.text() for row in self.page.select(".ranking")[0].select("li")[:2])
        self.assertIn("Gesetz zur Anpassung des Waldes", first)
        self.assertTrue(first.startswith("Tagesordnungspunkt 1 "), first)
        self.assertIn("3 von 6 Reden (50 %)", first)
        self.assertIn("Moore trockenlegen Beratung des Antrags der Fraktion der AfD", second)
        self.assertIn("3 von 6 Reden (50 %)", second)
        self.assertIn("Nach Anzahl der Reden sortiert", self.text)
        for hover in self.page.data("title"):
            self.assertNotRegex(hover, "Türkis|Ocker")
        # The share is one of the Reden, also where the Redetext has another.
        sitting = fixture.sitting()
        sitting["agenda_items"][0]["xml_speakers"][0] = fixture.rede(1, 1, "Otto Wiese", "Ein langer Absatz. " * 200)
        self.assertIn("3 von 6 Reden (50 %)", dossier(sitting).select(".ranking")[0].select("li")[0].text())

    # Value: protects=a small share is never printed as none and a share short of all never as all; fails_when=it is only rounded;
    #   why_new=18/221 has items with 1 of 251 Reden; seam=dossier.share_percent
    def test_a_share_is_rounded_without_losing_a_rede(self) -> None:
        said = build_site.dossier_page.share_percent
        self.assertEqual([said(0, 251), said(1, 251), said(17, 118), said(250, 251), said(251, 251)], ["0 %", "unter 1 %", "14 %", "über 99 %", "100 %"])
        # A half goes up, as a reader rounds: 7 of 56 Reden (19/15) are 12,5 %. 12 of 200 stay 6 %.
        self.assertEqual([said(7, 56), said(27, 200), said(12, 200), said(0, 0)], ["13 %", "14 %", "6 %", "0 %"])

    # Value: protects=Fraktionen stand in one order in the whole page, by their seats in that Sitzung's Wahlperiode, then who has none;
    #   fails_when=each item or vote sorts by its own counts, or a later Wahlperiode's seats decide; why_new=DESIGN.md "always in the same order
    #   within a view, by size in that Wahlperiode"; seam=dossier.page
    def test_fraktionen_stand_in_one_order(self) -> None:
        seats = {("CDU/CSU", 21): 208, ("AfD", 21): 151, ("SPD", 21): 120, ("BÜNDNIS 90/DIE GRÜNEN", 21): 85, ("SPD", 22): 300, ("fraktionslos", 21): 400}
        sitting = fixture.sitting()
        # By name the AfD stands before the CDU/CSU, by its counts the SPD before both.
        sitting["agenda_items"][0]["votes"] = [fixture.vote(
            fractions=[{"name": name, "counts": {"yes": yes, "no": 0, "abstain": 0, "absent": 0}, "total": yes, "leading_vote": "yes"}
                       for name, yes in (("SPD", 3), ("AfD", 1), ("CDU/CSU", 1))], total={"yes": 5, "no": 0, "abstain": 0, "absent": 0},
            members=[{"name": f"Muster, {first}", "faction": name, "vote": "yes"}
                     for first, name in (("Anna", "SPD"), ("Bert", "SPD"), ("Cleo", "SPD"), ("Dora", "AfD"), ("Emil", "CDU/CSU"))])]
        page = dossier(sitting, seats=seats)
        first, resumed = (page.select(f'section[id="top-{index}"]')[0] for index in (1, 4))
        self.assertEqual([row.text() for row in first.select("div.who")], ["CDU/CSU 1 Rede", "SPD 1 Rede", "Bundesregierung 1 Rede"])
        self.assertEqual([row.text() for row in resumed.select("div.who")], ["BÜNDNIS 90/DIE GRÜNEN 1 Rede", "fraktionslos 1 Rede"])
        self.assertEqual([row.select(".frak")[0].text() for row in first.select("li.vote-group")], ["CDU/CSU", "AfD", "SPD"])
        self.assertEqual([head.text() for head in (one for group in first.select("section.member-group") for one in group.select("h5"))], ["CDU/CSU", "AfD", "SPD"])

    # Value: protects=the order of groups holds for every kind of group; fails_when=a side without seats stands among the Fraktionen, or a
    #   name the Stammdaten do not know is dropped; seam=derive.in_seat_order
    def test_groups_without_seats_come_last(self) -> None:
        self.assertEqual(
            derive.in_seat_order(["Unbekannt", "weitere Sprechrolle", "Neue Gruppe", "Bundesrat", "fraktionslos", "SPD", "Bundesregierung", "AfD"],
                                 ("AfD", "fraktionslos", "SPD")),
            ["AfD", "SPD", "Neue Gruppe", "fraktionslos", "Bundesregierung", "Bundesrat", "weitere Sprechrolle", "Unbekannt"])

    # Value: protects=the Mehrheitsvotum names the Stimme cast and, where a Ja rejected the Antrag, what it meant; fails_when=only the
    #   direction stands there, which is no Stimme, or the note stands at a direct vote; why_new=DESIGN.md's cast words; seam=dossier.page
    def test_a_majority_names_the_stimme_and_its_meaning(self) -> None:
        sitting = fixture.sitting()
        sitting["agenda_items"][0]["votes"] = [fixture.vote(inverted=True)]
        rows = [row.text() for row in dossier(sitting).select("li.vote-group")]
        self.assertTrue(any("Ja (hier: gegen den Antrag)" in row for row in rows), rows)
        self.assertTrue(any("Nein (hier: für den Antrag)" in row for row in rows), rows)
        direct = [row.text() for row in self.page.select("li.vote-group")]
        self.assertTrue(any(row.endswith("Nein") for row in direct), direct)
        self.assertFalse(any("hier:" in row for row in direct), direct)
        self.assertIn("Cron, Carla Enthaltung", self.text)


    # Value: protects=the slip with an item's wording claims no page: the stored range begins at the first Rede, the heading can stand
    #   pages before it (21/50 TOP 9: heading on S. 5883, first Rede on S. 5884); fails_when=it cites the range's start; seam=dossier.page
    def test_the_wording_of_an_item_cites_the_protokoll_without_a_page(self) -> None:
        [item] = self.page.select('section[id="top-1"]')
        [sheet] = [slip for slip in item.select("div.slip") if slip.select("div.top-parts")]
        self.assertEqual(sheet.select("p.origin")[0].text(), "Quelle: Plenarprotokoll 21/5")

    # Value: protects=what this site works out about a vote never reads as the Bundestag's record; fails_when=the Mehrheitsvotum, the
    #   Abweichler, "berechnet" or the meaning of a Ja moves onto a slip; why_new=plan section 7, no test noticed the move; seam=dossier.page
    def test_what_is_worked_out_about_a_vote_stands_outside_the_slips(self) -> None:
        sitting = fixture.sitting()
        sitting["agenda_items"][0]["votes"] = [fixture.vote(inverted=True, result_raw="accepted", result_source="derived")]
        [panel] = dossier(sitting).select("section.vote")
        sheets = " ".join(slip.text() for slip in panel.select("div.slip"))
        for said in ("Mehrheit:", "hier: gegen den Antrag", "Abgestimmt wurde über die Empfehlung", "berechnet"):
            with self.subTest(said=said):
                self.assertIn(said, panel.text())
                self.assertNotIn(said, sheets)
        self.assertIn("2 Ja", sheets)

    # Value: protects=the list of speakers says who spoke as what, and where; fails_when=the Fraktion stands in place of an office, or the
    #   page is lost; why_new=plan section 7, only the links were tested; seam=dossier.page
    def test_a_speaker_row_names_fraktion_or_office_and_page(self) -> None:
        rows = [row.text() for row in self.page.select('section[id="top-1"]')[0].select(".speakers")[0].select("li")]
        self.assertEqual(rows, ["Otto Wiese SPD S. 101 B", "Nina Tann CDU/CSU S. 104 A", "Gast Redner Ansprache S. 106",
                                "Eva Wald Bundesministerin für Wald S. 107 C"])


class DossierPlacesTests(unittest.TestCase):
    """What stands where: the Ansprachen among the Reden, an answer to a Rede inside it, the Zwischenfragen before."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.page = dossier()
        cls.item = cls.page.select('section[id="top-1"]')[0]

    def rede(self, number: int) -> Any:
        [card] = self.page.select(f'details[id="speech-1-ID{number}"]')
        return card

    def beitrag(self, rede_id: str) -> str:
        return contribution_occurrence_id("5005", self.keys[0], self.places[rede_id], rede_id)

    keys = agenda_keys(fixture.sitting()["agenda_items"])
    places = {c["rede_id"]: c["sequence"] for c in fixture.sitting()["agenda_items"][0]["xml_contributions"]}

    # Value: protects=a Kurzintervention and its Erwiderung stand at the end of the Rede they follow in the Protokoll, each with its id, its
    #   speaker and that it is no Rede; fails_when=one loses its id (46,644 links of the person pages point to them), its words, or stands
    #   twice; why_new=plan dossier-restyle section 2, "Kurzintervention and Erwiderung"; seam=dossier.page
    def test_what_follows_a_rede_stands_at_its_end(self) -> None:
        rede = self.rede(1)
        text = rede.text().split("Erster Absatz", 1)[1]
        places = [text.index(words) for words in ("Zweiter Absatz von Otto Wiese.", "Kurzintervention", "Beitrag von Karl Kurz.", "Erwiderung", "Beitrag von Otto Wiese.")]
        self.assertEqual(places, sorted(places))
        self.assertEqual(text.count("Nicht als Rede gezählt."), 2)
        for rede_id in ("ID2", "ID3"):
            self.assertEqual(len(rede.select(f'[id="{self.beitrag(rede_id)}"]')), 1)
        self.assertEqual(self.item.text().count("Beitrag von Karl Kurz."), 1)
        self.assertNotIn("Bezugsrede", text)

    # Value: protects=a Kurzintervention printed after another Rede keeps its place in the list, with its link; fails_when=it is moved into
    #   the Rede it answers though the Protokoll prints it elsewhere; why_new=71 of the baseline's; seam=dossier.page
    def test_an_answer_printed_elsewhere_stays_in_the_list(self) -> None:
        [card] = self.page.select(f'details[id="{self.beitrag("ID5")}"]')
        self.assertIn("Lena Lang", card.text())
        self.assertIn("#speech-1-ID1", card.links())
        for number in (1, 4, 7):
            self.assertNotIn("Lena Lang", self.rede(number).text())

    # Value: protects=a Rede without a place in the Protokoll still makes a page, and its answers stay in the list; fails_when=the place
    #   is taken for a number; why_new=every Rede of the fixture has one; seam=dossier.places
    def test_a_rede_without_a_place_takes_no_answer(self) -> None:
        item = fixture.sitting()["agenda_items"][0]
        item["xml_speakers"] = [{**item["xml_speakers"][0], "sequence": None}]
        item["xml_contributions"] = [c for c in item["xml_contributions"] if c["kind"] != "ansprache"]
        where = build_site.dossier_page.places(item)
        self.assertEqual(where.after, {})
        self.assertEqual(where.listed, item["xml_contributions"])

    # Value: protects=the closed line of a Rede says what it has, and the open one leads to its Zwischenfragen; fails_when=a count is wrong,
    #   a Rede without any says "mit", or a link goes nowhere; why_new=4,602 Reden have one and the closed line hid it; seam=dossier.page
    def test_a_closed_rede_says_what_it_has(self) -> None:
        self.assertIn("mit 2 Zwischenfragen, 1 Kurzintervention und 1 Erwiderung", self.rede(1).select("summary")[0].text())
        self.assertNotIn("mit ", self.rede(4).select("summary")[0].text())
        for rede_id in ("nested:ID1:3", "nested:ID1:5"):
            self.assertIn(f"#{self.beitrag(rede_id)}", self.rede(1).links())
            self.assertEqual(len(self.page.select(f'details[id="{self.beitrag(rede_id)}"]')), 1)

    # Value: protects=the name of a Beitrag leads to the person page, in the list, in a Rede and at an Ansprache; fails_when=a move drops
    #   the link; why_new=46,644 Beiträge have a person, and no test saw the link go; seam=dossier.page
    def test_the_name_of_a_beitrag_leads_to_the_person(self) -> None:
        people = {self.beitrag(rede_id): f"person-{number}" for number, rede_id in enumerate(("ID2", "ID5", "ID6"))}
        page = dossier(mp_lookup=people)
        for unit, person in people.items():
            [element] = page.select(f'[id="{unit}"]')
            self.assertIn(f"../abgeordnete/{person}.html", element.links())

    # Value: protects=an Ansprache keeps the way to its speaker's page on abgeordnetenwatch.de, as a Rede has it; fails_when=only the
    #   profile here stands below it; why_new=Codex on the restyle: the move below the slip dropped it; seam=dossier.page
    def test_an_ansprache_leads_to_the_profile_on_abgeordnetenwatch(self) -> None:
        there = "https://www.abgeordnetenwatch.de/profile/gast-redner"
        [card] = dossier(profile=("ID6", there)).select(f'details[id="{self.beitrag("ID6")}"]')
        self.assertIn(there, card.links())

    # Value: protects=a reader learns once per item why Zwischenfragen stand before the Reden; fails_when=it stands at an item without one,
    #   or calls a Kurzintervention part of a Rede; seam=dossier.page
    def test_an_item_with_zwischenfragen_says_where_they_are_printed(self) -> None:
        said = "Zwischenfragen druckt das Protokoll innerhalb der Rede. Hier stehen sie davor, mit einem Link zur Rede."
        self.assertEqual(self.page.text().count(said), 1)
        self.assertIn(said, self.item.text())

    # Value: protects=an Ansprache stands between the Reden where it was held, in the list of speakers and below, and is no Rede;
    #   fails_when=it stays among the Beiträge, loses its id or office, or counts; why_new=DESIGN.md "Reading a speech"; seam=dossier.page
    def test_an_ansprache_stands_in_the_order_of_the_sitting(self) -> None:
        names = [row.select(".frak")[0].text() for row in self.item.select(".speakers")[0].select("li")]
        self.assertEqual(names, ["Otto Wiese", "Nina Tann", "Gast Redner", "Eva Wald"])
        self.assertIn("Ansprache", self.item.select(".speakers")[0].select("li")[2].text())
        self.assertIn(f"#{self.beitrag('ID6')}", self.item.select(".speakers")[0].select("li")[2].links())
        [section] = self.item.select("div.speeches")
        self.assertEqual([card.attrs["id"] for card in section.select("details")],
                         ["speech-1-ID1", "speech-1-ID4", self.beitrag("ID6"), "speech-1-ID7"])
        [card] = section.select(f'details[id="{self.beitrag("ID6")}"]')
        for said in ("Ansprache", "Präsident des Senats", "Nicht als Rede gezählt.", "Beitrag von Gast Redner."):
            self.assertIn(said, card.text())
        self.assertIn("3 von 6 Reden der Sitzung", self.item.text())

    # Value: protects=an item with nothing but an Ansprache shows it under "Reden" and does not say that the Reden are missing;
    #   fails_when=the page says "Keine Reden im XML" above it, or "weitere Beiträge siehe oben" where none are; seam=dossier.page
    def test_an_item_with_only_an_ansprache(self) -> None:
        sitting = fixture.sitting()
        sitting["agenda_items"][2]["xml_contributions"] = [fixture.beitrag("ansprache", "ID31", 1, "Gast Redner", fraktion=None, role="Präsident des Senats")]
        [item] = dossier(sitting).select('section[id="top-3"]')
        self.assertEqual(len(item.select("details.speech")), 1)
        self.assertNotIn("Keine Reden", item.text())


class SeatOrderTests(unittest.TestCase):
    # Value: protects=an older Sitzung orders its Fraktionen by the seats of its own Wahlperiode; fails_when=the newest Wahlperiode decides;
    #   why_new=seat_order knew only one order for the whole site; seam=site_store.seat_order
    def test_the_order_of_one_wahlperiode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.closing(persist_store.connect(Path(tmp) / "store.sqlite")) as conn:
            persist_store.initialize(conn)
            for name, wahlperiode, day, seats in (("SPD", 19, "2017-10-24", 153), ("AfD", 19, "2017-10-24", 200), ("AfD", 19, "2021-10-01", 87),
                                                  ("SPD", 21, "2025-03-25", 120), ("AfD", 21, "2025-03-25", 151)):
                conn.execute("INSERT OR IGNORE INTO parties VALUES (?, ?, '2025-01-01', '2025-01-01')", (name, name))
                conn.execute("INSERT INTO party_seats (party_id, wahlperiode, valid_from, seats) VALUES (?, ?, ?, ?)", (name, wahlperiode, day, seats))
            self.assertEqual(site_store.seat_order(conn, 19), ["SPD", "AfD"])
            self.assertEqual(site_store.seat_order(conn, 21), ["AfD", "SPD"])
            self.assertEqual(site_store.seat_order(conn), ["AfD", "SPD"])


if __name__ == "__main__":
    unittest.main()
