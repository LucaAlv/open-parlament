"""puls.html, "Aktuell": the last Sitzungswoche. The newest vote, its Tagesordnungspunkte by
Reden, its Sitzungen, and the comparison with the Sitzungswoche before. Design:
docs/plans/aktuell-restyle.md. The rows come from render_html (week_stats, week_topic_rows,
topic_identity), the figures from the store (``stored_report.sittings``, ``features.votes``).
Nothing but the line on the next planned Sitzungswoche depends on ``today``."""
from __future__ import annotations

import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import derive
import politikfelder
import render_html as pulse_html
import sitting_coverage
import sitzungskalender
import weekly
from features import Selection, publication_selection
from features.votes import SittingVoteCount
from render_html import format_count, format_percent, percent

from .. import arrival, shell
from ..common import dossier_href, entry_protocol, resolve_today
from ..components.lists import Bullets, Row, fraktion_counts, prose, rows, share_line, tag_list
from ..components.provenance import gap
from ..components.tables import Column, data_table
from ..markup import Html, Template, Url, href, join

#: How many returning Vorgänge the comparison lists before it stops.
RETURNING_LIMIT = 5
#: How many weeks the coverage line under "Reden je Woche" names before "und N weitere".
COVERAGE_WEEKS_SHOWN = 5

TITLE = "open-parlament · Aktuell"
DATA_NOTE = "Das XML-Protokoll gilt als maßgeblich."
#: DESIGN.md "Aktuell never promises today": the one sentence on the delay.
DELAY_NOTE = (
    "Eine Sitzung erscheint hier, wenn ihre Sitzungswoche abgeschlossen und das Protokoll veröffentlicht ist, "
    "üblicherweise bis zu 6 Tage danach."
)

_NOTE = Template("text", '<p class="note">{text}</p>')
_LINK = Template("target label", '<a href="{target}">{label}</a>')
_TIME = Template("iso day", '<time datetime="{iso}">{day}</time>')
_SECTION = Template("anchor title body", '<section class="stack" id="{anchor}" data-component="section"><h2>{title}</h2>{body}</section>')
_BLOCK = Template("title body", '<section class="stack"><h3>{title}</h3>{body}</section>')
_PAIR = Template("blocks", '<div class="pair">{blocks}</div>')
_GROUP = Template("blocks", '<div class="stack">{blocks}</div>')
_MORE = Template("target count", '<a href="{target}">und {count} weitere</a>')


def _notes(*texts: str | Html) -> Html:
    return join(_NOTE.render(text=text) for text in texts if text)


def _day(iso: Any) -> Html:
    return _TIME.render(iso=str(iso)[:10], day=pulse_html.format_date(iso))


def _top(page_path: Any, index: Any) -> Url:
    return href(f"protocols/{Path(page_path).name}#top-{index}")


def select_pulse_week(
    entries: list[dict[str, Any]],
    week: tuple[int, int] | None = None,
) -> tuple[tuple[int, int] | None, dict[tuple[int, int], list[dict[str, Any]]]]:
    """The sitting week puls.html shows: `week` if given, else the newest dated week.

    Raises ValueError, listing the available weeks, when `week` is not in the
    archive - callers check this before any output is written.
    """
    weeks = pulse_html.group_entries_by_week(entries)
    return weekly.select_week(weeks, week), weeks


def sitting_label(entry: dict[str, Any]) -> str:
    """"21/84", or the page stem when the DIP record has no dokumentnummer."""
    return pulse_html.sitting_number(entry)


# ---------------------------------------------------------------------------
# The week: heading, facts, delay
# ---------------------------------------------------------------------------


def week_heading(week: weekly.Week, *, is_newest: bool) -> str:
    """The period the page shows. ``is_newest`` is False for a week chosen with --week while a newer
    one has a Dossier; "Letzte Sitzungswoche" would be false for it."""
    return f"{'Letzte' if is_newest else 'Ausgewählte'} Sitzungswoche: {weekly.week_label(week)}"


def week_facts(
    stats: dict[str, Any],
    newest: dict[str, Any],
    week: weekly.Week,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
) -> Html:
    """What the week holds. Nothing in it depends on the build date: the page is read later than it is
    built. Its count of Sitzungen names those ``coverage`` misses. The last Protokoll carries DIP's
    distribution date, else the date of its Sitzung, else its number alone."""
    protocol = entry_protocol(newest)
    parts: list[str | Html] = [
        f"{format_count(stats['speech_count'], 'Rede', 'Reden')} in "
        f"{format_count(stats['top_count'], 'Tagesordnungspunkt', 'Tagesordnungspunkten')} · "
        f"{coverage.week(week).sittings(stats['sitting_count'])}, letztes Protokoll {sitting_label(newest)}"
    ]
    if pulse_html.format_date(protocol.get("verteildatum")):
        parts += [" verteilt am ", _day(protocol["verteildatum"])]
    elif pulse_html.format_date(protocol.get("datum")):
        parts += [" vom ", _day(protocol["datum"])]
    return join((*parts, "."))



