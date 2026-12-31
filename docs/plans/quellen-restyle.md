# Quellen und Methode after DESIGN.md

Step 9 of `docs/plans/render-layer-and-order.md`, second half. The first half, the port to the store (A4 slice 8), is in the branch below this one. This change moves the look and the wordings listed here, and no figure.

## ELI5

`sources.html` says where the data come from and how we count. It still has its old look, with boxes in boxes and coloured pills. This change gives it the look of the finished text pages, such as "So arbeitet der Bundestag". The words stay, apart from a short list below, most of it places where the page says something untrue today. All links from other pages keep working. No new kind of block is needed: the page is built from parts the site already has, plus a heading one level smaller.

## Before → after

| Today | After |
|---|---|
| Own stylesheet of about 170 lines, old header and footer | Shared stylesheet, shell and components |
| Source cards, two-column method list, state pills | Headings with text; states as words |
| Heading "Quellen", box "Zuletzt erzeugt" | "Quellen und Methode", Stand line |
| Times as `2026-12-17T21:45:42Z` | "17.12.2026, 22:45 MEZ" |

## Why it matters

Every figure on the site rests on this page. A reader who checks a figure ends here, often on a phone and by a link to one term.

## What caused this work

All of the page's look is outside `DESIGN.md`. These things on it are false or unreadable:

1. The box "Zuletzt erzeugt" shows the newest Sitzung, not when the page was made.
2. "Veröffentlicht:" shows when the build ran (`_publication_timestamp`). A local build is not published.
3. "Daten abgerufen:" shows the oldest fetch of any Sitzung for votes, profiles and summaries (`min` in `domain_acquisition`, the first sorted time in `summaries_domain`), as if it were the only one.
4. "Primärquellen" also lists abgeordnetenwatch.de, which is none.
5. The page says it documents which sources are used, but has no entry for the MdB-Stammdaten. Only the licence table names them as a source.
6. The footer says the source links lead to Bundestag and DIP records. One leads to abgeordnetenwatch.de.
7. Times are raw ISO timestamps.
8. The heading is "Quellen", the footer link that leads there "Quellen und Methode".

## Big decisions

1. **No new component "entry".** The first draft added one. `section()` in `components/lists.py` already is heading, text and anchor; it lacks only a level below. So `DESIGN.md` gets one bullet, "Subsections", under "Long text pages", and no inventory row. The name was also taken: `.entry` is in `site.css` for `analysen/index.html`, with a line above and a linked `h2`.
2. **Two lists use `fact_list`, not `data_table`.** Measured in a mock-up with `site.css` (table below), both tables push a 320px phone sideways, and the Datenstand is 1,004px tall at 375px. `wide=True` is no way out: `.tablewrap .data` is `max-content`, so a paragraph in a cell becomes one endless line. `fact_list` is a label beside its text and stacks on a phone.
3. **An entry reached by its anchor gets no mark.** `DESIGN.md` has no such form, and the heading repeats the term the reader clicked. At 375px every entry reaches the top of the screen. At 1280 by 900 the last term stops 324px from the top, still in sight.
4. **Text that follows a list of terms moves above it.** After 24 headings, a closing sentence reads as part of the last term.
5. **The page keeps its Datenstand first.** README and other texts link it, and it says what is missing before the reader relies on the rest.
6. **Bigger outcome (recommended off):** each figure on the site links to the one rule here that explains how it is counted. It needs stable ids for all rules and a link beside every figure, so it is work for the pages that show the figures.

| Mock-up | 320px | 375px | 1280px |
|---|---|---|---|
| Datenstand as table | 342px wide, page scrolls sideways | 1,004px tall | 236px tall |
| Datenstand as fact list | fits | 598px tall | 502px tall |
| Licence layers as table | 324px wide, page scrolls sideways | 1,549px tall | 541px tall |
| Licence layers as fact list | fits | 1,188px tall | 860px tall |

## Implementation plan

The page is a long text page that shows figures, so it takes a Stand line. `page()` returns `Html` from `shell.page(active="sources")`, and its stylesheet goes. `section()` learns to hold more than paragraphs, and `subsection()` is added beside it. Everything else exists. Deleted are the stylesheet, the old header and footer calls and the `features` argument.

