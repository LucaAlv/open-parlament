# Long-term goals

Written 2026-12-27, measured on the reference store of 2026-12-25, built with v0.49.50.0. v0.49.52.0 and the rule in `docs/plans/spoken-readings.md` link more laws to a debate, so the 1,501 laws with a Rede in goal 2 are 1,734 after the next rebuild (counted on a rebuilt copy, 2026-12-28). The roadmap in `TODOS.md` says what comes next. This file says where it leads, over ten years. It changes nothing in stage 1 of the roadmap: the first data release keeps its order and waits for none of this.

**The vision:** anyone can follow any Bundestag decision since 1949, from the first sentence spoken about it to the paragraph of law it changed, and check every step.

The targets are set higher than looks realistic, on purpose. Each one was tested with a small probe that tried to prove it impossible. Where the probe hit a wall, the wall is written down as the ceiling.

| Goal | Today | Target | Probe |
|---|---|---|---|
| 1. Every decision | 742 namentliche Abstimmungen of about 23,100 decisions (3%) | all of them, with each Fraktion's position wherever the chair states it | done: holds in the sample |
| 2. Every law, down to the paragraph | 0 of 2,420 Gesetzgebungsvorgänge with an outcome in the store | all, then the exact paragraphs each law changed | done: the texts are there and readable, a real parser is still needed; not tested for the sentence in force |
| 3. Every sitting since 1949 | 813 of 4,696 (17%) | all 4,696, with links as well as text | done: speakers hold in three sittings, Drucksachen in two (1951: 19 of 24); links before 1976 are the wall |
| 4. More reliable than the source | 26 verified source errors, 0 reported; no published error rate | every error reported and corrected; under 1 wrong row in 10,000 | done: far off, and one method cannot get there |
| 5. The standard reference | 0 releases, 0 citations | 100 peer-reviewed papers and one Drucksache that cites the dataset | done: rare, not impossible |

## What must never break

- No guessed link is presented as fact. A link carries how it was made, or it is left out.
- Every row leads to its official source.
- All Fraktionen are treated alike.
- One person can run it.

A goal that can only be reached by breaking one of these is not reached.

## Goal 1: every decision

**Today.** The cached DIP records hold 23,292 decisions. DIP books some of them under several Vorgänge; counted once each, they are about 23,100 (23,074 by the rule in the command below, which compares sitting, page, result, Drucksache and note). The table `votes` holds the 742 namentliche Abstimmungen. The rest is in no table.

**Probe.** 50 decisions were drawn at random and read in the Protokoll XML.
- 25 were agreed without a vote, mostly Überweisungen ("Sie sind damit einverstanden"). They have no positions to record.
- 25 were voted on. In 24 the chair's words give the position of every Fraktion. In 1 (21/10, the Federführung for Drucksache 21/322) the side of Die Linke is not said.
- A rough text search over the 13,596 decisions that are neither an Überweisung nor a vote with a recorded kind finds words naming a group in 12,190 (90%). It finds no passage for 1,205. This is a hit rate, not a bound: the search can pick up the vote next to the right one, and it can miss a passage that is there.

**Ceiling.** 24 of 25 means at least 82% of the records that are votes, with 95% confidence (one-sided). Some positions will stay unknown. A show of hands never says how a single MdB voted. "Die Koalition" and "die Opposition" need a dated table of who they were; `scripts/show_of_hands.py` has one since 2027-01-02.

| | Milestone |
|---|---|
| 1 year | All decisions of WP 18 to 21 in the release, with their result. Positions for 80% of those put to a vote, with an error rate from a hand-read sample |
| 3 years | Positions for 95% of those where the chair states them |
| 10 years | The same for every sitting goal 3 has reached |

**First step:** The results are in the store since schema 23 (2026-12-28). The parser for the chair's words is built and measured since 2027-01-02 (`docs/plans/show-of-hands.md`), and nothing uses it yet. Next is the link from each vote to its decision, point 2 of "What became of a motion or bill: what the store still lacks" (TODOS.md, P3, effort M).

## Goal 2: every law, down to the paragraph

**Today.** The store holds 2,420 Gesetzgebungsvorgänge, 1,501 of them with at least one linked Rede and 256 with a namentliche Abstimmung. Since schema 23 (2026-12-28) it also says how a law ended (`proceedings.status`), when it was promulgated and when it takes effect. It has no column for what a law changed.

