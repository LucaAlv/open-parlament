# How each Fraktion voted by show of hands

Status, 2027-01-02: the reader is built and measured (`scripts/show_of_hands.py`). Nothing calls it. No table, page or export holds what it reads; that is the owner's decision ("What to decide" below).

Most votes of the Bundestag are taken by show of hands. DIP records the result and not who voted how. The chair says it, and the Protokoll prints the chair's words:

> Wer stimmt für diesen Entschließungsantrag? – Wer stimmt dagegen? – Keine Enthaltungen. Der Entschließungsantrag ist abgelehnt. Zugestimmt haben die Linke und Bündnis 90/Die Grünen, dagegen waren CDU/CSU und SPD. (18/231)

## What is there

Counted on the 816 stored sittings up to the end of 2026, by the program:

| Wahlperiode | Votes found | Every group placed | Some groups placed | Result only | Refused | No result read |
|---|---:|---:|---:|---:|---:|---:|
| 18 | 3,404 | 2,786 | 197 | 153 | 205 | 63 |
| 19 | 5,990 | 5,053 | 145 | 70 | 626 | 96 |
| 20 | 2,954 | 2,009 | 474 | 38 | 376 | 57 |
| 21 | 1,593 | 1,414 | 22 | 26 | 90 | 41 |
| All | 13,941 | 11,262 | 838 | 287 | 1,297 | 257 |

A vote is found where the chair asks who is in favour. Where that question has a wording the reader does not know, the vote is in no column. 37 times the chair asks who is against and the reader knows no question before it; most of these are votes. Some requests that are no vote ("Ich bitte diejenigen, die der Debatte folgen wollen, sich hinzusetzen") are counted too: 12 under "No result read" and a few under "Refused".

TODOS.md counted one wording ("mit den Stimmen der/des/von", 4,132 times). It stands in more than half of the votes of WP 18 and in about a tenth of those of WP 20 and 21, where the chair more often asks and answers.

"Some groups placed" is large in WP 20, because Die Linke and the BSW were Gruppen from 2024-02-02 on. In 434 of the 449 such votes since that day only these two are missing. Mostly the chair does not mention the BSW, or says that it was not there.

## How the reader works

1. It takes the chair's words only, and a speaker ends the stretch (`chair_stretches`).
2. A question is told apart by what it asks for first, and the one for the votes in favour opens a vote. The chair's answer to each question fills that side.
3. The sentence with the result, and those after it, can name the sides again. If they contradict the answers, the vote is refused.
4. "Die Koalition", "die Opposition", "der Rest des Hauses" and "alle" are spelled out with the groups of that day (`CHAMBERS`). A test compares the governments with the published table `regierungsfraktionen`. While an old government stays in office, "die Koalition" is refused.
5. "Mit den Stimmen von X gegen die Stimmen von Y abgelehnt" has two meanings. Some chairs name the winners first, others those in favour (19/66). The number of seats decides.
6. A side nobody mentions stays empty (`None`), and is not worked out from the others.
7. It refuses what it cannot read: a split group, "einige Stimmen aus der SPD", a result the chair takes back, "die Antragsteller" without a name, words on who voted how that it cannot place, and a result the named groups make impossible. Other talk of the chair between the questions is passed over.

## How often it is wrong

Three samples were drawn at random, the same number from each Wahlperiode, and read by annotators who saw the Protokoll and not the program's answer. **The annotators were AI models (Claude), as was the author of the reader.** No person has read the samples. An error both make the same way does not show.

| | First version | Second version | Version in the repository |
|---|---:|---:|---:|
| Votes in the sample | 300 | 152 | 200 |
| Result wrong | 1 | 0 | 0 |
| Result not read | 1 | 3 | 1 |
| Sides read by both | 654 | 349 | 436 |
| of these different | 7 (1.1 %) | 1 (0.3 %) | 2 (0.5 %) |
| Votes with a wrong side, of those read | 6 of 272 (2.2 %) | 1 of 145 (0.7 %) | 1 of 175 (0.6 %) |
| Sides the program left out | 36 | 14 | 11 |
| Votes refused | 28 | 7 | 25 |

No vote is in two samples. The third column is the one that counts, because the reader was never corrected on that sample. It was drawn after the first round of fixes from the review. The second round changed 145 readings, and its causes came from a search of all sittings. Another AI model then read all 145 against the chair's words. None had a wrong side, but two votes were counted twice, because "Wer gegen die Überweisung ist, den bitte ich um das Handzeichen" was read as a question in favour (19/3, 19/94). The same had happened in 18/204 ("Wer will nicht dafür stimmen?"). Correcting it changed five readings. The column is scored with the final reader. With one error in 175 votes, the true share can be as high as 3.1 % (95 % confidence). The samples hold only votes the reader finds. One passage of the second sample was cut too short when it was drawn, so its annotator could not see the answer; it counts on neither side.

The one wrong vote of the third sample is in 19/5: "einstimmig angenommen", and then "Es gibt eine Enthaltung bei der AfD". The reader takes the one member for the group.

**What a random sample did not show.** The review of the second version searched for wrong readings instead of drawing them, and found about 60. A search of the next version found about 25 more. About a third were votes where the chair asks the members to rise: "Wer dagegenstimmen möchte, möge sich bitte erheben" was read as the question in favour, so in 21/47 the three groups against a Gesetz stood in favour of it. Almost half took "alle anderen" for the whole house when the other side was "die Antragsteller" or had words the reader did not know. One took "nicht einstimmig" for unanimous. Each cause has a test now. Rare errors of this kind probably remain: each search found some that the random samples had not shown.

The samples are in `tests/fixtures/show_of_hands_sample.json.gz`, and a test runs the reader over them.

## What a table still needs

**The matter voted on.** In the 700 characters before the question the chair names exactly one Drucksache at 43 % of the votes, several at 33 % and none at 24 %. Of DIP's 23,420 decisions 23,399 carry a page, so the page and the order of the votes could settle the rest. Nobody has measured how often that works. A Beschlussempfehlung that recommends to reject a motion is itself accepted: without the matter, "zugestimmt" misleads.

**Readings of one Gesetz.** A Gesetz is voted on in the second and the third reading, and often article by article. A table needs one row per vote, and a page needs the last one.

**An outside test.** The *Every Bundestag Vote Dataset* codes every vote of WP 19 by hand. The [assessment of 2026-12-27](../research/research-data-assessment-2026-12.md) asks for a comparison with it before the sides are published. The reader has not been compared with it, because the file is not on disk.

## What to decide

1. **Shall the votes become a table of the store and the export?** Recommended: yes, in two steps. First link each vote to its matter and measure that the same way. Then publish one row per vote and group, with the chair's words, the page, and the error rate in the codebook. Until the link is measured the sides alone answer no question a reader has.
2. **Shall a side the chair does not name be worked out?** Recommended: no. The export would state something the Protokoll does not say. A page can say "nicht genannt".
3. **Shall a person read a sample before it is published?** Recommended: yes, 50 votes, which takes about an hour. The samples here compare one AI model with a program written by another run of it.
