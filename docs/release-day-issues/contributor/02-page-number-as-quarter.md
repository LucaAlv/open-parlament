# A page number is stored as the quarter of a page

Protokolle divide a page into the quarters A to D. For 18/45, Tagesordnungspunkt 1, `agenda_items.page_end_quadrant` holds "4038" instead, which is a page number.

**Where.** Most likely `parse_toc` in `scripts/validate_dip_protocol.py`, where `quadrant` is read. `tests/test_reden_outside_tops.py` shows how a test calls `parse_toc`.

**Done when**
- a quarter other than A, B, C or D is read as `None`, and the page is kept;
- A to D behave as before;
- the description of the column in `scripts/data_dictionary.json` no longer names the exception.

The maintainer rebuilds the data afterwards and checks that the value is gone.

**Setup.** Python 3.11 or newer, no packages, no key and no data download. `python3 -m unittest discover -s tests` runs the tests. Please write the failing test first. See [CONTRIBUTING.md](https://github.com/LucaAlv/open-parlament/blob/main/CONTRIBUTING.md).
