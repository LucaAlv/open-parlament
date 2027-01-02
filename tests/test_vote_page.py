"""The page of one namentliche Abstimmung, votes/abstimmung-<id>.html
(docs/plans/vote-pages.md)."""
from __future__ import annotations

import contextlib
import dataclasses
import io
import sys
import tempfile
import unittest
from collections import Counter
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Collection, Sequence

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import _site_store_fixture
from _page import Element, Page

import antrag_text
import build_site
import derive
import facts
import politikfelder
from features import votes as votes_feature
from render import static
from render.pages import vote as vote_page
from render.common import bill_slug, vote_path
from render.shell import Sitting

RECOMMENDATION = "Beschlussempfehlung des Finanzausschusses (7. Ausschuss) zu dem Antrag der Fraktion Die Linke (Drucksachen 21/2691 und 21/627)"


def stored(**changes: Any) -> dict[str, Any]:
    """A vote as ``features.votes`` reads it from the store, as far as the verdict needs it."""
    vote = {"description": "Gesetzentwurf der Bundesregierung", "vote_heading": None, "title": None, "inverted": None,
            "result_raw": "accepted", "result_scope": "proposition", "result_source": "dip", "application_result": "accepted"}
    return {**vote, **changes}


class VerdictTests(unittest.TestCase):
    # Value: protects=what a vote's page says was decided, for every combination the store can hold (docs/plans/vote-page-states.md a and e); fails_when=a bare "Angenommen" stands on a recommendation, an inverted vote reads as accepted, or a failed recommendation decides the Antrag; why_new=the verdict is new, the badge worded five of these cases; seam=derive.vote_verdict
    def test_the_verdict_names_what_was_decided(self) -> None:
        against = {"description": RECOMMENDATION, "inverted": True}
        cases = {
            # 990: the recommendation to reject passed
            "against, decided": ({**against, "application_result": "rejected"}, "Antrag abgelehnt", "against"),
            # 996: bundestag.de states the result on the Antrag itself
            "against, on the Antrag": ({**against, "result_raw": "rejected", "result_scope": "application", "application_result": "rejected"}, "Antrag abgelehnt", "against"),
            # DIP records what became of the Antrag after a recommendation to reject failed
            "against, failed, DIP decides": ({**against, "result_raw": "rejected", "application_result": "accepted"}, "Antrag angenommen", "against"),
            "against, failed": ({**against, "result_raw": "rejected", "result_source": "derived", "application_result": None}, "Empfehlung abgelehnt", "against_failed"),
            "against, no result": ({**against, "result_raw": None, "application_result": None}, "Ergebnis nicht verfügbar", "against"),
            # 611
            "for": ({"description": RECOMMENDATION, "inverted": False}, "Beschlussempfehlung angenommen", "for"),
            # 673: the listing names no subject, the direction is established
            "for, listing without a subject": ({"description": "Fortsetzung der Beteiligung", "inverted": False}, "Beschlussempfehlung angenommen", "for"),
            # 846
            "for, on the Antrag": ({"description": RECOMMENDATION, "inverted": False, "result_scope": "application"}, "Antrag angenommen", "for"),
            # 948
            "direction open": ({"description": RECOMMENDATION}, "Beschlussempfehlung angenommen", "open"),
            # 574
            "recommendation on no Antrag": ({"description": "Beschlussempfehlung des Vermittlungsausschusses zu dem Gesetz zur Änderung des Grundgesetzes"},
                                            "Beschlussempfehlung angenommen", "recommendation"),
            "Vorlage": ({}, "Angenommen", "vorlage"),
            "Vorlage, rejected": ({"result_raw": "rejected", "application_result": "rejected"}, "Abgelehnt", "vorlage"),
            # 514
            "direction open, old genitive": ({"description": "Beschlussempfehlung des Ausschusses hinsichtlich des Antrages der Fraktion der FDP"},
                                             "Beschlussempfehlung angenommen", "open"),
            "no subject": ({"description": "Einspruch gemäß Paragraf 39", "result_raw": "rejected", "application_result": "rejected"}, "Abgelehnt", "neutral"),
            "no result": ({"result_raw": None, "application_result": None}, "Ergebnis nicht verfügbar", "vorlage"),
        }
        for name, (changes, words, case) in cases.items():
            with self.subTest(name):
                verdict = derive.vote_verdict(stored(**changes))
                self.assertEqual((verdict.words, verdict.case), (words, case))

EXCERPT = "Der Ausschuss empfiehlt in seiner Beschlussempfehlung auf Drucksache 21/2691, den Antrag der Fraktion Die Linke auf Drucksache 21/627 abzulehnen."


def members(**groups: str) -> list[dict[str, Any]]:
    """``SPD="yyn"``: three members of the SPD, two Ja and one Nein."""
    kinds = {"y": "yes", "n": "no", "a": "abstain", "x": "absent"}
    names = {"CDU": "CDU/CSU", "Linke": "Die Linke"}
    return [{"name": f"{group}, {number}", "faction": names.get(group, group), "vote": kinds[letter], "profile_url": None}
            for group, letters in groups.items() for number, letter in enumerate(letters, 1)]


