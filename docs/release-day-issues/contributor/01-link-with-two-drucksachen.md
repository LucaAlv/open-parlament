# One link that names two Drucksachen gives both the same address

Some Protokolle put two document numbers into one link, for example `<a href="https://dserver.bundestag.de/btd/21/010/2101064.pdf">21/1064 und 21/1061</a>`. We store that address for both numbers, so the link for 21/1061 opens 21/1064. This happens in 21/24, 21/25 and 20/176.

**Where.** `extract_drucksachen` in `scripts/validate_dip_protocol.py`. The tests are in `tests/test_validate_dip_protocol.py`, next to `test_extract_drucksachen_ignores_external_urls_that_look_like_numbers`.

**Done when**
- in a link that names several numbers, only the number the file name stands for keeps the address (`/btd/21/010/2101064.pdf` is 21/1064), and the others get `url: None`;
- a link with one number behaves as before;
- a test covers an address that matches none of the numbers.

The maintainer rebuilds the data afterwards and reports what changed.

**Setup.** Python 3.11 or newer, no packages, no key and no data download. `python3 -m unittest discover -s tests` runs the tests. Please write the failing test first. See [CONTRIBUTING.md](https://github.com/LucaAlv/open-parlament/blob/main/CONTRIBUTING.md).
