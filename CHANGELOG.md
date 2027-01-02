# Changelog

All notable changes to this project will be documented in this file.

## [0.50.85.0] - 2027-01-02

On the page of a sitting (Dossier), the wording of an agenda item now shows each numbered point on its own. In sitting 21/91 the oaths of two ministers used to stand as one item, and now they are item 1 and item 2. Lines that name no subject, such as a lone "und", are no longer bold. 40 of 816 pages change, in 46 agenda items, and no word of the minutes is added or lost. The site also no longer describes AI summaries on "Quellen und Methode" and "Datenschutz", because the page of a sitting shows none. No figure moves.

### Fixed

- **A number printed in a column of its own opens a new point.** In 21/91 the swearing-in of the second minister has its own number. In 21/77 the number 10 stands beside its text, no longer inside it.
- **Only a subject is bold.** In 42 agenda items a line with nothing but "und", "mit", "sowie" or the number of an EU proposal looked like a title.
- **A title stands below the dash it belongs to,** also where the minutes print wide space after that dash (20/119 and 20/194).
- **The reasons for a withheld text no longer call every such text a speech.** It can also be a shorter contribution. This changes two explanations in the data dictionary, and no code and no row.

### Changed

- **"Datenschutz" lists one stored setting instead of two.** The choice to fold AI summaries is gone, and no page stores it any more.
- **"Quellen und Methode" has no section on AI summaries.** The week radar on Puls could still print one, but no stored report holds any.

### Removed

- **The display code of the old design,** which nothing used any more: the boxes for AI summaries with their script, and the old vote bars and labels.

## [0.50.83.0] - 2027-01-02

The page of a sitting (Dossier) has the new design that the votes, the members' pages and the list of sittings already use. What a source prints now stands on a sheet that names this source. What this site works out, such as shares, rankings and majorities, stands outside the sheets, so nobody takes it for the record. All 816 pages change. Every address that another page links to still works. No figure moves.

### Changed

- **The list "Meiste Reden" is the first section of the page.** It shows every agenda item with its share of the speeches, also on phones. It used to be a box beside the text, and on phones most of its rows were folded away. The share of the spoken text stands at each agenda item.
- **Speeches and other contributions are rows that open.** A link to a speech opens it and scrolls to it.
- **Document numbers (Drucksachen) stand in tight columns,** all of them visible. The line below them names the source that gave them: the minutes (Protokoll), the parliament's database DIP, or both.
- **A vote shows each answer as a colour and a word.** Everyone who voted against the majority of their group is listed by name. Where this site counts a member under another group than the Bundestag's page does, the sheet with the single votes says so.
- **Notes on the data stand in a section of their own** at the end of the page.
- **On phones the page is taller than before,** because no row of "Meiste Reden" is folded. Sitting 21/84 is 26,889 pixels high at a width of 375, and it was 23,020.

### Fixed

- **A speech whose text is missing in our data now says so.** This concerns one speech, in sitting 19/2. The page used to tell readers to rebuild the data.

## [0.50.82.0] - 2027-01-02

The page of a sitting (Dossier) is getting a new design, and its building blocks are now ready. Readers see no difference yet, because no page of the site uses them. Only the developers' specimen page shows them. No figure moves.

### Added

- **A speech that opens.** Closed, it is one line with name, parliamentary group and page. Open, it shows its source, the name and the text. A short remark from the floor (Kurzintervention) stands at its end, with a note that it is not counted as a speech.
- **A list of speakers, a ranking of the agenda items, an agenda item and a grid of document numbers (Drucksachen).** Every document number is visible, and one without an address does not look like a link.
- **Addresses of their own for a folded source and for a gap in the record,** so that other pages can link to them.

### Changed

- **A link to something closed opens everything around it.** Until now this worked only for the groups of a long list. It now also works for a speech, a folded source, and a remark inside a speech.

## [0.50.74.0] - 2027-01-02

The page of a sitting (Dossier) now writes dates, pages, shares and votes the way people cite them: "Sitzung vom 12.06.2026", "S. 10219 B", "17 von 85 Reden der Sitzung (20 %)". It used to print "2026-06-12", "10219B" and "extrahierte Reden". A reply to a speech now stands at the end of that speech. Before, it stood in a list far above it. No figure moves. Shares are now rounded to whole percent, a half upwards, so 7 of 56 speeches in sitting 19/15 read "13 %" and no longer "12,5%". The look of the page stays as it was, and its new design follows in a later change.

### Changed

- **A reply stands in the speech it answers.** This holds for 2,950 Kurzinterventionen, the short remarks from the floor after a speech, and the speaker's answers to them (Erwiderungen). Each keeps its address and says that it is not counted as a speech. Another 92 stay in the list, because they do not come directly after a stored speech that they answer.
- **A closed speech says what it contains,** for example "mit 1 Zwischenfrage, 1 Kurzintervention und 1 Erwiderung". The open speech links to its Zwischenfragen, the questions asked during it. They still stand before the speeches, and a sentence on the page says why.
- **An address that is no debate speech (Ansprache) stands where it was held,** between the speeches and in the list of speakers. It used to stand in the list above them.
- **Parliamentary groups keep one order on the whole page.** They are ordered by their seats in the Wahlperiode of that sitting. Before, each agenda item and each vote had an order of its own.
- **The list "Meiste Reden" names the subject of an agenda item and the procedure it was on for.** The title of a motion is the wording of the group that tabled it, so the procedure now stands below it. Each row gives both numbers, such as "17 von 85 Reden (20 %)".
- **Votes read "Ja", "Nein" and "Enthaltung".** Where a Ja meant rejecting the motion, the majority of a group reads "Ja (hier: gegen den Antrag)". The count at the top of the page is now called "Namentliche Abstimmungen", because other votes are not in it.

## [0.50.66.0] - 2027-01-02

Seven draft pages show how often each group in the Bundestag says the words of a topic. One page gives an overview. Klima, Migration und Asyl, Kernenergie, Rente, Wohnen und Mieten, and Digitalisierung each have a page of their own. All seven are headed "Entwurf". No other page and no menu links them yet, but a site upload includes them, so anyone who guesses an address can open one. No figure moves. Every value on the pages is a row of the queries `r14-begriffe-quartal`, `r15-begriffe-debatten` and `r16-begriffe-woerter`.

### Added

- **An overview of the six topics,** `analysen/begriffe.html`. It draws the hits per 10,000 words of the whole plenary for each quarter, lists what is missing from a quarter, and says how the words are counted.
- **A page for each topic.** It starts with the words each group says most, because groups use different words for the same thing. Then come a chart for each group, the debates with the most hits with links to the sitting, all values, the word list, and a query that lists every single speech behind a value, also those with none of the words, so that its rows give the value.

### Changed

- **Charts can show quarters.** With more than 25 periods the marks are smaller, so they overlap less. The charts of the policy fields look as before.

## [0.50.65.0] - 2027-01-01

Building the database anew is a little faster. Each build writes a private copy, which then takes the place of the old database. The program used to wait for the disk after every step of writing that copy. Now it waits once, when the copy is finished. No figure moves.

### Changed

- **A full rebuild from stored files takes slightly less time.** It took 478 seconds instead of 498 with little else running, and 639 instead of 703 beside a test suite. Each time was measured once.
- **If the disk cannot take the finished copy, the old database stays in place.** The build then stops with an error.

## [0.50.64.0] - 2027-01-01

Nine speeches are in the data for the first time. In three sittings of 2013 and 2014 the Bundestag's file prints speeches on procedure (zur Geschäftsordnung) inside the speech before them, and the program held all of them back. In sitting 18/2 these are the speeches of Peter Beyer, Britta Haßelmann and Jan Korte, in 18/3 those of Dorothee Bär, Britta Haßelmann, Thomas Oppermann and Petra Sitte, and in 18/67 those of Jörn Wunderlich and Anja Hajduk. The store now holds 61,806 speeches (61,797 before) with 292,226,353 characters (292,186,445). 74 units are held back (77), and 134 turns of other people inside such units (140). The number of contributions stays 46,772, and no vote or person moves.

Ten weeks show other facts: 2014-W39, 2014-W46, 2014-W51, 2015-W03, 2015-W12, 2015-W27, 2015-W34, 2015-W48, 2018-W08 and 2021-W50. Week 46 of 2014 can be compared now because its own sitting is complete. The other nine have one or two more earlier weeks to compare with. Week 3 of 2015 had no fact before. In 29 more weeks the same facts stay in the same order, and at least one printed percentage moves. The largest move is the longest debate of 2014-W48, from 100 % to 93 %.

### Fixed

- **A speech on procedure printed inside another member's speech no longer keeps that speech out of the data.** Both are stored, each under its own speaker. The reviewed list names the six places, and each speech has the page that DIP, the Bundestag's documentation system, gives. One more case stays held back, in 18/89: there the first speaker goes on after the speech on procedure.
- **Item 3 of sitting 18/3 ends on page 99 A** (96 B before), where its last speech begins. It is linked to one more DIP record, which makes 18,884 links from an agenda item to a DIP record (18,883 before).

### Changed

- **The comparison with CPP-BT, another collection of Bundestag speeches, counts two more speeches.** Both collections hold 81,420 speech ids (81,418 before), and CPP-BT alone holds 2,339 (2,341), 69 of them because we hold the unit back (71). Surnames are compared on 81,414 ids (81,412) and parliamentary groups on 71,322 (71,320). The six speeches on procedure add no id, because CPP-BT has one id for the whole passage. The id in 18/2 was counted before, through a speech by Thomas Oppermann in the same passage. These figures are calculated, and the comparison itself was not run again.
- **The codebook, the methods and the sources page name DIP as the source of the pages of these six speeches,** and the codebook also of the last page of item 3 of 18/3.

An existing store takes these changes with the online update that 0.50.60.0 needs.

## [0.50.63.0] - 2027-01-01

Seven speeches are in the data for the first time, and with them eight mündliche Erklärungen, statements a member makes outside the debate. In seven sittings of 2014 and 2015 the Bundestag's file prints such a statement inside the speech before it, and the program held the whole speech back. In sitting 18/112, Volker Kauder's speech and Sahra Wagenknecht's reply to it counted nowhere. The other six speeches are by Katrin Göring-Eckardt (18/26), Thorsten Frei (18/89), Julia Obermeier (18/97), Arnold Vaatz (18/98), Ralph Brinkhaus (18/117) and Eckhardt Rehberg (18/118). The store now holds 61,797 speeches (61,790 before) with 292,186,445 characters (292,132,450), 130 mündliche Erklärungen (122) and 46,772 contributions in all (46,764). 77 units are held back (84), and 140 turns of other people inside such units (150). No vote or person moves.

Six weeks and months show other facts: 2015-03, 2015-04, 2015-W29, 2015-W34, 2015-W51 and 2016-W07. March 2015 had no fact before, because two of its speeches were held back. In 28 more weeks and months the same facts stay in the same order, and at least one printed percentage moves. The largest move is the most active member of May 2015, from 71 % to 62 %.

### Fixed

- **A statement printed inside another member's speech no longer keeps that speech out of the data.** Both are stored, each under its own speaker. The reviewed list names the eight places, and the program stops if the file does not have that person speaking there. DIP, the Bundestag's documentation system, lists a statement of the same person at each of them.
- **Four agenda items end on the page where their last statement begins.** These are item ZP 4 of 18/89 (8430 D, before 8428 C), item 21 of 18/98 (9373 A, before 9371 D), item 1 of 18/117 (11387 A, before 11385 A) and item 1 of 18/118 (11485 D, before 11484 A). With its new pages, the item of 18/89 is linked to two more DIP records and four more documents, among them the two Entschließungsanträge 18/4141 and 18/4146. That makes 18,883 links from an agenda item to a DIP record (18,881 before) and 77,120 to a document (77,116).

### Changed

- **The comparison with CPP-BT, another collection of Bundestag speeches, counts the seven speeches.** Both collections hold 81,418 speech ids (81,411 before), and CPP-BT alone holds 2,341 (2,348), 71 of them because we hold the unit back (78). Surnames are compared on 81,412 ids (81,405) and parliamentary groups on 71,320 (71,313). The differences found stay 319 and 1. These figures are calculated from the seven speeches, and the comparison itself was not run again.
- **The codebook names DIP as the source of the pages of these eight statements,** and of the last page of the four agenda items above.

An existing store takes these changes with the online update that 0.50.60.0 needs.

## [0.50.62.0] - 2027-01-01

Two speeches are in the data for the first time: Matthias Miersch's in sitting 20/11 (13 January 2022) and Christine Lambrecht's in sitting 19/193. When the chair had called the next speaker, that person answered the chair with a short remark, such as "Das freut mich sehr." The Bundestag's file prints the call and the remark inside the speech before, and the program could not place them, so it held that speech back. The store now holds 61,790 speeches (61,788 before) with 292,132,450 characters (292,123,268). 84 units are held back (86), and 150 turns of other people inside such units (152). The number of contributions stays 46,764, and no vote or person moves.

A week or month with a speech held back is left out of every comparison of speeches and debates. January 2022 and its second week were left out because of Miersch's speech, and take part now. 19 weeks and months show other facts: the months 2022-01, 2022-04, 2022-05, 2022-07, 2022-11, 2023-01 and 2023-04, and the weeks 2022-W02, W08, W11, W12, W14, W19, W22, W38, W45 and W47, 2023-W11 and 2024-W23. January 2022, its second week and January 2023 had no fact before. July 2022 has none any more: its most active member gave 4 speeches, which beats 44 % of the earlier months instead of 50 %, and nothing under 50 % is shown. In 52 more weeks and months the same facts stay in the same order, and at least one printed percentage moves.

### Fixed

- **What the next speaker says to the chair before their own speech no longer keeps the speech before out of the data.** It counts as procedure and is stored neither as a speech nor as a contribution. The program reads it so only where the chair has called that person by name as the next speaker ("Nächster Redner" or "Nächste Rednerin"), the speaker before says nothing more, and the next speech in the file is that person's.

### Changed

- **The comparison with CPP-BT, another collection of Bundestag speeches, counts the two speeches.** Both collections hold 81,411 speech ids (81,409 before), and CPP-BT alone holds 2,348 (2,350). These figures are derived from the measurement of 2026-12-17, not measured again.

An existing store takes these changes with the online update that 0.50.60.0 needs.

## [0.50.61.0] - 2027-01-01

Eleven Kurzinterventionen, short remarks from the floor after a speech, are in the data for the first time, and with them five answers to them (Erwiderungen). The Bundestag's file prints the reply of the person who gave the speech inside the remark, and the program held back both. In sitting 18/42, Sibylle Pfeiffer's remark to Uwe Kekeritz and the answer counted nowhere. The store now holds 1,587 Kurzinterventionen (1,576 before), 1,439 Erwiderungen (1,434) and 46,764 contributions in all (46,748). 86 units are held back (97), and 152 turns of other people inside such units (163). The number of speeches stays 61,788, and no id changes.

Seven weeks show other weekly facts: 2018-W08, 2018-W11, 2018-W39, 2018-W45, 2019-W19, 2021-W12 and 2021-W34. Three weeks (2018-W08, 2018-W11 and 2020-W45) had a unit held back and were left out of every comparison of speeches and debates. They take part now. In 35 more weeks the same facts stay, and 49 printed percentages move by 1 to 5 points.

### Fixed

- **An answer printed inside the remark it answers is a contribution of its own.** These are one answer each in 18/21, 18/88 and 18/110 and two in 18/42. Each belongs to the speech it defends, and DIP, the Bundestag's documentation system, lists an Erwiderung for exactly these five. The program reads such an answer only where the chair calls the person by name, nobody but the chair speaks afterwards, and it has at least 30 words.
- **Whoever declines to answer no longer keeps the remark out of the data.** "Nein." or "Ich verzichte, vielen Dank." counts as procedure. This is so in six cases: 18/11, 19/12, 19/14, 19/189 and two in 19/20.

### Changed

- **The comparison with CPP-BT, another collection of Bundestag speeches, has 11 more ids in common.** 81,409 ids stand on both sides (81,398 before), and 2,350 stand only in CPP-BT (2,361), 80 of them because we hold the unit back (91). Surnames are compared on 81,403 ids (81,392) and parliamentary groups on 71,312 (71,301). The differences found stay 319 and 1. These numbers follow from the 11 new ids; the comparison itself was not run again.
- **The column `parent_rede_id` of an answer printed inside a remark names the speech, not the remark.** The codebook says so, and that such an answer carries the page of the remark. For the answer in 18/21 that is 1666, while it is printed on 1667.

An existing store takes these changes with the online update that 0.50.60.0 needs.

## [0.50.60.0] - 2027-01-01

The headings of agenda items are complete. 1,037 of 8,395 lacked a line the Protokoll prints, or held one that is no heading. Item 4 of sitting 21/114 now names the second motion debated under it in full, with the words "ZP 2 Beratung des Antrags …" before its title. The records of DIP, the Bundestag's documentation system, are matched to agenda items by their headings, so 29 items gain records of their own debate. There are 18,881 links from an agenda item to a DIP record (18,836 before), 77,116 to a document (77,058) and 14,522 to a policy field (14,520). None is lost. The store holds 15,063 proceedings (15,058) and 23,948 of their steps in parliament (23,942). No speech, contribution, vote, link from a vote to an agenda item, person or weekly fact moves.

### Fixed

- **Headings have every line the Protokoll prints for them,** in printed order. 925 lacked an opening line or a title that the file marks as part of an additional item (Zusatzpunkt) or of a lower level. 62 lacked a line that it marks as spoken text, such as the title "Klare CO₂-Reduktionen im Flugverkehr schaffen" in 18/215. 20 lacked a title or a committee's report that it marks as the line of a document or of a referral.
- **48 headings no longer hold lines that are none:** the closing line of the sitting, a correction to an earlier sitting ("Berichtigung"), the chair's call of an item, or a note such as "(Unterbrechung von 17.46 bis 17.53 Uhr)".
- **Item 1 of 19/113 is named after the budget for 2020 that was debated,** not "Berichtigung".
- **The item of 19/161 without a number is Tagesordnungspunkt 32,** as the chair calls it. Its `agenda_items.id` is new.

### Changed

- **432 agenda items have no heading (430 before).** An item of 18/112 and one of 21/28 had only a call or a correction as heading.
- **65 of the 475 reviewed links between votes and agenda items quote the heading as it reads now.** The links are the same.
- **The list "Meiste Reden" on the page of a sitting names more items by their subject.** 182 items showed a number and the procedure, such as "4. Beratung des Antrags der Abgeordneten …", cut off before the subject; none does now. An item that bundles several is named after the first, without the number of the next, and no longer after the law of a later one. The lists of sittings and persons use the same rule: 54 items with a Rede have a better subject or procedure there, such as "Wahl eines Stellvertreters der Präsidentin" without the "Wahlvorschlag der Fraktion der AfD" before it.

An existing store needs an online update to take these changes. An offline rebuild stops without changing it, because it lacks some records from DIP.

## [0.50.59.0] - 2027-01-01

Agenda items that were fetched long ago now have the same links to DIP, the Bundestag's documentation system, as items fetched today. Until now an item kept the matches of the day its sitting was fetched, even after its page or heading had been corrected. The debate on the evidence heard by the first committee of inquiry, in sitting 20/210 (Tagesordnungspunkt 10), had no link and no topic, although DIP records it. Every rebuild now matches all DIP records with all agenda items. 44 agenda items gain links or papers, and none loses any. No speech, contribution or vote changes, and every vote keeps its agenda item.

### Fixed

- **40 links from agenda items to the proceedings in DIP are new:** 18,876 links (18,836 before), at 18 agenda items in 10 sittings. 14 of them are at 19/233 Tagesordnungspunkt 51. The data holds 15,067 proceedings (15,058 before) and 23,954 stages of proceedings (23,942).
- **112 links between agenda items and papers are new:** 77,104 links (76,992 before), at 32 agenda items. Nine of them are in sittings 21/106 and 21/109. 36 more documents have a web address.
- **Six debates have policy fields that had none:** 19/161 Tagesordnungspunkt 25 and Zusatzpunkt 17, 20/97 Zusatzpunkt 5, and 20/210 Tagesordnungspunkt 10, Tagesordnungspunkt 11 and Zusatzpunkt 43. There are 14,521 rows of policy fields (14,519 before).
- **One agenda item no longer has policy fields.** 19/233 Tagesordnungspunkt 51 had Staat & Demokratie, Wirtschaft & Finanzen and Soziales from some 180 papers it bundles. Its only speech is about petitions, for which DIP names no subject.
- **In early 2025, far fewer speeches stand without a topic.** Those last weeks of the 20th Bundestag have only six sittings in the data, so a few debates move the shares a lot. Speeches without a policy field hold 4.3 % of the text there (15.8 % before). Staat & Demokratie has 13.0 % (7.8 %), Außenpolitik 12.9 % (11.6 %), Verteidigung 10.2 % (8.9 %) and Energie & Klima 4.4 % (0.8 %). In 2020 and 2023 no policy field moves by more than 0.3 points, and in 2021 none moves. A speech with several policy fields counts in equal parts here.
- **The part "Bildung und Forschung" of the debate on the government's policy in sitting 20/11 stands where it was held:** at the second section of Tagesordnungspunkt 2. DIP's record of it had no agenda item before.
- **The fact "Der meistdiskutierte Vorgang des Monats" counts more proceedings in two months:** 33 in April 2016 (32 before) and 36 in April 2023 (33). No value and no place in the ranking changes.

### Changed

- **An online update matches the stored sittings again when the matching rule has changed,** and then asks DIP for the proceedings that are missing. Run one before the next offline rebuild: `python3 scripts/build_site.py --output-dir .context/site --backfill-incomplete`. `scripts/update_store.py run` does the same only when there is a sitting to fetch. Six agenda items now name proceedings that the local DIP files may lack, and the rebuild refuses to run without them.
- **The papers of a proceeding of the current Bundestag can come from the stored DIP lists.** Before, this held only for bills. A paper newer than these lists is missing until its sitting is fetched again.
- **The methods text describes the matching** and the rule for debates held in several sections.

## [0.50.58.0] - 2027-01-01

Nothing changes for readers of the site or the download. When somebody else speaks inside a speech, the program has to decide what that is: a question, an answer, words of procedure, or part of another speech. It decided this in several places, and two rules stood in the code twice. One module now decides it. No figure moves: all 813 sittings give the same speeches, contributions and votes as before.

### Changed

- **One place decides what another person's words inside a speech are.** The two rules that stood twice are for single cases. In sitting 20/191 the speaker asks the chair to let a colleague answer, and in 20/113 the chair offers one short reply from the floor. Had only one copy of the rule for 20/191 been changed, the speech would have been missing from the data without a message.
- **The chair's offer of a single short reply counts only for the person it names.** Before, it was enough that the name stood somewhere in the chair's words. No sitting so far is read differently.

## [0.50.57.0] - 2027-01-01

Nothing changes for readers of the site or the download. The program that reads the Protokolle had eight places that each worked out for themselves who is speaking inside a speech: the speaker, the chair or somebody else. They did not always agree. One module now answers this for all eight. No figure moves: all 813 sittings give the same speeches, contributions and votes as before.

### Changed

- **One rule says who is speaking inside a speech.** In the 18th and 19th Wahlperiode the official files sometimes print the chair like any other speaker. Some of the eight places did not recognise the chair there. One of them looks for the words that announce a Kurzintervention, a short reply from the floor. It missed them in sitting 18/85, where a hand-made entry already gave the right result.

## [0.50.56.0] - 2026-12-31

Four kinds of typesetting error in the Bundestag's files no longer reach the data. 3,211 words and names had a space after their hyphen ("SPD- Fraktion"), so a search missed them. Jens Spahn's speech in sitting 18/11 is in the data now: the file prints "Klein- Schmeink" for the member who asks a question in it, so the program could not tell who was speaking. There are 61,788 speeches (61,787 before), 46,748 contributions that are no speeches (46,743), and 97 withheld units (98), still in 70 sittings. The wording of 1,236 speeches and 330 contributions changes. All speeches together have 292,123,268 characters (292,113,751). No vote moves, no link from a vote to an agenda item, and no policy field.

### Fixed

- **Words divided after their hyphen are whole,** 3,211 of them, 3,074 in the 18th Wahlperiode: "CDU/CSU- Fraktion" is "CDU/CSU-Fraktion", "Winkelmeier- Becker" is "Winkelmeier-Becker". "Bundes- und Landesebene" stays as it is. In 12 notes on applause and calls the hyphen was a dash between two notes, and is one now.
- **The space after a punctuation mark is back in the 20th and 21st Wahlperiode too,** in 77 places ("1.Der Bundesrat"), and in one more of the 19th. Names like "Table.Media" stay as they are.
- **Jens Spahn's speech in 18/11 is no longer withheld.** The CDU/CSU has 16,906 speeches (16,905 before). Of the withheld units, 66 would be a speech (67), and they hold 163 turns of other speakers (165). The speech brings two questions by Maria Klein-Schmeink with it.
- **Eight speeches no longer end with words of the chair.** The file prints the chair's name there as an ordinary paragraph. The speeches are 78 to 303 characters shorter: one each in 19/87, 19/135, 19/173, 19/193, 20/25 and 21/14, two in 20/188. A question in 18/123 loses 43 characters.
- **Question 10 of the question time in 19/13, by Ingrid Nestle, is a contribution of its own.** It stood in the answer before it. There are 10,036 questions of a question time (10,035 before).
- **Two questions Petra Pau asked as a member, while someone else was in the chair, are in the data:** in 18/113 to Lars Castellucci, and in 18/96 to the government. They were taken for words of the chair. With them there are 3,672 Zwischenfragen (3,669 before) and 7,931 questions to the government (7,930).
- **Six questions now name who asked them,** in 18/19, 18/22 (two), 18/105, 18/108 and 18/114. 93 contributions are left without a person (99 before).
- **24 agenda items carry the number the chair calls.** The file gives a garbled name ("Tagesordnu" in 18/88) or none. 11 speeches handed in in writing, in 19/189, 20/36 and 20/54, now belong to their item, so 1,191 contributions are left without one (1,202 before). One item of 19/161 has no number yet: its number waits for two records from DIP, the Bundestag's documentation system.

### Changed

- **40 of the 1,964 weekly and monthly facts change their value,** by a few characters. None changes its winner or its rank.
- **Some ids are new.** The 24 renamed agenda items have a new `agenda_items.id`. In the question time of 19/13, the 76 contributions after question 10 move up by one place, and each takes the id the next one had.
- **One speech in 18/39 takes its page from the XML file again,** not from the PDF. The page is the same, and 858 speeches have theirs from the PDF (859 before).
- **The licence files and the codebook name the third correction.** No licence term changes.
- **The list of errors in the official sources has three new entries:** divided words (E31), names of the chair printed as a paragraph (E32) and garbled agenda items (E33).

An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.50.55.0] - 2026-12-30

Nothing changes yet for readers of the data or the site. A planned page for each of the 742 roll-call votes has seven cases without an agreed wording, and in each of them the page could say something false. A document now lists them for a decision. No figure moves.

### Added

- **The seven undecided cases of a vote's page, each with a count, the options and a recommendation** (`docs/plans/vote-page-states.md`). One example: on one vote (948) the site does not know whether the committee recommended accepting or rejecting the motion. The page should then say so, because "angenommen" alone would read as the outcome of the motion.
- **A gap in the vote data is recorded as open work:** votes 397 and 398 lack the committee recommendation they were taken on.

## [0.50.54.0] - 2026-12-30

From the second data release on, a script can prepare the next one. It compares every value with the last published release and stops when one has changed, until a person has given the reason. So a changed page number or text cannot go out without a line in the changelog of the release. The script is off. It runs only when somebody starts it or sets up its weekly job, and it publishes only when told to. No data release exists yet, and no figure moves.

### Added

- **A command that cuts the next data release:** `scripts/release_job.py run`. When the week of the newest sitting is over and complete, it copies the database, runs the release checks, compares the copy with the published release, drafts the text that says what changed, and makes a dry run. It ends with the one command that publishes the release.
- **Changed values wait for a person.** The script lists each value that differs from the published one in a file, with the reason left to fill in, and sends a notification. A release goes on only when its changes file names all of them. What normally goes on after a sitting, such as the state of a bill or a member's office, stops nothing and is counted in a note.
- **A weekly job for the Mac, off until it is set up:** `scripts/release_job.py schedule` prepares a release every Monday at 07:00, and publishes it only with `--publish`. A failed step sends a notification.

### Changed

- **The report of the daily update names the new script** where it said that a person has to write the changes file of the next release.

Downloading a published release, publishing and the weekly start have been tested with stand-ins only, because no release exists yet. How often an ordinary week will stop for a person is not known.

## [0.50.53.0] - 2026-12-30

Nothing changes for readers of the data or the site. Six tests compare the program that reads the Protokolle with the official files of real sittings. They had been skipped without anyone noticing, and now they run again. All six pass on the data of 30 December. No figure moves.

### Fixed

- **The checks against real sittings run again.** Five of them looked for the files under the project's old folder name, and the sixth was skipped in every additional working copy of the repository. They now find the files in the main copy. `OPEN_PARLAMENT_REFERENCE_STORE` can name another place, and a wrong name there fails the run. On a machine without the full data they are skipped, as before.

## [0.50.52.0] - 2026-12-31

The Bundestag offers only the newest version of its file on the Members, the MdB-Stammdaten, from which the seat counts are derived. It lists committee seats for the current electoral term only, so a version nobody fetched in time was gone. The daily update now keeps each new version in a private archive. The data still uses the file it was built with. No figure moves.

### Added

- **Every `update_store.py run` first asks the Bundestag for the MdB-Stammdaten** and archives a version it does not have yet. It does this also when no new sitting is there. A failed try does not stop the update. It is a warning in the log, and a notification follows after a week of failed tries.

### Fixed

- **A file that cannot be read is kept, reported and downloaded again on the next run.** Some damaged files used to end a refresh with an error instead of a warning.
- **A power cut right after a download no longer leaves an empty file in the archive.**
- **Two refreshes at the same time no longer delete each other's unfinished download.**
- **`--enrich mdb-stammdaten` no longer replaces a stored file it cannot open.** It warns and leaves the file in place, because no copy of it could be kept.

## [0.50.51.0] - 2026-12-31

A sitting's roll-call votes count as completely read only when that is proven. Until now, an empty page of the Bundestag's vote list, such as a maintenance page, passed for the end of the list. Later updates could have missed votes without anyone being told. No vote in the data is missing for this reason, and no figure moves.

### Changed

- **A sitting without a listed vote is checked against two other sources.** If DIP, the Bundestag's documentation system, records a roll-call vote that the list lacks, the sitting stays marked as incomplete, however old it is. If a complete Protokoll never mentions one and DIP records none, the sitting counts as complete at once. Before, such a sitting could wait up to 14 days.
- **A week that is still running yields no weekly record,** such as the closest vote of the week, because a later sitting can still change it. Months already worked this way. No page and no download shows these records at present.
- **The build stops when two members of one vote are taken for the same person,** and names both. Before, the second would have replaced the first, and one vote cast would have been lost. None of the 742 stored votes has such a pair.

### Fixed

- **Only a list page that reaches a vote older than the sitting proves that all its votes were seen.** A page without entries now marks the sitting's votes as incomplete.
- **An update that reads past a sitting's date and finds no vote keeps the votes already stored,** also when the list may not be up to date yet or DIP says that it lacks a vote.
- **A vote that appears on two pages of the list counts once.** This happens when the Bundestag adds a vote while an update is reading the list.
- **An outage of the page with the Excel files of the votes costs one wait of about three minutes,** not one for every vote.

No update has run against the Bundestag's website with this version yet.

## [0.50.50.0] - 2026-12-31

For votes on motions that DIP, the Bundestag's documentation system, does not summarise, the site quotes what the motion itself demands. Three motions had no quote because footnotes with web addresses stand between their demands: 21/354, 21/2553 and 21/4750 (votes 988, 1004 and 997). The program can now read all three. Their quotes stay hidden until someone has compared them with the official PDFs, so the site still says "Keine Beschreibung in DIP" there. No figure moves, and no quote changes.

### Changed

- **Footnotes that hold only web addresses no longer stop the quote of a motion.** They are left out when the text proves where they end and which sentence refers to them. In every other case the motion stays without a quote. The number of the reading rule stored beside each of the 106 motions it has read (`documents.forderung_version`) goes from 11 to 12.
- **The data documentation names one more reason for a missing quote.** The code `no_passage` can now also mean that a quote was found but not yet compared with the official PDF. The description of `documents.forderung_state` says so, and so do those of the tables `documents` and `votes`.

## [0.50.49.0] - 2026-12-31

In a roll-call vote on a committee's recommendation, a Ja can stand for or against the motion. The download marked only one side: `votes.inverted` was 1 where the committee recommended rejection, and empty everywhere else. Now it is 0 where the chair or DIP, the Bundestag's documentation system, shows that the committee recommended acceptance. That holds for 156 of the 742 votes. 113 votes stay 1. 473 are empty (629 before), most of them votes on the motion or bill itself. No result of a vote, no count of members who voted against their group and no value of a Fakt moves.

### Fixed

- **A recommendation to accept is told apart from an unknown one.** 126 of the 156 votes rest on the chair's words in the Protokoll, 30 on the decision DIP records. `inversion_source` and `inversion_excerpt` name and quote the evidence for them too. In the table `vote_member_overview`, 105,902 rows that were empty now hold 0.
- **Eight votes on a recommendation stay empty.** For vote 948, DIP and bundestag.de count the Ja differently (585 and 584). In the other seven, DIP's "Annahme" is not about a motion or bill the committee judged: 816 and 989 are on objections to an election, 574, 647, 822 and 902 on a proposal of the Vermittlungsausschuss, and 1034 is on an Entschließung.
- **Vote 611 names both of its Drucksachen.** bundestag.de prints one of them with a doubled slash, "19//9956", and the dataset had left it out. So there are 1,820 links from votes to Drucksachen (1,819 before) and 3,127 sources of Fakten (3,126). The list of errors in the official sources has the misprint under E24.

### Changed

- **A failed recommendation to reject no longer counts as an accepted motion.** The motion is then still open, so `votes.application_result` is empty unless DIP records the outcome. None of the 742 votes has this case.
- **The note on a computed result says what is known:** "kein amtliches Ergebnis eindeutig zugeordnet". Before, it said that no official result was found, also where DIP has one that differs by a few votes.
- **An online update judges the votes of stored sittings again,** because the rule for them changed. `--offline --repersist` does so too.
- **The licence texts, start guides, methods text and data dictionary describe both directions.**

## [0.50.48.0] - 2026-12-31

A data release now stops when a link between a roll-call vote and an agenda item rests only on a printed Drucksache number and nobody has reviewed it. `DATA.md` says that all these links were read one by one. That was true, but no check kept it true. No figure moves: the data has 28 such links, and all of them are reviewed.

### Changed

- **`--publish` asks for a review of every link that rests on a printed number alone.** Such a number stands in the Protokoll without a web link, and neither DIP, the Bundestag's documentation system, nor a linked paper confirms it. A shared number can lead to the wrong debate. The release check looks at 64 votes now (52 before) and refuses none. A dry run names each link that lacks a review. In a budget debate a paper from DIP does not count as confirmation, because DIP lists the papers of the whole budget under every debate.
- **`DATA.md` names the new condition** beside the two it already had: votes that a later step of the link rule placed, and votes linked to several agenda items.

Two rare kinds of such a link could still pass the check. No link in the data is of either kind.

## [0.50.47.0] - 2026-12-31

The page of a sitting now says which committees advised on a bill or motion that came to a roll-call vote. Until now it named only the committee that wrote the recommendation for the vote. 527 of the 742 roll-call votes have the new line. No figure moves. The download does not change either, because its table `position_referrals` already held the referrals.

### Added

- **The other committees that advised stand under "Worum es geht",** as "Mitberatende Ausschüsse: …". The line stands under each bill or motion the vote is about, because DIP, the Bundestag's documentation system, records the referral there. The vote itself can be on a motion attached to the bill.
- **The budget committee is marked where it only reports on the cost,** with "nach § 96 der Geschäftsordnung". This is so for 152 votes.
- **Only referrals from before the day of the vote count.** On 13 June 2024 the Bundestag rejected going on without the committees and referred the bill afterwards, so that vote has no such line. A committee whose referral was lifted is left out, and one whose role changed counts in its last role.

The other 215 votes have no such line, and the page does not say why. For 130 of them the data holds no referral, and in 80 cases the matter went to a leading committee alone.

## [0.50.46.0] - 2026-12-31

Three agenda items no longer list papers of matters that were not debated there. When the Bundestag argues about putting something on or off the agenda, DIP, its documentation system, names every matter the motion is about. The dataset had filed all of them under the debate that followed. The debate on deportation rules in sitting 19/105 (Zusatzpunkt 12) showed 76 papers from DIP, and 49 of them belong to eleven other matters, such as the Fachkräfteeinwanderungsgesetz. It now shows 27. No speech, contribution or vote changes, and every vote keeps its agenda item.

### Fixed

- **66 links between agenda items and papers are gone:** 76,992 links (77,058 before). The papers from DIP go from 76 to 27 in 19/105 Zusatzpunkt 12, from 12 to 5 in 19/37 Zusatzpunkt 5, and from 28 to 18 in 20/109 Zusatzpunkt 14. Each of these papers still stands at another agenda item. A matter that was also debated at the item keeps its papers there.
- **Two agenda items have the right policy fields:** 14,519 rows of policy fields (14,520 before). Zusatzpunkt 12 of 19/105 has Staat & Demokratie instead of Soziales, beside Migration and Innere Sicherheit. Zusatzpunkt 5 of 19/37, a debate on the Parteiengesetz, no longer has Energie & Klima.
- **The shares of topics move by 0.1 points at most.** Energie & Klima in 2018 has 515 speeches and 6.6 % (522 and 6.7 % before). In 2019, Soziales has 1,589 and still 17.8 % (1,602 before), and Staat & Demokratie has 928 and 10.6 % (915 and 10.5 %).
- **The fact "Der meistdiskutierte Vorgang des Monats" counts two more debates as debates on one matter:** 19/37 Zusatzpunkt 5 and 18/2 Tagesordnungspunkt 2. No value shown changes.

### Changed

- **The methods text and the data dictionary state the rule** for the papers, proceedings and policy fields of an agenda item.

## [0.50.45.0] - 2026-12-31

Some roll-call pages of the Bundestag list a member under a group the member did not belong to that day. The dataset counts such a vote for the right group, using the Bundestag's own file on its members. It now does so only where the page does not contradict itself. A data release also stops if the comparison with the seat counts shows votes under the wrong group. No figure moves: as before, 157 votes in 87 of 742 roll calls count for another group than the page lists.

### Changed

- **A vote changes groups only if the page's list of names and its chart agree.** They have to agree for the group the vote leaves and for the group it goes to. Otherwise all votes of that roll call stay where the page has them. Before, a page with a wrong list and a correct chart would have had the vote counted twice. No page in the data has this problem.
- **A data release is refused while votes stand under the wrong group.** The export compares each group's total in a roll call with its seats on that day. If one group has too many votes and another has too few by the same number, the release stops and names the roll calls. The check does not catch every case. The methods text describes both rules.
- **`--without-stammdaten` is refused where it does nothing.** The option lets a rebuild go on without the Bundestag's file on its members. Together with `--offline` alone, which rebuilds nothing, it was ignored without a word.

### Fixed

- **The description of the order of the groups in a roll call is complete.** The column `rank` follows the page. A group that only gets a row because a vote was moved to it comes last.

## [0.50.44.0] - 2027-01-01

The pages on laws (Gesetzesvorhaben) now come from the same database as the download. Until now they came from the working files of the build, and the two disagreed in places. For 13 of the 2,420 laws the database knew a later paper, a report of the Bundesregierung to the Bundesrat. These laws now show one paper more, and "Zuletzt erfasst" shows the day of that report. For the law with the DIP number 272951 that is 19.04.2024 instead of 26.03.2021. DIP is the Bundestag's documentation system. Ten laws show another latest step, and six link an interrupted debate at its first part. No vote, speech or speaker count moves.

### Changed

- **13 laws have one paper more and a later "Zuletzt erfasst".** DIP lists these reports under the law, and the pages did not know them. By DIP number of the law:
  - 74059: 11 → 12 papers, 12.05.2017 → 16.06.2022
  - 239412: 15 → 16 papers, 14.12.2018 → 06.02.2023
  - 239413: 16 → 17 papers, 14.12.2018 → 25.10.2023
  - 244954: 10 → 11 papers, 20.09.2019 → 29.02.2024
  - 248388: 16 → 17 papers, 29.11.2019 → 10.11.2022
  - 267726: 14 → 15 papers, 07.05.2021 → 12.01.2022
  - 269715: 24 → 25 papers, 28.05.2021 → 01.09.2023
  - 272013: 19 → 20 papers, 07.05.2021 → 05.07.2022
  - 272039: 21 → 22 papers, 07.05.2021 → 21.09.2022
  - 272951: 9 → 10 papers, 26.03.2021 → 19.04.2024
  - 273064: 11 → 12 papers, 28.05.2021 → 25.01.2022
  - 273899: 18 → 19 papers, 25.06.2021 → 31.08.2022
  - 278110: 9 → 10 papers, 25.06.2021 → 31.08.2022
- **Two of these laws, 272951 and 278110, also name the Bundesregierung among the authors of their papers.**
- **On ten laws the decision of the Bundesrat is the latest step, no longer a motion of the same day.** "Antrag" becomes "Beschluss" on 59363, 64401, 81584, 254565, 254949, 257234, 267785, 307621 and 312313. "Gesetzesantrag" becomes "Beschluss" on 338371.
- **An interrupted debate is linked at its first part.** This concerns the sittings 19/181, 20/26, 20/52, 20/120, 21/29 and 21/94 and the laws 267642, 285457, 290223, 302729, 324698 and 338317. The number of speeches is the same.
- **`data/bills.json` has 44.4 MB instead of 63.3 MB,** because the raw records of DIP are gone from it. Its field `primary_document` names the paper of the Bundestag on 24 laws that were brought into both houses, no longer that of the Bundesrat (338317: 21/7300 instead of 450/26). No page prints this field.
- **The quarters of a page in "S. 27594A–27602D" come from the database too,** no longer from the cached reports.

### Fixed

- **The history of law 340166 lists each paper once:** 15 entries instead of 19. Four papers stood there twice, once under the law's former title.
- **The database and the download give law 340166 its current title.** It gains "sowie zur Änderung weiterer Gesetze", the name since the committee changed it. The page showed that title already. No other title in the data changes.

## [0.50.43.0] - 2027-01-01

Motions and reports now stand on the agenda item where the Bundestag debated them. Until now this held only for bills. In sitting 19/5, six speakers debated the motion on the pay of Members (19/236), but their agenda item named no proceeding, no policy field and no vote. 27 agenda items with 217 speeches now name a proceeding for the first time. The pages of 48 sittings and 174 bills change, and so do four pages of policy fields, the list of votes, the start page, the Puls page, the database page and the page on sources. No speech and no vote is added or lost, and the format of the download stays the same.

### Changed

- **A motion or report is linked to the agenda item under which DIP, the Bundestag's documentation system, lists speeches on it.** There are 19,184 links between agenda items and stages of proceedings (18,836 before). Of the 348 new ones, 302 are motions for a resolution, 21 concern committees of inquiry, 7 are reports, 6 are motions and 12 are of other types. Motions for a resolution without an agenda item fall from 396 to 96, other motions from 675 to 673.
- **60,302 of the 61,787 speeches stand at an agenda item with a proceeding (60,085 before),** on 7,251 agenda items (7,224). 270 of 18,370 linked stages stand at more than one item (262 of 18,030), because some debates were interrupted. The rule that reads the printed paper now makes 5,125 links (5,252), since 127 of them are found by the speeches first.
- **Three agenda items get their first policy field,** so 1,580 speeches stand at an item without one (1,600 before). Zusatzpunkt 5 of 19/5 and Tagesordnungspunkt 7 of 20/178 get "Staat & Demokratie". Tagesordnungspunkt 14 of 20/169 gets "Wirtschaft & Finanzen". Tagesordnungspunkt 22 of 19/221 lists its two fields in another order. 47 more items keep theirs, with DIP's subject area as the source.
- **The vote on the motion on Members' pay (vote 495) also stands at the item where it was debated and called.** There are 714 links between agenda items and votes (713 before). It is the only vote at two items, and both links were checked against the Protokoll.
- **Agenda items have 77,211 links to documents (77,058 before).** The data holds 15,059 proceedings (15,058), 23,944 stages of proceedings (23,942) and 33,192 links between proceedings and papers (33,190). Four papers change their title: 18/2533, 18/2866 and 56/25(B) had none, and 18/419 is now named after the other of its two proceedings.
- **62 of the 1,964 facts change, 61 of them on the proceeding debated most in a month.** October 2017 and October 2021 get a value of 6 speeches each, too few to be posted, and later months are compared with more months. For May 2022 the most active Member now leads, and for July 2022 a second fact may be posted. The facts cite 3,128 sources (3,126 before).

### Fixed

- **Notices that DIP has no records for an agenda item are right again after a rebuild.** They were written when a sitting was fetched and stayed when links were added later. 17 false notices go and 8 true ones come, on 25 sittings, so there are 658 (667 before).

Government statements, agreed debates, Aktuelle Stunden and addresses are not linked this way yet. The stored DIP records lack 15 of them, so they wait for the next online update.

## [0.50.42.0] - 2027-01-01

The pages of the site look the same as before, and no figure moves. This version prepares the new look of the pages on single sittings. They will share one stylesheet with the rest of the site, so that file now has to be there before the first of these pages, and no old page may stay behind that needs a deleted one.

### Changed

- **The shared stylesheet, script and fonts are written before the first page of a sitting.** Until now they came last. Once those pages use them, a build that stopped halfway would have left pages without any layout.
- **The page of a sitting that is no longer in the database is deleted.** An example is a sitting that was left out on purpose. The build prints the name of each page it deletes, and the sitting's data files stay. The page of a sitting that the database holds is never deleted, and a build that did not write all of them deletes none.

### Fixed

- **A build says so when another one replaced the database while it wrote the pages.** It now ends with an error and asks for a new run. Before, it reported success although its pages were older than the database.

## [0.50.41.0] - 2027-01-01

A site can no longer be built from two states of the data. When an update fetched sittings and then failed, the next offline build took the new reports and the old database. The page of a sitting could then show a vote that the pages of the Members and the download lacked. Such a build now stops and names the repair. No figure moves, and the format of the download stays the same.

### Changed

- **An offline build stops after an update that failed halfway.** The update notes each report it saves in `data/rebuild-pending.txt`, and the rebuild of the database removes the notes. While one is left, a plain `--offline` build writes no page and no download. `--offline --repersist` takes the reports into the database and clears the notes. With `--database-path`, rebuilding one database does not hide that another still lacks the reports.
- **A build also stops when another one saved a newer report while it was running.** Before, it could put the older report back.
- **A slow answer from the Bundestag's file server ends the requests, not the run.** The file that took over 10 seconds is kept, and the sittings after it are named as not fetched. Before, the file was lost and the run ended in an error without its summary.
- **An update that DIP cut off now lists the sittings it lost.** DIP is the Bundestag's documentation system. When it gives no list of Members or no proceedings, the update still stops and the database stays as it was.

### Fixed

- **The page of a sitting that was excluded later is removed.** It used to stay on disk, though no page linked to it.
- **A sitting taken back from the exclusion list is no longer called excluded.** The file `data/features.json` could repeat the old reason for up to seven days.
- **A damaged description of the download is refused by name.** `--data-manifest` now checks every count, date and list that the pages on the data and the analyses read. Before, such a file could end the build in an error, or a missing list could read as "nothing excluded".

## [0.50.40.0] - 2027-01-01

The week page ("Wochenübersicht") and its feed now show what the database holds, and the database is also the source of the download. Until now both came from the working files of the build. A new query on the Daten page gives the figures of every week, so a reader can check them. For the week of 7 December 2026 it gives 260 speeches and 33 agenda items. No figure moves. Of the 278 week pages, 277 are identical to before. The page of week 12 of 2017 now lists the two sittings of 22 March 2017 in the order they took place, 18/223 before 18/224.

### Added

- **A twelfth query on the Daten page says how much was said in each week with a sitting** (`r19-sitzungswochen`). It gives the sittings, speeches, agenda items and characters of 278 calendar weeks. An agenda item that was interrupted and resumed counts once per sitting. The query always counts the whole week. The comparison of two weeks on the week page sometimes counts only the weekdays both weeks share, and then shows less.

### Changed

- **The week page and its feed are built from the database.** That covers the speeches, the agenda items with their proceedings and policy fields, and the mark for a roll-call vote.
- **In the feed, some labels have a normal space** where the official file has one that prevents a line break, for example in "Tagesordnungspunkt 32" (field `top_id`). Of the 278 weeks, 32 have such a label.
- **The download has export format 59 (55 before),** because of the new query and its CSV file. The tables stay the same.

## [0.50.39.0] - 2027-01-01

The page of a sitting now shows what the database holds, and the database is also the source of the download. Until now the speeches, headings and notes on it came from the working files of the build. After a failed update, such a page could show speeches the download did not have. No figure moves. Of the 813 pages, 703 are identical to before. The other 110 differ in one invisible character: a label such as "Tagesordnungspunkt 28" now has a normal space where the official file has one that prevents a line break.

### Changed

- **The page of a sitting is built from the database.** That covers the agenda items with their headings, documents and policy fields, the speeches and other contributions with the printed names and offices, the withheld texts, the notes, and the gap of a sitting whose official file breaks off. The votes came from the database before.
- **The working files still supply two things:** summaries written by an AI, of which there are none, and the view for developers, which no published page has.

## [0.50.38.0] - 2027-01-01

The database and the download now also hold what the page of a sitting prints and only the working files of the build had. That is the name and the office printed with a speech, the layout of a heading, and the notes on what could not be matched. The page of a sitting does not read the new data yet, so it looks the same; the Daten page lists the new tables and columns. No figure moves.

### Added

- **Each speech has the name and the office printed with it** (`speeches.speaker_name` and `speaker_role`; `contributions.speaker_role` for other contributions). For 1,305 of 61,787 speeches the name differs from the one in the person's record, for example "Uli Grötsch" and "Ulrich Grötsch". 3,319 speeches have an office. Name particles such as "von der" are missing in 149 speeches: the data says "Dr. Ursula Leyen". That fault is older and is not fixed yet.
- **The headings of agenda items are there paragraph by paragraph, as printed,** in the new table `agenda_item_heading_paragraphs` with 65,740 rows. Until now the download had each heading only as one line.
- **The notes on a sitting are in the new table `protocol_warnings`** with 1,262 rows. They say what could not be matched and what differs from DIP, the Bundestag's documentation system. 534 of them only say that DIP delivered its list in several pages.
- **A link between an agenda item and a proceeding says what it rests on.** `agenda_item_positions.placed_by_paper` is 1 for the 5,252 links that rest on a printed document number and not on shared pages.
- **85 agenda items are marked because the Protokoll prints a procedural step there as a speech,** such as an oath or the acceptance of an election (`agenda_items.has_procedural_rede`). Such a step does not count as a speech.
- **For 34 sittings whose official file breaks off, the data gives the page on which the last speech begins,** and whether the file itself or DIP names that page (`protocols.xml_cut_page`, `xml_cut_page_quadrant`, `xml_cut_place_from`).

### Changed

- **The download has 51 tables (49 before) and export format 55 (52 before).** The database has schema 27 (25 before). An older database has to be rebuilt once with `--offline --repersist`.

### Fixed

- **The methods text gives the right number of links that rest on a printed document number:** 5,252, not 5,265.

## [0.50.37.0] - 2026-12-31

The check that vouches for the redesign now reports differences it passed over before. Among them are a wrong ballot colour, a figure beside the wrong name and text that is newly folded away. It is a tool for development. No page and no download changes, and no figure moves.

### Changed

- **The page comparison reads marks that carry no text.** `scripts/compare_page_content.py` compares the ballot colour beside "Ja" or "Nein", the number of cards and strokes a page draws, and the count behind each part of a vote strip. The member pages alone hold 506,477 such coloured marks, and none was compared until now. A page that draws its first marks is not checked for them. The report counts them as skipped.
- **It notices a figure that moves to the next item.** This covers list items, terms with their descriptions, and the groups of a fact list. Before, only table cells and rows were compared this way.
- **It reports text that readers can no longer reach as before:** text folded away in a closed section, and text hidden from screen readers.
- **It compares how buttons, menus and fields open:** pressed, expanded, chosen, ticked or disabled, and the value behind each option. A sort option that keeps its words but sorts the other way is now a difference.
- **It reads what the marks of a chart say,** such as complete or with gaps. It still does not compare how high a dot is drawn.

### Fixed

- **An attribute that stands twice on one element is read as a browser reads it:** the first one counts, no longer the last.

`TODOS.md` lists the differences the check still misses.

## [0.50.36.0] - 2026-12-31

Nothing changes for a reader of the site or the data. The report that developers use to check a data correction no longer shows a missing measurement as a zero. No figure moves.

### Fixed

- **A count of Abweichler that was never measured no longer reads as 0 in the store comparison.** Abweichler are members who voted against the majority of their parliamentary group. `scripts/compare_store_values.py` adds up their number over all votes. If a store had no such count for any vote, the sum was printed as 0, which looked like a measured drop. It now reads `unavailable`. If only some votes lack the count, the sum covers the others, and the next line says how many are missing. No store is known to lack all of them.

## [0.50.35.0] - 2026-12-30

Two checks that vouch for the redesign and for data corrections report more, and one no longer counts from an outdated file. On the 9,683 pages of the reference build, the page comparison reads the same content as before. No figure moves.

### Changed

- **The page comparison understands the bars of the new design.** They are drawn from two numbers, such as 2 of 62, instead of a width written into the page. `scripts/compare_page_content.py` reported such a bar as lost when a page was redesigned, and missed a later change from 2 to 4 of 62. It now reads the two numbers as the percentage that the old pages print.
- **It reports content that a page hides with inline CSS.** `display:none` and `visibility:hidden` in an element's `style` count as hidden, like the attribute `hidden`. An element that becomes `inert` is reported separately, because readers still see it. `TODOS.md` lists the ways of hiding that the check does not notice yet.

### Fixed

- **The store comparison no longer counts from an outdated export.** `scripts/compare_store_values.py` counts the rows of the recipe `r3-abweichler` on the store's exported copy. If that copy comes from another state of the store, the count now reads `unavailable`.
- **One heading in its report no longer claims too much.** Above votes whose member list differs between the two stores, it said that no Abweichung had moved. That could be wrong, so it now only says that the member list changed.

## [0.50.34.0] - 2027-01-01

The download now shows how often each group in the Bundestag says the words of a topic. Six topics have a published list of words: Klima, Migration und Asyl, Kernenergie, Rente, Wohnen und Mieten, Digitalisierung. A reader can see which words count, which of them carry a group's value, and count again without a word they dispute. No existing figure moves. The new ones cover 61,787 speeches, for example 46,981 hits for Klima and 8,504 for Kernenergie. There is no page for them yet.

### Added

- **Three tables in the download.** `term_patterns` holds the word lists with their exceptions, `term_mentions` how often each speech says each word of a topic, and `speech_words` the number of words of each speech.
- **Three published queries** on the Daten page and in the download. `r14-begriffe-quartal` gives the hits per 10,000 words for each group and quarter. `r15-begriffe-debatten` names the three debates with the most hits behind each of these values. `r16-begriffe-woerter` lists the ten words of a topic a group says most in an electoral term.
- **The rule for what counts** in the methods of `DATA.md`. A word counts from its start, so "Klimaschutz" belongs to Klima and "Geschäftsklimaindex" does not. Older protocols print "CO 2" with a space, and that counts as CO2. The hits show which words a group uses. They do not show what it thinks of them, because whoever rejects a word says it too.

### Changed

- **The data licence names the three new tables** among the project's own work.
- **The format of the download is 56 (53 before).** No existing table, column or id changes.

## [0.50.33.0] - 2027-01-01

The download now says how many members of each parliamentary group take part in roll-call votes. A new query gives one row per sitting and group. It counts the members whom the votes of that sitting list, and those of them who cast at least one vote. On the data of 30 December it has 1,690 rows, for the 314 sittings with a roll-call vote since 2013. No figure moves.

### Added

- **Who takes part in roll-call votes,** as the query `r17-beteiligung-sitzungen` on the Daten page and as a CSV file in the download. Each row also gives the average over this sitting and up to nine earlier ones of the same electoral term. A person counts once per sitting and group, even where the sources hold several records for them. Members without a group have no row.

### Changed

- **The format of the download is 58 (53 before).** No table, column or id changes. Other open changes hold the numbers between.

A missing vote does not mean that the member was absent, because someone in the chamber may not have voted. The minutes print a list of excused members. The download does not use it, not even as a sum, because sums and the published votes together would say something about single members. The methods text in `DATA.md` says so too.

## [0.50.32.0] - 2026-12-31

The page of each policy field now names the debates behind its share. For every year it lists up to five agenda items with the most text, and each one links to its place in the Dossier of the sitting. A reader who sees that a field rose can check which debates did it. The number of speeches missing from a year has a published query too. No figure moves: 1,216 speeches are missing in all, 517 of them in 2026, as before.

### Added

- **The largest debates of each year,** on every page under "Politikfelder im Plenum". Each debate shows its date, its sitting, its number of speeches and its part of the year's text on the policy field. The five hold 43 % of that text on average, so the page also says how many agenda items there were in all. A debate that was interrupted and resumed counts once.
- **Two published queries** on the Daten page and in the download. `r12-politikfelder-debatten` gives the listed debates, 1,069 rows on the data of 30 December. `r13-fehlende-reden` counts, per year, the speeches that are missing because a protocol file stops early. It also marks the years in which more could be missing.

### Changed

- **The analysis pages read the missing speeches from `r13-fehlende-reden`** and link to it. Before, they said that no query held the number.
- **The format of the download is 53 (52 before).** No table, column or id changes.

On the page "Ohne Politikfeld", a listed debate can have a policy field in another of its parts, because each part of an interrupted debate keeps its own. The page says so.

## [0.50.31.0] - 2026-12-31

The page "Quellen und Methode" has the look of the other finished pages, and what it says about its own age is now true. Until now it gave the day of the newest sitting under "Zuletzt erzeugt", as if the page had been made then. No figure moves, and links to its terms and rules still work.

### Changed

- **The page is easier to find your way in.** A list of contents leads to its seven sections, and each source, rule and term has a heading of its own. The page is now called "Quellen und Methode", as the links to it already said.
- **Times read as German dates.** For example, the page prints "17.12.2026, 22:45 MEZ" instead of "2026-12-17T21:45:42Z". Where a source was fetched sitting by sitting, the page says that the time is that of the oldest fetch.
- **The build refuses a download address that starts with `//`,** such as `//host/data/`, in `--data-base-url`. The new page cannot link such an address, so the build would have stopped halfway. Write `https://host/data/` instead.

### Fixed

- **The page says how far its data reach, not a wrong date of making.** The line under the title names the newest sitting. When the page was made stands under "Datenstand", with date and time.
- **The Bundestag's file on its Members is listed among the sources.** The mandates and memberships on people's pages come from it, but the page named it only in the section on licences.

## [0.50.30.0] - 2026-12-31

For a reader nothing changes. The page "Quellen und Methode" reads as before, and no figure moves. The page and the build's status file `data/features.json` now take their list of sittings from the database, no longer from cached downloads. This is one more step towards a site that can be built from a data release alone.

### Changed

- **The Quellen page and the status file no longer depend on cached lists of sittings.** The database holds which sittings the Bundestag lists, which have a page of their own and which are left out on purpose. Why a sitting could not be fetched still comes from the cached list, because the database does not record it.
- **In the status file, sittings of the same day stand by number, the higher first.** The Sitzungen page already does so. Three pairs swap places: 15/117 and 15/118, 13/2 and 13/3, 10/190 and 10/191.

## [0.50.29.0] - 2027-01-01

Each person record in the download says whether the person has a page on the site (`mp_canonical.has_page`). This answer came from the website's list of links. A build of the data without person pages would have said "no" for everyone. Now one rule gives the answer, and the pages and the download both follow it. No figure moves: the same 1,582 persons have a page before and after.

### Changed

- **The download no longer depends on what the website drew.** `has_page` is read from the data itself: who gave a speech or another contribution, whom DIP, the Bundestag's documentation system, lists or listed as a Member, and who is or was a Member by the roll-call votes and the Bundestag's file on its Members. The rule stands in the new file `scripts/persons.py`.
- **The description of the table `mp_canonical` now says who has a page.** The texts of its columns `mp_id`, `canonical_id` and `has_page` are new. The format of the download stays the same.
- **The ids that tell two persons apart are built in one place,** and one file reads the tables that say which record belongs to whom. Two tests refuse code that goes around them. A link that still carries a DIP id replaced by a newer one leads to the page of the newer id, as before.
- **An old download is reused less often when the code is not under git.** An edit to the rules about persons, or to the reviewed corrections of persons, now forces a new one.

## [0.50.28.0] - 2026-12-31

The site, the published queries and the download now count speeches by one shared rule. Until now the pages showed a number stored with each sitting, while the queries and the download counted the speeches themselves. No figure moves: both ways agree for all 61,787 speeches. The data file of the weekly page loses one field that only repeated another.

### Changed

- **One rule says which speeches count, and for which side.** It stands in `scripts/reden.py`. Pages, facts, queries and the download read the speeches through it, and a test refuses a new query that goes around it. The pages about bills still add up the stored number, and pages still count the other contributions of a sitting themselves.
- **A page shows the number of speeches it lists.** The stored number is no longer shown, not even as a fallback. The notes for sittings with a shortened list of speakers are gone, because no sitting has such a list.
- **`feeds/week-radar.json` has no `attributed_speech_count` any more, and its `schema_version` is 2 (1 before).** The field always equalled `speech_count`, which stays.
- **The tool that compares two versions of the data names the government and the Bundesrat as the site does,** for example "Bundesregierung" instead of "Sprechrolle bundesregierung".

## [0.50.27.0] - 2027-01-01

Nothing changes on the site. The codebook of the download, `DATA.md`, now calls the values of ten more columns codes, such as the kind of a printed paper or the state of a proceeding. The change file of a later data release can then name a value that is new there. The checks before a release are stricter, so that this file says nothing false and leaves less out. No figure moves, and the format of the download stays the same.

### Added

- **A release that holds fewer sittings, votes, single votes or rows than the one before must give the reason.** `CHANGES.md` prints it beside the old and the new number. Before, only the two numbers stood there.
- **`CHANGES.md` names a column whose codes cannot be compared.** This happens when only one of the two releases lists them. Before, the column was passed over, as if nothing had changed.
- **Only one build at a time writes into an output folder.** A second one stops before it writes anything.

### Changed

- **Every table and column that is new, gone or of another type needs its own mention in the changes file.** Before, one entry about anything was enough. An entry or a correction that names a table or column neither release has is refused.
- **The release script checks its own texts for paths of the computer it ran on.** It also copies every file, so a later write into the export cannot change a release.
- **The next version number and the trial run of a first release ask GitHub for earlier releases.** Before, they knew only the tags of the local copy.

### Fixed

- **A correction from the text "1" to the number 1 shows what changed.** Before, both values read the same.
- **A release export names the commit whose code made it,** also when the checkout changes branch while the program loads. It is refused when git was told not to look for edits in a file.
- **The daily update runs the store check again the next day when a script was written during the check.** Before, it waited for a decision that nobody could take.

## [0.50.26.0] - 2027-01-01

For a reader of the data nothing changes. Whoever builds the site waits less, because a build writes the download anew only when something its files are made from has changed. And a download that could not be written no longer stops the whole site. No figure moves, and the format of the download stays the same.

### Changed

- **An edit that does not concern the download no longer writes it anew.** Before, any edit did, even one to the wording of a page. On the full data that takes five to seven minutes and 331 MB. Now a new code revision alone rewrites only the texts that print it: `DATA.md`, the two start guides and `datenstand.json`. That takes about 5 seconds. The data files stay as they are, after a check of their checksums.
- **When the download cannot be written, the pages still are.** The page "Daten" says that the export failed and offers no older one. The build ends with exit code 1 and names the reason in its last line. The site cannot be deployed until a build succeeds. A damaged or outdated database, a second build in the same folder and a data release that fails still stop the build.

### Fixed

- **An old download is no longer reused after a change it depends on.** Without git, an edit to some of the code behind it went unnoticed. The corrections of persons in `scripts/person_corrections.json`, the list of persons with a page, and the versions of Python, SQLite and zlib now count too.
- **A gap in the descriptions of the columns is found before the database is copied,** not minutes later.
- **Two mistakes in the sources of the download are caught.** A query that gives two columns the same name is refused by name. And a heading written with an underline moves down a level in `DATA.md` like any other.
- **A damaged `datenstand.json` leads to a new download,** whatever the damage. Some kinds stopped the build before.

## [0.50.25.0] - 2026-12-31

For a reader of the site or the data nothing changes. The checks before a data release now all ask for the same thing. The folder of the download must hold exactly the files its list names. No figure moves, and the format of the download stays the same.

### Changed

- **The long check before a release also refuses a file that does not belong to the download.** Before, `scripts/validate_store_gate.py` passed a folder with an extra file, and `scripts/publish_release.py` refused it afterwards. Both now use one reader, in `scripts/data_manifest.py`, and name each file that is missing, extra or changed.
- **A build that finds such a file writes the download anew,** which removes the file. The hidden `.DS_Store` that the Finder leaves on a Mac is one. Before, the build kept the folder as it was.

## [0.50.24.0] - 2027-01-01

The download now answers in one table what became of a motion or bill. Until now this took six tables. `proceeding_overview` has one row for each of 9,435 motions and bills: its state, its own printed papers, the last decisions and the roll-call votes on it. A rebuild of the database also keeps what it knew from DIP, the Bundestag's documentation system, where today's files say nothing or something older. No figure moves.

### Added

- **One row per motion or bill.** In `proceeding_overview` the decisions of the last day stand in the order of the pages DIP names. In 35 rows the state is ahead of the last decision, because DIP adds some decisions after a sitting was fetched. The download format is 57.
- **The start guides answer "What became of a motion or bill?"** with this table, in German and English.

### Changed

- **A rebuild with a lost or older file of DIP answers goes on and warns.** It keeps the state, title, type, subject area and abstract the previous database held, and prints how many proceedings that concerns. Before, a rebuild without network stopped, and one with network could turn a law from "Verkündet" (promulgated) into "unknown".

### Fixed

- **Links between proceedings and their papers no longer vanish in silence.** Without the stored lists of papers from DIP, about 11,000 links would have gone without a word. They now stay, with a warning. No such loss had happened.

## [0.50.23.0] - 2026-12-31

The data now names the author and the link of many papers that lacked them. A paper of the Bundestag (Drucksache) that only the printed minutes or a roll call names had no author and often no link, although the parliament's documentation system DIP lists both. Papers without an author fall from 11,178 to 5,629, and papers without a link from 4,372 to 18. The query on which committees stand behind roll-call votes therefore counts 608 votes instead of 603. In the part of it the site prints, one figure moves. The Ausschuss für Gesundheit in the 21st Wahlperiode has 8 votes instead of 7. No vote result, speech or count of deviating votes moves.

### Added

- **The quarter of the page where an item of business begins and ends.** The minutes cite a debate as "S. 27594A–27602D". The table `proceeding_positions` now keeps these letters in `page_start_quadrant` and `page_end_quadrant`. The pages of the Gesetze still read them from the cached reports. The download format is 54.

### Changed

- **Empty authors and links are filled from DIP's lists.** This happens only where the entries of the list agree on one value, and a filled cell stays as it is. Most papers still without an author are papers of the Bundesrat for which DIP names none.
- **The five votes the query now counts** rest on the papers 18/397, 21/2602, 21/2668, 21/6124 and 21/8445.
- **An older build store has to be rebuilt once** with `--offline --repersist`, because the two new columns come from the cached reports.

### Fixed

- **The methods and the codebook in `DATA.md` say where author and link come from,** and when the cell stays empty or keeps an older value.

## [0.50.22.0] - 2026-12-31

For a reader of the site or the data nothing changes. The code behind the pages on bills (Gesetzesvorhaben) now stands in files of its own, apart from the code that builds the site. All 2,420 pages of bills, their list and `data/bills.json` are the same as before, byte for byte. No figure moves.

### Changed

- **The pages on bills have their own files.** About 1,300 lines moved out of `scripts/build_site.py`, which most changes to the project edit. `scripts/bill_rows.py` collects one record per bill, and `scripts/render/pages/bills.py` writes the pages. No function does anything different.

## [0.50.21.0] - 2026-12-30

For a reader of the site or the data almost nothing changes. The code that writes the download now stands in files of its own, apart from the code that builds the site. Six descriptions of columns and one sentence of the methods in `DATA.md` name the new files. No figure moves, and the format of the download stays the same.

### Changed

- **The download, its queries and two pages have their own files.** `scripts/build_site.py` held them all, so two changes made at the same time often met in that one file. About 5,300 lines moved into `data_export.py`, `data_recipes.py`, `data_manifest.py`, `member_rows.py`, `render/pages/daten.py` and `render/pages/quellen.py`. No function does anything different.
- **An old download is reused by a narrower rule when the code is not under git.** Then only an edit to the five files that write the download forces a new one, no longer any edit to `build_site.py`. Under git any edit still does.

The two licence files still name `scripts/build_site.py` as the script that makes six of the tables. That sentence waits for a decision on the licence wording.

## [0.50.20.0] - 2027-01-01

The dataset now reaches the sitting of 18 December 2026 (21/119): the last three sittings of the year, 21/117 to 21/119, are in. Sittings go from 813 to 816, Reden from 61,787 to 62,053, other contributions (Beiträge) from 46,743 to 46,972 and roll-call votes from 742 to 750. All eight new votes are linked to their agenda item, which takes the linked votes from 713 to 721. All of it comes from the three new sittings, and no figure of an older one moves.

### Added

- **The three sittings from 21/117 to 21/119.** They bring 266 Reden, 229 other contributions and eight roll-call votes. The methods text, the README and the list of errors in the official files describe the dataset with them.

### Fixed

- **Katalin Gennburg's answer to Konrad Körner in 21/118 counts as a reply, not as a speech.** Gennburg (Die Linke) answers Körner's short intervention, but first exchanges a few words with the chair, so the rules took the answer for a new speech. DIP, the Bundestag's documentation system, lists it as a reply (Erwiderung), and a reviewed entry now says so. Without the entry, the dataset would count 62,054 Reden instead of 62,053, 6,590 instead of 6,589 of them for Die Linke, and 1,441 Erwiderungen instead of 1,442.
- **21/118 is listed as a protocol file that stops early.** 45 Reden and 17 Reden zu Protokoll that DIP names after that point are missing from the Bundestag's file, and so from the dataset. There are now 35 such sittings (34 before). The table `unprinted_contributions` lists what they lack: 1,710 entries, up from 1,648.

## [0.50.19.1] - 2026-12-30

One sentence of the methods text was wrong. It said that the download lacks the decisions behind the share of roll-call votes. The download has had them since 0.50.2.0. No figure moves.

### Fixed

- **The methods text now says where the counted decisions stand:** in the table `position_decisions`, also those taken without a roll call. For these, the download does not say how each parliamentary group voted. DIP, the Bundestag's documentation system, only notes for some that the decision was unanimous.

## [0.50.19.0] - 2026-12-30

397 speeches and other contributions in 16 sittings now carry the page the printed Protokoll gives. The official XML file lists wrong page numbers for them, and the dataset had copied those. In sitting 21/109 every speech stood 12 pages too early: the first is printed on page 13813, not 13801. Agenda items that stood on wrong pages also get more of their links to proceedings and documents in DIP, the Bundestag's documentation system. No speech, contribution or vote is added or lost.

### Fixed

- **377 speeches have the right page,** and 96 of them also the right quarter of the page. 369 are in five sittings whose official table of contents is wrong for long runs of speeches: 19/26, 19/118, 19/125, 20/80 and 21/109. The other eight are single places. The pages come from the official PDF, read by a program and an AI agent. 859 speeches have their page from the PDF now (482 before).
- **34 other contributions have the right page.** For 20 of them the page was read in the PDF: 17 in the sittings 19/26, 20/80 and 21/109, and one each in 18/173, 19/72 and 21/108. The other 14 are interposed questions, which take the page of the speech they stand in.
- **48 agenda items have the right range of pages:** 13 in 19/118, 10 in 19/125, 8 in 19/26, 7 each in 20/80 and 21/109, and one each in 18/61, 18/173 and 19/115.
- **38 links from agenda items to the proceedings in DIP are new, and none is lost:** 18,836 links (18,798 before). 25 of them are in 19/118, 8 in 20/80 and 5 in 21/109. 15 are readings of bills, so 1,145 stages of bills are left without an agenda item (1,160 before). The data holds 23,942 stages of proceedings (23,941) and 15,058 proceedings (15,057).
- **Agenda items have 77,058 links to documents (76,946 before).** Eight more documents have a web address.
- **One agenda item of 20/80, Zusatzpunkt 15, now has policy fields.** It gets three, so there are 14,516 rows of policy fields (14,514 before). For 41 rows of other items only the stated source changes, for five of these also the rank among the fields.
- **The ranking of the bills discussed most counts more bills in October 2019 and January 2023.** No value and no place in the ranking changes.

### Changed

- **Rebuilding the data offline looks up the DIP records of an agenda item again when its pages change.** Before, the item kept the records that fitted its old pages. The documents a sitting already holds for a proceeding stay: the stored DIP lists, which can be older, only fill in a proceeding without any. The rebuild needs proceeding 295629 (sitting 20/80) in `data/dip-vorgang-cache.json`. Without it, `--offline --repersist` refuses that sitting, and an online update fetches the proceeding.
- **The list of errors in the official sources has three new entries:** the wrong pages (E27), four speeches listed under the item before their own (E28), and places where DIP names another page than the Protokoll prints (C12).

Three agenda items of 21/109 still lack documents from DIP. For 1,150 speeches DIP names the same page as the dataset but another quarter of it. Which one is right has not been checked.

## [0.50.18.0] - 2026-12-30

The texts of the 18th and 19th Wahlperiode lose two typesetting errors of the Bundestag's files. Invisible marks for a possible line break stood inside words, so a search for "Generalinspekteur" missed places that look the same on screen. And 1,070 times the space after a punctuation mark was missing ("ist.Dort"). One speech that such a mark had kept out is in the data now: Jürgen Braun (AfD) in sitting 19/61, with the question Frank Müller-Rosentritt (FDP) put to him. So there are 61,787 speeches (61,786 before), 46,743 contributions that are no speeches (46,742), and 98 withheld units in 70 sittings (99 in 71). All speeches together have 292,113,751 characters (292,111,768). No vote moves.

### Fixed

- **Words are whole again.** 2,867 speeches and 951 contributions held an invisible mark. It is gone, and so is the space the file sometimes set beside it: "Be schäftigte" is "Beschäftigte", "Strack- Zimmermann" is "Strack-Zimmermann". In 21 places the mark stood for a hyphen and is written as one, as in "DB-Konzern".
- **The space after a punctuation mark is back** in 1,070 places, 983 of them in the 18th Wahlperiode. Names like "Frei.Wild" and web addresses stay as they are. The files of the 20th and 21st Wahlperiode are not corrected yet: many such places there are names.
- **Jürgen Braun's speech in sitting 19/61 is no longer withheld.** The AfD has 7,377 speeches (7,376 before), and there are 3,669 Zwischenfragen (3,668). Of the withheld units, 67 would be a speech (68), and they hold 165 turns of other speakers (166).
- **Two contributions now name their speaker:** Beate Müller-Gemmeke in 19/88 and Frank Müller-Rosentritt in 19/67. 99 contributions are left without a person (101).
- **Peter Altmaier's speech in 19/2, which the file gives no speaker id, counts 6,179 characters** (6,180 before). They are the only characters without a speaker.

### Changed

- **286 of the 1,964 rows of weekly facts move,** 100 of them in their value, by at most 15 characters. The others move in their rank or in the number of weeks compared. The week of 5 November 2018 now shows its longest debate and its first speeches, because its missing speech is back. Five facts are no longer shown, because their rank falls below the floor of 0.50: the longest debate and the longest speech of the week of 10 December 2018 (0.44 each), the longest speech of the week of 28 January 2019 (0.45), the longest debate of the week of 18 February 2019 (0.46) and the longest speech of the week of 24 June 2019 (0.47). Each stood at 0.50 before.
- **The licence files, `DATA.md` and the codebook name the two corrections.** They said before that the wording is not edited at all. No licence term changes.

An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.50.17.0] - 2026-12-30

Some agenda items carried papers and topics of the debate next to them. In sitting 20/42, the second reading of the 2022 budget stood under the third. The pages of the sittings and the bills, and the download, now give each item only the DIP records of its own debate. 44 wrong links between an agenda item and a Drucksache are gone, at 15 items. 469 new ones came with the records that moved, so there are 76,946 (76,521 before). The links between items and DIP records number 18,798 (18,799), and the policy fields of all items fill 14,514 rows (14,516). No speech, contribution or vote moves. These figures count a store in which ten sittings were fetched again on 28 December 2026, so the figures before differ from those under 0.50.3.0.

### Fixed

- **Nine DIP records no longer stand under the wrong agenda item.** The second readings of the 2022 and 2024 budgets (20/42 and 20/152) stand under their own item, and so do two lists of petitions in 18/94 and three in 18/115. The questioning of the government in 18/142 has its record back, which stood under the debate after it. A remark of the chair in 19/5 belongs to no item. It and its Vorgang left the download, which has 23,941 DIP records (23,942) and 15,057 Vorgänge (15,058).
- **The third readings of eight budgets no longer list the papers of the financial plan.** DIP's record of that plan only touches their first page, or moved to another item.
- **Item 32 of sitting 19/121 has no policy field any more.** It had foreign policy, justice and education, read from papers it only prints. The one record DIP has for it names no subject area.
- **The page of the 2022 budget act names 36 places in the plenary** (35 before). The page of the 2024 budget act names the Bundesrat paper 320/23 as its first document, where the number of a Protokoll stood.
- **One monthly figure rests on 15 Vorgänge instead of 16:** the most discussed bill of December 2017. Its value stays the same, and no page shows it.

### Changed

- **The data dictionary says which links are our own work.** DIP does not say to which agenda item a record belongs, and the Bundestag's vote pages do not say it of a vote. The columns `agenda_item_positions.agenda_item_id`, `agenda_item_positions.rank` and `agenda_item_votes.agenda_item_id` are now marked `derived`. Before, they named DIP and bundestag.de as their source.

An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.50.16.0] - 2026-12-28

The site has its first pages about longer periods. A new entry in the navigation, "Analysen", leads to an overview of how much of the speeches in the Bundestag went to each policy field, year by year since 2013. A page for each field shows every parliamentary group beside the others. No figure moves: the shares and the speech counts were already in the download, as the result of the query `r7-politikfelder-jahre`.

### Added

- **An overview of 13 policy fields over the years,** such as health, migration or transport, with one small chart per field and a table of all values. Speeches without a policy field have a chart of their own. The share counts the length of the speeches, not the speaking time. If a debate belongs to several fields, its length is split evenly between them.
- **A page for each policy field with the parliamentary groups side by side.** The federal government and the whole plenary have a chart there too. Two tables follow: the shares, and the number of speeches behind them.
- **The overview says how little the groups differ.** They all speak on the same agenda, so the median distance between a group's share and the share of the whole plenary is 0.2 percentage points. The pages say that these shares do not show who put a topic on the agenda.
- **Years with gaps look different from complete ones.** A year with something missing has a hollow dot and a dashed line. A period of under 20 sittings, as around an election, stands alone and is not joined to a line; if something is missing there as well, it has both marks. The overview lists what each year lacks.
- **The charts work without JavaScript.** With it, pointing at one chart shows the value of the same year in every chart on the page.

### Changed

- **The navigation has one more entry on every page,** "Analysen".

## [0.50.15.0] - 2026-12-30

Three old addresses of people's pages lead to the right page again. The Bundestag gives some speaker ids (Redner-IDs) to several people. When such an id was sorted out by hand, the page address that belonged to the mixed-up entry disappeared. The addresses once held by Dirk-Ulrich Mende, Thomas Heilmann and Gabriele Lösekrug-Möller now redirect to their pages. Three rules that could show two people as one on future data now keep them apart or stop the build. No figure moves.

### Fixed

- **An old address of a person's page redirects when a corrected speaker id has emptied its entry.** `p-005036` leads to Dirk-Ulrich Mende (`p-003529`). It does so only where the entry held one person; an address that stood for two people leads nowhere. If a correction turns out to be wrong and is changed, the redirect follows it. The download does not list these three addresses yet.
- **Two voters whose names carry different constituencies stay two people,** such as "Schmidt (Köln), Ada" and "Schmidt (Bonn), Ada". Before, both could join one speaker called "Ada Schmidt". No roll-call list so far prints a constituency.
- **The build stops when a reviewed list joins two ids that the Protokolle print for different people.** It compared the names under each id alone before, so a wrong entry could join two people for good.
- **An online build stops when DIP no longer lists the newer of a person's two records.** It only warned before, and the person's page would have lost its Mandat and biography. A person who moved into a government office does not stop it.
- **Taking back a reviewed pair of DIP records no longer drops the older one** from every rebuild until the list of members is fetched again.

### Changed

- **The build log names ids in the reviewed list that no entry in the data has,** so a typing error shows. An id written with leading zeros is refused.
- **The comparison of two builds no longer counts these redirects as pages of people.**

## [0.50.14.0] - 2026-12-28

A data release can no longer go out with Drucksachen that lack their type and date because a preparation step was left out. A Drucksache that only a Protokoll names gets both from lists of the Bundestag's documentation system DIP, which are fetched beforehand. A new database built without these lists leaves about 6,200 Drucksachen without a type and a date, and until now the build only warned. No figure moves.

### Added

- **Every rebuild says how many Drucksachen still have no type,** per Wahlperiode, and for which of these Wahlperioden no DIP list is on disk. In the current database these are 46 of WP 21, 16 of WP 17 and two misread numbers of EU papers.

### Changed

- **The export of a release stops when DIP's lists are missing or incomplete** for a Wahlperiode whose sittings the database holds and whose Drucksachen lack a type. The message names the Wahlperiode and the commands that fix it. A local export still goes through.
- **An online build judges the outcome of a vote again when the rule for it has changed.** Before, it did so only for the sittings it fetched or had to read again for another reason, and the others kept the result of the older rule until an offline rebuild. The next online build judges the votes of 314 sittings again, once.

### Fixed

- **A malformed answer from DIP about a Drucksache number no longer stops an update.** The number stays open, and the next update asks for it again.
- **A type, date or title that DIP corrected at the turn of a month is no longer left empty.** While the unfinished lists of two months lie side by side, the older one now counts only up to the first day of the newer one.

## [0.50.13.0] - 2026-12-30

An update of the data asks the Bundestag's DIP service for the new sittings almost at once. DIP often stops answering after about a hundred requests. The update sent 89 before it asked for the first new sitting, and twice on 30 December it got no further. Now it usually sends 6. On the one day a week when the whole list of sittings is fetched again, it sends about 50. No figure moves.

### Changed

- **The update fetches the new sittings before the lists of persons,** as long as the stored person records are not older than 30 days.
- **The list of all sittings is no longer fetched twice in one update.** The build takes it from the check that runs before it and asks only for the current Wahlperiode again.
- **An update that DIP cut off continues where it stopped.** Finished sittings were kept before; now the lists of persons are too, for the rest of the day. If DIP is silent when the lists are due, the build still stops.
- **An update stops when DIP does not give the proceedings of its sittings,** and the database stays as it was. Before, it stopped only if DIP was still silent afterwards; if DIP answered again, the sittings went in with topics missing. When only the state of proceedings is missing, the update goes on.
- **A build with `--enrich mp-roster` keeps the person records it fetches,** so the check of the store finds everyone the list of members names.

## [0.50.12.0] - 2026-12-30

The votes on a sitting's page and on the week page now come from the same database as the votes archive and the download. Until now they were worked out from saved files, so a page and the download could have disagreed. The download gains six columns that hold what only those files knew, such as the heading the Bundestag prints over a vote. No figure moves, and the pages of all 813 sittings are the same as before. One row is completed: Drucksache 19/16151 now names its author, the Fraktion DIE LINKE, and links to its PDF. Both were empty before.

### Added

- **The download holds the printed heading and the order of the votes.** `votes.vote_heading` is the heading on the Bundestag's page of a vote. It often says more exactly than the title what was voted on, for example one article of a bill. `votes.rank` is the place of the vote in the Bundestag's list for that sitting. The law pages' data file `data/bills.json` has the heading too.
- **The download holds the name a vote's page prints for a member.** `vote_members.listed_name` is filled only where the person's own record shows another name, for example a title earned later: 1,646 of 506,477 rows.
- **The download holds the title an Antrag carries itself.** `documents.own_title` is filled only for an Antrag quoted under a vote, and only where DIP words the title differently elsewhere: 25 of 105.
- **The download says what was not fetched for a vote.** `vote_proceedings.fetched` tells an item DIP has no summary for from one whose record is missing. `votes.passage_metadata_missing` marks a vote with a Drucksache whose DIP record is missing. The download format goes from 51 to 52.

### Changed

- **A database from before this version has to be rebuilt once.** Building the site offline stops and names the command, `--offline --repersist`.
- **`render_dossier.py` stores its one report in a temporary database first.** A sitting rendered on its own thus shows its votes by the same rules as the site, also when the report was cut short with `--limit-tops`.

### Fixed

- **The message about a changed MdB-Stammdaten file no longer blames the vote panels.** It now says that the votes in the saved reports would no longer match the database.

## [0.50.11.0] - 2026-12-30

The download now says for each sitting how completely it was fetched. Until now nobody could tell from the files whether a sitting had no roll-call vote or whether its votes were never fetched. A new table answers that, and the pages of the sittings and the Daten page read it. No figure moves. Two labels on the Daten page change. The votes go from "teilweise erfasst" to "erfasst", and the profiles of abgeordnetenwatch go from "teilweise erfasst" to "nicht erfasst".

### Added

- **The table `protocol_acquisition` says how each sitting was fetched.** It has one row per sitting for the votes, the speeches, the start and end times, and the links to profiles: 3,252 rows for 813 sittings. `state` says how the fetch ended, `gap` names what is still missing. The download has 49 CSV tables (48 before), and its format goes from 50 to 51.

### Changed

- **The label of the votes on the Daten page goes by how the search for them ended.** It ran to its end for all 813 sittings, hence "erfasst". The old label compared the 742 votes with the number of agenda items, most of which never had a roll-call vote.
- **The label of the profiles counts only links to abgeordnetenwatch.** The data has none, hence "nicht erfasst". The 2,149 links counted before lead to bundestag.de.
- **A sitting's page no longer takes an unknown fetch for a complete one.** If nothing records that the votes were fetched, the page says "nicht abgerufen". Before, it said that there was no roll-call vote. No sitting in today's data is affected.
- **An online update writes the page of a sitting once, after the database is rebuilt.** If the rebuild fails, newly fetched sittings that had no page yet stay without one until a later run succeeds. Their reports are kept, so they need not be fetched again. Before, such a sitting got a page without a database behind it.
- **Building the site offline stops when a saved report is newer than the database.** The message names the sittings and the command that fixes it, `--offline --repersist`. A database from before this version needs the same command once.

### Fixed

- **A newly fetched report that the rebuild would refuse no longer replaces the saved one.** Before, every later rebuild stopped at that file.

## [0.50.10.0] - 2026-12-28

Whether a sitting is downloaded again no longer hangs on the wording of a log line. When something is missing from a sitting, the build names the reason, for example that the search for its votes stopped too early. Until now `--backfill-incomplete` read that sentence back to decide which sittings to fetch, so better wording could have changed the choice. For the 813 saved reports the choice is the same as before. No figure moves.

### Changed

- **Each reason has a fixed code, and the backfill decides by the code.** The sentence in the build log is only for people.
- **The build log words some reasons in a new way.** A search for votes that ran out of pages reads "partial (scan_budget_exhausted after 30 pages)", without "votes" in front, which the line already says. A sitting with withheld speeches or contributions reads `withheld_units` (`withheld_reden` before), because a withheld unit need not be a speech. If a search for votes failed in more than one way, the log names only the reason that decides.
- **The default number of list pages searched for the votes of a sitting is set in one place.** It stays at 30.

### Fixed

- **The README lists every reason the build log prints for an incomplete sitting,** and says which of them a new download cannot remove. Five were missing, among them a protocol file that stops before the end of the sitting.

## [0.50.9.0] - 2026-12-28

The first data release now has a written guide, and the script that publishes it refuses more mistakes, because a published release cannot be taken back. A website build that stopped halfway can no longer go online with old and new pages mixed. No figure in the data moves. Two of the project's data-protection papers now give the current figures: 813 sittings (806 before), 61,786 speeches (61,103), 46,742 contributions (46,510), 742 roll-call votes (736) with 506,477 single votes (502,697), and 1,596 persons (1,876) in 6,434 entries (6,429). There are fewer persons because records of the same person were joined since.

### Added

- **`docs/release-day.md` lists every step of the first release,** with what a good result looks like and what to do when a step fails. It includes the comparison with CPP-BT, another project's collection of the same speeches.

### Changed

- **The list of changes of the first release calls nothing new.** It would have said "neu zurückgehalten" of all 99 withheld speeches, although no version came before it. It now says "zurückgehalten".
- **The list of changes of a later release claims no more than is known.** Without a named correction it says "Für diese Version sind keine Korrekturen veröffentlichter Werte angegeben." Before, it said that there were none.

### Fixed

- **The upload refuses a website whose last build did not finish.** A finished build writes the file `data/build-finished` last, and no page may be newer than that file. Until now such a site could go online as long as no link was dead. A site built before this version has to be built once more.
- **Publishing needs the result of every check of the database.** The script accepted a result file that had been cut down to "all passed". It now asks for all 24 checks by name.
- **A release is not built when the code changed during the build.** Its files would have named a version of the code that did not make them.
- **Publishing works on a Mac.** The script could not reach the parliament's database DIP there, because Python did not know the certificate of the server. It now uses the certificates of the system.
- **An extra folder in the release directory stops the publishing.** An empty one went unnoticed and was handed to GitHub as a file.
- **Broken input ends in one line that says what is wrong.** This holds for an unexpected answer from DIP, a file of changes that is empty (`null`) or holds invalid characters, and a previous release whose counts are no whole numbers.

## [0.50.8.0] - 2026-12-28

From the second data release on, the list of changes names each code that is new in a column or no longer occurs in it. Until now a column could gain a value and the list would have said "Keine Schemaänderungen". That is what the code `dip` in `votes.result_source` would have met, had a release stood before it. The first release records the codes, so the second can be compared with it. No figure moves, and no table, column or id changes.

### Added

- **`datenstand.json` lists the codes that occur in each of the 39 columns with codes,** under `tables[].columns[].codes`. The download's format goes from 49 to 50.
- **`CHANGES.md` and `changes.json` name new and dropped codes,** for example "`votes.result_source`: `dip` kommt neu vor". Where the earlier release lists no codes, they say that the changes are not known.

### Changed

- **Three columns with codes now name them in the codebook.** The quarter of the printed page, in `unprinted_contributions` and `withheld_units`, reads "Textcode A, B, C, D oder NULL". The second entry said only "Buchstabe oder NULL" before. In `coverage_exclusions`, the reason a sitting is left out names its four codes, where it said "Kürzel als Text".

## [0.50.7.0] - 2026-12-28

The README's paragraph on what the dataset covers is now written by a script from the exported data. Until now its figures were typed by hand and nothing checked them. No figure moves: it still says 813 of 814 sittings, 99 withheld units and 34 sittings whose file stops early. It no longer gives a date for the store, but the dates of the last sitting and of DIP's list are still there.

### Added

- **A script measures the covered range and writes it into the README.** `scripts/readme_coverage.py --write` replaces the paragraph with one measured on an export. `--check` says whether the paragraph still fits an export and names each figure that differs. Both refuse an export that lacks a sitting DIP lists with XML, and name the sitting.
- **A test fails when someone edits the paragraph by hand.** It cannot notice that the data has moved on. Only `--check` can, and the release day's list in `TODOS.md` now names both commands.

## [0.50.6.0] - 2026-12-28

Older versions of the Bundestag's member file (MdB-Stammdaten) are now kept. The file says who sat in the Bundestag when, and in which committees, but it gives the committee seats for the current Wahlperiode only. The Bundestag offers only the newest version for download. Until now a refresh that found a newer version wrote it over the one before, which nobody could download again. No figure moves, and no page or download uses the older versions yet.

### Added

- **Every version of the member file that a refresh downloads or finds on disk is kept.** The copies lie in `stammdaten-versions/` in the private directory beside the site and are never published. Each is named by the date of the file and a hash of its content. A version that the build's checks refuse is kept too.

### Changed

- **A refresh of the member file stops before the download when it cannot keep a copy of the version on disk.** It prints a warning and leaves that version in place, because it may be the only copy.

A version that appears and is replaced between two refreshes is still lost.

## [0.50.5.0] - 2026-12-28

Several descriptions in the download and on the site did not match what the build does, and they do now. The Quellen page said that the numbers of Drucksachen come only from links in the Protokoll. Most come from its printed heading lines. The codebook in `DATA.md` no longer gives "Bremen" as an example of a wrong group name, because the table `parties` holds only real names. No figure moves.

### Changed

- **The codebook describes seven columns more exactly.** It says when a contribution has no parliamentary group because its speaker has no ID. It says when type, date and title of a Drucksache come from the previous build. For roll-call votes it says that no vote is `unknown` in the data of 28 December 2026. For merged person records it says how to find today's person.
- **The query for committee recommendations (recipe r6) matches the document type by exact case,** as the site does. Its description says that authors stand as DIP, the Bundestag's documentation system, writes them. The result is the same.
- **The README explains three warnings about missing Drucksache data** and gives the command that fetches the data. The backup list names two more sets of files to keep.

### Fixed

- **A codebook source file with broken JSON or missing parts, or a licence file without its text, stops an export at once.** Until now the export copied the whole database first. A column of the database that the codebook does not describe is still found only after the copy. A recipe that describes a column its query does not return is now refused.
- **A line in a code example can no longer turn into a heading in `DATA.md`** when the example holds a second code marker or is indented. No current text was affected.
- **A Protokoll number with digits from another script is no longer read as a Wahlperiode.** No current number has such digits.

## [0.50.4.0] - 2026-12-28

Someone who downloads the data now meets a short guide first, in German and in English. `DATA.md` was in German only and opened with checksums. The guides and `DATA.md` also say how large two known gaps are. The official files of some sittings stop early, so 7.3 % of the speeches of the 21st Wahlperiode are missing. Only 7.9 % of the decisions counted were taken by roll-call vote, and only for these does the dataset say who voted how. Which groups governed on a day is now a table. No figure moves.

### Added

- **Every download holds a start guide,** `README.de.md` and `README.en.md`. It says how to open the files, which table answers which question and what the data does not show. Three example queries stand there with their results, which each export computes anew.
- **`DATA.md` says how many speeches are missing for each parliamentary group.** In the 21st Wahlperiode it is between 5.0 % (SPD) and 9.0 % (Die Linke) of a Fraktion's speeches. Counts there are too low, but no group's share of all speeches moves by more than 0.4 points. The recipes that count speeches (r1, r2 and r5) state the gap too. Where DIP, the Bundestag's documentation system, has no exact count yet, the text says so and gives no share.
- **The recipes on voting patterns (r8 to r10) say how small their selection is.** For the sittings in the dataset, DIP lists 9,315 decisions on motions, laws and motions for a resolution, and 733 of them were roll-call votes. This was measured on 28 December 2026 and does not change with the data.
- **The table `regierungsfraktionen` lists the governing groups by period,** with a page of the Bundestag as the source of each. Until now the periods stood only inside the query of recipe r10, which reads the table now. The download has 48 CSV tables (47 before).

### Changed

- **`DATA.md` opens with the German guide and a list of its sections.** The file list, the checksums and the build data stand at its end.
- **The text share in recipe r2 is called `textanteil_prozent`** (`anteil_prozent` before), because recipe r10 uses the old name for something else.
- **The export format goes from 46 to 49.**

## [0.50.3.0] - 2026-12-30

Nearly every bill and motion now names the agenda item it was dealt with under. 73 of the 2,420 bills name none (666 before), and 154 of the 5,864 motions (1,352). Most of the new links lead to items that were called without a debate, so few pages gain speeches: 78 motions have speeches for the first time, and 95 more have additional ones. The motion to have the Federal Constitutional Court rule on the AfD, debated in sitting 20/210, is one of the 78, with 22 speeches. No speech, contribution or vote result changes.

### Added

- **5,265 readings and referrals are linked to an agenda item by the paper they are about.** The Bundestag's documentation system DIP does not say which agenda item a reading belongs to. Where the pages and the speakers do not settle it, the reading now goes to the only item of the sitting that prints the bill or motion. The download has 18,770 links between an agenda item and an entry of DIP (13,505 before).

### Changed

- **1,160 of the 7,366 steps of a bill are left without an agenda item (3,846 before).** Most are later referrals, corrections and motions on procedure. A reading also stays without one when no item or several items print its paper, or when DIP shows that the speeches there were about something else.
- **383 agenda items with speeches have no entry of DIP (413 before).** 59,896 of the 61,786 speeches stand under an item with one (59,640), and 26,061 under an item with a bill (26,050).
- **Five bills list more speeches.** The bill on the introductory act to the code of civil procedure, debated in sittings 19/26 and 19/36, has 14 (7 before).
- **Three votes name the matter they were on first:** votes 299 and 300 the motion for a resolution, and vote 767 the merged bill on vaccination against Covid-19. Before, another matter of the same debate came first.

### Fixed

- **The page of a bill without a debate no longer explains how to read a list that is empty.**

An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.50.2.0] - 2026-12-30

The download now says what became of a motion or bill. Until now only motions with a roll-call vote had an outcome; motion 21/2716 (AfD), which the Bundestag rejected in sitting 21/90, had none. Each motion and bill now has the state that the Bundestag's documentation system DIP gives it, in DIP's words, with the day DIP was asked. An unknown state stays empty and never means "rejected". The tables also hold more rows, because motions that were referred or decided without a debate now count: 15,054 procedures (10,068 before) with 23,938 steps (16,547) and 31,142 papers (27,323). No speech, contribution or vote changes.

### Added

- **Where each motion or bill stands, and who brought it in.** `proceedings` gains the state, the day it was asked for, the Wahlperiode, the initiators, and the date of the last document. In the check with all states loaded, none of the 5,864 motions, 1,151 motions for a resolution and 2,420 bills lacked one.
- **Every decision of the plenary that DIP records,** 23,292 in `position_decisions`, with the wording, the papers and the page. DIP names the kind of vote for only 939 of them, and it does not say who voted how without a roll call.
- **Every referral to a committee,** 32,072 in `position_referrals`, with the lead committee marked.
- **When a law was promulgated and takes effect:** 2,063 rows in `proceeding_promulgations` and 2,327 in `proceeding_effective_dates`.
- **The way from a paper's number to its motion or bill,** 33,190 links in `proceeding_documents`. For recent sittings a paper can still be missing.
- **A query on the Daten page counts what became of motions and bills,** by Wahlperiode, initiator and state. Its CSV holds every row.

### Changed

- **The download has 47 CSV tables (42 before), and its format goes from 45 to 46.** Each step of a procedure now names its sitting, DIP's note on it, and whether it adds to or continues another step. A database built before this version needs a rebuild with `--offline --repersist`.
- **An online build also asks DIP for the states.** The first time it needs about 300 requests for about 15,000 procedures, which takes several builds, because DIP stops answering for a while in between. Until then the missing states are empty. Later builds ask again only where a state may have changed.
- **A rebuild from saved files stops when it would lose states the database already has.** The message names the fix.
- **An online build that refreshes the list of members asks for it before the procedures.** If DIP does not answer, the build stops and the database stays as it was.
- **Seven agenda items of the 21st Wahlperiode have other policy fields,** because DIP changed the subjects of 13 procedures since they were last fetched. The table of policy fields per agenda item has 14,510 rows (14,507 before). Item 31 of sitting 21/106, for example, now also counts under Energie & Klima.

## [0.50.1.0] - 2026-12-28

The pages of 352 bills list speeches that were missing from them: 231 had none before, and 121 have more. 448 debates on a bill were linked to no agenda item, although the data held their speeches. The first debate on the Heizungsgesetz, in sitting 20/109, was one of them. No speech, contribution or vote is added or lost.

### Added

- **An assessment says what the data is good for in research and journalism,** where a user gets a wrong or empty answer today, and what to do about it first. It is in `docs/research/research-data-assessment-2026-12.md`.

### Changed

- **A debate that was interrupted counts once on the page of a bill,** with the speeches of all its parts, as on the pages of the sittings. The two bills on nursing care debated in sitting 21/21 have 15 speeches from there (6 before).

### Fixed

- **448 debates on a bill stand under the agenda item they were held under:** 139 of the 18th Wahlperiode, 194 of the 19th and 115 of the 20th. The build now also uses which speeches DIP, the Bundestag's documentation system, names for a debate. 26,050 of the 61,786 speeches stand under an agenda item with a bill (23,591 before), and 59,640 under one with any entry of DIP (58,432).
- **The page of the Heizungsgesetz names 26 speakers with 36 speeches** (20 with 20 before). The bill of 2022 on vaccinating all adults against Covid-19 has 52 speeches (23), and the bill of 2019 amending the renewable energy act has 35 (none).
- **666 bills have no agenda item (895 before).** For most of the debates still without one, DIP names no speech, for example for a third reading right after the second.
- **40.0 % of the speeches in the 20th Wahlperiode were held on a bill (35.8 % before),** and 48.3 % in the 21st (48.0 %). The gap hardly reached the 21st, so the rise between the two looked larger than it was.
- **The download has more links.** There are 13,505 between an agenda item and an entry of DIP (13,050 before) and 76,497 between an agenda item and a Drucksache (74,877). It holds 27,806 Drucksachen (27,323), 10,130 procedures (10,068) and 14,511 rows on policy fields (14,507).
- **11 agenda items with 74 speeches have other policy fields,** because the bill debated there counts now. Six of them had none.
- **The later part of an interrupted agenda item is linked in four more cases.** Six items with 112 speeches in their later parts are left (ten with 138 before).
- **25 votes in the list of votes say what kind of paper they were on,** and 24 votes on the pages of the sittings name the committee. Both were missing before.

Twelve debates in five sittings still stand on no agenda item, because the page stored for their speeches differs from the one DIP gives. One interrupted debate, in sitting 20/175, still counts twice on the page of its bill. In the stored weekly facts, which no page shows, 31 comparisons cover more candidates, and no value changes. An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.50.0.0] - 2026-12-27

The pages for members and for sittings have the new design, and a sitting can be found by its number or date. An agenda item that was interrupted and taken up again now counts once. Until now each part the Protokoll prints counted as an item of its own, so the 813 sittings had 8,395 agenda items; they have 8,335. The download says which sittings the Bundestag's documentation system DIP lists, and which one the dataset leaves out. No speech, contribution or vote is added or lost.

### Added

- **The sittings page has a search by number or date.** "21/84", "Sitzung 21/84", "09.07.2026" and "9.7.2026" all work. As before, the list can be narrowed to one Wahlperiode.
- **Three tables say what the dataset covers.** `sittings` has one row for each of the 4,696 Protokolle that DIP lists, with or without a page here. `sitting_catalog_stand` says when that list was fetched. `coverage_exclusions` names the sittings left out as a whole, with the reason: one, sitting 18/20. The download has 42 CSV tables (39 before), and its format goes from 44 to 45.

### Changed

- **The page of a member names the source of each block** and prints dates in the German form. Contributions that are no speeches now stand by Wahlperiode with their date, as speeches and votes did before.
- **The sittings page has one row per sitting** and names the three agenda items with the most speeches. It says how many sittings DIP lists: 4,678. The 4,696 it gave before included 18 special prints that are no sittings.
- **Rows about speeches and agenda items are titled by their subject,** on the pages of members and of sittings. What the item was on for ("Beratung des Antrags der Fraktion der AfD") stands on a line of its own. No title breaks off inside a word any more.
- **A speech on a member's page links to the speech itself,** where the link led to the top of the sitting's page before. Its excerpt starts after the greeting, which opened 60,702 of 61,785 excerpts.
- **The list of members counts its three groups one by one,** and each number leads to its group: 630 members, 870 former members, 82 other speakers. The one number it gave before changed with whether a group was open. The buttons for the Fraktionen say how many members each has.
- **The lists of members and sittings start on the first screen of a desktop.** What the counts rest on now stands below them instead of above the search. The number of Fraktionen is no longer printed.
- **A member's votes stand one per line, with the ballot card beside the date,** so about 17 fit on a desktop screen instead of 9. The Fraktion stands directly under the name.
- **A member's page also counts the contributions that are no speeches,** and no longer gives "0 Stimmen" to a guest who could not vote.
- **Lists on paper say what they were narrowed by.** The filters themselves are not printed. This holds for votes, members and sittings.
- **The tile "Personen" is gone from the sittings page.** It counted everyone DIP names in a sitting, not those who spoke.
- **Building the site offline stops when a stored report and the database disagree on the date of a sitting,** or when the list of excluded sittings changed after the database was built. The message names the command that fixes it.

### Fixed

- **36 sittings have the right number of agenda items.** Sitting 20/11 has 6 (13 before), 19/23 has 9 (14) and 19/22 has 5 (9). The ranking by speeches on the pages of these sittings has one row per item.
- **The weekly page counts and ranks an interrupted debate once,** so the week of 23 November 2026 has 30 agenda items (32 before). The comparison with the week of 7 December 2026 takes Wednesday to Friday of both weeks, as before: 33 agenda items against 22 (24 before), which is 50.0 % more and no longer 37.5 %. The feed `week-radar.json` counts the same way.
- **The longest debate of the week of 12 May 2025 has 555,097 characters** (406,744 before), because all its parts count. In May 2024 the bill discussed most has 18 speeches (16). No page shows that figure. The other 1,962 weekly and monthly figures stay the same.
- **A vote cast on the rejection of a motion says what it meant on a member's page:** "Ja (hier: gegen den Antrag)". This holds for 113 of the 742 roll-call votes, which read as a plain Ja or Nein before.
- **4,439 speeches under an agenda item without a heading have the item's label as their title** ("Tagesordnungspunkt 7"). They were titled only "Tagesordnungspunkt".
- **A link to the former members opens their list.** It ended at a closed line before.
- **A shortened excerpt of a speech ends after a whole word and with "…".** The 61,781 on the pages of members broke off after 240 characters, often inside a word, and nothing showed it.

In ten items in eight sittings, the later parts are still not linked to the bill or policy field of the first part. That concerns 138 speeches. An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.49.54.0] - 2026-12-27

One more kind of changed file no longer holds up the new sittings. For four sittings the official file gives an end time that differs from the printed Protokoll by one or two minutes, and a reviewed list corrects it. If the Bundestag published such a file again with another end time, the update stopped, and it had already written over the saved report of that sitting. No file has changed in this way so far. No figure moves.

### Fixed

- **A changed end time in a corrected file no longer stops the whole update.** The four sittings are 19/55, 20/178, 21/89 and 21/96. If the site already has a report of the sitting, it keeps the report and goes on with the others. It names the sitting as `source_refused` at the end and exits with code 1. A new sitting with such a file still stops the update, with one error line, and nothing of it is saved.
- **The error message says what to do next.** Read the PDF again, correct or delete the entry in the list, and fetch the sitting again. Without a new fetch, the saved report would still hold the old end time.
- **A broken list of end times stops the build at once,** before anything is fetched. An online build used to notice it only when it rebuilt the store.

## [0.49.53.0] - 2026-12-27

43 people's pages now name 88 speeches they left out. The official file of 34 sittings stops before the end, and DIP, the Bundestag's documentation system, lists the speeches that are missing there. It lists many of them under a second record that it keeps for a person in a government office, and the dataset took that record for another person without a page. Most of these second records now belong to the person who holds the office. Peter Altmaier, who had two pages, has one. No speech, contribution or vote is added or lost.

### Fixed

- **88 entries that stood on nobody's page are on the page of the person who spoke,** 77 speeches and 11 written speeches of 43 people. Frank Schwabe's page names 7 of them, Daniela Ludwig's 6 and Christoph de Vries's 5. Florian Hahn's now names his speech in sitting 20/191. As before, these entries have no text and count in no total.
- **Peter Altmaier has one page with 36 speeches** (35 and 1 before). The XML prints his speech in sitting 19/2 without a Redner-ID, but DIP names him as the speaker. There are 1,582 pages of people now (1,583 before), and `person_overview` has as many rows.
- **The data holds 1,596 persons instead of 1,797.** 200 of the 201 that are gone were second records in DIP, the other is Altmaier's. 14 records of DIP stay separate, because no stored speech or contribution fits them.
- **The week of 20 November 2017 has 36 first speeches** (37 before), because Altmaier no longer counts as a new speaker. Its rank among the weeks compared does not change.

### Changed

- **97 people's pages have a new address.** The old addresses lead to the new ones.
- **A record of DIP joins a speaker by a rule that nobody checks case by case.** In one sitting DIP must credit the record with an activity, and exactly one speaker there may have that name. If sittings contradict each other, the rule joins nobody and the build log names the speaker. Six people with two records in DIP have reviewed entries: Carsten Linnemann, Steffen Bilger, Johannes Steiniger, Lars Castellucci, Henning Otte and Alexander Schweitzer. The rule is in `docs/stable-ids.md`.

An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.49.52.0] - 2026-12-26

Three page references, 13 headings and 26 links to the parliament's database DIP were wrong or missing, and are corrected before the first data release. The debate of 2014 on bribery of members of parliament now has its heading, and its nine speeches count for the three bills it was about. No speech, contribution or vote is added or lost.

### Fixed

- **Three speeches of sitting 18/121 have the right page:** Ekin Deligöz is on 11798 C (11800 D before), Marcus Weinberg on 11802 B (11806 B) and Franziska Brantner on 11805 A (11807 B). The table of contents of the official file misprints them. 482 speeches now take their page from the PDF (479 before).
- **Five debates have a heading that had none.** The official XML prints it in the section before. They are the debate on the pay of members and on bribery in sitting 18/15, with 9 speeches, and four budget debates in 18/119, 18/122, 19/34 and 19/50, with 53. 430 of the 8,395 agenda items have no heading now (435 before).
- **Eight more headings begin where the Protokoll begins them.** They lacked their first line, such as "Beratung des Antrags der Abgeordneten …". They are in sittings 18/33 (two), 18/46, 18/76, 18/82, 18/85, 18/89 and 18/104. In 18/82, 18/85 and 18/104, where the motions of two parliamentary groups were called together, the heading names both movers.
- **Three laws list the debate of sitting 18/15:** the one on bribery of members has 19 speeches (10 before), and those on the pay of members and on the UN convention against corruption have 9 each (none before). The debate now counts for the policy fields state and democracy, justice, and economy and finance.
- **23 decisions stand under the agenda item they belong to,** 22 of them from budget debates. They had stood under the debate that came after them. The second reading of a budget law stood under the third, for example, and the vote on the budget of the Bundesrat under the debate on the Ministry of Finance. Three more links were double and are gone. The financial plan for 2023 to 2027 has 687 speeches (708 before), and a report on a case at the Federal Constitutional Court in sitting 19/121 has none (9 before).
- **More papers and laws are linked to an agenda item.** There are 74,877 links to a Drucksache (74,846 before) and 13,050 to entries of DIP (13,049). 895 laws have no agenda item (898 before).

At least four decisions, in sittings 18/94 (two), 20/42 and 20/152, still stand under a later item than their own. An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.49.51.0] - 2026-12-26

Three new tables can be read without joining anything. They have one row per person, per speech and per vote of a member. And 21 people who had two or three pages each, most of them ministers, now have one. The page of Olaf Scholz listed 74 of his speeches, and 16 more stood on two other pages under his name. It lists all 90 now. No speech, contribution or vote is added or lost.

### Added

- **`person_overview` has one row per person,** 1,583 in all: name, last group, Wahlperioden with a seat, number of speeches, contributions and votes, votes against the own group, and the first and last date.
- **`speech_overview` has one row per speech,** 61,786 in all, with date, sitting, page, heading, name, group and length, in the order of the sittings. The text is not in it. It stays in `speeches`, and `speech_id` leads there.
- **`vote_member_overview` has one row per member and roll-call vote,** 506,477 in all, with date, subject, name, group and vote. The rows of each of the 742 votes add up to its official result.

The three tables are in the download only, as CSV and in the SQLite file, which grows by about 130 MB. The download has 39 CSV tables now (36 before), and its format goes from 43 to 44.

### Fixed

- **21 people have one page and one `person_id`.** The official XML prints some speakers under more than one Redner-ID, often a second one while they are in government. Speeches now counted together: Olaf Scholz 90 (74, 15 and 1 before), Heiko Maas 120 (73 and 47), Boris Pistorius 51 (26, 23 and 2), Nancy Faeser 48 (39 and 9), Johanna Wanka 40 (23 and 17), Horst Seehofer 32 (17 and 15). The evidence for each name is in `docs/plans/person-matching/report.md`.
- **Five speeches of Gabriele Lösekrug-Möller are on her page,** 13 instead of 8. The XML prints them under an ID it also uses for someone else.
- **81,323 of 81,380 Redner-IDs agree with those of the corpus CPP-BT,** one more than before. All nine speeches and the contribution of Dirk-Ulrich Mende now carry his own ID.
- **There are 1,583 pages of people (1,606 before).** In the data, 1,797 persons remain of 1,833. Peter Altmaier still appears twice, because one of his speeches, in sitting 19/2, is printed without any Redner-ID.
- **The number of first speeches is lower in some weeks,** because a second ID had counted as a debut: 4 instead of 6 in the week of 2 June 2014, 1 instead of 4 in the week of 9 September 2019 and 56 instead of 57 in the week of 19 May 2025, for example. This changes 48 of 1,964 weekly figures or their rank among other weeks, and one more week can be published (239 instead of 238).

An offline rebuild with `--offline --repersist` brings these changes to an existing store.

## [0.49.50.0] - 2026-12-25

Known errors that came from the Bundestag's own files are corrected before the first data release. 24 page references say what the official PDF prints, two speeches count for the election they were about and no longer for a tax law, one roll-call vote names the right bill, and two motions are no longer quoted because the quote was not the official wording. No speech, contribution or vote is added or lost.

### Fixed

- **24 page references are right,** 23 of speeches and one of a written speech. Three named a wrong page: Henning Otte in sitting 18/83 is on 7902 C (7802 C before), Petra Crone in 18/121 on 11799 D (11735 C) and Doris Wagner's written speech in 18/133 on 13057 (13058). The other 21 named the wrong quarter of the right page. The page ranges of ten agenda items change with them.
- **Two speeches of sitting 20/54 stand under the election they were about.** Peter Boehringer and Alexander Ulrich speak on the result of an election, for which the chair interrupts the debate on a tax law. That debate has 9 speeches now (11 before), and the agenda item of the elections has 2 (none before).
- **The roll-call vote of 4 July 2018 on the defence budget names the budget law for 2018,** Drucksache 19/1700. The Bundestag's website prints 19/1077, a parliamentary question on tuberculosis. The list of votes now calls the paper "Gesetzentwurf" and no longer "Unterrichtung". The table of documents has 27,319 rows (27,320 before), because only this vote named the question.
- **Two motions are no longer quoted,** 21/7020 and 21/9156. In one a footnote stood inside a demand. The other came from an advance copy that the Bundestag has since edited. 86 motions are quoted in 87 votes now (88 in 89 before), and 19 votes are marked as having no quotable passage (17 before). All 28 quotes that had not been compared with their PDF were compared; the other 26 match it word for word.
- **The README describes the current data:** 813 of 814 sittings (718 before), 99 passages withheld in 71 sittings, and 34 sittings whose official file stops before the end.
- **The data dictionary no longer warns of stray values that are gone.** The quarter of a page is always A, B, C or D for speeches. One agenda item, in sitting 18/45, still has "4038" as the quarter of its last page.

### Changed

- **The page on sources says that 479 speeches take their page from the PDF** (456 before). The notes on method also count six contributions (five before).
- **The longest debate of the week of 19 September 2022 is compared with 35 debates** (34 before), because the elections of 20/54 now hold speeches. The debate itself is the same.

An existing store needs one offline rebuild (`--offline --repersist`); the build refuses an older one.

## [0.49.49.0] - 2026-12-25

The pages of the budget laws now list the speeches of all their debates. 343 debates with 5,902 speeches, each on the budget of one ministry or office, had no link to that part of the budget, and all but two of them none to the budget law. The page of a budget law therefore listed between 1 and 378 speeches. It lists between 336 and 708 now. No speech, contribution or vote is added or lost, and every vote keeps its agenda item.

### Fixed

- **The page of every budget law since 2014 lists more speeches:** 422 instead of 168 for 2014, 405 instead of 193 for 2015, 401 instead of 175 for 2016, 425 instead of 75 for 2017, 521 instead of 94 for 2018, 525 instead of 16 for 2019, 543 instead of 32 for 2020, 549 instead of 16 for 2021, 663 instead of 19 for 2022, 678 instead of 19 for 2023, 708 instead of 303 for 2024, 708 instead of 278 for 2026 and 705 instead of 378 for 2027. The budget for 2025 was introduced twice: 336 instead of 1 in the 20th Wahlperiode, which held only the first reading, and 675 instead of 309 in the 21st.
- **The multi-year financial plans (Finanzpläne) grow with them,** because the Bundestag debates each one together with a budget law. The plan for 2018 to 2022 goes from 1 to 510 speeches and the one for 2022 to 2026 from 1 to 660, for example. The plan for 2020 to 2024 had none and has 260. All fifteen are in `docs/plans/budget-debates.md`.
- **14,203 more links lead from an agenda item to a Drucksache,** 74,846 instead of 60,643. They are the papers of the budget laws and financial plans, which now stand under each debate on them. The links from agenda items to entries of the parliament's database DIP go from 11,882 to 13,049.
- **Six third readings of a budget no longer count as a second reading too.** They held the entry of the second reading, which ends on the page where they begin.
- **15 roll-call votes show another kind of paper in the list of votes,** because their agenda item now holds that paper: 14 showed none, and one showed "Beschlussempfehlung" and now shows "Unterrichtung". That last vote, of 4 July 2018, still has a wrong paper: the Bundestag's website prints 19/1077 where 19/1700 is meant.

### Changed

- **Economy and finance has a slightly larger share of the speeches in ten years,** and speeches without a policy field a smaller one. 14 opening debates and last rounds had no field, and now have that of the budget law. Economy and finance goes from 25.7 to 26.2 percent of the text of all speeches in 2014, from 30.1 to 31.1 in 2015, from 24.5 to 25.3 in 2018, from 28.8 to 29.7 in 2022 and from 26.1 to 26.6 in 2025. It moves by 0.3 or 0.4 in 2019, 2020, 2023, 2024 and 2026. 1,035 agenda items have no field now (1,049 before).
- **The most debated business of November 2022 is the budget law for 2023,** with the 18 speeches of its third reading. It was a motion with 16. This figure counts only debates on a single item of business, and the third reading had counted as one on the law and the financial plan.
- **The longest debate of the week can be published for nine more weeks,** because it now has a subject. Each is the debate on the budget of the Chancellery in a first reading. The lengths do not change.
- **The query on the most debated business says why budget laws rank high.** It had said that they count too few speeches.

An offline rebuild adds these links to an existing store. A store from before v0.49.48.0 needs an online update first.

## [0.49.48.0] - 2026-12-25

In 55 sittings, 1,228 speeches now stand under the debate they were given in. The official XML puts several debates into one agenda item there, mostly on budget days, or gives a debate the name of another item. Whole days of the budgets for 2014 and 2015 were counted as one debate on the budget bill, and a vote on a mission of the Bundeswehr stood under the health budget. No speech, contribution or vote is added or lost.

### Fixed

- **Each of these debates has its own agenda item.** 87 debates are cut out of an item that held several, and 22 items get their right name. There are 8,395 agenda items now (8,309 before). 435 of them have no heading (389 before), because the XML prints none for the separate debates of a budget day.
- **The pages of five budget laws list more speeches:** 168 instead of 14 for 2014, 193 instead of 129 for 2015, 175 instead of 90 for 2016, 75 instead of 64 for 2017 and 94 instead of 79 for 2018. The pages of all budget laws are still incomplete, because 341 other budget debates are not linked to their law yet.
- **Four more roll-call votes have their agenda item,** 713 of 742 (709 before). The vote of 10 April 2014 on the mission in the Central African Republic stands under that debate and no longer under the health budget.
- **2,450 more links lead from an agenda item to a Drucksache,** 60,643 instead of 58,193. Most are the papers of a budget bill, which now stand under each debate on it. Twelve items without a speech now also name the bills and motions they were about. A debate of 25 June 2014 no longer lists the three papers of the one before it.

### Changed

- **A debate on the budget of one ministry counts under the policy fields of that ministry.** Where DIP links the budget bill to the debate, it had counted under economy and finance. This moves 60 debates with 1,194 speeches between 2022 and 2026: economy and finance goes from 34.5 to 29.8 percent of the text of all speeches in 2024, from 36.4 to 26.1 in 2025 and from 34.5 to 28.7 in 2026.
- **Policy fields also move in 2014 and 2015,** the years with the most debates under a wrong item. In 2014, economy and finance goes from 33.6 to 25.7 percent, social policy from 21.9 to 25.1, foreign policy from 29.4 to 24.9 and health from 4.1 to 5.6. In 2015, economy and finance goes from 33.5 to 30.1, and speeches without a policy field from 3.9 to 1.8. The table with the reasons is in `docs/plans/split-sections.md`.
- **The "longest debate" of five weeks is shorter,** because several debates had been counted as one, in four of the weeks all budget debates of a day: 192,061 characters instead of 474,087 in the last week of November 2014, for example. The closest vote and the vote with the most dissenters are now given for three weeks that had none.

An offline rebuild of an existing store needs twelve answers from DIP that no earlier version asked for, so run an online update first.

## [0.49.47.0] - 2026-12-25

The roll-call vote of 11 June 2021 on the epidemic situation now stands under its agenda item, with the right paper. The page of sitting 19/234 listed it at the end before, as a vote without an agenda item. Three agenda items of other sittings get the policy fields they lacked. Speeches, vote results and the pages of members do not change.

### Fixed

- **The vote on the epidemic situation of 11 June 2021 names the right paper and has its agenda item.** The Bundestag's website prints the paper's number as "19/19/30398". The build read 19/19, a paper on a Bundeswehr mission in Darfur. It now reads 19/30398, so the vote stands under item 19 of the sitting. With that, 709 of the 742 roll-call votes have their agenda item (708 before). The link was checked against the Protokoll, and DATA.md counts it among the reviewed ones. `docs/source-errors.md` (E24) records the misprint.
- **A low Drucksache number no longer brings in unrelated business.** The Bundestag numbers its sittings and its papers the same way, so 18/180 is both. The parliament's database DIP answers a search for that number with the business of both: 72 entries for 18/180, where 2 are right. Papers of the Bundesrat can share a number too. Numbers up to 400 are now looked up in a way that finds only the Bundestag's paper.
- **Three agenda items get the policy fields they lacked.** The motion on genetically modified maize in sitting 18/6 has foreign policy and economy and finance. The motion on the Abgeordnetengesetz in 19/5 and the number of vice presidents in 21/1 have state and democracy. Item 32 of 21/108 keeps its three fields in another order. None of the four has a speech, so no share of speeches moves.
- **The week of 7 June 2021 gains two facts,** because all its votes now have an agenda item: the closest vote (11.8 percent) and the most Abweichler (14). Later weeks are compared with one more week. That moves their percentiles by at most 1.6 points, and the facts of three weeks change their order.

A rebuild of an older store with `--offline --repersist` corrects the vote and the week. The agenda items stay as they were until the old answers for low numbers in `data/dip-vorgang-cache.json` are cleaned of the unrelated entries, or deleted and fetched again by an online update.

## [0.49.46.0] - 2026-12-24

The Bundestag's debate of 27 February 2015 on aid for Greece now has its heading, its papers, its policy fields and its roll-call vote. 11 more agenda items get the heading the Protokoll prints, and seven get an opening line that was missing.

### Fixed

- **The debate on aid for Greece in sitting 18/89 has its heading, its two papers, its policy fields and its vote.** Its 11 speeches had no heading and no policy field, and its roll-call vote (541 yes, 32 no, 13 abstentions) belonged to no agenda item. The debate now counts under foreign policy and under economy and finance. With that, 708 of the 742 roll-call votes have their agenda item (707 before). The new link was checked against the Protokoll, and DATA.md counts it among the reviewed ones.
- **11 headings printed among the lines the chair speaks are read.** Six of these agenda items had no heading, and five showed only a line such as "Dritte Beratung". Of all agenda items, 389 still have no heading (396 before). For at least five of these the Protokoll prints one in another section of the file, which is not read yet.
- **Seven headings show opening lines that were missing,** such as "Beratung des Antrags der Fraktion …" or "Vereinbarte Debatte".

### Changed

- **Policy fields of 2015 move slightly.** In the example query on policy fields over time, economy and finance goes from 33.1 to 33.5 percent of the text of all speeches that year, foreign policy from 25.4 to 25.8, and speeches without a policy field from 4.3 to 3.9.

A store built before this version shows the new headings after a rebuild with `--offline --repersist`.

## [0.49.45.0] - 2026-12-24

A new script counts the reactions the protocols note in brackets: Beifall, Lachen, Zwischenrufe and others, with the group they came from and the group of the person speaking. Nothing on the site and in the data export uses it yet, and no figure moves. It has to pass a privacy check first.

### Added

- **`scripts/zwischenrufe.py` reads the reactions of one sitting** and returns counts only. The result holds no name and no wording.
- **`docs/plans/zwischenrufe.md` shows the count over all 813 sittings,** 801,847 notes, with how it was checked and where its limits are.

## [0.49.44.0] - 2026-12-24

906 more laws have a page, 2,420 instead of 1,514, among them the Lobbyregistergesetz. They were missing because no agenda item was assigned to them. Each law page now shows the votes that were on this law and lists other votes of the same debate apart from them. Before, a page could show a vote on a rival bill as its own, and the Mindestlohn law and the Lieferkettengesetz showed no vote at all.

### Added

- **Laws without an agenda item have a page** with their readings, dates, decisions and Drucksachen. The page says that no agenda item is assigned and that speeches are therefore not listed.
- **634 laws that already had a page now also list the readings no agenda item is assigned to,** 699 in all, each with its date and pages in the protocol.
- **The timeline of a law shows what DIP records for each reading:** the decision, the committees and DIP's note.
- **Votes on an Entschließungsantrag to a law stand in a list of their own** on the law's page, 34 votes on 27 laws.

### Changed

- **The procedure of a vote comes from DIP's own decision** where date and count fit, for 723 of the 742 votes. The Drucksache numbers decide only for the rest. Three votes have no procedure, 42 before.
- **44 votes get other Politikfelder through this.** The vote on the epidemische Lage (746) now stands under Gesundheit.
- **Law pages no longer end in a block of raw records.** It also held the text of speeches the site withholds. All law pages together shrink from 791 to 113 MB.

### Fixed

- **The main list of a law page holds 344 votes instead of 398.** 147 that were on something else are gone from it, 93 that were missing are in it.

## [0.49.43.0] - 2026-12-24

The id of an agenda item now keeps its meaning from one release to the next. Until now it was made from the item's place in the sitting, so an item added to a sitting gave every later item the id of its neighbour. Between the exports of 14 and 19 December, this project's own better reading of the protocols (v0.49.2.0) added a first item to 19 sittings, and 208 ids came to name another item. All ids of agenda items change once with this version. The store has to be rebuilt once from the stored files before the next daily update.

### Changed

- **The id of an agenda item comes from its printed label,** such as "Tagesordnungspunkt 3", and no longer from its place. The ids of questions and answers in the Fragestunde follow the same rule. For 171 of 8,309 items, whose label occurs earlier in the same sitting, the order still counts.
- **A step of a procedure can belong to several agenda items.** The new table `agenda_item_positions` holds these links, 11,687 instead of 11,590, and the column `proceeding_positions.agenda_item_id` is gone. The format of the data export goes to 43.

### Fixed

- **Ten procedures had a wrong number of Reden in the table of the most debated procedures.** The Haushaltsgesetz 2027 has 378 instead of 291, the Finanzplan 2026 bis 2030 has 345 instead of 79, and the MINUSMA mandate debated in sitting 18/42 has 12 instead of 61.
- **Nearly all Drucksachen now have a type and a date.** 6,193 of 27,277 had neither, now 64 are left. No procedure lacks its type any more; 423 did.
- **Some facts of the week name another topic.** A budget debate no longer counts as a debate on one procedure alone, so the most debated procedure of February 2024 is now a Bundeswehr mandate.

## [0.49.42.0] - 2026-12-24

30 agenda items now show the heading the Protokoll prints. 27 of them had none, and 3 showed only the heading of an item added later. One of the 30 is the Bundestag's debate of April 2014 on the military mission EUFOR RCA in the Central African Republic: it was filed under health policy, and its roll-call vote belonged to no agenda item.

### Fixed

- **Headings printed in other places of the source file are read.** The Bundestag's XML marks a few headings in a way the site did not know. It now reads 30 of them, where the usual place gives none. In 11 more items the heading stands among the lines the chair speaks and is not read yet: six of them have no heading, and five show only a line such as "Dritte Beratung". One more heading, for the debate on aid for Greece in sitting 18/89, stands before the first agenda item and is not read yet either. Of all agenda items, 396 still have no heading (423 before).
- **The debate on EUFOR RCA in sitting 18/30 has its heading, its vote and its policy fields.** It counts under foreign and defence policy instead of health. Only 7 of the 33 speeches in that section belong to this debate. The others are from the budget debate, which the source file puts under the same item.
- **707 of the 742 roll-call votes have their agenda item** (706 before).
- **The page of sitting 18/30 no longer says that its roll-call vote matched no agenda item.**

### Changed

- **Policy fields of 2014 move slightly.** In the example query on policy fields over time, health goes from 5.0 to 4.1 percent of the text of all speeches that year, foreign policy from 28.4 to 29.4, and defence from 10.9 to 11.9.
- **Two weekly facts are compared with one week more.** They are the closest roll-call vote and the vote with the most deviating members. The week of the EUFOR RCA vote now counts, because its votes all have their agenda item. No fact changes its rank.

A store built before this version shows the new headings after a rebuild with `--offline --repersist`. The rebuild stops until the DIP cache holds the Drucksachen 18/1081, 18/1095 and 18/1097; an online update fetches them.

## [0.49.41.0] - 2026-12-24

Every speech now has a page, so every one can be cited. 440 of the 61,786 speeches had none before, and 198 had a wrong page or a wrong quarter of the page. Links from the site into the official PDF now open the printed page they name. About 26,700 of them opened another one: "S. 11593" in sitting 20/97 opened page 11585.

### Fixed

- **Speeches without a page have one.** The site reads more of the table of contents of each Protokoll. Where that gives no sure page, or a wrong one, 468 entries read from the official PDF supply it, 456 of them for speeches. DIP's page stands beside 467 of them for comparison, and DIP agrees with 463.
- **A speech no longer takes the page of another person's speech.** In seven sittings, entries of the table of contents carried the number of somebody else's speech, and speeches split off another one took over its page.
- **80 agenda items have a corrected page range,** and three facts cite another page.
- **Kay Gottschalk's speech in sitting 21/30 stands under agenda item 5,** where the PDF prints it. The Bundestag's XML files it under item 6.
- **Links into the PDF use the page anchors DIP uses.** Where a PDF has no such anchor, it opens at its start.

### Changed

- **`DATA.md` says where each page comes from and which are known to be wrong.** At least 22 speeches still carry a place the table of contents misprints. In six sittings of the 18th Wahlperiode, 222 speeches stand under the wrong agenda item, an error in the source files.

A store built before this version has to be rebuilt from its stored files with `--offline --repersist`.

## [0.49.40.0] - 2026-12-24

The Daten page now answers three questions about how the parties in the Bundestag vote, for all 742 roll-call votes since 2013. Until now a reader had to write the query alone. Each table comes with its SQL and a CSV file with every row. No existing figure moves.

### Added

- **How often did two Fraktionen or Gruppen vote alike?** The table compares the most frequent vote among the voting members of each ("majority vote" below), for every pair in each Wahlperiode since the 18th: 57 rows. In the current one, CDU/CSU and SPD had the same majority vote in all 100 roll-call votes, Bündnis 90/Die Grünen and Die Linke in 67.
- **How often did everyone in a Fraktion or Gruppe cast the same vote?** Members who did not vote do not count as a deviation. In the current Wahlperiode the share runs from 75 percent (SPD) to 88 percent (Die Linke).
- **Which Fraktionen and Gruppen were on the side of the result?** 63 patterns, counted separately for each period with the same governing Fraktionen. In 714 of the 726 votes held under a government formed in the same Wahlperiode, the majority vote of every governing Fraktion matched the result.
- **"Regierungsfraktion" has a definition.** It means a Fraktion whose party leads ministries, from the day its ministers were appointed to the day the last of them was dismissed. The dates are kept by hand in the SQL, and `DATA.md` lists each with its source. They were last checked on 23 December 2026.

### Changed

- **The export has ten example queries instead of seven,** and its format number goes from 41 to 42. No table, column or ID changes.

## [0.49.38.0] - 2026-12-24

The start page and the pages of single members now say when their counts leave out sittings. The archive holds 244 of the 245 sittings of the 18th Wahlperiode and 116 of the 119 of the 21st, but these pages gave their numbers without saying so. 1,204 of 1,606 member pages now carry a line such as "Ausgewertet sind 116 von 119 Sitzungen der 21. Wahlperiode (nur Sitzungen mit Dossier)". The release also corrects wrong labels, unreadable text in dark mode and print. No figure moves.

### Changed

- **The start page names missing sittings of its week.** Where a sitting of the week has no Dossier yet, the line says how many of how many are there. A complete week still reads "3 Sitzungen erfasst".
- **The Wochenradar says "Woche mit Dossier" where it counts such weeks,** in the chart of Reden per week and in its table. A week chosen by hand is called "Ausgewählte Woche" while a newer one exists, and no longer "Letzte Woche mit Dossier".

### Fixed

- **The Wochenradar names each agenda item by its printed label.** It printed the item's place in the file instead. In the newest week all five ranked items had a wrong number: "Tagesordnungspunkt 1" led to item 22.
- **Agenda items without a heading are no longer listed with an empty title.** 221 entries on the Sitzungen page and 419 under "Meiste Reden" on 181 Dossier pages now show the label, for example "Einzelplan 11".
- **Dark mode is readable in three more places:** the "Öffnen" button and the count of warnings on the Sitzungen page, and the source cards on the Quellen page. On the Quellen page, long terms no longer run into the text beside them.
- **Two things were lost or cut off on paper.** The result of a vote ("Angenommen", "Abgelehnt") now prints as an outlined label, and long code on the Daten page wraps instead of being cut off. The Sitzungen page, the Abgeordnete list and the member pages now print the same from dark mode as from light mode.
- **The folded table of relationships on the Daten page has column headers.**
- **The Quellen page says how a vote finds its agenda item.** It named only shared Drucksache numbers. Of the 706 votes with an agenda item, 31 are matched another way: 19 by the Einzelplan (budget section) they name, and 12 by their title or by the number the chair reads out.
- **Outdated sentences in the README and the project documentation are corrected,** among them how to record why a sitting is left out.

## [0.49.37.0] - 2026-12-24

Every roll-call vote now says how it ended. 25 of the 742 votes read "Ergebnis nicht verfügbar", among them votes on the Grundgesetz, because the Bundestag's website gives no outcome for them that can be used and a plain count of Ja and Nein does not settle a vote that needs a special majority. The Bundestag's own information system DIP records a decision on all 25, and the site now shows it. The outcome of the other 717 votes stays the same.

### Changed

- **DIP's record comes before our own calculation.** 459 votes now take their outcome from DIP, 275 from the Bundestag's website as before, and 8 are still computed from Ja and Nein (442 before). A note on the page says "Laut DIP" where that is the source.
- **The totals by outcome move with the 25 votes.** Of the proposals voted on, 403 were accepted and 339 rejected; before it was 390 and 327.

### Fixed

- **Eight votes are no longer marked as amendments of the Grundgesetz.** They were debated beside one, were decided together with one, or only cite the Grundgesetz. The count goes from 32 to 24.
- **An update without fetching votes keeps the outcomes of the votes it already has.** It now reads them again from the newly fetched records.

## [0.49.36.0] - 2026-12-24

A release of the data can now go out only if its data passed the full check, with exactly the code that is released. Until now nothing asked for that check, so data built before a correction could have been published under a version that claims to hold it. The checksums that come with a release now also fit the files a reader downloads. In the trial run of 14 December, 43 of 46 lines named a file under a path the download does not have. No figure moves, and nothing has been published yet.

### Added

- **A release explains its own files.** The release page has a section „Dateien dieser Version“ that says where to start, what each file is for, how to check the files and how to cite the version.
- **The full check names the data and the code it was run on.** It fails when a script changes while it runs, or when something else changes the database before it ends. The release step refuses a check that is missing, failed, or belongs to other data or other code.

### Fixed

- **All files of a release lie side by side,** as they do on the download page. The `DATA.md` of a release points to `datenstand.json` beside it and no longer to a folder above.

## [0.49.35.0] - 2026-12-24

The list of members of the Bundestag now shows who sits there today. It names the 630 members of the newest roll call, held on 11 December 2026, and gives that date. Until now it listed 588 people, taken from the Bundestag's information system DIP. DIP gives only a person's current office, so Friedrich Merz, Lars Klingbeil, Alexander Dobrindt, Johann Wadephul and Boris Pistorius were missing, and it gives no end date, so Robert Habeck and Annalena Baerbock still stood among the current members. No Reden, Beiträge or votes change.

### Changed

- **The list has three groups:** 630 current members (588 before), 870 former members who held a mandate since 2013 (772 before) and 106 other speakers (238 before), such as ministers without a seat.
- **Each person stands under their latest known Fraktion,** in the list, its filter buttons and the head of the page. Caren Lay and Ina Latendorf now read "Die Linke" instead of "Gruppe Die Linke". The page of a former member says so, for example "Früheres Mitglied des Bundestages · zuletzt fraktionslos".
- **The key figures on the list page follow the new group.** "Mit Reden" goes from 586 to 628 and "Reden gesamt" from 27,834 to 30,741. "Fraktionen" goes from 7 to 5, because "fraktionslos" and "Gruppe Die Linke" are no longer counted as Fraktionen.

### Added

- **Eight members who are on roll-call lists but gave no Rede or Beitrag since 2013 now have a page.** Gerhard Trabert is one of them; he sits today and is on 100 roll calls. This takes the number of pages from 1,598 to 1,606. In the data export, `has_page` is now 1 for these eight.

## [0.49.34.0] - 2026-12-24

29 members of the Bundestag now have all their roll-call votes on one page. The Bundestag's voting lists carry no id for a person and write some names differently from the protocols ("Merkel, Dr. Angela Dorothea" and "Dr. Angela Merkel"), so some or all votes of these members stood under one or more other persons. Angela Merkel's page now shows all 455 of her roll calls instead of 210. Heiko Maas, Ursula von der Leyen, Michael Kaufmann, Norbert Lammert, Melis Sekmen, Volker Wissing and Boris Pistorius showed none before. The number of people goes from 1,868 to 1,833 and the number of their pages from 1,605 to 1,598, because duplicates are joined. The 61,786 Reden, 46,742 Beiträge and 506,477 single votes stay the same.

### Changed

- **"Wer hielt die meisten Reden?" now names the group each person spoke for.** Until now the table showed one Fraktion per person for every Wahlperiode, also where the person had left it or spoke as a minister. It now shows Bundesregierung, Bundesrat or another role for speeches given in it, and otherwise the Fraktion at the time of the speech. Where several apply, all are named, the one with the most Reden first. In the full table, 449 of 2,896 rows change their label. Leaving aside speeches given in a role, 52 of them named a Fraktion or status that none of the speeches was given for, such as "AfD" for Matthias Helferich in the 20th Wahlperiode, when he was fraktionslos. The order and the five published rows do not change.
- **Pages that say "Nicht zugeordnet" fall from 12 to 5.** The other seven were second pages of a member whose first page already showed the mandates. Their old addresses lead to the page that remains.

### Fixed

- **Names in a voting list that name and Fraktion do not match are now looked up in the Bundestag's official list of members.** Such a name is joined only if it fits exactly one member there, and that member held a mandate on every day the name voted. If several fit, or anything contradicts, nothing is joined, and the build log names the case. Three names stay open.

## [0.49.33.0] - 2026-12-24

The heading of an agenda item on a Dossier page is now readable. Until now the page printed it as one block of bold text, however long it was: 3,246 of the 8,309 agenda items since the 18th Wahlperiode have a heading of over 300 characters, and the longest has 48,266. A long heading now stands in the parts the Bundestag's protocol prints, one below the other. No word is added, dropped or moved, and no figure moves.

### Changed

- **Each sub-item of an agenda item has its own paragraph,** with its letter or number ("a)", "4 a)", "ZP 2") in front of it, and a list inside a sub-item is set as a list. Only the lines the protocol prints bold are bold, mostly the subject, for example "Freiwilligkeit der Organspende sichern", and no longer the formal words around it. This holds for 6,905 agenda items.
- **The title of such an item is its label,** for example "Tagesordnungspunkt 3", and the full wording follows below it. 981 items with one short heading keep that heading as their title.
- **The cards of these items are taller,** on screen and in print. Nothing is folded away or cut.

## [0.49.32.0] - 2026-12-24

The page on how the Bundestag works, the Impressum and the Datenschutz page now have the new design. Before, only the Abstimmungen page had it. Their text is word for word the same, and every link and address still works. Lines of running text on all four pages are shorter, with about 68 characters instead of about 94. No figure moves.

### Changed

- **"So arbeitet der Bundestag", Impressum and Datenschutz use the shared design.** They have the shared colours and fonts, and the navigation with six links that are always visible, also on a phone. The styles written into each page are gone.
- **Lines of running text are easier to read.** `DESIGN.md` always asked for about 68 characters a line, but the value in the stylesheet gave about 94. It now gives 68. On the Abstimmungen page this narrows the notes; the list of votes keeps its width.
- **`DESIGN.md` has rules for long text pages:** the first paragraph, the contents list, bullets, and the line that names the legal basis of a section.

### Fixed

- **A build stops when the operator file holds a web address the page could not link,** such as one with a backslash in the host name. The message names the field. Before, the build accepted the address.

## [0.49.31.0] - 2026-12-23

Agenda items now also show the Drucksachen that the Bundestag's protocol prints under them as plain text. Until now the site read a number only where the protocol links it. The protocols of the 18th and 19th Wahlperiode and of 112 sittings of the 20th print the numbers only as plain text, so about 600 sittings had none. Drucksachen read from the protocols go from 5,662 to 24,880, at 6,931 agenda items instead of 1,673. Because votes and policy fields are found through these numbers, 24 more roll-call votes hang on their agenda item (706 of 742, before 682), and 1,052 agenda items lack a policy field instead of 2,081. Reden, vote results, Abweichler and members do not change.

### Added

- **The Drucksachen of the older sittings.** For example, 18/115 of 2 July 2015 lists them under 36 of its 37 agenda items, and its votes on the Bleiberecht law now stand under one. A number the protocol prints without a link is shown without one, unless DIP gives an address for it. A number printed only inside a speech is still left out, because a speaker can also quote the paper of another item. Where the protocol puts one agenda item inside another's section, as with TOP 12 in 19/143, its Drucksachen stand under that other item, as its Reden already do.

### Changed

- **More speech counts toward a policy field.** The share of the characters spoken under an agenda item with a policy field rises from 91.8 to 96.1 % in the 18th Wahlperiode, from 95.5 to 97.4 % in the 19th and from 94.5 to 96.3 % in the 20th. The 21st stays at 95.4 %.
- **In budget debates the ministry's budget decides the policy field first.** 22 agenda items take their field from it instead of from their Drucksachen, and 14 others the other way round. No vote changes its policy fields.
- **The week overview names a closest vote and the most Abweichler in 17 more weeks each,** because all votes of those weeks now have an agenda item. With more weeks to compare, some ranks shift. The weeks fit to publish go from 240 to 238: the closest votes of 2023-W17 and 2024-W24 now rank below the limit of 50 %.
- **51 links between a vote and an agenda item need a person's check before a release, before 37.** All are checked. For the 32 new ones, 30 were right and two were removed: vote 282 in 18/42 and vote 666 in 19/154.

### Fixed

- **Seven misprinted numbers are corrected,** in 18/37, 18/146, 19/46, 19/166, 19/210, 19/230 and 20/208. `docs/source-errors.md` (E19) names them.
- **An agenda item no longer takes policy fields from bills that are not on it.** Where the protocol cites one item of a collective paper, as in "18/11472 Nr. 1.3", the other items no longer count. This also corrects 21/59 and 21/108, each at agenda item 32, which were wrong before.
- **A rebuild from cached data that skips the vote check no longer keeps an old count of unmatched votes.**

## [0.49.28.0] - 2026-12-23

17 members of the Bundestag now have their mandates on their page. Until now it said "Nicht zugeordnet", or, for Carsten Träger and Nina Warken, a second page said so. The Bundestag's protocols print 8 of the 17 under a provisional number and give the other 9 no number of their own, so nothing tied them to the official list of members. Each is now joined by an entry that a second reader checked against the sources. Pages without an assigned mandate fall from 29 to 12. The totals do not move: 61,786 Reden, 46,742 Beiträge and 506,477 Stimmen.

### Fixed

- **Carsten Träger and Nina Warken have one page each.** Träger's holds 67 Reden, before 58 and 9 on two pages, and Warken's holds 85, before 84 and 1. Their recorded Stimmen, 685 and 675, are now on that page. Before, they were stored under persons without a page. The old addresses lead to the new ones.
- **15 more members show their mandates:** Agnes Alpers, Bettina Bähr-Losse, Uwe Foullong, Maika Friemann-Jennert, Boris Gamanov, Christopher Gohl, Zeki Gökhan, Rainer Hajek, Mathias Edwin Höschel, Johannes F. Kretschmann, Christian Natterer, Kristina Nordt, Ronald Pofalla, Bernhard Schulte-Drüggelte and Wolfgang Wetzel. Their counts stay as they were.
- **Two first speeches are no longer counted twice.** Träger and Warken each counted as speaking for the first time again under the provisional number. The week 2019-W19 falls from 3 first speeches to 2, and its percentile from 0.75 to 0.625. The week 2018-W05 falls from 34 to 33; it is incomplete and shows no value. In 2021-W45 and 2021-W46 only the percentile moves, by 0.009.
- **Fewer persons and pages, because duplicates are gone.** Persons go from 1,878 to 1,868 and their pages from 1,607 to 1,605. The first recipe on the Daten page returns 2,896 rows instead of 2,898, and the five rows it shows are the same.

### Changed

- **The documents say which numbers are provisional.** `docs/source-errors.md` (E15) lists 22 members instead of 14, with the sittings in which Träger, Warken and Gisela Manderla are printed under each number.

## [0.49.27.0] - 2026-12-23

The site now says when a count leaves out sittings. Its counts cover only sittings that have a Dossier, which is our evaluation of the official transcript, and until now a sitting without one was missing without a word. Since the 18th Wahlperiode that is 4 of 817 sittings: 18/20, and the three from 16 to 18 December 2026. The list of members and 609 of the 1,514 pages on laws now state the gap, and the week overview does so when a week has one. The start page and the pages of single members do not say it yet. No figure moves.

### Added

- **The list of members says how many sittings its speech counts cover:** "Ausgewertet sind 813 von 817 Sitzungen seit der 18. Wahlperiode (nur Sitzungen mit Dossier)."
- **A law's page states the gap in its own Wahlperiode:** 244 of 245 sittings on the 349 pages from the 18th, 116 of 119 on the 260 pages from the 21st. A complete Wahlperiode gets no such line.
- **The sources page explains the rule and gives the figures for each Wahlperiode,** with the date of the Bundestag's own list of sittings behind them. A sitting without a Dossier does not count as zero, it is missing.
- **The week overview says "2 von 3 Sitzungen"** when a sitting is missing from the week shown, from the week it is compared with, or from a week in the chart.

### Changed

- **The week overview says "Letzte Woche mit Dossier" instead of "Letzte Woche mit Sitzung".** The Bundestag may have met since then, as it did from 16 to 18 December.
- **A site built without the Bundestag's list of sittings says that it does not know how many are missing,** and never looks complete.

## [0.49.26.0] - 2026-12-23

The data now answers what each party group in the Bundestag speaks about, year by year. A seventh ready-made query gives the share of every policy field in a group's speeches, with the share for the whole chamber beside it. For example, 34.7 % of the characters the SPD group spoke in 2026 fall on economy and finance, against 34.5 % for all groups. Years with gaps in the record are marked: 8 of the 17 periods. No figure moves. The export format goes from 40 to 41, because the export gains a table.

### Added

- **Policy fields per group and year (`r7-politikfelder-jahre`).** The result file holds all 2,114 rows, from 2013 to 2026, and the Daten page shows the first five. A year with sittings of two electoral terms counts as two periods.
- **Two ways to count an agenda item with several policy fields.** It counts fully in each field, or its characters are split evenly among them. Use the split shares to compare years, because some years carry more fields per item than others.
- **A mark for periods with gaps (`duenn`).** It is set when more than 2 % of the words are withheld, when a protocol file of the Bundestag breaks off early, or when a sitting is left out.
- **The table `sitting_coverage`** lists the stored and the withheld words of every sitting, and the sittings left out with their date. The release manifest names that date too.

### Changed

- **The codebook says what the shares can and cannot show.** A policy field belongs to the agenda item, not to what was said, and all groups speak on the same agenda. The shares therefore show how attention changes over time better than what one group emphasises.

## [0.49.25.0] - 2026-12-23

The daily update no longer stops for every sitting because the Bundestag published one changed file it cannot read, and a build can no longer write older data over a store that was replaced while it ran. The daily update has not run yet, so no known data was affected. No figure moves.

### Changed

- **A changed file the build cannot read no longer holds up the new sittings.** If the site already has a report of that sitting, it keeps the report and goes on with the others. It names the sitting as `source_refused` at the end and exits with code 1. A new sitting that cannot be read still stops the update.
- **The daily update tells you when it cannot fetch a stored sitting again.** After an update that went in, a notification names a sitting whose file was refused the first time it happens, and one the source does not deliver after three weeks. You get it once until the sitting is fetched again.

### Fixed

- **A build stops when another process replaced the store it started from.** It reads its reports first and writes minutes later. If the daily update put a newer store in place in between, the build could write its older reports, or a whole older store, over the newer one without an error. It now stops, leaves the newer store as it is and tells you to run the command again.
- **A speaker role the build does not know is caught before the sitting is saved.** The new report used to replace the older one first, and only then did the build stop.
- **A lock folder that cannot be used is reported in one line** instead of a Python traceback.

## [0.49.24.0] - 2026-12-23

The working file of each sitting now keeps an agenda item's heading line by line as the Bundestag prints it, with the procedure, the title and the document numbers apart. Before, some of these lines were joined into one string and the rest were dropped, so nothing said where part b) begins or which line is the title. The sitting pages look the same for now, and a later change will use the lines to make long headings readable. No figure moves: the joined heading is the same for all 8,309 agenda items in 813 sittings.

### Added

- **Each printed line of an agenda item's heading, with its kind.** The sitting's JSON file lists them in order as `heading_paragraphs`, with the tabs that show which part belongs to which, where the print has them. Lines that stand inside a speech are left out. The list is empty for 366 agenda items. In five of them (sittings 19/1, 19/9 and 19/19) the heading stands only inside a speech.

### Changed

- **On the pages of bills, the block "Erfasste Quelldaten" now includes the new list.** It prints whole agenda items, and so does `data/bills.json`, which grows from 607.9 to 612.7 MB.
- **Sitting files made before this version are read again from their XML.** Run the build once with `--offline --repersist`, or wait for the next daily update. A build that meets an old file says so.

## [0.49.23.0] - 2026-12-23

The Abstimmungen page is the first one in the new design. It lists the same votes with the same links as before, now with the shared frame, colours and fonts that the other pages get later. Dates read 11.12.2026 instead of 2026-12-11, and the page names the newest sitting in its data. No figure moves.

### Added

- **The page says how fresh its data is.** A line under the header names the newest sitting in the database and its date, and the browser adds how long ago that was.
- **A way back when no vote matches.** If the chosen filters leave nothing, the page says so and offers "Auswahl aufheben".

### Changed

- **The Abstimmungen page uses the shared design.** Its own styles and its own filter script are gone. The two filters stay buttons that can be combined, an exception that `DESIGN.md` now records.
- **Results and policy fields stand as words.** "Angenommen" and "Abgelehnt" are bold text on this page, no longer green and red labels, and the policy fields under a vote have lost their frames.
- **The page has the new navigation.** Six links are always visible, also on a phone. "Wochenübersicht" is now called "Aktuell", and the pages on sources and on how the Bundestag works moved to the foot of the page. The other pages keep the old header until they move.
- **Vote titles are links in a list, no longer headings.** Screen readers can no longer jump from vote to vote by heading. Whether they become headings again is decided before the next list page moves.

## [0.49.22.0] - 2026-12-23

One roll-call vote was shown with the wrong outcome. On 30 November 2023 the Bundestag followed its committee and rejected the AfD's motion against the EU buildings directive (Drucksache 20/9305) by 550 to 63. The site said "Beschlussempfehlung: Angenommen" and the data gave the motion's outcome as accepted. Both now say it was rejected. This is the only one of 742 votes that changes: rejected motions and bills go from 326 to 327, accepted ones from 391 to 390.

### Fixed

- **A vote after the point where a Protokoll file stops now gets the decision the Bundestag's documentation system (DIP) records for it.** Some of the Bundestag's files end in the middle of a long sitting. The votes after that point belong to no agenda item in the file, and DIP's record of them was stored but never read. It is now read for every sitting, the same way in the daily update and in a rebuild from stored files.

## [0.49.21.0] - 2026-12-23

When a sitting's official file stops early, the Puls page's weekly radar uses the Bundestag's own database to show that a law was first debated after that point. It could lose such a debate without a word when the file still printed a different law with a similar name. It now leaves a debate out only when the file really prints it. No figure moves: across the 34 sittings whose file stops early, the same 604 entries are kept and the same one is left out, in sitting 19/55.

### Fixed

- **A law with a similar name no longer hides another law's first debate.** A printed bill to change the income tax act and the VAT act used to swallow a later bill to change only the income tax act. The same holds where the printed law is the numbered "Second Act" of that name, amends the named law, or carries a subtitle.
- **A debate counts as printed only on firm evidence.** Either the printed heading carries the full title, or the titles are alike and both name the same Bundestag document.

## [0.49.20.0] - 2026-12-22

The daily count of page views now works on the real web server. Before, it could not read a single line there, because the server writes the browser's name in another place than its manual shows. Every request would have been left out, and the log is gone after seven days. In a trial on the server it read three days of requests without an error. The site itself is not online yet. No figure moves.

### Fixed

- **The daily page-view count reads the server's log as it really is.** It takes the browser's name from the field `user_agent`. A line without that field is still reported instead of being counted wrongly.

### Changed

- **The Datenschutz page names the host of the contact mailbox.** It also says that the daily totals can keep a mistyped address as it was typed, if it looks like a page of the site.
- **The record of processing covers the website.** It names the host, the contract with it, the shortened access log, the host's own logs with full IP addresses for seven days, and the totals that are kept.
- **README explains the other web addresses.** All of them lead to the same page on `open-parlament.de`.

## [0.49.19.0] - 2026-12-20

The site no longer offers downloads that would lead nowhere. Its pages linked to files in `data/`, a folder that is never put online because it holds the text of withheld speeches: 1,626 such links on the overview of sittings, 44 on the Daten page and one on the sources page. From the first data release on, the download links lead to the files of that release on GitHub. Until then the Daten page says that the files come with it. No figure moves.

### Added

- **Download links that work on GitHub.** Build the site with `--data-manifest` and `--data-base-url`, and every file of the data release is linked on the Daten page. The build refuses an address that belongs to another release, or a build that describes local data only.

### Changed

- **Without a data release, the Daten page offers no files.** It keeps the coverage, the schema and the checked queries with their results, and says that the files appear with the first release. The sources page says the same, and the start page no longer promises downloads.
- **The overview links each sitting to the Bundestag's own XML and PDF only.** The links to our working file and to the whole database, repeated for every sitting, are gone.
- **The release script prints the finished build command** with the address of the release on GitHub, the site the data came from and the Python in use. Its option `--base-url` is gone.
- **The option `--allow-dead-data-links` of the upload script is gone.** No page links into `data/` any more, and an upload with such a link is always refused.

### Fixed

- **An upload now tells a daily job that kept no counts from a job that was never set up.** Both gave the same message before, and the access log is deleted after a few days.

## [0.49.18.0] - 2026-12-20

The site can now be put online with one command, which sends only the files meant for the public. Before, the README said to copy the whole build folder to the server, and that folder holds the text of speeches that are withheld from publication. Nothing is online yet, and the script still refuses the current site until the operator's details are filled in and the links into `data/` are settled. No figure moves.

### Added

- **`scripts/deploy_site.py` uploads the site over SSH.** It sends the pages, `assets/` and the week radar in `feeds/`, never `data/`, and names everything it leaves out. Without `--publish` it only shows what would change.
- **Visitors see the old or the new site, never a mix.** Each upload goes into a folder of its own, and the switch is one step. The version before stays on the server, and the README says how to go back to it.
- **The upload is refused** while a page lacks the operator's details (it names the missing fields), while a page links to a file that would not be there, when the build holds the developer view, and when a page shows a path of your computer.
- **`scripts/visit_totals.py` counts page views without keeping visitor data.** It runs on the server once a day and turns the access log into one small file per day: views per page, addresses that were not found, and how much came from programs such as search engines. It stores no IP addresses from the log, browser names or queries. An address someone types is kept as typed if it looks like a page of the site.

### Changed

- **The Datenschutz page describes the server's access log and the daily totals.** It names what the log holds, that it is deleted after seven days, and what stays.
- **README section 7 explains the upload, its settings and the daily job** instead of the `rsync` command for the whole folder.

## [0.49.17.0] - 2026-12-19

The daily update now puts the new data store in place in one step, so a build that starts at that moment always finds a complete store. Before, such a build could leave the site folder without a store. Several faults that stopped the update or hid a problem are fixed too. No figure moves.

### Changed

- **The new and the old store trade places in one step.** Four separate renames did this before. If a build started between them, the update could fail with "The store is unchanged" although the store lay in the folder `previous`, and the next run then said there was no store. The folder with the lock and the MdB-Stammdaten now stays where it is.
- **The next command finishes a replacement that was interrupted.** It says so, sends a notification and names the folder that holds the store from before.

### Fixed

- **An old sitting that cannot be fetched again no longer keeps new sittings out.** The other sittings go in, the report names the one that is missing and the reason, and it is tried again with the next new sitting, or after a week if none comes. This also covers a stored sitting whose file the Bundestag replaced. A file that arrives but cannot be read still stops the update.
- **A sitting that was fetched but never reached the store is picked up.** It counted as present, so no later run added it.
- **New MdB-Stammdaten restart a held update.** A copy built with the old file can no longer be put in place.
- **A notification that macOS did not show is sent again** on the next run, if an update waits for a decision.
- **`accept` says when the store was already replaced,** even if a later step fails. It used to end with an error that left this open.
- **An update works with a store from before schema 12.** It used to run every step and then stop with "no such table".

## [0.49.16.0] - 2026-12-19

The changelog of a data release now names every speech by another member that starts or stops counting as withheld inside someone else's withheld speech. The dry run of the release script ends with the command that still runs every check. No figure moves: 72 speeches are withheld, 4 of them of this kind. The export format goes from 39 to 40, because the manifest gains a list.

### Added

- **The manifest lists the withheld speeches that stand inside another member's speech.** `withheld_nested_reden` names each one by sitting, speech and marker: today two in 18/2 and one each in 18/83 and 19/18. Before, the release tools saw only the total, so dropping the reading of one of them would have taken the count from 72 to 71 without a line in the changelog.

### Changed

- **`CHANGES.md`, `changes.json` and the build summary name each of these speeches that starts or stops counting.** They are listed and need no extra confirmation before a release. The other withheld speeches keep their limit.
- **An export whose list does not match its data is refused.** The message names the speech that is missing.

### Fixed

- **A dry run of `scripts/publish_release.sh` ends with the command to run next.** It is the same script with the same arguments plus `--publish`, quoted so that paths with spaces work. Before, the last line was a `gh release create` command, and running that by hand skips the checks only `--publish` makes, such as the one for missing sittings. The line is still printed, marked as information only.

## [0.49.15.0] - 2026-12-19

Some speeches are left out of every count because the official record does not say clearly who gave them or what they are. Some of those hold whole speeches by other members. The checks before a release now cover these inner speeches too, so a mistake in one is named instead of passing unseen. No figure moves.

### Changed

- **Comparing two stores now shows changes inside a left-out speech.** The comparison names each inner speech that was added, removed, changed in length or read differently, and how many left-out speeches would count as a Rede. Before, it looked only at the outer speech.
- **A left-out speech that moves to another speaker or Fraktion is now named.** This holds the daily update until someone has looked at it. Before, the change passed unseen, and a member could appear in the ranking of first speeches with the wrong date.
- **A store too old to hold a reading no longer looks changed.** The comparison says "unavailable" instead. Against the store from before v0.48.51.0, it now names 32 sittings instead of 96.
- **The trial run over all cached sittings also removes the speeches listed for removal.** It used to try only speeches picked by a rule, not the ones reviewed by hand.

### Fixed

- **The release check names an inner speech without a speaker number.** Such a speech would have dropped out of the ranking of first speeches without a message. None is affected today.
- **The release check compares the stored reading of each inner speech with the report it came from.** Before, the two could differ without a message.
- **The hand-written list of left-out speeches refuses three kinds of slip.** These are an entry that gives the same key twice, a turn number with more than four digits, and an inner speech marked as handed in in writing. The first used to lose one of the two values without a message.
- **The trial run no longer reports a correct removal as a mistake.** This concerned a reviewed contribution whose list entry does not say how to read it. All 23 reviewed entries say so today.

## [0.49.14.0] - 2026-12-19

The check that compares two builds of the site now notices a Fraktion colour on the wrong bar or dot and a hover text on the wrong cell or bar. These were the two known gaps that could have hidden a wrong Fraktion in the coming redesign, and they had to close before the first page changes its look. Two smaller checks are stricter as well. No figure moves and no page changes.

### Added

- **A build fails when a page links a style, script or font file that is not there.** The check of a finished site (`--validate-publication`, and the end of every ordinary build) now looks up each file under `assets/` that a page links, and names the page, the line and the link. It reads the links in the pages, not the fonts a stylesheet loads.

### Changed

- **A Fraktion colour that moves to the wrong bar or dot is reported.** `scripts/compare_page_content.py` compares which Fraktion each bar and dot shows, also when a page turns a colour written into the page into a shared style class, as the redesign will do. A mark for a role or for „fraktionslos“ that turns into a Fraktion is reported too. A colour on an empty table cell is not compared yet.
- **A hover text that moves to another cell or bar is reported.** Before, only the order of the hover texts counted, so one could move to the neighbouring cell without a difference. The report now also shows the text around the place.

### Fixed

- **The page templates split a tag only where a browser does.** A special space typed by mistake, such as a non-breaking one, counted as a separator when the template was checked but not in the browser. A value could then have added attributes to the tag. No template holds such a character.

## [0.49.13.0] - 2026-12-19

A Member's page now says when the person sat in the Bundestag and for which Fraktion or Gruppe, and it sorts speeches and votes by Wahlperiode. Dietmar Bartsch's page, for example, used to show 161 speeches and 742 roll-call entries in two unbroken lists, and nothing said that he belonged to no group from 06.12.2023 to 01.02.2024. No figure moves: all 563,589 speech and vote rows on the 1,607 pages are the same as before.

### Added

- **Each Member's page lists the person's Mandate since the 18th Wahlperiode.** The new section „Mandate und Zugehörigkeit“ gives the dates of each Mandat and every change of Fraktion or Gruppe. The source is the Bundestag's file of members (MdB-Stammdaten, Stand 29.04.2026). 1,473 pages have the table.
- **A page says so when the dates are missing.** 29 pages of people who voted or sat as Members read „Nicht zugeordnet“, because no entry of the file could be tied to them. A note also names each Wahlperiode in which someone voted but has no Mandat in the file. Today that is so for Michael Breilmann and Katrin Zschau, who joined after the file's date.
- **`data/abgeordnete.json` holds the same dates.** New fields are `mandates` and `mandates_stand` for each person, and `document_number` for each vote.

### Changed

- **Speeches and votes stand in groups by Wahlperiode.** The newest group is open and the older ones are closed, each with its count. In current browsers a printed page shows every group; older ones print a closed group as its heading only.
- **`data/abgeordnete.json` is smaller.** It is written without indentation, so it goes from 225.0 to 190.0 MB although it holds more.
- **The Quellen page names the new use of the MdB-Stammdaten.** It also says when a page shows the day before as the end of a Mandat: when another Mandat of the same Fraktion or Gruppe begins on that last day, in the same Wahlperiode.

## [0.49.12.0] - 2026-12-19

The last check before a data release now catches outdated and mistyped entries in the hand-reviewed list of links between roll-call votes and agenda items. Until now some of them got past it. No figure moves. No wrong link was found in the current data, and all 436 entries hold as before.

### Changed

- **The trial run of a release says how many reviewed links it checked.** It also counts the entries it skipped because their sitting is not in the export.
- **The vote page will name the exact part of the agenda when a removed or uncertain link points to an agenda number that occurs twice.** No link is removed or marked as uncertain today, so this text does not appear yet.

### Fixed

- **An agenda item that gains or changes its heading no longer passes as reviewed.** The check asked only whether the heading starts with the stored text. Seven entries are for items without a heading, and for those any heading passed. It now compares the first 40 characters for equality.
- **Mistyped entries in the reviewed list are refused.** A sitting written as "21/045" instead of "21/45" used to be skipped without a word. Repeated keys are refused too, and so is an entry that calls a link wrong but only marks it as uncertain.
- **An export with a missing item number or an unknown way of linking gets a clear refusal.** Before, the first crashed the check and the second was accepted.
- **The paragraph about removed and uncertain links uses the singular correctly** when there is only one.

## [0.49.11.0] - 2026-12-19

Pages now print with dark text on white when the site is set to its dark theme. Until now they printed light text, which is hard to read on paper. The code examples on the Daten page can be scrolled with the keyboard, and every agenda item on a sitting page has a title. No figure moves.

### Fixed

- **The dark theme no longer reaches the paper.** In a browser check, the front page, a sitting page, a Gesetzesvorhaben page and the Daten page print the same colours from the dark theme as from the light one. On the votes archive, Abgeordnete and Sitzungen the text prints dark too, but a few button, field and tile colours still differ.
- **No agenda item has an empty title.** On 183 of the 813 sitting pages, items without a heading, such as „Zur Geschäftsordnung“, had an empty title that a screen reader announces or skips. Their label is now the title. An item with neither is called „Tagesordnungspunkt ohne Bezeichnung“.
- **The list „Von DIP genannt, nicht gedruckt“ prints in full.** It names the speeches missing from a protocol file that ends early. When it was closed on screen, only its heading reached the paper. This needs a browser that supports the `::details-content` style; others still print the heading alone.
- **The three code examples on the Daten page scroll with the keyboard.** Tab reaches each one, a ring shows where you are, and the arrow keys scroll it.
- **Daten names its regions and counts correctly.** The closed list of relationships says how many rows it holds, not how many there are in total. A screen reader now tells each recipe's result apart from the recipe itself.

## [0.49.10.0] - 2026-12-19

The daily update of the data store now checks older sittings more closely before it replaces the store, and it no longer gets stuck after the store's layout changes. No figure moves.

### Changed

- **Opposite changes can no longer hide each other.** The update used to add up the characters per Fraktion and count the Beiträge of a sitting. It now compares each Rede, each Beitrag and each member's vote, and the date of every vote. If one speech got shorter and another of the same Fraktion got longer by as much, the old check saw nothing.

### Fixed

- **An update works after the store's layout changes.** The step that fetches new sittings refuses a store written by older code. The update now rebuilds its copy from the cached reports first.
- **Joining two records of one person no longer stops an update.** Every vote in which that member had voted against the Fraktion was reported as changed, although no figure was. Between two real stores, 35 votes were reported this way.

## [0.49.9.0] - 2026-12-18

The licence notice in every export now names the Bundestag's file of members, the MdB-Stammdaten, as a source, and says what is not settled about reusing it. The seat counts and group memberships come from that file, but the notice and the attribution line mentioned only the recorded votes. No figure moves. The export format goes from 38 to 39, because the attribution line in the manifest changed.

### Changed

- **The attribution line credits both Bundestag sources.** It now reads „Deutscher Bundestag (namentliche Abstimmungen und MdB-Stammdaten)“. Anyone who copied the old line should replace it.
- **The notice says plainly that the Bundestag has given no explicit permission to redistribute its files.** This covers the vote lists and the MdB-Stammdaten. `LICENSE-DATA.md`, its German translation, `DATA.md`, the data dictionary and the Quellen page now say the same. The project's CC BY 4.0 licence covers only its own work.
- **The notice explains where the MdB-Stammdaten reach beyond the seat tables.** They also correct the Fraktion of some votes and the totals per Fraktion. The original entry stays in `vote_members.listed_party_id`.
- **The Datenschutz page names the MdB-Stammdaten** among the sources of personal data.
- **The first data release will be a main release, not a stable one.** The first stable release, the one that gets a DOI, follows one month later if no removal request or authority inquiry is open, or sooner if the open legal question is answered. `DATA.md` no longer promises a DOI for every release. `docs/release-policy.md` has the rule.
- **The record of processing and the data-protection assessment match the data as it stands.** Both are in `docs/legal/clinic-2026-11/`.

## [0.49.8.0] - 2026-12-18

A new check compares two builds of the site and lists what changed in their content, so a redesign of a page can be tested for moved or lost figures. No figure moves and no page changes. Only a developer script and tests are new.

### Added

- **A check that a redesign did not move any content.** `scripts/compare_page_content.py OLD NEW` compares two builds, or two single pages, and lists each difference per page: text, hover texts, links, table cells, bar widths, and marks such as „angenommen“ or „abgelehnt“. It names pages that only one side has. It does not yet notice two Fraktion colours that swap places or a hover text that moves to the neighbouring bar; `TODOS.md` lists these and the other known gaps.

### Changed

- **The tests read pages through one shared helper.** `tests/_page.py` replaces the separate page readers in the tests of the Gesetzesvorhaben pages and the sitting pages.

## [0.49.7.1] - 2026-12-18

The wide tables on the Daten page can now be scrolled with the keyboard. Before, the page itself gave a keyboard reader no way into a table wider than the window, and only some browsers add one of their own. Now Tab reaches each table, a ring shows where you are, and the arrow keys scroll it. A screen reader announces which table you are in. No figure moves.

### Fixed

- **Every scrolling table on the Daten page takes keyboard focus and has a name.** This covers the query results, the column lists of the tables and both lists of relationships between tables. The second of those lists is announced as „Weitere Beziehungen (44)“, the number of rows it holds, because the first 8 of the 52 stand in the list above it.

## [0.49.7.0] - 2026-12-18

The Sitzungen page can now be narrowed to one Wahlperiode, names the sitting the record leaves out, and its card figures can be read in dark mode. Its sitting cards stand in groups by Wahlperiode, newest first, under a row of buttons. With the data of 806 sittings, up to 21/109, these read: „Alle (806)“, „WP 21 (109)“, „WP 20 (214)“, „WP 19 (239)“ and „WP 18 (244)“. These numbers count the cards on the page. The badges they replace counted the DIP catalogue, so WP 18 goes from 245 to 244: the catalogue counts 18/20, and the record leaves it out. WP 19, 20 and 21 keep their numbers. The badges for WP 1 to 17 (282, 227, 168, 198, 247, 199, 259, 230, 144, 260, 241, 244, 252, 255, 187, 233 and 253) are gone, because the record holds no dossier for those Wahlperioden. No figure on a card moves: all 3,224 are the same as before.

### Added

- **Filter the Sitzungen page by Wahlperiode.** A button shows only that Wahlperiode's cards, and the count line says how many of all cards are shown. The address keeps the choice as `?wahlperiode=`, so a link or a reload opens the same view. Without JavaScript every card shows and the buttons are hidden. A printed page leaves out the buttons and prints the cards on screen.
- **The page lists the sittings the record leaves out.** A closed section under the summary gives each one's number, date and reason; today that is 18/20 of 13.03.2014. A printed page shows the list even when it is closed, and the section is absent when no sitting is left out.

### Fixed

- **The four figures on each card are readable in dark mode.** They stood on a near-white tile at a contrast of 1.15:1, and now stand on the dark surface at 13.4:1.

## [0.49.6.0] - 2026-12-18

The Abgeordnete list now fits a phone, Personenseiten can be read in the dark theme, and the list search finds names with ß or a pasted accent. At 375px the list used to be 422px wide, so each MdB's Reden count sat past the right edge. In the dark theme a Personenseite showed the Wahlperioden box and the buttons „Alle Abgeordnete“ and „Bundestag-Profil“ almost white, at a contrast of 1.18 to 2.44. „Drossmann“ found nobody, and neither did a name with an accent pasted before it. No figure moves: the store is the same, every list row holds the same cells, and the Personenseiten differ only in their styles.

### Fixed

- **The Abgeordnete list fits a phone screen.** Up to 760px wide, the Fraktion stands under the name and its column is hidden, so the Reden count stays on screen at 320 and 375px.
- **Personenseiten are readable in the dark theme.** The Wahlperioden box and the two buttons take the dark surface, at a contrast of 6.49 or more.
- **Vote titles on a Personenseite no longer break inside words.** Under „Namentliche Abstimmungen“, the date and the verdict share one line and the title gets the full width below. Before, titles got 57px and split words like „Änderun / g“.
- **The list search finds names written with ß or ss.** „Drossmann“ now finds Falko Droßmann, the same way the bill search works.
- **The list search ignores an accent pasted before a name.** Spaces are trimmed after accents are removed, so „́ Sevim“ finds Sevim Dağdelen.

### Added

- **A browser check covers the list on phones and its search.** It types 12 queries into the list and measures the tables at five widths from 320 to 1440px. It replaces a test that only looked for strings in the page source.

## [0.49.5.0] - 2026-12-18

Some Protokoll files stop in the middle of a sitting. On the Puls page, the Wochenradar's „Fortgesetzt“ line now also reads the calls DIP lists after such a cut, so a continued law no longer looks new. With the data of 806 sittings, up to 21/109, two traces change. In KW 46/2025, the row for 21/40 TOP 3 now traces its law to the 1. Beratung in KW 41/2025 (21/31, after its cut), where it named a call for another Vorgang in KW 21/2025. In KW 50/2019, the row for 19/134 TOP 1 had no trace and now names a Beratung in KW 41/2018 (19/55). No figure moves: apart from those two traces, only the notes about cut files change, on 173 of 276 weeks.

### Added

- **The radar names a first call that DIP lists after a cut.** In KW 46/2025, row 21/40 TOP 3 now ends „(laut DIP, nach dem Abbruch der Protokolldatei von Sitzung 21/31)“ and links that sitting's section on the cut. `week-radar.json` gives the same call and marks it with `first_after_cut`.
- **A note under the radar's method text names earlier cut sittings without DIP records.** No week shows it with the current data.

### Changed

- **The note at the top of a cut week covers the facts line too.** It names what the cut shortens „in den Zahlen und in der Rangfolge dieser Woche“, or „in den Zahlen dieser Woche“ when no row is ranked. Its second sentence fits either case.

### Fixed

- **The note on „Wieder auf der Tagesordnung“ counts each cut sitting once.** Two reports of one sitting counted twice. Several earlier cut sittings of one week are now named together with that week.

## [0.49.4.0] - 2026-12-17

One command now brings new sittings into the store, and a daily job on a Mac can run it unattended. No figure moves: this release adds the tool, and the store itself is updated separately. In a trial on a copy of the store, the command fetched the seven sittings 21/110 to 21/116, which takes the store from 806 to 813 sittings and from 61,103 to 61,725 Reden, and no compared figure of an older sitting changed.

### Added

- **New sittings can reach the store by themselves.** `scripts/update_store.py run` asks DIP what the store lacks, fetches it into a copy, checks the copy and then puts it in the store's place. The checks are a comparison with the old store, the store gate and a release dry run. The store before it is kept. Nothing is published.
- **An update that needs a decision waits for one.** When a check fails, the store stays as it is and a report lists what to decide, with the speaker and page of each speech DIP types differently. After the fix is committed, the next run goes on with the copy it has. `accept` puts the copy in place as it is.
- **A daily job for macOS.** `schedule` sets it up and `unschedule` removes it. It runs the code of `main` from a checkout of its own, sends a notification when something needs attention, and reads no key but the one for DIP.
- **The store comparison can name every older sitting that changed.** `shared_moves` in `scripts/compare_store_values.py` compares counts, characters, speakers, dates and votes of the sittings two stores share.

## [0.49.3.0] - 2026-12-17

The dataset now reaches the sitting of 11 December 2026 (21/116): the seven sittings 21/110 to 21/116 are in, and a release can no longer leave out a sitting the Bundestag has already published. Sittings go from 806 to 813, Reden from 61,164 to 61,786, Beiträge from 46,510 to 46,742, roll-call votes from 736 to 742, votes linked to their agenda item from 676 to 682, and persons from 6,430 to 6,436. Protocol files that stop early go from 33 to 34, because the file of 21/115 ends before its last 30 units (27 Reden and 3 Reden zu Protokoll). In DATA.md, Beiträge whose speaker tag stands inside another speaker's turn go from 4,064 to 4,102, and those without a `rede_id` from 19,899 to 19,983. All of it comes from the seven new sittings: no count, Rede, vote or vote link of the 806 older ones moves. DIP and the Bundestag had meanwhile refreshed 10 document entries, 3 abstracts and one name.

### Added

- **The seven sittings from 21/110 to 21/116, read and checked.** Eight contributions whose kind the rules cannot read are listed by hand: four Kurzinterventionen and four Erwiderungen. All eight links the old rule made between their votes and agenda items were read in the protocol. Six are right, and the two wrong ones led to the first fix below.
- **Publishing a release first asks DIP which sittings it lists now.** It stops when a sitting from Wahlperiode 18 on has a protocol file at DIP and is neither in the export nor on its exclusion record, or when DIP gives no complete list. Before, it compared the export only with a list as old as the data. This needs the DIP key, exported or in `.env.local`. A trial run asks DIP nothing and prints the age of its list.

### Fixed

- **The final vote on the 2027 budget is linked to the right agenda item.** In 21/113 the chair calls it together with another item under one heading, and the rule had tied the vote to Einzelplan 11 and 12 instead. It now also reads an item number printed inside such a heading. Of the 742 votes, only this one changes.
- **An update no longer makes the check of the finished database fail over missing members.** Records of persons older than 30 days were deleted from the local cache, although the check rebuilds the list of members from it. They now stay until DIP gives a new answer, and are still never used for a build.
- **21/115 is documented as a protocol file that stops early.** Its PDF prints all 30 missing units and the same end time, and the Bundestag still serves the file cut.

## [0.49.2.0] - 2026-12-17

The dataset now holds the speeches the protocol prints before the first agenda item. Until now they were missing without a trace: 61 Reden in 19 sittings of the 18th to 20th Wahlperiode, such as the debate on the day's agenda in 19/223. Stored Reden go from 61,103 to 61,164 and Redetext grows by 186,215 characters. By Fraktion: AfD +17, CDU/CSU +13, SPD +12, BÜNDNIS 90/DIE GRÜNEN +7, FDP +6, Die Linke +6; no Fraktion's share of the Reden moves at one decimal. Agenda items go from 8,225 to 8,244, because each of the 19 sittings gets one new first item. No Beitrag, vote or withheld speech changes, and none of the 1,944 Fakt values moves. In 46 of them the number of compared Reden or items grows. In the comparison with CPP-BT, Reden with an id of our own go from 4,107 to 4,168.

### Fixed

- **Debates before the first agenda item are in the data and on the sitting pages.** 60 Reden in 18 sittings are zur Geschäftsordnung, and the 61st is Wolfgang Schäuble's speech on his 50 years as a Member (20/76). They stand in an item of their own at the top of the sitting, each with the page that the protocol's table of contents and DIP name.
- **Such a speech can no longer go missing unnoticed.** A speaker printed before the first agenda item needs an entry in the reviewed list, and a sitting with an unlisted one is refused. All 94 in the 806 held sittings are listed: 61 open a Rede, 30 continue one after a remark of the chair, one only moves a motion (Johannes Fechner, 20/48), and two are birthday wishes that are not stored (18/2, 19/177).

### Changed

- **Later items in the 19 sittings move up by one.** An anchor such as `#top-3` or an agenda item id from an earlier build names another item there. 360 Beiträge of the Fragestunde get a new id, because it holds the item's position. Votes stay with their items.
- **DATA.md explains the new ids.** A Rede before the first agenda item has `B` and its position as `rede_id` (`B1`, `B2`, …), an id of this dataset and not one of the Bundestag. The speech rule is now version 23.

## [0.49.1.0] - 2026-12-17

People named in the data can now ask for access, correction or erasure, or object, without writing in public. They can write an e-mail to info-open-parlament@proton.me or use a private form on GitHub. Until now the project's texts pointed to an Impressum that is not online yet. No figure moves.

### Added

- **DATA.md and every release's notes say where to send a confidential request.** The new section „Vertrauliche Anfragen“ names the e-mail address and the form.
- **GitHub's private report form asks what the request is about.** `.github/VULNERABILITY_REPORT.yml` replaces GitHub's default form, which asks for a proof of concept. It takes data-protection requests, press enquiries and security reports.

### Changed

- **The issue chooser, both issue forms, the security policy, the conduct rules, CONTRIBUTING.md and the README name both routes.** The security policy also says that data-protection requests are answered within the GDPR's period, normally one month.

## [0.49.0.0] - 2026-12-18

The site gets the groundwork for its new look from `DESIGN.md`, but no page uses it yet, so every page reads as before. No figure moves: a full build of the 806-sitting store gives the same pages as before, and the only new files are the stylesheet, the script and the fonts under `assets/`. A development build also shows every new building block on one page, `dev/komponenten.html`.

### Added

- **One stylesheet and one script for every page, with the design's fonts.** Each build writes `assets/site.<hash>.css`, `assets/site.<hash>.js` and the D-DIN Condensed and Atkinson Hyperlegible fonts with their licence texts. The name changes whenever the file's content does, so a browser never keeps an old copy, and a rebuild deletes the copies it no longer links. The stylesheet's colours, type sizes and spacing are generated from `DESIGN.md`, and a check fails when they drift apart.
- **The building blocks of the new pages.** A page frame with skip link, navigation, theme switch and the „Stand“ line, the vote wall and strip with their tallies, the source and origin lines, lists, tables and controls. Each refuses an input it cannot show truthfully, such as a vote without a count, instead of drawing a guess.
- **Pages built from these blocks escape every value they print.** Text from the data can no longer turn into markup, a link can only point to a web or mail address or to the site itself, and a template that puts a value where escaping cannot protect it fails when the code loads.

### Changed

- **The publication check also reads the stylesheet and the script.** A build is refused when either file holds what a page may not: a development-only feature, a local file path or a `file://` link.

## [0.48.51.1] - 2026-12-15

DATA.md's comparison with CPP-BT now gives the figures of the current store. Since Rüdiger Veit's withdrawn Wortmeldung in 18/191 stopped counting as a Rede (0.48.51.0), CPP-BT holds one Rede-ID this dataset does not. Rede-IDs on both sides go from 81,397 to 81,396 and those only CPP-BT holds from 2,362 to 2,363. Compared surnames go from 81,391 to 81,390, compared Fraktionen from 71,300 to 71,299, and agreeing Redner-IDs from 81,323 of 81,381 to 81,322 of 81,380. The data itself does not change.

### Fixed

- **DATA.md's CPP-BT figures match the current store.** The section is dated 2026-12-14 and names speech rule 22. Its table of Rede-IDs only CPP-BT holds has a row for the withdrawn Wortmeldung in 18/191.
- **DATA.md says why Veit's turn in 18/191 is not a Rede.** „Begriffe und Zählgrenzen“ names it next to the Geschäftsordnung motions: he only withdraws his precautionary Wortmeldung, and DIP does not list the turn.

## [0.48.51.0] - 2026-12-14

The count of withheld Reden now holds only units that would be a Rede, and a whole Rede that another speaker gives inside a withheld unit now counts. On the Daten page and in DATA.md, „99 Reden zurückgehalten“ becomes 72 (68 units that would be Reden, plus 4 nested Reden: Haßelmann and Korte in 18/2, Weinberg in 18/83, Dröge in 19/18). Withheld units stay 99 (68 Reden, 29 Beiträge, 2 rests of a Rede), and their words go from 76,938 to 76,895, still 0.18 % of Redewörter. In DATA.md, 2013 has 5 withheld Reden instead of 3, with 3.25 % of its words withheld instead of 2.31 %, 18/2 has 3 instead of 1, and 18/158 has 0 instead of 13 (its 1,475 words stay). Stored Reden go from 61,104 to 61,103, because Veit's 249-character turn in 18/191 is now a procedural step: SPD 13,093 → 13,092, Veit 21 → 20, 18/191 40 → 39 as DIP lists. Printed Reden go from 24 to 26 in 18/2, 51 to 52 in 18/83 and 56 to 57 in 19/18 (DIP 57). In the weekly Fakt „Die meisten ersten Reden der Woche“, 2013-W51 goes from 36 to 35, since Korte's first Rede is the one in 18/2. It is the only one of 1,944 Fakt values that moves; no winner changes. Sittings whose Rede kinds differ from DIP go from 32 to 31 (39 → 37 differences), and the release check that compares speech kinds with DIP no longer names Tauber's Rede in 18/54.

### Changed

- **A withheld unit counts as a withheld Rede only when it would be a Rede.** Before, every withheld unit counted as a Rede, Beiträge and the rest of a Rede included. A sitting with any withheld unit still counts as incomplete, and the release cap and the store gate still look at every unit.
- **A Rede of another speaker inside a withheld unit now counts.** The reviewed list can read each speaker's turn inside a withheld unit. Such a Rede counts as a withheld Rede, as a printed Rede and as an earlier Rede in „erste Reden“, and a nested Beitrag counts in the comparison with DIP's kinds. Its text is in the `withheld_turns` table, which gets a `would_be` column (store schema 20, export format 38, speech rule 22).
- **The sitting pages, the Daten line and DATA.md count withheld units and Reden apart.** 18/2's page says „(3 Reden)“ where it said „(1 Rede)“ and names the nested Reden. The Daten line says where their text is. A note on an incomplete week names the withheld Reden, or the units where none would be a Rede.

### Fixed

- **Veit's turn in 18/191 no longer counts as a Rede.** He only withdraws his precautionary request to speak, and DIP does not list the turn.
- **Tauber's Rede in 18/54 no longer blocks a release.** DIP swaps his Rede and his Erwiderung. The reviewed list now names the Rede, and the source-errors page documents the swap as C10.

## [0.48.50.0] - 2026-12-13

On the Puls page, the table under the Wochenpuls chart („Verlauf als Tabelle“) now fits a phone. Opened on a 320px screen, it used to push the whole page sideways, to 356px with the current data. Now the table scrolls inside its own box and the page keeps its width. A printed Puls page now shows the table's weeks and figures, and its last column is headed „Vorzeitig endende Protokolldateien“, since a week can hold more than one. No figure moves: only the layout, the print style and that one header change.

### Fixed

- **The chart's table no longer widens the page on phones.** It sits in a scroll box of its own that keyboard users can reach with Tab and that shows a focus ring. This holds at 320px and 375px, in the light and the dark theme.
- **A printed Puls page includes the chart's table.** It prints open, with its heading as a caption, even when it was closed on screen. Browsers that cannot open a closed table for print (older than Chrome 131) still print it closed, as before.
- **The table's last column has a plural heading.** It reads „Vorzeitig endende Protokolldateien“, because a week can list several sittings, such as „21/82, 21/83“.

## [0.48.49.0] - 2026-12-13

Before a release, the check that compares each stored speech's kind with the kind DIP gives it now weighs every speech at a page together. A speech with no speaker name is handled by one rule instead of a rule patched four times. Its refusal also pairs each DIP kind with the page DIP prints it at. This changes which speech the check names in several built test cases, but no held sitting reaches any of them. No figure moves: over the 806 held sittings the check names the same speeches as before, one with today's entries (18/54 `ID1805401600`) and six with none listed, and it takes about as long (0.57 s against 0.55 s).

### Changed

- **All speeches at one page are matched with DIP's entries together.** Speeches, Beiträge, Reden zu Protokoll and Befragung questions and answers at a page now share one matching. DIP's "Rede" that explains a speech no longer also names a Beitrag of the same person there. A Befragung question there is named for DIP's Erklärung when the speech keeps DIP's "Rede". A Rede zu Protokoll takes DIP's "Rede (zu Protokoll gegeben)" at its page. A Befragung question or answer still never takes an entry a Beitrag of its person needs.
- **A speech with no speaker name is checked by trying each DIP entry that could be its own.** The check tries each entry at its page that the matching there could give it, and names a speech if any try names it. Before, the entries there that did not fit its kind could point at a speech elsewhere but never clear one. That hid one contradiction and named one Beitrag without cause.
- **A refusal says which kind DIP gives at which page.** It reads "DIP lists it as kurzintervention at p. 120B, erwiderung at p. 130C". Before, it listed the kinds and the pages apart, so a reader could pair them wrongly. The diagnostics file and the store gate's receipt carry `dip_at` as kind and page pairs.

### Added

- **A test covers a Befragung question beside a Beitrag of the same person at one page.** It checks that the question does not take the DIP entry that names the Beitrag. Before, a change that broke this rule passed every test.

## [0.48.48.0] - 2026-12-13

On the Puls page, every note about a sitting whose Protokoll file stops partway now names exactly the sittings its own figure holds, and says where the missing Tagesordnungspunkte are missing. Before, a note could read „keine Rede … fehlt in diesen Werten. Tagesordnungspunkte … fehlen auch“, or say „fehlen dort auch“ with nothing for „dort“ to point at. The page head named every cut sitting of the week for the Redeanteil, even on a comparison that shows only some weekdays. The „Wieder auf der Tagesordnung“ card said nothing at all, although it reads Tagesordnungspunkte that stop at each cut. No figure moves: only note text changes, and the page for the newest week, KW 46/2026, renders the same as before outside the notes.

### Fixed

- **Each note says where its missing Tagesordnungspunkte are missing.** The sentence after a note repeats the note's own place, such as „in den Werten aus KW 46/2026“, so it never reads „auch“ after „keine Rede“ or „dort“ with nothing before it.
- **The Wochenpuls card's note names the shown week.** It says „in den Werten aus KW …“ instead of „in diesen Werten“, so it no longer seems to cover the compared week's figures printed beside its own.
- **The page-head note speaks for the week's ranking only.** It names every cut sitting of the week and now adds the Tagesordnungspunkte sentence.

### Added

- **Both Redeanteil cards have their own note.** On a comparison by weekday, it names only the cut sittings on the compared weekdays.
- **The „Wieder auf der Tagesordnung“ card names the cut sittings it reads.** It names the shown week's and counts the earlier ones, for example „In Sitzung 21/108 dieser Woche und in 32 Sitzungen früherer Wochen“, and names a single earlier sitting with its week.

## [0.48.47.0] - 2026-12-13

The parser now stops with a clearer message when a hand-written list of reviewed units does not fit the sitting it is given. Nothing a reader of the data or the site sees changes. The 9 sittings that carry a reviewed reading parse byte for byte as before, and no figure moves.

### Fixed

- **A list of reviewed units from another sitting is refused.** The parser used to apply such an entry to whatever unit of the sitting had the same id. It now stops and names both sittings.
- **A reviewed entry without a speaker id is refused by name.** It used to crash with a bare Python error that named neither the entry nor the sitting.

### Changed

- **A request to remove a speech's text gets a better hint when its position may have moved.** Some removal requests name a speech by its position in the record rather than by the record's own id. When such a request stops on a check of what the speech is, the message now says the position may point at another speech and to check the text fingerprint first.
- **One place writes the "entry names another speaker" message.** The three copies of that message now come from one function, so they cannot drift apart. The wording is unchanged.
- **The design notes say when the chair's words before a reviewed speech are set aside.** This happens when a reviewed reading marks a speech as a question or as the speaker's own words. It assumes the chair's words before that speech introduced it, which holds for every current case.

## [0.48.46.0] - 2026-12-13

The check that stops a reviewed speaker entry from landing on the chair's own label now reads every printing of a chair label by one rule. The comparison with the CPP-BT corpus now drops a name's nested brackets whole. Three text readers no longer stall on a long run of spaces or brackets in a source file. None of the 806 held sittings prints such a label or such text, so nothing a reader of the data or the site sees changes. No figure moves: an offline rebuild of the whole store with the old code and with the new gave identical results. That covers the same 61,104 speeches, 46,510 contributions, 99 withheld units and 166 withheld turns, and no changed protocol.

### Fixed

- **Two printings of one chair count as one chair.** "Präsident –" and "Präsident: –" used to count as two people, and "Präsident–Lammert" did not name Lammert. Now the role word and the dashes, colons and quotes after it are set aside alike. A label with no name left counts as its role word.
- **A place in brackets after the role word names no chair.** "Vizepräsidentin (Berlin)" used to name a chair called "Berlin)". Any speaker whose label ended in "Berlin)" would then have been taken for the chair without a mark.
- **A name with nested brackets compares whole with the CPP-BT corpus.** "Beck (Köln (Nord))" now reads as "beck", where half of the inner bracket used to stay behind. Round and square brackets that overlap drop together.
- **Long runs of spaces or brackets no longer stall the build.** The Fragestunde asker reader took 22.6 s on 5,000 spaces and the speaker-tag reader 22.2 s on 200,000. Each now reads in one pass, with exactly the old results, and tests compare every rewritten step with the old one.

## [0.48.45.0] - 2026-12-12

Each listed run of loose bullet points in a zu Protokoll gegebene Rede now names its last paragraph as well as its first. A text paragraph printed right behind such a run is no longer added to that writer's Rede without a word. It now stops its sitting like any other loose text, until someone reads it and lists it. The census of speaker markers in the annexes now says that it counts the XML as the source prints it, which is 4,044 markers. The parser's check sees 4,052 after the reviewed corrections. No figure moves: the five sittings whose list entries changed parse exactly as before, and a full replay of the store on main and on this branch gives the same values.

### Changed

- **A run of loose bullet points ends where its list entry says.** Each of the six listed runs (18/136 twice, 18/206, 18/209, 18/243, 19/104) names the closing words of its last paragraph. A text paragraph behind it stays loose and stops its sitting. A list entry whose last paragraph is missing, found twice or printed before the first stops the run and names the entry. So does a page fragment, a page number or a speaker marker inside the run, or two runs that overlap.
- **The 4,044 speaker markers are counted on the XML as published.** The census and the list of source errors now say so. The parser's check, after the reviewed corrections, sees 4,052. Seven of the eight extra markers are ones the reviewed list adds; the eighth is a marker in 18/46 that stands outside any speech in the source and is moved into one.

## [0.48.44.0] - 2026-12-12

Three guards that keep the site's links and citations right now hold for input the data does not contain today. No figure moves: no stored protocol id or rede id holds whitespace, no protocol has two Beiträge with the same card id, and every Zwischenfrage the parser emits already carries a nested id.

### Fixed

- **A speech without its own id is recognised however its protocol id is written.** A speech whose XML has no rede id gets one built from its protocol id. The check that spots such ids read the protocol id as given, while the builder first folds its whitespace, so a protocol id with a stray space would have made the speech's source line cite the made-up id instead of its page.
- **Two Beiträge that would share one card id stop the build.** Each Beitrag card on a sitting page takes its id from the Beitrag's rede id. Two Beiträge whose rede ids match, also after whitespace is folded, would have had one id between them, and a link to the second would have opened the first. The page build now refuses such a protocol and names it and the rede id, wherever in the sitting the two Beiträge sit.

### Added

- **A test checks that every Zwischenfrage has a nested id.** A Beitrag card calls its parent „Enthaltende Rede“ only when the Beitrag's id begins with `nested:`. The test parses every test protocol and fails if any Zwischenfrage lacks that prefix.

## [0.48.43.0] - 2026-12-12

The last 39 places where the number of Kurzinterventionen or Erwiderungen in a sitting differs from DIP's have now been read, unit by unit. 16 already had a recorded reading, 8 are sittings cut short where DIP lists turns after the cut, 2 are DIP typing errors, and 13 wait for the owner. Each of the two DIP errors was read twice, blind, and both readers kept the kind the store already gives it. No figure moves: no unit changes kind, and every Rede, Beitrag and kind count stays the same overall and per sitting.

### Added

- **Two DIP typing errors are recorded.** Heike Hänsel's turn in 18/231 is a Kurzintervention that DIP lists as a Zwischenfrage. Canan Bayram's reply in 20/41 is an Erwiderung that DIP does not list at all. Both are written up in the list of source errors and kept as the store already has them.
- **The reading of the last kind differences is published.** A census of all 39 differences, the blind reading packet with its key and both readings are under `docs/plans/dip-kind-differences/`, with the units that still wait for the owner.
- **Tests pin the census.** They check its tally and balance against the write-up, check that both DIP errors are listed, and check the per-unit comparison used to show that no unit changed kind.

## [0.48.42.0] - 2026-12-12

Several checks that guard the build now handle unusual input correctly. That input is a database object they used to miss, an old SQLite, a cache file that is not UTF-8, or a cached report of a sitting the database does not hold. None of these inputs exists in the held data today, so nothing a reader of the data or the site sees changes. No figure moves: the store comparison runs in memory and is never stored, and on a database the build makes it reads the same tables as before. Store check 7 still reads 806 reports and names no new problem, and the facts command still counts 806 sittings.

### Fixed

- **A rebuild sees every table and view when it decides whether to keep the database.** The comparison skipped any table whose name began with `sqlite` and one more character, because the old filter read `_` as a wildcard. It also ignored views. Now only SQLite's own tables are skipped, and a changed view counts as a change. The data export and its schema hash use the same filter.
- **A rebuild on SQLite older than 3.33 no longer replaces the database every time.** The comparison now reads the table list under the name every SQLite version knows.
- **A cache file that is not UTF-8 is named instead of crashing.** This covers the online update's report reader, the facts command's catalog reader and its report reader. The facts command now also names a report with no Dokumentnummer, or whose protocol is not an object, and says how to fix it.
- **Store check 7 names a cached report of a sitting the database does not hold.** It also names a report with no Dokumentnummer. Before, it skipped both without a word. Sittings on the exclusion list are still skipped.
- **The cut-rule refusals of store check 8 say how to fix them,** as the build's own refusals already did.
- **A refused protocol-id repeat no longer tells you to re-fetch an excluded sitting.** An online update never fetches an excluded sitting. The fix now says to move that sitting's report out of `data/` and re-fetch only the kept sitting.

## [0.48.41.0] - 2026-12-12

Before a release, the check that compares each stored speech's kind with the kind DIP gives it now names the right speeches in four cases where it could name the wrong one or miss one. A question or answer in a Befragung der Bundesregierung no longer takes DIP's "Rede" from a speech of the same surname. A speech with no speaker name no longer hides another person's entry of another kind at its page. A correctly matched speech is no longer named because a neighbour at its page has no DIP entry there. A surname with about a thousand unmatched speeches no longer crashes the check. A named speech that DIP prints elsewhere now says where, in its own field. No figure moves: replayed over the 807 cached sitting reports, the check names the same speeches as before, one with today's reviewed list and six with none.

### Fixed

- **Befragung questions and answers come last.** Speeches, Beiträge and Reden zu Protokoll of a surname are matched with DIP's entries first; a question or answer of a Befragung takes only what they leave.
- **A speech with no speaker name keeps only the DIP entries that fit it.** It keeps those at its page that match its kind. The others there may still point at a speech of their person elsewhere, but never clear one, since one of them may be its own.
- **A speech is named at its page only when no matching there can explain it.** A neighbour that DIP lists nowhere on that page is compared across the sitting instead, and no longer makes the others look short.
- **Large surname groups no longer crash the check.** Both stages now share one matching that runs without recursion. About a thousand unmatched speeches of one surname take well under a second, where the old matching overflowed. Over the held sittings the whole check is no slower.

### Changed

- **A named speech says where DIP prints it.** A speech compared across the sitting carries `dip_at`, the pages DIP lists the contradicting entries at, in the diagnostics file, the store gate's receipt and the release refusal. Other rows carry none, and the remedy text no longer repeats the pages.

## [0.48.40.0] - 2026-12-12

The release script now finds the latest data release however many releases the repository holds. It refuses a previous manifest from export format 37 on that lacks `would_be`, and it gives the login advice only when git was refused for lack of credentials. The CHANGES.md heading for withheld units no longer calls every unit a Rede. No figure, export or page moves.

### Fixed

- The script asked GitHub for at most 1,000 releases, code releases included. Past that, the oldest data release dropped out of the list, and a local tag for it was refused as if nothing had been published. It now asks again with a doubled limit until the answer is shorter than the limit.
- **A previous manifest from export format 37 on must carry `would_be`.** Before, any previous manifest could leave it out, so a changed classification went unlisted in CHANGES.md. A manifest before format 37 may still lack it.
- **The login advice appears only on a refused login.** When `git ls-remote` fails with "permission denied", "authentication failed" or "could not read Username" or "could not read Password", the message adds that an ssh key needs ssh-agent and https needs a credential helper. An unreachable host, a stalled connection or a missing repository no longer gets that advice.

### Changed

- **The CHANGES.md heading reads „Zurückgehaltene Einheiten“.** A withheld unit can be a Rede or a unit read as a Beitrag, so the heading no longer says „Reden“.

## [0.48.39.0] - 2026-12-12

Names are now matched the same way when a bracket sits inside a bracket, and two name cleaners that slowed to many seconds on hostile text now finish in milliseconds. A chair label written with a colon ("Vizepräsidentin: Petra Pau") is read as the chair it names. No figure moves. An offline rebuild of the 806 held sittings gives identical speeches, contributions, votes and persons, and each of the 111 chair labels in the held protocols reads exactly as before.

### Fixed

- **A name with a bracket inside a bracket keys like the plain name.** A roll-call or Stammdaten name such as "Heiko Heßenkemper (Univ (Kyiv))" kept "(univ" and ")" as words, so it no longer matched "Heiko Heßenkemper". Each outermost pair is now dropped with all it holds, the same way speech names already were. No held name nests brackets.
- **Name cleaners stay fast on hostile text.** The abgeordnetenwatch mandate-label cleaner and the CPP-BT comparison's name folding took 7 to 15 seconds on a run of 200,000 unclosed brackets. They now take milliseconds and give the same results on every held label. A name that holds no bracket costs nothing extra.
- **Chair labels with a colon name the chair.** "Vizepräsidentin: " and "Vizepräsidentin: –" are now matched by their printed text instead of by an empty key or "–". In "Vizepräsidentin: Petra Pau" the given name is "Petra", not ": Petra". A dash or quote between the colon and the name ("Vizepräsidentin: – Petra Pau") is skipped, so the label still names Petra Pau and the check that stops a mislabelled entry on the chair's own label keeps working.

## [0.48.38.0] - 2026-12-11

The reader of the chair's vote announcements now keeps the words that follow a footnote mark. Before, it dropped them along with the footnote. In 18/6, for example, it lost "Frau Andrea Voßhoff hat damit die erforderliche Mehrheit erhalten …". In the 806 held protocols, 336 of the 3,271 footnotes in chair announcements have words after them. No figure moves: a replay of all 806 sittings found two more committee recommendations (19/152 and 20/45), but neither sitting has a stored vote, and none of the 736 stored votes changes its inversion or result.

### Fixed

- **Words after a footnote stay in the chair's announcements.** The footnote's own text still stays out. A recommendation the chair reads after a footnote mark is now found, so it can mark a vote as being on the committee's recommendation rather than on the motion itself.

### Changed

- **Tests now cover the census's annex counts and the copy of a chair paragraph.** The census test checks both lines it prints about speaker markers and page anchors in annexes. A new test checks that changing the copy of a chair paragraph leaves the parsed protocol alone.

## [0.48.37.0] - 2026-12-11

Four fixes to how the parser applies a reviewed reading of a withheld unit (`reads_as` in `scripts/reviewed_units.json`). A unit read as a Zwischenfrage or as the Redner's own words no longer passes the chair's words before it on to the next speaker, so an ordinary Rede after it can no longer be stored as a Kurzintervention. A reading on a request to summon a minister is now refused, as a reading on any other procedural unit is. Before, it was accepted and cut the resumed Rede short. A stale entry, and a list with two entries for one unit, now stop the run with a message that names the real problem. No figure moves: the 9 sittings that carry readings parse byte-identically before and after, and no other sitting has one.

### Fixed

- **A Rede after a read Zwischenfrage stays a Rede.** The chair's grant of a Kurzintervention belongs to the unit it introduced. Before, a unit read as a Zwischenfrage or as own words passed that grant on, and the next ordinary Rede was stored as a Kurzintervention.
- **A reading on a summons request is refused.** On 21/43 a reading on Brandner's request to summon a minister was accepted, and Frömming's resumed Rede lost its continuation, dropping from 4,525 to 1,327 characters. The parser now recognises the request as procedural first and refuses the reading.
- **A stale reading names the owner mismatch.** An entry whose unit now belongs to another speaker stopped on whichever reading check the unit failed first. It now stops on the owner check, worded as for an entry without a reading.
- **An erase and a withhold entry for one unit are refused by name.** The file check already refused such a pair. A list handed straight to the parser stopped with a message saying the entry names no Rede; it now gets the file check's message.

## [0.48.36.0] - 2026-12-10

A build now stops when two cached reports in `data/` carry one DIP protocol id, and names both files. Before, it caught only two reports with one Dokumentnummer. Two sittings under one id went through, and the build kept whichever report sorted last, so one sitting could silently take the other's place. The facts command now refuses the same cases. A cached catalog or report that is not UTF-8 is now a warning that names the file, not a crash. No figure moves: a replay of the 806 held reports gives the same sitting list, the same entries and the same completeness facts as before.

### Fixed

- **Two reports under one protocol id stop the build.** The error names both files and both sittings, and its fix re-fetches both sittings, since nothing tells which report holds the wrong id. This also holds for an offline build without a catalog. A repeat is let through only when every sitting it involves is on the exclusion list, so an excluded copy that carries a kept sitting's id is refused too.
- **The facts command refuses a second report of a sitting or of an id.** It prints one line naming the files and says how to fix it.
- **A cache file that is not UTF-8 is named.** The offline loader warns about the catalog or report it could not read and goes on, as it already did for a file that is not valid JSON.
- **Each cached-input error ends with one period.** Before, most ended their fix without a period.

## [0.48.35.0] - 2026-12-10

Four more readers of protocol text now skip printed page numbers, as the stored speech text already does. These are the reader of speech kinds (Fragestunde turns and the speaker lines it reads), the search for called Drucksachen, the search for a first-edition notice and the text of the vote review sheet. Before, a page-number anchor inside a paragraph would have added its number to the words they match. No figure, stored text, id or export moves. A replay of the 806 held sittings gave identical parses, notices, chair texts and all 676 stored vote-link tallies.

### Fixed

- **Four text readers skip page numbers.** Each now reads printed text through the shared paragraph reader. The vote review sheet still joins text pieces with a space, so a tally printed across table cells stays readable. On the held files page anchors carry text only in the front matter, so no current sitting changes.
- **Deeply nested chair paragraphs no longer crash the vote-recommendation reader.** Copying a chair paragraph used to serialize it, which failed past about 1,000 nested elements, and failed on a paragraph followed by text in its parent. The copy now walks the tree without recursion and keeps nothing after the paragraph.

### Changed

- **The census of the Protokoll gap prints two counts the docs cite.** It names the speaker markers in zu-Protokoll Reden and how many lack a Redner-ID (4,044 and 0), and the page anchors in annex blocks and how many lack an id (4,609 and 0). Its table output is unchanged, byte for byte.
- **One message for a speaker marker without a Redner-ID.** Both places that refuse such a marker in a zu-Protokoll Rede now build the same message.

## [0.48.34.0] - 2026-12-10

The release script now tells the owner how to recover when a release cannot go ahead. It names the fix for a release tag left in the clone, a draft release left on GitHub, or a dry run whose rehearsal fails. It no longer waits at a password prompt or leaves private files behind. Every case refused before and still refuses, and nothing new is published. No figure, export or page moves.

### Fixed

- **A release tag in this clone with no published release names its fix.** With `--publish`, if origin holds the tag, the script asks the owner to check the release, then delete the tag or build a new version. If the tag exists only in this clone, the script names `git tag -d`. A dry run says it cannot tell a published release from a left-over tag and that `--publish` will name the fix. Before, every such tag got "releases are immutable, build a new version".
- **A draft release gets its own advice.** The script says to check the draft and delete it, then run the script again. It never says to publish a draft by hand, because a draft a timed-out run left may lack files and a hand-made one passed none of the checks. A release list from gh whose tag name is not text is refused with a clear message instead of a traceback.
- **Asking origin for its tags no longer waits at a password or passphrase prompt.** `git ls-remote` runs without a terminal and without the caller's `GIT_*` settings. If it fails, the message adds that an ssh key then needs ssh-agent and https a credential helper.
- **A dry run whose rehearsal fails still prints its other notes.** It prints the release header, a line pointing at the error, "nothing was published" and every other reason `--publish` would refuse. Then it exits 1 as before. A rehearsal directory that cannot be removed is named, not reported as removed. An existing release directory that cannot be read becomes a note instead of stopping the dry run.
- **An interrupted site build removes its private working copy.** A Ctrl-C while the build opens, fills or compares the new database now deletes the staged copy, which holds the full speech text. Before, it stayed in the private directory until the next run.

## [0.48.33.0] - 2026-12-10

A release now notices when a withheld unit is reclassified while it stays withheld for the same reason. Editing how a reviewed unit is read can turn it from something that would count as a Rede into a Beitrag, or back, and that moves who is counted as giving a first Rede. Until now the release notes, the build's summary and the correction check compared only the reason, so such a change passed with nothing said. The data export's format goes from 36 to 37: the release manifest now names, for each withheld unit, what it would be if accepted. No stored figure, table or id changes.

### Changed

- **The release manifest says what each withheld unit would be.** Each entry of `withheld_reden` in `datenstand.json` now carries `would_be` (for example `speech` or `beitrag`), the same value the exported `withheld_units` table holds. A release refuses a manifest whose entries lack it, and refuses one whose values differ from the exported rows.
- **A reclassified withheld unit is listed in the release notes.** `changes.json` has a new list, `withheld_would_be_changed`, with the previous value for each unit, and CHANGES.md shows a line such as `Einordnung geändert: 18/7 R1 (speech → beitrag)`. It is shown only where both releases name the value. It does not count toward the limit of newly withheld units a release may ship without confirmation, since no new text is held back. A unit whose reason turns to or from removal on request and whose classification also changes is listed in both places, and counted once.
- **The build's run summary and the correction check show it too.** A rebuild's summary lists each withheld unit whose classification changed, and `compare_store_values.py` lists it beside reason and word-count changes. A store from before schema 19, which has no such value, is still compared on reason and word count.

## [0.48.32.0] - 2026-12-10

The Wochenübersicht's Wochenpuls card now says, right under its figures, when a sitting of the shown week has a Protokoll file that stops early, so its Reden and Tagesordnungspunkte figures no longer read as the whole week. For KW 46/2026 it names 21/108, whose 37 Reden after the cut are missing. The compared week's note also says that its Tagesordnungspunkte after a cut are missing. The Reden-per-week chart can now be read without hovering. It is labelled as an image, and a collapsible table under it lists each week's Reden, the Reden DIP lists after a cut, and every sitting whose file stops early. No figure moves.

### Added

- **A table of the chart's values.** „Verlauf als Tabelle“ lists the plotted weeks, oldest first: the stored Reden, the Reden DIP lists after a cut („mindestens N“ where that count is a floor, „Anzahl offen“ where DIP has not counted them), and every sitting of the week whose file stops early. Keyboard and screen-reader users reach it, and so do touch screens, where nothing can be hovered. The chart is announced as an image that points to the table.

### Changed

- **The Wochenpuls card names the cut sittings its figures hold.** On a comparison by shared weekdays, it names only the shown week's sittings on those weekdays. When whole weeks are compared, or no weekday is shared, or there is no comparison week, it names every cut sitting of the week. The note's second sentence says the Tagesordnungspunkte called after the cut are missing too, without a count, since DIP's positions after a cut are not Tagesordnungspunkte.
- **The compared week's note names its missing Tagesordnungspunkte.** „… fehlen in den Vergleichswerten aus KW 45/2026“ is now followed by the same sentence about Tagesordnungspunkte after the cut.
- **The chart's bars no longer carry hover text.** Each week's values are now in the table.

## [0.48.31.0] - 2026-12-10

A unit the owner has read and listed with what it really is (a `reads_as` entry on a withheld or erased unit) now changes how the units around it are labelled, not only its own row. Before, the parser labelled the whole TOP from its own misreading first and applied the owner's reading afterwards, so a reply to a unit read as a Rede could still be stored as an Erwiderung. In a test that reads `ID216604700` in 21/66 as a Rede, the next unit, `ID216604800`, now stays a Rede rather than becoming an Erwiderung: that TOP's printed Reden go from 5 to 6 and its Erwiderungen from 1 to 0. No entry on the reviewed list changes a neighbour's label, so on the 806-sitting reference store no figure moves (61,104 Reden, 46,510 Beiträge, 99 withheld units), and the nine sittings with a reading parse exactly as before.

### Changed

- **A reading reaches its neighbours.** A unit read as a Kurzintervention needs its reply listed or read, a unit read as an Erwiderung is joined to the Rede it answers, and a unit read as an Erklärung leaves the reports that open a Befragung open. A unit read as a Zwischenfrage or as the Redner's own words is passed over like a remark from the chair, so it does not end or start a Rede.
- **Readings the parser cannot apply are refused before labelling.** A reading inside a Fragestunde, a reading other than an Erklärung inside a Befragung, and a reading on a chair, procedural or listed unit stop the run with the unit named. The check that an oath or an acceptance of election is not read as a speech now runs on every read unit.
- **A withheld unit is named by what it would be.** A Beitrag card whose parent unit is withheld and would not be a Rede calls it "Bezugseinheit" or "Enthaltende Einheit" rather than "Bezugsrede" or "Enthaltende Rede", and the line for cards without content counts its units with the right noun.
- **A reading may not name a unit by a parser-made id.** Withhold entries with a reading now refuse the same ids erase entries do, such as `A<n>:<m>`.

## [0.48.30.0] - 2026-12-10

The release check of the stored data judges three things more exactly. A sitting is no longer called possibly cut because DIP lists an unrelated entry without an id, the check that looks for DIP-typed Reden reads exactly the sittings the store holds, and a sitting stored under a malformed number is named for that cause. No stored figure, table or id changes, and none of the 806 stored sittings gives a different result.

### Fixed

- **An id-less Rede zu Protokoll no longer stops an unmarked sitting at the release check.** The check for sittings that look cut refused any DIP entry without an id, including a Rede zu Protokoll that it does not count. The online build never runs that check, so such a sitting was stored and then failed every release check. It now refuses only an id-less Rede it counts, and its message says how to fix it. The cut rule still refuses an id-less Rede zu Protokoll where it builds an entry from one.
- **The check for DIP-typed Reden reads only the sittings the store holds.** It read every cached report in the data folder, so a stray second copy of a report was counted (807 reports where 806 are held) and judged twice, with no message naming the copy. It now reads each stored sitting once, names a second copy, and leaves a report of a sitting the store does not hold unread.
- **A malformed stored number is named for what it is.** The check on the would-be class of withheld units said "stored under no Dokumentnummer" of every stored number that is not of the form `<WP>/<Nr>`, including a malformed one the store did read (such as `21/x`). It now compares the number with the sitting's protocol id and says which case it is.

### Changed

- **A test now fails if the DIP-typed check ignores an unreadable cached report.** Until now the check could stop failing on such a report with every test still green.

## [0.48.29.0] - 2026-12-09

The check that compares each stored unit's Kind with DIP's now also reaches units without a page and units whose page DIP prints differently, which it could not see before. Such a unit is compared with the Aktivitäten DIP lists for that person anywhere in the sitting, so a Rede that DIP types as an Erwiderung or Kurzintervention a page away is now named for review. Before, the check matched only the exact page and quadrant, which left whole sittings unchecked (20/80, 21/109, the last 61 units of 19/118, and the three sittings whose XML prints no page, 20/97, 20/210 and 19/161). On the 806-sitting reference store, 3,060 more units are compared and one more unit is named: 18/54 `ID1805401600` (Tauber), stored as a Rede at 4912B where DIP lists an Erwiderung at 4911B. A tagged export refuses it until the owner has read it and listed it. No page, Rede, Beitrag, Kind count or other figure moves.

### Changed

- **The DIP comparison reaches units without a page or on a page DIP prints otherwise.** A unit at whose place DIP lists no Aktivität of its person is paired, by name, with that person's Aktivitäten elsewhere in the sitting that no unit stands beside. Each Aktivität explains one unit, of the type the store keeps for it. A unit is named only where DIP's types leave it unexplained in some pairing and DIP gives that person a contradicting type, so the result does not depend on the order of the units. The row says where DIP lists the contradicting Aktivität. A Rede zu Protokoll takes part in the pairing but is never named, and a listed unit is never named. The comparison at the exact page and quadrant is unchanged, so the check names more units, never fewer.

## [0.48.28.0] - 2026-12-09

The parser now reads text out of a Plenarprotokoll by one set of rules kept in one place. They say how whitespace collapses, how printed paragraphs are joined and which page numbers are left out. Before, the same whitespace rule was written out in five places across four modules. No figure, stored text, id or export moves. A replay of the 806 held sittings left every stored byte and every cached report as it was.

### Changed

- **One whitespace rule for speech text and every stored key.** Collapsing spaces, non-breaking spaces and line breaks into single spaces now happens in one function. The cleaning of speech text, stable ids and stored keys all call it, and each keeps its own answer for an empty or missing value. Tests pin that rule against the old one for every Unicode character.
- **The paragraph and page-number readers moved with it.** Joining printed paragraphs, continuing a paragraph after a Zwischenruf, and skipping page-number anchors now sit beside the whitespace rule. A change to how stored text is shaped must still raise the parser's counting-rule version by hand.

## [0.48.27.0] - 2026-12-09

Nine Zwischenfragen that the protocol XML prints as their own Rede, with the Redner's answer and the rest of the Rede inside them, now count as Zwischenfragen rather than as withheld Reden. Each was read in the XML and added to the reviewed list. On a replay of all 806 sittings, the printed Reden of six sittings drop by one per swap: 18/127 95 → 94, 18/158 104 → 100, 18/159 53 → 52, 18/160 14 → 13, 19/18 57 → 56 and 21/106 83 → 82. Five of these now match DIP or come closer to it. 19/18 moves one below DIP's 57, because a Rede nested in another withheld unit still counts nowhere. Withheld units refused by the parser go from 85 to 76 and reviewed ones from 14 to 23. No stored Rede or Beitrag, Redeanteil, page count or fact value moves.

### Fixed

- **Nine swapped Zwischenfragen are read as Zwischenfragen.** These units are in 18/127, 18/158 (four), 18/159, 18/160, 19/18 and 21/106. Each is still withheld, now for the reason "reviewed" instead of a parser refusal, and would count as a Beitrag of kind Zwischenfrage, not as a Rede. Withheld units that would be a Rede go from 77 to 68, and those that would be a Beitrag from 20 to 29.
- **The seven affected TOPs name the units as reviewed.** Their line on withheld units now speaks of units rather than Reden and says they are on the reviewed list. Bill pages that show these TOPs change with them.

## [0.48.26.0] - 2026-12-09

The data dictionary, and the DATA.md that prints it, no longer call every withheld unit a Rede. A withheld unit can be a Beitrag, and one removed on request has its text removed, not its Rede deleted. The export format moves to 36. No table, column, id or figure moves.

### Changed

- The meanings of `withheld_units` and `withheld_turns`, their column meanings and the Daten caption of `withheld_turns` now say "Einheit" (mostly a Rede, also a Beitrag) instead of "Rede". For a unit removed on request they say the text is removed, not that the Rede is deleted.
- `contributions.parent_rede_id` now says it may name a withheld unit, mostly a Rede.
- Two places still say Rede for every unit, the "Zurückgehaltene Rede" definition of the withheld share in DATA.md and two refusal reasons of `withheld_units.reason`.

## [0.48.25.2] - 2026-12-09

Three reviewed reasons that said "DIP lists no such turn at its place" now name the Aktivität DIP does list for that person and Kind, with its page. The three are in sittings 19/32, 19/161 and 20/80. Only the reason texts change; no figure, Kind, schema or export format moves.

### Fixed

- **Three reviewed reasons no longer say DIP lists nothing.** 19/32 (von der Leyen, Erwiderung) names DIP's Erwiderung 1196820 at p. 3039A. 19/161 (Gottschalk, Kurzintervention) names Kurzintervention 1415902 at p. 20061A. 20/80 (Hilse, Erklärung) names Erklärung zur Aussprache (§ 30) 1626572 at p. 9626D. Where the stored unit's page differs from DIP's, the reason says so.

## [0.48.25.1] - 2026-12-09

A backfill now says when it is holding back a sitting whose Protokoll file DIP lists as changed, even if a vote gap also keeps that sitting out. Before, the operator saw only the vote line and could not tell the run had skipped the changed file. No figure moves.

### Changed

- **The backfill names a held-back changed Protokoll that also has a vote gap.** The "not fetching ... cut sitting(s) again yet" line now counts these sittings too, once each and in document-number order, within `--protocol-wahlperiode`. The vote sittings stay out of the cut, withheld and times lines.

## [0.48.25.0] - 2026-12-08

The data export now licenses why a unit or Beitrag is withheld, and the Kind of a Beitrag removed on request, as the project's own work. These columns hold only the project's codes, a fixed formula or the parser's Kind, so before they were wrongly listed as partly taken from the source. The Daten page also no longer calls every withheld or erased unit a Rede, since some are Beiträge. The export format moves to 35. No table, column, id or figure moves.

### Changed

- **Withheld reasons are licensed as the project's own work.** `withheld_units.reason` and the `reason` and `reason_detail` of `withheld_contributions` move to the `eigene-auswertung` licence layer. `withheld_units.reason_detail` stays on the mixed layer, because a parser refusal can quote source text.
- **The Kind of a Beitrag removed on request is labelled derived.** `withheld_contributions.kind` is tagged `derived` (it was `dip`) and licensed as `eigene-auswertung`, as `contributions.kind` and `unprinted_contributions.kind` already are.
- **The Daten caption of `withheld_units` says a withheld or erased unit may be a Beitrag.** Before, it called every erased unit a Rede.

## [0.48.24.0] - 2026-12-08

The store gate that runs before a data release now names a damaged or duplicated cached report and the sitting it belongs to. Before, it stopped with a traceback or judged both copies. A build now refuses a second report of one sitting instead of keeping whichever file sorts last. On the 806-sitting reference store replayed with this change, every gate check passes, with no problem in checks 7, 8 and 10 over 806 reports and 99 withheld units. No figure, schema or export format moves.

### Changed

- **A build stops on a second cached report of one sitting.** A stray copy such as `plenarprotokoll-20-1 copy.json` beside the report used to be loaded too, and the file that sorted last was persisted and written over the report. The build now stops, names both files and says to keep one. Strict and lenient loads both refuse the copy, whichever file sorts first. A copy of a sitting on the exclusion list is left alone. An online run judges this by its own list, which is the record plus `--exclude-document-number` and minus `--include-document-number`.
- **Cut rule 3 refuses a DIP Rede without an id.** Rule 3 compares DIP's Reden with the printed ones to spot a Protokoll that looks cut. It used to count a Rede without an id once for each time DIP listed it, so repeats across result pages could raise a false "looks cut" problem. Only its id identifies a DIP Rede, so the gate now names the sitting instead. No held report has such a Rede, so rule 3's results are unchanged.

### Fixed

- **The gate names a cached report it cannot read.** A report that is not valid JSON, not UTF-8 or not a JSON object, or whose `protocol` is not an object, is named as a problem of checks 7, 8 and 10, and check 7 fails on it. Before, the gate stopped with a traceback.
- **The gate names a cached Protokoll XML it cannot parse.** Check 8 names the sitting and the file, where it used to stop with a traceback.
- **A `<zitat>` the parser cannot read gets its fix everywhere.** An online build that refuses a sitting for a `<zitat>` shape now prints the same fix as the offline replay, and check 8 of the gate names the refusal with that fix. The fix counts every `<zitat>` element in document order, including an empty one and one with attributes, but not a commented-out one.
- **Check 10 says when it judged nothing.** If it reads no cached report for a sitting of the store, it fails and says so. It lists sittings in their order (18/9 before 18/10). A sitting stored without a Dokumentnummer is reported for that cause, not as a sitting whose report is missing.
- **Two error lines no longer end in "..".** The `[repersist]` and `[persist]` errors of a build ended a fix that already had a period with a second one. They now end every fix with exactly one.

## [0.48.23.0] - 2026-12-08

A `--repersist` now replaces a store whose table or index definitions differ from the rebuild's, even when every row is the same. Before, such a store was kept, so a store built before 2026-12-07 kept running without the CHECK that holds `withheld_units.would_be` to its allowed values. No figure, stored id or export changes. The rule decides only whether the store file is swapped.

### Fixed

- **A store missing a CHECK or an index is replaced on the next `--repersist`.** The comparison that decides whether to keep the old store now also compares the definition of every table, index and trigger, not only the rows.
- **A store an older build changed with `ALTER TABLE` is replaced once, then kept.** Every rebuild writes the same definitions, so a store is not replaced again on each later run.

## [0.48.22.0] - 2026-12-08

The release script now refuses a draft data release and a stalled origin instead of misreading the first or hanging on the second. A dry run that cannot check the previous release still rehearses the release directory. A build's run summary no longer leaves a staged store behind when it fails, and a first build no longer prints a withheld-cap line. No figure, stored value or export changes. Only the release script and the build's summary on stderr changed.

### Fixed

- **`--publish` refuses a draft data release.** A `gh release create` that times out can leave a draft `data-*` release. Before, the next `--publish` either said the release already exists or took the draft for the latest published release and refused the right `--previous-manifest`. It now names the draft and says how to delete it with its tag.
- **A stalled origin no longer hangs a release.** Each `git ls-remote` to origin now has a 120-second limit, as gh's calls already had. A dry run with `--previous-manifest`, or a `--publish`, now refuses with "git ls-remote did not answer within 120 s" instead of waiting forever. Output that is not UTF-8 is read with replacement characters.
- **A failing run summary removes the staged store.** If computing or printing the build's withheld-units summary fails, the build stops, keeps the old store and deletes the staged copy, which holds the full speech text. Before, that copy stayed on disk.
- **A first build prints no withheld-cap line.** With no previous store, the summary still lists what the build withholds, but it no longer claims those units count toward a cap against a store that never existed.

### Changed

- **The advice for a leftover tag says to check before deleting.** When a `data-*` tag on origin has no published release, the refusal first names `gh release view <tag>`, because a release deleted on purpose leaves its tag too. It then names `gh release delete <tag> --cleanup-tag`, `git push origin :refs/tags/<tag>` and `git tag -d <tag>`.
- **A dry run that cannot check the previous release rehearses the release directory.** It builds the directory in a throwaway folder under `--output-dir` and removes it, so a staging problem, the CHANGES.md render and the checksums are checked as `--publish` checks them. It also notes an existing `data-<version>/` that differs from the rehearsal, and leaves that directory untouched.

## [0.48.21.0] - 2026-12-08

Reading a speaker's name now handles brackets inside brackets, and a chair label with a colon after the role word („Vizepräsidentin: Petra Pau“) counts as the chair's own label. A name with a very long run of unclosed brackets no longer slows a build down. No figure, stored row or export changes. All 806 held Protokolle parse the same as before, apart from the reviewed-list digest of 19/161 and 20/210.

### Fixed

- **A bracket inside a bracket goes with its outer one.** „Volker Beck (Köln (Nord), Wahlkreis)“ now reads as Beck. Before, the inner bracket was dropped on its own and „(Köln“ was taken for the surname, so a wrongly keyed reviewed entry on such a label could pass the check that should stop it. No held name nests brackets.
- **A chair label with a colon after the role word is recognised as the chair's.** „Vizepräsidentin: Petra Pau“ is now read as Petra Pau, both when the build compares a reviewed entry with the chair's own label and when it lists who chaired the sitting. A reviewed entry wrongly keyed on such a label now stops the build. No held label prints this form.
- **A very long run of unclosed brackets in a name takes milliseconds.** 200,000 unclosed „(“ in a name or chair label took 8 to 17 seconds to read; they now take a few hundredths of a second.

### Changed

- **The refusal for a reply by a delegate who already gave a Rede says that it stops the whole build.** It used to advise leaving the sitting refused, but this refusal stops the run, not one sitting. It now says that no reviewed entry can record such a reply yet.
- **Three reviewed entries give DIP's own listing as their reason.** The Erwiderung of Emmi Zeulner in 19/161, the Erklärung nach § 30 of Martin Hess and the Erwiderung of Sebastian Fiedler in 20/210 now cite the DIP Aktivität and page that list them. They used to say DIP lists nothing. Their kinds and counts stay as they were.

## [0.48.20.0] - 2026-12-08

The Dossier no longer calls a withheld Zwischenfrage, or a Redner's withheld own words, a Rede. In 19 TOPs of 12 sittings the line listing the withheld units held 20 units that would be Beiträge and 2 that are a Redner's own words, and it counted all of them as „Reden“. That line and the note under an empty speech list now say „Einheit“ / „Einheiten“ wherever one of the units would not be a Rede. The build also refuses three more kinds of mistaken entry in the reviewed corrections list. No stored figure moves, because the 806 held Protokolle parse to the same output as before.

### Changed

- **Withheld units that are not Reden are no longer counted as Reden.** A TOP's „Zurückgehalten“ line says „Rede“ or „Reden“ only when every unit on it would be a Rede, and „Einheit“ or „Einheiten“ otherwise. The note „Keine gezählten Reden; zurückgehaltene … siehe oben“ follows the same rule.
- **The release changelog calls an erased unit that moved lists „entfernte Einheit“.** A key that left the erased Beiträge and is now listed with the withheld Reden reads „jetzt als entfernte Einheit geführt“, because that list also holds units read as a Beitrag kind.

### Fixed

- **A correction that reads a withheld unit as a Zwischenfrage needs both speakers to be known.** Without nested turns, the reading passes only when the unit's own speaker and the speaker of the Rede before it both have an identity and differ. Before, a missing identity on either side counted as "another speaker", so the reading passed whoever spoke before.
- **A correction cannot change the kind of a unit another entry already sets.** A withhold or erase entry may no longer give `reads_as` for a unit that a unit-kind entry lists; the unit-kind entry decides what the unit is.
- **An erase entry for an annex block cannot carry a reading.** An `A<n>` key names an annex block, never a Rede, so `reads_as` on it is refused when the list is checked, instead of later in the parse.

## [0.48.19.0] - 2026-12-08

A Beitrag card on the Dossier page now carries the id its row has in the store, so a link to it reads `#contribution-v1-…` where it used to read `#contribution-contribution-v1-…`. A „Bezugsrede“ link to a withheld Rede now stops 16px below the top of the window instead of on the edge. No figure, stored id or export changes, since every id in the reference store recomputes to the stored one.

### Changed

- **A Beitrag card's anchor is its stored `contributions.id`.** Before, the page added a second `contribution-` in front of it, so no stored id was a card on the page (0 of 8 on the 18/8 Dossier; now 8 of 8). The links from an Abgeordnete page and from a card's „Enthaltender Beitrag“ link use the new anchor.
- **A „Bezugsrede“ or „Enthaltender Beitrag“ link to a withheld name leaves a margin above it.** Clicking one used to put the name flush against the top of the window. It now lands 16px below, at 1280px and at 375px wide.
- **A card finds its parent Rede or Beitrag by the store's key rule.** Keys that differ only in spaces or non-breaking spaces still match, and a card whose parent key is blank links to nothing instead of to a withheld row with a blank key. No held Protokoll has such a key, so no current link moves.
- **Page and store ids follow the store's whitespace rule.** The Rede, Beitrag, withheld-unit, withheld-turn, unprinted-Beitrag and synthetic Rede ids now read their protocol id through it, and all but the unprinted-Beitrag id read their Rede or parser key through it too. A Beitrag whose rede id is only whitespace is keyed by its position, as the store already keyed it.

## [0.48.18.0] - 2026-12-07

A Kurzintervention or Erwiderung whose Rede is withheld now links to that Rede on the Dossier page. Before, its card showed no „Bezugsrede“ link and did not say that the Rede exists but is withheld. Eleven cards gain the link, six Kurzinterventionen and five Erwiderungen in 18/8, 18/82, 18/124, 18/210, 18/219 and 19/18. No figure, stored id or export changes.

### Added

- **A Kurzintervention or Erwiderung links to the Rede it answers when that Rede is withheld.** The card reads „Bezugsrede (zurückgehalten)“, or „Bezugsrede (Text auf Verlangen entfernt)“ when the Rede's text was removed on request. The link goes to the speaker's name on the line that lists the TOP's withheld Reden, which gives the reason.
- **Each name on the withheld-Reden line of a TOP has its own anchor.** The anchor is the id of the Rede's row in `withheld_units`.

### Changed

- **The anchor of a Beitrag removed on request is its `withheld_contributions` id.** Before, the page added a second `withheld-` in front of it.
- **Page anchors for withheld units match their stored row ids for every key.** A key holding a non-breaking space or a run of spaces used to give the page a different id than the stored row. Every stored id stays as it was.

## [0.48.17.0] - 2026-12-07

A build that stops on an unidentified speaker in a Rede zu Protokoll now says so plainly, and very deeply nested Protokoll markup no longer crashes the reader of a paragraph's text. No stored figure moves, because the 806 held Protokolle produce the same text as before.

### Fixed

- **A speaker marker that names nobody is reported as such.** When every speaker marker in a Rede zu Protokoll lacks the element that carries the Redner-ID, the build now stops with "holds a speaker marker without a Redner-ID", the fault to look for in the XML. Before, it said "holds no speaker marker", which sent a reader looking for a marker that is there. The build stops in both cases, as before.
- **Deeply nested markup no longer crashes the text reader.** Reading a paragraph's printed text used to fail with a `RecursionError` on elements nested about 1,000 levels deep. It now reads any depth and gives the same text as before. The deepest element in the held Protokolle is 11 levels down, so no current sitting reached the crash.

## [0.48.16.0] - 2026-12-07

The store gate that runs before a data release now checks that each withheld unit's `would_be` in the store is the reading its replayed report holds. Two edge cases of the check for cut Protokolle no longer stop the gate with a traceback, and it names them instead. On the 806-sitting reference store replayed with this change, the cut-Protokoll check reports no problems over its 33 cut sittings, and the new check none over the 99 withheld units. No figure, schema or export format moves, since the gate only reads.

### Added

- **The store gate checks each withheld unit's `would_be` (check 10).** Every `withheld_units.would_be` must be the one in its sitting's replayed report, per sitting and Rede id, in both directions, and every sitting with withheld units must have a report. A persist step that writes another reading, drops a unit or keeps a stale one fails the gate. A parse that reads a unit wrong is not caught, because the report holds the same reading.

### Fixed

- **The cut-Protokoll check names a Protokoll whose parse refuses an unknown speaker role** instead of stopping the gate with a traceback.
- **A stored sitting number not of the form `<WP>/<Nr>` is named as a gate problem** instead of crashing the sort of the cut sittings. Well-formed numbers still sort by Wahlperiode and number (20/9 before 20/10).
- **The cut-Protokoll check matches a report to its sitting by the cleaned Dokumentnummer, as the store holds it,** so a report printing its number with stray spaces is read rather than reported as missing.

## [0.48.15.0] - 2026-12-07

An offline rebuild now refuses a damaged Beitrag removed on request before it writes anything. Before, such a row in a cached report failed mid-render with a bare error, after earlier reports' pages and JSON were already rewritten. No figure moves: every report the current parser writes holds only good rows.

### Fixed

- **An offline rebuild checks the Beiträge removed on request before writing.** A row with no sequence, Kind or id, a Kind the project does not know, or a reason other than "removed on request" stops the build with an error naming the report. The Dossier prints every such row under „Auf Verlangen entfernt“, so a row with another reason would have claimed a removal that did not happen.

## [0.48.14.0] - 2026-12-07

The build store now refuses a withheld unit whose `would_be` is not one of its six known values, and the data download labels why a unit is withheld as the project's own text, not as DIP data. No figure moves: the *Erste Reden* metric runs the same SQL as before (same `sql_sha256`), so every first-Rede row and weekly value stays as it was.

### Changed

- **A withheld unit with an unknown `would_be` stops the build.** The store holds `withheld_units.would_be` to `speech`, `beitrag`, `zu_protokoll`, `procedural`, `unreviewed` and `own_words`. The parser and the reviewed list already produce only these values; the store's check is a second guard, because *Erste Reden* would read any other value as no earlier Rede and could post a debut the withheld unit precedes. A store built before this release keeps working without the check until the next schema change rebuilds it.
- **The download labels `reason` and `reason_detail` of `withheld_units` and `withheld_contributions` as derived.** They hold the project's codes and messages: the parser's refusal, or the reviewer's note on the reviewed list. Before, the manifest tagged them as DIP data. Export format 34; no table, column or id changes.

## [0.48.13.0] - 2026-12-06

Each withheld unit in the data download now says what it would be if accepted, and the stored *Erste Reden* metric no longer takes a withheld Beitrag for a speaker's first Rede. Two first Reden that such a Beitrag hid count again: Friedrich Straetmanns (19/14, week 2018-W08) and Volker Münz (19/26, week 2018-W16). Over all 806 sittings the metric now has 1,568 first-Rede rows, up from 1,566. No stored weekly value changes (0 of 1,944): both weeks stay incomplete, because a withheld unit of any kind leaves its sitting incomplete.

### Added

- **`withheld_units.would_be` says what each withheld unit would be:** `speech` (a Rede), `beitrag`, `zu_protokoll` (a Rede zu Protokoll), `procedural`, `own_words` (the rest of a Rede counted where it begins) or `unreviewed`. It is the parser's reading, or the reviewed list's `reads_as` for a unit on that list, so the download labels it as the project's own reading. Today the 99 withheld units are 77 Reden, 20 Beiträge and 2 rests of other Reden. Export format 33.

### Changed

- **The *Erste Reden* metric counts a withheld unit as an earlier Rede only when it would be a Rede or is not yet reviewed.** A withheld Beitrag, Rede zu Protokoll, procedural unit or rest of another Rede no longer hides a speaker's first Rede.
- **The build store is schema 19.** A schema 18 store is refused with the instruction to rebuild it with `--offline --repersist`.

## [0.48.12.0] - 2026-12-06

Removing a unit's text on request no longer changes how it counts, and a reviewed reading that does not fit the Protokoll now stops the build. Before, the `erase` entry that replaces a `withhold` entry dropped that entry's reading (`reads_as`), so an erased Zwischenfrage in 18/158 would have counted as a printed Rede again. A reading was also taken on trust, so one put on the wrong unit removed a Rede from the counts with nothing raised. All 14 reviewed readings pass the new check, and parsing the 806 held XML files gives identical output, so no figure, schema or export format moves. No erasure has been made yet.

### Added

- **An `erase` entry can keep the reading of the `withhold` entry it replaces.** On a key that names a Rede of a TOP (a `<rede>` id, a split part, an `N<n>` or `M<n>` Rede) it may carry `reads_as`. The erased unit is then held in `withheld_units` with that reading, whatever its label says, under the same guards as a `withhold` entry. A reading on a nested, annex or Fragestunde turn, or on an Ansprache, is refused. The refusal for an `erase` entry beside a `withhold` entry now says to move the `reads_as` onto the `erase` entry.

### Changed

- **A `zwischenfrage` or `own_words` reading is checked against the file.** An `own_words` reading needs the Rede before it in the TOP to be by the same speaker. A `zwischenfrage` reading needs its first nested turn to be by the Redner of the Rede before it, or, with no nested turn, a Rede before it by another speaker. Any other reading stops the build and names the Rede before it.
- **A reading on a presidium `<rede>` that a presidium entry has reviewed is refused,** since its kind comes from the presidium entry.
- **A reading the parser does not know, or an empty one, stops with a clear error** in a list handed to the parser too, not with a bare `KeyError`.

## [0.48.11.0] - 2026-12-06

A build and a data release now say the same thing about units withheld or removed on request, and the release script no longer hangs or crashes on a GitHub call. The build's closing summary names the removed Beiträge and the reason changes that CHANGES.md lists, and counts what the withheld cap would count. The export refuses a store where a withheld Rede is still stored as counted, or a removed Beitrag is still stored as a Rede. No figure moves: the reference store holds no such row.

### Added

- **The export refuses a store that counts a withheld Rede.** A Rede withheld for any reason that is also stored as a Rede or Beitrag of its sitting, or that holds a nested Beitrag, stops the distribution copy, as the store gate already did. A Beitrag removed on request that is also stored as a Rede stops it too, beside the existing check against the Beiträge.
- **The build's summary names removed Beiträge and reason changes.** After a rebuild it lists the Beiträge newly removed on request and those no longer listed, the withheld Reden whose reason turned to or from "removed", and where a key went when it moved between the Reden and the Beiträge. One closing line says how many of these the withheld cap would count against the store the build replaced.

### Changed

- **The cap refusal says what to check for each key.** A release over the withheld cap now names three groups: units withheld or removed, keys no longer listed as removed but now withheld for another reason (their text ships in `withheld_units`, so read it), and keys no longer listed as removed under that key (renumbered, sitting left the export, or the request withdrawn).
- **CHANGES.md speaks of the key when a withheld Rede leaves the list:** "unter diesem Schlüssel nicht mehr zurückgehalten", since the Rede may still be withheld under a renumbered key or its sitting may have left the export.
- **A dry run that cannot check `--previous-manifest` builds no release directory.** It prints the version, tag and every refusal `--publish` would meet, but no directory built from an unchecked file blocks the later `--publish` in the same output directory.

### Fixed

- **Every `gh` call the release script makes has a time limit and reads any output encoding.** A stalled network refuses after 120 seconds (an hour for the upload) instead of hanging, and output that is not UTF-8 no longer ends the run with a traceback.
- **A release tag left on GitHub without its release now names its fix.** When the latest tag has no release, the refusal says how to delete the tag and run again.

## [0.48.10.0] - 2026-12-06

A Sitzung's Dossier page now says when a Beitrag was removed on request. Before, a Kurzintervention, Frage or Ansprache whose text was removed on request was missing from the page with no trace. The page now names its speaker and kind, without the text, in its TOP or in the section for Beiträge without a TOP. No such removal has been made yet, so no page shows the new line today. No figure, schema or export format moves.

### Added

- **The Dossier names a Beitrag removed on request.** A TOP prints "Auf Verlangen entfernt, nicht mitgezählt (N Beitrag/Beiträge)", then each speaker with Fraktion and kind, in Protokoll order, and points at `withheld_contributions` for the reason. The text is printed nowhere. A TOP whose only Beitrag was removed says "Keine Reden; weitere Beiträge siehe oben" instead of "Keine Reden im XML".
- **A turn inside a removed Beitrag links to that Beitrag's name.** For example, an answer in a Befragung whose question was removed shows "Enthaltender Beitrag (Text auf Verlangen entfernt)".

### Changed

- **The section for Beiträge without a TOP is now headed "Beiträge ohne gesicherte TOP-Zuordnung"** instead of "Schriftliche Beiträge ohne gesicherte TOP-Zuordnung". It also opens when its only Beitrag was removed on request.
- **The withheld-Reden line prints a doubled name once,** as the speech cards do: "SvenjaSvenja SchulzeSchulze" now reads "Svenja Schulze".

## [0.48.9.0] - 2026-12-04

A follow-up data release can no longer be built against a wrong copy of the previous release's manifest. The release script downloads the `datenstand.json` the latest release published and compares it byte for byte with the file given as `--previous-manifest`. Before, a local copy with the right tag that left out a withheld or erased Rede was accepted, so the release notes and the withheld-unit cap counted against the wrong file. No figure, schema or export format moves, and no release has been published yet.

### Changed

- **`--previous-manifest` must be the exact file the latest release published.** Every run, a dry run included, refuses a file whose SHA-256 differs from that release's `datenstand.json`, a re-formatted copy of the same JSON too. The refusal names the `gh release download` command that fetches the right file. The check runs before the withheld cap, so a wrong file is refused for what it is and the operator is not asked to confirm units the published release already withheld.
- **`--publish` refuses when the published manifest cannot be fetched** (offline, gh missing or not logged in). A dry run prints the same reason as `--publish would refuse` and goes on.

## [0.48.8.0] - 2026-12-04

A Rede withheld by the reviewed list now counts as what it is, not as the parser misread it. Ten withheld units were counted as printed Reden although they are not. They are seven Zwischenfragen the 18/158 file prints as a `<rede>` of the asker, the rest of two stored Reden printed after one in 18/158, and Katja Keul's Zwischenfrage in 19/25. The Reden each file prints, which the cut rule compares with DIP, go from 113 to 104 in 18/158 (DIP 99) and from 13 to 12 in 19/25 (DIP 11). No stored row, cut mark, Kind warning or Fakt moves, and the schema and export format stay as they are. A store built before this needs `--offline --repersist`, because the reviewed entries of 18/2, 18/83, 18/158, 19/18 and 19/25 changed.

### Fixed

- **A withheld unit counts by its reviewed reading.** A `withhold` entry in `scripts/reviewed_units.json` may state what the unit is (`reads_as`: a Rede, a Zwischenfrage, the rest of a Rede printed apart, or one of the unit kinds), and the cut rule and the Kind counts read that instead of the parser's label. All 14 entries state it. A reading is refused on a procedural or not yet reviewed presidium unit, and in a Befragung for anything but an Erklärung.
- **The rest of a Rede printed as another unit counts as nothing of its own**, since that Rede is counted where it begins.
- **A withheld unit whose label has no status stops the build** instead of passing an unknown status on to the cut rule.

## [0.48.7.0] - 2026-12-03

When an offline replay stops on a block quote the parser cannot read, the error now says what to do. Before, it said the cached file was not the Plenarprotokoll XML, which pointed at a damaged download although the file is intact and a new download would be refused again. No stored sitting has such a quote, and parsing the 806 held XML files gives identical output before and after, so no figure, table or export format moves.

### Fixed

- **The error gives a fix that can work:** compare the quote with the printed Protokoll, then change how the parser reads that shape, or fetch the sitting again once the Bundestag serves a corrected file.
- **The error says which quote it means,** by its position among the quotes in the sitting's XML. The words it prints alone can end before the quote, or be empty.

## [0.48.6.0] - 2026-12-03

Handling a person's request to remove their words is now harder to get wrong. The data export refuses to write when a Beitrag that was erased is also stored in `contributions`, and the release check, its change list and the build summary say more exactly what happened to each withheld or erased unit. No figure, column, schema or export format moves, and the reviewed list holds no `erase` entry today.

### Changed

- **The release limit counts each unit once.** A Sitzung and key that moves between the withheld Reden and the erased Beiträge now counts once toward the limit of two and is named once for `--confirm-withheld`.
- **The refusal sorts the units to confirm into two groups.** Keys that are no longer listed as erased stand apart, with the advice to check that the `erase` entry was withdrawn on purpose.
- **`CHANGES.md` says what happened to a key that left a list.** A released Rede shows the reason it had. A unit now listed as erased in the other list says so. Any other erased key reads `unter diesem Schlüssel nicht mehr als entfernt geführt`, which does not say that its text is back.
- **The build summary explains each Rede that leaves `withheld_units`.** It gives the speaker, reason and detail the Rede had. When one was erased, it adds that a release may need `--confirm-withheld`.

### Fixed

- **An erased Beitrag that is also stored in `contributions` stops the export.** Before, only the store gate checked this, and the export does not run the gate. The build is not known to write such a store.

## [0.48.5.0] - 2026-12-03

The Wochenvergleich on the Puls page now says where a week's Protokoll file ends early, beyond the shown and the compared week. The Wochenpuls sparkline marks each plotted week that holds a cut sitting, and the Debattenprofil card names the cut sittings of both weeks it compares. No figure moves: on the reference store all 12 plotted weekly Reden counts are the same as before, 9 of those weeks hold a cut sitting, and DIP lists 394 Reden after those cuts.

### Added

- **A dashed cap on a cut week's sparkline bar,** as tall as the Reden DIP lists after the cut, on the same scale as the bars. Where DIP lists none after the cut but the count is open (DIP has not indexed the sitting, or holds Reden it cannot place), the bar gets a dashed outline instead; where it lists some and the count is a floor, the bar's title says „mindestens“. Hovering a bar says how many Reden are missing and which Protokoll file ends early.
- **One sentence under the sparkline** names the cut sittings of every plotted week and the Reden missing from the line, with a legend for the marks it draws.
- **The Debattenprofil card names the cut sittings of both weeks.** Tagesordnungspunkte called after the cut are missing from its counts, and the card now says so.

## [0.48.4.0] - 2026-11-30

A reviewed entry aimed at the presiding officer's own words is now stopped also where the Protokoll prints that officer's name in a second way. No figure, table, column or id moves, and all 806 stored sittings parse the same before and after.

### Fixed

- **The check on the chair's own label compares surnames.** A reviewed entry can name a speaker under a presidium label only where someone else is chairing. The build compared the two printed names, so a split word, an added title, text after a colon or a missing last letter made one chair look like two people, and a wrongly keyed entry passed. At 73 label positions in 25 sittings such an entry now stops the run. No position that stopped the run before lets it through now, and the one shipped entry of this kind (20/196) still applies. A name misspelled in any other way is still not caught.
- **The refusal of a delegated reply says that it is one.** Where another member answers a Kurzintervention for the main speaker and no reviewed entry says what the answer is, the message no longer says that the main speaker answers. Where that member already holds a Rede under the same agenda item, it no longer advises recording the answer as an Erwiderung, which would have made that earlier Rede the parent of the answer and of the Kurzintervention.

## [0.48.1.0] - 2026-11-30

The site, the data and the citation now carry the project's name, open-parlament. Page titles, headings, the footer, the weekly feed and the facts card say open-parlament; the SQLite download is `open-parlament-<tag>.sqlite.gz`; and the CC BY attribution reads „open-parlament, Adrian Luca Veh“ in `LICENSE-DATA.md`, the codebook's licence layers and on the Quellen page. No figure, table, column or id moves. A replay of the 806 stored sittings keeps every count, all 1,944 Fakten and the schema hash, and the exported CSVs are byte for byte the same. Export format 31 → 32, because the asset name, the licence string and the codebook's citation line change.

### Changed

- **The project is called open-parlament everywhere a reader meets it:** page titles and headings, the header line, the footer, the Abstimmungen and Quellen texts, the weekly feed's title and the Fakt card.
- **The download is `open-parlament-<tag>.sqlite.gz`,** and the Python recipe on the Daten page saves it as `open-parlament.sqlite`.
- **Cite the dataset as open-parlament.** The codebook's „Diesen Export zitieren“ line starts with the name, without the old working-title note, and the methods text says what to cite. `CITATION.cff` names the author with ORCID and the repository `LucaAlv/open-parlament`.
- **The attribution is „open-parlament, Adrian Luca Veh“** in the data licence, the four CC BY layers of the codebook and the Quellen page; a test keeps the three equal.
- **The theme and summary settings are stored under new names** (`open-parlament-theme`, `open-parlament-ai-summaries-v1`), and the Datenschutz page lists those. A setting saved under the old name is not read.
- **The abgeordnetenwatch requests identify as `open-parlament/1.0`.**

## [0.48.0.0] - 2026-11-29

Every script, module, environment variable, output folder and the build store now carry brand-free names, the first step of renaming the project to open-parlament. The build runs as `scripts/build_site.py`, the store is `data/open-parlament.sqlite`, the default output folder is `.context/site`, and the variables are `OPEN_PARLAMENT_*`. No figure, table, column or id moves; export format 30 → 31, because the codebook names the renamed modules. An existing store has to be moved once before the next build, or the build starts an empty one.

### Changed

- **The scripts have brand-free names:** `build_site.py`, `persist_store.py`, `render_html.py`, `publish_release.py` and `.sh`, `preview_site.sh`. The architecture diagram is `docs/architecture.html`.
- **The environment variables start with `OPEN_PARLAMENT_`**, and the preview script's with `OPEN_PARLAMENT_PREVIEW_`. A variable still set under its old name is ignored.
- **The build store is `data/open-parlament.sqlite`, defined once** for the build, the store gate, the comparisons and the demo, so they cannot name different files.
- **The default output folder is `.context/site`** (`.context/demo` for the demo). Move an existing `.context/dip-pulse-site`, its private folder and its store before the next build; the Raspberry Pi runbook has a guarded one-time block for the Pi.
- **The codebook names the renamed modules** (export format 31). The release asset, the download recipe, the project name on the site and the attribution keep the old name until the next step of the rename.

A data release that brings an erased Rede's words back now has to be confirmed. When an `erase` entry for a Rede is removed, its text returns to the export, so publish counts that Rede against the cap of two, as it already did for a released erased Beitrag, and past the cap refuses until the Rede is named with `--confirm-withheld`. A released Rede withheld for any other reason still does not count. No figure, schema or export format moves.

### Changed

- **Lifting an erasure on a Rede needs the same confirmation as erasing one.** A release that releases an erased Rede counts it with every newly withheld Rede, every change to or from `erased` and every erased Beitrag added or released; past two, each one must be named with `--confirm-withheld`. The option's help now lists all of these.

## [0.47.0.0] - 2026-11-29

A person who asks for their words to be removed under Art. 17 or Art. 21 DSGVO can now have them removed from the dataset and the site, while what they did stays counted. One `erase` entry in the reviewed list, naming the unit, the speaker and the case number, takes a Rede, a split part, a Zwischenfrage, a Kurzintervention or Erwiderung, a Befragung or Fragestunde turn, a written Rede or a guest's Ansprache out of every count with reason `erased` and keeps no copy of its words in the report, the store, any CSV, DATA.md, any page or the release notes. Speaker, page, paragraph, character and word counts stay. A turn inside a Rede that is already withheld cannot be erased on its own yet; the whole Rede is erased then. The shipped list holds no `erase` entry, so on the 806 replayed sittings no stored figure moves: Reden, Beiträge per kind, withheld units (99) and all 1,944 Fakten are unchanged. Ten Protokoll pages lose a false notice that the XML counts one or two Kurzinterventionen or Erwiderungen fewer than DIP, because a withheld Kurzintervention is now counted as printed: 18/11, 18/21, 18/42, 18/88, 18/110, 19/12, 19/14, 19/20, 19/102 and 19/189. Schema 17 → 18, export format 29 → 30 and speech rule 19 → 20, so every cached report reads as stale until one `--offline --repersist`.

### Added

- **Erase a unit's text on request.** The new `erase` entry kind in `scripts/reviewed_units.json` names a unit by its parser key, the speaker's Redner-ID (or DIP id, or none for a guest) and, for a key built from positions, a fingerprint of its text. A stale key, a wrong speaker or a fingerprint that no longer matches stops the build and says what to correct, so an entry never erases the wrong unit.
- **Erased Beiträge have their own table and CSV,** `withheld_contributions`, with kind, key, speaker as printed, page and counts, and never any text. The release manifest lists them beside the withheld Reden, and the changelog lists every erased Beitrag a release adds or releases.
- **The store gate and the export refuse erased text.** Both run one shared query over the three tables where an erased unit's words could sit, and the gate also fails on an erased Beitrag that is still counted. `scripts/check_withhold_one.py --kind erase` erases one Rede and one Beitrag per agenda item across the corpus and checks that nothing else moves: 806 sittings, 6,441 Reden and 3,878 Beiträge, no failure.

### Changed

- **A release that adds, releases or re-reasons erased units counts them against the confirmation cap.** Past two such units, each one must be named with `--confirm-withheld`.
- **The comparison with DIP's activity list counts every printed Beitrag,** stored, erased or withheld, so a withheld Kurzintervention no longer shows as a gap.
- **Erste Reden binds an erased Rede of a speaker without a Redner-ID through the speaker's DIP id,** so their next stored Rede is not counted as a first one. No such Rede exists today.
- **The Datenschutz page now limits an erasure to the published dataset and this site.** The Bundestag's own Plenarprotokoll and versions already published stay as they are.

## [0.46.65.0] - 2026-11-28

Aydan Özoğuz's persönliche Erklärung nach § 32 in Sitzung 20/196 is now stored. The Protokoll prints it under her title as Vizepräsidentin, outside any speech, while Wolfgang Kubicki chairs, so until now no rule read it. On the 806 replayed sittings Beiträge go from 46,509 to 46,510 and mündliche Erklärungen from 121 to 122. 20/196 now has 163 Beiträge instead of 162, and Özoğuz has 1 Erklärung where she had none. Alexander Hoffmann's Erwiderung after it keeps no parent Rede and moves one place down the order. Reden stay at 61,104, withheld units at 99, and no Fakt moves (0 of 1,944). The 20/196 page gains her card, and her Personenseite lists the Erklärung. Schema and export format are unchanged. Speech rule 18 → 19, so every cached report reads as stale until one `--offline --repersist`.

### Added

- **A presidium member's own turn printed under a chair label can be listed and stored.** A listed entry turns that label into a speaker, with no role and no Fraktion printed, but only where someone else chairs. Unlisted, such a label stays chair text, as before.

### Changed

- **A speech by the chair between a Kurzintervention and the Erwiderung that answers it no longer splits the exchange.** No stored parent moves today.
- **The answer to a listed Kurzintervention needs a listed kind of its own.** If it has none, the build stops and names it, instead of assuming it is an Erwiderung. The one case, Johannes Steiniger in 20/210, is listed as the Erwiderung it already was, so no figure moves.

## [0.46.64.0] - 2026-11-28

The check that compares each stored Rede and Beitrag with the kind DIP gives it now covers the cases it used to miss, and the store gate fails when it has nothing to check. It now also names a Kurzintervention, Erwiderung or Erklärung that DIP calls a Rede. On the 806 replayed sittings that found four: 18/54 Tauber, 19/165 Bystron, 19/179 Dehm and 19/200 Spaniel. In each, the chair's words give the kind the rules store, so each is now listed with that kind and no figure moves (0 of 1,944 Fakten, every table row equal). The store gate passes. On the pages, only the summary line under an agenda item changes, on 251 Protokoll pages: "mündliche Erklärung" and "zu Protokoll gegebener Beitrag" now read in lower case mid-sentence. Schema and export format are unchanged. The four sittings' cached reports read as stale until one `--offline --repersist`.

### Changed

- **A Rede is checked only against the DIP entries that describe a Rede.** A Zwischenfrage, a Frage or a written Erklärung of the same person on the same page no longer hides a Kurzintervention stored as a Rede. Each DIP entry now accounts for one stored unit, however the speaker's first name is printed. A namesake's entry accounts for nothing.
- **More of the record is checked.** This covers a Rede DIP gives zu Protokoll, a Rede whose speaker is printed without a surname, a whole-speech Frage or Antwort in a Befragung that DIP calls an Erklärung, and a stored Kurzintervention, Erwiderung or Erklärung that DIP calls a Rede.
- **A sitting DIP has not indexed yet is refused as unchecked** by the store gate and by a tagged export, instead of passing in silence. Each refusal names the entry that can list a unit, or says to refresh the sitting once DIP has indexed it. The store gate reads only the sittings the store holds, one at a time, and fails when it reads none.
- **"mündliche Erklärung" and "zu Protokoll gegebener Beitrag" read in lower case inside a sentence** and keep their capital where they open a field or a card.

### Fixed

- **A Rede printed as two parts is refused when the first part's id was made up by the parser,** or when the table of contents gives no page for one of the two parts, instead of being joined with a wrong id or an unchecked page.

## [0.46.63.0] - 2026-11-28

A Protokoll file that stops before its sitting ends is now named where a reader meets it. The Wochenvergleich says which of the earlier week's sittings are cut, and a Personenseite with unprinted Reden also names the open cut sittings of that person's Wahlperioden. The backfill no longer fetches the same cut file again on every run when DIP's server hands out an older copy than its catalog lists. On the 806-sitting replay no figure moves (0 of 1,944 Fakten, every table row equal), the cut snapshot is unchanged, and the store gate passes. Of the pages, only Puls gains a sentence: KW 45/2026 is compared against sitting 21/105, whose file ends early and leaves out 20 Reden DIP lists. `data/abgeordnete.json` gains an empty `unprinted.unindexed` list on each of the 640 persons with a note. Schema, export format and cut rule are unchanged; no replay is needed.

### Added

- **The Wochenvergleich names the earlier week's cut sittings** and how many Reden DIP lists that their files leave out. A count of zero reads "keine Rede", and a sitting DIP has not indexed yet makes the week's count a floor.
- **A Personenseite that lists unprinted Reden also names the open cut sittings of the person's Wahlperioden:** those DIP has not indexed and those with Reden DIP cannot place. The sittings a person voted in stay out of `data/abgeordnete.json`.

### Changed

- **A cut file whose fetch gave another copy than DIP lists is fetched again after seven days,** not on every backfill, while DIP still lists the same hash. The backfill names those sittings on a line of their own, and its "acquiring again" line counts only the sittings that run fetches. The cached report keeps the listed hash and the time of the fetch.
- **"Im PDF ab Seite N" appears only where the link opens the PDF at that page,** and a Fakt's corrected sitting end appears only on the receipt of the sitting it cites, for a Fakt that reads the end.

### Fixed

- **A Protokoll file the cut rule cannot judge is refused with its own fix text,** online and on the replay, instead of stopping the run with a traceback.
- **A damaged cached XML of a cut sitting stops the backfill and is named,** instead of being read with replaced characters. An excluded sitting's file is no longer read.
- **The census of the Protokoll gap prints an unknown value as empty,** not 0, and reads page numbers DIP gives as text. Its output on the 806 sittings is unchanged.

## [0.46.62.0] - 2026-11-28

The rule that decides whether a Protokoll file stops before its sitting ends now reads a withheld Rede for what it would be, and the store gate re-checks every cut sitting against that rule. On the 806-sitting replay the same 33 sittings stay marked, with the same 1,189 Reden and 429 Reden zu Protokoll listed after the cut, and no Rede, vote or Fakt moves (0 of 1,944 Fakten). Cut rule 4; schema and export format are unchanged. A store needs one `--offline --repersist`.

### Fixed

- **A withheld unit counts as a printed Rede only where it would be one.** A withheld question in a Befragung or another Beitrag no longer fills the count that makes a cut file look whole, a withheld Rede zu Protokoll matches DIP's entry like a stored one, and a unit nobody has reviewed yet counts as neither. On the replay 87 of the 99 withheld units would be a Rede and 12 a Beitrag, none of them in a cut sitting.
- **Two Reden on the same page and quadrant are ordered as the sitting ran,** not by their ids as text, when the rule finds the last Rede a cut file prints.
- **A DIP Aktivität without an id stops a cut sitting only where it could become an entry** (a Rede or a Rede zu Protokoll), not for any other kind DIP lists.
- **A cut report read under an older rule no longer crashes the store write.** It is stored without its count of unplaced Reden and reads as stale until the replay.

### Changed

- **The store gate judges every marked sitting.** It re-runs the cut rule over each one's cached XML and DIP Aktivitäten and checks that the store holds what the rule gives: the count of unplaced Reden and each unprinted Rede with its DIP id, kind, person, page and quadrant. A marked sitting without a cached report, or a run that reads none, fails the gate.

## [0.46.61.0] - 2026-11-28

Block quotes in the Protokoll XML are now unwrapped in time linear in their number, and two shapes of quote that would lose or misplace words now refuse the sitting instead. A Rede's card no longer passes off other text as its printed paragraphs. On the 806-sitting store nothing moves: a replay of main against this release gives the same rows in every table, the same figures (0 of 1,944 Fakten, 0 of 736 votes, 0 protocols with a changed Rede) and the same pages apart from the build time. Speech rule, schema and export format are unchanged; no replay is needed.

### Changed

- **Unwrapping the `<zitat>` around a block quote takes linear time.** 50,000 quotes side by side under one element took about 25 seconds before and take 0.04 seconds now.
- **The text after an empty `<zitat/>` stays where it stood** instead of being dropped with it.
- **A `<zitat>` inside a `<p>` refuses the sitting,** as text in a `<zitat>` outside its paragraph already did: the XML has no such case to say whether the quote is a paragraph of its own. None of the 806 held sittings has either shape.

### Removed

- **A Rede's or Beitrag's card shows only the paragraphs the parser stored.** The fallbacks that showed the whole wording as one paragraph, or a Rede's 240-character snippet as the whole Rede, are gone; a Rede without paragraphs says that the report holds no Redetext. The parser writes paragraphs for every record, so no page changes.

## [0.46.60.0] - 2026-11-27

The release export no longer holds the Fakt der Woche tables (decision Q5). The build store keeps them, and the Fakt pages on the site stay as they are. Export format 29; store schema 17 is unchanged and no replay is needed. On the 806-sitting store the export goes from 37 to 34 tables, 36 to 33 table CSVs, 1,372,489 to 1,367,645 rows (the 8 + 1,944 + 2,892 facts rows) and 52 to 50 relationships; the other 34 tables hold the same rows, no figure on the site moves, and only the Daten page changes.

### Changed

- **`facts`, `fact_metrics` and `fact_sources` are gone from the SQLite file, the CSV downloads, `DATA.md` and the Daten page.** The export's schema hash changes with them.
- **The Daten page says the download lacks the Fakt der Woche tables,** in its intro and in the transformation note (`transformation` in `datenstand.json`). The intro no longer calls the download the same data the site's views rest on.
- **The codebook and the licence file name no table the export lacks.** Three texts about withheld Reden pointed at `facts.withheld`; that sentence is removed.
## [0.46.59.0] - 2026-11-27

Six Reden zu Protokoll get their bullet points back. In five Anlagen of the 18. and 19. Wahlperiode the Protokoll XML prints 24 list items of a written Rede loose after it, so they were stored nowhere. They now stand where the PDF prints them, inside their Rede. On the 806-sitting store these six Reden gain 549 words and 4,234 characters, for example Bahr (18/243) 345 → 503 words and Höferlin (19/104) 452 → 638. Reden (61,104), Reden zu Protokoll (4,174), withheld Reden (99), votes and all 1,944 Fakten are unchanged. Speech rule 18; schema and export format are unchanged. A store needs one `--offline --repersist`.

### Fixed

- **The bullet points of six written Reden are part of their text again**: Matthäus Strebl and Ralf Kapschack (18/136), Lothar Binding (18/206), Jürgen Klimke (18/209), Ulrike Bahr (18/243) and Manuel Höferlin (19/104). The reviewed list names each run and the paragraph the PDF prints it after, with the PDF page.
- **A sitting whose Anlage of written Reden prints a text paragraph loose after a Rede is refused until the reviewed list places it**, so such words can no longer go missing unnoticed. Page scraps and first-edition notices stay outside, and so does an empty paragraph.
- **One place in an Anlage can now hold several written Reden printed without a Rede of their own**, applied in the order the Protokoll prints them, and a Rede marker without a Redner-ID beside another writer's marker refuses the sitting instead of crashing.

## [0.46.58.0] - 2026-11-26

Readers now see where a Bundestag Protokoll file stops before its sitting ends. In 33 sittings the XML is a first edition that was never replaced. A dossier, a Puls week, a Personenseite and the Daten page now say so, and they name what DIP lists in the unprinted part: 1,189 Reden and 429 Reden zu Protokoll on the 806-sitting store. None of these is counted in a figure. On the replay no stored figure, Rede, vote or Fakt moves (0 of 1,944 Fakten). Export format 28, schema 17, cut rule 3; a store needs one `--offline --repersist`.

### Added

- **A cut sitting's dossier shows a note "Protokolldatei endet vorzeitig".** It gives the page where the file stops, the date the final report was announced for, how many Reden and Reden zu Protokoll DIP lists after the cut, a link to the PDF at that page and the list of DIP's speakers. It looks like a gap, not like a Rede.
- **A Puls week and a Personenseite name their cut sittings in one sentence**, with the number of Reden DIP lists as missing there. The Daten page's coverage line adds the cut files next to the withheld Reden.
- **DATA.md and the export manifest list the cut files per Wahlperiode and per sitting** (`coverage.cut_protocols`, export format 28), generated from the store, so a new cut sitting cannot leave a hand-typed figure stale.
- **A Fakt whose sitting end the printed PDF corrects shows both ends** and the PDF page, so a reader who checks the XML sees why it gives another time.
- **A Fakten week that posts a Fakt lists the metrics it cannot judge**, with the reason (for example a cut file or withheld Reden).

### Changed

- **A count after a cut says "mindestens" where it is a floor, and "offen" where DIP has not indexed the sitting yet.** The new column `protocols.xml_cut_unplaced_reden` (schema 17) holds how many DIP Reden a cut cannot place before or after it. On today's store every cut sitting is indexed and every count is exact.
- **A withheld Rede counts as printed when the rule decides whether a first edition is whole**, and a place without a quadrant compares by page alone (cut rule 3). The same 33 sittings stay marked.

## [0.46.57.0] - 2026-11-26

Six Personenseiten now carry the accents the Bundestag prints in their heading: "Zada Salihović", "Sevim Dağdelen", "Aydan Özoğuz", "Adis Ahmetović", "Ana-Maria Trăsnea" and "Anikó Glogowski-Merten". The Daten recipes r1 and r3 show the same label. On the Abgeordnete list, a search typed without accents still finds them. Export format 27 adds the column `mp_canonical.accented_name`. Counts and rankings stay the same.

### Changed

- **A Personenseite's heading takes the accents another printing of the person adds, and nothing else.** DIP's roster drops some accents that the Plenarprotokolle and roll-call lists print. A heading now uses the accented spelling when a printing of the same person differs from it by added accents only. A roll call's "surname, given name" counts too. Titles, a Wahlkreiszusatz such as "(Minden)" and other surnames never change a heading, and an umlaut does not count as an added accent.
- **Recipes r1 and r3 show the same label as the heading**, and the export writes it to the new column `mp_canonical.accented_name` (export format 27). It is empty where no printing adds an accent. Recipe r3 still breaks a tie by the unaccented source name, so an accent this rule adds never changes who is in its five.

### Fixed

- **The Abgeordnete list's search ignores accents in the query and in the names.** With the new headings, "Dagdelen" or "Salihovic" would have found nobody. "Mijatovic" and "Muller" did not find "Mijatović" and "Müller" before either; they do now.

## [0.46.56.0] - 2026-11-26

Ten Reden zu Protokoll from the 18. Wahlperiode were printed inside someone else's Rede or outside any Rede, so two of them were stored under the wrong person and eight were missing. Each now has a Rede of its own under its writer. Two more Reden had neither speaker nor text and now have both. On the 806-sitting store, Reden zu Protokoll go from 4,164 to 4,174 (WP 18: 2,086 → 2,096). Reden (61,104), votes and all 1,944 Fakten are unchanged. Speech rule 17, schema 16, export format 26; a store needs one `--offline --repersist`.

### Fixed

- **Ralph Lenkert's and Michaela Engelmeier's written Reden are no longer stored under Michael Thews and Johannes Steiniger.** In 18/23 Thews keeps 7,421 characters and Lenkert gets his 3,741. In 18/63 Steiniger keeps 5,465 and Engelmeier gets her 4,463.
- **Eight written Reden that were stored nowhere are now stored:** Huber (18/17), Petry (18/34), Schuster (18/46), Koschyk (18/47), Schmidt (18/66 and 18/112), Mutlu (18/115) and Hakverdi (18/155), each with the page DIP gives.
- **Astrid Freudenstein's (18/63) and Maria Böhmer's (18/76) written Reden have their speaker and text**, 4,053 and 4,578 characters. Before, both rows were empty.
- **A written Rede at the start of an annex gets the page the annex starts on.** One more row has a page: Stamm-Fibich's continuation in 19/36, page 3543.
- **A new Protokoll whose annex prints a written Rede in such a shape is refused, not stored wrong.** It is refused until the Rede is listed. A Redner-ID the Bundestag prints as a merged record ("1 999990001") counts as one person, as everywhere else in the parse.

## [0.46.55.0] - 2026-11-26

A Stimme that a roll-call page files under the wrong Fraktion is moved only where the MdB-Stammdaten clearly prove the right one. A rebuild no longer drops that correction silently when the Stammdaten file is missing, and the seat check now compares the page's own counts. On the 806-sitting store (736 roll-calls) no stored figure moves: still 157 Stimmen re-filed in 87 roll-calls. Schema 16 and export format 26 as before.

### Changed

- **The Stammdaten prove a group only up to 90 days before their Stand, and only on days a record covers.** The file does not say how late it enters a change, so for a vote in the last 90 days before the Stand (for the Stand of 29.04.2026, from 30.01.2026) the page's group stands. The same holds on days of a Mandat that no Fraktion, Gruppe or Fraktionslos record covers. Such days fall after a record that ends with nothing after it, between two records, or before the record of a second Mandat in the same Wahlperiode. An explicit Fraktionslos record still proves fraktionslos. The newest re-filed Stimme lies 1,623 days before the Stand, so none of the 157 moves.
- **The seat check compares both the page's counts and the re-filed ones with the seats on the vote's day.** Roll-calls whose only difference is a re-filed Stimme now read as `refiled` (87) instead of agreeing (720 → 633), and the private report lists every re-filed Stimme, including two opposite moves that cancel out. A vote in the 90 days before the Stand reads as `near_stand`, and moves that contradict the stored counts read as `moves_inconsistent` (none today).

### Fixed

- **A rebuild without the Stammdaten file refuses to undo the corrections a store holds.** If the store was built with a file and none is cached now, a rebuild (online or `--offline --repersist`) stops, names the file's Stand, sha256 and path, and leaves the store untouched. The new flag `--without-stammdaten` rebuilds anyway. Every re-filed Stimme then goes back under the page's group and the seat tables stay empty. It cannot be combined with `--enrich mdb-stammdaten`. The store gate's clone refuses the same case before it copies anything.
- **One rebuild reads the Stammdaten file once.** The re-filing, the seat tables and the seat check used to read it separately, so a file replaced mid-rebuild could mix two files. All three now use the one file read at the start, and an unreadable file stops the rebuild with the store unchanged.

## [0.46.54.0] - 2026-11-26

33 sittings have a Protokoll file that stops partway: the Bundestag published a first edition, announced the final one, and never replaced the file (source error E16). These sittings are now marked, no longer count as complete for speeches, and what DIP lists for the missing part is stored in a list of its own. Published Fakten go from 587 to 571 (806-sitting store). Reden (61,104), Reden zu Protokoll (4,164), Beiträge and votes are unchanged. Schema 16, export format 26; a store needs one `--offline --repersist`.

### Changed

- **A week or month with a cut Protokoll file no longer counts as complete for speeches.** 31 weeks and 20 months lose completeness, and none gains it. The Fakten that rank speeches lose the most: `laengste-debatte` 97 → 77, `laengste-rede` 115 → 99, `aktivste-abgeordnete` 44 → 33, `meistdiskutierter-vorgang` 47 → 37, `erste-reden` 36 → 35. A sitting fetched before DIP indexed its activities is fetched again until it has them.
- **The Reden DIP lists after the end of a cut file are stored, but not as Reden.** The new table `unprinted_contributions` holds 1,189 Reden and 429 Reden zu Protokoll from the 33 sittings, each with its DIP person and page. They count in no figure, except that `erste-reden` treats such a Rede as an earlier debut. Seven people whose first Rede is missing from the file no longer debut later. 2025-W28 goes from 28 to 27, 2025-W39 from 7 to 6 and 2025-W51 from 1 to 0.
- **`laengste-sitzung` needs only the sitting's start and end time**, not complete speeches, so more weeks are published: WP 18 22 → 42, WP 19 29 → 50, WP 20 43 → 43, WP 21 20 → 21 (114 → 156).
- **Four sitting end times follow the printed PDF where the Protokoll file is wrong**, from a reviewed list: 19/55 ends at 01:28 (the file says 01:30), 20/178 at 23:12 (23:11), 21/89 at 23:37 (23:36) and 21/96 at 00:15 (00:16). The stored head keeps what the file prints. Four values move: 2018-W41 990 → 988, 2024-W26 851 → 852, 2026-W28 876 → 877, 2026-W39 916 → 915.
- New columns `protocols.xml_cut`, `xml_final_announced`, `xml_last_rede_id` and `sitting_end_corrected`.

### Fixed

- **Sitting times printed with a dot ("13.00 Uhr", "2.09") count.** 19 WP 19 heads print them this way, and `laengste-sitzung` read them as no time. 2019-W45 goes from 598 to 1,029 minutes and is published, as are 2019-W42, W43 and W46. No value published before was wrong.

## [0.46.53.0] - 2026-11-25

56 members of the Bundestag had more than one Personenseite: one or two with their Reden, and an empty one with their Wahlperioden from DIP. Each now has one page with everything. On the 806-sitting store the empty pages go from 56 to 0; Reden (61,104), Beiträge (46,499), votes and every Stimme are unchanged, and nothing moves between Fraktionen. Export format 25 and schema 15 as before; a store needs one `--offline --repersist`.

### Fixed

- **An MdB whose name two sources spell differently has one page.** DIP prints a constituency behind some names ("Achim Post (Minden)") that the Plenarprotokoll leaves out, and drops an accent the Protokoll prints ("Anikó"). The comparison of names now ignores both, for 41 of the 56. Two records that differ this way stay apart when both print a constituency and none is shared, or when they have no Wahlperiode in common: Dagmar Schmidt (Meschede), WP 13 to 16, and Dagmar Schmidt (Wetzlar), WP 18 to 21, are two people. Umlauts still tell names apart.
- **An MdB printed under two Redner-IDs has one page.** The Bundestag gives some members who join during a Wahlperiode a provisional id before their own: 14 MdBs, among them Janosch Dahmen, Clara Bünger and Gisela Manderla (source error E15). A reviewed list names their ids, and Uda Heller, whom DIP lists with three given names. Each record keeps the id its source printed. The evidence for every pair is in `docs/plans/roster-duplicates/pairs.tsv`.
- **More Reden and Stimmen are on the page of their MdB.** Reden on persons DIP lists as MdB go from 51,830 to 54,211, Beiträge from 31,238 to 33,469 and Stimmen from 420,558 to 441,413. Stimmen of people without a page fall from 8,195 to 4,738, and those people from 81 to 45. The higher figures are the more correct ones, because the Reden and Stimmen were already stored on a second record of the same person.
- Persons with a record go from 1,984 to 1,877 and Personenseiten from 1,676 to 1,605; no person was split. Every old page address still works: 84 pages became redirects.
- **`Erste Reden` no longer counts a second debut.** A person with two Redner-IDs was counted twice. Seven weeks move: 2019-W03 1 → 0, 2021-W20 3 → 2, 2021-W23 4 → 1, 2021-W25 2 → 1, 2022-W36 2 → 1, 2023-W13 2 → 1, 2025-W21 58 → 57. The weeks 2021-W23 and 2021-W25 fall below the floor, so 587 Fakten are publishable (was 589), and `laengste-sitzung` now leads 2021-W20 and 2021-W23. 27 further weeks move only in their percentile.

### Changed

- Page headings and the name in the Daten recipes follow DIP's spelling on the joined pages, so "Achim Post" reads "Achim Post (Minden)", and "Aniko Glogowski-Merten", "Zada Salihovic" and "Ana-Maria Trasnea" lose an accent. The five rows each recipe shows are unchanged.
- `scripts/person_corrections.json` needs a `same_person` array, which lists the reviewed ids of one person with the evidence and the review date.
- The codebook and the data notes say that a Redner-ID need not be the number of the MdB-Stammdaten: 14 members stand under a provisional one for a time, others under nothing else. The codebook had called the two the same number.

## [0.46.52.0] - 2026-11-24

A Rede the WP 18 protocols print in two pieces counts once, and 20 more turns that only move a motion zur Geschäftsordnung are no Reden. Reden go from 61,137 to 61,104 (806 sittings); Beiträge stay at 46,499 and withheld Reden at 99, and no vote moves. Speech rule 16, export format 25 as before; a store needs one `--offline --repersist`.

### Changed

- **Longer motions zur Geschäftsordnung are no Reden.** The 32 turns of 400 to 799 characters that DIP lists as „Zur Geschäftsordnung BT“ were read by two readers without each other's verdict. The 20 both call a motion with no more than its reason, with high confidence, are kept as procedural steps and stored as neither Rede nor Beitrag, like the 24 shorter ones of 0.46.49.0 (Reden 61,124 to 61,104, 11,222 characters less; AfD −12, CDU/CSU −5, Bündnis 90/Die Grünen −2, FDP −1). The five both call a motion but at least one is unsure of stay Reden, and so do the two on which they differ.
- **Two Fakt values move.** The most debated Vorgang of February 2021 goes from 15 to 14, and that of May 2025 moves in its percentile. 589 Fakten stay publishable and no winner changes.

### Fixed

- **13 Reden of WP 18 are whole.** Where the chair interrupts, the XML sometimes ends the Rede and prints the rest as a new one of the same speaker (18/88 `ID1808801400` Lange, 18/98 `ID1809801100` Wilms). Each piece counted as a Rede. A census of all 806 sittings found 13; the reviewed list names them (kind `own_words`) and the parser joins the two pieces (Reden 61,137 to 61,124, 13 characters more, one line feed each). The Rede keeps the id of its first piece, or that of the second where the first stands inside another speaker's `<rede>` (seven). A repeated Redebeitrag the chair announces as one (19/224) stays two.
- **Those seven Reden begin where they begin.** The Inhaltsverzeichnis gives the place of the rest, so they carry the page DIP gives: 18/11 Schiewerling 731A (the Inhaltsverzeichnis has 731D) and Scharfenberg 753A (753D), 18/63 Lindholz 5869A (5869D), 18/70 Binder 6704A (6704C), 18/98 Wilms 9337A (9338B); 18/26 Kurth 2013A and Wiese 2032C agree. One Zwischenfrage in them moves from p. 6702 to 6704, and four change their id.
- **`sequence` counts after the joining.** It moves in 146 Reden, 105 Beiträge and 6 withheld Reden.
- The codebook, the data notes and the sources page now say what the joining changes: `speeches.sequence`, the seven pages from DIP, the ids of nested Beiträge, the seven Rede ids under which the XML and CPP-BT hold only the rest. The figures against CPP-BT (81,397 shared Rede ids, 2,362 only in CPP-BT) follow by arithmetic; they were not measured again. The notes count 510 entries of the kinds that type a whole turn (was 514: four are `own_words` now).

## [0.46.51.0] - 2026-11-24

33 Protokoll XML files of the Bundestag stop in the middle of their sitting. DATA.md now says so, names what is missing and how much, and the plan to mark those sittings incomplete is decided. No stored row, Fakt, page or export moves; export format 25 and schema 15 stay.

### Added

- **DATA.md names the cut protocols.** For 33 of the 806 sittings (19/55, 11 of WP 20, 21 of WP 21) the XML is a first edition that was never replaced; the PDF is complete. After the last printed Rede DIP lists 1,189 Reden (WP 19 41, WP 20 389, WP 21 759) and 429 Reden zu Protokoll (WP 20 148, WP 21 281). That is 1.9% of the stored and missing Reden together, and 7.5% in WP 21. A first count of 1,212 (WP 20 412) included 23 farewells and greetings by the chair, which DIP types as Rede and the store never holds as one.
- **The 435 missing Reden zu Protokoll are explained.** DIP lists 4,599 and the store holds 4,164: 429 are in the cut files, ten in WP 18 are printed without a `<rede>` of their own, and the store holds four that DIP does not list as such. Two of the ten are stored as the previous speaker's words: Ralph Lenkert's under Michael Thews (18/23 `ID1802308800`) and Michaela Engelmeier's under Johannes Steiniger (18/63 `ID1806311300`). The ten are to be fixed before the first release.
- **End times.** In four of the 33 sittings the PDF prints another end than the XML, which the length of a sitting is computed from: 19/55 1.28 (XML 01:30), 20/178 23.12 (23:11), 21/89 23:37 (23:36), 21/96 00:15 (00:16). The other 29 agree.
- **Source errors E16 and E17**, with what was checked, and the contact the Bundestag publishes for DIP. Nothing was sent.
- **The plan `docs/plans/cut-protocols.md`**, with the owner's decisions: mark and keep the 33 sittings, judge the longest sitting by its sitting times with the four end times corrected, read the missing text from the PDFs after the first release. Nothing is built.
- A census script reproduces the counts per sitting (`docs/plans/zu-protokoll-gap/census.py`); a test checks it, and DATA.md's table against it.

## [0.46.50.0] - 2026-11-23

The text of a Rede now has the paragraphs the Bundestag prints, and the quotes speakers read out in WP 18 are part of it. Figures below come from a replay of the store (806 sittings); no Rede, Beitrag, Kind, speaker or vote moves. Export format 25, speech rule 15; a store needs one `--offline --repersist`.

### Added

- **Paragraphs in the text.** `speeches.text`, `contributions.text` and the wording of withheld Reden and turns separate two printed paragraphs with one line feed and hold no other; before, all paragraphs were joined with spaces. 61,137 Reden hold 596,844 of them and 46,499 Beiträge 72,232. Where the protocol interrupts a paragraph for applause or a Zwischenruf and goes on without an indent, it stays one paragraph. A break at every element of the XML would have made 862,202, about 48,000 of them before a lower-case letter. 864 paragraphs of Reden still open with a lower-case letter and are unread. `char_count` is the length of the text as before, and the paragraph breaks alone move none.

### Changed

- **`paragraph_count` counts printed paragraphs.** It is the number of line feeds in the text plus one (0 for an empty text); the sum over all Reden falls from 923,339 to 657,980.
- **`snippet` stays one line.** Its length is unchanged; 110 snippets move because a quote stands in their first 240 characters.

### Fixed

- **Block quotes of WP 18 are in the text.** The WP 18 protocols wrap 1,939 of their 3,893 block-quote paragraphs in an element the parser skipped, so a Rede could say „ich zitiere“ and go on after the quote (18/91 `ID1809102400`). The rest, and all quotes of WP 19 to 21, were read. 1,028 Reden of WP 18 gain 302,012 characters (78,486,429 to 78,788,441, 0.4%) and 41,335 words, 110 Beiträge gain 39,630 characters, six withheld Reden gain 1,005 and one turn in a withheld Rede 819. Of the characters of WP 18 Reden, by the Fraktion the protocol names, CDU/CSU has 38.700% (was 38.721), SPD 26.038% (26.048), the Grünen 14.755% (14.759) and Die Linke 14.029% (13.973). 53 quote paragraphs stay outside the stored texts, as the chair's words, written annexes and openings do.
- **Fakten of WP 18 follow.** 31 of 1,944 rows move, and 590 become 589 publishable: week 7 of 2016 loses its longest debate, whose value stays and whose percentile falls from 0.531 to 0.469.
- The licence note on the site no longer says the paragraphs of a Rede are joined.

## [0.46.49.0] - 2026-11-23

Turns the protocol prints like a Rede but that are something else no longer count as Reden. The stored Reden were compared with the type DIP gives the same person at the same place (1,055 of 61,660 could not be matched), each difference was read, and 514 turns are now listed by name with what they are. Reden go from 61,660 to 61,137 (806 sittings), Beiträge from 45,999 to 46,499, withheld Reden from 100 to 99. No text changes, and no Fraktion's share of all Reden moves by more than 0.1 points; 351 persons' Reden move, at most by 8. 38 of the 1,944 stored Fakt values move, and publishable weeks go from 213 to 212, months from 63 to 62. Stores need one `--offline --repersist` (speech rule 13); the export format goes from 23 to 24.

### Added

- **Mündliche Erklärungen are a kind of their own.** An oral Erklärung nach § 30, § 31 or § 32 of the Geschäftsordnung is stored as a Beitrag of kind `erklaerung`, with its text, and counts in no Rede figure. There are 121: 118 counted as Reden before, among them the seven that 0.46.47.0 stored from speaker markers outside any Rede; two given in a Befragung der Bundesregierung (19/191, 20/105) counted as Fragen; and one, Annette Groth's in 18/29, was withheld.
- **A release refuses a Rede that DIP types otherwise.** The store gate and an export with a release tag name every stored Rede that DIP lists as a Kurzintervention, an Erwiderung or a mündliche Erklärung at the same page and quadrant, unless the reviewed list says it is a Rede. On the store before this change that names 355 Reden, on the new one none. A local build warns and writes them to `data/a1-classification-diagnostics.json`.

### Changed

- **Kurzinterventionen and Erwiderungen the chair's wording did not reveal leave the Reden.** 118 Reden are Kurzinterventionen and 144 are Erwiderungen; two Kurzinterventionen are Erwiderungen, and three turns read as Kurzinterventionen (19/59, 19/61, 20/57) are Reden after all.
- **Reden zu Protokoll printed inside their agenda item count as `zu_protokoll`.** 122 in 18/39, 18/46, 18/54, 18/60 and 18/66 were counted as delivered.
- **A turn that only moves a motion zur Geschäftsordnung is no Rede.** 24 such turns of WP 19 to 21, for example 19/7 `ID19709200`, are kept as procedural steps in the report and stored as neither Rede nor Beitrag. Other Wortmeldungen zur Geschäftsordnung and the Erklärungen zum Vermittlungsverfahren stay Reden, also where DIP gives them a type of their own.
- **`parent_rede_id` of a listed Erwiderung names the Rede of the person who answers.** It names their own last Rede in the agenda item even where someone else spoke in between, and so does the Kurzintervention right before it, unless two persons answer it. 29 Beiträge change their parent.
- The data notes, the codebook and the figures against CPP-BT (81,422 shared Rede-IDs, 2,337 only in CPP-BT) follow the new counts, and the notes say which Reden the comparison could not reach: 453 without a page and 602 where DIP names no activity of the person, 203 of those in 20/80, 21/109 and 19/118.

## [0.46.48.0] - 2026-11-23

The DATA.md of a release export now says which release it is and where it is published, and the release script publishes to exactly that repository. No stored value, table or figure changes; the export format goes from 22 to 23 because DATA.md and the codebook inputs change.

### Changed

- **A release export's DATA.md names its release.** Under „Diesen Export zitieren“ it names the Git tag `data-<version>`, the repository from `CITATION.cff`'s `repository-code` and the release „Daten <version>“ this export is meant for. Before, it said no immutable reference had been given, which would have been false for the first release. It says that a release is not changed afterwards by the project's rule, which the platform does not enforce. A local export keeps its old sentence.
- **`CITATION.cff` is a codebook input.** Its hash is in `datenstand.json` and DATA.md, and the release script checks it against the export's commit like the other inputs, so any edit to `CITATION.cff` needs a new export. A release export refuses a `CITATION.cff` without an `https://` repository-code.
- **The release goes to the repository its DATA.md cites.** Every `gh` call of `scripts/publish_dip_pulse_data.py` carries `--repo github.com/<owner>/<name>` from `CITATION.cff`, so `GH_REPO`, `GH_HOST` or a gh default cannot send it elsewhere. A run that asks origin for tags (`--publish`, `--previous-manifest`) refuses unless origin is that repository, and the recovery commands it prints are pinned to it.

## [0.46.47.0] - 2026-11-22

Speakers the protocol prints with a speaker marker directly in an agenda item, outside any Rede, are now counted. Before, these 74 markers in 31 sittings (19,686 words) were read by nothing, among them 23 whole WP 18 Reden. Reden go from 61,637 to 61,660 (all WP 18, 18,383 words), Beiträge from 45,991 to 45,999, and existing Reden gain 533 words. Fact values move in 27 of 1,944 (period, metric) pairs, and the week 2017-W20 loses its longest-Rede fact. A store built before this version owes one `--offline --repersist`; the speech rule goes from 11 to 12, the export format stays at 22.

### Changed

- **Reden the protocol prints without a Rede around them count.** Jan Korte's Rede in 18/7, Golze's, Bär's and Brantner's in 18/6 and 19 more WP 18 Reden are stored for their speakers (Die Linke +10, CDU/CSU +6, SPD +3, BÜNDNIS 90/DIE GRÜNEN +3, Bundesregierung +1). Each gets the id `M` plus its marker's position in the sitting, for example `M159` in 18/7. Seven of them are oral Erklärungen nach § 31; whether such a statement is a Rede at all is still open.
- **Short turns next to a Rede join it.** A speaker's first sentence before the chair interrupts, or the last words after it, now count in that speaker's Rede. Two Zwischenfragen (18/10, 18/83) and six Befragung questions and answers (19/114, 19/201) count as the Beiträge they are. Bartels' acceptance of his election (18/76) and two ministers' thanks after their oath are procedural steps; Oppermann chairing under a speaker marker (19/14) and three replies to the chair are stored nowhere.
- **A speaker marker outside any Rede is never counted unread.** Each of the 74 is listed by sitting, position and speaker in the reviewed list; a marker the list does not name stops the sitting, and the build says to add an entry. None of the 806 held sittings has one.
- The data notes replace the old estimate of these words ("about 1,750") with the rule; ADR 0004's amendment and the source error E14 describe it.

### Fixed

- **The architecture diagram says the site keeps only sessionStorage.** The Browser node still read "localStorage only" after v0.46.39.0.

## [0.46.46.0] - 2026-11-22

The data licence and the privacy page say more exactly what they cover. No stored value, figure or export table changes; the licence file and the codebook that every export carries change wording.

### Changed

- **DIP's clause 5 is passed on as the source's own notice.** `LICENSE-DATA.md` no longer reads as if the project added a term: it quotes what clause 5 forbids, says it is the source's condition and not ours, and says the CC BY 4.0 grant for our own work carries no such condition.
- **Quoted source wording keeps the source's terms.** `documents.forderung` and `votes.inversion_excerpt` quote the wording of a Drucksache, a protocol or a vote page. The licence now says the selection is ours under CC BY 4.0 while the quoted wording stays under the DIP layer (or the `bundestag.de` row for the vote pages), and that `vote_passages` only points to the quoted documents. The change notice now says that a protocol clause or a DIP remark longer than 300 characters is cut in `votes.inversion_excerpt` and ends in „…“.
- **The Reden that keep a reaction in their text are named.** `speeches.text` leaves out applause and Zwischenrufe the protocol prints as their own element. In 18 Reden and one Beitrag the protocol prints such a reaction inside the speaker's paragraph, so it stays: 13 Reden and the Beitrag keep a „(Beifall …)“, five Reden a Zuruf or a named Zwischenruf, and one a remark that a Zwischenfrage was asked for. `LICENSE-DATA.md` lists them by protocol number and Rede-ID, and the codebook entries for both text columns point to the list.
- The privacy page now says that a duplicated tab keeps the display settings. The two settings live in the browser's session storage, which a duplicated tab copies, so `datenschutz.html` says they hold in the tab where they were set or in a copy of it.

## [0.46.45.0] - 2026-11-22

The release review's comparison with CPP-BT now counts the Redner-ID agreement itself and says what it left out, instead of leaving both to a hand count. No stored value, export or page changes; the figures in the data notes stand.

### Changed

- **The Redner-ID agreement is printed on every run.** `scripts/compare_cpp_bt.py` counts, over the Rede-IDs both sides hold, how often our person's Redner-ID equals CPP-BT's: 81,372 of 81,430 on the reference store, 58 differing, 4 of them with CPP-BT's shared id 10000. It counts only the row that carries the element's own speaker (not a split-off `:N` part) and not withheld units, and lists each differing id for reading. On that store, 14 ids where our person has no Redner-ID, 1 whose only stored row is a split-off part and 1 where CPP-BT prints `NA` are left out and counted by reason. The hand count of 59 differing most likely took that split-off part's speaker for the element's.
- **What was not compared is counted, zero included.** The summary now prints how many shared ids had no surname or no Fraktion to compare (6 and 10,098 of 81,446) next to how many were compared. The release review asks for these counts beside the last stable release's and an explanation when one rises.
- **A return of the old 18/222 Fraktion label would now be read by hand.** v0.46.9.0 cleaned that label, so its entry in the comparison's known differences matched nothing and is removed; a label that came back would no longer pass as known.
- The release-review record template's parts now match the review's steps one to one, and part 6 holds both the findings and the verdict.

## [0.46.44.0] - 2026-11-22

The research on the open legal questions of ADR 0003 and a draft packet for the Cyber Law Clinic of Universität Hamburg are in the repository. Documentation only: no stored value, export, page or figure changes.

### Added

- **A research note on the open licence and data-protection questions.** `docs/research/adr-0003-legal-questions-2026-11.md` works through ADR 0003's questions 1–4 and 6–8 from statutes, the DIP terms, official guidance and court decisions, with an independent second read. It is research, not legal advice. Where the repository changed after it was written, an *Update 2026-11-22* line says what is now true.
- **A draft packet for the Cyber Law Clinic (question 4), in German.** `docs/legal/clinic-2026-11/` holds a cover letter with the proposed legal bases (Art. 6 Abs. 1 lit. f, Art. 9 Abs. 2 lit. e, Art. 85 DSGVO with § 23 MStV), a record of processing (Art. 30), a DPIA threshold note (Art. 35) and an erasure and objection process. The owner sends it after settling every `OFFEN:` line; no contact address is in the repository.
- **What the packet found.** A withheld Rede keeps its words in `withheld_units.text` and `withheld_turns.text`, which the export ships, so today an erasure request cannot be met. A text-free kind of withholding, which also covers text moved into a neighbouring Rede, has to be built before the process is offered as existing.

## [0.46.43.0] - 2026-11-22

The comparison with CPP-BT in the data notes is restated on the reference store replayed with v0.46.42.0. No stored value or export changes; only documented figures move.

### Changed

- **The CPP-BT figures match the current store.** 81,446 Rede-IDs are on both sides (was 81,444) and 2,313 only in CPP-BT (was 2,315), because the two Reden released in v0.46.42.0 are no longer withheld (withheld 95 → 93). Split Reden (`ID…:N`) in `speeches` go from 65 to 131 rows, `nested:` ids from 4,000 to 4,056, Fragestunde rows from 19,893 to 19,899, surnames compared from 81,438 to 81,440 and Fraktionen from 71,346 to 71,348. The Redner-ID agreement now reads 81,372 of 81,430, 58 differing; it is counted over shared ids without `:N` with an id on both sides, which gives 81,428 rather than the 81,429 counted by hand on the store before.
- **The record of the speaker rule's effect is exact.** ADR 0004 now says that stored rows change in 48 sittings, as planned, and that the 50 it counted before includes 18/4 and 18/223, where only an oath answer's diagnostic changes.

## [0.46.42.0] - 2026-11-22

Speeches and questions that the WP 18 and 19 protocols print in the chair's element, although someone else speaks, are now stored for the person who spoke. Before, these 170 turns in 51 sittings (80,381 words) were read as chair text and counted nowhere. Reden go from 61,555 to 61,637 (WP 18 +80 with 73,265 words, WP 19 +2), Beiträge from 45,928 to 45,991, and withheld Reden from 102 to 100. Fact values move in 330 of 1,944 (period, metric) pairs, and 2 more weeks become publishable (211 → 213). A store built before this version owes one `--offline --repersist`; the speech rule goes from 10 to 11 and the export format from 21 to 22.

### Changed

- **A speaker the protocol prints like the chair is counted as who they are.** Sylvia Pantel's, Gülistan Yüksel's and Alois Rainer's first Reden in 18/30, Alexander S. Neu's Rede in 18/10, Johanna Wanka's Befragung reports and answers, and 160 more turns now count as the Reden, Zwischenfragen, Befragung questions and answers or Fragestunde questions they are. Each one is listed by person and kind in the reviewed list (145 entries). Oath answers stay procedural steps, Wolf Biermann's address at the 18/64 Gedenkstunde is stored as an Ansprache with no Redner-ID, and Dietmar Bartsch's remark in 18/181 is stored nowhere.
- **Two Reden are no longer withheld.** 18/6 `ID1800602300` and 18/36 `ID1803601400` were held back because a turn inside them was lost; they now count (3,054 words). 18/104 `ID1810402200`, stored before as an empty Rede with no speaker, now holds Christian Kühn's Rede.
- **Ids that move.** Converting a tag into a speaker marker shifts the marker numbers after it, which renames 6 nested Beiträge and the withheld unit `ID1802902700:2`, now `ID1802902700:2:2:2`. A Rede printed outside any `<rede>` gets the id `N` plus its tag's position in the sitting, for example `N39` in 18/10.
- **A speaker printed this way that the list does not name is never counted unread.** Inside a Rede it withholds that Rede with the new reason `unreviewed_name_speaker`; outside any Rede it stops the sitting, and the build and the fetch now say to add a reviewed-list entry instead of calling the XML corrupt. None of the 806 held sittings has one.
- Blankau-Rosenfeldt, whom the Bundestag gave no Redner-ID, is bound to her DIP person (1828). The method, ADR 0004's amendment and the source error (E13) describe the rule.

## [0.46.41.0] - 2026-11-22

A Fraktion's nomination for the Bundestagspräsident's election no longer counts as a Rede where the protocol prints it as the nominating MdB's own speech. Four nominations leave the Reden: Volker Kauder's in 18/1 and 19/1, Rolf Mützenich's in 20/1 and Friedrich Merz's in 21/1. Reden go from 61,559 to 61,555 (CDU/CSU −3, SPD −1) and speech characters drop by 474. A store built before this version owes one `--offline --repersist`, which re-reads these four sittings from their cached XML.

### Changed

- **A nomination in the Präsident's election is a procedural step, not a Rede.** "Die CDU/CSU-Bundestagsfraktion schlägt Herrn Dr. Wolfgang Schäuble vor." is a motion in the election, like the acceptance that follows it. The four are listed in `scripts/reviewed_units.json` as `procedural`: no row in `speeches`, `contributions` or `withheld_units`, one diagnostic in the sitting report.
- **What moves.** Each of the four sittings has one Rede fewer (18/1 5 → 4, 19/1 7 → 6, 20/1 8 → 7, 21/1 12 → 11), and each nomination's agenda item now shows "Keine Reden: Was das Protokoll hier als Rede druckt, sind Verfahrensschritte (Wahlvorschlag, Annahme einer Wahl, Eid, Sitzungsleitung) …". On their person pages Kauder loses two Reden (57 → 55, the nominations in 18/1 and 19/1), Mützenich (61 → 60) and Merz (63 → 62) one each. Kauder's first stored Rede is now his 18/2 Rede of 2013-11-18. The Fakt "meistdiskutierter Vorgang" has no value for 2017-10 and 2025-03, whose most discussed Vorgang was the election with the nomination as its one Rede. In later months 29 percentiles move and 6 more months change only their comparison window; no published flag, rank or winner changes.
- The Methodik and Quellen pages, the sitting page's no-Reden lines and the data notes now name the nomination among the steps that are no Rede. The comparison with CPP-BT is restated from a run on the 806-sitting store: 81,444 shared Rede-IDs, 2,315 that only CPP-BT lists, with the four nominations explained.

## [0.46.40.0] - 2026-11-22

A reviewed vote link can now be removed or marked as unsure one case at a time, and the vote's panel on its sitting page says so. The shipped review list has no such case yet, so no stored figure, vote link or export row changes.

### Added

- **A single wrong vote link can be removed, and an unsure one marked, by a dated review entry.** An entry with `action: drop` in `scripts/reviewed_vote_links.json` takes the vote off that agenda item: a vote left with no agenda item becomes a sitting vote with `top_link_step = none`, and leaves the bill page of that item's Vorgang. An entry with `action: flag` keeps the link and stores its note in `agenda_item_votes.review_note`. Each applied entry is kept in `vote_link_reviews` with its note and review date.
- **The vote's panel on the sitting page names each such review**: "Ein Abgleich verband diese Abstimmung (auch) mit TOP …; die Prüfung vom … ergab, dass sie nicht dazu gehört: …" for a removed link, "Die Zuordnung zu TOP … ist nicht sicher geprüft (Prüfung vom …): …" for a marked one.

### Changed

- **An entry that no longer fits its sitting stops the run** with the entry and the fix named: its vote or agenda item is gone, the item's heading or first page differs, or the link rule no longer makes the link. An online refresh whose vote list was skipped or could not be fetched checks the entries only once the cached votes are back.
- **The store check and the release check cover removed and marked links**: a removed link must be absent and recorded, a marked one present with the entry's note, both with the entry's note and review date, and a note or record no entry names is refused. A removed link on one of a vote's two agenda items leaves the other link under review.

## [0.46.39.0] - 2026-11-22

The owner's ten open decisions before the first data release are recorded, and three legal gaps the research on ADR 0003 found are closed. No stored figure, vote link or export row changes.

### Changed

- The dark-theme choice and the AI-summary collapse state are stored in `sessionStorage` instead of `localStorage`. They hold in the tab where the switch was used, not in a new tab, and end with it unless the browser restores the tab or the last session.
- **The Datenschutz page names its legal bases.** For the people in the data it gives Art. 6 Abs. 1 lit. f and Art. 9 Abs. 2 lit. e DSGVO and, for the published protocol text, Art. 85 DSGVO with § 23 MStV; it names the recipients, the permanent versioned archive and how an objection under Art. 21 is handled. The storage section names § 25 Abs. 2 Nr. 2 TDDDG.
- **The data notes say what the speech text leaves out.** `LICENSE-DATA.md` and the codebook entries for `speeches.text` and `contributions.text` now say they hold only the speaker's own words: applause, Zwischenrufe and chair remarks the protocol prints as their own element, and other speakers' turns, are not in them.
- The root `LICENSE` says that the Plenarprotokoll XML, roll-call pages and MdB-Stammdaten excerpt kept as test fixtures, and the protocol-derived data under `scripts/` and `docs/` are not under MIT and carry the Bundestag's source line and the DIP terms.

### For contributors

- The owner's decisions of 2026-11-21 are recorded in TODOS.md, ADR 0003, 0004 and 0005, `docs/release-review.md` and `docs/plans/v1-scope-review.md`: the e-mail on the roll-call and Stammdaten terms (sent, answer awaited), the name-tag speakers stored as Reden or Beiträge, nominations no longer counted as Reden (O13), ADR 0004 confirmed, the CPP-BT thresholds signed off, a 98% minimum coverage per analysis period, the trademark check, Zenodo set up, GitHub secret scanning on, and the legal questions answered by research with question 4 sent to a free law clinic.

## [0.46.38.0] - 2026-11-21

A namentliche Abstimmung is now linked to the Tagesordnungspunkt where it was actually called, not to every agenda item that shares one of its Drucksachen. 408 of the 710 links were checked one by one against the Plenarprotokoll and DIP, read by AI agents in two passes, with the owner deciding the three cases where the passes disagreed: 356 were right and 52 wrong, and all 52 come from four patterns that the link rule now handles. On the 806 stored sittings the links go from 710 to 676. All 52 wrong links are gone and all 356 right ones stay. A store built before this version owes one `--offline --repersist`, which re-reads every sitting from its cached XML.

### Changed

- **A vote is linked to the section where it was taken, in six steps.** Step 1 is the existing match: a shared Drucksache, printed under the agenda item or linked through DIP, or else a unique title. Then:
  - the section without heading and Rede in which the chair names the vote's Drucksache wins (`basis = drucksache_call`);
  - a vote on one Einzelplan goes to that Einzelplan's section (`einzelplan`);
  - an agenda item whose shared Drucksachen all sit inside another match's is dropped;
  - an item reached only through a DIP position that touches it on one page is dropped;
  - among the rest, the "Dritte Beratung" section is kept.
  
  A Geschäftsordnungsantrag no longer lends an agenda item the Drucksachen of the Vorlagen it only names, and Drucksache numbers compare without leading zeros, with Bundesrat numbers left out.
- **The figures that move** on the 806 stored sittings, each from the old value to the new one:
  - links (`agenda_item_votes`): from 710 to 676;
  - by basis: `drucksache_xml` from 180 to 149, `drucksache_vorgang` from 510 to 485, `title` from 20 to 17, plus the new `einzelplan` 18 and `drucksache_call` 7;
  - votes linked to two or more agenda items: from 17 (61 links) to 0;
  - votes linked to no agenda item went from 70 to 60;
  - agenda items with two or more votes: from 107 (297 links) to 95 (264 links);
  - `vote_proceedings`: from 833 to 832.
  
  Each new value is more correct, for these reasons:
  - The 34 links fewer are the wrong links of the review. A budget vote reached every Einzelplan through the Haushaltsgesetz (pattern A). A procedural motion lent its Drucksachen (B). A neighbouring Bundeswehr mandate shared a boundary page (C). A Zusatzpunkt called in a section of its own was linked to the debate it was taken with (D).
  - The links in the new categories, and the 10 votes that now have an agenda item, were each read in the protocol and checked right.
  - `vote_proceedings` follows the narrower links. Votes 318 and 319 (18/71) lose the Finanzplan they were not on, and vote 375 (18/141) gains the one its Einzelplan section debated.
  
  Nothing else moves: Reden, Beiträge, persons, vote totals, outcomes, Abweichler and every Fakt value are unchanged.
- **The vote panel moves with the link.** For example, votes 980 and 961 now show under TOP II instead of TOP I. The five Zusatzpunkt votes 476, 477, 480, 579 and 588 now show under their own Zusatzpunkt.

### Added

- **`votes.top_link_step` says which step decided a vote's agenda items** (`none`, `match`, `call`, `einzelplan`, `narrowed`). `agenda_item_votes.basis` takes the two new values. The store schema is 15 and the export format 21. The empty column `agenda_item_votes.review_note` and the empty table `vote_link_reviews` are reserved for the next step, in which single reviewed links are dropped or flagged on the vote page.
- **`scripts/reviewed_vote_links.json` records every reviewed link with its verdict.** It holds 428 entries: the 408 of the sample, 8 right links the review named, and 12 links the new rule made, each read. DATA.md states the review's figures from this file at export.
  - A test checks every entry against a frozen copy of the 156 reviewed sittings.
  - The store gate checks every entry against the store.
  - A data release (`--publish`) refuses any vote that a later step decided, or that is linked to two or more agenda items, unless each of its links has a matching `right` entry. It also refuses any link whose entry says `wrong`.
- **`scripts/vote_link_review.py --entries` merges a filled review sheet into that file**, refusing an empty or changed verdict. A regenerated sheet keeps the verdicts it already holds.

### Fixed

- **A rule change now reaches every stored report.** Every report, kept or fresh, is placed by the current rule right before it is stored. The offline render places every report it loads by the same rule. A sitting cached before the parser read the chair's Drucksache numbers is re-read from its XML.
- **A carried-forward sitting keeps all its cached votes.** This includes two agenda items with the same id.

## [0.46.37.0] - 2026-11-21

A stage direction the Plenarprotokoll prints in the chair's element no longer cuts a speech short. In sitting 20/25 the source prints "(Vizepräsident Wolfgang Kubicki räuspert sich)" as if the chair took the floor, and Lamya Kaddor's closing words after it were read as chair text and stored nowhere. They now count to her Rede. One figure moves: her Rede `ID202506700` goes from 783 to 835 words, 16 to 18 paragraphs and 5,317 to 5,661 characters. No other Rede, Beitrag or withheld Rede changes in any of the 806 sittings held, and the number of Reden stays the same everywhere (20/25: 115). The speech-counting rule goes from version 9 to 10, so a store built before this version owes one `--offline --repersist`; until then the facts, export and offline render refuse it.

### Fixed

- **A `<name>` element whose whole text is one pair of parentheses, with no parenthesis inside, is read as a stage direction, not a chair turn.** The speaker before it goes on. A chair label that holds a parenthesis, such as a constituency in "Norbert Müller (Potsdam) (DIE LINKE):", is read as before. The rule is an amendment to ADR 0004; the source fault is listed as E12 in `docs/source-errors.md`, and `docs/data-methods.md` describes it for readers of the data.

## [0.46.36.0] - 2026-11-21

The sheet for checking vote links by hand now covers the 806-sitting reference store, and the store refuses a few more ways a report could place a vote wrongly. No stored figure, vote link, page or export changes. Running the new checks on all 806 cached reports of the reference store refuses none of them.

### Added

- **The review sheet takes the sittings fetched since it was written.** 18/62, 18/90 and 21/107 to 21/109 entered the store on 2026-11-20 and 2026-11-21. Their 9 links join the sheet as batch `nov21`, so it now lists 408 of the 710 links in 201 review units. The 399 rows written before are unchanged, and the reviewer notes name vote 1046 (21/109) as one to read first.
- **`scripts/vote_link_review.py` takes several later batches.** `--batch-protocols` and `--batch-name` can be given more than once, one name per list. Each batch is drawn on its own, in the order given, so a batch added later changes no earlier draw. Two batches with one name, or one sitting in two batches, are refused.

### Changed

- **The store refuses a vote that sits both under an agenda item and among the sitting's unattached votes.** A reader of the unattached votes would have shown it twice.
- **A misplaced vote gives one error instead of two.** A vote the rule attaches to no agenda item, held under one anyway, used to be named twice, which could push a third fault out of the three errors shown.
- **A vote without an id in the DIP records is refused when the report is loaded, with the protocol number.** Before, the store refused it later, with an error that named no sitting.
- **The parser and the vote links read printed Drucksachen through one host check,** so they cannot disagree about which link counts as a Drucksache.

## [0.46.35.0] - 2026-11-20

The sheet for checking the links between roll-call votes and agenda items by hand is written for the 801-sitting reference store. It lists 399 of the 701 links in 195 review units, with notes for the reviewer beside it. No link, figure, page or export changes. The rule that makes the links is untouched, and the verdict columns of the sheet are still empty. On the 718 sittings held before the restored ones came back, the sheet picks the same 329 links the plan sized; the 83 restored sittings add 70.

### Added

- **The review sheet and its notes.** `docs/plans/vote-links-review.tsv` holds every vote linked to more than one agenda item (17 votes, 61 links), every agenda item with more than one vote (105 items, 292 links), all 20 links made by title, and 60 randomly drawn plain links. `docs/plans/vote-links-review-summary.md` explains each column, lists the rows that look wrong at first sight and says how to run the review.
- **Rows from the restored sittings are marked and sampled on their own.** `scripts/vote_link_review.py --batch-protocols` takes a list of sittings; their rows carry `t4` in a new `batch` column, and the random draw takes 10 of their 51 plain links after drawing the same 50 as before from the other sittings.

### Changed

- **The sheet settles the tally for 172 more rows.** A protocol prints the result table after the chair reads the result, so the same tally stood twice in the text and the sheet gave up on it. The table no longer counts as a second match: 379 rows now show one place for the tally (209 before), 9 show several and 11 none.
- **Two votes of one sitting with the same tally show no announcement.** The text cannot say which vote an announcement belongs to, so the sheet marks both as ambiguous instead of showing one vote's numbers on the other's row. This applies to 9 rows.

## [0.46.34.0] - 2026-11-20

The dataset's codebook now says how this dataset relates to four others and how to join it to one of them. DATA.md gains the section "Vergleich mit anderen Datensätzen und Verknüpfung": a table for this dataset, CPP-BT, GermaParl, ParlLawSpeech and BTVote, read from each project's own pages on 2026-11-20, and the rules for joining by the Bundestag's own Rede and Redner ids. A second document says what main and stable data releases are. No figure, page or stored value changes; this is text only.

### Added

- **A comparison table in DATA.md.** It gives version, coverage, unit, links, identifiers and licence for the five datasets, with the sources and the date read. A cell nobody could check says so: ParlLawSpeech's codebook was not read. The section states that the projects are independent and not affiliated.
- **Join rules for `rede_id` and `xml_redner_id`.** `rede_id` is the Bundestag's `<rede>` id, and CPP-BT carries the same ids. The section explains the forms that are not Bundestag ids (`ID…:N` for a part the parser split off, `nested:…` for a Zwischenfrage, `annex:…`, and the Fragestunde without an id), the ` (neu)` suffix on five CPP-BT protocol numbers, and why a person is better joined by Rede id and surname than by Redner-ID alone.
- **What CPP-BT lists as a Rede and this dataset does not.** Measured on the 801-sitting reference store against CPP-BT 2026-09-19: 81,354 ids are on both sides in the 789 shared sittings, none of ours is missing there, and 2,311 are only there. 2,092 of those are declarations under § 31 GO, which this dataset leaves out by rule; the rest are 121 procedural units, 95 withheld Reden, 2 reprints and one motion. The Redner-ID agrees on 81,280 of 81,338 shared ids.
- **`docs/release-policy.md`.** A main release is every published data release; a stable release is a main release the owner reviewed, marked by a `stable-<version>` tag and a review record. The document lists what a release fixes (a release never changes, every moved figure is recorded, ids keep their meaning, withheld Reden are listed) and holds the text that replaces the pre-release section of `CLAUDE.md` after the first release.
- **A template for the review record,** `docs/release-reviews/TEMPLATE.md`, with one part per step of the release review checklist.

### Changed

- **Step 5 of the release review checklist checks the new section:** the table when its date is older than six months or CPP-BT has a newer version, and the measured figures against the comparison's own output.
## [0.46.33.0] - 2026-11-20

The parser can now read sittings 18/62 and 18/90, the last two that waited for a parser rule. In both, Vizepräsidentin Petra Pau asks follow-up questions in the Fragestunde and the protocol prints her with her office, which no counting rule covers, so each sitting stopped at the role check. Her questions now count as questions of her Fraktion. No stored figure, page or export changes. Parsing all 801 cached sittings of the reference store with the old and the new parser gives identical output. The two sittings are not in the store yet; they still need one online run to acquire their agenda and document links.

### Added

- **A Vizepräsidentin or Vizepräsident printed with a Fraktion at a Fragestunde speaker line asks for that Fraktion.** The turn is stored as a `fragestunde_frage` without a Sprechrolle. This is Petra Pau's three follow-up questions in 18/62 and one in 18/90. A Präsident, an Alterspräsident and a presidium member printed without a Fraktion are still not read there, and such a sitting still stops.
- **The same line is Sitzungsleitung when that person presides.** If the last chair line before it names the same first and last name, the words are the chair's and are not stored. This is one line in 18/62, where the protocol prints a turn of Vizepräsident Johannes Singhammer as "Johannes Singhammer (CDU/CSU):" between two of his chair lines. It is listed as source error E11 in `docs/source-errors.md`.
- **Measured on the two sittings' XML, without any online request:** 18/62 gives 11 Reden and 160 Beiträge (Fragestunde: 65 questions and 65 answers, where the old reading gave 62 and 69), 18/90 gives 13 Reden and 120 Beiträge (40 and 38, before 39 and 39). Neither has a withheld Rede, and neither day has a roll-call vote.

## [0.46.32.0] - 2026-11-20

The store no longer records an unknown length as zero. When a Rede, a Beitrag, a withheld Rede or one of its turns reaches the store without its paragraph, character or word count, the sitting now stops with an error, and the store stays as it was. Before, the store wrote 0, which reads as a real empty text. No figure, page or export changes. The parser sets every one of these counts, and re-persisting all 801 sittings of the reference store with the old and the new rule gives the same rows: 61,284 Reden, 45,389 Beiträge, 102 withheld Reden and 170 of their turns. Every count column is equal by id, and 0 of 1,944 fact values moved.

### Fixed

- **A missing Rede, Beitrag or withheld count stops the sitting instead of being stored as 0.** This covers `paragraph_count` and `char_count` of a Rede, `char_count` of a Beitrag, `char_count`, `word_count` and `nested_word_count` of a withheld Rede, and `char_count` and `word_count` of its turns. A count of 0 that the parser really measured is still stored as 0.

## [0.46.31.0] - 2026-11-20

The source cited under a Fakt der Woche is now found by the id stored with the fact, so an agenda item or speech the protocol prints without a page number is cited like any other. Two notes that could print the word "None" now say what they mean. No published figure, page or export changes. On the 801-sitting reference store, 316 of 317 agenda-item citations resolved before and all 317 resolve now; every one that resolved before resolves to the same agenda item. The one that changes belongs to a fact held back below its floor (20/97, week 2023-W16), so no page shows it. All 1,555 speech citations resolve as before.

### Fixed

- **A fact citing an agenda item or speech without a printed page keeps its source.** The citation used to be looked up by page, and a page the protocol does not print never matched, so the card was left out with "Quelle nicht mehr auffindbar". It is now looked up by the cited row's own id, still checked against the sitting.
- **A gap note handed no count of withheld Reden says "Sitzung N: Reden zurückgehalten"** instead of "None Reden zurückgehalten". No build reaches this today: every withheld-Reden gap carries its count.
- **The vote panel's note on a re-filed member reads "dort Unbekannt"** instead of "dort None" when the linked Bundestag page gives that member no group.

## [0.46.30.0] - 2026-11-20

The parser now refuses two source shapes it used to read by guess, and it places Reden printed outside any agenda item by one rule. No figure, page or export changes. Parsing all 801 cached sittings of the reference store with the old and the new parser gives identical output, and neither refuses any of them.

### Fixed

- **A source Rede id containing a colon stops the sitting.** The parser names the parts of a split Rede "id:1", "id:2", so a source id already shaped like that could hide an unread Rede from the check that every Rede in the XML is accounted for. Such a sitting is now refused as a source error with its number in the message.
- **A Rede that two Inhaltsverzeichnis blocks list at different pages stops the sitting.** The later page used to win silently, so a Rede's page citation could depend on block order. Now the sitting is refused, and the message names both pages.
- **Reden printed outside any agenda item are grouped by their Inhaltsverzeichnis title.** In 18/44, 18/49 and 18/89 the source prints Reden directly in the Sitzungsverlauf. Consecutive Reden listed under one title now share one agenda item even when the title appears in two blocks, and an untitled block beside a titled one no longer counts as a second title and refuses the sitting.

## [0.46.29.0] - 2026-11-20

The check that stops two people printed under one Redner-ID from being filed as one person now catches cases it skipped, and a reviewed speaker is honoured wherever the build attaches an abgeordnetenwatch profile. No figure, page or export changes. On the 801-sitting reference store the check still compares 53 of 1,591 Redner-ID records and refuses none, and no stored speaker name is read differently.

### Fixed

- **A name printed as an office alone is compared with the other names under its Redner-ID.** "Bürgermeister" or "Senatorin" used to be skipped, so it could never show that a Redner-ID covers two people; the build now stops and asks for a review when such a name shares no word with the others.
- **More offices count as offices, not as names.** Vizekanzler(in), Staatsrat and Staatsrätin, and titles ending in -beauftragte(r) or -bevollmächtigte(r) ("Wehrbeauftragter", "Landesbevollmächtigte") no longer make two different people look like one because both hold the office. Bundeskanzler(in) stays a whole word, since Kanzler is a real surname.
- **An office-like surname still links a person's own spellings, but never two different people.** "Karl Bürgermeister" and "K. Bürgermeister" are one person; "Sieling Bürgermeister" and "Bovenschulte Bürgermeister", or "Karl Bürgermeister" and "Anna Bürgermeister", stop the build for review.
- **A reviewed speaker is found by the same Rede id the store uses.** When an abgeordnetenwatch profile is found under a Redner-ID two people share, the build looks up who spoke by the Rede id as stored (spaces tidied, or the generated id of a Rede printed without one), including in the list of an agenda item's first five speeches, so a profile the review gives to someone else is no longer attached.

## [0.46.28.0] - 2026-11-20

A build that is handed the wrong sitting's XML now refuses it as a source error every time, and an unknown `<fraktion>` spelling points to the spelling list instead of telling the operator to delete or re-fetch a good file. These are refusal paths and messages; no stored figure, page or export changes. Parsing all 801 cached sittings of the reference store with the old and the new agenda rule gives the same agenda items in every sitting.

### Fixed

- **An online build checks which sitting an XML belongs to before it parses it.** A file whose root names another Wahlperiode or Sitzung is refused as a rejected source naming both sittings, even where the parser would have stopped first on the reviewed list or the Rede reconciliation of the wrong sitting. A DIP record without a dokumentnummer is refused by name instead of with a half-empty sentence, and a body that is not well-formed XML is still a source refusal.
- **An unknown `<fraktion>` spelling names its fix,** online and on an offline replay: add the spelling to `derive._SPELLINGS` if it names a known Zusammenschluss, and record the source error in `docs/source-errors.md`. Before, a replay called the file corrupt and said to delete it and run `--fetch-xml`, and the replay's fix line said to re-fetch the sitting; both bring back the same XML.
- **The rule that moves annex Reden out of the Sitzungsverlauf removes only the agenda items it emptied.** An agenda item the protocol prints without content stays, as in 21/18, 21/28, 21/42, 21/45 and 21/93; only 18/158 triggers the rule, and its agenda is unchanged.

## [0.46.27.0] - 2026-11-20

The operator tools refuse bad input with a message instead of a traceback or a quietly wrong report, and the MdB-Stammdaten download can no longer be redirected off bundestag.de and has a total time limit. These are scripts run by hand around a build; no stored figure, page or export changes.

### Fixed

- **The MdB-Stammdaten download stays on bundestag.de and gives up after five minutes.** A redirect is followed only to `https://www.bundestag.de/`; plain http or another host is refused and the cached file kept. A body of declared length must arrive within five minutes, also when the server sends one byte per read just inside the 60-second socket timeout; a chunked body or a slow header phase can still run past the limit. A cached zip larger than the 32 MiB download cap is refused before it is read.
- **The store gate, the demo site builder and the abgeordnetenwatch match-share script stop at startup when `scripts/reviewed_units.json` is missing or malformed,** naming the file to repair, instead of failing halfway through a replay. A failed clone in the store gate ends with `ERROR [gate]` and exit 2 instead of a traceback.
- **The CPP-BT comparison refuses a known-differences file that would hide real differences.** An `only_theirs` row without a `rede_id` would have marked every Rede only CPP-BT holds as known; it is now refused. A known-differences file that is not UTF-8 and an export whose deflate stream is corrupt also stop with exit 2.
- **The store value comparison reports a missing side honestly.** Its vote groups section shows a store as unavailable when it lacks the vote figures as well as when it lacks the group counts, and a disk error while unpacking a recipe copy is no longer read as "no copy".
- **The abgeordnetenwatch match-share script measures what an online run would do.** The offline estimate counts only the Redner-IDs without an answer in the answers file. A store whose Mandat table holds no Wahlperiode 18 and 19 rows (built with a narrower `--roster-wahlperiode`) falls back to the MdB-Stammdaten zip, or stops when there is none, instead of moving every WP 18/19 MdB out of the first match tier. A hand-edited answers entry without the fields a rerun reuses is refused. Its cache files follow the umask instead of being world-readable.
- **An unreadable store now says how to rebuild it:** run `--offline --repersist`.

## [0.46.26.0] - 2026-11-20

The rule that links a roll-call vote to its agenda item now reads the Drucksachen printed under an agenda item the same way the store and the dossier do, and the store refuses a report that would silently lose a vote. No link, page or stored figure moves. Over the 801 cached reports of the reference store, 0 of 8,189 agenda items get a different set of printed Drucksachen and 0 reports fail the new check.

### Fixed

- **A number read off a quoted news-site link no longer counts as a Drucksache printed under an agenda item.** A report cached before the parser checked the link's host can still hold such a number. The vote-link rule and the vote-link review sheet now skip it, as persist and the dossier already did, so it can neither link a vote nor show in the sheet's shared column.
- **A report that would drop a vote is refused.** A fetched vote that belongs to no agenda item has to be listed among the sitting's other votes, because those two places are all the store keeps. A report that holds it in neither is now refused with the vote's id, instead of being stored without it. An `--offline --repersist` places the vote correctly.

### Changed

- **The title comparison behind the vote-link rule lives in the vote-link module.** It matches exactly the same titles as before. The vote linker no longer imports the protocol parser, which removes the last import cycle in `scripts/`.

## [0.46.25.0] - 2026-11-20

The week radar's RSS titles keep their words apart and drop characters that make a feed unreadable, the build warning about a refused site address no longer prints any part of a password, and an Antrag passage that the advance-copy watermark interrupts mid-line is quoted instead of refused. The Antrag extractor moves from version 9 to 10, so a store persisted with version 9 is refused until `--offline --repersist`; on the saved corpus of 112 Antrag texts no quote changes. DATA.md now names the MdB-Stammdaten beside the roll-call data as data whose redistribution is still an open question: the DATA.md bytes of every export change, no figure does.

### Fixed

- **RSS item titles keep their words apart.** A vertical tab, a form feed or one of the separator characters U+001C to U+001F between two words of a title was deleted, so the words ran together ("Titelmit"); it now becomes a space. A lone surrogate and U+FFFE or U+FFFF are dropped from the RSS text like the other characters XML forbids.
- **The warning for a refused site address shows only the scheme and the host.** A `BUNDESTAG_PULSE_SITE_URL` that fails the check was printed whole, or hidden whole when it held an "@". The build log now shows `scheme://host/`, `***@host` when the value carries a user and password, `***` as the host when an "@" sits after the host part (the host read from such a value can be part of the password), and `ungueltig` for a value that cannot be read. The query, fragment and path are never shown.
- **An advance-copy watermark in the middle of a line no longer stops an Antrag passage from being quoted.** After "Vorabfassung – wird durch die lektorierte Fassung ersetzt." and a space, the next text started with a blank, which reads as a list item whose marker the text lost, and the passage was refused. The watermark now goes together with the blanks after it.

### Changed

- **DATA.md names the MdB-Stammdaten as an open redistribution question.** Its sources paragraph named only the roll-call data. It now names both, and cites ADR 0003 for the roll-call data only, since the ADR does not cover the MdB-Stammdaten yet.

## [0.46.24.0] - 2026-11-20

The data release script is stricter before its first real publication. A release now carries exactly the licence string its commit's `LICENSE-DATA.md` states, and a few inputs that could slip through are refused. No stored figure, page or export value changes, and no release has been made yet.

### Changed

- **A release refuses any licence string other than the committed one.** The dry run and `--publish` compare the export's licence string with the short string under "## Short string" in `LICENSE-DATA.md` at the export's commit, and refuse a mismatch. This includes a deliberate `--data-license` override and a leftover `$BUNDESTAG_PULSE_DATA_LICENSE`. Builds and exports still accept the override; only a release refuses it. The older "the export carries no licence string" refusal and its dry-run notice are gone, because the new check covers them.

### Fixed

- **A release version written with non-ASCII digits is refused.** Arabic-Indic or full-width digits no longer pass as a calendar version.
- **The changes file of a release refuses numbers JSON cannot hold.** `NaN`, `Infinity` and a number past the float range such as `1e999` are refused when the file is read. `changes.json` is written with no non-finite value.
- **The Daten page explains every revision that is not a bare 12-digit commit.** It used to add the "local changes" note only when the revision held a hyphen. A short or upper-case revision from a hand-given manifest now gets the note too. A revision that is not text no longer crashes the page.
- **The `-dirty-` revision no longer depends on four more of the reader's git diff settings** (blank-line, prefix and submodule settings). The settings that decide whether a file counts as changed at all (`core.fileMode`, `core.autocrlf`) are left to the checkout. A clean checkout on a file system without exec bits therefore keeps its bare commit.
## [0.46.23.0] - 2026-11-19

The check that keeps local file paths out of a published site now catches paths under a mount point, a downloaded release given as the build store is refused before anything is read from it, and a stale cached report of an excluded sitting no longer stops every build. No stored figure, page or export changes. The path check flags 0 lines of the 10,639 files of the reference site, before and after.

### Fixed

- **A local path under a mount point stops publication.** `/Volumes/Data/Users/…`, `/mnt/c/Users/…` and `/System/Volumes/Data/home/…` passed the check before. `/Users/` and `/home/` are now flagged anywhere in a line except inside a web address (`https://` in any case, a protocol-relative `//host.` link or `www.`). The address ends at a space, a quote or an angle bracket, also when the space or quote is written as `&nbsp;` or `&quot;`, so a path after a link is still caught. `www.sr.de/sr/home/…` in a quoted speech stays allowed.
- **A downloaded release given as `--database-path` is refused up front on every read.** The offline render, the online pre-check, the Abgeordnete pages, the read after a rebuild and the Daten export now refuse an exported distribution SQLite with the "distribution copy" message, as the rebuild already did. An offline render of such a file stops before any page is written, earlier than before.
- **A stale cached report of a sitting on the exclusion record no longer stops the build.** A report of an excluded sitting with an old vote shape stopped online, backfill and offline runs with "ERROR [cached input]", whose suggested re-fetch could acquire nothing for an excluded sitting. It now loads and is dropped with the exclusion as before. The same report of a sitting not on the record still stops the build.

## [0.46.22.0] - 2026-11-19

When an MdB's Mandat appears in the MdB-Stammdaten before their Fraktion does, a roll-call vote on those first days keeps the group the Bundestag page gives instead of being moved to fraktionslos. No figure moves on today's file. An offline replay of the reference store against main gives the same 157 re-filed Stimmen in 87 roll-calls, and no group count, member Fraktion or stored fact changes.

### Fixed

- **A Mandat the Stammdaten list before any Fraktion or Gruppe record no longer proves fraktionslos.** The correction of misfiled roll-call members moved a member to fraktionslos on any Mandat day no membership covered, including the days before the file entered their Fraktion. It now moves nobody before an MdB's first Fraktion or Gruppe record in that Wahlperiode, an explicit "Fraktionslos" record included. Leaving a Fraktion still proves fraktionslos, as for the six MdBs corrected so far.
- **An MdB with two Mandate in one Wahlperiode keeps the proof of the first one.**

## [0.46.21.0] - 2026-11-19

Two budget debates of Wahlperiode 18 on the data protection commissioner's Einzelplan now carry the Politikfeld Digitales, as the same debates do in Wahlperiode 19 to 21. On the 801-sitting reference store, the agenda items of Wahlperiode 18 with a Politikfeld go from 1,443 to 1,445 of 2,381 (60.60% to 60.69%). The schema and the export format stay as they are.

### Fixed

- **Einzelplan 21 of Wahlperiode 18 is tagged Digitales.** The items "b) Einzelplan 21 Bundesbeauftragte für den Datenschutz …" of the sittings 18/138 and 18/201 had no Politikfeld (stored as `untagged` with source `einzelplan_unknown`), because the budget table had no entry for that Einzelplan in Wahlperiode 18. They now read `Digitales` with source `einzelplan`. The two sitting pages show the tag on the next render; the stored table `agenda_item_politikfelder` and its CSV export show it after the next `--offline --repersist`. The two items hold 25 Reden with 192,790 characters.
- **No other tag moves.** A replay of the tagging over all 801 sittings changes these two rows and nothing else: no vote tag, and Wahlperiode 19, 20 and 21 stay at 2,045 of 2,629, 1,750 of 2,109 and 903 of 1,070 agenda items with a Politikfeld.

## [0.46.20.0] - 2026-11-18

An online build that asks DIP again for a Vorgang no longer loses the title and summary it had cached, and the private directory beside a published site is no longer listable by other users. No stored figure moves, because offline replays do not ask DIP. An offline build of the reference store whose private directory was left world-readable still exports and ends with that directory closed to others.

### Fixed

- **A Vorgang asked for again keeps the cached fields DIP's answer leaves empty.** A vote's "Worum es geht" kept losing its title and summary when an online build refetched a Vorgang still without a Sachgebiet and the answer lacked them. The Sachgebiet and Sachbegriff lists are still replaced by the fresh answer.
- **The private directory beside a published site is closed to other users.** A directory left readable by group or others (an export run under the usual umask made it so) is set back to owner-only, so the names of the staged store copies inside are not listed to others. A symlinked or foreign private directory is refused before the export creates anything in it.
- **A CSV export that cannot set its file permissions leaves no half-written temporary file behind.**

## [0.46.19.0] - 2026-11-18

The Daten page's report link, the Impressum's contact details and the repository's own checks now say what is true. No stored figure or export changes. An offline render of the reference store with a `mailto:` report address writes the footer link "Datenfehler melden", without "(GitHub)".

### Fixed

- **The Daten page's "Datenfehler melden" link says "(GitHub)" only when it goes to github.com.** A `mailto:` address or a site path given as `--data-issues-url` was labelled GitHub before.
- **An operator e-mail whose name part holds `?`, `&`, `%` or `=` is refused.** The address becomes a `mailto:` link on the Impressum, where `?cc=` or `&bcc=` would add recipients. The build stops with "email is not an e-mail address" before any page is written.
- **An operator URL with a space anywhere in it is refused**, like one with a user or password.

### Changed

- **The authored codebook inputs (`LICENSE-DATA.md`, `docs/data-methods.md`, `scripts/data_dictionary.json`) are checked out with LF line endings on every machine**, so the exported copies equal the bytes the release commit holds.
- **`operator.json` and `operator.local.json` are ignored by git**, so a local operator file with a name and postal address is not committed by accident.
- **README and the design docs point to `PRODUCT.md` and `DESIGN.md`**, which replaced the deleted product design document.
## [0.46.18.0] - 2026-11-18

The test suite now checks three rules in `scripts/` that reviews used to catch by hand. They cover how a script opens a SQLite file, where a missing value could be published as a zero, and which modules may import which. Each failure message says why the rule exists and how to fix the cause. No stored figure, export or page changes in this release; only the way scripts open SQLite files changed, and the store comparison now reads the right store under an unusual path.

### Added

- **Only the build store's own opener can write to an existing database.** `scripts/sqlite_open.py` opens any SQLite file read-only, or creates a new one. `persist_dip_pulse_store.connect`, which refuses a downloaded distribution copy and turns on foreign keys, stays the only way to write an existing store. A test fails when a script opens SQLite any other way or attaches a second database.
- **A new `x or 0`, or a SQL `= ?` on a store column that can be NULL, fails a test unless it is listed with a reason.** The 86 existing `or 0` expressions are frozen in a list that only shrinks. Each of the 11 existing comparisons is listed with why it is right, or with the fix it waits for.
- **Every module in `scripts/` belongs to a layer, and an import that goes up a layer or sideways fails a test**, as does a new import cycle.

### Changed

- **The facts engine's staged copy of the store now has foreign keys on**, as the rebuild's staged copy already had.
- **The export reads its finished snapshot read-only.**

### Fixed

- **The store comparison and the store gate read the right store when its path contains `#`, `?` or `%`.** They built the SQLite address from the raw path, so a `#` or `?` opened an empty database in place of the store, and a `%20` failed to open.

## [0.46.17.0] - 2026-11-18

The Sitzungskalender line and the week-radar RSS feed now handle a calendar that lists a week twice, a cache stamped in the future, a stray control character in a title and a feed base URL carrying a user and password. No page or stored figure moves on the reference store. Its cached calendar (22 Sitzungswochen for 2026 and 21 for 2027, from 2 .ics files) lists every week once. An offline render of it with a site URL set writes a well-formed feed of 12 weeks, and the header still reads "Nächste Sitzungswoche: 23.–27. November 2026 (KW 48)".

### Fixed

- **A Sitzungswoche listed twice in the Bundestag calendar, or split into two events, counts once.** Before, ten events for five weeks passed the check that a year lists at least ten weeks, and a doubled week was stored twice.
- **A calendar cache stamped in the future is refreshed.** Before, a cache written while the clock ran ahead counted as fresh until the clock caught up with its stamp.
- **A control character in a heading or title no longer makes the whole RSS feed unreadable.** Characters XML forbids are dropped from item titles, links and descriptions.
- **An RSS item's date range reaches a Sondersitzung on the weekend when the sitting's date carries a time.**

### Changed

- **A feed base URL (`BUNDESTAG_PULSE_SITE_URL`) with a user or password, whitespace or a control character is refused.** The build writes no RSS and warns, as for any invalid URL. A refused value containing `@` is not shown in the warning, so the password never reaches the build log.

## [0.46.15.0] - 2026-11-18

A site rendered offline can no longer show vote panels filed from a different MdB-Stammdaten file than the one its store was built from, and a refresh can no longer move the seat tables back to an older file. Nothing moves on the offline replay of the 801-sitting reference store against main: no vote, group count, Rede or Fakt changes, the store records the same Stammdaten file, and a plain offline render of it runs as before.

### Fixed

- **A plain offline render stops when the cached MdB-Stammdaten file is not the one the store was built with.** This also covers a file missing for a store built with one, or a file present for a store built without one. It names both files' Stand and says to rebuild with `--offline --repersist`, before any page is written. Before, the vote panels could file Stimmen by one file while the store's counts came from another.
- **A downloaded MdB-Stammdaten file older than the cached one is not used.** The cached file stays and the build warns. Before, a server handing out an older file replaced the newer one, and the seat tables and the Stand on the Daten page moved backwards.
- **The stored fingerprint of the MdB-Stammdaten file names the exact bytes the seat tables came from.** The file is read once, so a file replaced mid-build can no longer pair the seat rows of one file with the fingerprint of another.

### Changed

- **An MdB-Stammdaten file that declares entities, or carries an implausible date, is refused.** A file whose header declares its own DTD entities is refused before it is parsed; the Bundestag's own header, which only names an external DTD, still reads. A Stand before 2017 or more than a day in the future is refused too.
- **The store gate's rebuilds use the input store's MdB-Stammdaten file**, so they file Stimmen the way the input store does. Under `--persist-only`, only a person cache it cannot read is reported as a gate error; any other failure keeps its traceback. An input store the current code cannot read now fails the gate with its cause instead of ending it without a receipt.

## [0.46.14.0] - 2026-11-18

The store comparison that checks a data correction (`scripts/compare_store_values.py`, the README's "Validate a data correction" recipe) now shows a Stimme filed under another group even when no vote outcome and no Abweichler changes. No stored figure, export or page changes in this release. On a copy of the 801-sitting reference store with one member of vote 1000 moved from SPD to fraktionslos, the report names exactly that vote, both groups' counts and that member; on two copies with no change it reports 0 of 657 shared votes moved.

### Added

- **A "vote groups" section compares every vote both stores hold, group by group.** It lists each group whose Ja, Nein, Enthaltung, nicht abgegeben or total count moved, and each member whose counted group or listed group moved, old and new.
- **Votes held by one store only are named.** The vote outcome section counts them and lists their ids; before, they moved the distribution rows with no line of their own.

### Changed

- **A member found in one store only is listed apart and no longer counts as an Abweichung move.** A changed member list showed up as "abweichung moved" before, even when no flag moved.
- **A member row with no matching person row is counted under its own id.** Before, it dropped out of the Abweichung counts without a word.

### Fixed

- **A damaged or truncated export copy reads "unavailable" instead of stopping the report with a traceback.**
- **An export manifest naming a path instead of a file name is refused**, so the comparison never reads outside the export directory.
- **When the second store cannot be opened, the first is closed before the script exits with code 2.**

## [0.46.13.0] - 2026-11-18

The abgeordnetenwatch client fails cleanly where it used to stop a build, and a speaker printed under a merged Redner-ID is now looked up by the right id. Nothing changes offline: the reference store holds no abgeordnetenwatch data, and profiles are only looked up on an online update. On the next one, Svenja Schulze's 10 Reden in 21/18, 21/24, 21/25, 21/28, 21/44 and 21/45, printed under the merged record "11005217 999990074", are looked up under her id 11005217. Before, the whole merged value was sent, which matches no profile.

### Fixed

- **A dropped connection, a timeout or a reply cut short no longer stops a build with a traceback.** Each counts as a failure, and after 8 in a row the client stops asking for the rest of the run. Nothing is cached for a failed lookup, so the next build asks again.
- **A speaker printed under a merged Redner-ID is looked up by its first id**, as the rest of the build already reads it.
- **A resolver that is switched off never asks the API.** It answers from its cache only.
- **The cache and the answers file are written through a temporary file of their own.** Two runs no longer share one temporary file, and a run stopped mid-write leaves the previous file whole.

### Changed

- **An HTTP 429 waits 60 seconds before each retry, up to 4 retries.** The old exponential back-off was capped at 60 seconds anyway.
- **The match-share measurement asks by the first id of a merged Redner-ID, as the build does.** Its M5 check no longer looks the raw value up, so the `merged_hit_by_first_not_by_raw` count is gone. It refuses a malformed answers file with exit 2, naming the file and the id, and it keeps the name searches already answered when a run is cut short.

## [0.46.12.0] - 2026-11-18

Four rules that decide whose abgeordnetenwatch profile, roster record or page link a speaker gets are now strict where they were loose. On an offline replay of the 801-sitting reference store against main, nothing moves: every table's row count, every vote and Rede, the person pages and `abgeordnete.json` are the same, and all 91,658 speaker units in the 802 cached reports keep their profile. Each rule closes a gap no stored sitting reaches today.

### Fixed

- **A profile found under a Redner-ID the Bundestag printed for two people reaches only its owner.** When cached sittings are read again, a profile is taken from, and copied to, only the occurrences of the person the corrections file names as that id's profile owner, by printed name or by the name reviewed for that occurrence. Before, a profile matched by name could pass from the profile owner to another person printed under the same id, such as from de Maizière to Steinmeier's address in 18/223.
- **A re-issued DIP person record is kept from an older store only if it was a roster record.** A record a sitting merely sampled under the old id is no longer carried forward with roster fields it never had.
- **A speaker link that carries a re-issued DIP id reaches the successor's page also for a person in a reviewed partition.** Before, only the plain DIP key was aliased.
- **A DIP person record whose Wahlperioden are not a list of numbers no longer cuts a Bundestag period.** A Land office excludes a Bundestag seat in the same Wahlperiode, so such periods are cut from a person's MdB periods; a role with an unreadable Wahlperiode now cuts nothing instead of being half read. On the cached records, the cut is the same for all 1,949 persons.

## [0.46.11.0] - 2026-11-18

The 83 sittings restored on 2026-11-17 are now measured against outside sources, and the record names every figure that moved, old and new. The reference store holds 801 sittings, up from 718. Of the 737 roll-call votes the Bundestag lists from WP 18 on, 727 are stored under their own date; the other 10 fall on 18/20, which stays out, or on two sittings newer than the store. Every restored sitting stores exactly the agenda items its XML prints, 8,189 in all. The abgeordnetenwatch match share of WP 18 and 19 Reden is 98.34% (98.27% on the earlier 400-sitting store), and no speech of ours is missing from CPP-BT. No code, export or page changes in this release; the measurements and their receipts are in `docs/plans/t4-acquire.md`.

### Changed

- **The CPP-BT comparison reads 77 more speeches as known differences.** Forty are units the project reviewed and files as procedure or chairing on purpose: the presidium elections of 18/1 and 19/1, the chancellor's election and the oaths of 19/19, two acceptances (19/68 and 19/158), and the chair's Sitzungsleitung in 19/1 and 19/19. The other 37 are the § 31 declarations 18/158 prints in its Sitzungsverlauf. A release review now has only the length ratios left to read by hand.
- **The source error E4 records its scale on the restored sittings.** 157 Stimmen in 87 roll-calls count for the group the Stammdaten prove on the vote's day, 57 of them in restored votes, all in the windows E4 already names.

## [0.46.10.0] - 2026-11-18

The check that refuses a build when the Bundestag prints one Redner-ID for two people no longer treats an office as a shared name. Before, two people printed under one Redner-ID with the same office in the name fields, such as "Dr. Carsten Sieling, Bürgermeister" and "Dr. Andreas Bovenschulte, Bürgermeister", shared the word "Bürgermeister", so the check filed both under one person. It now ignores office words and the punctuation around them, as it already ignored titles and name particles. The person corrections file also refuses three more mistakes before a build starts. On an offline replay of the 801-sitting reference store against main, no figure, person or page moves and no Redner-ID is refused. The check keeps its old limit. Two people printed with a word in common other than the office, such as the ministry's name, are still not told apart.

### Fixed

- **An office printed in the name fields no longer makes two people one.** The check ignores office words when it compares the names printed under one Redner-ID: Bürgermeister, Senator, Minister, Präsident and Staatssekretär with their compounds and feminine forms (Innenminister, Ministerpräsidentin), plus Parl., Stellv., Regierender, MdBR and similar. Brackets and commas around a word are stripped too, so "(Bürgermeister)" and "Bürgermeister," count as the same word. A real surname such as Meister still counts.
- **The person corrections file refuses three more mistakes.** It refuses one own id given to two people, a DIP own id written with leading zeros or as 0 ("dip:007", "dip:0"), which would miss the roster or the page link, and a DIP own id for the person who keeps a shared Redner-ID's profile, which would collide with that person's roster record.

### Changed

- **A registry rebuild reads the speaker records twice instead of three times.** The Redner-ID check now uses the read the merges already make. The successor map for re-issued DIP person records is built once per corrections file instead of on every lookup.

## [0.46.9.0] - 2026-11-18

Every Fraktion the parser reads from a Plenarprotokoll is now checked against the Fraktionen and Gruppen we know, so a stray string can no longer become a group of its own in a per-Fraktion count. Two such strings were stored. 18/222 printed the start of Dr. Astrid Freudenstein's reply inside her Fraktion ("CDU/CSU: Ich glaube, ich habe auch nicht gesagt – –"), and 19/60 printed the Land "Bremen" as the Fraktion of Bürgermeister Dr. Carsten Sieling. On an offline replay of the 801-sitting reference store, contributions naming CDU/CSU go from 5,713 to 5,714, Bundesrat Reden with no Fraktion from 108 to 109, and the parties table from 11 rows to 9. Each Redeanteil holds, because Sieling's Rede already counted for the Bundesrat by its Sprechrolle. Nothing else moves, and all 727 votes read as before. A store built before this keeps the two values until its next `--offline --repersist`.

### Fixed

- **A Fraktion followed by spoken text reads as that Fraktion.** Freudenstein's Erwiderung in 18/222 counts for CDU/CSU, as CPP-BT has it.
- **A Land's name beside a Bundesrat member who speaks for that Land is no Fraktion.** Sieling's Rede in 19/60 counts for the Bundesrat with no Fraktion, like every other Bundesrat Rede.
- **Any other `<fraktion>` value that names no Fraktion we know refuses the sitting,** naming the speaker. None of the 801 cached sittings does. Two spellings the Bundestag prints where no Rede is read yet ("CDU/ CSU", "BÜNDNIS90/DIE GRÜNEN") count as known.
- **An official "Antrag angenommen" is read as the ballot's word only on the chair's or DIP's evidence.** An inversion read only from a roll-call or Drucksache title no longer re-scopes the official result. A DIP decision bound to the ballot still does, also where a title agrees with it.
- **A malformed DIP record adds nothing instead of stopping the sitting,** and a tally written in other than ASCII digits is no tally. A vote that does not give a count no longer matches a DIP decision on that count as if it were 0. A rival vote with a missing count still blocks a match made on the tally alone.

## [0.46.8.0] - 2026-11-17

1,227 Reden in 39 sittings now carry their page. Their Inhaltsverzeichnis listed them under a title the sitting printed twice, such as "Tagesordnungspunkt II (Fortsetzung)" in 18/44, and the parser kept only the last block of each title, so the page of every Rede listed in an earlier one was lost. On an offline replay of the 801-sitting reference store, Reden without a page go from 1,643 in 46 sittings to 416 in 7. Agenda items without a page range go from 1,810 to 1,740, and those that hold Reden from 106 to 36. Beiträge without a page go from 19,792 to 19,664. No page or range that was already set changes, and no other figure moves. The 416 left are a separate gap: four sittings print every Inhaltsverzeichnis entry with an empty page, and three print Reden their Inhaltsverzeichnis does not list.

### Fixed

- **A Rede listed under a repeated Inhaltsverzeichnis title keeps its page.** Every block is read in source order, so a later block of the same title no longer hides an earlier one. Example: 18/44's `ID1804401300` now cites page 3952 B, and the agenda item "Tagesordnungspunkt II (Fortsetzung)" its range 3952 B to 3981 D.
- **A Rede outside any agenda item that two different Inhaltsverzeichnis titles list is refused.** It used to be filed silently under the first title. A Rede listed twice under one title is still placed once. No stored sitting has either shape.
- **A Rede outside any agenda item after another element is refused with the element's name.** The message used to say "after a TOP" whatever stood there.
- **The parser's mark for an agenda item it built from the Inhaltsverzeichnis can no longer come from the source XML.** A source element carrying it loses it before the parse, so it cannot be counted as such an item.

## [0.46.7.0] - 2026-11-17

The release script now refuses to publish while a sitting DIP lists with its XML is neither in the export nor on the exclusion record. Before, it only refused exclusions still waiting for acquisition or a rule, so a sitting a stopped acquisition run dropped from the record without storing it would have gone out unnoticed. On the reference export of 2026-11-16 the check names one such sitting, 21/107. A follow-up release's previous manifest is now checked against the releases actually published, not against this clone's tags. Only the release script and its checks change; no figure, export, page or schema does.

### Added

- **`--publish` refuses while a sitting DIP lists with XML is missing.** The script reads the DIP catalog the build leaves next to the exports directory (`plenarprotokoll-catalog.json`, or another file named with `--catalog`) and refuses, naming them, while a sitting from Wahlperiode 18 on that the catalog lists with an XML URL is neither in the export's `protocols` table nor on `coverage.excluded`. A sitting DIP lists without XML yet does not count. A dry run still builds the release directory and says what `--publish` would refuse. Every run refuses a catalog it cannot read or that was not fetched in full, and `--publish` refuses one that lacks a sitting the export holds, because such a catalog is older than the export.

### Changed

- **The previous manifest must be the latest published release, not the latest tag this clone knows.** Its version must be the newest `data-*` tag on origin (asked with `git ls-remote`, in a dry run too) and, with `--publish`, also the newest release gh lists. A clone that has not fetched, or holds a tag it never pushed, no longer decides which release came last. A tag left on origin without a release still gets the message that says how to delete it.

## [0.46.6.0] - 2026-11-17

The sittings T4 still has to acquire can now be stored without the build refusing on a speaker id the Bundestag printed for two people. The WP 18 run had stopped on two such ids, and the same name check run offline over the 719 stored sittings and the XML of the 83 T4 sittings finds exactly three; each now says who spoke, so the WP 19 run does not stop on the third. On the 719 stored sittings, one Rede moves: Thomas Heilmann's 2016 speech as Berlin Senator joins his own page. Persons 2,040 → 2,039, person pages 1,658 → 1,657, and the `erste-reden` fact of week 2018-W47 3 → 2, because his first Rede in our coverage is the 2016 one, not his first as an MdB in 2018 (the percentiles of 2018-W47, 2021-W25, 2021-W45 and 2021-W46 shift with it). The stub record goes (`mps` 6,387 → 6,386) and so does the fact's citation of the 2018 Rede (`fact_sources` 2,964 → 2,963); nothing else in the store moves.

### Fixed

- **Three speaker ids printed for two people now file each Rede under its own speaker.** `11004105` is Dr. Thomas de Maizière's id (also printed "Dr. Thomas Maizière" in part of WP 18), and 18/223 prints it for Bundespräsident Frank-Walter Steinmeier's address. `11002190` is Dr. Hermann Otto Solms's id, and 19/1 prints it for Präsident Wolfgang Schäuble's inaugural address. `999990055` is printed for Monika Heinold, Ministerin (Schleswig-Holstein), in 18/180 and for Thomas Heilmann, Senator (Berlin), in 18/183. Steinmeier's, Schäuble's and Heilmann's units land on their own Redner-IDs (`11004167`, `11001938`, `11004741`) and Heinold's on her DIP person (6983). A trusted abgeordnetenwatch profile found through the shared id does not travel with them.
- **An MdB whose own id the source also printed for a guest keeps that id.** A reviewed entry can name the id's holder: de Maizière and Solms keep their records, persons and profiles unchanged on the 719 stored sittings, and only the guest's address leaves. Without a holder, every de Maizière and Solms record would have been put under review.

## [0.46.5.0] - 2026-11-17

The release script closes five gaps it had to close before the first real `--publish`. A dry run and the `--publish` after it can now share one output directory, and a failed `gh release create` says how to recover. The script refuses a tag that already exists on origin, a commit id that a branch or tag of the same name could stand in for, a previous manifest that is not the latest release, an export older than the latest release, and an export file that changed after it was checked. Only the release script and its checks change; no figure, export, page or schema does.

### Fixed

- **A dry run no longer blocks the `--publish` after it.** A later run reuses an existing `data-<version>/` when its files are exactly the ones it builds, so `--publish` into the same `--output-dir` the same day publishes the rehearsed directory. A directory whose files differ (an extra or missing file, a symlink, a dry run from another day whose `changes.json` carries another date) is refused, naming the files and saying to remove it or use a fresh `--output-dir`. It is never overwritten.
- **A failed `gh release create` names the way out.** The directory is kept and the same command publishes it once the cause is fixed. The message names how to check for a tag or release gh left behind (`git ls-remote`, `gh release view`) and how to delete it, the local tag included.
- **A tag already on origin is refused.** `gh release create` attaches to an existing tag and ignores `--target`, so `--publish` now asks origin first and refuses when the tag exists or origin cannot be asked.
- **A branch or tag named like the export's commit can no longer stand in for it.** The 12-digit revision is looked up among commit ids only, and exactly one commit must match.
- **`--previous-manifest` must be the latest release.** Its version must be the newest one known (local `data-*` tags; with `--publish` also gh's releases), and it is refused when no release is known. A changelog against an older release reported false changes and could hide a schema change.
- **An export older than the latest release is refused.** An export whose version is older than the newest known release would otherwise go out after it, with its changelog computed backwards from the newer release.
- **An export file swapped after the check is refused.** Before the staged copy becomes the release directory, its `datenstand.json` is checked against the bytes that were verified and every file against the manifest's size and SHA-256.

## [0.46.4.0] - 2026-11-17

The vote-link review sheet now shows each reviewer the evidence of the right Tagesordnungspunkt, and says when a Drucksache is printed under it. `scripts/vote_link_review.py` writes the sheet the owner fills in before the first release, to judge whether each namentliche Abstimmung is linked to the right Tagesordnungspunkt. Nothing in the build, the store, the release or the site changes, and no figure moves.

### Fixed

- **A Drucksache printed under the Tagesordnungspunkt and linked to its Vorgang now shows both.** The `shared` column used to show only the Vorgang entry for such a number, so a link resting on the printed number looked as if it rested on the Vorgang alone; on the replayed store of 2026-11-15, 75 of the 91 rows linked through a printed number showed no printed entry. Such a number now reads `number:type:Vorgang:xml`; a number only the protocol prints still reads `number:xml:-`.
- **The evidence comes from the same Tagesordnungspunkt as the link.** The sheet read a Tagesordnungspunkt's Drucksachen from the cached report by its position, which a replay that adds a Tagesordnungspunkt renumbers in the store but not in the cached report, so a row could show a neighbour's Drucksachen. It now pairs them by the Tagesordnungspunkt's id and how often that id has occurred so far in the sitting, as the sheet's own key does, and shows `?` when the cached report lacks the Tagesordnungspunkt or holds its id a different number of times than the store.
- **A cached report with a malformed item index** is refused with a message and exit code 2 instead of a traceback.

## [0.46.3.0] - 2026-11-17

The replay comparison (`scripts/compare_store_values.py`, the README recipe "Validate a data correction") now shows each vote's stored outcome and Abweichler figures moving, and finds the distribution copy of an export made with a release tag. Nothing in the build, the store, the export or the site changes. On the 718-sitting store before and after the vote-figure change, it reports 330 accepted, 269 rejected and 20 NULL outcomes, 3,720 Abweichungen and 0 moved votes, and r3 at 1,390 rows on both sides.

### Added

- **Vote outcome and Abweichler figures in the comparison.** A new section compares `votes.application_result`, `votes.abweichler_count` and `vote_members.abweichung`: the outcome mix, the Abweichler sum and the votes whose count is NULL, and the member flags. Then it lists each vote both stores hold whose outcome, count or member Abweichungen moved, old and new, with the members whose flag changed. It follows `--cohort`, and a store from before these columns reads `unavailable`, never 0.

### Fixed

- **A tagged export's copy is found.** The `r3-abweichler` row runs on the distribution copy that the export's `datenstand.json` names. Before, the comparison looked only for `bundestag-pulse-local.sqlite.gz`, so an export made with `--data-tag <version>` reported r3 as unavailable.

## [0.46.2.0] - 2026-11-16

Two sittings still to be acquired, 18/158 and 19/13, will now be read as what they are, not as 94 Reden. Each protocol's XML misprints one thing, and a parser rule reads around each. Today's store holds neither sitting, so no figure in it moves, and the other 800 of the 802 XML files parse exactly as before. Once the two are acquired, they store 94 fewer Reden, withhold 3 fewer, and count 64 Fragen and Antworten of the Befragung der Bundesregierung that would otherwise have been Reden.

### Fixed

- **18/158: § 31 declarations printed as Reden.** The XML prints the 37 Erklärungen nach § 31 GO to the vote on the Asylpaket II as `<rede>`s after the sitting's close, under a Tagesordnungspunkt with no heading, and leaves its Anlage 7 with only their title. The Inhaltsverzeichnis still lists them under Anlage 7. They are now excluded as § 31 declarations, as the 9 printed in Anlage 15 are, and are not withheld, so they count against no coverage share. Stored Reden 137 → 100 with the withhold entries of 0.46.1.0, § 31 declarations excluded 9 → 46.
- **19/13: a Befragung der Bundesregierung under a broken heading.** The heading of Tagesordnungspunkt 1 is printed "Befr agung der Bundesregierung", so the Befragung was not recognised and every Frage and Antwort counted as a Rede. Headings are now compared with the whitespace removed. The minister's report stays the one Rede; stored Reden 70 → 13, withheld Reden 3 → 0, and 64 Fragen and Antworten of the Befragung. 19/13 leaves the list of sittings that withhold more than two Reden.
- **Both are listed as source errors** (E9, E10 in `docs/source-errors.md`), each with the scan that found the shape in no other file of the 802.

## [0.46.1.0] - 2026-11-15

Ten units that would have been counted wrongly in two sittings that are still to be acquired, 18/158 and 19/18, are now withheld. A review of the 82 sittings that come back with the next acquisition found them in the protocols' XML. Today's store holds neither sitting, so no figure in it moves. Once the two sittings are acquired, they count 10 fewer Reden and 8 fewer Zwischenfragen than the parser alone would give, and their withheld list grows by 10.

### Fixed

- **18/158: Zwischenfragen printed as their own `<rede>`.** In this sitting the XML starts a new `<rede>` for 11 Zwischenfragen. Seven of them would have counted as a Rede of the asker. In five of those, the Redner's answer and the rest of their Rede sit inside the asker's `<rede>` and would have counted as a Zwischenfrage. After two others, the Redner's answer follows as a further `<rede>` and would have counted as a second Rede of the same Redner. All nine units are withheld, each with its reason.
- **19/18: a whole Rede inside another.** Katharina Dröge's Rede is printed inside Klaus Ernst's `<rede>` after the chair calls her name ("Als Nächstes für Bündnis 90/Die Grünen …"), so it would have counted as one Zwischenfrage of Ernst's Rede. The unit the parser emits, Ernst's Rede with Dröge's inside, is withheld.
- **The figures, on the 82 sittings' XML:** withheld Reden 94 → 104, stored Reden 6,451 → 6,441, Zwischenfragen 498 → 490. Each entry names its Redner-ID, and the build refuses a sitting whose source names another owner.

## [0.46.0.0] - 2026-11-15

A release can now be reviewed against the Bundestag's own corpus. `docs/release-review.md` lists the steps the owner runs on a release before it becomes the stable one, and `scripts/compare_cpp_bt.py` runs the step that compares every sitting with CPP-BT, the corpus of the Plenarprotokolle on Zenodo. Nothing in the build, the release script or the site changes: a replay of the 718-sitting store moves no figure, and no export, page or schema differs.

### Added

- **A release review checklist.** `docs/release-review.md` has six steps: coverage per year, the figures that moved since the last stable release, spot checks against the protocols, the comparison with CPP-BT, the claims on the Daten page, and the verdict. It says when a release is stable, and that a bug found in review is fixed in a new main release, never patched into the candidate.
- **A per-sitting comparison with CPP-BT.** `scripts/compare_cpp_bt.py` joins our Reden to CPP-BT's by `rede_id` and writes a TSV: one row per sitting, one per difference (an id only CPP-BT has, a surname or Fraktion that differs, a word-to-token ratio far from its sitting's median) and a summary with the SHA-256 of both inputs. It uses only the standard library and imports nothing of this project, so a bug in the project cannot hide in its own check. It exits 2, with a message, when an input is unreadable or nothing could be compared, so a changed CPP-BT format cannot read as a pass. `scripts/cpp_bt_known_differences.tsv` lists the 96 differences already read by hand, each with a reason.
- **The first run, on the reference store.** `docs/release-reviews/cpp-bt-first-run-2026-11-14.md` records it: 718 sittings, no id of ours missing from CPP-BT in a shared sitting, and CPP-BT's side matching the research note of 2026-11-07 exactly. The token-ratio thresholds (15% and 50 tokens) are first values for the owner to sign off.

## [0.45.0.0] - 2026-11-15

A vote is now linked to the Tagesordnungspunkte of its sitting by one rule, whether the build fetches the sitting online, replays it from the cache or carries an older report forward, and the store records why each link was made. The codebook says what a link means and that the links are not yet checked by hand. No link moves: a replay of the 718-sitting store keeps the same 590 links, and every report, dossier, recipe CSV and Fakt value stays equal.

### Changed

- **One rule links a vote to its TOPs.** A vote links to every TOP of its sitting that shares a Drucksache with it, printed in the Plenarprotokoll or held by a DIP Vorgang of the TOP; with no shared Drucksache, to the one TOP whose title it matches. The online build, the replay of cached reports and the carry-forward of an older report all place votes this way, so a cached placement never outlives the rule. Persist refuses a report whose placement disagrees.
- **Each link says what it rests on.** `agenda_item_votes.basis` is `drucksache_xml` (174 of today's 590 links), `drucksache_vorgang` (401) or `title` (15).
- **The codebook says what a link means.** `agenda_item_votes` points to the TOP under which the Bundestag dealt with the voted Vorlage, and says the links are not yet checked by hand against protocol and DIP, so a link can still hit a TOP that did not deal with it. The methods page gains a section on votes and Tagesordnungspunkte.
- **Schema 14, export format 20.** A build store from before is refused with the instruction to rebuild it.

### Added

- **A review sheet for the vote links.** `scripts/vote_link_review.py` picks the links to check by hand from a store (three groups in full, plus a sample drawn with `--seed`) and writes them as a TSV sheet. It only reads the store.

## [0.44.0.0] - 2026-11-15

Every reader of a vote's outcome and its Abweichler now reads one stored figure, the one the vote panel shows. The store keeps each vote's outcome, its Abweichler count and, per MdB, whether they deviated. The Fakt *Die meisten Abweichler der Woche*, recipe r3, the votes archive and its badge read those columns instead of recomputing them in SQL of their own. No figure moves: a replay of the 718-sitting store keeps all 619 outcomes, the 3,720 Abweichungen, every recipe CSV, every Fakt value, the archive and every dossier equal.

### Changed

- **One stored outcome per vote.** `votes.application_result` holds the outcome after inversion and scope (330 accepted, 269 rejected, 20 unknown), written at persist by the rule the panel uses. The archive badge and the SQL snippet in the project documentation read it.
- **One stored Abweichler count per vote, and a flag per MdB.** `votes.abweichler_count` and `vote_members.abweichung` are written at persist and rewritten when two parties are merged. Recipe r3, the Fakt *Die meisten Abweichler der Woche* (metric version 1 → 2) and the archive read them. Nobody in a Fraktion whose member list does not add up to its counts, and nobody in Unbekannt, counts as an Abweichler. No vote in today's store has such a group.
- **The store gate checks the count against the flags.** `validate_store_gate.py` fails when a vote's `abweichler_count` differs from the sum of its members' `abweichung`.
- **Schema 13, export format 19.** A build store from before is refused with the instruction to rebuild it. The README, the data dictionary, the methods page and the stable-ID notes describe the three columns.

## [0.43.0.0] - 2026-11-15

A release can no longer publish data the coverage bar has not cleared, and its list of withheld Reden must match the rows a reader downloads. Stale cached reports say why they are stale. The store gate catches two more ways withheld Reden could go wrong. No figure moves: a replay of the 718-sitting store leaves every table, value and Fakt equal.

### Changed

- **`--publish` refuses while an excluded sitting still awaits acquisition or a rule.** Only an exclusion whose reason is final (`source_defect`, `not_narrowable`) may stand in a published release. Today all 85 exclusions await (83 `awaiting_acquisition`, 2 `awaiting_rule`), so every `--publish` is refused until T4 is done. The refusal gives the count and names the first 12 sittings. A dry run still builds and prints "--publish would refuse: …". A missing or unreadable exclusion record is refused too.
- **The release's withheld list must match the export.** Before building the release directory, the release compares the manifest's `withheld_reden` list with the exported `withheld_units` rows. It names every row that is only in the export, only in the list, or has a changed reason. A list that is missing, malformed or holds a duplicate is refused. From export format 17 on, the previous release must carry the list as well.
- **A stale cached report says why.** The refusal and the warning name each cause that applies: reports parsed under an older speech rule, and reports parsed under other entries of `scripts/reviewed_units.json` than it holds now. A report with no reviewed digest counts as stale. All 718 reports in today's store carry one. The demo fixture now carries the digest of its sitting.
- **A missing `scripts/reviewed_units.json` stops the build** with a message saying how to restore it. Before, it was read as an empty list.
- **An online build refuses another sitting's XML.** If the Plenarprotokoll XML's header names a sitting other than the one DIP's record gives, the online parse, the re-parse and `--fetch-xml` all refuse it, using the same check.

### Added

- **Two store-gate checks for withheld Reden.** `validate_store_gate.py` fails when a withheld Rede has no Redner-ID, and when a Beitrag nested inside a withheld Rede is still counted. A Kurzintervention or Erwiderung that answers a withheld Rede is its own Rede and is not flagged.

## [0.42.0.0] - 2026-11-15

A withheld Rede now counts as a gap. Its sitting is no longer complete for speeches, so the speech-based Fakten of its week and month read *unvollständig erfasst* and name it. *Erste Reden* no longer counts someone as a debutant when their real first Rede was withheld. Today's store holds no withheld Rede, so no figure moves. The change matters once the 85 sittings still awaiting acquisition are fetched.

### Changed

- **A sitting with withheld Reden is not complete for speeches.** Every speech-based Fakt in its week and month reads "unvollständig erfasst: Sitzung 21/20: 1 Rede zurückgehalten" (or "2 Reden"), and votes Fakten stay as they are. A cached report that does not record how many Reden it withheld also counts as incomplete, with the reason "no withheld count (report predates it)". Every report in today's store records the count. Rehearsed on a copy of the store with one withheld first Rede (Caroline Bosbach, 21/20): 2025-W37 and 2025-09 turn incomplete, and *Erste Reden* 2025-W42 goes from 2 debutants to 1.
- **A withheld first Rede rules out a debut.** *Erste Reden* (metric version 2 → 3) looks for a person's first Rede in our coverage among both stored and withheld Reden. A person whose first Rede is withheld is counted as a debutant in no week. A withheld Rede binds every person who shares its Redner-ID and binds no one if it has none. On today's store the only change is `facts.metric_version` 2 → 3 on the 273 *Erste Reden* rows.
- **A backfill leaves a sitting that is held back only by withheld Reden.** Fetching the sitting again never releases a withheld Rede; only a parser rule or a reviewed-list change does. `--backfill-incomplete` skips such a sitting and says so on its own `[backfill]` line, and the incomplete report names those sittings. A sitting that also has a roll-call gap is still fetched, for its votes.
- The data codebook, data dictionary, methods page and README describe both rules.


Jan Krampe and Jan Wenzel Schmidt each have one Personenseite again, and six former MdBs get their roll-call votes back on their own page. An offline replay of the store now groups persons exactly like the online build that wrote it, and the store gate checks that. Reden, Beiträge, votes and Fakten do not move.

### Fixed

- **A person DIP gave a second record is one person with one page.** DIP issued Jan Köstering a new record when he became Jan Krampe (8054 → 8257), and Jan Wenzel Schmidt one when he left the AfD (7406 → 8220), and it still lists both old records. Each old record now counts as the same person as its new one, through a reviewed list (`dip_successors` in `scripts/person_corrections.json`); it gives no page and no MdB biography of its own, and a speaker link with the old id opens the person's page. The empty "Jan Köstering" page and Schmidt's two extra pages are gone; Schmidt's page shows his 19 Reden, 3 Beiträge and 272 Stimmen under his current Fraktion, fraktionslos.
- **An offline replay no longer moves votes off a page.** `--offline --repersist` used to take the store's preserved roster entries out of person matching, so six former MdBs whom no cached sitting names lost their votes to a second, pageless person. Their pages show them again: Boris Gamanov 85, Jimmy Schulz 98, Agnes Alpers 51, Ronald Pofalla 51, Annette Schavan 20, Uwe Foullong 7.
- Old and new, replayed on the store of 718 sittings:
  - Persons 1,956 → 1,946, Personenseiten 1,661 → 1,658.
  - Stimmen on Personenseiten 417,707 → 418,104; pages with no Rede, Beitrag or Stimme 65 → 56.
  - MdB records per party: AfD 198 → 197, Die Linke 119 → 118 (the two old DIP records).

### Added

- **The store gate checks that a replay keeps every person and page.** `validate_store_gate.py` compares the replayed store with the store it replayed (the same grouping of persons, and every Personenseite with the same Reden, Beiträge and Stimmen), and with a fresh build of the same sittings that reads the MdB roster from the cached DIP person records (`data/dip-person-cache.json`). The fresh build must list the same DIP persons as the input store. A store from before this release fails both checks by design, because its persons regroup and the two old DIP records stop being MdB records. Replay it once with `--offline --repersist` before gating it.

## [0.40.0.0] - 2026-11-13

An oath, the acceptance of an election, chairing and an address to the Bundestag are no longer counted as Reden. 82 Reden in 24 kept sittings were oath answers or acceptances: they leave the counts, and two sittings, 18/4 and 20/5, now hold no Rede at all. Addresses by the Präsident, a Vizepräsident, the Alterspräsident or a guest become a Beitrag of their own, the Ansprache.

### Changed

- **Oath answers and election acceptances printed as a `<rede>` are no longer Reden.** "Ich schwöre es, so wahr mir Gott helfe." or "Ich nehme die Wahl an." is no contribution to a debate. Each such `<rede>` is named in a reviewed list (`scripts/reviewed_units.json`) and recorded as a procedural turn, not stored. Old and new, replayed on the store of 718 sittings:
  - Reden 54,937 → 54,855.
  - Sprechrolle Bundesregierung 2,849 → 2,790 (59 oath answers of the Bundeskanzler(in) and Minister), weitere 22 → 18 (the Wehrbeauftragte and the Polizeibeauftragte).
  - CDU/CSU 14,882 → 14,874, SPD 11,555 → 11,550, Grüne 7,670 → 7,667, Die Linke 5,639 → 5,637, FDP 4,374 → 4,373: the acceptances of Kanzler, Präsidentinnen and Vizepräsident(inn)en. AfD, BSW and fraktionslos are unchanged.
  - 24 sittings move, for example 21/2 24 → 5, 20/1 14 → 8, 21/1 17 → 12; 18/4 14 → 0 and 20/5 18 → 0. Beiträge do not move.
  - Fakten: 50 of 1,922 values move, mostly first-Rede weeks whose debut was an oath (2021-W49 10 → 4, 2025-W20 43 → 46); 2025-W19 has no first-Rede fact any more, so publishable weeks go 182 → 181.
- **An address to the Bundestag is an Ansprache, shown and counted nowhere.** The Dossier card reads "Ansprache · Präsident" (or the guest's role), the agenda item lists it under "Weitere Beiträge, keine Reden", and a person page counts Ansprachen apart. No kept sitting holds one yet. Ten excluded sittings that held only for these kinds (18/173, 18/178, 18/193, 18/215, 18/223, 18/245, 19/1, 19/9, 19/19, 19/73) now parse with every role mapped, 14 Ansprachen among them; `coverage-exclusions.json` records them as awaiting acquisition instead of a rule.
- **A presidium `<rede>`, oath answer or acceptance nobody reviewed is withheld.** A Präsident(in) or Alterspräsident(in) who owns a `<rede>`, or a short `<rede>` that reads like an oath (up to 400 characters) or an acceptance (up to 200), counts only once the list names it; until then that Rede is withheld with the new reason `unreviewed_presidium` (`withheld_units`), named on the Dossier, and the sitting stays. The ADR 0004 entries share `scripts/reviewed_units.json` with the withheld units of 0.39.0.0: a stale entry stops the run, an edit re-reads exactly the sittings it touches. A Vizepräsident(in) printed with a Fraktion still speaks for it.
- **A sitting with no Rede says so.** Its Dossier shows no Rede or Text share and says what the protocol prints there are procedural steps, not "Keine Reden im XML".
- **18/1's acceptance is read.** "Herr Alterspräsident, lieber Kollege Riesenhuber, ich nehme die Wahl gerne an." was an unresolved turn, so 0.39.0.0 withheld the Rede holding it (`ID1800100100`); it is now a Rede with the acceptance as a procedural turn.
- **The speech rule goes from 8 to 9 and the export format from 17 to 18** (`contributions.kind` gains `ansprache`, `withheld_units.reason` gains `unreviewed_presidium`). A store built before this release refuses facts, export and rendering until one `--offline --repersist`.

## [0.39.0.0] - 2026-11-13

A Rede the parser cannot read no longer keeps its whole sitting out. The parser withholds that one Rede, with its reason and text, and keeps the sitting's other Reden, agenda items and votes. A withheld Rede counts nowhere, neither as a Rede or Beitrag nor for a person or a Fraktion. No figure moves on the 718 sittings held today, since none of them withholds a Rede.

### Added

- **Withheld Reden are stored apart, with their reason.** Two new tables hold them: `withheld_units` (who spoke, as printed, the page, the reason, the speaker's own words and their count) and `withheld_turns` (other speakers' passages inside the Rede). Both are in the Daten export and the data dictionary. The reasons are a passage by another speaker that no rule explains, a speaker in a Befragung who is neither asker nor answerer, and an entry on a reviewed list.
- **A reviewed list withholds single known-wrong Reden.** `scripts/reviewed_units.json` names five Reden in 18/2, 18/29, 18/83 and 19/25 that read wrongly without any refusal. An entry whose Rede or speaker no longer matches the source stops the run, and editing the list forces a re-read of exactly the sittings it touches.
- **DATA.md shows coverage by year and the withheld share.** The share is the withheld Reden's own words over all Reden's own words, per year, per Fraktion and per sitting; the Daten page gives the totals and each excluded sitting's reason. The Dossier names each withheld Rede and its reason, without the text.
- **Every excluded sitting says why it is out.** `coverage-exclusions.json` now needs a reason code (`source_defect`, `not_narrowable`, `awaiting_rule`, `awaiting_acquisition`) and a sentence for each sitting; `--exclude-document-number` needs `--exclusion-reason` and `--exclusion-detail`. A record with the old bare "excluded" is refused. The 86 reasons for the current record are in `docs/plans/coverage-gate-pr2/coverage-exclusions.json`.
- **A release that adds more than two newly withheld Reden needs them named.** `publish_dip_pulse_data.py` refuses it until each is confirmed with `--confirm-withheld 18/1:ID…`; the data changelog lists every Rede a release newly withholds or releases.
- **Checks for withholding.** `scripts/check_withhold_one.py` withholds one Rede per agenda item and checks that nothing else moves, the store gate checks that no withheld Rede is also counted, and `compare_store_values.py` lists withheld Reden added, released or changed.

### Changed

- **A Rede's position is its place among the agenda item's Reden in the source.** `speeches.sequence` used to count stored Reden only, so withholding a neighbour would renumber it. 5,556 of 54,937 speeches in 425 sittings take a new number, for example 21/105 `ID2110505700` 12 → 14; no other stored value moves (0 of 1,922 Fakt values).
- **The speech rule goes from 7 to 8, the store schema from 11 to 12 and the export format from 16 to 17.** A store built before this release needs one `--offline --repersist`. Copy `docs/plans/coverage-gate-pr2/coverage-exclusions.json` to `<site-dir>/data/` first, because the old record is refused.

### Removed

- **`scripts/audit_offline_turns.py` and the W1 preflight tool are retired.** The parser now withholds by itself; both scripts stay in git history.

Measured on the 84 fetched XML of the 85 sittings still out of the store: 71 parse once their refused Reden are withheld (90 Reden, 94,697 words), and 4 more parse with their reviewed entries. Twelve wait on rules for presidium and guest Reden and 18/20 stays out, so the coming acquisition step can bring back 72 of the 85 plus 21/106.

## [0.38.0.0] - 2026-11-13

How many WP 18 and 19 speakers can carry a trusted abgeordnetenwatch profile is now measured: 937 of the 945 distinct MdB Redner-IDs (99.2%) find their profile by their Bundestag id, and every hit a precision review had to see was checked by hand and is the right person. No page, figure or export changes in this release.

### Added

- **A read-only script measures the abgeordnetenwatch match share of the WP 18/19 Redner.** `scripts/measure_aw_match_share.py OUTPUT_DIR --cache PATH` counts the build's own speaker set, splits MdBs by their Mandat in each Wahlperiode, and writes a receipt listing every hit a reviewer must look at. It never writes the store or its private directory, sends nothing with `--offline`, and a rerun asks only the ids that had no answer. A share stays a range while any id is unanswered.
- **The result:** 640 of 640 MdB ids in WP 18 and 719 of 727 in WP 19 find their profile; 98.3% of Reden (26,251 of 26,714) are by a speaker who does. The 8 WP 19 misses are wrong ids at abgeordnetenwatch (four-digit Bundestag ids), not parser errors.

### Changed

- **Builds ask abgeordnetenwatch at most once every 2 seconds** (was 0.5 s) and wait 60 s after a rate-limit reply, following the API's fair-use limit of 30 requests a minute. The abgeordnetenwatch part of an `--enrich aw-profiles` run takes up to four times as long.
- **An error reply from abgeordnetenwatch is no longer stored as "no profile".** It counts as a failed lookup and is asked again next time; after eight connection failures or error replies in a row a run stops asking. A cache write that is cut short keeps the previous cache.

Measured on an APFS clone of the store built on 2026-11-12 (400 WP 18/19 sittings): about 1,070 abgeordnetenwatch requests, 0 DIP requests, 0 store writes. The committed receipt was regenerated from the same answers with the network blocked, and every figure is identical.

## [0.37.0.0] - 2026-11-12

A sitting can no longer lose a Rede without the build saying so. Every `<rede>` of a Plenarprotokoll now ends as a stored Rede or Beitrag, a zu Protokoll gegebener Beitrag, a Verfahrensbeitrag, or an exclusion under a named rule; a sitting where one does not is refused. No figure moves: all 718 held sittings parse exactly as before.

### Changed

- **A Rede the parser would skip now stops the sitting.** A `<rede>` printed where the parser does not read (before or after the sitting's proceedings, nested inside another Rede), one without an id outside an annex, or an id printed twice now refuses the sitting instead of leaving it out of every count. So does a split Rede part with no status. The online build marks such a sitting as a rejected source; the offline `--repersist` stops with "rede reconciliation failed for …" and keeps the previous store, where it used to say the XML was corrupt.
- **An annex holding Reden needs a known title.** "Zu Protokoll gegebene Rede(n)" annexes count as before. §31 declarations, the continuation block of 19/115 and the reprints in 19/35 and 19/45 stay out under named rules. An annex with any other title now refuses the sitting until a rule names it.
- **Every Fragestunde speaker marker must open a turn.**
- **The methods text says what the check does not cover.** It accounts for whole `<rede>` elements, not every word: 50 speaker markers standing outside any `<rede>` in 24 of the 718 sittings (median 8 words, about 1,750 in all) and other speakers' passages inside a zu Protokoll gegebene Rede can still be missing without a refusal.

Checked on the store rebuilt on 2026-11-12: 718 sittings parse to identical results before and after, 0 refused, and a full `--offline --repersist` moves 0 values (0 of 1,922 Fakt values). Of 84 of the 85 sittings still outside the store (18/20's file holds another sitting), the same 71 refuse for the known located reason as before and none for the new check. The speech rule stays at 7, so no repersist is needed.

## [0.36.0.0] - 2026-11-10

29 Reden and 16 written submissions that the parser dropped without a word now count. 18/49, a budget sitting, shows all 51 of its Reden instead of 25.

### Fixed

- **Reden printed outside any agenda item now count.** 18/49 prints 26 of its 51 Reden, from Dr. Wolfgang Schäuble's budget 2015 speech on, and 18/44 three, with no `<tagesordnungspunkt>` around them (`docs/source-errors.md` C7). Each run now sits under the item the protocol's own Inhaltsverzeichnis names for it: "Tagesordnungspunkt 1", "Allgemeine Finanzdebatte …", "Einzelplan 06" and "Zur Geschäftsordnung", labels other sittings use as agenda items. A Rede with no Inhaltsverzeichnis entry, or one printed after an agenda item, stops the build instead of being placed by guess. Old and new, on the A3 store of 716 sittings:
  - Reden 54,718 → 54,747: 18/49 25 → 51, 18/44 41 → 44.
  - Per Fraktion: CDU/CSU 14,952 → 14,963, SPD 11,612 → 11,620, Grüne 7,638 → 7,643, Linke 5,611 → 5,616. Redeanteil counts CDU/CSU +9, not +11, because Schäuble and de Maizière speak as Bundesregierung (2,836 → 2,838). Every share stays at its rounded value.
  - 18/49's agenda items 1 → 4. Einzelplan 07 now holds 25 Reden, 49.0% of the sitting, where it held all of them; Einzelplan 06 13 (25.5%). Zwischenfragen 3,058 → 3,061, all in 18/49.
  - Agenda items 7,131 → 7,135; Politikfelder rows 11,460 → 11,465 ("Einzelplan 06" gets Innere Sicherheit and Migration from its Einzelplan rule).
  - Carsten Schneider, Dr. Eva Högl and Christine Lambrecht gain SPD as their Fraktion, which only these Reden printed.
- **Written submissions under a longer annex title count.** "Zu Protokoll gegebene Reden zur Beratung" (18/133) and "… zur Beratung:" (18/134) were skipped: 18/133 27 → 32, 18/134 0 → 11; zu Protokoll 3,326 → 3,342 in all. §31 declarations stay out (ADR 0002), also the two in 19/115 whose second block lost the words "nach § 31 GO", and so do the reprints "Neudruck eines Redebeitrages" in 19/35 and 19/45, which repeat a Rede of the sitting before.

Votes, persons, Abstimmungen and Fakten do not move. Agenda item ids follow the order of a sitting, so in 18/44 and 18/49 six ids now name another item and four are new.

### Changed

- **The speech rule goes from 6 to 7.** A store built before this release refuses facts, export and rendering until one `--offline --repersist`, which reads the cached reports again and adds the new agenda items.
- **The three new agenda items of 18/49 and "Zur Geschäftsordnung" of 18/44 have no DIP Vorgang or Drucksache link yet.** Their Reden count; the links need a matching rule for an item that has no heading, then a new DIP fetch.

## [0.35.0.0] - 2026-11-09

A Rede or Beitrag now belongs to the person who gave it, also where the Bundestag printed the same speaker id for several people. Per-Fraktion figures do not move; per-person figures and some Abgeordnete pages do.

### Fixed

- **43 Reden and Beiträge move to the person who gave them.** Five speaker ids in the Plenarprotokoll XML name more than one person (`docs/source-errors.md` E7), and the store had filed every unit under one of them. Old and new, on the A3 store of 716 sittings:
  - Annette Widmann-Mauz gains 19 Fragestunde answers and 2 Reden that sat on Dr. Andreas Bovenschulte's page (34 Reden, 82 Beiträge now).
  - Anette Kramme gains 14 Fragestunde answers that sat on Maika Friemann-Jennert's page (19 / 204).
  - Peter Beuth gains 3 Reden from Enak Ferlemann's page; Judith Gerlach gains 2 Reden and 1 Erwiderung from Dr. Mehmet Daimagüler's.
  - Dr. Carsten Sieling gains 1 Rede and Olaf in der Beek 1 Frage that sat on a second Marja-Liisa Völlers page.
  - Fraktion and Sprechrolle stay as the protocol prints them on every unit, so the per-Fraktion figures, votes and Redeanteile are unchanged.
  - Per person: `docs/plans/shared-redner-ids-old-new.tsv`.
- **A person split across pages by a shared id is one page again.** Enak Ferlemann's Staatssekretär page joins his main page (32 Reden, 362 Beiträge). Marja-Liisa Völlers (three pages) and Olaf in der Beek (two) each join their DIP record and their roll-call votes on one page. Profile pages drop from 2,005 to 1,999.
- **The garbled speaker "Dr. Dirk-UlrichLena Mende Kreck" of 20/82 is Dr. Lena Kreck,** as the printed label and the chair name her.
- **No abgeordnetenwatch profile is shown on the wrong person.** Ferlemann's page linked Peter Beuth's profile and Daimagüler's linked Judith Gerlach's; each person now keeps only the profile found under their own name.
- **Five `erste-reden` Fakten change value,** because each person now debuts once and as themselves: 2014-W23 27 → 26, 2015-W12 3 → 2, 2022-W11 49 → 50, 2022-W27 1 → 2, 2023-W50 0 → 1. 22 more rows change only their percentile.

### Changed

- **A build stops when one speaker id is printed for two unrelated names,** naming the id and the names, until `scripts/person_corrections.json` says who each printed name is. Name changes such as a new surname do not trip it. The 85 sittings outside the coverage run are checked this way when they come in.
- **The codebook says what `mps.xml_redner_id` holds for a reviewed shared id:** the person's own Redner-ID, or nothing for a person with only a DIP id.
- **The v1 scope review is recorded:** the owner's decisions in `PRODUCT.md` and the TODOS roadmap, a comparison with other Bundestag research datasets, and a cross-check against the CPP-BT corpus that found these shared ids.

## [0.34.2.0] - 2026-11-09

A vote on a Beschlussempfehlung to reject an Antrag now says that the Antrag fell, where the site said the opposite or left it open. Every badge on such a vote names what its outcome is about.

### Fixed

- **Vote 990 (21/51) read "Antrag: Angenommen" although Antrag 21/627 was rejected.** bundestag.de contradicts itself there: its text and Beschluss list say the Beschlussempfehlung to reject passed, and its roll-call box says "Antrag 21/627 angenommen". On a vote established as a recommendation to reject, a Ja majority now outranks that box: the result stays official and reads "Antrag: Abgelehnt". The contradiction is filed as E6 in `docs/source-errors.md`.
- **Five rejections the site missed now read "Antrag: Abgelehnt":** votes 638 (19/127), 695 (19/187), 774 (20/37), 777 (20/38) and 801 (20/56) read a bare "Angenommen". DIP's record of the decision ("Annahme der Beschlussempfehlung auf Ablehnung") is now evidence of direction when it matches the vote's exact tally and a shared Drucksache; it ranks below the chair's announcement and the listing's wording. On the 350 votes with both an outcome and a DIP decision matching their tally, the site's outcome disagreed with it 6 times before and 0 times now.
- **A badge on a Beschlussempfehlung names it:** "Beschlussempfehlung: Angenommen", or "Antrag: …" where the outcome is the Antrag's. A bare word next to an Antrag's title read as the Antrag passing.

Old and new values, replayed on the same 619-vote store:
- `votes`: 6 rows change. `inverted` 90 → 95 (638, 695, 774, 777, 801). `result_scope` application 25 → 24 (990, now proposition).
- Votes archive: 133 badge texts change (these 6, 126 gain "Beschlussempfehlung:", 846 gains "Antrag:"), and the Fraktion filter counts 5 votes as gegen/für den Antrag instead of Ja/Nein.
- Unchanged: vote totals, Mehrheitsvotum, Abweichungen, facts, recipes r1–r6 and every other export table.

## [0.34.1.0] - 2026-11-07

Documents only: no page, figure or export changes in this release. `DESIGN.md` is ready to be applied to the site.

### Changed

- **"Stimmkarte" takes a lighter, more open direction.** The ground is white, headings and navigation use Atkinson, D-DIN stays for verdicts and lead figures, and hairlines replace the heavy rules. Evidence stays in sight: no source, count or gap is folded away for looks.
- **Every sheet says where it comes from, and pages say how to cite them.** A sheet opens with its source, and vote, Sitzung, person and analysis pages say how they relate to the stable release. On Daten, CSV is a real control that opens the file list.
- **Home and Aktuell show the newest vote,** with its date, verdict, title, strip and counts. The Analysen door shows one small panel per Fraktion, and door links read as links.
- **The open questions from the first version are settled,** with rules for the components it left out, a component inventory, and the owner's v1 decisions: the name open-parlament, seven navigation links and two kinds of release.

### Fixed

- `DESIGN.md` now says where a vote row's numbers come from since the re-filing in 0.34.0.0: the stored count can differ from what the Bundestag's page prints, and a row with a moved Stimme says so with both numbers.

## [0.34.0.0] - 2026-11-06

A roll-call Stimme now counts for the group its member belonged to on the day, where the Bundestag's own page files it under another. A data user can read both: the corrected group and the one the page lists.

### Fixed

- **100 Stimmen in 55 roll-calls of WP 19 and 20 count for the group the MdB-Stammdaten prove.** The vote pages list six MdBs (Kamann, Bülow, Pasemann, Witt, Huber, Heßenkemper) under the wrong group on those days; the Bundestag's Textarchiv agrees with the Stammdaten in every case. Old and new values, measured on the same store against the code before this change:
  - `vote_fractions`: 146 rows change, and no vote's total.
  - Mehrheitsvotum: 9 fraktionslos rows change.
  - Abweichungen: 3,711 → 3,720, all Bülow under the SPD. Recipe r3: 1,389 → 1,390 rows.
  - Seat cross-check: `shift_between_groups` 55 → 0, agreeing roll-calls 551 → 606.
  - Fakten: 0 of 1,908 move.
  - Per vote and group: `docs/plans/e4-refiled-votes-old-new.tsv`.
- **A Stimme stays where the page has it wherever the Stammdaten prove nothing:** a vote after the file's Stand, a group change on the vote's own day (the 111 Gruppe rows of 2024-02-02), a name without one MdB in that Wahlperiode, or a vote whose rows can't absorb the move.

### Changed

- **Schema 11, export format 16: `vote_members.listed_party_id` holds the group the page lists wherever a Stimme moved,** so the page's counts can be read back from the store. A person's record keeps the page's group, so no one's Reden and Stimmen split. An older store needs `--offline --repersist`.
- **The dossier panel shows the corrected groups and names each member it moved,** with the group on the Bundestag page. The Quellen card, the Daten page's Datenstand line and the DATA.md dictionary say the file also decides these groups.
- **A release needs the MdB-Stammdaten.** A tagged export and `publish_dip_pulse_data.py` refuse a store built without them, because all 100 Stimmen would be back under the page's group while DATA.md describes the correction. A local build still runs, and its warning says what is missing.
- **A plain `--offline` render corrects from the cached file too, and stops with a named error if that file can't be read.**

## [0.33.0.1] - 2026-11-06

A stronger test for roll-call member rows. Only a test changes, so no figure moves.

### Changed

- **The store test for members whose card links back to the Abstimmung now checks every group's rows against its counts.** It already caught those members folding into one person. It now also fails when a Stimme is stored with the wrong vote or under the wrong group, or when a group's `vote_fractions` row is missing.

## [0.33.0.0] - 2026-11-05

Twenty small backlog items. No row of the store moved, and every recipe publishes the same rows as before (measured on a 716-sitting store, main's code against this one).

### Changed

- **Export format 15: the r2 recipe is now `r2-textanteil-fraktion`, "Textanteil je Fraktion oder Gruppe".** It was `r2-redeanteil-fraktion`, "Redeanteil je Fraktion nach Zeichen". Characters are not speaking time, so the recipe no longer calls them a Redeanteil. It now sorts by characters within a Wahlperiode, not by the number of Reden. The 40 rows of its full result are unchanged and reorder; its published rows are the same.
- **Recipes pick "the first sitting" by sitting number, not by the text of the protocol number,** so 21/99 comes before 21/100. This applies to `_VOTE_PROTOCOL_SQL` (r3, r4, r6) and to r5's `erste_drucksache`. In r5's full result, 278 of 7,925 rows get a smaller number (for example 19/21 becomes 19/5); none is in the published top rows, and r1, r3, r4 and r6 move no row.
- **The Daten page's scope line names the excluded sittings when there are any.**
- **`vote_documents.rank` is described as what it is:** a gapless rank in the vote's sorted number list, not the place of the first mention. The value does not change.
- **The exclusion record is written after the store swap,** so a rebuild that fails leaves the record naming what the store still holds.

### Fixed

- **A bad data option stops the build before any network or store work:** `--data-base-url`, `--data-issues-url`, and a release tag beside `$BUNDESTAG_PULSE_DATA_MANIFEST` used to fail only after a whole online update.
- **`--data-base-url` refuses what a browser reads as another URL:** any other `scheme:` (such as `javascript:`), a bad port, whitespace or control characters, a query and a fragment. A value that may hold credentials or a token is never printed.
- **`--exclude-document-number` refuses a number DIP does not list,** and refuses to run beside `--offline` or `--fetch-xml`, where it used to be silently dropped or ignored.
- **Operator file:** an empty `--operator-file` or `$BUNDESTAG_PULSE_OPERATOR_FILE` is an error (an unset CI secret used to build placeholder legal pages with exit 0). A repeated key, a non-regular file and a file over 64 KiB are refused, a refused e-mail is not echoed, and a stale path no longer blocks modes that render nothing.
- **The MdB-Stammdaten gate refuses what would break a later rebuild or silently misfile seats:** a Wahlperiode whose Mandate are all fraktionslos (a renamed `INSART_LANG` label), a membership or seat row with no day left, a negative or zero seat count, and a repeated row. The current file passes (2,914 Zugehörigkeiten, 171 seat rows). A refused download keeps the cached file.
- **`refresh` and the cross-check report check the private directory first and no longer fail the build on an `OSError`.** A corrupt cache is named as unreadable rather than as "no cached file", and a lost ETag write says the file was cached.
- **The README's "Validate a data correction" recipe copies the cached MdB-Stammdaten,** without which a replay falsely reported the seat tables as moved, and the README says `--enrich all` includes that download.

## [0.32.1.0] - 2026-11-05

Documents only: no page, figure or export changes in this release.

### Added

- **`DESIGN.md` is the site's design system, "Stimmkarte":** colours, type, layout and components, with their measured contrast limits. Fraktion colours stay, tuned for the new surfaces. No page uses it yet.
- **`docs/plans/frontend-go-no-go.md` records why the site stays Python-generated HTML.** The same chart was built in plain Python, in Python with a chart library, and in Astro. Across two change tasks Astro needed 27 changed lines against plain Python's 30, short of the third fewer the criteria required, so the owner accepted a no-go on 2026-11-04. Charts will be small Python modules drawing SVG.

### Changed

- **`PRODUCT.md` names the design direction and the rejected generator.** `docs/plans/a4-site-from-release.md` gains the dated review of the re-scope that led to the prototype, marked as not applied.

## [0.32.0.0] - 2026-11-04

### Changed

- **`votes/index.html` renders from the SQLite store, not the cached report JSON.** The archive runs the same vote rules as the dossier panel (`merge_fractions`, the Fraktion positions, the Abweichler count, the procedure type, the Politikfeld state, the Drucksache links) on stored rows. On the reference store (619 votes) every archive row is identical to the old one, and the archive agrees with the dossier panel on every vote's result badge, Drucksache links and Abweichler figure. The header and footer now say the list covers the namentliche Abstimmungen of the sittings in this build's database, which are only sittings with a Dossier.
- **The archive's Politikfelder come from the store.** A refreshed Vorgang cache reaches them only with a repersist; puls.html still reads the cache at render time.
- **Store schema 10 and export format 14.** The store now keeps what the archive needs: the order of a vote's Drucksachen and Fraktionen (`vote_documents.rank`, `vote_fractions.rank`) and each agenda item's own Drucksache url and order (`agenda_item_documents.url`, `agenda_item_documents.rank`). An existing store is refused until `--offline --repersist` rebuilds it, and the first export after this release re-exports once.
- **A vote total the source did not give is stored as NULL, not 0** (`votes.yes_count`, `no_count`, `abstain_count`, `absent_count`). The roll-call listing parser no longer pads a missing count with 0, and persist reads a total of four zeros (what older cached reports carry for a listing without chart values) as missing too: a real roll-call's counts add up to the seats. An Abweichler count can no longer rest on an invented zero, on the archive or the dossier panel, and recipe r4 leaves such votes out instead of ranking them first as the closest vote; the Fakten already skipped them (`yes + no > 0`). The reference-store replay, run before the four-zeros rule, found no NULL total; the count of four-zero totals there is still to be replayed. `scripts/compare_store_values.py` lists every vote whose total moved from 0 to NULL.

### Removed

- `collect_votes_archive`, `VotesComponent.write_pages` and the votes archive's feature-selection callables. `render_site` calls the archive writer directly.

## [0.31.0.0] - 2026-11-02

### Added

- **Seat counts per Fraktion and Gruppe.** `--enrich mdb-stammdaten` downloads the Bundestag's MdB-Stammdaten (only when the file changed; a failed fetch, or a file that fails the seat checks, keeps the previous one with a warning) into the store's private directory, never into the published site. Every rebuild derives three tables from it: `mdb_zugehoerigkeiten` (each MdB's Fraktion, Gruppe or fraktionslos per Wahlperiode and stretch), `party_seats` (seats per Zusammenschluss and fraktionslos per stretch, WP 18–21) and `mdb_stammdaten_stand` (the file's Stand and sha256). Fixed rules cut the stretches (handover day, Mandat limits, Nachrücker), and each day's total must stay within the legal size (631, 709, 736, 630) and reach it. Without the file the tables stay empty and the build says so.
- **Recipe r2 shows the seat share beside the speech share.** The new column `sitzanteil_prozent` is a group's mean seat share over the Wahlperiode's sitting days. On the reference store, WP 21: CDU/CSU 33.0 % of the seats and 28.3 % of the speech characters, AfD 23.9 % and 22.5 %. The caveat names the file's Stand: later changes are not in the file, so sittings after it carry the composition at the Stand forward.
- **A seat cross-check on every build.** Each roll-call's group totals are compared with the seat counts on its date, every disagreement is filed under a cause (a change on the vote's day, members filed under another group, members missing from the list, after the Stand, unexplained) in a private `seat-crosscheck.json`, and the build warns about drift and unexplained cases without failing. On the rebuilt reference store, 619 roll-calls compare with 0 unexplained; 55 are the Bundestag's own misattributions listed in `docs/source-errors.md` (E4).
- **The Daten page and the manifest name the seat source.** A "Sitzzahlen" line gives the MdB-Stammdaten Stand and sha256 (or says none are loaded), and `datenstand.json` carries them as `stammdaten`.

### Changed

- **Store schema 9 and export format 13.** An existing store is refused until `--offline --repersist` rebuilds it, and the first export after this release re-exports once, now with 32 table CSVs. No existing figure moves: a replay of the reference store matched the baseline in all 27 shared tables.
- **`--enrich all` includes `mdb-stammdaten`.**

## [0.30.0.0] - 2026-11-01

### Added

- **Impressum and Datenschutz.** Every build writes `impressum.html` and `datenschutz.html`, and every page's footer links both at its depth. The Impressum gives the operator's name, address and e-mail (§ 5 DDG, § 18 MStV), the contact routes and the sources. The Datenschutz page names the hoster and its server logs, the two settings stored in the browser (theme and KI-Zusammenfassungen, each only after a click), that no cookies, tracking or third-party content are used, the download host when the downloads live elsewhere, the people in the data and the reader's rights under the DSGVO. The publication check refuses an output without either page.
- **`--operator-file` (or `$BUNDESTAG_PULSE_OPERATOR_FILE`).** The operator's details come from a local JSON file outside git, so an address never enters the repository history. `docs/project-documentation.md` shows its shape. A value the file does not give renders as a marked „Angabe folgt.“ placeholder (`data-operator-missing`), so an incomplete build is visible. A path that is set but unreadable, or a file with unknown fields, wrong types, control characters, a malformed e-mail or a URL that is not https or carries credentials, stops the build before any work, naming the path.
- **Licence files.** `LICENSE` puts the code under MIT. `LICENSE-DATA.md` at the repository root is the one data-licence source: each source layer keeps its own terms (DIP terms of use, roll-call results from bundestag.de, CC0 for abgeordnetenwatch.de, CC BY 4.0 for the project's own derivations). Every export carries it as `LICENSE-DATA.md` beside `DATA.md`, and the Daten page links that copy. `sources.html#lizenz` shows the four layers as a table instead of the placeholder that said the wording was still open.

### Changed

- **The default licence string is the short string of `LICENSE-DATA.md`.** Without `--data-license`, `datenstand.json`, the DATA.md header and the Daten page now carry it instead of an empty string. On the Daten page, its mention of `LICENSE-DATA.md` links the export's copy.
- **Export format 12.** The manifest lists the licence file as a file of its own (kind `license`) with its SHA-256, and a reused export re-hashes it. The first build after this release re-exports once.
- **A release checks the export's licence file.** `scripts/publish_dip_pulse_data.sh` verifies that the export's `LICENSE-DATA.md` is non-empty and identical to the one its commit holds, and copies nothing from the working tree. `--publish` refuses an export without a licence string.
- **`--data-base-url` refuses more bad input.** A host that does not parse, a base with no host, a backslash (browsers read `/\host/` as another site) and a URL with credentials are refused at the start of the export.

### Fixed

- **The release script before its first real run.** A `--previous-manifest` holding JSON `null`, a number or a list, or missing the counts the changelog reads, is refused instead of labelling the release the first one; a previous manifest of an older export format stays usable. Relative `--output-dir`/`--exports-dir` are made absolute before `gh` sees them, and an `--output-dir` containing `#` is refused. A release `--data-tag` refuses `--data-manifest`, and the build stops when no export carries the tag instead of leaving an older release-tagged export behind. A checkout with `core.autocrlf=true` no longer builds an export the release script refuses as "differs from commit".

## [0.29.0.0] - 2026-11-01

### Changed

- **Every page renders from the SQLite store.** An online update always rebuilds the store, and an `--offline` render reads it. To preview a sitting without touching the site you serve, build into a clone copy of the output directory (README "Try a fetch or a backfill in a scratch directory"). Every online build now also refreshes the Sitzungskalender when it is due.
- **An `--offline` render refuses instead of rendering from half the data.** With no store it exits 1 with `error: no store at …`, naming `--offline --repersist` (or an online update). When the store and the cached reports cover different sittings, it exits 1, names up to 5 sittings per case and the repair: a cached report the store lacks (`--offline --repersist`), a stored sitting whose report is gone (restore the report, or exclude the sitting), or an excluded sitting the store still holds (`--offline --repersist`). The offline render checks before any page is written. An online build runs the same check after its rebuild.
- No page changes. A full-site render of the 716-sitting reference store before and after this change (measured against 40fa3bc, before the merge of 0.28.0.0) differed only in timestamps, generation names and the hashes that follow from them; 0 of 1,908 Fakt values moved.

### Removed

- **`--no-persist`.** Passing it is now an error. The `database.html` fallback no longer mentions it.

## [0.28.0.0] - 2026-11-01

### Added

- **"Nächste Sitzungswoche" on puls.html.** The header names the next planned Sitzungswoche from the Bundestag's Sitzungskalender, for example "Nächste Sitzungswoche: 5.–9. Oktober 2026 (KW 41), laut Sitzungskalender". While a planned week is running it says "Sitzungswoche läuft". When planned weeks after the shown week have passed, it adds how many and that they are not evaluated yet. A small script picks the line for the reader's date (Europe/Berlin), and the build date's text is the fallback. The calendar is cached in `data/sitzungskalender.json`. An online build that persists refreshes it when it is more than 7 days old, and from October on daily until next year's calendar is listed. A failed fetch keeps the old cache with a warning. `--offline` and `--no-persist` never fetch, and without the cache puls.html is byte-identical to before.
- **The week radar as data.** Every build writes `feeds/week-radar.json`, with the radar rows of the last 12 weeks with a Sitzung: titles, shares, the Redeanteil per Fraktion or Sprechrolle (with the release's codes) and links. With `BUNDESTAG_PULSE_SITE_URL` set (https, ending in `/`), it also writes `feeds/week-radar.xml`, an RSS feed with one item per finished week. Without it, an old RSS file is removed. The publication check scans both files.
- **Reporting data errors.** Two GitHub issue forms ("Datenfehler" and "Fehler auf der Seite") apply triage labels, and blank issues are off. `SECURITY.md` explains how to report a vulnerability privately, and `CODE_OF_CONDUCT.md` sets short German conduct rules (no party politics, no disparaging statements about people). The Daten page footer link reads "Datenfehler melden (GitHub)". `docs/project-documentation.md` gives the form URL that pre-fills the page.

### Changed

- **Long "Worum es geht" lists fold.** A vote panel shows the first 3 Vorgang blocks and folds the rest behind "N weitere Vorgänge anzeigen" when 2 or more would be hidden. The note about a Vorgang whose record was not fetched stays outside the fold. The panel's three toggles show a ▸/▾ marker again. No current panel has more than 3 Vorgänge, so none changes.

### Fixed

- **A rebuild keeps the store's group.** A store chgrp'ed to the web server's group stayed readable only until the next rebuild or facts write. Now the staged copy gets the store's group before anything is persisted, and a group the builder cannot set stops the write with a message.
- **The private staging directory is checked before it is used.** A symlink, a non-directory or a directory owned by another user is refused before anything is written or swept. A group-writable one is repaired to 0700. The sweep removes only this store's own staged copies, not a similarly named store's. A store in a `data` directory directly under the filesystem root keeps its private directory beside itself.
- **Daten export CSV files are world-readable (0644).** They were written 0600, so a web server running as another user could not serve them.
- **An abstract's script or style block is dropped even when its close tag lies past the 12,000-character window.** Before, its body could show as text in an over-long abstract. 0 of 8,737 cached abstracts change.

### For contributors

- The browser checks now cover the votes archive filter and the next-Sitzungswoche line (`node tests/run_bills_browser_check.mjs <python>`).

## [0.27.0.0] - 2026-11-01

### Added

- **Coverage from Wahlperiode 18 on (v1).** The site and the Daten export now cover every Sitzung the DIP catalog lists with Plenarprotokoll XML for WP 18 to 21, from 18/1 (2013-10-22) on. On the reference store that is 716 Sitzungen (WP 18: 194 of 245, WP 19: 206 of 239, WP 20: 213 of 214, WP 21: 103 of 103), up from 290. With the branch tip, 619 namentliche Abstimmungen and 54,718 Reden are counted, up from 217 and 26,267. The 85 Sitzungen not covered are on a reviewed exclusion list (below). README, PRODUCT.md and the Daten page state the covered range.
- **A reviewed exclusion list.** `--exclude-document-number N` keeps a Sitzung out of every later build, online or offline, and records it in `data/coverage-exclusions.json`. Use it only after reading the parser's rejection diagnostic. `--include-document-number N` takes it back. The Daten page counts these Sitzungen as "nicht erfasst (ausgeschlossen)". Any other rejected source still stops the build before the store is replaced.
- **An unattended WP-by-WP backfill.**
  - `--backfill-incomplete` judges from the first Sitzung of WP 18, so an empty store finds every WP 18 and 19 Sitzung. `--protocol-wahlperiode N` limits a run to one Wahlperiode. The run prints the judged range per Wahlperiode before it acquires anything.
  - It waits 2 s between DIP requests and scans the roll-call list down to its oldest target (at most 200 pages).
  - Every online build ends with a `[summary]` of the Sitzungen it did not acquire, and exits 1 when one was lost to an outage.
- **Fewer DIP requests.**
  - Closed Wahlperioden come from the cached catalog for 7 days.
  - Vorgang-Drucksachen and `/person` records are cached across runs and saved after every Sitzung.
  - Paging stops once a page holds the whole result.
  - After 2 failed DIP requests in a row a run asks DIP nothing more.
  - XML downloads are paced per window.
  - Together this took the backfill from about 26 to about 4 DIP requests per Sitzung.
  - `DIP_REQUEST_LOG=<file>` writes one line per request attempt, without the API key.
- **Bulk prefetch, `scripts/prefetch_dip_bulk.py`.** It fills the Drucksache and person caches for a closed Wahlperiode in month chunks, checked against DIP's own counts. `--overlap-only` serves the current Wahlperiode.
- **The store gate, `scripts/validate_store_gate.py`.** It checks a store clone with a repersist and integrity checks, a fresh build against a half-then-full build, a byte-identical unchanged replay, a link audit and the export against its manifest, and writes a JSON receipt. On the merged tree it passed all 11 checks.
- **Former Abgeordnete.** The MdB roster spans WP 18 to the present (`--roster-wahlperiode`, repeatable). Members of earlier Wahlperioden keep their pages and appear in a "Frühere Abgeordnete seit der 18. Wahlperiode" table on the Abgeordnete index. The index lists the newest Wahlperiode's members.
- `scripts/compare_store_values.py` lists moved Fakt values per period and metric (value, denominator, percentile).

### Changed

- **Daten recipes are counted per Wahlperiode.** Each recipe now has a `wahlperiode` column. Fraktionen are keyed by name, so a whole-store figure would have pooled four Wahlperioden. The export format moves to 11.
- **WP 18/19 Plenarprotokolle are read correctly** (speech rules v6).
  - A whole Rede printed inside the previous one is its own Rede.
  - Presidium markers and an election acceptance are Sitzungsleitung, and a role-less marker of the sitting's chair is Sitzungsleitung too.
  - An addressed MdB given the floor makes a Zwischenbemerkung.
  - One exchange is one Zwischenfrage, not one per marker. On WP 20/21 this merges some Zwischenfragen that were counted per marker.
  - A Vizepräsident(in)'s own Rede counts for the Fraktion (ADR 0004).
  - WP 18/19 role spellings, Fraktion spellings and Einzelplan tables are mapped.
- **Who counts as an MdB, and when.**
  - A roll-call voter's bundestag.de link is compared by its member number, and two numbers conflict only within one Wahlperiode.
  - Bundesrat roles no longer count as Bundestag membership.
  - A Wahlperiode in which DIP records only a Land-government office is no MdB period. On the reference DIP data this corrects 11 people, for example Olaf Scholz (WP 18–21 becomes 20–21) and Eva Högl (no longer listed as a WP 21 member).
- The erste-reden Fakt caveat names the store's real coverage start ("seit Beginn der 18. Wahlperiode") instead of a fixed "seit Januar 2022". The stored and exported `fact_metrics.caveat` carry the filled text.
- The knappste-abstimmung caveat no longer claims "gemessen über 58 vergleichbare Wochen". The store now has 110.
- abgeordnetenwatch biographies come from Bundestag mandates only, never a Landtag mandate. Biographies cached by the old rule are fetched again.
- The publication guard no longer flags `/home/` inside a quoted web address.

### Fixed

- A DIP `/person` stall stops a Sitzung's person lookups after 3 failures instead of hanging the run.
- Excluding a Sitzung that is already in the store no longer makes every rebuild fail with "Missing cached evidence".

## [0.26.1.0] - 2026-11-01

### Changed

- DIP abstracts on the vote panels and in the export are read by the project's own markup scanner instead of Python's html.parser. The same abstract now reads the same on every Python patch level. The 2025 html.parser changes no longer reach it. An abstract over the 10,000-character limit keeps its text up to the cut, instead of losing all of it on some tag shapes. Measured on the 3,922 cached abstracts: 0 change. Broken markup that no cached abstract contains reads slightly differently. An unclosed `<script>` no longer adds a space, and a `<![…]>` section reads as a space.
- On a vote panel, a long description's teaser now sits inside the "Ganze Beschreibung" toggle. Opening the toggle replaces the teaser with the full text, also in browsers without `:has()`. The Abweichler lists keep their list semantics in Safari and VoiceOver.
- A roll-call member links to an abgeordnetenwatch profile only when the match came from the Redner-ID. A profile found by name alone was a guess, and the member's own link is used instead. On the reference data, 0 of 173,407 Einzelstimmen rows change.
- DATA.md names both sources of the licence note (`--data-license` or `$BUNDESTAG_PULSE_DATA_LICENSE`). It warns that opening a CSV by double-click lets a spreadsheet evaluate cells that start with `=`, `+`, `-` or `@`, such as DIP titles starting with „- “. Cell values stay unchanged. The data dictionary now describes the „Unbekannt“ party row.

### Fixed

- A vote id with spaces or other unsafe characters gave an invalid anchor and an archive link that did not scroll. Anchors now use only safe characters, one per vote id. A vote id is cleaned the same way on the page and in the store. A missing id is refused instead of becoming `"None"`. A Vorgang id that is not all digits no longer goes into a DIP link. No reference vote or link changes.
- A CSV cell holding a bare carriage return is always quoted, so it cannot read back as a row break on Python 3.11 or 3.12. A BLOB value or a repeated recipe column name stops the export instead of writing `b'…'` or a wrong column. DATA.md no longer prints „..“ after a licence note that ends in a full stop. Carriage returns in DATA.md table cells become line breaks. No CSV value in the reference store changes.
- When the week radar's topic filter hid the last row, the last visible row kept its bottom border. A browser check now covers the radar filter at desktop and mobile widths.

## [0.26.0.0] - 2026-10-31

### Added

- A data release script, `scripts/publish_dip_pulse_data.sh` (logic in `publish_dip_pulse_data.py`). It turns an existing Daten export into an immutable, versioned release directory `data-<version>/`, which holds `datenstand.json`, the export files, `CHANGES.md`, `changes.json` and `SHA256SUMS`.
  - **Dry run by default:** it prints the site-build flags and the `gh release create` command it would run.
  - **`--publish`** creates the GitHub release. It refuses until `LICENSE-DATA.md` exists (ADR 0003) and the export carries a licence string.
  - **What gets refused:** an export not built with a release tag, a cited revision that is not a bare commit of this repository, authored inputs that differ from that commit, any file that does not match the manifest, and an existing tag or release directory.
  - Nothing has been published yet.
- Release versions are calendar versions, `YYYY.MM.DD` (`.2`, `.3` for further releases on the same day), tagged `data-<version>`. `--next-version` prints the next one. The site build takes it as `--data-tag`, which accepts only `local` or a release version.
- Every release carries a public data changelog: `CHANGES.md` plus `changes.json`, in the format described in `docs/data-changelog.md`.
  - **Derived from the two manifests:** export format, store schema, key version and schema hash, plus protocol, vote and row counts, old to new.
  - **Authored per release:** a summary, schema changes, added coverage, and every correction of a published value (table, key, column, old value, new value, reason).
  - **Refusal:** a release whose schema moved without an authored description is refused.
- `CITATION.cff` at the repository root. It claims no DOI or version yet.

### Changed

- The cited build revision is reproducible.
  - **Same edit, same revision:** the same edit gives the same `-dirty-<hash>` under the common git diff settings. A git timeout gives `-unverified-<hash>`, which still changes with every edit, instead of one fixed `-unverified`.
  - **Release requirements:** a release export needs a bare 12-digit commit, and its authored codebook inputs must be committed and unchanged.
  - **Where it's explained:** the Daten page and DATA.md explain the suffix.
  - **Effect on local exports:** a dirty tree's revision string changes form and hash once. No figure moves.
- The publication check (`--validate-publication`) also scans the export's `DATA.md` and `datenstand.json` for leaked local paths and placeholders.

### Fixed

- An export that fails after swapping in its new generation puts the previous generation back. Before, the old manifest could be left pointing at the new files.

## [0.25.2.0] - 2026-10-31

### Changed

- A vote panel can now quote an Antrag whose demand sentence puts a clause between „die Bundesregierung“ and „auf“: „im Rahmen der verfügbaren Haushaltsmittel auf“, „unter Einhaltung der haushälterischen Vorgaben auf“, „zur … auf“, „zum … auf“ and „dazu auf“. The opening quotes the whole sentence. On the saved 91-document corpus, ten more Drucksachen are quoted, each checked word for word against the PDF: quoted documents 64 → 74 of 91, reference cohort 50/71 → 60/71 (84.5 %). Derived but not measured on a site build: vote panels with a description 196/217 → 206/217. A store persisted with the previous extractor is refused until it is re-persisted with `--offline --repersist`.

### Fixed

- An Antrag is quoted only where its text proves the structure, so no quote on the saved corpus is wrong any more. Incorrect quotes went from 3 to 0:
  - 18/2742 joined „jesidisch-“ and „kurdischen“ into „jesidischkurdischen“ and is now not quoted.
  - 18/3154 lost its nine bullet markers and is now not quoted, instead of showing a flattened list.
  - 19/16794 carried the printer's imprint (Gesamtherstellung, Vertrieb, ISSN) between two demands and is now quoted without it.
- A lettered list that runs past z) into aa) to gg) keeps every item. 20/13415 folded aa) to ff) into demand z).
- An Antrag whose source text glues a dropped hyphen to „oder“ („Überoder Unterforderung“, 20/2345) is not quoted.
- The facts engine and the rebuild refuse a downloaded release SQLite given as `--database-path` and leave the file byte for byte as it was. Before, the facts engine could write into it and a rebuild replaced it with a fresh build store.

## [0.25.1.0] - 2026-10-31

### Changed

- In a vote panel's opening sentence, „namentliche Abstimmung“ links to the explainer on `bundestag.html#abstimmen`. All 246 vote leads on the reference site carry the link.

### Fixed

- A Fakt card shows its whole caveat, up to four lines, instead of cutting it after two. The caveats of „Die knappste Abstimmung der Woche“ and „Die meisten Abweichler der Woche“ lost their second half before. The caveat now ends just above the footer and grows upward, and the comparison text moves up to make room. The widest caveat line measures 869 of the 920 px available. The caveat texts are unchanged.
- A vote panel says „Niemand stimmt anders als die Mehrheit der eigenen Fraktion oder Gruppe“, and the Abstimmungen archive gives an Abweichler count, only when the Fraktionen and Gruppen add up to the vote's total. Where Stimmen are missing from the groups, the panel shows the gap note once, under the vote. On the reference site all 217 votes add up, so no panel or archive count changes (217 archive rows, 632 Abweichler).
- A context teaser no longer ends after an abbreviation that follows a bracket or quote, such as „(sog.“ or „(Abs.“; it cuts at the last real sentence end or at a word with „…“. 10 of 3,922 cached teasers change, all of which ended in „(sog.“.
- An abstract cut at 10,000 characters no longer ends in a fragment of a tag or entity („<a hr“, „&am“) as visible text; only the one tag the cut splits is dropped. No cached abstract reaches the cut (the longest has 5,111 characters), so none changes.
- An abstract reads the same on every Python patch release. html.parser's 2025 security releases (3.11.13, 3.12.11, 3.13.4) drop a tag that never closes („Ende <a hr“ became „Ende“) and read an unclosed comment to the end; older releases keep both as text. Each comment is now removed and each never-closing „<“ escaped before parsing, so both keep the text, and an abstract with a marked section („<![CDATA[“) always takes the plain-text fallback. 0 of 3,922 cached abstracts change on either release.

## [0.25.0.0] - 2026-10-31

### Added

- Every data export now carries `DATA.md`, a German codebook you can read without the website: what each table and column means, its unit, source and licence layer, the per-Wahlperiode coverage of exactly this SQLite file (sittings, date range, TOPs, Reden, Beiträge, Abstimmungen, Stimmen), the counting rules, the exact SQL of each published recipe, the layered licence terms and how to cite the export. Every definition was checked against the code that writes the column.
- The six SQL recipes on the Daten page now also ship as result CSVs (`recipe-<id>-<tag>.csv`), with every SQL column in projection order, including the link IDs the page hides, so each result can be reproduced against the export's SQLite file. The Daten page links `DATA.md` in the download panel and each recipe's CSV beside its table.

### Changed

- Export format 10: `datenstand.json` lists every file of a generation with its kind (`sqlite`, `table_csv`, `recipe_csv`, `codebook`), size, SHA-256 and, for CSVs, row count, and each recipe names its CSV. A manifest of another export format is refused; re-export with this version.
- r3 („Abweichler“) counts per person and Fraktion: someone who switched Fraktion gets one row per Fraktion instead of one row with the label of one of them. On the reference export the top five are unchanged (Bayram 30, Dieren 18, Kraft 13, Koeppen 11, Kubicki 9); 2 of 363 persons now have two rows, both below the cut.
- The cited build revision is a 12-character commit, with `-dirty-<hash>` when tracked files differ from it and `-unverified` when git cannot tell. A release export needs a clean revision. An export re-runs when the codebook inputs, the revision or the exporter change, and a cached generation whose `DATA.md` or recipe CSVs were altered is written again.

### Fixed

- The licence notice (`docs/data-license.md`) lists every column it gives CC BY 4.0, including `speeches.sprechrolle`, `speeches.unattributed_char_count` and `speech_rule_inputs`, which it previously left under DIP terms.

## [0.24.1.0] - 2026-10-30

### Added

- „So arbeitet der Bundestag“ (`bundestag.html`), the ninth nav entry: who brings in Vorlagen, when the Bundestag sits, how it votes (Handzeichen, Hammelsprung, namentliche Abstimmung), the freies Mandat and the way from Gesetzentwurf to Gesetz. Every section names its legal basis with a link to the Grundgesetz on gesetze-im-internet.de or the Geschäftsordnung on bundestag.de, checked against the official texts. Both glossaries on the sources page and the week radar's „namentlich abgestimmt“ badge link to it; a visited badge keeps its colour.

### Fixed

- The Abgeordnete list no longer includes members of the Bundesrat. The roster took every DIP person whose function contained „MdB“, which matched „MdBR“ and „Stellv. MdBR“: on WP 21 (DIP, 2026-10-30) the list showed 740 people, 151 of them Bundesrat members; it now shows the 589 with the function MdB. A store built before this drops them on its next rebuild: an `--offline --repersist` or an online build re-derives the MdB flag from each carried-forward roster row's stored function, with no roster refetch (A3 store, 2026-10-31: 1,712 → 1,360 roster MdBs, the 352 Bundesrat rows dropped). Only a build that does not rewrite the store (`--offline` without `--repersist`, or `--no-persist`) still shows them. 48 MdBs whose current office is a government one are still missing (DIP lists them without the MdB function), a known gap with its own TODO; adding them now would split 29 of them into two Personen.
- A Personenseite of someone who is not in the Abgeordnete list says „Redner“ with the Sprechrolle they spoke in, from Reden and Beiträge (Bundesregierung, Bundesrat, weitere Sprechrolle), and „Mitglied des Bundestages laut Plenarprotokoll“ with the Fraktion when a Rede or Beitrag counts for a Fraktion or they cast a namentliche Abstimmung, instead of an empty Fraktion and Wahlkreis. A page kept without any Rede or Beitrag says „Keine Reden erfasst“. The Abgeordnete index lists the Redner under „Weitere Rednerinnen und Redner“, which the search filters but the Fraktion filter does not, so their pages are reachable.
- „Der meistdiskutierte Vorgang des Monats“ (metric version 3) counts a Tagesordnungspunkt only when it debates exactly one Vorgang; the Reden of a verbundene Beratung of several Vorgänge count for none, where version 2 credited them all to the Vorgang DIP listed first. An Entschließungsantrag debated with its Gesetzentwurf does not make a second Vorgang. On WP 21 sittings 21/87–21/103, 3 of 4 monthly winners change: June from „Infrastruktur-Zukunftsgesetz“ (16 Reden) to „Empfehlungen der Rentenkommission …“ (13), July from „… Straßenverkehrsgesetzes (Tempolimit)“ (17) to „Deutschland braucht echte Reformen …“ (14), September from „Haushaltsgesetz 2027“ (16) to „Das Solidarprinzip stärken“ (13); October stays „Nachhaltigkeit und Zukunftsfragen“ (26). Each old winner was debated together with other Anträge. When the one Vorgang is a co-advised (mitberatener) one, it is named by its own title. The card and the Methodik state the rule in full.
- A roll-call profile link with a `.` or `..` path segment, also percent-encoded, is no longer taken as a person's profile (it could resolve to the Abstimmung page itself). No stored link had one.
- The zero-network demo shows 14 Reden for TOP 32 of 21/84, as today's parser counts them, instead of 16; the Kurzintervention and its Erwiderung appear as Beiträge, with a Zwischenfrage.

## [0.24.0.0] - 2026-10-29

### Added

- Vote panels can quote an Antrag's demands when DIP has no abstract, with sponsor attribution, a link to the original Drucksache and a fold for longer passages. Existing DIP descriptions take precedence.

### Changed

- Antrag texts are cached for offline extraction and included in schema 8 / export format 9 through document passages and vote associations. Rebuild older stores with `--offline --repersist`.
- Local validation increases reference votes with descriptions from 153 to 196 of 217. Extraction remains below its acceptance threshold, and three historical WP 18/19 quotation fidelity defects remain documented.

### Fixed

- Quotes retain an elision hyphen stranded at a line break, such as `Steuerzahler und -zahlerinnen` in Drucksache 21/224. Extractor version 7 requires re-persisting existing passage data.
- A context that already has a quotation still reports when another candidate's text or metadata has not been fetched.

## [0.23.6.0] - 2026-10-29

### Fixed

- puls.html's Redeanteil card is headed „Redeanteil der Fraktionen und Gruppen“ and lists every row. It stopped at eight before, so in a WP 21 week (up to ten rows) the Bundesrat or fraktionslos row could drop and the bars summed to less than 100 %. Bundesregierung, Bundesrat, weitere Sprechrolle, fraktionslos and Unbekannt now follow the Fraktionen and Gruppen below a rule; in the Wochenvergleich a row that spoke only in the compared week shows at 0 % with its loss, so the shifts net to zero; and a cut-short week's note reads „Zuordnung für N von M Reden erfasst“.
- A dossier cached before the parser checked link hosts no longer shows a number read off a quoted news URL as a Drucksache (88/739016 from a syriahr.com link in 20/206), and the vote panel no longer takes such a link. Every reader of the XML Drucksache references applies the rule persist already used, so no stored figure moves.
- On bundestag.de vote pages a fractional majority such as „2/3-Mehrheit“ is no longer read as a Drucksache number: it neither refuses an official outcome as naming another document nor joins a vote's documents from the roll-call list. No stored vote changes until it is fetched again, since the official outcome is read at fetch time.
- A `--data-manifest` override must carry exactly this build's recipes (same ids in order, identical SQL); the Daten page takes each recipe's title and SQL from the build, so a tampered manifest cannot show other text as SQL next to the copy button. An override exported by code with different recipe SQL is refused with the recipe named; re-export it. A recipe without `empty_reason`, or with a row that is not an object, is refused instead of crashing the build.
- A build stopped by a stale cached report prints the command that re-fetches that very sitting (`--document-number 21/82`), and a refused vote shape names its TOP or `sitting_votes`. A refusal of reports from an older counting rule says to run `--fetch-xml`, then `--offline --repersist`, and names for a re-fetch only the reports without an `xml_url`; `ERROR [persist]` now prints that fix too. README no longer says a plain online update re-fetches a deleted report.

## [0.23.5.0] - 2026-10-29

### Fixed

- A bill's „Zuletzt erfasst“ step on a day with several events is now the procedurally latest one: the sitting's Beratung over a Drucksache filed that day (a same-day „Gesetzentwurf“ no longer beats „1. Beratung“), the Beratung over a same-day Entschließungsantrag or roll-call vote, and the Gesetzesbeschluss over the 2. Beratung. On the reference cache 8 of 562 bills change: 5 from „Beschluss“ to „Abstimmung über Vermittlungsvorschlag“, 1 from „Geschäftsordnungsantrag zur Beratung“ to „2. Beratung“, 1 from „2. Beratung“ to „3. Beratung“ and 1 from „Unterrichtung“ to „2. Beratung“. The 47 bills whose latest step is „Gesetzesbeschluss“ keep it.

## [0.23.4.0] - 2026-10-29

### Changed

- The Methodik page and the Plenarprotokoll overview call a Sitzung's page a „Dossier“ („Jedes Dossier verlinkt den Zwischenbericht als JSON“, „Erzeugte Dossiers“) instead of „Sitzungsseite“ and „Sitzungsdossiers“.

## [0.23.3.0] - 2026-10-29

### Fixed

- The demo build's grouped Antrag TOP on puls.html lists each Antrag's own title instead of one bold block of the joint „a) … b) …“ agenda heading. The demo fixture had copied that heading into both titles; real builds were not affected.
- `scripts/extract_demo_fixture.py` runs again: it passed bytes to the protocol parser, which now takes text.

## [0.23.2.0] - 2026-10-29

### Changed

- puls.html flags a week older than four ISO weeks with „Nicht aktuell: letzte Woche mit Sitzung vor N Wochen“ right after the heading, instead of only in the muted facts line; shorter gaps still lead the facts line with the age.
- The site calls its reporting period „Woche mit Sitzung“ (or „Woche“), not „Sitzungswoche“, which names the Bundestag's planned calendar. This covers the Wochenvergleich, the Fakt der Woche cards and footer („Vergleich: N Wochen mit Sitzung“), and the Fakten Methodik.

## [0.23.1.0] - 2026-10-28

### Fixed

- Bill search now ignores accents and treats ß as ss, so “fur” finds “für” and “strasse” finds “Straße”. Titles and query spelling remain unchanged, including when restoring searches through browser history.

## [0.23.0.0] - 2026-10-26

### Added

- Each roll-call vote panel now introduces the recorded subject, date, outcome and raw vote counts, followed by its committee citation where available. Calculated and unavailable outcomes remain clearly labelled.
- Vote panels link to the associated Bundestag report where one can be identified. The optional source link is also included in SQLite and CSV downloads; existing cached reports need an online vote refresh to acquire it.

## [0.22.1.0] - 2026-10-26

### Fixed

- Weeks without an eligible comparison week retain their current totals and fraction shares without repeated `n/a` markers or an empty delta column. Comparisons with no shared sitting weekdays retain their per-row unavailable deltas.

## [0.22.0.0] - 2026-10-24

### Fixed

- Vote panels now explain when a Ja supports a recommendation to reject an Antrag, using the chair's announcement and its Drucksachen. All 14 previously missed reference votes show the inversion legend; direct votes on a Vorlage remain uninverted.
- Existing caches recover vote interpretation with `--offline --repersist`, keeping every copy of a vote consistent across dossiers, the archive and data exports. Vote 1005 now shows `Antrag: Abgelehnt (berechnet)` instead of a missing result, and sitting-level votes survive online acquisition.
- Official outcomes remain attributable when the read-out tally differs from the final tally by up to three votes per side, only within a uniquely identified document block. The reference-page comparison recovers 43 additional official outcomes without changing an existing one; vote 996 shows the official Antrag rejection at 439/135 without double inversion. Ambiguous matches stay unresolved.

## [0.21.1.0] - 2026-10-23

### Added

- Regression coverage for offline audit comparisons ensures an independently loaded historical parser uses its own classifier and leaves current counts unchanged across multiple XML files.

## [0.21.0.0] - 2026-10-23

### Added

- Each roll-call vote on a dossier says what it was about: a "Worum es geht" block with DIP's description of the Vorgang the vote decides, linked to DIP by its title, with a short teaser and the full text behind "Ganze Beschreibung". A vote's Vorgang comes from its own Drucksachen, narrowed to its TOP's Vorgänge. On the reference cache 217 of 217 votes have their Vorgang, and 153 have a DIP description; the others say "Keine Beschreibung in DIP", "Kein einzelner DIP-Vorgang ermittelt" or "Vorgang nicht abgerufen".
- Each vote cites the committee recommendation it was taken on: "Beschlussempfehlung des Haushaltsausschusses (Drucksache …)", found among the vote's Drucksachen across the whole sitting, or "Ausschuss nicht ermittelt". 190 of 217 reference votes cite one.
- Under each Fraktion or Gruppe of a vote, the panel names who voted against its majority (Ja against a Nein-Mehrheit or Nein against a Ja-Mehrheit), the first ten inline and the rest behind "alle N anzeigen", linked to their Personenseite. "Niemand stimmt anders als die Mehrheit der eigenen Fraktion oder Gruppe" is said only when every group's Einzelstimmen are complete; a group whose Einzelstimmen do not add up to its tally says so instead of naming no one. The reference votes have 632 such Stimmen.
- The votes archive shows how many voted against their group's majority on each vote (only when that count is complete), and each archive entry links straight to its vote panel (`…#vote-<id>`, 217 of 217 resolve).
- The Daten export has a `vote_proceedings` table (the Vorgänge a vote is about, with rank), `proceedings.abstract` (DIP's description as plain text) and `votes.context_state` (resolved, none or not_fetched), labelled as derived or source data, and a sixth recipe, `r6-ausschuss`, counting votes by the committee whose Beschlussempfehlung they cite.

### Changed

- Store schema 6 and Daten export format 7 with 28 CSVs. A store built by an earlier version is refused with the instruction to run `--offline --repersist`.
- A vote's procedure type is read from the Drucksachen of the whole sitting, not only its own TOP, so the archive rows showing "–" fall from 5 to 0.
- An online build also asks DIP again for vote Vorgänge whose description is empty (86 on the reference cache; none had gained one).
- Persist and the standalone renderer refuse a stale vote shape (a TOP's singular `"vote"`, non-list votes, a vote without an id) instead of treating the sitting as voteless; a stale report outside the build's catalog no longer stops the build, and a null or empty `"vote"` passes.

### Fixed

- An Einzelstimmen card that links back to the Abstimmung (bundestag.de does this for an MP without a biography; 77 rows in 14 votes) is no profile URL any more: it no longer serves as an identity that folded every such MP of a vote into one, is not stored as the MP's profile (14 → 0 mps), and the name is no longer linked to the vote page. The registry kept the 63 occurrences it had already folded on their records, so the reference store was rebuilt without its earlier registry: `vote_members` 154,015 → 154,078, persons 4,265 → 4,298 (47 records, one per affected MP, replace the 14 folded ones; 41 stale `xml:` records from an older identity rule fold into their MPs' current records with no speech or contribution changing person; 10 bindings to speeches and contributions that no longer exist are gone). Abweichler are unchanged (632).
- Einzelstimmen whose biography link fails the profile check (a backslash, user info, a port or whitespace in the URL, or anything other than an https bundestag.de biography or abgeordnetenwatch profile) are no longer linked or used as an identity. No reference link is affected.
- In dark mode, the "Einzelstimmen (N Abgeordnete)" control under each vote is readable (it was dark blue on the dark panel, about 2.2:1; now 8.2:1).

## [0.20.8.0] - 2026-10-23

### Fixed

- The Debattenprofil now counts each agenda item once per procedure type in both compared calendar weeks, so bundled petitions no longer inflate the profile. The card and glossary explain the counting rule.
- Returning procedures now appear under “Wieder auf der Tagesordnung”, with notes consistently calling them Vorgänge.

## [0.20.7.0] - 2026-10-23

### Fixed

- Fact citations now say “Belege”, and the data export description includes agenda items among the evidence types.
- Monthly facts without an observation now say “diesen Monat nicht messbar”.
- Fact pages and Methodik now explain that rebuilding can change earlier cards after data, rule or wording changes, and that cards disappear when their evidence no longer resolves.

## [0.20.6.2] - 2026-10-22

### Changed

- The refresh guide now explains how `--protocol-wahlperiode` works with acquisition limits, with examples for the current period, older periods and all periods.

## [0.20.6.1] - 2026-10-22

### Fixed

- Assistive technology can now identify the bill overview's search and filter controls as a search landmark named “Gesetzesvorhaben finden”. Empty publications continue to omit the controls.

## [0.20.6.0] - 2026-10-22

### Fixed

- Protocol citations now consistently use `BT-PlPr.` with their document number. Bill timelines and fact sources identify Bundestag and Bundesrat documents by chamber and type while preserving their source links.

## [0.20.5.1] - 2026-10-22

### Fixed

- Data exports now correctly identify abgeordnetenwatch as the source of MP birth year, gender, profession, constituency and state. Export format 6 refreshes cached provenance labels without changing row IDs or the store schema.

## [0.20.5.0] - 2026-10-22

### Changed

- Bill pages now label linked plenary records as ‘Beratungen im Plenum’, including records without speeches; counts are unchanged and the section anchor is now #plenarstellen.

## [0.20.4.0] - 2026-10-21

### Changed

- The dossier sidebar now says "Meiste Reden". Its methodology explains that topics are ranked by speech count and the bars show speech and text shares within the sitting. Existing links to the ranking still work.

## [0.20.3.0] - 2026-10-21

### Fixed

- A failed SQL recipe copy preserves text selected elsewhere, including identical text in another recipe, instead of replacing the reader's selection.

## [0.20.2.0] - 2026-10-20

### Fixed

- Resetting the Gesetzesvorhaben filters returns keyboard focus to the search field, clears the query, year and page, and keeps the selected sort order.
- Following the same speech link again reopens a closed speech card, including when activated with Enter. Modified clicks, downloads and links targeting another browsing context keep their native behavior.

## [0.20.1.0] - 2026-10-20

### Fixed

- DIP refreshes retain valid Vorgänge when another record is malformed, leave incomplete lookups retryable, and distinguish validation errors from outages. ID lookups cannot overwrite unrelated cached Vorgänge.
- Offline replay refuses any previously fetched TOP or vote becoming `not_fetched`, even when another identity recovers. Unreadable, locked, corrupt or incomplete stores stop replay without replacing the database.
- Builds preserve unsupported or unreadable Vorgang caches and explain how to recover. Corruption backups have unique names, and atomic cache writes retry beside the cache when private staging fails, including during the final rename.
- Politikfeld and Fraktion filter buttons on the week radar and votes archive have 44px touch targets; desktop sizing stays unchanged.

## [0.20.0.0] - 2026-10-19

### Added

- Every Tagesordnungspunkt and every roll-call vote has one to three Politikfelder from a closed list of 13 (Migration, Soziales, Wirtschaft & Finanzen, Energie & Klima, Verteidigung, Innere Sicherheit, Justiz, Digitales, Gesundheit, Bildung, Verkehr, Außenpolitik, Staat & Demokratie), or is explicitly untagged. They are derived without a model from DIP's Sachgebiet labels: of the Vorgänge a TOP belongs to, otherwise of the Drucksachen it names, otherwise of the Einzelplan in its heading. A vote takes the fields of its own Drucksachen, otherwise those of its TOP. On the reference cache 2,109 TOPs are tagged through their Vorgänge, 196 through their Drucksachen and 149 through their Einzelplan, 458 stay untagged (mostly Fragestunden, Befragungen, Wahlen and Geschäftsordnung), and 216 of 217 votes are tagged.
- Dossiers show the Politikfelder of each TOP. The week radar shows them on each row and can be filtered by Politikfeld. The votes archive shows them on each vote and can be filtered by Politikfeld, including "Ohne Politikfeld", together with the Fraktion filter; `votes/index.html?politikfeld=Migration` (repeatable) opens it filtered.
- The Daten export has two new tables, `agenda_item_politikfelder` and `vote_politikfelder` (field, rank and source of each tag), labelled as derived data, and `proceedings.sachgebiet` carries DIP's raw labels.
- Every build prints how the Politikfelder came out, by source, and names any Sachgebiet label DIP uses that the mapping does not know.

### Changed

- Store schema 5 and Daten export format 5 with 27 CSVs. A store built by an earlier version is refused with the instruction to run `--offline --repersist`.
- An online build fetches the DIP Vorgänge and Drucksache numbers the tags need into `data/dip-vorgang-cache.json`, paced at about 1.5 requests a second so DIP's edge does not block the API. The first fill of the reference archive (about 2,400 numbers) takes about 45 minutes; later builds fetch only what is new. Offline builds use the cache as it is; a TOP or vote whose input is missing from it is stored as `not_fetched` and shown without a tag.
- `--offline --repersist` refuses to run when the Vorgang cache would leave more TOPs or votes without their tags than the current store has (a missing, emptied or partly restored cache), and names the fix: run an online update first.
- A DIP answer that is not JSON (a bot-challenge page, a cut-off body) is retried like a dropped connection, and a list answer of the wrong shape fails with a clear error instead of a traceback.

## [0.19.1.0] - 2026-10-19

### Fixed

- CDU/CSU is visible in dark mode. Its party colour was near-black on dark surfaces, so its Fraktion bars, stacks and dots all but disappeared; it is now light grey in dark mode and unchanged in light mode.
- In dark mode, navigation links highlight on hover again, and the current page keeps its highlight while hovered.
- No text on the Wochenübersicht is smaller than 12px: badges, the "Wer sprach" legend and the Wochenpuls labels moved up from 11px, and the "Wer sprach" column is wider so the legend wraps less.
- Headings on the Wochenübersicht break into balanced lines instead of leaving one word alone, and the sitting chips keep a space between date and protocol number.
- On touch screens the Wochenübersicht's buttons, sitting chips, section links, "Sitzungsbelege prüfen" and the "Debatte im Protokoll öffnen" links are at least 44px tall.

## [0.19.0.0] - 2026-10-18

### Changed

- A Drucksache is identified by its issuer (Bundestag or Bundesrat) and its number, not by its URL. A DIP URL rewrite no longer creates a new document, and Bundesrat numbers no longer collide with Bundestag numbers. On the reference cache the store holds 7,952 documents instead of 7,956 (5,749 Bundestag, 2,203 Bundesrat): four numbers had a second, wrong or malformed URL (20/11710, 20/13328, 21/1060, 21/1061), and each now keeps the URL that encodes its number. Junction links, grouping, person keys, roster bindings and facts are unchanged.
- Store schema 4 and Daten export format 4. A store built by an earlier version is refused with the instruction to run `--offline --repersist`; every document id is minted once more, so document receipts in the facts change id once.
- The Daten recipes r1 and r3 name each person from the same row the Personenseite uses (roster row, then speaker row): 496 r1 names, 16 r1 parties and 25 r3 labels change on the reference cache, and one Personenseite heading changes.
- A repeat offline rebuild of the reference cache takes about 245 s instead of about 300 s.
- Nothing is written inside the published output while a build runs: the staged store, the writer lock, the facts write and the Daten export's scratch files live in a private directory beside the output directory (`.OUTPUT.private/`). A failed export leaves the published files as they were.

### Fixed

- Removing an applied partition (for example Föhr/Mende) from the corrections file is refused instead of silently giving one speaker the other's profile.
- An incremental build groups persons the same way a fresh build does after a roll-call profile link is corrected; a record with two contradicting abgeordnetenwatch ids gets no profile instead of whichever sorts first; reviewed merges no longer depend on file order.
- DIP persons without an id are skipped with a warning instead of all sharing one “Unbekannt” person. DIP person ids written as 7, "7" or " 07 " are one person.
- An agenda index given as text ("3") is the same item as 3 everywhere: in the store, in page anchors and links, in bill pages, in summary reuse and when re-reading cached XML. A malformed, missing or repeated index in a cached report is refused with a message.
- `--offline` over a store that cannot be opened, or a data pipeline that fails in SQLite or in the staged write, ends with one `error:` line and exit 1 instead of a traceback; the store is left as it was.
- Person pages are never written through a symbolic link, and a page directory that resolves outside the output directory is refused.
- On the same sitting day, the first-speech fact orders protocols by number (21/9 before 21/10), and vote receipts list Drucksachen in number order.

## [0.18.0.0] - 2026-10-14

### Added

- Find a Gesetzesvorhaben by title or Drucksache number, narrow the list to the year of its latest recorded activity, and sort it by newest, oldest or title. The list shows 20 entries per page, keeps search, year, sort and page in the URL so Back and shared links restore the view, and announces result counts to screen readers. Without JavaScript, or if the script fails, every entry stays readable; printing always includes the whole list.
- Open each recorded speech of a speaker straight from a bill page: one speech gets a direct “Rede lesen” link, several get a dated list with sitting and page. The link opens that speech in the sitting dossier and scrolls to it.
- Parliamentary terms on bill pages (Drucksache, Plenarprotokoll, Tagesordnungspunkt, Beratungen, Beschlussempfehlung und Bericht, Stellungnahme and others) explain themselves on hover or keyboard focus and link to a new “Parlamentarische Begriffe” section on the sources page, each with its official Bundestag source.

### Changed

- The bill overview is a plain, readable list: one title link per bill, its latest recorded step and date, and counts of documents, debates and roll-call votes. The browser-only “Folgen” marker, its counter and the summary boxes are gone.
- Bill pages read in a fixed order — Verlauf grouped by date, Debatten, Rednerinnen und Redner, Abstimmungen, Dokumente, Quellen und Daten — with section links at the top. All speakers are listed (twelve shown, the rest behind “Weitere Rednerinnen und Redner”) instead of only the first twelve. Bundesrat papers are labelled “Bundesrat-Drucksache” rather than as Bundestag Drucksachen (2,047 of 4,627 bill documents on the reference cache).
- Sitting dossiers no longer overflow phone screens: long compound words in headings, metrics and speech text wrap and hyphenate.

### Fixed

- Speech counts on bill pages count each speech once. A bill whose agenda item appeared under several DIP positions counted that item's speeches once per position. On the reference cache the total falls from 11,726 to 9,274 speeches and from 49,528,541 to 37,448,236 characters across 53 of 562 bills; the Haushaltsgesetze move most (2024: 984 → 307, 2025: 974 → 309, 2026: 886 → 280). No speaker row is added or lost.
- The latest step of a bill is the parliamentary step, not the sitting's Plenarprotokoll recorded on the same day: 156 of 562 bills previously showed “Plenarprotokoll” and now show their Beratung (95 “1. Beratung”, 49 “2. Beratung”, 12 others). No latest date changed.
- Bills that share a date keep the same order before and after the page's script runs, and in print.
- Debate rows label Zusatzpunkte and Einzelpläne as such instead of “Tagesordnungspunkt Zusatzpunkt …”.
- Search finds titles regardless of how an umlaut is encoded.
- Each bill's raw source data lists a repeated agenda item once (1,075 → 895 items on the reference cache).

## [0.17.1.0] - 2026-10-09

### Fixed

- A speaker who is printed under several names or parties in the protocols (a Fraktion switcher, a name with and without a title) now gets the same person page, name, party and biography whichever sitting is processed last. Before, the last sitting decided, so a rebuild in another order could group the same speaker differently. On the reference cache this joins 21 pairs of speaker and roster records that the old order had left split, among them former Linke members now in the BSW Gruppe, Wagenknecht, Hunko, Helferich, Spaniel and Seitz; 23 roll-call records of party-switching members stay unattached to their person instead of being attached by chance (3,095 persons become 3,094). No published count of Reden per Fraktion or per Sprechrolle, no page and no fact moved.
- A person whose record is listed in the Abgeordnetenkader keeps the title, Wahlperioden and function from that list. A value cached in an older dossier no longer wins just because it sorts first.
- A roll-call record printed under two parties attaches to a roster or speaker person only when exactly one of them matches, and two roll-call records that voted in the same roll call, or whose profile links disagree, never attach to the same person through different parties. The result no longer depends on the hash seed of the Python process.
- A speaker's two Redner-IDs that share one abgeordnetenwatch profile now both link the person page; before, only the one persisted last did.
- The name shown for a person prefers the plain printed form over a “Nachname, Vorname” roll-call form or a DIP title with its “, MdB, Partei” tail.

## [0.17.0.0] - 2026-10-07

### Changed

- Open the latest generated sitting directly from the homepage, alongside a separate weekly overview with dates and coverage labels. A pinned historical week keeps its own period while the latest sitting stays current.
- Find the public areas through concise homepage sections, replacing the introductory cards, archive counters and principles.
- The weekly view is now named “Wochenübersicht”. Below 1024 px, secondary navigation sits under “Weitere Bereiche”; keyboard focus stays visible when the layout changes.

## [0.16.0.0] - 2026-10-06

### Added

- Compare speech classifications across cached XML and historical counting rules with a read-only audit, including source hashes, unresolved turns and count changes.

### Fixed

- Offline replay recognises source-backed question permissions, renewed consent and corrected recipients while preserving refusals and keeping named and faction permissions separate.
- Procedural exchanges no longer inflate speech counts. Split replies and explicitly resumed speeches retain their native speaker, text and identity, with excluded or merged turns preserved as diagnostics.

## [0.15.1.0] - 2026-10-05

### Fixed

- Offline replay retains nested Zwischenfragen when the main speaker or chair interrupts, or when an explicit grant or acknowledgement supplies the evidence. Multi-speaker grants apply only to the named askers; refusals and unrelated later speakers do not inherit consent.
- Cached reports and stores made under earlier counting rules require a fresh `--offline --repersist` rebuild before their counts are used. Stale-rule diagnostics describe older classifications accurately and request `--fetch-xml` only when XML is missing.

## [0.15.0.0] - 2026-10-05

### Added

- Read nested Zwischenfragen and explicitly written submissions as separate Beiträge, with their own text, speaker and source links. Written submissions without a proven Tagesordnungspunkt appear with the sitting; they do not count as delivered Reden.
- Rebuild cached reports with `--offline --repersist` under the current counting rules. Facts, exports and store-backed pages refuse older rule provenance and name the rebuild needed to refresh it.

### Fixed

- Historical Befragung and Fragestunde sources now use the role printed on each occurrence, recognised headings and explicit question/answer evidence. Unresolved or contradictory source evidence rejects the affected sitting instead of silently counting it as a Rede.
- Kurzintervention classification distinguishes grants from refusals and closing announcements, while read-out questions receive an asker only when the sitting's source evidence identifies one uniquely.
- Cached replay proves each TOP association before carrying votes or enrichment forward, checks paired XML hashes, and leaves accepted outputs intact when source matching fails.
- Vote receipts take their sitting id, document number and date from one authoritative source row, including when duplicate or stale links exist.

## [0.14.0.0] - 2026-10-04

### Added

- Names in dossier roll-call member lists now link to their Personenseite, where you can follow the person's votes and speeches. Members without an internal match keep their Bundestag profile link, or their plain name when no profile is available.

### Fixed

- Vote records printed surname-first now join their roster or speaker identity when the match is unambiguous. Conflicting ids, ambiguous namesakes and distinct people in the same roll call remain separate; vote-member occurrence ids stay unchanged. On the 285 cached sittings, 147,971 of 154,015 stored member rows now resolve internally, producing 166,656 working member links.
- Personenseiten prefer roster and speaker biography over vote-list attributes, and correctly label a Bundestag profile fallback.

## [0.13.0.0] - 2026-10-03

### Added

- Kurzinterventionen, Erwiderungen, and the Fragen and Antworten of the Befragung der Bundesregierung and the Fragestunde are now stored as their own Beiträge, typed by kind, in a new `contributions` table and CSV (24 CSV files now; export format 3). Each Beitrag has a stable text id and its speaker is bound in the person registry like a Rede's. Each dossier shows them beside its Reden, a Person's page shows them apart from their Reden, and the week radar reads “2 Reden, 59 Fragen, 55 Antworten” for a Befragung. The Fragestunde, which has no `<rede>` elements and stored nothing for 75 of 76 sittings, is read from its flat turns.
- Change what counts as a Rede without fetching anything again. Every online update now keeps the sitting's Plenarprotokoll XML in `data/xml/`, and `--offline --repersist` re-reads Reden and Beiträge from it. `--fetch-xml` downloads the XML for sittings cached before this release (public bundestag.de files, about 0.3 s each).
- A build that writes the store re-reads a cached report from before this counting rule from its cached XML, and refuses to persist one it cannot re-read, naming it and the fix, so old and new Reden counts never mix in the store. A build that persists nothing warns instead.

### Changed

- Only Reden count as Reden. On the 285 cached sittings the Reden count falls from 34,775 to 25,800 (DIP's own count is 26,396) and the characters of all Reden by 6.1 %. The Bundesregierung's Redeanteil falls from 14.6 % to 4.6 %; CDU/CSU 22.2 to 24.8, SPD 17.7 to 21.2, AfD 14.6 to 15.2, Grüne 13.5 to 14.5, FDP 7.4 to 8.5, Linke 6.9 to 7.4. The opening reports of a Befragung stay Reden. The five Fakt der Woche metrics that count Reden are at version 2.
- Kurzinterventionen are detected from the Sitzungsleitung's wording, and the parser compares them and the Erwiderungen per sitting with DIP (638 of 682 and 583 of 646 overall, 57 of 285 sittings differ). Detection prefers precision, so some Kurzinterventionen still count as Reden.
- A cached report with a Befragung or Fragestunde heading is never ranked as a week topic, also when the report was made before this release.

### Fixed

- A Befragung or Fragestunde whose heading the Bundestag XML sets in a different paragraph class (20/143, 20/159) is recognised: 212 Fragen and Antworten no longer count as Reden and 67 Fragestunde turns are stored.
- A Kurzintervention the Sitzungsleitung asks for with “Sie möchten eine Kurzintervention machen? – Bitte schön.” (20/112) is now recognised, and a remark that closes one (“Damit ist die Kurzintervention beendet”) no longer turns the next Redner's Rede into one.
- A Fragestunde question the Sitzungsleitung reads out is credited to the MdB only when the announcement contains their whole surname, not a longer name that contains it. Fragestunde turns whose speaker marker names no MdB and no official are counted in `fragestunde_unplaced_turns` of the validation summary instead of vanishing. (No cached sitting has one, and the surname rule moves no real row.)
- An online update caches the sitting's XML only when it keeps the report. A failed vote scan that keeps the cached dossier no longer leaves revised XML beside the old report, and `--offline --repersist` drops an AI summary whose cited Reden the re-read changed.
- A sitting week with only Fragestunde turns lists them in the “Außerdem” line of the week radar instead of only saying that no Reden were extracted.
- The export format is now `2` (`export_format` and the distribution copy's `user_version`): it added `contributions.csv.gz`.
- `--offline --repersist` now also refreshes each agenda item's heading, Drucksachen and page range from the cached XML, so a repersisted store shows the same headings as an online build. Before, the 16 items whose heading sits in a `T_ZP_NaS` paragraph (Befragung, Fragestunde, an Eidesleistung and 12 Zusatzpunkte) kept an empty heading. On the cached sittings the only matching change is that the Eidesleistung of 20/159 now picks up its Wahl position.
- A Rede after a Kurzintervention is an Erwiderung only when the same Redner gives it. Fifteen real Reden, including a maiden speech that the “erste Reden” Fakt needs, had been filed as Erwiderungen.
- `--offline --repersist` refuses cached XML that is not the protocol of its sitting (a maintenance page, another sitting, no agenda items), names the file, and leaves the store untouched. It no longer marks such a report as current. The profiles resolved online survive the re-parse.

## [0.12.0.0] - 2026-10-02

### Added

- Every published row has a stable, source-derived id, and every person a durable key that survives rebuilds: a link to a speech, a vote or a person page still points to the same thing after the next build.
- Person pages at `abgeordnete/<person_id>.html`, with redirect pages for keys a merge retired, and dossier, bill and fact links that follow the speech occurrence to the right person.
- Reviewed corrections in `scripts/person_corrections.json`: partitions for a Redner-ID that two people share, and merges with an optional survivor. Alexander Föhr and Dirk-Ulrich Mende, who share Redner-ID `11005304`, now have separate pages (13 speeches / 51,884 characters and 9 / 42,000, previously one person with 22 / 93,884). Protocol pages and bill tallies show the reviewed speaker; the cached dossier JSON keeps the printed one as source evidence.

### Changed

- Build-store schema 3 and export format 2 use text entity keys; facts and recipes read the persisted person of each record. Receipt identity no longer depends on presentation position.
- Old stores are upgraded only by an explicit `--offline --repersist`. A rebuild carries the person registry forward, requires the cached evidence of every stored protocol, holds one writer lock, recomputes facts once and validates integrity and foreign keys before the database is swapped in atomically. A full 285-report rebuild takes about 150 s instead of about 300 s.
- Name-based person matches are recomputed on every build, so an incremental and a fresh build group records identically (checked on the 285-report reference cache: grouping unchanged, 3,386 persons).
- `--offline --no-persist` renders without reading the store, and a store that is not a database ends with an error line instead of a traceback.

### Removed

- `persist_dip_pulse_store.py` no longer writes a single report into an existing store; it names `--offline --repersist`, the one write path that reconciles persons correctly.
- Occurrence assignments and splits in `person_corrections.json` are refused until they are redesigned; no shipped correction used them.

## [0.10.0.0] - 2026-09-30

### Added

- See every fetched roll-call vote in its sitting, even when no agenda item can be assigned. Unambiguous title matches link votes to their topic; unmatched votes appear under “TOP nicht zugeordnet” and remain in the archive, member histories, facts, and data export.
- Read the Antrag outcome and faction positions when a vote concerns a recommendation to reject it, with an explicit “Ja = Antrag ablehnen · Nein = Antrag annehmen” explanation and retained source evidence.

### Changed

- Special-majority procedures remain unknown without an attributable official result. Ordinary votes retain the Ja/Nein rule, and raw vote counts remain unchanged.
- Vote acquisition completeness now measures scans and successful detail fetches independently of topic assignment. Existing stores migrate sitting links and interpretation fields without losing votes.

### Fixed

- Conflicting or negated recommendation evidence no longer reverses the displayed outcome. Results derived from counts use the voted proposition’s scope when official text cannot establish an outcome.
- Fresh profile resolution updates vote members instead of silently keeping stale cached links.

## [0.9.0.0] - 2026-09-29

### Added

- Apply stored-value corrections to every cached sitting without network access using `--offline --repersist`. The rebuild preserves the MdB roster, leaves the previous database untouched on failure, and keeps the file when its content is unchanged.
- Compare two builds with a read-only report showing changes in speech text, vote majorities, affiliations, person pages, legislative pages, and published facts. Shared-sitting and whole-store modes keep new acquisitions distinct from corrected values.

### Fixed

- Speech lengths now include only the named speaker’s words, excluding the chair and intervening speakers. Unattributed text is measured separately.
- Parliamentary groups and factions use consistent names, including the historical Gruppe Die Linke; duplicate speaker names and merged source records are handled consistently.
- Government, Bundesrat, and other official speaking roles count separately from factions. Unknown roles stop persistence with a diagnostic naming the affected speeches.
- Vote majorities are absent on a tie or when nobody voted. Vote panels, archive filters, and dissent counts use the same rule; non-attached members are excluded from faction dissent.
- Person pages use verified identifiers and unambiguous name matches, keeping namesakes and conflicting DIP identities separate while rejoining corroborated records for people with two speaker IDs.
- Only legislative procedures receive Gesetzesvorhaben pages; other procedures on the same agenda item (Entschließungsanträge, Anträge) are listed on each Gesetzgebung’s page as such, not as its companions. Public labels and the data-correction recipes now describe these rules.

## [0.8.0.0] - 2026-09-29

### Added

- An update now fetches roll-call votes by default. Until now they were an opt-in, so every update since June recorded votes as "not requested" and the July and September 2026 votes never reached the site. `--no-votes` skips the scan for one run. Backfilled into a copy of the reference store, votes went from 217 to 232 and the newest vote from 2026-06-12 to 2026-09-25.
- Every build now says what is incomplete: the weeks and months that cannot post a Fakt yet, the sittings DIP lists that are missing or not fully acquired, why, and the exact command that fixes it. `--backfill-incomplete` acquires exactly those sittings and keeps every other cached dossier.
- A Fakt week or month that is held back names the sitting that is missing ("unvollständig erfasst: Sitzung 21/96 (2026-09-24) fehlt").
- The build logs how many roll-call list pages and vote pages each sitting needed, and the sittings of one build share the list pages.
- The repository now carries a domain glossary (`CONTEXT.md`) and decision records (`docs/adr/`) that define the terms the site uses (Sitzung, Dossier, Rede, Fakt, completeness and more), and why a Kurzintervention is not counted as a Rede.

### Changed

- A week or month is now complete only when every sitting DIP lists for it is in the store and fully acquired. Before, a sitting whose dossier failed or was never built was invisible, so a period could look complete on one of three sittings. On the reference copy this withholds the weeks and months that lack sittings (for example June 2026, which had been measured on 3 of 6 sittings), and 15 sittings whose roll-call votes match no agenda item stay incomplete until the match rule improves.
- A vote acquisition is complete only with evidence: the scan passed the sitting's date, no request failed, every listed vote found its agenda item, and the report records how the scan ended. Older reports without that record are re-acquired by the backfill.
- Every online build fetches the whole DIP catalog (checked against DIP's own count) and keeps every cached dossier. `--limit` and `--document-number` now narrow only which sittings are refreshed, never what the site and the store keep.
- A vote scan that fails for a network or server reason keeps the sitting's cached dossier instead of replacing it.
- Roll-call and XML page requests retry a transient network error; a reset while reading a DIP response no longer ends a long build.
- The README documents the backfill recipe, a scratch-directory preview, and the order in which config files, environment and flags decide which enrichments run.

### Fixed

- A Drucksache reference with a foreign URL no longer aborts the build (a cached 2022 dossier quotes a syriahr.com article).
- Cached reports and the catalog are written atomically, so an interrupted build cannot leave a truncated file.

### Removed

- `--preserve-existing-dossiers`. Every build keeps the dossiers it has cached; delete a dossier's JSON file to drop it. A systemd unit or script that passes the flag must drop it.

## [0.7.0.0] - 2026-09-28

### Added

- Every roll-call vote panel now shows whether the motion passed. The badge reads "Angenommen" or "Abgelehnt", sourced from bundestag.de's own stated result when the page states one, or otherwise computed from the vote count and marked "(berechnet)" so the difference is visible on hover.
- Every Drucksache a vote panel mentions now links to its source document instead of showing plain text, and a link to the vote's XLSX Namensliste export appears next to the detail link when bundestag.de has published one.
- A new "Abstimmungen" page lists every roll-call vote across every sitting the site has built, reverse-chronological and grouped by month, with a Fraktion filter (by that Fraktion's majority position on each vote).

## [0.6.6.0] - 2026-09-26

### Added

- The dossier sidebar now marks the TOP you are reading. The highlight follows scrolling, sidebar clicks, resizes and the end of the page, keeps the marked row in view inside the ranking list, and turns off where the sidebar sits above the text (narrow or short windows) and in print.
- Each SQL recipe on the Daten page has a "Kopieren" button. Where the browser cannot write to the clipboard, the button selects the SQL for ⌘C/Strg+C instead; a copy that fails late never overrides a newer click or your own selection. Without JavaScript the button stays hidden.
- Dossier footers link to the Daten page when the build has data to show, like the other pages' Daten links.

## [0.6.5.0] - 2026-09-25

### Changed

- When sitting counts differ, the Wochenvergleich now compares speeches, agenda items, speech text, and Fraktion speaking shares across weekdays present in both weeks. The page names those weekdays and keeps `n/a` when none overlap.

### Fixed

- The Wochenpuls sparkline now identifies its full-week trend when the figures above it use matched weekdays.

## [0.6.4.0] - 2026-09-25

### Changed

- The architecture diagram now traces Fakten, the Daten export and generation manifest through to the Daten page. A short contributor guide links the test, offline rebuild and online update commands.

### Fixed

- Command-line scripts now reject Python versions below the documented 3.11 floor with a clear English and German error.

## [0.6.3.0] - 2026-09-25

### Fixed

- Aufmerksamkeitsrang rows now begin with the agenda topic instead of procedural wording, keeping the first sub-item's topic on a bundled heading (an Antrag under a) followed by a Gesetzentwurf under b)); the complete normalized heading remains available on hover.

## [0.6.2.0] - 2026-09-25

### Fixed

- Ranking links retain matching TOP anchors when an index contains HTML-sensitive characters.
- Links share teal visited states and visible keyboard focus outlines, including pages without their own teal palette variable.

### Removed

- New stores and speech writes no longer duplicate speech text in `paragraphs_json`. Existing stores drop the column on SQLite 3.35+; older versions log a warning and retain it. Distribution downloads keep the same schema and row counts.

### Verified

- Dossiers already show the session title above the content and place the protocol developer dump after it. Regression coverage preserves both; explicit developer builds retain their existing visible raw data without a toggle, while normal builds omit it.

## [0.6.0.0] - 2026-09-24

### Added

- A new "Fakt der Woche" page series shows one standout, statistically unusual fact per sitting week (and, monthly, per calendar month): the closest vote, the most rebel votes against a Fraktion's line, the longest debate and longest single speech, the longest sitting, the most first-time speeches, the most active MP of the month and the month's most-discussed legislative matter. Every card names its comparison population and links straight back to the protocol, speech, vote or bill it cites; a Methodik page explains the rule and why some weeks post no fact at all (the numbers only qualify once they're unusual enough, not merely "the most" of a slow week). A new "Fakten" entry joins the site's main navigation.
- Each fact ships as a downloadable, shareable image card alongside its page — the longest-speech card now also names the debate's topic, not just who spoke.
- The Daten export documents the three new fact tables and the speech-time Fraktion column as derived/DIP-sourced data respectively, so a downloaded copy of the database is self-explanatory about where every column comes from.

### Changed

- The "Redeanteil nach Fraktion" export recipe now groups speeches by the Fraktion the speaker belonged to at the time of the speech, not their current party — a member who has since switched or left a Fraktion no longer retroactively changes an earlier week's speech-share numbers.
- Building the Fakt der Woche pages resolves each fact's source citation once per build instead of twice, and stops re-scanning the whole debate-topic table once per citation — the archive keeps rebuilding at the same speed as it grows week over week.

### Fixed

- Merging a duplicate party record (the historical "list-repr" party-name bug) now recomputes which side of a vote was the majority from the merged tallies, instead of leaving a stale majority that could misclassify who voted with or against their Fraktion.
- A citation whose page reference has no quadrant marker — a normal, common case in the protocol XML — now resolves correctly instead of being wrongly treated as an unrecoverable source.
- A sitting week with genuinely zero first-time speeches now counts correctly toward the "most first-time speeches" metric's history, instead of being silently dropped and skewing how surprising later weeks' counts look.
- Building the site with `--no-persist`, or before the Fakt der Woche data has ever been generated, no longer deletes a previous real build's published fact pages and cards, or overwrites the fact archive with a false "nothing published yet" message.

## [0.5.0.0] - 2026-09-19

### Added

- A deterministic, zero-credential demo now builds the official Plenarprotokoll 21/84 TOP 32 a/b acceptance case offline, validates the deployable artifact, and links all 16 speeches plus Drucksachen 21/6354 and 21/4833.
- Publications now carry a schema-v2 data-state manifest and a reader-facing Datenstand section that distinguish unavailable, partial, genuine-empty, reused, and not-requested data.
- Operators can inspect acquisition capabilities and resolved configuration without network access through `--list-capabilities` and `--explain-config`; development views are isolated from deployable output.

### Changed

- Every visitor now receives the same complete public experience—Aktueller Puls, Sitzungen, Gesetze, Abgeordnete, and Quellen—without a gear menu, feature switches, or hidden building blocks.
- AI summaries are the only content preference: valid summaries are expanded initially, clearly labelled as AI-generated and not editorially reviewed, globally collapsible, source-bound, citation-checked, and omitted cleanly when unavailable.
- `--enrich` now controls only optional acquisition of votes, abgeordnetenwatch profiles, and the full MP roster; deprecated feature inputs remain translating aliases through `0.5.x` and are scheduled for removal in `0.6.0`.

### Fixed

- Public source links now require allowlisted HTTPS hosts, generated paths are confined to the publication root, and CI rejects developer-marked or incomplete publication artifacts.
- The fixed public experience remains intact on the week-radar and Daten pages after integrating the latest `main` releases.

## [0.4.0.0] - 2026-09-19

### Added

- The "Daten" page (`database.html`) replaces the sample-row explorer with a download page: one click gets the gzipped SQLite distribution copy or any of the 16 CSV tables, each with its size and full sha256; a Datenstand band shows how many catalog protocols are covered as dossiers and which Bausteine (roll-call votes, abgeordnetenwatch profiles, MdB roster) the file contains; five SQL "Rezepte" run at every build against the very file offered for download, with their result rows shown next to the SQL and linked to the MP, protocol and bill pages; a "So geht's los" section gives three copy-paste routes (shell, Python stdlib, pandas); every table's columns, keys and foreign keys are listed in compact schema rows with a data dictionary that marks which source each column comes from.
- The distribution copy is built by `export_distribution_data()`: `speeches.paragraphs_json` (a duplicate of `speeches.text`) is dropped, `mp_canonical` maps every `mps` row to its consolidated person, and a `datenstand` table plus `PRAGMA user_version` mark the file as a distribution copy. Export needs SQLite ≥ 3.35; older builds render the page with a "Daten nicht erzeugt" notice naming the reason. Files are deterministic (gzip without timestamps), so unchanged inputs give byte-identical downloads; the export is skipped when nothing it depends on changed (store, recipes, export format, tag, licence, issues URL, coverage counts, Baustein readiness), re-run with `--force-export`, and skipped entirely when `--data-manifest` overrides it. Each export writes a fresh `data/exports/g-<hash>/` generation and removes the previous one only after `datenstand.json` points at the new one; concurrent builds are serialised by `data/exports/.lock`, and a lock left by a crashed build is cleared automatically.
- New CLI flags `--data-base-url`, `--data-manifest`, `--force-export`, `--data-license`, `--data-issues-url` with `BUNDESTAG_PULSE_DATA_*` env fallbacks (CLI beats env beats default); a `--data-manifest` URL is an explicit opt-in fetch (10 s timeout, 32 MB cap) that `--offline` refuses; an override manifest is shape-checked before rendering and the issues URL must use `https://`, `http://`, `mailto:` or a site-relative path. Documented in `docs/project-documentation.md`; the licence wording lives in `docs/data-license.md` (still pending).
- `persist_dip_pulse_store.connect()` refuses to open a distribution copy as a build store.

### Changed

- Nav label and every "Datenbank"/"Datenbank erkunden" mention across `index.html`, `overview.html`, `api-sitzungen.html` and `sources.html` renamed to "Daten"; the index page's two SQLite-download/explorer cards merge into one "Daten" card with a "Stand … · N Protokolle" line; the SQLite download link on every page now points at the distribution copy instead of the build store, and the in-page "Daten" links appear exactly when the page has content.
- `collect_abgeordnete()` returns a third value, `canonical_by_mp_id`, mapping every `mps.id` (not only page-eligible ones) to its consolidated person.
- `sources.html` gains a "Lizenz und Weiterverwendung" entry (`#lizenz`) that the Daten page links to; the wording is a placeholder until the data licence is settled.

### Fixed

- SQLite errors while building the distribution copy (locked store, full disk) surface as a named `error:` line instead of a traceback.

### Known stale docs

- `docs/bundestag-puls-architecture.html`/`.json` omitted the Daten export step and the Daten page; regenerated in 0.6.4.0.

## [0.3.0.0] - 2026-09-18

### Added

- `puls.html` is a week radar now (`docs/designs/puls-wochenradar.md`): the page header names the newest sitting week (or `--week`) with one chip per sitting and a facts sentence that says whether the week is still running, how old it is and when the build ran ("Auswertung vom"); "Themen der Woche" ranks the week's agenda items by speech count, names them by their DIP Vorgang titles (an Antrag-only group lists every title at equal weight), shows the share of all speeches with a bar, who spoke per Fraktion, a "Fortgesetzt" trace when the procedure ran in an earlier week, the KI-Zusammenfassung with receipts (`summaries`), a "namentlich abgestimmt" badge (`votes`) and a link into the protocol on every row; question formats (Befragung, Fragestunde, Regierungsbefragung) and the remaining agenda items are listed under the rows with their counts.
- The Wochenvergleich band gains a "Namentliche Abstimmungen" card aggregated over the week (`votes`), keeps its cards without a comparison week (Wochenpuls and Redeanteil of the current week, no deltas), and reads "n/a" on the Wochenpuls chips when the two weeks hold a different number of sittings.
- Build diagnostics for the page on stderr: `[puls] KW 24/2026: 3 Sitzungen, 5 Themen, 1 Frageformat, 22 weitere, today=…`, plus warnings for undated sittings, a week without extracted speeches and a build date before the sitting week (README §8).

### Changed

- `--today`, `SOURCE_DATE_EPOCH` and `--week` now shape `puls.html`; two builds of the same cache with the same pins are byte-identical.

### Removed

- The old `puls.html` hero (sitting summary, fact tiles, "Quellen" row), the Themenbewegung card, the per-sitting Abstimmungsverschiebung panel and the `#bewegung` anchor. `#wochenvergleich` and `#abstimmungen` stay.

## [0.2.3.0] - 2026-09-18

### Added

- Builds can be pinned: `--today YYYY-MM-DD` fixes the build date, `--week YYYY-WW` names the ISO sitting week for `puls.html`, and `SOURCE_DATE_EPOCH` (UTC) is honoured when `--today` is absent. Both are validated on every build now; `puls.html` starts reading them with the week radar in the next release.
- A `--week` that the build cannot hold is refused before any file is written, and the error lists the sitting weeks that are available.

### Changed

- Source links taken from DIP data (PDF sources on positions, activities, the KI-Zusammenfassung receipts and the developer details, XML/PDF links on the overview and Daten pages) are emitted only for `http(s)` URLs; anything else degrades to plain text.
- Groundwork for the `puls.html` week radar (`docs/designs/puls-wochenradar.md`): topic naming across positions and mitberaten twins, a shared occurrence index for the returning-procedures card, roll-call votes counted by id instead of by attachment, and shared receipt rendering. Nothing on the site changes yet; the page itself follows in the next release.

## [0.2.2.0] - 2026-09-14

### Fixed

- The Aufmerksamkeitsrang sidebar on protocol dossiers is now fully reachable: on desktop it stays pinned while its rows scroll inside the sidebar, with a fade showing when more agenda items are below, instead of clipping the tail until the very end of the page.
- On narrow screens the ranking opens as a short index (five agenda items, three on phones) with an "Alle N Tagesordnungspunkte anzeigen" button, so the agenda list sits right below it; expanding moves focus to the first revealed item, and every agenda item links back to the ranking.
- Dossiers without agenda items or without extracted speeches show a plain notice instead of an empty ranking, and printouts show every ranking row with no controls.

## [0.2.1.0] - 2026-09-13

### Fixed

- Protocol dossiers now show Drucksachen directly below each agenda item heading and give speaker lists the full card width instead of leaving a mostly empty second column.
- Agenda items without linked Drucksachen no longer show an empty public placeholder; the developer diagnostics continue to report the missing source data.

## [0.2.0.0] - 2026-09-06

### Added

- Website Bausteine are now true per-browser preferences: every publication contains all user-facing areas, switches apply immediately, survive reloads, and default to the core-only view.
- Settings report whether optional vote, summary, profile, and roster data is available, partial, or unavailable without triggering network requests.
- `--enrich votes|aw-profiles|mp-roster|all` explicitly selects optional update-time data acquisition; summary generation remains separately protected by `--summary-mode`.

### Changed

- Offline and reduced-enrichment builds no longer remove bill or MP pages. Missing source data produces an honest empty state instead.
- Browser dependencies are resolved locally: enabling bill following enables bills, and disabling bills disables bill following.
- The old feature-selection CLI, JSON, and environment inputs are deprecated for one release. They remain accepted with warnings but no longer control published UI.

## [0.1.1.0] - 2026-08-03

### Changed

- The README is now a full setup guide. It covers prerequisites, where to get a DIP API key, the first online build a fresh clone needs, the sub-second offline preview loop for everyday work, and what to run after new Bundestag data or after pulling code changes.
- Refreshing is documented as the three separate things it actually is: reloading the browser, fetching new parliamentary data, and rebuilding the site after a code update. Each one now has the exact command.
- The flags that decide how much of your local site survives an online build are spelled out, including why `--preserve-existing-dossiers` matters and how to rebuild a site that a narrow update shrank to a single sitting.
- Bausteine are documented end to end: per-build flags, durable defaults in `features.local.json`, why an offline build cannot fetch votes or profiles, and the difference between what a build makes available and what the gear menu shows.
- New sections cover server settings, hosting the generated site elsewhere, and a troubleshooting table keyed to the exact error messages you can hit, including the empty `DIP_API_KEY=` line that silently overrides a key you passed on the command line.

### Fixed

- The project documentation no longer suggests passing `DIP_API_KEY` as a one-command prefix without saying that a copied `.env.local` overwrites it, which made the suggested fix fail with the error it was meant to solve.

## [0.1.0.0] - 2026-08-02

### Added

- A single Baustein registry now controls build availability and browser visibility for votes, summaries, abgeordnetenwatch profiles, MP pages and roster data, bill tracking, and developer views.
- Repeatable `--enable`/`--disable` flags, `--features`, JSON configuration files, `BUNDESTAG_PULSE_FEATURES`, and `--list-features` provide one configuration vocabulary with dependency resolution.
- Every generated page now includes a settings gear, an instant local visibility panel, and a link to the full `settings.html` view. A tooling manifest is written to `data/features.json`.
- Addon modules are discovered lazily through `scripts/features/loader.py` and expose shared enrich, persist, page, section, style, and script hooks.

### Changed

- The shipped default is now strict core-only: DIP fetch, sitting catalogs, protocol dossiers, and the SQLite store/explorer. Optional network and content features must be enabled explicitly.
- Global navigation and page bootstrap/runtime scripts are centralized, so nested pages derive their links from their depth and every template receives the same feature behavior.

### Fixed

- Bill pages no longer generate the broken `bills/abgeordnete/index.html` link.
- The Datenbank navigation item no longer disappears from dossier, bill, or MP pages.
- Developer-only content is hidden before first paint, and every theme toggle on a page is now initialized.

## [0.0.2.0] - 2026-07-31

### Fixed

- "Aktueller Puls" now opens on the newest sitting you have data for. Offline previews used to pick whichever dossier file sorted first by name, so the 100th sitting of the 20th Bundestag from 27 April 2023 was presented as the current one.
- The home page snapshot, the sitting overview, and the sources page now name the same latest sitting as "Aktueller Puls" instead of disagreeing with it.
- The cached sitting catalog is written newest-first, whatever order the DIP API hands it back in.

### For contributors

- Regression coverage pins newest-first ordering across the rendered pages and the cached catalog, including dossiers whose metadata is missing or truncated.

## [0.0.1.0] - 2026-07-30

### For contributors

- Project agents now automatically select the right workflow for common planning, review, QA, and shipping tasks.
- Regression coverage now protects offline preview builds that reuse legacy SQLite caches.

### Fixed

- Offline previews now open legacy SQLite caches without crashing when newer MP biography fields are missing.
