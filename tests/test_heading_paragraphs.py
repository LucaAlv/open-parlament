"""The paragraphs a Tagesordnungspunkt heading is printed in, kept in the report
(``heading_paragraphs``) beside the joined ``heading``."""
import copy
import contextlib
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import _support
import test_split_sections as split_sections
import build_site as build
import protocol_cut
import speech_kinds
import validate_dip_protocol as dip
import vote_links

REDE = ('<rede id="ID2190000100"><p klasse="redner"><redner id="11000001"><name><vorname>Erika</vorname>'
        '<nachname>Muster</nachname><fraktion>SPD</fraktion></name></redner>Erika Muster (SPD):</p>'
        '<p klasse="J_1">Meine Damen und Herren!</p>{inner}</rede>')
SPOKEN = '<p klasse="J_1">Meine Damen und Herren!</p>'


def rede_opening_with(lines):
    """The same Rede with ``lines`` between its speaker marker and the first spoken paragraph."""
    return REDE.format(inner="").replace(SPOKEN, lines + SPOKEN)


def protocol(*tops):
    """A Protokoll holding one <tagesordnungspunkt> per string of paragraphs."""
    body = "".join(f'<tagesordnungspunkt top-id="Tagesordnungspunkt {n}">{top}</tagesordnungspunkt>'
                   for n, top in enumerate(tops, start=1))
    return ('<dbtplenarprotokoll wahlperiode="21" sitzung-nr="900">'
            f'<sitzungsverlauf>{body}</sitzungsverlauf></dbtplenarprotokoll>')


def p(klasse, text):
    return f'<p klasse="{klasse}">{text}</p>'


def fields(*tops):
    return [dip.xml_top_fields(top) for top in dip.parse_protocol_xml(protocol(*tops))["agenda_items"]]


def paragraphs(item):
    return [(entry["klasse"], entry["text"]) for entry in item["heading_paragraphs"]]


