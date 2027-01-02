"""The components of scripts/render/components/: what each prints, and the input
each refuses because DESIGN.md has no settled form for it (TODOS.md "Apply
DESIGN.md to the site", "States the rules leave open")."""
from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

import _support
from _render_page import Element, parse
from render import common
from render.components import controls, lists, provenance, sitting, speech, tables, votes
from render.components.provenance import Part, Reference
from render.components.votes import Counts, Group, Member, UnsettledVoteState
from render.markup import Html, href

RENDER = _support.SCRIPTS / "render"
PAGE = Reference("bundestag.de, Abstimmung 1009", href("https://www.bundestag.de/a"))
MISSING = provenance.gap("Einzelstimmen fehlen", "Grund")


def member_rows(counts: Counts) -> list[Member]:
    return [
        Member(f"{kind} {number}", kind)
        for kind, count in counts._asdict().items()
        for number in range(count)
    ]


def group(name: str, *numbers: int, printed: Counts | None = None) -> Group:
    counts = Counts(*numbers)
    return Group(name, counts, member_rows(counts), printed=printed)


def wall(groups: list[Group], direction: str | None = "direct", totals: Counts | None = None) -> Html:
    totals = totals or Counts(*(sum(column) for column in zip(*(item.counts for item in groups))))
    return votes.wall(origin=PAGE, total=totals, groups=groups, direction=direction, if_incomplete=MISSING)


class FraktionTests(unittest.TestCase):
    def test_names_the_store_uses_have_a_slug_and_others_have_none(self) -> None:
        rows = {
            "CDU/CSU": "cdu", "AfD": "afd", "SPD": "spd", "BÜNDNIS 90/DIE GRÜNEN": "gruene", "Die Linke": "linke",
            "Gruppe Die Linke": "linke", "FDP": "fdp", "BSW": "bsw", "Gruppe BSW": "bsw",
            "fraktionslos": "none", "Bundesregierung": "none", "Bundesrat": "none", "Deutsche Partei": "none", "": "none", "spd": "none",
        }
        for name, slug in rows.items():
            with self.subTest(name):
                self.assertEqual(common.fraktion_slug(name), slug)

    def test_a_fraktion_colour_stands_beside_the_name_as_a_class(self) -> None:
        for name, slug in (("SPD", "f-spd"), ("Zentrum", "f-none")):
            root = parse(lists.fraktion_name(name))
            self.assertEqual(root.text(hidden=False), name)
            self.assertTrue(root.one(data_component="fraktion").classes >= {slug})


class ProvenanceTests(unittest.TestCase):
    def test_every_part_of_a_slip_opens_with_its_origin(self) -> None:
        other = Reference("abgeordnetenwatch.de")
        root = parse(provenance.slip(Part(PAGE, lists.prose(["Eins"])), Part(other, lists.prose(["Zwei"]))))
        self.assertEqual(root.text(), "Quelle: bundestag.de, Abstimmung 1009 Eins Quelle: abgeordnetenwatch.de Zwei")
        self.assertEqual([link["href"] for link in root.all("a")], ["https://www.bundestag.de/a"])

    def test_a_slip_cannot_be_built_without_an_origin(self) -> None:
        with self.assertRaises(ValueError):
            provenance.slip()
        for origin in (None, "bundestag.de", Reference(""), Reference("  ")):
            with self.subTest(origin=origin), self.assertRaises((TypeError, ValueError)):
                provenance.slip(Part(origin, lists.prose(["Eins"])))

    def test_a_slip_holding_only_its_reference_needs_no_second_line(self) -> None:
        self.assertEqual(parse(provenance.reference_slip(PAGE)).text(), "bundestag.de, Abstimmung 1009")

    def test_the_label_of_an_origin_line_can_name_one_sentence(self) -> None:
        self.assertEqual(parse(provenance.origin_line(PAGE, label="Quelle dieses Satzes")).text(), "Quelle dieses Satzes: bundestag.de, Abstimmung 1009")

    def test_a_beleg_opens_without_script(self) -> None:
        root = parse(provenance.beleg("Plenarprotokoll 21/84, S. 10276 D", provenance.reference_slip(PAGE)))
        self.assertEqual(root.one("details").one("summary").text(), "Plenarprotokoll 21/84, S. 10276 D")

    def test_a_gap_says_what_is_missing_why_and_the_way_back(self) -> None:
        root = parse(provenance.gap("Keine Treffer", "Kein Eintrag passt.", way_back=("Filter aufheben", href("?"))))
        self.assertEqual(root.text(), "Keine Treffer Kein Eintrag passt. Filter aufheben")
        self.assertNotIn("thin", root.one(data_component="gap").classes)
        self.assertIn("thin", parse(provenance.gap("Nicht aktuell", "Grund", thin=True)).one(data_component="gap").classes)
        for title, reason in (("", "Grund"), ("Titel", "")):
            with self.assertRaises(ValueError):
                provenance.gap(title, reason)


    # Value: protects=the ids other pages link, on a Beleg and on a gap | fails_when=a link into a Dossier loses its target | why_new=no component took an id before | why_here=the components' own test
    def test_a_beleg_and_a_gap_keep_the_id_other_pages_link(self) -> None:
        self.assertEqual(parse(provenance.beleg("x", provenance.reference_slip(PAGE), anchor="contribution-1")).one("details")["id"], "contribution-1")
        root = parse(provenance.gap("Protokoll unvollständig", "Grund", anchor="cut-gap-title", body=lists.prose(["Was fehlt"])))
        self.assertEqual((root.one("h2")["id"], root.one("h2").text()), ("cut-gap-title", "Protokoll unvollständig"))
        self.assertEqual(root.text(), "Protokoll unvollständig Grund Was fehlt")
        for markup in (provenance.beleg("x", provenance.reference_slip(PAGE)), MISSING):
            self.assertNotIn(" id=", markup)


def rede(**changes: object) -> Html:
    given = {"origin": PAGE, "fraktion": "SPD", **changes}
    return speech.speech("speech-1-a", "Ada Muster", ["SPD", "S. 1 A"], ["Erster Absatz.", "Zweiter Absatz."], **given)


