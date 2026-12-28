# What became of a motion or bill: DIP's decisions in the store

Plan, 2026-12-28. Covers the TODOS entry "Gesetzesvorhaben: decisions and committees into the store" and point 1 of its open points. Schema 23, export format 46.

## Question it answers

"What became of this motion or bill, who brought it in, and what did the Bundestag decide on the way?" The export could say it for the 334 of 4,532 motions with a namentliche Abstimmung.

## Which positions are stored

Measured on the 813 cached reports (43,845 positions, 22,285 of them with 23,292 decisions):

| Position | With a decision | Stored before |
|---|---|---|
| under a Tagesordnungspunkt, or of a Gesetzgebung | 15,130 | yes |
| without a Tagesordnungspunkt, of a Vorgang the store holds | 1,710 | no |
| without a Tagesordnungspunkt, of any other Vorgang | 5,445 | no |

A motion referred or decided without a debate has no Tagesordnungspunkt. Leaving it out would make every count of outcomes a count of debated motions only. New rule (`validate_dip_protocol.positions_without_item`): a position without a Tagesordnungspunkt is stored when it belongs to a Gesetzgebung, an Antrag or an Entschließungsantrag, or when DIP records a decision or a referral on it. So for these three types a missing decision means that DIP recorded none on the day the sitting was fetched. DIP adds decisions late, and a cached sitting is not fetched again for them (TODOS.md). Left out: questions, notices and Unterrichtungen on which nothing was decided.

Runner-up: store all 43,845. The rule would be simpler, but it adds 12,583 oral questions as Vorgänge without a state, and questions are a table of their own to come.

## Schema

`proceeding_positions`: `abstract` (DIP's note on the step, whitespace cleaned), `protocol_id` (the sitting, for a position without a Tagesordnungspunkt), `is_supplement` and `is_continuation` (`nachtrag`, `fortsetzung`).

`proceeding_documents`, key (`proceeding_id`, `document_id`): the Drucksachen of a Vorgang, from its Tagesordnungspunkte and the lists staged in `data/dip-bulk/`. It leads from "20/1234" to the motion: 5,827 of 5,864 Anträge have exactly one paper of the type Antrag there.

`position_decisions`, one row per entry of `beschlussfassung`, key (`proceeding_position_id`, `rank`): `tenor`, `vote_method` (NULL where DIP names none, which is no statement that hands were shown), `majority`, `note`, `document_numbers` (as DIP writes them), `page`.

`position_referrals`, one row per entry of `ueberweisung`, key (`proceeding_position_id`, `rank`): `committee`, `committee_short`, `is_lead`, `referral_type`.

`proceedings`: `wahlperiode`, `status` (`beratungsstand`), `status_as_of` (the day this project asked DIP), `last_document_date` (`datum`; DIP: "Datierung des letzten zugehörigen Dokuments"), `initiators_json` (`initiative`).

`proceeding_promulgations`, one row per entry of `verkuendung`: `kind` (`einleitungstext`), `signed_on`, `promulgated_on`, `citation`, `pdf_url`. `proceeding_effective_dates`, one row per entry of `inkrafttreten`: `date`, `note`. Both key (`proceeding_id`, `rank`).

DIP's words are stored as they are. There is no derived outcome column: `status` is DIP's own final word, and a tenor has 64 spellings whose reading would be a judgement of ours. NULL means unknown: the record was not fetched, or DIP gives no value. `status_as_of` tells the two apart.

## Fetch

`vorgang_cache_record` keeps the new fields in one block, `stand`, with `abgerufen`, the day of the answer. A refetch replaces the block whole, so a value DIP withdrew goes; an empty answer replaces the block alone and no label. A new module `scripts/dip_vorgaenge.py` names the ids an online build asks for:

1. every Vorgang the store will hold whose cached record lacks the state fields;
2. every one whose record is no younger than a stored sitting that deals with it;
3. every one whose state is still open and that belongs to the newest or the preceding Wahlperiode, when its record is seven days old. "Verkündet" stays open until DIP names the Inkrafttreten.

`refresh_vorgang_cache` fetches them last, the highest id first. The first online build on an old cache asks for about 15,000 ids in 300 requests, and DIP stops answering after about a hundred, so a first fill takes several builds. A replay whose cache lost a state the store knows is refused, and the store gate counts `proceedings_without_state`. The final states are a closed list; an unknown one counts as open and is asked again.

## Recipe

`r11-ausgang`: Anträge, Entschließungsanträge and Gesetze that came up in a stored sitting, per Wahlperiode, initiators and state, every row in the CSV.

## Steps

1. Cache record and id targets, tests first.
2. Schema, persist, guard for older stores.
3. Export: column sources, table descriptions, codebook, recipe.
4. Replay against the baseline, a sample read against DIP in each Wahlperiode, figures in `docs/data-methods.md` and the CHANGELOG.

The pages keep reading `position_details` from the cached reports; their move onto the store is a later step.