def votes_sentence(
    week: weekly.Week, counts: Sequence[SittingVoteCount], *, searched: bool, all_sittings: bool,
) -> str:
    """How many roll-call votes the week had, counted by vote id across its Sitzungen. "Keine" needs a
    finished search for votes in each (``searched``). Without every Sitzung of the week
    (``all_sittings``) the sentence speaks of those with a Dossier, because a missing one need not
    come: it can be excluded for good, or the store has no list to compare with. It then says what is
    recorded and not what there was, because the demo's one Sitzung (21/84) lacks a vote it had."""
    label = weekly.week_label(week)
    count = len(frozenset().union(*(votes.vote_ids for votes in counts)))
    found = (
        f"In {label} gab es {format_count(count, 'namentliche Abstimmung', 'namentliche Abstimmungen')} in "
        f"{format_count(sum(votes.top_count for votes in counts), 'Tagesordnungspunkt', 'Tagesordnungspunkten')}."
    )
    if searched and all_sittings:
        return found if count else f"In {label} gab es keine namentliche Abstimmung."
    if searched:
        return f"{found} {sitting_coverage.COUNTED_SENTENCE}" if count else f"Für die Sitzungen mit Dossier aus {label} ist keine namentliche Abstimmung verzeichnet."
    return f"{found if count else ''} Die Abstimmungen aus {label} sind noch nicht vollständig abgerufen.".strip()


# ---------------------------------------------------------------------------
# Meiste Reden
# ---------------------------------------------------------------------------


def _speakers(counts: Mapping[str, int], seat_order: Sequence[str]) -> list[tuple[str, int]]:
    """Who spoke, in the one order every page uses: the Zusammenschlüsse by their seats, then any the
    seats do not name by count, then the roles outside (Bundesregierung, Bundesrat, fraktionslos)."""
    places = {name: place for place, name in enumerate(seat_order)}
    outside = {name: place for place, name in enumerate(pulse_html.SHARE_ROWS_OUTSIDE)}
    return sorted(counts.items(), key=lambda pair: (
        pair[0] in outside, outside.get(pair[0], 0), places.get(pair[0], len(places)), -pair[1], pair[0]))


def _trace(row: dict[str, Any], week: weekly.Week) -> Html | None:
    """When the week's Vorgang was on the agenda first."""
    if not row["trace"]:
        return None
    first = row["trace"]["first"]
    earlier: str | Html = f"{first['vorgangsposition']} in {first['label']}" if first.get("vorgangsposition") else first["label"]
    if first.get("after_cut"):
        # Called after an earlier sitting's cut (ADR 0006): DIP's record names it, and the dossier holds no
        # Tagesordnungspunkt for it, so the link stands on the cut and goes to its section.
        cut: str | Html = f"nach dem Abbruch der Protokolldatei von Sitzung {first['sitting']}"
        if first.get("page_path"):
            cut = _LINK.render(target=href(f"protocols/{Path(first['page_path']).name}#cut-gap-title"), label=cut)
        earlier = join((earlier, " (laut DIP, ", cut, ")"))
    elif first.get("page_path"):
        earlier = _LINK.render(target=_top(first["page_path"], first["index"]), label=earlier)
    current = row["trace"]["current_position"]
    now = f"{current} in {weekly.week_label(week)}" if current else weekly.week_label(week)
    return join(("Fortgesetzt: ", earlier, f" → {now}"))


def topic(row: dict[str, Any], position: int, *, week: weekly.Week, total: int, seat_order: Sequence[str]) -> Row:
    """One Tagesordnungspunkt: what it was, how much of the week it took, who spoke.

    Motions of equal weight have no title that leads (D16, docs/designs/puls-wochenradar.md): the kind of
    the group is the heading, and every title stands below it alike, so DIP's order promotes none."""
    identity = row["identity"]
    target = href(f"{row['dossier_href']}#top-{row['index']}")
    label, place = pulse_html.type_label(identity), derive.clean_text(row["top_id"])
    cap = pulse_html.RADAR_SIBLINGS
    titles = list(identity["titles"])
    more: list[Html] = []
    if len(titles if identity["equal_weight"] else titles[1:]) > cap:
        more = [_MORE.render(target=target, count=len(titles) - cap - (not identity["equal_weight"]))]
    if identity["equal_weight"]:
        title, kind = label, place
        group = prose([Bullets([*titles[:cap], *more])])
    else:
        title, kind = identity["lead_title"] or "", " · ".join(part for part in (label, place) if part)
        siblings = [name for name in titles if name != identity["lead_title"]]
        group = _notes(join(("mit: ", join((*siblings[:cap], *more), " · ")))) if siblings else join(())
    tags = [tag for tag in row.get("politikfelder") or [] if tag != politikfelder.UNTAGGED]
    return Row(
        date=str(row["datum"])[:10],
        title=title,
        target=target,
        details=_GROUP.render(blocks=join((
            _notes(kind),
            group,
            share_line(format_count(row["speech_count"], "Rede", "Reden"), row["speech_count"], total, f"{format_percent(row['share'])} der Woche"),
            fraktion_counts(_speakers(row["party_counts"], seat_order)),
            tag_list("Politikfelder" if len(tags) > 1 else "Politikfeld", tags) if tags else "",
            _notes(
                _trace(row, week) or "",
                _LINK.render(target=href("bundestag.html#abstimmen"), label="namentlich abgestimmt") if row["has_votes"] else "",
            ),
        ))),
        data={"id": f"thema-{position}"},
    )