class SpeechTests(unittest.TestCase):
    # Value: protects=what an opened Rede says and in which order | fails_when=the slip loses its source, a paragraph or the Kurzintervention's note | why_new=the component is new | why_here=the components' own test
    def test_a_rede_opens_to_a_slip_with_source_name_text_and_what_followed(self) -> None:
        after = speech.Contribution("contribution-2", "Kurzintervention", "Bo Beispiel", PAGE, ["Frage."], href("../abgeordnete/2.html"))
        root = parse(rede(contributions=[after], after=Html('<a href="#x">Profil</a>'), before=Html("<p>Zwischenfragen in dieser Rede</p>")))
        rede_ = root.one("details")
        self.assertEqual((rede_["id"], rede_.get("open")), ("speech-1-a", None))
        self.assertIn("f-spd", rede_.classes)
        self.assertEqual([(link["href"], link.text()) for link in root.one(data_component="contribution").all("a")][0], ("../abgeordnete/2.html", "Bo Beispiel"))
        self.assertEqual(rede_.one("summary").text(), "Ada Muster SPD · S. 1 A")
        self.assertEqual(
            root.one(data_component="slip").text(),
            "Quelle: bundestag.de, Abstimmung 1009 Ada Muster Erster Absatz. Zweiter Absatz. "
            "Kurzintervention: Bo Beispiel Nicht als Rede gezählt. Quelle: bundestag.de, Abstimmung 1009 Frage.")
        self.assertEqual(root.one(data_component="contribution")["id"], "contribution-2")
        self.assertNotIn("Profil", root.one(data_component="slip").text())
        self.assertTrue(rede_.text().startswith("Ada Muster SPD · S. 1 A Zwischenfragen in dieser Rede Quelle:"), rede_.text())

    # Value: protects=ADR 0004, an Ansprache is no Rede | fails_when=it gets a Fraktion's colour or loses its kind, role or note | why_new=the component is new | why_here=the components' own test
    def test_an_ansprache_has_its_kind_its_role_and_no_bar(self) -> None:
        markup = rede(fraktion=None, kind="Ansprache", role="Gast")
        root = parse(markup)
        self.assertEqual(root.one(class_="speech-kind").text(), "Ansprache")
        self.assertIn("Ada Muster Gast Nicht als Rede gezählt.", root.one(data_component="slip").text())
        self.assertNotIn("fbar", markup)
        for changes in ({"fraktion": None}, {"kind": "Ansprache"}):
            with self.subTest(changes), self.assertRaises(ValueError):
                rede(**changes)

    # Value: protects=text of a Protokoll stays text | fails_when=a paragraph reaches the page as markup | why_new=asked for by docs/plans/dossier-restyle.md section 7 | why_here=the components' own test
    def test_a_hostile_paragraph_stays_text(self) -> None:
        hostile = "<script>alert(1)</script>"
        root = parse(speech.speech(hostile, hostile, [hostile], [hostile, "x" * 20_000], origin=Reference(hostile), fraktion=hostile,
                                   contributions=[speech.Contribution(hostile, hostile, hostile, PAGE, [hostile])]))
        self.assertEqual(root.all("script"), [])
        self.assertEqual(root.all(class_="speech-text")[0].all("p")[0].text(), hostile)

    # Value: protects=the list of speakers | fails_when=a row loses name, Fraktion, page or target, or an Ansprache gets a bar | why_new=the component is new | why_here=the components' own test
    def test_a_speaker_row_is_one_link_with_name_fraktion_and_page(self) -> None:
        root = parse(speech.speakers([
            speech.SpeakerRow("Ada Muster", "SPD", "S. 1 A", href("#speech-1-a"), "SPD"),
            speech.SpeakerRow("Bo Beispiel", "Ansprache", "S. 2 B", href("#ansprache-2"), None),
        ]))
        self.assertEqual([(link["href"], link.text()) for link in root.all("a")], [("#speech-1-a", "Ada Muster SPD S. 1 A"), ("#ansprache-2", "Bo Beispiel Ansprache S. 2 B")])
        self.assertEqual([len(row.all(class_="fbar")) for row in root.all("li")], [1, 0])
        self.assertEqual([link.classes for link in root.all("a")], [{"speaker", "f-spd"}, {"speaker"}])


class SittingTests(unittest.TestCase):
    # Value: protects=an Antrag's title never stands without what it was on for | fails_when=the ranking drops the context, the share or the order | why_new=the component is new | why_here=the components' own test
    def test_the_ranking_keeps_order_context_and_share(self) -> None:
        row = sitting.Ranked("TOP 5", "Antrag der Beispielfraktion", "Beratung", href("#top-5"), 12, "12 Reden, 25 %")
        root = parse(sitting.ranking([row, row._replace(label="", title="Fragestunde", context="", count=0)], of=48))
        self.assertEqual([item.text() for item in root.all("li")], ["TOP 5 Antrag der Beispielfraktion Beratung 12 Reden, 25 %", "Fragestunde 12 Reden, 25 %"])
        self.assertEqual([line["style"] for line in root.all("i")], ["--n:12;--of:48", "--n:0;--of:48"])
        self.assertEqual([link["href"] for link in root.all("a")], ["#top-5", "#top-5"])
        for count, of in ((49, 48), (-1, 48), (0, 0)):
            with self.subTest(count=count, of=of), self.assertRaises(ValueError):
                sitting.ranking([row._replace(count=count)], of=of)

    # Value: protects=every Drucksache visible, none a false target | fails_when=one is folded away or an unlinked number looks like a link | why_new=the component is new | why_here=the components' own test
    def test_every_drucksache_stands_in_the_grid(self) -> None:
        items = [(f"21/{number}", href("https://dserver.bundestag.de/x.pdf") if number % 2 else None) for number in range(21)] + [("BR-Drs. 256/1/26", None)]
        root = parse(sitting.papers(items))
        self.assertEqual([item.text() for item in root.all("li")], [label for label, _ in items])
        self.assertEqual([(link["href"], link.text()) for link in root.all("a")], [("https://dserver.bundestag.de/x.pdf", f"21/{number}") for number in range(1, 21, 2)])
        self.assertEqual([item.text() for item in root.all("li", class_="wide")], ["BR-Drs. 256/1/26"])

    def test_an_item_keeps_its_id_only_where_it_has_one(self) -> None:
        self.assertEqual(parse(sitting.item("x", lists.lead("y"), anchor="top-1")).one("section")["id"], "top-1")
        self.assertNotIn(" id=", sitting.item("x"))


