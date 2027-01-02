"""The recipes: the published SQL queries over the data release, with their
columns, methods and caveats. ``data_export`` runs them and writes the result
CSVs and DATA.md, the Daten page shows them."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

import derive
import reden
import start_guide


# The row whose name r1 and r3 show for a person, chosen once per person: a
# roster row first, then a speaker row, then by identity_key, a source key
# (mps.id is a hash). collect_abgeordnete orders a person's rows the same way,
# so the name is the one the Personenseite takes its heading from. Where
# another printing of the person only adds accents to that row's name, both show
# it: the export writes it to mp_canonical.accented_name (_write_accented_names).
REPRESENTATIVE_SQL = (
    "WITH representative AS (\n"
    "  SELECT person_id, COALESCE(accented_name, display_name) AS display_name, display_name AS sort_name FROM (\n"
    "    SELECT m.person_id, m.display_name, c.accented_name,\n"
    "           ROW_NUMBER() OVER (PARTITION BY m.person_id\n"
    "                              ORDER BY m.is_mdb DESC, m.xml_redner_id IS NULL, m.identity_key) AS rank\n"
    "    FROM mps m JOIN mp_canonical c ON c.mp_id = m.id\n"
    "  ) WHERE rank = 1\n"
    ")\n"
)

# Output definitions shared verbatim by r1 and r3, which select the same columns.
_MP_ID_MEANING = "Konsolidierte Personenkennung (persons.id), im HTML nur Linkschlüssel."
_DISPLAY_NAME_MEANING = (
    "Anzeigename der repräsentativen Quellaufzeichnung: MdB-Kader vor XML-Redner, dann identity_key. Druckt eine "
    "Aufzeichnung der Person denselben Namen mit zusätzlichen Akzenten, auch als „Nachname, Vorname“, steht er in "
    "dieser Schreibweise (mp_canonical.accented_name). Ein Zusatz wie „, MdB, SPD“ gehört zu diesem Namen und muss "
    "nicht die Fraktion der Zeile sein."
)


# Parties are keyed by name across Wahlperioden (per-WP Fraktion identity is its
# own issue), so every recipe carries the Wahlperiode of its sitting and groups
# by it: no figure pools the SPD of WP 18 with the SPD of WP 21. The protocols
# table has no Wahlperiode column; it is the document number's prefix.
def wahlperiode_sql(alias: str) -> str:
    return f"CAST(substr({alias}.document_number, 1, instr({alias}.document_number, '/') - 1) AS INTEGER)"


# The sitting's number within its Wahlperiode: the part after the slash as a
# number, so "21/99" comes before "21/100" (as text it comes after).
def sitting_number_sql(alias: str) -> str:
    return f"CAST(substr({alias}.document_number, instr({alias}.document_number, '/') + 1) AS INTEGER)"


# The sitting of a vote: its own protocol, else the first sitting whose agenda
# item claims it, by Wahlperiode, then sitting number.
_VOTE_PROTOCOL_SQL = (
    "COALESCE((SELECT ai.protocol_id FROM agenda_item_votes aiv JOIN agenda_items ai ON ai.id = aiv.agenda_item_id\n"
    "                  JOIN protocols p0 ON p0.id = ai.protocol_id\n"
    "                  WHERE aiv.vote_id = v.id\n"
    "                  ORDER BY " + wahlperiode_sql("p0") + ", " + sitting_number_sql("p0") + ", p0.document_number LIMIT 1), v.protocol_id)"
)

# Output definitions of the wahlperiode column, by what the row counts.
_WP_SPEECH_MEANING = "Wahlperiode der Sitzung der Rede: Präfix der Protokollnummer (protocols.document_number) als Zahl."
_WP_VOTE_MEANING = (
    "Wahlperiode der Sitzung der Abstimmung: Präfix der Protokollnummer der ersten Sitzung (nach Wahlperiode, dann "
    "Sitzungsnummer als Zahl), deren TOP sie zugeordnet ist, ersatzweise von votes.protocol_id, als Zahl."
)

# What reden.GROUP_SQL gives r1, r2 and r7.
_SPEECH_GROUP_MEANING = "Gruppe der Rede: Bundesregierung, Bundesrat oder weitere Sprechrolle nach speeches.sprechrolle, sonst speeches.fraktion, ersatzweise die Partei der Redneraufzeichnung."

# The smallest share of a period's Reden words, in percent, that must be stored
# for an analysis over time to show the period as complete (N9, owner 2026-11-21).
COVERAGE_MINIMUM_PERCENT = 98
_WITHHELD_MAXIMUM_PERCENT = 100 - COVERAGE_MINIMUM_PERCENT

# Below it a group's quarter says little: a handful of Reden decide the rate.
TERM_MINIMUM_WORDS = 10_000


def _year_sql(column: str) -> str:
    return f"CAST(substr(NULLIF({column}, ''), 1, 4) AS INTEGER)"


def _quarter_sql(column: str) -> str:
    """The quarter of a date as 2024-Q2; NULL without one."""
    return f"substr(NULLIF({column}, ''), 1, 4) || '-Q' || ((CAST(substr({column}, 6, 2) AS INTEGER) + 2) / 3)"


# Three members of a WITH: "abschnitt" gives each agenda item the first section
# of its TOP, by the rule of derive.resumed_parts, so a resumed TOP is one debate.
_TOP_SECTIONS_SQL = (
    "block AS (\n"
    "  SELECT id, protocol_id, item_index, NULLIF(TRIM(top_id), '') AS bezeichnung, TRIM(COALESCE(heading, '')) AS titel,\n"
    "         TRIM(COALESCE(heading, '')) = '' OR TRIM(heading) LIKE '%(Fortsetzung der Aussprache)' AS fortsetzung\n"
    "  FROM agenda_items\n"
    "),\n"
    "anschluss AS (\n"
    "  SELECT *, CASE WHEN bezeichnung IS NULL THEN item_index\n"
    "                 ELSE COALESCE(MAX(CASE WHEN NOT fortsetzung THEN item_index END) OVER (je_bezeichnung ORDER BY item_index),\n"
    "                               MIN(item_index) OVER je_bezeichnung) END AS an,\n"
    "         CASE WHEN bezeichnung IS NULL OR fortsetzung THEN item_index\n"
    "              ELSE MIN(item_index) OVER (PARTITION BY protocol_id, bezeichnung, titel) END AS erster\n"
    "  FROM block\n"
    "  WINDOW je_bezeichnung AS (PARTITION BY protocol_id, bezeichnung)\n"
    "),\n"
    "abschnitt AS (\n"
    "  SELECT a.id, a.item_index, t.id AS top_id\n"
    "  FROM anschluss a\n"
    "  JOIN anschluss v ON v.protocol_id = a.protocol_id AND v.item_index = a.an\n"
    "  JOIN agenda_items t ON t.protocol_id = v.protocol_id AND t.item_index = v.erster\n"
    "),\n"
)

# What LIMIT 5 does to a recipe ordered by Wahlperiode first.
_WP_LIMIT_METHOD = (
    "Die Ausgabe ist auf fünf Zeilen begrenzt; da zuerst nach Wahlperiode absteigend sortiert wird, zeigt sie die "
    "obersten Zeilen der jüngsten Wahlperiode und ältere Wahlperioden nur, wenn die jüngste weniger als fünf Zeilen hat."
)

# The rows of vote_fractions that are no Zusammenschluss (derive.NO_ZUSAMMENSCHLUSS).
_NO_ZUSAMMENSCHLUSS_SQL = "(" + ", ".join(f"'{name}'" for name in sorted(derive.NO_ZUSAMMENSCHLUSS)) + ")"

# r8 to r10 mark a share over fewer namentliche Abstimmungen than this: below it
# one Abstimmung moves the share by more than 3.3 percentage points.
FEW_VOTES = 30

# The Fraktionen whose parties hold ministries in a Bundesregierung formed in the
# Wahlperiode (CONTEXT.md, Regierungsfraktion), from the day the ministers were
# appointed (von, inclusive) to the day that changed (bis, exclusive; None: to the
# end of the Wahlperiode). The store does not hold this, and the MdB-Stammdaten
# list ministries for WP 21 only and only for ministers who are MdBs, so a
# change is entered by hand with its source and the Stand below moves, here and
# in docs/data-methods.md. The export writes the rows to `regierungsfraktionen`. A day of a Wahlperiode no row
# covers has none: a government still in office from the Wahlperiode before was
# not formed by this Bundestag.
REGIERUNGSFRAKTIONEN = (
    (18, "2013-12-17", None, ("CDU/CSU", "SPD"),
     "https://www.bundestag.de/webarchiv/textarchiv/2013/48311241_kw51_kanzlerwahl_nachher-214202"),
    (19, "2018-03-14", None, ("CDU/CSU", "SPD"),
     "https://www.bundestag.de/webarchiv/textarchiv/2018/kw11-de-kanzlerwahl-regierung-vereidigung-546772"),
    (20, "2021-12-08", "2024-11-07", ("BÜNDNIS 90/DIE GRÜNEN", "FDP", "SPD"),
     "https://www.bundestag.de/dokumente/textarchiv/2021/kw49-de-kanzlerwahl-bundesregierung-vereidigung-870148"),
    # The three FDP ministers were dismissed on 2024-11-07; Volker Wissing stayed after leaving the FDP.
    (20, "2024-11-07", None, ("BÜNDNIS 90/DIE GRÜNEN", "SPD"),
     "https://www.bundestag.de/dokumente/textarchiv/2025/kw13-geschaeftsfuehrende-bundesregierung-1056536"),
    (21, "2025-05-06", None, ("CDU/CSU", "SPD"),
     "https://www.bundestag.de/dokumente/textarchiv/2025/kw19-de-kanzlerwahl-bundesregierung-vereidigung-1063998"),
)

# The day somebody last checked that the open row still holds.
REGIERUNGSFRAKTIONEN_STAND = "23.12.2026"


def share_de(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}".replace(".", ",") + " %" if whole else "–"


def percent_en(share: str) -> str:
    return share.replace(",", ".").replace(" %", "%")


_FRAKTION_MEANING = "Fraktion oder Gruppe laut Stimmensummen (vote_fractions.party_id)"

# How many of the decisions DIP lists were taken by roll-call: a measurement of
# one day, from before the store held `position_decisions`. docs/data-methods.md,
# "Abstimmungsmuster", says what is counted and gives the same figures.
ROLL_CALL_SHARE = {"day": "28.12.2026", "roll_calls": 733, "decisions": 9315}
_SELECTION_CAVEAT = (
    "Gezählt sind nur namentliche Abstimmungen, eine Auswahl, die nicht für alle Abstimmungen im Bundestag steht: Von den "
    f"{start_guide.number(ROLL_CALL_SHARE['decisions'], 'de')} Beschlüssen zu Anträgen, Gesetzen und Entschließungsanträgen, "
    f"die DIP für die Sitzungen im Bestand vom {ROLL_CALL_SHARE['day']} nennt, fielen "
    f"{start_guide.number(ROLL_CALL_SHARE['roll_calls'], 'de')} namentlich "
    f"({share_de(ROLL_CALL_SHARE['roll_calls'], ROLL_CALL_SHARE['decisions'])}). Wie Fraktionen und Gruppen sonst abstimmten, etwa "
    "per Handzeichen, speichert der Datensatz nicht."
)

# The recipes executed at build time against the distribution copy and
# rendered next to their SQL (design doc appendix, amended per the eng
# addendum: R1/R3 join mp_canonical). R1 groups by the canonical id and
# Wahlperiode, so its counts equal the pooled counts on the MP profile pages
# within one Wahlperiode, and its label names every group those Reden count for;
# R3 groups by the canonical id, Wahlperiode and Fraktion, so a member who
# switched Fraktion has one row per Fraktion.
#
# A "hidden" column is selected but never rendered as its own cell: a link key,
# or a figure only the CSV carries (r7 to r10). The "link" on a visible column says
# which kind of link to try resolving for that row (see resolve_entity_link).
# "truncate" caps a cell's visible text, keeping the full value in the HTML
# title attribute. "excerpt" is how many rows the page shows of a result
# without LIMIT, with a line that names the whole. "method"
# (counting rule and row order) and each column's "meaning" are written to
# DATA.md and the manifest only.
RECIPES: tuple[dict[str, Any], ...] = (
    {
        "id": "r1-meiste-reden",
        "title": "Wer hielt die meisten Reden?",
        # The window orders the names inside the label; a plain group_concat
        # joins them in any order.
        "sql": (
            REPRESENTATIVE_SQL.rstrip() + ",\n"
            "gruppe AS (\n"
            "  SELECT mc.canonical_id AS mp_id, " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + reden.GROUP_SQL + " AS fraktion,\n"
            "         COUNT(*) AS reden, SUM(s.char_count) AS zeichen\n"
            "  FROM " + reden.REDEN_SQL + "\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  JOIN mp_canonical mc ON mc.mp_id = s.mp_id\n"
            "  GROUP BY 1, 2, 3\n"
            "),\n"
            "zeile AS (\n"
            "  SELECT mp_id, wahlperiode, reden, zeichen,\n"
            "         group_concat(fraktion, ', ') OVER (PARTITION BY mp_id, wahlperiode ORDER BY reden DESC, zeichen DESC, fraktion\n"
            "                                            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS fraktion\n"
            "  FROM gruppe\n"
            ")\n"
            "SELECT z.mp_id, z.wahlperiode, r.display_name, z.fraktion,\n"
            "       SUM(z.reden) AS reden, SUM(z.zeichen) AS zeichen\n"
            "FROM zeile z\n"
            "JOIN representative r ON r.person_id = z.mp_id\n"
            "GROUP BY z.mp_id, z.wahlperiode, r.display_name, z.fraktion\n"
            "ORDER BY z.wahlperiode DESC, SUM(z.reden) DESC, SUM(z.zeichen) DESC, z.mp_id\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "mp_id", "meaning": _MP_ID_MEANING, "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "display_name", "meaning": _DISPLAY_NAME_MEANING, "align": "text", "link": "mp"},
            {"name": "fraktion", "meaning": (
                "Alle Gruppen, für die diese Reden zählen, durch Komma und Leerzeichen getrennt: die mit den meisten Reden "
                "zuerst, dann nach Zeichen absteigend, dann nach Name. " + _SPEECH_GROUP_MEANING + " Leer, wenn keine der "
                "Reden eine Gruppe hat; hat nur ein Teil keine, zählt er mit und fehlt im Label."
            ), "align": "text"},
            {"name": "reden", "meaning": "Anzahl erfasster Reden dieser Person in dieser Wahlperiode über alle ihre Quellaufzeichnungen und alle genannten Gruppen.", "align": "num"},
            {"name": "zeichen", "meaning": "Summe von speeches.char_count der erfassten Reden dieser Person in dieser Wahlperiode; Zeichen, keine Zeit.", "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Je Wahlperiode gezählt, die jüngste zuerst. Die Spalte fraktion nennt, wofür die Reden zählen: Bundesregierung, "
            "Bundesrat oder weitere Sprechrolle, wenn die Person in dieser Rolle sprach, sonst die Fraktion oder Gruppe der "
            "Rede oder „fraktionslos“. Trifft in einer Wahlperiode mehreres zu, etwa nach einem Fraktionswechsel oder dem "
            "Eintritt in die Bundesregierung, nennt die Zeile alles, das mit den meisten Reden zuerst, und zählt alle Reden "
            "zusammen."
        ),
        "cut_caveat": True,
        "method": (
            "Gezählt wird je konsolidierter Person (mp_canonical) und Wahlperiode der Sitzung; Reden, deren "
            "Redneraufzeichnung keiner Person zugeordnet ist, fehlen. Je Person und Wahlperiode steht eine Zeile, auch "
            "wenn ihre Reden für mehrere Gruppen zählen. Die Gruppe wird für jede Rede einzeln bestimmt, nach derselben "
            "Regel wie in r2-textanteil-fraktion, nicht aus der repräsentativen Aufzeichnung der Person: Eine Rede in "
            "einer Sprechrolle zählt für die Rolle, auch wenn das Protokoll eine Fraktion nennt. Bei mehreren Gruppen "
            "zeigt die Zeile nicht, wie viele Reden auf jede entfallen. "
            "Reihenfolge: Wahlperiode absteigend, dann Reden, dann Zeichen absteigend, dann Kennung. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r2-textanteil-fraktion",
        "title": "Textanteil je Fraktion oder Gruppe",
        "sql": (
            "WITH sitting AS (\n"
            "  SELECT DISTINCT " + wahlperiode_sql("p") + " AS wahlperiode, p.date FROM protocols p\n"
            "),\n"
            "daily AS (\n"
            "  SELECT si.wahlperiode, si.date, pa.name AS fraktion, ps.seats\n"
            "  FROM sitting si\n"
            "  JOIN party_seats ps ON ps.wahlperiode = si.wahlperiode AND ps.valid_from <= si.date\n"
            "                     AND (ps.valid_until IS NULL OR si.date < ps.valid_until)\n"
            "  JOIN parties pa ON pa.id = ps.party_id\n"
            "),\n"
            "complete AS (\n"
            "  SELECT d.wahlperiode, SUM(d.seats) AS seat_days FROM daily d GROUP BY d.wahlperiode\n"
            "  HAVING COUNT(DISTINCT d.date) = (SELECT COUNT(*) FROM sitting si WHERE si.wahlperiode = d.wahlperiode)\n"
            "),\n"
            "seat_share AS (\n"
            "  SELECT d.wahlperiode AS seat_wahlperiode, d.fraktion AS seat_fraktion, 100.0 * SUM(d.seats) / c.seat_days AS sitzanteil\n"
            "  FROM daily d JOIN complete c ON c.wahlperiode = d.wahlperiode\n"
            "  GROUP BY d.wahlperiode, d.fraktion, c.seat_days\n"
            "),\n"
            "speech_share AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + reden.GROUP_SQL + " AS fraktion,\n"
            "         COUNT(*) AS reden, SUM(s.char_count) AS zeichen,\n"
            "         ROUND(100.0 * SUM(s.char_count) / SUM(SUM(s.char_count)) OVER (PARTITION BY "
            + wahlperiode_sql("p") + "), 1) AS textanteil_prozent\n"
            "  FROM " + reden.REDEN_SQL + "\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  GROUP BY 1, 2\n"
            ")\n"
            "SELECT r.wahlperiode, r.fraktion, r.reden, r.textanteil_prozent,\n"
            "       CASE WHEN r.fraktion NOT IN ('Bundesregierung', 'Bundesrat', 'weitere Sprechrolle')\n"
            "            THEN ROUND(ss.sitzanteil, 1) END AS sitzanteil_prozent\n"
            "FROM speech_share r\n"
            "LEFT JOIN seat_share ss ON ss.seat_wahlperiode = r.wahlperiode AND ss.seat_fraktion = r.fraktion\n"
            "ORDER BY r.wahlperiode DESC, r.zeichen DESC, r.fraktion\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "reden", "meaning": "Anzahl erfasster Reden dieser Gruppe in dieser Wahlperiode mit Redneraufzeichnung.", "align": "num"},
            {"name": "textanteil_prozent", "meaning": "Textanteil: Anteil der Gruppe an den Zeichen der Reden mit Redneraufzeichnung derselben Wahlperiode, Prozent mit einer Nachkommastelle; Zeichen sind keine Redezeit.", "align": "num"},
            {"name": "sitzanteil_prozent", "meaning": (
                "Mittlerer Sitzanteil des Zusammenschlusses (oder der Fraktionslosen) über die Sitzungstage der "
                "Wahlperiode im Store: Summe seiner Sitze an diesen Tagen (party_seats) geteilt durch die Summe aller "
                "Sitze an denselben Tagen, Prozent mit einer Nachkommastelle. An Tagen ohne Sitz zählt er 0. Leer "
                "für Sprechrollen, für Gruppen ohne Sitzzahl und für eine Wahlperiode, in der an einem Sitzungstag "
                "keine Sitzzahl vorliegt."
            ), "align": "num"},
        ),
        "seat_caveat": True,
        "cut_caveat": True,
        "depends_on": None,
        "caveat": (
            "Anteile je Wahlperiode, die jüngste zuerst: Fraktionen gleichen Namens aus verschiedenen Wahlperioden "
            "werden nicht zusammengezählt. Bundesregierung, Bundesrat und weitere Sprechrollen stehen als eigene Zeilen "
            "und zählen im Nenner mit. Nur die fünf obersten Zeilen erscheinen, sie ergeben daher zusammen nicht "
            "unbedingt 100 %."
        ),
        "method": (
            "Der Nenner ist je Wahlperiode SUM(char_count) über dieselben Reden, die gezählt werden: Reden mit "
            "Redneraufzeichnung in mps (innerer Join). Der Sitzanteil mittelt über alle Sitzungstage der Wahlperiode "
            "im Store (verschiedene protocols.date), dieselben Sitzungen mit Dossier, aus denen die Reden stammen; "
            "die Sitze eines Tages sind die party_seats-Zeilen derselben Wahlperiode, die ihn abdecken. Der Nenner "
            "enthält alle Zusammenschlüsse mit Sitzen und die Fraktionslosen, auch ohne Rede, sodass die gezeigten "
            "Sitzanteile zusammen weniger als 100 % ergeben können. Ein Zusammenschluss, den es nur einen Teil der "
            "Wahlperiode gab, zählt an den übrigen Tagen 0: Sein Wert ist der Mittelwert über die ganze Wahlperiode, "
            "nicht sein Anteil, solange er bestand. Die Gruppe wird über den Namen zugeordnet (parties.name). "
            "Reihenfolge: Wahlperiode absteigend, dann Zeichen (SUM(char_count)) absteigend, dann Gruppenname; die Zahl der "
            "Reden bestimmt die Reihenfolge nicht. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r3-abweichler",
        "title": "Wer stimmt am häufigsten anders als die Mehrheit der eigenen Fraktion oder Gruppe?",
        "sql": (
            REPRESENTATIVE_SQL
            + "SELECT mc.canonical_id AS mp_id, " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "       m.display_name, pa.name AS fraktion,\n"
            "       COUNT(DISTINCT vm.vote_id) AS abweichungen\n"
            "FROM vote_members vm\n"
            "JOIN votes v ON v.id = vm.vote_id\n"
            "JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "JOIN mp_canonical mc ON mc.mp_id = vm.mp_id\n"
            "JOIN representative m ON m.person_id = mc.canonical_id\n"
            "JOIN parties pa ON pa.id = vm.party_id\n"
            "WHERE vm.abweichung = 1\n"
            "GROUP BY mc.canonical_id, wahlperiode, pa.name\n"
            "ORDER BY wahlperiode DESC, abweichungen DESC, m.sort_name, mc.canonical_id, fraktion\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "mp_id", "meaning": _MP_ID_MEANING, "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "display_name", "meaning": _DISPLAY_NAME_MEANING, "align": "text", "link": "mp"},
            {"name": "fraktion", "meaning": "Fraktion oder Gruppe laut Stimme (vote_members.party_id); Stimmen fraktionsloser Mitglieder und solcher ohne erkennbaren Zusammenschluss sind ausgeschlossen.", "align": "text"},
            {"name": "abweichungen", "meaning": "Anzahl unterschiedlicher Abstimmungen mit eigenem Ja/Nein entgegen dem Ja/Nein-Mehrheitsvotum der eigenen Fraktion oder Gruppe, je Person, Wahlperiode und Fraktion oder Gruppe.", "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": "Je Wahlperiode gezählt, die jüngste zuerst.",
        "method": (
            "Gezählt werden unterschiedliche Abstimmungen je konsolidierter Person, Wahlperiode und Fraktion oder Gruppe, "
            "nicht einzelne Stimmen; wer die Fraktion gewechselt hat, erscheint mit einer Zeile je Fraktion. Gezählt wird "
            "vote_members.abweichung = 1: Die Stimmen der Namensliste müssen die Gruppensumme (vote_fractions) genau "
            "ergeben; fehlt einer Gruppe ein Mitglied oder hat sie keine Summe, zählt in ihr niemand (abweichung NULL). "
            "Enthaltungen, nicht abgegebene Stimmen, Abstimmungen ohne Ja/Nein-Mehrheitsvotum, fraktionslose Mitglieder "
            "und Mitglieder ohne erkennbaren Zusammenschluss zählen nicht. Reihenfolge: Wahlperiode absteigend, "
            "dann Abweichungen absteigend, dann Anzeigename ohne die ergänzten Akzente (mps.display_name der "
            "repräsentativen Aufzeichnung), Personenkennung und Fraktion. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r4-knappste-abstimmungen",
        "title": "Die knappsten namentlichen Abstimmungen",
        "sql": (
            "SELECT p.document_number, " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "       v.date, v.title, v.yes_count AS ja, v.no_count AS nein,\n"
            "       ABS(v.yes_count - v.no_count) AS differenz\n"
            "FROM votes v\n"
            "JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "WHERE v.yes_count IS NOT NULL AND v.no_count IS NOT NULL\n"
            "ORDER BY differenz ASC, v.date DESC, v.id\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "document_number", "meaning": "Protokollnummer der ersten Sitzung (nach Wahlperiode, dann Sitzungsnummer als Zahl), deren TOP die Abstimmung zugeordnet ist, ersatzweise Nummer von votes.protocol_id; im HTML nur Linkschlüssel.", "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "date", "meaning": "Datum der Abstimmung als ISO-Kalendertag YYYY-MM-DD, ohne Uhrzeit/Zeitzone.", "align": "text"},
            {"name": "title", "meaning": "Titel der Abstimmung laut Quelle (votes.title).", "align": "text", "link": "document", "truncate": 90},
            {"name": "ja", "meaning": "Zahl der Ja-Stimmen laut Abstimmungssumme.", "align": "num"},
            {"name": "nein", "meaning": "Zahl der Nein-Stimmen laut Abstimmungssumme.", "align": "num"},
            {"name": "differenz", "meaning": "Absoluter Abstand zwischen Ja- und Nein-Stimmen; keine Aussage zum erforderlichen Quorum.", "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": None,
        "method": (
            "Enthält auch Abstimmungen ohne zugeordneten Tagesordnungspunkt; deren Protokoll kommt aus votes.protocol_id. "
            "Gehört eine Abstimmung zu TOPs mehrerer Sitzungen, zählt die erste nach Wahlperiode, dann Sitzungsnummer als "
            "Zahl (21/99 vor 21/100). Eine Abstimmung ganz ohne Protokoll fehlt, ebenso eine, für die die Quelle keine "
            "Ja- oder Nein-Gesamtzahl nennt (votes.yes_count oder no_count NULL). Über alle Wahlperioden gereiht, nicht je Wahlperiode. "
            "Reihenfolge: Differenz aufsteigend, dann Datum absteigend, dann Kennung."
        ),
    },
    {
        "id": "r5-vorgaenge-meiste-reden",
        "title": "Vorgänge mit den meisten Reden",
        "sql": (
            "SELECT pr.id AS proceeding_id, " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "       pr.title, pr.proceeding_type AS typ,\n"
            "       COUNT(DISTINCT s.id) AS reden, COUNT(DISTINCT ai.protocol_id) AS sitzungen,\n"
            "       substr(MIN(printf('%09d', " + sitting_number_sql("p") + ") || p.document_number), 10) AS erste_drucksache\n"
            "FROM proceedings pr\n"
            "JOIN proceeding_positions pp ON pp.proceeding_id = pr.id\n"
            "JOIN agenda_item_positions link ON link.proceeding_position_id = pp.id\n"
            "JOIN agenda_items ai ON ai.id = link.agenda_item_id\n"
            "JOIN " + reden.REDEN_SQL + " ON s.agenda_item_id = ai.id\n"
            "JOIN protocols p ON p.id = ai.protocol_id\n"
            "GROUP BY pr.id, wahlperiode\n"
            "ORDER BY wahlperiode DESC, reden DESC, sitzungen DESC, pr.id\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "proceeding_id", "meaning": "DIP-Kennung des Vorgangs; im HTML nur Linkschlüssel.", "align": "text", "hidden": True},
            {"name": "wahlperiode", "meaning": "Wahlperiode der Sitzungen mit verknüpftem TOP: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            {"name": "title", "meaning": "Titel des Vorgangs laut DIP (proceedings.title).", "align": "text", "link": "proceeding", "truncate": 90},
            {"name": "typ", "meaning": "Vorgangstyp gemäß DIP.", "align": "text"},
            {"name": "erste_drucksache", "meaning": "Trotz des Namens: Plenarprotokollnummer der ersten der verknüpften Sitzungen dieser Wahlperiode (kleinste Sitzungsnummer als Zahl), keine Drucksache.", "align": "text"},
            {"name": "reden", "meaning": "Anzahl unterschiedlicher Reden (speeches.id) zu Tagesordnungspunkten dieses Vorgangs in dieser Wahlperiode.", "align": "num"},
            {"name": "sitzungen", "meaning": "Anzahl unterschiedlicher Sitzungen dieser Wahlperiode mit verknüpftem TOP und mindestens einer Rede zu diesem Vorgang.", "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Je Wahlperiode gezählt, die jüngste zuerst. Eine Rede zählt für jeden Vorgang ihres "
            "Tagesordnungspunkts: Einem Finanzplan, den der Bundestag zusammen mit den Einzelplänen des Haushalts "
            "berät, werden die Reden zu allen Einzelplänen zugerechnet, die mit ihm verknüpft sind. Haushaltsgesetze "
            "und Finanzpläne stehen deshalb weit oben."
        ),
        "cut_caveat": True,
        "method": (
            "Nur Verknüpfungen über proceeding_positions, agenda_item_positions und agenda_items zählen; ein Vorgang mit Sitzungen in zwei "
            "Wahlperioden erscheint mit einer Zeile je Wahlperiode. Die erste Sitzung ist die mit der kleinsten "
            "Sitzungsnummer als Zahl (21/99 vor 21/100). Reihenfolge: Wahlperiode absteigend, dann Reden, dann "
            "Sitzungen absteigend, dann Kennung. " + _WP_LIMIT_METHOD + " Die CSV folgt der SQL-Projektion; das HTML "
            "zeigt erste_drucksache vor reden und sitzungen."
        ),
    },
    {
        # The same Beschlussempfehlung urheber the vote panels cite
        # (derive.vote_committees), joined by the vote's Drucksache numbers.
        "id": "r6-ausschuss",
        "title": "Aus welchen Ausschüssen kommen die Beschlussempfehlungen namentlicher Abstimmungen?",
        "sql": (
            "SELECT " + wahlperiode_sql("p") + " AS wahlperiode, u.value AS beschlussempfehlung_urheber,\n"
            "       COUNT(DISTINCT vd.vote_id) AS abstimmungen\n"
            "FROM vote_documents vd\n"
            "JOIN votes v ON v.id = vd.vote_id\n"
            "JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "JOIN documents d ON d.id = vd.document_id\n"
            "JOIN json_each(d.origin_json) u\n"
            "WHERE d.document_type GLOB 'Beschlussempfehlung*'\n"
            "  AND d.herausgeber = 'BT'\n"
            "GROUP BY wahlperiode, u.value\n"
            "ORDER BY wahlperiode DESC, abstimmungen DESC, beschlussempfehlung_urheber\n"
            "LIMIT 5;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "beschlussempfehlung_urheber", "meaning": "Urheber aus DIP origin_json einer Bundestagsdrucksache vom Typ Beschlussempfehlung; kein Beleg für Federführung.", "align": "text"},
            {"name": "abstimmungen", "meaning": "Anzahl unterschiedlicher Abstimmungen dieser Wahlperiode mit mindestens einer solchen Beschlussempfehlung dieses Urhebers.", "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": (
            "Zählt die Abstimmungen, unter deren Drucksachen eine Beschlussempfehlung dieses Ausschusses ist "
            "(Urheber laut DIP). Das zitiert das Dokument und sagt nicht, dass der Ausschuss federführend war: "
            "Eine Abstimmung über einen Entschließungsantrag nennt oft die Beschlussempfehlung zum Gesetz. "
            "Je Wahlperiode gezählt, die jüngste zuerst."
        ),
        "method": (
            "Nur Bundestagsdrucksachen (herausgeber BT), deren Dokumenttyp mit „Beschlussempfehlung“ beginnt; der Urheber steht, wie DIP ihn schreibt. "
            "Reihenfolge: Wahlperiode absteigend, dann Abstimmungen absteigend, dann Urheber. " + _WP_LIMIT_METHOD
        ),
    },
    {
        "id": "r7-politikfelder-jahre",
        "title": "Auf welche Politikfelder entfallen die Reden, je Zusammenschluss und Jahr?",
        "excerpt": 5,
        "sql": (
            "WITH rede AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + _year_sql("p.date") + " AS jahr,\n"
            "         " + reden.GROUP_SQL + " AS fraktion,\n"
            "         s.agenda_item_id, s.char_count AS zeichen\n"
            "  FROM " + reden.REDEN_SQL + "\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "),\n"
            "gruppe AS (\n"
            "  SELECT wahlperiode, jahr, fraktion, COUNT(*) AS reden, SUM(zeichen) AS zeichen FROM rede GROUP BY 1, 2, 3\n"
            "),\n"
            "plenum AS (\n"
            "  SELECT wahlperiode, jahr, SUM(zeichen) AS zeichen FROM rede GROUP BY 1, 2\n"
            "),\n"
            "feld AS (\n"
            "  SELECT politikfeld FROM agenda_item_politikfelder UNION SELECT 'untagged'\n"
            "),\n"
            "zuordnung AS (\n"
            "  SELECT agenda_item_id, politikfeld, COUNT(*) OVER (PARTITION BY agenda_item_id) AS felder\n"
            "  FROM agenda_item_politikfelder\n"
            "),\n"
            "zelle AS (\n"
            "  SELECT r.wahlperiode, r.jahr, r.fraktion, COALESCE(z.politikfeld, 'untagged') AS politikfeld,\n"
            "         COUNT(*) AS reden, SUM(r.zeichen) AS zeichen,\n"
            "         SUM(r.zeichen * 6 / COALESCE(z.felder, 1)) AS sechstel\n"
            "  FROM rede r\n"
            "  LEFT JOIN zuordnung z ON z.agenda_item_id = r.agenda_item_id\n"
            "  GROUP BY 1, 2, 3, 4\n"
            "),\n"
            "plenum_zelle AS (\n"
            "  SELECT wahlperiode, jahr, politikfeld, SUM(zeichen) AS zeichen, SUM(sechstel) AS sechstel\n"
            "  FROM zelle GROUP BY 1, 2, 3\n"
            "),\n"
            "sitzung AS (\n"
            "  SELECT " + wahlperiode_sql("c") + " AS wahlperiode,\n"
            "         " + _year_sql("c.date") + " AS jahr,\n"
            "         c.excluded, p.xml_cut, c.words_stored, c.words_withheld\n"
            "  FROM sitting_coverage c\n"
            "  LEFT JOIN protocols p ON p.id = c.protocol_id\n"
            "),\n"
            "periode AS (\n"
            "  SELECT pl.wahlperiode, pl.jahr, SUM(si.excluded = 0) AS sitzungen, SUM(si.xml_cut) AS abgebrochen,\n"
            "         SUM(si.excluded) AS ausgeschlossen, SUM(si.words_withheld) AS zurueckgehalten,\n"
            "         SUM(si.words_stored) + SUM(si.words_withheld) AS woerter\n"
            "  FROM plenum pl\n"
            "  JOIN sitzung si ON si.wahlperiode = pl.wahlperiode\n"
            "                 AND (si.jahr IS pl.jahr OR (si.excluded = 1 AND si.jahr IS NULL))\n"
            "  GROUP BY 1, 2\n"
            ")\n"
            "SELECT g.wahlperiode, g.jahr, g.fraktion, f.politikfeld,\n"
            "       COALESCE(z.reden, 0) AS reden, COALESCE(z.zeichen, 0) AS zeichen,\n"
            "       ROUND(100.0 * COALESCE(z.zeichen, 0) / g.zeichen, 1) AS anteil_zeichen_prozent,\n"
            "       ROUND(100.0 * COALESCE(z.sechstel, 0) / (6 * g.zeichen), 1) AS anteil_zeichen_geteilt_prozent,\n"
            "       ROUND(100.0 * COALESCE(z.reden, 0) / g.reden, 1) AS anteil_reden_prozent,\n"
            "       ROUND(100.0 * COALESCE(pz.zeichen, 0) / pl.zeichen, 1) AS plenum_zeichen_prozent,\n"
            "       ROUND(100.0 * COALESCE(pz.sechstel, 0) / (6 * pl.zeichen), 1) AS plenum_zeichen_geteilt_prozent,\n"
            "       g.reden AS reden_gruppe,\n"
            "       (100 * pe.zurueckgehalten > " + str(_WITHHELD_MAXIMUM_PERCENT) + " * pe.woerter OR pe.abgebrochen > 0 OR pe.ausgeschlossen > 0) AS duenn,\n"
            "       ROUND(100.0 * pe.zurueckgehalten / pe.woerter, 2) AS zurueckgehalten_prozent,\n"
            "       pe.abgebrochen AS sitzungen_abgebrochen, pe.ausgeschlossen AS sitzungen_ausgeschlossen, pe.sitzungen\n"
            "FROM gruppe g\n"
            "CROSS JOIN feld f\n"
            "JOIN plenum pl ON pl.wahlperiode = g.wahlperiode AND pl.jahr IS g.jahr\n"
            "JOIN periode pe ON pe.wahlperiode = g.wahlperiode AND pe.jahr IS g.jahr\n"
            "LEFT JOIN zelle z ON z.wahlperiode = g.wahlperiode AND z.jahr IS g.jahr AND z.fraktion IS g.fraktion\n"
            "                 AND z.politikfeld = f.politikfeld\n"
            "LEFT JOIN plenum_zelle pz ON pz.wahlperiode = g.wahlperiode AND pz.jahr IS g.jahr AND pz.politikfeld = f.politikfeld\n"
            "ORDER BY g.wahlperiode DESC, g.jahr DESC, COALESCE(pz.zeichen, 0) DESC, f.politikfeld, COALESCE(z.zeichen, 0) DESC, g.fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            # Text, so the page prints the year without a thousands separator.
            {"name": "jahr", "meaning": "Kalenderjahr der Sitzung der Rede (protocols.date); mit der Wahlperiode bildet es den Zeitraum der Zeile. Leer für Sitzungen ohne Datum.", "align": "text"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "politikfeld", "meaning": "Politikfeld des Tagesordnungspunkts der Rede (agenda_item_politikfelder); untagged für Reden unter TOPs ohne Politikfeld.", "align": "text"},
            {"name": "reden", "meaning": "Anzahl der Reden der Gruppe im Zeitraum unter TOPs dieses Politikfelds; 0, wenn sie dort keine hielt.", "align": "num", "hidden": True},
            {"name": "zeichen", "meaning": "Summe von speeches.char_count dieser Reden; Zeichen, keine Zeit.", "align": "num", "hidden": True},
            {"name": "anteil_zeichen_prozent", "meaning": "Anteil dieses Politikfelds an den Zeichen aller Reden der Gruppe im Zeitraum, Prozent mit einer Nachkommastelle. Ein TOP mit mehreren Politikfeldern zählt in jedem voll.", "align": "num"},
            {"name": "anteil_zeichen_geteilt_prozent", "meaning": "Wie anteil_zeichen_prozent, aber die Zeichen unter einem TOP mit mehreren Politikfeldern sind zu gleichen Teilen auf sie verteilt; je Gruppe und Zeitraum zusammen 100 % (bis auf Rundung).", "align": "num", "hidden": True},
            {"name": "anteil_reden_prozent", "meaning": "Anteil dieses Politikfelds an der Anzahl aller Reden der Gruppe im Zeitraum, Prozent mit einer Nachkommastelle; mehrere Politikfelder zählen voll.", "align": "num", "hidden": True},
            {"name": "plenum_zeichen_prozent", "meaning": "Zum Vergleich: Anteil dieses Politikfelds an den Zeichen der Reden aller Gruppen im Zeitraum, gezählt wie anteil_zeichen_prozent.", "align": "num"},
            {"name": "plenum_zeichen_geteilt_prozent", "meaning": "Anteil dieses Politikfelds an den Zeichen der Reden aller Gruppen im Zeitraum, verteilt wie anteil_zeichen_geteilt_prozent.", "align": "num", "hidden": True},
            {"name": "reden_gruppe", "meaning": "Anzahl aller Reden der Gruppe im Zeitraum, über alle Politikfelder und untagged; jede zählt einmal.", "align": "num", "hidden": True},
            {"name": "duenn", "meaning": (
                f"1, wenn der Zeitraum dünn belegt ist: mehr als {_WITHHELD_MAXIMUM_PERCENT} % der Wörter seiner Reden sind zurückgehalten "
                "(ungerundet verglichen), eine seiner Protokolldateien bricht vorzeitig ab oder eine seiner Sitzungen ist ausgeschlossen. Sonst 0."
            ), "align": "num"},
            {"name": "zurueckgehalten_prozent", "meaning": "Anteil der zurückgehaltenen an allen eigenen Wörtern der Reden des Zeitraums, gespeichert oder zurückgehalten (sitting_coverage), Prozent mit zwei Nachkommastellen.", "align": "num", "hidden": True},
            {"name": "sitzungen_abgebrochen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums, deren Protokolldatei vorzeitig abbricht (protocols.xml_cut = 1).", "align": "num", "hidden": True},
            {"name": "sitzungen_ausgeschlossen", "meaning": "Anzahl der ausgeschlossenen Sitzungen des Zeitraums (sitting_coverage.excluded = 1); eine ohne gültiges Datum zählt in jedem Jahr ihrer Wahlperiode.", "align": "num", "hidden": True},
            {"name": "sitzungen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums, ohne die ausgeschlossenen.", "align": "num", "hidden": True},
        ),
        "depends_on": None,
        "caveat": (
            "Ein Tagesordnungspunkt mit mehreren Politikfeldern zählt in jedem voll, die Anteile einer Gruppe können "
            "zusammen daher mehr als 100 % ergeben. Wie viele Politikfelder ein TOP trägt, schwankt von Jahr zu Jahr: Für "
            "Vergleiche über Jahre sind die geteilten Anteile da (anteil_zeichen_geteilt_prozent, "
            "plenum_zeichen_geteilt_prozent). Das Politikfeld beschreibt den TOP, nicht das Gesagte: Weil alle zur selben "
            "Tagesordnung sprechen, zeigen die Anteile eher diese als die Schwerpunkte einer Gruppe. untagged sind Reden "
            "unter TOPs ohne Politikfeld; dieser nicht zugeordnete Anteil schwankt von Jahr zu Jahr und geht nicht in duenn "
            f"ein. duenn = 1 heißt, dass vom Zeitraum etwas fehlt: mehr als {_WITHHELD_MAXIMUM_PERCENT} % der Redewörter sind "
            "zurückgehalten, eine Protokolldatei bricht vorzeitig ab oder eine Sitzung ist ausgeschlossen."
        ),
        "method": (
            "Ein Zeitraum ist ein Kalenderjahr innerhalb einer Wahlperiode; ein Jahr mit Sitzungen zweier Wahlperioden ergibt "
            "zwei Zeiträume. Gezählt werden Reden mit Redneraufzeichnung in mps (innerer Join). Der Nenner von "
            "anteil_zeichen_prozent ist SUM(char_count) über alle diese Reden der Gruppe im Zeitraum, der von "
            "plenum_zeichen_prozent dieselbe Summe über alle Gruppen; beide enthalten die Reden unter TOPs ohne Politikfeld, "
            "und jede Rede steht im Nenner einmal. Für jede Gruppe mit einer Rede im Zeitraum steht je Politikfeld eine Zeile, "
            "auch mit 0. untagged umfasst alle TOPs, für die die feste Regel kein Politikfeld fand; das heißt nicht, dass DIP "
            "zum Thema kein Sachgebiet führt: Die Regel kann die Verknüpfung zum Vorgang verfehlen, oder dessen DIP-Daten waren "
            "nicht geladen (agenda_item_politikfelder.source). Bundesregierung, Bundesrat und weitere Sprechrollen sind eigene Zeilen und "
            "zählen im Plenum mit: Reden von Ministerinnen und Ministern in dieser Rolle stehen nicht in der Zeile ihrer "
            "Fraktion. Eine Fraktion und eine Gruppe derselben Partei (Die Linke) sind getrennte Zeilen. duenn gilt für den "
            "Zeitraum, nicht für die einzelne Gruppe, und misst Wörter, während die Anteile Zeichen zählen. Einer "
            "abgebrochenen Protokolldatei fehlen die letzten Debatten eines langen Sitzungstags. Auch ein Zeitraum ohne duenn "
            "kann kurz sein (sitzungen) oder für eine Gruppe wenige Reden enthalten (reden_gruppe), und Haushaltswochen "
            "liegen nur in manchen Zeiträumen. Reihenfolge: Wahlperiode absteigend, dann Jahr absteigend, dann Zeichen "
            "des Politikfelds im Plenum absteigend, dann Politikfeld, dann Zeichen der Gruppe in diesem Politikfeld "
            "absteigend, dann Gruppenname."
        ),
    },
    {
        "id": "r8-gleiches-mehrheitsvotum",
        "title": "Wie oft hatten zwei Fraktionen oder Gruppen dasselbe Mehrheitsvotum?",
        "excerpt": 10,
        "sql": (
            "WITH abstimmung AS (\n"
            "  SELECT v.id, v.date, " + wahlperiode_sql("p") + " AS wahlperiode\n"
            "  FROM votes v\n"
            "  JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "),\n"
            "votum AS (\n"
            "  SELECT a.id, a.date, a.wahlperiode, pa.name AS fraktion, f.leading_vote AS votum\n"
            "  FROM abstimmung a\n"
            "  JOIN vote_fractions f ON f.vote_id = a.id\n"
            "  JOIN parties pa ON pa.id = f.party_id\n"
            "  WHERE pa.name NOT IN " + _NO_ZUSAMMENSCHLUSS_SQL + "\n"
            "),\n"
            "paar AS (\n"
            "  SELECT x.wahlperiode, x.date, x.fraktion AS fraktion_a, y.fraktion AS fraktion_b,\n"
            "         x.votum = y.votum AS gleich,\n"
            "         x.votum <> y.votum AND 'abstain' NOT IN (x.votum, y.votum) AS gegensatz\n"
            "  FROM votum x\n"
            "  JOIN votum y ON y.id = x.id AND y.fraktion > x.fraktion\n"
            ")\n"
            "SELECT wahlperiode, fraktion_a, fraktion_b,\n"
            "       COUNT(gleich) AS abstimmungen,\n"
            "       ROUND(100.0 * SUM(gleich) / COUNT(gleich), 1) AS gleich_prozent,\n"
            "       ROUND(100.0 * SUM(gegensatz) / COUNT(gleich), 1) AS ja_gegen_nein_prozent,\n"
            "       SUM(gleich) AS gleich, SUM(gegensatz) AS ja_gegen_nein,\n"
            "       COUNT(gleich) - SUM(gleich) - SUM(gegensatz) AS eine_enthaltung,\n"
            "       COUNT(*) - COUNT(gleich) AS ohne_mehrheitsvotum,\n"
            "       COUNT(gleich) < " + str(FEW_VOTES) + " AS wenige_abstimmungen,\n"
            "       COUNT(DISTINCT date) AS tage, MIN(date) AS erste_abstimmung, MAX(date) AS letzte_abstimmung\n"
            "FROM paar\n"
            "GROUP BY wahlperiode, fraktion_a, fraktion_b\n"
            "ORDER BY wahlperiode DESC, fraktion_a, fraktion_b;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "fraktion_a", "meaning": _FRAKTION_MEANING + "; jedes Paar steht einmal, die im Alphabet frühere zuerst.", "align": "text"},
            {"name": "fraktion_b", "meaning": _FRAKTION_MEANING + ".", "align": "text"},
            {"name": "abstimmungen", "meaning": "Nenner: Anzahl der namentlichen Abstimmungen der Wahlperiode, in denen beide ein Mehrheitsvotum (Ja, Nein oder Enthaltung) hatten.", "align": "num"},
            {"name": "gleich_prozent", "meaning": "Anteil der Abstimmungen mit demselben Mehrheitsvotum beider, auch Enthaltung, Prozent mit einer Nachkommastelle; leer ohne eine solche Abstimmung.", "align": "num"},
            {"name": "ja_gegen_nein_prozent", "meaning": "Anteil der Abstimmungen, in denen die eine das Mehrheitsvotum Ja und die andere das Mehrheitsvotum Nein hatte, Prozent mit einer Nachkommastelle. Was beide Anteile zu 100 % offenlassen, sind Abstimmungen, in denen genau eine der beiden das Mehrheitsvotum Enthaltung hatte.", "align": "num"},
            {"name": "gleich", "meaning": "Anzahl der Abstimmungen mit demselben Mehrheitsvotum.", "align": "num", "hidden": True},
            {"name": "ja_gegen_nein", "meaning": "Anzahl der Abstimmungen mit Ja gegen Nein.", "align": "num", "hidden": True},
            {"name": "eine_enthaltung", "meaning": "Anzahl der Abstimmungen, in denen genau eine der beiden das Mehrheitsvotum Enthaltung hatte.", "align": "num", "hidden": True},
            {"name": "ohne_mehrheitsvotum", "meaning": "Anzahl der Abstimmungen, in denen beide als Fraktion oder Gruppe vorkommen, aber mindestens eine kein Mehrheitsvotum hatte (Gleichstand oder niemand gab eine Stimme ab); nicht im Nenner.", "align": "num", "hidden": True},
            {"name": "wenige_abstimmungen", "meaning": f"1, wenn der Nenner kleiner als {FEW_VOTES} ist. Sonst 0.", "align": "num", "hidden": True},
            {"name": "tage", "meaning": "Anzahl der Tage, an denen beide gemeinsam in einer Abstimmung vorkommen; Abstimmungen eines Tages können zum selben Vorhaben gehören.", "align": "num", "hidden": True},
            {"name": "erste_abstimmung", "meaning": "Tag der ersten gemeinsamen Abstimmung, JJJJ-MM-TT.", "align": "text", "hidden": True},
            {"name": "letzte_abstimmung", "meaning": "Tag der letzten gemeinsamen Abstimmung, JJJJ-MM-TT.", "align": "text", "hidden": True},
        ),
        "depends_on": "votes",
        "caveat": (
            "Das Mehrheitsvotum ist die häufigste der abgegebenen Stimmen einer Fraktion oder Gruppe (Ja, Nein oder Enthaltung), "
            "auch ohne absolute Mehrheit. Dasselbe Mehrheitsvotum heißt nicht dieselbe Begründung und keine Absprache: Zwei "
            "Fraktionen können denselben Antrag aus entgegengesetzten Gründen ablehnen. " + _SELECTION_CAVEAT + " In der 20. Wahlperiode "
            "bestanden nicht alle Fraktionen und Gruppen gleich lang; Anteile mit verschiedenem Nenner beruhen auf verschiedenen Abstimmungen."
        ),
        "method": (
            "Verglichen wird vote_fractions.leading_vote, das Mehrheitsvotum: die häufigste Stimme unter Ja, "
            "Nein und Enthaltung. Bei Gleichstand oder ohne abgegebene Stimme gibt es keines, und die Abstimmung zählt "
            "für das Paar nicht. Eine Mindestgröße gibt es nicht. Fraktionslose Mitglieder und solche ohne erkennbaren "
            "Zusammenschluss bilden keine Gruppe und fehlen. Eine Fraktion und eine Gruppe derselben Partei (Die Linke, "
            "20. Wahlperiode) sind getrennte Zeilen; vom Ende der Fraktion Die Linke bis zur Anerkennung der Gruppen Die Linke "
            "und BSW zählen ihre Mitglieder als fraktionslos. Gleichnamige Fraktionen verschiedener Wahlperioden werden nie "
            "zusammengezählt. Ob ein Ja für oder gegen einen Antrag stand (votes.inverted), spielt keine Rolle: Alle stimmten "
            "über denselben Gegenstand ab, eine Umkehrung träfe beide. Paare ohne gemeinsame Abstimmung haben keine Zeile. "
            "Reihenfolge: Wahlperiode absteigend, dann die Namen; keine Rangliste."
        ),
    },
    {
        "id": "r9-einheitliche-stimmen",
        "title": "Wie oft gaben alle Abstimmenden einer Fraktion oder Gruppe dieselbe Stimme ab?",
        "excerpt": 5,
        "sql": (
            "WITH abstimmung AS (\n"
            "  SELECT v.id, " + wahlperiode_sql("p") + " AS wahlperiode\n"
            "  FROM votes v\n"
            "  JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "),\n"
            "summe AS (\n"
            "  SELECT a.wahlperiode, pa.name AS fraktion, f.leading_vote, f.total_count AS mitglieder,\n"
            "         f.yes_count > 0 AND f.no_count > 0 AS ja_und_nein,\n"
            "         MAX(f.yes_count, f.no_count, f.abstain_count) AS haeufigste,\n"
            "         f.yes_count + f.no_count + f.abstain_count AS stimmen\n"
            "  FROM abstimmung a\n"
            "  JOIN vote_fractions f ON f.vote_id = a.id\n"
            "  JOIN parties pa ON pa.id = f.party_id\n"
            "  WHERE pa.name NOT IN " + _NO_ZUSAMMENSCHLUSS_SQL + "\n"
            ")\n"
            "SELECT wahlperiode, fraktion,\n"
            "       SUM(stimmen > 0) AS abstimmungen,\n"
            "       ROUND(100.0 * SUM(stimmen > 0 AND haeufigste = stimmen) / NULLIF(SUM(stimmen > 0), 0), 1) AS einheitlich_prozent,\n"
            "       ROUND(100.0 * SUM(ja_und_nein) / NULLIF(SUM(stimmen > 0), 0), 1) AS ja_und_nein_prozent,\n"
            "       ROUND(100.0 * SUM(CASE WHEN leading_vote IS NOT NULL THEN haeufigste END)\n"
            "             / SUM(CASE WHEN leading_vote IS NOT NULL THEN stimmen END), 1) AS wie_mehrheit_prozent,\n"
            "       ROUND(1.0 * SUM(stimmen) / NULLIF(SUM(stimmen > 0), 0), 1) AS stimmen_je_abstimmung,\n"
            "       SUM(stimmen > 0 AND haeufigste = stimmen) AS einheitlich, SUM(ja_und_nein) AS ja_und_nein,\n"
            "       SUM(stimmen > 0 AND leading_vote IS NULL) AS gleichstand, SUM(stimmen = 0) AS ohne_stimme,\n"
            "       MIN(mitglieder) AS mitglieder_min, MAX(mitglieder) AS mitglieder_max,\n"
            "       SUM(stimmen > 0) < " + str(FEW_VOTES) + " AS wenige_abstimmungen\n"
            "FROM summe\n"
            "GROUP BY wahlperiode, fraktion\n"
            "ORDER BY wahlperiode DESC, fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "fraktion", "meaning": _FRAKTION_MEANING + ".", "align": "text"},
            {"name": "abstimmungen", "meaning": "Nenner: Anzahl der namentlichen Abstimmungen der Wahlperiode, in denen mindestens ein Mitglied Ja, Nein oder Enthaltung abgab.", "align": "num"},
            {"name": "einheitlich_prozent", "meaning": "Anteil der Abstimmungen, in denen alle abgegebenen Stimmen gleich waren (nur Ja, nur Nein oder nur Enthaltung), Prozent mit einer Nachkommastelle. Eine einzige andere Stimme genügt, damit eine Abstimmung nicht als einheitlich zählt.", "align": "num"},
            {"name": "ja_und_nein_prozent", "meaning": "Anteil der Abstimmungen, in denen Mitglieder sowohl mit Ja als auch mit Nein stimmten, Prozent mit einer Nachkommastelle. Was beide Anteile zu 100 % offenlassen, sind Abstimmungen, in denen neben Enthaltungen nur Ja- oder nur Nein-Stimmen vorkamen.", "align": "num", "hidden": True},
            {"name": "wie_mehrheit_prozent", "meaning": "Anteil der einzelnen Stimmen, die dem Mehrheitsvotum entsprachen, an allen abgegebenen Stimmen der Abstimmungen mit Mehrheitsvotum, Prozent mit einer Nachkommastelle; hängt weniger von der Größe ab als einheitlich_prozent.", "align": "num"},
            {"name": "stimmen_je_abstimmung", "meaning": "Mittlere Anzahl abgegebener Stimmen (Ja, Nein, Enthaltung) je gezählter Abstimmung, eine Nachkommastelle.", "align": "num", "hidden": True},
            {"name": "einheitlich", "meaning": "Anzahl der Abstimmungen mit nur einer Art von Stimme.", "align": "num", "hidden": True},
            {"name": "ja_und_nein", "meaning": "Anzahl der Abstimmungen mit Ja- und Nein-Stimmen.", "align": "num", "hidden": True},
            {"name": "gleichstand", "meaning": "Anzahl der gezählten Abstimmungen ohne Mehrheitsvotum, weil keine Stimme allein am häufigsten war.", "align": "num", "hidden": True},
            {"name": "ohne_stimme", "meaning": "Anzahl der Abstimmungen, in denen kein Mitglied eine Stimme abgab; nicht im Nenner.", "align": "num", "hidden": True},
            {"name": "mitglieder_min", "meaning": "Kleinste Mitgliederzahl in einer Abstimmung der Wahlperiode (vote_fractions.total_count: Zuordnung der Abstimmungsseite nach der Berichtigung aus den MdB-Stammdaten).", "align": "num", "hidden": True},
            {"name": "mitglieder_max", "meaning": "Größte Mitgliederzahl in einer Abstimmung der Wahlperiode, ebenso nach der Berichtigung aus den MdB-Stammdaten.", "align": "num", "hidden": True},
            {"name": "wenige_abstimmungen", "meaning": f"1, wenn der Nenner kleiner als {FEW_VOTES} ist. Sonst 0.", "align": "num", "hidden": True},
        ),
        "depends_on": "votes",
        "caveat": (
            "Je mehr Mitglieder abstimmen, desto eher stimmt eines anders: einheitlich_prozent lässt sich zwischen einer "
            "großen Fraktion und einer kleinen Gruppe nicht direkt vergleichen; wie_mehrheit_prozent, der Anteil der einzelnen "
            "Stimmen, die dem Mehrheitsvotum entsprachen, hängt weniger davon ab. Warum ein Mitglied anders als die übrigen "
            "stimmte oder keine Stimme abgab, zeigen diese Zahlen nicht. "
            + _SELECTION_CAVEAT
        ),
        "method": (
            "Gezählt wird aus den Summen je Fraktion und Gruppe (vote_fractions), ohne nicht abgegebene Stimmen: Sie sagen nichts "
            "über Anwesenheit oder Meinung. Eine Enthaltung neben Ja-Stimmen macht eine Abstimmung uneinheitlich, ist aber keine "
            "Abweichung im Sinn von r3-abweichler; ja_und_nein ist deshalb die engere Zählung. Auch sie zählt keine "
            "Abweichungen: Wo das Mehrheitsvotum Enthaltung ist oder fehlt, ist weder Ja noch Nein eine. Es zählen auch "
            "Abstimmungen ohne Mehrheitsvotum (gleichstand), nur nicht in wie_mehrheit_prozent. Fraktionslose Mitglieder und solche "
            "ohne erkennbaren Zusammenschluss bilden keine Gruppe und fehlen. Eine Fraktion und eine Gruppe derselben Partei sind "
            "getrennte Zeilen, gleichnamige Fraktionen verschiedener Wahlperioden ebenso. Reihenfolge: Wahlperiode absteigend, "
            "dann der Name; keine Rangliste."
        ),
    },
    {
        "id": "r10-mehrheitsvotum-und-ergebnis",
        "title": "Bei welchen Fraktionen und Gruppen entsprach das Mehrheitsvotum dem Ergebnis?",
        "excerpt": 5,
        "sql": (
            "WITH abstimmung AS (\n"
            "  SELECT v.id, v.date, " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         CASE WHEN v.result_raw IS NULL OR v.abweichler_count IS NULL THEN NULL\n"
            "              WHEN (v.result_raw = 'accepted') <> (v.inverted IS 1 AND v.result_scope IS 'application') THEN 'yes'\n"
            "              ELSE 'no' END AS ergebnis\n"
            "  FROM votes v\n"
            "  JOIN protocols p ON p.id = " + _VOTE_PROTOCOL_SQL + "\n"
            "),\n"
            "stimme AS (\n"
            "  SELECT a.id, a.wahlperiode, a.date, a.ergebnis, pa.name AS fraktion, r.valid_from AS von,\n"
            "         f.leading_vote IS NOT NULL AND f.leading_vote = a.ergebnis AS wie_ergebnis\n"
            "  FROM abstimmung a\n"
            "  JOIN vote_fractions f ON f.vote_id = a.id\n"
            "  JOIN parties pa ON pa.id = f.party_id\n"
            "  LEFT JOIN regierungsfraktionen r ON r.wahlperiode = a.wahlperiode AND r.zusammenschluss = pa.name\n"
            "                       AND a.date >= r.valid_from AND (r.valid_until IS NULL OR a.date < r.valid_until)\n"
            "  WHERE pa.name NOT IN " + _NO_ZUSAMMENSCHLUSS_SQL + "\n"
            "),\n"
            "muster AS (\n"
            "  SELECT DISTINCT id, wahlperiode, date, ergebnis,\n"
            "         MAX(von) OVER je AS von,\n"
            "         group_concat(CASE WHEN von IS NOT NULL THEN fraktion END, ', ') OVER je AS regierungsfraktionen,\n"
            "         group_concat(CASE WHEN wie_ergebnis THEN fraktion END, ', ') OVER je AS fraktionen_wie_ergebnis,\n"
            "         COUNT(von) OVER je AS regierend, COUNT(CASE WHEN wie_ergebnis THEN von END) OVER je AS regierend_wie_ergebnis\n"
            "  FROM stimme\n"
            "  WINDOW je AS (PARTITION BY id ORDER BY fraktion ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)\n"
            "),\n"
            "abschnitt AS (\n"
            "  SELECT wahlperiode, von, COUNT(ergebnis) AS abstimmungen, COUNT(*) - COUNT(ergebnis) AS ohne_ergebnis,\n"
            "         MIN(date) AS erste_abstimmung, MAX(date) AS letzte_abstimmung\n"
            "  FROM muster\n"
            "  GROUP BY wahlperiode, von\n"
            ")\n"
            "SELECT m.wahlperiode, m.von AS regierung_seit, m.regierungsfraktionen, m.fraktionen_wie_ergebnis,\n"
            "       CASE WHEN m.regierend = 0 THEN NULL WHEN m.regierend_wie_ergebnis = m.regierend THEN 'alle'\n"
            "            WHEN m.regierend_wie_ergebnis = 0 THEN 'keine' ELSE 'einige' END AS regierungsfraktionen_wie_ergebnis,\n"
            "       COUNT(*) AS abstimmungen, ROUND(100.0 * COUNT(*) / a.abstimmungen, 1) AS anteil_prozent,\n"
            "       a.abstimmungen AS abstimmungen_abschnitt, a.ohne_ergebnis, a.erste_abstimmung, a.letzte_abstimmung,\n"
            "       a.abstimmungen < " + str(FEW_VOTES) + " AS wenige_abstimmungen\n"
            "FROM muster m\n"
            "JOIN abschnitt a ON a.wahlperiode = m.wahlperiode AND a.von IS m.von\n"
            "WHERE m.ergebnis IS NOT NULL\n"
            "GROUP BY m.wahlperiode, m.von, m.regierungsfraktionen, m.fraktionen_wie_ergebnis\n"
            "ORDER BY m.wahlperiode DESC, m.von DESC, COUNT(*) DESC, m.fraktionen_wie_ergebnis;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_VOTE_MEANING, "align": "num"},
            {"name": "regierung_seit", "meaning": "Beginn des Abschnitts: Tag, seit dem die genannten Regierungsfraktionen gelten, JJJJ-MM-TT; leer für Abstimmungen, bevor in dieser Wahlperiode eine Bundesregierung ernannt war.", "align": "text", "hidden": True},
            {"name": "regierungsfraktionen", "meaning": "Fraktionen, deren Parteien am Tag der Abstimmung Ministerien der in dieser Wahlperiode gebildeten Bundesregierung führten, nach der Tabelle regierungsfraktionen; leer, solange nur eine Regierung aus der vorigen Wahlperiode im Amt war.", "align": "text"},
            {"name": "fraktionen_wie_ergebnis", "meaning": "Fraktionen und Gruppen, deren Mehrheitsvotum dem Ergebnis der Abstimmung entsprach: Ja, wo der abgestimmte Gegenstand angenommen, Nein, wo er abgelehnt wurde. Wer nicht genannt ist, hatte ein anderes Mehrheitsvotum, auch Enthaltung, oder keines.", "align": "text"},
            {"name": "regierungsfraktionen_wie_ergebnis", "meaning": "alle, einige oder keine der Regierungsfraktionen stehen in fraktionen_wie_ergebnis; leer ohne Regierungsfraktionen.", "align": "text", "hidden": True},
            {"name": "abstimmungen", "meaning": "Anzahl der namentlichen Abstimmungen des Abschnitts mit genau diesen Fraktionen und Gruppen auf der Seite des Ergebnisses.", "align": "num"},
            {"name": "anteil_prozent", "meaning": "Anteil an abstimmungen_abschnitt, Prozent mit einer Nachkommastelle.", "align": "num"},
            {"name": "abstimmungen_abschnitt", "meaning": "Nenner: Anzahl der Abstimmungen des Abschnitts mit bekanntem Ergebnis, deren Gruppensummen zur Namensliste und zur Gesamtzahl passen.", "align": "num", "hidden": True},
            {"name": "ohne_ergebnis", "meaning": "Anzahl der Abstimmungen des Abschnitts ohne bekanntes Ergebnis (votes.result_raw NULL) oder mit Gruppensummen, die nicht zur Namensliste oder nicht zur Gesamtzahl passen (votes.abweichler_count NULL); nicht im Nenner.", "align": "num", "hidden": True},
            {"name": "erste_abstimmung", "meaning": "Tag der ersten Abstimmung des Abschnitts, JJJJ-MM-TT.", "align": "text", "hidden": True},
            {"name": "letzte_abstimmung", "meaning": "Tag der letzten Abstimmung des Abschnitts, JJJJ-MM-TT.", "align": "text", "hidden": True},
            {"name": "wenige_abstimmungen", "meaning": f"1, wenn der Nenner kleiner als {FEW_VOTES} ist. Sonst 0.", "align": "num", "hidden": True},
        ),
        "depends_on": "votes",
        "caveat": (
            "Das Muster zeigt, wessen Mehrheitsvotum dem Ergebnis entsprach, nicht, wer es herbeigeführt oder abgesprochen hat: "
            "Auch wer einen Antrag aus anderen Gründen ablehnt, steht bei einer Ablehnung auf der Seite des Ergebnisses. "
            "Welche Fraktionen regierten, sagt die Tabelle regierungsfraktionen, eine von Hand gepflegte Liste mit Quellen "
            "(Stand " + REGIERUNGSFRAKTIONEN_STAND + "). "
            + _SELECTION_CAVEAT
        ),
        "method": (
            "Ein Abschnitt ist die Zeit mit denselben Regierungsfraktionen innerhalb einer Wahlperiode. Sie stehen mit ihren "
            "Quellen in regierungsfraktionen, von dem Tag, an dem die Ministerinnen und Minister ernannt oder die einer Fraktion entlassen wurden, bis zum Tag vor "
            "der nächsten Änderung oder bis zum Ende der Wahlperiode. "
            "Für Abstimmungen vor der ersten Ernennung in einer Wahlperiode gibt es keine "
            "Regierungsfraktionen: Im Amt war noch die Regierung aus der vorigen Wahlperiode. "
            "Das Ergebnis ist das des abgestimmten Gegenstands (votes.result_raw): Ja zu einer Beschlussempfehlung, die einen Antrag "
            "ablehnt, steht auf der Seite des Ergebnisses, wenn die Empfehlung angenommen wurde. Nennt die Quelle stattdessen das "
            "Ergebnis des Antrags (result_scope = application) und ist die Umkehrung belegt (inverted = 1), wird es zurückgedreht. "
            "Es stammt von bundestag.de, sonst aus der in DIP verzeichneten Beschlussfassung (votes.result_source). Lässt sich der "
            "Abstimmung aus keiner der beiden Quellen ein Ergebnis zuordnen, ist es aus Ja und Nein berechnet, außer in einem "
            "Verfahren mit besonderer Mehrheit (votes.procedure_type) oder wo DIP eine solche Mehrheit verzeichnet: Diese "
            "Abstimmungen zählen dann in ohne_ergebnis. Abschnitte mit wenige_abstimmungen = 1 "
            "beschreiben einzelne Abstimmungen, keine Regelmäßigkeit. Mehrheitsvotum, Fraktionslose und "
            "die Trennung von Fraktion und Gruppe wie in r8-gleiches-mehrheitsvotum. Reihenfolge: Wahlperiode absteigend, dann "
            "Abschnitt absteigend, dann Abstimmungen absteigend, dann die Namen."
        ),
    },
    {
        "id": "r11-ausgang",
        "title": "Was wurde aus den Anträgen und Gesetzen, je Urheber?",
        "excerpt": 10,
        "sql": (
            "WITH vorgang AS (\n"
            "  SELECT COALESCE(pr.wahlperiode, (SELECT CAST(MIN(substr(p.document_number, 1, 2)) AS INTEGER) FROM proceeding_positions pos\n"
            "                                   JOIN protocols p ON p.id = pos.protocol_id WHERE pos.proceeding_id = pr.id)) AS wahlperiode,\n"
            "         pr.proceeding_type AS typ, pr.status,\n"
            "         (SELECT group_concat(name, ', ') FROM (SELECT value AS name FROM json_each(pr.initiators_json) ORDER BY value)) AS urheber\n"
            "  FROM proceedings pr\n"
            "  WHERE pr.proceeding_type IN ('Antrag', 'Entschließungsantrag BT', 'Gesetzgebung')\n"
            ")\n"
            "SELECT wahlperiode, typ, urheber, status AS stand, COUNT(*) AS vorgaenge,\n"
            "       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER je, 1) AS anteil_prozent,\n"
            "       SUM(COUNT(*)) OVER je AS vorgaenge_urheber\n"
            "FROM vorgang\n"
            "GROUP BY wahlperiode, typ, urheber, status\n"
            "WINDOW je AS (PARTITION BY wahlperiode, typ, urheber)\n"
            "ORDER BY wahlperiode DESC, typ, vorgaenge_urheber DESC, urheber, vorgaenge DESC, stand;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": "Wahlperiode des Vorgangs laut DIP (proceedings.wahlperiode); ist der Vorgang nicht abgefragt, die der ersten Sitzung, in der er vorkam.", "align": "num"},
            {"name": "typ", "meaning": "Vorgangstyp gemäß DIP: Antrag, Entschließungsantrag BT oder Gesetzgebung.", "align": "text"},
            {"name": "urheber", "meaning": "Alle Urheber des Vorgangs laut DIP (proceedings.initiators_json), nach Name geordnet, durch Komma und Leerzeichen getrennt; ein gemeinsamer Vorgang steht unter allen zusammen, nicht unter jedem einzeln. Leer, wenn DIP keinen nennt oder der Vorgang nicht abgefragt ist.", "align": "text"},
            {"name": "stand", "meaning": "Beratungsstand laut DIP im Wortlaut (proceedings.status). Leer heißt unbekannt, nicht abgelehnt.", "align": "text"},
            {"name": "vorgaenge", "meaning": "Anzahl der Vorgänge dieser Wahlperiode, dieses Typs und dieser Urheber mit diesem Stand.", "align": "num"},
            {"name": "anteil_prozent", "meaning": "Anteil an vorgaenge_urheber, Prozent mit einer Nachkommastelle.", "align": "num"},
            {"name": "vorgaenge_urheber", "meaning": "Nenner: Anzahl der Vorgänge dieser Wahlperiode, dieses Typs und dieser Urheber, auch derer mit unbekanntem Stand.", "align": "num", "hidden": True},
        ),
        "depends_on": None,
        "caveat": (
            "Gezählt werden nur Vorgänge, die in einer erfassten Sitzung im Plenum vorkamen: Ein Antrag, zu dem DIP dort nichts verzeichnet, "
            "fehlt, und wie viele das sind, sagt dieser Datensatz nicht. In der laufenden Wahlperiode ist vieles noch offen. "
            "Wer einem Antrag zustimmte, steht nur bei namentlichen Abstimmungen fest (vote_proceedings, vote_fractions)."
        ),
        "method": (
            "Der Stand ist DIPs eigenes Wort und wird nicht zusammengefasst: Angenommen und Verkündet, Abgelehnt, Erledigt durch Ablauf der "
            "Wahlperiode und die Zwischenstände haben je eine Zeile. Er gilt am Tag proceedings.status_as_of. Reihenfolge: Wahlperiode "
            "absteigend, dann Typ, dann Vorgänge der Urheber absteigend, dann Urheber, dann Vorgänge absteigend, dann Stand."
        ),
    },
    {
        "id": "r12-politikfelder-debatten",
        "title": "Welche Debatten stehen hinter dem Anteil eines Politikfelds?",
        "excerpt": 5,
        "sql": (
            "WITH zuordnung AS (\n"
            "  SELECT agenda_item_id, politikfeld, COUNT(*) OVER (PARTITION BY agenda_item_id) AS felder\n"
            "  FROM agenda_item_politikfelder\n"
            "),\n"
            + _TOP_SECTIONS_SQL +
            "je_abschnitt AS (\n"
            "  SELECT s.agenda_item_id, COUNT(*) AS reden, SUM(s.char_count) AS zeichen\n"
            "  FROM " + reden.REDEN_SQL + "\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  GROUP BY s.agenda_item_id\n"
            "),\n"
            "summe AS (\n"
            "  SELECT ab.top_id, COALESCE(z.politikfeld, 'untagged') AS politikfeld, MIN(ab.item_index) AS position, SUM(r.reden) AS reden,\n"
            "         SUM(r.zeichen * 6 / COALESCE(z.felder, 1)) AS sechstel\n"
            "  FROM je_abschnitt r\n"
            "  JOIN abschnitt ab ON ab.id = r.agenda_item_id\n"
            "  LEFT JOIN zuordnung z ON z.agenda_item_id = r.agenda_item_id\n"
            "  GROUP BY 1, 2\n"
            "),\n"
            "top AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode, " + _year_sql("p.date") + " AS jahr,\n"
            "         su.politikfeld, p.document_number AS sitzung, p.date AS datum,\n"
            "         " + sitting_number_sql("p") + " AS nummer, su.position, ai.top_id AS bezeichnung,\n"
            "         ai.heading AS ueberschrift, beginn.id AS agenda_item_id, su.reden, su.sechstel\n"
            "  FROM summe su\n"
            "  JOIN agenda_items ai ON ai.id = su.top_id\n"
            "  JOIN agenda_items beginn ON beginn.protocol_id = ai.protocol_id AND beginn.item_index = su.position\n"
            "  JOIN protocols p ON p.id = ai.protocol_id\n"
            "),\n"
            "gereiht AS (\n"
            "  SELECT *, ROW_NUMBER() OVER (PARTITION BY wahlperiode, jahr, politikfeld\n"
            "                               ORDER BY sechstel DESC, datum, nummer, position) AS rang,\n"
            "         SUM(sechstel) OVER je AS sechstel_gesamt, COUNT(*) OVER je AS tops_im_zeitraum\n"
            "  FROM top\n"
            "  WINDOW je AS (PARTITION BY wahlperiode, jahr, politikfeld)\n"
            ")\n"
            "SELECT wahlperiode, jahr, politikfeld, rang, sitzung, datum, position, bezeichnung, ueberschrift, reden,\n"
            "       ROUND(100.0 * sechstel / sechstel_gesamt, 1) AS anteil_am_politikfeld_prozent, tops_im_zeitraum, agenda_item_id\n"
            "FROM gereiht\n"
            "WHERE rang <= 5 AND sechstel_gesamt > 0\n"
            "ORDER BY wahlperiode DESC, jahr DESC, politikfeld, rang;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "jahr", "meaning": "Kalenderjahr der Sitzung (protocols.date); mit der Wahlperiode bildet es den Zeitraum. Leer für Sitzungen ohne Datum.", "align": "text"},
            {"name": "politikfeld", "meaning": "Politikfeld des Tagesordnungspunkts (agenda_item_politikfelder); untagged für TOPs, die ganz oder in einem Abschnitt kein Politikfeld haben.", "align": "text"},
            {"name": "rang", "meaning": "Platz des TOPs unter denen dieses Politikfelds im Zeitraum, nach der Länge seiner Reden in Zeichen, 1 bis 5.", "align": "num"},
            {"name": "sitzung", "meaning": "Nummer der Sitzung (protocols.document_number).", "align": "text"},
            {"name": "datum", "meaning": "Tag der Sitzung (protocols.date).", "align": "text", "hidden": True},
            {"name": "position", "meaning": "Platz des TOPs in der Sitzung, ab 1 (agenda_items.item_index); bei einem unterbrochenen TOP der des ersten Abschnitts mit einer Rede, die hier zählt.", "align": "num", "hidden": True},
            {"name": "bezeichnung", "meaning": "Bezeichnung des TOPs im Protokoll (agenda_items.top_id), bei einem unterbrochenen TOP die seines ersten Abschnitts.", "align": "text"},
            {"name": "ueberschrift", "meaning": "Überschrift des TOPs im Protokoll (agenda_items.heading). Leer, wo das Protokoll keine druckt, meist bei Einzelplänen; bei einem unterbrochenen TOP die seines ersten Abschnitts.", "align": "text", "truncate": 90},
            {"name": "reden", "meaning": "Anzahl der Reden unter diesem TOP, die zu diesem Politikfeld zählen.", "align": "num"},
            {"name": "anteil_am_politikfeld_prozent", "meaning": (
                "Anteil des TOPs an den Zeichen aller Reden, die im Zeitraum zu diesem Politikfeld zählen, Prozent mit einer Nachkommastelle. "
                "Die Zeichen unter einem TOP mit mehreren Politikfeldern sind zu gleichen Teilen auf sie verteilt."
            ), "align": "num"},
            {"name": "tops_im_zeitraum", "meaning": "Anzahl aller TOPs dieses Politikfelds im Zeitraum, zu denen eine Rede gespeichert ist.", "align": "num", "hidden": True},
            {"name": "agenda_item_id", "meaning": "Schlüssel des TOPs (agenda_items.id); bei einem unterbrochenen TOP der des Abschnitts, den position nennt.", "align": "text", "hidden": True},
        ),
        "depends_on": None,
        "caveat": (
            "Die Liste nennt höchstens fünf TOPs je Politikfeld und Zeitraum; zusammen halten sie oft weniger als die Hälfte des Textes. "
            "Ein TOP mit mehreren Politikfeldern kann in mehreren Listen stehen. Bricht eine Protokolldatei vorzeitig ab, "
            "fehlen die letzten Debatten dieses Tages (r13-fehlende-reden)."
        ),
        "method": (
            "Zeiträume, Reden und Politikfelder sind die von r7-politikfelder-jahre, über alle Gruppen zusammen. "
            "Einen unterbrochenen und wieder aufgerufenen TOP druckt das Protokoll in mehreren Abschnitten; hier zählt er einmal, "
            "und jeder Abschnitt behält seine Politikfelder. Ein Abschnitt gehört zu einem früheren mit derselben Bezeichnung, wenn auch "
            "die Überschrift gleich ist; ohne Überschrift oder mit einer, die auf „(Fortsetzung der Aussprache)“ endet, zum letzten davor. Reihenfolge: "
            "Wahlperiode absteigend, dann Jahr absteigend, dann Politikfeld, dann rang; bei gleich vielen Zeichen steht die frühere Sitzung "
            "zuerst, dann der frühere Platz in der Sitzung."
        ),
    },
    {
        "id": "r13-fehlende-reden",
        "title": "Wie viele Reden fehlen, weil Protokolldateien vorzeitig abbrechen, je Jahr?",
        "excerpt": 10,
        "sql": (
            "WITH sitzung AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode, " + _year_sql("p.date") + " AS jahr,\n"
            "         p.xml_cut, p.xml_cut_unplaced_reden AS offen,\n"
            "         (SELECT COUNT(*) FROM unprinted_contributions u WHERE u.protocol_id = p.id AND u.kind = 'rede') AS fehlend\n"
            "  FROM protocols p\n"
            ")\n"
            "SELECT wahlperiode, jahr, COUNT(*) AS sitzungen, SUM(xml_cut) AS sitzungen_abgebrochen,\n"
            "       CASE WHEN SUM(xml_cut) > 0 AND SUM(xml_cut = 1 AND offen IS NOT NULL) = 0 THEN NULL\n"
            "            ELSE SUM(CASE WHEN xml_cut = 1 AND offen IS NOT NULL THEN fehlend ELSE 0 END) END AS reden_fehlend,\n"
            "       MAX(xml_cut = 1 AND (offen IS NULL OR offen > 0)) AS mindestens\n"
            "FROM sitzung\n"
            "GROUP BY wahlperiode, jahr\n"
            "ORDER BY wahlperiode DESC, jahr DESC;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": "Wahlperiode der Sitzungen: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            {"name": "jahr", "meaning": "Kalenderjahr der Sitzungen (protocols.date); mit der Wahlperiode bildet es den Zeitraum. Leer für Sitzungen ohne Datum.", "align": "text"},
            {"name": "sitzungen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums.", "align": "num"},
            {"name": "sitzungen_abgebrochen", "meaning": "Davon die, deren Protokolldatei vorzeitig abbricht (protocols.xml_cut = 1).", "align": "num"},
            {"name": "reden_fehlend", "meaning": (
                "Anzahl der Reden, die DIP für diese Sitzungen nach dem Abbruch nennt (unprinted_contributions mit kind = 'rede'). "
                "0, wenn keine Datei abbricht; leer, wenn DIP keine der abgebrochenen Sitzungen erfasst hat."
            ), "align": "num"},
            {"name": "mindestens", "meaning": (
                "1, wenn es mehr sein können: DIP hat eine der abgebrochenen Sitzungen noch nicht erfasst oder nennt Reden, die sich weder "
                "vor noch nach den Abbruch legen lassen (protocols.xml_cut_unplaced_reden). Sonst 0."
            ), "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Gezählt sind nur Reden. Reden, die nur zu Protokoll gegeben wurden, stehen in derselben Tabelle mit kind = 'zu_protokoll'. "
            "Reden, deren Text zurückgehalten ist, fehlen hier nicht: Sie stehen in withheld_units. Ausgeschlossene Sitzungen "
            "(coverage_exclusions) zählen nicht mit."
        ),
        "method": (
            "Eine Zeile je Kalenderjahr innerhalb einer Wahlperiode, wie in r7-politikfelder-jahre, auch für Zeiträume, denen nichts fehlt. "
            "Reihenfolge: Wahlperiode absteigend, dann Jahr absteigend."
        ),
    },
    {
        "id": "r14-begriffe-quartal",
        "title": "Wie oft fallen die Wörter eines Themas, je Zusammenschluss und Quartal?",
        "excerpt": 6,
        "sql": (
            "WITH rede AS (\n"
            "  SELECT s.id, " + wahlperiode_sql("p") + " AS wahlperiode,\n"
            "         " + _quarter_sql("p.date") + " AS quartal,\n"
            "         " + reden.GROUP_SQL + " AS fraktion, w.words\n"
            "  FROM " + reden.REDEN_SQL + "\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  JOIN speech_words w ON w.speech_id = s.id\n"
            "),\n"
            "gruppe AS (\n"
            "  SELECT wahlperiode, quartal, fraktion, COUNT(*) AS reden, SUM(words) AS woerter FROM rede GROUP BY 1, 2, 3\n"
            "),\n"
            "thema AS (\n"
            "  SELECT DISTINCT topic, label FROM term_patterns\n"
            "),\n"
            "zelle AS (\n"
            "  SELECT r.wahlperiode, r.quartal, r.fraktion, t.topic, SUM(t.hits) AS treffer, COUNT(DISTINCT r.id) AS reden\n"
            "  FROM term_mentions t\n"
            "  JOIN rede r ON r.id = t.speech_id\n"
            "  GROUP BY 1, 2, 3, 4\n"
            "),\n"
            "sitzung AS (\n"
            "  SELECT " + wahlperiode_sql("c") + " AS wahlperiode,\n"
            "         " + _quarter_sql("c.date") + " AS quartal,\n"
            "         c.excluded, p.xml_cut, c.words_stored, c.words_withheld\n"
            "  FROM sitting_coverage c\n"
            "  LEFT JOIN protocols p ON p.id = c.protocol_id\n"
            "),\n"
            "zeitraum AS (\n"
            "  SELECT DISTINCT wahlperiode, quartal FROM gruppe\n"
            "),\n"
            "periode AS (\n"
            "  SELECT z.wahlperiode, z.quartal, SUM(si.excluded = 0) AS sitzungen, SUM(si.xml_cut) AS abgebrochen,\n"
            "         SUM(si.excluded) AS ausgeschlossen, SUM(si.words_withheld) AS zurueckgehalten,\n"
            "         SUM(si.words_stored) + SUM(si.words_withheld) AS woerter\n"
            "  FROM zeitraum z\n"
            "  JOIN sitzung si ON si.wahlperiode = z.wahlperiode\n"
            "                 AND (si.quartal IS z.quartal OR (si.excluded = 1 AND si.quartal IS NULL))\n"
            "  GROUP BY 1, 2\n"
            "),\n"
            "reihe AS (\n"
            "  SELECT g.*, th.label AS thema, COALESCE(z.treffer, 0) AS treffer, COALESCE(z.reden, 0) AS reden_mit_treffer,\n"
            "         SUM(COALESCE(z.treffer, 0)) OVER je AS plenum_treffer, SUM(g.woerter) OVER je AS plenum_woerter\n"
            "  FROM gruppe g\n"
            "  CROSS JOIN thema th\n"
            "  LEFT JOIN zelle z ON z.wahlperiode = g.wahlperiode AND z.quartal IS g.quartal AND z.fraktion IS g.fraktion\n"
            "                   AND z.topic = th.topic\n"
            "  WINDOW je AS (PARTITION BY g.wahlperiode, g.quartal, th.topic)\n"
            ")\n"
            "SELECT r.wahlperiode, r.quartal, r.thema, r.fraktion, r.treffer,\n"
            "       ROUND(10000.0 * r.treffer / NULLIF(r.woerter, 0), 2) AS je_10000_woerter,\n"
            "       ROUND(10000.0 * r.plenum_treffer / NULLIF(r.plenum_woerter, 0), 2) AS plenum_je_10000_woerter,\n"
            "       r.reden_mit_treffer, r.reden AS reden_gruppe, r.woerter AS woerter_gruppe, r.woerter < " + str(TERM_MINIMUM_WORDS) + " AS wenig_text,\n"
            "       (100 * pe.zurueckgehalten > " + str(_WITHHELD_MAXIMUM_PERCENT) + " * pe.woerter OR pe.abgebrochen > 0 OR pe.ausgeschlossen > 0) AS duenn,\n"
            "       ROUND(100.0 * pe.zurueckgehalten / pe.woerter, 2) AS zurueckgehalten_prozent,\n"
            "       pe.abgebrochen AS sitzungen_abgebrochen, pe.ausgeschlossen AS sitzungen_ausgeschlossen, pe.sitzungen\n"
            "FROM reihe r\n"
            "JOIN periode pe ON pe.wahlperiode = r.wahlperiode AND pe.quartal IS r.quartal\n"
            "ORDER BY r.wahlperiode DESC, r.quartal DESC, r.thema, r.woerter DESC, r.fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "quartal", "meaning": "Quartal der Sitzung der Rede (protocols.date) als JJJJ-Qn; mit der Wahlperiode bildet es den Zeitraum der Zeile. Leer für Sitzungen ohne Datum.", "align": "text"},
            {"name": "thema", "meaning": "Name der Wörterliste (term_patterns.label). Welche Wörter sie zählt, steht in term_patterns.", "align": "text"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "treffer", "meaning": "Wie oft die Reden der Gruppe im Zeitraum ein Wort der Liste enthalten; jedes Vorkommen zählt.", "align": "num"},
            {"name": "je_10000_woerter", "meaning": "Treffer je 10.000 Wörter aller Reden der Gruppe im Zeitraum, zwei Nachkommastellen.", "align": "num"},
            {"name": "plenum_je_10000_woerter", "meaning": "Zum Vergleich: Treffer je 10.000 Wörter in den Reden aller Gruppen im Zeitraum.", "align": "num"},
            {"name": "reden_mit_treffer", "meaning": "Anzahl der Reden der Gruppe im Zeitraum mit mindestens einem Treffer.", "align": "num", "hidden": True},
            {"name": "reden_gruppe", "meaning": "Anzahl aller Reden der Gruppe im Zeitraum.", "align": "num", "hidden": True},
            {"name": "woerter_gruppe", "meaning": "Wörter aller Reden der Gruppe im Zeitraum (speech_words), durch Leerraum getrennt.", "align": "num", "hidden": True},
            {"name": "wenig_text", "meaning": "1, wenn woerter_gruppe unter " + f"{TERM_MINIMUM_WORDS:,}".replace(",", ".") + " liegt: Wenige Reden bestimmen dann den Wert. Sonst 0.", "align": "num"},
            {"name": "duenn", "meaning": (
                f"1, wenn der Zeitraum dünn belegt ist: mehr als {_WITHHELD_MAXIMUM_PERCENT} % der Wörter seiner Reden sind zurückgehalten "
                "(ungerundet verglichen), eine seiner Protokolldateien bricht vorzeitig ab oder eine seiner Sitzungen ist ausgeschlossen. Sonst 0."
            ), "align": "num"},
            {"name": "zurueckgehalten_prozent", "meaning": "Anteil der zurückgehaltenen an allen eigenen Wörtern der Reden des Zeitraums, gespeichert oder zurückgehalten (sitting_coverage), Prozent mit zwei Nachkommastellen.", "align": "num", "hidden": True},
            {"name": "sitzungen_abgebrochen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums, deren Protokolldatei vorzeitig abbricht (protocols.xml_cut = 1).", "align": "num", "hidden": True},
            {"name": "sitzungen_ausgeschlossen", "meaning": "Anzahl der ausgeschlossenen Sitzungen des Zeitraums (sitting_coverage.excluded = 1); eine ohne gültiges Datum zählt in jedem Quartal ihrer Wahlperiode.", "align": "num", "hidden": True},
            {"name": "sitzungen", "meaning": "Anzahl der gespeicherten Sitzungen des Zeitraums, ohne die ausgeschlossenen.", "align": "num", "hidden": True},
        ),
        "depends_on": None,
        "caveat": (
            "Gezählt sind Wörter, keine Haltungen: Wer ein Wort ablehnt, sagt es auch. Eine Liste erfasst nur, was in ihr steht, und die Seiten "
            "des Hauses nennen dieselbe Sache oft verschieden. Welches Wort den Wert trägt, zeigt term_mentions; ohne ein umstrittenes "
            "Wort zählt neu, wer es dort mit WHERE ausschließt."
        ),
        "method": (
            "Ein Wort ist eine Folge von Buchstaben und Ziffern, ein Bindestrich trennt, Groß- und Kleinschreibung zählt nicht. „CO 2“, wie es "
            "viele Protokolle bis Sommer 2019 drucken, zählt als „CO2“. Ein Muster ist ein "
            "ganzes Wort oder, mit Stern, ein Wortanfang; es trifft nie im Inneren eines Worts, und eine Ausnahme (term_patterns.excluded = 1) geht vor. "
            "Nur Reden zählen, keine Beiträge oder Zwischenrufe. Der Nenner zählt Wörter wie sitting_coverage, durch Leerraum getrennt. "
            "Der Zeitraum ist das Quartal innerhalb einer Wahlperiode; duenn gilt für ihn, nicht für die einzelne Gruppe. "
            "Eine Gruppe ohne Rede im Zeitraum hat keine Zeile, eine ohne Treffer hat 0. Reihenfolge: Wahlperiode absteigend, dann Quartal absteigend, "
            "dann Thema, dann Wörter der Gruppe absteigend, dann Gruppenname."
        ),
    },
    {
        "id": "r15-begriffe-debatten",
        "title": "In welchen Debatten sagt eine Gruppe die Wörter eines Themas am häufigsten?",
        "excerpt": 6,
        "sql": (
            "WITH thema AS (\n"
            "  SELECT DISTINCT topic, label FROM term_patterns\n"
            "),\n"
            + _TOP_SECTIONS_SQL +
            "summe AS (\n"
            "  SELECT ab.top_id, t.topic, " + reden.GROUP_SQL + " AS fraktion, MIN(ab.item_index) AS position, SUM(t.hits) AS treffer\n"
            "  FROM term_mentions t\n"
            "  JOIN " + reden.REDEN_SQL + " ON s.id = t.speech_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  JOIN abschnitt ab ON ab.id = s.agenda_item_id\n"
            "  GROUP BY 1, 2, 3\n"
            "),\n"
            "top AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode, " + _quarter_sql("p.date") + " AS quartal,\n"
            "         th.label AS thema, su.fraktion, p.document_number AS sitzung, p.date AS datum,\n"
            "         " + sitting_number_sql("p") + " AS nummer, su.position, ai.top_id AS bezeichnung,\n"
            "         ai.heading AS ueberschrift, beginn.id AS agenda_item_id, su.treffer\n"
            "  FROM summe su\n"
            "  JOIN thema th ON th.topic = su.topic\n"
            "  JOIN agenda_items ai ON ai.id = su.top_id\n"
            "  JOIN agenda_items beginn ON beginn.protocol_id = ai.protocol_id AND beginn.item_index = su.position\n"
            "  JOIN protocols p ON p.id = ai.protocol_id\n"
            "),\n"
            "gereiht AS (\n"
            "  SELECT *, ROW_NUMBER() OVER (PARTITION BY wahlperiode, quartal, thema, fraktion\n"
            "                               ORDER BY treffer DESC, datum, nummer, position) AS rang,\n"
            "         SUM(treffer) OVER je AS treffer_gesamt, COUNT(*) OVER je AS tops_mit_treffern\n"
            "  FROM top\n"
            "  WINDOW je AS (PARTITION BY wahlperiode, quartal, thema, fraktion)\n"
            ")\n"
            "SELECT wahlperiode, quartal, thema, fraktion, rang, sitzung, datum, position, bezeichnung, ueberschrift, treffer,\n"
            "       ROUND(100.0 * treffer / treffer_gesamt, 1) AS anteil_an_treffern_prozent, tops_mit_treffern, agenda_item_id\n"
            "FROM gereiht\n"
            "WHERE rang <= 3\n"
            "ORDER BY wahlperiode DESC, quartal DESC, thema, fraktion, rang;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": _WP_SPEECH_MEANING, "align": "num"},
            {"name": "quartal", "meaning": "Quartal der Sitzung (protocols.date) als JJJJ-Qn; mit der Wahlperiode bildet es den Zeitraum. Leer für Sitzungen ohne Datum.", "align": "text"},
            {"name": "thema", "meaning": "Name der Wörterliste (term_patterns.label).", "align": "text"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "rang", "meaning": "Platz des TOPs unter denen, in denen die Gruppe im Zeitraum Wörter des Themas sagt, nach Treffern, 1 bis 3.", "align": "num"},
            {"name": "sitzung", "meaning": "Nummer der Sitzung (protocols.document_number).", "align": "text"},
            {"name": "datum", "meaning": "Tag der Sitzung (protocols.date).", "align": "text", "hidden": True},
            {"name": "position", "meaning": "Platz des TOPs in der Sitzung, ab 1 (agenda_items.item_index); bei einem unterbrochenen TOP der des ersten Abschnitts, in dem die Gruppe ein Wort des Themas sagt.", "align": "num", "hidden": True},
            {"name": "bezeichnung", "meaning": "Bezeichnung des TOPs im Protokoll (agenda_items.top_id), bei einem unterbrochenen TOP die seines ersten Abschnitts.", "align": "text"},
            {"name": "ueberschrift", "meaning": "Überschrift des TOPs im Protokoll (agenda_items.heading). Leer, wo das Protokoll keine druckt; bei einem unterbrochenen TOP die seines ersten Abschnitts.", "align": "text", "truncate": 90},
            {"name": "treffer", "meaning": "Treffer in den Reden der Gruppe unter diesem TOP.", "align": "num"},
            {"name": "anteil_an_treffern_prozent", "meaning": "Anteil an allen Treffern der Gruppe zu diesem Thema im Zeitraum, Prozent mit einer Nachkommastelle.", "align": "num"},
            {"name": "tops_mit_treffern", "meaning": "Anzahl der TOPs, in denen die Gruppe im Zeitraum mindestens ein Wort des Themas sagt.", "align": "num", "hidden": True},
            {"name": "agenda_item_id", "meaning": "Kennung des TOPs (agenda_items.id); bei einem unterbrochenen TOP die des Abschnitts, den position nennt.", "align": "text", "hidden": True},
        ),
        "depends_on": None,
        "caveat": (
            "Eine lange Debatte steht eher oben als eine kurze: Gezählt sind Treffer, nicht ihr Anteil am Gesagten. Genannt sind Debatten, keine "
            "Redner. Alle Reden hinter einem Wert gibt term_mentions, verbunden mit speeches. Bricht eine Protokolldatei vorzeitig ab, "
            "fehlen die letzten Debatten dieses Tages (r13-fehlende-reden)."
        ),
        "method": (
            "Treffer und Gruppen wie in r14-begriffe-quartal. Die Abschnitte eines unterbrochenen TOPs zählen als eine Debatte, wie in "
            "r12-politikfelder-debatten. Bei gleich vielen Treffern steht die frühere Debatte zuerst. Reihenfolge: Wahlperiode absteigend, dann "
            "Quartal absteigend, dann Thema, dann Gruppenname, dann Rang."
        ),
    },
    {
        "id": "r16-begriffe-woerter",
        "title": "Welche Wörter eines Themas sagt eine Gruppe am häufigsten?",
        "excerpt": 10,
        "sql": (
            "WITH thema AS (\n"
            "  SELECT DISTINCT topic, label FROM term_patterns\n"
            "),\n"
            "rede AS (\n"
            "  SELECT s.id, " + wahlperiode_sql("p") + " AS wahlperiode, " + reden.GROUP_SQL + " AS fraktion, w.words\n"
            "  FROM " + reden.REDEN_SQL + "\n"
            "  JOIN protocols p ON p.id = s.protocol_id\n"
            "  JOIN mps m ON m.id = s.mp_id\n"
            "  LEFT JOIN parties pa ON pa.id = m.party_id\n"
            "  JOIN speech_words w ON w.speech_id = s.id\n"
            "),\n"
            "gruppe AS (\n"
            "  SELECT wahlperiode, fraktion, SUM(words) AS woerter FROM rede GROUP BY 1, 2\n"
            "),\n"
            "wort AS (\n"
            "  SELECT r.wahlperiode, t.topic, r.fraktion, t.word, SUM(t.hits) AS treffer\n"
            "  FROM term_mentions t\n"
            "  JOIN rede r ON r.id = t.speech_id\n"
            "  GROUP BY 1, 2, 3, 4\n"
            "),\n"
            "gereiht AS (\n"
            "  SELECT *, ROW_NUMBER() OVER (PARTITION BY wahlperiode, topic, fraktion ORDER BY treffer DESC, word) AS rang,\n"
            "         SUM(treffer) OVER je AS treffer_gesamt, COUNT(*) OVER je AS wortformen\n"
            "  FROM wort\n"
            "  WINDOW je AS (PARTITION BY wahlperiode, topic, fraktion)\n"
            ")\n"
            "SELECT w.wahlperiode, th.label AS thema, w.fraktion, w.rang, w.word AS wort, w.treffer,\n"
            "       ROUND(10000.0 * w.treffer / NULLIF(g.woerter, 0), 2) AS je_10000_woerter,\n"
            "       ROUND(100.0 * w.treffer / w.treffer_gesamt, 1) AS anteil_an_treffern_prozent, w.wortformen\n"
            "FROM gereiht w\n"
            "JOIN thema th ON th.topic = w.topic\n"
            "JOIN gruppe g ON g.wahlperiode = w.wahlperiode AND g.fraktion IS w.fraktion\n"
            "WHERE w.rang <= 10\n"
            "ORDER BY w.wahlperiode DESC, th.label, w.fraktion, w.rang;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": "Wahlperiode der Reden: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            {"name": "thema", "meaning": "Name der Wörterliste (term_patterns.label).", "align": "text"},
            {"name": "fraktion", "meaning": _SPEECH_GROUP_MEANING, "align": "text"},
            {"name": "rang", "meaning": "Platz des Worts unter denen des Themas, die die Gruppe sagt, nach Treffern, 1 bis 10.", "align": "num"},
            {"name": "wort", "meaning": "Die Wortform in Kleinbuchstaben (term_mentions.word). Beugungen sind eigene Wortformen: migrant und migranten.", "align": "text"},
            {"name": "treffer", "meaning": "Wie oft die Reden der Gruppe das Wort in dieser Wahlperiode enthalten.", "align": "num"},
            {"name": "je_10000_woerter", "meaning": "Treffer je 10.000 Wörter aller Reden der Gruppe in dieser Wahlperiode, zwei Nachkommastellen.", "align": "num"},
            {"name": "anteil_an_treffern_prozent", "meaning": "Anteil an allen Treffern der Gruppe zu diesem Thema, Prozent mit einer Nachkommastelle.", "align": "num"},
            {"name": "wortformen", "meaning": "Anzahl der verschiedenen Wortformen des Themas, die die Gruppe sagt.", "align": "num", "hidden": True},
        ),
        "cut_caveat": True,
        "depends_on": None,
        "caveat": (
            "Wer ein Wort sagt, stimmt ihm nicht zu: Ein Wort der Gegenseite kann oben stehen, weil eine Gruppe ihm widerspricht."
        ),
        "method": (
            "Treffer, Gruppen und Wörter wie in r14-begriffe-quartal, aber je Wahlperiode statt je Quartal. Bei gleich vielen Treffern "
            "steht das alphabetisch frühere Wort zuerst. Reihenfolge: Wahlperiode absteigend, dann Thema, dann Gruppenname, dann Rang."
        ),
    },
    {
        "id": "r17-beteiligung-sitzungen",
        "title": "Welcher Anteil jeder Fraktion gibt in einer Sitzung mindestens eine namentliche Stimme ab?",
        "excerpt": 10,
        "sql": (
            "WITH mitglied AS (\n"
            "  SELECT p.id AS sitzung_id, vm.party_id, mc.canonical_id, MAX(vm.vote <> 'absent') AS mit_stimme\n"
            "  FROM vote_members vm\n"
            "  JOIN mp_canonical mc ON mc.mp_id = vm.mp_id\n"
            "  JOIN votes v ON v.id = vm.vote_id\n"
            "  JOIN protocols p ON p.id = v.protocol_id\n"
            "  GROUP BY 1, 2, 3\n"
            "),\n"
            "abstimmung AS (\n"
            "  SELECT protocol_id AS sitzung_id, COUNT(*) AS abstimmungen FROM votes GROUP BY 1\n"
            "),\n"
            "gruppe AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode, " + sitting_number_sql("p") + " AS nummer,\n"
            "         p.document_number AS sitzung, p.date AS datum, pa.name AS fraktion, a.abstimmungen,\n"
            "         COUNT(*) AS mitglieder, SUM(m.mit_stimme) AS mit_stimme\n"
            "  FROM mitglied m\n"
            "  JOIN protocols p ON p.id = m.sitzung_id\n"
            "  JOIN parties pa ON pa.id = m.party_id\n"
            "  JOIN abstimmung a ON a.sitzung_id = m.sitzung_id\n"
            "  WHERE pa.name NOT IN ('fraktionslos', 'Unbekannt')\n"
            "  GROUP BY p.id, pa.id\n"
            ")\n"
            "SELECT wahlperiode, sitzung, datum, fraktion, abstimmungen, mitglieder, mit_stimme,\n"
            "       ROUND(100.0 * mit_stimme / mitglieder, 1) AS anteil_prozent,\n"
            "       ROUND(100.0 * SUM(mit_stimme) OVER letzte / SUM(mitglieder) OVER letzte, 1) AS schnitt_10_sitzungen_prozent\n"
            "FROM gruppe\n"
            "WINDOW letzte AS (PARTITION BY wahlperiode, fraktion ORDER BY nummer ROWS 9 PRECEDING)\n"
            "ORDER BY wahlperiode DESC, nummer DESC, fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": "Wahlperiode der Sitzung: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            {"name": "sitzung", "meaning": "Nummer der Sitzung (protocols.document_number).", "align": "text"},
            {"name": "datum", "meaning": "Datum der Sitzung (protocols.date).", "align": "text"},
            {"name": "fraktion", "meaning": "Fraktion oder Gruppe, für die die Stimmen zählen (vote_members.party_id).", "align": "text"},
            {"name": "abstimmungen", "meaning": "Anzahl der namentlichen Abstimmungen der Sitzung.", "align": "num"},
            {"name": "mitglieder", "meaning": "Mitglieder der Gruppe, die eine dieser Abstimmungen aufführt, jedes einmal.", "align": "num"},
            {"name": "mit_stimme", "meaning": "Davon die mit mindestens einer abgegebenen Stimme: Ja, Nein oder Enthaltung.", "align": "num"},
            {"name": "anteil_prozent", "meaning": "mit_stimme geteilt durch mitglieder, Prozent mit einer Nachkommastelle.", "align": "num"},
            {"name": "schnitt_10_sitzungen_prozent", "meaning": (
                "Dasselbe über diese und die bis zu neun vorigen Sitzungen mit namentlicher Abstimmung in derselben Wahlperiode: "
                "Summe der Mitglieder mit Stimme geteilt durch Summe der Mitglieder."
            ), "align": "num"},
        ),
        "depends_on": "votes",
        "caveat": (
            "Eine Stimme ist keine Anwesenheit: Wer keine abgab, kann im Saal gewesen sein, und wer eine abgab, danach gegangen. "
            "Sitzungen ohne namentliche Abstimmung haben keine Zeile, denn wer da war, hält das Protokoll nicht fest."
        ),
        "method": "Jede Person zählt je Sitzung und Gruppe einmal, auch wenn mehrere Datensätze zu ihr gehören (mp_canonical). Fraktionslose sind nicht aufgeführt. Reihenfolge: Wahlperiode und Sitzung absteigend, dann Gruppenname.",
    },
    {
        # The figures of puls.html (render_html.week_stats). The ISO week is that of
        # the week's Thursday, spelled out because SQLite knows %G and %V only since 3.46.
        "id": "r19-sitzungswochen",
        "title": "Wie viel wurde in jeder Sitzungswoche geredet?",
        "excerpt": 5,
        "sql": (
            "WITH RECURSIVE " + derive.ITEM_PARTS_CTE + ",\n"
            "rede AS (\n"
            "  SELECT s.protocol_id, COUNT(*) AS reden, SUM(s.char_count) AS zeichen FROM " + reden.REDEN_SQL + " GROUP BY s.protocol_id\n"
            "),\n"
            "punkt AS (\n"
            "  SELECT ai.protocol_id, COUNT(*) AS punkte\n"
            "  FROM item_parts ip JOIN agenda_items ai ON ai.id = ip.item_id\n"
            "  WHERE ip.part_id = ip.item_id GROUP BY ai.protocol_id\n"
            "),\n"
            "sitzung AS (\n"
            "  SELECT " + wahlperiode_sql("p") + " AS wahlperiode, p.document_number, date(p.date, '-3 days', 'weekday 4') AS donnerstag,\n"
            "         COALESCE(r.reden, 0) AS reden, COALESCE(pu.punkte, 0) AS punkte, COALESCE(r.zeichen, 0) AS zeichen,\n"
            "         " + sitting_number_sql("p") + " AS nummer\n"
            "  FROM protocols p LEFT JOIN rede r ON r.protocol_id = p.id LEFT JOIN punkt pu ON pu.protocol_id = p.id\n"
            "  WHERE p.date IS NOT NULL\n"
            ")\n"
            "SELECT wahlperiode, strftime('%Y', donnerstag) AS jahr,\n"
            "       (CAST(strftime('%j', donnerstag) AS INTEGER) - 1) / 7 + 1 AS kalenderwoche,\n"
            "       substr(MIN(printf('%09d', nummer) || document_number), 10) AS erste_sitzung,\n"
            "       substr(MAX(printf('%09d', nummer) || document_number), 10) AS letzte_sitzung,\n"
            "       COUNT(*) AS sitzungen, SUM(reden) AS reden, SUM(punkte) AS tagesordnungspunkte, SUM(zeichen) AS zeichen\n"
            "FROM sitzung\n"
            "GROUP BY wahlperiode, donnerstag\n"
            "ORDER BY wahlperiode DESC, donnerstag DESC;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": "Wahlperiode der Sitzungen: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            # Text, so the page prints the year without a thousands separator.
            {"name": "jahr", "meaning": "Jahr der Kalenderwoche nach ISO 8601. Um den Jahreswechsel kann es vom Jahr des Sitzungstags abweichen: Der 30.12.2024 liegt in Woche 1 des Jahres 2025.", "align": "text"},
            {"name": "kalenderwoche", "meaning": "Kalenderwoche nach ISO 8601 (Montag bis Sonntag), in der die Sitzungen lagen (protocols.date).", "align": "num"},
            {"name": "erste_sitzung", "meaning": "Plenarprotokollnummer der ersten Sitzung der Woche (kleinste Sitzungsnummer als Zahl).", "align": "text"},
            {"name": "letzte_sitzung", "meaning": "Plenarprotokollnummer der letzten Sitzung der Woche; bei nur einer Sitzung dieselbe wie erste_sitzung.", "align": "text"},
            {"name": "sitzungen", "meaning": "Anzahl der gespeicherten Sitzungen der Woche.", "align": "num"},
            {"name": "reden", "meaning": "Anzahl der Reden (speeches) dieser Sitzungen. Fragen, Antworten und andere Beiträge (contributions) sind keine Reden.", "align": "num"},
            {"name": "tagesordnungspunkte", "meaning": "Anzahl der Tagesordnungspunkte dieser Sitzungen, auch derer ohne Rede. Ein unterbrochener und später fortgesetzter Punkt zählt einmal je Sitzung.", "align": "num"},
            {"name": "zeichen", "meaning": "Summe von speeches.char_count dieser Reden; Zeichen, keine Zeit.", "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Jede Zeile zählt die ganze Kalenderwoche, wie der Kopf der Seite „Wochenübersicht“. Der „Wochenpuls“ dort zählt nur die gemeinsamen "
            "Wochentage, wenn die beiden verglichenen Wochen verschieden viele Sitzungen und mindestens einen gemeinsamen Sitzungstag haben. "
            "Der Datensatz enthält nur Sitzungen mit veröffentlichtem Protokoll: Die neueste Woche kann deshalb unvollständig sein. In einer "
            "älteren Woche fehlt eine Sitzung, die in coverage_exclusions steht. Endet eine Protokolldatei vor dem Ende ihrer Sitzung, fehlen "
            "auch die Zeichen der fehlenden Reden und die Tagesordnungspunkte, die erst danach aufgerufen wurden. Wochen haben verschieden viele Sitzungstage, und in einer Haushaltswoche stehen "
            "viele Einzelpläne auf der Tagesordnung."
        ),
        "cut_caveat": True,
        "method": (
            "Jahr und Woche sind die des Donnerstags derselben Kalenderwoche, wie es ISO 8601 festlegt; so läuft die Abfrage auch in älteren "
            "SQLite-Versionen. Das Protokoll druckt einen unterbrochenen Tagesordnungspunkt in mehreren Teilen. Als ein Punkt "
            "zählen die Teile einer Sitzung mit derselben Bezeichnung und derselben Überschrift, ebenso ein Teil ohne Überschrift oder "
            "mit „(Fortsetzung der Aussprache)“ und der letzte Punkt derselben Bezeichnung davor. Sitzungen ohne Datum fehlen. "
            "Eine Woche mit Sitzungen zweier Wahlperioden hätte zwei Zeilen, die „Wochenübersicht“ zeigt dann ihre Summe. Reihenfolge: Wahlperiode absteigend, "
            "dann die jüngste Woche zuerst."
        ),
    },
    {
        "id": "r21-reaktionen",
        "title": "Wie oft vermerkt das Protokoll Beifall, Lachen und Zurufe einer Fraktion oder Gruppe?",
        "excerpt": 8,
        "sql": (
            "WITH sitzung AS (\n"
            "  SELECT p.id, " + wahlperiode_sql("p") + " AS wahlperiode, p.date FROM protocols p\n"
            "  WHERE p.id IN (SELECT protocol_id FROM reaction_notes)\n"
            "),\n"
            "sitze AS (\n"
            "  SELECT si.id, si.wahlperiode, pa.name AS fraktion, ps.seats\n"
            "  FROM sitzung si\n"
            "  JOIN party_seats ps ON ps.wahlperiode = si.wahlperiode AND ps.valid_from <= si.date\n"
            "                     AND (ps.valid_until IS NULL OR si.date < ps.valid_until)\n"
            "  JOIN parties pa ON pa.id = ps.party_id\n"
            "  WHERE pa.name <> 'fraktionslos'\n"
            "),\n"
            "vermerk AS (\n"
            "  SELECT protocol_id, side,\n"
            "         SUM(CASE WHEN kind = 'beifall' THEN notes ELSE 0 END) AS beifall,\n"
            "         SUM(CASE WHEN kind = 'heiterkeit' THEN notes ELSE 0 END) AS heiterkeit,\n"
            "         SUM(CASE WHEN kind = 'lachen' THEN notes ELSE 0 END) AS lachen,\n"
            "         SUM(CASE WHEN kind = 'widerspruch' THEN notes ELSE 0 END) AS widerspruch,\n"
            "         SUM(CASE WHEN kind IN ('zuruf_mit_worten', 'zuruf_ohne_worte', 'zuruf_an_andere') THEN notes ELSE 0 END) AS zurufe\n"
            "  FROM reactions GROUP BY protocol_id, side\n"
            ")\n"
            "SELECT s.wahlperiode, s.fraktion, COUNT(*) AS sitzungen,\n"
            "       COALESCE(SUM(v.beifall), 0) AS beifall, COALESCE(SUM(v.heiterkeit), 0) AS heiterkeit,\n"
            "       COALESCE(SUM(v.lachen), 0) AS lachen, COALESCE(SUM(v.widerspruch), 0) AS widerspruch,\n"
            "       COALESCE(SUM(v.zurufe), 0) AS zurufe,\n"
            "       ROUND(1.0 * COALESCE(SUM(v.zurufe), 0) / COUNT(*), 1) AS zurufe_je_sitzung,\n"
            "       ROUND(100.0 * COALESCE(SUM(v.zurufe), 0) / SUM(s.seats), 1) AS zurufe_je_sitzung_und_100_sitze\n"
            "FROM sitze s\n"
            "LEFT JOIN vermerk v ON v.protocol_id = s.id AND v.side = s.fraktion\n"
            "GROUP BY s.wahlperiode, s.fraktion\n"
            "ORDER BY s.wahlperiode DESC, zurufe DESC, s.fraktion;"
        ),
        "columns": (
            {"name": "wahlperiode", "meaning": "Wahlperiode der Sitzungen: Präfix der Protokollnummer (protocols.document_number) als Zahl.", "align": "num"},
            {"name": "fraktion", "meaning": "Fraktion oder Gruppe, der das Protokoll die Reaktion zuschreibt (reactions.side).", "align": "text"},
            {"name": "sitzungen", "meaning": "Anzahl der Sitzungen mit Vermerken, an deren Tag die Fraktion oder Gruppe Sitze hatte.", "align": "num"},
            {"name": "beifall", "meaning": "Anzahl der Vermerke über Beifall, die sie nennen.", "align": "num"},
            {"name": "heiterkeit", "meaning": "Anzahl der Vermerke über Heiterkeit, die sie nennen.", "align": "num"},
            {"name": "lachen", "meaning": "Anzahl der Vermerke über Lachen, die sie nennen.", "align": "num"},
            {"name": "widerspruch", "meaning": "Anzahl der Vermerke über Widerspruch, die sie nennen.", "align": "num"},
            {"name": "zurufe", "meaning": "Anzahl der Vermerke über Zurufe, die sie nennen: mit und ohne gedruckten Wortlaut und an andere als die redende Person.", "align": "num"},
            {"name": "zurufe_je_sitzung", "meaning": "zurufe geteilt durch sitzungen, eine Nachkommastelle.", "align": "num"},
            {"name": "zurufe_je_sitzung_und_100_sitze", "meaning": "zurufe geteilt durch die Summe ihrer Sitze an den Tagen dieser Sitzungen (party_seats), mal 100, eine Nachkommastelle.", "align": "num"},
        ),
        "depends_on": None,
        "caveat": (
            "Gezählt sind Vermerke des Stenografischen Dienstes, nicht Personen: „Beifall bei der SPD“ ist ein Vermerk, ob zehn oder hundert klatschten. "
            "Ein Vermerk, der mehrere Fraktionen nennt, zählt bei jeder; die Zeilen lassen sich deshalb nicht addieren. Beifall ist nicht durch die Sitze "
            "geteilt, weil ein Vermerk für die ganze Fraktion steht. Die Zahlen sagen nicht, wem der Beifall oder der Zuruf galt. Endet eine Protokolldatei vor dem Ende ihrer Sitzung, fehlen die Vermerke danach. Ob der Stenografische "
            "Dienst über die Jahre gleich vermerkt, ist nicht geprüft; Vergleiche zwischen Wahlperioden sind deshalb unsicher."
        ),
        "cut_caveat": True,
        "method": (
            "Grundlage sind die Vermerke in Klammern in den Protokolldateien. Nicht gezählt sind Vermerke, die die Auswertung nicht versteht, und die in "
            "zurückgehaltenen Reden; reaction_notes sagt, wie viele das je Sitzung sind. Seiten ohne Fraktion oder Gruppe fehlen hier. Die Sitze eines "
            "Tages sind die party_seats-Zeilen derselben Wahlperiode, die ihn abdecken; eine Sitzung ohne Vermerk der Fraktion zählt im Nenner mit, und ein Vermerk an einem Tag ohne Sitze fehlt. "
            "Reihenfolge: Wahlperiode absteigend, dann Zurufe absteigend, dann Name."
        ),
    },
)
RECIPES_BY_ID = {recipe["id"]: recipe for recipe in RECIPES}


def stammdaten_stand_day(source: Mapping[str, Any]) -> str:
    """The Stand of the manifest's ``stammdaten`` as TT.MM.JJJJ (UTC)."""
    return f"{datetime.fromisoformat(source['stand']).astimezone(timezone.utc):%d.%m.%Y}"


