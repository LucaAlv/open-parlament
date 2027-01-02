# Recipe tables on the Daten page are cut off on paper

Printed on A4, the Daten page keeps two columns and clips the tables of the recipes, so some lose their percentage columns.

**Where.** `_daten_page_styles` in `scripts/render/pages/daten.py`, the `@media print` block. To get a page to print: `mkdir -p /tmp/daten && python3 tests/test_daten_page.py --browser-fixture /tmp/daten/recipes.html` also writes `daten.html` beside it. The tests are in the same file, next to `test_print_media_block_present`.

**Done when**
- every column of every recipe table is on the paper in an A4 portrait preview;
- the layout on screen is unchanged;
- a test reads the new rules from the print block.

**Setup.** Python 3.11 or newer, no packages, no key and no data download. `python3 -m unittest discover -s tests` runs the tests. Please write the failing test first. See [CONTRIBUTING.md](https://github.com/LucaAlv/open-parlament/blob/main/CONTRIBUTING.md).