class StripTests(unittest.TestCase):
    def segments(self, root: Element) -> dict[str, str]:
        return {next(iter(item.classes)): item["style"] for item in root.one(class_="strip").all("i")}

    def test_segments_and_counts(self) -> None:
        root = parse(votes.strip(Counts(1382, 214, 3, 35), direction="direct"))
        self.assertEqual(self.segments(root), {"v-ja": "--n:1382", "v-nein": "--n:214", "v-enth": "--n:3", "v-abs": "--n:35"})
        self.assertEqual(root.text(hidden=False), "1.382 Ja, 214 Nein, 3 Enthaltungen, 35 nicht abgegeben")

    def test_a_kind_without_votes_draws_nothing_but_prints_its_count(self) -> None:
        root = parse(votes.strip(Counts(630, 0, 0, 0), direction="direct"))
        self.assertEqual(list(self.segments(root)), ["v-ja"])
        self.assertEqual(root.text(hidden=False), "630 Ja, 0 Nein, 0 Enthaltungen, 0 nicht abgegeben")

    def test_one_vote_of_736_draws_a_segment(self) -> None:
        root = parse(votes.strip(Counts(735, 0, 1, 0), direction="direct"))
        self.assertEqual(self.segments(root), {"v-ja": "--n:735", "v-enth": "--n:1"})
        self.assertIn("1 Enthaltung,", root.text(hidden=False))

    def test_an_inverted_vote_keeps_its_colours_and_changes_its_words(self) -> None:
        direct, inverted = (parse(votes.strip(Counts(3, 2, 1, 0), direction=value)) for value in ("direct", "inverted"))
        self.assertEqual(self.segments(direct), self.segments(inverted))
        self.assertNotIn("heißt hier", direct.text())
        self.assertTrue(inverted.text().endswith("Ja heißt hier: gegen den Antrag."))


class UnsettledStateTests(unittest.TestCase):
    """A state the owner has not settled stops the build instead of being drawn."""

    def assert_unsettled(self, build, *arguments: object, **named: object) -> None:
        with self.assertRaisesRegex(UnsettledVoteState, 'TODOS.md "Apply DESIGN.md to the site"'):
            build(*arguments, **named)

    def test_a_missing_count(self) -> None:
        for position in range(4):
            numbers: list[int | None] = [1, 2, 3, 4]
            numbers[position] = None
            counts = Counts(*numbers)
            self.assert_unsettled(votes.strip, counts, direction="direct")
            self.assert_unsettled(votes.totals, counts)
            self.assert_unsettled(wall, [Group("SPD", counts, [])], totals=Counts(1, 2, 3, 4))
            self.assert_unsettled(wall, [group("SPD", 1, 2, 3, 4)], totals=counts)
            self.assert_unsettled(wall, [group("SPD", 1, 2, 3, 4, printed=counts)])

    def test_an_unknown_direction(self) -> None:
        self.assert_unsettled(votes.strip, Counts(1, 1, 0, 0), direction=None)
        self.assert_unsettled(votes.key, None)
        self.assert_unsettled(wall, [group("SPD", 1, 1, 0, 0)], direction=None)

    def test_an_unknown_member_vote(self) -> None:
        for value in ("unknown", None, ""):
            rows = [Member("A", "yes"), Member("B", value)]
            self.assert_unsettled(wall, [Group("SPD", Counts(2, 0, 0, 0), rows)])

    def test_a_missing_outcome(self) -> None:
        self.assert_unsettled(lists.outcome_word, None)
        self.assertEqual(parse(lists.outcome_word("Antrag: Abgelehnt")).text(), "Antrag: Abgelehnt")

    def test_a_wrong_value_is_a_mistake_and_not_an_open_state(self) -> None:
        for counts in (Counts(-1, 0, 0, 0), Counts(True, 0, 0, 0), Counts(1.0, 0, 0, 0)):
            with self.subTest(counts), self.assertRaises((TypeError, ValueError)) as caught:
                votes.strip(counts, direction="direct")
            self.assertNotIsInstance(caught.exception, UnsettledVoteState)
        for direction in ("yes", True, 1, 0):
            with self.subTest(direction), self.assertRaises(ValueError) as caught:
                votes.strip(Counts(1, 0, 0, 0), direction=direction)
            self.assertNotIsInstance(caught.exception, UnsettledVoteState)


class KeyTests(unittest.TestCase):
    BALLOTS = "Blau, Rot und Weiß sind die Farben der Stimmkarten im Bundestag."

    def test_on_a_slip(self) -> None:
        text = parse(votes.key("direct")).text(hidden=False)
        self.assertEqual(text, f"Ja Nein Enthaltung nicht abgegeben Eine Karte steht für ein Mitglied. {self.BALLOTS}")

    def test_on_an_inverted_vote_the_word_for_ja_changes(self) -> None:
        self.assertTrue(parse(votes.key("inverted")).text(hidden=False).startswith("Ja (hier: gegen den Antrag) Nein Enthaltung"))

    def test_above_a_list_no_card_stands_for_a_member(self) -> None:
        self.assertEqual(parse(votes.list_key()).text(hidden=False), f"Ja Nein Enthaltung nicht abgegeben {self.BALLOTS}")


