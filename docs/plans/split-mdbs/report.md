# Split MdBs: 17 persons joined to their MdB-Stammdaten number

Built 2026-12-23 on `claude/join-split-mdbs-c3911b` (cut from main d5dc474). TODOS.md "Placeholder Redner ids put one speaker on two Personenseiten" and "Mandate on Personenseiten: what the first version leaves open", item 1; the MdB parts of both.

Baseline: a clone of the 813-sitting reference store, replayed with `--offline --repersist` by a full copy of main's code and corrections file (sha256 `30974933…`). The replay left the store's content unchanged, so the old figures are the reference store's. Result: a second clone replayed the same way on this branch (sha256 `77355b0f…`).

## Why they were apart

A Personenseite gets its Mandate through the Redner-ID, which `person_registry.mandate_owners` reads from `mp_keys`.

| Group | MdBs | What the XML prints | Effect |
|---|---:|---|---|
| A | 8 | a provisional Redner-ID; Träger and Warken also their own | no record held the Stammdaten number beside the provisional one, so "Nicht zugeordnet"; Träger and Warken had a second page |
| B | 9 | no Redner-ID of their own | "Nicht zugeordnet" |

Each has a reviewed `same_person` entry in `scripts/person_corrections.json`, the Stammdaten number first. Group A is a source error (`docs/source-errors.md`, E15). Group B is not: the XML prints no id for them (Friemann-Jennert's one Rede stands under the shared 999990108, E7).

## Evidence

The entries carry it per person. In short:

- **Group A.** All 813 XML files, every `<redner>`: each provisional id is printed for this name and Fraktion only, no sitting prints both ids, and no other MdB in the Stammdaten has the surname.
- **Group B.** Beyond the name, DIP and the Stammdaten agree on the Fraktion and the complete list of Wahlperioden, those before 18 included; DIP's first and last activity and every Stimme lie inside the mandates.

**Independent reading, 2026-12-23: all 17 agreed.** A second reader, given only the id pairs and the sources and not the first reader's evidence, scanned the XML, the Stammdaten, DIP's records and the store for reasons against each join and found none. 18/20 has no cached XML, so neither reader saw it.

| Name | Ids | Reden | Beiträge | Stimmen (records) | Page |
|---|---|---|---|---|---|
| Carsten Träger | 11004426, 999190001 | 58 and 9 → 67 | 24 and 2 → 26 | 0 → 685 | `p-000787`; two old pages redirect |
| Nina Warken | 11004437, 999980202 | 84 and 1 → 85 | 89 → 89 | 0 → 675 | `p-000813`; two old pages redirect |
| Bettina Bähr-Losse | 11004640, 999980100 | 7 | 3 | 52 | `p-000241` |
| Rainer Hajek | 11004641, 999980101 | 1 | 0 | 52 | `p-000396` |
| Mathias Edwin Höschel | 11004642, 999980102 | 2 | 1 | 42 | `p-000445` |
| Christian Natterer | 11004961, 999990104 | 1 | 0 | 59 | `p-002309` |
| Kristina Nordt | 11004966, 999990107 | 2 | 1 | 39 | `p-002316` |
| Christopher Gohl | 11004968, 999990110 | 2 | 0 | 25 | `p-002196` |
| Agnes Alpers | 11004002, DIP 1004 | 0 | 0 | 73 | `p-002003` |
| Bernhard Schulte-Drüggelte | 11003629, DIP 416 | 0 | 0 | 211 | `p-000724` |
| Boris Gamanov | 11005463, DIP 7901 | 0 | 0 | 100 | `p-005703` |
| Johannes F. Kretschmann | 11005319, DIP 7879 | 0 | 0 | 11 | `p-003452` |
| Ronald Pofalla | 11001726, DIP 685 | 0 | 0 | 69 | `p-002004` |
| Uwe Foullong | 11005460, DIP 7898 | 0 | 0 | 7 | `p-006370` |
| Wolfgang Wetzel | 11004960, DIP 7168 | 0 | 0 | 62 | `p-002408` |
| Zeki Gökhan | 11004972, DIP 7218 | 0 | 0 | 3 | `person-v1-e366…` |
| Maika Friemann-Jennert | 11004967, DIP 7189 | 1 | 0 | 35 | `p-002185` |

The Stimmen column counts roll-call records. A page's "Namentliche Abstimmungen" counts cast votes: 675 for Träger, 615 for Warken, 0 for Alpers (73 not cast) and Foullong (7 not cast).

## Figures that move

| Figure | Old | New | Why the new value is more correct |
|---|---:|---:|---|
| Persons with at least one record | 1,878 | 1,868 | Träger and Warken were seven persons each, now two (below) |
| `abgeordnete/` pages | 1,607 | 1,605 | two pages of provisional ids, two second pages; four old addresses redirect, two new addresses (`p-000787`, `p-000813`) take over |
| "Nicht zugeordnet" pages | 29 | 12 | 17 joined |
| `person_aliases` | 18 | 20 | |
| `erste-reden`, 2019-W19 | 3 | 2 | Warken counted a second debut under 999980202; percentile 0.75 → 0.625 |
| `erste-reden`, 2018-W05 (debut rows) | 34 | 33 | Träger counted a second debut under 999190001. The week is incomplete in both stores, so no value is stored |
| `erste-reden`, 2021-W45 and 2021-W46 | | | value unchanged, percentile +0.009: a baseline week holds one debut fewer |
| `fact_sources` | 2,916 | 2,915 | the second debut's receipt |
| Recipe r1, all rows | 2,898 | 2,896 | the two persons' rows merged; the five shown rows are unchanged |
| Recipe r3, all rows | 1,521 | 1,521 | four rows now read "Carsten Träger" / "Nina Warken" for "Träger, Carsten" / "Warken, Nina", one of them under `p-000813` instead of a pageless person; the five shown rows are unchanged |

Unchanged: Reden (61,786), Beiträge (46,742), `vote_members`, `votes`, `vote_fractions`, `mps` rows, withheld units, Redeanteil, Abweichler. The R1 and R3 rows of group B and the six provisional-only MdBs do not move.

## Grouping

- **Only Träger's and Warken's records changed person.** Each new group is the union of six old ones: the speaker records of both ids and four roll-call records (name and party, three bundestag.de profiles). The roll-call records carry 685 and 675 Stimmen, which stood on persons without a page.
- **Without history:** `match_rows` over the replayed store's live records gives exactly the stored grouping, and `mandate_owners` over it matches the same 1,488 MdB ids.
- **From scratch:** a clone without its store file, replayed by this branch's code, holds the same Reden, Beiträge, Stimmen and `erste-reden` values. It lacks 11 DIP roster records and one row for an unknown voter, because an offline build keeps roster records only from an existing store. Among the records both stores hold, the grouping is the same but for Jan Wenzel Schmidt, whose join runs over one of the missing records. Four of group B (Alpers, Gamanov, Pofalla, Foullong) need theirs, so a first build needs DIP's roster; the joins of group A do not.
- **Second replay:** same `person_records` grouping, aliases and page count.

## Review checklist (docs/agents/review-checklist.md)

Data and documents only; no function changed. Items on sibling paths, derived columns, input shape and interrupted runs apply to code and have nothing new to ask. Checked: order and history (above); claims (`docs/source-errors.md` E15, `docs/data-methods.md`, `docs/stable-ids.md`, `scripts/data_dictionary.json`); neighbour binding (the evidence and second reading; 17 joins made, none else). No browser check: no rendering code changed. The full test suite passes; the store gate (`scripts/validate_store_gate.py`) was not run.

## Left open

- **Träger's and Warken's DIP record stays a person of its own** (DIP 8159, 8249), with no Reden, Stimmen or page. DIP holds each only under the government office, so the store has no MdB roster record for them and their page has no DIP biography. Same as on main; TODOS.md "List MdBs in a government office as Abgeordnete". **Joined 2026-12-26** by DIP's activities (`docs/plans/person-matching/report.md`, part (b)).
- **12 pages still say "Nicht zugeordnet":** the second pages of Fabritius, Hollnagel, Lamers, Maas, Nüßlein, Pasemann and Sekmen; Mende (shared Redner-ID, needs `own_ids`); Naser, Stefan Glaser, Winter and Königshaus (no entry in the Stammdaten to assign).
- **Government members, Bundesrat members and guests** with provisional ids wait for the owner's decision on government roles.