def also_line(radar: dict[str, Any]) -> Html | None:
    """The week's Tagesordnungspunkte without a row: question formats, which are no topic, and the rest."""
    formats = []
    for item in radar["formats"]:
        place = ", ".join(part for part in (pulse_html.format_sitting_date(item["datum"]), derive.clean_text(item["top_id"])) if part)
        counts = pulse_html.format_question_counts(item["speech_count"], item["contribution_counts"])
        share = f" · {format_percent(item['share'])}" if item["speech_count"] else ""
        formats.append(join((_LINK.render(target=href(item["href"]), label=item["heading"]), f" · {counts}{share} ({place})")))
    remaining: Html | None = None
    if radar["remaining"]:
        total = sum(count for _document, _page, count in radar["remaining"])
        sittings = join((
            join((_LINK.render(target=href(f"protocols/{Path(page_path).name}"), label=document), f" ({count})"))
            for document, page_path, count in radar["remaining"]
        ), " · ")
        remaining = join((f"Weitere {total} Tagesordnungspunkte: " if total != 1 else "1 weiterer Tagesordnungspunkt: ", sittings))
    if formats:
        return join(("Außerdem, nicht als Thema gerankt: ", join((*formats, *([remaining] if remaining else [])), " · ")))
    return remaining


def topics_section(
    radar: dict[str, Any], stats: dict[str, Any], *, week: weekly.Week, seat_order: Sequence[str], cut_notes: Sequence[str] = (),
) -> Html:
    """``cut_notes``: what cut Protokolle leave out of the rows; nothing where no row stands."""
    total = int(stats["speech_count"])
    also = also_line(radar) or ""
    if not total:
        # A week of Fragestunden only has no Reden but still has its questions and answers.
        note = "In dieser Woche wurden keine Reden extrahiert"
        note += ", nur Fragen und Antworten aus Frageformaten." if radar["formats"] else "."
        body = _notes(note, also)
    else:
        method = f"Die Tagesordnungspunkte mit den meisten Reden der Woche. Anteil an allen {format_count(total, 'Rede', 'Reden')}"
        if radar["formats"]:
            biggest = max(radar["formats"], key=lambda item: item["speech_count"] + sum(item["contribution_counts"].values()))
            counts = pulse_html.format_question_counts(biggest["speech_count"], biggest["contribution_counts"])
            method += (
                f"; Frageformate wie die {biggest['heading']} ({counts}) werden nicht als Thema gerankt, "
                "und ihre Fragen und Antworten sind keine Reden"
            )
        # The rows first: what they leave out and how they count stands below them.
        listed = rows(topic(row, position, week=week, total=total, seat_order=seat_order) for position, row in enumerate(radar["rows"], start=1))
        body = join((listed if radar["rows"] else "", _notes(f"{method}.", *(cut_notes if radar["rows"] else ()), also)))
    return _SECTION.render(anchor="themen", title="Meiste Reden", body=body)


# ---------------------------------------------------------------------------
# Sitzungen
# ---------------------------------------------------------------------------


def sittings_section(
    entries: Sequence[dict[str, Any]], stats: dict[str, Any], votes: Mapping[str, SittingVoteCount], notes: Iterable[str | Html],
) -> Html:
    """The week's Sitzungen, newest first. ``stats["sittings"]`` stands in the order of ``entries``."""
    listed = []
    for entry, figures in reversed(list(zip(entries, stats["sittings"], strict=True))):
        address = dossier_href(entry)
        parts: list[str | Html] = [
            format_count(figures["speech_count"], "Rede", "Reden"),
            format_count(figures["top_count"], "Tagesordnungspunkt", "Tagesordnungspunkte"),
        ]
        counted = votes.get(str(entry_protocol(entry).get("id")))
        if counted:
            anchor = f"top-{counted.first_index}" if counted.first_index is not None else "sitting-votes"
            parts.append(_LINK.render(
                target=href(f"{address}#{anchor}"),
                label=format_count(len(counted.vote_ids), "namentliche Abstimmung", "namentliche Abstimmungen")))
        listed.append(Row(
            date=str(entry_protocol(entry)["datum"])[:10], title=f"Sitzung {sitting_label(entry)}", target=href(address),
            details=_notes(join(parts, " · "))))
    return _SECTION.render(anchor="sitzungen", title="Sitzungen", body=join((rows(listed), _notes(*notes))))


# ---------------------------------------------------------------------------
# What a cut Protokoll leaves out
# ---------------------------------------------------------------------------


