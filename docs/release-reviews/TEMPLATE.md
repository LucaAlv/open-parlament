# Release review: data-<version>

Copy this file to `<version>.md` and fill it in while running `docs/release-review.md`. Leave no step empty: write "not run" and why.

- **Reviewed by:**
- **Date:**
- **Verdict:** stable / not stable

## Inputs

| Input | Version or path | SHA-256 |
|---|---|---|
| Candidate release directory (`SHA256SUMS` checked) | | |
| Store gate receipt (all checks passed; `store_sha256` and `commit` are the candidate's) | | |
| Last stable release (none for the first) | | |
| Source XML directory, number of files | | |
| CPP-BT speech metadata (version, Zenodo record) | | |

## 1. Coverage per year

- Exclusions and their Grund:
- Years whose sittings fell or whose withheld share rose, each explained:
- Sittings per Wahlperiode, ours against CPP-BT's:

## 2. Figures moved since the last stable

- `compare_store_values.py --cohort shared`:
- `compare_store_values.py --cohort all`:
- Every moved value and the correction or rule change that names it:

## 3. Spot checks against the protocols

- Seed and the five sittings drawn:
- Reden checked (Redner, Fraktion, TOP, opening and closing sentence):
- Withheld Reden checked:
- Named votes checked:
- Sittings that changed status since the last stable:

## 4. Comparison with CPP-BT, per sitting

- Command and exit code:
- Not compared, beside the last stable's (`surname_not_compared`, `fraktion_not_compared`, `redner_id_not_compared_*`), and the reason for each count that rose:
- Redner-ID agreement (`redner_id_agree`, `redner_id_differ`, `redner_id_differ_theirs_10000` of `redner_id_compared`):
- `ids_only_ours`:
- Ids only CPP-BT has, by class, and those read by hand:
- Surname and Fraktion differences not in `scripts/cpp_bt_known_differences.tsv`:
- The 20 largest ratio rows, each read:

## 5. Claims

- "Vergleich" table of DATA.md: date checked, and each cell that changed:
- Figures under "Verknüpfung über die Kennungen des Bundestages" against step 4's output:
- Licence section and the roll-call question:

## 6. Verdict

Findings:

| Finding | Fixed in release |
|---|---|

Stable or not, and why. If stable: the tag `stable-<version>` and, once it exists, the Zenodo DOI.