### The page, top to bottom

- Title "open-parlament · Quellen und Methode", heading "Quellen und Methode", `stand=shell.stand_line(newest)`. Without a store it reads "lokaler Build", as on other pages. No Zitieren line, since pages omit it until the release work (L2).
- `lead`: today's subtitle, with `PRODUCT` for the name.
- `contents` of the seven sections. All seven are direct children of `main`, in this order:

| Section | Anchor | Built from |
|---|---|---|
| Datenstand dieser Veröffentlichung | `datenstand` (kept) | Paragraph, then `fact_list` |
| Quellen | `quellen` (new) | Six subsections, each with its link last |
| Wie die Seite sie nutzt | `methode` (new) | One subsection per rule |
| Lizenz und Weiterverwendung | `lizenz` (kept) | Paragraph, `fact_list` of the five layers, two paragraphs |
| Vorgangstypen im Debattenprofil | `vorgangstypen` (kept) | Two paragraphs, 24 subsections |
| Parlamentarische Begriffe | `parlamentarische-begriffe` (kept) | Two paragraphs, 13 subsections, each with its link last |
| Was nicht genutzt wird | `nicht-genutzt` (new) | Paragraph |

- `data_note`: "Quellenlinks führen zu Bundestag, DIP und abgeordnetenwatch.de. Was dort steht und ob es erreichbar ist, bestimmen diese Dienste."

**Datenstand.** The paragraph: "Erzeugt: <time>. Optionale Quellen werden getrennt ausgewiesen, …" (rest unchanged). Without a manifest (`generated_at` empty) the first sentence is left out, not printed empty. One fact per domain, in today's order. The term is the domain ("Abstimmungen"). The value has three lines: the state word, "Quelle: Bundestag", and the times joined by " · ".
- The state words and the fallback "Nicht verfügbar" stay as they are.
- The label is "Ältester Abruf:" for votes, profiles and summaries, and "Abgerufen:" for the roster, which is fetched once. "Letzter Versuch:" (states partial and unavailable only), "Quellstand:" and "Kein Quellstand von der Quelle angegeben" stay.
- The source is a word here, not a link. All three outside addresses stand under "Quellen" on the same page, and a link alone in its place would need 44px in each row.
- Times: `data_manifest.format_datenstand_timestamp(value)[0]`, which `daten.py` uses too. It gives Berlin time with MEZ or MESZ. `datetime` keeps the stored value, not the helper's second result.

**Quellen.** The five cards in today's order, then a sixth. Texts and link labels stay, with these changes:
- The first text opens with "Das XML-Protokoll ist maßgeblich; DIP-API-Daten ergänzen jede Sitzung.", the sentence `home.py` and `puls.py` print. It keeps what the label "Maßgebliches Protokoll" said.
- Sixth entry, "MdB-Stammdaten": "Enthält der Datenstand die MdB-Stammdaten des Bundestages, stammen daraus die Mandate und Zugehörigkeiten der Abgeordneten. Wir zeigen sie dann auf den Personenseiten, berechnen daraus Sitzverteilungen und korrigieren Fraktionszuordnungen bei Abstimmungen." (conditional since the landing review: a store without them is a supported build) Link: "MdB-Stammdaten beim Bundestag", `https://www.bundestag.de/services/opendata`. Each statement is one the licence layer makes already.

**Wie die Seite sie nutzt.** Today's rules in today's order, without the licence. `ki-zusammenfassungen` keeps its id. The rule "SQLite-Graph" appears under the same condition as today, with its links in the sentence.

**Lizenz.** Wording and order unchanged: the intro ending in "ihre eigenen:", the five layers, "Die Daten sind aufbereitet …", "Details: …". The table's column heads "Daten" and "Bedingungen" go, since a fact list has none. `ATTRIBUTION_NAME` stays plain text in the attribution, which readers copy and `tests/test_daten_export.py` compares.

**Glossaries.** Ids `vorgangstyp-<slug>` and `parlament-<slug>` stand on the subsection. The closing sentence with the link to `bundestag.html` becomes the second paragraph.

