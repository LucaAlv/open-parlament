# Quellen und Methode after DESIGN.md

Step 9 of `docs/plans/render-layer-and-order.md`, second half. The first half, the port to the store (A4 slice 8), is in the branch below this one. This change moves the look and the few wordings listed here, no figure.

## What is wrong today

`sources.html` (`scripts/render/pages/quellen.py`) carries its own stylesheet of about 170 lines, boxes in boxes, uppercase labels and pills for states. All of it is outside `DESIGN.md`. Three things are also false or unreadable:

1. The box "Zuletzt erzeugt" shows the newest Sitzung, not when the page was made.
2. Times are printed as raw ISO timestamps.
3. The page is called "Quellen" in its heading and "Quellen und Methode" in the footer that leads to it.

## Form

The page is a "Long text page" (DESIGN.md) with a Stand line, because it shows figures: the coverage per Wahlperiode. `page()` returns `Html` from `shell.page(active=…)`, built from `components/`; its own stylesheet goes.

Order, each a `section` with an anchor, listed in `contents`:

| Section | Anchor | Form |
|---|---|---|
| Datenstand dieser Veröffentlichung | `datenstand` (kept) | `data_table`: Quelle, Zustand, Zeiten |
| Primärquellen | `primaerquellen` | one entry per source, its link last |
| Wie die Seite sie nutzt | `methode` | one entry per rule |
| Lizenz und Weiterverwendung | `lizenz` (kept) | paragraphs and `data_table` of the layers |
| Vorgangstypen im Debattenprofil | `vorgangstypen` (kept) | glossary entries |
| Parlamentarische Begriffe | `parlamentarische-begriffe` (kept) | glossary entries |
| Was nicht genutzt wird | `nicht-genutzt` | paragraphs |

**One new form, the entry:** `heading-3`, then its text in `body` within the measure, with an optional id and an optional link on a line of its own (a 44px target). It is used for sources, rules and glossary terms. `DESIGN.md` gets it under "Long text pages" and in the component inventory. It uses existing tokens only.

- An entry reached by its anchor is marked without a fill or a box; DESIGN.md decides how, and if it has no such form the browser's jump is enough.
- States are words, not coloured pills.
- Nothing folds, and no source, gap or count is dropped.

## Interface to keep

Other pages, the README and tests link these ids: `lizenz`, `datenstand`, `vorgangstypen`, `vorgangstyp-<slug>`, `parlament-<slug>`, `ki-zusammenfassungen`. A test holds every one of them, and every relative link of the page leads to an existing file and id.

## Content that changes

Everything `scripts/compare_page_content.py` reports beyond this list is a defect.

- Shell: header, navigation, footer, skip link, theme control.
- Title and heading become "Quellen und Methode".
- "Zuletzt erzeugt" goes; the Stand line names the newest Sitzung with its date.
- Times read as a German date and time; `datetime` keeps the exact value.
- "Lizenz und Weiterverwendung" moves out of the rules into a section of its own.
- The uppercase labels over the source cards go. Each repeats its heading or its text.

## Not in this change

- The wording of the licence layers waits for the owner; the texts move unchanged, and `LICENSE-DATA.md` and `LICENSE-DATA.de.md` stay untouched.
- The entry on KI-Zusammenfassungen and the `summaries` row go with slice 5, which removes the summaries.
- The Daten page (step 10).

## Checks

- Tests first: anchors, links, no own stylesheet, German times, the Stand line, the coverage text with an unknown catalogue.
- `compare_page_content.py` between a baseline render of the port and of this branch, read against the list above. No other page may differ.
- The page in a browser at 375 px, 1280 px and in dark mode, and one jump to a glossary entry.
