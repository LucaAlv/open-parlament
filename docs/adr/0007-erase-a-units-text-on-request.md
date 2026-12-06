---
status: accepted
---

# Erase a unit's text on request

A withheld Rede (ADR 0005) keeps its text in `withheld_units`, and the export ships it. That meets a parser refusal, not an erasure request under Art. 17 or Art. 21 DSGVO. An `erase` entry in `scripts/reviewed_units.json` withholds a unit with reason `erased` and keeps no copy of its words: speaker, page and counts stay, text does not. Any unit can be erased: a Rede, a split part, a Zwischenfrage, a Kurzintervention or Erwiderung, a Frage or Antwort of a Befragung or Fragestunde, a written Rede, or a guest's Ansprache. One exception: a turn inside a Rede that is already withheld (a located refusal or a `withhold` entry) cannot be erased alone; its `nested:` key names no emitted unit and the entry stops as stale, so such a request erases the whole Rede for now (TODOS.md, "Text-free withholding (ADR 0007)", item (a)).

Decided by the owner on 2026-11-23 (release decision 7), amended 2026-11-28: build before the first `--publish`, without waiting for the Cyber Law Clinic's answer. Owner decisions of 2026-11-29: Beiträge are in scope, and counts stay public. The shape was settled in the eng review of 2026-11-28 (decisions D1 to D10 in [text-free-withholding.md](../plans/text-free-withholding.md)). If the clinic's answer changes the takedown process or the legal bases, this is adjusted then.

## The entry

- **Key.** The parser's own key: a `<rede>` id, a split part `ID…:n`, `nested:<rede>:<marker>`, an annex key (its id or `annex:<block>:<place>`), `fragestunde:<TOP index>:<sequence>` for a Fragestunde turn, or `N<n>` for a guest's Ansprache. A key built from positions (everything but a plain `<rede>` id) adds `text_sha256`, the first 16 hex of the SHA-256 of the unit's own text as the parser emits it. A mismatch stops the run and prints the new value. Two identical turns of one speaker share a hash; the hash, of public source text, is public in git.
- **Identity (D8).** `redner_id` is the unit's own identity: a Redner-ID, `dip:<n>` for a speaker bound by a DIP Personenkennung, or empty exactly when the unit has none (a guest, a question read out for an absent asker). A mismatch stops the run.
- **Reason.** Only `Lösch- oder Widerspruchsverlangen nach DSGVO, Az. <JJJJ>-<NNN>`. The file is public and the reason is exported, so it names the case by its register number and no one else. An `erase` and a `withhold` entry for one unit are refused.

## Where it happens (D6)