def week_cut_note(entries: list[dict[str, Any]], where: str, scope: str, *, tops: bool = False) -> str:
    """The note of a week's sittings whose Protokoll file stops partway (E16):
    their Reden after the cut are missing ``where``. As in DATA.md and on the
    Daten page, the count is a floor where DIP lists Reden a cut cannot place
    or has not indexed one of the sittings. ``tops``: the figures count
    Tagesordnungspunkte too, so WEEK_TOP_TAIL follows. Empty without a cut sitting."""
    cuts = [(sitting_label(entry), pulse_html.report_cut(entry.get("report") or {})) for entry in entries]
    cuts = [(number, cut) for number, cut in cuts if cut]
    if not cuts:
        return ""
    numbers = [number for number, _cut in cuts]
    unindexed = [number for number, cut in cuts if not cut["indexed"]]
    sentence = pulse_html.cut_gap_sentence(
        numbers, sum(cut["reden"] for _number, cut in cuts), None, where, scope=scope,
        unindexed=unindexed, floor=bool(unindexed) or any(cut["unplaced_reden"] for _number, cut in cuts))
    if tops:
        # The branch cut_gap_sentence takes: where DIP has indexed no cut sitting (distinct sittings, as it
        # compares them), the first sentence names no place, so this one does.
        every_unindexed = set(unindexed) == set(numbers)
        sentence += " " + WEEK_TOP_TAIL.format(missing=f"fehlen {where}" if every_unindexed else "sind nicht mitgezählt")
    return sentence


#: The sentence after a week's cut note for the Tagesordnungspunkte its figures
#: count, which also stop at the cut (ADR 0006); no count, for the reason
#: week_cut_top_note gives. ``missing`` is "sind nicht mitgezählt" after a
#: sentence that names the note's place, and "fehlen {where}" after one that
#: names none. Every stored Tagesordnungspunkt is counted (``top_count``), so
#: "nicht mitgezählt" holds even where no Rede is missing.
WEEK_TOP_TAIL = "Tagesordnungspunkte, die erst nach dem Abbruch aufgerufen wurden, {missing}."


def _on_weekdays(entries: list[dict[str, Any]], weekdays: list[int]) -> list[dict[str, Any]]:
    """The sittings among ``entries`` held on one of ``weekdays`` (Monday 0)."""
    return [entry for entry in entries
            if date.fromisoformat(str(entry_protocol(entry).get("datum"))[:10]).weekday() in weekdays]


def week_cut_top_note(entries: list[dict[str, Any]], scope: str, where: str = "im Debattenprofil",
                      head: str | None = None) -> str:
    """The note of the cut sittings among ``entries`` for a figure built from
    their Tagesordnungspunkte (the Debattenprofil card by default): the store
    holds a cut sitting's Tagesordnungspunkte only as far as its file prints
    them (ADR 0006), so those called after the cut are missing ``where``. No
    count: DIP's Vorgangspositionen after a cut are not Tagesordnungspunkte.
    ``head`` replaces cut_sittings_head's. Empty without a cut sitting."""
    numbers = [sitting_label(entry) for entry in entries if pulse_html.report_cut(entry.get("report") or {})]
    if not numbers:
        return ""
    sentence = (f"{head or pulse_html.cut_sittings_head(numbers, scope)} endet die Protokolldatei vorzeitig; "
                f"Tagesordnungspunkte, die erst danach aufgerufen wurden, fehlen {where}.")
    return sentence


def returning_cut_note(weeks: dict[tuple[int, int], list[dict[str, Any]]], current_week: tuple[int, int]) -> str:
    """The „Wieder auf der Tagesordnung“ card's note of the cut sittings it
    reads: those of ``current_week`` and every earlier week, the weeks
    returning_vorgaenge reads, never a later one. Sittings are distinct by
    number, so two reports of one count once. The shown week's are named;
    earlier ones can run back years (owner 2026-12-13), so they are counted,
    and named with their week where they all lie in one. Empty without a cut
    sitting."""
    def cut(week: tuple[int, int]) -> list[dict[str, Any]]:
        return [entry for entry in weeks.get(week, []) if pulse_html.report_cut(entry.get("report") or {})]
    read = [entry for week in sorted(weeks) if week <= current_week for entry in cut(week)]
    now = list(dict.fromkeys(sitting_label(entry) for entry in cut(current_week)))
    earlier: dict[str, tuple[int, int]] = {}
    for week in sorted(weeks):
        if week < current_week:
            for entry in cut(week):
                earlier.setdefault(sitting_label(entry), week)
    parts = []
    if len(now) == 1:
        parts.append(f"Sitzung {now[0]} dieser Woche")
    elif now:
        parts.append(pulse_html.cut_sittings_head(now, "dieser Woche").removeprefix("In "))
    earlier_weeks = set(earlier.values())
    if len(earlier) == 1:
        (number, week), = earlier.items()
        parts.append(f"Sitzung {number} ({weekly.week_label(week)})")
    elif len(earlier_weeks) == 1:
        week_text = weekly.week_label(next(iter(earlier_weeks)))
        parts.append(pulse_html.cut_sittings_head(list(earlier), f"aus {week_text}").removeprefix("In "))
    elif earlier:
        parts.append(f"{len(earlier)} Sitzungen früherer Wochen")
    head = "In " + " und in ".join(parts) if parts else None
    return week_cut_top_note(read, "", "in diesen Angaben", head)


