# Errors in the source files

A list of places where an official source file says something wrong or files content in the wrong place. The point is to send these to the publishers for correction.

**In scope:** errors in what the Bundestag publishes:
- the Plenarprotokoll XML at `dserver.bundestag.de`;
- the DIP API;
- the roll-call pages at `www.bundestag.de`.

**Not in scope:** gaps in our own parser. A sitting our validator refuses is listed here only once a human has read the source and found the source itself wrong. Parser work lives in TODOS.md.

**Who to send it to:** the owner sends reports themselves. Read on the publishers' pages on 2026-11-24:
- The only contact DIP publishes is the Auskunfts- und Rechercheservice der Parlamentsdokumentation, parlamentsdokumentation@bundestag.de, +49 30 227-32350 (<https://dip.bundestag.de/über-dip/kontakt>).
- The Open Data page (<https://www.bundestag.de/services/opendata>) names no contact of its own. The general one is mail@bundestag.de or the Kontaktformular (<https://www.bundestag.de/services/kontakt>).
- No error channel and no address of the Stenografischer Dienst was found.
- The Plenarprotokoll XML and DIP are published by the Deutscher Bundestag.
- Don't guess any other address: take it from the publishers' own pages.
- Send nothing without an owner go: a report is outward-facing.

**Status values:**
- `candidate`: seen in our logs or audits, but the source passage has not been read for this list;
- `verified`: the source passage was read and quoted here;
- `reported`: sent, with date and channel;
- `corrected`: the source changed, with the date it was seen.

## Verified

### E1. 20/11 and 19/193: the chair's handover to the next speaker is filed inside the previous speech

- **Status:** verified 2026-10-28; 19/193 on 2026-12-31.
- **Source:** `https://dserver.bundestag.de/btp/20/20011.xml`, Tagesordnungspunkt 2, `<rede id="ID201100900">` (Dr. Matthias Miersch, SPD).
- **What is wrong:** after Miersch's closing "Vielen Dank." and the applause, the same `<rede>` goes on with the chair's handover to the next speaker:
  - Präsidentin Bärbel Bas: "Nächster Redner: für die AfD-Fraktion Karsten Hilse." and a remark to Hilse ("Sie haben gerade ein paar kreative Umbaumaßnahmen vorgenommen …");
  - Karsten Hilse (AfD), with his own `<p klasse="redner">`: "Das freut mich sehr.";
  - Präsidentin Bas: "Jetzt erteile ich Ihnen das Wort für Ihre Rede. – Herzlichen Dank."
  - Hilse's speech follows as its own `<rede id="ID201101000">`.
- **What it should be:** the exchange belongs before Hilse's `<rede>`, or at its start. It is not part of Miersch's speech.
- **The same in 19/193:** `<rede id="ID1919306300">` (Christine Lambrecht) goes on with "Nächster Redner: für die AfD-Fraktion Thomas Seitz.", Vizepräsidentin Claudia Roth's "Würden Sie bitte die Maske da wegnehmen und vorne hinlegen? Danke schön, Herr Seitz." and Seitz's "Also, bevor wieder die AfD die Demokratie angreift, nehme ich sie gerne weg, ja."
- **Effect if uncorrected:** the next speaker's line would count as an interjected question in the Rede before. Until 2026-12-31 both Reden were withheld for it (`refused_nested_contribution`, ADR 0005), and before Reden could be withheld one by one, all of 20/11 was excluded (from 2026-10-28; `docs/plans/a3-phase3.md`, 4.4).
- **Our side:** `nested_turns.settle` reads the line as part of the handover, no Beitrag: the chair has called the next Redner by name, the Redner of the `<rede>` says nothing more, and the next `<rede>` is that person's. Both Reden count.

### E2. 19/2: a minister's speech with an empty person id

- **Status:** verified 2026-10-29.
- **Source:** `https://dserver.bundestag.de/btp/19/19002.xml`, `<rede id="ID19205800">`: `<redner id=""><name><vorname>Peter</vorname><nachname>Altmaier</nachname><rolle><rolle_lang>Bundesminister der Finanzen</rolle_lang>…`.
- **What is wrong:** the `id` attribute is empty, here and in the table-of-contents entry for the same speech. Altmaier was an MdB with an id of his own. Across the 716 WP 18–21 files this is the only speech with an empty id. 19/6 has 18 empty ids for Dr. Ole Schröder (Parl. Staatssekretär), but only in its table of contents.
- **Effect on open-parlament:** the speech is stored with Sprechrolle `bundesregierung` but without its text: its 6,179 characters count as unattributed (6,180 before the soft hyphen in them was dropped, E29). It is the only unattributed speech in WP 18–21 (a3-phase4.md, step 3). The speech itself stands on Altmaier's page since 2026-12-26, before that on a second person of the same name: DIP's activity record names him (816), and no other speaker of the sitting has the name (`docs/stable-ids.md`, "DIP records and DIP's activities").

### E3. 18/104: a speech with no `<redner>` element

- **Status:** verified 2026-10-29.
- **Source:** `https://dserver.bundestag.de/btp/18/18104.xml`, `<rede id="ID1810402200">`. It opens with a bare `<name>Christian Kühn ( Tübingen) (BÜNDNIS 90/DIE GRÜNEN) : </name>` instead of `<p klasse="redner"><redner id="…">…</redner></p>`.
- **What is wrong:** the speaker's person id and Fraktion are not marked up. Their only trace is a free-text name, which also carries a stray space ("( Tübingen)").
- **Scale:** across the 716 WP 18–21 files, three `<rede>` elements have no `<redner>`. The other two (18/46 `ID1804617400`, 18/76 `ID1807611000`) are Anlage texts that begin with `<p klasse="N_Anlage">`. The 806 files held on 2026-11-26 have six: besides these three, 18/63 `ID1806309700`, also an Anlage text, and 18/117 `ID1811703000` and 18/118 `ID1811802900`. Of the five Anlage texts, 18/63's and 18/76's are Reden zu Protokoll (E17); the other three are Erklärungen nach § 31 GO, which are not stored.
- **Effect on open-parlament until 2026-11-22:** the speech had no Fraktion, so Redeanteil for WP 18 listed one Rede under "(ohne Zuordnung)". It was the only such Rede in WP 18–21 (a3-phase4.md, step 3). Since then a reviewed entry names its speaker (E13), and it counts for BÜNDNIS 90/DIE GRÜNEN.

### E4. WP 19/20 roll-calls file MdBs under the wrong group (Fraktion changes dated wrong)

- **Status:** verified 2026-11-01.
- **Sources:**
  - `https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=750` (2021-06-24, "Verwendung geschlechtergerechter Sprache"): AfD 86 Mitglieder, fraktionslos 10.
  - The earlier votes of the same day (`id=747`, `id=748`) list AfD 88 and fraktionslos 8.
  - `id=753` (2021-08-25, "Bundeswehreinsatz zur Evakuierung aus Afghanistan"): AfD 84, fraktionslos 12.
  - The store's member rows (`vote_members`) name the moved members:
    - Uwe Witt and Johannes Huber are listed as fraktionslos from `id=750` on.
    - Bruno Hollnagel and Heiko Heßenkemper are listed as fraktionslos on `id=753`.
- **What is wrong:** the Bundestag's own Textarchiv (`https://www.bundestag.de/dokumente/textarchiv/2024/kw32-fraktionslose-1014020`) dates these exits as follows:
  - Witt and Huber: "am 31. Dezember 2021", which is in WP 20.
  - Hollnagel: 25 June 2021.
  - Heßenkemper: 30 June 2021, and "trat allerdings am 24. August 2021 der AfD-Fraktion erneut bei".

  On 2021-06-24 the AfD-Fraktion therefore still had 88 members. On 2021-08-25 it had 87 (Hollnagel out, Heßenkemper back), with 9 fraktionslos. The roll-call pages show two members too few for the AfD from `id=750` (86 against 88), and three from `id=753` (84 against 87) to the end of WP 19.
- **What it should be:** each member listed under the Fraktion they belonged to on the vote's date.
- **Effect on open-parlament:**
  - **Vote data, until the correction below:** `vote_fractions` and `vote_members` copied the pages. These four MdBs' votes in the affected WP 19 roll-calls counted for fraktionslos, not the AfD, which affected the vote panel's group blocks and Abweichler.
  - **Seat counts:** not affected. The seat tables come from the MdB-Stammdaten, not from roll-calls; until the correction below, the seat cross-check filed these roll-calls as `shift_between_groups` (see "Scale on the rebuilt store" below).
  - **Scale:** not measured beyond these votes. An independent membership source (the MdB-Stammdaten) is needed to find other cases.
- **Scale, measured 2026-11-01:** the MdB-Stammdaten (`MDB_STAMMDATEN.XML`, VERSION 1777449783, 29.04.2026) were compared with all 556 stored roll-calls. 47 roll-calls in WP 19 and WP 20 file six MdBs under the wrong group. In each case the Textarchiv dates agree with the Stammdaten and not with the roll-call page:
  - **Uwe Kamann:** listed as fraktionslos from 2017-12-12 to 2018-12-13 (31 roll-calls). Textarchiv: he left the AfD-Fraktion "am 2. Januar 2019".
  - **Marco Bülow:** listed as fraktionslos from 2017-12-12 to 2018-11-23 (29 roll-calls, in the same votes as Kamann). Textarchiv: he left the SPD-Fraktion "am 28. November 2018".
  - **Frank Pasemann:** listed as AfD from 2020-11-18 to 2020-12-11 (9 roll-calls). Textarchiv: he left "am 15. November 2020". This is the only case in the other direction.
  - **Witt and Huber:** listed as fraktionslos in WP 19 votes 750–754 and again in WP 20 votes 756–757 (2021-11-18).
  - **Heßenkemper:** listed as fraktionslos in votes 753–754 (above).

  No single pattern explains the errors. Most move an MdB to fraktionslos too early, while Pasemann's lags.
- **Scale on the rebuilt store, 2026-11-02:** the C1 replay (`docs/plans/c1-seat-counts.md`, "Step 9 result") ran through the build's own cross-check. Repersisting the 716 cached reports gives 619 roll-calls, against the 556 in the store file measured above. **55 roll-calls** file the same six MdBs under the wrong group:
  - Kamann: 38 roll-calls, 2017-12-12 to 2018-12-13.
  - Bülow: 36, 2017-12-12 to 2018-11-23.
  - Pasemann: 10, 2020-11-18 to 2020-12-11.
  - Witt and Huber: 7 each (750–754, 756–757).
  - Heßenkemper: 2 (753–754).

  The 8 roll-calls added since the first measurement (489, 490, 510, 531–533, 556 and 705) fall in the same windows. No other MdB appears.
- **Corrected in open-parlament, 2026-11-05:** each of these Stimmen now counts for the group the Stammdaten prove on the vote's day (`derive.refile_vote_members`): 100 Stimmen in the 55 roll-calls. `vote_members.listed_party_id` keeps the page's group, and the page's totals can be read back from the store. The dossier panel names the difference. Old and new figures per vote and group are in `docs/plans/e4-refiled-votes-old-new.tsv`. Since 2026-11-26 the seat cross-check compares both the page's and the re-filed totals with the seat counts, files the roll-calls with a re-filed Stimme as `refiled` and lists every re-filed Stimme in its report. The fresh reference store of 2026-11-12, built online from main 28799ac, gives the same 100 Stimmen in 55 roll-calls. Rebuilt from its cached pages, its TSV equals the committed one byte for byte, and its moved rows name exactly these six MdBs, in these windows (`docs/plans/a3-phase4.md`). The Bundestag's pages still show these errors, so the entry stands for a correction request.
- **Scale after T4, 2026-11-18:** the 83 restored sittings bring 108 roll-calls, and the replay re-files **157 Stimmen in 87 roll-calls** (57 new in 32). All fall in the windows above and name no other MdB: Kamann 30 more (2018-02-22 to 2018-11-29), Bülow 24 (2018-02-22 to 2018-11-08), Pasemann 1 (vote 700), and Witt and Huber 1 each in vote 755 (2021-09-07), between 754 and 756. On 755 the page files Heßenkemper under the AfD again, so he is not re-filed there. The list is `docs/plans/t4-acquire/e4-refiled-new.tsv`.
- **Scale, 2026-11-26** (736 roll-calls, 2013-11-28 to 2026-11-13; MdB-Stammdaten Stand 29.04.2026): still **157 Stimmen in 87 roll-calls**, under the rule that the file proves a group only up to 90 days before its Stand and only on days a Fraktion, Gruppe or Fraktionslos record covers. The newest re-filed Stimme lies 1,623 days before the Stand, and every fraktionslos day of the six MdBs is covered by an explicit `Fraktionslos` record.

### E5. 2016-11-09: two CDU/CSU members missing from one roll-call list

- **Status:** verified 2026-11-01.
- **Source:** `https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=440` (Änderungsantrag Hilde Mattheis und Sabine Dittmar): CDU/CSU 308 Mitglieder, Gesamt 628.
- **What is wrong:** the votes before and after it on the same day (`id=439`, `id=441`) list CDU/CSU 310 and a total of 630. Veronika Bellmann and Michael Grosse-Brömer appear in both of those but not in `id=440`, not even as "nicht abgegeben".
- **What it should be:** CDU/CSU 310, with both members counted (as "nicht abgegeben" if they did not vote).
- **Effect on open-parlament:**
  - **Vote 440:** its absent count is two short for CDU/CSU.
  - **Seat counts:** not affected. The seat tables come from the MdB-Stammdaten; the seat cross-check files vote 440 as `roll_call_short`.

### E6. Vote 990: the roll-call box says "Antrag angenommen" where the Antrag was rejected

- **Status:** verified 2026-11-07.
- **Sources:**
  - `https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=990` (2025-12-19, Plenarprotokoll 21/51, Die Linke's Antrag 21/627, "Steuerprivilegien für höchste Erbschaften streichen").
  - `https://dserver.bundestag.de/btp/21/21051.xml`, the chair's announcement of the result.
  - DIP, the Vorgangsposition's `beschlussfassung` for Drucksache 21/627.
- **What is wrong:** the page says two opposite things about one ballot:
  - Its Beschluss list: "Beschlussempfehlung 21/2691 (Antrag 21/627 ablehnen) angenommen".
  - Its article: the Bundestag has "nach einstündiger Aussprache abgelehnt" the Antrag.
  - The roll-call box in the same Beschluss section, under "namentliche Abstimmung zu Antrag 21/627" and "Gesamt: 554 Ja: 507 Nein: 47 Enthaltungen: 0": "Antrag 21/627 angenommen".
- **Why the box is the wrong one:**
  - The ballot was on the Beschlussempfehlung, so 507 Ja rejected the Antrag.
  - The chair, in 21/51: "Die Beschlussempfehlung ist damit angenommen."
  - DIP: Beschlusstenor "Ablehnung der Vorlage", with "507:47:0 (Annahme der Beschlussempfehlung auf Ablehnung)".
- **What it should be:** the box names the Beschlussempfehlung, as on the pages of votes 774 ("Beschlussempfehlung 20/1890 Buchstabe b (Antrag 20/699 ablehnen) angenommen") and 777 ("Beschlussempfehlung 20/1835 angenommen").
- **Scale:** of the 619 stored roll-calls, 25 have an official result worded on the Antrag. In all 25 the word agrees with the Ja or Nein majority. Vote 990 is the only one of them on a Beschlussempfehlung to reject. Only the pages of votes 638, 695, 774, 777, 801, 883 and 990 were read. That count was taken on the A3 store's cached pages.
- **Scale on the fresh reference store, 2026-11-12:** every page was fetched again, and 35 of the 619 roll-calls are now worded on the Antrag: 990 and 34 others. 990 is stored as `proposition` since the correction below, so the store's `result_scope = application` count is 34. In 34 of the 35 the word agrees with the Ja or Nein majority. The exception is 996 (2026-03-25), a second Beschlussempfehlung to reject. Its box gives the right word ("abgelehnt" on a Ja majority for rejecting the Antrag), so the page is not in error there. Why the count rose by 10 is open (TODOS.md, "Vote direction: what the 2026-11-07 fix left open").
- **Effect on open-parlament:** vote 990 read "Antrag: Angenommen" and "der Antrag wurde angenommen (laut Beschluss auf bundestag.de)".
- **Corrected in open-parlament, 2026-11-07:** on a vote the chair's announcement or DIP's decision establishes as a Beschlussempfehlung to reject (since 2026-11-17 an inversion read only from a roll-call or Drucksache title no longer counts here), a Ja majority outranks the box's word "Antrag … angenommen": the word is read as the ballot's (`validate_dip_protocol._read_contradicted_official_result`). Vote 990 now reads "Antrag: Abgelehnt". `votes.result_scope` moved from `application` to `proposition`, and `result_raw` and `result_source` stay `accepted` and `official`. The Bundestag's page still shows the error, so the entry stands for a correction request.

### E7. Ten speaker ids are given to more than one person

- **Status:** verified 2026-11-07, on the 716 cached XML files of the A3 store, scanning every `<redner>`. The first scan on 2026-11-06 found two of these ids. The last three were found on 2026-11-17, when the T4 run's WP 18 rebuild refused on two of them: the build's name check, run offline over the parsed units of the 719 stored sittings and the XML of the 83 sittings T4 acquires, found those two and `11002190` in 19/1. 21/106's XML has not been fetched, so it was not scanned.
- **Source:** `https://dserver.bundestag.de/btp/<WP>/`, the files of the sittings named below.
- **What is wrong:** `<redner id>` is meant to identify one person.
  - `id="10000"`: "Marja-Liisa Völlers (SPD)" in 19/49 and 19/57; "Olaf in der Beek (FDP)" in 19/16; "Dr. Carsten Sieling, Bürgermeister (Bremen)" in 19/60. The Sieling entry also prints "Carsten Sieling," as `<vorname>`, "Bürgermeister" as `<nachname>` and "Bremen" as `<fraktion>`.
  - `id="999990141"`: Dr. Mehmet Daimagüler in 20/144; Judith Gerlach, Staatsministerin (Bayern), in 20/121 and 20/194.
  - `id="999990124"`: Annette Widmann-Mauz in 18/39, 18/53, 18/72, 18/84 and 18/91; Dr. Andreas Bovenschulte in 20/21.
  - `id="999990108"`: Anette Kramme in 18/53, 18/72 and 18/78; Maika Friemann-Jennert in 19/228.
  - `id="999990127"`: Enak Ferlemann in 18/44, 18/54, 18/59, 18/76, 18/81, 18/87 and 18/91; Peter Beuth in 20/46, 20/75 and 20/95.
  - `id="999990109"`: Gabriele Lösekrug-Möller in ten sittings of WP 18, five of them with a Rede; Tim Ostermann in an annex of 19/234.
  - `id="11003609"`: Sibylle Pfeiffer; Michael Roth, once, in the speaker list of 18/230.
  - `id="11004105"`: Dr. Thomas de Maizière's own id, printed for him in 69 sittings of WP 18 and 19 (in part of WP 18 as "Dr. Thomas Maizière"); Bundespräsident Dr. Frank-Walter Steinmeier's address in 18/223 (`ID1822300400`), whose own id is `11004167`.
  - `id="11002190"`: Dr. Hermann Otto Solms's own id; Präsident Dr. Wolfgang Schäuble's inaugural address in 19/1 (`ID19101300`), whose own id is `11001938`. The table of contents of 19/1 also prints it for Dr. Marco Buschmann (FDP), whose own id is `11004023`; a table of contents is not stored.
  - `id="999990055"`: Monika Heinold, Ministerin (Schleswig-Holstein), in 18/180 (`ID1818001000`); Thomas Heilmann, Senator (Berlin), in 18/183 (`ID1818302300`), who has his own id `11004741` as an MdB from WP 19.
- **Outside confirmation:** the CPP-BT codebook (version 2026-09-19, section 5.3) documents id 10000 as assigned several times.
- **Our side:** fixed 2026-11-07. `scripts/person_corrections.json` says who each printed name is for the five ids with stored units, and the build refuses a Redner-ID printed with unrelated names until it has an entry (`docs/stable-ids.md`). `11003609` has no entry: its second person is in a speaker list that is not stored. `999990109` has one since 2026-12-25, and Mende his own id `11005303` in the entry of `11005304`. `11004105`, `11002190` and `999990055` have an entry since 2026-11-17, before the T4 run stores their sittings. De Maizière and Solms hold their ids: their records keep them, and only the other speaker's Rede moves to that speaker's own id. Since 2026-11-17 the parser reads a Land's name in `<fraktion>` beside a Bundesrat member who speaks for that Land as no Fraktion (`derive.printed_fraktion`), so Sieling's Rede `ID196001500` counts for the Bundesrat with no Fraktion, as the store's other Bundesrat Reden do.

### E8. 19/36: a Zu-Protokoll continuation filed under the title of the absentee list

- **Status:** verified 2026-11-13, on the XML fetched 2026-11-12.
- **Source:** `https://dserver.bundestag.de/btp/19/19036.xml`, `<anlage>` "Anlage 2": `<anlagen-text anlagen-typ="Liste der entschuldigten Abgeordneten">`, holding `<rede id="ID193616800">` (Martina Stamm-Fibich, SPD).
- **What is wrong:** the `anlagen-typ` repeats the title of Anlage 1, the real list of absent members. Anlage 2 holds no list. Its own headings read "Zu Protokoll gegebene Fortsetzung des abgebrochenen Redebeitrages der Abgeordneten Martina Stamm-Fibich (SPD)" and "(Tagesordnungspunkt 5, Seite 3370 C)". In TOP 5 (`ID193602600`) Stamm-Fibich breaks off her speech for her voice, the chair offers to take the rest zu Protokoll, and a footnote points to Anlage 2. The protocol's Inhaltsverzeichnis lists Anlage 2 under the same heading.
- **What it should be:** an `anlagen-typ` for a written submission, as "Zu Protokoll gegebene Rede".
- **Scale:** of the 799 annex blocks with an "entschuldigt" title in 802 sittings of WP 18–21 (the 718 of the reference store and 84 excluded sittings: 50 of WP 18, 33 of WP 19 and 20/11), this is the only one holding a `<rede>`, and the only block in the 802 with a Zu-Protokoll heading under another title. Counted 2026-11-14.
- **Our side:** fixed 2026-11-13. `scripts/validate_dip_protocol.py` reads a block under that title by its first `Anlage_3` heading when the heading says "Zu Protokoll gegebene Rede(n)" or "… Fortsetzung" (`MISTITLED_ZU_PROTOKOLL`), so the text is a `zu_protokoll` Beitrag under TOP 5. Before #147 the parser dropped it without a word; from #147 until this fix the sitting refused (`docs/plans/withholding-preflight/report.md`, "19/36").

### E9. 18/158: the 37 declarations of Anlage 7 are printed in the Sitzungsverlauf

- **Status:** verified 2026-11-15, on the XML fetched 2026-11-12 (`~/agent-runs/w1/xml`, sha256 as in `docs/plans/withholding-preflight/preflight.json`).
- **Source:** `https://dserver.bundestag.de/btp/18/18158.xml`. After the sitting's close ("Die Sitzung ist geschlossen.", "(Schluss: 21.16 Uhr)") the `<sitzungsverlauf>` goes on with `<tagesordnungspunkt top-id="Geschaeftsordnung">`, which has no heading and holds 37 `<rede>`s, `ID18158106000` (Heike Baehrens, SPD) to `ID18158109600` (Gülistan Yüksel, SPD). Each opens with its Redner's marker and runs straight into the text, as an annex declaration does ("Heike Baehrens (SPD): Angesichts der großen Zahl der Flüchtlinge …").
- **What is wrong:** these are the Erklärungen nach § 31 GO to the vote on the Asylpaket II (TOP 3 a). `<anlage>` "Anlage 7" holds only their title, `<anlagen-text anlagen-typ="Erklärungen nach § 31 GO">` with its heading and the line "zu der namentlichen Abstimmung über … (Tagesordnungspunkt 3 a)", and no `<rede>`. The protocol's Inhaltsverzeichnis lists all 37 under "Anlage 7", from page 15617 C.
- **What it should be:** the 37 `<rede>`s inside Anlage 7, as Anlage 15 holds its 9 declarations. Anlagen 2 to 6 and 8 to 14 print theirs as paragraphs, without a `<rede>`.
- **Scale:** of the 802 sittings of WP 18–21 held (the 718 of the reference store and the 84 excluded files), 18/158 is the only one with a `<rede>` of the Sitzungsverlauf that the Inhaltsverzeichnis lists under an "Anlage" block. Counted 2026-11-15.
- **Our side:** fixed 2026-11-15, before the sitting is stored. `exclude_annex_reden_in_verlauf` in `scripts/validate_dip_protocol.py` gives such a `<rede>` the status of the annex it is listed under, when that annex is a single block an `ANNEX_EXCLUSIONS` rule keeps out and holds no `<rede>` of its own, and drops the TOP it leaves empty. The 37 are excluded as § 31 declarations, as the 9 in Anlage 15 are. They are not withheld, so they count against no coverage share. Without the rule they were 37 Reden (`docs/plans/t4-acquire/n8-review.md`, on branch `claude/clever-ellis-b1cafc`).

### E10. 19/13: the heading of the Befragung der Bundesregierung has a space inside a word

- **Status:** verified 2026-11-15, on the XML fetched 2026-11-12.
- **Source:** `https://dserver.bundestag.de/btp/19/19013.xml`, `<tagesordnungspunkt top-id="Tagesordnungspunkt 1">`: `<p klasse="T_fett">Befr agung der Bundesregierung</p>`. The Inhaltsverzeichnis spells it "Befragung der Bundesregierung: Verordnung zur Änderung der Schweinepest-Verordnung …". The same file also prints "Tagesordnung spunkt" in the chair's text.
- **What it should be:** "Befragung der Bundesregierung".
- **Scale:** in the 802 sittings of WP 18–21 held, no other heading that names a Befragung or a Fragestunde is broken this way. A scan for a word split by a space (both halves rare, the joined word common in the corpus) finds eight other headings in seven sittings, none of them in a word that decides what a turn counts as: 19/37 "Drucksach e 19/2509", 19/63 "h ier" (twice), 19/67 "Ver einbarte Debatte", 19/69 "Bun desregierung", 19/74 and 19/86 "Immissionsschutzgesetze s", 19/101 "Sammelübersich t 247". Counted 2026-11-15.
- **Our side:** fixed 2026-11-15, before the sitting is stored. `speech_kinds.heading_formats` compares a heading with all whitespace removed, so TOP 1 is a Befragung: the minister's report stays the one Rede and the 60 other `<rede>`s are Fragen and Antworten. Without the fix, 57 of them were Reden and 3 (`ID191304800`, `ID191305000`, `ID191306000`) were withheld as refused Zwischenfragen. The eight other split headings keep their spelling on the pages.

### E11. 18/62: one turn of the chair in the Fragestunde is filed as a speaker with a Fraktion

- **Status:** verified 2026-11-20, on the XML fetched 2026-11-12 (`~/agent-runs/w1/xml`).
- **Source:** `https://dserver.bundestag.de/btp/18/18062.xml`, `<tagesordnungspunkt top-id="Tagesordnungspunkt 2">` (Fragestunde), after the answer of Dr. Günter Krings to Petra Pau's Frage: `<p klasse="redner">` with `<redner id="11002800">`, `<fraktion>CDU/CSU</fraktion>` and `<rolle_lang>Vizepräsident</rolle_lang>`, printed "Johannes Singhammer (CDU/CSU):", followed by "Sie, Frau Kollegin, haben mit Sicherheit eine Nachfrage."
- **What is wrong:** Singhammer presides at this point. His turns before and after it are `<name>Vizepräsident Johannes Singhammer:</name>` ("Frau Kollegin, Sie haben eine weitere Nachfrage."). This one turn is marked as a speaker of the CDU/CSU.
- **What it should be:** `<name>Vizepräsident Johannes Singhammer:</name>`, as the chair's other turns in the Fragestunde.
- **Scale:** in the 803 sittings of WP 18–21 held (the 801 of the reference store, 18/62 and 18/90), five presidium markers stand outside a `<rede>`; this is the only one whose person presides. Counted 2026-11-20.
- **Our side:** read as Sitzungsleitung by `mark_presidium_markers_outside_reden` in `scripts/validate_dip_protocol.py` (ADR 0004, amendment of 2026-11-20). Without the rule it was a `fragestunde_antwort` with a role no Sprechrolle rule maps.

### E12. 20/25: a stage direction is printed in the chair's element inside a speech

- **Status:** verified 2026-11-20, on the XML cached 2026-11-12 in the reference store.
- **Source:** `https://dserver.bundestag.de/btp/20/20025.xml`, Tagesordnungspunkt 5, `<rede id="ID202506700">` (Lamya Kaddor, BÜNDNIS 90/DIE GRÜNEN): `<name>(Vizepräsident Wolfgang Kubicki räuspert sich)</name>`, followed by her own closing words, "– Sofort, Herr Präsident. – Eines ist aber auch klar: …" and "Ich danke Ihnen für Ihre Aufmerksamkeit."
- **What is wrong:** `<name>` holds the label of a chair turn ("Vizepräsident Wolfgang Kubicki:"). This one holds a stage direction in parentheses: Kubicki speaks no words, and Kaddor answers him and goes on. Elsewhere the source prints such stage directions as `<kommentar>`.
- **What it should be:** `<kommentar>(Vizepräsident Wolfgang Kubicki räuspert sich)</kommentar>`.
- **Scale:** in the 806 sittings of WP 18–21 held (the reference store, with 18/62, 18/90 and 21/107 to 21/109), this is the only `<name>` whose whole text stands in parentheses. Counted 2026-11-21.
- **Our side:** read as a `<kommentar>` by `mark_stage_direction_names` in `scripts/validate_dip_protocol.py` (ADR 0004, amendment of 2026-11-20, stage directions; approved by the owner on 2026-11-21). Without the rule her last two paragraphs (52 words) were read as chair text and stored nowhere.

### E13. WP 18/19: speakers who are not the chair are printed in the chair's element

- **Status:** verified 2026-11-20 (census of [name-tag-speakers.md](plans/name-tag-speakers.md)), on the XML of the reference store; rule built 2026-11-22.
- **Source:** for example `https://dserver.bundestag.de/btp/18/18030.xml`, in the debate on Einzelplan 17 (top-id "Tagesordnungspunkt 5"), inside `<rede id="ID1803002900">` (Sönke Rix, SPD): after "Jetzt hat als nächste Rednerin die Kollegin Sylvia Pantel das Wort." the source prints `<name>Sylvia Pantel (CDU/CSU) : </name>` and her whole first Rede, then Gülistan Yüksel's and Alois Rainer's the same way. In 18/10, Tagesordnungspunkt 3, Alexander S. Neu's Rede stands as `<name>Dr. Alexander S. Neu (DIE LINKE) : </name>` outside any `<rede>`.
- **What is wrong:** `<name>` holds the label of a chair turn ("Vizepräsidentin Edelgard Bulmahn:"). These tags name a speaker who does not chair. Elsewhere the source prints such a speaker with a speaker marker, `<p klasse="redner"><redner id="…">`, and a Rede given the floor separately as a `<rede>` of its own.
- **What it should be:** a speaker marker with the person's Redner-ID, and for a whole Rede a `<rede>` of its own.
- **Scale:** 170 turns, 80,381 words, in 51 sittings: 167 in WP 18 (18/3 to 18/223), and 19/99, 19/104 and 19/125. WP 20 and 21 print none. Counted 2026-11-20 over 803 files and again 2026-11-22 over the 806 held.
- **Our side:** each turn is listed in `scripts/reviewed_units.json` (kinds `name_*`) and rewritten into a speaker marker by `mark_name_speakers` in `scripts/validate_dip_protocol.py` (ADR 0004, amendment of 2026-11-22). Before the rule, the words were stored nowhere, 18/6 `ID1800602300` and 18/36 `ID1803601400` were withheld, and 18/104 `ID1810402200` was an empty Rede with no speaker.

### E14. WP 18 to 21: speakers printed with a marker outside any `<rede>`

- **Status:** verified 2026-11-22 (census of [loose-speaker-markers.md](plans/loose-speaker-markers.md)), on the XML of the reference store; rule built 2026-11-22.
- **Source:** for example `https://dserver.bundestag.de/btp/18/18007.xml`, Zusatztagesordnungspunkt 1: after "Das Wort hat der Kollege Jan Korte für die Fraktion Die Linke." the source prints `<p klasse="redner"><redner id="11003790">…</redner>Jan Korte (DIE LINKE): </p>` and his 885-word Rede directly in the `<tagesordnungspunkt>`; the first `<rede>` of the TOP is the next speaker's. In 18/6 Tagesordnungspunkt 16, Golze's, Bär's and Brantner's Reden stand the same way.
- **What is wrong:** outside a Fragestunde, a speaker's words stand in a `<rede>`. These markers open a Rede, a reply or a Zwischenfrage with no `<rede>` around it.
- **What it should be:** a `<rede>` of its own for a Rede, and the turn inside the `<rede>` it belongs to for a reply.
- **Scale:** 74 markers, 19,686 words, in 31 sittings: 23 whole Reden in 11 WP 18 sittings, and short turns next to a `<rede>` in WP 18 to 21 (19/114 holds 18 markers). Counted 2026-11-22 over the 806 held files.
- **Also before the first agenda item:** 94 more markers, 27,771 words, stand directly in `<sitzungsbeginn>` in 22 sittings of WP 18 to 20, mostly debates zur Geschäftsordnung. Counted 2026-12-17 over the same files ([opening-debates.tsv](plans/opening-debates/opening-debates.tsv)). In 19/223, after "Das Wort hat der Abgeordnete Dr. Baumann.", the source prints `<p klasse="redner"><redner id="11004662">…</redner>Dr. Bernd Baumann (AfD):</p>` and his Rede there. Other sittings print such debates as `<rede>` elements in a `<tagesordnungspunkt>`.
- **Our side:** each marker is listed in `scripts/reviewed_units.json` (kinds `loose_*`) and placed by `mark_loose_markers` in `scripts/validate_dip_protocol.py` (ADR 0004, amendment of 2026-11-22 on markers outside any `<rede>`). Those in `<sitzungsbeginn>` are listed since 2026-12-17 and moved into a first agenda item of their own by `adopt_opening_debate` (amendment of that day). Before the rules, the words were stored nowhere.

### E15. WP 18 to 20: an MdB who joined mid-period is printed under a provisional Redner-ID, at first or throughout

- **Status:** verified 2026-11-23, on the 806 XML files of the reference store, scanning every `<redner>`, against the MdB-Stammdaten (Stand 2026-04-29). The last 8 of the 22 verified 2026-12-23 the same way, on 813 XML files.
- **Source:** `https://dserver.bundestag.de/btp/<WP>/`, for example `https://dserver.bundestag.de/btp/19/19194.xml`: `<redner id="999990105">` for Dr. Janosch Dahmen (BÜNDNIS 90/DIE GRÜNEN), whose mandate began on 2020-11-12. From 19/226 on he is `<redner id="11004962">`, his id in the MdB-Stammdaten.
- **What is wrong:** `<redner id>` is meant to be one id per person. These 22 MdBs have an id starting with 999. 16 have two: the provisional id after joining, for one sitting (Bartz, Vontz, Warken) up to the rest of the Wahlperiode (Rinkert, 20/79 to 20/191), and the id of the MdB-Stammdaten afterwards. Three of the 16 had sat in WP 18 and are printed under the id of the MdB-Stammdaten there too, before the provisional one: Gisela Manderla (999980200 in 19/74 and 19/84, 11004348 again from 19/89), Carsten Träger (999190001 in 19/12 to 19/83, 11004426 again from 19/97) and Nina Warken (999980202 in 19/98, 11004437 again from 19/146). The other 6 are printed under the provisional id in all their sittings and never under the id of the MdB-Stammdaten.
- **Which:** Manderla 999980200 → 11004348; Bubendorfer-Licht 999990089 → 11004956; Weingarten 999990085 → 11004950; Lehmann 999990088 → 11004953; Bach 999990092 → 11004957; Nölke 999990096 → 11004958; Schneidewind-Hartnagel 999990084 → 11004951; Ludwig 999990087 → 11004954; Martin 999990097 → 11004959; Dahmen 999990105 → 11004962; Bünger 999990123 → 11005289; Bartz 999990130 → 11005301; Rinkert 999990129 → 11005300; Vontz 999990132 → 11005302; Träger 999190001 → 11004426; Warken 999980202 → 11004437. Under the provisional id only: Bähr-Losse 999980100 → 11004640; Hajek 999980101 → 11004641; Höschel 999980102 → 11004642; Natterer 999990104 → 11004961; Nordt 999990107 → 11004966; Gohl 999990110 → 11004968. The sittings of each are in `scripts/person_corrections.json` (`same_person`).
- **What it should be:** the id of the MdB-Stammdaten from the first sitting on.
- **Scale:** 14 of these are the MdBs whose DIP roster record the second id kept apart, joined since 2026-11-23. Of the 8 joined on 2026-12-23, the 6 printed under the provisional id only had a page without a Mandat, because no record of theirs held the id of the MdB-Stammdaten; Träger's and Warken's page showed the Mandate, and their provisional id stood on a second page without one. Not among the 22 are two MdBs printed under a provisional id that the Bundestag also gave to someone else (E7): Maika Friemann-Jennert (999990108, 19/228) and Tim Ostermann (999990109, an annex of 19/234 that is not stored). Among the other Redner-IDs of this form (government members, Bundesrat members and guests), 21 persons are printed under two or three ids; they are listed in `docs/plans/person-matching/report.md` and joined since 2026-12-25.
- **Our side:** joined: a reviewed `same_person` entry makes the two ids one Personenkennung, the id of the MdB-Stammdaten first. `mps.xml_redner_id` keeps the printed id on each record.

### E16. WP 19 to 21: 35 protocol files are first editions that stop before the sitting ends

- **Status:** verified 2026-11-23 on the cached XML, with five PDFs read against it.
- **Source:** for example `https://dserver.bundestag.de/btp/20/20147.xml`. The last `<rede>` of the Sitzungsverlauf is `ID2014714100` (Karsten Hilse, AfD, p. 18766 B), which ends "Jetzt rufe ich auf Michael Kruse für die FDP-Fraktion." Then comes `<p klasse="Ende">Der gesamte und damit endgültige Stenografische Bericht der 147. Sitzung wird am 23. Januar 2024 veröffentlicht.</p>`, and `<sitzungsende sitzung-ende-uhrzeit="23:31"/>`. The same notice closes the Inhaltsverzeichnis and the last annex. `https://dserver.bundestag.de/btp/20/20147.pdf` (Last-Modified 23 Jan 2024, md5 equal to DIP's `pdf_hash`) goes on with Michael Kruse at p. 18767 A, to "(Schluss: 23.31 Uhr)" on p. 18799, and has no such notice.
- **What is wrong:** the XML is the partial edition of a long sitting. The final one was published as PDF and the XML was never replaced. Missing are the rest of the Sitzungsverlauf and the annexes that belong to it, among them nearly all the sitting's Reden zu Protokoll: the PDF of 20/147 has 20 annexes, 12 of them "Zu Protokoll gegebene Rede(n)"; the XML has 9, with one.
- **What it should be:** the XML of the complete report at the same address, with its pages and annexes.
- **Scale:** 35 of the 816 sittings held on 2026-12-31, the 33 of the count of 2026-11-23, 21/115 and 21/118: 19/55; 20/141, 147, 175, 178, 185, 191, 194, 203, 207, 209, 210; 21/14, 21, 31, 34, 37, 40, 47, 53, 56, 59, 65, 68, 80, 83, 86, 89, 96, 99, 102, 105, 108, 115, 118. After the last printed `<rede>`, DIP lists 1,261 Reden (WP 19: 41, WP 20: 389, WP 21: 831; without 23 farewells and greetings by the chair, all in WP 20, that DIP also types as "Rede") and, in all 35 sittings, 449 Reden zu Protokoll more than the XML prints (WP 20: 148, WP 21: 301). Per sitting, without 21/115 (27 Reden, 3 zu Protokoll) and 21/118 (45 Reden, 17 zu Protokoll): [per-sitting.tsv](plans/zu-protokoll-gap/per-sitting.tsv). 19/107 prints the notice too, but holds the whole sitting.
- **Checked elsewhere, 2026-11-23:** dserver serves all 33 files with the cached size, and each cached file's md5 is DIP's `xml_hash`. Read for 20/147 only: the XML on the Open Data page is byte-identical, and DIP's `plenarprotokoll-text` ends with the same notice, though its `pdf_hash` is the final PDF's. In the five PDFs read (20/147, 20/178, 21/40, 21/83, 21/99), the page DIP gives prints every one of the 262 Reden after the cut and the 157 Reden zu Protokoll (one label stands on the next page). Of the other 28 only the closing line was read, on 2026-11-24; all 28 have the md5 of DIP's `pdf_hash`. **21/115, 2026-12-17:** dserver still serves the cut file; its PDF (md5 equal to `pdf_hash`) prints all 30 units after the cut on the page DIP gives, and the same end time as the XML, 22:45. 21/118, held since 2026-12-31, was not read against its PDF yet.
- **20/210 also** prints its Inhaltsverzeichnis with empty page numbers (`<xref div="" pnr="" …>`) and two end times, 02:19 in the head and 02:15 at the end. Its PDF prints "(Schluss: 2.19 Uhr)".
- **End times:** in four more sittings the PDF's "(Schluss: …)" is not the XML's `sitzung-ende-uhrzeit`: 19/55 prints 1.28 (XML 01:30), 20/178 23.12 (23:11), 21/89 23:37 (23:36), 21/96 00:15 (00:16). Per sitting: [end-times.tsv](plans/zu-protokoll-gap/end-times.tsv).
- **Effect on open-parlament:** the Reden, Beiträge and Tagesordnungspunkte after the cut are stored nowhere.
- **Our side** ([ADR 0006](adr/0006-mark-cut-protocol-files.md), [cut-protocols.md](plans/cut-protocols.md)): each such file is marked (`protocols.xml_cut`) and its sitting kept; what DIP lists after the cut is in `unprinted_contributions` and counts nowhere; its weeks and months are *unvollständig erfasst* for Fakten on Reden; the four end times are corrected from the PDFs by a reviewed list (`scripts/reviewed_end_times.json`); the dossier, the Puls week, person pages, DATA.md and the Daten page name the gap; the store gate checks the mark against the notice and re-runs the rule to check what the store lists. Reading the missing part from the PDFs comes after the first release.

### E17. WP 18: ten Reden zu Protokoll are printed without a `<rede>` of their own

- **Status:** verified 2026-11-23 on the XML of the reference store; read by a reviewed list since 2026-11-26; the bullet points since 2026-11-27.
- **Source:** `https://dserver.bundestag.de/btp/18/`, annexes titled "Zu Protokoll gegebene Rede(n)".
- **What is wrong:** four shapes.
  - A second speaker's text inside the previous speaker's `<rede>`, with a speaker marker: Charles M. Huber in 18/17 `ID1801712700` (Bernd Fabritius), Gabriele Schmidt (Ühlingen) in 18/66 `ID1806614200` (Martin Pätzold) and 18/112 `ID1811211800` (Matthäus Strebl), Özcan Mutlu in 18/115 `ID1811515000` (Rosemarie Hein).
  - The same without a marker, as plain text: Ralph Lenkert in 18/23 `ID1802308800` (Michael Thews; `<p klasse="J_Abstand">`), Michaela Engelmeier in 18/63 `ID1806311300` (Johannes Steiniger; `<p klasse="N_Anlage">`).
  - No `<rede>` around the text: Christian Petry in 18/34 Anlage 2, Armin Schuster in 18/46 Anlage 16, Hartmut Koschyk in 18/47 Anlage 4, Metin Hakverdi in 18/155 Anlage 2.

  The Inhaltsverzeichnis gives Huber and Lenkert a Rede-ID (`ID1801712800`, `ID1802308900`) that no `<rede>` carries.

  A fourth shape: the bullet points of six written Reden stand as loose paragraphs (`<p klasse="J">`) in the block after their `<rede>`, 24 paragraphs in all. In 18/136 Anlage 6 two after Matthäus Strebl's `ID1813611300` and four after Ralf Kapschack's `ID1813611400`, in 18/206 Anlage 6 three after Lothar Binding's `ID1820612300`, in 18/209 Anlage 20 eight after Jürgen Klimke's `ID1820916300`, in 18/243 Anlage 9 four after Ulrike Bahr's `ID1824313700`, in 19/104 Anlage 9 three after Manuel Höferlin's `ID1910418500`. The PDF prints each run inside its Rede, right after the paragraph whose colon opens it, and before the paragraph the XML prints next (PDF pages 169, 170, 182, 219, 231–232 and 224 of the five files).
- **What it should be:** a `<rede>` with a speaker marker for each, holding all its paragraphs.
- **Scale:** the annex blocks of that title in the 806 held files. 18/47 Anlage 5 prints Georg Kippels's Rede of 18/46 again without a `<rede>`; the store has it from 18/46. The Neudrucke in 18/192, 18/238 and 18/245 are reprints and not counted. A census of the 806 files on 2026-11-26 (`docs/plans/e17-wp18-texts.md`) found no other `<rede>` with two writers' markers, no other marker outside a `<rede>` and no other label paragraph. After a `<rede>`, the only loose text paragraphs in those blocks are the 24 bullet points; the other loose paragraphs after a `<rede>` are page fragments (`Standard`) and first-edition notices (`Ende`, `p`).
- **Effect on open-parlament until 2026-11-26:** Lenkert's and Engelmeier's words were stored as the other speaker's. The other eight were stored nowhere. 18/63 `ID1806309700` (Freudenstein) and 18/76 `ID1807611000` (Böhmer), both `N_Anlage` without a `<redner>` (E3), were stored with no speaker and no text. Until 2026-11-27 the 24 bullet points, 549 words of six Reden, were stored nowhere.
- **Our side:** the ten texts and the two `<rede>`s without a marker are listed in `scripts/reviewed_units.json` (kind `annex_rede`) and placed by `mark_annex_texts` in `scripts/validate_dip_protocol.py`. Each text becomes a zu Protokoll gegebener Beitrag of its writer. A text inside another writer's `<rede>` is split off as `<id>:<n>`, `<n>` its marker's place in the `<rede>`. Freudenstein's and Böhmer's `<rede>`s get their writer under their own id. A text in no `<rede>` becomes `annex:<block>:<place>`. A zu-Protokoll block where a `<rede>` holds two or more writers' markers or none, or a marker stands outside any `<rede>`, now refuses its sitting unless the list names it. A `<rede>` there holding a speaker marker without a Redner-ID refuses its sitting too, and no list entry can fix that; none of the 4,044 markers in those blocks' `<rede>`s lacks one (`docs/plans/zu-protokoll-gap/census.py` on the 806 held files, 2026-12-09: "speaker markers in the <rede>s of zu-Protokoll blocks: 4044, without a Redner-ID: 0"). That count is over the raw XML, as the source prints it. The refusal reads the direct `<rede>` children after the reviewed rewrites, which hold 4,052 markers on the same files: of the 8 more, seven are markers the `annex_rede` entries create (18/23, 18/34, 18/47, 18/63 two, 18/76, 18/155), and one is Schuster's marker in 18/46, which the source prints directly in the block, outside any `<rede>`, and its entry wraps into one. The six runs of bullet points are listed with kind `annex_paragraphs` (each `reason` names the PDF page) and moved back into their Rede after the paragraph the PDF prints them after. An entry names the run's first and last paragraph by their opening and closing words, and the run is those two and what stands between them, text paragraphs only. A text paragraph left behind the last one refuses the sitting like any other loose text. A page scrap, a bare page anchor or a marker between the first and the last paragraph, a last paragraph that is missing, found twice or ahead of the first, and two runs that overlap stop the run with the entry named. A text paragraph (`J`, `J_1`, `J-Strich`, `J_Abstand`, `N_Anlage`, `O`, `Z`, or none) standing loose after a `<rede>`, with no annex heading between, now refuses its sitting unless the list names it. Plain text with no marker inside a `<rede>`, and loose text in a paragraph class not in that list, give no such sign.

### E18. WP 18: 13 Reden end at the chair's remark and go on as a new `<rede>`

- **Status:** verified 2026-11-23 on the 806 XML files of the reference store (census of [split-reden.md](plans/split-reden.md), section 1); read by a reviewed list since 2026-11-23.
- **Source:** for example `https://dserver.bundestag.de/btp/18/18021.xml`: Dagmar Schmidt's Rede `ID1802102800` stops at a remark of the chair, and her next words follow as `ID1802103000`, a `<rede>` of her own, with nobody else speaking between.
- **What is wrong:** one Rede, printed as two `<rede>` of the same Redner. In seven of the 13 the first part does not even stand as a `<rede>`: it is printed inside the `<rede>` of the speaker before (C1's shape), from where the parser splits it off as `<id>:<n>`.
- **Which:** 18/11 Schiewerling (`ID1801103300:2`, `ID1801103400`) and Scharfenberg (`ID1801105300:2`, `ID1801105400`); 18/21 Schmidt (`ID1802102800`, `ID1802103000`); 18/26 Kurth (`ID1802600700:2`, `ID1802600800`) and Wiese (`ID1802602200:2`, `ID1802602300`); 18/42 Buchholz (`ID1804201900`, `ID1804202100`) and Kekeritz (`ID1804205200`, `ID1804205400`); 18/59 Schwesig (`ID1805900100`, `ID1805900300`); 18/63 Lindholz (`ID1806305200:2`, `ID1806305300`); 18/70 Binder (`ID1807005100:2`, `ID1807005200`); 18/88 Lange (`ID1808801400`, `ID1808801600`); 18/98 Wilms (`ID1809801000:9`, `ID1809801100`); 18/110 Hahn (`ID1811004100`, `ID1811004300`).
- **What it should be:** one `<rede>` holding the whole Rede, the chair's remark inside it as elsewhere.
- **Scale:** these 13, all WP 18. 19/224 Weisgerber's two `<rede>` are no case: the chair announces the second as a repeated Redebeitrag. E1 and C1 hold the opposite fault, a turn of its own printed inside another `<rede>`.
- **Effect on open-parlament until 2026-11-23:** each part counted as a Rede, 13 Reden too many.
- **Our side:** each is an `own_words` entry of `scripts/reviewed_units.json`, joined by `join_own_words` in `scripts/validate_dip_protocol.py` before any kind is decided (ADR 0004, amendment of 2026-11-23 on split Reden). The Rede keeps its first part's id, or, where the parser made that id, the Bundestag id of the rest, with the page DIP gives the Rede.

### E19. Seven sittings: a Drucksache number is misprinted under its Tagesordnungspunkt

- **Status:** verified 2026-12-23 on the XML of the reference store and DIP's Vorgänge; corrected by a listed pair since then.
- **Source:** `https://dserver.bundestag.de/btp/<WP>/<WP><sitting>.xml`, for example `https://dserver.bundestag.de/btp/18/18146.xml`, in the heading line of the Tagesordnungspunkt named below.
- **What is wrong, and what it should be:**

  | Sitting | Printed | Should be | DIP Vorgang that holds the right number |
  |---|---|---|---|
  | 18/37, Tagesordnungspunkt 19 | 18/148 | 18/1489 | 56133, "Gesetz zur Verbesserung des Erwerbsminderungsschutzes" |
  | 18/146, Tagesordnungspunkt 18 | 8/6940 | 18/6940 | 69792, with the Antrag 18/6327 of the same line |
  | 19/46, Einzelplan 07 | 19/242 | 19/2425 | 235198, with 19/2424 of the same line |
  | 19/166, Tagesordnungspunkt 23 | 19/20017 | 19/20107 | 244967, with the Antrag 19/8357 of the same line |
  | 19/210, Zusatzpunkt 13 | 19/19/26544 | 19/26544 | 273623, "Drittes Corona-Steuerhilfegesetz" |
  | 19/230, Tagesordnungspunkt 48 | 19/2881 2 | 19/28812 | 272285, with the Antrag 19/25801 of the same line |
  | 20/208, Zusatzpunkt 23 | 22/13168 | 20/13168 | 314905, with the Gesetzentwurf 20/12773 of the same line |

  The Inhaltsverzeichnis of 18/37, 19/46 and 19/230 prints the right number; that of 18/146, 19/166 and 19/210 repeats the misprint. 20/208 links its misprint to `https://dserver.bundestag.de/btd/22/131/2213168.pdf`, a Drucksache of a Wahlperiode that does not exist yet.
- **Scale:** found by three checks on the 813 held files: numbers whose Wahlperiode is neither the sitting's nor the one before (the third such number, 16/4146 in 18/173, is right), numbers followed by a slash or a digit, and numbers whose DIP title fits nothing else under the Tagesordnungspunkt. A misprint that names a paper on the same subject would not show.
- **Effect if uncorrected:** 18/148, 19/19, 19/242, 19/2881 and 19/20017 are real Drucksachen on other subjects, so the Tagesordnungspunkt would name the wrong paper.
- **Our side:** `PRINTED_MISPRINTS` in `scripts/validate_dip_protocol.py` gives the number meant for exactly that sitting and number, without a link. A number with a second slash that is not listed is not read.

### E20. 19/32, 19/33, 19/162 and 19/173: Inhaltsverzeichnis entries carry the Rede-ID of another person's Rede

- **Status:** verified 2026-12-23 on the XML of the 813 held sittings and the PDF of the sittings named.
- **Source:** `https://dserver.bundestag.de/btp/19/19033.xml`: from `ID193303300` to `ID193308500` each entry carries the id of the `<rede>` before the one it names, so `ID193303400` is Peter Altmaier's Rede in the text and somebody else's in the Inhaltsverzeichnis.
- **Which:** 74 entries: 19/33 (53), 19/162 (16, `ID1916210500` to `ID1916212000`), 19/32 (3: `ID193203800`, `ID193203900`, `ID193204000`), 19/173 (1: `ID1917303600`, the entry of Klaus Ernst, the Rede of Jens Beeck) and 18/237 (1: `ID1823725400`, the entry of Sebastian Hartmann, the text of Michael Hartmann, both SPD).
- **What it should be:** the id of the Rede of the person the entry names. The page beside the name is that person's in the PDF. 18/237 is the exception: there the id and the place (24306 A) are Michael Hartmann's, where DIP has that Rede zu Protokoll, and the printed name and Redner-ID are the error.
- **No case:** 19/1 `ID19100700` prints Marco Buschmann under two Redner-IDs (`11002190`, `11004023`). Name, Fraktion and page are his.
- **Effect on open-parlament until 2026-12-23:** 66 Reden had the page of another Rede, and Kerstin Radomski's in 19/33 had none.
- **Our side:** `release_misfiled_entries` in `scripts/validate_dip_protocol.py` drops the id of such an entry. It then counts for the person it names (`listed_pages`), or for nobody.

### E21. 21/6 and 21/30: Inhaltsverzeichnis entries print one person's name beside another's Redner-ID

- **Status:** verified 2026-12-23 on the XML and the PDF of both sittings.
- **Source:** `https://dserver.bundestag.de/btp/21/21006.xml`, `ID21614500` to `ID21616000` (16 entries), and `https://dserver.bundestag.de/btp/21/21030.xml`, `ID213016300` to `ID213017100` (9 entries): the `<redner>` of the entry is the speaker of the `<rede>`, the printed name is somebody else's.
- **Single entries of the same kind, with a namesake:** 19/170 `ID1917016200` prints "Dr. Christian Jung (FDP)" for the Rede of Ingmar Jung (CDU/CSU), 21/34 `ID213405900` "Martin Hess (AfD)" for Nicole Hess, 21/53 `ID215302800` "Daniela Ludwig (CDU/CSU)" for Dr. Saskia Ludwig. Id and page are right: DIP has the three Reden at 21334 C, 3700 B and 6294 C.
- **What is wrong:** in 21/6 the names are shifted and id and page are right, but for one quadrant: `ID21615000` (Alexander Engelhard) is listed at 448 A, and the PDF prints the speaker's name at 448 B, where DIP has the Rede. In 21/30 the pages are not the Reden's: `ID213016600` Jan Dieren begins on 3187 D. Nothing in the XML tells the two cases apart.
- **The cause in 21/30:** the `<rede>` of Kay Gottschalk (`ID213017100`) stands in the wrong item, between two Reden on Tagesordnungspunkt 6. The PDF prints it as the last Rede on Tagesordnungspunkt 5, at 3182 D; the chair calls Tagesordnungspunkt 6 after it, on p. 3184. The names of the Inhaltsverzeichnis keep the printed order, the ids follow the `<rede>`s, so the nine entries from Gottschalk's place on are shifted by one.
- **What it should be:** name, id and page of one Rede, as the Inhaltsverzeichnis of each PDF prints them, and Gottschalk's `<rede>` in Tagesordnungspunkt 5.
- **Effect on open-parlament until 2026-12-23:** nine units of 21/30 had a wrong page, seven Reden, a Kurzintervention and an Erwiderung. Gottschalk's Rede counted for Tagesordnungspunkt 6, whose range was 3183 A to 3193 C instead of 3184 B to 3193 C. In 21/6 Engelhard's Rede had 448 A instead of 448 B.
- **Our side:** such an entry gives nobody a page, but for the three with a namesake, whose page stands (`names_somebody_else`). The places come from the PDF (`page` entries of `scripts/reviewed_units.json`). Gottschalk's entry names the `item` the PDF prints his Rede under, and `move_misfiled_reden` in `scripts/validate_dip_protocol.py` puts it there.

### E22. WP 18 to 21: the Inhaltsverzeichnis names the wrong place of a Rede

- **Status:** verified 2026-12-23, 2026-12-25 and 2026-12-26 on the XML and the PDF of each sitting.
- **Source:** `https://dserver.bundestag.de/btp/18/18007.xml` lists "Jan Korte (DIE LINKE)" at 364 C (`rid="ID1800703600"`), `https://dserver.bundestag.de/btp/18/18074.xml` "Susann Rüthrich (SPD)" at 7106 D (`rid="ID1807403700"`). The Inhaltsverzeichnis of each PDF prints the same. No `<rede>` in either file carries the `rid`; the Reden stand outside any `<rede>` (E14).
- **What it should be:** 364 B and 7106 B, where the PDF prints the speaker's name and where DIP has the Rede.
- **Which:** the same with seven Reden printed inside another person's `<rede>`, XML → PDF and DIP: 18/11 Lothar Binding 718 B → 718 D, 18/17 Bettina Kudla 1319 D → 1320 D, 18/29 Doris Wagner 2401 C → 2401 D, 18/30 Albert Rupprecht 2467 D → 2467 C and Kai Gehring 2472 C → 2472 B, 18/34 Volker Beck 2920 B → 2920 C, 18/68 Michaela Engelmeier 6490 D → 6490 C.
- **Also a wrong page, in six entries that carry the right Rede-ID** (XML → PDF and DIP): 18/83 Henning Otte `ID1808300500` 7802 C → 7902 C, 18/121 Ekin Deligöz `ID1812105900` 11800 D → 11798 C, Petra Crone `ID1812106000` 11735 C → 11799 D, Marcus Weinberg `ID1812106200` 11806 B → 11802 B and Franziska Brantner `ID1812106300` 11807 B → 11805 A (the Inhaltsverzeichnis of the PDF prints the same misprints), and the Rede zu Protokoll of Doris Wagner in 18/133 `ID1813313700` 13058 A → 13057 D.
- **Also a wrong quadrant, in 21 entries that carry the right Rede-ID** (XML → PDF): 18/2 `ID1800202200` 63 B → A, 18/10 `ID1801001300` 598 D → C, 18/17 `ID1801702200` 1231 D → C, 18/22 `ID1802201500` 1723 D → C, 18/26 `ID1802601700` 2023 B → A and `ID1802602000` 2028 B → A, 18/27 `ID1802704100` 2216 D → C, 18/39 `ID1803909000` 3434 C → A and `ID1803909300` 3437 D → B, 18/43 `ID1804303300` 3891 B → A, 18/57 `ID1805701700` 5247 D → C, 18/63 `ID1806306800` 5888 D → C, 18/66 `ID1806602800` 6143 B → A and `ID1806610800` 6250 S → A, 18/91 `ID1809109000` 8692 D → C, 18/94 `ID1809403500` 8934 C → D and `ID1809406900` 8977 B → A, 19/18 `ID191803200` 1548 FFF → A, 20/85 `ID208507900` 10136 C → D and `ID208510000` 10159 C → D, 21/30 `ID213017200` 3192 C → D. DIP agrees with the PDF except for 18/26 `ID1802601700`, where it has the misprint. The Inhaltsverzeichnis of the PDF prints the same misprints, except for 19/18 and 21/30, where only the XML has them.
- **Scale:** these 36. Another 11 Reden of the 66 sittings whose PDF was read stand so near the line between two quadrants that the label and DIP outvote the Inhaltsverzeichnis; they keep the printed place (TODOS.md, "Reden whose Inhaltsverzeichnis entry prints no page"). The other sittings are unchecked: where DIP lists exactly one Rede of the person in the sitting, its quadrant differs from the Inhaltsverzeichnis on the same page for 1,038 of 51,853 Reden, and either source can be the wrong one (18/23 Heiko Maas is on 1828 D, where DIP has 1828 B).
- **Our side:** each has a `page` entry with the misprinted place (`printed`) in `scripts/reviewed_units.json`.

### E23. WP 18 and 19: 41 Tagesordnungspunkte print their heading in the wrong element or paragraph class

- **Status:** verified 2026-12-23 on the 813 XML files of the reference store, the class `O` on 2026-12-24. The parser reads 30 of the 41 since 2026-12-23 and the 11 in class `O` since 2026-12-24.
- **Source:** for example `https://dserver.bundestag.de/btp/18/18010.xml`, Tagesordnungspunkt 2: "– Beratung der Beschlussempfehlung und des Berichts des Auswärtigen Ausschusses …" stands in `<p klasse="T_ohne_NaS_NaS">` and "Fortsetzung der Entsendung bewaffneter deutscher Streitkräfte …" in `<p klasse="T_E_fett">`, the classes of a second level, though no first level is printed. In `https://dserver.bundestag.de/btp/18/18228.xml`, Tagesordnungspunkt 10, "Zweite und dritte Beratung des von der Bundesregierung eingebrachten Entwurfs eines … Gesetzes zur Änderung des Straßenverkehrsgesetzes" stands in `<p klasse="O">`, a class of the spoken text.
- **What is wrong** (counted on 2026-12-24, before the sections of E25 were split; since 2026-12-26, 430 of 8,395 have no heading, and since 2026-12-31, 432): of the 7,920 Tagesordnungspunkte with a heading, 7,859 print it in `<p>` of the classes `T_NaS`, `T_fett` or `T_ohne_NaS` that stand directly in the `<tagesordnungspunkt>`; five of these print only a reading there, and the heading itself in class `O` (last group). 18/49 TOP 1 and 18/89 Zusatztagesordnungspunkt 4 print it in the same classes, but in `<sitzungsbeginn>`. Both belong to C7 and are not counted in the 41. 23 have only lines of the class for a Zusatzpunkt (`T_ZP_NaS`); four of these are no Zusatzpunkt (20/143 TOP 2; 20/159 TOP 1, 3 and 4). The other 36 print theirs elsewhere: 30 in the first five groups and six in the last, which also holds the five above. 389 Tagesordnungspunkte have no heading in the store:
  - **Only in the classes of a deeper level, 12:** 18/3 Zusatztagesordnungspunkt 4; 18/10 Tagesordnungspunkt 2; 18/30 "Einzelplan 15"; 18/54 Tagesordnungspunkt 25; 18/60 Tagesordnungspunkt 15; 18/70 Tagesordnungspunkt III; 18/100 Tagesordnungspunkt 30; 18/106 Tagesordnungspunkt 16; 18/112 Tagesordnungspunkte 9 and 17; 18/115 Tagesordnungspunkte 13 and 36.
  - **In those classes, beside the line of a Zusatzpunkt (`T_ZP_NaS`), 3:** 18/63 Tagesordnungspunkt 5; 18/88 Tagesordnungspunkt 23; 18/103 Tagesordnungspunkt 23.
  - **In the class of a Drucksachen line (`T_Drs`), 1:** 18/159 Zusatzpunkt 4, "Wahl der vom Deutschen Bundestag zu benennenden Mitglieder des Kuratoriums des Deutschen Instituts für Menschenrechte …".
  - **In `<top-titel>` instead of `<p>`, 9:** 18/1 Tagesordnungspunkte 2 to 6 and all four items of 18/2. No other file has this element.
  - **Inside the first `<rede>`, 5:** 19/1 Tagesordnungspunkt 1; 19/9 Tagesordnungspunkt 1; 19/19 Tagesordnungspunkte 2, 3 and 4.
  - **In the class `O`, before the line of the Drucksache, 11:** 18/130 Tagesordnungspunkte 23 and 24, 18/220 Zusatzpunkt 1, 18/228 Tagesordnungspunkt 10, 19/26 Zusatzpunkt 5 and 19/62 Zusatzpunkt 15 have nothing else. 18/130 Tagesordnungspunkte 19 to 22 and 18/225 Zusatzpunkt 2 also print a reading the chair calls ("Dritte Beratung") in `T_fett`.
- **Only the opening line in the class `O`, 7:** the rest of the heading stands in the usual classes, so these are not counted in the 41. "Beratung …" before the title in 18/130 Tagesordnungspunkt 11, 18/234 Zusatzpunkt 6, 19/23 Tagesordnungspunkt 13 (four times), 19/33 Zusatzpunkt 2, 19/39 Zusatzpunkt 7 and 19/46 Zusatzpunkt 2; "Vereinbarte Debatte" in 19/25 Zusatzpunkt 1.
- **In another section, 7 (not counted in the 41):** 18/15 Zusatztagesordnungspunkt 7, 18/119 Tagesordnungspunkt 1 (first section, `top-id` "Geschaeftsordnung"), 18/122 Tagesordnungspunkt 1 (second section), 19/34 and 19/50 Tagesordnungspunkt 1 (third section) have a section without a heading, and `<sitzungsbeginn>` prints it. These five are read since 2026-12-26. So is that of 19/113 Tagesordnungspunkt 1 since 2026-12-28 (Haushaltsgesetz 2020 and Finanzplan); before, the correction printed at the end of its section ("Berichtigung") stood as its heading. That of 19/4 Tagesordnungspunkt 3, read since 2026-12-25 (E25), ("Fortsetzung der Beteiligung bewaffneter deutscher Streitkräfte zur Ausbildungsunterstützung …") stands at the end of `<rede>` `ID19401600`, in the section before.
- **Only the opening line in another section, 8, read since 2026-12-26:** it ends the last `<rede>` of the section before in 18/33 Tagesordnungspunkte 24 and 12, 18/46 Tagesordnungspunkt 32, 18/76, 18/82, 18/85 and 18/89 (Zusatztagesordnungspunkte 2, 4, 2 and 5) and 18/104 Zusatztagesordnungspunkt 5. Six of them also print the opening line of a Zusatzpunkt called with them (18/33 Tagesordnungspunkt 24, 18/46, 18/82, 18/85, 18/89, 18/104); it stands in the heading too.
- **Also wrong in 18/30:** the section that prints the heading of the EUFOR RCA debate holds two more debates (E25).
- **What it should be:** the heading in the first-level classes, directly in the `<tagesordnungspunkt>`.
- **Effect on open-parlament until 2026-12-23:** 27 of the 30 in the first five groups had no heading, and 18/63, 18/88 and 18/103 showed only their Zusatzpunkt. All 33 Reden of the 18/30 section counted under Gesundheit, and roll-call vote 261 (EUFOR RCA) stood under no Tagesordnungspunkt.
- **Effect on open-parlament until 2026-12-24:** of the 11 in class `O`, six had no heading and five showed only the reading; the seven lost their opening line. In 18/89, 11 Reden had no heading and no Politikfeld, and roll-call vote 327 stood under no Tagesordnungspunkt.
- **Effect on open-parlament until 2026-12-25:** 19/4 Tagesordnungspunkt 3 (6 Reden) had no heading and no Politikfeld, and roll-call vote 490 stood under no Tagesordnungspunkt.
- **Effect on open-parlament until 2026-12-26:** the five other items had no heading (62 Reden), and the eight lacked their opening line, two of them also the Drucksache printed with it (18/33 Tagesordnungspunkt 24, 18/46). The 9 Reden of 18/15 had no Politikfeld.
- **Effect on open-parlament until 2026-12-28:** 1,037 headings were incomplete or held a line that is none. 925 lacked an opening line or a title that the source prints as the line of a Zusatzpunkt (`T_ZP_NaS`) or in a deeper class, beside first-level lines (18/152 Zusatzpunkt 4, 21/114 Tagesordnungspunkt 4). 62 lacked 83 lines in a class of the spoken text or in none, among them the title of 18/215 Zusatzpunkt 1 ("Klare CO₂-Reduktionen im Flugverkehr schaffen"), "auf Verlangen der Fraktion …" of Aktuelle Stunden and "Beschlussempfehlung und Bericht des …" below a Drucksache (18/130 Tagesordnungspunkte 19 to 22). 20 lacked a line in the class of a Drucksache or of a transfer: 3 a title (20/173 Tagesordnungspunkt 7, "Zur aktuellen Europapolitik"), 17 a committee's report (18/225 Tagesordnungspunkt 20). 48 held the closing line of the sitting (6), a correction printed after it ("Berichtigung", 29), the chair's call of an item (9) or a stage direction (4, such as "(Unterbrechung von 17.46 bis 17.53 Uhr)" in 18/228 Tagesordnungspunkt 12). An item can be in several groups. Two items have no heading now, because they had no other line: 18/112 Tagesordnungspunkt 26 (its second section) and 21/28 Einzelplan 30. DIP records are matched by heading, so 29 items lacked 45 positions of their own debate.
- **Our side:** `validate_dip_protocol.heading_paragraphs` and `heading_lines` read the places of the 41 and of the seven lines in class `O` (`docs/project-documentation.md`), and `adopt_reden_outside_tops` the heading of 18/89. `restore_cut_headings` moves the headings and lines in another section to their item, where the chair's call or the line itself names its number. Since 2026-12-28 `heading_lines` joins the lines of every heading class in printed order and leaves out closing lines, corrections, stage directions and calls; `_heading_in_spoken_class` reads a line in a class of the spoken text by how it opens, or as the title that follows an opening line. A committee's report below a Drucksache is part of the heading in every class: 1,830 such lines are printed as `T_NaS`. What the chair says in a heading class ("Dritte Beratung", 206 lines in 149 items) still stands in headings: TODOS.md, "TOP headings: small points the fix of 2026-12-23 leaves open".

### E24. Votes 746, 532 and 611: the list of namentliche Abstimmungen misprints the number of a Drucksache

- **Status:** verified 2026-12-24 on the cached list entry and the XML of 19/234, and 2026-12-25 on the page of the vote; corrected by a rule since 2026-12-24.
- **Source:** the entry of 11 June 2021, "Fortbestehen der epidemischen Lage", in the list of namentliche Abstimmungen on bundestag.de, and the head of the vote's own page (`https://www.bundestag.de/parlament/plenum/abstimmung/abstimmung?id=746`).
- **What is wrong:** "Drucksache 19/19/30398"; on the page, 19/19 is a link and "/30398" the text after it.
- **What it should be:** 19/30398, the Antrag "Feststellung des Fortbestehens der epidemischen Lage von nationaler Tragweite". The Protokoll of 19/234 prints it under Tagesordnungspunkt 19, DIP's Vorgang 278947 holds it, and the same page names it in its report and under "Beschluss".
- **Scale:** the only one of 742 votes with a number of that form.
- **A second misprint, vote 532** (verified 2026-12-25 on the cached list entry, the XML of 19/45 and the DIP records of that sitting): the entry of 4 July 2018, "Geschäftsbereich des Bundesministeriums der Verteidigung", prints "Drucksachen 19/1077, 19/1701, …". 19/1077 is a Kleine Anfrage on tuberculosis and smallpox. Meant is 19/1700, the Haushaltsgesetz 2018, whose second reading the vote belongs to: the Protokoll prints "Drucksachen 19/1700, 19/1701" at the call, and DIP holds 19/1700 as the Gesetzentwurf. Until 2026-12-25 the vote listed the Kleine Anfrage, and the archive called the paper "Unterrichtung", the kind of 19/1701. The printed text stays in the vote's description.
- **A third misprint, vote 611** (verified 2026-12-30 on the cached list entry, the XML of 19/108 and the DIP records of that sitting): the entry of 28 June 2019, "Bundeswehreinsatz in Libanon (UNIFIL)", prints "Drucksachen 19//9956 und 19/10722". Meant is 19/9956, the Antrag of the Bundesregierung that the Beschlussempfehlung 19/10722 is about; DIP records its Annahme with the vote's own count, 490:149:4. Until 2026-12-30 the vote lacked the number, and its direction stayed open. It is the only one of 742 votes with a doubled slash.
- **Effect if uncorrected:** the vote names 19/19, a Bundeswehr mission in Darfur of 2017, and hangs on no Tagesordnungspunkt. The page of 19/234 then lists the vote at its end, under "TOP nicht zugeordnet", and the week has no facts on votes. Its Politikfelder and "Worum es geht" are right all the same, because DIP's recorded decision gives the Vorgang (`scripts/dip_decisions.py`).
- **Our side:** `_WAHLPERIODE_TWICE_RE` in `scripts/validate_dip_protocol.py` drops the first of two equal Wahlperioden, on the list page and in cached votes (`correct_listed_numbers`): a cached report that still holds the misread number is stale, so the next online update or `--offline --repersist` corrects it. The new link is reviewed (`scripts/reviewed_vote_links.json`, source `source-errors E24`). `_SLASH_TWICE_RE` reads a doubled slash as one, in the same places. The number of vote 532 stands in `LISTED_MISPRINTS`, by vote and number, and is corrected in the same two places.

### E25. WP 18 to 21: 55 sittings file whole debates under another Tagesordnungspunkt

- **Status:** verified 2026-12-25 on the 813 XML files of the reference store. Each border was read in the XML.
- **Source:** for example `https://dserver.bundestag.de/btp/18/18030.xml`. The section `<tagesordnungspunkt top-id="Einzelplan 15">` holds three debates. The first is the Beratung of the EUFOR RCA Antrag (18/1081), `<rede>` `ID1803004300` to `ID1803004900`, which the Inhaltsverzeichnis lists under Tagesordnungspunkt 6. Before `ID1803005000` the chair calls the Geschäftsbereich Arbeit und Soziales (Einzelplan 11), before `ID1803005900` Einzelplan 16. None of the three is Einzelplan 15, whose 12 Reden stand under "Tagesordnungspunkt 5", the Wahl of a commission.
- **What is wrong:**
  - **A section goes on after its debate has ended,** 87 times in 39 sittings: the chair calls the next item, and its debate stands in the same `<tagesordnungspunkt>`. Budget weeks are the most common case: 18/28 to 18/31, 18/41 to 18/43, 18/49 to 18/52, 18/68 to 18/70, 18/119 to 18/122, 18/185, 18/188, 19/31 and 19/46. In 18/31, 18/50, 18/52, 18/119, 18/120, 18/185 and 19/31 one section holds the whole day. Outside the budget debates: 18/18, 18/19, 18/26, 18/33, 18/36, 18/45, 18/47, 18/53, 18/60, 18/95, 18/193, 18/212, 18/221, 19/4, 19/18, 19/98 and 19/143. In 18/33 and 18/60 the debate stands after "(Schluss: … Uhr)" and without a call. In 18/45 a vote on Zusatztagesordnungspunkt 8 interrupts the debate on Zusatztagesordnungspunkt 1, and the last three Reden stand in the section of the vote. In 19/4 the next section has the right `top-id`, but the call, the heading and the first Rede of its debate stand in the section before.
  - **The `top-id` names another item than the one debated, or gives no number,** 22 times in 21 sittings. Ten are a Zusatzpunkt filed as the Tagesordnungspunkt of the same number: 18/33 (12), 19/124 (6), 19/146 (9), 19/212 (5), 19/213 (19), 19/230 (6), 20/17 (8), 20/32 (6), 20/56 (3) and 20/154 (5 and 6). The others: 18/30 "Einzelplan 15" (Tagesordnungspunkt 6), 18/60 "Tagesordnungspunkt 5" (Tagesordnungspunkt 15 b), 18/119 "Geschaeftsordnung" (Tagesordnungspunkt 1), 18/122 "Geschaeftsordnung" (Einzelplan 12), 19/110 "Einzelplan 08" (Einzelplan 09), 20/79 "Tagesordnungspunkt 12" (16), 21/78 "Tagesordnungspunkt 12" (22, called with Zusatzpunkt 12), 21/84 "Tagesordnungspunkt 23" (32) and "Tagesordnungspunkt" (33), and "Einzelplan" without a number in 20/186 (the Schlussrunde), 21/29 (Einzelplan 09) and 21/92 (Einzelplan 05). Another 15 sections are named only "Tagesordnungspunkt": 14 with Reden (E33) and the Fragestunde of 19/120.
- **What it should be:** one `<tagesordnungspunkt>` for each debate, with the `top-id` the Inhaltsverzeichnis gives it.
- **Effect on open-parlament until 2026-12-25:** 1,228 Reden stood under another Tagesordnungspunkt, most of them with the heading, the Drucksachen and the Politikfelder of another debate or of the whole budget. 1,033 of them stood under another number or name, or under none; the others are debates of a second budget reading, which share "Tagesordnungspunkt II" or "I". Roll-call vote 261 (EUFOR RCA) stood under an item that also held the Einzelpläne 11 and 16; 282 (18/42), 298 (18/47), 450 (18/212) and 490 (19/4) stood under none.
- **Our side:** each border and each wrong `top-id` has an entry of the kind `section` in `scripts/reviewed_units.json`, which `validate_dip_protocol.split_sections` applies. How the borders were read, and which sections are not split: `docs/plans/split-sections.md`.

### E26. 20/54: two Reden on an election stand inside the debate the chair interrupted for it

- **Status:** verified 2026-12-25 on the XML, the PDF and the DIP records of the sitting.
- **Source:** `https://dserver.bundestag.de/btp/20/20054.xml`, `<rede>` `ID205410500` (Peter Boehringer) and `ID205410600` (Alexander Ulrich), in `<tagesordnungspunkt top-id="Tagesordnungspunkt 16">`.
- **What is wrong:** the chair interrupts the debate on Tagesordnungspunkt 16, a tax law, to read out the results of the elections under the Tagesordnungspunkte 11 b, 12 and 13. He then gives both the floor, closes "dieser Vorgang" and goes on with "Wir kommen zurück zu Tagesordnungspunkt 16". The section never ends in between, so both Reden count for the tax law.
- **What it should be:** the item of the elections. The Inhaltsverzeichnis, in the XML and in the PDF, lists both under Tagesordnungspunkt 13. They speak on the election under 11 b (the Gremium of the Bundeswehrfinanzierungs- und sondervermögensgesetz), and DIP links both to that Vorgang (291487).
- **Our side:** each has a `page` entry with `item` "Tagesordnungspunkt 11" in `scripts/reviewed_units.json`. The chair calls the items 11 to 13 together, and the XML has one section for them under that label. A pair of `section` entries would have cut the debate on 16 in two and left its last five Reden without heading, papers and Politikfeld.

### E29. WP 18 and 19: invisible soft hyphens inside words

- **Status:** verified on all 813 XML files 2026-12-28, and in the PDF for the words named below; corrected by a rule since that day.
- **Source:** 234 files from `https://dserver.bundestag.de/btp/18/18119.xml` to `.../19/19109.xml` hold 7,778 characters U+00AD in their text. 13 more stand in link attributes (19/145, 20/13, 20/16, 20/90), which no text shows.
- **What is wrong:** the typesetting marks for a possible line break stayed in the text ("Generalin|spekteur", "Kramp-|Karrenbauer", "die |NATO-Truppen"). A search for "Generalinspekteur" misses the word. In 31 places the file also divides the word with a space ("Be| schäftigte", 18/140), and in 34 it divides a name, a compound or an address after its own hyphen ("Schielke-| Ziesing", 19/80). In 21 places the mark stands where a hyphen belongs ("DB|Konzern" 19/107, "Steuer| und Sozialrecht" 18/130).
- **What the PDF prints:** as a rule nothing within a line and a hyphen at a line's end. So 19/107 prints "DBKonzern", and 19/4 prints "NATO-" and "Kräfte" on two lines. In the Inhaltsverzeichnis of 19/4 it prints "NATO-geführten" within a line.
- **Effect if uncorrected:** 2,867 Reden and 951 Beiträge hold such a mark. In 19/61 the chair's "Müller-|Rosentritt" matched no speaker, so the Rede of Jürgen Braun (`ID196110900`) was withheld. In 19/107 "Beschlussemp|fehlung" was not read, so five decisions did not name Drucksache 19/11076.
- **Our side:** `protocol_text.read_protocol` drops the mark, joins the divided words and names, and writes a hyphen at the 21 places.

### E30. The space after a punctuation mark is missing, most often in WP 18

- **Status:** verified 2026-12-28 for WP 18 and 19 and 2026-12-30 for WP 20 and 21. Every corrected place was read in the XML; some of WP 18 and 19 were checked in the PDF (18/17, 18/36, 18/89, 18/112, 19/178), which prints the space each time.
- **Source:** 211 files, 983 corrected places in WP 18 (all but 14 in 18/1 to 18/117), 88 in WP 19, 74 in WP 20 (57 of them numbers of a list, "1.Der Bundesrat", 20/120) and 3 in WP 21, such as "gering ausgeprägt ist.Dort ist nur ein Funke notwendig" (`https://dserver.bundestag.de/btp/18/18017.xml`).
- **What it should be:** "ist. Dort".
- **Effect if uncorrected:** two words read as one, and a search by whole words finds neither.
- **Our side:** `protocol_text.read_protocol` puts the space back, except in addresses, a reviewed list of names, and the label "Überweisungsvorschlag:", which the print sets on a line of its own. A few odd places stay as the file has them ("im April des Jahres 2016.nicht beanstandet", 18/157). From WP 20 on, a dot between two words with a capital counts as part of a name ("Table.Media", "Smarte.Land.Regionen"), as at each such place in the files held on 2026-12-30 but "Abg.Sebastian" (20/149), "Abg.Christina-Johanne" (20/183) and "II.Zu" (20/146), which get their space. A space lost there in a later file would stay lost.

### E31. A compound or name is divided after its hyphen, nearly always in WP 18

- **Status:** verified on all 813 XML files 2026-12-30. The 1,494 different forms were read; 1,097 of them are printed whole elsewhere in the files.
- **Source:** 259 files, 3,211 places: 3,074 in WP 18, 44 in WP 19, 62 in WP 20 and 31 in WP 21, such as "seitens der CDU/CSU- Fraktion" (`https://dserver.bundestag.de/btp/18/18010.xml`). Ten more divide "BÜND- NIS".
- **What it should be:** "CDU/CSU-Fraktion", "Winkelmeier-Becker", "BÜNDNIS".
- **Effect if uncorrected:** a search for the name or the compound misses the Rede. Six Fragen of 18/19, 18/22, 18/105, 18/108 and 18/114 had no person, because the chair calls "Kotting- Uhl", and in 18/11 the Rede of Jens Spahn (`ID1801105900`) was withheld, because the chair asks for a Zwischenfrage by "Klein- Schmeink".
- **Our side:** `protocol_text.read_protocol` drops the space. It stays where the hyphen ends a word: "Bundes- und Landesebene", "Lese- Und Schreibfähigkeiten" (18/33), a word the speaker breaks off (20/48, 20/122), "§ 356 -neu- KAGB" (18/143), "Abg- Gereon" for "Abg." (21/39), and two lines of a table head (19/208). In 12 stage directions from 19/120 to 21/67 the hyphen is the dash between two notes ("(Beifall bei der SPD- Ulli Nissen [SPD]: Super!)"), and is read as one.

### E32. Eleven labels of the chair are printed as an ordinary paragraph

- **Status:** verified on all 813 XML files 2026-12-30.
- **Source:** 18/123, 19/13, 19/87, 19/135, 19/173, 19/193, 20/25, 20/188 (two), 21/14 and 21/115, such as `<p klasse="O">Vizepräsidentin Petra Pau:</p>` in 19/87.
- **What it should be:** `<name>Vizepräsidentin Petra Pau:</name>`, as everywhere else.
- **Effect if uncorrected:** the label and what the chair says next count as the words of the speaker before: 78 to 303 characters in eight Reden, 43 in a question of 18/123. In 19/13 the chair's words and question 10, by Ingrid Nestle, stood in the answer before, and the question was missing.
- **Our side:** `validate_dip_protocol.mark_chair_paragraphs` reads such a paragraph as the chair's label when it holds the presidium role, the name of someone another label shows in the chair, and a colon, nothing else.

### E33. 25 agenda items with Reden have a garbled name or no number

- **Status:** verified 2026-12-30: each number is the one the chair calls, read in the XML; the Inhaltsverzeichnis agrees where it names the item. In 21/42 the chair calls "Tagesordnungspunkt I.7" with "hier: Einzelplan 17"; the item is named "Einzelplan I.7", as the file names its neighbours.
- **Source and what is wrong:** "Tagesordnungspunkt" without a number in 19/122, 19/161, 19/170, 19/172, 19/189, 20/54, 20/188, 20/189, 20/191, 20/194, 21/53, 21/57, 21/99 and 21/114; "Tagesordnu" in 18/88; "Tagesordnungspunkt 1NEU" and "Zusatzpunkt 2NEU" in 18/142; "Zusatzpunkt 5Tagesordnungspunkt" in 18/156; "Zusatzpunkt Aktuelle" in 19/67 and 19/76; "Zusatzpunkt ZP 13" in 19/166; "Zusatzpunktpunkt 34" in 19/218; "Tagesordnungspunkt TOP 3" and "TOP 5" in 20/36; "Einzelplan 1.7" for I.7 in 21/42.
- **Effect if uncorrected:** the Dossier prints the name so, and 11 Reden zu Protokoll of 19/189 (3), 20/36 (4) and 20/54 (4) belong to no item, because the annex names their item by its right label.
- **Our side:** a `section` entry with an empty `begins` for each. Where the chair calls several items at once, the item has the first number called (18/156, 19/166, 20/189, 21/53). Garbled names of items without a Rede stay, because no entry reaches them (TODOS "Misfiled debates", item 5).

### E34. 19/60, 19/67 and 19/69: the name fields of a speaker hold something else

- **Status:** verified in the XML files 2027-01-02.
- **Source and what is wrong:**
  - 19/60 `ID196001500`: `<vorname>Carsten Sieling,</vorname><nachname>Bürgermeister</nachname>`. The office stands in the field of the last name.
  - 19/67 `ID196707500` and 19/69 `ID196901400` and `ID196904600`: the name holds `<titel>Dr. h. c.</titel>` and no first or last name.
- **What it should be:** `<vorname>Carsten</vorname><nachname>Sieling</nachname>` with the office in `<rolle>`; `<vorname>Albert</vorname><nachname>Weiler</nachname>`. The label printed after each element names both ("Dr. Carsten Sieling, Bürgermeister (Bremen):", "Dr. h. c. (NUACA) Albert Weiler (CDU/CSU):").
- **Effect if uncorrected:** the speakers are called "Dr. Carsten Sieling, Bürgermeister" and "Dr. h. c.".
- **Our side:** `validate_dip_protocol.parse_redner` splits a first name that ends in a comma, and takes the name from the label where both fields are missing, without the university in brackets.

### E27. 19/26, 19/118, 19/125, 20/80 and 21/109: the Inhaltsverzeichnis of the XML prints wrong pages for whole runs of Reden

- **Status:** verified 2026-12-28 on the XML and the PDF of the five sittings. The PDF's own Inhaltsverzeichnis prints the right pages; only the XML's is wrong.
- **Source and what is wrong** (`https://dserver.bundestag.de/btp/19/19026.xml` and so on; the page the XML lists → the page the PDF prints the Rede on):
  - 19/26: from the Rede of Reinhard Brandl on (`ID192609300`, 2404 D → 2403 D) every place to the end is one page too high, or two where the Rede begins near the end of a page (`ID192609900` 2410 A → 2408 D): 62 Reden, 4 Kurzinterventionen and 4 Erwiderungen.
  - 19/118: page 14524 is repeated for the 58 Reden from page 14525 (`ID1911812000`) to the end of the debates. The quadrants are right.
  - 19/125: every place after the first Rede is one page too high (`ID1912500200` 15566 C → 15565 C): 104 Reden.
  - 20/80: from the second Rede on the pages 9396 to 9481 are listed, for a sitting printed on 9545 to 9628 (`ID208000200` 9396 B → 9547 B). The distance is not constant, and most quadrants are wrong too: 80 Reden and the Erklärung `ID208008000`.
  - 21/109: every place is 12 pages too low (`ID2110900300` 13803 D → 13815 D): 65 Reden, 4 Kurzinterventionen and 4 Erwiderungen.
- **What it should be:** the places the PDF prints. DIP has the same for 379 of the 386.
- **Also eleven single places in eleven other sittings** (XML → PDF and DIP): 18/61 Katja Kipping `ID1806100200` 5647 C → 5649 C, 18/85 Herlind Gundelach `ID1808504000` 8071 D → 8072 D, 18/120 Ingo Gädechens `ID1812003800` 11674 A → 11673 D, 18/173 Norbert Lammert `ID1817301900` 17027 D → 17028 A, 19/72 Sönke Rix `ID197206700` (no page listed; the page marker before it says 8521) → 8520 D, 19/110 Andreas Schwarz `ID1911001500` 13550 A → 13552 A, 19/115 Thomas de Maizière `ID1911517900` 14167 A → 14166 D, 19/195 Carsten Träger `ID1919509000` 24671 D → 24672 A, 20/115 Gitta Connemann `ID2011509300` 14190 A → 14189 D, 21/59 Janina Böttger `ID215906600` 7090 A → 7089 D, 21/108 Hendrik Hoppenstedt `ID2110815200` 13778 C → 13804 C.
- **Our side:** each has a `page` entry in `scripts/reviewed_units.json`.

### E28. 19/162, 20/31 and 21/6: the Inhaltsverzeichnis lists four Reden under the item before their own

- **Status:** verified on the XML 2026-12-25 (19/162, 21/6) and on the XML and the PDF 2026-12-28 (20/31).
- **Source:** the Inhaltsverzeichnis of `https://dserver.bundestag.de/btp/20/20031.xml` lists Beatrix von Storch's statement on an Ordnungsruf (`ID203106300`, 2791 A) under Tagesordnungspunkt 11. The same with the first Rede after the chair opens a debate: 19/162 `ID1916211300`, 21/6 `ID21614500` and `ID21615200`.
- **What it should be:** in 20/31, Zusatzpunkt 7. The chair calls it with its heading ("Ich rufe auf den Zusatzpunkt 7: Aktuelle Stunde"), gives the Ordnungsruf while the members take their seats, and says after the statement: "Ich hatte schon den Tagesordnungspunkt ‚Aktuelle Stunde‘ […] aufgerufen". The others belong to the debate they open.
- **Effect on open-parlament:** none. The store follows the Sitzungsverlauf, which has all four right.

## Candidates

### C1. Whole speeches and replies filed inside the previous speaker's `<rede>` (WP 18/19)

- **Status:** candidate. The pattern is recorded in the audits but not yet quoted here per passage.
- **Pattern:** a speech the chair gives the floor to separately is printed as nested content of the preceding `<rede>`, not as a `<rede>` of its own:
  - whole Reden after "Nächster Redner ist …", 30 cases in the audit, 7 of them in 18/26;
  - Erwiderungen on a Kurzintervention: 18/11, 18/20, 18/42, 18/88, 18/127, 19/12, 19/14;
  - persönliche Erklärungen and Erklärungen nach § 30 / § 31 GO: 18/26, 18/29, 18/89 (two), 18/97, 18/98, 18/112, 18/117, 18/118;
  - Geschäftsordnung statements: 18/2 (three), 18/3 (three), 18/67, 18/89.
- **Evidence:** `docs/plans/a3-wp18-19-blockers.tsv` (groups `6c-floor-wording`, `erwiderung-nested`, `erklaerung-nested`, `go-debate`), `docs/plans/a3-wp18-19-audit.md`, TODOS.md "18/89: Haßelmann's Wortmeldung zur Geschäftsordnung inside Becker's Rede".
- **Open question before reporting:** whether the Bundestag treats this as an error or as a markup convention of that period. The printed protocol reads correctly; only the XML structure is off. Pick two or three clear cases, quote them, and ask about the convention first.

### C2. Two person ids in one `<redner id>` (WP 21)

- **Status:** candidate.
- **Source:** `<redner id="11005217 999990074">` for Svenja Schulze (SPD) in 21/18 (ID211802600, ID211807500), 21/24 (ID212409300), 21/25 (ID212501900, ID212504800), 21/28 (ID212802500, ID212809700), 21/44 (ID214402100) and 21/45 (ID214502600, ID214505400).
- **What looks wrong:** the id attribute holds two ids. The schema expects one. We use the first.
- **To check before reporting:** what `999990074` is (an id outside the MdB number range), and whether the Stammdaten list both.

### C5. Two people merged into one speaker in WP 20

- **Status:** candidate. Found 2026-11-07. Not checked against the PDF.
- **Source:** in 20/94 (`ID209407600`), 20/96 (`ID209614200`) and 20/116 (`ID2011606700`), among others: `<redner id="11005304">` with `<vorname>Dirk-UlrichAlexander</vorname>`, `<nachname>Mende Föhr</nachname>` and `<fraktion>SPDCDU/CSU</fraktion>`. The printed label in 20/94 reads "Dirk-Ulrich Mende (SPD):".
- **What looks wrong:** the names and Fraktionen of Dirk-Ulrich Mende and Alexander Föhr are run together, 23 times across the WP 20 files. In our files `11005304` also appears alone for each of them, 34 times for Föhr and 23 for Mende. CPP-BT's rows give Mende `11005303`, so the source files may have changed since we fetched ours.
- **To check before reporting:** who spoke in each case, against the PDF, and whether a fresh download still shows this. Our store files the three Reden above under Mende, CPP-BT files 20/94 under Föhr.

### C8. Two names run together in one speaker in 20/82

- **Status:** candidate. Found 2026-11-07. Not checked against the PDF.
- **Source:** 20/82, `ID208205200`: `<redner id="999990134">` with `<vorname>Dirk-UlrichLena</vorname>` and `<nachname>Mende Kreck</nachname>`, role "Senatorin (Berlin)". The printed label reads "Dr. Lena Kreck, Senatorin (Berlin):", and the chair gives "Frau Dr. Lena Kreck" the floor.
- **What looks wrong:** Dirk-Ulrich Mende's name fields run into Lena Kreck's, the pattern of C5. The id itself appears for no one else in our files.
- **Our side:** `scripts/person_corrections.json` names her, on her DIP record.

### C6. Spoken text inside `<fraktion>` in 18/222

- **Status:** candidate. Found 2026-11-07. Not checked against the PDF.
- **Source:** 18/222, `ID1822204600`: `<fraktion>CDU/CSU: Ich glaube, ich habe auch nicht gesagt – –</fraktion>` for Dr. Astrid Freudenstein.
- **What looks wrong:** the start of her reply sits inside the Fraktion element.
- **Our side:** since 2026-11-17 the parser reads a known Fraktion followed by a colon as that Fraktion (`derive.printed_fraktion`), so her Erwiderung counts for CDU/CSU, as CPP-BT has it, and no "CDU/CSU: Ich glaube, …" group or parties row is stored. The same shape, "SPD: Ja." in 19/30 (`<redner id="11004622">`), reaches no stored unit. Any other `<fraktion>` value that names no Fraktion we know refuses the sitting; on the 801 cached sittings none does.

### C7. Reden outside any `<tagesordnungspunkt>` in 18/44, 18/49 and 18/89

- **Status:** candidate. Found 2026-11-07.
- **Source:** 18/49: 26 of 51 `<rede>` elements sit directly under `<sitzungsverlauf>`, from `ID1804900100` (Dr. Wolfgang Schäuble, budget 2015) on. 18/44: 3 such elements, from `ID1804400100`. 18/89, stored since 2026-11-17: 15 such elements, which its Inhaltsverzeichnis lists under "Zusatztagesordnungspunkt 4".
- **What looks wrong:** every other `<rede>` outside the annexes in the 716 files sits inside a `<tagesordnungspunkt>`, and in the 801 files of 2026-11-17 every one outside these three sittings.
- **To check before reporting:** whether the schema allows this.
- **Our side:** since v0.36.0.0 each run is read under the item the protocol's Inhaltsverzeichnis names for it (`docs/data-methods.md`). The item of 18/44 still has no DIP position: TODOS.md, "Give the adopted agenda items without a heading their DIP position".

### C3. Roll-call votes with no document number on www.bundestag.de

- **Status:** candidate. This may be how the pages are, not an error.
- **Source:** roll-call pages for some votes on Bundeswehr mandates, among others: 19/29 vote 510 (MINUSMA) and 19/4 vote 489 (IS), and others in WP 18, 19 and 20 (backfill warnings "matched no TOP").
- **To check:** whether the vote page or the XLSX names the Drucksache elsewhere. If neither does, the missing link is worth reporting.

### C4. Vote 798: DIP's tally has two digits swapped

- **Status:** candidate. Both passages were read, but it is one digit pair in a note, and the entry should be checked once more before it is sent.
- **Source:** DIP, the `beschlussfassung` for Drucksache 20/1849 in Plenarprotokoll 20/54: "612:38:1 (Annahme der Beschlussempfehlung auf Ablehnung der Vorlage)".
- **What looks wrong:** the protocol has 621 Ja: "Mit Ja haben gestimmt 621, mit Nein haben gestimmt 38" and "Endgültiges Ergebnis … davon ja:621". The 660 Stimmkarten and the stored member rows agree with 621.
- **Effect on open-parlament:** none on the figures. A DIP decision binds to a vote only with an exact tally, so this one binds to nothing; vote 798 is established from the chair's announcement.

### C9. DIP types a granted Kurzintervention as a Zwischenfrage, and omits a main Redner's Erwiderung

- **Status:** candidate. Found 2026-12-11 in the census of the last DIP kind differences (`docs/plans/dip-kind-differences/`). Each turn was read twice, blind, and both readers agreed with high confidence: 18/231 on the chair's words, 20/41 on the order of the turns (the chair grants Bayram nothing by name). Not checked against the PDF.
- **Source:** DIP's Aktivitäten for these Plenarprotokolle:
  - 18/231 `ID1823100600` (Heike Hänsel): DIP lists a Zwischenfrage (Aktivität 465120, p. 23192A). Kauder's Rede has ended, and Lammert says "Die Kollegin Hänsel bekommt jetzt die Möglichkeit zu einer Kurzintervention".
  - 20/41 `ID204106100` (Canan Bayram): DIP lists nothing for this turn at p. 4085A, but it lists Vogler's Kurzintervention just before it (Aktivität 1600532). Magwas announces "eine Kurzintervention von Frau Vogler", and Bayram, the main Redner, answers it before the chair calls the next Redner.
- **What looks wrong:** a turn the chair grants as a Kurzintervention is typed as a Zwischenfrage, and a main Redner's answer to a listed Kurzintervention has no Aktivität.
- **Effect on open-parlament:** none on the figures. The rules already store both turns this way, and an entry in `scripts/reviewed_units.json` records each one. The per-sitting count check (`a1-classification-diagnostics.json`) still shows both sittings as differences.

### C10. DIP swaps a Redner's Rede and Erwiderung

- **Status:** candidate. Found 2026-12-09 by stage 2 of the DIP row guard (`speech_kinds.dip_typed_reden`), the only row its 806-sitting replay named. Both blind readings of 2026-11-23 (`docs/plans/beitraege-as-reden/reading-A.tsv`, `reading-B.tsv`) call the turn a Rede with high confidence; the owner decided it on 2026-12-14. Not checked against the PDF.
- **Source:** DIP's Aktivitäten for Plenarprotokoll 18/54, Dr. Peter Tauber (CDU/CSU): an Erwiderung (Aktivität 376657) at p. 4911B, where the XML prints his Rede `ID1805401600` (4912B), and a Rede (Aktivität 376655) at p. 4915B, where it prints his Erwiderung `ID1805401800`.
- **What looks wrong:** the two Aktivitäten are typed the other way round. Vizepräsidentin Roth calls him in as „Nächster Redner in der Debatte“, and the turn is a full Rede of 13,213 characters. The later turn of 1,144 characters answers Höhn's Kurzintervention on that Rede, after which the chair calls the next Kurzintervention.
- **Effect on open-parlament:** none on the figures. The rules already store a Rede and an Erwiderung, and an entry in `scripts/reviewed_units.json` records each one (`rede` for `ID1805401600`, `erwiderung` for `ID1805401800`). The `rede` entry takes the Rede off the guard's list, which had made it a release blocker: check 7 of the store gate (`scripts/validate_store_gate.py`) and a tagged export (`build_site.refuse_release_with_unlisted_dip_typed_reden`) refuse an unlisted row. C9 does not cover it: there DIP types one turn and omits another, here it swaps two.

### C11. 21/9156: DIP's full text was still the advance copy

- **Status:** candidate. The PDF was read on 2026-12-25; the DIP text is the one fetched by the online build after 2026-11-12, and DIP was not asked again.
- **Source:** DIP `/drucksache-text`, id 292374 (Entschließungsantrag 21/9156, "aktualisiert" 2026-11-12T10:05:51+01:00).
- **What looks wrong:** the text carries the note "Vorabfassung – wird durch die lektorierte Fassung ersetzt". The PDF at `https://dserver.bundestag.de/btd/21/091/2109156.pdf` is the edited edition and differs in more than twelve places of the demands, for example "Investitionsprogramm Kita" for "Investitionsprogramm-Kita".
- **To check:** whether DIP has replaced its text since. If so, there is nothing to report.
- **Effect on open-parlament:** the vote on it (1039) quotes no demands, because the quote would not be the official wording (`antrag_text.WITHHELD_QUOTES`).

### C12. DIP files Reden under a page the Plenarprotokoll does not print them on

- **Status:** candidate. The PDF was read at each place on 2026-12-28. The DIP records are those of the last online build, and DIP was not asked again.
- **Source:** the Aktivitäten of Plenarprotokoll 19/112. DIP lists 20 Reden on the page before the one they begin on. 18 of them begin at the top of a page, and DIP gives quadrant D of the page before, for example Manuel Höferlin (`ID1911201000`) on 13733 D, where the PDF prints his name on 13734 A. The other two are Gesine Lötzsch (`ID1911205600`, 13787 C for 13788 A) and Silvia Breher (`ID1911206700`, 13800 D for 13801 B).
- **Also single places in other sittings:** 27 are one page off, and some are plain misprints: 19/198 Jens Zimmermann 34965 C (24965 C), 19/222 Paul Lehrieder 29170 C (28170 C), 19/33 Peter Altmaier 1325 D (3125 D), 21/79 Lars Klingbeil 3399 B (9399 B) and Verena Hubertz 4000 A (9400 A), 21/115 Sonja Lemke 14665 A (14564 C).
- **Effect on open-parlament:** none on the pages. An Aktivität can be missing under its Tagesordnungspunkt where DIP's page lies outside it.
