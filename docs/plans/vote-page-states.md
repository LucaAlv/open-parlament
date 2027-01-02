# The open states of a vote's page

For the owner to decide. A page per vote cannot be built before these states have a wording, because each can make the page print something false. They are listed under "Apply DESIGN.md to the site" in `TODOS.md`. Figures: the 742 votes of the store built from a3b68100 on 2026-12-30, and the same votes read again with the branch `claude/vote-direction-known`.

**In short:** five of the seven touch no vote or only the frame around it, and one sentence settles each. Only (a) and (e) change what a reader is told about a vote. The recommendations below can be accepted as a whole.

| State | Votes that have it | Recommendation |
|---|---|---|
| (a) Direction of a Beschlussempfehlung not known | 1 of the 265 whose listing names one (948); 155 until `inverted = 0` is stored | Name the Beschlussempfehlung and say that its direction is not established |
| (b) Votes of a sitting not fully acquired | 0; all 813 sittings are `complete`. Sitting 18/20 has no Protokoll and is not among them | Say "nicht abgerufen", never "keine Abstimmung" |
| (c) A count or a Stimme the source does not give | 0 counts, 0 Stimmen | "nicht überliefert" in words, no strip |
| (d) Release states | every page, none of the votes | The Stand line alone, until a stable release exists |
| (e) Ja against the Antrag | 113; 112 read "abgelehnt" after turning the result, 1 as printed | Always the stored outcome, never a fixed word |
| (f) A Redner-ID the site split into two people | 0 votes; only Reden | Leave it off the vote's page |
| (g) Next Sitzungswoche in the past | no vote | Keep what `puls.html` does: the browser moves on to the next planned week |

## (a) Direction not established

A Beschlussempfehlung can ask to accept or to reject an Antrag. Without knowing which, "angenommen" says nothing about the Antrag.

1. **"Beschlussempfehlung angenommen"**, with one sentence below: "Ob sie empfahl, den Antrag anzunehmen oder abzulehnen, konnten wir nicht eindeutig zuordnen."
2. The same verdict without the sentence. Shorter, but a reader takes it for the outcome of the Antrag.

**Recommended: 1.** One vote has it, so the sentence costs almost nothing. On 948 DIP counts 585 Ja and bundestag.de 584, so the rule does not take DIP's decision for this ballot. The sentence speaks of the site and not of the sources, because a source can state a direction that the rule fails to use: until 2026-12-30 that was so for vote 611, where the listing misprints a number ("19//9956"). The Vote lead on Aktuell (2027-01-02) says "Ob sie die Annahme oder die Ablehnung empfahl, konnten wir nicht eindeutig zuordnen." instead: of the 8 votes whose direction the store does not know, 7 concern no Antrag (574, 647, 816, 822, 902, 989, 1034).

Where the direction is known to be "annehmen" (163 votes), the verdict reads "Beschlussempfehlung angenommen". Vote 846 is the exception: bundestag.de states its result on the Antrag itself (`result_scope = application`), so it reads "Antrag angenommen", as today. The sentence "Der Ausschuss empfahl die Annahme" follows only on the 125 of them where the chair says so. On the other 38 the proof is DIP's note on the ballot, and the page quotes that note: some of these had no committee recommending an Antrag, such as the Vermittlungsausschuss votes 574 and 647 or the Wahleinsprüche 816 and 989.

Another 14 votes have no direction, and the site's rule finds neither a Vorlage nor a Beschlussempfehlung at the start of their listing. Some are neither (the Einsprüche against an Ordnungsruf, 514 and 741), some are a Gesetzentwurf worded differently (657), and at least two, 397 and 398, were on a Beschlussempfehlung. For all 14 the page keeps the site's neutral sentence of today, "Das verzeichnete Ergebnis lautet: …" with the stored outcome (8 accepted, 6 rejected), and does not name an Antrag.

## (b) Incomplete acquisition

`protocol_acquisition` says for every sitting whether its votes are complete. 499 of the 813 sittings have no vote, and that is known. 29 votes in 23 sittings hang on no Tagesordnungspunkt; those sittings are complete too.

