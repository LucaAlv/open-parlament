# Issues and milestones for the day of the first release

Drafts, written 2027-01-02 from `TODOS.md` and counted on the store of that day. Nothing here is on GitHub yet. `docs/release-day.md`, step 11, opens them. In each file, line 1 is the title and the rest is the text. Delete this folder in the pull request that opens them.

## Before opening

The figures carry their date, so they stay true. Check what may have been fixed since. Delete the file of an issue that should not be opened, because the commands open every file here:

| File | Do not open it, or shorten it, when |
| --- | --- |
| `data-quality/04` | `SELECT COUNT(birth_year) FROM mps` is no longer 0 |
| `data-quality/05` | the Stammdaten were fetched again (`mdb_stammdaten_stand`) |
| `data-quality/08` | the DIP lists of Drucksachen were fetched again; fewer than 92 have no type, date and title |
| `data-quality/03`, `07`, `09`, `10`, `11` | `TODOS.md` strikes the entry |
| `contributor/01` to `06` | the named line of code has changed |

## Milestones

The three stages of the roadmap at the top of `TODOS.md`. Stage 1 is the release itself, so it needs none.

| Title | Description |
| --- | --- |
| Website | The public site: find a sitting, a person, a law or a vote, and see where each figure comes from. |
| Further analyses | Terms over time, reactions in the chamber, and participation in roll-call votes. |
| Before 2013 | Wahlperioden 1 to 17, which the Bundestag does not publish as structured files. |

No dates: nobody has promised any. The `data-quality` issues get no milestone.

## Left out on purpose

- Wording and layout of the site: it is not public yet.
- Written declarations after § 31 GO as an issue of their own: a missing table, not a wrong figure. `data-quality/02` names them.
- Speech kinds that are a judgement call: decided in `docs/adr/0004` and its amendments.