- A TOP `<rede>` or split part is erased where a `withhold` entry withholds, before same-asker Zwischenfragen merge, so its other speakers' turns keep one text-free record per marker. A unit a located refusal would withhold is erased in its place.
- A Beitrag `<rede>` (Kurzintervention, Erwiderung, Befragung turn, Ansprache) erased there is a Beitrag. Another speaker's turn inside it stays the Beitrag it is, stored unchanged; only the host's own record is erased. One whose inner turn no rule reads (it would withhold the whole `<rede>` with that turn's text) refuses and needs a decision of its own.
- `apply_erasures`, the parse's last step, erases the Beiträge outside TOP `<rede>` elements (nested, annex, Fragestunde, Ansprache), drops the text and paragraphs of every erased record and turn, and drops text and evidence of every diagnostic whose source or target is erased.

## Text moved out of the erased unit (D7)

No rule refuses an erasure today. The settled plan refused an entry whose unit a pass-1 rule had moved words out of (`merged_rede`, `merged_erwiderung`) until the target had an entry of its own, so that no copy of the erased owner's words would stay. The code review of 2026-11-29 found that both moves carry the target speaker's own words, never the erased owner's (owner approved: drop the refusal for both). Pass 1 builds `merged_rede` only when the segment's speaker is the previous Rede's speaker: it gives a resumed Rede's continuation back to that speaker. On 21/43 the resumed `<rede>` `ID214301700` is Brandner's, and its continuation segments are Frömming's, back in Frömming's `ID214301600`. It builds `merged_erwiderung` only when the segment's speaker is the Erwiderung's: it moves that speaker's reply printed inside a Kurzintervention into the Erwiderung (21/66 `ID216607300` → `ID216607400`). Refusing made the operator erase another person's unit unasked, or turn the request down.

So an erasure takes one entry. The target stays stored, unchanged, with the moved words of its own speaker. The erased unit's own words leave everywhere, and every diagnostic whose source or target is erased drops text and evidence. `merged_zwischenfrage` stays inside its own Rede. The refusal itself stays in the parser (`MOVED_OUT_TREATMENTS`, empty today) for a future rule that moves the source owner's own words: it then names the target, and cutting the segment out of the target stays rejected (it would change a stored unit, ADR 0005, "What stays the same"), as does erasing the target automatically (a second unit erased without a recorded decision).

No build check looks for repeated passages (D5): 3.17% of units share a 12-word window with another unit of their Sitzung, mostly greeting formulas. Instead the takedown case flow requires a search of the rebuilt export and site for the person's name and several passages. A future rule that copies text without a diagnostic is not caught by the build.

## Store, gate, export

- **An erased Rede** stays in `withheld_units` with reason `erased` and NULL text, its turns in `withheld_turns` with NULL text. It keeps `dip_person_id` for a speaker with no Redner-ID, and *Erste Reden* binds it through that identity, so an erased first Rede posts no false debut later (schema 18).
- **An erased Beitrag** goes to `withheld_contributions` (schema 18): kind, parser key, speaker, page and counts, text always NULL. `withheld_units` stays Reden only, so *Erste Reden*, coverage and completeness read it unchanged. An erased Beitrag counts nowhere and is not in the report's `withheld_rede_count`.
- **One query, two guards (D2).** `persist_store.erased_rows_with_text` reads all three tables, and `persist_store.erased_beitraege_also_counted` finds an erased Beitrag that is still stored as counted, in `speeches` or `contributions`; `persist_store.withheld_reden_also_counted` finds a withheld Rede, erased or not, that is still stored as a Rede or Beitrag of its sitting or holds a nested Beitrag. The store gate fails on any hit of the three, and the export refuses on any, because the export never runs the gate. The gate also passes an erased Rede without Redner-ID only when it carries `dip_person_id` or its entry names no identity.
- **The cut rule** counts an erased written Rede as printed, so an erasure never marks a whole Protokoll file cut.
- **The site** names an erased Rede's speaker and says its text is removed on request. It names an erased Beitrag's speaker and kind in its TOP, or in the sitting section for Beiträge without a TOP, and points at `withheld_contributions`; a stored turn whose containing Beitrag was erased links to that name and says the text is removed.

## Releases (D10)

The manifest lists every erased Beitrag (`withheld_beitraege`) beside the withheld Reden, and publish matches both lists to the exported rows. The changelog lists a key whose reason turned to or from `erased`, even when nothing was added or released, every erased Beitrag a release adds or releases, and every erased Rede it releases (withheld Reden it releases are listed for any reason). Newly withheld Reden, reason changes from or to `erased`, released erased Reden and added or released erased Beiträge count together against `WITHHELD_CAP`, once per Sitzung and key. Over the cap, each is named once, to be confirmed with `--confirm-withheld` (owner, 2026-11-29). A released Rede withheld for another reason does not count. The refusal names the keys no longer listed as erased on their own, because withdrawing an `erase` entry ships the text again: one now withheld as a Rede for another reason apart, since its text ships in `withheld_units` and must be read before it is confirmed, and every other one under a heading that names the causes below and what to check for each.

A key can also leave a list while the unit stays erased or ships nothing: it moved between `withheld_reden` and `withheld_beitraege` because the parser now reads the unit as the other (e.g. a `rede` Kind entry removed while the `erase` entry stays), a position-built key was renumbered, or the sitting left the export. `CHANGES.md` gives a key that left one list and is newly listed as erased in the other `jetzt als entfernter Beitrag geführt` (with the reason the Rede had) or `jetzt als entfernte Rede geführt`, beside the added line of the list it joined. Every other erased key that left its list reads `unter diesem Schlüssel nicht mehr als entfernt geführt`, which does not say the text is back. The cap and the changelog take one Sitzung and key in both lists for one unit. Two units would share it only if a position-built key were renumbered and an `erase` entry re-pointed at another unit under the old key; then the cap would count one unit where there are two. No entry is re-pointed silently: one for a position-built key carries its unit's `text_sha256`, and the build stops when that no longer matches. The owner checks that a re-pointed entry names the unit it should when writing it.

## Outside this decision

A published release does not change: an erasure removes the text in the next version. Restricting a Zenodo version, the test fixtures and git history, the private case register and the source XML cache `data/xml/` (the Bundestag's own public record) stay with the clinic's answer or are decided case by case (takedown draft, "Was fehlt").

## Considered Options

- **A `unit_kind` column on `withheld_units`** instead of a table for Beiträge: every reader of withheld Reden (*Erste Reden*, coverage, completeness, manifest, gate) would have had to filter on it, the flag ADR 0005 D2 rejected for `speeches`.
- **Naming a unit by its exported id**: a persist-time hash the parser never sees; Fragestunde turns have no Rede-ID and their sequence has moved before (export format 22).
- **A build check on repeated 12-word windows**: about one erasure in thirty would stop on a greeting formula, with no override.
- **Speaker and word count as the drift check**: a two-place shift onto another turn of the same speaker with equal length passes; the text fingerprint does not.