class WallTests(unittest.TestCase):
    def cards(self, row: Element) -> list[str]:
        found = row.all(class_="cards")
        return [next(iter(card.classes)) for card in found[0].all("i")] if found else []

    def test_one_card_per_member_in_the_order_of_the_ballots(self) -> None:
        groups = [group("CDU/CSU", 3, 1, 1, 2), group("fraktionslos", 0, 1, 0, 0)]
        groups[0] = groups[0]._replace(members=list(reversed(groups[0].members)))
        root = parse(wall(groups))
        rows = root.all(class_="wall-row")
        self.assertEqual(self.cards(rows[0]), ["v-ja"] * 3 + ["v-nein", "v-enth"] + ["v-abs"] * 2)
        self.assertEqual(self.cards(rows[1]), ["v-nein"])
        self.assertEqual(rows[0].text(hidden=False), "CDU/CSU 3 Ja, 1 Nein, 1 Enthaltung, 2 nicht abgegeben")

    def test_slip_opens_with_origin_then_totals_rows_key_and_the_names(self) -> None:
        text = parse(wall([group("SPD", 1, 2, 0, 0)])).one(data_component="slip").text(hidden=False)
        order = ["Quelle: bundestag.de, Abstimmung 1009", "1 Ja 2 Nein 0 Enthaltungen 0 nicht abgegeben", "SPD 1 Ja, 2 Nein", "Eine Karte steht", "SPD: alle 3 Stimmen als Text"]
        positions = [text.find(part) for part in order]
        self.assertNotIn(-1, positions)
        self.assertEqual(positions, sorted(positions))

    def test_every_member_is_named_as_text_under_their_vote(self) -> None:
        root = parse(wall([group("SPD", 2, 1, 0, 1), group("FDP", 1, 0, 0, 0)]))
        first, second = root.all("details")
        self.assertEqual(first.text(), "SPD: alle 4 Stimmen als Text Ja: 2 yes 0 yes 1 Nein: 1 no 0 nicht abgegeben: 1 absent 0")
        self.assertEqual(second.one("summary").text(), "FDP: 1 Stimme als Text")

    def test_one_group_that_does_not_add_up_takes_every_card_away(self) -> None:
        whole = group("SPD", 2, 1, 0, 0)
        short = whole._replace(name="FDP", members=whole.members[:-1])
        swapped = whole._replace(name="FDP", members=[Member("A", "no"), Member("B", "no"), Member("C", "yes")])
        for broken in (short, swapped, whole._replace(name="FDP", members=[])):
            root = parse(wall([whole, broken]))
            self.assertEqual(root.all(class_="cards"), [])
            self.assertEqual(root.all("details"), [])
            slip = root.one(data_component="slip")
            self.assertEqual([row.text() for row in slip.all(class_="wall-row")], [
                "SPD 2 Ja, 1 Nein, 0 Enthaltungen, 0 nicht abgegeben", "FDP 2 Ja, 1 Nein, 0 Enthaltungen, 0 nicht abgegeben",
            ])
            self.assertNotIn("Eine Karte", slip.text())
            # The gap follows the slip, on the ground: it is not from the source.
            self.assertEqual(slip.all(data_component="gap"), [])
            self.assertTrue(root.text().endswith("Einzelstimmen fehlen Grund"))

    def test_groups_that_miss_a_vote_of_the_total_take_the_cards_away(self) -> None:
        root = parse(wall([group("SPD", 2, 1, 0, 0)], totals=Counts(3, 1, 0, 0)))
        self.assertEqual(root.all(class_="cards"), [])
        root.one(data_component="gap")

    def test_the_inverted_words_survive_a_missing_wall(self) -> None:
        broken = Group("SPD", Counts(1, 0, 0, 0), [])
        self.assertIn("Ja (hier: gegen den Antrag)", parse(wall([broken], direction="inverted")).text())

    def test_a_refiled_count_gives_both_numbers_and_the_source(self) -> None:
        # One Stimme moved from the Gruppe, which is left with nobody, to fraktionslos.
        root = parse(wall([
            group("fraktionslos", 0, 2, 0, 0, printed=Counts(0, 1, 0, 0)),
            group("Gruppe BSW", 0, 0, 0, 0, printed=Counts(0, 1, 0, 0)),
            group("SPD", 1, 0, 0, 0, printed=Counts(1, 0, 0, 0)),
        ]))
        texts = [row.text(hidden=False) for row in root.all(class_="wall-row")]
        self.assertIn("0 Ja, 2 Nein, 0 Enthaltungen, 0 nicht abgegeben", texts[0])
        self.assertIn("0 Ja, 0 Nein, 0 Enthaltungen, 0 nicht abgegeben", texts[1])
        for text in texts[:2]:
            self.assertIn("MdB-Stammdaten", text)
            self.assertIn("0 Ja, 1 Nein, 0 Enthaltungen, 0 nicht abgegeben", text.split("MdB-Stammdaten")[1])
        # Nothing moved in this row, so it stands as printed.
        self.assertNotIn("MdB-Stammdaten", texts[2])
        self.assertEqual(self.cards(root.all(class_="wall-row")[1]), [])
        self.assertEqual([item.one("summary").text() for item in root.all("details")], ["fraktionslos: alle 2 Stimmen als Text", "SPD: 1 Stimme als Text"])

    def test_names_as_text_refuse_an_incomplete_group(self) -> None:
        with self.assertRaises(ValueError):
            votes.wall_text([Group("SPD", Counts(2, 0, 0, 0), [Member("A", "yes")])])


class CastVoteTests(unittest.TestCase):
    def test_one_stimme_is_a_mark_and_its_word(self) -> None:
        for kind, mark, word in (("yes", "v-ja", "Ja"), ("no", "v-nein", "Nein"), ("abstain", "v-enth", "Enthaltung"), ("absent", "v-abs", "nicht abgegeben")):
            with self.subTest(kind):
                cast = parse(votes.cast(kind)).one(data_component="cast")
                self.assertEqual(cast.text(hidden=False), word)
                self.assertEqual(cast.one("i")["aria-hidden"], "true")
                self.assertLessEqual({mark}, cast.one("i").classes)
        with self.assertRaises(ValueError):
            votes.cast("ja")


