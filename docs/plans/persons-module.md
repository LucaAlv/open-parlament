# One Persons module over the person registry

Plan for the TODOS.md entry of that name, on top of `claude/reden-module-dde794`. Written and reviewed (/plan-eng-review) on 2026-12-31, built by 2027-01-01.

## Before

- `mp_canonical.has_page` of the export was `canonical_id in set(mp_lookup.values())`. `mp_lookup` is the link map `collect_abgeordnete` builds for the renderer; a build without Personenseiten handed over an empty one, and the export's input hash did not cover it.
- "Has a Personenseite" was decided in two steps: `page_eligible or membership` inside `collect_abgeordnete`, then `has_abgeordnete_page(mp)`, which added the counts of the pooled row.
- The keys `aw:`, `xml:` and `dip:` were built in `derive.vote_member_identity`, `persist_store.mp_identity`, `person_registry.mp_keys` and `_mp_external_ids`, `render_html.mp_page_href`, `member_rows.alias_superseded_dip_keys` and `validate_dip_protocol.unit_identity`.
- The map from an `mps` record to its person was built by `facts.ensure_canonical` (a TEMP copy), `_run_export` and `collect_abgeordnete`.
- `member_rows`, `data_export`, `build_site`, `validate_store_gate` and `compare_store_values` queried the registry tables themselves.

## Shape

- **`scripts/derive.py`**, section Personenkennung, builds the keys: `aw_key` (with the trusted-aw rule), `dip_key`, `xml_key`, and `mp_identity`, the key a source record is stored under.
- **`scripts/person_registry.py`** owns `person_records`, `person_bindings` and `person_aliases`. It alone names them in SQL.
- **`scripts/persons.py`** (new, layer "reader") answers what pages, export and facts ask about a person: `CANONICAL_SQL` and `person_of` (the map), `memberships` (who sits or sat in the Bundestag), `with_page` (the predicate).

## The predicate

A person has a Personenseite when the registry can show them and one of these holds:

1. an occurrence of theirs is bound as a Rede or Beitrag, also one a later build no longer holds;
2. DIP lists or listed them as an MdB (`registry.roster_member`);
3. they are a current or former MdB by the roll calls and the MdB-Stammdaten (`memberships`).

"Can show" means a current `mps` record or a former record that still speaks for them (`registry.former_records`). The emptied record of a shared Redner-ID is neither: its address redirects.

On the store of 2026-12-30 this gives the same 1,582 persons as the link map (1,566 spoke; 8 come from rule 3 alone; one person who fits a rule has only an emptied record).

## Steps, one commit each, figures and links unchanged

1. **Keys** in `derive`; `persist_store.mp_identity` goes. The page link reads a superseded DIP id as its successor (`registry.speaker_keys`), so `alias_superseded_dip_keys` goes. A code rule refuses an f-string that starts with a prefix outside `derive`.
2. **Map**: `persons.person_of` and `CANONICAL_SQL`; the facts engine reads a TEMP VIEW, the export fills its table from the same SQL.
3. **Registry reads** move behind functions of `person_registry`; a code rule holds the three tables.
4. **Predicate**: the Mandat rules move from `member_rows` to `persons`; `with_page` decides; `collect_abgeordnete` carries the answer as `has_page`; `has_abgeordnete_page` goes.
5. **Export**: `has_page` from `with_page` on the copy it publishes; the `mp_lookup` parameter goes; the codebook text follows; the exporter hash covers `persons.py`, `person_registry.py` and the corrections file.
6. **Books**: TODOS.md, slice 9 of the A4 plan, docs.

## Cases to hold with a test

- A person on roll calls only: no page without a proven Mandat, a page with one.
- A person whose Rede a later build no longer holds, and one known from a former roster record.
- The emptied record of a shared Redner-ID: no page.
- A superseded DIP id in a speaker's link reaches the successor.
- An abgeordnetenwatch id found by name gives no key anywhere.
- The export's `has_page` equals the pages `collect_abgeordnete` names, with no link map in sight.
- `with_page` prints nothing: the "mandates: ..." line of the build log stays one per collected list.

## Decisions (the user was away)

| Question | Decision and reason | Runner-up |
| --- | --- | --- |
| One file or two? | `persons.py` beside the registry. The predicate needs roll calls, Mandate and Reden, which lie above the registry's layer (`reden` imports it). | Everything in `person_registry.py` (2,016 lines already, and an import cycle with `reden`) |
| Where do the keys live? | `derive`. `derive.vote_abweichler` keys vote members by them and cannot import the registry. | `person_registry`, with `vote_member_identity` handed in |
| Take the export's `has_page` from `collect_abgeordnete`? | No, from `with_page`, which the page list reads too. The rule is then readable in one place. | Read `mp["has_page"]` of the list the export already pools; shorter, but the rule stays inside 270 lines of page building |
| A build without Personenseiten? | `has_page` still says what the store says. Every published build has the pages. | 0 for all, as before |
| Drop `mp_canonical`? | No. It is a published table (codebook, `docs/stable-ids.md`, r1 and r3), and the export format stays. | Join `mps.person_id` in the recipes |
| `merge`/`reconcile` writing `mps.person_id`? | Stays. The column is the registry's answer copied to the record; the store writer sits above the registry and cannot be called from it. | A callback handed in by `persist_store` |
| `build_site.speaker_identity`? | Stays. It pairs a cached report's speaker with the re-read one and is no Personenkennung. | Move it to `derive` |
| `compare_store_values` | Listed exception of the table rule: it reads stores of older schemas. | A tolerant reader in the registry for one tool |
| `mp_lookup` | Stays as the pages' link map; TODOS.md records what is left. | Rename it at about 50 call sites while two branches port those pages |

Not included: the thread of `mp_lookup`, `AbgeordneteComponent.after_persist` (goes with "Delete the feature-selection axis"), any schema or export format change.

## Result (2027-01-01)

The store of 2026-12-30 rendered with the code of `claude/reden-module-dde794` (2a309b24) and with this branch (b27caabc): 11,566 files each, every one of the 9,683 pages and 60 CSVs compared. The 50 tables of the published SQLite copy (2,155,314 rows) and the 46 of the build store are equal, and the same 1,582 persons have `has_page`. Eight files differ, by build time, revision, the hashes that follow from them, and the three reworded codebook entries of `mp_canonical`. `with_page` costs the export about 4.6 s of CPU time.
