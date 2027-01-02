# Three error messages link to README sections that do not exist

`scripts/build_site.py` names `README.md#operator-controls` (twice) and `README.md#developer-output`. The README has neither heading. Both subjects are in section 5, "Public presentation and operator controls".

**Done when**
- a new test collects every `README.md#…` in `scripts/*.py` and finds a heading for each;
- the three messages point to the right section.

**Setup.** Python 3.11 or newer, no packages, no key and no data download. `python3 -m unittest discover -s tests` runs the tests. Please write the failing test first. See [CONTRIBUTING.md](https://github.com/LucaAlv/open-parlament/blob/main/CONTRIBUTING.md).
