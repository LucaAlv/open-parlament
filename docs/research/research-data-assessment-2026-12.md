# How useful is the data for research and journalism?

Assessment, 2026-12-27. The owner asked how relevant the current data is for research, what is missing, and how the sources already in use can be used better.

**Evidence.** Figures were counted on the site build of 2026-12-26 (commit 4e362a164611, 813 sittings, newest 2026-12-11) and on the DIP records cached with it, unless a sentence says otherwise. No dataset was downloaded. Step 1 of the recommended order was done the same day, after the assessment; the passages on it give the state before and after. Claude Opus 5.6 did the counting and reading. Claude Fable 5.2 then tried to refute the main figures; its corrections are worked in. **No person has checked the samples.**

**New** means no entry was found in `TODOS.md`, the plans or the open issues. **Known** means there is one.

## Short answer

- **Relevant today** for two kinds of work: what was said in debates since October 2013, by whom and on which agenda item, and how members voted in roll-calls. Both are solid.
- **Not yet relevant** for the question most readers bring: what became of a motion or bill, and who was for it. The export can say how 334 of its 4,532 motions ended.
- **The biggest gains need no new source.** The cached DIP records hold the final plenary decision for 3,404 of those motions (75%) and 23,185 Kleine Anfragen. The cached MdB-Stammdaten hold gender, birth date and constituency.
- **Three things can quietly mislead:** roll-calls read as general voting behaviour, party comparisons across cut-off WP 21 sittings, and text searches that miss words with invisible hyphens. The codebook warns about the first two in general terms but gives no size for them; the third is not mentioned. A fourth, incomplete lists of speeches on a bill, is repaired (step 1).

## What the data is good for today

| Use | Why it holds |
|---|---|
| Text analysis of plenary speech, WP 18–21 | 61,786 Reden, each with a person and an agenda item, and only the speaker's own words. A search for broken words found 52 suspects in about 41 million words. |
| Roll-call behaviour of members | 742 votes with 506,477 single votes, with dissenters and reversed questions marked. |
| Question time and Regierungsbefragung | About 18,000 questions and 17,800 answers, separate from the Reden. |
| Attention to policy fields | 96–98% of Reden stand on an agenda item with a Politikfeld. The coding itself has no published accuracy test. |

The project also documents its limits unusually well, which researchers value.

## Where a user gets a wrong or empty answer

| Question | What happens today | Status |
|---|---|---|
| What became of this motion? | Empty, except for roll-calls: 334 of 4,532 motions, 256 of 2,420 bills. | Known: "Gesetzesvorhaben: decisions and committees into the store" |
| Who spoke on this bill? | Was quietly incomplete, now repaired. See below. | Done, step 1 |
| How do the groups vote? | **Quietly skewed.** Only roll-calls are stored. See below. | New measurement |
| Does a party speak less in WP 21? | **Quietly skewed.** 22 of 116 sittings stop early. About 7.3% of the Reden are missing, from 5.2% for the SPD to 9.0% for Die Linke. | Known: "Protokoll XML files that stop mid-sitting" |
| Which speeches use this word? | **Quietly incomplete.** 3,541 words in 2,867 Reden of WP 18 and 19 contain an invisible soft hyphen. "Instrument" is missed 29 times. Also, 601 places in WP 18 lack the space after a full stop. | New |
| Which minister spoke or answered? | Empty. The protocol prints the office; the export keeps only "bundesregierung". | New |
| Do women, younger members or directly elected members speak less? | Empty. The columns exist and have no value in any of 6,435 rows. | Known: "Gender, birth year, profession and constituency of the MdBs" |

### Speeches on a bill

**Repaired on 2026-12-27** ([the rule and its evidence](../plans/spoken-readings.md)). DIP records 2,753 debates on a bill for which the store holds speeches (each bill counted once per sitting). For 448 of them (16%) the reading stood on no agenda item, so nobody following the documented join found the speeches:

| WP | Missed before | Of | Share | Missed now |
|---|---|---|---|---|
| 18 | 139 | 668 | 21% | 0 |
| 19 | 194 | 992 | 20% | 0 |
| 20 | 115 | 701 | 16% | 0 |
| 21 | 0 | 392 | 0% | 0 |

