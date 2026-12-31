# Präsenz: the privacy check, against ADR 0003

Status: assessment for the owner, 2026-12-31. Research, not legal advice. Measured on the baseline of 30 December (813 sittings, WP 18 to 21). Names were matched in memory only; no name or reason was printed, logged or saved.

## In short

- **Counts per Fraktion and calendar year can be published.** They name nobody and carry no reason. This is what is built: `scripts/excused.py`, the table `excused_years` and recipe `r18-entschuldigt-jahre`.
- **Counts per Fraktion and single vote cannot**, although they look anonymous. Joined with the Stimmen we already publish, they often say who was excused and who was not.
- **Rows per person: no.** That covers the `excused` table and the "entschuldigt" next to a Stimme that the todo asks for.
- **The reason is never read.** It must reach no table, page, log or fixture.

## What the source holds

805 of 813 protocols carry the Anlage "Entschuldigte Abgeordnete" as a readable table: name and Fraktion, no Redner-ID. Four sittings in WP 18 and four in WP 19 gave no rows. Some names carry an asterisk, and many lists have a footnote that mentions Mutterschutz. Asterisk plus footnote is a statement about a named person's health and family.

29,359 pairs of a listed name and a vote of that sitting were compared with the vote's member list: 29,212 names were found (99.5 %), 147 were not.

## What each scope would publish

| Scope | One row | Whom it can point to |
|---|---|---|
| A | Year, Fraktion or Gruppe, counts | Nobody |
| B | Single vote, Fraktion or Gruppe, counts | Often named members, see below |
| C | Sitting and MdB | The MdB, by name |
| D | C with the reason or the asterisk | The MdB's health and family |

**Why B fails.** `vote_members` already names everyone whose Stimme is "nicht abgegeben". A count of the excused among them settles the individual case whenever it is all or none:

| | Fraktionen and Gruppen | fraktionslos |
|---|---:|---:|
| Votes × group with at least one Stimme nicht abgegeben | 3,934 | 470 |
| all of them excused | 245 | 252 |
| none of them excused | 75 | 72 |

The second case is the worse one. It reads as "missing without excuse" about a named person, and the source does not say that.

## Against ADR 0003

- **Basis.** Art. 6 Abs. 1 lit. f DSGVO carries A. Art. 9 Abs. 2 lit. e (data the person has made public) fits political acts such as a Stimme. It does not fit an absence, and still less its reason.
- **Expectation.** The protocol prints each list once. A register over thirteen years of who was excused how often is a new statement about a person, and invites guesses about illness.
- **Threshold check of 2026-12-15.** A meets no further criterion. C would add to criteria 1 (evaluation), 4 (sensitive data) and 6 (combination) and need the check done again. D should not be built at all.

## Two limits on the yearly sums

A yearly sum can still point at a person, because `vote_members` names everyone who did not vote.

- **Few votes.** If a member has more missing votes than their group has unlisted ones, some of theirs must be "entschuldigt". That holds for 14 members in 3 of 88 year × group cells, all in part-years with 2 to 8 votes (2013; WP 19 in 2017; WP 20 in 2021). No cell with 11 or more votes is affected. **Limit: at least 10 votes, and the same test runs at every build and drops a cell that fails.**
- **Two releases.** The running year grows with every release, so two releases give back the week between them: 44 of 1,050 week × group differences are all or none. **Limit: a year appears only once a sitting of a later year is stored.**

## Rules for the build

1. The reader returns names only to the matching step, in memory. It strips the asterisk and never reads the notes under the table.
2. The store and the export hold sums per calendar year within a Wahlperiode and Fraktion or Gruppe. No sum per sitting or vote, not even in the private store.
3. Fraktionslose are left out, since a year can come down to one to three people.
4. Never split by gender: with the Mutterschutz note, that would come close to the reason.
5. A year appears once a Sitzung of a later year is stored. Under 10 votes, or where one member missed more votes than either sum of missing Stimmen holds, the four sums are empty.
6. Test fixtures use invented names. An error message gives the sitting and a count, never a name.
7. "Entschuldigt" is the only word for the listed. Everyone else is "nicht abgegeben, nicht als entschuldigt aufgeführt", never "abwesend" or "unentschuldigt".

## What differs from the todo

- **The three buckets are four.** 2,193 Stimmen were cast by MdB listed as excused for that sitting. Of the Stimmen nicht abgegeben, 27,019 belong to listed MdB and 23,578 do not. So the groups are: abgegeben; abgegeben although listed; nicht abgegeben and listed; nicht abgegeben and not listed.
- **The split of the latest vote** and **"entschuldigt" on the vote pages** are not built (scopes B and C).
- **Participation per Fraktion and sitting** needs no Anlage. It comes from the published Stimmen and can be built as the todo describes.

## For the owner to decide

1. **Counts per year (A)?** Recommended: yes. Merging the PR that builds them is the decision.
2. **Counts per vote (B), or names (C)?** Recommended: no.