def radar_cut_note(weeks: dict[tuple[int, int], list[dict[str, Any]]], current_week: tuple[int, int]) -> str:
    """The radar's note of the cut sittings of weeks before ``current_week``
    whose part after the cut DIP has not recorded: DIP has not indexed the
    sitting, or the store holds no Vorgangsposition of it, so a first call there can be missing
    from the „Fortgesetzt“ lines, which read DIP's Vorgangspositionen after a
    cut (render_html.positions_after_cut). A single sitting is named with its
    week, several of one week with that week. Empty when there is none."""
    missing: dict[str, tuple[int, int]] = {}
    for week in sorted(weeks):
        if week >= current_week:
            continue
        for entry in weeks[week]:
            report = entry.get("report") or {}
            cut = pulse_html.report_cut(report)
            if cut is None:
                continue
            positions = (report.get("api_records") or {}).get("vorgangspositionen") or []
            if not cut["indexed"] or not any(isinstance(p, dict) for p in positions):
                missing.setdefault(sitting_label(entry), week)
    if not missing:
        return ""
    found_in = set(missing.values())
    if len(missing) == 1:
        (number, week), = missing.items()
        head = f"In Sitzung {number} ({weekly.week_label(week)})"
    elif len(found_in) == 1:
        head = pulse_html.cut_sittings_head(list(missing), f"aus {weekly.week_label(next(iter(found_in)))}")
    else:
        head = pulse_html.cut_sittings_head(list(missing), "früherer Wochen")
    sentence = (f"{head} endet die Protokolldatei vorzeitig; was danach aufgerufen wurde, ist bei DIP noch nicht "
                "vollständig erfasst und kann in den Angaben „Fortgesetzt“ fehlen.")
    return sentence


def weeks_coverage_note(
    points: list[dict[str, Any]],
    coverage: sitting_coverage.SittingCoverage,
    compared: tuple[tuple[int, int], tuple[int, int]],
) -> str:
    """The listed range's weeks that miss a Dossier, newest first, those that
    have no line for having none included. The two compared weeks are left out:
    the line under the heading names their gaps. "" without a gap or a catalogue."""
    if not points:
        return ""
    gaps = [
        f"{weekly.week_label(week)}: {share.ratio()}"
        for week, share in coverage.incomplete_weeks(points[0]["week"], points[-1]["week"])
        if week not in compared
    ]
    if not gaps:
        return ""
    more = f" und {len(gaps) - COVERAGE_WEEKS_SHOWN} weitere" if len(gaps) > COVERAGE_WEEKS_SHOWN else ""
    return f"Nicht jede Sitzung hat ein Dossier: {'; '.join(gaps[:COVERAGE_WEEKS_SHOWN])}{more}."


# ---------------------------------------------------------------------------
# Wochenvergleich
# ---------------------------------------------------------------------------


def _signed(value: float, digits: int) -> str:
    """"+1,2", "−3", "±0"."""
    rounded = round(value, digits)
    if not rounded:
        return "±0"
    return f"{'+' if rounded > 0 else '−'}{f'{abs(rounded):.{digits}f}'.replace('.', ',')}"


def _metrics_table(comparison: dict[str, Any] | None, stats: dict[str, Any]) -> Html:
    label = stats["label"]
    if comparison is None:
        return data_table("Umfang der Woche", [Column("Gezählt"), Column(label, numeric=True)],
                          [(name, int(stats[key])) for key, name, _kind in pulse_html.WEEK_METRICS])
    caption = "Umfang beider Wochen"
    if comparison["basis"] == "weekdays":
        caption += f", nur {_compared_days(comparison['weekdays'])}"
    return data_table(
        caption,
        [Column("Gezählt"), Column(label, numeric=True), Column(comparison["previous"]["label"], numeric=True, spare=True), Column("Veränderung", numeric=True, spare=True)],
        [(
            metric["label"], int(metric["current"]), int(metric["previous"]),
            "ohne Vergleich" if metric["delta_percent"] is None else f"{_signed(metric['delta_percent'], 1)}%",
        ) for metric in comparison["metrics"]])


def _weeks_lines(points: Sequence[dict[str, Any]]) -> Html:
    """Reden per Sitzungswoche, newest first, each with its figures in words. A cut week says what is
    missing: a count where DIP lists the Reden after the cut, "mindestens" where that count is a floor."""
    peak = max(point["value"] for point in points) or 1

    def text(point: dict[str, Any]) -> str:
        found = format_count(point["value"], "Rede", "Reden")
        if point["cut_reden"]:
            return f"{found}, {'mindestens ' if point['cut_open'] else ''}{pulse_html.format_int(point['cut_reden'])} {'fehlt' if point['cut_reden'] == 1 else 'fehlen'}"
        return f"{found}, offen ist, wie viele fehlen" if point["cut_open"] else found

    return _GROUP.render(blocks=join(share_line(point["label"], point["value"], peak, text(point)) for point in reversed(points)))