- **These were real debates.** 430 of the 448 have three or more speeches. The first reading of the Heizungsgesetz (20/109) is one.
- **The gap skewed comparisons over time,** because it hit WP 18 to 20 and not WP 21. The share of speeches held on an item with a bill seemed to rise from 35.8% in WP 20 to 48.0% in WP 21; it rose from 40.0% to 48.3%. So the rise is real, but a third of it was the gap.
- **The first count here was 445 of 2,710.** It read only the bills DIP names for each speech, at most four, and so missed debates on more bills. It also counted a few motions about the agenda, which are not debates on the bill.
- **Twelve more debated readings are still missing,** in five sittings where the stored page of the speeches differs from DIP's (19/118, 19/26, 20/73, 20/80, 21/109). They are not in the table, because it matches speeches by page.
- **A further 182 readings were debated after the point where a protocol file is cut off.** Their speeches are not in the store at all.

Where both sources give a link, only 28 of 58,377 Reden had nothing in common before the repair. This shows that the two sources agree, not that each speech is about that bill: DIP's list differs between speeches in only 39 of 6,489 agenda items, so both work per agenda item.

### Roll-calls are not a sample of all votes

Agreement of two groups' majority positions, in roll-calls and in show-of-hands votes read from the chair's words (petitions and procedure left out):

| Pair | WP | Roll-calls (95% interval) | Show of hands |
|---|---|---|---|
| CDU/CSU – Die Linke | 18 | 4% (2–8) | 21% |
| CDU/CSU – AfD | 19 | 30% (24–36) | 50% |
| SPD – AfD | 20 | 18% (13–24) | 32% |
| AfD – Die Linke | 20 | 49% (41–56) | 37% |
| CDU/CSU – Die Linke | 21 | 22% (14–31) | 36% |

Other pairs show no clear difference, such as CDU/CSU – AfD in WP 20 (50% and 47%) and WP 21 (42% and 40%). The show-of-hands column comes from a prototype and depends on the type of motion.

The recipe on voting agreement already says that it counts roll-calls only and that agreeing does not mean coordinating. It should add the size of the problem: roll-calls are roughly 5 to 11% of plenary decisions, depending on what counts as one, and in the pairs above agreement in them is up to about 20 points lower than in show-of-hands votes, or about 12 points higher.

## What is on disk and not used

| Source | What it holds | What it lacks | Status |
|---|---|---|---|
| Decisions in the cached DIP records | About 22,100 plenary decisions with outcome and page; about 32,000 committee referrals | How each group voted | Known |
| DIP activities | The Vorgänge each speech belongs to, for 99.7% of Reden (96.5% through the agenda item, 94.6% before step 1) | At most four Vorgänge per speech | New |
| Kleine Anfragen | 23,185 with Fraktion, title, date and answer, up to 2026-11-11. Median time to the answer: 19 days | Signatories, ministry, topic | New |
| Written and oral questions | 65,597 and 12,437, title and date | Who asked | New |
| DIP descriptors | 27,134 Vorgänge with 5,132 topic terms | They describe a debate, not a speech | New |
| MdB-Stammdaten | Gender, birth date, constituency, direct or list seat | | Known |
| Committee seats in the Stammdaten | 1,744 dated entries | **Only the current WP, and the build overwrites the file.** Old versions are lost unless archived | New |
| Chair's words | Group positions in show-of-hands votes | Needs a parser, see below | Known as "L, P3" |
| Interjections and applause | 673,211 comment elements | Privacy check | Known |

**Example of what the Stammdaten add.** In WP 19, women held 21% of the CDU/CSU's seat-days and gave 17% of its members' Reden. For the SPD in WP 21, both figures are about 41%.

### Show-of-hands votes are within reach

**Since 2027-01-02** the parser is built and measured (`docs/plans/show-of-hands.md`). This section describes the prototype before it.

`TODOS.md` rates the parser "L, P3". A prototype of about 120 lines changes that picture:

- It found 13,414 votes with a result, and a position for every group in 11,906 of them (89%).
- Two random samples of non-unanimous votes were read by hand: 56 of 60 and 75 of 80 were fully right. The second sample took 20 votes from each Wahlperiode, although WP 19 has four times as many as WP 21: 20, 18, 17 and 20 were right, which is 92% when each period counts by its number of votes.
- **BSW positions are not usable yet.** Of 478 complete votes since February 2024, 151 give the BSW a position the chair never stated.
- **The gaps are not random.** Votes the chair sums up briefly ("gegen die Stimmen der Linken angenommen") are more often incomplete, so complete rows understate consensus. The word "Linksfraktion" is not recognised yet.
- Comparing the result with the seat majority is a useful alarm but not proof: it caught one of the five errors in the second sample.

