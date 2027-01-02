# open-parlament

A public site and open dataset about what happens in the plenary sessions of the Deutscher Bundestag: sittings, speeches, votes and the people and groups behind them.

## Language

### Parliamentary groups and people

**Zusammenschluss**:
A parliamentary association of MdBs, either a Fraktion or a Gruppe, recognised for one Wahlperiode. This is the umbrella term wherever something is counted "per group" (seats, speeches, Zwischenrufe, votes).
_Avoid_: using "Fraktion" loosely for both, parlamentarische Gruppierung

**Zugehörigkeit**:
An MdB's membership in one Zusammenschluss over a date range. An MdB has at most one Zugehörigkeit at any date, and none while fraktionslos.
_Avoid_: Fraktionszugehörigkeit (too narrow), party membership

**Fraktion**:
An association of MdBs that meets the Fraktion minimum strength under § 10 GO-BT, recognised for one Wahlperiode. A Fraktion that dissolves and is later refounded under the same name counts as a new Fraktion.
_Avoid_: party, faction, Partei

**Gruppe**:
An association of MdBs recognised under § 10a GO-BT without reaching Fraktion minimum strength (e.g. Gruppe Die Linke, Gruppe BSW in WP 20). It has its own legal status and is not a kind of Fraktion.
_Avoid_: "Fraktion (Gruppe)", "BSW (Gruppe)"

**fraktionslos**:
The state of an MdB who belongs to no Fraktion and no Gruppe at a given date. It describes the absence of a membership, not an organisation.
_Avoid_: treating "fraktionslos" as a Fraktion

**Regierungsfraktion**:
A Fraktion whose party, or one of whose parties, leads ministries in a Bundesregierung formed in the current Wahlperiode, from the day its ministers were appointed until the day the last of them was dismissed. While only a government from the Wahlperiode before is in office, no Fraktion is one. The dates are kept by hand with their source (`REGIERUNGSFRAKTIONEN` in `scripts/data_recipes.py`); the export writes them to the table `regierungsfraktionen`, the build store does not hold them, and the MdB-Stammdaten list ministries for WP 21 only and only for ministers who are MdBs.
_Avoid_: Koalition (an agreement we do not record), nicknames such as Ampel, Regierungslager

**Partei**:
A political party outside the Bundestag (CDU, CSU, SPD, …). Party membership and parliamentary membership are separate facts: CDU and CSU are two Parteien but form one Fraktion.
_Avoid_: using "Partei" for a Fraktion

**Sprechrolle**:
The capacity in which a speaker gives one speech, e.g. Bundesminister, Staatsministerin, Bundesratsmitglied. It belongs to the speech, never to the person, and does not change the speaker's parliamentary membership.
_Avoid_: "Regierung" as a Fraktion or Partei, role as a person attribute

**Bundesregierung** (as a side):
Everyone who speaks for the government in a Sitzung: the Bundeskanzler and the Bundesminister, who alone are its members under Art. 62 GG, and the Parlamentarische Staatssekretäre, Staatsminister, Beauftragte and Koordinatoren der Bundesregierung, who speak on its behalf. A Rede in any of these Sprechrollen counts for the Bundesregierung, even when the Redner is an MdB.
_Avoid_: "Regierung" as a Fraktion row, crediting a Parlamentarischer Staatssekretär's Rede to their Fraktion

**weitere Sprechrolle**:
A Sprechrolle that belongs neither to the Bundesregierung nor to the Bundesrat, such as the Wehrbeauftragte des Deutschen Bundestages. A Rede in it counts for no Zusammenschluss, no Bundesregierung and no Bundesrat.
_Avoid_: counting the Wehrbeauftragte as Regierung, lumping every Sprechrolle into one government side

**Person**:
One human being, the same across Wahlperioden, offices and data sources. Every MdB and every Redner is a Person.
_Avoid_: speaker or MP as the identity, one record per Wahlperiode

**Mandat**:
A Person's seat in the Bundestag over a date range. A Person who is re-elected holds one Mandat per Wahlperiode.
_Avoid_: treating "is an MdB" as a permanent fact about a Person

**MdB**:
A Person during one of their Mandate (Mitglied des Bundestages, Abgeordnete/Abgeordneter). A Person without a current Mandat is not an MdB, even if they were one earlier.
_Avoid_: MP, member (unqualified), "Abgeordnete" for anyone who speaks

**Redner**:
A Person giving a Rede in a Sitzung: an MdB, or someone speaking for the Bundesregierung, for the Bundesrat or in a weitere Sprechrolle. Being a Redner implies no Mandat.
_Avoid_: MP, MdB for every speaker

**Personenkennung**:
An identifier a source assigns to exactly one Person and keeps for them, such as the Bundestag's Redner-ID in the Plenarprotokoll or DIP's Person-ID. Two records sharing a Personenkennung describe the same Person. An identifier that was itself found by searching for a name is not a Personenkennung but the result of a Namensabgleich. A few Redner-IDs break this rule: the Bundestag gives them to more than one Person (`docs/source-errors.md` E7). A reviewed entry in `scripts/person_corrections.json` says who each printed name is, and the shared id is no Personenkennung for them, except for a named holder: an MdB's own id that the source also printed for a guest stays the holder's Personenkennung. DIP breaks it the other way when it issues a Person a second record (a name or Fraktion change, a government office) and keeps the old one: a reviewed `dip_successors` entry in the same file makes one DIP id read as the other's. The Bundestag also prints some MdBs under a provisional Redner-ID, beside their own or instead of it (E15): a reviewed `same_person` entry makes such ids read as one Personenkennung.
_Avoid_: treating a name, a Zusammenschluss or a profile link as proof of identity

