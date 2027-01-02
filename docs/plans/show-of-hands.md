# How each Fraktion voted by show of hands

Status, 2027-01-02: the reader is built and measured (`scripts/show_of_hands.py`). Nothing calls it. No table, page or export holds what it reads; that is the owner's decision ("What to decide" below).

Most votes of the Bundestag are taken by show of hands. DIP records the result and not who voted how. The chair says it, and the Protokoll prints the chair's words:

> Wer stimmt für diesen Entschließungsantrag? – Wer stimmt dagegen? – Keine Enthaltungen. Der Entschließungsantrag ist abgelehnt. Zugestimmt haben die Linke und Bündnis 90/Die Grünen, dagegen waren CDU/CSU und SPD. (18/231)

## What is there

Counted on the 816 stored sittings up to the end of 2026, by the program:

| Wahlperiode | Votes found | Every group placed | Some groups placed | Result only | Refused | No result read |
|---|---:|---:|---:|---:|---:|---:|
| 18 | 3,330 | 2,717 | 208 | 151 | 163 | 91 |
| 19 | 5,945 | 5,013 | 150 | 84 | 604 | 94 |
| 20 | 2,971 | 1,998 | 470 | 48 | 363 | 92 |
| 21 | 1,605 | 1,417 | 25 | 32 | 76 | 55 |
| All | 13,851 | 11,145 | 853 | 315 | 1,206 | 332 |

A vote is found where the chair asks who is in favour. TODOS.md counted one wording ("mit den Stimmen der/des/von", 4,132 times). It is the usual one in WP 18 and 19; in WP 20 and 21 the chair more often asks and answers, or says "Zugestimmt haben …".

"Some groups placed" is large in WP 20, because Die Linke and the BSW were Gruppen from 2024-02-02 on and "alle übrigen Fraktionen" says nothing of them.

## How the reader works

1. It takes the chair's words only, and a speaker ends the stretch (`chair_stretches`).
2. The question for the votes in favour opens a vote. The chair's answer to each question fills that side.
3. The sentence with the result, and those after it, can name the sides again. If they contradict the answers, the vote is refused.
4. "Die Koalition", "die Opposition", "der Rest des Hauses" and "alle" are spelled out with the groups of that day (`CHAMBERS`). A test compares the governments with the published table `regierungsfraktionen`. While an old government stays in office, "die Koalition" is refused.
5. "Mit den Stimmen von X gegen die Stimmen von Y abgelehnt" has two meanings. Some chairs name the winners first, others those in favour (19/66). The number of seats decides.
6. A side nobody mentions stays empty (`None`), and is not worked out from the others.
7. It refuses what it cannot read: a split group, "einige Stimmen aus der SPD", words it does not know, a minority that wins.

## How often it is wrong

Two samples were drawn at random, the same number from each Wahlperiode, and read by annotators who saw the Protokoll and not the program's answer. **The annotators were AI models (Claude), as was the author of the reader.** No person has read the samples. An error both make the same way does not show.

| | First version | Second version |
|---|---:|---:|
| Votes in the sample | 300 | 152 |
| Result wrong | 1 | 0 |
| Result not read | 1 | 3 |
| Sides read by both | 654 | 349 |
| of these different | 7 (1.1 %) | 1 (0.3 %) |
| Votes with a wrong side, of those read | 6 of 272 (2.2 %) | 1 of 145 (0.7 %) |
| Sides the program left out | 36 | 14 |
| Votes refused | 28 | 7 |

The second sample holds no vote of the first. With one error in 145 votes, the true share can be as high as 3.8 % (95 % confidence). One passage of the second sample was cut too short when it was drawn, so its annotator could not see the answer; it counts on neither side.

The one wrong result of the first sample was a vote the chair could not decide and repeated by Hammelsprung (21/60). The wrong sides had these causes, and each has a test now: "Neinstimmen?" and "Gegenstimme" in the singular, the side against asked for first, a list before "hat sich enthalten", and "alle Fraktionen" while there were Gruppen. The version in the repository is newer than both samples: it has these fixes and a few more wordings. On the two samples it gives no wrong side, which proves little, because it was corrected on them. The samples are in `tests/fixtures/show_of_hands_sample.json.gz`, and a test runs the reader over them.

## What a table still needs

**The matter voted on.** In the 700 characters before the question the chair names exactly one Drucksache at 43 % of the votes, several at 33 % and none at 24 %. Nearly all of DIP's 23,420 decisions carry a page, so the page and the order of the votes could settle the rest. Nobody has measured how often that works. A Beschlussempfehlung that recommends to reject a motion is itself accepted: without the matter, "zugestimmt" misleads.

**Readings of one Gesetz.** A Gesetz is voted on in the second and the third reading, and often article by article. A table needs one row per vote, and a page needs the last one.

## What to decide

1. **Shall the votes become a table of the store and the export?** Recommended: yes, in two steps. First link each vote to its matter and measure that the same way. Then publish one row per vote and group, with the chair's words, the page, and the error rate in the codebook. Until the link is measured the sides alone answer no question a reader has.
2. **Shall a side the chair does not name be worked out?** Recommended: no. The export would state something the Protokoll does not say. A page can say "nicht genannt".
3. **Shall a person read a sample before it is published?** Recommended: yes, 50 votes, which takes about an hour. The samples here compare one AI model with a program written by another run of it.