There is an outside test. The *Every Bundestag Vote Dataset* (Hohendorf, Sieberer and Wenzig 2023, [doi:10.7910/DVN/LEOAHQ](https://doi.org/10.7910/DVN/LEOAHQ), CC0) codes every WP 19 vote by hand.

## What needs a new source or a decision

- **Where a bill stands, who introduced it, when it took effect:** DIP has it, but the 2,420 bills must be fetched again (known).
- **The missing end of cut sittings:** only the PDF has it. The gap grows and hits the current period, which is the project's selling point. Consider doing it earlier than planned.
- **Before 2013:** the most frequent wish in the 24 studies reviewed (10 of them). CPP-BT and GermaParl cover it, so pointing there is better than building it.
- **Side income, lobbying, election results:** linkable later through the Drucksache number (Lobbyregister) and the constituency.

## Others in the field

Two sites are missing from [the corpora note](bundestag-corpora-landscape-2026-11.md). Both were read on 2026-12-27:

- **[OpenPlenum](https://openplenum.org/daten)**, WP 19–21: 84,131 Reden, interjections with speaker and Fraktion, Drucksache numbers per debate, roll-calls. The pages read name no download or licence.
- **[werstimmtwie.de](https://werstimmtwie.de/abstimmungen)**, WP 21 only: 108 roll-calls and **796 show-of-hands votes with group positions**. The method page does not explain how those positions are obtained.

The claim in `PRODUCT.md` that no other dataset links speeches to votes should be checked again before it is published. What still seems distinctive is a documented, downloadable dataset with open recipes.

## Recommended order

Steps 1 to 3 change existing tables, so they are cheapest before the first release (step 1 is done). Steps 4 to 6 only add tables and can follow it.

| | Step | Size | Why here |
|---|---|---|---|
| 1 | **Done:** attach the debated readings to their agenda items, using the DIP activities | S–M | Repaired the project's core promise, and made the Wahlperioden comparable |
| 2 | Export decisions and referrals as a table | S–M | Outcomes for 75% of motions instead of 7% |
| 3 | Fill in gender, birth year and seat per period; keep the office of government speakers; archive every Stammdaten version | S | Needs the owner's word on Q12. Archiving is urgent, because old versions are lost |
| 4 | Kleine Anfragen and DIP descriptors as tables | S–M | Six of the 24 studies used question records |
| 5 | Group positions in show-of-hands votes, with a certainty mark | L | Large gain, but only after a test against the WP 19 dataset |
| 6 | Interjections | M | After the privacy check |

**Small fixes for the first release:** remove soft hyphens and restore the missing spaces, add the two sizes above (roll-calls, WP 21 by party) to the existing warnings, add a table of government periods, and write a one-page start guide in German and English. `DATA.md` is 393 KB and opens with checksums.

**Then ask two or three researchers or journalists to answer a question of their own with it.** No such test is on record, and it will show more than another review.

## What to validate and publish

Comparable datasets publish an accuracy figure. This one has strong internal checks but none a paper could cite. Three would help most:

1. **Links:** the share of DIP's bill debates the export reaches, per WP. Because the rule now reads DIP's links itself, that share proves little. The better figure is an independent one: 441 of the 455 new links stand on an item whose protocol text prints a Drucksache of the bill. A person should still read a sample.
2. **Politikfelder:** two people code about 200 agenda items; report their agreement and the project's accuracy.
3. **Show of hands:** accuracy against the WP 19 dataset, before step 5 is published.

## Limits of this assessment

- Both hand-read samples were read by AI models. The parser is a prototype, and its errors cluster in ways a sample of 80 cannot fully show.
- DIP is the yardstick for the bill debates. Debates that DIP itself records wrongly are not visible here.
- The rival sites were judged by their pages, not their data. The needs of researchers come from 24 publications, mostly read by a research agent, not from interviews.
- Legal questions (roll-call licence, privacy of interjections) were not assessed.

The scripts and parsed votes are in `.context/research-assessment-2026-12/`, which git ignores. They hold paths to a temporary folder and need adjusting before a rerun.