def recipe_caveat(recipe: Mapping[str, Any], source: Mapping[str, Any] | None,
                  cut: Mapping[str, Any] | None = None) -> str | None:
    """The caveat a recipe is published with. A recipe with seat figures adds
    the MdB-Stammdaten's Stand and that later sittings carry the composition at
    the Stand forward (C1 D6 (a)), or that it has no seats without the file. One
    that counts Reden adds how many the cut Protokoll files leave out. The
    export writes it to the manifest and DATA.md, and the Daten page builds it
    here from the manifest's ``stammdaten`` and ``coverage.cut_protocols``, so
    the two never disagree."""
    caveat = recipe.get("caveat")
    if recipe.get("cut_caveat"):
        caveat = " ".join(part for part in (caveat, _cut_size_sentence(cut)) if part) or None
    if not recipe.get("seat_caveat"):
        return caveat
    if source:
        seats = (f"Sitzanteile aus den MdB-Stammdaten, Stand {stammdaten_stand_day(source)}: Spätere Wechsel "
                 "fehlen dort, daher gilt für spätere Sitzungstage die Zusammensetzung am Stand.")
    else:
        seats = "sitzanteil_prozent ist leer: keine MdB-Stammdaten geladen."
    return " ".join(part for part in (caveat, seats) if part)