class ListTests(unittest.TestCase):
    def test_a_row_starts_with_its_date(self) -> None:
        root = parse(lists.rows([
            lists.Row("2026-11-13", "Titel", href("a.html"), details=lists.outcome_word("Angenommen")),
            lists.Row("2026-11-12", "Ohne Seite"),
        ]))
        first, second = root.one(data_component="rows").all("li")
        self.assertEqual(first.text(), "13.11.2026 Titel Angenommen")
        self.assertEqual(first.one("time")["datetime"], "2026-11-13")
        self.assertEqual(first.one("a").text(), "Titel")
        self.assertEqual(second.all("a"), [])
        with self.assertRaises(ValueError):
            lists.rows([lists.Row("13.11.2026", "Titel")])

    def test_a_row_title_is_a_heading_below_the_heading_of_its_group(self) -> None:
        items = [lists.Row("2026-06-12", "Mit Ziel", href("a.html")), lists.Row(None, "Ohne Ziel")]
        for level, tag in ((3, "h3"), (4, "h4")):
            with self.subTest(level):
                titles = parse(lists.rows(items, level=level)).all(tag)
                self.assertEqual([title.text() for title in titles], ["Mit Ziel", "Ohne Ziel"])
                self.assertEqual([link["href"] for link in titles[0].all("a")], ["a.html"])
        self.assertEqual(len(parse(lists.rows(items)).all("h3")), 2)

    def test_a_list_says_that_it_is_one(self) -> None:
        # Safari drops a list whose bullets are hidden, unless its role is named.
        self.assertEqual(parse(lists.rows([lists.Row(None, "Titel")])).one("ul")["role"], "list")

    def test_figures_name_what_they_count(self) -> None:
        root = parse(lists.figures([("Reden", 1234, href("#reden")), ("Fraktionen", 5, None)])).one("dl")
        self.assertEqual([(item.one("dt").text(), item.one("dd").text()) for item in root.all("div")], [("Reden", "1.234"), ("Fraktionen", "5")])
        self.assertEqual([link["href"] for link in root.all("a")], ["#reden"])

    def test_a_folded_group_says_what_it_holds_and_opens_only_on_request(self) -> None:
        for is_open in (True, False):
            group = parse(lists.folded_group("20. Wahlperiode · 3 Reden", lists.lead("Inhalt"), is_open=is_open)).one("details")
            self.assertEqual(group.one("summary").one("h3").text(), "20. Wahlperiode · 3 Reden")
            self.assertEqual("open" in group.attributes, is_open)
        section = parse(lists.folded_group("Frühere", lists.lead("x"), level=2, data={"id": "fruehere"})).one("details")
        self.assertEqual((section["id"], section.one("h2").text()), ("fruehere", "Frühere"))

    def test_a_long_official_title_is_set_smaller_and_clamps_in_lists_only(self) -> None:
        for length, long in ((140, False), (141, True)):
            for clamp in (False, True):
                with self.subTest(length=length, clamp=clamp):
                    title = parse(lists.official_title("x" * length, clamp=clamp)).one(data_component="title")
                    self.assertEqual("long" in title.classes, long)
                    self.assertEqual("clamp" in title.classes, clamp)
                    self.assertEqual(title.text(), "x" * length)
        row = parse(lists.rows([lists.Row("2026-11-13", "x" * 200)]))
        self.assertIn("clamp", row.one(data_component="title").classes)

    def test_tally_counts_in_ticks_and_in_words(self) -> None:
        rows = (
            (0, 1, 0, "SPD 0 Reden"), (1, 1, 1, "SPD 1 Rede"), (12, 1, 12, "SPD 12 Reden"),
            (1230, 10, 123, "SPD 1.230 Reden ein Strich je angefangene 10 Reden"), (21, 10, 3, "SPD 21 Reden ein Strich je angefangene 10 Reden"),
        )
        for count, scale, ticks, text in rows:
            with self.subTest(count=count, scale=scale):
                root = parse(lists.tally("SPD", count, "Rede", "Reden", scale=scale))
                self.assertEqual(len(root.all("i")) - 1, ticks)  # one bar stands beside the name
                self.assertEqual(root.text(hidden=False), text)
        for count in (-1, None, True):
            with self.assertRaises((TypeError, ValueError)):
                lists.tally("SPD", count, "Rede", "Reden")

    def test_share_line_draws_the_value_it_prints(self) -> None:
        root = parse(lists.share_line("TOP 5", 12, 48, "12 von 48 Reden"))
        self.assertEqual(root.one("i")["style"], "--n:12;--of:48")
        self.assertEqual(root.text(hidden=False), "TOP 5 12 von 48 Reden")
        self.assertIn("f-spd", parse(lists.share_line("SPD", 1, 2, "1 von 2", fraktion=True)).one(data_component="share").classes)
        for value, of in ((1, 0), (3, 2), (-1, 2)):
            with self.subTest(value=value, of=of), self.assertRaises(ValueError):
                lists.share_line("x", value, of, "x")

    def test_small_parts(self) -> None:
        self.assertEqual(parse(lists.period_heading("November 2026")).one("h2").text(), "November 2026")
        self.assertEqual(parse(lists.tag_list("Politikfelder", ["Verkehr", "Umwelt"])).text(), "Politikfelder: Verkehr, Umwelt")
        self.assertEqual(parse(lists.fact_list([("Wahlkreis", "Berlin-Mitte"), ("Sitzungen", 12)])).text(), "Wahlkreis Berlin-Mitte Sitzungen 12")
        self.assertEqual(len(parse(lists.prose(["Eins.", "Zwei."])).all("p")), 2)

    # Value: protects=a row of one fact holds it beside the date, and says it after the title for whoever moves by headings;
    #   fails_when=a person's Stimme takes a line of its own again, or is read out before the vote it belongs to; why_new=Row.mark; seam=rows
    def test_a_row_of_one_fact_carries_it_as_a_mark(self) -> None:
        marked, plain = parse(lists.rows([
            lists.Row("2026-11-13", "Titel", href("#a"), mark=votes.cast("yes")), lists.Row("2026-11-12", "Titel")])).all("li")
        self.assertEqual(marked.text(), "13.11.2026 Titel Ja")
        self.assertEqual((marked.classes, plain.classes), ({"vrow", "marked"}, {"vrow"}))
        self.assertEqual(marked.one("div", class_="mark").text(), "Ja")

    # Value: protects=each list of a page is counted by itself, with the way to it; fails_when=an empty list drops out of the line, or its
    #   number cannot be found by the script; why_new=the Abgeordnete page counted three lists as one; seam=group_counts
    def test_group_counts_name_every_list(self) -> None:
        root = parse(lists.group_counts([
            lists.GroupCount("Eins", 1234, data={"data-count-of": "a"}), lists.GroupCount("Zwei", 0, href("#zwei"))]))
        self.assertEqual(root.text(), "Eins: 1.234 · Zwei: 0")
        self.assertEqual([(link["href"], link.text()) for link in root.all("a")], [("#zwei", "Zwei: 0")])
        self.assertEqual(root.one("b", data_count_of="a").text(), "1.234")
        self.assertEqual(root.one(data_component="group-counts")["aria-live"], "polite")

    def test_result_count_is_announced(self) -> None:
        for count, text in ((0, "0 Abstimmungen"), (1, "1 Abstimmung"), (1234, "1.234 Abstimmungen")):
            root = parse(lists.result_count(count, "Abstimmung", "Abstimmungen"))
            self.assertEqual(root.text(), text)
            self.assertEqual(root.one(data_component="result-count")["aria-live"], "polite")


