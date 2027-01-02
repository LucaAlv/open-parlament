"""The vote panels of a Dossier and the votes card of Puls, read from the store
(A4 slice 4): what the source prints about a vote reaches the page through the
tables, not through the cached report."""
from __future__ import annotations

import contextlib
import copy
import re
import tempfile
import unittest
from pathlib import Path

import _site_store_fixture as store_fixture
import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import derive
import facts
import persist_store
import politikfelder
from _page import Page
import render_dossier
from _votes_fixture import fractions_of
from features import votes as votes_feature
from render.pages import dossier as dossier_page


def pdf(number: str) -> str:
    term, count = number.split("/")
    return f"https://dserver.bundestag.de/btd/{term}/{int(count) // 100:03d}/{term}{int(count):05d}.pdf"


def member(name: str, faction: str, vote: str, number: int) -> dict:
    return {"name": name, "faction": faction, "vote": vote,
            "profile_url": f"https://www.bundestag.de/abgeordnete/biografien/X/person-{number}"}


def roll_call(identifier: str, *numbers: str, **fields) -> dict:
    members = fields.pop("members", [member("Adam, Ada", "SPD", "yes", 1), member("Berg, Bo", "SPD", "yes", 2),
                                     member("Cramer, Cy", "SPD", "no", 3), member("Dorn, Di", "AfD", "no", 4)])
    counts = {key: sum(one["vote"] == key for one in members) for key in ("yes", "no", "abstain", "absent")}
    return {"id": identifier, "date": "2026-06-10", "title": f"Abstimmung {identifier}", "total": counts,
            "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={identifier}",
            "document_numbers": list(numbers), "members": members, "fractions": fractions_of(members),
            "result_raw": "accepted", "result_source": "derived", **fields}


def top(index: int, *votes: dict, numbers: tuple[str, ...] = (), **fields) -> dict:
    documents = [{"dokumentnummer": number, "url": pdf(number), "drucksachetyp": "Antrag", "titel": f"Titel {number}",
                  "herausgeber": "BT", "urheber": ["Fraktion der SPD"]} for number in numbers]
    return {"index": index, "top_id": f"Tagesordnungspunkt {index}", "heading": f"Gegenstand {index}", "xml_speakers": [],
            "votes": list(votes), "api": {"linked_drucksachen": documents}, "xml_drucksachen": [], **fields}


def sitting(*items: dict, number: str = "21/82", listed: tuple[str, ...] = (), **fields) -> dict:
    return {"protocol": {"id": f"p-{number}", "dokumentnummer": number, "datum": "2026-06-10", "titel": number},
            "agenda_items": list(items), "api_records": {"roll_call_vote_candidates": [{"id": one} for one in listed]}, **fields}


@contextlib.contextmanager
def stored(*reports: dict, vorgang_cache: dict | None = None):
    with tempfile.TemporaryDirectory() as tmp:
        entries = store_fixture.persistable([{"report": report} for report in reports])
        path = store_fixture.build_site_store(Path(tmp) / "site", entries, vorgang_cache=vorgang_cache)
        conn = facts.open_readonly(path)
        try:
            yield conn
        finally:
            conn.close()