def _share_lines(now: Counter[str], before: Counter[str] | None, seat_order: Sequence[str]) -> Html:
    """Each Zusammenschluss's share of the Reden and its shift in percentage points. One that had Reden
    only in the compared week stands at 0 %, so the shifts add up to zero."""
    total, total_before = sum(now.values()), sum((before or {}).values())
    if not total:
        return _notes("Keine Redebeiträge zugeordnet.")
    shown = {name: now.get(name, 0) for name in {*now, *(name for name, count in (before or {}).items() if count)}}

    def text(name: str, count: int) -> str:
        share = percent(count, total)
        if not total_before:
            return format_percent(share)
        return f"{format_percent(share)}, {_signed(share - percent((before or {}).get(name, 0), total_before), 1)}"

    return _GROUP.render(blocks=join(
        share_line(name, count, total, text(name, count), fraktion=True) for name, count in _speakers(shown, seat_order)))


def _types_table(comparison: dict[str, Any]) -> Html:
    now, before = comparison["current"]["vorgangstyp_counts"], comparison["previous"]["vorgangstyp_counts"]
    if not sum(now.values()):
        return _notes("Keine Vorgangstypen zugeordnet.")

    def name(kind: str) -> str | Html:
        anchor = pulse_html.vorgangstyp_anchor(kind)
        return _LINK.render(target=href(f"sources.html#{anchor}"), label=kind) if anchor else kind

    return data_table(
        "Tagesordnungspunkte je Vorgangstyp",
        [Column("Vorgangstyp"), Column(comparison["current"]["label"], numeric=True), Column(comparison["previous"]["label"], numeric=True, spare=True), Column("Veränderung", numeric=True, spare=True)],
        [(name(kind), count, int(before.get(kind, 0)), _signed(count - before.get(kind, 0), 0)) for kind, count in now.most_common(6)])


def _returning(comparison: dict[str, Any], returning: Sequence[dict[str, Any]]) -> Html:
    if not returning:
        return _notes("Kein Vorgang dieser Woche stand zuvor schon einmal auf der Tagesordnung der erzeugten Auswertungen.")

    def call(occurrence: dict[str, Any]) -> Html:
        return _LINK.render(
            target=_top(occurrence["page_path"], occurrence["index"]), label=f"{occurrence['vorgangsposition']} in {occurrence['label']}")

    shown = sorted(returning, key=lambda row: str(row["latest"]["datum"])[:10], reverse=True)[:RETURNING_LIMIT]
    note = (
        f"{len(returning)} von {len(comparison['current']['vorgang_ids'])} Vorgängen dieser Woche "
        "standen schon in einer früheren Woche mit Sitzung auf der Tagesordnung."
    )
    if len(shown) < len(returning):
        note += f" Angezeigt sind die {len(shown)} zuletzt fortgesetzten."
    return join((
        rows((Row(
            date=str(row["latest"]["datum"])[:10], title=row["titel"],
            details=_notes(join((f"{row['vorgangstyp']} · ", call(row["first"]), " → ", call(row["latest"])))),
        ) for row in shown), level=4),
        _notes(note),
    ))


def _compared_days(days: Sequence[int]) -> str:
    """"Mi–Fr", or "Mi, Fr" with a gap between them."""
    names = [pulse_html.WEEKDAY_SHORT[day] for day in days]
    return f"{names[0]}–{names[-1]}" if len(days) > 1 and list(days) == list(range(days[0], days[-1] + 1)) else ", ".join(names)