class TextPageTests(unittest.TestCase):
    """The parts of a long text page (DESIGN.md Long text pages)."""

    def test_a_list_stands_between_paragraphs_and_keeps_its_place(self) -> None:
        body = parse(lists.prose(["Vorher:", lists.Bullets(["eins", "zwei"]), "Nachher."])).one(data_component="prose")
        self.assertEqual([(child.tag, child.text()) for child in body.children], [("p", "Vorher:"), ("ul", "eins zwei"), ("p", "Nachher.")])
        self.assertEqual([item.text() for item in body.one("ul").all("li")], ["eins", "zwei"])

    def test_a_section_can_be_linked_and_a_contents_list_links_it(self) -> None:
        section = parse(lists.section("Wer <fragt>", ["Text"], anchor="wer")).one("section")
        self.assertEqual((section["id"], section.one("h2").text(), section.one("p").text()), ("wer", "Wer <fragt>", "Text"))
        self.assertNotIn("id", parse(lists.section("x", ["y"])).one("section").attributes)
        self.assertEqual(parse(lists.section("x", ["y"])).all(data_component="legal-basis"), [])
        contents = parse(lists.contents([("Wer <fragt>", href("#wer")), ("Wann", href("#wann"))])).one(data_component="contents")
        self.assertEqual([(link["href"], link.text()) for link in contents.all("a")], [("#wer", "Wer <fragt>"), ("#wann", "Wann")])
        self.assertEqual(contents["role"], "list")  # Safari drops the list otherwise, once its bullets are hidden

    def test_a_section_holds_blocks_after_its_paragraphs(self) -> None:
        block = lists.fact_list([("Wahlkreis", "Berlin-Mitte")])
        section = parse(lists.section("x", ["y"], blocks=[block, block], basis=[PAGE])).one("section")
        self.assertEqual([child["data-component"] for child in section.children[1:]], ["prose", "facts", "facts", "legal-basis"])
        bare = parse(lists.section("x", [], blocks=[block])).one("section")
        self.assertEqual([child["data-component"] for child in bare.children[1:]], ["facts"])  # no empty .prose
        self.assertEqual(
            lists.section("x", ["y"], anchor="z"),
            '<section class="text" id="z" data-component="section"><h2>x</h2><div class="prose" data-component="prose"><p>y</p></div></section>')

    def test_a_subsection_is_a_heading_one_level_down_with_its_source_link_last(self) -> None:
        plain = parse(lists.subsection("Was <zählt>", ["Eins", "Zwei"])).one("section")
        self.assertEqual((plain.one("h3").text(), [text.text() for text in plain.all("p")], plain.all("a")), ("Was <zählt>", ["Eins", "Zwei"], []))
        self.assertNotIn("id", plain.attributes)
        linked = parse(lists.subsection("x", ["y"], anchor="z", link=("Zur <Quelle>", href("https://example.org/")))).one("section")
        self.assertEqual(linked["id"], "z")
        last = linked.one(data_component="prose").children[-1]
        self.assertEqual((last.tag, last.text(), last.one("a")["href"]), ("p", "Zur <Quelle>", "https://example.org/"))

    def test_a_legal_basis_names_every_reference(self) -> None:
        line = parse(provenance.legal_basis([PAGE, Reference("§ 1 Beispielordnung")])).one(data_component="legal-basis")
        self.assertEqual(line.text(), f"Rechtsgrundlage: {PAGE.text} · § 1 Beispielordnung")
        self.assertEqual([link.text() for link in line.all("a")], [PAGE.text])
        with self.assertRaises(ValueError):
            provenance.legal_basis([])


class TableTests(unittest.TestCase):
    COLUMNS = [tables.Column("Fraktion"), tables.Column("Reden", numeric=True)]

    def test_headers_rows_and_numbers(self) -> None:
        root = parse(tables.data_table("Reden je Fraktion", self.COLUMNS, [("SPD", 1234), ("FDP", 0)]))
        table = root.one("table")
        self.assertEqual(table.one("caption").text(), "Reden je Fraktion")
        self.assertEqual([cell.text() for cell in table.all("th", scope="col")], ["Fraktion", "Reden"])
        self.assertEqual([cell.text() for cell in table.all("th", scope="row")], ["SPD", "FDP"])
        self.assertEqual([cell.text() for cell in table.all("td")], ["1.234", "0"])
        self.assertTrue(all("num" in cell.classes for cell in table.all("td")))
        self.assertEqual(root.all(role="region"), [])

    def test_a_column_a_phone_can_spare_moves_under_the_name_of_its_row(self) -> None:
        columns = [tables.Column("Name"), tables.Column("Fraktion", spare=True), tables.Column("Reden", numeric=True)]
        table = parse(tables.data_table("Liste", columns, [tables.TableRow(("Ada", "SPD", 3), {"data-party": "SPD"})])).one("table")
        self.assertIn("spare", table.all("th", scope="col")[1].classes)
        self.assertEqual([cell.text() for cell in table.all("td", class_="spare")], ["SPD"])
        self.assertEqual([part.text() for part in table.one("th", scope="row").all(class_="spare-line")], ["SPD"])
        self.assertEqual(table.one("tr", data_party="SPD").one("th").text(), "Ada SPD")

    def test_a_wide_table_scrolls_in_a_named_focusable_region(self) -> None:
        region = parse(tables.data_table("Reden", self.COLUMNS, [("SPD", 1)], wide=True)).one(role="region")
        self.assertEqual((region["aria-label"], region["tabindex"]), ("Reden", "0"))
        region.one("table")

    def test_a_row_that_does_not_fit_or_holds_no_value_is_refused(self) -> None:
        for row in (("SPD",), ("SPD", 1, 2), ("SPD", None), (None, 1)):
            with self.subTest(row), self.assertRaises((TypeError, ValueError)):
                tables.data_table("Reden", self.COLUMNS, [row])


