"""Rows of recipes r7, r12 and r13 for tests of the Politikfelder analysis, written by hand.

``r7_rows`` takes the periods and the shares in tenths of a percent, so a test
states every figure it later reads from a page.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


def r7_rows(
    periods: Sequence[Mapping[str, Any]],
    shares: Mapping[str, Mapping[str | None, Sequence[tuple[float, int] | None]]],
    plenary: Mapping[str, Sequence[float]],
) -> list[dict[str, Any]]:
    """``shares[politikfeld][group]`` holds one (split share, Reden of the group in
    the period) per period, None where the group has no Rede and r7 no row.
    ``plenary[politikfeld]`` is the plenary's split share per period."""
    rows = []
    for index, period in enumerate(periods):
        for politikfeld, groups in shares.items():
            for group, values in groups.items():
                if values[index] is None:
                    continue
                share, reden = values[index]
                rows.append({
                    "wahlperiode": period["wahlperiode"], "jahr": period["jahr"], "fraktion": group, "politikfeld": politikfeld,
                    "reden": round(reden * share / 100), "anteil_zeichen_geteilt_prozent": share,
                    "plenum_zeichen_geteilt_prozent": plenary[politikfeld][index], "reden_gruppe": reden,
                    "duenn": int(bool(period.get("abgebrochen") or period.get("ausgeschlossen") or period.get("zurueckgehalten", 0) > 2)),
                    "zurueckgehalten_prozent": period.get("zurueckgehalten", 0.0),
                    "sitzungen_abgebrochen": period.get("abgebrochen", 0),
                    "sitzungen_ausgeschlossen": period.get("ausgeschlossen", 0),
                    "sitzungen": period.get("sitzungen", 60),
                })
    # r7 gives the newest period first; a reader of its rows must not rely on the order here.
    return list(reversed(rows))


def period(wahlperiode: int, jahr: int | None, **marks: Any) -> dict[str, Any]:
    return {"wahlperiode": wahlperiode, "jahr": jahr, **marks}


#: Six periods over two Wahlperioden: a full one, a cut one, a short one at the
#: end of WP 20, a short one at the start of WP 21, then two full ones.
PERIODS = (
    period(20, 2023),
    period(20, 2024, abgebrochen=3),
    period(20, 2025, sitzungen=6),
    period(21, 2025, sitzungen=7, ausgeschlossen=1),
    period(21, 2026),
    period(21, 2027),
)
SPD = ((11.0, 900), (12.0, 910), (0.5, 60), (9.0, 70), (10.4, 800), (10.0, 820))
#: Left the Bundestag after WP 20.
FDP = ((10.0, 700), (15.0, 690), (1.0, 40), None, None, None)
#: Speaks rarely: 99 Reden in 2026, 100 in 2027.
BSW = (None, None, None, None, (20.0, 99), (0.0, 100))
REGIERUNG = ((14.0, 280), (10.0, 270), (2.0, 20), (3.0, 15), (12.0, 230), (11.0, 240))
FRAKTIONSLOS = (None, (30.0, 170), None, None, None, None)
PLENARY = (11.0, 12.5, 0.8, 7.7, 10.4, 9.9)


def rows() -> list[dict[str, Any]]:
    groups = {"SPD": SPD, "FDP": FDP, "Gruppe BSW": BSW, "Bundesregierung": REGIERUNG, "fraktionslos": FRAKTIONSLOS}
    rest = {name: [None if value is None else (round(100 - value[0], 1), value[1]) for value in values] for name, values in groups.items()}
    return r7_rows(PERIODS, {"Energie & Klima": groups, "untagged": rest},
                   {"Energie & Klima": PLENARY, "untagged": [round(100 - share, 1) for share in PLENARY]})


def r12_row(politikfeld: str, wahlperiode: int, jahr: int | None, rang: int, sitzung: str, position: int, **values: Any) -> dict[str, Any]:
    """One row of recipe r12: a Tagesordnungspunkt among the largest of its Politikfeld and period."""
    return {"politikfeld": politikfeld, "wahlperiode": wahlperiode, "jahr": jahr, "rang": rang, "sitzung": sitzung,
            "datum": f"{jahr}-05-08" if jahr else None, "position": position, "bezeichnung": f"Tagesordnungspunkt {position}",
            "ueberschrift": None, "reden": 12, "anteil_am_politikfeld_prozent": 5.0, "tops_im_zeitraum": 38, "agenda_item_id": f"{sitzung}#{position}", **values}


def r13_row(wahlperiode: int, jahr: int | None, fehlend: int | None, *, mindestens: int = 0) -> dict[str, Any]:
    """One row of recipe r13: what the protocol files of a period lack."""
    return {"wahlperiode": wahlperiode, "jahr": jahr, "reden_fehlend": fehlend, "mindestens": mindestens}