### Shared layer

- `section(title, paragraphs, *, blocks=(), basis=(), anchor=None)`: `blocks` are `Html` parts placed after the paragraphs. Without paragraphs no empty `.prose` is written. Output for today's callers stays byte for byte the same.
- `subsection(title, paragraphs, *, anchor=None, link=None)`: `<section class="subtext" data-component="subsection">` with `h3` and `.prose`; `link` is (label, `Url`) and stands as the last paragraph.
- `site.css`, beside `.text`: 24px above a subsection, 8px between its heading and text, `break-after: avoid` on the heading, and `min-height: var(--target)` as inline flex on the link. 24px, because sections are only 32px apart on a phone.
- Glossary links pass `render_html.source_url` and then `href()`, as today. Addresses written in the page use `href()` alone: `search.dip.bundestag.de` is not in `SOURCE_HOSTS`, so `source_url` would refuse it.
- `dev/komponenten.html` shows a section with subsections.

### DESIGN.md

- "Long text pages", first paragraph: add Quellen und Methode, and say that it takes a Stand line because it shows how many Sitzungen have a Dossier.
- New bullet: "**Subsections.** Where a section holds many short texts, such as sources, rules or terms, each has a `heading-3`, 8px, then its paragraphs, 24px apart, with no line and no box. Other pages may link one. A link to its source stands last, on its own line, as a full target."
- Inventory, row "Text page": add `.subtext`, `heading-3` and `--s2`. Add a row for `fact_list` (`.facts`), which is built and used but missing there.
- Decisions Log: one row, "Proposed in the restyle of Quellen und Methode".

### Content that changes

Everything `scripts/compare_page_content.py` reports beyond this list is a defect.

- Shell: header, navigation, footer, skip link, theme control; the footer's links to Sitzungen, Gesetzesvorhaben and Abgeordnete are in the navigation. New contents list.
- Title and heading. "Zuletzt erzeugt" goes, the Stand line comes.
- "Veröffentlicht" becomes "Erzeugt", "Daten abgerufen" becomes "Ältester Abruf" or "Abgerufen", times are German.
- The four source names in the Datenstand lose their links and gain "Quelle:".
- "Primärquellen" becomes "Quellen", with the sentence on the leading source and the entry for the MdB-Stammdaten.
- The five uppercase labels go. Checked one by one: "Namentliche Abstimmungen" repeats its heading. "Metadaten-Anreicherung", "Originaldokumente" and "Abgeordnetenprofile" repeat their text. "Maßgebliches Protokoll" does not, so its statement moves into the text.
- "Lizenz und Weiterverwendung" becomes a section; its two column heads go.
- The two closing sentences of the glossaries stand above the terms.
- The footer sentence is reworded as the `data_note`.

### Order of work

