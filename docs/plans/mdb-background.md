# Background of the MdBs from the MdB-Stammdaten

Todo: "Gender, birth year, profession and constituency of the MdBs" (`TODOS.md`). Branch `claude/mdb-background`, 2027-01-02. Store schema 28, export format 60.

## Why

The release cannot say who speaks by gender, age, profession or Land. `mps` has five columns for it (`birth_year`, `gender`, `profession`, `wahlkreis`, `bundesland`), filled only from abgeordnetenwatch.de and empty in every row of the reference store. The official file with these facts is already cached and read for the seats.

## Measured in the cached file (Stand 29.04.2026, 1,498 MdBs and 2,815 Mandate since WP 18)

| Field | Finding |
| --- | --- |
| `GESCHLECHT` | männlich 977, weiblich 520, divers 1, never empty |
| `GEBURTSDATUM` | TT.MM.JJJJ for all |
| `BERUF` | 1,459 filled, up to about 110 characters, 4 with a doubled space |
| `MANDATSART` | Landesliste 1,642, Direktwahl 1,173 |
| `WKR_NUMMER`, `WKR_NAME`, `WKR_LAND` | together or not at all; missing for 396 Mandate, all Landesliste |
| `LISTE` | Land code; filled for every Landesliste and for 276 of 1,173 Direktwahl |
| `LISTE` against `WKR_LAND` | differ twice (11004728 WP 19, 11005316 WP 20); stored as the file has them |
| Direktmandate | one per Wahlkreis and Wahlperiode: 299, 299, 299, 276 |
| (MdB, Wahlperiode) | unique |

## Data

Two tables, written with the seat tables in the same transaction from the same file, empty without it:

- `mdb_angaben`: `mdb_id` (key), `birth_year` INTEGER, `gender` (`männlich`, `weiblich`, `divers`), `profession` (free text at the file's Stand, NULL where empty). One row per MdB with a Mandat since WP 18. The year only: no analysis needs the day.
- `mdb_mandate`: `mdb_id`, `wahlperiode` (key), `mandatsart` (`Direktwahl`, `Landesliste`), `wahlkreis_nummer` INTEGER, `wahlkreis_name`, `wahlkreis_land`, `landesliste`, the last two as Land codes of the file. One row per MdB and Wahlperiode. The constituency of a Landesliste Mandat is the one the person stood in, not one they won; the dictionary says so.

`mps` loses the five columns. `person_overview` gains `gender` and `birth_year` over its `mdb_id`.

Checked before a fetched file replaces the cache, like the seats (`stammdaten.seat_rows`), so a changed file fails the fetch and never a later rebuild: gender and Mandatsart are one of the known words, the birth date is a date, the Land codes are the 16, the Wahlkreis fields come together, a Direktwahl has a Wahlkreis and a Landesliste Mandat a list, no Wahlkreis has two Direktmandate in one Wahlperiode **at the same time** (a by-election would be a second one, later), and the key is unique. An empty gender or birth date is stored as NULL, not refused.

`RELIGION`, `FAMILIENSTAND` and everything else of `BIOGRAFISCHE_ANGABEN` are never read into the records.

## Everything else that changes

- **abgeordnetenwatch.de** keeps the profile link and its match only. The code that read year of birth, sex, profession and the constituency (with one request per person for it) goes, as do the fields in the registry's evidence.
- **Site.** The pages of the Abgeordneten show birth year, profession and, per Wahlperiode, how the Mandat was won and where, from the new tables. The roster shows the newest Mandat. Where the file has no entry, the row is left out as today.
- **Release diff** (`export_moves.py`): `profession` goes on; `birth_year` and `gender` may be filled later; a Mandat row that changes is a move.
- **Dictionary, `DATA.md`, `docs/data-methods.md`, start guides, ADR 0003's source table, `docs/legal/clinic-2026-11/01-anschreiben.md` and `02-…`, the Quellen page and `datenschutz.html`**: name the MdB-Stammdaten as the source of these fields and abgeordnetenwatch.de only for the profile link.
- **Recipe** `r20-frauenanteil`: women's share of the Mandate and of the Reden held as MdB, per Zusammenschluss and Wahlperiode, with the counts behind both shares. Its caveat says that people without a Mandat since WP 18 are not in it, and that one person may be counted in two Zusammenschlüsse of a Wahlperiode.

## Owner

Q12 of 2026-11-06 says no new third-party data enters the release. The source is in the release already and the fields are in the schema already, but the entry asks for the owner's word, so the PR's first line reads: "Merging this decides: the release states gender, birth year, profession and constituency of the MdBs, from the Bundestag's own file (Q12)."

## Checks

- Tests first: reader, each refused defect, both tables, `person_overview`, pages, recipe, release diff.
- Replay on a clone of the baseline with `compare_store_values.py`: persons, Reden, votes and seats must not move; the new tables must hold 1,498 and 2,815 rows with the counts above.
- The pages at 375 and 1280 px, light and dark.
