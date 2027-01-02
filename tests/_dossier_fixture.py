"""One Sitzung with everything a Dossier can show, for the tests of its page and of its content check."""
from __future__ import annotations

from typing import Any

import _support  # noqa: F401  diff-guard-ok: imported for its side effect, scripts/ on sys.path
import render_html
from render.pages import dossier as dossier_page

PDF = "https://dserver.bundestag.de/btp/21/21005.pdf"
LONG = [
    {"klasse": "T_NaS", "text": "\ta)\tErste Beratung des von der Bundesregierung eingebrachten Entwurfs eines"},
    {"klasse": "T_fett", "text": "\t\tGesetzes zur Anpassung des Waldes"},
    {"klasse": "T_Drs", "text": "\t\tDrucksache 21/100"},
    {"klasse": "T_NaS", "text": "\tb)\tBeratung des Antrags der Fraktion der SPD"},
    {"klasse": "T_fett", "text": "\t\tWiesen schützen, Wälder nutzen"},
    {"klasse": "T_Drs", "text": "\t\tDrucksache 21/101"},
]


def speaker(name: str, fraktion: str | None = "SPD", role: str | None = None) -> dict[str, Any]:
    first, last = name.rsplit(" ", 1)
    return {"display_name": name, "first_name": first, "last_name": last, **({"fraktion": fraktion} if fraktion else {}), **({"role": role} if role else {})}


def rede(number: int, sequence: int, name: str, *lines: str, fraktion: str | None = "SPD", role: str | None = None, page: int = 101, quadrant: str = "B") -> dict[str, Any]:
    lines = lines or (f"Erster Absatz von {name}.", f"Zweiter Absatz von {name}.")
    return {"rede_id": f"ID{number}", "sequence": sequence, "speaker": speaker(name, fraktion, role), "source_page": {"page": page, "quadrant": quadrant},
            "paragraphs": list(lines), "text": "\n".join(lines), "paragraph_count": len(lines), "char_count": sum(map(len, lines))}


def beitrag(kind: str, rede_id: str, sequence: int, name: str, *lines: str, parent: str | None = None, fraktion: str | None = "AfD",
            role: str | None = None, page: int = 102) -> dict[str, Any]:
    lines = lines or (f"Beitrag von {name}.",)
    return {"kind": kind, "rede_id": rede_id, "sequence": sequence, "parent_rede_id": parent, "speaker": speaker(name, fraktion, role),
            "source_page": {"page": page}, "paragraphs": list(lines), "text": "\n".join(lines), "char_count": sum(map(len, lines))}


def vote(number: str = "1001", **changes: Any) -> dict[str, Any]:
    return {
        "id": number, "date": "2025-06-05", "topic": "Wald", "title": "Gesetz zur Anpassung des Waldes", "description": "Gesetzentwurf",
        "detail_url": f"https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id={number}", "document_numbers": ["21/100"],
        "total": {"yes": 2, "no": 1, "abstain": 1, "absent": 1},
        "fractions": [
            {"name": "SPD", "counts": {"yes": 0, "no": 1, "abstain": 0, "absent": 0}, "total": 1, "leading_vote": "no"},
            {"name": "CDU/CSU", "counts": {"yes": 2, "no": 0, "abstain": 1, "absent": 1}, "total": 4, "leading_vote": "yes"},
        ],
        "members": [
            {"name": "Acker, Ada", "faction": "CDU/CSU", "vote": "yes"}, {"name": "Berg, Bodo", "faction": "CDU/CSU", "vote": "yes"},
            {"name": "Cron, Carla", "faction": "CDU/CSU", "vote": "abstain"}, {"name": "Dorn, Dirk", "faction": "CDU/CSU", "vote": "absent"},
            {"name": "Erle, Edda", "faction": "SPD", "vote": "no"},
        ],
        **changes,
    }


def item(index: int, label: str, heading: str | None, **parts: Any) -> dict[str, Any]:
    return {"index": index, "top_id": label, "heading": heading, "xml_speech_count": len(parts.get("xml_speakers") or []), **parts}