1. Tests first, then the wording changes on the old look, as a commit of its own (the pilot's method, L2).
2. The shared layer with its tests, then the page.
3. Render old, wording and restyle from the same inputs with one `SOURCE_DATE_EPOCH`, each into a folder of its own. Compare old with wording and wording with restyle.

`SOURCE_DATE_EPOCH` does not fix `generated_at`, which reads the clock, so that one time may differ.

### Tests

New, in `tests/test_text_pages.py` unless named otherwise:
- `sources.html` joins `PAGES`, which covers the stylesheet, no inline style, title, heading and footer mark.
- Every id: the four kept section ids, `ki-zusammenfassungen`, one per Vorgangstyp and one per term. Ids are unique.
- Every relative link in the `main` of every page in `PAGES` leads to a file of the built site and, with a fragment, to an id there. This closes the TODO "No test follows the links from the text pages".
- The contents list names each section in page order.
- Datenstand: German time in winter and in summer, exact `datetime`, each state word, a missing manifest without an empty `<time>`, "Letzter Versuch" only for partial and unavailable.
- The Stand line with and without a newest Sitzung.
- The entry for the MdB-Stammdaten and the sentence on the leading source.
- `tests/test_render_components.py`: `subsection` with and without link and anchor; `section` with blocks, and unchanged without.

To port, because they match old markup or the old signature:
- `tests/test_build_site.py`: `test_sources_page_explains_speech_ranking_and_text_share`, `test_sources_page_has_a_glossary_entry_per_vorgangstyp`, `MethodikCoverageTests` (`<li><strong>`, `.method-list li:target`). The four coverage cases stay.
- `tests/test_demo_site.py`: the licence test splits at `</table>`; read the section instead.
- `tests/test_global_header.py`: drop the "Quellen" case, since the page has no CSS of its own.
- `tests/_support.py`: take `pages/quellen.py` out of `NOT_RESTYLED`.
- Every call of `quellen.page(features=…)`, in tests and in `build_site.py`.

Browser: `sources.html` joins `tests/text_pages_browser_fixture.py`, with a manifest that shows four different states and a known coverage. `tests/text_pages_browser_check.js` adds the subsection links to its targets. It runs at 1280, 375 and 320px, light, dark and print. Its sideways check cannot fail on emulated phones (TODOS.md), so fix that first, or the 320px result says nothing. Then one jump to a glossary term.

### Failures

| What goes wrong | What happens |
|---|---|
| No manifest | "Erzeugt" is left out; each domain reads "Nicht verfügbar" |
| No newest Sitzung | Stand line "lokaler Build" |
| Catalogue unknown | "Wie viele Sitzungen fehlen, ist für diesen Build nicht bekannt." |
| A time that is no timestamp | The helper prints it as it is; the manifest check refuses it before |
| A glossary term with an address off the allowed hosts | The build stops, as today |

### Also update

- `docs/project-documentation.md` (row `sources.html`), the comment block "PAGE: sources.html" in `build_site.py` (it names a table that is gone), the docstring of `compare_page_content.py` ("Veröffentlicht:").
- TODOS.md: done are the label column of `.method-list` with its licence table, the 16px and 14px texts in `#lizenz`, and the links test above. New: the links "DIP Plenarprotokoll API" and "DIP-API-Basis" open API addresses that need a key, so a reader likely gets an error. README links the DIP API help page. Not checked, because this work makes no requests to DIP.
- `docs/plans/render-layer-and-order.md`: result of step 9 under L2.

### Not in this change

- The wording of the licence layers waits for the owner; `LICENSE-DATA.md` and `LICENSE-DATA.de.md` stay untouched.
- The entry on KI-Zusammenfassungen and the `summaries` row go with slice 5, which removes the summaries.
- The words "Debattenprofil auf der Puls-Seite": they go when step 7 restyles that page.
- The Daten page (step 10), and the link label "Quellen" on pages with the old header.

### Alternatives

- **A component "entry"** as first planned: rejected, see decision 1.
- **`fact_list` for sources, rules and terms too:** it needs no new level, but its text column is about 390px wide, narrow for rules of more than 800 characters, and a term would not be a heading a screen reader can jump to.
- **Folded terms:** shorter page, but DESIGN.md says never to fold a source or a count for looks, and a link into a closed term needs script.

### Trade-offs

The page is long: about 16,800px at 375px in the mock-up. The contents list and the anchors carry that. On a desktop the two fact lists are taller than tables would be.

### What can't be undone

Nothing: it is a rendered page before the first release, and a revert restores it.

### What's still uncertain

- Whether the two DIP API addresses show a reader anything useful (see TODOS above).
- The mock-up used the real texts and `site.css`, but short stand-ins for the lead and the last section. The browser check settles the real page.

## Needs the owner

Nothing blocks the work. The wording of the licence layers was already waiting and stays as it is. The "Subsections" bullet adds to `DESIGN.md` with existing tokens and departs from nothing; the owner sees it in the PR.

## Review record

Reviewed with `/autoplan` on 2026-12-31, the owner away. The decisions above were taken by accuracy and quality and are open to the owner.

- One read by another model (gpt-6.1-sol through Codex) of the whole plan and the branch's diff: no points. It ran no tests.
- Mock-up in Chrome at 320, 375 and 1280px, light only, outside the repository. It led to decisions 1 to 3.
- Not run: the owner's approval step, a search for prior art outside the repository, any request to DIP, dark mode and print.
