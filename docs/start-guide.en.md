# First steps with the data

*Deutsche Fassung: `README.de.md`.*

This dataset makes the plenary records of the German Bundestag ready for analysis: {{sittings}} sittings between {{from}} and {{to}}, {{speeches}} speeches with speaker, agenda item and full text, and {{votes}} roll-call votes with the votes of the individual members. The texts and some column names are German; the words you need for this guide are explained below. The codebook, `DATA.md`, is in German only.

## Opening it

- **With SQL:** unpack `{{sqlite}}` (`gunzip -k {{sqlite}}`, on Windows for example with 7-Zip; {{unpacked}} unpacked) and open it in any SQLite tool, such as DB Browser for SQLite, Python (`sqlite3`) or R (`DBI` with `RSQLite`). This file holds every table and is the authoritative one.
- **Without SQL:** every table except the internal `schema_migrations` also comes as `<table>-{{tag}}.csv.gz`. Unpack it and import it into a spreadsheet as text; do not open it with a double click. `speech_overview`, `vote_member_overview` and `person_overview` suit this best: they already hold names and groups. Long speeches in `speeches` do not fit into a cell.
- **With R:** `con <- DBI::dbConnect(RSQLite::SQLite(), "{{unpacked_name}}")`, then `DBI::dbGetQuery(con, "SELECT …")`.
- **With Python and pandas:** `pd.read_sql("SELECT …", sqlite3.connect("{{unpacked_name}}"))`. Read a CSV file with `pd.read_csv("<table>-{{tag}}.csv.gz", keep_default_na=False, dtype=str)`: an empty field then stays empty, and an identifier such as `dip_person_id` does not turn into a decimal number.

## Which table answers which question?

| Question | Table |
| --- | --- |
| Who spoke when, for whom, and on which agenda item? | `speech_overview`, one row per speech |
| What was said? | `speeches.text`; `speeches.id` is `speech_overview.speech_id` |
| How did a member or a parliamentary group vote? | `vote_member_overview`, one row per person and roll-call vote |
| How did a vote end? | `votes`; `application_result` is the outcome of the motion, `accepted` or `rejected` |
| What became of a motion or bill? | `proceeding_overview`, one row per motion or bill with its state, its own printed papers, the last decisions and the roll-call votes |
| How many speeches and votes does a person have? | `person_overview`, one row per person, over all electoral terms together; for a single term, count in `speech_overview` and `vote_member_overview`, there without `vote` = 'absent' (no vote cast) |
| Which printed paper (Drucksache) was debated? | `documents`, joined to the agenda item through `agenda_item_documents` |
| Which policy field was it about? | `agenda_item_politikfelder`, per agenda item |
| Interposed questions, question time, speeches submitted in writing | `contributions`; the `person_id` is in `mps`, joined on `mp_id` = `mps.id` |
| How many seats did a group hold on a given day? | `party_seats`; `party_id` is `parties.id`. A row holds from `valid_from` until before `valid_until`; if that is empty, it still holds. Filter by `wahlperiode` too: on the day the terms change, rows of both apply |
| How old is a member, which gender, profession, constituency? | `mdb_angaben`, one row per member, and `mdb_mandate`, one per member and electoral term; `mdb_id` is in `person_overview` too, there with gender and year of birth. Someone elected from a state list (`mandatsart` = 'Landesliste') did not win the constituency named |
| Which groups were governing on a given day? | `regierungsfraktionen`; match `wahlperiode` as well when joining |

Always join people on `person_id`. Speeches and votes of the same person carry different `mp_id` values; joining on those returns nothing and reports no error.

**German words in the columns:** `zusammenschluss` is the parliamentary group (a Fraktion or a Gruppe), `wahlperiode` the electoral term, `sprechrolle` the office someone spoke in (`bundesregierung` federal government, `bundesrat` the chamber of the states, `weitere` other), `zugehoerigkeit` the group that person belonged to, `abweichung` = 1 a yes or no against the majority of one's own group, `politikfeld` the policy field, `fraktionslos` a member without a group, `herausgeber` the publisher of a printed paper (`BT` Bundestag, `BR` Bundesrat). In the queries, `gruppe` is the group, `reden` speeches, `sitzung` the sitting.

## Three queries

