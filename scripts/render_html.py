#!/usr/bin/env python3
"""Render a static open-parlament HTML view from validation JSON."""

from __future__ import annotations

if __name__ == "__main__":
    from python_version_guard import require_supported_python

    require_supported_python()

import argparse
import hashlib
import html
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import derive
import politikfelder
import protocol_cut
import antrag_text
from stable_ids import (
    AgendaKey, agenda_keys, contribution_occurrence_id, key_text, source_index, speech_occurrence_id, speech_rede_id,
    withheld_contribution_id, withheld_occurrence_id,
)
from stable_ids import document_issuer, document_number as stable_document_number
import person_registry as registry
import publication_state as publication
import speech_kinds
import validate_dip_protocol
import vote_links
from features import (
    NAV_ITEMS,
    Selection,
    publication_selection,
)


PARTY_COLORS = {
    "CDU/CSU": "var(--party-cdu, #222222)",
    "SPD": "#d71920",
    "AfD": "#2f6fb4",
    "BÜNDNIS 90/DIE GRÜNEN": "#169b62",
    "Die Linke": "#b01873",
    # WP 18-20 Fraktion and the WP 20/21 Gruppen: shades that stay apart from
    # the Fraktion Die Linke and readable on white (FDP yellow is darkened).
    "FDP": "#b38f00",
    "Gruppe Die Linke": "#d9539f",
    "Gruppe BSW": "#7b2c5b",
    "fraktionslos": "#7a8699",
    # The sides a Rede in a Sprechrolle counts for (ADR 0001), not Fraktionen.
    "Bundesregierung": "#b06b00",
    "Bundesrat": "#8c5a2b",
    "weitere Sprechrolle": "#5b6b7a",
    "Rolle/Amt": "#b06b00",
    "Unbekannt": "#8b949e",
}

VOTE_LABELS = {
    "yes": "ja",
    "no": "nein",
    "abstain": "enthalten",
    "absent": "nicht abgegeben",
}

# Meiste Reden sidebar on the dossier page. On desktop the aside is
# sticky and its rows scroll inside it; at or below the 1120px breakpoint the
# aside sits above the TOP list, so only the first rows are shown and a toggle
# reveals the rest (3 rows on phones, where the page header alone is ~330px).
# Both numbers are interpolated into the CSS nth-child rules; the JavaScript
# never needs to know them.
ATTENTION_PREVIEW_ROWS = 5
ATTENTION_PREVIEW_ROWS_PHONE = 3
# Where the sticky rail stops being one: the CSS uncaps the aside
# (position:static) at this query, and the current-TOP observer in
# attention_runtime_script switches itself off at the same one.
ATTENTION_STATIC_LAYOUT_QUERY = "(max-width: 1120px), (max-height: 480px)"

# DIP "vorgangstyp" values as they show up in the Debattenprofil on puls.html.
# Keys are the raw DIP strings. "kurz" is the one-line hover bubble on the label,
# "lang" the glossary paragraph on sources.html#vorgangstypen, "slug" the anchor.
# Order = frequency in the data so the glossary starts with what readers meet
# most often. Types missing here render as a plain label without link or bubble.
VORGANGSTYP_GLOSSARY: dict[str, dict[str, str]] = {
    "Antrag": {
        "slug": "antrag",
        "kurz": (
            "Aufforderung einer Fraktion oder von mindestens fünf Prozent der Abgeordneten "
            "an den Bundestag, einen Beschluss zu fassen – meist an die Bundesregierung gerichtet."
        ),
        "lang": (
            "Mit einem Antrag verlangen eine Fraktion oder mindestens fünf Prozent der Abgeordneten, "
            "dass der Bundestag einen bestimmten Beschluss fasst – häufig eine Aufforderung an die "
            "Bundesregierung, etwas zu tun oder zu unterlassen. Ein angenommener Antrag ist politisch, "
            "nicht rechtlich bindend; ein Gesetz entsteht daraus nicht."
        ),
    },
    "Gesetzgebung": {
        "slug": "gesetzgebung",
        "kurz": (
            "Gesetzentwurf im parlamentarischen Verfahren, eingebracht von Bundesregierung, Bundesrat "
            "oder aus der Mitte des Bundestages, beraten in bis zu drei Lesungen."
        ),
        "lang": (
            "Ein Gesetzgebungsvorgang beginnt mit einem Gesetzentwurf der Bundesregierung, des Bundesrates "
            "oder aus der Mitte des Bundestages. Das Plenum berät ihn in bis zu drei Lesungen: Nach der "
            "ersten wird er an die Ausschüsse überwiesen, in der zweiten werden Änderungen beschlossen, "
            "in der dritten wird abschließend abgestimmt. Danach befasst sich der Bundesrat damit."
        ),
    },
    "Petition": {
        "slug": "petition",
        "kurz": (
            "Sammelübersichten des Petitionsausschusses über Eingaben von Bürgerinnen und Bürgern, "
            "über die das Plenum abschließend entscheidet."
        ),
        "lang": (
            "Jede Person kann sich mit einer Petition an den Bundestag wenden (Art. 17 GG). Der "
            "Petitionsausschuss prüft die Eingaben und legt dem Plenum Sammelübersichten mit "
            "Beschlussempfehlungen vor – etwa, eine Petition der Bundesregierung zu überweisen oder das "
            "Verfahren abzuschließen. Das Plenum stimmt darüber in der Regel ohne Aussprache ab."
        ),
    },
    "Entschließungsantrag BT": {
        "slug": "entschliessungsantrag-bt",
        "kurz": (
            "Antrag, mit dem eine Fraktion zu einer laufenden Beratung – etwa einem Gesetzentwurf oder "
            "einer Regierungserklärung – eine eigene Position zur Abstimmung stellt."
        ),
        "lang": (
            "Ein Entschließungsantrag bezieht sich auf einen anderen Beratungsgegenstand, zum Beispiel "
            "einen Gesetzentwurf, eine Regierungserklärung oder eine Große Anfrage (§ 88 GO-BT). Er lässt "
            "die Fraktion eine Bewertung oder Forderung zum Thema formulieren, ohne den Text der Vorlage "
            "zu ändern, und wird nach der Hauptsache abgestimmt. Der Zusatz „BT“ unterscheidet ihn in DIP "
            "von Entschließungsanträgen im Bundesrat."
        ),
    },
    "Aktuelle Stunde": {
        "slug": "aktuelle-stunde",
        "kurz": (
            "Kurzfristig angesetzte Debatte zu einem aktuellen Thema mit Fünf-Minuten-Reden, "
            "ohne Vorlage und ohne Abstimmung."
        ),
        "lang": (
            "Eine Aktuelle Stunde kann eine Fraktion oder fünf Prozent der Abgeordneten zu einem Thema "
            "von allgemeinem aktuellem Interesse verlangen (§ 106 GO-BT). Die Aussprache dauert in der "
            "Regel eine Stunde, die Redezeit ist auf fünf Minuten begrenzt, es gibt keine Vorlage und am "
            "Ende keine Abstimmung."
        ),
    },
    "Bericht, Gutachten, Programm": {
        "slug": "bericht-gutachten-programm",
        "kurz": (
            "Berichte, Gutachten und Programme, die dem Bundestag zugeleitet werden und die das Plenum "
            "berät oder zur Kenntnis nimmt."
        ),
        "lang": (
            "Unter diesem Typ fasst DIP Unterrichtungen zusammen, die dem Bundestag als Drucksache "
            "zugeleitet werden: regelmäßige Berichte der Bundesregierung oder von Bundesorganen (etwa der "
            "Jahreswirtschaftsbericht oder der Jahresbericht des Wehrbeauftragten), Gutachten von "
            "Sachverständigenräten und Programme. Das Plenum kann sie debattieren, an Ausschüsse "
            "überweisen oder zur Kenntnis nehmen."
        ),
    },
    "Vereinbarte Debatte": {
        "slug": "vereinbarte-debatte",
        "kurz": (
            "Im Ältestenrat vereinbarte Aussprache zu einem Thema ohne eigene Vorlage und ohne "
            "Abstimmung – etwa zu Jahrestagen oder Grundsatzfragen."
        ),
        "lang": (
            "Eine Vereinbarte Debatte setzen die Fraktionen im Ältestenrat einvernehmlich auf die "
            "Tagesordnung. Es gibt keinen Antrag und keinen Gesetzentwurf, über den abgestimmt würde; das "
            "Plenum tauscht sich zu einem Thema aus, zum Beispiel zu Gedenktagen, außenpolitischen Lagen "
            "oder gesellschaftlichen Grundsatzfragen."
        ),
    },
    "Geschäftsordnung": {
        "slug": "geschaeftsordnung",
        "kurz": (
            "Verfahrensfragen des Bundestages selbst: Anträge zur Tagesordnung, zum Ablauf einer "
            "Sitzung oder zur Änderung der Geschäftsordnung."
        ),
        "lang": (
            "Hierunter fallen Vorgänge, die den Ablauf der Parlamentsarbeit betreffen: Anträge zur "
            "Geschäftsordnung (etwa auf Absetzung oder Aufsetzung eines Tagesordnungspunkts), Änderungen "
            "der Geschäftsordnung des Bundestages und Beschlüsse über Verfahrensregeln wie Redezeiten "
            "oder Ausschussgrößen."
        ),
    },
    "Regierungserklärung": {
        "slug": "regierungserklaerung",
        "kurz": (
            "Erklärung der Kanzlerin oder des Kanzlers oder eines Kabinettsmitglieds zu einer "
            "politischen Lage, in der Regel mit anschließender Aussprache."
        ),
        "lang": (
            "Mit einer Regierungserklärung legt die Bundesregierung – meist die Kanzlerin oder der "
            "Kanzler, sonst ein Mitglied des Kabinetts – ihre Haltung zu einem Thema dar, etwa vor einem "
            "Europäischen Rat oder zu einer Krise. Es folgt in der Regel eine Aussprache; Fraktionen "
            "können dazu Entschließungsanträge stellen."
        ),
    },
    "Rechtsverordnung": {
        "slug": "rechtsverordnung",
        "kurz": (
            "Verordnung der Bundesregierung oder eines Ministeriums, an der der Bundestag laut Gesetz "
            "mitwirkt – etwa durch Zustimmung oder Änderungsverlangen."
        ),
        "lang": (
            "Rechtsverordnungen erlässt die Exekutive auf Grundlage einer gesetzlichen Ermächtigung "
            "(Art. 80 GG). Bei manchen Verordnungen sieht das Gesetz eine Beteiligung des Bundestages vor: "
            "Sie werden ihm zugeleitet, er kann zustimmen, Änderungen verlangen oder sie ablehnen. Nur "
            "diese Fälle erscheinen als Vorgang im Plenum."
        ),
    },
    "Untersuchungsausschuss": {
        "slug": "untersuchungsausschuss",
        "kurz": (
            "Einsetzung eines Untersuchungsausschusses (Art. 44 GG) oder Beratung seines Berichts – "
            "ein Minderheitenrecht eines Viertels der Abgeordneten."
        ),
        "lang": (
            "Ein Untersuchungsausschuss klärt mögliche Missstände in Regierung und Verwaltung auf. Ein "
            "Viertel der Abgeordneten kann seine Einsetzung erzwingen (Art. 44 GG). Im Plenum erscheinen "
            "der Einsetzungsantrag, gegebenenfalls Änderungen des Untersuchungsauftrags und am Ende die "
            "Beratung des Abschlussberichts."
        ),
    },
    "Große Anfrage": {
        "slug": "grosse-anfrage",
        "kurz": (
            "Umfangreiche schriftliche Anfrage einer Fraktion an die Bundesregierung; die Antwort kann "
            "im Plenum debattiert werden."
        ),
        "lang": (
            "Eine Große Anfrage kann eine Fraktion oder fünf Prozent der Abgeordneten an die "
            "Bundesregierung richten (§ 100 GO-BT). Anders als bei der Kleinen Anfrage wird die Antwort "
            "auf Verlangen im Plenum beraten – deshalb taucht sie hier auf, Kleine Anfragen dagegen nicht."
        ),
    },
    "Enquete-Kommission": {
        "slug": "enquete-kommission",
        "kurz": (
            "Einsetzung oder Bericht einer Enquete-Kommission: Abgeordnete und externe Sachverständige "
            "bearbeiten gemeinsam eine umfangreiche Zukunftsfrage."
        ),
        "lang": (
            "Eine Enquete-Kommission besteht aus Abgeordneten und externen Sachverständigen und soll "
            "umfassende, oft langfristige Themen aufarbeiten (§ 56 GO-BT). Ein Viertel der Abgeordneten "
            "kann ihre Einsetzung verlangen. Im Plenum erscheinen der Einsetzungsantrag und die Beratung "
            "ihrer Zwischen- und Abschlussberichte."
        ),
    },
    "Verfahren vor dem Bundesverfassungsgericht": {
        "slug": "verfahren-bundesverfassungsgericht",
        "kurz": (
            "Verfahren in Karlsruhe, an denen der Bundestag beteiligt ist; das Plenum entscheidet über "
            "Beitritt und Stellungnahme."
        ),
        "lang": (
            "Ist der Bundestag an einem Verfahren vor dem Bundesverfassungsgericht beteiligt – etwa bei "
            "einem Organstreit oder einer Normenkontrolle –, entscheidet das Plenum auf Empfehlung des "
            "Rechtsausschusses, ob es dem Verfahren beitritt, eine Stellungnahme abgibt und wer es vertritt."
        ),
    },
    "Wahlprüfungsverfahren": {
        "slug": "wahlpruefungsverfahren",
        "kurz": (
            "Entscheidung des Bundestages über Einsprüche gegen die Gültigkeit der Bundestagswahl "
            "(Art. 41 GG)."
        ),
        "lang": (
            "Über die Gültigkeit der Bundestagswahl und Einsprüche dagegen entscheidet der Bundestag "
            "selbst (Art. 41 GG). Der Wahlprüfungsausschuss prüft die Einsprüche und legt dem Plenum "
            "Beschlussempfehlungen vor; gegen die Entscheidung ist Beschwerde beim "
            "Bundesverfassungsgericht möglich."
        ),
    },
    "Wahl im BT": {
        "slug": "wahl-im-bt",
        "kurz": (
            "Wahlen, die das Plenum vornimmt – etwa der Kanzlerin oder des Kanzlers, des Präsidiums, "
            "des Wehrbeauftragten oder von Mitgliedern in Gremien."
        ),
        "lang": (
            "Der Bundestag wählt neben der Kanzlerin oder dem Kanzler unter anderem sein Präsidium, den "
            "Wehrbeauftragten, Mitglieder des Richterwahlausschusses, die Hälfte der Richterinnen und "
            "Richter des Bundesverfassungsgerichts sowie Mitglieder von Kontrollgremien. Diese Wahlen "
            "finden im Plenum statt, meist geheim."
        ),
    },
    "Parlamentarische Sonderkommission": {
        "slug": "parlamentarische-sonderkommission",
        "kurz": (
            "Einsetzung oder Bericht einer vom Bundestag eingesetzten Kommission, die weder Ausschuss "
            "noch Enquete-Kommission ist – etwa zur Reform des Wahlrechts."
        ),
        "lang": (
            "Der Bundestag kann für einzelne Aufgaben Kommissionen einsetzen, die keine Ausschüsse und "
            "keine Enquete-Kommissionen sind, zum Beispiel die Kommission zur Reform des Bundeswahlrechts "
            "und zur Modernisierung der Parlamentsarbeit. Im Plenum erscheinen Einsetzung, Zwischen- und "
            "Abschlussbericht."
        ),
    },
    "Ansprache/Erklärung/Mitteilung": {
        "slug": "ansprache-erklaerung-mitteilung",
        "kurz": (
            "Ansprachen, Erklärungen und Mitteilungen im Plenum – etwa von Gästen, des Präsidiums oder "
            "der Bundesregierung – ohne eigenen Beratungsgegenstand."
        ),
        "lang": (
            "Dieser Typ sammelt Wortbeiträge, denen keine Vorlage zugrunde liegt: Ansprachen "
            "ausländischer Gäste oder zu Gedenktagen, Erklärungen des Präsidiums oder der Bundesregierung "
            "außerhalb einer Regierungserklärung sowie Mitteilungen zum Geschäftsgang. Abgestimmt wird "
            "darüber nicht."
        ),
    },
    "Besetzung interner Gremien des BT": {
        "slug": "besetzung-interner-gremien",
        "kurz": (
            "Zusammensetzung von Ausschüssen und anderen Gremien des Bundestages, etwa Größe und "
            "Sitzverteilung nach Fraktionsstärke."
        ),
        "lang": (
            "Zu Beginn einer Wahlperiode und bei Änderungen beschließt das Plenum, wie viele Mitglieder "
            "die Ausschüsse und weitere Gremien haben und wie sich die Sitze auf die Fraktionen verteilen. "
            "Auch die Benennung von Mitgliedern in Gremien, für die keine Wahl vorgesehen ist, gehört "
            "hierher."
        ),
    },
    "Wahlperiodenwechsel": {
        "slug": "wahlperiodenwechsel",
        "kurz": (
            "Vorgänge rund um den Beginn einer Wahlperiode, etwa die konstituierende Sitzung und die "
            "Übernahme unerledigter Vorlagen."
        ),
        "lang": (
            "Beim Übergang in eine neue Wahlperiode erscheinen hier die formalen Schritte der "
            "konstituierenden Sitzung: Eröffnung durch die Alterspräsidentin oder den Alterspräsidenten, "
            "Feststellung der Beschlussfähigkeit, Beschluss über die Geschäftsordnung und die Behandlung "
            "nicht erledigter Vorlagen aus der vorigen Wahlperiode."
        ),
    },
    "Vertrauensantrag des Bundeskanzlers": {
        "slug": "vertrauensantrag",
        "kurz": (
            "Vertrauensfrage nach Art. 68 GG: Die Kanzlerin oder der Kanzler bittet den Bundestag, ihr "
            "oder ihm das Vertrauen auszusprechen."
        ),
        "lang": (
            "Mit der Vertrauensfrage (Art. 68 GG) beantragt die Kanzlerin oder der Kanzler, dass der "
            "Bundestag ihr oder ihm das Vertrauen ausspricht. Findet der Antrag nicht die Mehrheit der "
            "Mitglieder, kann der Bundespräsident auf Vorschlag der Kanzlerin oder des Kanzlers den "
            "Bundestag innerhalb von 21 Tagen auflösen – der Weg zu vorgezogenen Neuwahlen."
        ),
    },
    "Rechtsverordnung (Außenwirtschaftsrecht)": {
        "slug": "rechtsverordnung-aussenwirtschaftsrecht",
        "kurz": (
            "Verordnung nach dem Außenwirtschaftsgesetz, die dem Bundestag zugeleitet wird und deren "
            "Aufhebung er verlangen kann."
        ),
        "lang": (
            "Sonderfall der Rechtsverordnung: Verordnungen nach dem Außenwirtschaftsgesetz – etwa zu "
            "Ein- und Ausfuhrbeschränkungen – werden dem Bundestag unverzüglich mitgeteilt; er kann ihre "
            "Aufhebung verlangen."
        ),
    },
    "Anmerkung zur Plenarsitzung": {
        "slug": "anmerkung-zur-plenarsitzung",
        "kurz": (
            "Vermerk zum Ablauf einer Sitzung, dem keine Vorlage zugrunde liegt – etwa Gedenkworte, "
            "Glückwünsche oder Hinweise zur Tagesordnung."
        ),
        "lang": (
            "Ein Hilfstyp in DIP für Vorkommnisse im Plenum, die keinem Beratungsgegenstand zuzuordnen "
            "sind: Gedenkminuten, Nachrufe, Glückwünsche, Hinweise des Präsidiums zur Tagesordnung oder "
            "zum Ablauf."
        ),
    },
    "EU-Vorlage": {
        "slug": "eu-vorlage",
        "kurz": (
            "Dokument der Europäischen Union – etwa ein Kommissionsvorschlag –, zu dem der Bundestag "
            "Stellung nehmen oder eine Subsidiaritätsrüge erheben kann."
        ),
        "lang": (
            "Die Bundesregierung leitet dem Bundestag EU-Vorhaben zu (Art. 23 GG, EUZBBG). Der Bundestag "
            "kann dazu eine Stellungnahme beschließen, die die Bundesregierung ihren Verhandlungen "
            "zugrunde legt, oder innerhalb von acht Wochen eine Subsidiaritätsrüge erheben. Im Plenum "
            "erscheinen diese Vorlagen, wenn sie dort beraten oder beschlossen werden."
        ),
    },
}

VORGANGSTYP_GLOSSARY_ANCHOR = "vorgangstypen"


def vorgangstyp_anchor(kind: str) -> str | None:
    """Fragment id of the glossary entry for a DIP vorgangstyp, or None if unknown."""
    entry = VORGANGSTYP_GLOSSARY.get(kind)
    return f"vorgangstyp-{entry['slug']}" if entry else None


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


# Parliamentary terms explained on bill pages. source_url is consumed by the
# sources page; tooltip wording stays short and avoids implying legal effect.
PARLIAMENTARY_GLOSSARY: dict[str, dict[str, str]] = {
    "Drucksache": {
        "slug": "drucksache",
        "kurz": "Ein amtlich veröffentlichtes Dokument des Bundestages, etwa ein Gesetzentwurf, Antrag oder Ausschussbericht.",
        "lang": "Drucksachen sind parlamentarische Dokumente, die den Abgeordneten und der Öffentlichkeit in der Regel elektronisch zugänglich gemacht werden.",
        "source_url": "https://www.bundestag.de/services/glossar/bundestagsdrucksache-245364",
    },
    "Plenarprotokoll": {
        "slug": "plenarprotokoll",
        "kurz": "Stenografischer Bericht über eine Sitzung des Bundestages.",
        "lang": "Die Plenarprotokolle dokumentieren die Sitzungen des Bundestages und stehen öffentlich als stenografische Berichte zur Verfügung.",
        "source_url": "https://www.bundestag.de/services/glossar/plenarprotokoll-283834",
    },
    "Tagesordnungspunkt": {
        "slug": "tagesordnungspunkt",
        "kurz": "Ein auf der Tagesordnung aufgeführter Beratungsgegenstand oder Abschnitt einer Sitzung.",
        "lang": "Die Tagesordnung legt fest, welche Gegenstände der Bundestag in einer Sitzung behandelt; ein Punkt kann mehrere Vorlagen oder Beratungen umfassen.",
        "source_url": "https://www.bundestag.de/services/glossar/tagesordnung-868648",
    },
    "Erste Beratung": {
        "slug": "erste-beratung",
        "kurz": "Erste Behandlung eines Gesetzentwurfs im Plenum; er wird meist an Ausschüsse überwiesen.",
        "lang": "In der ersten Beratung werden grundsätzlich die Grundzüge eines Gesetzentwurfs behandelt. Am Ende wird er in der Regel zur weiteren Arbeit an einen Ausschuss überwiesen.",
        "source_url": "https://www.bundestag.de/services/glossar/beratung-245342",
    },
    "Zweite Beratung": {
        "slug": "zweite-beratung",
        "kurz": "Plenarberatung der Ausschussfassung eines Gesetzentwurfs; Änderungen und Abstimmungen sind möglich.",
        "lang": "In der zweiten Beratung befasst sich das Plenum mit der Ausschussempfehlung und dem Bericht. Abgeordnete können Änderungsanträge stellen; abgestimmt wird über die einzelnen Bestimmungen und Änderungsanträge. Die Schlussabstimmung folgt in der dritten Beratung.",
        "source_url": "https://www.bundestag.de/services/glossar/beratung-245342",
    },
    "Dritte Beratung": {
        "slug": "dritte-beratung",
        "kurz": "Abschließende Beratung eines Gesetzentwurfs im Plenum mit Schlussabstimmung.",
        "lang": "In der dritten Beratung wird der Gesetzentwurf abschließend behandelt und der Bundestag stimmt darüber ab. Änderungsanträge sind nur in den dafür vorgesehenen Grenzen möglich.",
        "source_url": "https://www.bundestag.de/services/glossar/beratung-245342",
    },
    "Beschlussempfehlung und Bericht": {
        "slug": "beschlussempfehlung-bericht",
        "kurz": "Vorlage eines Ausschusses mit Empfehlung an das Plenum und Bericht über seine Beratung.",
        "lang": "Der federführende Ausschuss legt dem Plenum regelmäßig eine Beschlussempfehlung und einen Bericht vor. Die Empfehlung ist ein Vorschlag für die Entscheidung; der Bundestag entscheidet selbst.",
        "source_url": "https://www.bundestag.de/services/glossar/beschlussempfehlung-245344",
    },
    "Unterrichtung": {
        "slug": "unterrichtung",
        "kurz": "Mitteilung oder Bericht, mit dem etwa die Bundesregierung den Bundestag über einen Sachverhalt informiert.",
        "lang": "Unterrichtungen werden dem Bundestag zugeleitet und als Drucksache verteilt. Je nach Gegenstand kann das Plenum sie beraten oder zur Kenntnis nehmen.",
        "source_url": "https://www.bundestag.de/services/glossar/unterrichtung-245544",
    },
    "Stellungnahme": {
        "slug": "stellungnahme",
        "kurz": "Äußerung des Bundesrates zu einer Vorlage, etwa zu einem Gesetzentwurf der Bundesregierung.",
        "lang": "Gesetzentwürfe der Bundesregierung gehen zuerst an den Bundesrat. Er kann dazu eine Stellungnahme abgeben, zu der sich die Regierung schriftlich äußern kann; danach wird der Entwurf mit der Stellungnahme dem Bundestag zugeleitet. Die Stellungnahme ist eine Äußerung, keine Entscheidung über das Gesetz.",
        "source_url": "https://www.bundestag.de/parlament/aufgaben/gesetzgebung_neu/gesetzgebung/weg-255468",
    },
    "Gesetzesbeschluss": {
        "slug": "gesetzesbeschluss",
        "kurz": "Beschluss des Bundestages über einen Gesetzentwurf; das Gesetzgebungsverfahren kann danach noch weitergehen.",
        "lang": "Nach dem Beschluss des Bundestages wird das Gesetz dem Bundesrat zugeleitet. Je nach Gesetz folgen weitere Schritte, bevor es ausgefertigt und verkündet wird.",
        "source_url": "https://www.bundestag.de/parlament/aufgaben/gesetzgebung_neu/gesetzgebung/weg-255468",
    },
    "Namentliche Abstimmung": {
        "slug": "namentliche-abstimmung",
        "kurz": "Abstimmung, bei der das individuelle Stimmverhalten der Abgeordneten festgehalten und veröffentlicht wird.",
        "lang": "Bei einer namentlichen Abstimmung wird für jedes Mitglied des Bundestages festgehalten, wie es abgestimmt hat. Das individuelle Stimmverhalten wird veröffentlicht.",
        "source_url": "https://www.bundestag.de/services/glossar/nam_abst-245502",
    },
    "Fraktion": {
        "slug": "fraktion",
        "kurz": "Zusammenschluss von Abgeordneten im Bundestag zur gemeinsamen parlamentarischen Arbeit.",
        "lang": "Fraktionen bündeln die parlamentarische Arbeit ihrer Mitglieder. Für den Fraktionsstatus gelten die Voraussetzungen der Geschäftsordnung des Bundestages.",
        "source_url": "https://www.bundestag.de/services/glossar/fraktionen-444784",
    },
    "Sprechrolle": {
        "slug": "sprechrolle",
        "kurz": "Funktion, in der eine Person eine Rede hält, etwa als Bundesministerin, Staatssekretär oder Mitglied des Bundesrates.",
        "lang": "Ein Begriff dieser Seite, kein amtlicher: Die Sprechrolle gehört zur einzelnen Rede, nicht zur Person. Eine Abgeordnete, die als Bundesministerin spricht, behält ihr Mandat. Die Rolle stammt aus den Plenarprotokollen; sie ist keine eigene Rechtsstellung.",
        "source_url": "https://www.bundestag.de/dokumente/protokolle",
        "source_label": "Plenarprotokolle, in denen die Rolle erfasst ist",
    },
}