**Namensabgleich**:
Treating two records as the same Person because their name and Zusammenschluss match, or, for a roll-call record, because its name and the days it voted on fit one MdB only, or, for a DIP record, because DIP credits it with an Aktivität in a Sitzung where exactly one speaker has that name (`docs/stable-ids.md`, "DIP records and DIP's activities"). It is a guess, never proof: names and Zusammenschlüsse change, and namesakes exist. Where name and Zusammenschluss are compared, a bracketed Wahlkreiszusatz behind the name and an accent one source leaves off do not count as a difference, unless the Wahlkreiszusätze or the Wahlperioden of the two sides contradict. Roster and speaker records may join only when exactly one component on each side matches and no Personenkennung contradicts it. Roll-call records form a third source: surname-first names are compared in given-name order, and vote records may join exactly one unambiguous roster/speaker component. Two roll-call records with different Wahlkreiszusätze never join one Person by name, here or through the MdB-Stammdaten. Different profile versions may join it (the Bundestag gives an MdB a new biography number in each Wahlperiode), but distinct records present in the same roll call, two biography numbers in one Wahlperiode, conflicting Personenkennungen and ambiguous namesakes stay separate. A roll-call record that this leaves without an MdB's Redner-ID is compared with the MdB-Stammdaten, the full list of MdBs with their Mandate, because only MdBs vote: when its name fits exactly one MdB (titles and a further given name do not count as a difference) and that MdB's Mandate cover every day it voted on, it joins the Person who holds that Redner-ID, whichever Zusammenschluss the two sides print. A name that fits several MdBs or none, a day outside the Mandate, a shared roll call or a contradicting Personenkennung leaves it where it was.
_Avoid_: name match as identity, merging every record in a group of namesakes

**Zusammenführung**:
Joining records from different sources into one Person: by a shared Personenkennung, otherwise by Namensabgleich. A Person whose records could not be joined appears split, which is preferable to two Persons shown as one.
_Avoid_: deduplication (the records are not copies), merging on a guess to fill a page

**Personenseite**:
The page for one Person who has given at least one Rede or Beitrag or has held a Mandat in any build (a page, once earned, stays available). Only a Person with a current Mandat is shown as an Abgeordnete or Abgeordneter; a Person whose Mandat ended is shown as a früheres Mitglied des Bundestages; everyone else is shown as a Redner. The page names the Sprechrolle a Person spoke in. What counts as a current Mandat is in docs/data-methods.md ("Wer heute im Bundestag sitzt").
_Avoid_: calling every Personenseite an Abgeordnetenprofil, "Abgeordnete" as the heading for all Redner

### Sittings and their records

**Wahlperiode**:
The term of one elected Bundestag, from its constituent Sitzung to the constituent Sitzung of the next (Art. 39 GG), numbered consecutively (WP 21). Sitzungen, Drucksachen and Zusammenschlüsse are all numbered or recognised within one Wahlperiode.
_Avoid_: legislature, Legislaturperiode (colloquial), session

**Sitzung**:
One plenary meeting of the Bundestag, numbered within its Wahlperiode (the 94th Sitzung of WP 21). A Sitzung exists from the moment it is held, whether or not its record has been published yet.
_Avoid_: session, sitting day, "protocol" for the meeting

**Sondersitzung**:
A Sitzung convened outside the scheduled Sitzungswochen, for example because a third of the members, the Bundespräsident or the Bundeskanzler demands it (Art. 39 (3) GG). It is numbered in the same sequence as every other Sitzung and counts like any other.
_Avoid_: treating it as a separate kind of record or leaving it out of counts

**Plenarprotokoll**:
The official verbatim record of exactly one Sitzung, numbered Wahlperiode/Sitzungsnummer (21/94). A later Berichtigung amends the same Plenarprotokoll rather than creating a new one.
_Avoid_: "protocol" on its own, Stenografischer Bericht (only as its formal title)

**Dossier**:
This project's assembled account of one Sitzung: its Tagesordnungspunkte, Reden, Drucksachen and Abstimmungen, built from its Plenarprotokoll together with DIP data, and shown as one page. A Dossier can exist only once the Plenarprotokoll is published, and a build may make Dossiers for only some of the Sitzungen it knows of.
_Avoid_: report, entry, Sitzungsseite, Protokoll-Dossier, using it for the Plenarprotokoll itself

**Sitzung mit Dossier**:
A Sitzung this project has a Dossier for. Every count this project publishes — Redeanteil, Abweichung, Fakten and the like — ranges over Sitzungen mit Dossier only; a Sitzung without a Dossier is not counted as zero, it is absent.
_Avoid_: erfasste Sitzung ("erfasst" already names Presentation states and incomplete Fakt periods), implying a count covers every Sitzung held

**Rede**:
One contribution to the debate for which a Redner is given the floor, as the Plenarprotokoll records it. It covers only that Redner's own words, not the Sitzungsleitung's words or Zwischenfragen recorded within it. A Kurzintervention, the Erwiderung to it and a mündliche Erklärung are not Reden, and neither are the Fragen and Antworten of the Fragestunde and the Befragung der Bundesregierung; the Plenarprotokoll records the first three and the Befragung's Fragen and Antworten as `<rede>` elements like Reden (a few it prints inside the `<rede>` of another contribution), and the Fragestunde's as flat turns. Nor are an Ansprache, a Fraktion's nomination in an election, the acceptance of an election, the answer to an oath, a turn that only moves a motion zur Geschäftsordnung (each named in the reviewed list) or Sitzungsleitung, even where the Plenarprotokoll XML prints one as a `<rede>` of its own (ADR 0004).
_Avoid_: Wortbeitrag (too broad), counting a whole protocol section as one Redner's text, counting every recorded contribution as a Rede

**Beitrag**:
Something said in a Sitzung that is not a Rede but that the Plenarprotokoll records with its Redner: a Zwischenfrage, a written submission, a Kurzintervention, an Erwiderung, a mündliche Erklärung, a Frage or an Antwort of a Befragung der Bundesregierung or a Fragestunde, or an Ansprache. Each has a Kind (`zwischenfrage`, `zu_protokoll`, `kurzintervention`, `erwiderung`, `erklaerung`, `befragung_frage`, `befragung_antwort`, `fragestunde_frage`, `fragestunde_antwort`, `ansprache`) and is stored in `contributions`, never in `speeches`. Beiträge are counted on their own by Kind and add to no figure defined over Reden, nor to the Zeichen of a Tagesordnungspunkt or Redner.
_Avoid_: Wortmeldung, counting a Beitrag as a Rede, adding Beiträge to a Person's Reden