class ControlTests(unittest.TestCase):
    def test_a_search_field_has_a_visible_name(self) -> None:
        field = parse(controls.search_field("Nach Name suchen", "name", data={"data-mp-search": True})).one("label")
        self.assertEqual(field.text(), "Nach Name suchen")
        self.assertEqual((field.one("input")["type"], field.one("input")["name"]), ("search", "name"))
        self.assertIn("data-mp-search", field.one("input").attributes)

    def test_button_states(self) -> None:
        plain = parse(controls.button("Alle")).one("button")
        self.assertEqual((plain["type"], plain.get("aria-pressed"), plain.get("disabled")), ("button", None, None))
        self.assertEqual(parse(controls.button("Alle", pressed=True)).one("button")["aria-pressed"], "true")
        self.assertEqual(parse(controls.button("Alle", pressed=False)).one("button")["aria-pressed"], "false")
        self.assertEqual(parse(controls.button("Alle", disabled=True)).one("button")["disabled"], "")
        self.assertIn("primary", parse(controls.button("Laden", primary=True)).one("button").classes)
        self.assertEqual(parse(controls.button("SPD", data={"data-filter": "spd"})).one("button")["data-filter"], "spd")

    def test_a_row_of_buttons_has_a_visible_name(self) -> None:
        root = parse(controls.button_row("Ergebnis", [controls.button("Alle"), controls.button("Angenommen")]))
        self.assertEqual(root.one("fieldset").one("legend").text(), "Ergebnis")
        self.assertEqual(len(root.all("button")), 2)

    def test_fields_carry_their_label(self) -> None:
        select = parse(controls.select_field("Politikfeld", "politikfeld", [("", "Alle"), ("verkehr", "Verkehr")], selected="verkehr"))
        self.assertIn("Politikfeld", select.one("label").text())
        self.assertEqual([option.text() for option in select.all("option", selected="")], ["Verkehr"])
        self.assertEqual(select.one("label").one("select")["name"], "politikfeld")
        text = parse(controls.text_field("Name", "q", value='a"b')).one("label")
        self.assertEqual(text.one("input")["value"], 'a"b')
        self.assertNotIn("placeholder", text.one("input").attributes)
        with self.assertRaises(ValueError):
            controls.select_field("Politikfeld", "politikfeld", [("", "Alle")], selected="verkehr")


def examples() -> dict[str, Html]:
    """One result per component and variant."""
    full, counts = [group("SPD", 2, 1, 1, 1), group("Gruppe BSW", 0, 0, 0, 0, printed=Counts(1, 0, 0, 0))], Counts(2, 1, 1, 1)
    return {
        "slip": provenance.slip(Part(PAGE, lists.prose(["x"]))), "reference slip": provenance.reference_slip(PAGE),
        "origin": provenance.origin_line(PAGE), "origin in two forms": provenance.origin_line(PAGE, PAGE), "source line": provenance.source_line(provenance.reference_slip(PAGE)),
        "beleg": provenance.beleg("x", provenance.reference_slip(PAGE)), "gap": MISSING,
        "gap with a way back": provenance.gap("x", "y", way_back=("z", href("?"))), "thin gap": provenance.gap("x", "y", thin=True),
        "beleg with an id": provenance.beleg("x", provenance.reference_slip(PAGE), anchor="y"), "gap with an id": provenance.gap("x", "y", anchor="z", body=lists.prose(["a"])),
        "speakers": speech.speakers([speech.SpeakerRow("x", "SPD", "y", href("#z"), "SPD")]),
        "speech": rede(contributions=[speech.Contribution("x", "y", "z", PAGE, ["a"])], after=Html('<a href="#x">y</a>')),
        "ansprache": rede(fraktion=None, kind="Ansprache", role="x"),
        "ranking": sitting.ranking([sitting.Ranked("x", "y", "z", href("#a"), 1, "b")], of=2),
        "papers": sitting.papers([("21/1", href("#x")), ("BR-Drs. 256/1/26", None)]), "item": sitting.item("x", lists.lead("y"), anchor="z"),
        "strip": votes.strip(counts, direction="inverted"), "totals": votes.totals(counts), "key": votes.key("inverted"),
        "list key": votes.list_key(), "wall": wall(full, direction="inverted"), "wall text": votes.wall_text(full),
        "incomplete wall": wall([Group("SPD", counts, [])]),
        "rows": lists.rows([lists.Row("2026-11-13", "x" * 141, href("a"), details=votes.strip(counts, direction="direct"))]),
        "title": lists.official_title("x", clamp=False), "period": lists.period_heading("x"), "fraktion": lists.fraktion_name("SPD", large=True),
        "tally": lists.tally("SPD", 12, "Rede", "Reden", scale=10), "share": lists.share_line("x", 1, 2, "x"),
        "share of a Fraktion": lists.share_line("SPD", 1, 2, "x", fraktion=True), "outcome": lists.outcome_word("x"),
        "group counts": lists.group_counts([lists.GroupCount("x", 1, href("#y"))]), "quiet group": lists.folded_group("x", lists.lead("y"), quiet=True),
        "tags": lists.tag_list("x", ["y"]), "result count": lists.result_count(1, "x", "y"), "facts": lists.fact_list([("x", "y")]),
        "prose": lists.prose(["x"]), "prose with a list": lists.prose(["x", lists.Bullets(["y"])]), "contents": lists.contents([("x", href("#y"))]),
        "figures": lists.figures([("x", 1, href("#y"))]), "folded group": lists.folded_group("x", lists.lead("y")), "cast": votes.cast("yes"),
        "section": lists.section("x", ["y"], basis=[PAGE], anchor="z"), "subsection": lists.subsection("x", ["y"], anchor="z", link=("a", href("#b"))),
        "section with blocks": lists.section("x", ["y"], blocks=[lists.subsection("x", ["y"])]), "lead": lists.lead("x"), "legal basis": provenance.legal_basis([PAGE, PAGE]), "table": tables.data_table("x", TableTests.COLUMNS, [("SPD", 1)]),
        "wide table": tables.data_table("x", TableTests.COLUMNS, [("SPD", 1)], wide=True),
        "button": controls.button("x"), "primary button": controls.button("x", primary=True),
        "button row": controls.button_row("x", [controls.button("y", pressed=True)]),
        "select": controls.select_field("x", "y", [("", "z")]), "text field": controls.text_field("x", "y"), "search field": controls.search_field("x", "y"),
        "table with a spare column": tables.data_table("x", [tables.Column("a"), tables.Column("b", spare=True)], [("c", "d")]),
    }