def comparison_section(
    comparison: dict[str, Any] | None,
    weeks: dict[weekly.Week, list[dict[str, Any]]],
    week: weekly.Week,
    stats: dict[str, Any],
    returning: Sequence[dict[str, Any]],
    coverage: sitting_coverage.SittingCoverage,
    seat_order: Sequence[str],
) -> Html:
    """The week beside the Sitzungswoche before: plain counts over both weeks' Sitzungen. Without a week
    before it within reach, the week's own figures and why nothing stands beside them."""
    label = stats["label"]
    if comparison is None:
        counted = "" if coverage.week(week).complete else sitting_coverage.COUNTED_SENTENCE
        return _SECTION.render(anchor="wochenvergleich", title="Noch keine Vergleichswoche", body=join((
            _notes(
                "Für einen Wochenvergleich braucht es zwei Wochen mit Sitzung, die höchstens "
                f"{weekly.MAX_WEEK_GAP} Wochen auseinanderliegen. In den erzeugten Auswertungen ist nur eine solche Woche vorhanden.",
                counted),
            _PAIR.render(blocks=join((
                _BLOCK.render(title="Wochenpuls", body=join((
                    _metrics_table(None, stats),
                    _notes(week_cut_note(weeks[week], f"in den Werten aus {label}", "dieser Woche", tops=True))))),
                _BLOCK.render(title="Redeanteil der Fraktionen und Gruppen", body=join((
                    _share_lines(stats["party_counts"], None, seat_order),
                    _notes("Anteil an allen Reden der Woche.", week_cut_note(weeks[week], f"in den Anteilen aus {label}", "dieser Woche"))))),
            ))),
        )))

    current, previous, basis = comparison["current"], comparison["previous"], comparison["basis"]
    shares = {side["label"]: coverage.week(side["week"]) for side in (current, previous)}

    def sittings(side: dict[str, Any]) -> str:
        # The sentence after it says what the figures cover, once for both weeks.
        share = shares[side["label"]]
        return share.ratio() if share.incomplete else format_count(side["sitting_count"], "Sitzung", "Sitzungen")

    held = f"{sittings(current)} ({', '.join(number for number in current['documents'] if number)}) gegenüber {sittings(previous)} in {previous['label']}."
    if not all(share.complete for share in shares.values()):
        held += f" {sitting_coverage.COUNTED_SENTENCE}"
    now_entries, before_entries, now_scope = weeks[week], weeks[previous["week"]], "dieser Woche"
    if basis == "weekdays":
        held += f" Für Wochenpuls und Redeanteil verglichen: {_compared_days(comparison['weekdays'])} beider Wochen."
        share_note = f"Anteil an allen Reden der verglichenen Sitzungstage, Veränderung in Prozentpunkten gegenüber {previous['label']}."
        # A cut file shifts every figure of its week, so each side names the Sitzungen its compared figures hold.
        now_entries, before_entries = (_on_weekdays(side, comparison["weekdays"]) for side in (now_entries, before_entries))
        now_scope = "der verglichenen Sitzungstage"
    elif basis is None:
        held += " Kein gemeinsamer Sitzungstag mit Dossier; kein Wochenpuls- oder Redeanteil-Vergleich."
        share_note = "Anteil an allen Reden dieser Woche; kein gemeinsamer Sitzungstag mit Dossier für einen Vergleich."
    else:
        share_note = f"Anteil an allen Reden der Woche, Veränderung in Prozentpunkten gegenüber {previous['label']}."

    points = pulse_html.week_sparkline_points(weeks, week)
    course = f"Reden je Woche, letzte {format_count(len(points), 'Woche mit Dossier', 'Wochen mit Dossier')} bis {label}"
    course += ", über alle Wochentage." if basis == "weekdays" else "."
    return _SECTION.render(anchor="wochenvergleich", title=f"{label} gegenüber {previous['label']}", body=join((
        _notes(held, week_cut_note(before_entries, f"in den Vergleichswerten aus {previous['label']}", "der Vergleichswoche", tops=True)),
        _PAIR.render(blocks=join((
            _BLOCK.render(title="Wochenpuls", body=join((
                _metrics_table(comparison, stats),
                _notes(week_cut_note(now_entries, f"in den Werten aus {label}", now_scope, tops=True))))),
            _BLOCK.render(title="Redeanteil der Fraktionen und Gruppen", body=join((
                # Above the lines, since it names the unit of their second figure.
                _notes(share_note),
                _share_lines(comparison["compared_current"]["party_counts"], comparison["compared_previous"]["party_counts"] if basis else None, seat_order),
                # Reden only, so no sentence on Tagesordnungspunkte.
                _notes(week_cut_note(now_entries, f"in den Anteilen aus {label}", now_scope))))),
            _BLOCK.render(title="Reden je Woche", body=join((
                _weeks_lines(points),
                _notes(
                    course, weeks_coverage_note(points, coverage, (week, previous["week"])),
                    week_cut_note([entry for point in points for entry in weeks[point["week"]]], "in diesem Verlauf", "der gezeigten Wochen"))))),
            _BLOCK.render(title="Debattenprofil", body=join((
                _types_table(comparison),
                _notes(
                    join((
                        "Je Kalenderwoche zählt jeder Tagesordnungspunkt einmal pro vorkommendem Vorgangstyp. ",
                        _LINK.render(target=href(f"sources.html#{pulse_html.VORGANGSTYP_GLOSSARY_ANCHOR}"), label="Was die Typen bedeuten"))),
                    # It compares whole weeks, so both weeks' cut Sitzungen are named.
                    week_cut_top_note(weeks[previous["week"]] + weeks[week], "beider Wochen"))))),
        ))),
        _BLOCK.render(title="Wieder auf der Tagesordnung", body=join((_returning(comparison, returning), _notes(returning_cut_note(weeks, week))))),
    )))


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


def _empty_page(reason: str, newest: shell.Sitting | None) -> Html:
    return shell.page(
        title=TITLE, heading="Aktuell", active="pulse", stand=shell.stand_line(newest), data_note=DATA_NOTE,
        body=gap("Keine Sitzungswoche", reason, way_back=("Alle Sitzungen", href("overview.html"))))


