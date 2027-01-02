# A page for every namentliche Abstimmung

Step 6a of `docs/plans/render-layer-and-order.md`. Look: `DESIGN.md` (Verdict, Vote wall, Origin line). The seven cases that were open: `docs/plans/vote-page-states.md`, accepted as proposed with PR 428. Figures below: the store of 2027-01-02, 750 votes.

## What a reader gets

One page per vote, in this order:

1. **Head.** Back link to Abstimmungen, the vote's heading on bundestag.de as `h1`, the Stand line.
2. **Verdict**, on the ground: the outcome in `display`, date and Sitzung, what a Ja meant, and where the result comes from.
3. **The sheet** (`#stimmen`): first the sentence the direction rests on, under its own origin line, then bundestag.de's totals, one card per member by Fraktion, the key, and every name as text with a link to the person.
4. **Who departed from their Fraktion** (`#anders-gestimmt`), on the ground, because this site works it out.
5. **Worum es geht** (`#worum-es-geht`): the official title whole, then DIP's abstract of each Vorgang, or the quoted demands of the Antrag.
6. **Unterlagen** (`#unterlagen`): Drucksachen, committee, Vorgang, Gesetzesvorhaben, the Sitzung's Dossier, the Bundestag's list and report.

## Implementation plan

The store holds everything a vote's page needs, but the components refuse the states that were open until now. The plan: one rule says what a vote decided, the existing wall draws who voted how, and a new page module puts both on a page per vote, written from the store. `UnsettledVoteState` can go.

### Address and anchors

- `votes/abstimmung-<id>.html`. `<id>` is `votes.id`, bundestag.de's own number, so the address and the citation "bundestag.de, Abstimmung 1009" carry the same number. Runner-up: `votes/vote-1009.html`, like `bills/bill-<id>.html`; a cited address should read in the language of the page.
- One function makes it (`render.common.vote_path`). Any character outside `[A-Za-z0-9-]` is escaped as `vote_anchor_id` does today, so both share the rule. All 750 ids are digits.
- The four anchors above are promised. No anchor per Fraktion or member: nothing needs one yet, and a promise can't be taken back.
- `docs/stable-ids.md` records both.

### The verdict, case by case

`derive.vote_verdict` decides it once, from stored columns. It returns the words and the case; the page and, after the merge, the Vote lead print them.

| Case | Votes | Verdict | What the page says below |
|---|---|---|---|
| `inverted` 1, outcome stored | 118 | "Antrag abgelehnt" (stored outcome) | "Abgestimmt wurde über die Empfehlung, den Antrag abzulehnen. **Ja heißt hier: gegen den Antrag.**" Then who was for and against |
| `inverted` 1, recommendation failed, no outcome | 0 | "Empfehlung abgelehnt" | "Über den Antrag ist damit nicht entschieden." |
| `inverted` 0 | 156 | "Beschlussempfehlung angenommen"; 846: "Antrag angenommen" | "Der Ausschuss empfahl die Annahme." only on the 126 where the chair says so |
| NULL, listing names a Beschlussempfehlung and an Antrag | 1 (948) | "Beschlussempfehlung angenommen" | "Ob sie empfahl, den Antrag anzunehmen oder abzulehnen, konnten wir nicht eindeutig zuordnen." |
| NULL, a Beschlussempfehlung on something else | 7 (574, 647, 816, 822, 902, 989, 1034) | "Beschlussempfehlung angenommen" | No sentence about an Antrag, because there is none |
| NULL, listing starts with the Vorlage | 454 | "Angenommen" or "Abgelehnt" | Nothing more; the title names the Vorlage, and the vote can be on a part of it |
| NULL, no subject class | 14 | "Angenommen" or "Abgelehnt" | "Das verzeichnete Ergebnis lautet: angenommen." |
| no result at all | 0 | "Ergebnis nicht verfügbar" | The reason `features.votes` gives today |

The result's source always follows: "laut Beschluss auf bundestag.de", "laut DIP", or "aus den Stimmenzahlen berechnet" (8 votes).

### Other states

