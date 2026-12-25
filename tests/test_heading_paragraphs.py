"""The paragraphs a Tagesordnungspunkt heading is printed in, kept in the report
(``heading_paragraphs``) beside the joined ``heading``."""
import copy
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import _support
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
        self.assertEqual(item["heading"], "Beratung des Antrags Organspende stärken")

    def test_tabs_stay_and_other_whitespace_collapses(self):
        item, = fields(
            p("T_NaS", "\t\ta)\t–\tZweite   und\n dritte\xa0Beratung <a typ=\"druckseitennummer\" id=\"S1\">"
                       "<seite>12</seite><seitenbereich>A</seitenbereich></a>des Gesetzes  \n")
            + p("T_fett", "  \n\t ") + p("T_Drs", "\t\t\t\tDrucksache 21/7570"))
        self.assertEqual(paragraphs(item), [
            ("T_NaS", "\t\ta)\t–\tZweite und dritte Beratung des Gesetzes"),
            ("T_Drs", "\t\t\t\tDrucksache 21/7570")])
        self.assertEqual(item["heading"], "a) – Zweite und dritte Beratung des Gesetzes")

    def test_a_zusatzpunkt_paragraph_is_the_heading_only_when_it_is_the_only_one(self):
        alone, beside = fields(p("T_ZP_NaS", "Fragestunde"), p("T_ZP_NaS", "ZP 1") + p("T_NaS", "Beratung"))
        self.assertEqual((paragraphs(alone), alone["heading"]), ([("T_ZP_NaS", "Fragestunde")], "Fragestunde"))
        self.assertEqual(paragraphs(beside), [("T_ZP_NaS", "ZP 1"), ("T_NaS", "Beratung")])
        self.assertEqual(beside["heading"], "Beratung")

    def test_a_deeper_class_is_the_heading_only_without_one_of_the_top_level(self):
        for klasse in ("T_NaS_NaS", "T_ohne_NaS_NaS", "T_ZP_NaS_NaS", "T_E_fett", "T_NaS_NaS_Strich",
                       "T_ohne_NaS_NaS_Strich"):
            with self.subTest(klasse=klasse):
                alone, beside = fields(p(klasse, "Erste Beratung"), p("T_NaS", "Beratung") + p(klasse, "Erste Beratung"))
                self.assertEqual((alone["heading"], beside["heading"]), ("Erste Beratung", "Beratung"))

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

    def test_a_wahl_printed_as_a_drucksachen_line_is_the_heading_only_without_another(self):
        # 18/159 Zusatzpunkt 4.
        wahl = p("T_Drs", "\tWahl der Mitglieder des Kuratoriums")
        alone, beside = fields(wahl + p("T_Drs", "Drucksache 18/7801"), p("T_NaS_NaS", "Beratung") + wahl)
        self.assertEqual((alone["heading"], beside["heading"]), ("Wahl der Mitglieder des Kuratoriums", "Beratung"))

    def test_a_drucksache_a_transfer_a_closing_line_and_the_chairs_call_are_no_heading(self):
        for klasse, text in (("T_Drs", "Drucksache 18/1"), ("T_Drs", "Beschlussempfehlung"), ("T_Drs", "Berichterstattung:"),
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

    def test_the_parse_stamps_the_heading_paragraphs_version(self):
        summary = dip.contribution_summary(dip.parse_protocol_xml(protocol(p("T_NaS", "Beratung")))["agenda_items"])
        self.assertEqual(summary["heading_paragraphs_version"], dip.HEADING_PARAGRAPHS_VERSION)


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
