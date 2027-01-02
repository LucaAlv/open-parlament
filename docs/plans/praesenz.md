# Participation in namentliche Abstimmungen: `analysen/praesenz.html`

Built on 2027-01-02, branch `claude/praesenz-page`. Todo: "Präsenz: a page for the participation per Fraktion". The recipe `r17-beteiligung-sitzungen` shipped in v0.50.33.0.

## What the page shows

For each Sitzung with a namentliche Abstimmung, the share of each Fraktion or Gruppe that cast at least one Stimme. A panel per Fraktion holds the single Sitzungen as dots, the average of ten Sitzungen as a line, and the value of the Wahlperiode beside the name. The tables hold the same: the Wahlperioden, every Sitzung with a link to its Dossier, and the averages.

On the baseline of 2027-01-02: 316 Sitzungen, 1,700 rows, WP 18 to 21. The value of a Wahlperiode lies between 71.4 % (Gruppe BSW, WP 20) and 96.5 % (CDU/CSU, WP 21).

## Decisions

| Choice | Runner-up, and why not |
|---|---|
| Title "Beteiligung an namentlichen Abstimmungen" | "Präsenz": the page does not measure who was there, and says so in its second paragraph |
| The value of a Wahlperiode adds up members, as the average of r17 does | The mean of the Sitzungen's shares: a second rule beside the average it stands next to |
| The line starts with the tenth Sitzung of a Wahlperiode | From the first: there the average is the single Sitzung, and the line would jump |
| The scale runs from 0 to 100 % | From 50 %: differences of a few points would look large, and 8 of the 1,700 values lie below |
| One path per chart, dots behind it | A mark and a segment per value: about 20,000 elements |
| The averages have tables of their own, folded | A second figure in each cell of the shares: 14 figures a row in WP 20 |
| The page says that more votes raise the share (89.3 % with one vote, 92.8 % with three or more), and only where they do | A figure per vote: another question, and the recipe would change |

## Decided against: anything from the Anlage "Entschuldigte Abgeordnete" (2027-01-01)

The list prints names, sometimes with a mark that says something about a person's health or family.

- *Rows per person* would turn a list printed once per Sitzung into a register over thirteen years. ADR 0003 does not carry that.
- *Counts per vote or Sitzung* look anonymous, but the download already names everyone whose Stimme was not cast. Where all or none of them are on the list, the count says so about each of them.
- *Sums* were built and taken out again in review. Joined with the published Stimmen they still show for some members that an absence was not excused, which the Protokoll itself does not say. A limit on small groups does not help, because the members' own number of Stimmen gives it away. A later correction to a published sum gives away a single day.

Anyone who picks this up again needs a method that holds against a reader who has all Stimmen of all members, and against two releases that differ by a correction.