def sitting(**changes: Any) -> dict[str, Any]:
    """Item 1 has the long heading, 21 Drucksachen, a vote and every kind of Beitrag around three Reden; items 2 and 4
    are one interrupted Tagesordnungspunkt; item 3 has nothing."""
    debate = item(
        1, "Tagesordnungspunkt 1", " ".join(line["text"].strip().replace("\t", " ") for line in LONG if line["klasse"] != "T_Drs"),
        heading_paragraphs=LONG, page_range={"start": {"page": 101, "quadrant": "A"}, "end": {"page": 110, "quadrant": "D"}},
        xml_drucksachen=[{"dokumentnummer": f"21/{100 + n}", "url": f"https://dserver.bundestag.de/btd/21/001/21001{n:02d}.pdf" if n < 15 else None} for n in range(21)],
        xml_speakers=[rede(1, 1, "Otto Wiese"), rede(4, 4, "Nina Tann", fraktion="CDU/CSU", page=104, quadrant="A"),
                      rede(7, 7, "Eva Wald", fraktion=None, role="Bundesministerin für Wald", page=107, quadrant="C")],
        xml_contributions=[
            beitrag("kurzintervention", "ID2", 2, "Karl Kurz", parent="ID1"), beitrag("erwiderung", "ID3", 3, "Otto Wiese", parent="ID1", fraktion="SPD"),
            beitrag("kurzintervention", "ID5", 5, "Lena Lang", parent="ID1", page=105),
            beitrag("ansprache", "ID6", 6, "Gast Redner", fraktion=None, role="Präsident des Senats", page=106),
            beitrag("zwischenfrage", "nested:ID1:3", 8, "Frida Frage", parent="ID1", page=101),
            beitrag("zwischenfrage", "nested:ID1:5", 9, "Frank Nachfrage", parent="ID1", page=101),
        ],
        xml_withheld=[{"rede_id": "ID9", "sequence": 9, "reason": "reviewed", "reason_detail": "Test", "would_be": "speech", "source_page": None,
                       "speaker": {"display_name": "Ida Igel", "fraktion": "SPD"}, "char_count": 5, "word_count": 1, "nested_word_count": 0, "text": "Text.", "nested_turns": []}],
        votes=[vote()],
    )
    return {
        "protocol": {"id": "5005", "dokumentnummer": "21/5", "datum": "2025-06-05", "verteildatum": "2025-06-10", "titel": "Protokoll der 5. Sitzung des 21. Deutschen Bundestages",
                     "pdf_url": PDF, "xml_url": "https://dserver.bundestag.de/btp/21/21005.xml"},
        "warnings": ["Zwei Punkte fehlen."],
        "agenda_items": [
            debate,
            item(2, "Tagesordnungspunkt 2", "Beratung des Antrags der Fraktion der AfD Moore trockenlegen", xml_speakers=[rede(21, 1, "Paul Moor", fraktion="AfD", page=111)]),
            item(3, "Zusatzpunkt 1", "Aktuelle Stunde"),
            item(4, "Tagesordnungspunkt 2", None, xml_speakers=[rede(41, 1, "Rita Ried", fraktion="BÜNDNIS 90/DIE GRÜNEN", page=115), rede(42, 2, "Sven Sumpf", fraktion="fraktionslos", page=116)]),
        ],
        "xml_contributions": [beitrag("zu_protokoll", "ID90", 1, "Zoe Zettel", fraktion="SPD", page=120)],
        **changes,
    }


def listed_cards(one: dict[str, Any], protocol: dict[str, Any]) -> str:
    """The card of every Beitrag of ``one``, whether the page lists it or puts it into a Rede."""
    return dossier_page.render_contribution_details(dossier_page.Beitraege(one, protocol, None), one["xml_contributions"])


def spoken(one: dict[str, Any], protocol: dict[str, Any] | None = None) -> tuple[str, str]:
    """The list of speakers and the Reden of ``one``."""
    parts = dossier_page.places(one), render_html.item_stats(one, protocol), dossier_page.Beitraege(one, protocol or {}, None)
    return dossier_page.render_speakers(*parts), dossier_page.render_speech_details(*parts)