def report_vote(vote_id: str = "990", people: list[dict[str, Any]] | None = None, **changes: Any) -> dict[str, Any]:
    people = members(SPD="yyyn", CDU="yyyyyx", Linke="nn", fraktionslos="a") if people is None else people
    total = Counter(person["vote"] for person in people)
    fractions: dict[str, Counter[str]] = {}
    for person in people:
        fractions.setdefault(person["faction"], Counter())[person["vote"]] += 1
    return {
        "id": vote_id, "date": "2025-12-19", "topic": "Finanzen", "title": "Ablehnung der Streichung von Erbschaftsteuer-Privi...",
        "vote_heading": "Ablehnung der Streichung von Erbschaftsteuer-Privilegien", "description": RECOMMENDATION,
        "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={vote_id}",
        "document_numbers": ["21/2691", "21/627"], "total": {kind: total[kind] for kind in ("yes", "no", "abstain", "absent")},
        "result_raw": "accepted", "result_source": "dip", "result_scope": "proposition",
        "inverted": True, "inversion_source": "bundestag-protocol", "inversion_excerpt": EXCERPT, "members": people,
        "fractions": [{"name": name, "counts": {kind: counts[kind] for kind in ("yes", "no", "abstain", "absent")}, "total": counts.total()}
                      for name, counts in fractions.items()],
        **changes,
    }


def entry(*votes: dict[str, Any], printed: Sequence[dict[str, Any]] = (), listed: Sequence[dict[str, Any]] = ()) -> dict[str, Any]:
    """``printed``: the Drucksachen the Protokoll links under the TOP. ``listed``: more of DIP's."""
    return {"page_path": Path("plenarprotokoll-21-50.html"), "report": {
        "protocol": {"id": "p50", "dokumentnummer": "21/50", "datum": "2025-12-19", "pdf_url": "https://dserver.bundestag.de/btp/21/21050.pdf"},
        "agenda_items": [{"index": 1, "top_id": "Tagesordnungspunkt 7", "heading": "Erbschaftsteuer", "votes": list(votes), "xml_drucksachen": list(printed), "api": {"linked_drucksachen": [
            *listed,
            {"dokumentnummer": "21/627", "drucksachetyp": "Antrag", "herausgeber": "BT", "titel": "Privilegien streichen",
             "urheber": ["Fraktion Die Linke"], "url": "https://dserver.bundestag.de/btd/21/006/2100627.pdf"},
            {"dokumentnummer": "21/2691", "drucksachetyp": "Beschlussempfehlung und Bericht", "herausgeber": "BT", "titel": "Bericht",
             "urheber": ["Finanzausschuss"], "url": "https://dserver.bundestag.de/btd/21/026/2102691.pdf"}]}}]}}


def written(*votes: dict[str, Any], **papers: Any) -> dict[str, Page]:
    """File name -> page, as a build writes them for a store holding ``votes``."""
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "site"
        store = _site_store_fixture.build_site_store(output, _site_store_fixture.persistable([entry(*votes, **papers)]))
        _, lookup = _site_store_fixture.store_people(store)
        build_site.write_vote_pages(output, store, newest=Sitting("21/50", "2025-12-19"), mp_lookup=lookup, bill_slugs=set())
        return {path.name: Page(path.read_text(encoding="utf-8")) for path in (output / "votes").glob("*.html")}


def page(**changes: Any) -> Page:
    return written(report_vote(**changes))["abstimmung-990.html"]


def page_with(*, vorgaenge: dict[str, Any], passages: Sequence[antrag_text.Passage] = (), co_committees: dict[str, list[str]] | None = None,
              reviews: Sequence[Any] = (), bill_slugs: Collection[str] = (), state: politikfelder.ContextState = "resolved",
              metadata_missing: bool = False, members_only: Sequence[dict[str, Any]] = (), **changes: Any) -> Page:
    """The page of vote 990, its stored row read from a store, with what its Sitzung holds on its Vorgänge.
    A Vorgang whose record is None was not fetched. ``members_only``: members whose group has no row of counts."""
    with tempfile.TemporaryDirectory() as tmp:
        store = _site_store_fixture.build_site_store(Path(tmp) / "site", _site_store_fixture.persistable([entry(report_vote(**changes))]))
        with contextlib.closing(facts.open_readonly(store)) as conn:
            [stored_page] = votes_feature.stored_vote_pages(conn)
    by_vorgang: dict[str, list[antrag_text.Passage]] = {}
    for passage in passages:
        by_vorgang.setdefault(passage.vorgang_id, []).append(passage)
    sitting = dataclasses.replace(
        stored_page.sitting, vote_contexts={"990": politikfelder.VoteContext(list(vorgaenge), state)},
        vorgang_cache={"vorgaenge": {key: record for key, record in vorgaenge.items() if record is not None}},
        vote_passages={"990": antrag_text.VotePassages(by_vorgang, "resolved", metadata_missing)}, co_committees={"990": co_committees or {}}, link_reviews={"990": list(reviews)})
    vote = {**stored_page.vote, "members": [*stored_page.vote["members"], *({"listed_faction": None, **member} for member in members_only)]}
    return Page(vote_page.page(dataclasses.replace(stored_page, vote=vote, sitting=sitting), newest=None, member_href=lambda *_: None, bill_slugs=bill_slugs))


