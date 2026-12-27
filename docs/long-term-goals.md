# Long-term goals

Written 2026-12-27, measured on the reference store of 2026-12-25 (v0.49.53.0). The roadmap in `TODOS.md` says what comes next. This file says where it leads, over ten years. It changes nothing in stage 1 of the roadmap: the first data release keeps its order and waits for none of this.

**The vision:** anyone can follow any Bundestag decision since 1949, from the first sentence spoken about it to the paragraph of law it changed, and check every step.

The targets are set higher than looks realistic, on purpose. Each one was tested with a small probe that tried to prove it impossible. Where the probe hit a wall, the wall is written down as the ceiling.

| Goal | Today | Target | Probe |
|---|---|---|---|
| 1. Every decision | 742 namentliche Abstimmungen of about 22,200 decisions (3%) | all of them, with each Fraktion's position wherever the chair states it | done: holds |
| 2. Every law, down to the paragraph | 0 of 2,420 Gesetzgebungsvorgänge with an outcome in the store | all, then the exact paragraphs each law changed | done: holds for the amending paragraph, not tested for the sentence in force |
| 3. Every sitting since 1949 | 813 of 4,696 (17%) | all 4,696, with links as well as text | done: speakers and Drucksachen hold in three sittings; links before 1976 are the wall |
| 4. More reliable than the source | 26 verified source errors, 0 reported; no published error rate | every error reported and corrected; under 1 wrong row in 10,000 | done: far off, and one method cannot get there |
| 5. The standard reference | 0 releases, 0 citations | 100 peer-reviewed papers and one Drucksache that cites the dataset | done: rare, not impossible |

## What must never break

- No guessed link is presented as fact. A link carries how it was made, or it is left out.
- Every row leads to its official source.
- All Fraktionen are treated alike.
- One person can run it.

A goal that can only be reached by breaking one of these is not reached.

## Goal 1: every decision

**Today.** The cached DIP records hold 23,292 decisions. DIP books some of them under several Vorgänge; counted once each, they are 22,205. The table `votes` holds the 742 namentliche Abstimmungen. The rest is in no table.

**Probe.** 50 decisions were drawn at random and read in the Protokoll XML.
- 25 were agreed without a vote, mostly Überweisungen ("Sie sind damit einverstanden"). They have no positions to record.
- 25 were voted on. In 24 the chair's words give the position of every Fraktion. In 1 (21/10, the Federführung for Drucksache 21/322) the side of Die Linke is not said.
- A rough text search over all 12,732 decisions that are neither an Überweisung nor a vote with a recorded kind finds words naming a group in 11,526 (90.5%). It finds no passage for 1,016. The search is an upper estimate: it can pick up the vote next to the right one.

**Ceiling.** 24 of 25 means at least 82% with 95% confidence, so some positions will stay unknown. A show of hands never says how a single MdB voted. "Die Koalition" and "die Opposition" need a dated table of who they were.

| | Milestone |
|---|---|
| 1 year | All decisions of WP 18 to 21 in the release, with their result. Positions for 80% of those put to a vote, with an error rate from a hand-read sample |
| 3 years | Positions for 95% of those where the chair states them |
| 10 years | The same for every sitting goal 3 has reached |

**First step:** "Gesetzesvorhaben: decisions and committees into the store" (TODOS.md, P2, effort M). Its point 2 describes the parser for the chair's words.

## Goal 2: every law, down to the paragraph

**Today.** The store holds 2,420 Gesetzgebungsvorgänge, 1,501 of them with at least one linked Rede and 256 with a namentliche Abstimmung. It has no column for how a law ended, when it was promulgated or what it changed.

**Probe, first half: the outcome.** The cached decisions already tell it for 2,040 of the 2,420 (84%): 1,674 adopted by the Bundestag, 284 rejected, 82 declared settled. The other 380 have no final decision in the cached records. Promulgation needs DIP's fields `verkuendung` and `inkrafttreten`, which are not cached.

**Probe, second half: the paragraphs.** The Bundesrat prints each adopted law as "Gesetzesbeschluss des Deutschen Bundestages", and the cached lists name that Drucksache for 1,410 of the 2,420. In a random sample of 20 laws, 15 were adopted and 11 of those have one. All 11 were read by a throwaway parser of 40 lines.
- **6 print the whole law.** In the two read in full by hand, the parser named every change: 13 of 13 in the Geldwäschegesetz (494/23) and 25 of 25 in the Energiewirtschaftsgesetz (168/24). In three larger ones (630/22, 629/22, 392/20) it named 204 paragraphs. All stand in ascending order within their article, as the laws print them. In 629/22, seven articles where its count differs from the law's own numbering were read, and no paragraph was wrong or missing. The others were not read. The sixth (389/17) has a PDF whose text comes out as wrong letters. Shifting each letter by two makes most of it readable.
- **3 say only "unverändert angenommen"** and name the bill whose text became law. **2 print only the changes to the bill** (604/19, 337/20). For these five the bill has to be read too, which was not tried.
- **One wrong quotation mark hid the rest of a law.** In 337/20 the official print closes a quote with the wrong sign, and the parser lost everything after it without an error. A real one has to refuse such a text.