class HeadingParagraphTests(unittest.TestCase):
    def test_every_t_paragraph_is_kept_in_printed_order_and_heading_is_as_before(self):
        item, = fields(p("T_NaS", "Beratung des Antrags") + p("T_fett", "Organspende stärken")
                       + p("T_Drs", "Drucksache 21/1") + p("T_NaS_NaS", "Ferner") + p("T_E_fett", "Ergänzend")
                       # Any other T_ class too: the XML has rare ones ("T_Ber.+Drs."), and no list names them.
                       + p("T_Sonst.+Neu", "Selten"))
        self.assertEqual(paragraphs(item), [
            ("T_NaS", "Beratung des Antrags"), ("T_fett", "Organspende stärken"), ("T_Drs", "Drucksache 21/1"),
            ("T_NaS_NaS", "Ferner"), ("T_E_fett", "Ergänzend"), ("T_Sonst.+Neu", "Selten")])
        self.assertEqual(item["heading"], "Beratung des Antrags Organspende stärken Ferner Ergänzend")

    def test_tabs_stay_and_other_whitespace_collapses(self):
        item, = fields(
            p("T_NaS", "\t\ta)\t–\tZweite   und\n dritte\xa0Beratung <a typ=\"druckseitennummer\" id=\"S1\">"
                       "<seite>12</seite><seitenbereich>A</seitenbereich></a>des Gesetzes  \n")
            + p("T_fett", "  \n\t ") + p("T_Drs", "\t\t\t\tDrucksache 21/7570"))
        self.assertEqual(paragraphs(item), [
            ("T_NaS", "\t\ta)\t–\tZweite und dritte Beratung des Gesetzes"),
            ("T_Drs", "\t\t\t\tDrucksache 21/7570")])
        self.assertEqual(item["heading"], "a) – Zweite und dritte Beratung des Gesetzes")

    def test_the_opener_of_a_zusatzpunkt_is_part_of_the_heading(self):
        # 21/114 TOP 4: "ZP 2 Beratung des Antrags" was left out, and its title stood without it.
        alone, beside = fields(
            p("T_ZP_NaS", "Fragestunde"),
            p("T_NaS", "4. Beratung des Antrags der Fraktion der AfD") + p("T_fett", "Beiträge senken") + p("T_Drs", "Drucksache 21/1")
            + p("T_ZP_NaS", "ZP 2 Beratung des Antrags der Fraktion Die Linke") + p("T_fett", "Rundfunk stärken") + p("T_Drs", "Drucksache 21/2"))
        self.assertEqual((paragraphs(alone), alone["heading"]), ([("T_ZP_NaS", "Fragestunde")], "Fragestunde"))
        self.assertEqual(beside["heading"], "4. Beratung des Antrags der Fraktion der AfD Beiträge senken "
                                            "ZP 2 Beratung des Antrags der Fraktion Die Linke Rundfunk stärken")

    def test_a_heading_holds_no_closing_line_no_correction_and_no_call(self):
        # 18/115 prints "Drucksache 18/5219" as T_E_fett, 18/224 TOP 2 its closing line as T_NaS, 21/28 a correction
        # below it as T_fett (18/204 with its wording), 18/33 Zusatzpunkt 12 the chair's next call as T_NaS.
        item, = fields(p("T_NaS", "Beratung des Antrags") + p("T_E_fett", "Drucksache 18/5219") + p("T_NaS", "Ich rufe den Tagesordnungspunkt 17 auf:")
                       + p("T_NaS", "(Schluss: 18.05 Uhr)") + p("T_fett", "Berichtigung")
                       + p("T_NaS", "202. Sitzung, Seite 20240 D, ist wie folgt zu lesen"))
        self.assertEqual(item["heading"], "Beratung des Antrags")

    def test_a_title_in_a_class_of_the_spoken_text_is_read(self):
        # It stands between the opener and the Drucksache and ends without a full stop: 18/215 Zusatzpunkt 1 (O),
        # 18/161 TOP 5 (J), 18/239 TOP 3 (J_1), 19/33 TOP 2 (Standard).
        for klasse, opener in (("O", "T_ZP_NaS"), ("J", "T_NaS"), ("J_1", "T_ZP_NaS"), ("Standard", "T_NaS")):
            with self.subTest(klasse=klasse):
                item, = fields(p(opener, "Beratung des Antrags der Fraktion der SPD") + p(klasse, "Klare Reduktionen im Flugverkehr schaffen")
                               + p("T_Drs", "Drucksache 18/9801") + p("J", "Ich eröffne die Aussprache."))
                self.assertEqual(item["heading"], "Beratung des Antrags der Fraktion der SPD Klare Reduktionen im Flugverkehr schaffen")
                self.assertIn((klasse, "Klare Reduktionen im Flugverkehr schaffen"), paragraphs(item))

    def test_other_heading_lines_in_a_class_of_the_spoken_text_are_read(self):
        for lines, heading in (
            # 18/170 Zusatzpunkt 5
            (p("T_fett", "Aktuelle Stunde") + p("O", "auf Verlangen der Fraktion DIE LINKE") + p("T_fett", "Haltung zu CETA"),
             "Aktuelle Stunde auf Verlangen der Fraktion DIE LINKE Haltung zu CETA"),
            # 19/217 TOP 5: no class at all, after the chair's call
            (p("J", "Ich rufe den Tagesordnungspunkt 5 auf:") + "<p>Beratung des Antrags der Bundesregierung</p>" + p("T_fett", "Fortsetzung"),
             "Beratung des Antrags der Bundesregierung Fortsetzung"),
            # 18/158 TOP 25: two such lines, one after the other
            (p("T_Drs", "Drucksache 18/7560") + p("J", "b) Beratung des Antrags der Abgeordneten") + p("J", "Ergänzung des Auftrages")
             + p("T_Drs", "Drucksache 18/7565"), "b) Beratung des Antrags der Abgeordneten Ergänzung des Auftrages"),
            # 18/159 TOP 19: the report and its Drucksache are both J
            (p("T_NaS", "a) – Zweite und dritte Beratung des Entwurfs") + p("T_Drs", "Drucksache 18/7676")
             + p("J", "– Bericht des Haushaltsausschusses (8. Ausschuss) gemäß § 96 der Geschäftsordnung") + p("J", "Drucksache 18/7677") + p("T_NaS", "b) Beratung des Antrags"),
             "a) – Zweite und dritte Beratung des Entwurfs – Bericht des Haushaltsausschusses (8. Ausschuss) gemäß § 96 der Geschäftsordnung b) Beratung des Antrags"),
            # 19/101 Zusatzpunkt 4
            (p("O", "Wahlvorschlag der Fraktion der AfD") + p("T_fett", "Wahl eines Stellvertreters"),
             "Wahlvorschlag der Fraktion der AfD Wahl eines Stellvertreters"),
        ):
            with self.subTest(heading=heading):
                self.assertEqual(fields(lines)[0]["heading"], heading)

    def test_a_title_printed_as_a_drucksache_line_is_read(self):
        # 20/173 TOP 7
        item, = fields(p("T_NaS", "Vereinbarte Debatte:") + p("T_Drs", "Zur aktuellen Europapolitik"))
        self.assertEqual(item["heading"], "Vereinbarte Debatte: Zur aktuellen Europapolitik")

    def test_spoken_words_between_heading_lines_are_no_heading(self):
        opener, title, paper = p("T_NaS", "Beratung des Antrags"), p("T_fett", "Titel"), p("T_Drs", "Drucksache 18/1")
        for spoken in ("Tagesordnungspunkt 3 b:", "Wir kommen zur", "Ich rufe auf die Tagesordnungspunkte 26 a und 26 b",
                       "Sind alle durch? – Dann schließe ich die Wahl", "(Ergänzung zu TOP 2)",
                       "Der Finanzausschuss empfiehlt in seiner Beschlussempfehlung, den Gesetzentwurf anzunehmen"):
            with self.subTest(spoken=spoken):
                item, = fields(opener + title + paper + p("J", spoken) + p("T_fett", "Zweite Beratung"))
                self.assertEqual(item["heading"], "Beratung des Antrags Titel Zweite Beratung")
        names, = fields(opener + p("AL_Namen", "Peter Altmaier") + title)
        self.assertEqual(names["heading"], "Beratung des Antrags Titel")

    def test_a_committees_report_below_a_drucksache_is_part_of_the_heading_in_every_class(self):
        # 19/42 TOP 27 and 1,829 more print it as T_NaS, 18/130 TOP 19 as O, 19/58 TOP 20 as J, 18/225 TOP 20 as T_Ueberweisung, 18/18 TOP 16 as T_Drs.
        report = "Beschlussempfehlung und Bericht des Finanzausschusses (7. Ausschuss)"
        for klasse in ("T_NaS", "O", "J", "T_Ueberweisung", "T_Drs"):
            with self.subTest(klasse=klasse):
                item, = fields(p("T_NaS", "Zweite und dritte Beratung des Entwurfs") + p("T_Drs", "Drucksache 18/1") + p(klasse, report)
                               + p("T_Drs", "Drucksache 18/2") + p("T_Ueberweisung", "Überweisungsvorschlag: Finanzausschuss")
                               + p("J", "Der Finanzausschuss empfiehlt in seiner Beschlussempfehlung, den Gesetzentwurf anzunehmen."))
                self.assertEqual(item["heading"], f"Zweite und dritte Beratung des Entwurfs {report}")

    def test_a_committees_report_is_part_of_the_heading_only_below_a_drucksache(self):
        report = "Beschlussempfehlung und Bericht des Finanzausschusses (7. Ausschuss)"
        for klasse, text in (("T_Ueberweisung", report), ("T_Drs", report), ("T_Drs", "Bericht des Haushaltsausschusses (8. Ausschuss)"),
                             ("T_Drs", "Zweite Beschlussempfehlung des Finanzausschusses")):
            with self.subTest(klasse=klasse, text=text):
                item, = fields(p("T_NaS", "Zweite und dritte Beratung des Entwurfs") + p(klasse, text) + p("T_Drs", "Drucksache 18/2"))
                self.assertEqual(item["heading"], "Zweite und dritte Beratung des Entwurfs")

    def test_every_opener_of_a_line_in_a_class_of_the_spoken_text_is_read_below_a_drucksache(self):
        # Below a Drucksache no opening line stands directly above, so only the words of the line itself say what it is.
        for text in ("– Beratung des Antrags der Fraktion der SPD", "– zu dem Antrag der Abgeordneten", "zu dem Antrag der Fraktion DIE LINKE",
                     "(Berichtszeitraum 1. Januar bis 31. Dezember 2015)", "Wahlvorschläge der Fraktionen CDU/CSU und SPD"):
            with self.subTest(text=text):
                item, = fields(p("T_NaS", "Beratung der Unterrichtung") + p("T_Drs", "Drucksache 18/1") + p("J", text) + p("T_Drs", "Drucksache 18/2"))
                self.assertEqual(item["heading"], f"Beratung der Unterrichtung {text}")

    def test_a_line_that_ends_a_sentence_is_no_heading_however_it_opens(self):
        for end in ".:!?":
            with self.subTest(end=end):
                item, = fields(p("O", f"Beratung des Antrags{end}") + p("T_Drs", "Drucksache 18/1"))
                self.assertEqual(item["heading"], "")

    def test_a_line_before_the_closing_line_of_the_sitting_is_no_heading(self):
        item, = fields(p("T_NaS", "Beratung des Antrags") + p("T_Drs", "Drucksache 18/1") + p("O", "Beratung ist damit abgeschlossen")
                       + p("T_Beratung", "(Schluss: 18.05 Uhr)"))
        self.assertEqual(item["heading"], "Beratung des Antrags")

    def test_what_stands_below_an_opening_line_is_not_always_its_title(self):
        for line in (p("J", "(Ergänzung zu TOP 2)"), p("J", "Drucksache 18/7677"), p("K_Kopf", "Deutscher Bundestag"), p("redner", "Erika Muster (SPD)")):
            with self.subTest(line=line):
                # The TOP alone: a whole sitting with a speaker marker outside a Rede is refused.
                top = ET.fromstring("<tagesordnungspunkt>" + p("T_NaS", "Beratung des Antrags") + line + p("T_fett", "Titel") + "</tagesordnungspunkt>")
                self.assertEqual(dip.joined_heading(dip.heading_paragraphs(top)), "Beratung des Antrags Titel")

    def test_a_drucksache_without_a_space_and_corrections_without_a_closing_line_are_no_heading(self):
        # 18/28 prints "Drucksache18/1050", 21/110 "Berichtigungen".
        item, = fields(p("T_NaS", "Beratung des Antrags") + p("T_E_fett", "Drucksache18/1050") + p("T_fett", "Berichtigungen") + p("T_fett", "Seite 7"))
        self.assertEqual(item["heading"], "Beratung des Antrags")

    def test_a_stage_direction_in_a_heading_class_is_no_heading(self):
        # 18/228 TOP 12, 19/45 Einzelplan 14, 19/42 TOP 27 and 19/52 TOP 17 print one as T_NaS; the name of a law or report in brackets stays.
        for text in ("(Unterbrechung von 17.46 bis 17.53 Uhr)", "(Beifall)", "(Die Parlamentarischen Geschäftsführer der Fraktionen begeben sich zum Präsidium)"):
            with self.subTest(text=text):
                item, = fields(p("T_NaS", "Beratung des Antrags") + p("T_NaS", text) + p("T_fett", "(Tätigkeitsbericht für das Jahr 2022)"))
                self.assertEqual(item["heading"], "Beratung des Antrags (Tätigkeitsbericht für das Jahr 2022)")

    def test_a_line_of_a_deeper_class_is_part_of_the_heading(self):
        for klasse in ("T_NaS_NaS", "T_ohne_NaS_NaS", "T_ZP_NaS_NaS", "T_E_fett", "T_NaS_NaS_Strich",
                       "T_ohne_NaS_NaS_Strich"):
            with self.subTest(klasse=klasse):
                alone, beside = fields(p(klasse, "Erste Beratung"), p("T_NaS", "Beratung") + p(klasse, "Erste Beratung"))
                self.assertEqual((alone["heading"], beside["heading"]), ("Erste Beratung", "Beratung Erste Beratung"))

    def test_deeper_classes_and_the_line_of_a_zusatzpunkt_join_in_printed_order(self):
        # 18/88 TOP 23, 18/63 TOP 5 and 18/103 TOP 23 print their own heading in the deeper classes.
        item, = fields(p("T_NaS_NaS", "23\ta)\tErste Beratung") + p("T_ZP_NaS", "ZP 2\tErste Beratung des Übereinkommens")
                       + p("T_E_fett", "Kroatien"))
        self.assertEqual(item["heading"], "23 a) Erste Beratung ZP 2 Erste Beratung des Übereinkommens Kroatien")

    def test_a_drucksache_printed_in_a_deeper_class_is_no_heading(self):
        # 18/115 TOP 36 prints "Drucksache 18/5219" as T_E_fett.
        beside, alone, plural = fields(p("T_NaS_NaS", "Erste Beratung") + p("T_E_fett", "\t\tDrucksache 18/5219"),
                                       p("T_E_fett", "Drucksache 18/5219"), p("T_E_fett", "Drucksachen 18/1, 18/2"))
        self.assertEqual([item["heading"] for item in (beside, alone, plural)], ["Erste Beratung", "", ""])
        self.assertEqual(paragraphs(alone), [("T_E_fett", "Drucksache 18/5219")])

    def test_a_top_with_such_a_heading_holds_no_called_drucksachen(self):
        # They stand in for a heading that is not printed (18/237 Zusatzpunkt 10).
        call = p("J", "Abstimmung über den Antrag auf Drucksache 18/12639.")
        restored, without = fields(p("T_NaS_NaS", "Beratung") + call, call)
        self.assertEqual((restored["called_drucksachen"], without["called_drucksachen"]), ([], ["18/12639"]))

    def test_a_wahl_printed_as_a_drucksachen_line_is_part_of_the_heading(self):
        # 18/159 Zusatzpunkt 4.
        wahl = p("T_Drs", "\tWahl der Mitglieder des Kuratoriums")
        alone, beside = fields(wahl + p("T_Drs", "Drucksache 18/7801"), p("T_NaS_NaS", "Beratung") + wahl)
        self.assertEqual((alone["heading"], beside["heading"]), ("Wahl der Mitglieder des Kuratoriums", "Beratung Wahl der Mitglieder des Kuratoriums"))

    def test_a_drucksache_a_transfer_a_closing_line_and_the_chairs_call_are_no_heading(self):
        for klasse, text in (("T_Drs", "Drucksache 18/1"), ("T_Drs", "Drucksache18/1050"), ("T_Drs", "Beschlussempfehlung"), ("T_Drs", "Berichterstattung:"),
                             ("T_Drs", "Wahlprüfungsausschuss"), ("T_Beratung", "(Schluss: 12.00 Uhr)"),
                             ("T_Ueberweisung", "Überweisungsvorschlag: Innenausschuss"), ("T_E_Drs", "Drucksache 18/2"),
                             ("T", "Ich rufe den Tagesordnungspunkt 1 auf:")):
            with self.subTest(klasse=klasse, text=text):
                item, = fields(p(klasse, text))
                self.assertEqual(item["heading"], "")

    def test_a_top_titel_element_is_kept_and_is_the_heading(self):
        # 18/1 and 18/2 print every heading so.
        titel = "<top-titel>Beschlussfassung über die </top-titel><top-titel>–\tGeschäftsordnung  des Bundestages </top-titel>"
        alone, beside = fields(titel + "<top-titel> </top-titel>", titel + p("T_Beratung", "(Schluss: 12.00 Uhr)"))
        lines = [("top-titel", "Beschlussfassung über die"), ("top-titel", "–\tGeschäftsordnung des Bundestages")]
        self.assertEqual(paragraphs(alone), lines)
        self.assertEqual(paragraphs(beside), lines + [("T_Beratung", "(Schluss: 12.00 Uhr)")])
        for item in (alone, beside):
            self.assertEqual(item["heading"], "Beschlussfassung über die – Geschäftsordnung des Bundestages")

    def test_a_paragraph_after_a_rede_is_kept_and_chair_and_speech_text_are_not(self):
        item, = fields(p("T_NaS", "Beratung") + REDE.format(inner=p("T_fett", "In der Rede"))
                       + p("J", "Ich schließe die Aussprache.") + p("T_fett", "Dritte Beratung"))
        self.assertEqual(paragraphs(item), [("T_NaS", "Beratung"), ("T_fett", "Dritte Beratung")])
        self.assertEqual(item["heading"], "Beratung Dritte Beratung")

    def test_an_opening_line_in_the_class_of_the_spoken_text_is_the_heading(self):
        # 18/228 TOP 10.
        item, = fields(p("O", "Zweite und dritte Beratung des Entwurfs eines Gesetzes") + p("T_Drs", "Drucksache 18/11300")
                       + p("J", "Ich eröffne die Aussprache."))
        self.assertEqual(paragraphs(item), [("O", "Zweite und dritte Beratung des Entwurfs eines Gesetzes"),
                                            ("T_Drs", "Drucksache 18/11300")])
        self.assertEqual(item["heading"], "Zweite und dritte Beratung des Entwurfs eines Gesetzes")

    def test_such_an_opening_line_stands_before_a_bold_title_and_before_a_later_reading(self):
        # 19/39 Zusatzpunkt 7, 19/25 Zusatzpunkt 1, and 18/130 TOP 22 with a page mark added after the line.
        page = '<a id="S1" typ="druckseitennummer"><seite>12</seite><seitenbereich>A</seitenbereich></a>'
        title, debate, reading = fields(
            p("O", "Beratung des Antrags der Fraktion der SPD") + p("T_fett", "Schienenlärm mindern") + p("T_Drs", "Drucksache 19/1"),
            p("O", "Vereinbarte Debatte") + p("T_fett", "zur aktuellen Lage in Syrien"),
            p("O", "Zweite Beratung und Schlussabstimmung des Entwurfs eines Gesetzes") + page + p("T_Drs", "Drucksache 18/5579")
            + p("J", "Wir kommen zur Abstimmung.") + p("T_fett", "Zweite Beratung") + p("O", "und Schlussabstimmung."))
        self.assertEqual(title["heading"], "Beratung des Antrags der Fraktion der SPD Schienenlärm mindern")
        self.assertEqual(debate["heading"], "Vereinbarte Debatte zur aktuellen Lage in Syrien")
        self.assertEqual(reading["heading"], "Zweite Beratung und Schlussabstimmung des Entwurfs eines Gesetzes Zweite Beratung")

    def test_every_reading_opens_such_a_line(self):
        for opener in ("Beratung", "Erste Beratung", "Zweite Beratung", "Dritte Beratung", "Zweite und dritte Beratung"):
            with self.subTest(opener=opener):
                item, = fields(p("O", f"{opener} des Entwurfs eines Gesetzes") + p("T_Drs", "Drucksache 19/1686"))
                self.assertEqual(item["heading"], f"{opener} des Entwurfs eines Gesetzes")

    def test_such_an_opening_line_joins_a_title_printed_in_a_deeper_class(self):
        item, = fields(p("O", "Beratung des Antrags der Fraktion der SPD") + p("T_E_fett", "Schienenlärm mindern")
                       + p("T_E_fett", "Drucksache 19/1"))
        self.assertEqual(item["heading"], "Beratung des Antrags der Fraktion der SPD Schienenlärm mindern")

    def test_what_the_chair_says_in_that_class_is_no_heading(self):
        for text, following in (("Wir kommen zur Beratung des Antrags.", p("T_Drs", "Drucksache 21/1")),
                                ("Beschlussempfehlung des Ausschusses", p("T_Drs", "Drucksache 21/1")),
                                ("Beratungen dauern an.", p("T_Drs", "Drucksache 21/1")),
                                ("Beratung des Antrags", p("J", "Ich eröffne die Aussprache.") + p("T_Drs", "Drucksache 21/1")),
                                ("Beratung des Antrags", p("T", "Ich rufe den Tagesordnungspunkt 2 auf:")),
                                ("Beratung des Antrags", "")):
            with self.subTest(text=text, following=following):
                item, = fields(p("O", text) + following)
                self.assertEqual(item["heading"], "")
                self.assertNotIn("O", [klasse for klasse, _ in paragraphs(item)])
        inside, = fields(REDE.format(inner=p("O", "Beratung des Antrags") + p("T_Drs", "Drucksache 21/1")))
        self.assertEqual((inside["heading"], inside["heading_paragraphs"]), ("", []))

    def test_a_top_without_t_paragraphs_has_an_empty_list(self):
        item, = fields(p("J", "Wir kommen zur Abstimmung."))
        self.assertEqual((item["heading_paragraphs"], item["heading"]), ([], ""))

    def test_an_adopted_top_has_an_empty_list_unless_its_paragraphs_moved_in(self):
        xml = (_support.FIXTURES / "reden-outside-tops" / "18-49.xml").read_text(encoding="utf-8")
        items = [dip.xml_top_fields(top) for top in dip.parse_protocol_xml(xml)["agenda_items"]]
        self.assertEqual([e["klasse"] for e in items[0]["heading_paragraphs"]],
                         ["T_NaS", "T_Drs", "T_Ueberweisung", "T_NaS", "T_fett", "T_Drs", "T_Ueberweisung"])
        self.assertEqual(items[1]["heading_paragraphs"], [])

    # Value: protects=a replay finds an item whose label repeats after a rule reads more of its heading (18/51 TOP 3);
    #   fails_when=it is looked up by the joined heading alone; why_new=the heading rule changed; seam=replay
    def test_a_replay_pairs_items_of_one_label_by_their_printed_lines(self):
        def top(title):
            return ('<tagesordnungspunkt top-id="Tagesordnungspunkt 3">' + p("T_NaS", "Beratung der Beschlussempfehlung")
                    + p("T_E_fett", title) + "</tagesordnungspunkt>")
        xml = protocol().replace("<sitzungsverlauf>", "<sitzungsverlauf>" + top("Haushaltsrechnung") + top("Vermögensrechnung"))
        parsed = dip.parse_protocol_xml(xml)
        # As the rule before read them: both headings are the first line.
        old = [{"index": t["index"], **dip.xml_top_fields(t), "heading": "Beratung der Beschlussempfehlung"} for t in parsed["agenda_items"]]
        paired = dip.replay_top_map({"agenda_items": old}, parsed)
        self.assertEqual({index: t["index"] for index, t in paired.items()}, {t["index"]: t["index"] for t in parsed["agenda_items"]})

    # Value: protects=a replay refuses an item that holds no heading line, no Rede and another heading than each TOP of its label;
    #   fails_when=an empty list of lines counts as found in every TOP, so the neighbours alone choose one; why_new=the lookup by
    #   printed lines is new; seam=replay
    def test_a_replay_refuses_an_item_of_a_repeated_label_that_nothing_identifies(self):
        xml = protocol(p("T_NaS", "Erste Beratung"), p("T_NaS", "Fragestunde"), p("T_NaS", "Dritte Beratung")).replace("Tagesordnungspunkt 3", "Tagesordnungspunkt 1")
        parsed = dip.parse_protocol_xml(xml)
        old = [{"index": t["index"], **dip.xml_top_fields(t)} for t in parsed["agenda_items"]]
        old[0].update(heading="Wahl", heading_paragraphs=[])
        with self.assertRaisesRegex(ValueError, "ambiguous or missing source TOP"):
            dip.replay_top_map({"agenda_items": old}, parsed)

    def test_the_parse_stamps_the_heading_paragraphs_version(self):
        summary = dip.contribution_summary(dip.parse_protocol_xml(protocol(p("T_NaS", "Beratung")))["agenda_items"])
        self.assertEqual(summary["heading_paragraphs_version"], dip.HEADING_PARAGRAPHS_VERSION)