def page(
    entries: list[dict[str, Any]],
    features: Selection | None = None,
    *,
    today: date | datetime | None = None,
    week: weekly.Week | None = None,
    sitzungskalender_cache: dict[str, Any] | None = None,
    coverage: sitting_coverage.SittingCoverage = sitting_coverage.UNKNOWN,
    vote_counts: Mapping[str, SittingVoteCount] | None = None,
    votes_complete: frozenset[str] = frozenset(),
    newest_vote: Mapping[str, Any] | None = None,
    seat_order: Sequence[str] = (),
    newest: shell.Sitting | None = None,
) -> Html:
    """``entries``: the Sitzungen of the store as ``stored_report.sittings`` gives them, each with its
    ``page_path``. ``vote_counts``: ``features.votes.sitting_vote_counts``; ``votes_complete``: the protocol
    ids whose search for votes is finished. ``newest_vote``: a row of the votes archive."""
    features = features or publication_selection()
    today = resolve_today(today)
    selected_week, weeks = select_pulse_week(entries, week)
    if not entries:
        return _empty_page("In diesem Build gibt es noch keine Sitzung mit Dossier.", newest)

    # Sittings without a usable date cannot be placed in a week. They are left out with a warning, and the
    # page says how many.
    undated = [entry for entry in entries if weekly.iso_week_key(entry_protocol(entry).get("datum")) is None]
    if selected_week is None:
        print("warning: [puls] kein Wochenradar möglich: keine datierte Sitzung", file=sys.stderr)
        return _empty_page("Die erzeugten Sitzungen tragen kein Datum.", newest)
    if undated:
        skipped = ", ".join(sitting_label(entry) for entry in undated)
        print(f"warning: [puls] {len(undated)} Sitzungen ohne Datum ausgeschlossen ({skipped})", file=sys.stderr)

    # One denominator (week_stats' speech count) for the facts, the method note and every row's share. The
    # traces read DIP's Vorgangspositionen after earlier cuts too (ADR 0006); "Wieder auf der Tagesordnung"
    # counts stored Tagesordnungspunkte only, so its count does not move.
    week_entries = weeks[selected_week]
    stats = pulse_html.week_stats(selected_week, week_entries)
    returning = pulse_html.returning_vorgaenge(weeks, selected_week, pulse_html.vorgang_occurrences(weeks, selected_week))
    radar = pulse_html.week_topic_rows(
        week_entries, pulse_html.vorgang_occurrences(weeks, selected_week, after_cut=True),
        total=stats["speech_count"], dossier_href_for=dossier_href,
    )
    # The closest earlier week within MAX_WEEK_GAP; anything further apart is a different era.
    earlier = weekly.comparison_week(weeks, selected_week)
    comparison = pulse_html.week_comparison(stats, pulse_html.week_stats(earlier, weeks[earlier])) if earlier else None
    _log(stats, radar, len(undated), selected_week, today)

    last = week_entries[-1]
    planned = arrival.planned_note(sitzungskalender_cache, selected_week, date.fromisoformat(str(entry_protocol(last)["datum"])[:10]))
    parts = [arrival.next_sitting_line(
        sitzungskalender.page_weeks(sitzungskalender_cache, selected_week, weeks), shown_week=selected_week, today=today)]
    counts: dict[str, SittingVoteCount] = {}
    counted_all, sentence = False, ""
    if "votes" in features:
        ids = [str(entry_protocol(entry).get("id")) for entry in week_entries]
        counts = {protocol_id: (vote_counts or {})[protocol_id] for protocol_id in ids if protocol_id in (vote_counts or {})}
        searched, all_sittings = planned is None and votes_complete.issuperset(ids), coverage.week(selected_week).complete
        counted_all = searched and all_sittings
        sentence = votes_sentence(selected_week, list(counts.values()), searched=searched, all_sittings=all_sittings)
        # The rows of the Sitzungen count the votes. The lead speaks of the week only where the reader would
        # take its vote for one of the week's, or for the last of them.
        parts.append(arrival.newest_vote_lead(newest_vote, anchor="abstimmungen", note="" if counted_all and counts else sentence))
    parts += [
        topics_section(radar, stats, week=selected_week, seat_order=seat_order, cut_notes=(
            week_cut_note(week_entries, "in der Rangfolge dieser Woche", "dieser Woche", tops=True), radar_cut_note(weeks, selected_week))),
        sittings_section(week_entries, stats, counts, (
            week_facts(stats, last, selected_week, coverage),
            f"{format_count(len(undated), 'neuere Sitzung', 'neuere Sitzungen')} ohne Datum nicht berücksichtigt." if undated else "",
            week_cut_note(week_entries, "in den Zahlen dieser Woche", "dieser Woche", tops=True),
            sentence if counted_all and counts else "",
            planned or DELAY_NOTE,
        )),
        comparison_section(comparison, weeks, selected_week, stats, returning, coverage, seat_order),
    ]
    return shell.page(
        title=TITLE,
        heading=week_heading(selected_week, is_newest=selected_week == max(weeks)),
        body=join(parts),
        data_note=DATA_NOTE,
        active="pulse",
        stand=shell.stand_line(newest),
    )


def _log(stats: dict[str, Any], radar: dict[str, Any], undated: int, week: weekly.Week, today: date) -> None:
    if today < date.fromisocalendar(*week, 1):
        print("warning: [puls] Auswertung liegt vor der ausgewählten Woche", file=sys.stderr)
    if not stats["speech_count"]:
        print(f"warning: [puls] {stats['label']}: keine Reden extrahiert (leere Eingabe oder Extraktion), Abruf prüfen", file=sys.stderr)
    log = (
        f"[puls] {stats['label']}: {format_count(stats['sitting_count'], 'Sitzung', 'Sitzungen')}, "
        f"{format_count(len(radar['rows']), 'Thema', 'Themen')}, {format_count(len(radar['formats']), 'Frageformat', 'Frageformate')}, "
        f"{sum(count for _document, _page, count in radar['remaining'])} weitere, today={today.isoformat()}"
    )
    print(log + (f", {undated} Sitzungen ohne gültiges Datum" if undated else ""), file=sys.stderr)