**Abgebrochene Protokolldatei**:
A Plenarprotokoll XML that is a first edition and stops partway through its Sitzung: it announces the final Stenografischer Bericht, which came out only as the PDF, and DIP lists more Reden or Reden zu Protokoll than it prints (or has not indexed the Sitzung yet). The Sitzung is kept with what the file prints and marked (`protocols.xml_cut`); what DIP lists after the cut is in `unprinted_contributions` and counts nowhere. It is not complete for speeches (ADR 0006). The Plenarprotokoll itself is complete, as the PDF; only the file stops.
_Avoid_: abgebrochenes Protokoll, unvollständiges Protokoll (the Plenarprotokoll is complete), Teilausgabe as the term, excluded (the Sitzung is kept), treating an unprinted entry as a Rede

**Zurückgehaltene Rede**:
A withheld unit (a **zurückgehaltene Einheit**) that would be stored as a Rede: `withheld_units.would_be` `speech`, or `unreviewed` (undecided, so it may be one). A withheld unit read as a Beitrag, a Rede zu Protokoll, a procedural step or the rest of a Rede counted where it begins (`own_words`) is no withheld Rede, but it keeps its Sitzung incomplete for speeches all the same (owner decision 2026-12-14). Most withheld units are Reden: a Rede the parser cannot read without guessing, because a turn of another Redner inside it matches no reviewed rule, or a Rede the owner has put on the reviewed list with a reason. It is held back, not dropped: it keeps its text and reason in `withheld_units` (other Redner's turns inside it in `withheld_turns`) and counts nowhere, not as a Rede, not as a Beitrag, not for a Person or a Zusammenschluss. Its Sitzung keeps everything else (ADR 0005). The grain is the unit the parser emits, so a split part `ID…:n` can be withheld while its outer Rede is stored. One erased on request (an `erase` entry, reason `erased`, ADR 0007) keeps speaker, page and counts but no text; an erased Beitrag is held in `withheld_contributions`, never in `withheld_units`, except where its `erase` entry carries the `reads_as` of the `withhold` entry it replaces: then the unit is held in `withheld_units` with that reading, whatever its label.
_Avoid_: excluded (that is a whole Sitzung), dropped, refused (the Sitzung is not), confusing it with a **zurückgehaltener Fakt** (`facts.withheld`, a Fakt held back because a Sitzung is missing)

**Zwischenfrage**:
A question or remark another MdB makes during a Rede with the Redner's consent. It belongs to the MdB who asks it, not to the Redner. A separately marked nested speaker segment is stored as a Beitrag with its own source identity and a link to the containing Rede or Beitrag. In a Befragung, nested official answers remain answers of that format.
_Avoid_: counting it as part of the Rede

**Zu Protokoll gegebener Beitrag**:
A written submission explicitly identified in a typed annex as a zu Protokoll gegebene Rede, or printed inside its Tagesordnungspunkt and named in a reviewed list (18/39, 18/46, 18/54, 18/60, 18/66; decision 2026-11-23). It is stored as `zu_protokoll`, displayed and counted separately, and adds to no Rede total, share or term series (decision 2026-09-30). A source-supported TOP is attached; uncertain associations remain sitting-level and missing source pages stay null. Written declarations under §31 are a different source type and are excluded.
_Avoid_: treating every annex `<rede>` as a written submission, counting it as a delivered Rede

**Kurzintervention**:
A remark of at most two minutes that an MdB is given the floor for right after another Redner's Rede (§ 27a Abs. 2 GO-BT). It is not a Rede and counts toward no Redeanteil or Rangfolge nach Reden; where shown, it is counted on its own.
_Avoid_: Zwischenfrage (that is asked during the Rede, with the Redner's consent), counting it as a Rede

**Erwiderung**:
The brief reply of the Redner whose Rede a Kurzintervention referred to, or of the one a mündliche Erklärung answered. Like the Kurzintervention, it is not a Rede and is counted on its own.
_Avoid_: counting it as a second Rede of the same Redner

**Mündliche Erklärung**:
A statement outside the debate that a Redner is given the floor for: an Erklärung zur Aussprache (§ 30 GO-BT), mostly by someone attacked or addressed in it, an oral Erklärung zur Abstimmung (§ 31) or an Erklärung außerhalb der Tagesordnung (§ 32), whatever the Sitzungsleitung calls it („persönliche Erklärung“). It is a Beitrag of Kind `erklaerung`: no Rede, its text kept, counted on its own. The answer to one, where the Sitzungsleitung gives the floor for an Erwiderung, is an Erwiderung. Each is named in the reviewed list (ADR 0002, amendment 2026-11-23). A written Erklärung nach § 31 is excluded.
_Avoid_: counting it as a Rede, schriftliche Erklärung, calling an Erklärung zum Vermittlungsverfahren one (the Fraktionen speak in turn: those are Reden)

**Befragung der Bundesregierung**:
A Tagesordnungspunkt in which someone speaking for the Bundesregierung first reports on a subject and MdBs then put Fragen that the Bundesregierung answers. The opening report is a Rede (there can be two, when two members of the Bundesregierung report); each Frage and each Antwort after it is a Beitrag, counted on its own.
_Avoid_: Regierungsbefragung (short form), counting each Frage and Antwort as a Rede

**Fragestunde**:
A Tagesordnungspunkt in which the Bundesregierung answers Fragen that MdBs submitted in advance, with Zusatzfragen from the floor. It holds no Rede: every Frage, Zusatzfrage and Antwort is a Beitrag counted on its own. The Plenarprotokoll XML does not record its turns as `<rede>` elements: each turn is a flat `<p klasse="redner">` marker followed by paragraphs, and the Frage itself is read out by the Sitzungsleitung.
_Avoid_: Zwischenfrage (asked during a Rede), counting its contributions as Reden

**Zwischenruf**:
A remark called out from the floor during a Rede without being given the floor or asking the Redner's consent; the Plenarprotokoll records it in parentheses, with its author and Zusammenschluss where known. It is neither a Rede nor a Zwischenfrage, and it belongs to whoever called it out.
_Avoid_: Zwischenfrage, counting it as part of the Rede, Kommentar

**Aktivität**:
DIP's record of one Person's contribution in a Plenarprotokoll or Drucksache, typed by DIP (Rede, Kurzintervention, Erwiderung, Frage, Zwischenfrage and more) and located by page. It is a source record, not a unit the site counts: Reden are counted from the Plenarprotokoll.
_Avoid_: Aktivität as a synonym for Rede, counting Aktivitäten as Reden

**Sitzungsleitung**:
What the presiding Präsident, Vizepräsident or Alterspräsident says while chairing a Sitzung: giving the floor, Ordnungsrufe, procedural remarks. It is never a Rede, including where the Plenarprotokoll XML of Wahlperiode 18 and 19 prints it inside another speaker's `<rede>`, as a whole `<rede>` of the presiding member, or under a Fragestunde speaker marker of the member who presides (18/62). Conversely, a turn WP 18 and 19 print under the chair's `<name>` element is not Sitzungsleitung when its tag names someone who does not chair: each such speaker is listed in `scripts/reviewed_units.json` and counted as what they say (ADR 0004 amendment 2026-11-22). The same holds for a presidium label printed outside any `<rede>` where another person chairs: Aydan Özoğuz's persönliche Erklärung in 20/196 is listed and stored (ADR 0004 amendment 2026-11-28); unlisted, such a label stays chair text. A Präsident who speaks from the lectern gives a Rede like any other Redner, counted for their Zusammenschluss (ADR 0004).
_Avoid_: attributing chairing remarks to the Redner or counting them as speeches

**Ansprache**:
An address to the Bundestag that is no contribution to a debate: given on its behalf by its Präsident, a Vizepräsident or the Alterspräsident (the opening of a constituent Sitzung, an inaugural address, Gedenkworte, a farewell, the welcome to a guest), or by an invited guest or another constitutional organ at a ceremonial or joint Sitzung. It is a Beitrag of Kind `ansprache`: shown on the Dossier with the speaker's printed role, counted in no Reden figure and for no Zusammenschluss or side. The code cannot tell an address from a debate Rede, so each one is named in a reviewed list (`scripts/reviewed_units.json`); a `<rede>` of the presidium the list does not name is refused (ADR 0004). An address the Plenarprotokoll XML prints inside the chair's own `<name>` turn, as WP 20 and 21 do, stays outside every count and is not shown; one printed under the guest's own `<name>` tag (Wolf Biermann, 18/64) is listed and stored as an Ansprache with no Redner-ID.
_Avoid_: Gastansprache or Gastrede for a separate kind, counting an Ansprache as a Rede of the speaker's Fraktion

**Sitzungswoche**:
A week the Ältestenrat schedules for plenary work in the Bundestag's Sitzungskalender. It is a plan, not a record: a Sondersitzung can fall outside any Sitzungswoche. A week with only a Sondersitzung is sitzungsfrei in the Sitzungskalender, yet a Kalenderwoche this project reports on.
_Avoid_: Plenarwoche, Tagungswoche; using it for a week this project reports on

**Kalenderwoche**:
The ISO calendar week, and this project's primary reporting period; a few metrics report by calendar month instead. A Kalenderwoche counts only if at least one Sitzung was held in it, whether or not it was a Sitzungswoche.
_Avoid_: sitting week, Plenarwoche, "Sitzungswoche" for this period

### Parliamentary business

**Tagesordnungspunkt**:
One item on the Tagesordnung of one Sitzung, including a Zusatzpunkt added to it. Every Rede is given under exactly one Tagesordnungspunkt, and that Tagesordnungspunkt is what the Rede addresses. One Tagesordnungspunkt can deal with several Vorgänge at once (verbundene Beratung). Reden given before the first one, mostly zur Geschäftsordnung, are stored under an item of their own at the start of the Sitzung (ADR 0004, amendment 2026-12-17). One that is interrupted and resumed stays one Tagesordnungspunkt; the Plenarprotokoll prints it in parts, and the store keeps each part as a row (`derive.resumed_parts`).
_Avoid_: agenda item in public text, "Thema" for the item itself, Debatte (a Tagesordnungspunkt can pass without any Rede)

**Vorgang**:
One parliamentary procedure as DIP records it, such as a Gesetzgebung or an Antrag, from its first Drucksache to its conclusion. A Vorgang can be dealt with under several Tagesordnungspunkte in several Sitzungen (erste Beratung, then zweite und dritte Beratung). A Rede is never attributed to a Vorgang: it addresses its Tagesordnungspunkt, whichever Vorgänge that Tagesordnungspunkt deals with.
_Avoid_: bill (only Gesetzgebung is legislation), proceeding in public text, crediting a bundled Tagesordnungspunkt's Reden to one of its Vorgänge

**Vorgangsposition**:
One step in a Vorgang as DIP records it, such as a Beratung in a Sitzung or a Beschlussempfehlung, citing the Drucksache or Plenarprotokoll pages it rests on. A Vorgangsposition is how a Tagesordnungspunkt is linked to a Vorgang. DIP names the Sitzung and the pages, not the Tagesordnungspunkt; the project assigns that. A Vorgangsposition of a Gesetzgebung, an Antrag or an Entschließungsantrag, and any other on which DIP records a decision or a referral, stays in the data when none can be assigned. Mostly DIP names no Rede given on it; where it names some, the data does not say which they are.
_Avoid_: position (unqualified), treating it as a Vorgang

**Vorgangstyp**:
The kind of a Vorgang in DIP's classification, such as Gesetzgebung, Antrag, Petition or Aktuelle Stunde. A Vorgang has one Vorgangstyp (a few DIP records carry none), and the site uses DIP's labels unchanged.
_Avoid_: inventing own categories, deriving the kind from a title

**mitberatender Ausschuss**:
A committee to which a Vorgang was referred beside the federführender Ausschuss, for an opinion. A vote panel names those of each Vorgang as DIP's referrals stood before the day of the namentliche Abstimmung: the last role of a committee counts, and a lifted referral removes it. The Haushaltsausschuss that only reports on the cost is marked "nach § 96 der Geschäftsordnung". The referral belongs to the Vorgang, not to the Vorlage voted on.
_Avoid_: confusing it with a mitberatener Vorgang, saying that the Ausschuss advised on this Abstimmung

**mitberatener Vorgang**:
A Vorgang that is deliberated together with another in the same Vorgangsposition, as with identical Gesetzentwürfe brought in by the Bundesregierung and by the coalition Fraktionen. They stay two Vorgänge, each with its own Drucksachen and page. A list may show such a pair as one row, but counts never merge them into one Vorgang.
_Avoid_: treating the pair as one Gesetzgebung, listing the same debate twice side by side

**Plenarstelle**:
One Tagesordnungspunkt, in one Sitzung, at which a Vorgang was dealt with, pointing into that Sitzung's Dossier. A Vorgang has one Plenarstelle per Tagesordnungspunkt, however many of its Vorgangspositionen that Tagesordnungspunkt carries. A Beratung without an assigned Tagesordnungspunkt is not a Plenarstelle; a Gesetzesvorhaben page lists it with its pages and links the Sitzung.
_Avoid_: Fundstelle (DIP's page reference in a Drucksache or Plenarprotokoll), Debatte

**Drucksache**:
An official printed paper of the Bundestag, numbered Wahlperiode/number (21/1234): a Gesetzentwurf, Antrag, Beschlussempfehlung, Bericht and the like. A Vorgang usually spans several Drucksachen. DIP also links the Bundesrat's Drucksachen of a Vorgang, numbered number/year (40/23), so a Drucksache is named by its issuer (Bundestag or Bundesrat) and number, never by the number alone and never by its URL.
_Avoid_: document (unqualified), confusing it with a Plenarprotokoll

**Gesetzgebung**:
A Vorgang whose DIP Vorgangstyp is Gesetzgebung: the procedure on one Gesetzentwurf, whether it ends in a Gesetz, is rejected, is withdrawn or lapses at the end of the Wahlperiode. Only a Gesetzgebung is legislation. An Entschließungsantrag or Antrag that accompanies it is a separate Vorgang, and a Rechtsverordnung is not a Gesetzgebung even when the Bundestag must consent to it. In public text a Gesetzgebung is called a Gesetzesvorhaben.
_Avoid_: Gesetz for a Gesetzgebung, bill, deciding by whether "Gesetz" appears in a title (Anträge, Aktuelle Stunden and Wahlen that cite the Grundgesetz are not legislation)

**Gesetzentwurf**:
The Drucksache that proposes a Gesetz and opens a Gesetzgebung. Its title usually reads "Entwurf eines Gesetzes …" or names the Gesetz it would become.
_Avoid_: Gesetz for the proposal

**Gesetz**:
What a Gesetzgebung produces once the Gesetzentwurf has passed the Bundestag and the Bundesrat stage and has been verkündet. Most Gesetzgebungen shown on the site are not Gesetze yet, and some never will be.
_Avoid_: Gesetz for a Gesetzgebung still underway or failed

**Thema**:
What a Tagesordnungspunkt is about, in readers' words: the title of the Vorgang it chiefly deals with, preferring a Gesetzgebung, else its heading in the Plenarprotokoll without procedural boilerplate. Where it deals with several Vorgänge of equal weight, all their titles name it alike. Thema only names a Tagesordnungspunkt; it never decides which Vorgang a Rede counts for.
_Avoid_: topic as a counting unit, "lead Vorgang" as an attribution rule

**Politikfeld**:
One of the 13 policy areas the site files Tagesordnungspunkte and votes under (Migration, Soziales, Wirtschaft & Finanzen, Energie & Klima, Verteidigung, Innere Sicherheit, Justiz, Digitales, Gesundheit, Bildung, Verkehr, Außenpolitik, Staat & Demokratie). A Tagesordnungspunkt or vote has one to three, derived by a fixed rule from the Sachgebiet labels DIP gives Vorgänge, or the explicit `untagged` when no such data exists. A Tagesordnungspunkt takes the Sachgebiet of its own Vorgänge, then (only when it has none) of the Vorgänge behind the Drucksachen it names, then its Haushalts-Einzelplan; one whose heading or number starts with an Einzelplan takes that first, because its Vorgänge and Drucksachen are those of the whole budget, and a block of the Aussprache after an election takes the remit DIP notes on it ("Themenbereich Gesundheit"); a vote takes the Sachgebiet of the Vorgang DIP records its decision under, then of the Vorgänge behind its own Drucksachen and only then those of its Tagesordnungspunkte, so a vote on one Vorgang of a bundled Tagesordnungspunkt does not inherit the others'. While the Vorgang of its decision is not in the Vorgang cache, the vote is `untagged` (source `not_fetched`) and takes nothing from its Drucksachen or Tagesordnungspunkte. It describes what an item is about; it never decides which Vorgang a Rede counts for.
_Avoid_: Sachgebiet (DIP's own 28 labels, which the 13 Politikfelder fold together), `votes.topic` (the Dachzeile bundestag.de prints over a vote), Thema (the title of a Tagesordnungspunkt), category, tag for the field itself

### Votes

**Abstimmung**:
A decision the Bundestag takes by voting in a Sitzung, by any method: Handzeichen, Aufstehen oder Sitzenbleiben, Hammelsprung or namentlich.
_Avoid_: "vote" on its own

**Namentliche Abstimmung**:
An Abstimmung in which each MdB's Stimme is recorded by name. It is the only kind with a per-MdB record and the only kind this project holds.
_Avoid_: roll-call vote, "vote" for this specifically

**Wahl**:
An election held by the Bundestag, such as the Kanzlerwahl, usually secret and sometimes with Namensaufruf. It is not a namentliche Abstimmung and records no Stimme per MdB.
_Avoid_: calling it an Abstimmung

**Abstimmungsgegenstand**:
The exact text a namentliche Abstimmung decides on. Every Stimme answers it: when it is a Beschlussempfehlung that recommends rejecting an Antrag, Ja means rejecting the Antrag.
_Avoid_: reading Ja as support for the Antrag behind a Beschlussempfehlung

**Stimme**:
One MdB's recorded result in one namentliche Abstimmung: Ja, Nein, Enthaltung, ungültig or nicht abgegeben.
_Avoid_: vote (for the single entry)

**nicht abgegeben**:
The Stimme recorded for an MdB who cast no voting card. It says nothing about whether the MdB was in the room.
_Avoid_: abwesend, absent, "hat nicht teilgenommen" as a claim about presence

**entschuldigt**:
An MdB the Plenarprotokoll lists among the Entschuldigte Abgeordnete of a Sitzung. It is the only published statement about an MdB's absence; the Anwesenheitsliste itself is not published.
_Avoid_: abwesend (for anyone not listed), inferring presence from a Stimme

**Mehrheitsvotum**:
The Stimme most MdBs of one Zusammenschluss gave in a namentliche Abstimmung, among Ja, Nein and Enthaltung. There is none when two of them tie or when no MdB of the Zusammenschluss voted.
_Avoid_: Fraktionslinie, Fraktionsdisziplin, "Votum der Fraktion" (implies a group decision we cannot see)

**Abweichung**:
A Stimme of Ja where the Mehrheitsvotum of the MdB's Zusammenschluss is Nein, or of Nein where it is Ja. An Enthaltung or a Stimme nicht abgegeben is never an Abweichung, and where the Mehrheitsvotum is Enthaltung or there is none, no Stimme is. A fraktionslos MdB has no Zusammenschluss and so cannot make one.
_Avoid_: Enthaltung as a vote against the group, "Abweichung" for a fraktionslos MdB voting unlike other fraktionslose, "gegen die Linie" or "gegen die eigene Fraktion" (implies a group decision we cannot see, and leaves out Gruppen)

**Abweichler**:
An MdB who makes an Abweichung in a namentliche Abstimmung. In public text this is said as "stimmt anders als die Mehrheit der eigenen Fraktion oder Gruppe".
_Avoid_: Dissident, Rebell; Fraktionslinie in public text

**Umgebuchte Stimme**:
A Stimme that counts for the group the MdB-Stammdaten prove on the day of the namentliche Abstimmung, where the roll-call page lists the member under another (docs/source-errors.md E4). The page's group stays recorded and the dossier names the difference. Where the Stammdaten prove nothing (after their Stand, a change on the vote's own day, no unique name in the Wahlperiode, before the MdB's first Fraktion or Gruppe record in the Wahlperiode or with none), or where the page's own list and chart disagree on one of the two groups, the page stands.
_Avoid_: reading a change on the vote's own day as a page error (the day can't say which came first)

**Vorgangsbeschreibung**:
The "Worum es geht" block of a namentliche Abstimmung: DIP's abstract of each Vorgang the Abstimmung is about, as the Bundestag and Bundesrat wrote it, with its title and a link to DIP. It describes the Vorhaben and never the result, which only the Abstimmung's own badge states. Where DIP has no abstract it says so; where the Vorgang was not fetched it says that instead, never the same, also after the known Vorgänge when one is missing. Where no single Vorgang was found (context_state none, which includes Drucksachen that name a bundle of Vorgänge) it says "Kein einzelner DIP-Vorgang ermittelt", never that DIP has no description. Under each Vorgang the block names its mitberatende Ausschüsse, where DIP records any.
_Avoid_: Zusammenfassung (this site writes none here), reading it as what the Abstimmung decided, filling a missing abstract with a guess

**Beschlussempfehlung (zitiert)**:
The committee line of a namentliche Abstimmung: "Beschlussempfehlung des <Ausschuss> (Drucksache …)" for each Beschlussempfehlung among the Abstimmung's Drucksachen, naming its Urheber as DIP records them. It cites the document; it does not claim that this Ausschuss was federführend for the Abstimmungsgegenstand, since an Abstimmung on an Entschließungsantrag often lists the Beschlussempfehlung on the Gesetz.
_Avoid_: federführender Ausschuss, "der Ausschuss empfahl" for this Abstimmung, guessing a genitive the name does not allow (then "Urheber: …")

### Counting speeches per Zusammenschluss

**Zählung nach Sprechrolle**:
The default way this project counts speeches per Zusammenschluss: a speech given in a Sprechrolle counts for its side (Bundesregierung, Bundesrat, or weitere Sprechrolle) and toward no Zusammenschluss; every other speech counts for the Zusammenschluss the Plenarprotokoll names beside the speaker, or, where it names none, for the speaker's Zugehörigkeit on the date of the Sitzung.
_Avoid_: Zurechnungsregel, counting ministers for "Regierung" as if it were a Fraktion

**Anrechnung**:
The Bundestag's own bookkeeping rule, agreed by the Ältestenrat each Wahlperiode: speaking time used by members of the Bundesregierung or the Bundesrat is charged to the Fraktion of their Partei, except in the Aktuelle Stunde. It concerns speaking time, not the speech itself, and a metric that follows it must say so.
_Avoid_: Zurechnung, attribution (for the official rule)

### Puls

**Redeanteil**:
A share of Reden by number, always within a stated scope: a Tagesordnungspunkt's Redeanteil an der Sitzung, a Zusammenschluss's Redeanteil an der Woche. It says nothing about how long anyone spoke.
_Avoid_: Redeanteil for a share of characters, Redeanteil without its scope, Redezeitanteil (speaking time is not measured)

**Textanteil**:
A share of the characters of Rede text within a stated scope. Characters are not speaking time.
_Avoid_: Redeanteil, Redezeit, "nach Zeichen" under a Redeanteil heading

**Redeanteil je Zusammenschluss**:
The Redeanteil of each Zusammenschluss under Zählung nach Sprechrolle. Reden for the Bundesregierung, for the Bundesrat and in a weitere Sprechrolle are three separate rows outside the Zusammenschlüsse, and Reden by fraktionslose MdBs a row of their own.
_Avoid_: Redeanteil der Fraktionen (Gruppen are not Fraktionen), "Regierung" as a Fraktion row, one row for Bundesregierung and Bundesrat together

**Rangfolge nach Reden**:
Tagesordnungspunkte ordered by their number of Reden, within one Sitzung or one Kalenderwoche. It shows where the most Reden were given, which mostly follows the debate length agreed in advance, not how much attention a subject drew.
_Avoid_: Aufmerksamkeitsrang, Aufmerksamkeitsranking, ranking by Zeichen

**Wochenradar**:
The top of the Rangfolge nach Reden of one Kalenderwoche across all its Sitzungen, each row a Tagesordnungspunkt named by its Thema. The Fragestunde and the Befragung der Bundesregierung are listed apart and never ranked; only the opening report of a Befragung counts toward the week's Reden. A Vorgang dealt with under two Tagesordnungspunkte in one week appears as two rows.
_Avoid_: "Themen" as the unit counted, merging rows by Vorgang, copying the Sitzung ranking of a dossier

**Wochenvergleich**:
The comparison of one Kalenderwoche with the nearest earlier Kalenderwoche that had a Sitzung, at most twelve weeks back; if the nearest one is further back, there is no Wochenvergleich. When the two hold different numbers of Sitzungen, every figure is compared per Sitzung.
_Avoid_: Vorwoche (the compared week can be weeks earlier), comparing raw totals of weeks with different numbers of Sitzungen

**Debattenprofil**:
The Tagesordnungspunkte of a Kalenderwoche counted by the Vorgangstyp of the Vorgänge they deal with. A Tagesordnungspunkt counts once for every Vorgangstyp among its Vorgänge, however many Vorgänge of that type it bundles: 26 Petitionen under one Tagesordnungspunkt count as one.
_Avoid_: counting Vorgangspositionen (bundled Petitionen and Sammelübersichten outweigh a long debate), counting Reden per Vorgangstyp (a Rede is never attributed to a Vorgang)

**wiederkehrender Vorgang**:
A Vorgang dealt with under a Tagesordnungspunkt in the current Kalenderwoche and in at least one earlier Kalenderwoche, for example erste Beratung in one week and zweite und dritte Beratung in another. Appearing only as a mitberatener Vorgang does not count, nor does a debate on the agenda ("Zur Geschäftsordnung") that names it. Its public heading is "Wieder auf der Tagesordnung".
_Avoid_: Verfahren (as a synonym for Vorgang), "zurückkehren" in public text

### Acquisition and publication

**Publication domain**:
One of the seven named areas of data a build publishes — catalog, dossiers, votes, profiles, roster, bills, summaries — each carrying its own Acquisition state and Presentation state.
_Avoid_: domain (unqualified; conflicts with the bounded-context sense of "domain")

**Acquisition state**:
Whether one attempt to fetch a Publication domain's data got everything it went looking for: not_requested, complete, partial or failed. Recorded once per Publication domain per build, and additionally per Sitzung for its votes, speeches, times and profile links (`protocol_acquisition.state`; what is still missing stands beside it in `gap`).
_Avoid_: "complete" alone — the word also names unrelated things elsewhere in this codebase (see TODOS.md); fetch status, download state

**Presentation state**:
The public-facing state shown for a Publication domain — ready, domain_empty, partial, unavailable or omitted — derived from its Acquisition state and record count, never set directly.
_Avoid_: acquisition state (Presentation state is what the public sees; Acquisition state is the pipeline's own record of what happened)

**context_state**:
The export column (`votes.context_state`) that says how sure the Vorgänge in `vote_proceedings` are for one namentliche Abstimmung: resolved (DIP's decision on the vote, or else its Drucksachen, name Vorgänge and every one is in the Vorgang cache), none (no decision of DIP's names a Vorgang for it, the cache knows every Drucksache and none names one narrowly) or not_fetched (at least one Vorgang, or a Drucksache the answer needed, is not in the cache; rows that are known are still listed). It describes the cache, not DIP: not_fetched never means DIP has nothing.
_Avoid_: reading none and not_fetched as the same, treating no `vote_proceedings` row as "no Vorgang"

**Completeness basis**:
The per-Sitzung signal a metric's period must be complete for: votes (that Sitzung's votes Acquisition state, stamped with when it was acquired), speeches (that Sitzung's Plenarprotokoll XML was parsed, including agenda-item times, not only its Reden, it withheld no unit, whatever the unit would be, ADR 0005, and it is no abgebrochene Protokolldatei, ADR 0006) or times (the parsed XML prints the Sitzung's start and end, which an abgebrochene Protokolldatei still does; *Die längste Sitzung der Woche* only). Declared per metric.
_Avoid_: coverage (also names the archive span behind the "all" baseline, and the same word other code uses for unrelated week/radar display flags), coverage domain, domain

**Sitzung completeness**:
Whether one Sitzung's data can be trusted for a given Completeness basis, derived from Acquisition state: for votes, that Sitzung's votes Acquisition state is exactly complete and carries the time it was acquired; for speeches, a parsed Plenarprotokoll report exists for it, it withheld no unit, whatever the unit would be (ADR 0005), and its file is no abgebrochene Protokolldatei (ADR 0006); a report that records no withheld count, or no verdict of the current cut rule, is unknown; for times, a parsed report whose XML prints both the start and the end. Unknown is not complete: a report with no votes acquisition record (every report cached before the state was recorded), and votes reused from a cache that never stamped them, are unknown. A Sitzung with no report is never complete. A votes acquisition is complete only when the roll-call list was read past the Sitzung's date or to its end without a failed request; a scan that used up its pages first, that found a roll-call vote no Tagesordnungspunkt claims, or that ran against a list that may not yet have caught up with a sitting of the last two weeks, is partial, and a verified Sitzung with no roll-call vote is complete with zero. The report must also record how the scan ended; a stamp without that record is unknown.
_Avoid_: "complete" alone, treating this as a status parallel to (rather than derived from) Acquisition state

**Period completeness**:
Whether every Sitzung the DIP catalog lists for a period — a Kalenderwoche or a calendar month — is in the store and has Sitzung completeness for a metric's Completeness basis; a period that is still running, or a later one, is additionally never complete, however complete its sittings so far. A Sitzung the catalog lists but the store lacks (its Dossier failed, was never built, or DIP has no XML for it yet) counts against its period, and a period with no Dossier at all is still judged, never complete. Periods run from the start of the week or month of the earliest Sitzung mit Dossier to the newest catalog Sitzung, and a Sitzung the catalog dates differently from the store holds both periods back until it is refreshed. Without an authoritative catalog — one fetched whole by an online build, not cut by --limit or --document-number — no period is complete. A period needs this to be observed and enter a Vergleichsbasis, but it alone does not guarantee publication.
_Avoid_: week completeness (calendar months use the same rule), "complete" alone, treating this as sufficient for publication

### Fakt der Woche

**Kennzahl**:
One registered measure the Fakt der Woche rule runs on, such as the closest namentliche Abstimmung of a period. Each Kennzahl has a direction (a higher or a lower value is more unusual) and a period, a Kalenderwoche or a calendar month.
_Avoid_: metric in public text

**Beobachtung**:
One Kennzahl's value in one period: its most extreme case, or for some Kennzahlen a count or the largest total per Abgeordnete or Vorgang. A period without Period completeness has no Beobachtung, and neither does a complete period with nothing to measure, such as a week without a namentliche Abstimmung. Whether a Beobachtung is published is a separate question: most are not.
_Avoid_: calling every Beobachtung a Fakt

**Vergleichsbasis**:
The earlier Beobachtungen of the same Kennzahl that a Beobachtung is compared with: those of its own Wahlperiode once they reach the Mindesthistorie, otherwise every earlier one in the archive. Only periods before the observed one count, so a later period never changes an earlier comparison.
_Avoid_: baseline in public text, "the current Wahlperiode" (a 2023 week is compared within WP 20), comparing with later periods

**Perzentil**:
The share of its Vergleichsbasis that a Beobachtung beats in its Kennzahl's direction. A tie does not count as beaten. Readers see it as a percentage, never under this name.
_Avoid_: rank, reading it as the share of all periods ever

**Mindesthistorie**:
The number of earlier Beobachtungen a Vergleichsbasis needs: eight Kalenderwochen or six calendar months. The fallback to the whole archive needs it too; a Beobachtung with too few earlier ones either way is "noch nicht vergleichbar".
_Avoid_: floor (names three different thresholds in this codebase); in public text, Vergleichbarkeit

**Veröffentlichungsschwelle**:
The Perzentil a Beobachtung must reach to be published, the same for every Kennzahl.
_Avoid_: floor, threshold (unqualified)

**Mindestwert**:
An absolute value some Kennzahlen require before a Beobachtung can be published, however unusual it is, such as a minimum number of Abweichler.
_Avoid_: floor, min value in public text

**Fakt**:
A Beobachtung that is published: comparable, at or above the Veröffentlichungsschwelle and any Mindestwert, and with a Thema where its Kennzahl needs one. A period can have several Fakten or none. Fakten of the monthly Kennzahlen appear as Fakt des Monats, under the same Fakt der Woche rubric.
_Avoid_: "Fakt" for a withheld Beobachtung, one Fakt per period

**Rang**:
The order of a period's Fakten: the higher Perzentil first, a fixed order of Kennzahlen breaking ties. Shown to readers as Platz.
_Avoid_: using Perzentil and Rang interchangeably

**zurückgehalten**:
The state of a Kennzahl in a period with Period completeness that yields no Fakt, shown to readers by one reason: nicht messbar, noch nicht vergleichbar, zu wenige, um daraus einen Fakt zu machen, Thema nicht bestimmbar, or nicht ungewöhnlich genug. A period without Period completeness is not zurückgehalten but unvollständig erfasst.
_Avoid_: rejected, hidden, suppressed; "zurückgehalten" in public text (readers see only the reason)

**Hinweis**:
A fixed caution some Kennzahlen must carry wherever their Fakt is shown, such as that more namentliche Abstimmungen in a week make a close one likelier.
_Avoid_: footnote, disclaimer

**Karte**:
The shareable image of exactly one Fakt, naming its subject and its Perzentil against its Vergleichsbasis; its Belege are on the Fakt's page, not on the Karte. Each site rebuild generates Karten again, so data corrections and changes to rules or wording can change them; a Karte disappears if its Beleg no longer resolves.
_Avoid_: card in public text, one Karte per period

**Beleg**:
One record a Fakt rests on: a Rede, Abstimmung, Tagesordnungspunkt, Plenarprotokoll or Drucksache. A Fakt about one record has it as its first Beleg, which Drucksachen may support; a Fakt that counts Reden or Tagesordnungspunkte rests on all of them equally.
_Avoid_: Quelle (names this site's data sources), receipt in public text


## Stable release identities (A.2)

Build-store schema 29 / export format 61 persists source-derived text keys and a durable person registry. Facts, recipes and person pages consume stored person assignments. Merges resting on a shared Personenkennung and reviewed corrections are durable; name-based guesses are recomputed on every reconcile. Old stores upgrade only through explicit `--offline --repersist` using complete cached reports; registry history survives independently of roster preservation. The key/correction/backup contract is in `docs/stable-ids.md`; reference validation is in `docs/a2-validation.md`.
