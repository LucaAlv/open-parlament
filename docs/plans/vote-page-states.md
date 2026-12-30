# The open states of a vote's page

For the owner to decide. A page per vote cannot be built before these states have a wording, because each can make the page print something false. They are listed under "Apply DESIGN.md to the site" in `TODOS.md`. Figures: the 742 votes of the store built from a3b68100 on 2026-12-30, and the same votes read again with the branch `claude/vote-direction-known`.

**In short:** five of the seven touch no vote or only the frame around it, and one sentence settles each. Only (a) and (e) change what a reader is told about a vote. The recommendations below can be accepted as a whole.

| State | Votes that have it | Recommendation |
|---|---|---|
| (a) Direction of a Beschlussempfehlung not known | 2 of the 265 whose listing names one (611, 948); 155 until `inverted = 0` is stored | Name the Beschlussempfehlung and say that its direction is not established |
| (b) Votes of a sitting not fully acquired | 0; all 813 sittings are `complete` | Say "nicht abgerufen", never "keine Abstimmung" |
| (c) A count or a Stimme the source does not give | 0 counts, 0 Stimmen | "nicht überliefert" in words, no strip |
| (d) Release states | every page, none of the votes | One line in the footer: version and date |
| (e) Ja against the Antrag | 113; 112 read "abgelehnt" after turning the result, 1 as printed | Always the stored outcome, never a fixed word |
| (f) A person the site itself decided | 0 votes; only Reden | Leave it off the vote's page |
| (g) Next Sitzungswoche in the past | no vote | Hide the line once its last day has passed |

## (a) Direction not established

A Beschlussempfehlung can ask to accept or to reject an Antrag. Without knowing which, "angenommen" says nothing about the Antrag.

1. **"Beschlussempfehlung angenommen"**, with one sentence below: "Ob sie empfahl, den Antrag anzunehmen oder abzulehnen, ist in den Quellen nicht eindeutig belegt."
2. The same verdict without the sentence. Shorter, but a reader takes it for the outcome of the Antrag.

**Recommended: 1.** Two votes have it, so the sentence costs almost nothing. Where the direction is known to be "annehmen" (162 votes, 9 of them with a listing that names no Beschlussempfehlung), the verdict reads "Beschlussempfehlung angenommen" and the sentence "Der Ausschuss empfahl die Annahme".

## (b) Incomplete acquisition

`protocol_acquisition` says for every sitting whether its votes are complete. 499 of the 813 sittings have no vote, and that is known. In 23 sittings (82 votes) a vote hangs on no Tagesordnungspunkt; those votes are complete too.

1. **Say so where a list or a week is partial:** "Die Abstimmungen dieser Sitzung sind noch nicht vollständig abgerufen." "Keine namentliche Abstimmung" stands only beside `complete`.
2. Leave the week out until it is complete. No false statement, but a reader cannot see the gap.

**Recommended: 1.** "Letzte namentliche Abstimmung" gets the date up to which the store is complete.

## (c) A missing count

1. **The count reads "nicht überliefert", and the strip gives way to that sentence.** A strip shows proportions, and without all counts there are none.
2. Draw the strip from the counts that exist. It would show wrong proportions.

**Recommended: 1**, and a Stimme with `vote = unknown` goes into a row "Stimme nicht überliefert" in the text list, without a card. No stored vote needs either today; both guard a later release.

## (d) Release states

1. **One footer line on every page:** "Datenstand <Datum>, Version <v>", and "Vorabstand, noch nicht veröffentlicht" for a build without a release. "Unverändert seit" is not used.
2. Compare each page's figures with the last release and print "Unverändert" or what changed. It needs a definition of the unit and a comparison per release.

**Recommended: 1** for the first release. Option 2 can follow once two releases exist, which is the earliest it can say anything.

## (e) Ja against the Antrag

113 votes were on a recommendation to reject. The verdict reads `votes.application_result`. All 113 read "abgelehnt" today, but a recommendation can fail, and then the Antrag is not decided.

1. **The verdict prints the stored outcome;** without one it reads "Empfehlung abgelehnt" and says that this does not decide the Antrag.
2. Hard-code "Antrag abgelehnt", as `DESIGN.md` words it today. Right for all 113, wrong for the first one that fails.

**Recommended: 1.** `DESIGN.md` then says "the outcome from the store" in place of the fixed words. The excerpt under it is a sentence of the chair for 100 of the 113 votes, a title for 7 and DIP's note for 6, so its origin line names which.

## (f) People the site decided

`person_corrections.json` separates people the Bundestag's XML merges under one Redner-ID. That concerns Reden. A Stimme comes from the roll-call list with its own name, so no count and no Fraktion row of a vote depends on it.

**Recommended:** nothing on the vote's page; the note belongs on the person's page, beside the Reden.

## (g) A past Sitzungswoche

1. **The browser hides the line once the week's last day has passed.** The build writes that day into the page.
2. Print "Stand <Baudatum>" beside it. True, but a visitor still reads about a week that is over.

**Recommended: 1**, with "Nächste Sitzungswoche: nicht bekannt" where the calendar is empty.