def section(found: Element, anchor: str) -> Element:
    [only] = found.select(f'[id="{anchor}"]')
    return only


def text(found: Element, selector: str) -> str:
    return " ".join(element.text() for element in found.select(selector))


class AddressTests(unittest.TestCase):
    # Value: protects=the address readers cite: bundestag.de's own number, and no id that leaves votes/; fails_when=the pattern changes, or two ids share a file; why_new=new address; seam=render.common.vote_path
    def test_the_address_carries_the_number_of_the_bundestag(self) -> None:
        self.assertEqual(vote_path("1009"), "votes/abstimmung-1009.html")
        odd = [vote_path(value) for value in ("../x", "a_b", "a b", "a/b", "ä")]
        self.assertEqual(len(set(odd)), 5)
        for path in odd:
            self.assertRegex(path, r"\Avotes/abstimmung-[A-Za-z0-9_-]+\.html\Z")


class PageTests(unittest.TestCase):
    # Value: protects=the page of an inverted vote: verdict on the Antrag, what a Ja meant, who was for it, the quoted sentence first on the sheet; fails_when=the recommendation's own result is the verdict, or a fraktionslos member reads as a side; why_new=new page; seam=build_site.write_vote_pages
    def test_an_inverted_vote(self) -> None:
        found = page()
        self.assertEqual(text(found, "h1"), "Ablehnung der Streichung von Erbschaftsteuer-Privilegien")
        self.assertEqual(text(found, ".verdict"), "Antrag abgelehnt")
        self.assertEqual(page(vote_heading=RECOMMENDATION).select(".what"), [])
        self.assertEqual(text(found, ".when"), "Abstimmung vom 19.12.2025 · Sitzung 21/50")
        meaning = text(found, ".meaning")
        self.assertIn("Abgestimmt wurde über die Empfehlung, den Antrag abzulehnen. Ja heißt hier: gegen den Antrag.", meaning)
        self.assertIn("Mehrheitlich für den Antrag: Die Linke. Mehrheitlich gegen den Antrag: CDU/CSU, SPD.", meaning)
        self.assertIn("Die Empfehlung wurde angenommen, der Antrag ist damit abgelehnt (laut DIP).", meaning)
        self.assertEqual([origin.text() for origin in section(found, "stimmen").select(".origin")],
                         ["Quelle dieses Satzes: Plenarprotokoll 21/50, ohne Seitenangabe", "Quelle: bundestag.de, Abstimmung 990"])
        self.assertEqual(section(found, "stimmen").select(".origin")[0].select("a")[0].attrs["href"], "https://dserver.bundestag.de/btp/21/21050.pdf")
        self.assertEqual(text(section(found, "stimmen"), "blockquote"), EXCERPT)
        self.assertIn("Ja (hier: gegen den Antrag)", text(section(found, "stimmen"), ".key"))

    # Value: protects=a reader never takes the verdict on an Änderungsantrag for the fate of the law the heading names; fails_when=the official title does not stand directly under the verdict (DESIGN.md, Verdict); why_new=vote 402 read "Abgelehnt" under the name of a law that passed; seam=build_site.write_vote_pages
    def test_the_official_title_stands_directly_under_the_verdict(self) -> None:
        title = "Änderungsantrag der Fraktion Bündnis 90/Die Grünen zu dem Gesetzentwurf der Bundesregierung"
        found = page(vote_heading="Änderung des SGB II", description=title, inverted=None, inversion_source=None, inversion_excerpt=None,
                     result_raw="rejected")
        [block] = found.select(".verdict-block")
        self.assertTrue(block.text().startswith(f"Abgelehnt {title} Abstimmung vom 19.12.2025"), block.text())
        self.assertEqual(text(section(found, "worum-es-geht"), ".what"), "")

    # Value: protects=both counts of a Fraktion where the site filed a Stimme under another group than the Bundestag's list; fails_when=the printed count has the wrong sign, is missing, or a group left with nobody disappears; why_new=87 votes have it and no test read it from a page; seam=build_site.write_vote_pages
    def test_a_refiled_stimme_shows_the_printed_counts_too(self) -> None:
        people = members(SPD="yyn", FDP="y")
        vote = {"total": {}, "fractions": [{"name": "SPD", "counts": {"yes": 3, "no": 1, "abstain": 0, "absent": 0}, "total": 4}],
                "members": [*people[:3], {**people[3], "faction": "SPD", "listed_faction": "FDP"}]}
        groups = {group.name: (tuple(group.counts), group.printed and tuple(group.printed)) for group in vote_page._groups(vote, lambda *_: None)}
        self.assertEqual(groups, {"SPD": ((3, 1, 0, 0), (2, 1, 0, 0)), "FDP": ((0, 0, 0, 0), (1, 0, 0, 0))})

    def test_the_wall_lists_the_fraktionen_by_size_with_a_card_per_member(self) -> None:
        found = page()
        self.assertEqual([row.text() for row in found.select(".wall-head")], [
            "CDU/CSU 5 Ja, 0 Nein, 0 Enthaltungen, 1 nicht abgegeben", "SPD 3 Ja, 1 Nein, 0 Enthaltungen, 0 nicht abgegeben",
            "Die Linke 0 Ja, 2 Nein, 0 Enthaltungen, 0 nicht abgegeben", "fraktionslos 0 Ja, 0 Nein, 1 Enthaltung, 0 nicht abgegeben"])
        self.assertEqual(sum(len(cards.select("i")) for cards in found.select(".cards")), 13)
        self.assertEqual(text(found, ".totals"), "8 Ja 3 Nein 1 Enthaltung 1 nicht abgegeben")

    # Value: protects=who departed from their Fraktion, by name, with the Stimme they cast; fails_when=an absent or fraktionslos member is named, or the count and the names differ; why_new=the Dossier panel said it, the page words it anew; seam=build_site.write_vote_pages
    def test_who_departed_from_their_fraktion(self) -> None:
        departed = section(page(), "anders-gestimmt").text()
        self.assertIn("Anders als die Mehrheit der eigenen Fraktion 1 Mitglied stimmte anders", departed)
        self.assertIn("SPD Mehrheit: Ja (hier: gegen den Antrag) Nein (hier: für den Antrag): 1 SPD, 4", departed)
        self.assertNotIn("CDU/CSU", departed)
        nobody = section(page(people=members(SPD="yy", CDU="nx")), "anders-gestimmt").text()
        self.assertIn("Niemand stimmt anders als die Mehrheit der eigenen Fraktion oder Gruppe", nobody)

    # Value: protects=every name is on paper, where nothing can be opened; fails_when=the print rule opens the folded groups alone, so 736 names are missing; why_new=the rule is new and the browser check prints no vote's page; seam=none; no_claim=the layout on paper
    def test_print_opens_the_text_lists(self) -> None:
        css = (static.SOURCE / "site.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"@media print \{\s*\.plain::details-content, \.fold::details-content \{ content-visibility: visible; block-size: auto; \}")
        self.assertTrue(all("plain" in group.attrs["class"].split() for group in page().select("details")))

    # Value: protects=names stand where a German reader looks for them, ä with a (DIN 5007-1); fails_when=they sort by code point, so Schäfer follows Schuster; why_new=seen on vote 657; seam=build_site.write_vote_pages
    def test_names_stand_in_german_order(self) -> None:
        people = [{**person, "name": name} for person, name in zip(members(SPD="nnnyyyyyy"), (
            "Schuster, A", "Schäfer, B", "Weiß, C", "Zorn, D", "Özdemir, E", "Otto, F", "Weiss, B", "Ärger, G", "Adam, H"))]
        found = page(people=people)
        self.assertEqual([name.text() for name in section(found, "stimmen").select("details")[0].select("dd")],
                         ["Adam, H", "Ärger, G", "Otto, F", "Özdemir, E", "Weiss, B", "Zorn, D", "Schäfer, B", "Schuster, A", "Weiß, C"])
        self.assertEqual([name.text() for name in section(found, "anders-gestimmt").select("dd")], ["Schäfer, B", "Schuster, A", "Weiß, C"])

    def test_the_papers(self) -> None:
        found = page()
        papers = section(found, "unterlagen").text()
        self.assertIn("Beschlussempfehlung des Finanzausschusses", papers)
        links = {link.text(): link.attrs["href"] for link in section(found, "unterlagen").select("a")}
        self.assertEqual(links["21/627"], "https://dserver.bundestag.de/btd/21/006/2100627.pdf")
        self.assertEqual(links["Dossier der Sitzung 21/50"], "../protocols/plenarprotokoll-21-50.html#vote-990")
        people = [link.attrs["href"] for names in section(found, "stimmen").select(".names") for link in names.select("a")]
        self.assertEqual(len(people), 13)
        for target in people:
            self.assertRegex(target, r"\A\.\./abgeordnete/[^/]+\.html\Z")

    # Value: protects=a paper only the Protokoll links is linked, and a Bundesrat paper of the same number is not taken for it; fails_when=the page reads DIP's record of the Sitzung alone, or takes the TOP's links unfiltered; why_new=1046 (21/9152) and 1022 (21/3051, 21/6990) had no link; seam=build_site.write_vote_pages
    def test_a_paper_only_the_protokoll_links_is_linked(self) -> None:
        printed = "https://dserver.bundestag.de/btd/21/091/2109152.pdf"
        found = written(report_vote(document_numbers=["21/627", "21/9152", "20/21"]), printed=[{"dokumentnummer": "21/9152", "url": printed}],
                        listed=[{"dokumentnummer": "20/21", "drucksachetyp": "Verordnung", "herausgeber": "BR", "titel": "Verordnung", "urheber": [],
                                 "url": "https://dserver.bundestag.de/brd/2021/0020-21.pdf"}])["abstimmung-990.html"]
        links = {link.text(): link.attrs["href"] for link in section(found, "unterlagen").select("a")}
        self.assertEqual(links["21/9152"], printed)
        self.assertEqual(links["21/627"], "https://dserver.bundestag.de/btd/21/006/2100627.pdf")
        self.assertNotIn("20/21", links)

    # Value: protects=each Beschlussempfehlung stands beside its own paper; fails_when=two committees share one line without numbers; why_new=votes 574, 647 and 822 list a committee's and the Vermittlungsausschuss's; seam=build_site.write_vote_pages
    def test_each_recommendation_is_cited_with_its_paper(self) -> None:
        second = "https://dserver.bundestag.de/btd/21/046/2104600.pdf"
        found = written(report_vote(document_numbers=["21/2691", "21/627", "21/4600"]), listed=[
            {"dokumentnummer": "21/4600", "drucksachetyp": "Beschlussempfehlung", "herausgeber": "BT", "titel": "Empfehlung",
             "urheber": ["Vermittlungsausschuss"], "url": second}])["abstimmung-990.html"]
        cited = [element for element in section(found, "unterlagen").select("dd") if "Beschlussempfehlung des" in element.text()]
        self.assertEqual([element.text() for element in cited], [
            "Beschlussempfehlung des Finanzausschusses (Drucksache 21/2691)", "Beschlussempfehlung des Vermittlungsausschusses (Drucksache 21/4600)"])
        self.assertEqual([element.select("a")[0].attrs["href"] for element in cited], ["https://dserver.bundestag.de/btd/21/026/2102691.pdf", second])

    # Value: protects=no EU act stands as a Drucksache; fails_when=the number of a Richtlinie in the listing is printed as one; why_new=votes 677 (96/71) and 856 (76/787); seam=build_site.write_vote_pages
    def test_a_number_that_is_no_drucksache_is_left_out(self) -> None:
        papers = section(page(document_numbers=["21/2691", "20/627", "96/71"]), "unterlagen").text()
        self.assertIn("20/627", papers)
        self.assertNotIn("96/71", papers)

    # Value: protects=a page never says that DIP has no Vorgang where only this site found none; fails_when=the sentence speaks for DIP; why_new=DIP lists Vorgang 235432 for vote 514; seam=build_site.write_vote_pages
    def test_a_vote_without_a_resolved_vorgang_speaks_of_the_site(self) -> None:
        subject = section(page(document_numbers=[], description="Einspruch gemäß Paragraf 39", inverted=None, inversion_source=None,
                               inversion_excerpt=None), "worum-es-geht").text()
        self.assertNotIn("DIP führt", subject)

    # Value: protects=the sentence of each direction stands only where it is true; fails_when=a Vermittlungsausschuss vote speaks of an Antrag, a DIP note is set as a quotation of the chair, or a computed result hides that it is computed; why_new=decided wording (docs/plans/vote-page-states.md a); seam=build_site.write_vote_pages
    def test_what_the_page_says_of_the_other_directions(self) -> None:
        none = {"inverted": None, "inversion_source": None, "inversion_excerpt": None}
        accept = {"inverted": False, "inversion_excerpt": "Der Ausschuss empfiehlt, den Antrag anzunehmen."}
        cases = {
            "chair": ({**accept}, "Der Ausschuss empfahl die Annahme. Ergebnis laut DIP."),
            "DIP": ({**accept, "inversion_source": "bundestag-dip-beschlussfassung", "inversion_excerpt": "Drucksache 18/857: 469:118:2 (Annahme der Vorlage)"}, "Ergebnis laut DIP."),
            "open": ({**none, "result_source": "official"}, "Ob sie empfahl, den Antrag anzunehmen oder abzulehnen, konnten wir nicht eindeutig zuordnen. Ergebnis laut Beschluss auf bundestag.de."),
            "no Antrag": ({**none, "description": "Beschlussempfehlung des Vermittlungsausschusses zu dem Gesetz"}, "Ergebnis laut DIP."),
            "Vorlage": ({**none, "description": "Gesetzentwurf der Bundesregierung", "result_source": "derived"},
                        "Ergebnis aus den Stimmenzahlen berechnet (Ja gegen Nein), kein amtliches Ergebnis eindeutig zugeordnet."),
            "neutral": ({**none, "description": "Einspruch gemäß Paragraf 39"}, "Das verzeichnete Ergebnis lautet: angenommen (laut DIP)."),
        }
        for name, (changes, meaning) in cases.items():
            with self.subTest(name):
                found = page(**changes)
                self.assertEqual(text(found, ".meaning"), meaning)
                self.assertNotIn("gegen den Antrag", section(found, "stimmen").text())
                self.assertEqual(len(section(found, "stimmen").select(".origin")), 2 if name in ("chair", "DIP") else 1)
        dip = page(**cases["DIP"][0])
        self.assertEqual(text(section(dip, "stimmen"), ".excerpt"), "Drucksache 18/857: 469:118:2 (Annahme der Vorlage)")
        self.assertEqual(section(dip, "stimmen").select("blockquote"), [])

    def test_a_failed_recommendation_to_reject_decides_nothing_about_the_antrag(self) -> None:
        found = page(result_raw="rejected", result_source="derived")
        self.assertEqual(text(found, ".verdict"), "Empfehlung abgelehnt")
        self.assertIn("Über den Antrag ist damit nicht entschieden.", text(found, ".meaning"))

    # Value: protects=what DIP or the chair settled on a recommendation to reject, and why a vote has no result; fails_when=an Antrag DIP calls accepted reads as rejected, a result printed on the Antrag is said of the recommendation, or a missing result has no reason; why_new=no stored vote has the first and the last; seam=build_site.write_vote_pages
    def test_the_sentence_on_the_result_of_an_inverted_vote(self) -> None:
        cases = {
            "DIP decides": ({"result_raw": "rejected", "result_source": "dip"}, "Antrag angenommen",
                            "Die Empfehlung wurde abgelehnt, der Antrag wurde angenommen (laut DIP)."),
            "on the Antrag": ({"result_raw": "rejected", "result_scope": "application", "result_source": "official"}, "Antrag abgelehnt",
                              "Ergebnis laut Beschluss auf bundestag.de."),
            "no result": ({"result_raw": None, "result_source": None}, "Ergebnis nicht verfügbar", "Kein Ergebnis verfügbar."),
        }
        for name, (changes, words, sentence) in cases.items():
            with self.subTest(name):
                found = page(**changes)
                self.assertEqual(text(found, ".verdict"), words)
                self.assertTrue(text(found, ".meaning").endswith(sentence), text(found, ".meaning"))

    # Value: protects=a Fraktion that mostly abstained or had no majority stands on neither side; fails_when=it is listed for or against the Antrag, or left out; why_new=the sentence is new; seam=build_site.write_vote_pages
    def test_a_fraktion_without_a_side_is_named_as_such(self) -> None:
        meaning = text(page(people=members(CDU="yyyyy", SPD="aaay", Linke="nny", FDP="yn")), ".meaning")
        self.assertIn("Mehrheitlich für den Antrag: Die Linke. Mehrheitlich gegen den Antrag: CDU/CSU. Mehrheitlich enthalten: SPD. Ohne Mehrheit: FDP.", meaning)

    # Value: protects=the quoted evidence names its own source; fails_when=a title of bundestag.de or DIP stands under the Plenarprotokoll; why_new=10 of the 118 inverted votes rest on a title; seam=build_site.write_vote_pages
    def test_evidence_from_a_title_names_where_the_title_stands(self) -> None:
        for source, origin in (("bundestag-roll-call", "Quelle: bundestag.de, Abstimmung 990, Titel der Abstimmung"), ("bundestag-dip", "Quelle: DIP, Titel der Drucksache")):
            with self.subTest(source):
                sheet = section(page(inversion_source=source, inversion_excerpt=RECOMMENDATION), "stimmen")
                self.assertEqual(sheet.select(".origin")[0].text(), origin)
                self.assertEqual(text(sheet, "blockquote"), RECOMMENDATION)

    # Value: protects=members the list lacks never look like a whole wall, and nobody is said to have voted with their Fraktion on part of the list; fails_when=cards are drawn, the counts vanish, or the page says "Niemand"; why_new=no stored vote has it; seam=build_site.write_vote_pages
    def test_an_incomplete_list_of_members_shows_the_counts_alone(self) -> None:
        found = page(people=members(SPD="yyn"), total={"yes": 3, "no": 1, "abstain": 0, "absent": 0},
                     fractions=[{"name": "SPD", "counts": {"yes": 3, "no": 1, "abstain": 0, "absent": 0}, "total": 4}])
        sheet = section(found, "stimmen")
        self.assertEqual(sheet.select(".cards"), [])
        self.assertEqual(text(sheet, ".wall-head"), "SPD 3 Ja, 1 Nein, 0 Enthaltungen, 0 nicht abgegeben")
        self.assertIn("Einzelstimmen unvollständig", sheet.text())
        self.assertIn("Nicht ermittelbar", section(found, "anders-gestimmt").text())

    # Value: protects=a member never vanishes from a wall that looks whole; fails_when=a group without a row of counts is dropped before the check; why_new=no stored vote has one, the store allows it; seam=render.pages.vote.page
    def test_a_member_whose_group_has_no_counts_breaks_the_wall(self) -> None:
        people = members(SPD="yyn", Linke="n")
        found = page_with(vorgaenge={}, members_only=people[3:], people=people[:3])
        sheet = section(found, "stimmen")
        self.assertEqual(sheet.select(".cards"), [])
        self.assertIn("Einzelstimmen unvollständig", sheet.text())

    # Value: protects=a partly fetched answer of DIP never reads as the whole; fails_when=the known Vorgänge or a quoted Antrag stand without a word on what is missing, or a full answer carries the note; why_new=the Dossier says both, this page did not; seam=render.pages.vote.page
    def test_what_was_not_fetched_is_said_beside_what_is_known(self) -> None:
        known = {"1": {"titel": "Erstes Gesetz", "abstract": "Kurz gesagt."}, "2": {"titel": "Zweiter Antrag", "abstract": None}}
        missing = antrag_text.Passage(number="21/627", drucksache_id="d1", vorgang_id="2", drucksachetyp="Antrag", titel="Privilegien streichen",
                                      urheber=("Fraktion Die Linke",), pdf_url=None, state="not_fetched", forderung=None)
        quoted = missing._replace(number="21/628", state="extracted", forderung=antrag_text.Forderung("Der Bundestag wolle beschließen:", ("1. Forderung",)))
        proceeding, text_gap = "ein weiterer Vorgang", "Antragstext nicht abgerufen"
        for name, options, expected in (
            ("whole", {"passages": [quoted]}, (False, False)),
            ("a Vorgang is missing", {"passages": [quoted], "state": "not_fetched"}, (True, False)),
            ("the missing Vorgang has its own block", {"passages": [quoted], "state": "not_fetched", "vorgaenge": {**known, "3": None}}, (False, False)),
            ("a text is missing", {"passages": [quoted, missing]}, (False, True)),
            ("the metadata are missing", {"passages": [quoted], "metadata_missing": True}, (False, True)),
        ):
            with self.subTest(name):
                subject = section(page_with(**{"vorgaenge": known, **options}), "worum-es-geht")
                self.assertEqual((proceeding in subject.text(), text_gap in subject.text()), expected)
                self.assertIn("1. Forderung", subject.text())
                self.assertNotIn(text_gap, subject.select(".proceeding")[0].text())

    # Value: protects=what a vote is about comes from DIP's abstract, else from the Antrag as a quotation with its author, and a Vorgang without either says so; fails_when=a demand stands without its author and reads as the Bundestag's, the rest of a long one is lost, or one Vorgang takes another's text; why_new=no test read this section; seam=render.pages.vote.page
    def test_what_the_vote_is_about(self) -> None:
        demands = antrag_text.Forderung("Der Bundestag wolle beschließen:", tuple(f"{number}. Forderung {'x' * 400}" for number in range(1, 6)))
        quoted = antrag_text.Passage(number="21/627", drucksache_id="d1", vorgang_id="2", drucksachetyp="Antrag", titel="Privilegien streichen",
                                     urheber=("Fraktion Die Linke", "Fraktion BÜNDNIS 90/DIE GRÜNEN"), pdf_url="https://dserver.bundestag.de/btd/21/006/2100627.pdf",
                                     state="extracted", forderung=demands)
        found = section(page_with(
            vorgaenge={"1": {"titel": "Erstes Gesetz", "abstract": "Kurz gesagt.\n\nZweiter Absatz."}, "2": {"titel": "Zweiter Antrag", "abstract": None},
                       "3": {"titel": "Dritter Bericht", "abstract": None}, "4": None},
            passages=[quoted], co_committees={"1": ["Innenausschuss"], "2": ["Innenausschuss", "Rechtsausschuss"]}), "worum-es-geht")
        first, second, third, fourth = found.select(".proceeding")
        self.assertEqual([block.select("h3")[0].text() for block in (first, second, third, fourth)], ["Erstes Gesetz", "Zweiter Antrag", "Dritter Bericht", "DIP-Vorgang 4"])
        self.assertEqual([paragraph.text() for paragraph in first.select(".prose")[0].select("p")], ["Kurz gesagt.", "Zweiter Absatz."])
        self.assertIn("Quelle: DIP, Vorgang 1", first.text())
        self.assertTrue(first.text().endswith("Mitberatender Ausschuss: Innenausschuss"), first.text())
        self.assertIn("Das fordert der Antrag „Privilegien streichen“ von", second.text())
        self.assertIn("Fraktion Die Linke und Fraktion BÜNDNIS 90/DIE GRÜNEN:", second.text())
        self.assertEqual(second.select(".origin")[0].select("a")[0].attrs["href"], quoted.pdf_url)
        quotation = " ".join(part.text() for part in second.select("blockquote"))
        for demand in demands.demands:
            self.assertEqual(quotation.count(demand), 1)
        self.assertTrue(second.text().endswith("Mitberatende Ausschüsse: Innenausschuss und Rechtsausschuss"), second.text()[-200:])
        self.assertIn("DIP beschreibt diesen Vorgang nicht.", third.text())
        self.assertIn("Dieser Vorgang wurde bei DIP nicht abgerufen.", fourth.text())

    # Value: protects=the ways on from a vote: its Gesetzesvorhaben where that page exists, the Bundestag's report, and the reviewed doubt about its Tagesordnungspunkt; fails_when=a law without a page is linked, a link off bundestag.de gets through, or the review's note is missing; why_new=no test read these rows; seam=render.pages.vote.page
    def test_the_papers_lead_to_the_law_the_report_and_the_review(self) -> None:
        review = SimpleNamespace(position=0, entry=SimpleNamespace(action="flag", top_id="Tagesordnungspunkt 7", top_occurrence=1, heading="Erbschaftsteuer",
                                                                   reviewed_on="2026-11-21", note="Die Sitzungsleitung nennt keine Nummer."))
        report = "https://www.bundestag.de/dokumente/textarchiv/2025/kw51-de-erbschaftsteuer-123456"
        papers = section(page_with(vorgaenge={"1": {"titel": "Erstes Gesetz", "abstract": None}, "2": {"titel": "Ohne Seite", "abstract": None}},
                                   bill_slugs={bill_slug("1")}, reviews=[review], debate_url=report), "unterlagen")
        links = {link.text(): link.attrs["href"] for link in papers.select("a")}
        self.assertEqual(links["Erstes Gesetz"], f"../bills/{bill_slug('1')}.html")
        self.assertNotIn("Ohne Seite", links)
        self.assertEqual(links["Bericht und Debatte"], report)
        self.assertIn("ist nicht sicher geprüft (Prüfung vom 21.11.2026): Die Sitzungsleitung nennt keine Nummer.", papers.text())
        self.assertNotIn("Bericht und Debatte", section(page(debate_url="https://example.org/x"), "unterlagen").text())

    # Value: protects=a page of a vote the store no longer holds goes, and the archive beside it stays; fails_when=the sweep is missing or takes index.html; why_new=new pages; seam=build_site.write_vote_pages
    def test_a_page_of_a_vote_that_left_the_store_is_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            store = _site_store_fixture.build_site_store(output, _site_store_fixture.persistable([entry(report_vote())]))
            (output / "votes").mkdir()
            for name in ("index.html", "abstimmung-1.html"):
                (output / "votes" / name).write_text("alt", encoding="utf-8")
            result = build_site.write_vote_pages(output, store, newest=None, mp_lookup={}, bill_slugs=set())
            self.assertEqual(result, 1)
            self.assertEqual({path.name for path in (output / "votes").iterdir()}, {"index.html", "abstimmung-990.html"})
            self.assertEqual(build_site.write_vote_pages(Path(tmp) / "none", Path(tmp) / "missing.sqlite", newest=None, mp_lookup={}, bill_slugs=set()), 0)


class BuildTests(unittest.TestCase):
    # Value: protects=a build writes the page each row of the archive leads to; fails_when=render_site does not call write_vote_pages, so 750 links lead nowhere; why_new=534 build tests passed without the call; seam=render_site
    def test_a_build_writes_the_page_each_archive_row_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            for name in ("data", "protocols", "bills", "abgeordnete"):
                (output / name).mkdir(parents=True)
            made = entry(report_vote(), report_vote("991"))
            report_path, page_path, slug = build_site.report_paths(output, "21/50")
            store = _site_store_fixture.build_site_store(output, _site_store_fixture.persistable([made]), exclusions=[
                {"document_number": "18/20", "date": "2014-03-13", "reason": "source_defect", "reason_detail": "Die Datei fehlt."}])
            with contextlib.redirect_stderr(io.StringIO()):
                build_site.render_site(output_dir=output, database_path=store, protocols=[made["report"]["protocol"]],
                                       entries=[{**made, "report_path": report_path, "page_path": page_path, "slug": slug}],
                                       abg_mps=[], mp_lookup={}, today=date(2026, 1, 15))
            archive = Page((output / "votes" / "index.html").read_text(encoding="utf-8"))
            # What the list lacks reaches the page of a real build too.
            self.assertIn("Die namentlichen Abstimmungen der Sitzung 21/50 sind noch nicht vollständig abgerufen.", archive.text())
            self.assertIn("Sitzung 18/20 steht nicht im Datenbestand.", archive.text())
            links = {link.attrs["href"] for link in archive.select("a")}
            rows = {target for target in links if target.startswith("abstimmung-")}
            self.assertEqual(rows, {"abstimmung-990.html", "abstimmung-991.html"})
            self.assertEqual(rows, {path.name for path in (output / "votes").glob("abstimmung-*.html")})


def write_browser_fixture(output: Path) -> None:
    """votes/abstimmung-990.html (inverted), -991.html (a Beschlussempfehlung whose direction no source states)
    and -992.html (a Gesetzentwurf), for tests/vote_page_browser_check.js."""
    plain = {"vote_heading": "Bundeswehreinsatz im Südsudan", "inverted": None, "inversion_source": None, "inversion_excerpt": None}
    votes = [report_vote(), report_vote("991", **plain), report_vote("992", **plain, description="Gesetzentwurf der Bundesregierung")]
    store = _site_store_fixture.build_site_store(output, _site_store_fixture.persistable([entry(*votes)]))
    _, lookup = _site_store_fixture.store_people(store)
    static.write(output)
    build_site.write_vote_pages(output, store, newest=Sitting("21/50", "2025-12-19"), mp_lookup=lookup, bill_slugs=set())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--browser-fixture"]:
        write_browser_fixture(Path(sys.argv[2]))
    else:
        unittest.main()