_PARLIAMENTARY_TERM_ALIASES = {
    "1. beratung": "Erste Beratung",
    "2. beratung": "Zweite Beratung",
    "3. beratung": "Dritte Beratung",
    "beschlussempfehlung/bericht": "Beschlussempfehlung und Bericht",
    "namentliche abstimmungen": "Namentliche Abstimmung",
}


def render_parliamentary_term(
    label: str, *, glossary_href: str = "../sources.html", tip_id: str
) -> str:
    """Render a known parliamentary term with a source-page link and tooltip."""
    canonical = _PARLIAMENTARY_TERM_ALIASES.get(label.casefold())
    if canonical is None:
        canonical = next((term for term in PARLIAMENTARY_GLOSSARY if term.casefold() == label.casefold()), None)
    if canonical is None and label.casefold() == "gesetzgebung":
        entry = VORGANGSTYP_GLOSSARY["Gesetzgebung"]
        href = f"{glossary_href}#vorgangstyp-{entry['slug']}"
        short = entry["kurz"]
    elif canonical is not None:
        entry = PARLIAMENTARY_GLOSSARY[canonical]
        href = f"{glossary_href}#parlament-{entry['slug']}"
        short = entry["kurz"]
    else:
        return esc(label)
    safe_id = esc(tip_id)
    return (
        f'<span class="bill-term"><a class="bill-term-link" href="{esc(href)}" '
        f'data-bill-help="{safe_id}" aria-describedby="{safe_id}">{esc(label)}</a>'
        f'<span class="bill-tooltip" id="{safe_id}" role="tooltip" hidden>{esc(short)}</span></span>'
    )


# The Angenommen/Abgelehnt pill, shared by the dossier panel and votes/index.html.
VOTE_RESULT_BADGE_CSS = """
    .vote-result {
      display:inline-flex;
      align-items:center;
      margin-left:8px;
      padding:2px 8px;
      border-radius:999px;
      color:white;
      font-size:12px;
      font-weight:680;
      vertical-align:middle;
    }
    .vote-result-accepted { background:#0f766e; }
    .vote-result-rejected { background:#b91c1c; }
    .vote-result-derived { background:transparent; border:1px solid currentColor; padding:1px 7px; }
    .vote-result-derived.vote-result-accepted { color:#0f766e; }
    .vote-result-derived.vote-result-rejected { color:#b91c1c; }
    .vote-result-note { margin-left:4px; font-weight:500; }
    /* No result: plain muted text, spaced off the title like the pill. */
    .vote-no-result { margin-left:8px; color:var(--muted); font-size:12px; font-weight:500; vertical-align:middle; }
    @media screen {
    /* The dossier .vote-panel turns dark, so the outlined pill lightens in it. */
    :root[data-theme="dark"] .vote-panel .vote-result-derived.vote-result-accepted { color:#5eead4; }
    :root[data-theme="dark"] .vote-panel .vote-result-derived.vote-result-rejected { color:#fca5a5; }
    /* .member-votes summary is a fixed light-mode blue, about 2.2:1 on the dark panel. */
    :root[data-theme="dark"] .member-votes summary { color:var(--blue); }
    }
    /* Browsers print no backgrounds by default: the filled pills print as outlines. */
    @media print {
    .vote-result { background:transparent; border:1px solid currentColor; padding:1px 7px; }
    .vote-result-accepted { color:#0f766e; }
    .vote-result-rejected { color:#b91c1c; }
    }
"""


# The Politikfeld chips on a dossier TOP, a radar row and an archive row. Static
# labels: only the filter rows on the archive and the radar are buttons.
POLITIKFELD_CHIP_CSS = """
    .pf-tags { display:inline-flex; flex-wrap:wrap; gap:6px; margin:8px 0 0; padding:0; list-style:none; }
    .pf-tag {
      display:inline-block;
      padding:2px 9px;
      border:1px solid var(--line);
      border-radius:999px;
      background:var(--panel);
      color:var(--muted);
      font-size:12px;
      font-weight:650;
      white-space:nowrap;
    }
"""


def render_politikfeld_tags(tags: list[str] | None) -> str:
    """Static chips for a TOP's or vote's Politikfelder; nothing for no tag or for
    the explicit ``untagged`` row, which is a filter option, not a label."""
    labels = [tag for tag in tags or [] if tag != politikfelder.UNTAGGED]
    if not labels:
        return ""
    chips = "".join(f'<li class="pf-tag">{esc(label)}</li>' for label in labels)
    return f'<ul class="pf-tags" aria-label="Politikfelder">{chips}</ul>'


# Drucksache pills, shared by the dossier (TOP documents, vote panel) and
# votes/index.html. A number with no known URL is a dashed, non-link pill.
DOC_LINK_CSS = """
    .doc-link {
      display:inline-block;
      margin:0 6px 6px 0;
      padding:3px 7px;
      border:1px solid #cfd7e3;
      border-radius:6px;
      background:white;
      font-weight:650;
    }
    span.doc-link.muted { border-style:dashed; background:transparent; }
    .doc-link-list { display:inline-flex; flex-wrap:wrap; gap:6px; vertical-align:baseline; }
    .doc-link-list .doc-link { margin:0; }
"""


def source_url(value: Any, source: str) -> str:
    """Validate an external provenance URL before it reaches public HTML."""
    return publication.validate_external_url(str(value or ""), source)


def short(value: str | None, limit: int = 150) -> str:
    if not value:
        return ""
    value = " ".join(str(value).split())
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def format_int(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def percent(value: int, total: int) -> float:
    return value / total * 100 if total > 0 else 0.0


def format_percent(value: float) -> str:
    return f"{value:.1f}".replace(".", ",") + "%"


# The legal pages, appended to every page's footer (not the navigation,
# which tests/test_features.py pins); same prefix scheme as the header. The
# span brings its own leading separator: every footer puts it after a link
# or a sentence, which read "Quellen und Methode Impressum" without one.
def render_legal_links(*, depth: int = 0) -> str:
    prefix = "../" * depth
    return (
        f'<span class="legal-links">&middot; <a href="{prefix}impressum.html">Impressum</a>'
        f' &middot; <a href="{prefix}datenschutz.html">Datenschutz</a></span>'
    )


def global_header_styles() -> str:
    return """
    :root { --party-cdu:#222222; }
    a:visited { color:var(--teal, #0f766e); }
    .legal-links { white-space:nowrap; }
    :is(a, .site-nav summary, .theme-toggle):focus-visible {
      outline:2px solid var(--blue);
      outline-offset:2px;
    }
    /* Dark rules are for screens: a printed page keeps the light theme. */
    @media screen {
    :root[data-theme="dark"] {
      color-scheme:dark;
      --ink:#e6edf3;
      --muted:#9da7b3;
      --line:#2d3643;
      --paper:#0d1117;
      --panel:#151b23;
      --blue:#8ab4f8;
      --teal:#4fd1c5;
      --amber:#f0b45b;
      --red:#ff8a8a;
      --blue-soft:#16263f;
      --green-soft:#122923;
      --amber-soft:#302312;
      --surface-2:#1b232e;
      --surface-3:#202a36;
      --party-cdu:#c3cad3;
      --warning-bg:#332908;
      --warning-line:#8a6a15;
      --warning-ink:#f5d77f;
    }
    }
    .site-header {
      display:flex;
      align-items:center;
      justify-content:space-between;
      gap:18px;
      flex-wrap:wrap;
      padding:0 0 18px;
      margin-bottom:22px;
      border-bottom:1px solid var(--line);
    }
    .site-brand {
      display:flex;
      flex-direction:column;
      gap:2px;
      color:var(--ink);
      min-width:180px;
    }
    .site-brand:hover { text-decoration:none; }
    .site-brand strong {
      font-size:18px;
      line-height:1.1;
      font-weight:820;
    }
    .site-brand span {
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.05em;
      font-weight:700;
    }
    .site-nav {
      display:flex;
      flex-wrap:wrap;
      justify-content:flex-start;
      gap:8px;
      width:100%;
      order:2;
    }
    .site-nav-secondary { display:flex; flex-wrap:wrap; gap:8px; margin-top:8px; }
    .site-nav-more summary { cursor:pointer; }
    @media screen and (min-width:1024px) {
      .site-nav-more[data-desktop] { display:contents; }
      .site-nav-more[data-desktop] summary { display:none; }
      .site-nav-more[data-desktop] .site-nav-secondary { margin-top:0; }
    }
    @media (max-width:1023px) {
      .site-nav-more { flex-basis:100%; }
    }
    @media (min-width:600px) and (max-width:1023px) {
      .site-nav-more { flex-basis:auto; }
    }
    .site-actions {
      display:flex;
      align-items:center;
      gap:8px;
      margin-left:auto;
    }
    .site-nav a, .site-nav summary {
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:44px;
      padding:5px 11px;
      border:1px solid var(--line);
      border-radius:6px;
      background:var(--panel);
      color:var(--ink);
      font-size:13px;
      font-weight:700;
    }
    .site-nav summary { display:list-item; list-style-position:inside; line-height:32px; }
    .site-nav a:hover,
    .site-nav summary:hover,
    .site-nav a[aria-current="page"],
    .site-nav-more[data-active] summary {
      border-color:#bdd0ea;
      background:var(--blue-soft, #eef5ff);
      color:var(--blue, #174ea6);
      text-decoration:none;
    }
    .theme-toggle {
      appearance:none;
      display:inline-flex;
      align-items:center;
      justify-content:center;
      gap:6px;
      min-height:44px;
      padding:5px 10px;
      border:1px solid var(--line);
      border-radius:6px;
      background:var(--panel);
      color:var(--ink);
      font:inherit;
      font-size:13px;
      font-weight:750;
      cursor:pointer;
      white-space:nowrap;
    }
    .theme-toggle:hover {
      border-color:#bdd0ea;
      color:var(--blue, #174ea6);
    }
    .theme-toggle-icon {
      width:15px;
      font-size:14px;
      line-height:1;
    }
    @media screen {
    :root[data-theme="dark"] a { color:var(--blue) !important; }
    :root[data-theme="dark"] a:visited { color:var(--teal) !important; }
    :root[data-theme="dark"] :is(
      .site-nav a, .site-nav summary, .theme-toggle,
      .button, .btn, .dev-toggle,
      .page-actions a, .session-links a,
      .feature-link, .doc-link, .top-jump
    ) {
      background:var(--panel) !important;
      border-color:var(--line) !important;
      color:var(--ink) !important;
    }
    :root[data-theme="dark"] :is(.site-nav a:hover, .site-nav summary:hover) {
      background:var(--surface-2) !important;
      border-color:var(--blue) !important;
    }
    :root[data-theme="dark"] :is(.site-nav a[aria-current="page"], .site-nav-more[data-active] summary) {
      background:var(--blue-soft) !important;
      border-color:var(--blue) !important;
      color:var(--blue) !important;
    }
    :root[data-theme="dark"] :is(.btn-primary, .button.primary) {
      background:var(--blue) !important;
      border-color:var(--blue) !important;
      color:#08111f !important;
    }
    :root[data-theme="dark"] :is(
      .metric, .download-panel, .summary-band div, .panel, .table-card,
      .filter, .sample-table, details, .top-card, .radar,
      aside, .session-llm-summary, .llm-summary, .source-strip,
      .api-overview, .api-json, .speech-card, .table-nav a,
      .week-compare, .week-metric, .vote-panel, .latest, .follow-summary
    ) {
      background:var(--panel) !important;
      border-color:var(--line) !important;
      color:var(--ink) !important;
    }
    /* The vote panel turns dark, so its heading leaves the light theme's dark teal. */
    :root[data-theme="dark"] .vote-panel .vote-head h3 { color:var(--teal); }
    :root[data-theme="dark"] :is(
      .badge, .summary-count, .session-summary-sources a,
      .session-summary-sources span, .radar-receipts a, .radar-receipts span,
      .empty, .filter input, .filter-field input, .filter-field select,
      .session-links a, .source-actions a, .no-results
    ) {
      background:var(--surface-2) !important;
      border-color:var(--line) !important;
      color:var(--ink) !important;
    }
    :root[data-theme="dark"] :is(
      p, .lead, .subtitle, .feature-body p, .session-summary-item p,
      .llm-summary > p, .summary-sources p, .speech-text,
      .speaker-row span, .position-list span, .doc-list span,
      .activity-list span, .people-list span, .feature-state,
      .aw-profile, .table-head strong, .settings-switch-text strong, .settings-panel-head strong,
      .radar-title, .radar-group-title, .radar-share strong, .radar-also, .week-text, .week-facts
    ) {
      color:var(--ink) !important;
    }
    :root[data-theme="dark"] :is(
      .muted, .eyebrow, .row-top, .row-metric, label, .card-meta,
      th, .metric span,
      .speaker-row em, .position-list em, .doc-list em,
      .activity-list em, .people-list em, .summary-sources span,
      .session-summary-note, .ranking-empty,
      .week-card h3, .week-label, .week-note, .week-sub,
      .week-metric span, .week-metric-foot em, .week-trace em,
      .radar-siblings, .radar-trace, .radar-legend, .radar-share small,
      .vote-context-head, .vote-context-gap, .vote-abweichler-none
    ) {
      color:var(--muted) !important;
    }
    :root[data-theme="dark"] :is(.notice, .mp-notice) {
      background:var(--warning-bg) !important;
      border-color:var(--warning-line) !important;
      color:var(--warning-ink) !important;
    }
    :root[data-theme="dark"] :is(.bar, .stack, .vote-stack, .week-bar, .week-spark, .radar-bar, .who-stack) {
      background:var(--surface-3) !important;
    }
    :root[data-theme="dark"] .who-stack { outline:1px solid var(--line); }
    :root[data-theme="dark"] :is(
      .table-head, th, td, .ranking-note, .attention-row,
      .session-summary-item, .summary-sources li, .member-votes,
      .position-list li, .doc-list li, .activity-list li,
      .people-list li, .people-section, .raw-top-api,
      .dev-top-details, .speech-section, details pre,
      .settings-item, .settings-panel-head, .settings-panel-foot,
      .week-head, .week-row.return-row, .radar-row, .radar-summary
    ) {
      border-color:var(--line) !important;
    }
    :root[data-theme="dark"] .radar-row a { color:var(--ink) !important; }
    :root[data-theme="dark"] .radar-row .eyebrow a { color:var(--muted) !important; }
    :root[data-theme="dark"] .radar-badge { color:var(--amber) !important; border-color:var(--amber) !important; }
    :root[data-theme="dark"] .week-card {
      background:var(--surface-2) !important;
      border-color:var(--line) !important;
      color:var(--ink) !important;
    }
    :root[data-theme="dark"] .week-card strong,
    :root[data-theme="dark"] .week-metric strong { color:var(--ink) !important; }
    :root[data-theme="dark"] a.week-label:hover,
    :root[data-theme="dark"] a.week-label:focus-visible,
    :root[data-theme="dark"] .week-note a:hover,
    :root[data-theme="dark"] .week-note a:focus-visible { color:var(--ink) !important; }
    :root[data-theme="dark"] a.week-label[data-tip]::after {
      background:var(--surface-3);
      color:var(--ink);
      border:1px solid var(--line);
      box-shadow:0 4px 14px rgba(0,0,0,.45);
    }
    :root[data-theme="dark"] .method-list strong { color:var(--ink) !important; }
    :root[data-theme="dark"] .method-list li:target { background:var(--blue-soft) !important; }
    :root[data-theme="dark"] pre,
    :root[data-theme="dark"] code {
      color:#dbe7f3;
    }
    }
    @media (max-width: 760px) {
      .site-header { align-items:flex-start; }
      .site-nav { justify-content:flex-start; }
      .site-actions { justify-content:flex-end; }
    }
    """


# Base sheet of the bill and Abgeordnete pages (abgeordnete_styles extends it).
# Bill-only rules belong in build_site.bill_page_styles().
def bill_styles() -> str:
    return """
    :root {
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --blue:#174ea6;
      --green:#0f766e;
      --amber:#9a5a00;
    }
    * { box-sizing:border-box; }
    body {
      margin:0;
      font-family:Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color:var(--ink);
      background:var(--paper);
      letter-spacing:0;
    }
    a { color:var(--blue); text-decoration:none; }
    a:hover { text-decoration:underline; }
    .shell { max-width:1280px; margin:0 auto; padding:26px 22px; }
    """ + global_header_styles() + """
    .page-header {
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:22px;
      align-items:end;
      padding-bottom:20px;
      border-bottom:1px solid var(--line);
    }
    .local-nav { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:10px; }
    .local-nav a, .source-link {
      display:inline-flex;
      align-items:center;
      min-height:30px;
      padding:4px 9px;
      border:1px solid var(--line);
      border-radius:6px;
      background:#fff;
      font-size:13px;
      font-weight:650;
    }
    h1 { margin:0; font-size:34px; line-height:1.1; }
    h2 { margin:0; font-size:21px; line-height:1.25; }
    h3 { margin:0; font-size:14px; line-height:1.25; }
    p { margin:7px 0 0; color:var(--muted); line-height:1.45; }
    .eyebrow, .metric span, .field span {
      color:var(--muted);
      font-size:12px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }
    .follow-summary {
      display:grid;
      gap:3px;
      min-width:190px;
      padding:12px 14px;
      border:1px solid var(--line);
      border-radius:8px;
      background:#fff;
    }
    .follow-summary strong { font-size:24px; }
    .summary-grid {
      display:grid;
      grid-template-columns:repeat(4, minmax(0,1fr));
      gap:10px;
      margin-top:16px;
    }
    .metric, .field {
      border:1px solid var(--line);
      border-radius:8px;
      background:#fff;
      padding:11px 12px;
    }
    .metric strong, .field strong { display:block; margin-top:4px; font-size:21px; overflow-wrap:anywhere; }
    .content-grid, .speaker-list, .doc-list {
      display:grid;
      gap:12px;
      margin-top:18px;
    }
    .panel {
      border:1px solid var(--line);
      border-radius:8px;
      background:var(--panel);
      padding:16px;
    }
    .bill-meta {
      display:flex;
      flex-wrap:wrap;
      gap:8px;
      margin-top:10px;
    }
    .badge {
      display:inline-flex;
      align-items:center;
      min-height:24px;
      padding:3px 8px;
      border:1px solid var(--line);
      border-radius:999px;
      background:#fbfcfd;
      color:#333a45;
      font-size:12px;
      white-space:nowrap;
    }
    .actions { display:flex; flex-wrap:wrap; gap:8px; justify-content:flex-end; }
    .open-button {
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:34px;
      padding:5px 12px;
      border:1px solid #bdd0ea;
      border-radius:6px;
      background:#eef5ff;
      color:var(--blue);
      font:inherit;
      font-size:13px;
      font-weight:750;
      cursor:pointer;
    }
    .content-grid {
      grid-template-columns:minmax(0,1fr) 360px;
      align-items:start;
    }
    .field-grid {
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:10px;
      margin-top:14px;
    }
    .speaker-row, .doc-row {
      display:grid;
      grid-template-columns:120px minmax(0,1fr) minmax(120px,.45fr);
      gap:10px;
      padding-bottom:10px;
      border-bottom:1px solid #eef1f5;
      font-size:13px;
    }
    .speaker-row:last-child, .doc-row:last-child { border-bottom:0; padding-bottom:0; }
    .speaker-row em, .doc-row em {
      color:var(--muted);
      font-style:normal;
      overflow-wrap:anywhere;
    }
    footer { padding-top:24px; color:var(--muted); font-size:12px; }
    @media (max-width: 900px) {
      .page-header, .content-grid { grid-template-columns:1fr; }
      .actions { justify-content:flex-start; }
      .summary-grid, .field-grid { grid-template-columns:1fr 1fr; }
      .speaker-row, .doc-row { grid-template-columns:1fr; gap:4px; }
    }
    @media (max-width: 640px) {
      .shell { padding:18px 14px; }
      h1 { font-size:28px; }
      .summary-grid, .field-grid { grid-template-columns:1fr; }
    }
"""


def theme_bootstrap_script() -> str:
    return """
  <script>
    (() => {
      const key = "open-parlament-theme";
      const root = document.documentElement;
      let theme = "light";
      try {
        theme = window.sessionStorage.getItem(key)
          || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      } catch (_) {}
      root.dataset.theme = theme === "dark" ? "dark" : "light";
      // Marks that scripts run: CSS that hides content behind a JS toggle is
      // keyed on [data-js] so a no-JS reader still sees everything.
      root.dataset.js = "1";
    })();
  </script>
"""


def attention_runtime_script() -> str:
    """Behaviour for the dossier's Meiste Reden aside.

    Emitted only by render_html (page_scripts is shared by every page), and
    emitted directly after the aside rather than at the end of the body: the
    collapse is visible from first paint, so the button must work as soon as
    it is on screen, not after the 2-3 MB of TOP cards behind it have parsed.
    Two jobs share this one script tag rather than splitting into a second
    one elsewhere in the page:
      - the expand/collapse toggle that the narrow layout shows. The
        collapsed state itself is rendered server-side (data-collapsed on the
        aside) and the media queries decide whether it has any effect, so
        this part never inspects the viewport. The "more below" fade on the
        desktop list is pure CSS (a sticky ::after), so there is nothing to
        keep in sync.
      - marking which .attention-row is "current": the one whose .top-card
        is at the top of the reading column right now, via IntersectionObserver.
    """
    return """
  <script>
    (() => {
      const aside = document.getElementById("aufmerksamkeitsrang");
      const toggle = aside && aside.querySelector(".attention-toggle");
      if (!toggle) return;
      toggle.addEventListener("click", () => {
        const collapsed = aside.dataset.collapsed !== "true";
        // The first row that is hidden right now is where the reader lands
        // after expanding; otherwise focus stays on the button below the
        // revealed rows and Tab skips all of them.
        const revealed = collapsed ? null : Array.from(aside.querySelectorAll(".attention-row")).find((row) => row.getClientRects().length === 0);
        aside.dataset.collapsed = collapsed ? "true" : "false";
        toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
        toggle.textContent = collapsed ? toggle.dataset.labelMore : toggle.dataset.labelLess;
        if (collapsed) aside.scrollIntoView({ block: "nearest" });
        else if (revealed) revealed.focus();
      });
    })();
    // Deferred to DOMContentLoaded: this script tag sits right after the
    // aside (see the module docstring above) so the toggle above works from
    // first paint, but that puts it before <main> - the .top-card elements
    // this half needs do not exist in the DOM yet at that point in parsing.
    document.addEventListener("DOMContentLoaded", () => {
      const list = document.getElementById("attention-list");
      if (!list || typeof IntersectionObserver !== "function") return;
      const rows = new Map();
      list.querySelectorAll(".attention-row").forEach((row) => {
        const id = (row.getAttribute("href") || "").slice(1);
        if (id) rows.set(id, row);
      });
      const cards = Array.from(document.querySelectorAll(".top-card")).filter((card) => rows.has(card.id));
      if (!cards.length) return;

      // Off entirely where the CSS media query below turns the aside static
      // above <main> instead of a sticky rail next to the cards - there is
      // no "you are here" row without a rail to put it on.
      const staticLayout = window.matchMedia("__STATIC_LAYOUT_QUERY__");

      const inView = new Set();
      let reachedLine = 0;
      let current = null;
      let observer = null;

      // Scrolls only .attention-list's own scrollport - never the page. A
      // sticky, viewport-capped aside means bringing a row into the list's
      // view never requires moving the document, so the list is scrolled
      // directly (Element.scrollBy) rather than through row.scrollIntoView,
      // which would also be free to move ancestor scrollers. Always instant:
      // a smooth list scroll still running when the reader clicks a row makes
      // Chrome drop that click's jump to the card (13 of 17 rapid clicks in a
      // live check; 0 of 17 without the animation).
      const revealRow = (row) => {
        const listBox = list.getBoundingClientRect();
        const rowBox = row.getBoundingClientRect();
        let delta = 0;
        if (rowBox.top < listBox.top) delta = rowBox.top - listBox.top;
        else if (rowBox.bottom > listBox.bottom) delta = rowBox.bottom - listBox.bottom;
        if (!delta) return;
        list.scrollBy({ top: delta });
      };

      const setCurrent = (id) => {
        if (id === current) return;
        if (current) {
          const previous = rows.get(current);
          if (previous) previous.removeAttribute("aria-current");
        }
        current = id;
        if (!id) return;
        const row = rows.get(id);
        if (!row) return;
        row.setAttribute("aria-current", "true");
        revealRow(row);
      };

      // Among the currently visible cards, "nearest the top of the viewport"
      // means: the one whose top edge has already reached (scrolled above)
      // the viewport's own top edge, picking the one that reached it most
      // recently (its top is the largest, i.e. least negative, of that
      // group) - that is the card whose content actually fills row 0 of the
      // screen. Before any card has reached that edge yet (page load, or any
      // scroll position above the first card), fall back to the one closest
      // to it from below (the smallest positive top). Live boundingClientRect
      // reads, not the entry's cached one, because a tall card can sit in
      // `inView` across many scroll frames with no new intersection event.
      // "Reached" is measured against the cards' own scroll-margin-top, not a
      // literal 0: a sidebar click (or #top-N on load) parks the target card
      // that far below the edge, and it must count as reached there rather
      // than depend on the grid gap pushing the previous card out of view.
      // At the very end of the page the lowest visible card wins instead: a
      // final card shorter than the viewport can never scroll up to the line,
      // so the rule above would leave the card before it current for good.
      // Only on a page that scrolls at all - one that fits the viewport is
      // "at the end" from first paint and must start at its first card.
      const pickCurrent = () => {
        let reached = null;
        let pending = null;
        let lowest = null;
        cards.forEach((card) => {
          if (!inView.has(card.id)) return;
          const top = card.getBoundingClientRect().top;
          if (!lowest || top > lowest.top) lowest = { card, top };
          if (top <= reachedLine) {
            if (!reached || top > reached.top) reached = { card, top };
          } else if (!pending || top < pending.top) {
            pending = { card, top };
          }
        });
        const pageHeight = document.documentElement.scrollHeight;
        const atBottom = pageHeight > window.innerHeight + 1 && window.innerHeight + window.scrollY >= pageHeight - 1;
        const winner = (atBottom && lowest) || reached || pending;
        if (winner) setCurrent(winner.card.id);
      };

      // Intersection events only fire when a card enters or leaves the
      // viewport, not when one crosses reachedLine, the page hits its end or
      // a resize (inside the sticky layout) reshuffles both - so re-pick on
      // scroll and resize too, at most once per frame. Only a resize also
      // re-reveals an unchanged current row (a shorter list can push it out
      // of view); on scroll the list moves only when the current row
      // changes, so a reader browsing the list is not snapped back.
      let scrollFrame = 0;
      let revealOnFrame = false;
      const onViewportChange = () => {
        if (scrollFrame) return;
        scrollFrame = window.requestAnimationFrame(() => {
          scrollFrame = 0;
          pickCurrent();
          if (!revealOnFrame) return;
          revealOnFrame = false;
          const row = current && rows.get(current);
          if (row) revealRow(row);
        });
      };
      const onResize = () => {
        revealOnFrame = true;
        onViewportChange();
      };

      const onIntersect = (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) inView.add(entry.target.id);
          else inView.delete(entry.target.id);
        });
        pickCurrent();
      };

      const start = () => {
        if (observer) return;
        reachedLine = parseFloat(window.getComputedStyle(cards[0]).scrollMarginTop) || 0;
        // rootMargin stays at the default, unshrunk viewport rather than the
        // thin top band a typical scrollspy uses: shrinking it creates a dead
        // zone above the band that the page header and the ranking head sit
        // in, so at the top of the page - before the first card has scrolled
        // up into a shrunk band - nothing would be "current" at all. Observing
        // the full viewport instead and resolving "nearest the top" through
        // pickCurrent's own rule (above) has no such dead zone: the first
        // card counts as visible, and thus current, as soon as any part of
        // it is on screen.
        observer = new IntersectionObserver(onIntersect);
        cards.forEach((card) => observer.observe(card));
        window.addEventListener("scroll", onViewportChange, { passive: true });
        window.addEventListener("resize", onResize);
      };

      const stop = () => {
        if (!observer) return;
        observer.disconnect();
        observer = null;
        window.removeEventListener("scroll", onViewportChange);
        window.removeEventListener("resize", onResize);
        revealOnFrame = false;
        if (scrollFrame) window.cancelAnimationFrame(scrollFrame);
        scrollFrame = 0;
        inView.clear();
        setCurrent(null);
      };

      const sync = () => { if (staticLayout.matches) stop(); else start(); };
      sync();
      if (staticLayout.addEventListener) staticLayout.addEventListener("change", sync);
      else if (staticLayout.addListener) staticLayout.addListener(sync);
    });
  </script>
""".replace("__STATIC_LAYOUT_QUERY__", ATTENTION_STATIC_LAYOUT_QUERY)


def theme_runtime_script() -> str:
    return """
  <script>
    (() => {
      const key = "open-parlament-theme";
      const root = document.documentElement;
      const toggles = document.querySelectorAll("[data-theme-toggle]");
      const setTheme = (theme, persist = true) => {
        const next = theme === "dark" ? "dark" : "light";
        root.dataset.theme = next;
        toggles.forEach((toggle) => {
          const dark = next === "dark";
          toggle.setAttribute("aria-pressed", dark ? "true" : "false");
          toggle.setAttribute("aria-label", dark ? "Helles Design aktivieren" : "Dunkles Design aktivieren");
          toggle.querySelector("[data-theme-icon]").textContent = dark ? "☀" : "☾";
          toggle.querySelector("[data-theme-label]").textContent = dark ? "Hell" : "Dunkel";
        });
        if (persist) {
          try { window.sessionStorage.setItem(key, next); } catch (_) {}
        }
      };
      setTheme(root.dataset.theme, false);
      toggles.forEach((toggle) => {
        toggle.addEventListener("click", () => {
          setTheme(root.dataset.theme === "dark" ? "light" : "dark");
        });
      });
    })();
  </script>
"""


def ai_summary_runtime_script() -> str:
    """One global, fail-open preference for every AI summary on a page."""
    return """
  <script>
    (() => {
      const key = "open-parlament-ai-summaries-v1";
      const root = document.documentElement;
      const controls = Array.from(document.querySelectorAll("[data-ai-summary-toggle]"));
      const bodies = Array.from(document.querySelectorAll("[data-ai-summary-body]"));
      if (!controls.length || !bodies.length) return;
      let state = "expanded";
      try {
        const stored = window.sessionStorage.getItem(key);
        if (stored === "expanded" || stored === "collapsed") state = stored;
      } catch (_) {}
      const apply = (next, persist = false) => {
        const collapsed = next === "collapsed";
        bodies.forEach((body) => { body.hidden = collapsed; });
        controls.forEach((control) => {
          control.setAttribute("aria-expanded", collapsed ? "false" : "true");
          control.textContent = collapsed
            ? "Alle KI-Zusammenfassungen anzeigen"
            : "Alle KI-Zusammenfassungen einklappen";
        });
        root.dataset.aiSummaries = collapsed ? "collapsed" : "expanded";
        if (persist) {
          try { window.sessionStorage.setItem(key, collapsed ? "collapsed" : "expanded"); } catch (_) {}
        }
      };
      controls.forEach((control) => {
        control.addEventListener("click", () => {
          apply(root.dataset.aiSummaries === "collapsed" ? "expanded" : "collapsed", true);
        });
      });
      apply(state, false);
      root.dataset.aiSummaryController = "ready";
    })();
  </script>
"""


def page_head(selection: Selection | None = None) -> str:
    return theme_bootstrap_script()


def navigation_runtime_script() -> str:
    return """
  <script>
    (() => {
      const disclosure = document.querySelector(".site-nav-more");
      if (!disclosure) return;
      const desktop = window.matchMedia("(min-width: 1024px)");
      const summary = disclosure.querySelector("summary");
      const links = disclosure.querySelector(".site-nav-secondary");
      function update() {
        const focused = document.activeElement;
        if (desktop.matches) {
          disclosure.open = true;
          if (focused === summary) links.querySelector("a").focus();
          disclosure.setAttribute("data-desktop", "");
        } else {
          disclosure.removeAttribute("data-desktop");
          disclosure.open = links.contains(focused);
        }
      }
      update();
      desktop.addEventListener("change", update);
    })();
  </script>
"""


def speech_hash_runtime_script() -> str:
    return """<script>
    (() => {
      function revealSpeech() {
        let id;
        try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
        const speech = document.getElementById(id);
        if (!speech || !speech.matches('details.speech-card')) return;
        speech.open = true;
        speech.scrollIntoView({ block: 'start' });
      }
      revealSpeech();
      addEventListener('hashchange', revealSpeech);
      addEventListener('click', event => {
        if (event.defaultPrevented || event.button !== 0 ||
            event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        const link = event.target instanceof Element ? event.target.closest('a[href]') : null;
        if (!link || link.hasAttribute('download')) return;
        const target = link.target || document.querySelector('base[target]')?.target || '_self';
        if (target.toLowerCase() !== '_self') return;
        let url;
        try { url = new URL(link.href); } catch { return; }
        if (url.href === location.href) revealSpeech();
      });
    })();
    </script>"""


def page_scripts(selection: Selection | None = None) -> str:
    return ai_summary_runtime_script() + theme_runtime_script() + navigation_runtime_script()


def render_global_header(*, depth: int = 0, active: str | None = None) -> str:
    prefix = "../" * depth
    brand_href = f"{prefix}index.html"
    links = []
    for item in NAV_ITEMS:
        current = ' aria-current="page"' if active == item.key else ""
        links.append(f'<a href="{esc(prefix + item.path)}"{current}>{esc(item.label)}</a>')
    group_active = ' data-active' if active in {item.key for item in NAV_ITEMS[2:]} else ""
    return (
        '<div class="site-header">'
        f'<a class="site-brand" href="{esc(brand_href)}">'
        "<strong>open-parlament</strong>"
        "<span>Primärquellen-Monitor</span>"
        "</a>"
        '<div class="site-actions">'
        '<button class="theme-toggle" type="button" data-theme-toggle aria-pressed="false" '
        'aria-label="Dunkles Design aktivieren">'
        '<span class="theme-toggle-icon" data-theme-icon aria-hidden="true">☾</span>'
        '<span data-theme-label>Dunkel</span>'
        '</button>'
        '</div>'
        '<nav class="site-nav" aria-label="Globale Navigation">'
        f'{"".join(links[:2])}<details class="site-nav-more"{group_active}>'
        '<summary>Weitere Bereiche</summary>'
        f'<div class="site-nav-secondary">{"".join(links[2:])}</div>'
        '</details></nav>'
        "</div>"
    )


def page_range_text(item: dict[str, Any]) -> str:
    page_range = item.get("page_range") or {}
    start = page_range.get("start") or {}
    end = page_range.get("end") or {}
    if not start or not end:
        return "keine Seitenangabe"
    start_ref = f"{start.get('page')}{start.get('quadrant') or ''}"
    end_ref = f"{end.get('page')}{end.get('quadrant') or ''}"
    return start_ref if start_ref == end_ref else f"{start_ref}-{end_ref}"


def source_page_text(page: dict[str, Any] | None) -> str:
    if not page:
        return ""
    return f"{page.get('page')}{page.get('quadrant') or ''}"


def speech_anchor(item: dict[str, Any], speech: dict[str, Any], sequence: int) -> str:
    speech_id = speech.get("rede_id")
    if speech_id:
        suffix = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(speech_id)).strip("-")
    else:
        suffix = str(sequence + 1)
    return f"speech-{source_index(item.get('index'))}-{suffix or sequence + 1}"


