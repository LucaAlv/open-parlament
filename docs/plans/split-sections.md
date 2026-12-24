# Sections of the XML that hold several debates

Read 2026-12-24 and 2026-12-25 on the 813 XML files of the reference store. The error is E23 in `docs/source-errors.md`; the borders are the `section` entries of `scripts/reviewed_units.json`, and `validate_dip_protocol.split_sections` applies them.

## Why a reviewed list and not a rule

- The Inhaltsverzeichnis alone is no safe sign of a border. It also changes its title inside one debate: 19/33 lists the last two speakers of a debate under the next one (E20), 21/6 has shifted names (E21), 20/54 lists single Reden elsewhere.
- In the second reading of a budget it shows no border at all: every debate of the day is listed under "Tagesordnungspunkt II" or "Tagesordnungspunkt I". Only the chair's call and the printed heading part them.
- A call alone is no safe sign either. The chair also announces an item early (18/56), breaks off (19/178), or comes back to an earlier item for the result of a vote (19/153 to 19/223, 20/38).

So each border was read, and an entry quotes the words the new debate begins with. If the XML of a sitting changes there, the entry no longer fits and the run stops.

## What an entry does

- **`begins` with words:** everything from the paragraph that opens with them becomes a Tagesordnungspunkt of its own, `item` its `top-id`. The paragraph stands after the last word of the Rede before: at the end of that `<rede>`, or loose in the section.
- **The next section already has that `top-id` and prints no heading:** the part joins it (19/4, Tagesordnungspunkt 3).
- **`begins` empty:** the first debate of the section stands under a wrong `top-id`; the item is renamed. The report keeps the printed one as `source_top_id`.
- Rede ids, texts, kinds, pages and speakers do not change. Only the item does.

## Labels

- The label is the one the Inhaltsverzeichnis gives, in the spelling the store uses for a `top-id`: "Einzelplan 16", "Tagesordnungspunkt 29", "Schlussrunde".
- **First reading of a budget:** the heading of the Haushaltsgesetz stays on "Tagesordnungspunkt 1", and each Geschäftsbereich gets its "Einzelplan NN", as the XML itself does since 20/50. Where the day begins with a Geschäftsbereich, "Tagesordnungspunkt 1" has no Rede.
- **The "Allgemeine Finanzdebatte" stays with "Tagesordnungspunkt 1"** (18/28, 18/119, 18/185, 19/31). It is the debate on the minister's speech that opens it, and the chair calls nothing between the two. In 18/49 the two stay apart, because there the XML prints no section and the Inhaltsverzeichnis was all there was.
- **Second reading of a budget:** each debate keeps "Tagesordnungspunkt II", "Tagesordnungspunkt I" or its "(Fortsetzung)", as the debates the XML parts itself in the same sittings do. The Einzelplan stands in the heading, printed after the chair's call.

## Split: 33 sittings

18/18, 18/26, 18/28, 18/29, 18/30, 18/31, 18/36, 18/41, 18/42, 18/43, 18/47, 18/49, 18/50, 18/51, 18/52, 18/60, 18/68, 18/69, 18/70, 18/95, 18/119, 18/120, 18/121, 18/122, 18/185, 18/188, 18/212, 18/221, 19/4, 19/18, 19/31, 19/46, 19/98.

- **18/60, Tagesordnungspunkt 5** has no call in the XML: its heading follows the close of the sitting inside the last Rede of Tagesordnungspunkt 19. The Inhaltsverzeichnis and the pages (5535 to 5550) show the border.
- **18/51, Einzelplan 11:** the Inhaltsverzeichnis lists the 12 Reden only under "Tagesordnungspunkt 1: (Fortsetzung)". The chair calls the Einzelplan. A comparison of item and Inhaltsverzeichnis therefore keeps listing these 12.

## Read and not split

- **One debate, held by subject:** 18/11, 18/12, 21/3, 21/4, 21/5, 20/10 (a Regierungserklärung), 18/196 (two items debated together).
- **The Inhaltsverzeichnis is the wrong side:** 19/33. The chair names `ID193305200` and `ID193306900` as the last speakers of the debate they stand in.
- **No border at the call:** 18/56 (the Fragestunde has its own section), 19/178 (the chair breaks off; Einzelplan 10 has its own section), 19/46 Einzelplan 30 (the Einzelpläne 32 and 60 follow without a debate).
- **Part of the same item:** 18/215, 19/83 and 19/134 (Geschäftsordnung or Erklärungen on the item under debate).
- **A Redner, not the chair, names the Einzelplan:** 20/24, 20/42, 20/120, 21/23, 21/93, 21/113.
- **Single Reden the Inhaltsverzeichnis lists elsewhere:** 19/65, 19/68, 20/6, 20/31, 21/6. Not a second debate; TODOS.md, "Reden that stand under another Tagesordnungspunkt than the Inhaltsverzeichnis names".