**Not tested:** which sentence of the law in force today comes from which change. That needs the consolidated text, version by version.

**Ceiling.**
- DIP documents proceedings only from WP 8 on, from 14 December 1976 ([Bundestag](https://www.bundestag.de/dokumente/parlamentsdokumentation)).
- Sentences older than the Bundestag, such as much of the BGB, have no debate to link to.
- A debate is about a bill, not about one of its paragraphs. The link can say "debated in", never "this sentence was debated".

**Others.** [BundesGit](https://stefanwehrmeyer.com/blog/2012/08/07/bundesgit/) put federal law into Git in 2012. [C-DBR](https://zenodo.org/records/18136147) publishes snapshots of the law text. No open dataset was found that links the text to debate and vote; this rests on one search.

| | Milestone |
|---|---|
| 1 year | Outcome, originator, promulgation and date of entry into force for all 2,420 |
| 3 years | The changed paragraphs of all 1,674 laws adopted in WP 18 to 21, and of every new one, with a measured error rate |
| 10 years | For any sentence of federal law changed since December 1976: who proposed it, where it was debated, how it was voted on |

**First step:** the same TODOS entry as goal 1, its point 1.

## Goal 3: every sitting since 1949

**Today.** 813 of the 4,696 sittings in the DIP catalog. The 3,879 sittings of WP 1 to 17 have no structured XML, only PDF and text.

**Probe.** One sitting each of WP 1, 8 and 13 was drawn at random and its PDF read by a throwaway parser of 50 lines. All three PDFs contain text. The table of contents of each protocol names speakers with their page, so it can check the parser.

| | 01/156 (1951-07-05) | 08/114 (1978-11-09) | 13/232 (1998-04-29) |
|---|---:|---:|---:|
| Speaker entries read from the table of contents | 43 | 48 | 69 |
| Found by the parser on the page named there | 40 | 46 | 69 |
| Different names of MdBs in the text | 40 | 50 | 50 |
| Of these, matching exactly one member of that Wahlperiode | 37 | 50 | 48 |
| Drucksachen in the table of contents, and found in the text | 24, 19 | 34, 34 | 13, 13 |

- That is 155 of 160. Two more were found on another page than the table of contents gives, Euler on 6226 instead of 6221 and Laermann on 8892 instead of 8886. The parser missed three: a name misread by the text recognition ("Bieiß" for Bleiß), one that begins with "von", and one next to damaged text.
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

**Probe.** A second reader of 40 lines, which shares no code with the pipeline, compared all 61,786 Reden with the XML in about 4 seconds.
- It confirmed speaker, opening and closing words of 60,026 (97.2%). Of the other 1,760, 1,571 differ in the opening or closing words. 20 of those were drawn at random and read, and all 20 are right: the chair interrupts between the words compared. The rest are 98 with another Redner-ID than the XML prints and 91 without a `<rede>` of their own. Those were not read.
- **It would have missed the largest known error.** Until 2026-12-25, 1,228 Reden stood under the wrong Tagesordnungspunkt, because the XML files them there (E25). That is 199 in 10,000, from one kind of error alone.

**Ceiling.** Showing fewer than 1 wrong row in 10,000 with 95% confidence takes about 30,000 random checks without a single error. One person cannot read that many. It needs a second witness for each kind of error that does not depend on the XML: the Inhaltsverzeichnis, DIP, the PDF or CPP-BT. Where none exists, the honest result is the weaker bound that the checks support. Whether the Bundestag corrects a reported error is not in this project's hands.

| | Milestone |
|---|---|
| 1 year | All verified errors reported. A published error rate for speaker, Tagesordnungspunkt and vote link, each under 1 in 1,000 (about 3,000 checks each) |
| 3 years | A second witness for every kind of link. The first source errors corrected by the Bundestag |
| 10 years | Under 1 in 10,000 for every kind of link |

**First step:** send the 26 verified errors. `docs/source-errors.md` names the address, and only the owner sends. No TODOS entry covers the sending yet.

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
- In the 61,786 stored Reden, 7 mention abgeordnetenwatch and 7 FragDenStaat. None mentions Open Discourse, OffenesParlament, GermaParl or Zenodo. Drucksachen were not searched, because only 106 of their texts are cached.

**Ceiling.** Others decide this. The project controls whether the dataset can be cited, is current, and answers something no other does. That is the link, goals 1 and 2.

| | Milestone |
|---|---|
| 1 year | The first stable release with a DOI, and 3 published works by others that use it |
| 3 years | 20 peer-reviewed papers |
| 10 years | 100, and one Drucksache |

**First step:** stage 1 of the roadmap, up to the first `--publish`.

## For the owner to settle

These goals contradict or strain something already written. Nothing has been changed there.

1. **WP 1 to 17 (goal 3).** `docs/research/bundestag-corpora-landscape-2026-11.md`, "What this means", point 5, says not to chase them. Its reason holds for the text, which CPP-BT and GermaParl already offer. It does not cover the links, which no open dataset was found to offer.
2. **The text of the laws (goal 2).** Decision Q12 (`docs/plans/v1-scope-review.md`) allows no new third-party data. The law text is official, but it is a new source. Does Q12 cover it?
3. **Priority of the decisions entry (goals 1 and 2).** It is P2 with no fixed place. Recommended: the first work after the first data release, because two goals start with it.

## How to reproduce the figures

The first command needs only the reference store. Set `DATA` to its `data/` directory.

```bash
DATA=.context/site/data python3 - <<'PY'
import collections, glob, json, os, sqlite3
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
for name in ("abgeordnetenwatch", "FragDenStaat", "Open Discourse", "OffenesParlament", "GermaParl", "Zenodo"):
    print("Reden that mention", name, one(f"SELECT count(*) FROM speeches WHERE text LIKE '%{name}%'"))

catalog = json.load(open(f"{data}/plenarprotokoll-catalog.json"))["protocols"]
per_wp = collections.Counter(int(p["wahlperiode"]) for p in catalog)
print("catalog:", len(catalog), "| WP 1-7:", sum(per_wp[w] for w in range(1, 8)),
      "| WP 8-17:", sum(per_wp[w] for w in range(8, 18)), "| WP 17:", per_wp[17])

laws = {row[0] for row in db.execute(f"SELECT id FROM proceedings WHERE {law}")}
total, distinct, steps = 0, set(), collections.defaultdict(list)
for path in glob.glob(f"{data}/plenarprotokoll-[12][0-9]-*.json"):
    for position in (json.load(open(path)).get("api_records") or {}).get("vorgangspositionen") or []:
        for d in position.get("beschlussfassung") or []:
            total += 1
            distinct.add((path, *(d.get(k) for k in ("seite", "beschlusstenor", "dokumentnummer", "abstimm_ergebnis_bemerkung"))))
            steps[str(position.get("vorgang_id"))].append((position.get("vorgangsposition") or "", d.get("beschlusstenor") or ""))
print("decisions:", total, "| counted once each:", len(distinct))
def outcome(rows):
    if any(t.startswith("Annahme") for step, t in rows if step.startswith("3. Beratung") or "Schlussabstimmung" in step): return "adopted"
    if any(t.startswith("Ablehnung der Vorlage") for _, t in rows): return "rejected"
    return "settled" if any("erledigt" in t for _, t in rows) else "open"
print("laws by outcome:", dict(collections.Counter(outcome(steps[i]) for i in laws)))
PY
```

```bash
grep -c 'Status:\*\* verified' docs/source-errors.md; grep -c 'Status:\*\* candidate' docs/source-errors.md; grep -cE 'Status:\*\* (reported|corrected)' docs/source-errors.md
```

The probes used seed 20261227. Goal 1 drew 50 of the 23,292 decisions, in the order of the sorted report file names, with `random.sample`. Goal 2 drew 20 of the sorted ids of the 2,420 laws. Goal 3 drew one sitting per Wahlperiode from the catalog, sorted by number. The scripts were throwaway and are not in the repository.

The PDFs were downloaded on 2026-12-27 from `dserver.bundestag.de`, with the owner's approval, and are not committed: `btp/01/01156`, `btp/08/08114`, `btp/13/13232`, and under `brd/` `2016/0696-16`, `2017/0389-17`, `2019/0604-19`, `2020/0337-20`, `2020/0392-20`, `2020/0658-20`, `2022/0608-22`, `2022/0629-22`, `2022/0630-22`, `2023/0494-23` and `2024/0168-24`.

The 50 decisions of goal 1, as read:

| Read as | Decisions (sitting, page) |
|---|---|
| Voted on, every Fraktion's position stated (24) | 21/96 11852A, 18/3 184B, 20/57 6301B, 19/233 30027C, 18/243 25033B, 19/143 17940B, 19/52 5462A, 18/228 22888A, 21/42 4844A, 20/203 26215C, 19/236 30739A, 21/47 5471D, 19/221 27951B, 19/95 11381B, 19/101 12254B, 18/193 19275D, 20/135 17112B, 19/175 22023A, 19/58 6508A, 20/31 2834D, 18/44 3989A, 19/158 19658C, 19/214 26960A, 19/132 16517B |
| Voted on, one position not stated (1) | 21/10 759A |
| Agreed without a vote (25) | 18/199 19831A, 19/183 23003D, 19/166 20710B, 19/155 19241C, 21/37 4113D, 19/206 25948D, 19/36 3499B, 19/149 18614B, 18/24 1941D, 19/170 21222A, 19/124 15309B, 19/52 5493C, 20/103 12435A, 20/137 17446A, 20/169 21741A, 18/23 1753B, 19/229 29296D, 20/187 24218D, 18/128 12477D, 21/99 12342C, 19/158 19599D, 20/31 2788C, 19/224 28570A, 21/80 9617B, 20/188 24495B |