class VotePanelFromStoreTests(unittest.TestCase):
    def page(self, report: dict, *others: dict, vorgang_cache: dict | None = None) -> str:
        """The Dossier of ``report``, whose own votes are emptied so only the store can show them."""
        with stored(report, *others, vorgang_cache=vorgang_cache) as conn:
            votes = votes_feature.stored_sitting_votes(conn).get(report["protocol"]["id"])
        bare = copy.deepcopy(report)
        for item in bare["agenda_items"]:
            item.pop("votes")
        bare.pop("sitting_votes", None)
        return dossier_page.page(dossier_page.Stored(store_fixture.stored_dossier(bare).sitting, {"votes": "complete"}, votes))

    # Value: protects=the wording the roll-call page prints over a vote names its subject on the panel; fails_when=the heading is not stored, so a split ballot reads like the whole Vorlage; why_new=vote_heading was not in the store; seam=stored_sitting_votes over a rebuilt store
    def test_the_printed_heading_names_the_subject(self) -> None:
        vote = roll_call("7", "21/1", description="Gesetz", vote_heading="Abstimmung über Artikel 3")
        self.assertIn("„Gesetz · Abstimmung über Artikel 3“", self.page(sitting(top(1, vote, numbers=("21/1",)))))

    # Value: protects=a voter reads as the roll call prints them; fails_when=the panel shows the person record's name, which another vote settled ("Ahmetovic", a Dr. earned later); why_new=the store kept only the person's name; seam=stored_sitting_votes over a rebuilt store
    def test_a_voter_keeps_the_printed_name(self) -> None:
        def ballot(identifier: str, name: str) -> dict:
            return roll_call(identifier, "21/1", members=[member(name, "SPD", "yes", 9), member("Berg, Bo", "SPD", "yes", 2)])
        first = sitting(top(1, ballot("7", "Bury, Yannick"), numbers=("21/1",)))
        second = sitting(top(1, ballot("8", "Bury, Dr. Yannick"), numbers=("21/1",)), number="21/83")
        with stored(first, second) as conn:
            names = {vote_id: listed for vote_id, listed in conn.execute(
                "SELECT vote_id, listed_name FROM vote_members JOIN mps ON mps.id = mp_id WHERE display_name LIKE 'Bury%'")}
        self.assertEqual(sorted(names.values(), key=str), sorted([None, names["7"] or names["8"]], key=str))
        self.assertIn(">Bury, Yannick</a>", self.page(first, second))
        self.assertIn("Bury, Dr. Yannick</", self.page(second, first))

    # Value: protects=the panels of a TOP stand in the order of the bundestag.de list; fails_when=they follow the vote ids, as 18 of the 105 lists with several votes do not; why_new=the order was only in the report; seam=stored_sitting_votes over a rebuilt store
    def test_votes_keep_the_order_of_the_list(self) -> None:
        listed = ("353", "352", "354")
        report = sitting(top(1, *(roll_call(one, "21/1") for one in listed), numbers=("21/1",)), listed=listed)
        text = self.page(report)
        places = [text.index(f'id="vote-{one}"') for one in listed]
        self.assertEqual(places, sorted(places))

    # Value: protects=a Stimme the MdB-Stammdaten move is counted once and the panel names the printed group; fails_when=the stored counts, already moved, are moved again; why_new=the store holds the counts after the move, the report before; seam=stored_sitting_votes after persist_report
    def test_a_refiled_vote_is_moved_once(self) -> None:
        vote = roll_call("7", "21/1", members=[member("Dorn, Di", "AfD", "no", 4),
                                               {**member("Kamann, Uwe", "fraktionslos", "no", 5), "refiled_to": "AfD"}])
        report = store_fixture.persistable([{"report": sitting(top(1, vote, numbers=("21/1",)))}])[0]["report"]
        with tempfile.TemporaryDirectory() as tmp, contextlib.closing(persist_store.connect(Path(tmp) / "store.sqlite")) as conn:
            persist_store.persist_report(conn, report)
            votes = votes_feature.stored_sitting_votes(conn)["p-21/82"]
        text = dossier_page.page(dossier_page.Stored(store_fixture.stored_dossier(report).sitting, {"votes": "complete"}, votes))
        self.assertIn("Kamann, Uwe (dort fraktionslos). Auf der Bundestag-Seite stehen 0 Ja, 1 Nein,", Page(text).text())
        self.assertEqual(votes.report["agenda_items"][0]["votes"][0]["fractions"],
                         [{"name": "AfD", "counts": {"yes": 0, "no": 2, "abstain": 0, "absent": 0}, "total": 2}])

    # Value: protects=a voter's name links to their page on the site, else to their bundestag.de profile; fails_when=a re-filed member is looked up under the group the Stimme counts for instead of the printed one, or the profile address is not loaded; why_new=both came with the report's member; seam=stored_sitting_votes after persist_report
    def test_a_voters_name_is_linked(self) -> None:
        moved = {**member("Kamann, Uwe", "fraktionslos", "no", 5), "refiled_to": "AfD"}
        vote = roll_call("7", "21/1", members=[member("Dorn, Di", "AfD", "no", 4), moved])
        report = store_fixture.persistable([{"report": sitting(top(1, vote, numbers=("21/1",)))}])[0]["report"]
        with tempfile.TemporaryDirectory() as tmp, contextlib.closing(persist_store.connect(Path(tmp) / "store.sqlite")) as conn:
            persist_store.persist_report(conn, report)
            votes = votes_feature.stored_sitting_votes(conn)["p-21/82"]
        text = dossier_page.page(dossier_page.Stored(store_fixture.stored_dossier(report).sitting, {"votes": "complete"}, votes),
                                 mp_lookup={derive.vote_member_key("7", moved): "uwe-kamann"})
        self.assertIn('<a href="../abgeordnete/uwe-kamann.html">Kamann, Uwe</a>', text)
        self.assertIn('<a href="https://www.bundestag.de/abgeordnete/biografien/X/person-4">Dorn, Di</a>', text)

    # Value: protects=the note on a reviewed link names the TOP the entry judged; fails_when=an entry for the second TOP of that name points at the first; why_new=the position now comes from the stored top_occurrence; seam=stored_sitting_votes after persist_report
    def test_a_link_review_finds_the_second_top_of_its_name(self) -> None:
        items = (top(1, numbers=()), top(2, roll_call("7", "21/1"), numbers=("21/1",)), top(3, numbers=()))
        items[2]["top_id"] = items[0]["top_id"]
        report = store_fixture.persistable([{"report": sitting(*items)}])[0]["report"]
        with tempfile.TemporaryDirectory() as tmp, contextlib.closing(persist_store.connect(Path(tmp) / "store.sqlite")) as conn:
            persist_store.persist_report(conn, report)
            conn.execute("INSERT INTO vote_link_reviews(vote_id, protocol, top_id, top_occurrence, action, note, reviewed_on) "
                         "VALUES ('7', '21/82', ?, 2, 'drop', 'Grund', '2026-12-01')", (items[2]["top_id"],))
            [review] = votes_feature.stored_sitting_votes(conn)["p-21/82"].link_reviews["7"]
        self.assertEqual((review.position, review.entry.note), (2, "Grund"))

    # Value: protects=a vote under no TOP and a vote under two show where they did; fails_when=the sitting's own section or the second panel is lost, or both panels carry the anchor; why_new=the placement now comes from agenda_item_votes; seam=stored_sitting_votes over a rebuilt store
    def test_placement_and_anchor_come_from_the_links(self) -> None:
        shared = roll_call("7", "21/1")
        report = sitting(top(1, shared, numbers=("21/1",)), top(2, shared, numbers=("21/1",)), sitting_votes=[roll_call("9", "21/5")])
        text = self.page(report)
        self.assertEqual((text.count('data-component="dossier-vote"'), text.count('id="vote-7"'), text.count('id="vote-9"')), (3, 1, 1))
        self.assertLess(text.index('id="vote-7"'), text.index('id="sitting-votes"'))
        self.assertLess(text.index('id="sitting-votes"'), text.index('id="vote-9"'))

    # Value: protects=a Dossier says what its votes are about without the DIP cache; fails_when=the abstract, the committee or the Drucksache's PDF is missing from the stored rows; why_new=the panel read the cache file; seam=stored_sitting_votes over a rebuilt store
    def test_the_context_comes_from_the_store(self) -> None:
        cache = politikfelder.empty_cache()
        cache["vorgaenge"]["900"] = {"id": "900", "titel": "Wohngeld", "abstract": "Erhöhung des Wohngelds", "sachgebiet": [], "vorgangstyp": "Antrag"}
        cache["dokumentnummern"]["21/1"] = ["900"]
        item = top(1, roll_call("7", "21/1", "21/2"), numbers=("21/1", "21/2"))
        item["api"]["linked_drucksachen"][1].update(drucksachetyp="Beschlussempfehlung und Bericht", urheber=["Finanzausschuss"])
        item["api"]["positions"] = [{"id": "77", "vorgang_id": "900", "titel": "Wohngeld", "vorgangstyp": "Antrag"}]
        text = self.page(sitting(item), vorgang_cache=cache)
        for shown in ("Erhöhung des Wohngelds", "DIP, Vorgang 900", "Beschlussempfehlung des Finanzausschusses", pdf("21/2")):
            self.assertIn(shown, text)


    # Value: protects=the reader sees which committees advised on the vote's Vorgang beside the leading one, as the referrals stood before the day of the vote; fails_when=the leading or a relieved committee is listed, a committee stands twice, one that joined later is missing, or a referral of the vote's own day or later counts; why_new=the panel named only the committee of the Beschlussempfehlung; seam=stored_sitting_votes over a rebuilt store
    def test_the_committees_that_advised_too_are_named(self) -> None:
        def referred(number: str, day: str, *rows: tuple) -> dict:
            """A sitting whose one position refers Vorgang 900: (Ausschuss, federführend, Überweisungsart)."""
            position = {"id": "pos-" + number, "vorgang_id": "900", "titel": "Wohngeld", "vorgangstyp": "Antrag", "ueberweisung": [
                {"ausschuss": name, "federfuehrung": lead, **({"ueberweisungsart": kind} if kind else {})} for name, lead, kind in rows]}
            item = top(1)
            item["api"].update(positions=[position], raw={"positions": [position]})
            report = sitting(item, number=number)
            report["protocol"]["datum"] = day
            return report

        cache = politikfelder.empty_cache()
        cache["vorgaenge"]["900"] = {"id": "900", "titel": "Wohngeld", "abstract": "Erhöhung", "sachgebiet": [], "vorgangstyp": "Antrag"}
        cache["dokumentnummern"]["21/1"] = ["900"]
        voted = sitting(top(1, roll_call("7", "21/1"), numbers=("21/1",)))
        first = referred("21/70", "2026-05-01", ("Innenausschuss", True, None), ("Haushaltsausschuss", False, "gemäß § 96 Geschäftsordnung BT"),
                         ("Rechtsausschuss", False, None), ("Sportausschuss", False, None))
        changed = referred("21/71", "2026-05-20", ("Finanzausschuss", True, "nachträgliche Überweisung"), ("Innenausschuss", False, "Aufhebung der Überweisung"),
                           ("Sportausschuss", False, "Aufhebung der Überweisung"), ("Rechtsausschuss", False, None),
                           ("Verkehrsausschuss", False, "nachträgliche Überweisung"))
        later = referred("21/90", "2026-07-01", ("Hauptausschuss", False, None))
        line = "Mitberatende Ausschüsse: Haushaltsausschuss (nach § 96 der Geschäftsordnung), Rechtsausschuss und Verkehrsausschuss<"
        self.assertIn(line, self.page(voted, changed, first, later, vorgang_cache=cache))
        # The § 96 report beside an ordinary referral is one committee; a single one reads in the singular.
        both = referred("21/70", "2026-05-01", ("Finanzausschuss", True, None), ("Haushaltsausschuss", False, "gemäß § 96 Geschäftsordnung BT"),
                        ("Haushaltsausschuss", False, None))
        self.assertIn("Mitberatender Ausschuss: Haushaltsausschuss<", self.page(voted, both, vorgang_cache=cache))
        for none in ([], [referred("21/70", "2026-05-01", ("Finanzausschuss", True, None))]):
            self.assertNotIn("Mitberatend", self.page(voted, *none, vorgang_cache=cache))
        # A motion to skip the committees is voted on before the plenum refers the bill the same day (vote 921, 2024-06-13).
        self.assertNotIn("Mitberatend", self.page(voted, referred("21/84", "2026-06-10", ("Sportausschuss", False, None)), vorgang_cache=cache))
        # The lead moves from one committee to the other: each counts in its last role.
        swapped = referred("21/71", "2026-05-20", ("Haushaltsausschuss", True, "nachträgliche Überweisung"), ("Finanzausschuss", False, "nachträgliche Überweisung"))
        self.assertIn("Mitberatender Ausschuss: Finanzausschuss<", self.page(voted, both, swapped, vorgang_cache=cache))

    # Value: protects=a described Vorhaben reads in DIP's paragraphs and a quoted Antrag under the title and Fraktion the Drucksache itself carries; fails_when=the stored abstract runs together, or DIP's edited title of the Vorgangsposition stands in for the Drucksache's; why_new=both came from the DIP caches; seam=stored_sitting_votes over a rebuilt store
    def test_wordings_of_dip_stay_as_the_source_has_them(self) -> None:
        cache = politikfelder.empty_cache()
        cache["vorgaenge"] = {
            "900": {"id": "900", "titel": "Wohngeld", "abstract": "Erhöhung des Wohngelds<br />Änderung § 12 &lt;neu&gt;", "sachgebiet": []},
            "901": {"id": "901", "titel": "Klima", "abstract": "", "sachgebiet": []},
        }
        cache["dokumentnummern"] = {"21/1": ["900"], "21/3": ["901"]}
        cache["drucksachen"] = {
            "version": 1,
            "nummern": {"21/3": [{"id": "D3", "dokumentnummer": "21/3", "herausgeber": "BT", "drucksachetyp": "Entschließungsantrag",
                                  "titel": "zu der dritten Beratung", "datum": "2026-06-09", "urheber": ["Fraktion Die Linke"],
                                  "vorgang_ids": ["901"], "pdf_url": pdf("21/3")}]},
            "texte": {"D3": {"text": "Der Bundestag wolle beschließen:\nDer Deutsche Bundestag fordert die Bundesregierung auf,\n1. zu handeln;\n2. zu berichten.\nBerlin, den 9. Juni 2026"}},
        }
        item = top(1, roll_call("7", "21/1"), roll_call("8", "21/3"), numbers=("21/1", "21/3"))
        item["api"]["linked_drucksachen"][1].update(drucksachetyp="Entschließungsantrag", titel="Entschließungsantrag zum Klima", datum="2026-06-09", urheber=[], url="", fundstelle={})
        text = self.page(sitting(item), vorgang_cache=cache)
        self.assertIn("Erhöhung des Wohngelds</p><p>Änderung § 12 &lt;neu&gt;", text)
        self.assertIn("„zu der dritten Beratung“ (Fraktion Die Linke)", text)

    @staticmethod
    def quoted_cache() -> dict:
        """A Vorgang 901 without an abstract whose Antrag 21/3 is quoted, and a Vorgang 902 whose Antrag 21/4 has no cached text."""
        cache = politikfelder.empty_cache()
        cache["vorgaenge"] = {key: {"id": key, "titel": title, "abstract": "", "sachgebiet": []} for key, title in (("901", "Klima"), ("902", "Wald"))}
        cache["dokumentnummern"] = {"21/3": ["901"], "21/4": ["902"]}
        cache["drucksachen"] = {"version": 1, "nummern": {
            number: [{"id": f"D{number}", "dokumentnummer": number, "herausgeber": "BT", "drucksachetyp": "Antrag", "titel": f"Antrag {number}",
                      "datum": "2026-06-09", "urheber": ["Fraktion Die Linke"], "vorgang_ids": [vorgang], "pdf_url": pdf(number)}]
            for number, vorgang in (("21/3", "901"), ("21/4", "902"))}, "texte": {"D21/3": {"text": (
                "Der Bundestag wolle beschließen:\nDer Deutsche Bundestag fordert die Bundesregierung auf,\n1. zu handeln;\n2. zu berichten.\nBerlin, den 9. Juni 2026")}}}
        return cache

    def blocks(self, text: str, vote: str) -> dict[str, str]:
        """The number of each Vorgang of ``vote`` -> the markup of what the page says of it."""
        panel = text[text.index(f'id="vote-{vote}"'):].split('id="vote-', 2)[1]
        context = panel.split('<div class="vote-context">', 1)[1].split("bundestag.de, Abstimmung", 1)[0]
        return {re.match(r"\d+", part)[0]: part for part in context.split("DIP, Vorgang ")[1:]}

    # Value: protects=a fetched Vorgang keeps its title and quote when another number of a vote was not fetched, in that vote's panel and in every other; fails_when=what was fetched is guessed from the state of one vote; why_new=one dict of Vorgänge serves every Dossier; seam=stored_sitting_votes over a rebuilt store
    def test_a_missing_number_hides_no_fetched_vorgang(self) -> None:
        numbers = ("21/3", "21/9")
        report = sitting(top(1, roll_call("7", *numbers), numbers=numbers), top(2, roll_call("8", "21/3"), numbers=("21/3",)))
        text = self.page(report, vorgang_cache=self.quoted_cache())
        for vote in ("7", "8"):
            block = self.blocks(text, vote)["901"]
            self.assertIn("zu handeln", block)
        self.assertNotIn("Vorgang nicht abgerufen", self.blocks(text, "8")["901"])

    # Value: protects=a quote names the type, the Urheber and the PDF of the Antrag it is taken from; fails_when=the sitting's DIP answer names another Fraktion and wins over the Drucksache's own record; why_new=the caption reads the shared documents row; seam=stored_sitting_votes over a rebuilt store
    def test_a_quote_is_credited_as_its_own_dip_record_says(self) -> None:
        cache = self.quoted_cache()
        [record] = cache["drucksachen"]["nummern"]["21/3"]
        record.update(drucksachetyp="Entschließungsantrag", pdf_url="https://dserver.bundestag.de/own.pdf")
        report = sitting(top(1, roll_call("7", "21/3"), numbers=("21/3",)))
        [linked] = report["agenda_items"][0]["api"]["linked_drucksachen"]
        self.assertNotEqual(linked["urheber"], record["urheber"])
        text = self.page(report, vorgang_cache=cache)
        self.assertIn("Aus dem Entschließungsantrag „Antrag 21/3“ (Fraktion Die Linke):", text)
        self.assertRegex(text, r'href="https://dserver.bundestag.de/own.pdf">(?:<[^>]+>)*Drucksache 21/3')

    # Value: protects=a Vorgang DIP did not deliver is not said to have no description; fails_when=the stored row of a Vorgang without a cached record reads as fetched; why_new=the store kept a row for both; seam=stored_sitting_votes over a rebuilt store
    def test_an_unfetched_vorgang_says_so(self) -> None:
        cache = self.quoted_cache()
        del cache["vorgaenge"]["901"]
        block = self.blocks(self.page(sitting(top(1, roll_call("7", "21/3"), numbers=("21/3",))), vorgang_cache=cache), "7")["901"]
        self.assertIn("Vorgang nicht abgerufen", block)
        self.assertNotIn("Keine Beschreibung in DIP", block)

    # Value: protects=each Vorgang of a vote names its own co-advising committees, also where DIP has no abstract or was not asked for the Vorgang; fails_when=the committees of one Vorgang stand under another, the line hangs on the abstract, or a committee whose role DIP leaves open is called mitberatend; why_new=the first test has one described Vorgang; seam=stored_sitting_votes over a rebuilt store
    def test_each_vorgang_names_its_own_advising_committees(self) -> None:
        referrals = {"901": [("Umwelt & Klima", False), ("Finanzausschuss", None)], "902": [("Agrarausschuss", False), ("Sportausschuss", False)]}
        positions = [{"id": "pos-" + vorgang, "vorgang_id": vorgang, "titel": "Klima", "vorgangstyp": "Antrag", "ueberweisung": [
            {"ausschuss": name, **({} if lead is None else {"federfuehrung": lead})} for name, lead in rows]} for vorgang, rows in referrals.items()]
        item = top(1)
        item["api"].update(positions=positions, raw={"positions": positions})
        earlier = sitting(item, number="21/70")
        earlier["protocol"]["datum"] = "2026-05-01"
        numbers = ("21/3", "21/4")
        voted = sitting(top(1, roll_call("7", *numbers), numbers=numbers))
        cache = self.quoted_cache()
        del cache["vorgaenge"]["902"]
        shown = self.blocks(self.page(voted, earlier, vorgang_cache=cache), "7")
        lines = {label: re.findall("Mitberatende[^<]*", block) for label, block in shown.items()}
        self.assertEqual(lines, {"901": ["Mitberatender Ausschuss: Umwelt &amp; Klima"],
                                 "902": ["Mitberatende Ausschüsse: Agrarausschuss und Sportausschuss"]})

    # Value: protects="Antragstext nicht abgerufen" stands under the Vorgänge whose Antrag may be missing and no other; fails_when=the note is guessed from passage_state, which one quoted Antrag turns to extracted and one missing text to not_fetched; why_new=the panel reads the stored state; seam=stored_sitting_votes over a rebuilt store
    def test_the_note_on_a_missing_antrag_stands_where_it_is_due(self) -> None:
        numbers = ("21/3", "21/4")
        report = sitting(top(1, roll_call("7", *numbers), numbers=numbers))
        note = "Antragstext nicht abgerufen"
        unnamed = self.quoted_cache()
        del unnamed["drucksachen"]["nummern"]["21/4"]  # its metadata could name an Antrag for either Vorgang
        shown = self.blocks(self.page(report, vorgang_cache=unnamed), "7")
        self.assertEqual({number: note in block for number, block in shown.items()}, {"901": True, "902": True})
        shown = self.blocks(self.page(report, vorgang_cache=self.quoted_cache()), "7")  # only the text of 21/4 is missing
        self.assertEqual({number: note in block for number, block in shown.items()}, {"901": False, "902": True})

    # Value: protects=a quoted Antrag names its type where only its own DIP record gives one; fails_when=the caption reads "Aus dem  „…“" because neither a sitting's DIP answer nor the bulk lists name the Drucksache; why_new=the caption took the type from the cache; seam=stored_sitting_votes over a rebuilt store
    def test_a_quoted_antrag_only_the_vote_names_keeps_its_type(self) -> None:
        text = self.page(sitting(top(1, roll_call("7", "21/3"))), vorgang_cache=self.quoted_cache())
        self.assertIn("Aus dem Antrag „Antrag 21/3“ (Fraktion Die Linke):", text)
        self.assertRegex(text, f'href="{pdf("21/3")}">(?:<[^>]+>)*Drucksache 21/3')