**Probe, first half: the outcome.** The cached decisions already tell it for 2,045 of the 2,420 (85%): 1,675 adopted by the Bundestag, 288 rejected, 82 declared settled. The other 375 have no final decision in the cached records. Promulgation comes from DIP's fields `verkuendung` and `inkrafttreten`, stored since schema 23.

**Probe, second half: the paragraphs.** The Bundesrat prints each adopted law as "Gesetzesbeschluss des Deutschen Bundestages", and the cached lists name that Drucksache for 1,410 of the 2,420. In a random sample of 20 laws, 15 were adopted and 11 of those have one. All 11 were read by a small throwaway parser.
- **6 print the whole law.** Two were compared by hand in full. The parser named every numbered change: 13 of 13 in the Geldwäschegesetz (494/23) and 25 of 25 in the Energiewirtschaftsgesetz (168/24). In three larger ones (630/22, 629/22, 392/20) it named 204 paragraphs in the amending articles, in ascending order, as the laws print them. The sixth (389/17) has a PDF whose text comes out as wrong letters. Shifting each letter by two makes most of it readable.
- **Three kinds of error, all in how the parser reads and not in the source:**
  - It named nothing in 15 articles of the three larger laws that change a single provision ("In § 74c Absatz 1 ... wird").
  - Of several paragraphs inserted at once ("die folgenden §§ 7a bis 7e") it named only the first. That lost 7 paragraphs in the three larger laws and 5 in 168/24.
  - It reported 24 changes in two articles that enact a new law and amend nothing.
- **3 say only "unverändert angenommen"** and name the bill whose text became law. **2 print only the changes to the bill** (604/19, 337/20). For these five the bill has to be read too, which was not tried.
- **One wrong quotation mark hid the rest of a law.** In 337/20 the official print closes a quote with the wrong sign, and the parser lost everything after it without an error. A real one has to refuse such a text.

**Not tested:** which sentence of the law in force today comes from which change. That needs the consolidated text, version by version.