# Inline "person" glyph used for the compact abgeordnetenwatch profile link so
# the build stays self-contained (no external icon assets).
PROFILE_ICON_SVG = (
    '<svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" focusable="false">'
    '<circle cx="8" cy="5" r="3" fill="currentColor"></circle>'
    '<path d="M2.5 14c0-3 2.5-4.5 5.5-4.5s5.5 1.5 5.5 4.5z" fill="currentColor"></path>'
    "</svg>"
)


def speaker_profile(speaker: dict[str, Any] | None) -> dict[str, Any] | None:
    profile = (speaker or {}).get("abgeordnetenwatch")
    if isinstance(profile, dict) and profile.get("url"):
        source_url(profile["url"], "abgeordnetenwatch")
        return profile
    return None


def render_profile_icon(speaker: dict[str, Any] | None) -> str:
    """Compact icon link to a speaker's abgeordnetenwatch profile (or empty)."""
    profile = speaker_profile(speaker)
    if not profile:
        return ""
    label = profile.get("label") or "abgeordnetenwatch.de"
    tooltip = f"Profil von {label} auf abgeordnetenwatch.de"
    return (
        f'<a class="aw-profile-icon" href="{esc(profile["url"])}" target="_blank" '
        f'rel="noopener" title="{esc(tooltip)}" aria-label="{esc(tooltip)}">'
        f"{PROFILE_ICON_SVG}</a>"
    )


def render_profile_link(speaker: dict[str, Any] | None) -> str:
    """Full labelled link to a speaker's abgeordnetenwatch profile (or empty)."""
    profile = speaker_profile(speaker)
    if not profile:
        return ""
    return (
        '<p class="aw-profile-line">'
        f'<a class="aw-profile" href="{esc(profile["url"])}" target="_blank" rel="noopener">'
        f"{PROFILE_ICON_SVG}<span>Profil auf abgeordnetenwatch.de</span>"
        '<span class="aw-ext" aria-hidden="true">↗</span></a>'
        "</p>"
    )


def speaker_party(speaker: dict[str, Any] | None, protocol: dict[str, Any] | None = None) -> str:
    if not speaker:
        return "Unbekannt"
    # Derived like speeches.sprechrolle, parties.name and speeches.fraktion,
    # from the raw fields and the Sitzung, so a stale cached report shows what
    # the store holds. A Rede in a Sprechrolle counts for its side, never for a
    # Fraktion; a string that names no Zusammenschluss (a merged record) is
    # Unbekannt.
    side = derive.sprechrolle(speaker, strict=False)
    if side:
        return derive.SPRECHROLLE_LABELS[side]
    return derive.speech_zusammenschluss(speaker, protocol) or "Unbekannt"


def item_stats(item: dict[str, Any], protocol: dict[str, Any] | None = None) -> dict[str, Any]:
    speakers = item.get("xml_speakers") or []
    if not speakers:
        speakers = item.get("xml_speakers_first") or []
    parties = [speaker_party(s.get("speaker"), protocol) for s in speakers]
    total_chars = sum(int(s.get("char_count") or 0) for s in speakers)
    return {
        "parties": parties,
        "party_counts": Counter(parties),
        "total_chars": total_chars,
        "speakers": speakers,
        "speech_count": int(item.get("xml_speech_count") or len(speakers)),
    }


# ---------------------------------------------------------------------------
# Sitting-week aggregation
#
# puls.html compares the newest sitting week against the one before it. The ISO
# calendar week is the unit because the weekday alone explains roughly 60% of
# how big a sitting is - measured over 153 sittings since 2024, Wednesday runs a
# median 163 speeches against Friday's 80, and Thursday carries 17 agenda items
# against 7 either side. A sitting-to-sitting delta would therefore mostly
# report which weekday it is (median swing 48%) rather than any political
# movement; week to week the same figure is 9%.
#
# The design decision behind this (from a design document since removed from the
# repository, commit ad389bf): the parliament's own Tagesordnungspunkte
# are the topics, and the trend is "compare TOPs across sitting weeks". No topic
# model is involved.
# ---------------------------------------------------------------------------


# Two sitting weeks further apart than this are not a "Wochenvergleich" any more.
# Every real gap between consecutive sitting weeks in the archive is at most 10
# weeks (the summer recess), so this never rejects a legitimate comparison - it
# only stops a lone historical dossier from being compared against the present.
MAX_WEEK_GAP = 12

# ---------------------------------------------------------------------------
# Week radar (puls.html "Themen der Woche")
#
# The radar ranks the agenda items of the newest sitting week by speech count.
# Tuning knobs live here so a change is one line and greppable.
# ---------------------------------------------------------------------------

# Rows shown; every row tied with the RADAR_ROWS-th count is included too, up to
# RADAR_ROWS_MAX. A tied group that does not fit is cut back to the last full rank.
RADAR_ROWS = 5
RADAR_ROWS_MAX = 8
RADAR_TITLE_CHARS = 120
RADAR_SUMMARY_CHARS = 280
RADAR_RECEIPTS = 4
RADAR_SIBLINGS = 3
RADAR_TOOLTIP_TITLES = 10

# Question formats are never ranked as a topic: "Befragung der Bundesregierung"
# alone would top most sitting weeks and say nothing about the week's subjects.
# Their Fragen and Antworten are Beiträge, not Reden (speech_kinds.py); only the
# opening reports of a Befragung are Reden and stay in the week's speech total.

# Short fraktion labels for the radar legend only; the raw string stays in every
# title attribute and in render_share_shift.
PARTY_SHORT = {
    "BÜNDNIS 90/DIE GRÜNEN": "Grüne",
    "Die Linke": "Linke",
}

WEEKDAY_SHORT = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def iso_week_key(datum: Any) -> tuple[int, int] | None:
    """"2026-06-12" -> (2026, 24). None when the date is missing or malformed."""
    if not datum:
        return None
    try:
        parsed = date.fromisoformat(str(datum)[:10])
    except ValueError:
        return None
    year, week, _ = parsed.isocalendar()
    return (int(year), int(week))


def week_span(earlier: tuple[int, int], later: tuple[int, int]) -> int:
    """Whole ISO weeks between two week keys."""
    start = date.fromisocalendar(earlier[0], earlier[1], 1)
    end = date.fromisocalendar(later[0], later[1], 1)
    return abs((end - start).days) // 7


def week_label(week: tuple[int, int]) -> str:
    return f"KW {week[1]}/{week[0]}"


def group_entries_by_week(entries: list[dict[str, Any]]) -> dict[tuple[int, int], list[dict[str, Any]]]:
    """Bucket dossier entries by the ISO week of their sitting date.

    Entries whose protocol carries no usable date are dropped rather than piled
    into a fallback bucket - an undated sitting cannot take part in a week
    comparison either way.
    """
    weeks: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for entry in entries:
        protocol = ((entry.get("report") or {}).get("protocol")) or {}
        key = iso_week_key(protocol.get("datum"))
        if key is None:
            continue
        weeks.setdefault(key, []).append(entry)
    for bucket in weeks.values():
        bucket.sort(key=lambda item: str(_entry_protocol(item).get("datum") or ""))
    return weeks


def _entry_protocol(entry: dict[str, Any]) -> dict[str, Any]:
    return ((entry.get("report") or {}).get("protocol")) or {}


