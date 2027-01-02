# Votes on person pages are not always newest first

Some people have several source records. Their votes are sorted within each record and then joined, so the list on the page is out of order. This affects about half of the person pages.

**Where.** `collect_abgeordnete` in `scripts/member_rows.py`: `merged_votes` is not sorted after the join, `merged_speeches` is. The tests are in `tests/test_abgeordnete_identity.py`; `test_speaker_and_vote_member_merge_with_vote_tally` already joins two records.

**Done when**
- a person with two records whose votes alternate by date gets one list, newest first;
- votes without a date come last, and votes of one day keep a fixed order;
- the tally is unchanged.

**Setup.** Python 3.11 or newer, no packages, no key and no data download. `python3 -m unittest discover -s tests` runs the tests. Please write the failing test first. See [CONTRIBUTING.md](https://github.com/LucaAlv/open-parlament/blob/main/CONTRIBUTING.md).