**Ceiling.**
- DIP documents proceedings only from WP 8 on, from 14 December 1976 ([Bundestag](https://www.bundestag.de/dokumente/parlamentsdokumentation)).
- Sentences older than the Bundestag, such as much of the BGB, have no debate to link to.
- A debate is about a bill, not about one of its paragraphs. The link can say "debated in", never "this sentence was debated".

**Others.** [BundesGit](https://stefanwehrmeyer.com/blog/2012/08/07/bundesgit/) put federal law into Git in 2012. [C-DBR](https://zenodo.org/records/18136147) publishes snapshots of the law text. [ParlLawSpeech](https://parllawspeech.org/about/) links speech, bill and law for Germany from 2009 to 2021, but states no votes and no update plan. No open dataset was found that goes down to the changed paragraph or adds the vote; this rests on one search and the [research note on other corpora](research/bundestag-corpora-landscape-2026-11.md).

| | Milestone |
|---|---|
| 1 year | Outcome and originator for all 2,420. Promulgation and date of entry into force for every one that became law |
| 3 years | The changed paragraphs of all 1,675 laws adopted in WP 18 to 21, and of every new one, with a measured error rate |
| 10 years | For any sentence of federal law changed since December 1976: who proposed it, where it was debated, how it was voted on |

**First step:** the same TODOS entry as goal 1, its point 1.

## Goal 3: every sitting since 1949

**Today.** 813 of the 4,696 sittings in the DIP catalog. The 3,879 sittings of WP 1 to 17 have no structured XML, only PDF and text. The other 4 are 18/20, whose XML holds another sitting, and 21/117 to 21/119, which had no XML yet.

**Probe.** One sitting each of WP 1, 8 and 13 was drawn at random and its PDF read by a small throwaway parser. All three PDFs contain text. The table of contents of each protocol names speakers with their page, so it can check the parser.

| | 01/156 (1951-07-05) | 08/114 (1978-11-09) | 13/232 (1998-04-29) |
|---|---:|---:|---:|
| Speaker entries read from the table of contents | 43 | 48 | 69 |
| Found by the parser on the page named there | 40 | 46 | 69 |
| Different names of MdBs in the text | 40 | 50 | 50 |
| Of these, matching exactly one member of that Wahlperiode | 37 | 50 | 48 |
| Drucksachen in the table of contents, and found in the text | 24, 19 | 34, 34 | 13, 13 |

- That is 155 of 160. The comparison covers only entries that print name, group and page together. Entries of ministers and entries broken over several lines were left out. Two more were found on another page than the table of contents gives, Euler on 6226 instead of 6221 and Laermann on 8892 instead of 8886. The parser missed three: a name misread by the text recognition ("Bieiß" for Bleiß), one that begins with "von", and one next to damaged text.
- All 82 headings of MdBs and government members the parser found in 1951 are real speakers.
- The text of 1951 and 1978 comes from text recognition and has errors inside words. The share of wrong words was not measured. Neither was the step from a speaker's turn to a Rede (ADR 0001).
- Three sittings show that it can work. They do not give an error rate for a Wahlperiode.

**Ceiling.** The text is not the wall, the links are: 1,580 sittings (WP 1 to 7, 34% of all) lie before DIP's proceedings begin. Their links would have to be built from the documents themselves, and the Drucksachen of 1951 were found less often than those of 1978 and 1998. If that needs guessing, these sittings get text without links.

| | Milestone |
|---|---|
| 1 year | One pilot Wahlperiode, WP 17 (253 sittings), with a measured error rate |
| 3 years | WP 8 to 17 (2,299 sittings), linked to DIP's proceedings |
| 10 years | All 4,696. Before December 1976 with links only where the documents prove them |

**First step:** none in TODOS.md yet. Proposed: a pilot on WP 17. Its speeches can be compared with the dataset of Njie et al. (WP 1 to 21, read from the PDFs, CC BY 4.0; see the research note on other corpora).

## Goal 4: more reliable than the source

**Today.** `docs/source-errors.md` lists 26 verified errors in official files and 11 candidates. None has been reported. The project publishes no error rate of its own.

**Probe.** A small second reader, which shares no code with the pipeline, compared all 61,786 Reden with the XML in about 4 seconds.
- It confirmed speaker, opening and closing words of 60,026 (97.2%). Of the other 1,760, 1,571 differ in the opening or closing words. 20 of those were drawn at random and read, and all 20 are right: the chair interrupts between the words compared, or two `<rede>` were joined. That still allows up to 14% of the 1,571 to be wrong (95% confidence). The rest are 98 with another Redner-ID than the XML prints and 91 without a `<rede>` of their own. Those were not read.
- **It would have missed the largest known misfiling of stored Reden.** Until 2026-12-25, 1,228 Reden stood under the wrong Tagesordnungspunkt, because the XML files them there (E25). That is 199 in 10,000, from one kind of error alone.

**Ceiling.** Showing fewer than 1 wrong row in 10,000 with 95% confidence takes about 30,000 random checks without a single error. One person cannot read that many. It needs a second witness for each kind of error that does not depend on the XML: the printed Inhaltsverzeichnis, DIP or the PDF. CPP-BT is no such witness from WP 18 on: it reads the same XML, so it only shows where one of the two parsers is wrong. Where no witness exists, the honest result is the weaker bound that the checks support. Whether the Bundestag corrects a reported error is not in this project's hands.

| | Milestone |
|---|---|
| 1 year | All verified errors reported. A published error rate for speaker, Tagesordnungspunkt and vote link, each under 1 in 1,000 (about 3,000 checks each) |
| 3 years | A second witness for every kind of link. The first source errors corrected by the Bundestag |
| 10 years | Under 1 in 10,000 for every kind of link |

**First step:** send the 26 verified errors. `docs/source-errors.md` names the address, and only the owner sends. TODOS.md covers the sending for one of them, E16 ("Protokoll XML files that stop mid-sitting"). The other 25 have no entry yet.

## Goal 5: the standard reference

**Today.** Nothing is published, so nothing can be cited.

**Probe.** Citations of comparable datasets in OpenAlex, read on 2026-12-27. Papers that use a dataset without citing it are not counted.

| Dataset | Citations | Since |
|---|---:|---|
| [ParlaMint](https://doi.org/10.1007/s10579-021-09574-0), many countries | 197 | 2022 |
| [ParlSpeech V2](https://doi.org/10.7910/dvn/l4oakn), several countries | 93 (dataset), 61 (paper); they may overlap | 2020 |
| [GermaParl](https://doi.org/10.63317/5p8afoeiofoc), Germany | 41 (paper), 25 (dataset); they may overlap | 2018 |
| [Open Discourse](https://doi.org/10.31235/osf.io/dx87u), Germany | 17 | 2023 |
| [CPP-BT](https://doi.org/10.5281/zenodo.4542661), Germany | 3 | 2021 |

- 100 is more than any dataset on Germany alone has here, but not out of reach. CPP-BT is the closest neighbour, open and well kept, and has 3. Being public is not enough.
- In the 61,786 stored Reden, 8 mention abgeordnetenwatch and 8 FragDenStaat. None mentions Open Discourse, OffenesParlament, GermaParl or Zenodo. Drucksachen were not searched, because only 106 of their texts are cached.

**Ceiling.** Others decide this. The project controls whether the dataset can be cited, is current, and answers something no other does. That is the link, goals 1 and 2.

| | Milestone |
|---|---|
| 1 year | The first stable release with a DOI, and 3 published works by others that use it |
| 3 years | 20 peer-reviewed papers |
| 10 years | 100, and one Drucksache |

**First step:** stage 1 of the roadmap, up to the first `--publish`.

## For the owner to settle

These goals contradict or strain something already written. Nothing has been changed there.

1. **WP 1 to 17 (goal 3).** `docs/research/bundestag-corpora-landscape-2026-11.md`, "What this means", point 5, says not to chase them, and `docs/plans/v1-scope-review.md` lists them under "Not chased". Its reason holds for the text, which CPP-BT and GermaParl already offer. It holds less for the links. Two others have some of them: ParlLawSpeech links speech, bill and law from 2009 on, so for WP 17 too, and the portal plenarprotokolle.digital links votes to Vorgänge and Drucksachen, partly by language model and without a stated download or error rate. No open dataset was found that links debates, Drucksachen and votes for WP 1 to 17.
2. **New data from DIP and the text of the laws (goals 1 and 2).** Decision Q12 (`docs/plans/v1-scope-review.md`) allows no new third-party data in the release. Its rejected option B was to add DIP's Vorgang records, and the 1-year milestones of goals 1 and 2 need decisions and outcomes from exactly those records. The law text would be a new source as well, though an official one. Does Q12 end with v1, or does it stand?
3. **Priority of the decisions entry (goals 1 and 2).** It is P2 with no fixed place, and the parser for the chair's words is P3 with effort L. Recommended: the entry as the first work after the first data release, because two goals start with it, and the parser after that.
4. **Reading PDFs (goals 2 and 3).** `PRODUCT.md` keeps the pipeline to the Python standard library, which cannot read a PDF. The probes used a small Swift program on macOS. Either a dependency earns its place, or the text comes from another source, such as DIP's plain text, which was not tested.

## How to reproduce the figures

The first command needs only the reference store. Set `DATA` to its `data/` directory.

```bash
DATA=.context/site/data python3 - <<'PY'
import collections, glob, gzip, json, os, sqlite3
data = os.environ["DATA"]
db = sqlite3.connect(f"file:{data}/open-parlament.sqlite?mode=ro", uri=True)
one = lambda sql: db.execute(sql).fetchone()[0]
law = "proceeding_type = 'Gesetzgebung'"
joined = """agenda_item_positions a JOIN proceeding_positions p ON p.id = a.proceeding_position_id
            JOIN proceedings v ON v.id = p.proceeding_id"""
print("sittings, Reden, votes:", *(one(f"SELECT count(*) FROM {t}") for t in ("protocols", "speeches", "votes")))
print("laws:", one(f"SELECT count(*) FROM proceedings WHERE {law}"))
print("laws with a Rede:", one(f"SELECT count(DISTINCT v.id) FROM {joined} JOIN speeches s ON s.agenda_item_id = a.agenda_item_id WHERE v.{law}"))
print("laws with a named vote:", one(f"SELECT count(DISTINCT v.id) FROM vote_proceedings n JOIN proceedings v ON v.id = n.proceeding_id WHERE v.{law}"))
for names in (("abgeordnetenwatch", "abgeordneten watch"), ("FragDenStaat", "Frag Den Staat"), ("Open Discourse", "OpenDiscourse"),
              ("OffenesParlament",), ("GermaParl",), ("Zenodo",)):  # "offenes Parlament" in two words is ordinary speech
    print("Reden that mention", names[0], one("SELECT count(*) FROM speeches WHERE " + " OR ".join(f"text LIKE '%{n}%'" for n in names)))

catalog = json.load(open(f"{data}/plenarprotokoll-catalog.json"))["protocols"]
per_wp = collections.Counter(int(p["wahlperiode"]) for p in catalog)
print("catalog:", len(catalog), "| WP 1-7:", sum(per_wp[w] for w in range(1, 8)),
      "| WP 8-17:", sum(per_wp[w] for w in range(8, 18)), "| WP 17:", per_wp[17])

laws = {row[0] for row in db.execute(f"SELECT id FROM proceedings WHERE {law}")}
total, booked, steps = 0, collections.defaultdict(collections.Counter), collections.defaultdict(list)
for path in glob.glob(f"{data}/plenarprotokoll-[12][0-9]-*.json"):
    for position in (json.load(open(path)).get("api_records") or {}).get("vorgangspositionen") or []:
        for d in position.get("beschlussfassung") or []:
            total += 1
            number, vorgang = d.get("dokumentnummer"), str(position.get("vorgang_id"))
            same = (path, d.get("seite"), d.get("beschlusstenor"), number, d.get("abstimm_ergebnis_bemerkung"), None if number else position.get("titel"))
            booked[same][vorgang] += 1  # only repeats under another Vorgang are one decision
            steps[vorgang].append((position.get("vorgangsposition") or "", d.get("beschlusstenor") or ""))
print("decisions:", total, "| counted once each:", sum(max(c.values()) for c in booked.values()))
def outcome(rows):
    final = [t for step, t in rows if "Zurückverweisung" not in step and ("3. Beratung" in step or "Schlussabstimmung" in step)]
    if any(t.startswith(("Annahme der Vorlage", "Annahme in ", "Zustimmung")) for t in final): return "adopted"
    if any(t.lower().startswith(("ablehnung der vorlage", "ablehnung in ausschussfassung")) for _, t in rows): return "rejected"
    return "settled" if any("erledigt" in t for _, t in rows) else "open"
print("laws by outcome:", dict(collections.Counter(outcome(steps[i]) for i in laws)))
papers = json.load(open(f"{data}/dip-vorgang-drucksachen-cache.json"))["vorgaenge"]
print("laws with a Gesetzesbeschluss:", sum(any(d["drucksachetyp"] == "Gesetzesbeschluss" for d in papers.get(i, {}).get("drucksachen", [])) for i in laws))
print("Drucksache texts cached:", len(json.load(gzip.open(f"{data}/dip-drucksache-text-cache.json.gz"))["texte"]))
PY
```

```bash
grep -c 'Status:\*\* verified' docs/source-errors.md; grep -c 'Status:\*\* candidate' docs/source-errors.md; grep -cE 'Status:\*\* (reported|corrected)' docs/source-errors.md
```

The probes used seed 20261227. Goal 1 drew 50 of the 23,292 decisions, in the order of the sorted report file names, with `random.sample`. Goal 2 drew 20 of the sorted ids of the 2,420 laws. Goal 3 drew one sitting per Wahlperiode from the catalog, sorted by number. The scripts were throwaway and are not in the repository, so the results of the probes cannot be rerun from here: the text search (12,190 of 13,596), the second reader (60,026 of 61,786), the parsers' counts and the matching of names.

The PDFs were downloaded on 2026-12-27 from `dserver.bundestag.de`, with the owner's approval, and are not committed: `btp/01/01156`, `btp/08/08114`, `btp/13/13232`, and under `brd/` `2016/0696-16`, `2017/0389-17`, `2019/0604-19`, `2020/0337-20`, `2020/0392-20`, `2020/0658-20`, `2022/0608-22`, `2022/0629-22`, `2022/0630-22`, `2023/0494-23` and `2024/0168-24`.

The 50 decisions of goal 1, as read:

| Read as | Decisions (sitting, page) |
|---|---|
| Voted on, every Fraktion's position stated (24) | 21/96 11852A, 18/3 184B, 20/57 6301B, 19/233 30027C, 18/243 25033B, 19/143 17940B, 19/52 5462A, 18/228 22888A, 21/42 4844A, 20/203 26215C, 19/236 30739A, 21/47 5471D, 19/221 27951B, 19/95 11381B, 19/101 12254B, 18/193 19275D, 20/135 17112B, 19/175 22023A, 19/58 6508A, 20/31 2834D, 18/44 3989A, 19/158 19658C, 19/214 26960A, 19/132 16517B |
| Voted on, one position not stated (1) | 21/10 759A |
| Agreed without a vote (25) | 18/199 19831A, 19/183 23003D, 19/166 20710B, 19/155 19241C, 21/37 4113D, 19/206 25948D, 19/36 3499B, 19/149 18614B, 18/24 1941D, 19/170 21222A, 19/124 15309B, 19/52 5493C, 20/103 12435A, 20/137 17446A, 20/169 21741A, 18/23 1753B, 19/229 29296D, 20/187 24218D, 18/128 12477D, 21/99 12342C, 19/158 19599D, 20/31 2788C, 19/224 28570A, 21/80 9617B, 20/188 24495B |