**1. In how many speeches of the 21st electoral term does a word occur, by group?** It also counts as part of a longer word: `%Wärmepumpe%` finds „Wärmepumpenzwang“ too. The word here is heat pump. `replace` removes invisible hyphens that can stand in the middle of a word. `LIKE` is case-sensitive for umlauts: `%öl%` does not find „Öl“.

```sql
SELECT COALESCE(o.zusammenschluss, o.sprechrolle) AS gruppe, COUNT(*) AS reden
FROM speeches s
JOIN speech_overview o ON o.speech_id = s.id
WHERE o.wahlperiode = 21 AND replace(s.text, char(173), '') LIKE '%Wärmepumpe%'
GROUP BY gruppe
ORDER BY reden DESC, gruppe;
```

{{result}}

**2. Who spoke on a bill?** Here on Drucksache 20/6875, the amendment of the Buildings Energy Act, counted per debate. For the names, replace the first line with `SELECT DISTINCT o.date, o.name, o.zusammenschluss` and leave out the `GROUP BY`.

```sql
SELECT o.date, o.document_number AS sitzung, o.top_id, COUNT(DISTINCT o.speech_id) AS reden
FROM documents d
JOIN agenda_item_documents ad ON ad.document_id = d.id
JOIN speech_overview o ON o.agenda_item_id = ad.agenda_item_id
WHERE d.herausgeber = 'BT' AND d.document_number = '20/6875'
GROUP BY o.agenda_item_id
ORDER BY o.date, o.document_number;
```

{{result}}

**3. How did the groups vote?** Here on opt-out organ donation on 9 December 2026, third reading. Find the `id` of a vote in `votes` by `date` and `title`. The columns are yes, no, abstained and no vote cast.

```sql
SELECT zusammenschluss, SUM(vote = 'yes') AS ja, SUM(vote = 'no') AS nein,
       SUM(vote = 'abstain') AS enthaltung, SUM(vote = 'absent') AS nicht_abgegeben
FROM vote_member_overview
WHERE vote_id = '1050'
GROUP BY zusammenschluss
ORDER BY COUNT(*) DESC, zusammenschluss;
```

{{result}}

{{recipes}} more queries are in `DATA.md` under „Veröffentlichte SQL-Rezepte“, their results in the files `recipe-….csv`.

## What not to conclude

- **Roll-call votes are not all votes.** The Bundestag decides most things by a show of hands or by standing up, and how the groups voted then is not in the dataset. Of the {{decisions}} decisions on motions, laws and motions for a resolution that DIP, the information system of the Bundestag, lists for the sittings stored on {{roll_call_day}}, {{roll_calls}} were roll-call votes ({{roll_call_percent}}). Groups that often vote alike here need not do so elsewhere.
- **A yes is not always a yes to the motion.** Where `inverted` = 1, the vote was on the recommendation to reject the motion, so yes is a vote against it. Where it is 0, the committee recommended acceptance. An empty field only means that neither was established, for example because the vote was on the motion itself.
- **A dissenting vote is not always a break with the group.** `abweichung` = 1 only means a yes or no against the majority of one's own group. Whether a group had left the vote free to its members is not in the dataset. On organ donation (query 3) no group voted as one.
- **Some records break off.** In {{cut_sittings}} sittings the record file ends before the sitting did, {{cut_sittings_21}} of them in the 21st electoral term. {{cut_missing}} Missing share of all speeches of the 21st electoral term: {{cut_share_21}}. Counts there are too low. Where the number is exact, `DATA.md` shows each group's share of all speeches without and with the missing ones under „Abgebrochene Protokolldateien“. These are the sittings with `protocols.xml_cut` = 1.
- **Government speeches count for no group.** Someone who speaks as a minister or state secretary has a `sprechrolle` and no `zusammenschluss`; their own group is in `zugehoerigkeit` if they hold a seat.
- **The policy field belongs to the agenda item.** It says what the debate was about, not what a speaker said.
- **An empty answer is not a zero.** What the dataset lacks is listed in `DATA.md` under „Gespeicherte Abdeckung je Wahlperiode“ and „Abdeckung und bekannte Grenzen“.

## Citing it

{{citation}}. `LICENSE-DATA.md` states which terms apply to which source.
