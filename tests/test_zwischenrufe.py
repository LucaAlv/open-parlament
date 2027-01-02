"""Tests for ``scripts/zwischenrufe.py``: what the stenographers noted in brackets,
read into counts per Zusammenschluss and Art.

Every person and every wording below is invented; the shapes are those of the
cached Plenarprotokolle.
"""
from __future__ import annotations

import time
import traceback
import unittest
from collections import Counter
from unittest import mock

import _support
import protocol_text
import zwischenrufe
from zwischenrufe import count_sitting, read_comment

GRUENE = "BÜNDNIS 90/DIE GRÜNEN"


def notes(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """(Art, reacting sides in order of the alphabet) of every note in one comment."""
    return [(note.kind, tuple(sorted(note.reacting))) for note in read_comment(text)]


class ReactionPhraseTests(unittest.TestCase):
    """"(Beifall bei …)": a reaction word and who it came from."""

    def check(self, text: str, *expected: tuple[str, tuple[str, ...]]) -> None:
        with self.subTest(text):
            self.assertEqual(notes(text), list(expected))

    def test_one_group(self):
        self.check("(Beifall bei der SPD)", ("beifall", ("SPD",)))
        self.check("(Beifall beim BÜNDNIS 90/DIE GRÜNEN)", ("beifall", (GRUENE,)))
        self.check("(Lachen bei Abgeordneten der AfD)", ("lachen", ("AfD",)))
        self.check("(Widerspruch bei der CDU/CSU)", ("widerspruch", ("CDU/CSU",)))
        self.check("(Beifall bei der LINKEN)", ("beifall", ("Die Linke",)))
        self.check("(Beifall beim BSW)", ("beifall", ("Gruppe BSW",)))
        self.check("(Beifall bei fraktionslosen Abgeordneten)", ("beifall", ("fraktionslos",)))

    def test_every_named_group_once(self):
        self.check("(Beifall bei der SPD, dem BÜNDNIS 90/DIE GRÜNEN und der FDP)", ("beifall", (GRUENE, "FDP", "SPD")))
        self.check("(Beifall bei der CDU/CSU sowie der Abg. Erika Muster [SPD])", ("beifall", ("CDU/CSU", "SPD")))
        self.check("(Beifall bei der SPD sowie des Abg. Max Muster [Bad Beispiel] [SPD])", ("beifall", ("SPD",)))
        self.check("(Zurufe der Abg. Dr. Erika von Muster-Beispiel [AfD], Max Muster [AfD] und Kim Probe [FDP])",
                   ("zuruf_ohne_worte", ("AfD", "FDP")))

    def test_no_group_named(self):
        self.check("(Beifall)", ("beifall", (zwischenrufe.NOT_NAMED,)))
        self.check("(Langanhaltender Beifall!)", ("beifall", (zwischenrufe.NOT_NAMED,)))
        self.check("(Unruhe im Saal)", ("unruhe", (zwischenrufe.NOT_NAMED,)))
        self.check("(Anhaltende Unruhe)", ("unruhe", (zwischenrufe.NOT_NAMED,)))
        self.check("(Zurufe: Aha!)", ("zuruf_mit_worten", (zwischenrufe.NOT_NAMED,)))

    def test_a_group_printed_without_its_article_is_the_group(self):
        """18/94: a Zusammenschluss is never taken for the surname of someone without one."""
        self.check("(Beifall bei Abgeordneten SPD)", ("beifall", ("SPD",)))
        self.check("(Beifall beim BÜNDNIS 90/DIE GRÜNEN sowie bei Abgeordneten AfD und der LINKEN)", ("beifall", ("AfD", GRUENE, "Die Linke")))
        self.check("(Beifall der Abg. Erika Muster, [BSW])", ("beifall", ("Gruppe BSW",)))

    def test_a_person_printed_without_a_group(self):
        self.check("(Beifall bei der SPD sowie des Abg. Max Muster)", ("beifall", ("SPD", zwischenrufe.NOT_NAMED)))
        self.check("(Beifall der Abg. Erika Muster [Bad Beispiel])", ("beifall", (zwischenrufe.NOT_NAMED,)))
        self.check("(Zuruf des Abg. Max Muster SPD)", ("unlesbar", ()))

    def test_whole_house_is_no_group(self):
        for text in ("(Beifall im ganzen Hause)", "(Beifall bei Abgeordneten im ganzen Hause)",
                     "(Heiterkeit bei Abgeordneten aller Fraktionen)", "(Beifall bei allen Fraktionen)"):
            self.check(text, (text[1:].split()[0].lower(), (zwischenrufe.WHOLE_HOUSE,)))

    def test_two_reactions_of_one_group_are_two_notes(self):
        self.check("(Heiterkeit und Beifall bei der SPD)", ("heiterkeit", ("SPD",)), ("beifall", ("SPD",)))
        self.check("(Beifall bei der SPD sowie Lachen bei der AfD)", ("beifall", ("SPD",)), ("lachen", ("AfD",)))
        self.check("(Lang anhaltender Beifall und rhythmisches Klatschen bei der CDU/CSU)",
                   ("beifall", ("CDU/CSU",)), ("sonstige", ("CDU/CSU",)))

    def test_two_rare_reactions_in_one_note_are_one(self):
        self.check("(Buhrufe und Pfiffe bei der SPD)", ("sonstige", ("SPD",)))

    def test_a_rare_call_with_a_hyphen_reads_as_without(self):
        self.check("(Buhrufe bei der AfD)", ("sonstige", ("AfD",)))
        self.check("(Buh-Rufe bei der AfD)", ("sonstige", ("AfD",)))
        self.check("(Laute Zwischenrufe von der AfD)", ("zuruf_ohne_worte", ("AfD",)))

    def test_a_gesture_after_several_groups_swallows_none_of_them(self):
        self.check("(Beifall bei der SPD, der CDU/CSU und der FDP, lang anhaltend)", ("beifall", ("CDU/CSU", "FDP", "SPD")))
        self.check("(Beifall bei der SPD, Lachen bei der AfD, auf den Tisch klopfend)", ("beifall", ("SPD",)), ("lachen", ("AfD",)))
        self.check("(Beifall bei der SPD, der FDP lang anhaltend)", ("unlesbar", ()))
        # 19/55, 19/218: whom the caller points at does not call.
        self.check("(Gegenruf der Abg. Erika Muster [SPD], auf die AfD weisend: Nein!)", ("zuruf_an_andere", ("SPD",)))

    def test_calls_with_and_without_words(self):
        self.check("(Zuruf von der AfD)", ("zuruf_ohne_worte", ("AfD",)))
        self.check("(Weitere Zurufe vom BÜNDNIS 90/DIE GRÜNEN: Oh!)", ("zuruf_mit_worten", (GRUENE,)))
        self.check("(Zuruf des Abg. Max Muster [CDU/CSU])", ("zuruf_ohne_worte", ("CDU/CSU",)))

    def test_office_holders_react_for_their_side(self):
        self.check("(Zuruf der Bundesministerin Erika Muster)", ("zuruf_ohne_worte", ("Bundesregierung",)))
        self.check("(Zuruf des Bundesministers Max Muster [CDU/CSU])", ("zuruf_ohne_worte", ("Bundesregierung",)))
        self.check("(Beifall bei der SPD sowie des Staatsministers Max Muster)", ("beifall", ("Bundesregierung", "SPD")))
        self.check("(Heiterkeit bei der FDP sowie des Vizepräsidenten Max Muster)", ("heiterkeit", ("FDP", "Sitzungsleitung")))
        self.check("(Beifall bei der FDP und von der Regierungsbank)", ("beifall", ("Bundesregierung", "FDP")))
        self.check("(Beifall von der Tribüne)", ("beifall", (zwischenrufe.GALLERY,)))


class NamedCallTests(unittest.TestCase):
    """"(Name [Gruppe]: words)": a call with its words."""

    check = ReactionPhraseTests.check

    def test_named_caller(self):
        self.check("(Erika Muster [SPD]: Das stimmt!)", ("zuruf_mit_worten", ("SPD",)))
        self.check("(Dr. h. c. Max von Muster [Bad Beispiel] [CDU/CSU]: Nein!)", ("zuruf_mit_worten", ("CDU/CSU",)))
        self.check("(Max Muster, Bundesminister: Genau!)", ("zuruf_mit_worten", ("Bundesregierung",)))
        self.check("(Erika Muster, Parl. Staatssekretärin: Genau!)", ("zuruf_mit_worten", ("Bundesregierung",)))
        self.check("(Max Muster, Staatsminister (Bayern): Genau!)", ("zuruf_mit_worten", ("Bundesrat",)))
        self.check("(Max Muster [Beispiel]: Genau!)", ("zuruf_mit_worten", (zwischenrufe.NOT_NAMED,)))
        self.check("(Erika Muster: Genau!)", ("zuruf_mit_worten", (zwischenrufe.NOT_NAMED,)))
        self.check("(Bundesminister Max Muster: Genau!)", ("zuruf_mit_worten", ("Bundesregierung",)))
        self.check("(Erika Muster [SPD] und Max Muster [AfD]: Genau!)", ("zuruf_mit_worten", ("AfD", "SPD")))

    def test_small_words_in_a_name(self):
        for name in ("Max in der Muster", "Erika dos Muster-Beispiel", "Kim de Probe"):
            self.check(f"({name} [FDP]: Ja!)", ("zuruf_mit_worten", ("FDP",)))
            self.check(f"(Beifall der Abg. {name} [FDP])", ("beifall", ("FDP",)))

    def test_a_group_inside_the_words_is_not_the_caller(self):
        self.check("(Erika Muster [SPD]: Fragen Sie die CDU/CSU! Das war die AfD: Ja!)", ("zuruf_mit_worten", ("SPD",)))

    def test_a_call_to_someone_else_is_its_own_kind(self):
        self.check("(Gegenruf des Abg. Max Muster [AfD]: Oh!)", ("zuruf_an_andere", ("AfD",)))
        self.check("(Gegenruf von der SPD)", ("zuruf_an_andere", ("SPD",)))
        self.check("(Erika Muster [SPD], an die AfD gewandt: Oh!)", ("zuruf_an_andere", ("SPD",)))
        self.check("(Zuruf des Abg. Max Muster [AfD], an die Abg. Erika Muster [SPD] gewandt)", ("zuruf_an_andere", ("AfD",)))
        self.check("(Zurufe von der SPD, an den Abg. Max Muster [AfD] gewandt: Oh!)", ("zuruf_an_andere", ("SPD",)))
        self.check("(Max Muster, Bundesminister, an BÜNDNIS 90/DIE GRÜNEN gewandt: Oh!)", ("zuruf_an_andere", ("Bundesregierung",)))
        self.check("(Erika Muster, Bundesministerin der Finanzen, an die CDU/CSU gewandt: Oh!)", ("zuruf_an_andere", ("Bundesregierung",)))
        self.check("(Max Muster, Staatsminister (Bayern), an die SPD gewandt: Oh!)", ("zuruf_an_andere", ("Bundesrat",)))
        self.check("(Erika Muster, Bundesministerin der Finanzen: Oh!)", ("zuruf_mit_worten", ("Bundesregierung",)))

    def test_a_gesture_beside_the_name_changes_nothing(self):
        self.check("(Erika Muster [SPD], auf die AfD zeigend: Da!)", ("zuruf_mit_worten", ("SPD",)))
        self.check("(Erika Muster [SPD], ein Schriftstück hochhaltend: Da!)", ("zuruf_mit_worten", ("SPD",)))


class SplitTests(unittest.TestCase):
    """One comment can hold several notes, parted by dashes; a dash inside a
    caller's words parts nothing."""

    check = ReactionPhraseTests.check

    def test_dash_before_a_new_note(self):
        self.check("(Beifall bei der SPD – Erika Muster [AfD]: Oh! – Gegenruf des Abg. Max Muster [SPD]: Ja!)",
                   ("beifall", ("SPD",)), ("zuruf_mit_worten", ("AfD",)), ("zuruf_an_andere", ("SPD",)))
        self.check("(Erika Muster [AfD]: Oh! – Weitere Zurufe von der AfD – Unruhe)",
                   ("zuruf_mit_worten", ("AfD",)), ("zuruf_ohne_worte", ("AfD",)), ("unruhe", (zwischenrufe.NOT_NAMED,)))
        self.check("(Beifall bei der AfD -Max Muster [SPD]: Oh!)", ("beifall", ("AfD",)), ("zuruf_mit_worten", ("SPD",)))
        self.check("(Beifall bei der AfD)(Unruhe bei der CDU/CSU)", ("beifall", ("AfD",)), ("unruhe", ("CDU/CSU",)))

    def test_a_caller_the_print_garbled_is_no_part_of_the_words(self):
        """What follows the words of one call is never swallowed because its own tag does not read."""
        self.check("(Erika Muster [SPD]: Ja! – Max Muster [CDU/CS]): Nein!)", ("zuruf_mit_worten", ("SPD",)), ("unlesbar", ()))
        self.check("(Erika Muster [SPD]: Ja! – Max Muster [Beispiel]: Nein!)",
                   ("zuruf_mit_worten", ("SPD",)), ("zuruf_mit_worten", (zwischenrufe.NOT_NAMED,)))
        self.check("(Erika Muster [SPD]: Ja! – Max Muster [AfD] Nein!)", ("zuruf_mit_worten", ("SPD",)), ("unlesbar", ()))

    def test_a_caller_with_an_office_first_or_no_group_opens_a_note_too(self):
        """What reads as a call at the start of a comment is not swallowed after another call's words."""
        spd, unnamed = ("zuruf_mit_worten", ("SPD",)), ("zuruf_mit_worten", (zwischenrufe.NOT_NAMED,))
        self.check("(Erika Muster [SPD]: Nein! – Bundesminister Max Muster: Genau!)", spd, ("zuruf_mit_worten", ("Bundesregierung",)))
        self.check("(Erika Muster [SPD]: Nein! – Max Muster: Genau! – Beifall bei der AfD)", spd, unnamed, ("beifall", ("AfD",)))
        # In the middle of a sentence a name and a colon are words of the call.
        self.check("(Erika Muster [SPD]: Das sagte – Max Muster: Nein!)", spd)

    def test_a_lost_dash_between_two_calls(self):
        self.check("(Erika Muster [SPD]: Was heißt das? Dr. Max Muster [AfD]: Nichts!)",
                   ("zuruf_mit_worten", ("SPD",)), ("zuruf_mit_worten", ("AfD",)))

    def test_a_caller_whose_colon_the_print_lost_does_not_read(self):
        """A name and a group that no verb follows open a call, not a stage direction (18/15, 20/188)."""
        for text in ("Erika Muster [SPD]. Das ist falsch!", "Erika Muster [SPD] 160 Milliarden!", "Erika Muster [SPD]; Nein!",
                     "Dr. Max Muster [Bad Beispiel] [CDU/CSU] – Wer sagt das?", "Max Muster [AfD]"):
            self.check(f"({text})", ("unlesbar", ()))
        for text in ("Erika Muster [SPD] meldet sich zu einer Zwischenfrage", "Max Muster [SPD] und Kim Probe [AfD] melden sich",
                     "Abg. Max Muster [SPD]", "Gähnen der Abg. Erika Muster [SPD]",
                     *(f"Erika Muster {tag} meldet sich" for tag in ("[BÜNDNIS 90/DIE GRÜNEN]", "[CDU/CSU]", "[DIE LINKE]", "[Die Linke]",
                                                                    "[BSW]", "[fraktionslos]", "[Beispiel] [AfD]", "[SPD", "[FDP]]"))):
            self.check(f"({text})", ("keine_reaktion", ()))

    def test_dash_inside_the_words(self):
        self.check("(Erika Muster [AfD]: Das ist – mit Verlaub – falsch! – Lachen ist gesund! – Beifall!)",
                   ("zuruf_mit_worten", ("AfD",)))

    def test_stage_directions_are_no_reaction(self):
        self.check("(Unruhe – Glocke der Präsidentin)", ("unruhe", (zwischenrufe.NOT_NAMED,)), ("keine_reaktion", ()))
        for text in ("Unterbrechung von 9.36 bis 10.11 Uhr", "Schluss: 15.01 Uhr", "Unterbrechung: 9.36 bis 10.11 Uhr",
                     "Vorsitz: Vizepräsidentin Erika Muster", "Liedvortrag Max Muster: Beispiellied", "Nationalhymne"):
            self.check(f"({text})", ("keine_reaktion", ()))
        self.check("(Abg. Max Muster [SPD] meldet sich zu einer Zwischenfrage)", ("keine_reaktion", ()))
        self.check("(Erika Muster [SPD]: Oh! – Abg. Max Muster [SPD] meldet sich zu einer Zwischenfrage)",
                   ("zuruf_mit_worten", ("SPD",)), ("keine_reaktion", ()))


class MisprintTests(unittest.TestCase):
    """Brackets the print lost or doubled are read; a name it does not know is not guessed."""

    check = ReactionPhraseTests.check

    def test_brackets(self):
        self.check("(Zuruf der Abg. Erika Muster [SPD)", ("zuruf_ohne_worte", ("SPD",)))
        self.check("(Erika Muster [BÜNDNIS 90/DIE GRÜNEN: Nein!)", ("zuruf_mit_worten", (GRUENE,)))
        self.check("(Erika Muster (SPD): Nein!)", ("zuruf_mit_worten", ("SPD",)))
        self.check("(Zuruf von der CDU/CSU): Nein!)", ("zuruf_mit_worten", ("CDU/CSU",)))
        self.check("(Beifall beim BÜNDNIS 90/DIE GRÜNEN])", ("beifall", (GRUENE,)))
        self.check("(Beifall bei der SPD – [Max Muster [AfD]: Oh!)", ("beifall", ("SPD",)), ("zuruf_mit_worten", ("AfD",)))

    def test_soft_hyphens_and_spacing(self):
        self.check("(Beifall der Abg. Erika Muster [DIE \xadLINKE])", ("beifall", ("Die Linke",)))
        self.check("(Beifall beim BÜND-\nNIS 90/DIE GRÜNEN und der Abg. Erika Muster\u2011Beispiel [CDU/ CSU])", ("beifall", (GRUENE, "CDU/CSU")))

    def test_a_colon_too_many(self):
        self.check("(Erika Muster: [SPD]: Nein!)", ("zuruf_mit_worten", ("SPD",)))
        self.check("(Beifall bei der SPD – : Max Muster [AfD]: Nein!)", ("beifall", ("SPD",)), ("zuruf_mit_worten", ("AfD",)))

    def test_misspelt_reactions(self):
        """Misprints of the cached files that leave no doubt about the word."""
        self.check("(Wiederspruch bei der CDU/CSU)", ("widerspruch", ("CDU/CSU",)))
        self.check("(Befall bei der CDU/CSU)", ("beifall", ("CDU/CSU",)))
        self.check("(He iterkeit des Abg. Max Muster [SPD])", ("heiterkeit", ("SPD",)))

    def test_an_unknown_group_is_not_guessed(self):
        self.check("(Beifall bei der SDP)", ("unlesbar", ()))
        self.check("(Beifall bei der SPD und der XYZ)", ("unlesbar", ()))
        self.check("(Erika Muster [XYZ/SPD]: Oh!)", ("unlesbar", ()))

    def test_empty(self):
        for text in ("", "()", "( – )", "   "):
            self.check(text, ("unlesbar", ()))


def marker(name: str = "Muster", fraktion: str | None = None, role: str | None = None, rid: str = "11000001") -> str:
    """A speaker's ``<p klasse="redner">`` as the source prints it."""
    side = f"<rolle><rolle_lang>{role}</rolle_lang><rolle_kurz>{role}</rolle_kurz></rolle>" if role else ""
    group = f"<fraktion>{fraktion}</fraktion>" if fraktion else ""
    printed = f" ({fraktion}):" if fraktion else ":"
    return (f'<p klasse="redner"><redner id="{rid}"><name><vorname>Erika</vorname><nachname>{name}</nachname>{group}{side}'
            f"</name></redner>Erika {name}{printed}</p>")


def rede(rid: str, *parts: str) -> str:
    return f'<rede id="{rid}">{"".join(parts)}</rede>'


def note(text: str) -> str:
    return f"<kommentar>({text})</kommentar>"


def sitting(*parts: str, before: str = "", after: str = "", number: str = "21/7", date: str = "12.06.2025") -> str:
    wahlperiode, nr = number.split("/")
    return (f'<dbtplenarprotokoll wahlperiode="{wahlperiode}" sitzung-nr="{nr}" sitzung-datum="{date}"><sitzungsverlauf>{before}'
            f'<tagesordnungspunkt top-id="Tagesordnungspunkt 1">{"".join(parts)}</tagesordnungspunkt></sitzungsverlauf>'
            f"<anlagen>{after}</anlagen></dbtplenarprotokoll>")


CHAIR = "<name>Präsidentin Kim Probe:</name><p klasse='J'>Danke.</p>"


class DividedWordTests(unittest.TestCase):
    """The notes of a Sitzung are counted on the text ``protocol_text.read_protocol`` gives."""

    def test_a_word_divided_at_a_soft_hyphen_is_read_whole(self):
        counts = count_sitting(sitting(rede("ID1", marker(fraktion="AfD"), note("Bei\u00ad fall bei der SPD"))), withheld=())
        self.assertEqual(dict(counts.reactions), {("AfD", "SPD", "beifall"): 1})


class FloorTests(unittest.TestCase):
    """Whose words a note stands beside: the last speaker the protocol printed."""

    def floors(self, *parts: str, **kwargs: str) -> list[str]:
        counts = count_sitting(sitting(*parts, **kwargs), withheld=())
        return sorted(floor for (floor, _), n in counts.notes.items() for _ in range(n))

    def test_group_of_the_speaker(self):
        self.assertEqual(self.floors(rede("ID1", marker(fraktion="SPD"), "<p>Ja.</p>", note("Beifall"))), ["SPD"])
        self.assertEqual(self.floors(rede("ID1", marker(fraktion="BÜNDNIS 90/DIE GRÜNEN"), note("Beifall"))), [GRUENE])

    def test_office_before_group(self):
        """Zählung nach Sprechrolle: a minister has the floor for the Bundesregierung."""
        self.assertEqual(
            self.floors(rede("ID1", marker(fraktion="SPD", role="Bundesminister der Finanzen"), note("Beifall")),
                        rede("ID2", marker(role="Ministerpräsident (Bayern)"), note("Beifall")),
                        rede("ID3", marker(role="Wehrbeauftragte des Deutschen Bundestages"), note("Beifall"))),
            ["Bundesrat", "Bundesregierung", "weitere Sprechrolle"])

    def test_chair_and_the_speaker_after_it(self):
        self.assertEqual(
            self.floors(rede("ID1", marker(fraktion="SPD"), note("Beifall"), CHAIR, note("Heiterkeit"),
                             marker("Beispiel", fraktion="AfD", rid="11000002"), note("Unruhe")),
                        marker("Beispiel", fraktion="FDP", rid="11000003"), note("Lachen")),
            ["AfD", "FDP", "SPD", "Sitzungsleitung"])
        self.assertEqual(self.floors(rede("ID1", marker(role="Vizepräsidentin"), note("Beifall"))), ["Sitzungsleitung"])

    def test_an_office_printed_with_the_name_is_the_chairs(self):
        """18/178, 19/14: "Präsident Dr. Max Muster" as the role. The president of another body chairs nothing here."""
        def floor(role: str, name: str = "Muster") -> list[str]:
            return self.floors(rede("ID1", marker(name, role=role), note("Beifall")))
        for role in ("Präsidentin Erika Muster", "Vizepräsidentin Erika Muster", "Vizepräsident in"):
            self.assertEqual(floor(role), ["Sitzungsleitung"], role)
        titled = marker(role="Präsidentin Dr. Erika Muster").replace("<vorname>", "<titel>Dr.</titel><vorname>")
        self.assertEqual(self.floors(rede("ID1", titled, note("Beifall"))), ["Sitzungsleitung"])
        doubled = marker("Muster:", role="Vizepräsidentin Erika Muster").replace("<vorname>", "<vorname>Vizepräsidentin ")
        self.assertEqual(self.floors(rede("ID1", doubled, note("Beifall"))), ["Sitzungsleitung"])
        for role in ("Präsidentin des Bundesrates", "Präsidentin der Assemblée nationale", "Bundespräsidentin", "Präsidentin Kim Probe"):
            self.assertEqual(floor(role), [zwischenrufe.NOT_NAMED], role)

    def test_a_chair_printed_as_a_paragraph(self):
        """19/87, 21/115: the label is an ordinary paragraph. Only someone who chairs the sitting takes the floor by one."""
        for klasse in ("O", "J", "J_1"):
            self.assertEqual(self.floors(CHAIR, rede("ID1", marker(fraktion="SPD"), note("Beifall"),
                                                     f'<p klasse="{klasse}">Präsidentin Kim Probe:</p>', "<p>Danke.</p>", note("Unruhe"))),
                             ["SPD", "Sitzungsleitung"], klasse)
        opening = f'<sitzungsbeginn><p klasse="O">Präsidentin Kim Probe:</p>{note("Beifall")}</sitzungsbeginn>'
        self.assertEqual(self.floors(CHAIR, before=opening), ["Sitzungsleitung"])
        for words in ("Vizepräsident heute in diesem Saal, sinngemäß:", "Präsidentin Kim Probe hat gesagt:", "Präsidentin Kim Probe: Danke",
                      "Präsidentin Kim Probe", "Präsident Max Gast:"):
            self.assertEqual(self.floors(CHAIR, rede("ID1", marker(fraktion="SPD"), f"<p klasse='J'>{words}</p>", note("Beifall"))), ["SPD"], words)

    def test_the_opening_words_are_the_chairs(self):
        """Their label is a ``<p klasse="N">`` in most files, and stands outside every Tagesordnungspunkt."""
        opening = f'<sitzungsbeginn><p klasse="N">Präsidentin Kim Probe:</p><p>Guten Morgen!</p>{note("Beifall")}</sitzungsbeginn>'
        self.assertEqual(self.floors(before=opening), ["Sitzungsleitung"])

    def test_a_minister_printed_without_the_office_keeps_it_inside_the_rede(self):
        """20/165, 21/55: after a word of the chair; 21/58: the office comes with the second marker. The store reads the Rede as one."""
        plain, office = marker(fraktion="SPD"), marker(fraktion="SPD", role="Bundesministerin der Finanzen")
        for first, second in ((office, plain), (plain, office)):
            self.assertEqual(self.floors(rede("ID1", first, note("Beifall"), CHAIR, second, note("Unruhe"))), ["Bundesregierung"] * 2)
        # Another person, or the same one in another Rede, speaks for the Fraktion.
        other = marker("Beispiel", fraktion="SPD", rid="11000002")
        self.assertEqual(self.floors(rede("ID1", office, note("Beifall"), other, note("Unruhe")), rede("ID2", plain, note("Lachen"))),
                         ["Bundesregierung", "SPD", "SPD"])

    def test_an_office_goes_to_no_one_but_its_holder(self):
        """A marker without an id names nobody; one with two ids names the first."""
        office = "Bundesministerin der Finanzen"
        for first, second, floor in (("", "", "AfD"), ("11000001", "11000001 11000002", "Bundesregierung"), ("11000001", "11000002", "AfD")):
            counts = count_sitting(sitting(rede("ID1", marker(role=office, rid=first), marker(fraktion="AfD", rid=second), note("Beifall"))), withheld=())
            self.assertEqual(list(counts.notes), [(floor, "beifall")], (first, second))

    def test_a_vice_president_who_chairs_and_speaks_in_one_rede_keeps_no_office(self):
        chair, member = marker(role="Vizepräsidentin"), marker(fraktion="SPD")
        self.assertEqual(self.floors(rede("ID1", marker("Beispiel", fraktion="AfD", rid="11000002"), chair, note("Beifall"), member, note("Unruhe"))),
                         ["SPD", "Sitzungsleitung"])

    def test_a_chair_printed_as_a_plain_member(self):
        """18/36, 18/95, 21/17: the chair's marker inside a Rede has no role. Her words tell that she chairs."""
        chair = marker("Probe", fraktion="DIE LINKE", rid="11000009")
        label = "<name>Präsidentin Erika Probe:</name><p>Danke.</p>"
        def floors(words: str) -> list[str]:
            return self.floors(label, rede("ID1", marker(fraktion="SPD"), "<p>Ja.</p>", chair, f"<p>{words}</p>", note("Beifall")))
        self.assertEqual(floors("Gestatten Sie eine Zwischenfrage?"), ["Sitzungsleitung"])
        self.assertEqual(floors("Warum nicht?"), ["Die Linke"])

    def test_a_vice_president_at_a_marker_outside_any_rede(self):
        """18/62, 18/90: she asks for her Fraktion, unless the last chair printed before her is herself."""
        asks = marker("Beispiel", fraktion="DIE LINKE", role="Vizepräsidentin", rid="11000002")
        self.assertEqual(self.floors(CHAIR, asks, note("Beifall")), ["Die Linke"])
        self.assertEqual(self.floors("<name>Vizepräsidentin Erika Beispiel:</name>", asks, note("Beifall")), ["Sitzungsleitung"])

    def test_a_reviewed_entry_says_who_chairs_a_rede(self):
        """ADR 0004: a <rede> owned by the presidium that a reviewed entry reads as the chair's."""
        owned = rede("ID1", marker(fraktion="DIE LINKE", role="Vizepräsidentin"), note("Beifall"))
        entry = {"sitting": "21/7", "rede_id": "ID1", "redner_id": "11000001", "kind": "sitzungsleitung", "reason": "invented"}
        self.assertEqual(self.floors(owned), ["Die Linke"])
        with mock.patch.object(zwischenrufe.reviewed_units, "for_sitting", return_value=[entry]):
            self.assertEqual(self.floors(owned), ["Sitzungsleitung"])

    def test_a_speaker_printed_as_a_name_tag(self):
        """WP 18 prints whole debates so (18/30): the label names the group or the office."""
        self.assertEqual(self.floors(CHAIR, "<name>Max Muster (Beispiel) (DIE LINKE):</name>", note("Beifall")), ["Die Linke"])
        self.assertEqual(self.floors(CHAIR, "<name>Max Muster, Bundesminister der Finanzen:</name>", note("Beifall")), ["Bundesregierung"])
        self.assertEqual(self.floors(CHAIR, "<name>Max Muster, Minister (Bayern):</name>", note("Beifall")), ["Bundesrat"])

    def test_a_vice_president_speaking_for_a_fraktion(self):
        """ADR 0004: a ``<rede>`` owned by one and printed with a Fraktion is that Fraktion's."""
        self.assertEqual(self.floors(rede("ID1", marker(fraktion="DIE LINKE", role="Vizepräsidentin"), note("Beifall"))), ["Die Linke"])

    def test_a_vice_president_whom_the_chair_gives_the_floor_inside_a_rede(self):
        """ADR 0004 amendment 2026-12-30 (18/113): the notes in her question are beside her Fraktion's words, not the chair's."""
        asker = marker("Beispiel", fraktion="DIE LINKE", role="Vizepräsidentin", rid="11000002")
        def floors(words: str) -> list[str]:
            return self.floors(rede("ID1", marker(fraktion="SPD"), "<p>Ja.</p>", f"<name>Vizepräsidentin Kim Probe:</name><p>{words}</p>",
                                    asker, "<p>Warum?</p>", note("Beifall")))
        self.assertEqual(floors("Frau Beispiel."), ["Die Linke"])
        self.assertEqual(floors("Frau Beispiel übernimmt jetzt den Vorsitz."), ["Sitzungsleitung"])

    def test_a_vice_president_a_reviewed_entry_reads_as_a_speaker(self):
        """20/196: her own Erklärung stands under her presidium label while another chairs (ADR 0004). The file prints no
        Fraktion there, so it names no side; the chair she is not."""
        def floors(entries: list[dict[str, str]]) -> list[str]:
            with mock.patch.object(zwischenrufe.reviewed_units, "for_sitting", return_value=entries):
                return self.floors("<name>Vizepräsident Max Beispiel:</name>", note("Unruhe"),
                                   '<p klasse="N">Vizepräsidentin Kim Probe:</p>', note("Beifall"),
                                   "<name>Vizepräsident Max Beispiel:</name>", note("Lachen"))
        entry = {"sitting": "21/7", "rede_id": "N2", "redner_id": "11000009", "kind": "name_rede", "name": "Vizepräsidentin Kim Probe",
                 "reason": "invented"}
        self.assertEqual(floors([]), ["Sitzungsleitung"] * 3)
        self.assertEqual(floors([entry]), ["Sitzungsleitung", "Sitzungsleitung", zwischenrufe.NOT_NAMED])

    def test_a_reviewed_entry_inside_a_rede_names_its_label(self):
        parts = (rede("ID1", marker(fraktion="SPD"), "<name>Vizepräsidentin Kim Probe (DIE LINKE):</name>", note("Beifall")),
                 rede("ID2", marker(fraktion="SPD"), "<name>Vizepräsidentin Kim Probe (DIE LINKE):</name>", note("Unruhe")))
        entry = {"sitting": "21/7", "rede_id": "ID1", "redner_id": "11000009", "kind": "name_zwischenfrage",
                 "name": "Vizepräsidentin Kim Probe (DIE LINKE)", "reason": "invented"}
        with mock.patch.object(zwischenrufe.reviewed_units, "for_sitting", return_value=[entry]):
            self.assertEqual(self.floors(*parts), ["Die Linke", "Sitzungsleitung"])

    def test_no_one_named(self):
        self.assertEqual(self.floors(before=note("Beifall")), [zwischenrufe.NOT_NAMED])
        self.assertEqual(self.floors(rede("ID1", marker(), note("Beifall"))), [zwischenrufe.NOT_NAMED])
        # A <name> no chair stands behind: a guest or a member the source tagged wrongly.
        self.assertEqual(self.floors(CHAIR, "<name>Max Gast:</name>", note("Beifall")), [zwischenrufe.NOT_NAMED])

    def test_a_stage_direction_in_the_name_tag_is_a_note(self):
        """20/25 prints one as ``<name>``; the speaker before it goes on."""
        counts = count_sitting(sitting(rede("ID1", marker(fraktion="SPD"), "<name>(Vizepräsident Max Probe räuspert sich)</name>",
                                            note("Beifall bei der SPD"))), withheld=())
        self.assertEqual(counts.notes, {("SPD", "keine_reaktion"): 1, ("SPD", "beifall"): 1})

    def test_die_linke_by_date(self):
        """The WP 20 Gruppe Die Linke is not the Fraktion of the same name."""
        for number, date, name in (("20/150", "16.02.2024", "Gruppe Die Linke"), ("20/9", "12.01.2022", "Die Linke"),
                                   ("21/7", "12.06.2025", "Die Linke")):
            counts = count_sitting(sitting(rede("ID1", marker(fraktion="Die Linke"), note("Beifall bei der Linken")),
                                           number=number, date=date), withheld=())
            self.assertEqual(counts.reactions, {(name, name, "beifall"): 1}, number)
            # A printed label says it like a speaker marker does.
            counts = count_sitting(sitting("<name>Max Muster (DIE LINKE):</name>", note("Beifall bei der Linken"),
                                           number=number, date=date), withheld=())
            self.assertEqual(counts.reactions, {(name, name, "beifall"): 1}, number)


class CountTests(unittest.TestCase):
    def test_a_note_counts_once_and_once_for_every_group_it_names(self):
        counts = count_sitting(sitting(rede(
            "ID1", marker(fraktion="SPD"), note("Beifall bei der SPD und der CDU/CSU"), note("Beifall bei der SPD – Glocke der Präsidentin"),
            note("Erika Muster [AfD]: Nein!"), note("Beifall bei der SDP"))), withheld=())
        self.assertEqual(counts.comments, 4)
        self.assertEqual(counts.found, 5)
        self.assertEqual(counts.notes, {("SPD", "beifall"): 2, ("SPD", "keine_reaktion"): 1, ("SPD", "zuruf_mit_worten"): 1,
                                        ("SPD", "unlesbar"): 1})
        self.assertEqual(counts.reactions, {("SPD", "SPD", "beifall"): 2, ("SPD", "CDU/CSU", "beifall"): 1,
                                            ("SPD", "AfD", "zuruf_mit_worten"): 1})

    def test_everyone_outside_a_fraktion_or_gruppe_stands_in_one_row_once_a_note(self):
        """What leaves the store: the Zusammenschlüsse one by one, all others together and never told apart."""
        counts = count_sitting(sitting(rede(
            "ID1", marker(fraktion="SPD"), note("Beifall bei der SPD sowie des Abg. Max Muster [fraktionslos] und auf der Regierungsbank"),
            note("Beifall im ganzen Hause"), note("Zuruf"), note("Beifall bei der SPD und der CDU/CSU"), note("Beifall bei der SDP"))), withheld=())
        outside = zwischenrufe.OUTSIDE
        self.assertEqual(counts.sides, {("SPD", "beifall"): 2, ("CDU/CSU", "beifall"): 1, (outside, "beifall"): 2, (outside, "zuruf_ohne_worte"): 1})
        self.assertEqual(counts.kinds, {"beifall": 3, "zuruf_ohne_worte": 1, "unlesbar": 1})

    def test_a_tree_already_read_counts_as_its_text(self):
        xml = sitting(rede("ID1", marker(fraktion="SPD"), note("Beifall bei der SPD")), rede("ID2", marker(fraktion="AfD"), note("Unruhe")))
        self.assertEqual(zwischenrufe.count_tree(protocol_text.read_protocol(xml), withheld={"ID2"}), count_sitting(xml, withheld={"ID2"}))

    def test_withheld_units_count_nothing_and_are_listed_apart(self):
        xml = sitting(rede("ID1", marker(fraktion="SPD"), note("Beifall bei der SPD – Unruhe")),
                      rede("ID2", marker(fraktion="AfD"), note("Beifall bei der AfD")))
        counts = count_sitting(xml, withheld={"ID1"})
        self.assertEqual(counts.set_apart, {"zurueckgehalten": 2})
        self.assertEqual(counts.reactions, {("AfD", "AfD", "beifall"): 1})
        self.assertEqual((counts.comments, counts.found), (2, 3))

    def test_a_withheld_part_sets_its_whole_source_rede_apart(self):
        xml = sitting(rede("ID1", marker(fraktion="SPD"), note("Beifall")))
        self.assertEqual(count_sitting(xml, withheld={"ID1:4"}).set_apart, {"zurueckgehalten": 1})

    def test_a_withheld_unit_outside_any_rede_sets_apart_what_follows_it(self):
        """``N<n>``, ``M<n>`` and ``B<n>`` name a label or a marker. Its notes go, up to the next <rede> of the file."""
        parts = (rede("ID1", marker(fraktion="SPD"), note("Beifall")), CHAIR, note("Heiterkeit"),
                 "<name>Max Muster (AfD):</name>", "<p>Ja.</p>", note("Lachen"), rede("ID2", marker(fraktion="SPD"), note("Unruhe")))
        counts = count_sitting(sitting(*parts), withheld={"N2"})
        self.assertEqual(counts.set_apart, {"zurueckgehalten": 1})
        self.assertEqual(sorted(kind for _, kind in counts.notes), ["beifall", "heiterkeit", "unruhe"])
        loose = (note("Heiterkeit"), marker(fraktion="AfD"), f"<p>Ja. {note('Lachen')}</p>", rede("ID2", marker(fraktion="SPD"), note("Unruhe")))
        for withheld, xml in (("M1", sitting(*loose)), ("B1", sitting(before=f"<sitzungsbeginn>{''.join(loose)}</sitzungsbeginn>"))):
            counts = count_sitting(xml, withheld={withheld})
            self.assertEqual(counts.set_apart, {"zurueckgehalten": 1}, withheld)
            self.assertEqual(sorted(kind for _, kind in counts.notes), ["heiterkeit", "unruhe"], withheld)
        for missing in ("N9", "M9", "B9"):
            with self.assertRaisesRegex(ValueError, f"21/7.*{missing}"):
                count_sitting(sitting(*parts), withheld={missing})

    def test_a_label_is_numbered_as_the_parser_numbers_it(self):
        """A paragraph that prints the chair becomes a label first (``dip.mark_chair_paragraphs``), so it takes a number."""
        counts = count_sitting(sitting(CHAIR, "<p klasse='O'>Präsidentin Kim Probe:</p>", "<name>Max Muster (AfD):</name>", note("Lachen"),
                                       rede("ID1", marker(fraktion="SPD")), CHAIR, note("Heiterkeit")), withheld={"N3"})
        self.assertEqual((counts.set_apart, [kind for _, kind in counts.notes]), ({"zurueckgehalten": 1}, ["heiterkeit"]))

    def test_a_withheld_id_the_file_lacks_is_refused(self):
        with self.assertRaisesRegex(ValueError, "21/7.*ID9"):
            count_sitting(sitting(rede("ID1", marker(fraktion="SPD"))), withheld={"ID9"})

    def test_annexes_are_set_apart(self):
        annex = f"<anlage><rede id='ID7'>{marker(fraktion='SPDX')}{note('Beifall bei der SPD')}</rede></anlage>"
        counts = count_sitting(sitting(after=annex), withheld=())
        self.assertEqual((counts.found, counts.set_apart, counts.notes), (1, {"anlage": 1}, {}))

    def test_a_note_anywhere_in_the_file_is_found(self):
        """Inside a quote, a paragraph or the head, too: found is every ``<kommentar>``."""
        xml = sitting(rede("ID1", marker(fraktion="SPD"), f"<zitat><p>Ja.</p>{note('Beifall')}</zitat>", f"<p>Ja {note('Unruhe')}</p>"))
        xml = xml.replace("<sitzungsverlauf>", f"<vorspann>{note('Beifall')}</vorspann><sitzungsverlauf>")
        counts = count_sitting(xml, withheld=())
        self.assertEqual((counts.comments, counts.found, sum(counts.notes.values())), (3, 3, 3))


class ClosedListTests(unittest.TestCase):
    """What leaves the module are counts over closed lists: no name, no wording."""

    def test_nothing_but_the_lists_comes_out(self):
        texts = ["Erika Geheim [SPD]: Vertraulich!", "Zuruf des Abg. Max Geheim [Vertraulich] [AfD]: Geheim!", "Beifall des Abg. Geheim",
                 "Geheim, Bundesminister: Vertraulich!", "Geheim [Vertraulich]: Geheim!", "Abg. Geheim [SPD] geht", "Beifall bei Geheim"]
        counts = count_sitting(sitting(rede("ID1", marker("Geheim", fraktion="SPD"), *map(note, texts)),
                                       "<name>Max Geheim:</name>", *map(note, texts)), withheld=())
        self.assertEqual(counts.found, 2 * len(texts))
        for floor, kind in counts.notes:
            self.assertIn(floor, zwischenrufe.FLOORS)
            self.assertIn(kind, zwischenrufe.KINDS + zwischenrufe.LEFTOVER)
        for floor, reacting, kind in counts.reactions:
            self.assertIn(floor, zwischenrufe.FLOORS)
            self.assertIn(reacting, zwischenrufe.REACTING)
            self.assertIn(kind, zwischenrufe.KINDS)
        self.assertNotRegex(repr(counts), "Geheim|Vertraulich|Erika|Max")

    def test_an_error_names_the_sitting_and_no_text_of_the_file(self):
        with self.assertRaises(ValueError) as caught:
            count_sitting(sitting(rede("ID1", marker(fraktion="Erika Geheim"), note("Beifall"))), withheld=())
        self.assertIn("21/7", str(caught.exception))
        self.assertNotIn("Geheim", "".join(traceback.format_exception(caught.exception)).replace('fraktion="Erika Geheim"', ""))

    def test_an_error_of_the_parsers_rules_keeps_its_text_to_itself(self):
        """``rede_turns`` quotes two offices that contradict each other, and the number comes from the file too."""
        contradicting = marker(role="Erika Geheim").replace("Erika Muster:", "Erika Muster, Bundesministerin der Finanzen:")
        for xml, said in ((sitting(rede("ID1", contradicting, note("Beifall"))), "21/7"),
                          (sitting(rede("ID1", marker(fraktion="Erika Geheim")), number="21/Geheim"), "without a number")):
            with self.subTest(said), self.assertRaisesRegex(ValueError, said) as caught:
                count_sitting(xml, withheld=())
            self.assertNotIn("Geheim", "".join(traceback.format_exception_only(caught.exception)))
            self.assertTrue(caught.exception.__suppress_context__ or caught.exception.__context__ is None)

    def test_a_value_outside_the_lists_is_refused(self):
        with self.assertRaises(ValueError):
            zwischenrufe.SittingCounts(1, Counter({("Erika Geheim", "beifall"): 1}), Counter(), Counter())
        with self.assertRaises(ValueError):
            zwischenrufe.SittingCounts(1, Counter(), Counter({("SPD", "Erika Geheim", "beifall"): 1}), Counter())
        for side in ("Erika Geheim", "fraktionslos", "Bundesregierung"):
            with self.assertRaises(ValueError):
                zwischenrufe.SittingCounts(1, Counter(), Counter(), Counter(), Counter({(side, "beifall"): 1}))


class ReadSampleTests(unittest.TestCase):
    """100 comments a Wahlperiode, drawn at random from the cached files. Each stands with
    the module's reading, which was compared with the comment one by one, and corrected in
    one case (docs/plans/zwischenrufe.md). Every word that is not part of the grammar is
    replaced, so the file holds no name and no wording."""

    def setUp(self):
        lines = (_support.ROOT / "tests/fixtures/zwischenrufe/notes.tsv").read_text(encoding="utf-8").splitlines()
        self.sample = [line.split("\t") for line in lines]

    def test_read_as_checked(self):
        for _, text, checked in self.sample:
            with self.subTest(text):
                self.assertEqual(" | ".join(f"{kind} {', '.join(reacting)}".strip() for kind, reacting in notes(text)), checked)

    def test_nearly_every_note_gets_an_art(self):
        for wahlperiode in ("18", "19", "20", "21"):
            read = [kind for number, text, _ in self.sample if number == wahlperiode for kind, _ in notes(text)]
            self.assertGreaterEqual(len(read), 100)
            self.assertGreaterEqual(sum(kind in zwischenrufe.KINDS for kind in read) / len(read), 0.98, wahlperiode)


class HostileTextTests(unittest.TestCase):
    """docs/agents/review-checklist.md class 8: a long broken note stays cheap."""

    def test_long_runs(self):
        name = "Muster " * 3000
        for text in ("(" * 20000, "[" * 20000, " – " * 8000, "Beifall " * 5000, "Beifall bei der " * 3000, name, f"Beifall der Abg. {name}[",
                     f"{name}[SPD", "Erika Muster [SPD], an " + "die " * 5000, "Erika Muster [SPD]: " + "Ja – Beifall " * 3000,
                     "Beifall des Abg. " + "Muster [Beispiel] " * 2000, "Lebhafter " * 5000, "Bundesminister " * 4000, "CDU / " * 5000,
                     "Beifall bei Abgeordneten " + "Muster " * 3000 + "SPD", f"Abg. {name}[SPD]", f"{name}[SPD]" + "]" * 5000 + " a",
                     "Max Muster, Bundesminister, an " + "an die " * 3000):
            with self.subTest(text[:30]):
                start = time.process_time()
                read_comment(f"({text})")
                # gstack-timing-ok: the bound is the contract, one hostile note must not stall a run; it takes milliseconds
                self.assertLess(time.process_time() - start, 2)


if __name__ == "__main__":
    unittest.main()