_NUMBER_WORDS = ("null", "eine", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn", "zwanzig")


def recipe_count_word() -> str:
    """``len(RECIPES)`` as the German word the Daten page and landing text use."""
    count = len(RECIPES)
    return _NUMBER_WORDS[count] if count < len(_NUMBER_WORDS) else str(count)


def _cut_size_sentence(cut: Mapping[str, Any] | None) -> str | None:
    """How many Reden a count leaves out because Protokoll files are cut, per
    Wahlperiode, from ``coverage.cut_protocols``; None when no file is cut. The
    share needs an exact count, so a floor names the number alone."""
    known, open_ = [], []
    for row in (cut or {}).get("by_wahlperiode") or []:
        where = f"in der {row['wp']}."
        if row["unindexed"] == row["sittings"]:
            open_.append(where)
        elif row["unindexed"] or row["unplaced_reden"]:
            known.append(f"mindestens {start_guide.number(row['reden'], 'de')} {where}")
        else:
            groups = [group for group in cut["by_zusammenschluss"] if group["wp"] == row["wp"]]
            total = sum(group["reden_stored"] + group["reden_missing"] for group in groups)
            known.append(f"{start_guide.number(row['reden'], 'de')} von {start_guide.number(total, 'de')} "
                         f"({share_de(row['reden'], total)}) {where}")
    if not known and not open_:
        return None
    def listed(items: list[str]) -> str:
        return " und ".join(part for part in (", ".join(items[:-1]), items[-1]) if part) + " Wahlperiode"

    parts = [f"laut DIP {listed(known)}"] if known else []
    parts += [f"wie viele {listed(open_)}, hat DIP noch nicht erfasst"] if open_ else []
    return (f"Es fehlen Reden, weil Protokolldateien vor dem Ende ihrer Sitzung enden: {'; '.join(parts)}. Wie viele es je "
            "Fraktion oder Gruppe sind, steht für jede Wahlperiode, deren Zahl feststeht, in DATA.md unter „Abgebrochene "
            "Protokolldateien“.")
