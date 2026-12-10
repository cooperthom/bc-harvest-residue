# Expected results

A full reproduction should match these values to the precision shown. Small differences are expected where a
source has been updated since November 2026 (consolidated cutblocks, HBS, FIRMS).

| Quantity | Value | Script / output |
|---|---|---|
| Gross residue, 2023 | 7.56 Mt (0.193 odt/m³ harvested) | `uncertainty.py`, `series.py` |
| Modelled recoverable, 2023 | 2.88 Mt; 90% interval 2.14–3.76 | `uncertainty.py` |
| Sobol total indices, recoverable | branch equations 0.40, roadside recovery 0.36, inventory volume 0.21, stem equations 0.04 | `uncertainty.py` |
| Uncalibrated small-tree case, 2023 | 3.43 Mt recoverable | `uncertainty.py` |
| Plots: compared / calibrated | 6,681 / 6,320 | `psp_calibration.py` |
| Branch check (Ung et al. 2008), all plots | branches 0.96× | `branch_check.py` |
| Recoverable 2010–2023 | 4.89, 5.52, 5.36, 5.86, 5.41, 5.61, 5.36, 5.11, 5.30, 4.25, 4.02, 4.08, 3.74, 2.88 Mt (2010–11 corrected) | `series.py`, `vri_lag_correct.py` |
| Elasticity to harvest, 2010–2023 | 1.08 (SE 0.02); 0.58 (SE 0.11) if dead volume carries no residue | `vri_lag_correct.py` |
| 2016→2023 change, recoverable | −46.3% (90% −47.2% to −45.5%) | `series_analysis.py` |
| Inventory-lag fit | dead share = 0.018 + 0.456 × beetle-hit share | `vri_lag_correct.py` |
| Beetle-hit share of cut area | 59% (2010–2013) → 3.5% (2023) | `disturb_compare.py` |
| FPInterface per ha, 7 TSAs | −9% to +15% (median −1%) | `collect_validation.py` |
| Bush grind / modelled recoverable, 2019–2024 | 85% pooled, 394 marks (390 in the published analysis) | `hbs_hog_life.py` (ALL_YEARS=1) |
| Billed waste / billed harvest, 2022–2023 | 9.8% | `hbs_province.py` |
| Grind by class (clean, beetle, fire) | 87%, 84%, 86% | `hbs_salvage_class.py` |
| θ (share of dead volume leaving no residue) | −1.11 (90% −2.37 to −0.21) | `hbs_dead_residue.py` |
| Cut area with a pile-burn detection | 46–52% (2012–2017 cohorts), 34–36% (2020–2022); control 2–6% | `scripts/pile_burns.sh` |

Notes on this repository version: the small-tree calibration and branch check read the Ung et al. (2008)
parameters rebuilt from the paper (`tools/parse_ung2008_table4.py`) and use each BC species' own equation
(including Pacific silver fir, Sitka spruce and western redcedar). This moves the coastal calibration factors by
1–3% against the values used for the published figures; the 2023 totals are unchanged at the precision above (gross
7.56 Mt, recoverable 2.88 Mt; 2016 gross 14.06 Mt against 14.07 published). Branch check, coast foliage: 0.97 here
against 1.01 published.

Billing tables: in the published analysis the Cascades 2022–2023 reports were stored under a different file name and
were skipped when 2022–2023 normal billing was gathered for the grind comparison, so four Cascades marks had no
billed volume. Here all districts are built the same way (`hbs_build.py`): 394 marks instead of 390, pooled ratio
unchanged at 85% (median 92% against 91%). Billed waste is unchanged (7.65 / 78.14 Mm³ = 9.8%).

## Reproduction from a clean clone (2026-12-08)

Run on a 72-core Linux server from commit d9f19c0 with `environment.yml` (GDAL 3.13.3), stages 1–9 of
`docs/PIPELINE.md`, then the FPInterface and national-map comparisons (step 7). Reproduced values:

| Quantity | Reproduced | Published |
|---|---|---|
| 2023 gross / recoverable | 7.56 / 2.88 Mt | 7.56 / 2.88 Mt |
| 2023 recoverable, 90% interval | 2.14–3.75 Mt | 2.14–3.76 Mt |
| Sobol total: branches, recovery, inventory, stem | 0.40, 0.36, 0.21, 0.04 | 0.40, 0.36, 0.21, 0.04 |
| Uncalibrated small-tree case | 3.43 Mt | 3.43 Mt |
| Recoverable 2010–2023 | equal within 0.01 Mt every year | |
| Elasticity (2010–11 corrected) | 1.08 (SE 0.02); 0.58 | 1.08; 0.58 |
| Grind, all marks 2019–2024 | 85% (394 marks) | 85% (390) |
| θ | −1.14 (90% −2.33 to −0.21) | −1.11 (−2.37 to −0.21) |
| Grind by class clean / beetle / fire | 87% / 84% / 85% | 87% / 84% / 86% |
| Waste by class clean / beetle / fire | 8.3% / 11.5% / 8.4% | 8.2% / 11.5% / 7.7% |
| Small-tree model/observed, all plots | 1.77 | 1.75 |
| FPInterface per ha, 7 TSAs | −9% to +14% (coastal TSAs 0.3–0.5 odt/ha lower) | −9% to +15% |
| Branches + foliage, BC area-weighted | 42.8 vs Barrette 49.0, Mansuy 39.4 odt/ha | 42.8 vs 48.9, 39.4 |
| Figures | all eight made | — |

Run times: overlays 2010–2024 about 8.5 h (one year at a time, 32 threads); billing match with VRI downloads
about 4.5 h; pile burns about 3 h; other stages under 1 h each.