def week_stats(week: tuple[int, int], entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate one sitting week's dossiers into the figures puls.html shows."""
    party_counts: Counter[str] = Counter()
    vorgangstyp_counts: Counter[str] = Counter()
    vorgang_ids: set[str] = set()
    documents: list[str] = []
    top_count = 0
    speech_count = 0
    total_chars = 0
    # Roll-call votes are matched to agenda items by page overlap and can attach
    # to two TOPs of one sitting (29 of 246 attachments in the 2026-09 cache), so
    # votes are counted by id, never by attachment.
    vote_ids: set[str] = set()
    vote_top_count = 0
    vote_sittings: list[tuple[str, Any, int, int]] = []
    truncated_items = 0
    speakers_incomplete = 0
    sittings: list[dict[str, Any]] = []

    for entry in entries:
        report = entry.get("report") or {}
        protocol = _entry_protocol(entry)
        document = str(protocol.get("dokumentnummer") or "")
        documents.append(document)
        items = report.get("agenda_items") or []
        top_count += len(items)
        sitting_parties: Counter[str] = Counter()
        sitting_speeches = 0
        sitting_chars = 0
        sitting_chars_complete = True
        sitting_speakers_complete = True
        sitting_vote_ids: set[str] = set()
        first_vote_index = None
        for item in items:
            stats = item_stats(item, protocol)
            speech_count += stats["speech_count"]
            party_counts.update(stats["party_counts"])
            sitting_speeches += stats["speech_count"]
            sitting_parties.update(stats["party_counts"])
            # item_stats() falls back to xml_speakers_first - five speakers with
            # no text - when xml_speakers is empty. Speech counts stay right in
            # that case but character totals would silently under-report, so a
            # truncated item is excluded from the text aggregate and flagged.
            # An item with speeches but no speaker array at all is incomplete too.
            if item.get("xml_speakers"):
                total_chars += stats["total_chars"]
                sitting_chars += stats["total_chars"]
            elif stats["speech_count"]:
                truncated_items += 1
                sitting_chars_complete = False
            if stats["speech_count"] and sum(stats["party_counts"].values()) < stats["speech_count"]:
                speakers_incomplete += 1
                sitting_speakers_complete = False
            votes = derive.item_votes(item)
            if votes:
                vote_top_count += 1
                if first_vote_index is None:
                    first_vote_index = source_index(item.get("index"))
            item_types: set[str] = set()
            for position in ((item.get("api") or {}).get("positions") or []):
                if position.get("vorgangstyp"):
                    kind = str(position["vorgangstyp"])
                    if kind not in item_types:
                        vorgangstyp_counts[kind] += 1
                        item_types.add(kind)
                if position.get("vorgang_id"):
                    vorgang_ids.add(str(position["vorgang_id"]))
        for _, vote in derive.iter_report_votes(report):
            sitting_vote_ids.add(vote_key(vote))
        if sitting_vote_ids:
            page_path = entry.get("page_path")
            label = document or (Path(page_path).stem if page_path else "")
            vote_sittings.append((label, page_path, first_vote_index, len(sitting_vote_ids)))
        vote_ids.update(sitting_vote_ids)
        sittings.append({
            "datum": protocol.get("datum"),
            "speech_count": sitting_speeches,
            "top_count": len(items),
            "total_chars": sitting_chars,
            "chars_complete": sitting_chars_complete,
            "speakers_complete": sitting_speakers_complete,
            "party_counts": sitting_parties,
        })

    return {
        "week": week,
        "label": week_label(week),
        "sitting_count": len(entries),
        "documents": documents,
        "top_count": top_count,
        "speech_count": speech_count,
        "total_chars": total_chars,
        "chars_complete": truncated_items == 0,
        "speakers_complete": speakers_incomplete == 0,
        "party_counts": party_counts,
        "vorgangstyp_counts": vorgangstyp_counts,
        "vorgang_ids": vorgang_ids,
        "vote_count": len(vote_ids),
        "vote_top_count": vote_top_count,
        "vote_sittings": vote_sittings,
        "sittings": sittings,
    }


def vote_key(vote: dict[str, Any]) -> str:
    """Identity of a roll-call vote (``derive.vote_identity``).

    Shared with the votes archive (features.votes.stored_votes keys on votes.id, the same identity):
    a vote can attach to two agenda items, so both dedupe on this key rather
    than on attachment.
    """
    return derive.vote_identity(vote)


WEEK_METRICS = (
    ("speech_count", "Reden", "int"),
    ("top_count", "Tagesordnungspunkte", "int"),
    ("total_chars", "Redetext (Zeichen)", "int"),
)


def match_sittings_by_weekday(
    current: list[dict[str, Any]], previous: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[int]]:
    """Keep every sitting on a weekday present in both weeks, including duplicates."""
    current_dated = [(date.fromisoformat(str(s["datum"])[:10]).weekday(), s) for s in current]
    previous_dated = [(date.fromisoformat(str(s["datum"])[:10]).weekday(), s) for s in previous]
    shared = sorted({day for day, _ in current_dated} & {day for day, _ in previous_dated})
    return (
        [s for day, s in current_dated if day in shared],
        [s for day, s in previous_dated if day in shared],
        shared,
    )


def _sum_sittings(sittings: list[dict[str, Any]]) -> dict[str, Any]:
    parties: Counter[str] = Counter()
    for sitting in sittings:
        parties.update(sitting["party_counts"])
    return {
        "speech_count": sum(s["speech_count"] for s in sittings),
        "top_count": sum(s["top_count"] for s in sittings),
        "total_chars": sum(s["total_chars"] for s in sittings),
        "chars_complete": all(s["chars_complete"] for s in sittings),
        "speakers_complete": all(s["speakers_complete"] for s in sittings),
        "party_counts": parties,
    }


def week_comparison(current: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any] | None:
    """Compare whole weeks, or their common weekdays when sitting counts differ."""
    if not previous or not current:
        return None
    basis = "totals"
    weekdays: list[int] = []
    now_stats = current
    before_stats = previous
    if current["sitting_count"] != previous["sitting_count"]:
        now_sittings, before_sittings, weekdays = match_sittings_by_weekday(
            current["sittings"], previous["sittings"]
        )
        if weekdays:
            basis = "weekdays"
            now_stats = _sum_sittings(now_sittings)
            before_stats = _sum_sittings(before_sittings)
        else:
            basis = None

    metrics = []
    for key, label, _kind in WEEK_METRICS:
        # A comparison needs complete text on both sides. Without a comparison,
        # the current week's complete text can still be shown on its own.
        if key == "total_chars" and (
            not now_stats["chars_complete"] or (basis and not before_stats["chars_complete"])
        ):
            continue
        now = float(now_stats[key])
        before = float(before_stats[key]) if key != "total_chars" or before_stats["chars_complete"] else None
        metrics.append(
            {
                "key": key,
                "label": label,
                "current": now,
                "previous": before,
                "delta": now - before if basis and before is not None else None,
                "delta_percent": ((now - before) / before * 100) if basis and before else None,
            }
        )

    return {
        "current": current,
        "previous": previous,
        "basis": basis,
        "weekdays": weekdays,
        "compared_current": now_stats,
        "compared_previous": before_stats,
        "gap": week_span(previous["week"], current["week"]),
        "metrics": metrics,
    }


def vorgang_occurrences(
    weeks: dict[tuple[int, int], list[dict[str, Any]]],
    current_week: tuple[int, int],
    *,
    after_cut: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Every appearance of every procedure id up to and including `current_week`.

    Keyed on vorgang_id, the only identifier stable across sittings. Positions and
    their ``mitberaten`` twins are both indexed (twins carry id, titel, vorgangstyp
    and vorgangsposition), with no dedup: the radar trace and the returning card
    each apply their own rules on top of this. Occurrences are in week order, and
    in agenda order within a week.

    ``after_cut`` adds, after each cut sitting's stored Tagesordnungspunkte, the
    Vorgangspositionen DIP lists after its cut (``positions_after_cut``), twins
    included, with ``index`` None, ``after_cut`` True and the sitting's number
    (``sitting``). They follow the stored ones, so a Vorgang stored before the cut
    and listed again after it is first found where its Tagesordnungspunkt is.
    """
    occurrences: dict[str, list[dict[str, Any]]] = {}

    def add(records: list[tuple[str, dict[str, Any], bool]], base: dict[str, Any]) -> None:
        seen_here: set[str] = set()
        for vorgang_id, record, is_twin in records:
            if not vorgang_id or vorgang_id in seen_here:
                continue
            seen_here.add(vorgang_id)
            occurrences.setdefault(vorgang_id, []).append(
                {
                    **base,
                    "vorgangsposition": record.get("vorgangsposition"),
                    "titel": record.get("titel"),
                    "vorgangstyp": record.get("vorgangstyp"),
                    "twin": is_twin,
                }
            )

    def with_twins(positions: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any], bool]]:
        records = [(str(p.get("vorgang_id") or ""), p, False) for p in positions]
        for position in positions:
            for twin in position.get("mitberaten") or []:
                records.append((str(twin.get("id") or ""), twin, True))
        return records

    for week in sorted(weeks):
        if week > current_week:
            continue
        for entry in weeks[week]:
            report = entry.get("report") or {}
            protocol = _entry_protocol(entry)
            base = {"week": week, "label": week_label(week), "dokumentnummer": protocol.get("dokumentnummer"),
                    "page_path": entry.get("page_path")}
            for item in report.get("agenda_items") or []:
                add(with_twins((item.get("api") or {}).get("positions") or []),
                    {**base, "index": source_index(item.get("index"))})
            if after_cut:
                for position in positions_after_cut(report):
                    add(with_twins([position]), {**base, "index": None, "after_cut": True,
                                                 "sitting": sitting_number(entry)})
    return occurrences


def returning_vorgaenge(
    weeks: dict[tuple[int, int], list[dict[str, Any]]],
    current_week: tuple[int, int],
    occurrences: dict[str, list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    """Procedures debated in `current_week` that already ran in an earlier week.

    This is the closest thing in the data to a topic literally moving through
    parliament: a bill's 1. Beratung in one week and its 2. Beratung in another.
    A procedure qualifies when it appears as a *position* in the current week and
    in at least one earlier week; twin-only appearances feed the dedup only, as
    before. Pass a precomputed `occurrences` index to avoid a second pass.
    """
    index = occurrences if occurrences is not None else vorgang_occurrences(weeks, current_week)
    twins: dict[str, set[str]] = {}
    for week in sorted(weeks):
        if week > current_week:
            continue
        for entry in weeks[week]:
            for item in (entry.get("report") or {}).get("agenda_items") or []:
                for position in ((item.get("api") or {}).get("positions") or []):
                    vorgang_id = str(position.get("vorgang_id") or "")
                    if not vorgang_id:
                        continue
                    for twin in position.get("mitberaten") or []:
                        if twin.get("id"):
                            twins.setdefault(vorgang_id, set()).add(str(twin["id"]))

    rows = []
    for vorgang_id, records in index.items():
        as_position = [record for record in records if not record["twin"]]
        seen = sorted({record["week"] for record in as_position})
        if current_week not in seen or len(seen) < 2:
            continue
        ordered = sorted(as_position, key=lambda record: record["week"])
        rows.append(
            {
                "vorgang_id": vorgang_id,
                "titel": ordered[0].get("titel") or ordered[-1].get("titel") or "",
                "vorgangstyp": ordered[0].get("vorgangstyp") or "",
                "week_count": len(seen),
                "first": ordered[0],
                "latest": ordered[-1],
            }
        )

    # DIP issues one vorgang_id per document, so a single bill can surface twice
    # under sibling ids that name each other in `mitberaten`. Keep the first of
    # each such group; the ordering below makes that choice deterministic.
    rows.sort(key=lambda row: (-row["week_count"], -row["latest"]["week"][0], -row["latest"]["week"][1], row["vorgang_id"]))
    kept: list[dict[str, Any]] = []
    dropped: set[str] = set()
    for row in rows:
        if row["vorgang_id"] in dropped:
            continue
        kept.append(row)
        dropped.update(twins.get(row["vorgang_id"], set()))
    return kept


def week_sparkline_points(
    weeks: dict[tuple[int, int], list[dict[str, Any]]],
    current_week: tuple[int, int],
    span: int = 12,
) -> list[dict[str, Any]]:
    """The last `span` sitting weeks up to and including `current_week`, each with
    its stored Rede count (``value``) and its cut sittings (ADR 0006): their
    numbers (``cut_sittings``), the Reden DIP lists after the cuts
    (``cut_reden``; Reden only, as ``value`` counts no zu Protokoll Rede) and
    ``cut_open``, whether that count is a floor (a cut sitting DIP has not
    indexed, or Reden a cut cannot place)."""
    keys = [week for week in sorted(weeks) if week <= current_week][-span:]
    points = []
    for week in keys:
        stats = week_stats(week, weeks[week])
        cuts = [(entry, report_cut(entry.get("report") or {})) for entry in weeks[week]]
        cuts = [(entry, cut) for entry, cut in cuts if cut]
        points.append({
            "label": week_label(week), "value": stats["speech_count"], "week": week,
            "cut_sittings": [sitting_number(entry) for entry, _cut in cuts],
            "cut_reden": sum(cut["reden"] for _entry, cut in cuts),
            "cut_open": any(not cut["indexed"] or cut["unplaced_reden"] for _entry, cut in cuts),
        })
    return points


def sitting_number(entry: dict[str, Any]) -> str:
    """"21/84", or the page stem when the DIP record has no dokumentnummer."""
    document = str(_entry_protocol(entry).get("dokumentnummer") or "").strip()
    if document:
        return document
    page_path = entry.get("page_path")
    return Path(page_path).stem if page_path else ""


def sparkline_cut_legend(points: list[dict[str, Any]]) -> str:
    """The legend of the cut marks render_sparkline() draws on ``points``: one
    line for dashed caps (the Reden DIP lists after a cut; "soweit DIP sie
    zählt" when one is a floor), one for dashed outlines (a count that is open).
    Empty when no mark is drawn."""
    caps = [point for point in points if point.get("cut_reden")]
    outlines = [point for point in points if point.get("cut_open") and not point.get("cut_reden")]
    lines = []
    if caps:
        floor = any(point.get("cut_open") for point in caps)
        lines.append("Gestrichelt: die fehlenden Reden" + (", soweit DIP sie zählt." if floor else "."))
    if outlines:
        lines.append("Gestrichelt umrandet: Wochen, in denen offen ist, wie viele fehlen.")
    return " ".join(lines)


def _parse_datum(datum: Any) -> date | None:
    """ISO date from a DIP/XML value, or None. Time suffixes are sliced off."""
    text = str(datum or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def format_sitting_date(datum: Any) -> str:
    """"2026-06-12" -> "Fr 12.06."; "" when missing or invalid."""
    parsed = _parse_datum(datum)
    if parsed is None:
        return ""
    return f"{WEEKDAY_SHORT[parsed.weekday()]} {parsed.day:02d}.{parsed.month:02d}."


def format_date(datum: Any) -> str:
    """"2026-06-12" -> "12.06.2026"; "" when missing or invalid."""
    parsed = _parse_datum(datum)
    if parsed is None:
        return ""
    return f"{parsed.day:02d}.{parsed.month:02d}.{parsed.year}"


def format_count(count: int, singular: str, plural: str) -> str:
    """"1 Rede" / "19 Reden"."""
    n = int(count)
    return f"{format_int(n)} {singular if n == 1 else plural}"


#: How many sitting numbers a cut sentence lists before "und N weitere".
CUT_SITTINGS_SHOWN = 5


def _sitting_order(number: str) -> tuple[int, ...]:
    return tuple(int(part) if part.isdigit() else 0 for part in str(number).split("/"))


def cut_sittings_head(sittings: list[str], scope: str = "") -> str:
    """The head of a cut sentence: "In Sitzung 21/99", or "In 7 Sitzungen
    {scope} (21/10, ..., 21/14 und 2 weitere)", listing CUT_SITTINGS_SHOWN."""
    numbers = sorted(dict.fromkeys(str(n) for n in sittings), key=_sitting_order)
    if len(numbers) == 1:
        return f"In Sitzung {numbers[0]}"
    shown = ", ".join(numbers[:CUT_SITTINGS_SHOWN])
    if len(numbers) > CUT_SITTINGS_SHOWN:
        shown += f" und {len(numbers) - CUT_SITTINGS_SHOWN} weitere"
    return f"In {len(numbers)} Sitzungen{' ' + scope if scope else ''} ({shown})"


def cut_gap_sentence(
    sittings: list[str],
    reden: int,
    zu_protokoll: int | None,
    where: str,
    *,
    scope: str = "",
    unindexed: list[str] | tuple[str, ...] = (),
    floor: bool = False,
) -> str:
    """The one sentence a page whose Reden span a cut Protokoll file shows
    (docs/plans/cut-protocols.md step 7, owner 2026-11-26): which sittings, how
    many Reden (and, where ``zu_protokoll`` is not None, Reden zu Protokoll) DIP
    lists in the part the file does not print, and ``where`` they are missing.
    ``unindexed`` names sittings DIP has not indexed yet, whose count is open;
    ``floor``, that DIP lists Reden a cut cannot place or has not indexed one
    of ``sittings``, so ``reden`` is a floor, and a floor of 0 an open count.
    With ``unindexed``, ``zu_protokoll`` is a floor too."""
    numbers = sorted(dict.fromkeys(str(n) for n in sittings), key=_sitting_order)
    head = cut_sittings_head(numbers, scope)
    open_ = sorted(dict.fromkeys(str(n) for n in unindexed), key=_sitting_order)
    if open_ and len(open_) == len(numbers):
        return f"{head} endet die Protokolldatei vorzeitig; was fehlt, hat DIP noch nicht erfasst."
    tail = f", und {', '.join(open_)} hat DIP noch nicht erfasst" if open_ else ""
    if floor and not reden and not zu_protokoll:
        return f"{head} endet die Protokolldatei vorzeitig; wie viele Reden {where} fehlen, ist offen{tail}."
    parts = []
    if reden:
        parts.append(("mindestens " if floor else "") + format_count(reden, "Rede", "Reden"))
    elif not zu_protokoll:
        parts.append("keine Rede")
    if zu_protokoll:
        # An unindexed sitting may hold more of these too; a Rede DIP cannot place is a spoken one.
        parts.append(("mindestens " if open_ else "") + format_count(
            zu_protokoll, "zu Protokoll gegebene Rede", "zu Protokoll gegebene Reden"))
    # None: the caller names Reden only (Redeanteil counts no Beitrag), so none are added.
    count = reden + (0 if zu_protokoll is None else zu_protokoll)
    verb = "fehlt" if count in (0, 1) else "fehlen"
    open_reden = "; ob auch Reden fehlen, ist offen" if floor and not reden else ""
    return f"{head} endet die Protokolldatei vorzeitig; {' und '.join(parts)} laut DIP {verb} {where}{open_reden}{tail}."


def report_cut(report: dict[str, Any]) -> dict[str, Any] | None:
    """The report's cut (``validation_summary.protocol_cut``) with its counts:
    ``reden`` and ``zu_protokoll`` DIP lists after it, and ``indexed``, whether
    the report holds DIP's Aktivitäten at all; ``unplaced_reden`` is the cut's
    (``protocol_cut.unplaced``). None for a whole sitting."""
    cut = (report.get("validation_summary") or {}).get("protocol_cut")
    if not cut:
        return None
    entries = cut.get("entries") or []
    return {
        **cut,
        "reden": sum(1 for entry in entries if entry.get("kind") == "rede"),
        "zu_protokoll": sum(1 for entry in entries if entry.get("kind") == "zu_protokoll"),
        "indexed": protocol_cut.dip_indexed(report),
    }


#: The keys of a stored Tagesordnungspunkt that hold its ``<rede>`` units, each by ``rede_id``.
_REDE_KEYS = ("xml_speakers", "xml_contributions", "xml_withheld", "xml_withheld_contributions")


#: The genitive and declension endings a heading and a title differ in ("Gesetzes", "Zweiten" / "Zweites").
_NAME_ENDING = re.compile(r"(?<=\w{3})(?:es|en|s)$")
#: A title that names a law, after :func:`vote_links.norm_title` ("zweites gesetz zur …", "jahressteuergesetz 2024").
_LAW_TITLE = re.compile(r"(?:\w+ )?\w*(?:gesetz|verordnung)\b")
#: What stands before a law's title when the name is another law's: an ordinal ("Zweiten Gesetzes", "2. Gesetzes") or
#: the article of a law it amends ("Gesetz zur Änderung des Gesetzes …").
_NAME_BEGAN = r"(?<!te[ns] )(?<!\d\. )(?<!\bdes )(?<!\bder )"
#: What a heading prints after a dash when a new part of it starts, not a subtitle of the name.
_NEXT_PART = r"zu\b|Erste|Zweite|Dritte|Beratung|Bericht|Beschluss|Stellungnahme|Unterrichtung|\w\)|[–-]"
#: What follows a title when the name goes on: a comma, the articles a law changes ("(Artikel 109)"), a lowercase word
#: that is no list mark ("bb)") and no "hier:" note, or a subtitle after a dash. A short name in brackets is the same law.
_NAME_GOES_ON = (r'(?![)“”"\s]*(?:,|[(\[]\s*Art|(?!hier\b|[a-z]{2}\))[a-zäöüß]{2}'
                 rf'|[–-]\s*(?!{_NEXT_PART})\S))')


def _prints_position(item: dict[str, Any], position: dict[str, Any]) -> bool:
    """Whether a printed Tagesordnungspunkt is the one a Vorgangsposition names.
    Either its heading prints the position's whole title, endings aside, and the
    name neither begins before the title nor goes on after it. Or their titles are
    alike (``vote_links.title_matches``) and it prints a Drucksache the position's
    decision names. A like title alone also fits another law of a similar name."""
    heading, title = item.get("heading"), position.get("titel")
    normed = vote_links.norm_title(title)
    if not normed:
        return False
    began = _NAME_BEGAN if _LAW_TITLE.match(normed) else ""
    name = r"[^a-zäöüß0-9]+".join(_NAME_ENDING.sub("", word) + "(?:es|en|s)?" for word in normed.split())
    if re.search(rf"(?<![\w-]){began}(?i:{name})(?![\w-]){_NAME_GOES_ON}", derive.clean_text(heading)):
        return True
    printed = {derive.canonical_document_number(doc.get("dokumentnummer")) for doc in derive.xml_drucksachen(item)}
    # DIP writes a decision's several Drucksachen into one field ("21/568, 21/797").
    decided = {derive.canonical_document_number(number) for decision in position.get("beschlussfassung") or []
               for number in derive.VOTE_DOCUMENT_NUMBER_RE.findall(str(decision.get("dokumentnummer") or ""))}
    return bool(printed & decided) and vote_links.title_matches(heading, title)


def positions_after_cut(report: dict[str, Any]) -> list[dict[str, Any]]:
    """The Vorgangspositionen DIP lists for a cut sitting (``api_records.vorgangspositionen``)
    that lie after its cut (``protocol_cut.after_cut``), in page order: what was
    called in the part the file does not print. [] for a whole sitting and a cut
    without a page.

    The cut is the last ``<rede>``, but a file can still print a Tagesordnungspunkt
    after the one that holds it, without a Rede (19/55). A position that names such
    a later stored Tagesordnungspunkt (``_prints_position``) is left out: it was
    called in the printed part. A title that only resembles one stays."""
    cut = (report.get("validation_summary") or {}).get("protocol_cut")
    if not cut or cut.get("page") is None:
        return []
    cut_at = (int(cut["page"]), cut.get("quadrant") or "")
    items = report.get("agenda_items") or []
    holding = [n for n, item in enumerate(items)
               if any(isinstance(unit, dict) and unit.get("rede_id") == cut.get("last_rede_id")
                      for key in _REDE_KEYS for unit in item.get(key) or [])]
    later = items[holding[-1] + 1:] if holding else []
    positions = [p for p in (report.get("api_records") or {}).get("vorgangspositionen") or [] if isinstance(p, dict)]
    after = [p for p in positions if protocol_cut.after_cut(protocol_cut._place(p), cut_at)
             and not any(_prints_position(item, p) for item in later)]
    return sorted(after, key=lambda p: protocol_cut._place(p) or (0, ""))


def pdf_page_href(protocol: dict[str, Any], page: Any) -> str | None:
    """The protocol's PDF at a printed page, else the PDF itself, else None. The
    target is the anchor the Bundestag sets per printed page (``#P.11593``), the one
    DIP links to: the file's own page number counts the Inhaltsverzeichnis in front
    of the first printed page, whose length the XML does not give."""
    pdf = safe_href(protocol.get("pdf_url"))
    printed = str(page or "")
    return f"{pdf}#P.{printed}" if pdf and printed.isdecimal() else pdf


def render_cut_gap(report: dict[str, Any]) -> str:
    """The note a cut sitting's dossier shows under its head (step 7): where the
    file stops, what it announces, what DIP lists after it, the PDF at that page
    and DIP's speakers. A gap in DESIGN.md's sense, not a warning; no row looks
    like a Rede. Empty for a whole sitting."""
    cut = report_cut(report)
    if cut is None:
        return ""
    protocol = report.get("protocol") or {}
    page, quadrant = cut.get("page"), cut.get("quadrant")
    place = f"Seite {page}{' ' + quadrant if quadrant else ''}" if page else ""
    if place and cut.get("place_from") == "dip":
        place += " (Seite laut DIP)"
    stop = f"Die Protokolldatei des Bundestages endet nach der Rede auf {place}." if place else (
        "Die Protokolldatei des Bundestages endet vor dem Ende der Sitzung.")
    announced = format_date(cut.get("announced"))
    edition = (f" Sie ist eine Erstausgabe; den endgültigen Bericht kündigt sie für den {announced} an, "
               "er erschien nur als PDF.") if announced else " Sie ist eine Erstausgabe; der endgültige Bericht erschien nur als PDF."
    if not cut["indexed"]:
        missing = " DIP hat diese Sitzung noch nicht erfasst; wie viel fehlt, ist offen."
    else:
        counts = (f"{format_count(cut['reden'], 'Rede', 'Reden')} und "
                  f"{format_count(cut['zu_protokoll'], 'zu Protokoll gegebene Rede', 'zu Protokoll gegebene Reden')}")
        floor = "mindestens " if cut["unplaced_reden"] else ""
        missing = f" Laut DIP fehlen danach {floor}{counts}; keine Zahl auf dieser Seite enthält sie."
        if cut["unplaced_reden"]:
            missing += (f" {format_count(cut['unplaced_reden'], 'weitere Rede', 'weitere Reden')} nennt DIP an der Stelle "
                        "des Abbruchs, ohne dass sich sagen lässt, ob sie davor oder danach liegen.")
    href = pdf_page_href(protocol, page)
    # "ab Seite" only where the link opens there: without a page the href is the bare PDF.
    link = (f'<p><a href="{esc(href)}">Im PDF ab Seite {esc(page)} ↗</a></p>' if href and "#P." in href else
            f'<p><a href="{esc(href)}">Vollständiges Protokoll als PDF ↗</a></p>' if href else "")
    rows = []
    for entry in cut.get("entries") or []:
        bits = [str(entry.get("speaker") or "Ohne Namen")]
        if entry.get("page"):
            bits.append(f"S. {entry['page']}{' ' + entry['quadrant'] if entry.get('quadrant') else ''}")
        if entry.get("kind") == "zu_protokoll":
            bits.append("zu Protokoll")
        rows.append(f"<li>{esc(' · '.join(bits))}</li>")
    listing = (f'<details class="cut-list"><summary>Von DIP genannt, nicht gedruckt ({format_int(len(rows))})</summary>'
               f'<ol>{"".join(rows)}</ol></details>') if rows else ""
    return (f'<section class="cut-gap" aria-labelledby="cut-gap-title"><h2 id="cut-gap-title">Protokolldatei endet vorzeitig</h2>'
            f"<p>{esc(stop + edition + missing)}</p>{link}{listing}</section>")


def is_question_format(item: dict[str, Any]) -> bool:
    """Befragung / Fragestunde / Regierungsbefragung: never ranked. The parser
    decides (speech_kinds.top_format) so a continuation with no heading counts;
    a report parsed before A1 has no such key and falls back to its heading."""
    if "question_formats" in item:
        return bool(item["question_formats"])
    return bool(speech_kinds.heading_formats(item.get("heading")))


def refuse_repeated_card_keys(report: dict[str, Any], protocol: dict[str, Any]) -> None:
    """A card's HTML id is its Beitrag's occurrence id, which covers the whole
    protocol, so two Beiträge with one key (a rede id equal after key_text) would
    share an id and a parent link would go to the first. Persist refuses the pair
    (primary key on contributions.id); a --no-persist render refuses it here."""
    seen: set[str] = set()
    items = report.get("agenda_items") or []
    for source, agenda_key in [(report, None), *zip(items, agenda_keys(items))]:
        for c in source.get("xml_contributions") or []:
            key = contribution_occurrence_id(protocol.get("id"), agenda_key, c["sequence"], c.get("rede_id"))
            if key in seen:
                raise ValueError(f"protocol {protocol.get('id')}: two Beiträge share rede id {key_text(c.get('rede_id'))!r}, so their cards would share one HTML id")
            seen.add(key)


def render_contribution_details(item: dict[str, Any], protocol: dict[str, Any], agenda_key: AgendaKey | None,
                                mp_lookup: dict[str, str] | None = None) -> str:
    """The cards of the Beiträge of one TOP or, with ``agenda_key`` None, of the
    sitting outside any TOP. ``agenda_key`` is the item's in ``agenda_keys`` of
    the whole sitting, so a card's HTML id is the stored ``contributions.id``."""
    cards = []
    for c in item.get("xml_contributions") or []:
        speech_kinds.validate_kind(c["kind"])
        key = contribution_occurrence_id(protocol.get("id"), agenda_key, c["sequence"], c.get("rede_id"))
        speaker = c.get("speaker") or {}
        name = esc(derive.speaker_display_name(speaker) or "Nicht zugeordnet")
        # The registry lookup keys occurrences; never guess a person from a name.
        person = (mp_lookup or {}).get(key)
        if person:
            name = f'<a href="../abgeordnete/{esc(person)}.html">{name}</a>'
        label = speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0])
        if c["kind"] == speech_kinds.ANSPRACHE:
            # ADR 0004: the card names in what capacity the address was given.
            role = derive.role_without_name(derive.role_text(speaker), (
                speaker.get("display_name"), speaker.get("first_name"), speaker.get("last_name")))
            label = f"{label} · {role}" if role else label
        label = esc(label)
        page = (c.get("source_page") or {}).get("page")
        href = pdf_page_href(protocol, page)
        source_label = f"Originalprotokoll · S. {page}" if page else "Originalprotokoll"
        source = f'<a href="{esc(href)}">{esc(source_label)}</a>' if href else ""
        # Keys are matched by the store's rule (key_text), so a key differing only in
        # whitespace still finds its parent, and a blank one looks nothing up.
        parent = key_text(c.get("parent_rede_id"))
        containing = ""
        if parent:
            # The parser emits a Zwischenfrage only as a nested turn (``nested:``), so the key alone tells them apart.
            contained = (key_text(c.get("rede_id")) or "").startswith("nested:")
            parent_label = "Enthaltende Rede" if contained else "Bezugsrede"
            for i, speech in enumerate(item.get("xml_speakers") or []):
                if key_text(speech.get("rede_id")) == parent:
                    containing = f'<a href="#{esc(speech_anchor(item, speech, i))}">{parent_label}</a>'
                    break
            if not containing:
                for other in item.get("xml_contributions") or []:
                    if key_text(other.get("rede_id")) == parent:
                        parent_key = contribution_occurrence_id(protocol.get("id"), agenda_key, other["sequence"], other.get("rede_id"))
                        containing = f'<a href="#{esc(parent_key)}">Enthaltender Beitrag</a>'
                        break
            if not containing:
                # The containing Beitrag of a nested turn was erased (ADR 0007): link to its
                # name on the line render_withheld_contributions prints. Matched through the
                # id function, so a key the store cleans still finds its row. A withheld
                # Rede's own nested turns are never stored as Beiträge, so this branch never
                # meets a withheld Rede; a Kurzintervention answering one is the next branch.
                anchor = withheld_contribution_id(protocol.get("id"), parent)
                for other in item.get("xml_withheld_contributions") or []:
                    if withheld_contribution_id(protocol.get("id"), other.get("rede_id")) == anchor:
                        removed = speech_kinds.WITHHELD_REASONS[speech_kinds.ERASED][0]
                        containing = f'<a href="#{esc(anchor)}">Enthaltender Beitrag</a> ({esc(removed)})'
                        break
            if not containing:
                # A Kurzintervention or Erwiderung is its own <rede> and stays stored when the
                # Rede it answers is withheld (ADR 0005) or erased (ADR 0007): link to that
                # Rede's name on the line render_top_withheld prints, matched through the id
                # function. The line gives the reason; the card says only that the Rede is
                # withheld, or that its text was removed. A withheld unit that would not be a
                # Rede (``would_be``, e.g. one read as a Zwischenfrage) is an „Einheit“ there,
                # as ``withheld_noun`` calls it on that line.
                anchor = withheld_occurrence_id(protocol.get("id"), parent)
                for other in item.get("xml_withheld") or []:
                    if withheld_occurrence_id(protocol.get("id"), other.get("rede_id")) == anchor:
                        note = (speech_kinds.WITHHELD_REASONS[speech_kinds.ERASED][0]
                                if other.get("reason") == speech_kinds.ERASED else "zurückgehalten")
                        unit_label = parent_label if withheld_noun([other], 1) == "Rede" else (
                            "Enthaltende Einheit" if contained else "Bezugseinheit")
                        containing = f'<a href="#{esc(anchor)}">{unit_label}</a> ({esc(note)})'
                        break
        body = "".join(f'<p>{esc(text)}</p>' for text in c.get("paragraphs") or [])
        cards.append(f'<details class="speech-card" id="{esc(key)}"><summary><span class="party-dot"></span><strong>{name}</strong><em>{label}</em></summary><div class="speech-text">{source} {containing}{body}</div></details>')
    return '<div class="speech-cards contribution-cards">' + "".join(cards) + '</div>' if cards else ""


def render_top_contributions(item: dict[str, Any]) -> str:
    """The Beiträge of one agenda item by kind: what was said there that is no
    Rede. Empty when there are none."""
    counts = contribution_counts(item)
    for kind in counts:
        speech_kinds.validate_kind(kind)
    if not counts:
        return ""
    parts = [
        f"{format_int(counts[kind])} {speech_kinds.KIND_LABELS[kind][0 if counts[kind] == 1 else 1]}"
        for kind in speech_kinds.CONTRIBUTION_KINDS
        if counts.get(kind)
    ]
    return (
        '<p class="top-contributions">Weitere Beiträge, keine Reden und nicht mitgezählt: '
        f"{esc(', '.join(parts))}.</p>"
    )


def withheld_speaker_name(speaker: dict[str, Any] | None) -> str:
    """The speaker of a withheld unit as the line names them: the name as the cards
    print it (``derive.undouble``), with the Fraktion when the record has one."""
    speaker = speaker or {}
    name = derive.undouble(speaker.get("display_name")) or "Unbekannter Redner"
    return f"{name} ({speaker['fraktion']})" if speaker.get("fraktion") else name


def withheld_noun(rows: list[dict[str, Any]], count: int) -> str:
    """What the Dossier calls ``count`` of one agenda item's withheld units: Rede(n)
    where each counts as a withheld Rede (``validate_dip_protocol.WOULD_BE_REDE``),
    else Einheit(en), which is true of a unit read as a Zwischenfrage, the
    Redner's own words or another Beitrag kind as well."""
    reden = all(row.get("would_be") in validate_dip_protocol.WOULD_BE_REDE for row in rows)
    if count == 1:
        return "Rede" if reden else "Einheit"
    return "Reden" if reden else "Einheiten"


def render_top_withheld(item: dict[str, Any], protocol: dict[str, Any]) -> str:
    """The units of one agenda item the parser withheld (ADR 0005) or erased on
    request (ADR 0007), Reden or units a reviewed entry reads as a Beitrag kind
    (``withheld_noun``): who, and why, without the text. They count nowhere, so the page says so instead of
    leaving a speaker out silently. Each name carries the id its stored row has, so a
    Kurzintervention or Erwiderung answering the Rede links to it. Empty when there are none."""
    rows = item.get("xml_withheld") or []
    if not rows:
        return ""
    parts = []
    # A whole Rede of another speaker that a unit's entry reads in it (``turns``) is a
    # withheld Rede too (owner decision 2026-12-14): it follows its unit on the line
    # and in the count, as the gap note and DATA.md count it.
    counted: list[dict[str, Any]] = []
    for row in rows:
        label = speech_kinds.WITHHELD_REASONS.get(row.get("reason"), (row.get("reason") or "", ""))[0]
        anchor = withheld_occurrence_id(protocol.get("id"), row.get("rede_id"))
        entry = f"{withheld_speaker_name(row.get('speaker'))}: {label}"
        parts.append(f'<span id="{esc(anchor)}">{esc(entry)}</span>')
        counted.append(row)
        for turn in row.get("nested_turns") or []:
            if turn.get("would_be") in validate_dip_protocol.WOULD_BE_REDE:
                parts.append(f"<span>{esc(withheld_speaker_name(turn.get('speaker')) + ': ganze Rede in dieser Einheit')}</span>")
                counted.append(turn)
    nested = len(counted) - len(rows)
    if nested and withheld_noun(rows, len(rows)) not in ("Rede", "Reden"):
        # Beside a unit that is no Rede, the units and the nested Reden are counted
        # apart: a nested Rede is no unit of its own (19/18).
        count = (f"{format_int(len(rows))} {withheld_noun(rows, len(rows))} und {format_int(nested)} "
                 f"{'ganze Rede' if nested == 1 else 'ganze Reden'} darin")
    else:
        count = f"{format_int(len(counted))} {withheld_noun(counted, len(counted))}"
    # An erased Rede keeps no text anywhere (ADR 0007): the pointer says so.
    erased = sum(row.get("reason") == speech_kinds.ERASED for row in rows)
    where = ("Grund in withheld_units." if erased == len(rows)
             else "Text und Grund in withheld_units, außer wo der Text auf Verlangen entfernt ist." if erased
             else "Text und Grund in withheld_units.")
    if nested:
        where = where[:-1] + ", die ganzen Reden anderer Redner darin in withheld_turns."
    return (
        f'<p class="top-contributions top-withheld">Zurückgehalten, nicht mitgezählt ({count}): '
        f"{'; '.join(parts)}. {where}</p>"
    )


def render_withheld_contributions(item: dict[str, Any], protocol: dict[str, Any]) -> str:
    """The Beiträge of one agenda item, or of the sitting, erased on request
    (ADR 0007): who, and of what kind, without the text. An erased Beitrag counts
    nowhere and is gone from the cards, so the page names it here. Each name carries
    the id its stored row has, so a turn whose containing Beitrag was erased links
    to it. Empty when there are none."""
    rows = sorted(item.get("xml_withheld_contributions") or [], key=lambda row: row["sequence"])
    if not rows:
        return ""
    parts = []
    for row in rows:
        speech_kinds.validate_kind(row["kind"])
        anchor = withheld_contribution_id(protocol.get("id"), row["rede_id"])
        entry = f"{withheld_speaker_name(row.get('speaker'))}, {speech_kinds.KIND_LABELS[row['kind']][0]}"
        parts.append(f'<span id="{esc(anchor)}">{esc(entry)}</span>')
    noun = "Beitrag" if len(rows) == 1 else "Beiträge"
    # An erased Beitrag's reason is always "erased" (validate_dip_protocol.erased_contribution),
    # so the line gives none per row; withheld_contributions keeps no text.
    return (
        f'<p class="top-contributions top-withheld">Auf Verlangen entfernt, nicht mitgezählt ({format_int(len(rows))} {noun}): '
        f"{'; '.join(parts)}. Grund in withheld_contributions.</p>"
    )


#: The parser's evidence on a reviewed procedural or Sitzungsleitung <rede> (ADR 0004).
REVIEWED_PROCEDURAL_EVIDENCE = ("procedural (reviewed)", "Sitzungsleitung (reviewed)")
NO_REDEN_PROCEDURAL = ("Keine Reden: Was das Protokoll hier als Rede druckt, sind Verfahrensschritte "
                       "(Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung), die nicht als Rede zählen.")


def reviewed_procedural(item: dict[str, Any]) -> bool:
    """Whether the agenda item held a <rede> the reviewed list reads as a
    procedural step or Sitzungsleitung (not stored, not counted)."""
    return any(str(d.get("evidence") or "").startswith(REVIEWED_PROCEDURAL_EVIDENCE)
               for d in item.get("xml_turn_diagnostics") or [])


def contribution_counts(item: dict[str, Any]) -> dict[str, int]:
    """The agenda item's Beiträge per kind."""
    return speech_kinds.kind_counts(item.get("xml_contributions") or [])


def format_question_counts(speech_count: int, counts: dict[str, int]) -> str:
    """"2 Reden, 61 Fragen, 60 Antworten": the Reden of a question format and
    its Beiträge; a zero is left out."""
    questions = counts.get(speech_kinds.BEFRAGUNG_FRAGE, 0) + counts.get(speech_kinds.FRAGESTUNDE_FRAGE, 0)
    answers = counts.get(speech_kinds.BEFRAGUNG_ANTWORT, 0) + counts.get(speech_kinds.FRAGESTUNDE_ANTWORT, 0)
    parts = [
        format_count(n, singular, plural)
        for n, singular, plural in ((speech_count, "Rede", "Reden"), (questions, "Frage", "Fragen"), (answers, "Antwort", "Antworten"))
        if n
    ]
    return ", ".join(parts)


def safe_href(url: Any) -> str | None:
    """Return an allowlisted Bundestag https URL, otherwise omit the link."""
    text = str(url or "").strip()
    if not text:
        return None
    try:
        return publication.validate_external_url(text, "bundestag-dip")
    except publication.PublicationStateError:
        return None


# Agenda headings are procedure-first: "Beratung des Antrags der Abgeordneten
# <fifteen names> und der Fraktion X <the actual subject>". Of the 2.727 headings
# in the archive (measured 2026-09-22) 2.238 open with one of the forms below, so
# the first visible words name a procedure and a Fraktion, never the topic. The
# rules cut the recognised opener and leave everything else untouched.
#
# Known limits, both left to the caller: a heading that bundles sub-items keeps
# the second item's opener ("… Lebensmittelspenden fördern b) Beratung des
# Antrags der …"), and the committee tail ("Beschlussempfehlung und Bericht des
# … Ausschusses") stays on the end. Both are length problems, and the cards and
# ranking rows truncate anyway.
_FRAKTION_NAME = (
    r"(?:CDU/CSU|SPD|AfD|BÜNDNIS\s*90/DIE\s*GRÜNEN|FDP|DIE\s*LINKE|Die\s*Linke|"
    r"BSW|Gruppe\s+(?:Die\s+Linke|BSW)|fraktionslos)"
)
_HEADING_ACTORS = (
    rf"(?:{_FRAKTION_NAME}(?:\s*,\s*(?:der\s+)?{_FRAKTION_NAME})*"
    rf"(?:\s+und\s+(?:der\s+)?{_FRAKTION_NAME})*|Bundesregierung|Bundesrates)"
)
_HEADING_BY = (
    rf"(?:Fraktion(?:en)?(?:\s+der)?\s+|Abgeordneten\s+.+?\s+und\s+der\s+Fraktion(?:\s+der)?\s+|"
    rf"Gruppe\s+)?{_HEADING_ACTORS}"
)

# "1 a) ", "a) ", "8 ", "– ": the TOP enumeration, stripped before anything else.
_HEADING_ENUMERATION = re.compile(r"^(?:\d{1,3}\s*[a-z]?\)|\d{1,3}(?=\s)|[a-z]\)|[–—-])\s*")

# " b) ", " c) ": a second sub-item starting inside a bundled heading (e.g. an
# Antrag under a) followed by a Gesetzentwurf under b)). Matching openers
# against the whole heading lets an unanchored rule (the Gesetzentwurf rule
# below) skip past the first sub-item and pick up the second one's topic
# instead, silently dropping the first. Bound matching to what precedes this.
_HEADING_SUB_ITEM = re.compile(r"\s[a-z]\)\s")

_HEADING_OPENERS: tuple[re.Pattern[str], ...] = (
    # "Erste Beratung des von der Bundesregierung eingebrachten Entwurfs eines
    # Gesetzes zur Änderung …" -> "Gesetz zur Änderung …"
    re.compile(r"^.*?\beingebrachten\s+Entwurfs\s+(?:eines|einer)\s+(?P<rest>\S.+)$"),
    # "Aktuelle Stunde auf Verlangen der Fraktion der CDU/CSU <Thema>"
    re.compile(rf"^Aktuelle\s+Stunde\s+auf\s+Verlangen\s+(?:der|des)\s+{_HEADING_BY}\s+(?P<rest>\S.+)$"),
    # "Beratung der Beschlussempfehlung … zu dem Antrag der Fraktion X <Thema>"
    re.compile(
        rf"^Beratung\s+der\s+Beschlussempfehlung.+?\bzu\s+dem\s+\S+\s+(?:der|des)\s+{_HEADING_BY}\s+(?P<rest>\S.+)$"
    ),
    # "Beratung des Antrags/der Unterrichtung … der Fraktion X <Thema>"
    re.compile(rf"^Beratung\s+(?:des|der)\s+\S+\s+(?:der|des|durch\s+die)\s+{_HEADING_BY}\s+(?P<rest>\S.+)$"),
    # "Beratung der Beschlussempfehlung des Ausschusses für X (1. Ausschuss) <Thema>"
    re.compile(r"^Beratung\s+(?:der|des)\s+.+?\(\d{1,2}\.\s*Ausschuss\)\s*(?:[–—-]\s*)?(?P<rest>\S.+)$"),
    # "Abgabe einer Regierungserklärung durch den Bundeskanzler: <Thema>"
    re.compile(r"^Abgabe\s+einer\s+Regierungserklärung\s+durch\s+.+?:\s*(?P<rest>\S.+)$"),
)

# The Gesetzentwurf rule leaves a genitive behind ("Gesetzes zur …",
# "Dreizehnten Gesetzes zur …", "Infrastruktur-Zukunftsgesetzes").
_HEADING_GENITIVE = re.compile(r"^(?:(?P<ordinal>\w+en)\s+)?(?P<noun>[\w-]*[Gg]esetzes)\b")


def _heading_nominative(match: re.Match[str]) -> str:
    noun = match.group("noun")[:-2]
    ordinal = match.group("ordinal")
    return f"{ordinal[:-2]}es {noun}" if ordinal else noun


def strip_heading_boilerplate(heading: Any) -> str:
    """An agenda heading with its procedural opener removed.

    Returns the whitespace-normalised heading unchanged when no rule matches,
    and "" when there is no heading at all.
    """
    text = " ".join(str(heading or "").split())
    if not text:
        return ""
    for _ in range(4):
        shorter = _HEADING_ENUMERATION.sub("", text, count=1)
        if shorter == text:
            break
        text = shorter
    boundary = _HEADING_SUB_ITEM.search(text)
    first_item = text[: boundary.start()] if boundary else text
    for index, rule in enumerate(_HEADING_OPENERS):
        match = rule.match(first_item)
        if not match:
            continue
        rest = match.group("rest").strip()
        if index == 0:
            rest = _HEADING_GENITIVE.sub(_heading_nominative, rest, count=1)
        return rest or text
    return text


def listed_label_and_title(item: dict[str, Any]) -> tuple[str, str]:
    """The label and the title of an agenda item in a list. An item without a
    heading (such as "Zur Geschäftsordnung") is titled by its label, which then
    does not stand beside the title ("")."""
    label = str(item.get("top_id") or "").strip()
    heading = " ".join(str(item.get("heading") or "").split())
    return (label, heading) if heading else ("", label or "Tagesordnungspunkt ohne Bezeichnung")


def agenda_topic(proceeding_title: Any = None, heading: Any = None) -> str | None:
    """What an agenda item is about, in reader's words, or None.

    ``proceeding_title`` is the DIP Vorgang title of the item's leading
    proceeding (``proceeding_positions.title``; present for 22.910 of the
    35.239 archived speeches on 2026-09-22) and wins whenever it exists,
    because DIP already writes it subject-first. ``heading`` is the XML
    ``agenda_items.heading`` (32.252 speeches) and is used only as the
    fallback, boilerplate stripped. Neither present, no topic: the caller
    omits its topic clause rather than printing a procedure.
    """
    title = " ".join(str(proceeding_title or "").split())
    if title:
        return title
    return strip_heading_boilerplate(heading) or None


#: What a heading paragraph opens with. The marker is a sub-item's letter ("a)", "4 a)",
#: "ZP 2 b)") or the number of a whole item ("ZP 2", "22 Beratung …"); other numbers belong
#: to the text ("17. Juni 1953", "15. Bericht …"). A dash opens an entry inside a
#: sub-item, but "– Einzelplan 20 –" is a title between dashes, unless it opens a reading.
_TOP_MARKER = re.compile(
    r"(?P<marker>(?:ZP ?\d+\.?|(?:\d+|[IVX]+)\.?"
    r"(?= ?(?:[a-z]{1,4}\)|–|- |(?:Beratung|Erste|Zweite|Dritte|Wahlvorschlag)\b)))?"
    r" ?(?:[a-z]{1,4}\))?) ?(?P<dash>(?:–|-(?= ))(?:(?= ?(?:Erste|Zweite|Dritte)\b)|(?!.*[–-]$)))? ?"
)

#: What some protocols print bold below an item though it is no subject: its Drucksache, and
#: that the lead committee of its referral is disputed.
_TOP_REFERENCE = re.compile(r"Drucksachen? \d|Federführung strittig")

#: What still belongs to an item after its Drucksache: the report on it, what it is about, and
#: the rest of the committees it goes to. Anything else opens the next item.
_TOP_SAME_ITEM = re.compile(r"(?:\w+ )?(?:Beschlussempfehlung|Bericht)\b|hier:|Stellungnahme\b|Ausschuss für\b")

#: What opens an item of its own even where no Drucksache is printed before it.
_TOP_NEW_ITEM = re.compile(r"(?:(?:Erste|Zweite|Zweite und dritte|Dritte) )?Beratung\b|Wahlvorschl[aä]ge?\b")

#: A reading or final vote as the chair calls it later in the sitting ("dritten Beratung").
#: The Protokoll prints it bold among the speeches, so it is no title and no part of the item
#: above it.
_TOP_READING = re.compile(r"(?:zweite|dritte)n? Beratung|Schlussabstimmung", re.IGNORECASE)

#: What closes some sittings: a correction to the record of an earlier one, printed bold after
#: the last item. It is no title either, and its own text can follow it.
_TOP_CORRECTION = re.compile(r"Berichtigung(?:en)?")

#: DESIGN.md "Long words and long titles": a longer official title is set in body, not in a heading.
TOP_TITLE_CHARS = 140


def top_parts(item: dict[str, Any]) -> list[dict[str, Any]]:
    """The heading of an agenda item as the parts the Protokoll prints: each a dict of
    ``marker`` and ``content``, whose entries are paragraphs or, for a dash, a part.

    Empty where the item is titled by its ``heading`` as it is: the report has no
    ``heading_paragraphs`` (parsed before it held them), they do not add up to ``heading``,
    or one short paragraph is the whole heading.
    """
    paragraphs = item.get("heading_paragraphs") or []
    heading = derive.clean_text(item.get("heading"))
    lines = validate_dip_protocol.heading_lines(paragraphs)
    made = {id(line) for line in lines}  # by identity: two lines can be equal
    if validate_dip_protocol.joined_heading(paragraphs) != heading:
        return []
    if len(heading) <= TOP_TITLE_CHARS and len(lines) == 1:
        return []
    parts: list[dict[str, Any]] = []
    part: dict[str, Any] | None = None
    entry: dict[str, Any] | None = None
    part_column = entry_column = entries = 0
    after_subject = after_reference = False
    for paragraph in paragraphs:
        if id(paragraph) not in made:
            if "NaS" in paragraph["klasse"]:
                # The opener of another item, which ``heading`` leaves out ("ZP 2 Beratung …"):
                # its title follows, and must not stand under the item before it.
                part = None
            elif "Drs" in paragraph["klasse"] or _TOP_REFERENCE.match(derive.clean_text(paragraph["text"])):
                after_reference = True
            continue
        subject = paragraph["klasse"] in {"T_fett", "T_E_fett"}
        text = derive.clean_text(paragraph["text"])
        match = _TOP_MARKER.match(text)
        marker, dash, start = match["marker"].strip(), match["dash"], match.end()
        if part and marker and subject and after_subject and not after_reference:
            # "b)" printed bold right below "hier: a)" (19/68): a list inside the title, no item.
            marker, dash, start = "", None, 0
        reference = bool(_TOP_REFERENCE.match(text))
        reading = bool(_TOP_READING.fullmatch(text))
        apart = reading or bool(_TOP_CORRECTION.fullmatch(text))
        # The tabs up to a text are its column in print. Wahlperiode 18 and 19 print
        # almost none (0), 20 only some: there only a report leaves an entry, once it can
        # be on several.
        column = paragraph["text"].count("\t")
        if part and not marker and not dash:
            if entry and (
                column < entry_column if column
                else entries > 1 and (after_reference or not subject and _TOP_SAME_ITEM.match(text))
            ):
                entry = None
            if (
                0 < column < part_column
                or apart
                or (after_reference and not reference and not _TOP_SAME_ITEM.match(text))
                or (after_subject and not subject and _TOP_NEW_ITEM.match(text))
            ):
                part = None
        elif dash and not entries and after_reference and _TOP_NEW_ITEM.match(text[start:]):
            # The first of several bills, after an item that has no dash of its own.
            part = None
        if marker or not part:
            part, entry, entries = {"marker": marker, "content": []}, None, 0
            part_column = column - bool(dash) if marker else 0
            parts.append(part)
        if dash:
            entry, entry_column, entries = {"marker": dash, "content": []}, column, entries + 1
            part["content"].append(entry)
        (entry or part)["content"].append({
            "subject": subject and not reference and not apart,
            "text": text[start:],
        })
        # The next item can follow a reading as it follows a Drucksache.
        after_subject, after_reference = subject, reference or reading
    return parts


def render_top_parts(parts: list[dict[str, Any]]) -> str:
    """``top_parts`` as markup. Every marker is text, so print and copying keep the wording whole."""
    cells = []
    for part in parts:
        content = "".join(
            render_top_parts([entry]) if "content" in entry
            else (f'<p class="top-subject">{esc(entry["text"])}</p>' if entry["subject"] else f'<p>{esc(entry["text"])}</p>')
            for entry in part["content"]
        )
        marker = f'<span class="top-marker">{esc(part["marker"])}</span>' if part["marker"] else ""
        cells.append(f'{marker}<div class="top-part">{content}</div>')
    return f'<div class="top-parts">{"".join(cells)}</div>'


def topic_identity(item: dict[str, Any]) -> dict[str, Any]:
    """What a radar row is named after.

    Procedures come from ``api.positions`` in DIP order, then from each position's
    ``mitberaten`` twins (they carry id, titel, vorgangstyp and vorgangsposition;
    in 40 TOPs of the archive the only Gesetzgebung procedure is a twin). Dedup is
    first-seen by id; titles are compared after whitespace normalisation.

    Lead = the first Gesetzgebung procedure, else the first procedure. A group with
    no Gesetzgebung and several distinct titles is ``equal_weight``: it has no lead
    title and renders every title alike (Final Gate decision, 2026-09-15). Items
    without any title fall back to the XML heading, then the TOP id.
    """
    procedures, lead = derive.agenda_procedures(item)
    titles: list[str] = []
    for procedure in procedures:
        if procedure["titel"] and procedure["titel"] not in titles:
            titles.append(procedure["titel"])
    type_counts: Counter[str] = Counter(p["vorgangstyp"] for p in procedures if p["vorgangstyp"])

    equal_weight = lead is not None and lead["vorgangstyp"] != "Gesetzgebung" and len(titles) > 1
    if equal_weight:
        lead_title = None
    elif titles:
        lead_title = lead["titel"] if lead and lead["titel"] else titles[0]
    else:
        lead_title = (
            short(item.get("heading"), RADAR_TITLE_CHARS)
            or str(item.get("top_id") or "").strip()
            or f"Tagesordnungspunkt {source_index(item.get('index'))}"
        )

    return {
        "procedures": procedures,
        "vorgang_ids": [p["vorgang_id"] for p in procedures],
        "titles": titles,
        "type_counts": type_counts,
        "lead": lead,
        "lead_title": lead_title,
        "lead_type": lead["vorgangstyp"] if lead else "",
        "lead_position": lead["vorgangsposition"] if lead else "",
        "equal_weight": equal_weight,
    }


# (nominative singular, nominative plural, dative plural)
_TYPE_PLURALS = {
    "Antrag": ("Antrag", "Anträge", "Anträgen"),
    "Entschließungsantrag": ("Entschließungsantrag", "Entschließungsanträge", "Entschließungsanträgen"),
    "Gesetzgebung": ("Gesetzentwurf", "Gesetzentwürfe", "Gesetzentwürfen"),
}


def type_label(identity: dict[str, Any]) -> str:
    """"Gesetzgebung · 1. Beratung · mit 2 Anträgen" and friends.

    Counts are over procedures, never over titles. Unknown or mixed remainders use
    the type-neutral "Vorlagen"; the types themselves go into the element's title
    attribute by the caller.
    """
    parts = [identity.get("lead_type") or "", identity.get("lead_position") or ""]
    procedures = identity.get("procedures") or []
    others = [p for p in procedures if p is not identity.get("lead")]
    if others:
        other_types = Counter(p["vorgangstyp"] for p in others)
        only_type = next(iter(other_types)) if len(other_types) == 1 else None
        n = len(others)
        if identity.get("lead_type") and only_type == identity.get("lead_type") and only_type in _TYPE_PLURALS:
            plural = _TYPE_PLURALS[only_type][1]
            parts.append(f"{n + 1} {plural} gemeinsam")
        elif only_type in _TYPE_PLURALS:
            singular, _, dative = _TYPE_PLURALS[only_type]
            parts.append(f"mit {n} {singular if n == 1 else dative}")
        elif only_type == identity.get("lead_type") and only_type:
            parts.append(f"{n + 1} Vorlagen gemeinsam")
        else:
            parts.append(f"mit {n} weiteren Vorlagen" if n > 1 else "mit 1 weiteren Vorlage")
    return " · ".join(part for part in parts if part)


def topic_row(
    item: dict[str, Any],
    entry: dict[str, Any],
    *,
    total: int,
    occurrences: dict[str, list[dict[str, Any]]],
    dossier_href: str,
    vorgang_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One radar row: what the TOP is, how much of the week it took, who spoke."""
    protocol = _entry_protocol(entry)
    stats = item_stats(item, protocol)
    identity = topic_identity(item)
    current_week = iso_week_key(protocol.get("datum"))
    speech_count = int(stats["speech_count"])
    party_total = sum(stats["party_counts"].values())

    # Earliest earlier-week appearance over the row's procedures, lead id first.
    # A sitting without a date cannot be placed in time, so it gets no trace.
    trace = None
    candidate_ids = []
    if identity["lead"]:
        candidate_ids.append(identity["lead"]["vorgang_id"])
    candidate_ids.extend(v for v in identity["vorgang_ids"] if v not in candidate_ids)
    for vorgang_id in candidate_ids if current_week is not None else []:
        earlier = [o for o in occurrences.get(vorgang_id, []) if o["week"] < current_week]
        if earlier:
            first = earlier[0]
            current = next((p for p in identity["procedures"] if p["vorgang_id"] == vorgang_id), None)
            trace = {
                "vorgang_id": vorgang_id,
                "first": first,
                "current_position": current["vorgangsposition"] if current else "",
            }
            break

    summary = item.get("llm_summary") or {}
    if not (summary.get("text") and summary.get("source_chunks")):
        summary = None
    votes = derive.item_votes(item)
    tagging = politikfelder.tags_for_agenda_item(
        item,
        vorgang_cache or politikfelder.empty_cache(),
        wahlperiode=derive.report_wahlperiode(entry.get("report") or {}),
    )

    return {
        "page_path": entry.get("page_path"),
        "dossier_href": dossier_href,
        "datum": protocol.get("datum"),
        "dokumentnummer": protocol.get("dokumentnummer"),
        "index": source_index(item.get("index")),
        "top_id": item.get("top_id"),
        "heading": item.get("heading"),
        "speech_count": speech_count,
        "share": percent(speech_count, total),
        "party_counts": stats["party_counts"],
        "party_total": party_total,
        "speakers": stats["speakers"],
        "speakers_complete": party_total >= speech_count,
        "identity": identity,
        "trace": trace,
        "summary": summary,
        "has_votes": bool(votes),
        "politikfelder": politikfelder.shown(tagging),
        "item": item,
        "stats": stats,
    }


def week_topic_rows(
    week_entries: list[dict[str, Any]],
    occurrences: dict[str, list[dict[str, Any]]],
    *,
    total: int,
    dossier_href_for: Callable[[dict[str, Any]], str],
    rank_limit: int = RADAR_ROWS,
    hard_cap: int = RADAR_ROWS_MAX,
    vorgang_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The week's radar: ranked debate rows, the question formats, the rest.

    `total` is the week's speech count from week_stats() so the header and every
    share use one denominator. Zero-speech items and question formats never rank.
    Rows are sorted by speech count, then newest sitting first, then agenda order.
    Every row tied with the `rank_limit`-th count is included; if that tied group
    does not fit within `hard_cap`, the list is cut back to the last full rank and
    the tied rows count towards `remaining`. When no full rank exists (the very
    first rows already tie beyond the cap) the first `rank_limit` rows are shown.

    Returns {"rows", "formats", "remaining"}: `formats` are the excluded
    question formats that hold Reden or Beiträge as {heading, speech_count,
    contribution_counts, share, href, datum, index}; `remaining` counts the speech-bearing, unranked, non-format
    items per sitting as (dokumentnummer, page_path, n).
    """
    candidates: list[dict[str, Any]] = []
    formats: list[dict[str, Any]] = []
    for entry in week_entries:
        report = entry.get("report") or {}
        protocol = _entry_protocol(entry)
        dossier_href = dossier_href_for(entry)
        for item in report.get("agenda_items") or []:
            speech_count = int(item_stats(item)["speech_count"])
            counts = contribution_counts(item)
            question_format = is_question_format(item)
            if not speech_count and not (question_format and counts):
                continue
            if question_format:
                formats.append(
                    {
                        "heading": " ".join(str(item.get("heading") or "").split()),
                        "speech_count": speech_count,
                        "contribution_counts": counts,
                        "share": percent(speech_count, total),
                        "href": f"{dossier_href}#top-{source_index(item.get('index'))}",
                        "datum": protocol.get("datum"),
                        "index": source_index(item.get("index")),
                        "top_id": item.get("top_id"),
                    }
                )
                continue
            candidates.append(
                topic_row(
                    item, entry, total=total, occurrences=occurrences, dossier_href=dossier_href,
                    vorgang_cache=vorgang_cache,
                )
            )

    # Count desc; within a count the newest sitting first, then agenda order.
    candidates.sort(key=lambda row: (-row["speech_count"], -(_parse_datum(row["datum"]) or date.min).toordinal(), row["index"] or 0))

    if len(candidates) <= rank_limit:
        rows = candidates
    else:
        cutoff = candidates[rank_limit - 1]["speech_count"]
        above = [row for row in candidates if row["speech_count"] > cutoff]
        tied = [row for row in candidates if row["speech_count"] == cutoff]
        if len(above) + len(tied) <= hard_cap:
            rows = above + tied
        elif above:
            rows = above
        else:
            rows = candidates[:rank_limit]

    # Unranked debates per sitting, in the week's sitting order. Sittings are
    # told apart by page path (a dokumentnummer can be missing), rows by item.
    ranked = {id(row["item"]) for row in rows}
    per_sitting: dict[Any, list[Any]] = {}
    for entry in week_entries:
        page_path = entry.get("page_path")
        document = str(_entry_protocol(entry).get("dokumentnummer") or "") or (Path(page_path).stem if page_path else "")
        per_sitting[page_path] = [document, 0]
    for row in candidates:
        if id(row["item"]) in ranked:
            continue
        per_sitting[row["page_path"]][1] += 1
    remaining = [(document, page_path, n) for page_path, (document, n) in per_sitting.items() if n]

    return {"rows": rows, "formats": formats, "remaining": remaining}


def protocol_title(report: dict[str, Any]) -> str:
    protocol = report.get("protocol") or {}
    return f"open-parlament · {protocol.get('dokumentnummer', 'Plenarprotokoll')}"


def render_badges(items: list[dict[str, Any]], class_name: str = "badge") -> str:
    return "".join(f'<span class="{class_name}">{esc(item)}</span>' for item in items)


def render_party_stack(
    counter: Counter[str],
    total: int,
    min_width: float = 4.0,
    class_name: str = "stack",
) -> str:
    """Stacked party bar. The radar passes min_width=0 for exact widths."""
    if total <= 0:
        return f'<div class="{class_name} empty"></div>'
    parts = []
    for party, count in counter.most_common():
        width = max(min_width, count / total * 100)
        color = PARTY_COLORS.get(party, "#6b7280")
        parts.append(
            f'<span style="width:{width:.2f}%;background:{color}" '
            f'title="{esc(party)}: {count}"></span>'
        )
    return f'<div class="{class_name}">{"".join(parts)}</div>'


# Week-comparison markup. Same technique as render_party_stack above: plain divs
# with an inline width or height percentage, no chart library and no SVG, because
# the only script this site ships is the handful of inline blocks it emits itself.


def render_delta(value: float | None, unit: str = "%", digits: int = 1) -> str:
    """An up/down/flat delta chip. `None` means "no basis to compare"."""
    if value is None:
        return '<span class="week-delta flat">n/a</span>'
    rounded = round(value, digits)
    if rounded == 0:
        return '<span class="week-delta flat">&plusmn;0</span>'
    direction = "up" if rounded > 0 else "down"
    arrow = "&#9650;" if rounded > 0 else "&#9660;"
    sign = "+" if rounded > 0 else "&minus;"
    number = f"{abs(rounded):.{digits}f}".replace(".", ",")
    return f'<span class="week-delta {direction}">{arrow} {sign}{number}&nbsp;{esc(unit)}</span>'


#: The sparkline's accessible name, pointing to the table render_sparkline_table() builds.
SPARKLINE_LABEL = ("Reden je Woche mit Dossier als Säulen; die Werte stehen in der Tabelle „Verlauf als Tabelle“ "
                   "unter dem Diagramm.")


def render_sparkline(points: list[dict[str, Any]]) -> str:
    """A CSS micro bar chart of the stored Reden per sitting week. A week with a
    cut sitting (week_sparkline_points) gets a dashed cap on its bar, as tall as
    the Reden DIP lists after the cut on the bars' scale, up to the track's top;
    where that count is open (a floor of zero) the bar is outlined instead. No
    bar's figure moves. The chart is an image whose values are in
    render_sparkline_table()."""
    if not points:
        return '<div class="week-spark empty"></div>'
    values = [max(0, int(point.get("value") or 0)) for point in points]
    gaps = [max(0, int(point.get("cut_reden", 0))) for point in points]  # a point with no key has no cut
    peak = max(value + gap for value, gap in zip(values, gaps)) or 1
    weeks = []
    for point, value, gap in zip(points, values, gaps):
        height = max(6.0, value / peak * 100)
        cap = f'<span class="spark-gap" style="height:{min(gap / peak * 100, 100 - height):.1f}%"></span>' if gap else ""
        bar_class = "spark-bar open" if point.get("cut_open") and not gap else "spark-bar"
        weeks.append(f'<span class="spark-week">{cap}<span class="{bar_class}" style="height:{height:.1f}%"></span></span>')
    return f'<div class="week-spark" role="img" aria-label="{esc(SPARKLINE_LABEL)}">{"".join(weeks)}</div>'


def _sparkline_missing_cell(point: dict[str, Any]) -> str:
    """A week's Reden DIP lists after its cuts, as render_sparkline() marks them:
    "–" without a cut sitting, the count, "mindestens N" for a floor, "Anzahl
    offen" for a floor of zero."""
    if not point["cut_sittings"]:
        return "–"
    if point["cut_open"]:
        return f"mindestens {format_int(point['cut_reden'])}" if point["cut_reden"] else "Anzahl offen"
    return format_int(point["cut_reden"])


def render_sparkline_table(points: list[dict[str, Any]]) -> str:
    """The values of render_sparkline() as a collapsed table, oldest week first:
    each week's stored Reden and, when a plotted week holds a cut sitting, the
    Reden DIP lists after its cuts and every cut sitting of it. The table sits in
    a focusable, named .spark-table-scroll region (a div, never a section), so a
    table wider than a phone scrolls there, not the page. Empty without points
    (week_sparkline_points)."""
    if not points:
        return ""
    cut = any(point["cut_sittings"] for point in points)
    head = '<th scope="col">Woche</th><th scope="col" class="num">Reden</th>'
    if cut:
        head += '<th scope="col" class="num">Laut DIP fehlende Reden</th><th scope="col">Vorzeitig endende Protokolldateien</th>'
    rows = []
    for point in points:
        cells = f'<th scope="row">{esc(point["label"])}</th><td class="num">{format_int(int(point["value"]))}</td>'
        if cut:
            cells += (f'<td class="num">{esc(_sparkline_missing_cell(point))}</td>'
                      f'<td>{esc(", ".join(point["cut_sittings"]) or "–")}</td>')
        rows.append(f"<tr>{cells}</tr>")
    summary = f'Verlauf als Tabelle ({format_count(len(points), "Woche mit Dossier", "Wochen mit Dossier")})'
    return (f'<details class="spark-table"><summary>{esc(summary)}</summary>'
            '<div class="spark-table-scroll" tabindex="0" role="region" aria-label="Verlauf als Tabelle">'
            f'<table aria-label="Reden je Woche mit Dossier"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></details>')


#: The Redeanteil rows outside the Zusammenschlüsse (CONTEXT.md, Redeanteil je
#: Zusammenschluss), in the order the card lists them below the split: the
#: three Sprechrolle sides, then fraktionslos and Unbekannt.
SHARE_ROWS_OUTSIDE = (*derive.SPRECHROLLE_LABELS.values(), *sorted(derive.NO_ZUSAMMENSCHLUSS, key=str.casefold))


def render_share_shift(current: Counter[str], previous: Counter[str] | None, *, show_deltas: bool = True) -> str:
    """Redeanteil je Zusammenschluss of the week's Reden, optionally with the
    shift in percentage points: the Zusammenschlüsse by count, then, below a
    split, the three Sprechrolle sides, fraktionslos and Unbekannt. Every row with
    Reden is shown, so the shares add up to 100 %; with deltas, a row that had
    Reden only in the compared week is shown at 0 %, so the shifts net to zero."""
    total_now = sum(current.values())
    if not total_now:
        return '<p class="week-note">Keine Redebeitr&auml;ge zugeordnet.</p>'
    total_before = sum(previous.values()) if previous else 0
    shown = Counter(current)
    if total_before and show_deltas:
        shown.update({party: 0 for party, count in previous.items() if count and party not in current})
    groups = [party for party, _count in shown.most_common() if party not in SHARE_ROWS_OUTSIDE]
    outside = [party for party in SHARE_ROWS_OUTSIDE if party in shown]
    rows = []
    for party in [*groups, *outside]:
        count = current.get(party, 0)
        share = percent(count, total_now)
        shift = None
        if total_before:
            shift = share - percent(previous.get(party, 0), total_before)
        color = PARTY_COLORS.get(party, "#6b7280")
        row_class = "week-row week-row-split" if groups and outside and party == outside[0] else "week-row"
        rows.append(
            f"""
            <li class="{row_class}">
              <span class="week-label">{esc(party)}</span>
              <span class="week-bar"><span style="width:{share:.2f}%;background:{color}"></span></span>
              <strong>{format_percent(share)}</strong>
              {render_delta(shift, "pp") if show_deltas else ""}
            </li>"""
        )
    list_class = "week-list" if show_deltas else "week-list week-list-current-only"
    return f'<ul class="{list_class}">{"".join(rows)}</ul>'


def render_type_mix(
    current: Counter[str],
    previous: Counter[str] | None,
    limit: int = 6,
    glossary_href: str = "sources.html",
) -> str:
    """TOP counts per distinct Vorgangstyp, against the week before.

    Known vorgangstyp labels link to their glossary entry on ``glossary_href``
    and carry the one-line explanation as ``data-tip`` for the hover bubble.
    """
    if not sum(current.values()):
        return '<p class="week-note">Keine Vorgangstypen zugeordnet.</p>'
    peak = max(current.values())
    rows = []
    for kind, count in current.most_common(limit):
        before = int((previous or {}).get(kind, 0))
        width = max(4.0, count / peak * 100)
        anchor = vorgangstyp_anchor(kind)
        if anchor:
            label = (
                f'<a class="week-label" href="{esc(glossary_href)}#{anchor}" '
                f'data-tip="{esc(VORGANGSTYP_GLOSSARY[kind]["kurz"])}">{esc(kind)}</a>'
            )
        else:
            label = f'<span class="week-label">{esc(kind)}</span>'
        rows.append(
            f"""
            <li class="week-row">
              {label}
              <span class="week-bar"><span style="width:{width:.2f}%;background:var(--teal)"></span></span>
              <strong>{esc(count)}</strong>
              {render_delta(float(count - before), "", digits=0)}
            </li>"""
        )
    return f'<ul class="week-list">{"".join(rows)}</ul>'

def render_vote_stack(counts: dict[str, Any], total: int | None = None) -> str:
    total = total if total is not None else sum(int(counts.get(key) or 0) for key in VOTE_LABELS)
    if total <= 0:
        return '<div class="vote-stack empty"></div>'
    parts = []
    for key, label in VOTE_LABELS.items():
        count = int(counts.get(key) or 0)
        if count <= 0:
            continue
        width = max(3, count / total * 100)
        parts.append(
            f'<span class="vote-{key}" style="width:{width:.2f}%" '
            f'title="{esc(label)}: {count}"></span>'
        )
    return f'<div class="vote-stack">{"".join(parts)}</div>'


def render_vote_pills(counts: dict[str, Any]) -> str:
    return "".join(
        f'<span class="vote-pill vote-{key}">{esc(label)} <strong>{esc(counts.get(key) or 0)}</strong></span>'
        for key, label in VOTE_LABELS.items()
    )


def document_chamber(doc: dict[str, Any]) -> str:
    """Presentation needs evidence; stable_ids.document_issuer defaults to BT."""
    issuer = str(doc.get("herausgeber") or "").strip().upper()
    if issuer in {"BT", "BR"}:
        return issuer
    try:
        url = urlparse(str(doc.get("url") or ""))
    except ValueError:
        url = urlparse("")
    if url.hostname == "dserver.bundestag.de":
        if url.path.startswith("/brd/"):
            return "BR"
        if url.path.startswith(("/btd/", "/btp/")):
            return "BT"
    if str(doc.get("dokumentnummer") or "").strip().endswith("(B)"):
        return "BR"
    return ""


def render_source_links(item: dict[str, Any]) -> str:
    links = []
    for doc in derive.xml_drucksachen(item):
        url = doc.get("url")
        number = doc.get("dokumentnummer")
        if document_chamber(doc) == "BR":
            number = f"BR-Drs. {number}"
        href = None
        if url:
            # Only Bundestag-host links are left; the allowlist check stays the
            # one every dossier link passes, and a refusal must not abort the build.
            try:
                href = source_url(url, "bundestag-xml")
            except publication.PublicationStateError:
                href = None
        if href:
            links.append(f'<a class="doc-link" href="{esc(href)}">{esc(number)}</a>')
        else:
            links.append(f'<span class="doc-link muted">{esc(number)}</span>')
    if not links:
        return '<span class="muted">Keine Drucksache im XML</span>'
    return "".join(links)


def distributed_phrase(protocol: dict[str, Any]) -> str:
    """" · verteilt am <date>", or nothing when DIP gives no ``verteildatum``
    (no WP 18 sitting has one)."""
    distributed = str(protocol.get("verteildatum") or "").strip()
    return f" · verteilt am {esc(distributed)}" if distributed else ""


def _document_key(doc: dict[str, Any]) -> tuple[str, str] | None:
    """One Drucksache, whichever source names it, keyed as the store keys it
    (``persist.upsert_document``): the issuer from ``herausgeber`` or the dserver
    path, and the canonical number ("21/06561" is "21/6561"). So the TOP list and
    its count name the documents ``agenda_item_documents`` holds."""
    issuer = document_issuer(doc.get("herausgeber"), doc.get("url"))
    number = stable_document_number(doc.get("dokumentnummer"), issuer)
    return (issuer, number) if number else None


def top_documents(item: dict[str, Any]) -> list[tuple[tuple[str, str], str, str | None]]:
    """The Drucksachen the TOP's "Drucksachen" section lists, one per document,
    as (key, label, href or None): the XML references (``derive.xml_drucksachen``),
    then the papers DIP links to the TOP's positions that no XML reference names.
    Persist stores the same two sources per TOP (``persist_agenda_documents``).
    The XML is authoritative, so its link wins for a number both name. WP 18/19
    and many WP 20 protocols print their Drucksachen without a link; such a
    number takes the link DIP gives the same paper under the TOP, else it has none."""
    documents: dict[tuple[str, str], tuple[str, str | None]] = {}
    sources = [(doc, "bundestag-xml") for doc in derive.xml_drucksachen(item)]
    sources += [(doc, "bundestag-dip") for doc in (item.get("api") or {}).get("linked_drucksachen") or []]
    for doc, source in sources:
        key = _document_key(doc)
        if key is None:
            continue
        href = None
        if doc.get("url"):
            # The allowlist check every dossier link passes; a refusal must not abort the build.
            try:
                href = source_url(doc["url"], source)
            except publication.PublicationStateError:
                href = None
        if key in documents:
            if documents[key][1] is None and href:
                documents[key] = (documents[key][0], href)
            continue
        # The label prints the canonical number, as the store and the votes archive do.
        documents[key] = (f"BR-Drs. {key[1]}" if document_chamber(doc) == "BR" else key[1], href)
    return [(key, label, href) for key, (label, href) in documents.items()]


def distinct_document_count(document_lists: Any) -> int:
    """The distinct Drucksachen across ``top_documents`` lists; a document two
    TOPs name counts once."""
    return len({key for documents in document_lists for key, _label, _href in documents})


def sitting_document_count(items: list[dict[str, Any]]) -> int:
    """The distinct Drucksachen the sitting's TOP sections list. The dossier
    header and the overview card show it."""
    return distinct_document_count(top_documents(item) for item in items)


def render_top_documents(item: dict[str, Any], documents: list[tuple[tuple[str, str], str, str | None]] | None = None) -> str:
    if documents is None:
        documents = top_documents(item)
    if not documents:
        return ""
    links = "".join(
        f'<a class="doc-link" href="{esc(href)}">{esc(label)}</a>' if href
        else f'<span class="doc-link muted">{esc(label)}</span>'
        for _key, label, href in documents
    )
    return (
        '<section class="top-documents">'
        "<h3>Drucksachen</h3>"
        f'<div class="top-document-links">{links}</div>'
        "</section>"
    )


def render_linked_docs(item: dict[str, Any]) -> str:
    docs = item.get("api", {}).get("linked_drucksachen") or []
    if not docs:
        return '<span class="muted">Keine API-Verknüpfung</span>'
    rows = []
    for doc in docs:
        number = esc(doc.get("dokumentnummer"))
        kind = esc(doc.get("drucksachetyp") or doc.get("vorgangsposition") or "Drucksache")
        date = esc(doc.get("datum") or "")
        origin = ", ".join(doc.get("urheber") or [])
        url = doc.get("url")
        label = f'<a href="{esc(source_url(url, "bundestag-dip"))}">{number}</a>' if url else number
        rows.append(
            "<li>"
            f"<strong>{label}</strong>"
            f"<span>{kind}</span>"
            f"<span>{date}</span>"
            f"<em>{esc(short(origin, 80))}</em>"
            "</li>"
        )
    return f'<ul class="doc-list">{"".join(rows)}</ul>'


def render_positions(item: dict[str, Any]) -> str:
    positions = item.get("api", {}).get("positions") or []
    if not positions:
        return '<span class="status warn">Keine passende API-Position</span>'
    parts = []
    for position in positions:
        source = position.get("source") or {}
        pdf = safe_href(source.get("pdf_url"))
        title = esc(position.get("titel"))
        kind = esc(position.get("vorgangsposition"))
        vorgang = esc(position.get("vorgang_id"))
        if pdf:
            title_html = f'<a href="{esc(source_url(pdf, "bundestag-dip"))}">{title}</a>'
        else:
            title_html = title
        mit = position.get("mitberaten") or []
        mit_text = f" · {len(mit)} mitberaten" if mit else ""
        parts.append(f"<li><strong>{kind}</strong><span>{title_html}</span><em>Vorgang {vorgang}{mit_text}</em></li>")
    return f'<ul class="position-list">{"".join(parts)}</ul>'


def render_activities(item: dict[str, Any]) -> str:
    activities = item.get("api", {}).get("activities") or item.get("api", {}).get("activities_first") or []
    if not activities:
        return '<span class="status warn">Keine passende API-Aktivität</span>'
    rows = []
    for activity in activities:
        title = esc(short(activity.get("titel"), 130))
        kind = esc(activity.get("aktivitaetsart") or "Aktivität")
        person = esc(activity.get("person_id") or "")
        page = esc(activity.get("seite") or "")
        pdf = safe_href(activity.get("pdf_url"))
        label = f'<a href="{esc(pdf)}">{title}</a>' if pdf else title
        person_text = f"Person {person}" if person else "Keine Personen-ID"
        page_text = f"Seite {page}" if page else "Keine Seite"
        rows.append(
            "<li>"
            f"<strong>{kind}</strong>"
            f"<span>{label}</span>"
            f"<em>{person_text} · {page_text}</em>"
            "</li>"
        )
    return f'<ul class="activity-list">{"".join(rows)}</ul>'


def render_json_details(title: str, payload: Any, class_name: str = "api-json") -> str:
    empty = payload is None or payload == {} or payload == []
    count = ""
    if isinstance(payload, list):
        count = f" ({len(payload)})"
    elif isinstance(payload, dict):
        count = f" ({len(payload)} Felder)"
    if empty:
        return f'<details class="{class_name}"><summary>{esc(title)}{esc(count)}</summary><pre>Keine API-Datensätze.</pre></details>'
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    return f'<details class="{class_name}"><summary>{esc(title)}{esc(count)}</summary><pre>{esc(text)}</pre></details>'


def render_protocol_api_overview(report: dict[str, Any]) -> str:
    records = report.get("api_records") or {}
    people = report.get("sampled_people") or []
    people_rows = []
    for person in people:
        name = " ".join(
            part
            for part in [
                str(person.get("titel") or ""),
                str(person.get("vorname") or ""),
                str(person.get("nachname") or ""),
            ]
            if part
        )
        people_rows.append(
            "<li>"
            f"<strong>{esc(name or person.get('id'))}</strong>"
            f"<span>{esc(person.get('fraktion') or '')}</span>"
            f"<em>{esc(person.get('funktion') or '')}</em>"
            "</li>"
        )
    people_html = '<span class="muted">Keine Personendatensätze geholt.</span>'
    if people_rows:
        people_html = f'<ul class="people-list">{"".join(people_rows)}</ul>'

    return f"""
      <section class="api-overview dev-only">
        <div>
          <h2>API-Datensätze</h2>
          <p>DIP-API-Nutzdaten bleiben im erzeugten JSON erhalten. Kompakte Tabellen halten die Seite lesbar; ausklappbare JSON-Blöcke zeigen die ursprünglichen Felder.</p>
        </div>
        <div class="api-record-grid">
          {render_json_details("Protokoll-Datensatz", records.get("protocol"))}
          {render_json_details("Alle Vorgangspositionen", records.get("vorgangspositionen"))}
          {render_json_details("Alle Aktivitäten", records.get("aktivitaeten"))}
          {render_json_details("Personendatensätze", records.get("persons"))}
          {render_json_details("Kandidaten für namentliche Abstimmungen", records.get("roll_call_vote_candidates"))}
          {render_json_details("Zugeordnete namentliche Abstimmungen", records.get("matched_roll_call_votes"))}
        </div>
        <section class="people-section">
          <h3>Personen aus Aktivitäten</h3>
          {people_html}
        </section>
      </section>
    """


def render_top_dev_details(item: dict[str, Any]) -> str:
    api_positions_count = len(item.get("api", {}).get("positions") or [])
    linked_docs_count = len(item.get("api", {}).get("linked_drucksachen") or [])
    source_url = None
    positions = item.get("api", {}).get("positions") or []
    if positions:
        source_url = safe_href((positions[0].get("source") or {}).get("pdf_url"))

    return f"""
              <section class="dev-only dev-top-details">
                <h3>Technische Einordnung</h3>
                <div class="source-strip">
                  <div><span>XML Drucksachen</span>{render_source_links(item)}</div>
                  <div><span>API-Anreicherung</span>{api_positions_count} Positionen · {item.get('api', {}).get('activities_count', 0)} Aktivitäten · {linked_docs_count} verknüpfte Dokumente</div>
                  <div><span>Protokoll</span>{f'<a href="{esc(source_url)}">PDF-Quelle</a>' if source_url else '<span class="muted">Keine direkte PDF-Verknüpfung</span>'}</div>
                </div>
                <div class="detail-grid">
                  <section>
                    <h3>API-Positionen</h3>
                    {render_positions(item)}
                  </section>
                  <section>
                    <h3>API-Aktivitäten</h3>
                    {render_activities(item)}
                  </section>
                  <section>
                    <h3>Verknüpfte Dokumente</h3>
                    {render_linked_docs(item)}
                  </section>
                </div>
                <section class="raw-top-api">
                  <h3>Rohdaten der zugeordneten API-Datensätze</h3>
                  <div class="api-record-grid">
                    {render_json_details("Zugeordnete Positionen", item.get('api', {}).get('raw', {}).get('positions'))}
                    {render_json_details("Zugeordnete Aktivitäten", item.get('api', {}).get('raw', {}).get('activities'))}
                    {render_json_details("Abstimmungen", item.get('votes'))}
                  </div>
                </section>
              </section>
    """


def mp_page_href(
    speaker: dict[str, Any],
    mp_lookup: dict[str, str] | None,
    prefix: str = "abgeordnete/",
) -> str | None:
    """Internal Abgeordnete profile URL for a speaker, or None when the speaker
    does not resolve to a known MP. Tries the speech occurrence, then the
    persisted person key, then the Personenkennungen: the abgeordnetenwatch id
    when it was looked up by the Redner-ID (a name-found id is a guess and could
    send the reader to a namesake), the Bundestagsverwaltung speaker id and the
    DIP person id."""
    if not mp_lookup:
        return None
    aw_id = derive.trusted_aw_id(speaker.get("abgeordnetenwatch"))
    xml_id = derive.first_redner_id(speaker.get("xml_redner_id"))
    candidates = (
        speaker.get("occurrence_id"),
        speaker.get("person_id"),
        f"aw:{aw_id}" if aw_id else None,
        f"xml:{xml_id}" if xml_id else None,
        f"dip:{speaker.get('dip_person_id')}" if speaker.get("dip_person_id") else None,
    )
    for key in candidates:
        if key and key in mp_lookup:
            return f"{prefix}{mp_lookup[key]}.html"
    return None


def render_speakers(
    item: dict[str, Any],
    stats: dict[str, Any],
    mp_lookup: dict[str, str] | None = None,
    mp_href_prefix: str = "abgeordnete/",
    profiles_enabled: bool = True,
) -> str:
    rows = []
    for sequence, speech in enumerate(stats["speakers"]):
        speaker = speech.get("speaker") or {}
        name = esc(derive.speaker_display_name(speaker))
        party = stats["parties"][sequence]
        color = PARTY_COLORS.get(party, "#6b7280")
        role = speaker.get("role") or speaker.get("role_short") or party
        source = source_page_text(speech.get("source_page"))
        anchor = speech_anchor(item, speech, sequence)
        mp_href = mp_page_href(speaker, mp_lookup, mp_href_prefix)
        profile_cell = (
            f'<a class="mp-profile-link" href="{esc(mp_href)}" title="Profil von {name} auf open-parlament">Profil</a> '
            if mp_href
            else ""
        )
        rows.append(
            '<li class="speaker-row">'
            f'<span class="party-dot" style="background:{color}"></span>'
            f'<strong><a class="speaker-link" href="#{esc(anchor)}">{name}</a></strong>'
            f'<span>{esc(role)}</span>'
            f'<em>{esc(source)}</em>'
            f'<span class="aw-cell">{profile_cell}{render_profile_icon(speaker) if profiles_enabled else ""}</span>'
            "</li>"
        )
    return f'<ul class="speaker-list">{"".join(rows)}</ul>'


def source_chunk_anchor(item: dict[str, Any], stats: dict[str, Any], chunk: dict[str, Any]) -> str | None:
    chunk_rede_id = chunk.get("rede_id")
    for sequence, speech in enumerate(stats["speakers"]):
        if chunk_rede_id and speech.get("rede_id") == chunk_rede_id:
            return speech_anchor(item, speech, sequence)
    return None


def summary_unavailable_message(
    stats: dict[str, Any],
    summary_generation: dict[str, Any] | None,
) -> str:
    gen = summary_generation or {}
    if gen.get("enabled") is False:
        if gen.get("mode") == "reuse" or gen.get("reason") == "refresh not requested":
            return "Automatische Zusammenfassungen wurden in diesem Build nicht neu erzeugt."
        if gen.get("reason"):
            return "Automatische Zusammenfassungen sind für diese Sitzung nicht aktiviert."
        return "Automatische Zusammenfassungen wurden für diese Sitzung deaktiviert."
    citable_speeches = sum(
        1
        for speech in stats.get("speakers") or []
        if (speech.get("text") or " ".join(speech.get("paragraphs") or [])).strip()
    )
    if citable_speeches < 3:
        return (
            "Für diesen Tagesordnungspunkt liegen zu wenige zitierfähige Redebeiträge "
            "für eine belegte Zusammenfassung vor."
        )
    return "Die automatische Zusammenfassung ist derzeit nicht verfügbar."


def render_llm_summary(
    item: dict[str, Any],
    stats: dict[str, Any],
    summary_generation: dict[str, Any] | None = None,
    protocol: dict[str, Any] | None = None,
) -> str:
    summary = item.get("llm_summary") or {}
    text = summary.get("text")
    chunks = summary.get("source_chunks") or []
    if not text or not chunks:
        return ""

    pdf_url = safe_href((protocol or {}).get("pdf_url"))
    first_anchor = source_chunk_anchor(item, stats, chunks[0])
    chunk_rows = []
    for chunk in chunks:
        speaker = chunk.get("speaker") or {}
        name = derive.speaker_display_name(speaker)
        party_or_role = derive.zusammenschluss(speaker.get("fraktion")) or speaker.get("role_short") or speaker.get("role") or "unbekannt"
        source = source_page_text(chunk.get("source_page"))
        anchor = source_chunk_anchor(item, stats, chunk)
        source_ref = f"Seite {source}" if source else "Redebeitrag"
        source_parts = [
            f'<a href="#{esc(anchor)}">{esc(source_ref)}</a>' if anchor else esc(source_ref)
        ]
        if pdf_url:
            source_parts.append(f'<a href="{esc(pdf_url)}">Originalprotokoll (PDF)</a>')
        source_html = " · ".join(source_parts)
        chunk_rows.append(
            "<li>"
            f"<strong>{esc(chunk.get('id'))}</strong>"
            f"<span>{esc(name)} · {esc(party_or_role)} · {source_html}</span>"
            f"<p>{esc(chunk.get('text'))}</p>"
            "</li>"
        )

    raw_id = "|".join(
        (
            str((protocol or {}).get("dokumentnummer") or "protocol"),
            "top",
            str(item.get("top_id") or item.get("index") or "summary"),
        )
    )
    body_id = f"ai-summary-top-{hashlib.sha256(raw_id.encode('utf-8')).hexdigest()[:10]}"
    source_jump = f'<a href="#{esc(first_anchor)}">Zur ersten Belegstelle</a> · ' if first_anchor else ""
    return (
        '<section class="llm-summary" data-ai-generated="true">'
        '<div class="ai-summary-header">'
        '<span class="ai-summary-label">KI-generiert · nicht redaktionell geprüft</span>'
        f'<button class="ai-summary-toggle" type="button" data-ai-summary-toggle '
        f'aria-expanded="true" aria-controls="{esc(body_id)}">Alle KI-Zusammenfassungen einklappen</button>'
        "</div>"
        f'<div class="ai-summary-body" id="{esc(body_id)}" data-ai-summary-body>'
        f"<p>{esc(text)}</p>"
        f'<p class="ai-summary-method">{source_jump}<a href="../sources.html#ki-zusammenfassungen">'
        f'{esc(len(chunks))} Belegstellen · Methode</a></p>'
        f'<ul class="summary-sources">{"".join(chunk_rows)}</ul>'
        "</div></section>"
    )


def session_summary_unavailable_message(summary_generation: dict[str, Any] | None) -> str:
    gen = summary_generation or {}
    if gen.get("enabled") is False:
        if gen.get("mode") == "reuse" or gen.get("reason") == "refresh not requested":
            return (
                "Automatische Zusammenfassungen wurden in diesem Build nicht neu erzeugt. "
                "Vorhandene Zusammenfassungen werden wiederverwendet."
            )
        if gen.get("reason"):
            return (
                "Automatische Zusammenfassungen wurden bei diesem Build nicht erzeugt. "
                "Es fehlt ein LLM-API-Schlüssel für die Zusammenfassungen."
            )
        return "Automatische Zusammenfassungen wurden für diese Sitzung deaktiviert."
    if gen.get("enabled") is True:
        return "Für diese Sitzung wurden noch keine zitierfähigen automatischen Zusammenfassungen erzeugt."
    return "Die automatische Sitzungszusammenfassung ist derzeit nicht verfügbar."


def render_session_llm_summary(
    items: list[dict[str, Any]],
    stats_by_index: dict[int, dict[str, Any]],
    summary_generation: dict[str, Any] | None,
    protocol: dict[str, Any],
) -> str:
    summarized_items = [
        item
        for item in items
        if (item.get("llm_summary") or {}).get("text")
        and (item.get("llm_summary") or {}).get("source_chunks")
    ]
    if not summarized_items:
        return ""

    summarized_items = sorted(
        summarized_items,
        key=lambda item: stats_by_index[item["index"]]["speech_count"],
        reverse=True,
    )
    visible_items = summarized_items[:5]
    total_summaries = len(summarized_items)
    pdf_url = safe_href(protocol.get("pdf_url"))
    rows = []
    for item in visible_items:
        stats = stats_by_index[item["index"]]
        summary = item.get("llm_summary") or {}
        label, title = listed_label_and_title(item)
        jump = f'<a class="top-jump" href="#top-{esc(source_index(item.get("index")))}">{esc(label or title)}</a>'
        head = f"{jump}<h3>{esc(short(title, 120))}</h3>" if label else f"<h3>{jump}</h3>"
        rows.append(
            '<article class="session-summary-item">'
            f'<div class="session-summary-item-head">{head}</div>'
            f"<p>{esc(summary.get('text'))}</p>"
            f'<div class="session-summary-sources">{render_receipts(item, stats, summary, pdf_url=pdf_url)}</div>'
            "</article>"
        )

    more_note = ""
    if total_summaries > len(visible_items):
        more_note = (
            f"<p class=\"session-summary-note\">Weitere {esc(total_summaries - len(visible_items))} "
            "automatische Zusammenfassungen stehen direkt bei den Tagesordnungspunkten.</p>"
        )

    generated_label = f"{total_summaries} TOP-Zusammenfassung" + ("" if total_summaries == 1 else "en")
    raw_id = f"{protocol.get('dokumentnummer') or 'protocol'}|session"
    body_id = f"ai-summary-session-{hashlib.sha256(raw_id.encode('utf-8')).hexdigest()[:10]}"
    return (
        '<section class="session-llm-summary" data-ai-generated="true">'
        '<div class="ai-summary-header">'
        '<div><span class="ai-summary-label">KI-generiert · nicht redaktionell geprüft</span>'
        '<h2>Automatische Sitzungszusammenfassung</h2></div>'
        f'<button class="ai-summary-toggle" type="button" data-ai-summary-toggle '
        f'aria-expanded="true" aria-controls="{esc(body_id)}">Alle KI-Zusammenfassungen einklappen</button>'
        "</div>"
        f'<div class="ai-summary-body" id="{esc(body_id)}" data-ai-summary-body>'
        "<p>Die wichtigsten automatisch zusammengefassten Tagesordnungspunkte dieser Sitzung. "
        "Die technische Prüfung der Links beweist weder sachliche Richtigkeit noch Ausgewogenheit.</p>"
        f'<p class="ai-summary-method"><a href="../sources.html#ki-zusammenfassungen">{esc(generated_label)} · Methode</a></p>'
        f'<div class="session-summary-list">{"".join(rows)}</div>'
        f"{more_note}"
        "</div></section>"
    )


def render_receipts(
    item: dict[str, Any],
    stats: dict[str, Any],
    summary: dict[str, Any],
    *,
    dossier_href: str = "",
    pdf_url: Any = None,
    limit: int = RADAR_RECEIPTS,
) -> str:
    """The receipt links under a KI-Zusammenfassung: cited chunks, then the PDF.

    Shared by the dossier page (dossier_href="") and the puls.html week radar,
    where the anchors must point at the dossier page. A chunk whose speech is not
    in the item's speaker list degrades to plain text; the PDF link is emitted only
    for an http(s) url.
    """
    links = []
    for chunk in (summary.get("source_chunks") or [])[:limit]:
        anchor = source_chunk_anchor(item, stats, chunk)
        source = source_page_text(chunk.get("source_page"))
        label = f"{chunk.get('id')} · S. {source}" if source else str(chunk.get("id") or "Quelle")
        if anchor:
            links.append(f'<a href="{esc(dossier_href)}#{esc(anchor)}">{esc(label)}</a>')
        else:
            links.append(f"<span>{esc(label)}</span>")
    pdf = safe_href(pdf_url)
    if pdf:
        links.append(f'<a href="{esc(pdf)}">Originalprotokoll</a>')
    return "".join(links)


def render_speech_details(item: dict[str, Any], stats: dict[str, Any], profiles_enabled: bool = True) -> str:
    cards = []
    for sequence, speech in enumerate(stats["speakers"]):
        speaker = speech.get("speaker") or {}
        name = esc(derive.speaker_display_name(speaker))
        party = stats["parties"][sequence]
        color = PARTY_COLORS.get(party, "#6b7280")
        role = speaker.get("role") or speaker.get("role_short") or party
        source = source_page_text(speech.get("source_page"))
        paragraph_html = "".join(f"<p>{esc(paragraph)}</p>" for paragraph in speech.get("paragraphs") or [])
        if not paragraph_html:
            paragraph_html = '<p class="muted">Dieser Bericht enthält keinen Redetext. Erzeuge das JSON mit dem aktuellen Validator neu, um die Rede direkt anzuzeigen.</p>'
        meta = " · ".join(part for part in [esc(role), f"Seite {esc(source)}" if source else ""] if part)
        profile_html = render_profile_link(speaker) if profiles_enabled else ""
        cards.append(
            f"""
            <details class="speech-card" id="{esc(speech_anchor(item, speech, sequence))}">
              <summary>
                <span class="party-dot" style="background:{color}"></span>
                <strong>{name}</strong>
                <em>{meta}</em>
              </summary>
              <div class="speech-text">
                {profile_html}
                {paragraph_html}
              </div>
            </details>
            """
        )
    if not cards:
        if item.get("xml_withheld"):
            noun = withheld_noun(item["xml_withheld"], len(item["xml_withheld"]))
            return f'<span class="muted">Keine gezählten Reden; zurückgehaltene {noun} siehe oben</span>'
        if item.get("xml_contributions") or item.get("xml_withheld_contributions"):
            return '<span class="muted">Keine Reden; weitere Beiträge siehe oben</span>'
        if reviewed_procedural(item):
            return f'<span class="muted">{esc(NO_REDEN_PROCEDURAL)}</span>'
        return '<span class="muted">Keine Reden im XML</span>'
    return f'<div class="speech-cards">{"".join(cards)}</div>'


def render_html(
    report: dict[str, Any],
    features: Selection | None = None,
    mp_lookup: dict[str, str] | None = None,
    *,
    include_dev_view: bool = False,
    database_page_href: str | None = None,
    vorgang_cache: dict[str, Any] | None = None,
) -> str:
    derive.require_vote_shape(report)
    features = publication_selection()
    from features.loader import load as load_components

    components = {
        component.feature.id: component
        for component in load_components(features, include_dev_view=include_dev_view)
    }
    protocol = report.get("protocol") or {}
    refuse_repeated_card_keys(report, protocol)
    summary = report.get("validation_summary") or {}
    summary_generation = report.get("summary_generation") or {}
    # The page shows the reviewed speaker; the caller's report is the cached source
    # evidence and is written back to disk, so the correction goes on copies.
    items = []
    for item in report.get("agenda_items") or []:
        speeches = []
        for position, speech in enumerate(item.get("xml_speakers") or [], start=1):
            # The carried source position (rule 8); a hand-built report may lack it.
            rede_id = speech_rede_id(protocol.get("id"), source_index(item.get("index")), speech.get("sequence") or position, speech.get("rede_id"))
            speaker = registry.corrected_speaker(speech.get("speaker") or {}, protocol.get("id"), rede_id)
            speaker["occurrence_id"] = speech_occurrence_id(protocol.get("id"), rede_id)
            speeches.append({**speech, "speaker": speaker})
        items.append({**item, "xml_speakers": speeches} if "xml_speakers" in item else item)
    if "agenda_items" in report:
        report = {**report, "agenda_items": items}
    # Tags are derived here, never read from or written into the report.
    cache = vorgang_cache or politikfelder.empty_cache()
    item_politikfelder, _ = politikfelder.report_politikfelder(report, cache)
    # The Vorgänge each vote is about, once per page, as persist stores them.
    votes_component_ctx = {
        "mp_lookup": mp_lookup,
        "mp_prefix": "../abgeordnete/",
        "site_prefix": "../",
        "vorgang_cache": cache,
        "vote_contexts": politikfelder.report_vote_vorgaenge(report, cache),
    }
    votes_component_ctx["vote_passages"] = antrag_text.report_vote_passages(
        report, cache, votes_component_ctx["vote_contexts"]
    )
    # The reviewed drops and flags of the sitting's vote links, which each vote's panel names.
    # A plain --offline build also renders a report that waits for its re-parse, placed the same way (place_cached_votes).
    link_reviews: dict[str, list[Any]] = {}
    for review in vote_links.reviewed_links(report, skip_unfit=vote_links.predates_inputs(report))[1]:
        link_reviews.setdefault(review.entry.vote_id, []).append(review)
    votes_component_ctx["link_reviews"] = link_reviews
    item_keys = agenda_keys(items)
    stats_by_index = {item["index"]: item_stats(item, protocol) for item in items}
    # Each TOP's Drucksachen once: its section lists them, the header counts them.
    documents_by_index = {item["index"]: top_documents(item) for item in items}
    total_speeches = sum(stats["speech_count"] for stats in stats_by_index.values())
    total_chars = sum(stats["total_chars"] for stats in stats_by_index.values())
    report_votes = list(derive.iter_report_votes(report))
    total_votes = len({vote_key(vote) for _, vote in report_votes})
    sitting_votes = [vote for item, vote in report_votes if item is None]

    attention_rows = []
    for item in sorted(items, key=lambda x: stats_by_index[x["index"]]["speech_count"], reverse=True):
        stats = stats_by_index[item["index"]]
        speech_share = percent(stats["speech_count"], total_speeches)
        text_share = percent(stats["total_chars"], total_chars)
        normalized_heading = " ".join(str(item.get("heading") or "").split())
        label, title = listed_label_and_title(item)
        if normalized_heading:  # the row's tooltip has the whole heading, but no label
            title = short(strip_heading_boilerplate(normalized_heading), 78)
        heading_title = f' title="{esc(normalized_heading)}"' if normalized_heading else ""
        attention_rows.append(
            '<a class="attention-row" href="#top-{index}"{heading_title}>'
            '{top}'
            '<span class="row-title">{title}</span>'
            '<span class="mini-bars" title="Türkis: Anteil an allen Reden dieser Sitzung. Ocker: Anteil am extrahierten Redetext."><i style="width:{speech_share:.2f}%"></i><b style="width:{text_share:.2f}%"></b></span>'
            '<span class="row-metric">{speeches} Reden · {speech_share_label} der Sitzung</span>'
            "</a>".format(
                index=esc(source_index(item["index"])),
                heading_title=heading_title,
                top=f'<span class="row-top">{esc(label)}</span>' if label else "",
                title=esc(title),
                speech_share=speech_share,
                text_share=text_share,
                speech_share_label=format_percent(speech_share),
                speeches=stats["speech_count"],
            )
        )

    # The aside is a chart and a map at once. Server-side we decide whether it
    # starts collapsed (narrow layouts only, via CSS) so the first paint is
    # already the short form; nothing snaps once the 2-3 MB body has parsed.
    has_ranking = bool(items) and total_speeches > 0
    if not items:
        ranking_body = '<p class="ranking-empty">Keine Tagesordnungspunkte im XML-Protokoll gefunden.</p>'
    elif not has_ranking and any(reviewed_procedural(item) for item in items):
        ranking_body = ('<p class="ranking-empty">Keine Reden in dieser Sitzung: Was das Protokoll als Rede druckt, '
                        'sind Verfahrensschritte (Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung) – kein Ranking möglich.</p>')
    elif not has_ranking:
        ranking_body = '<p class="ranking-empty">Keine Reden im XML extrahiert – kein Ranking möglich.</p>'
    else:
        ranking_body = f'<div class="attention-list" id="attention-list">{"".join(attention_rows)}</div>'
    ranking_collapsed = has_ranking and len(items) > ATTENTION_PREVIEW_ROWS
    aside_attrs = ' data-collapsed="true"' if ranking_collapsed else ""
    if ranking_collapsed:
        label_more = f"Alle {esc(len(items))} Tagesordnungspunkte anzeigen"
        attention_toggle = (
            '<button class="attention-toggle" type="button" aria-expanded="false" aria-controls="attention-list" '
            f'data-label-more="{label_more}" data-label-less="Weniger anzeigen">{label_more}</button>'
        )
    else:
        attention_toggle = ""
    ranking_legend = (
        '<div class="legend"><span><i></i>Reden</span><span><i></i>Redetext</span></div>' if has_ranking else ""
    )
    ranking_note = (
        '<div class="ranking-note">Nach Anzahl der Reden sortiert · Balken: Anteil an der gesamten Sitzung</div>'
        if has_ranking
        else ""
    )

    back_to_rank = (
        '<a class="back-to-rank" href="#aufmerksamkeitsrang">↑ Meiste Reden</a>' if has_ranking else ""
    )

    top_sections = []
    for item_position, item in enumerate(items):
        stats = stats_by_index[item["index"]]
        party_total = sum(stats["party_counts"].values())
        speech_share = percent(stats["speech_count"], total_speeches)
        text_share = percent(stats["total_chars"], total_chars)
        top_documents_html = render_top_documents(item, documents_by_index[item["index"]])
        party_labels = [
            f"{party} {count}"
            for party, count in stats["party_counts"].most_common()
        ]
        vote_sections = (
            "".join(components["votes"].dossier_sections(report, {**votes_component_ctx, "item": item}))
            if "votes" in components
            else ""
        )

        summary_sections = (
            "".join(
                components["summaries"].dossier_sections(
                    report,
                    {
                        "scope": "item",
                        "item": item,
                        "stats": stats,
                        "summary_generation": summary_generation,
                        "protocol": protocol,
                    },
                )
            )
            if "summaries" in components
            else ""
        )
        dev_sections = (
            "".join(
                components["dev-view"].dossier_sections(
                    report,
                    {"scope": "item", "item": item},
                )
            )
            if "dev-view" in components
            else ""
        )
        if total_speeches:
            top_bars = f"""
              <div class="top-bars">
                <div>
                  <label>Redeanteil <strong>{format_percent(speech_share)}</strong></label>
                  <div class="bar" title="{stats['speech_count']} von {total_speeches} Reden in dieser Sitzung"><span style="width:{speech_share:.2f}%"></span></div>
                  <p>{stats['speech_count']} von {total_speeches} extrahierten Reden gehören zu diesem Tagesordnungspunkt.</p>
                </div>
                <div>
                  <label>Textumfang <strong>{format_percent(text_share)}</strong></label>
                  <div class="bar alt" title="{stats['total_chars']} von {total_chars} extrahierten Redezeichen in dieser Sitzung"><span style="width:{text_share:.2f}%"></span></div>
                  <p>{format_int(stats['total_chars'])} Zeichen Redetext, {format_percent(text_share)} des aus XML extrahierten Sitzungsprotokolls.</p>
                </div>
              </div>"""
        else:
            # A sitting with no Rede at all (18/4, 20/5: only the election, the
            # acceptance and the oaths) has no share to show, not 0 %.
            top_bars = '<p class="top-contributions">Keine Reden in dieser Sitzung, daher kein Rede- und kein Textanteil.</p>'
        # An item with no heading (such as "Zur Geschäftsordnung") is titled by its label,
        # which then leaves the eyebrow; the index is the file's position, not the
        # Bundestag's number, so it is never shown. A heading laid out in parts below
        # is titled by the label too.
        top_label = str(item.get("top_id") or "").strip()
        heading_parts = top_parts(item)
        if str(item.get("heading") or "").strip() and not heading_parts:
            top_title = item["heading"]
            top_eyebrow = " · ".join(part for part in (top_label, page_range_text(item)) if part)
        else:
            top_title = top_label or "Tagesordnungspunkt ohne Bezeichnung"
            top_eyebrow = page_range_text(item)
        top_sections.append(
            f"""
            <article class="top-card" id="top-{esc(source_index(item['index']))}">
              <div class="top-head">
                <div>
                  <span class="eyebrow">{esc(top_eyebrow)}</span>
                  {back_to_rank}
                  <h2>{esc(top_title)}</h2>
                  {render_top_parts(heading_parts) if heading_parts else ""}
                  {render_politikfeld_tags(item_politikfelder[item_position][0])}
                </div>
                <div class="score">
                  <strong>{stats['speech_count']}</strong>
                  <span>Reden</span>
                </div>
              </div>
              {top_documents_html}
              {render_top_contributions(item)}
              {render_top_withheld(item, protocol)}
              {render_withheld_contributions(item, protocol)}
              {render_contribution_details(item, protocol, item_keys[item_position], mp_lookup)}
              {top_bars}
              <div class="party-block">
                {render_party_stack(stats['party_counts'], party_total)}
                <div class="party-labels">{render_badges(party_labels)}</div>
              </div>
              {summary_sections}
              {vote_sections}
              <section class="speaker-section">
                <h3>Rednerinnen und Redner</h3>
                {render_speakers(item, stats, mp_lookup, '../abgeordnete/', True)}
              </section>
              {dev_sections}
              <section class="speech-section">
                <h3>Reden</h3>
                {render_speech_details(item, stats, True)}
              </section>
            </article>
            """
        )

    sitting_vote_section = ""
    if sitting_votes and "votes" in components:
        vote_sections = "".join(
            components["votes"].dossier_sections(report, {**votes_component_ctx, "item": {"votes": sitting_votes}})
        )
        sitting_vote_section = (
            '<section class="top-card sitting-votes" id="sitting-votes">'
            '<header class="top-head"><div><span class="eyebrow">Sitzung</span>'
            '<h2>TOP nicht zugeordnet</h2></div></header>'
            f"{vote_sections}</section>"
        )

    warnings = report.get("warnings") or []
    warning_html = ""
    if warnings:
        warning_html = '<div class="notice">' + " ".join(esc(w) for w in warnings) + "</div>"
    profile_state = str(
        (((report.get("acquisition") or {}).get("profiles") or {}).get("acquisition_state"))
        or "complete"
    )
    profile_copy = {
        "not_requested": "Hinweis: Profilverknüpfungen wurden nicht abgerufen.",
        "partial": "Teilweise verfügbar: Einige Profilverknüpfungen fehlen.",
        "failed": "Nicht verfügbar: Profilverknüpfungen konnten nicht abgerufen werden.",
    }.get(profile_state)
    profile_notice = f'<div class="notice profile-state">{esc(profile_copy)}</div>' if profile_copy else ""
    footer_links = [
        '<a href="../overview.html">Sitzungen</a>',
        '<a href="../bills/index.html">Gesetzesvorhaben</a>',
        '<a href="../abgeordnete/index.html">Abgeordnete</a>',
        # Only when the build has Daten, like every other page's Daten link;
        # the caller predicts that (see dossier_database_page_href).
        f'<a href="{esc(database_page_href)}">Daten</a>' if database_page_href else "",
        '<a href="../sources.html">Quellen</a>',
    ]
    footer_nav = " · ".join(link for link in footer_links if link)
    footer_nav_html = f" {footer_nav}" if footer_nav else ""
    sitting_contributions_html = (
        '<section class="top-card"><h2>Beiträge ohne gesicherte TOP-Zuordnung</h2>'
        + render_top_contributions(report) + render_withheld_contributions(report, protocol)
        + render_contribution_details(report, protocol, None, mp_lookup) + '</section>'
        if report.get("xml_contributions") or report.get("xml_withheld_contributions") else ""
    )
    protocol_dev_sections = (
        "".join(components["dev-view"].dossier_sections(report, {"scope": "protocol"}))
        if "dev-view" in components
        else ""
    )
    session_summary_sections = (
        "".join(
            components["summaries"].dossier_sections(
                report,
                {
                    "scope": "session",
                    "items": items,
                    "stats_by_index": stats_by_index,
                    "summary_generation": summary_generation,
                    "protocol": protocol,
                },
            )
        )
        if "summaries" in components
        else ""
    )

    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(protocol_title(report))}</title>
  {page_head(features)}
  <style>
    :root {{
      --ink:#171a1f;
      --muted:#606a78;
      --line:#d9dee6;
      --paper:#f7f8fa;
      --panel:#ffffff;
      --teal:#0f766e;
      --blue:#2458a6;
      --amber:#b06b00;
      --red:#b91c1c;
    }}
    * {{ box-sizing:border-box; }}
    body {{
      margin:0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color:var(--ink);
      background:var(--paper);
      letter-spacing:0;
    }}
    a {{ color:#174ea6; text-decoration:none; }}
    a:hover {{ text-decoration:underline; }}
    .shell {{ max-width:1440px; margin:0 auto; padding:24px; }}
    {global_header_styles()}
    .page-header {{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:24px;
      align-items:end;
      padding:10px 0 22px;
      border-bottom:1px solid var(--line);
    }}
    h1 {{ margin:0; font-size:34px; line-height:1.1; font-weight:760; }}
    /* Compound words such as "Anpassungsverfahrensabweichungsgesetz" are wider than a phone. */
    h1, .top-card h2, .metric, .row-title, .vote-head p, .speech-text {{
      overflow-wrap:break-word;
      -webkit-hyphens:auto;
      hyphens:auto;
      hyphenate-limit-chars:12 5 5;
    }}
    .subtitle {{ margin:8px 0 0; color:var(--muted); font-size:15px; }}
    .meta-grid {{
      display:grid;
      grid-template-columns:repeat(4, minmax(112px, 1fr));
      gap:10px;
    }}
    .metric {{
      background:var(--panel);
      border:1px solid var(--line);
      border-radius:8px;
      padding:10px 12px;
      min-height:62px;
    }}
    .metric span {{ display:block; color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
    .metric strong {{ display:block; margin-top:4px; font-size:22px; }}
    .session-llm-summary {{
      display:grid;
      gap:14px;
      margin-top:18px;
      padding:18px;
      border:1px solid var(--line);
      border-radius:8px;
      background:var(--panel);
    }}
    .ai-summary-header {{
      display:flex;
      align-items:flex-start;
      justify-content:space-between;
      gap:16px;
      margin-bottom:14px;
    }}
    .ai-summary-label {{
      display:inline-flex;
      width:max-content;
      margin-bottom:6px;
      color:var(--muted);
      font-size:14px;
      font-weight:750;
    }}
    .ai-summary-toggle {{
      min-height:44px;
      padding:8px 12px;
      border:1px solid var(--line);
      border-radius:6px;
      background:var(--panel);
      color:var(--blue);
      font:inherit;
      font-size:14px;
      font-weight:700;
      text-align:left;
      cursor:pointer;
    }}
    .ai-summary-toggle:focus-visible {{ outline:2px solid var(--blue); outline-offset:3px; }}
    .ai-summary-method {{ font-size:14px; color:var(--muted); }}
    .session-llm-header {{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:16px;
      align-items:start;
    }}
    .session-llm-header h2 {{
      margin:5px 0 0;
      font-size:22px;
      line-height:1.25;
    }}
    .session-llm-header p {{
      max-width:860px;
      margin:8px 0 0;
      color:var(--muted);
      font-size:14px;
      line-height:1.45;
    }}
    .summary-count {{
      display:inline-flex;
      align-items:center;
      min-height:30px;
      padding:4px 10px;
      border:1px solid #d5dde8;
      border-radius:999px;
      background:#f9fafb;
      color:#3f4a59;
      font-size:13px;
      font-weight:700;
      white-space:nowrap;
    }}
    .session-summary-list {{
      display:grid;
      gap:12px;
    }}
    .session-summary-item {{
      display:grid;
      gap:8px;
      padding-top:12px;
      border-top:1px solid #edf0f4;
    }}
    .session-summary-item-head {{
      display:grid;
      grid-template-columns:auto minmax(0,1fr);
      gap:10px;
      align-items:start;
    }}
    .top-jump {{
      display:inline-flex;
      align-items:center;
      min-height:25px;
      padding:2px 8px;
      border:1px solid #d5dde8;
      border-radius:999px;
      color:#174ea6;
      font-size:12px;
      font-weight:750;
      white-space:nowrap;
    }}
    .session-summary-item h3 {{
      margin:3px 0 0;
      color:var(--ink);
      font-size:15px;
      line-height:1.3;
      text-transform:none;
      letter-spacing:0;
    }}
    .session-summary-item p {{
      margin:0;
      color:#252b33;
      font-size:15px;
      line-height:1.5;
    }}
    .session-summary-sources {{
      display:flex;
      flex-wrap:wrap;
      gap:7px;
      font-size:12px;
    }}
    .session-summary-sources a,
    .session-summary-sources span {{
      display:inline-flex;
      align-items:center;
      min-height:24px;
      padding:2px 7px;
      border:1px solid #e1e6ee;
      border-radius:999px;
      background:#fbfcfd;
      color:#4b5563;
    }}
    .session-summary-note {{
      margin:0;
      color:var(--muted);
      font-size:13px;
      line-height:1.4;
    }}
    .session-llm-summary.unavailable {{
      background:#f9fafb;
    }}
    .layout {{
      display:grid;
      grid-template-columns:340px minmax(0,1fr);
      gap:18px;
      margin-top:18px;
      align-items:start;
      --aside-gap:14px;
    }}
    /*
      Meiste Reden aside — CSS layer order:
        base                              sticky, capped to the viewport, only .attention-list scrolls
        @media (max-width:1120px), (max-height:480px), print
                                          aside static (above <main> when narrow); cap removed, fade off
        @media screen and (1120)          [data-js] collapse to ATTENTION_PREVIEW_ROWS + toggle (never in print)
        @media screen and (720)           [data-js] collapse to ATTENTION_PREVIEW_ROWS_PHONE
        @media print                      controls hidden (belt and braces: they are screen-only already)
      aside: display:flex, flex-direction:column, max-height, plus
      .attention-list: overflow-y:auto, min-height:0 are one fix: drop any of
      them and the sticky aside clips its tail again. (No braces in this
      comment: the stylesheet is a Python f-string.) --aside-gap is the sticky
      offset; the viewport cap is 100vh minus that gap on both ends. The three
      1120px blocks (and the two 720px blocks) must stay in lockstep; only the
      uncap query is a constant (ATTENTION_STATIC_LAYOUT_QUERY, shared with the
      current-TOP observer), the other two are still literals.
    */
    aside {{
      position:sticky;
      top:var(--aside-gap);
      display:flex;
      flex-direction:column;
      max-height:calc(100vh - 2 * var(--aside-gap));
      max-height:calc(100dvh - 2 * var(--aside-gap));
      scroll-margin-top:var(--aside-gap);
      background:var(--panel);
      border:1px solid var(--line);
      border-radius:8px;
      overflow:hidden;
    }}
    .ranking-head {{
      display:flex;
      justify-content:space-between;
      align-items:center;
      gap:10px;
      padding:12px 16px;
      border-bottom:1px solid var(--line);
    }}
    .ranking-head h2 {{ margin:0; font-size:15px; }}
    .ranking-head .legend {{ font-size:12px; color:var(--muted); }}
    .attention-list {{
      overflow-y:auto;
      min-height:0;
    }}
    /* "More below" cue: sticks to the bottom of the scrollport while rows are
       below it and scrolls away by itself over the last 14px, so it needs no
       script. Over the panel background at rest it is invisible. */
    .attention-list::after {{
      content:"";
      display:block;
      position:sticky;
      bottom:0;
      height:14px;
      background:linear-gradient(transparent, var(--panel));
      pointer-events:none;
    }}
    .attention-row {{
      display:grid;
      grid-template-columns:minmax(0,1fr);
      gap:5px;
      padding:12px 16px;
      border-bottom:1px solid #edf0f4;
      color:var(--ink);
    }}
    /* The state (aria-current, set by the IntersectionObserver in
       attention_runtime_script) and its styling are the same thing - no
       separate "active" class to keep in sync. Screen only: printing does
       not stop the observer, and "you are here" means nothing on paper. */
    @media screen {{
      .attention-row[aria-current="true"] {{
        background:var(--blue-soft, #eef5ff);
        box-shadow:inset 3px 0 0 var(--blue);
      }}
      .attention-row[aria-current="true"] .row-title {{ color:var(--blue); }}
    }}
    .ranking-note {{
      padding:8px 16px;
      border-bottom:1px solid #edf0f4;
      color:var(--muted);
      font-size:12px;
      line-height:1.35;
    }}
    .ranking-empty {{
      margin:0;
      padding:14px 16px;
      color:var(--muted);
      font-size:13px;
      line-height:1.4;
    }}
    .attention-toggle {{
      display:none;
      appearance:none;
      width:100%;
      min-height:44px;
      padding:10px 16px;
      border:0;
      border-top:1px solid var(--line);
      background:var(--panel);
      color:var(--blue);
      font:inherit;
      font-size:14px;
      font-weight:650;
      text-align:center;
      cursor:pointer;
    }}
    .attention-toggle:hover {{ background:var(--blue-soft, #eef5ff); }}
    .attention-toggle:focus-visible {{ outline:2px solid var(--blue); outline-offset:-2px; }}
    aside[data-collapsed="true"] .attention-toggle {{ border-top:0; }}
    .back-to-rank {{ display:none; }}
    .legend {{
      display:flex;
      flex-wrap:wrap;
      gap:8px 12px;
      align-items:center;
    }}
    .legend span {{
      display:inline-flex;
      gap:5px;
      align-items:center;
    }}
    .legend i {{
      width:18px;
      height:3px;
      border-radius:999px;
      background:var(--teal);
    }}
    .legend span:last-child i {{ background:var(--amber); }}
    .attention-row:last-child {{ border-bottom:0; }}
    .row-top, .eyebrow {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
    .row-title {{ font-weight:650; line-height:1.25; }}
    .row-metric {{ color:var(--muted); font-size:12px; }}
    .mini-bars {{ display:grid; gap:3px; height:9px; }}
    .mini-bars i, .mini-bars b {{ display:block; height:3px; border-radius:999px; }}
    .mini-bars i {{ background:var(--teal); }}
    .mini-bars b {{ background:var(--amber); }}
    main {{ display:grid; grid-template-columns:minmax(0,1fr); gap:16px; }}
    .notice {{
      padding:12px 14px;
      border:1px solid #e3c46a;
      background:#fff7d6;
      border-radius:8px;
      color:#614a00;
      font-size:14px;
    }}
    .top-card {{
      background:var(--panel);
      border:1px solid var(--line);
      border-radius:8px;
      padding:18px;
      scroll-margin-top:var(--aside-gap); /* pairs with the aside's sticky offset */
    }}
    /* A cut Protokoll file (E16): a gap in DESIGN.md's sense, a dashed box on the
       ground with a short title and the reason in words, not a warning. */
    .cut-gap {{
      margin:0 0 16px;
      padding:14px 16px;
      border:1px dashed var(--muted);
      border-radius:8px;
      font-size:14px;
      line-height:1.5;
    }}
    .cut-gap h2 {{ margin:0 0 6px; font-size:17px; }}
    .cut-gap p {{ margin:0 0 8px; max-width:72ch; }}
    .cut-gap a {{ color:inherit; text-decoration:underline; text-underline-offset:2px; }}
    .cut-gap summary {{ cursor:pointer; color:var(--muted); min-height:44px; display:flex; align-items:center; }}
    .cut-gap ol {{ margin:4px 0 0; padding-left:1.4em; color:var(--muted); columns:2 18rem; column-gap:24px; }}
    .cut-gap li {{ break-inside:avoid; overflow-wrap:anywhere; }}
    .top-head {{
      display:grid;
      grid-template-columns:minmax(0,1fr) 96px;
      gap:18px;
      align-items:start;
    }}
    h2 {{ margin:5px 0 0; font-size:21px; line-height:1.25; }}
    /* A heading in the paragraphs the Protokoll prints (DESIGN.md "Tagesordnungspunkt wording").
       All markers of one level share a column, so the texts of a) and b) start on one line. */
    .top-parts {{
      display:grid;
      grid-template-columns:auto minmax(0,1fr);
      gap:16px 8px;
      max-width:68ch;
      font-size:1.0625rem;
      line-height:1.6;
      overflow-wrap:anywhere;
      -webkit-hyphens:auto;
      hyphens:auto;
      hyphenate-limit-chars:12 5 5;
    }}
    h2 + .top-parts {{ margin-block:8px; }}
    .top-part {{ display:grid; grid-template-columns:minmax(0,1fr); gap:4px; grid-column:1 / -1; }}
    .top-marker + .top-part {{ grid-column:2; }}
    .top-part p {{ margin:0; }}
    .top-subject {{ font-weight:600; }}
    h3 {{ margin:0 0 10px; font-size:13px; text-transform:uppercase; color:var(--muted); letter-spacing:.04em; }}
    .score {{
      text-align:right;
      border-left:1px solid var(--line);
      padding-left:16px;
    }}
    .score strong {{ display:block; font-size:34px; line-height:1; }}
    .score span {{ color:var(--muted); font-size:12px; }}
    .top-bars {{
      display:grid;
      grid-template-columns:1fr 1fr;
      gap:16px;
      margin-top:16px;
    }}
    label {{
      display:flex;
      justify-content:space-between;
      gap:10px;
      color:var(--muted);
      font-size:12px;
      margin-bottom:6px;
    }}
    label strong {{ color:var(--ink); font-size:12px; }}
    .bar {{ height:11px; background:#edf0f4; border-radius:999px; overflow:hidden; }}
    .bar span {{ display:block; height:100%; background:var(--teal); border-radius:999px; }}
    .bar.alt span {{ background:var(--amber); }}
    .top-bars p {{
      margin:6px 0 0;
      color:var(--muted);
      font-size:12px;
      line-height:1.35;
    }}
    .party-block {{ margin-top:14px; }}
    .stack {{ display:flex; overflow:hidden; height:14px; background:#edf0f4; border-radius:999px; }}
    .stack span {{ min-width:3px; }}
    .party-labels {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }}
    .llm-summary {{
      display:grid;
      gap:10px;
      margin-top:16px;
      padding:14px;
      border:1px solid #d5dde8;
      border-radius:8px;
      background:#f9fafb;
    }}
    .llm-summary .ai-summary-header {{ margin-bottom:10px; }}
    .llm-summary h3 {{
      margin:0;
      color:#3f4a59;
    }}
    .llm-summary h3 a {{
      color:#3f4a59;
      text-decoration:underline;
      text-decoration-style:dotted;
      text-underline-offset:3px;
    }}
    .llm-summary > p {{
      margin:0;
      color:#252b33;
      font-size:15px;
      line-height:1.5;
    }}
    .llm-summary.unavailable > p {{
      color:var(--muted);
    }}
    .summary-sources {{
      display:grid;
      gap:8px;
    }}
    .summary-sources li {{
      display:grid;
      grid-template-columns:34px minmax(0,1fr);
      gap:6px 10px;
      padding-top:8px;
      border-top:1px solid #e5e9ef;
      font-size:12px;
    }}
    .summary-sources strong {{
      grid-row:span 2;
      color:#3f4a59;
      font-weight:760;
    }}
    .summary-sources span {{
      color:var(--muted);
      overflow-wrap:anywhere;
    }}
    .summary-sources p {{
      margin:0;
      color:#343b46;
      line-height:1.45;
    }}
    .vote-panel {{
      margin-top:16px;
      padding:14px;
      border:1px solid #d7e3df;
      border-radius:8px;
      background:#f7fbfa;
    }}
    .vote-head {{
      display:grid;
      grid-template-columns:minmax(0,1fr) minmax(260px,.42fr);
      gap:16px;
      align-items:start;
    }}
    .vote-head h3 {{ margin-bottom:5px; color:#0f5f59; }}
    .vote-head p {{ margin:0; font-size:13px; }}
{VOTE_RESULT_BADGE_CSS}
{POLITIKFELD_CHIP_CSS}
    .vote-total {{ display:grid; gap:8px; }}
    .vote-stack {{
      display:flex;
      overflow:hidden;
      height:13px;
      background:#edf0f4;
      border-radius:999px;
    }}
    .vote-stack span {{ min-width:3px; }}
    .vote-yes {{ background:#0f766e; }}
    .vote-no {{ background:#b91c1c; }}
    .vote-abstain {{ background:#b06b00; }}
    .vote-absent {{ background:#7a8699; }}
    /* A tie ("geteilt"): neutral, and darker than the absent grey, which means "nicht abgegeben". */
    .vote-split {{ background:#4b5563; }}
    .vote-pill {{
      display:inline-flex;
      align-items:center;
      justify-content:center;
      min-height:22px;
      padding:2px 7px;
      border-radius:999px;
      color:white;
      font-size:12px;
      font-style:normal;
      font-weight:680;
      white-space:nowrap;
    }}
    .vote-pill strong {{ margin-left:4px; color:inherit; }}
    .vote-total .vote-pill {{ margin-right:5px; }}
    .vote-fractions {{
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:9px 14px;
      margin-top:14px;
    }}
    .vote-fraction-row {{
      display:grid;
      grid-template-columns:10px minmax(88px,.55fr) minmax(120px,1fr) auto;
      gap:8px;
      align-items:center;
      min-width:0;
      font-size:13px;
    }}
    .vote-fraction-row strong {{ overflow-wrap:anywhere; }}
    .vote-fraction-group {{ min-width:0; }}
    .vote-abweichler {{ margin:4px 0 0 18px; font-size:12px; line-height:1.45; }}
    .vote-abweichler-label {{ display:block; color:var(--muted); font-weight:650; }}
    .vote-abweichler-list {{ display:inline; margin:0; padding:0; list-style:none; }}
    .vote-abweichler-list li {{ display:inline; }}
    .vote-abweichler-list li + li::before {{ content:"; "; }}
    .vote-abweichler-more {{ display:inline; }}
    .vote-abweichler-more summary {{
      display:inline-flex;
      align-items:center;
      min-height:24px;
      margin-left:6px;
      cursor:pointer;
      color:var(--blue, #174ea6);
      font-weight:650;
    }}
    .vote-abweichler-more[open] summary {{ display:flex; margin-left:0; }}
    .vote-abweichler-gap {{ margin:4px 0 0 18px; font-size:12px; }}
    .vote-context {{
      margin:12px 0 0;
      padding:10px 0 0;
      border-top:1px solid var(--line);
      font-size:14px;
      line-height:1.5;
    }}
    .vote-context p {{ margin:0; max-width:72ch; }}
    .vote-context-head {{ color:var(--muted); font-size:12px; }}
    .vote-context-head strong {{ color:var(--ink); }}
    .vote-context-block {{ margin-top:8px; }}
    .vote-context-block + .vote-context-block {{ padding-top:8px; border-top:1px dashed var(--line); }}
    .vote-context-label {{ font-size:13px; font-weight:650; overflow-wrap:anywhere; }}
    .vote-context-teaser, .vote-context-more p {{ margin-top:4px !important; }}
    .vote-context-gap {{ margin-top:4px !important; color:var(--muted); font-size:13px; }}
    .vote-context .vote-context-more > summary {{ display:block; margin-top:4px; cursor:pointer; font-size:inherit; font-weight:inherit; color:var(--ink); }}
    .vote-context-more > summary .vote-context-toggle {{ color:var(--blue, #174ea6); font-size:13px; font-weight:650; }}
    .vote-context-more[open] > summary .vote-context-teaser {{ display:none; }}
    .vote-context-quote {{ margin:4px 0 0; }}
    .vote-context-quote figcaption {{ color:var(--muted); font-size:13px; overflow-wrap:anywhere; }}
    .vote-context-quote blockquote {{ margin:4px 0 0; padding-left:10px; border-left:3px solid var(--line); }}
    .vote-context-quote blockquote p + p {{ margin-top:4px; }}
    .vote-context-quote + .vote-context-quote {{ margin-top:8px; }}
    .vote-context-more summary, .vote-context-quote-more summary, .vote-context-overflow > summary {{
      display:inline-flex;
      align-items:center;
      gap:4px;
      min-height:24px;
      cursor:pointer;
      color:var(--blue, #174ea6);
      font-size:13px;
      font-weight:650;
    }}
    .vote-context-overflow > summary {{ margin-top:8px; }}
    @media (pointer:coarse) {{
      .vote-context-overflow > summary, .vote-context-quote-more summary {{ min-height:44px; }}
    }}
    /* The folded blocks keep the dashed rule: the "+" rule above misses the first one, whose sibling is the summary. */
    .vote-context-overflow > .vote-context-block {{ padding-top:8px; border-top:1px dashed var(--line); }}
    /* The three vote-context toggles show their state: a native marker needs display:list-item, which the blue toggle text lacks. */
    :is(.vote-context-more, .vote-context-overflow, .vote-context-quote-more) > summary::-webkit-details-marker {{ display:none; }}
    .vote-context-more > summary .vote-context-toggle::before, :is(.vote-context-overflow, .vote-context-quote-more) > summary::before {{ content:"▸ "; content:"▸ " / ""; }}
    .vote-context-more[open] > summary .vote-context-toggle::before, :is(.vote-context-overflow, .vote-context-quote-more)[open] > summary::before {{ content:"▾ "; content:"▾ " / ""; }}
    .vote-committee, .vote-abweichler-none {{ margin:10px 0 0; font-size:13px; }}
    .vote-lead {{ margin:12px 0 0; max-width:85ch; line-height:1.6; overflow-wrap:anywhere; }}
    .vote-debate {{ margin:10px 0 0; font-size:13px; }}
    .vote-abweichler-none {{ color:var(--muted); }}
    .member-votes {{
      margin-top:14px;
      border-top:1px solid #dce7e3;
      padding-top:10px;
      font-size:13px;
    }}
    .member-votes summary {{
      cursor:pointer;
      color:#174ea6;
      font-weight:700;
    }}
    .member-vote-grid {{
      display:grid;
      grid-template-columns:repeat(3, minmax(0,1fr));
      gap:14px;
      margin-top:12px;
    }}
    .member-vote-group h4 {{
      margin:0 0 7px;
      font-size:12px;
      color:var(--muted);
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
    .member-vote-list {{ display:grid; gap:5px; }}
    .member-vote-row {{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:8px;
      align-items:center;
      min-height:25px;
    }}
    .member-vote-row strong {{ min-width:0; overflow-wrap:anywhere; }}
    .badge {{
      display:inline-flex;
      align-items:center;
      min-height:24px;
      padding:3px 8px;
      border:1px solid var(--line);
      border-radius:999px;
      background:#fbfcfd;
      color:#333a45;
      font-size:12px;
      white-space:nowrap;
    }}
    .source-strip {{
      display:grid;
      grid-template-columns:1.1fr 1fr .8fr;
      gap:12px;
      margin-top:16px;
      padding:12px;
      background:#f5f7f9;
      border:1px solid #e3e8ef;
      border-radius:8px;
      font-size:13px;
    }}
    .source-strip > div {{ min-width:0; }}
    .source-strip span:first-child {{
      display:block;
      margin-bottom:6px;
      color:var(--muted);
      font-size:11px;
      text-transform:uppercase;
      letter-spacing:.04em;
    }}
{DOC_LINK_CSS}
    .top-contributions {{
      margin:12px 0 0;
      color:var(--muted);
      font-size:.9rem;
    }}
    .top-withheld span[id] {{
      scroll-margin-top:16px; /* a card's parent link lands below the edge, as .speech-card does */
    }}
    .top-documents {{
      display:flex;
      align-items:baseline;
      gap:10px;
      margin-top:12px;
    }}
    .top-documents h3 {{
      flex:0 0 auto;
      margin:0;
    }}
    .top-document-links {{
      display:flex;
      flex-wrap:wrap;
      gap:6px;
      min-width:0;
    }}
    .top-document-links .doc-link {{
      max-width:100%;
      margin:0;
      overflow-wrap:anywhere;
    }}
    .detail-grid {{
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:18px;
      margin-top:18px;
      align-items:start;
    }}
    ul {{ list-style:none; margin:0; padding:0; }}
    .speaker-list, .position-list, .doc-list, .activity-list, .people-list {{
      display:grid;
      gap:7px;
      font-size:13px;
    }}
    .speaker-row {{
      display:grid;
      grid-template-columns:10px minmax(96px, .85fr) minmax(110px, 1fr) 44px max-content;
      gap:8px;
      align-items:center;
      min-height:24px;
    }}
    .speaker-row strong {{ min-width:0; overflow-wrap:anywhere; }}
    .party-dot {{ width:8px; height:8px; border-radius:50%; }}
    .speaker-row strong, .position-list strong, .doc-list strong, .activity-list strong, .people-list strong {{ font-weight:680; }}
    .speaker-row span, .position-list span, .doc-list span, .activity-list span, .people-list span {{ color:#3c4654; min-width:0; overflow-wrap:anywhere; }}
    .speaker-row em, .position-list em, .doc-list em, .activity-list em, .people-list em {{ color:var(--muted); font-style:normal; overflow-wrap:anywhere; }}
    .speaker-link {{ color:var(--ink); text-decoration:none; }}
    .speaker-link:hover {{ color:#174ea6; text-decoration:underline; }}
    .speaker-row .aw-cell {{ display:flex; align-items:center; justify-content:center; gap:8px; }}
    .mp-profile-link {{ font-size:12px; font-weight:650; color:#174ea6; text-decoration:none; white-space:nowrap; }}
    .mp-profile-link:hover {{ text-decoration:underline; }}
    .aw-profile-icon {{
      display:inline-flex; align-items:center; justify-content:center;
      color:var(--muted); text-decoration:none; opacity:.65;
      transition:color .12s ease, opacity .12s ease;
    }}
    .aw-profile-icon:hover {{ color:#174ea6; opacity:1; }}
    .aw-profile-line {{ margin:0 0 10px; }}
    .aw-profile {{
      display:inline-flex; align-items:center; gap:6px;
      font-size:12.5px; font-weight:620; line-height:1;
      color:#174ea6; text-decoration:none;
      background:#eef3fb; border:1px solid #d6e2f5; border-radius:999px;
      padding:5px 11px;
    }}
    .aw-profile:hover {{ background:#e2ecfb; border-color:#b9cdf0; }}
    .aw-profile .aw-ext {{ font-weight:400; }}
    .position-list li, .doc-list li, .activity-list li, .people-list li {{
      display:grid;
      grid-template-columns:minmax(78px,.45fr) minmax(0,1fr) minmax(54px,.35fr) minmax(0,.8fr);
      gap:8px;
      padding-bottom:7px;
      border-bottom:1px solid #eef1f5;
    }}
    .position-list li {{ grid-template-columns:minmax(88px,.5fr) minmax(0,1.5fr) minmax(90px,.7fr); }}
    .activity-list li, .people-list li {{ grid-template-columns:minmax(96px,.55fr) minmax(0,1.4fr) minmax(110px,.8fr); }}
    .position-list li:last-child, .doc-list li:last-child, .activity-list li:last-child, .people-list li:last-child {{ border-bottom:0; }}
    .api-overview {{
      margin-top:18px;
      padding:16px;
      border:1px solid var(--line);
      border-radius:8px;
      background:var(--panel);
    }}
    .api-overview h2 {{
      margin:0;
      font-size:18px;
      line-height:1.25;
    }}
    .api-overview p {{
      margin:6px 0 0;
      color:var(--muted);
      font-size:13px;
      line-height:1.4;
    }}
    .api-record-grid {{
      display:grid;
      grid-template-columns:repeat(2, minmax(0,1fr));
      gap:10px;
      margin-top:12px;
    }}
    .api-json {{
      border:1px solid #dfe5ed;
      border-radius:8px;
      background:#fbfcfd;
      overflow:hidden;
    }}
    .api-json summary {{
      min-height:34px;
      padding:8px 10px;
      cursor:pointer;
      color:#174ea6;
      font-size:13px;
      font-weight:700;
    }}
    .api-json pre {{
      max-height:360px;
      overflow:auto;
      margin:0;
      padding:10px;
      border-top:1px solid #e6ebf2;
      color:#202833;
      font-size:12px;
      line-height:1.45;
      white-space:pre-wrap;
      overflow-wrap:anywhere;
    }}
    .people-section, .raw-top-api {{
      margin-top:16px;
      padding-top:14px;
      border-top:1px solid #eef1f5;
    }}
    .speaker-section {{ margin-top:18px; }}
    .dev-top-details {{
      margin-top:16px;
      padding-top:16px;
      border-top:1px solid #eef1f5;
    }}
    .speech-section {{
      margin-top:18px;
      padding-top:16px;
      border-top:1px solid #eef1f5;
    }}
    .speech-cards {{
      display:grid;
      grid-template-columns:minmax(0,1fr);
      gap:8px;
    }}
    .speech-card {{
      border:1px solid #e1e6ee;
      border-radius:8px;
      background:#fbfcfd;
      scroll-margin-top:16px;
    }}
    .speech-card[open] {{
      background:#fff;
      border-color:#c8d7eb;
      box-shadow:0 1px 0 rgba(23, 26, 31, .04);
    }}
    .speech-card summary {{
      display:grid;
      grid-template-columns:10px minmax(120px, .5fr) minmax(0,1fr);
      gap:8px;
      align-items:center;
      min-height:36px;
      padding:7px 10px;
      cursor:pointer;
      font-size:13px;
      list-style:none;
    }}
    .speech-card summary::-webkit-details-marker {{ display:none; }}
    .speech-card summary em {{
      color:var(--muted);
      font-style:normal;
      overflow-wrap:anywhere;
    }}
    .speech-text {{
      padding:0 14px 12px 28px;
      font-size:14px;
      line-height:1.55;
      color:#252b33;
    }}
    .speech-text p {{
      margin:10px 0 0;
    }}
    .muted {{ color:var(--muted); }}
    .status.warn {{ color:var(--red); }}
    footer {{
      display:flex;
      justify-content:space-between;
      gap:12px;
      align-items:center;
      padding:22px 0 4px;
      color:var(--muted);
      font-size:12px;
    }}
    .dev-toggle {{
      appearance:none;
      flex:0 0 auto;
      min-height:28px;
      padding:4px 9px;
      border:1px solid var(--line);
      border-radius:6px;
      background:#fff;
      color:#4b5563;
      font:inherit;
      font-weight:700;
      cursor:pointer;
    }}
    .dev-toggle:hover {{ border-color:#b9c3d0; color:#174ea6; }}
    .dev-toggle[aria-pressed="true"] {{
      border-color:#202833;
      background:#202833;
      color:#fff;
    }}
    @media {ATTENTION_STATIC_LAYOUT_QUERY}, print {{
      aside {{ position:static; max-height:none; }}
      .attention-list {{ overflow:visible; }}
      .attention-list::after {{ display:none; }}
    }}
    @media (max-width: 1120px) {{
      .layout {{ grid-template-columns:minmax(0,1fr); }}
      .detail-grid {{ grid-template-columns:minmax(0,1fr); }}
      .api-record-grid {{ grid-template-columns:minmax(0,1fr); }}
      .source-strip {{ grid-template-columns:minmax(0,1fr); }}
      .member-vote-grid {{ grid-template-columns:repeat(2, minmax(0,1fr)); }}
    }}
    @media (max-width: 720px) {{
      .shell {{ padding:14px; }}
      .page-header, .top-head {{ grid-template-columns:minmax(0,1fr); }}
      .session-llm-header, .session-summary-item-head {{ grid-template-columns:minmax(0,1fr); }}
      .meta-grid {{ grid-template-columns:repeat(2, minmax(0,1fr)); }}
      h1 {{ font-size:27px; }}
      h2 {{ font-size:18px; }}
      .score {{ text-align:left; border-left:0; padding-left:0; }}
      .top-bars {{ grid-template-columns:minmax(0,1fr); }}
      .vote-head, .vote-fractions, .member-vote-grid {{ grid-template-columns:minmax(0,1fr); }}
      .vote-fraction-row {{ grid-template-columns:10px minmax(0,.7fr) minmax(90px,1fr); }}
      .vote-fraction-row em {{ display:none; }}
      .speaker-row {{ grid-template-columns:10px minmax(0,1fr) 48px max-content; }}
      .speaker-row span:nth-of-type(2) {{ display:none; }}
      .speech-card summary {{ grid-template-columns:10px minmax(0,1fr); }}
      .speech-card summary em {{ grid-column:2; }}
      .speech-text {{ padding-left:14px; }}
      .summary-sources li {{ grid-template-columns:minmax(0,1fr); }}
      .summary-sources strong {{ grid-row:auto; }}
      .ai-summary-header {{ flex-direction:column; }}
      .ai-summary-toggle {{ width:100%; }}
      .position-list li, .doc-list li, .activity-list li, .people-list li {{ grid-template-columns:minmax(0,1fr); }}
      footer {{ align-items:flex-start; flex-direction:column; }}
    }}
    @media screen and (max-width: 1120px) {{
      :root[data-js] aside[data-collapsed="true"] .attention-row:nth-child(n+{ATTENTION_PREVIEW_ROWS + 1}) {{ display:none; }}
      :root[data-js] .attention-toggle {{ display:block; }}
      .back-to-rank {{
        display:inline-flex;
        align-items:center;
        padding-block:14px 6px;
        margin-block:-14px -6px;
        margin-inline-start:12px;
        font-size:13px;
        font-weight:650;
      }}
    }}
    @media screen and (max-width: 720px) {{
      :root[data-js] aside[data-collapsed="true"] .attention-row:nth-child(n+{ATTENTION_PREVIEW_ROWS_PHONE + 1}) {{ display:none; }}
    }}
    @media print {{
      .site-header, .attention-toggle, .back-to-rank, .ai-summary-toggle {{ display:none !important; }}
      .page-header {{ display:block; padding-top:0; break-inside:avoid; }}
      .page-header > div:first-child {{ margin-bottom:16px; }}
      .meta-grid {{ grid-template-columns:repeat(4, minmax(0,1fr)); }}
      [data-ai-summary-body][hidden] {{ display:block !important; }}
      /* The list of speakers DIP names prints open, as the sparkline table and the Sitzungen
         page's excluded list do. Browsers without ::details-content print it closed. */
      .cut-list::details-content {{ content-visibility:visible; display:block; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    {render_global_header(depth=1, active="pulse")}
    <header class="page-header">
      <div>
        <span class="eyebrow">open-parlament</span>
        <h1>{esc(protocol.get('titel') or protocol.get('dokumentnummer') or 'Plenarsitzung')}</h1>
        <p class="subtitle">Sitzung vom {esc(protocol.get('datum'))}{distributed_phrase(protocol)}</p>
      </div>
      <div class="meta-grid">
        <div class="metric"><span>Tagesordnungspunkte</span><strong>{esc(summary.get('xml_top_count'))}</strong></div>
        <div class="metric"><span>Reden</span><strong>{esc(summary.get('xml_speech_count'))}</strong></div>
        <div class="metric"><span>Drucksachen</span><strong>{esc(distinct_document_count(documents_by_index.values()))}</strong></div>
        <div class="metric"><span>Abstimmungen</span><strong>{esc(total_votes)}</strong></div>
      </div>
    </header>
    {render_cut_gap(report)}
    {session_summary_sections}
    <div class="layout">
      <aside id="aufmerksamkeitsrang"{aside_attrs}>
        <div class="ranking-head">
          <h2>Meiste Reden</h2>
          {ranking_legend}
        </div>
        {ranking_note}
        {ranking_body}
        {attention_toggle}
      </aside>
      {attention_runtime_script()}
      <main>
        {warning_html}
        {profile_notice}
        {''.join(top_sections)}
        {sitting_vote_section}
      </main>
    </div>
    {sitting_contributions_html}
      {protocol_dev_sections}
    <footer>
      <span>Das XML-Protokoll gilt als maßgeblich.{footer_nav_html} {render_legal_links(depth=1)}</span>
    </footer>
  </div>
  {speech_hash_runtime_script()}
  {page_scripts(features)}
</body>
</html>
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Validation JSON produced by validate_dip_protocol.py")
    parser.add_argument("output", type=Path, help="Standalone HTML output path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = json.loads(args.input.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_html(report), encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