def cut_protocol(beginn, *sections):
    """A Protokoll with paragraphs in <sitzungsbeginn> and one section per (top-id, content)."""
    body = "".join(f'<tagesordnungspunkt top-id="{label}">{content}</tagesordnungspunkt>' for label, content in sections)
    return ('<dbtplenarprotokoll wahlperiode="21" sitzung-nr="900">'
            f'<sitzungsverlauf><sitzungsbeginn>{beginn}</sitzungsbeginn>{body}</sitzungsverlauf></dbtplenarprotokoll>')


class HeadingInAnotherSectionTests(unittest.TestCase):
    """docs/source-errors.md E23: the source ends the section before too late, so that the heading of an item, or its
    first line, stands in <sitzungsbeginn> or at the end of the last <rede> before it."""

    BUDGET = (p("T_NaS", "a) Erste Beratung des Haushaltsgesetzes 2016") + p("T_Drs", "Drucksache 18/5500")
              + p("T_NaS", "b) Beratung der Unterrichtung") + p("T_fett", "Finanzplan des Bundes 2015 bis 2019")
              + p("T_Drs", "Drucksache 18/5501"))
    BUDGET_HEADING = "a) Erste Beratung des Haushaltsgesetzes 2016 b) Beratung der Unterrichtung Finanzplan des Bundes 2015 bis 2019"

    def items(self, xml):
        return [dip.xml_top_fields(top) for top in dip.parse_protocol_xml(xml)["agenda_items"]]

    # Value: protects=the heading, Drucksachen and paragraphs of an item the chair called before its section opens (18/15, 18/119);
    #   fails_when=the item stays without a heading; why_new=five items had none; seam=parse
    def test_an_item_called_in_sitzungsbeginn_gets_the_heading_printed_there(self):
        zusatz = (p("T_ZP_NaS", "ZP 7 Erste Beratung zum Abgeordnetengesetz") + p("T_Drs", "Drucksache 18/477")
                  + p("T_ZP_NaS", "ZP 8 Erste Beratung zur Abgeordnetenbestechung") + p("T_Drs", "Drucksache 18/476"))
        zusatz = zusatz.replace("</p><p", '</p><a id="S1107"/><p', 2)  # a page may end inside the lines
        item, other = self.items(cut_protocol(
            p("J", "Ich rufe nun die Zusatzpunkte 7 bis 9 unserer Tagesordnung auf:") + zusatz + p("J", "Ich eröffne die Aussprache."),
            ("Zusatztagesordnungspunkt 7", REDE.format(inner="")), ("Tagesordnungspunkt 14", p("T_NaS", "Beratung"))))
        self.assertEqual(item["heading"], "ZP 7 Erste Beratung zum Abgeordnetengesetz ZP 8 Erste Beratung zur Abgeordnetenbestechung")
        self.assertEqual([doc["dokumentnummer"] for doc in item["xml_drucksachen"]], ["18/477", "18/476"])
        self.assertEqual(other["heading"], "Beratung")

    # Value: protects=the last round of a budget reading, two sections on, has the heading of the budget bill the chair names it by
    #   (18/122, 19/34, 19/50); fails_when=only the first section is looked at; why_new=four items had none; seam=parse
    def test_the_last_round_of_a_budget_reading_gets_the_heading_of_the_budget_bill(self):
        for call in ("Ich begrüße Sie zum letzten Tag unserer Haushaltsberatungen – Tagesordnungspunkt 1 –, die wir nun fortsetzen:",
                     "Wir setzen die Haushaltsberatungen – Tagesordnungspunkte 1 a und 1 b – fort:"):
            with self.subTest(call=call):
                plan, last = self.items(cut_protocol(p("J", call) + self.BUDGET,
                                                     ("Einzelplan 11", REDE.format(inner="")), ("Tagesordnungspunkt 1", p("J", "Schlussrunde."))))
                self.assertEqual((plan["heading"], last["heading"]), ("", self.BUDGET_HEADING))
                self.assertEqual([doc["dokumentnummer"] for doc in last["xml_drucksachen"]], ["18/5500", "18/5501"])

    # Value: protects=no item takes a heading the chair did not call it by; fails_when=the number, the kind of item or the call is not
    #   checked, or a heading is overwritten; why_new=<sitzungsbeginn> also lists the items added to the agenda; seam=parse
    def test_lines_in_sitzungsbeginn_stay_where_no_call_names_the_item(self):
        call = p("J", "Ich rufe den Tagesordnungspunkt 1 auf:")
        for case, beginn, section in (
                ("another number", call, ("Tagesordnungspunkt 10", "")), ("another kind", call, ("Zusatzpunkt 1", "")),
                ("a longer number", p("J", "Ich rufe den Tagesordnungspunkt 10 auf:"), ("Tagesordnungspunkt 1", "")),
                ("a list of additions", p("J", "die Tagesordnung um die aufgeführten Punkte zu erweitern:"), ("Tagesordnungspunkt 1", "")),
                ("no call right before", call + p("J", "Bitte sehr."), ("Tagesordnungspunkt 1", "")),
                ("a last round under its own label", call, ("Schlussrunde", ""))):
            with self.subTest(case):
                item, = self.items(cut_protocol(beginn + self.BUDGET, section))
                self.assertEqual((item["heading"], item["xml_drucksachen"]), ("", []))
        with self.subTest("two items of that number without a heading"):
            both = self.items(cut_protocol(call + self.BUDGET, ("Tagesordnungspunkt 1", ""), ("Tagesordnungspunkt 1", "")))
            self.assertEqual([item["heading"] for item in both], ["", ""])
        own, = self.items(cut_protocol(call + self.BUDGET, ("Tagesordnungspunkt 1", p("T_NaS", "Eigene Überschrift"))))
        self.assertEqual(own["heading"], "Eigene Überschrift")

    # Value: protects=an item whose first line ends the <rede> before it has that line in its heading and its Drucksache, and the
    #   item before loses both (18/46, 18/82, 18/33 where the chair misnames Zusatzpunkt 12), and so has every later opening line of
    #   the item; fails_when=the line stays in the Rede, or one is dropped beside the title's class, so that two motions seem to come
    #   from one Fraktion; why_new=eight items lacked it; seam=parse
    def test_the_opening_line_that_ends_the_rede_before_goes_to_its_item(self):
        first = ('<p klasse="T_Drs">Drucksache <a href="https://dserver.bundestag.de/btd/18/017/1801773.pdf">18/1773</a></p>')
        for call, label, line, rest in (
                ("Ich rufe die Tagesordnungspunkte 32 a bis 32 f sowie den Zusatzpunkt 3 auf:", "Tagesordnungspunkt 32", "32 a) Erste Beratung", "b) Beratung"),
                ("Ich rufe jetzt die Zusatzpunkte 4 und 5 auf:", "Zusatztagesordnungspunkt 4", "ZP 4 Beratung des Antrags", "Ja zur Meinungsfreiheit"),
                ("Ich rufe den Tagesordnungspunkt 12 auf:", "Zusatztagesordnungspunkt 12", "ZP 12 Beratung des Antrags", "Düngerecht novellieren")):
            with self.subTest(call=call):
                before, item = self.items(cut_protocol(
                    "", ("Tagesordnungspunkt 6", p("T_NaS", "Davor") + REDE.format(inner="<name>Vizepräsident Peter Hintze:</name>"
                         + p("J", call) + p("T_ZP_NaS", line) + first)),
                    (label, p("T_fett", rest) + p("T_Drs", "Drucksache 18/1873") + p("T_ZP_NaS", "ZP 5 Beratung"))))
                self.assertEqual((before["heading"], before["xml_drucksachen"]), ("Davor", []))
                self.assertEqual(item["heading"], f"{line} {rest} ZP 5 Beratung")  # else the first mover stands for both motions
                self.assertEqual([doc["dokumentnummer"] for doc in item["xml_drucksachen"]], ["18/1773", "18/1873"])

    # Value: protects=the chair's call, printed in a heading class at the end of a Rede (18/112 TOP 11), and lines of another item
    #   never become a heading; fails_when=any T_ line there moves; why_new=16 such calls stand there; seam=parse
    def test_the_chairs_call_at_the_end_of_a_rede_is_no_heading(self):
        for case, tail in (("the call", p("J", "Die Überweisung ist so beschlossen.") + p("T_NaS", "Ich rufe den Tagesordnungspunkt 11 auf:")),
                           ("the call in class T", p("T", "Ich rufe den Tagesordnungspunkt 11 auf:")),
                           ("another item", p("J", "Ich rufe den Tagesordnungspunkt 10 auf:") + p("T_NaS", "Beratung des Antrags")),
                           ("words after the line", p("J", "Ich rufe den Tagesordnungspunkt 11 auf:") + p("T_NaS", "Beratung des Antrags") + p("J", "Bitte."))):
            with self.subTest(case):
                _before, item = self.items(cut_protocol("", ("Tagesordnungspunkt 9", REDE.format(inner=tail)),
                                                        ("Tagesordnungspunkt 11", p("T_NaS", "Vereinbarte Debatte"))))
                self.assertEqual(item["heading"], "Vereinbarte Debatte")

    # Value: protects=a replay gives an item the DIP position its restored heading matches, as an online build does (18/15: the 9 Reden
    #   had no Politikfeld), and every other item what the rule gives it now, so a replayed sitting equals one built online;
    #   fails_when=an item nothing changed for keeps the positions of the build that fetched it; why_new=46 items of the store of
    #   2026-12-30 lacked 103 positions; seam=reparse
    def test_a_replay_matches_the_dip_records_of_every_item_again(self):
        parsed = dip.parse_protocol_xml(cut_protocol(
            p("J", "Ich rufe die Zusatzpunkte 7 bis 9 auf:") + p("T_ZP_NaS", "ZP 7 Erste Beratung des Gesetzes zur Änderung des Abgeordnetengesetzes"),
            ("Zusatztagesordnungspunkt 7", REDE.format(inner="")), ("Tagesordnungspunkt 14", p("T_NaS", "Digitales Zeitalter") + REDE.replace("0100", "0200").format(inner=""))))
        for top, page in zip(parsed["agenda_items"], (1107, 1120)):
            top["page_range"] = {end: {"page": page, "quadrant": "C"} for end in ("start", "end")}
        records = [split_sections.position("law", "Gesetz zur Änderung des Abgeordnetengesetzes", 1107, 1120),
                   split_sections.position("motion", "Digitales Zeitalter", 1120, 1141)]
        report = split_sections.report_of(parsed, records)
        report["agenda_items"][0].update(heading="", heading_paragraphs=[])
        report["agenda_items"][1]["api"] = dip.no_api_fields()
        report["protocol"].update(reviewed_digest=parsed.get("reviewed_digest"), uncached_vorgaenge=["held"])
        dip.reparse_report_xml(report, parsed, {})
        self.assertNotIn("uncached_vorgaenge", report["protocol"])  # a note of older replays, which nothing reads any more
        self.assertEqual([[position["id"] for position in item["api"]["positions"]] for item in report["agenda_items"]], [["law"], ["motion"]])
        self.assertEqual(report["validation_summary"]["tops_with_api_positions"], 2)
        once = copy.deepcopy(report)
        dip.reparse_report_xml(report, parsed, {})
        self.assertEqual(report, once)
        # A Vorgang the DIP cache holds only later reaches the item then, and still no other item.
        law = {"dokumentnummer": "18/477", "vorgang_id": "Vlaw"}
        dip.reparse_report_xml(report, parsed, {"Vlaw": {"drucksachen": [law]}})
        self.assertEqual([[doc["dokumentnummer"] for doc in item["api"]["linked_drucksachen"]] for item in report["agenda_items"]], [["18/477"], []])
        # Papers the report got online stay when the cache does not hold their Vorgang.
        dip.reparse_report_xml(report, parsed, {})
        self.assertEqual([doc["dokumentnummer"] for doc in report["agenda_items"][0]["api"]["linked_drucksachen"]], ["18/477"])

    # Value: protects=a report without the sitting's DIP records keeps the positions it holds; fails_when=the replay matches it against
    #   nothing; why_new=every item is matched on every replay; seam=reparse
    def test_a_replay_leaves_a_report_without_dip_records_alone(self):
        parsed = dip.parse_protocol_xml(cut_protocol("", ("Tagesordnungspunkt 9", p("T_NaS", "Digitales Zeitalter") + REDE.format(inner="")),
                                                     ("Tagesordnungspunkt 11", p("T_NaS", "Vereinbarte Debatte"))))
        parsed["agenda_items"][0]["page_range"] = {end: {"page": 1120, "quadrant": "C"} for end in ("start", "end")}
        report = split_sections.report_of(parsed, [split_sections.position("motion", "Digitales Zeitalter", 1120, 1141)], known=("motion",))
        for records in ({}, {"aktivitaeten": []}):
            with self.subTest(records):
                report["api_records"] = records
                dip.reparse_report_xml(report, parsed, {})
                self.assertEqual([position["id"] for position in report["agenda_items"][0]["api"]["positions"]], ["motion"])

    # Value: protects=a rule for lost spaces or divided compounds leaves an item's DIP records as they are; fails_when=any other
    #   spelling of the heading counts as another heading; why_new=the comparison is new; seam=reparse
    def test_a_heading_that_differs_only_in_its_spaces_is_not_matched_again(self):
        parsed = dip.parse_protocol_xml(protocol(p("T_NaS", "Vereinbarte Debatte")))
        report = split_sections.report_of(parsed, [split_sections.position("other", "Ein Antrag", 1107)], known=["other"])
        report["agenda_items"][0]["heading"] = "VereinbarteDebatte"
        dip.reparse_report_xml(report, parsed, {})
        [item] = report["agenda_items"]
        self.assertEqual((item["heading"], [position["id"] for position in item["api"]["positions"]]), ("Vereinbarte Debatte", ["other"]))
        self.assertNotIn("heading_changed", item["api"])

    # Value: protects=an item whose heading an earlier replay restored, before replays left the mark ``heading_changed``, still gets the
    #   Drucksachen of a Vorgang cached only now; fails_when=only marked items are matched again; why_new=the mark made the test above
    #   pass without this rule; seam=reparse
    def test_a_vorgang_cached_later_reaches_an_item_restored_before_replays_marked_it(self):
        parsed = dip.parse_protocol_xml(cut_protocol(
            p("J", "Ich rufe die Zusatzpunkte 7 bis 9 auf:") + p("T_ZP_NaS", "ZP 7 Vereinbarte Debatte"), ("Zusatztagesordnungspunkt 7", REDE.format(inner=""))))
        parsed["agenda_items"][0]["page_range"] = {end: {"page": 1107, "quadrant": "C"} for end in ("start", "end")}
        report = split_sections.report_of(parsed, [split_sections.position("debate", "Vereinbarte Debatte", 1107)], known=["debate"])
        report["protocol"]["uncached_vorgaenge"] = ["Vdebate"]
        paper = {"dokumentnummer": "18/477", "vorgang_id": "Vdebate"}
        dip.reparse_report_xml(report, parsed, {"Vdebate": {"drucksachen": [paper]}})
        self.assertEqual(report["agenda_items"][0]["api"]["linked_drucksachen"], [paper])

    # Value: protects=an item a longer heading gives a Vorgang gets its Drucksachen when the DIP cache holds the Vorgang only at a
    #   later replay, as one replay with the full cache gives them (19/107 Tagesordnungspunkt 6); fails_when=the later replay sees the
    #   heading unchanged and drops the note of the missing Vorgang; why_new=only restored headings and moved pages came back; seam=reparse
    def test_a_vorgang_cached_later_reaches_an_item_whose_heading_changed(self):
        parsed = dip.parse_protocol_xml(protocol(p("T_NaS", "Vereinbarte Debatte") + REDE.format(inner="")))
        parsed["agenda_items"][0]["page_range"] = {end: {"page": 1107, "quadrant": "C"} for end in ("start", "end")}
        report = split_sections.report_of(parsed, [split_sections.position("debate", "Vereinbarte Debatte", 1107)])
        report["agenda_items"][0]["heading"] = "Debatte"
        dip.reparse_report_xml(report, parsed, {})
        self.assertEqual(report["protocol"]["uncached_vorgaenge"], ["Vdebate"])
        paper = {"dokumentnummer": "18/477", "vorgang_id": "Vdebate"}
        dip.reparse_report_xml(report, parsed, {"Vdebate": {"drucksachen": [paper]}})
        self.assertEqual(report["agenda_items"][0]["api"]["linked_drucksachen"], [paper])
        self.assertNotIn("uncached_vorgaenge", report["protocol"])

    # Value: protects=two sections of one label and one old heading keep their own votes when a rule reads more of the first one's
    #   heading; fails_when=the heading alone decides, so the first item takes the second section; why_new=the heading rule was
    #   asked before the Rede-IDs; seam=reparse
    def test_sections_of_one_label_pair_by_their_reden_before_their_headings(self):
        parsed = dip.parse_protocol_xml(protocol(
            p("T_NaS", "Beratung") + p("T_fett", "Erster Antrag") + REDE.format(inner=""),
            p("T_NaS", "Beratung") + REDE.replace("0100", "0200").format(inner="")).replace("Tagesordnungspunkt 2", "Tagesordnungspunkt 1"))
        report = split_sections.report_of(parsed)
        for item, vote in zip(report["agenda_items"], ("first", "second")):
            item.update(heading="Beratung", heading_paragraphs=item["heading_paragraphs"][:1], votes=[{"id": vote}])
        dip.reparse_report_xml(report, parsed, {})
        self.assertEqual([(item["votes"][0]["id"], item["heading"], item["xml_speakers"][0]["rede_id"]) for item in report["agenda_items"]],
                         [("first", "Beratung Erster Antrag", "ID2190000100"), ("second", "Beratung", "ID2190000200")])

    # Value: protects=an item whose heading changed keeps its positions where the report stores no DIP records to match it with;
    #   fails_when=it is matched with nothing, which empties it; why_new=a changed heading alone leads to a match now; seam=reparse
    def test_a_replay_leaves_the_items_of_a_report_without_dip_records_alone(self):
        parsed = dip.parse_protocol_xml(protocol(p("T_NaS", "Vereinbarte Debatte")))
        report = split_sections.report_of(parsed, [split_sections.position("debate", "Vereinbarte Debatte", 1107)], known=["debate"])
        report["agenda_items"][0]["heading"] = "Debatte"
        del report["api_records"]
        dip.reparse_report_xml(report, parsed, {})
        [item] = report["agenda_items"]
        self.assertEqual((item["heading"], [position["id"] for position in item["api"]["positions"]]), ("Vereinbarte Debatte", ["debate"]))

    # Value: protects=a replay matches the DIP records again for an item whose opening line ended the Rede before it (18/33 TOP 24 gains
    #   position 125116 and six Drucksachen); fails_when=restore_cut_headings restores that line without naming the item; why_new=the
    #   replay above only reads <sitzungsbeginn>; seam=reparse; no_claim=an online build, which matches every item anyway
    def test_a_replay_matches_again_when_the_opening_line_ended_the_rede_before(self):
        parsed = dip.parse_protocol_xml(cut_protocol(
            "", ("Tagesordnungspunkt 6", REDE.format(inner=p("J", "Ich rufe die Tagesordnungspunkte 24 a bis 24 d auf:")
                 + p("T_ZP_NaS", "24 a) Erste Beratung des Gesetzes zum Luftverkehrsabkommen mit Georgien"))),
            ("Tagesordnungspunkt 24", p("T_NaS", "b) Stadtentwicklungsbericht") + REDE.replace("0100", "0200").format(inner=""))))
        for top, page in zip(parsed["agenda_items"], (2700, 2720)):
            top["page_range"] = {end: {"page": page, "quadrant": "C"} for end in ("start", "end")}
        report = split_sections.report_of(parsed, [
            split_sections.position("georgia", "Gesetz zum Luftverkehrsabkommen mit Georgien", 2720, 2720),
            split_sections.position("city", "Stadtentwicklungsbericht", 2720, 2720)])
        cached = report["agenda_items"][1]
        self.assertIn("Georgien", cached["heading"])
        cached.update(heading="b) Stadtentwicklungsbericht", heading_paragraphs=[])
        report["protocol"]["reviewed_digest"] = parsed.get("reviewed_digest")
        dip.reparse_report_xml(report, parsed, {})
        self.assertEqual([[position["id"] for position in item["api"]["positions"]] for item in report["agenda_items"]], [[], ["georgia", "city"]])