1. **Say so where a list or a week is partial:** "Die Abstimmungen dieser Sitzung sind noch nicht vollständig abgerufen." "Keine namentliche Abstimmung" stands only where every sitting is `complete` and none of the week is in `coverage_exclusions`. Without the second check the week of 18/20 (March 2014) would say it, although the Bundestag has no XML of that sitting.
2. Leave the week out until it is complete. No false statement, but a reader cannot see the gap.

**Recommended: 1.** "Letzte namentliche Abstimmung" gets the date up to which the store is complete.

## (c) A missing count

1. **The count reads "nicht überliefert", and the strip gives way to that sentence.** A strip shows proportions, and without all counts there are none.
2. Draw the strip from the counts that exist. It would show wrong proportions.

**Recommended: 1**, and a Stimme with `vote = unknown` goes into a row "Stimme nicht überliefert" in the text list, without a card. A line above the wall then says how many cards are missing, because `DESIGN.md` allows no partial wall presented as whole. No stored vote needs either today; both guard a later release.

## (d) Release states

`DESIGN.md` already has a Stand line under the page head and a Zitieren line under the slip, with five states that compare the page with the stable release (log, 2026-11-07). It has no wording for a build without a release or for the time before the first stable one; `render/shell.py` prints "lokaler Build" for the first.

1. **Only the Stand line until a stable release exists.** Its three parts stay as they are. In a build without a release the first part stays "lokaler Build", as the code prints it. "Vorabstand, noch nicht veröffentlicht" would be false there after the first release, because these pages read the local store until A4 slice 10 (`docs/plans/render-layer-and-order.md`, "Release slot"). The Zitieren line and its "unverändert" wait for the first stable release.
2. Build the Zitieren line now, with two more states: no release and no stable release. It needs a definition of "unverändert" and a comparison per build, and has nothing to compare with until a stable release exists.

**Recommended: 1.** It postpones the Zitieren line and does not drop it. "Unverändert" then means every figure printed on the page. The cases that need two releases wait with it: a release without a DOI, a record that is in stable but gone from main, and two releases that reach the same Sitzung with different counts.

## (e) Ja against the Antrag

113 votes were on a recommendation to reject. The verdict reads `votes.application_result`. All 113 read "abgelehnt" today, but a recommendation can fail, and then the Antrag is not decided. On main the store would call it accepted in that case; `claude/vote-direction-known` leaves the outcome empty unless DIP records one, so option 1 needs that branch.

1. **The verdict prints the stored outcome.** Where the recommendation failed and no outcome is stored, it reads "Empfehlung abgelehnt" and says that this does not decide the Antrag. Where the result itself is missing, it reads "Ergebnis nicht verfügbar", as today.
2. Hard-code "Antrag abgelehnt", the only wording `DESIGN.md` gives. Right for all 113, wrong for the first one that fails.

**Recommended: 1.** `DESIGN.md` already takes the outcome from `derive.vote_outcome` and gets the wording for a vote without one. The excerpt under it is a sentence of the chair for 100 of the 113 votes, a title for 7 and DIP's note for 6, so its origin line names which.

## (f) People the site decided

`person_corrections.json` separates people the Bundestag's XML merges under one Redner-ID. That concerns Reden. A Stimme comes from the roll-call list with its own name, so no count and no Fraktion row of a vote depends on it. The site does decide two other things on a vote: the Fraktion of 157 Stimmen on 87 votes, where the MdB-Stammdaten prove another one than the list (`DESIGN.md` has the rule, Vote wall), and the name of 1,646 Stimmen on 284 votes, where the person's record shows another one than the list (`vote_members.listed_name` keeps the printed one).

**Recommended:** nothing on the vote's page; the note belongs on the person's page, beside the Reden.

## (g) A past Sitzungswoche

`puls.html` solves most of this today: the page carries the planned weeks from the shown one on, and a script shows the first that is not over. It hides the line when none is left, and while the shown week itself is running. Without script the week from the build stands. With an empty calendar there is no line. One thing has to change: during a planned week the line starts "Sitzungswoche läuft:", and `DESIGN.md` allows no "läuft" (Aktuell never promises today).

1. **Keep the mechanism on every page with the line,** and write "Geplante Sitzungswoche:" in place of "Sitzungswoche läuft:".
2. The same, with "Nächste Sitzungswoche: nicht bekannt" in place of a missing line. More open about the gap, but it also stands there when only the calendar file is missing.

**Recommended: 1.**