class LawPageVoteTests(unittest.TestCase):
    # Value: protects=the badge of a vote on a law page names the Beschlussempfehlung as the Dossier does where only the printed heading says so; fails_when=linked_votes leaves out vote_heading; why_new=the column is new; seam=linked_votes over a rebuilt store
    def test_the_badge_reads_the_printed_heading(self) -> None:
        vote = roll_call("7", "21/1", vote_heading="Beschlussempfehlung des Finanzausschusses")
        with stored(sitting(top(1, vote, numbers=("21/1",)))) as conn:
            linked = votes_feature.linked_votes(conn).votes["7"]
            [archived] = votes_feature.stored_votes(conn)
        self.assertIn("Beschlussempfehlung: ", votes_feature.render_result_badge(linked))
        self.assertEqual(votes_feature.render_result_badge(linked), votes_feature.render_result_badge(archived.vote))


class SingleFileTests(unittest.TestCase):
    # Value: protects=one validation JSON rendered outside a build still shows its votes; fails_when=render_dossier hands the page no stored votes; why_new=the page took the votes from the report; seam=render_dossier.render
    def test_a_single_report_shows_its_votes(self) -> None:
        self.assertIn('id="vote-7"', render_dossier.render(store_fixture.persistable([{"report": sitting(top(1, roll_call("7", "21/1"), numbers=("21/1",)))}])[0]["report"]))


    # Value: protects=a report of validate_dip_protocol.py --limit-tops still renders; fails_when=the votes of the Tagesordnungspunkte cut off stop the renderer, or stand on the page as votes of no TOP; why_new=the renderer persists the report, and persist refuses an unplaced vote; seam=render_dossier.render
    def test_a_report_cut_to_its_first_items_renders(self) -> None:
        votes = [roll_call("7", "21/1"), roll_call("8", "21/2")]
        report = sitting(top(1, votes[0], numbers=("21/1",)), top(2, votes[1], numbers=("21/2",)))
        report = store_fixture.persistable([{"report": report}])[0]["report"]
        report["api_records"]["matched_roll_call_votes"] = votes
        report["agenda_items"] = report["agenda_items"][:1]
        text = render_dossier.render(report)
        self.assertIn('id="vote-7"', text)
        self.assertNotIn('id="vote-8"', text)


class WeekVotesTests(unittest.TestCase):
    # Value: protects=the votes card counts a vote and an interrupted item once and links to the part with the vote; fails_when=a vote under two TOPs counts twice or a resumed item's second block counts as another TOP; why_new=the card counted the report; seam=sitting_vote_counts over a rebuilt store
    def test_the_week_counts_votes_once(self) -> None:
        shared = roll_call("7", "21/1")
        opened, resumed = top(1, numbers=()), top(3, roll_call("8", "21/3"), numbers=("21/3",))
        for part in (opened, resumed):
            part.update(top_id="Tagesordnungspunkt 1", heading="Haushalt")
        report = sitting(opened, top(2, shared, numbers=("21/1",)), resumed, top(4, shared, numbers=("21/1",)))
        with stored(report, sitting(top(1), number="21/83")) as conn:
            counts = votes_feature.sitting_vote_counts(conn)
        self.assertEqual(set(counts), {"p-21/82"})
        one = counts["p-21/82"]
        self.assertEqual((one.vote_ids, one.top_count, one.first_index), (frozenset({"7", "8"}), 3, 2))


if __name__ == "__main__":
    unittest.main()