class HeadingInsideTheFirstRedeTests(unittest.TestCase):
    """19/1, 19/9 and 19/19 file the heading lines of five TOPs inside the TOP's first <rede>."""

    HEADING = p("T_NaS", "1.\tVereinbarte Debatte") + p("T_fett", "55 Jahre Élysée-Vertrag")

    def heading(self, *tops):
        return fields(*tops)[0]["heading"]

    def test_the_lines_right_after_the_speaker_marker_are_the_heading(self):
        item, = fields(rede_opening_with(self.HEADING) + p("T_Beratung", "(Schluss: 13.08 Uhr)"))
        self.assertEqual(item["heading"], "1. Vereinbarte Debatte 55 Jahre Élysée-Vertrag")
        self.assertEqual(paragraphs(item), [("T_NaS", "1.\tVereinbarte Debatte"), ("T_fett", "55 Jahre Élysée-Vertrag"),
                                            ("T_Beratung", "(Schluss: 13.08 Uhr)")])

    def test_the_lines_right_after_the_chairs_call_of_this_top_are_the_heading(self):
        call = p("T", "Damit rufe ich nun den Tagesordnungspunkt 1 auf:")
        item, = fields(REDE.format(inner=call + self.HEADING + p("T_Drs", "Drucksache 19/2")))
        self.assertEqual(item["heading"], "1. Vereinbarte Debatte 55 Jahre Élysée-Vertrag")
        self.assertEqual(paragraphs(item)[-1], ("T_Drs", "Drucksache 19/2"))

    def test_lines_after_a_spoken_word_or_the_call_of_another_top_are_not(self):
        self.assertEqual(self.heading(REDE.format(inner=self.HEADING)), "")
        call = p("T", "Damit rufe ich nun den Tagesordnungspunkt 1 auf:")
        self.assertEqual(self.heading(REDE.format(inner=call + p("J", "Bitte.") + self.HEADING)), "")
        for other in ("Tagesordnungspunkt 2", "Tagesordnungspunkt 10", "Tagesordnungspunkt 1 0", "Tagesordnungspunkt 1 a",
                      "Tagesordnungspunkt 1a", "Tagesordnungspunkt 1.2", "Zusatzpunkt 1"):
            with self.subTest(other=other):
                self.assertEqual(self.heading(REDE.format(inner=p("T", f"Ich rufe {other} auf:") + self.HEADING)), "")

    def test_a_roman_numeral_is_not_read_as_a_longer_one(self):
        called = REDE.format(inner=p("T", "Ich rufe Tagesordnungspunkt III auf:") + self.HEADING)
        for own, heading in (("I", ""), ("III", "1. Vereinbarte Debatte 55 Jahre Élysée-Vertrag")):
            with self.subTest(own=own):
                xml = protocol(called).replace('top-id="Tagesordnungspunkt 1"', f'top-id="Tagesordnungspunkt {own}"')
                self.assertEqual(dip.xml_top_fields(dip.parse_protocol_xml(xml)["agenda_items"][0])["heading"], heading)

    def test_only_the_first_rede_standing_first_in_the_top_is_read(self):
        opening = rede_opening_with(self.HEADING)
        second = opening.replace("ID2190000100", "ID2190000200")
        self.assertEqual(self.heading(REDE.format(inner="") + second), "")
        self.assertEqual(self.heading(p("J", "Wir beginnen.") + opening), "")

    def test_a_top_with_a_heading_of_its_own_keeps_it_and_its_list(self):
        item, = fields(rede_opening_with(self.HEADING) + p("T_NaS", "Beratung"))
        self.assertEqual((item["heading"], paragraphs(item)), ("Beratung", [("T_NaS", "Beratung")]))

    def test_a_closing_line_at_the_opening_is_no_heading_and_not_listed(self):
        item, = fields(rede_opening_with(p("T_Beratung", "(Schluss: 13.08 Uhr)")))
        self.assertEqual((item["heading"], paragraphs(item)), ("", []))