- **(b)** Every sitting is acquired whole. A vote's page exists only for a stored vote, so the state belongs to lists; the archive says it when a sitting is not complete.
- **(c)** A missing count reads "nicht überliefert" and the strip gives way. A Stimme `unknown` stands in the text list under "Stimme nicht überliefert", without a card, and a line above the wall says how many cards are missing. No stored vote has either, so tests use built ones.
- **(d)** No release exists: the Stand line alone, and no Zitieren line. It needs a stable release to compare with.
- **(f)** A re-filed Stimme (157 on 87 votes) says so in its Fraktion's row with both counts. Nothing about split Redner-IDs.

`UnsettledVoteState` goes. The signatures of `strip`, `key`, `wall` and `wall_text` stay, because `dossier` and `aktuell` build on them today.

### Where the code goes

| Part | Place |
|---|---|
| Verdict rule | `derive.vote_verdict` |
| Verdict block, unknown counts, linked names, the sentence above the totals | `render/components/votes.py`, `site.css` |
| Reading one vote with its sitting | `features.votes.stored_vote_pages`, over `stored_sitting_votes` |
| The page | `render/pages/vote.py` |
| Writing, and deleting pages of votes the store no longer holds | `build_site.write_vote_pages` |

### How it is checked

- Tests first: each row of the verdict table, each state, the address, the sweep of old pages.
- A script over all 750 pages reads the HTML back and compares verdict, totals, each Fraktion's counts, number of cards, names, direction words and the people who departed with SQL on the store. It doesn't call the functions under test.
- By hand: a sample, all 8 votes without a known direction on a Beschlussempfehlung, and the excerpt against the verdict on all 118 inverted votes.
- The browser check at 375 and 1280 px, light and dark, and the totals on the first screen at 375 by 667.

### Not in this PR

Strips on the archive's rows; links from the Dossier, Aktuell, person and bill pages (other agents' files today); the Vote lead.

### What can fail

| Failure | What happens |
|---|---|
| A verdict claims something about an Antrag that the vote did not decide | The worst case. One rule (`vote_verdict`) with a test per row of the table, and the check over all 750 against SQL |
| A vote leaves the store, or its number changes | `write_vote_pages` deletes pages it did not write, as the person and bill pages do |
| The member rows do not add up to a Fraktion's counts | No wall. The counts stay and a gap says why |
| A link from the source is not on the allow-list | The name stands without a link; the page is still built |
| No store file | No vote page, as the archive is empty |
| 750 pages with up to 736 members make the build slow or large | Measured before the PR. Cards of one kind in a row are one repeated string, not one template call each |

### Alternatives

- **The Dossier panel is the page.** It exists and has an anchor. But it shows a vote inside a page of up to several MB, and its address depends on the Sitzung.
- **One page that reads the vote from the address by script.** One file instead of 750, but it shows nothing without script, search engines do not find it, and it can't be archived.
- **The verdict as `h1`.** "Antrag abgelehnt" would then name 100 pages. The heading names the vote, the verdict follows at `display` size.

### Trade-offs

- 750 more files, about 70 MB uncompressed, for an address per vote that works without script.
- Until the other agents switch their links, a vote stands twice: on its page and in the Dossier's panel. Both read the same stored columns.
- The page shows no Zitieren line before the first stable release, so a reader finds the address in the browser alone.

### What can't be undone

Nothing today: no page is published. After the first upload the address and the four anchors are cited, and changing them breaks links. That is why both are decided here.

### What's still uncertain

- Settled: the totals did not reach the first screen at 375 by 667 px with the official title above them, so the title moved below. They now start at a median of 651 px on votes that aren't inverted, and at 1,110 px on inverted ones, where the sentence and its source come first.
- DIP's note on a ballot is stored as this site puts it together ("Drucksache 18/857: 469:118:2 (Annahme der Vorlage)"). The origin line says "DIP, Beschlussfassung" and the text is not set as a quotation.

## Review record

One read by gpt-6.1-sol, 2027-01-02, two points:

- F1: fixed: the archive's rows link the new pages through `vote_path`, and a test checks that the file each row links exists.
- F2: fixed: the archive names the Sitzungen whose votes are not fully fetched, also when the list is empty, and the excluded ones. Today that is 18/20 alone.
