"""protocols/<Sitzung>.html: the Dossier of one Sitzung, read from the store (``Stored``).

The Sitzung comes in the shape of a parsed report (``stored_report``). Its cached report
gives only what no store holds: the KI-Zusammenfassungen and the records of the
development view.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Mapping

import derive
import render_html
import speech_kinds
import validate_dip_protocol
from dip_text import join_with_und
from features import Selection, publication_selection
from features.votes import SittingVotes
from render_html import (
    PARTY_COLORS, POLITIKFELD_CHIP_CSS, contribution_counts, distinct_document_count, esc,
    format_count, format_date, format_int, global_header_styles, item_stats,
    listed_label_and_title, mp_page_href, page_head, page_scripts, percent, render_global_header, resumed_items_joined,
    render_party_stack, render_politikfeld_tags, report_cut, safe_href, source_url, speech_anchor,
    split_heading, top_documents, vote_key,
)
from stable_ids import (
    AgendaKey, agenda_keys, contribution_occurrence_id, key_text, printed_in, source_index,
    withheld_contribution_id, withheld_occurrence_id,
)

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


def attention_runtime_script() -> str:
    """Behaviour for the dossier's Meiste Reden aside.

    Emitted only by the Dossier (page_scripts is shared by every page), and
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
        // A resumed item has several cards and one row.
        const ids = row.dataset.cards || (row.getAttribute("href") || "").slice(1);
        ids.split(" ").forEach((id) => { if (id) rows.set(id, row); });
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
        const previous = current ? rows.get(current) : null;
        if (id && previous && previous === rows.get(id)) {
          current = id; // the next card of a resumed item: its row stays marked
          return;
        }
        if (previous) previous.removeAttribute("aria-current");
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


