# The last DIP kind differences (TODOS item 6)

Read 2026-12-11. Item 6 of "Turns DIP types otherwise: what the build of 2026-11-23 leaves open" said 49 sitting/kind differences against DIP were unread. The v20 `a1-classification-diagnostics.json` holds **39** rows: 32 sittings, 21 Kurzintervention and 18 Erwiderung rows, 46 units behind them.

## What was read, and how

- **Census** ([census.py](census.py) → [census.tsv](census.tsv)). Each row is a per-sitting count difference (`speech_kinds.dip_mismatches` over `validate_dip_protocol.printed_kind_counts`), not a unit. The census re-parses each sitting's cached XML with the shipped reviewed list. It collects the printed units of the row's kind as `printed_kind_counts` does, and it fails unless their count is the row's `xml`. It matches them to DIP's Aktivitäten of that kind by person, then page and quadrant, then within one page. Each unit left over is a row: `dip_only` (+1) or `store_only` (−1). The rows of each diagnostics row must sum to `dip − xml`. Every unit has an identity: exact, near, pinned (an entry names the Aktivität), or read by hand in the XML (`identity_note`). None is left unresolved.
- **Two blind readings** ([packet.md](packet.md), [reading-1.tsv](reading-1.tsv), [reading-2.tsv](reading-2.tsv), the protocol of `docs/plans/split-reden.md` section 2). The packet has 13 shuffled items:
  - the 6 unread units;
  - Brandner's reply to Lauterbach in 20/22 (D7);
  - 6 hidden controls already decided by agreeing readings (18/197, 19/26 Kurzintervention; 19/107, 20/17 Erwiderung; 19/61 Rede; 20/32 Erklärung).

  It shows neither the stored Kind nor DIP's type. Its key is in [packet-key.tsv](packet-key.tsv). **Both readers got all 6 controls right.**
- **Withheld units** were not read (D4). Their outcome is the owner's either way.

## Tally

| Cause | Rows | Units |
|---|---|---|
| `recorded`: an existing entry names DIP's Aktivität for the unit | 16 | 18 |
| `cut`: DIP's Aktivität stands after the protocol's cut (E16): 19/55, 21/59, 21/65, 21/105 | 8 | 13 |
| `dip_error`: both readers say the stored Kind, high; DIP types it otherwise | 2 | 2 |
| `owner` | 13 | 13 |
| `listed`, `no_entry_kind` | 0 | 0 |

**DIP errors**, listed in `scripts/reviewed_units.json` as the rules store them, and in `docs/source-errors.md` C9:

- 18/231 `ID1823100600` Hänsel: Kurzintervention. DIP lists a Zwischenfrage (465120).
- 20/41 `ID204106100` Bayram: Erwiderung. DIP lists nothing for the turn.

## For the owner

Withheld units. The parser refuses the nested turn, so the unit is withheld. These were located in the XML but not read twice (plan D4); the chair's words are quoted in `census.py` HAND only for 18/10 and 19/32:

- 18/10 `ID1801002600:2`: Liebich's Kurzintervention and Bartz's Erwiderung, inside Bartz's Rede.
- 18/21 `ID1802102900`: Schmidt's Erwiderung, inside Birkwald's withheld Kurzintervention.
- 18/83 `ID1808302100:2:2:2`: Tempel's Kurzintervention and Mayer's Erwiderung, inside Mayer's Rede (withhold entry).
- 18/184 `ID1818402200`: van Aken's Kurzintervention, inside Lämmel's Rede.
- 19/32 `ID193207500`: Nolte's Kurzintervention and Körber's Erwiderung, inside Körber's Rede.

Read alike, but at least one reader hedges:

| Unit | Stored | DIP | Reader 1 | Reader 2 |
|---|---|---|---|---|
| 18/30 `nested:ID1803004800:2` Petzold | Zwischenfrage | Kurzintervention | Kurzintervention, low | Kurzintervention, medium |
| 19/188 `ID1918809900` Vieregge | Erwiderung | nothing | Erwiderung, medium | Erwiderung, medium |
| 20/22 `ID202201100` Lauterbach | Kurzintervention | § 30 Erklärung | Kurzintervention, medium | Kurzintervention, medium |
| 20/140 `ID2014016300` Wagner | Erwiderung | nothing | Erwiderung, medium | Erwiderung, low |

Notes on the four:

- **18/30 Petzold.** The chair calls it a Zwischenfrage, but Brandl's Rede had ended, and then lets him make "seine Anmerkung". The Zwischenfrage comes from an existing `name_zwischenfrage` entry for `ID1803004800` (name-tag-speakers entry 70), and no `name_kurzintervention` kind exists, so a Kurzintervention would need a code change. Brandl's reply `ID1803004900` is already listed `erwiderung` (adjudicated 2026-11-23).
- **20/22 Lauterbach.** The chair grants "eine Kurzintervention" after a persönliche Erklärung was requested. The Inhaltsverzeichnis labels it "Erklärung nach § 30 GO".
- **19/188 Vieregge and 20/140 Wagner.** Both stand where the Erwiderung goes, but each mostly declines to answer, and both readers find `other` arguable.

20/210 Gottschalk stays with item 14(a). The XML prints no page for his turn. DIP lists a § 30 Erklärung for him (1708898, p. 27259B).

## Replay

The replay followed README "Validate a data correction". The baseline is a `cp -cR` of the main checkout's `.context/site` (v20 reports). It was replayed with `--offline --repersist` and compared with `compare_store_values.py --cohort all` and [unit_diff.py](unit_diff.py).

- **No count moves.** Reden, Beiträge and every Kind are the same overall and per sitting, and so are the facts and the pages. **0 units change Kind.** The two entries record what the rules already store, so only the reviewed digest of 18/231 and 20/41 changes. The compare also shows 9 withheld units moving from `refused_nested_contribution` to `reviewed` (18/127, 18/158, 18/159, 18/160, 19/18 and others): they come from main's v0.48.27.0 (#270), which the v20 baseline predates, not from this branch.
- **Diagnostics:** 39 rows before and after, identical. No entry closes a row, because the count check compares counts and DIP's count stays the same.
- **`reden_dip_types_otherwise`** is empty in the v20 baseline and holds one row after: 18/54 `ID1805401600` Tauber. This branch does not cause it. The v21 report of main without this branch's entries has the same row (`speech_kinds` version 20 → 21 between the baseline build and main, TODOS item 5 "Guard reach": DIP lists his Rede one page off). Both readings of 2026-11-23 call it a Rede (`docs/plans/beitraege-as-reden/reading-A.tsv`, `reading-B.tsv`). It needs a `rede` entry, which is outside this item.