class HeadingStaleTests(unittest.TestCase):
    def report(self, **summary):
        current = {"speech_kinds_version": speech_kinds.VERSION, "vote_inputs_version": vote_links.INPUTS_VERSION,
                   "cut_rule_version": protocol_cut.CUT_RULE_VERSION, "protocol_cut": None,
                   "heading_paragraphs_version": dip.HEADING_PARAGRAPHS_VERSION}
        protocol_fields = {"dokumentnummer": "21/7", "xml_url": "https://example.test/21-7.xml"}
        return _support.stamp_reviewed({"protocol": protocol_fields, "validation_summary": {**current, **summary}})

    def test_a_report_without_the_current_version_is_stale_for_heading(self):
        self.assertEqual(build.stale_causes(self.report()), ())
        # 1: the list before it held <top-titel> and the opening lines of the first <rede>.
        # 2: before the opening line in class O and the heading of 18/89.
        # pregate-literal: HEADING_PARAGRAPHS_VERSION=1 the old version a report was written with, the input under test
        for version in (None, 1, 2, dip.HEADING_PARAGRAPHS_VERSION + 1):
            with self.subTest(version=version):
                old = self.report(heading_paragraphs_version=version)
                self.assertEqual(build.stale_causes(old), ("heading",))
                with self.assertRaises(build.CachedReportError) as caught:
                    build.require_parsed_reports([{"report": old}])
                # pregate-literal: HEADING_PARAGRAPHS_VERSION=1 the 1 is a count of reports; the version comes from the constant
                self.assertIn(f"1 predate the current heading paragraphs ({dip.HEADING_PARAGRAPHS_VERSION}) (21/7)",
                              str(caught.exception))  # pregate-literal: VERSION=21 the Wahlperiode of 21/7, not the speech rule

    def test_a_cached_report_is_reread_from_its_xml_and_then_current(self):
        xml = protocol(p("T_NaS", "Beratung") + p("T_Drs", "\tDrucksache 21/1"))
        item = dip.xml_top_fields(dip.parse_protocol_xml(xml)["agenda_items"][0])
        del item["heading_paragraphs"]
        cached = self.report(heading_paragraphs_version=None)
        cached["protocol"].update(id="1", dokumentnummer="21/900", datum="2026-01-01")
        _support.stamp_reviewed(cached)
        cached["agenda_items"] = [{"index": 1, **copy.deepcopy(item)}]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output / "data" / "xml").mkdir(parents=True)
            (output / "data" / "xml" / "plenarprotokoll-21-900.xml").write_text(xml, encoding="utf-8")
            (output / "data" / "plenarprotokoll-21-900.json").write_text(json.dumps(cached), encoding="utf-8")
            entries = build.load_existing_detail_entries(output, [{"dokumentnummer": "21/900"}])
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(build.reparse_cached_xml(output, entries), 1)
        report = entries[0]["report"]
        self.assertEqual(paragraphs(report["agenda_items"][0]), [("T_NaS", "Beratung"), ("T_Drs", "\tDrucksache 21/1")])
        self.assertEqual(build.stale_causes(report), ())


if __name__ == "__main__":
    unittest.main()
