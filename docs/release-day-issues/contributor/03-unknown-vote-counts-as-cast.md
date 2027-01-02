# Recipe r17 would count an unknown vote as a cast vote

The recipe `r17-beteiligung-sitzungen` counts every value other than `absent` as a cast vote. The store may also hold `unknown`, for a blank entry in the source. No published row is affected today, because no vote is `unknown`, but the first one would raise the participation.

**Where.** `scripts/data_recipes.py`, the expression `MAX(vm.vote <> 'absent')`. The tests are in `tests/test_praesenz_export.py`.

**Done when** a member with only `unknown` votes counts in `mitglieder` and not in `mit_stimme`, and the present tests pass unchanged.

**Setup.** Python 3.11 or newer, no packages, no key and no data download. `python3 -m unittest discover -s tests` runs the tests. Please write the failing test first. See [CONTRIBUTING.md](https://github.com/LucaAlv/open-parlament/blob/main/CONTRIBUTING.md).