def speech_hash_runtime_script() -> str:
    return """<script>
    (() => {
      function revealSpeech() {
        let id;
        try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
        const target = document.getElementById(id);
        const speech = target && target.closest('details.speech-card');
        if (!speech) return;
        speech.open = true;
        target.scrollIntoView({ block: 'start' });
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


def printed_page(place: Mapping[str, Any] | None) -> str:
    """A place of the Protokoll as it is cited, "10219 B"; "" without one."""
    if not place or not place.get("page"):
        return ""
    return f"{place['page']} {place['quadrant']}" if place.get("quadrant") else str(place["page"])


def page_range_text(item: dict[str, Any]) -> str:
    page_range = item.get("page_range") or {}
    start, end = printed_page(page_range.get("start")), printed_page(page_range.get("end"))
    if not start or not end:
        return "keine Seitenangabe"
    return f"S. {start}" if start == end else f"S. {start} bis {end}"


def share_percent(value: int, total: int) -> str:
    """A share in whole percent, a half up. One that is not 0 never reads as none, one that is not all never as all."""
    share = percent(value, total)
    if 0 < share < 1:
        return "unter 1 %"
    if 99 < share < 100:
        return "über 99 %"
    return f"{(200 * value + total) // (2 * total) if total else 0} %"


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


def refuse_repeated_card_keys(report: dict[str, Any], protocol: dict[str, Any]) -> None:
    """A card's HTML id is its Beitrag's occurrence id, which covers the whole
    protocol, so two Beiträge with one key (a rede id equal after key_text) would
    share an id and a parent link would go to the first. The store cannot hold the
    pair (primary key on contributions.id); a fetched report with one is refused
    here, before it replaces the cached one."""
    seen: set[str] = set()
    items = report.get("agenda_items") or []
    for source, agenda_key in [(report, None), *zip(items, agenda_keys(items))]:
        for c in source.get("xml_contributions") or []:
            key = contribution_occurrence_id(protocol.get("id"), agenda_key, c["sequence"], c.get("rede_id"))
            if key in seen:
                raise ValueError(f"protocol {protocol.get('id')}: two Beiträge share rede id {key_text(c.get('rede_id'))!r}, so their cards would share one HTML id")
            seen.add(key)


@dataclass(frozen=True)
class Parent:
    """What a Beitrag names as the unit it is printed in or answers: a link inside the page."""

    label: str
    anchor: str
    #: Why the unit is not on the page, where only its name is.
    note: str = ""


def parent_of(c: dict[str, Any], item: dict[str, Any], protocol: dict[str, Any], agenda_key: AgendaKey | None) -> Parent | None:
    # Keys are matched by the store's rule (key_text), so a key differing only in
    # whitespace still finds its parent, and a blank one looks nothing up.
    parent = key_text(c.get("parent_rede_id"))
    if not parent:
        return None
    # A nested turn names the unit that prints it in its key; an Erwiderung printed in a Kurzintervention answers for another.
    contained = printed_in(c.get("rede_id")) == parent
    parent_label = "Enthaltende Rede" if contained else "Bezugsrede"
    for i, speech in enumerate(item.get("xml_speakers") or []):
        if key_text(speech.get("rede_id")) == parent:
            return Parent(parent_label, speech_anchor(item, speech, i))
    for other in item.get("xml_contributions") or []:
        if key_text(other.get("rede_id")) == parent:
            return Parent("Enthaltender Beitrag", contribution_occurrence_id(protocol.get("id"), agenda_key, other["sequence"], other.get("rede_id")))
    # The containing Beitrag of a nested turn was erased (ADR 0007): link to its
    # name on the line render_withheld_contributions prints. Matched through the
    # id function, so a key the store cleans still finds its row. A withheld
    # Rede's own nested turns are never stored as Beiträge, so this branch never
    # meets a withheld Rede; a Kurzintervention answering one is the next branch.
    anchor = withheld_contribution_id(protocol.get("id"), parent)
    for other in item.get("xml_withheld_contributions") or []:
        if withheld_contribution_id(protocol.get("id"), other.get("rede_id")) == anchor:
            return Parent("Enthaltender Beitrag", anchor, speech_kinds.WITHHELD_REASONS[speech_kinds.ERASED][0])
    # A Kurzintervention or Erwiderung is printed outside the Rede it answers and stays
    # stored when that Rede is withheld (ADR 0005) or erased (ADR 0007): link to that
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
            return Parent(unit_label, anchor, note)
    return None


@dataclass(frozen=True)
class Places:
    """Where the Beiträge of one Tagesordnungspunkt stand on the page."""

    #: The list before the Reden, in the order of the Protokoll.
    listed: list[dict[str, Any]]
    #: rede_id of a Rede -> the Kurzinterventionen and Erwiderungen printed directly after it.
    after: dict[str, list[dict[str, Any]]]
    #: rede_id of a Rede -> its Zwischenfragen, which are ``listed``: the store has no place for them in the text.
    asked: dict[str, list[dict[str, Any]]]
    #: The Reden, each with its position among them, and the Ansprachen (None), as held.
    spoken: list[tuple[int | None, dict[str, Any]]]


def places(item: dict[str, Any]) -> Places:
    """An answer to a Rede stands in it where the Protokoll prints nothing in between;
    one that follows another unit stays in the list, as its link says more there."""
    contributions = item.get("xml_contributions") or []
    for c in contributions:
        speech_kinds.validate_kind(c["kind"])
    answers = {c["sequence"]: c for c in contributions if c["kind"] in {speech_kinds.KURZINTERVENTION, speech_kinds.ERWIDERUNG}}
    after: dict[str, list[dict[str, Any]]] = {}
    asked: dict[str, list[dict[str, Any]]] = {}
    reden = item.get("xml_speakers") or []
    for speech in reden:
        rede_id = key_text(speech.get("rede_id"))
        place = speech.get("sequence")
        while rede_id and place is not None and (answer := answers.get(place + 1)) and key_text(answer.get("parent_rede_id")) == rede_id:
            after.setdefault(rede_id, []).append(answer)
            place += 1
        if zwischenfragen := [c for c in contributions if c["kind"] == speech_kinds.ZWISCHENFRAGE and rede_id and key_text(c.get("parent_rede_id")) == rede_id]:
            asked[rede_id] = zwischenfragen
    moved = {id(c) for group in after.values() for c in group}
    spoken: list[tuple[int | None, dict[str, Any]]] = [*enumerate(reden), *((None, c) for c in contributions if c["kind"] == speech_kinds.ANSPRACHE)]
    if len(spoken) > len(reden):
        spoken.sort(key=lambda row: row[1]["sequence"])
    return Places([c for c in contributions if id(c) not in moved and c["kind"] != speech_kinds.ANSPRACHE], after, asked, spoken)


def has_parts(speech: dict[str, Any], where: Places) -> str:
    """What one Rede has besides its text: "mit 2 Zwischenfragen und 1 Kurzintervention", else ""."""
    rede_id = key_text(speech.get("rede_id"))
    counts = Counter(c["kind"] for c in [*where.asked.get(rede_id, ()), *where.after.get(rede_id, ())])
    return "mit " + join_with_und([format_count(counts[kind], *speech_kinds.KIND_LABELS[kind]) for kind in (
        speech_kinds.ZWISCHENFRAGE, speech_kinds.KURZINTERVENTION, speech_kinds.ERWIDERUNG) if counts[kind]]) if counts else ""


def ansprache_role(c: dict[str, Any]) -> str:
    """ADR 0004: the page names in what capacity the address was given."""
    speaker = c.get("speaker") or {}
    return derive.role_without_name(derive.role_text(speaker), (
        speaker.get("display_name"), speaker.get("first_name"), speaker.get("last_name"))) or ""


NOT_COUNTED = "Nicht als Rede gezählt."
ZWISCHENFRAGEN_PLACE = "Zwischenfragen druckt das Protokoll innerhalb der Rede. Hier stehen sie davor, mit einem Link zur Rede."


@dataclass(frozen=True)
class Beitraege:
    """The Beiträge of one TOP or, with ``agenda_key`` None, of the sitting outside any TOP.
    ``agenda_key`` is the item's in ``agenda_keys`` of the whole sitting, so an element's
    HTML id is the stored ``contributions.id``."""

    item: dict[str, Any]
    protocol: dict[str, Any]
    agenda_key: AgendaKey | None
    mp_lookup: dict[str, str] | None = None

    def key(self, c: dict[str, Any]) -> str:
        return contribution_occurrence_id(self.protocol.get("id"), self.agenda_key, c["sequence"], c.get("rede_id"))

    def name(self, c: dict[str, Any]) -> str:
        name = esc(derive.speaker_display_name(c.get("speaker") or {}) or "Nicht zugeordnet")
        # The registry lookup keys occurrences; never guess a person from a name.
        person = (self.mp_lookup or {}).get(self.key(c))
        return f'<a href="../abgeordnete/{esc(person)}.html">{name}</a>' if person else name

    def body(self, c: dict[str, Any], *, parent: bool = True) -> str:
        """Where the Protokoll prints it, what it belongs to, and its text."""
        page = (c.get("source_page") or {}).get("page")
        href = pdf_page_href(self.protocol, page)
        source = f'<a href="{esc(href)}">{esc(f"Originalprotokoll · S. {page}" if page else "Originalprotokoll")}</a>' if href else ""
        found = parent_of(c, self.item, self.protocol, self.agenda_key) if parent else None
        link = f'<a href="#{esc(found.anchor)}">{esc(found.label)}</a>{esc(f" ({found.note})" if found.note else "")}' if found else ""
        return f"{source} {link}" + "".join(f"<p>{esc(text)}</p>" for text in c.get("paragraphs") or [])

    def card(self, c: dict[str, Any]) -> str:
        label = speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0])
        counted = ""
        if c["kind"] == speech_kinds.ANSPRACHE:
            label = " · ".join(part for part in (label, ansprache_role(c)) if part)
            counted = f'<p class="muted">{NOT_COUNTED}</p>'
        return (f'<details class="speech-card" id="{esc(self.key(c))}"><summary><span class="party-dot"></span><strong>{self.name(c)}</strong>'
                f'<em>{esc(label)}</em></summary><div class="speech-text">{counted}{self.body(c)}</div></details>')

    def answer(self, c: dict[str, Any]) -> str:
        """A Kurzintervention or Erwiderung at the end of the Rede it follows."""
        label = speech_kinds.label_start(speech_kinds.KIND_LABELS[c["kind"]][0])
        return (f'<div class="speech-answer" id="{esc(self.key(c))}"><h4>{esc(label)}: {self.name(c)}</h4><p class="muted">{NOT_COUNTED}</p>'
                f'{self.body(c, parent=False)}</div>')


def render_contribution_details(beitraege: Beitraege, listed: list[dict[str, Any]]) -> str:
    """The cards of the Beiträge that stand in a list of their own, and where the
    Protokoll prints those a reader would look for inside a Rede."""
    if not listed:
        return ""
    note = (f'<p class="top-contributions">{ZWISCHENFRAGEN_PLACE}</p>'
            if any(c["kind"] == speech_kinds.ZWISCHENFRAGE for c in listed) else "")
    return f'<div class="speech-cards contribution-cards">{"".join(map(beitraege.card, listed))}</div>{note}'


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


NO_REDEN_PROCEDURAL = ("Keine Reden: Was das Protokoll hier als Rede druckt, sind Verfahrensschritte "
                       "(Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung), die nicht als Rede zählen.")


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
#: the last item. It is no title either, and its own text can follow it. ``heading_lines`` ends
#: before it, so ``top_parts`` meets none.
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
                # A line that ``heading`` leaves out, such as the chair's call of the next item:
                # what follows must not stand under the item before it.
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


def sitting_dates(protocol: Mapping[str, Any]) -> str:
    """When the Sitzung was and when its Protokoll was distributed, which DIP does not
    give for every one (no Sitzung of Wahlperiode 18)."""
    distributed = format_date(protocol.get("verteildatum"))
    return f"Sitzung vom {format_date(protocol.get('datum'))}" + (f" · verteilt am {distributed}" if distributed else "")


def protocol_title(report: dict[str, Any]) -> str:
    protocol = report.get("protocol") or {}
    return f"open-parlament · {protocol.get('dokumentnummer', 'Plenarprotokoll')}"


def render_badges(items: list[dict[str, Any]], class_name: str = "badge") -> str:
    return "".join(f'<span class="{class_name}">{esc(item)}</span>' for item in items)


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


def render_speakers(where: Places, stats: dict[str, Any], beitraege: Beitraege) -> str:
    rows = []
    for position, unit in where.spoken:
        speaker = unit.get("speaker") or {}
        name = esc(derive.speaker_display_name(speaker))
        source = printed_page(unit.get("source_page"))
        profile_cell = ""
        if position is None:
            color, role = "transparent", speech_kinds.label_start(speech_kinds.KIND_LABELS[unit["kind"]][0])
            anchor = beitraege.key(unit)
        else:
            party = stats["parties"][position]
            color = PARTY_COLORS.get(party, "#6b7280")
            role = speaker.get("role") or speaker.get("role_short") or party
            anchor = speech_anchor(beitraege.item, unit, position)
            mp_href = mp_page_href(speaker, beitraege.mp_lookup, "../abgeordnete/")
            if mp_href:
                profile_cell = f'<a class="mp-profile-link" href="{esc(mp_href)}" title="Profil von {name} auf open-parlament">Profil</a> '
        rows.append(
            f'<li class="speaker-row{" ansprache" if position is None else ""}">'
            f'<span class="party-dot" style="background:{color}"></span>'
            f'<strong><a class="speaker-link" href="#{esc(anchor)}">{name}</a></strong>'
            f'<span>{esc(role)}</span>'
            f'<em>{esc(f"S. {source}" if source else "")}</em>'
            f'<span class="aw-cell">{profile_cell}{render_profile_icon(speaker)}</span>'
            "</li>"
        )
    return f'<ul class="speaker-list">{"".join(rows)}</ul>'


def no_reden(item: dict[str, Any], where: Places) -> str:
    """Why an item has no Rede, or "" where it has one or where only an Ansprache was held."""
    if item.get("xml_speakers"):
        return ""
    if item.get("xml_withheld"):
        noun = withheld_noun(item["xml_withheld"], len(item["xml_withheld"]))
        return f"Keine gezählten Reden; zurückgehaltene {noun} siehe oben"
    if where.listed or item.get("xml_withheld_contributions"):
        return "Keine Reden; weitere Beiträge siehe oben"
    if where.spoken:
        return ""
    return NO_REDEN_PROCEDURAL if speech_kinds.has_procedural_rede(item) else "Keine Reden im XML"


def render_speech_details(where: Places, stats: dict[str, Any], beitraege: Beitraege) -> str:
    item = beitraege.item
    cards = []
    for position, speech in where.spoken:
        if position is None:
            cards.append(beitraege.card(speech))
            continue
        rede_id = key_text(speech.get("rede_id"))
        speaker = speech.get("speaker") or {}
        name = esc(derive.speaker_display_name(speaker))
        party = stats["parties"][position]
        color = PARTY_COLORS.get(party, "#6b7280")
        role = speaker.get("role") or speaker.get("role_short") or party
        source = printed_page(speech.get("source_page"))
        paragraph_html = "".join(f"<p>{esc(paragraph)}</p>" for paragraph in speech.get("paragraphs") or [])
        if not paragraph_html:
            paragraph_html = '<p class="muted">Dieser Bericht enthält keinen Redetext. Erzeuge das JSON mit dem aktuellen Validator neu, um die Rede direkt anzuzeigen.</p>'
        meta = esc(" · ".join(part for part in (role, f"S. {source}" if source else "", has_parts(speech, where)) if part))
        asked = ", ".join(f'<a href="#{esc(beitraege.key(c))}">{esc(derive.speaker_display_name(c.get("speaker") or {}) or "Nicht zugeordnet")}</a>'
                          for c in where.asked.get(rede_id, ()))
        asked_html = f'<p class="muted">Zwischenfragen in dieser Rede: {asked}</p>' if asked else ""
        cards.append(
            f"""
            <details class="speech-card" id="{esc(speech_anchor(item, speech, position))}">
              <summary>
                <span class="party-dot" style="background:{color}"></span>
                <strong>{name}</strong>
                <em>{meta}</em>
              </summary>
              <div class="speech-text">
                {render_profile_link(speaker)}
                {asked_html}
                {paragraph_html}
                {"".join(map(beitraege.answer, where.after.get(rede_id, ())))}
              </div>
            </details>
            """
        )
    note = no_reden(item, where)
    return (f'<span class="muted">{esc(note)}</span>' if note else "") + (f'<div class="speech-cards">{"".join(cards)}</div>' if cards else "")


@dataclass(frozen=True)
class Stored:
    """What the store holds for one Dossier. ``sitting``: the Sitzung in the shape of a
    report (``stored_report.sitting``). ``acquisition``: component -> how its
    fetch ended (``protocol_acquisition.state``); one it does not name was never
    recorded."""

    sitting: Mapping[str, Any]
    acquisition: Mapping[str, str | None] = field(default_factory=dict)
    votes: SittingVotes = field(default_factory=SittingVotes)
    #: The Zusammenschlüsse of its Wahlperiode, most seats first (``site_store.seat_order``).
    seat_order: tuple[str, ...] = ()


def page(
    stored: Stored,
    features: Selection | None = None,
    mp_lookup: dict[str, str] | None = None,
    *,
    include_dev_view: bool = False,
    database_page_href: str | None = None,
    cached: Mapping[str, Any] | None = None,
) -> str:
    """The Dossier of one Sitzung, from the store. ``cached``, its cached report, gives
    only what no store holds: the KI-Zusammenfassungen and the records of the
    development view."""
    report, acquisition, votes = stored.sitting, stored.acquisition, stored.votes
    cached = cached or {}
    cached_items = {source_index(item["index"]): item for item in cached.get("agenda_items") or []}
    features = publication_selection()
    from features.loader import load as load_components

    components = {
        component.feature.id: component
        for component in load_components(features, include_dev_view=include_dev_view)
    }
    protocol = report.get("protocol") or {}
    summary_generation = cached.get("summary_generation") or {}
    items = list(report.get("agenda_items") or [])
    votes_component_ctx = {
        "mp_lookup": mp_lookup,
        "mp_prefix": "../abgeordnete/",
        "site_prefix": "../",
        "acquisition_state": acquisition.get("votes"),
        "votes": votes,
        "seat_order": stored.seat_order,
    }
    item_keys = agenda_keys(items)
    stats_by_index = {item["index"]: item_stats(item, protocol) for item in items}
    # Each TOP's Drucksachen once: its section lists them, the header counts them.
    documents_by_index = {item["index"]: top_documents(item) for item in items}
    total_speeches = sum(stats["speech_count"] for stats in stats_by_index.values())
    total_chars = sum(stats["total_chars"] for stats in stats_by_index.values())
    report_votes = list(derive.iter_report_votes(votes.report))
    total_votes = len({vote_key(vote) for _, vote in report_votes})
    sitting_votes = [vote for item, vote in report_votes if item is None]

    # An interrupted and resumed item has a card per part and one row, which goes to the first card with a Rede.
    parts_of_items = [[items[part] for part in parts] for parts in derive.resumed_parts((item.get("top_id"), item.get("heading")) for item in items)]
    ranked = [(item, item_stats(item, protocol), parts) for item, parts in zip(resumed_items_joined(items), parts_of_items)]
    resumed_speeches = {part["index"]: stats["speech_count"] for _, stats, parts in ranked if len(parts) > 1 for part in parts}
    attention_rows = []
    for item, stats, parts in sorted(ranked, key=lambda row: row[1]["speech_count"], reverse=True):
        speech_share = percent(stats["speech_count"], total_speeches)
        text_share = percent(stats["total_chars"], total_chars)
        normalized_heading = " ".join(str(item.get("heading") or "").split())
        label, title = listed_label_and_title(item)
        topic = split_heading(title)
        heading_title = f' title="{esc(normalized_heading)}"' if normalized_heading else ""
        cards = " ".join(f"top-{source_index(part['index'])}" for part in parts)
        attention_rows.append(
            '<a class="attention-row" href="#top-{index}"{cards}{heading_title}>'
            '{top}'
            '<span class="row-title">{title}</span>{context}'
            '<span class="mini-bars" title="Oben: Anteil an allen Reden dieser Sitzung. Unten: Anteil am Redetext."><i style="width:{speech_share:.2f}%"></i><b style="width:{text_share:.2f}%"></b></span>'
            '<span class="row-metric">{speeches} von {total_speeches} Reden ({speech_share_label})</span>'
            "</a>".format(
                index=esc(source_index(item["index"])),
                cards=f' data-cards="{esc(cards)}"' if len(parts) > 1 else "",
                heading_title=heading_title,
                top=f'<span class="row-top">{esc(label)}</span>' if label else "",
                title=esc(topic.subject),
                context=f'<span class="row-metric">{esc(topic.context)}</span>' if topic.context else "",
                speech_share=speech_share,
                text_share=text_share,
                speech_share_label=share_percent(stats["speech_count"], total_speeches),
                speeches=stats["speech_count"],
                total_speeches=total_speeches,
            )
        )

    # The aside is a chart and a map at once. Server-side we decide whether it
    # starts collapsed (narrow layouts only, via CSS) so the first paint is
    # already the short form; nothing snaps once the 2-3 MB body has parsed.
    has_ranking = bool(items) and total_speeches > 0
    if not items:
        ranking_body = '<p class="ranking-empty">Keine Tagesordnungspunkte im XML-Protokoll gefunden.</p>'
    elif not has_ranking and any(speech_kinds.has_procedural_rede(item) for item in items):
        ranking_body = ('<p class="ranking-empty">Keine Reden in dieser Sitzung: Was das Protokoll als Rede druckt, '
                        'sind Verfahrensschritte (Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung) – kein Ranking möglich.</p>')
    elif not has_ranking:
        ranking_body = '<p class="ranking-empty">Keine Reden im XML extrahiert – kein Ranking möglich.</p>'
    else:
        ranking_body = f'<div class="attention-list" id="attention-list">{"".join(attention_rows)}</div>'
    ranking_collapsed = has_ranking and len(ranked) > ATTENTION_PREVIEW_ROWS
    aside_attrs = ' data-collapsed="true"' if ranking_collapsed else ""
    if ranking_collapsed:
        label_more = f"Alle {esc(len(ranked))} Tagesordnungspunkte anzeigen"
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
        '<div class="ranking-note">Nach Anzahl der Reden sortiert</div>'
        if has_ranking
        else ""
    )

    back_to_rank = (
        '<a class="back-to-rank" href="#aufmerksamkeitsrang">↑ Meiste Reden</a>' if has_ranking else ""
    )

    top_sections = []
    for item_position, item in enumerate(items):
        stats = stats_by_index[item["index"]]
        where, beitraege = places(item), Beitraege(item, protocol, item_keys[item_position], mp_lookup)
        party_total = sum(stats["party_counts"].values())
        speech_share = percent(stats["speech_count"], total_speeches)
        text_share = percent(stats["total_chars"], total_chars)
        top_documents_html = render_top_documents(item, documents_by_index[item["index"]])
        party_labels = [
            f"{party} {stats['party_counts'][party]}"
            for party in derive.in_seat_order(stats["party_counts"], stored.seat_order)
        ]
        vote_sections = (
            "".join(components["votes"].dossier_sections(report, {**votes_component_ctx, "item": votes.item(source_index(item["index"]))}))
            if "votes" in components
            else ""
        )

        summary_sections = (
            "".join(
                components["summaries"].dossier_sections(
                    report,
                    {
                        "scope": "item",
                        "item": cached_items.get(item["index"], item),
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
                    cached,
                    {"scope": "item", "item": cached_items.get(item["index"], item)},
                )
            )
            if "dev-view" in components
            else ""
        )
        whole = resumed_speeches.get(item["index"])
        of_whole = "" if whole is None else f" · {stats['speech_count']} in diesem Teil, {whole} im ganzen Tagesordnungspunkt"
        if total_speeches:
            top_bars = f"""
              <div class="top-bars">
                <div>
                  <label>Reden</label>
                  <div class="bar" title="{stats['speech_count']} von {total_speeches} Reden der Sitzung"><span style="width:{speech_share:.2f}%"></span></div>
                  <p>{stats['speech_count']} von {total_speeches} Reden der Sitzung ({share_percent(stats['speech_count'], total_speeches)}){of_whole}</p>
                </div>
                <div>
                  <label>Redetext</label>
                  <div class="bar alt" title="{format_int(stats['total_chars'])} von {format_int(total_chars)} Zeichen Redetext der Sitzung"><span style="width:{text_share:.2f}%"></span></div>
                  <p>{format_int(stats['total_chars'])} Zeichen, {share_percent(stats['total_chars'], total_chars)} des Redetextes der Sitzung</p>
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
                  {render_politikfeld_tags(item["politikfelder"])}
                </div>
                <div class="score">
                  <strong>{stats['speech_count']}</strong>
                  <span>{"Rede" if stats["speech_count"] == 1 else "Reden"}</span>
                </div>
              </div>
              {top_documents_html}
              {render_top_contributions(item)}
              {render_top_withheld(item, protocol)}
              {render_withheld_contributions(item, protocol)}
              {render_contribution_details(beitraege, where.listed)}
              {top_bars}
              <div class="party-block">
                {render_party_stack(stats['party_counts'], party_total, order=derive.in_seat_order(stats['party_counts'], stored.seat_order))}
                <div class="party-labels">{render_badges(party_labels)}</div>
              </div>
              {summary_sections}
              {vote_sections}
              <section class="speaker-section">
                <h3>Rednerinnen und Redner</h3>
                {render_speakers(where, stats, beitraege)}
              </section>
              {dev_sections}
              <section class="speech-section">
                <h3>Reden</h3>
                {render_speech_details(where, stats, beitraege)}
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
    profile_copy = {
        "not_requested": "Hinweis: Profilverknüpfungen wurden nicht abgerufen.",
        "partial": "Teilweise verfügbar: Einige Profilverknüpfungen fehlen.",
        "failed": "Nicht verfügbar: Profilverknüpfungen konnten nicht abgerufen werden.",
    }.get(acquisition.get("profiles") or "not_requested")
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
        + render_contribution_details(Beitraege(report, protocol, None, mp_lookup), report.get("xml_contributions") or []) + '</section>'
        if report.get("xml_contributions") or report.get("xml_withheld_contributions") else ""
    )
    protocol_dev_sections = (
        "".join(components["dev-view"].dossier_sections(cached, {"scope": "protocol"}))
        if "dev-view" in components
        else ""
    )
    session_summary_sections = (
        "".join(
            components["summaries"].dossier_sections(
                report,
                {
                    "scope": "session",
                    "items": [cached_items.get(item["index"], item) for item in items],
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
      max-width:600px;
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
    .row-title {{ font-weight:650; line-height:1.25; display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:4; overflow:hidden; }}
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
    .vote-fraction-row .vote-pill {{ white-space:normal; text-align:center; }}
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
      grid-template-columns:10px minmax(96px, .85fr) minmax(110px, 1fr) 72px max-content;
      gap:8px;
      align-items:center;
      min-height:24px;
    }}
    .speaker-row strong {{ min-width:0; overflow-wrap:anywhere; }}
    .speaker-row em {{ white-space:nowrap; }}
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
    .speech-answer {{ margin-top:14px; padding-top:12px; border-top:1px solid #e1e6ee; scroll-margin-top:16px; }}
    .speech-answer h4 {{ margin:0; font-size:14px; }}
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
      .speaker-row {{ grid-template-columns:10px minmax(0,1fr) 72px max-content; }}
      .speaker-row span:nth-of-type(2) {{ display:none; }}
      .speaker-row.ansprache span:nth-of-type(2) {{ display:block; grid-area:2 / 2 / auto / -1; }}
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
        <h1>{esc(protocol.get('titel') or protocol['dokumentnummer'])}</h1>
        <p class="subtitle">{esc(sitting_dates(protocol))}</p>
      </div>
      <div class="meta-grid">
        <div class="metric"><span>Tagesordnungspunkte</span><strong>{esc(len(ranked))}</strong></div>
        <div class="metric"><span>Reden</span><strong>{esc(total_speeches)}</strong></div>
        <div class="metric"><span>Drucksachen</span><strong>{esc(distinct_document_count(documents_by_index.values()))}</strong></div>
        <div class="metric"><span>Namentliche Abstimmungen</span><strong>{esc(total_votes)}</strong></div>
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
      <span>Das XML-Protokoll gilt als maßgeblich.{footer_nav_html} {render_html.render_legal_links(depth=1)}</span>
    </footer>
  </div>
  {speech_hash_runtime_script()}
  {page_scripts(features)}
</body>
</html>
"""