def emitted_classes(markup: str) -> set[str]:
    return set().union(*(element.classes for element in parse(markup).walk()))


class SharedRuleTests(unittest.TestCase):
    def test_every_component_returns_html_with_its_name_on_the_root(self) -> None:
        for name, markup in examples().items():
            with self.subTest(name):
                self.assertIsInstance(markup, Html)
                root = parse(markup)
                self.assertTrue(next(child for child in root.children if isinstance(child, Element)).get("data-component"))

    def test_every_class_has_a_rule_in_the_stylesheet(self) -> None:
        from render import shell

        css = re.sub(r"/\*.*?\*/", "", (RENDER / "assets" / "site.css").read_text(encoding="utf-8"), flags=re.S)
        styled = set(re.findall(r"\.([a-zA-Z][\w-]*)", re.sub(r"url\([^)]*\)", "", css)))
        page = shell.page(
            title="x", heading="x", body=MISSING, data_note="x", back=("x", "index.html"), stand=shell.stand_line(None),
        )
        for name, markup in {**examples(), "page": page}.items():
            with self.subTest(name):
                self.assertEqual(emitted_classes(markup) - styled, set())

    def test_marks_are_hidden_from_assistive_technology_and_have_no_title(self) -> None:
        marks = {"cards", "strip", "ticks", "share-line", "fbar", "swatch", "faden"}
        found = set()
        for name, markup in examples().items():
            for element in parse(markup).walk():
                self.assertNotIn("title", element.attributes)
                if element.classes & marks:
                    found |= element.classes & marks
                    with self.subTest(name, mark=element.classes):
                        self.assertEqual(element.get("aria-hidden"), "true")
        self.assertEqual(found, marks)

    def test_no_colour_stands_in_markup(self) -> None:
        for name, markup in examples().items():
            for element in parse(markup).walk():
                with self.subTest(name):
                    self.assertRegex(element.get("style") or "", r"^(?:--(?:n|of):\d+;?)*$")

    def test_hostile_text_is_escaped(self) -> None:
        hostile = "\"><script>alert('x')</script>"
        results = [
            provenance.slip(Part(Reference(hostile), lists.prose([hostile]))), provenance.gap(hostile, hostile), provenance.beleg(hostile, provenance.reference_slip(PAGE)),
            wall([Group(hostile, Counts(1, 0, 0, 0), [Member(hostile, "yes")])]), lists.rows([lists.Row("2026-11-13", hostile)]),
            lists.tally(hostile, 1, hostile, hostile), lists.share_line(hostile, 1, 1, hostile), lists.tag_list(hostile, [hostile]),
            lists.fact_list([(hostile, hostile)]), tables.data_table(hostile, [tables.Column(hostile)], [(hostile,)], wide=True),
            controls.button(hostile, data={"data-x": hostile}), controls.select_field(hostile, hostile, [(hostile, hostile)]), controls.text_field(hostile, hostile, value=hostile),
            lists.lead(hostile), lists.section(hostile, [lists.Bullets([hostile])], basis=[Reference(hostile)], anchor=hostile), lists.contents([(hostile, href("#x"))]),
            lists.subsection(hostile, [hostile], anchor=hostile, link=(hostile, href("#x"))),
        ]
        for markup in results:
            with self.subTest(markup[:60]):
                self.assertNotIn("<script", markup)
                parse(markup)


class SpecimenPageTests(unittest.TestCase):
    """dev/komponenten.html, which the owner judges the look on."""

    @classmethod
    def setUpClass(cls) -> None:
        from render import specimen

        cls.markup = specimen.page()
        cls.root = parse(cls.markup)

    def test_it_shows_every_component(self) -> None:
        shown = {element.get("data-component") for element in self.root.walk()} - {None}
        built = {element.get("data-component") for markup in examples().values() for element in parse(markup).walk()} - {None}
        self.assertEqual(built - shown, set())

    def test_it_is_marked_as_invented_and_names_no_real_source(self) -> None:
        self.assertIn("Beispieldaten", self.root.one("main").text())
        for origin in self.root.all(data_component="origin"):
            self.assertIn("Beispiel", origin.text())
        for link in self.root.all("a"):
            self.assertNotRegex(link["href"], r"^https?:")

    def test_it_holds_the_hard_cases(self) -> None:
        text = self.root.one("main").text()
        walls = [sum(len(row.all("i")) for row in wall.all(class_="cards")) for wall in self.root.all(data_component="wall")]
        self.assertIn(736, walls)  # the largest vote in the store
        self.assertIn(0, walls)  # incomplete member rows
        self.assertIn("Ja (hier: gegen den Antrag)", text)
        self.assertIn("Nach den MdB-Stammdaten gezählt.", text)
        # The longest official title, in a list and in a table.
        for place in (self.root.all(data_component="rows")[0], self.root.one(data_component="table-region")):
            self.assertIn(1114, [len(title.text()) for title in place.all(data_component="title")])
        self.assertTrue(self.root.all("button", disabled=""))
        self.assertTrue(self.root.all("button", aria_pressed="true"))

    def test_ids_are_unique(self) -> None:
        ids = [element["id"] for element in self.root.walk() if element.get("id")]
        self.assertEqual(len(ids), len(set(ids)))


class WordingTests(unittest.TestCase):
    BANNED = re.compile(r"\b(?:heute|gerade|jetzt|läuft|bisher)\b", re.I)

    def test_no_printed_string_promises_today(self) -> None:
        """DESIGN.md "Aktuell never promises today"."""
        for path in sorted(RENDER.rglob("*.py")):
            if path.relative_to(RENDER).as_posix() in _support.NOT_RESTYLED:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = {
                id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body and isinstance(node.body[0], ast.Expr)
            }
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    with self.subTest(f"{path.name}:{node.lineno}"):
                        self.assertNotRegex(node.value, self.BANNED)
        self.assertNotRegex((RENDER / "assets" / "site.js").read_text(encoding="utf-8"), self.BANNED)


def write_browser_fixture(directory: Path) -> None:
    from render import specimen, static

    static.write(directory)
    specimen.write(directory)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser-fixture":
        write_browser_fixture(Path(sys.argv[2]))
    else:
        unittest.main()
