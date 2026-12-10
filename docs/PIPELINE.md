# Pipeline

Run from the repository root. Python scripts are in `analysis/` and write to `analysis/out/`; shell scripts are in
`scripts/` and write spatial outputs to `analysis/out/spatial/`. Downloads are cached in `data/` (VRI) and
`data/cache/` (other spatial inputs).

Status column: **verified** = run in this repository and output compared with the published values;
**not yet run** = documented but not part of the end-to-end reproduction run.

## 1. Model parameters and calibration

| Step | Command | Output | Status |
|---|---|---|---|
| 1.1 | `scripts/fetch_data.sh` | `analysis/data/boudewyn2007/appendix2_table{3..7}.csv` | verified (checksums in DATA_SOURCES.md) |
| 1.2 | `python tools/parse_ung2008_table4.py <Ung 2008 PDF> > analysis/literature/ung2008_table4.csv` | Ung et al. (2008) Table 4 | verified |
| 1.3 | `scripts/fetch_faib_psp.sh` | `analysis/out/faib_psp/` | verified |
| 1.4 | `python analysis/psp_calibration.py` | `analysis/psp_calibration.csv`, `out/faib_psp/psp_calibration_summary.txt` | verified |
| 1.5 | `python analysis/branch_check.py` | `out/faib_psp/branch_check_summary.txt` | verified |
| 1.6 | `python -m pytest analysis/tests` | 37 tests | verified |

## 2. Harvested stands, 2010–2024

| Step | Command | Output | Status |
|---|---|---|---|
| 2.1 | `scripts/residue_year.sh YEAR=<Y>` for Y = 2010…2024 | `out/spatial/overlay/<Y>/pieces_<Y>.partNN.csv.gz` | verified |

Each year: consolidated cutblocks with harvest start year Y (WFS, paged), overlaid on VRI rank 1 of year Y−1 in 80
tiles; pieces aggregated by VRI polygon × 10 km cell. Older VRI releases use other layer names; the script detects
the rank-1 polygon layer and stops if the volume fields are missing.

## 3. Annual series and uncertainty

| Step | Command | Output | Status |
|---|---|---|---|
| 3.1 | `python analysis/series.py` | `out/series/series.csv`, `series_summary.txt` | verified |
| 3.2 | `python analysis/series_analysis.py` | `out/series/decomposition*`, `year_uncertainty*`, `year_totals.json` | verified |
| 3.3 | `python analysis/uncertainty.py` | `out/uncertainty/uncertainty.json`, `uncertainty_summary.txt` | verified |

## 4. Beetle and fire history; inventory-lag correction

| Step | Command | Output | Status |
|---|---|---|---|
| 4.1 | `scripts/disturb_years.sh FROM=2010 TO=2024` | `out/spatial/disturbance/disturb_<Y>.csv.gz` | verified |
| 4.2 | `python analysis/disturb_compare.py` | `out/series/disturb_compare.csv` | verified |
| 4.3 | `python analysis/vri_lag_correct.py` | `out/series/vri_lag_correct.csv` | verified |

## 5. Harvest Billing System records

To reproduce, step 5.2 alone is enough: every report used is listed by request number and served publicly.
To make new requests, reports are requested through the public HBS form (Mark Monthly Scaling History, report HBS3R441); each request is
e-mailed to the requester and served at `https://a100.gov.bc.ca/pub/hbs/ReportDelivery/<request>.pdf`. Requests are
paced (45 s apart, 2 min between districts).

| Step | Command | Output | Status |
|---|---|---|---|
| 5.1 | `scripts/hbs_rollout.sh <e-mail> "<code:District> ..."` with `ROLLOUT_KIND` = (unset) waste + normal 2022–23, `hog`, `span` (2019–21, 2024 normal + grind), `flows` | `out/hbs/pdf/<request>.pdf`, `rollout*_requests.csv` | verified |
| 5.2 | `python analysis/hbs_build.py` (downloads every report listed in `literature/hbs_requests.csv` from the public delivery URL, then parses) | `out/hbs/hbs_<District>.csv`, `hbs_hog.csv`, `hbs_span.csv` | verified (tables identical to the published ones; waste 9.8%) |
| 5.3 | `scripts/hbs_waste_blocks.sh` (runs `hbs_waste_ratios.py` on every district, `hbs_province.py`, and builds the block points of waste-billed marks) | `out/hbs/waste_ratios.csv`, `province_waste.csv`, `mark_blocks.csv.gz` | verified |
| 5.4 | `scripts/fetch_vri.sh 2015 2018 2022`; `scripts/extract_vri175.sh <year>` for each; `python analysis/hbs_hog_match.py` | `out/hbs/hog_marks.csv` | verified |
| 5.5 | `python analysis/hbs_hog_check.py`; `python analysis/hbs_hog_perm3.py` | `out/hbs/hog_check.csv`, `hog_perm3.csv` | verified |
| 5.6 | `ALL_YEARS=1 python analysis/hbs_hog_match.py`; `ALL_YEARS=1 python analysis/hbs_hog_life.py` | `out/hbs/hog_marks_all.csv`, `hog_life_all.csv` | verified |
| 5.7 | `scripts/mark_block_points.sh out/hbs/ften_hog.gpkg out/hbs/mark_blocks_hog.csv.gz`; `scripts/disturb_points.sh IN=analysis/out/hbs/mark_blocks.csv.gz` and `IN=analysis/out/hbs/mark_blocks_hog.csv.gz` | `out/spatial/disturb_points/*_disturb.csv.gz` | verified |
| 5.8 | `ALL_YEARS=1 python analysis/hbs_salvage_class.py`; `python analysis/hbs_dead_residue.py`; `python analysis/hbs_hog_spread.py out/hbs/hog_life.csv out/hbs/hog_check.csv` | `out/hbs/salvage_class_all*`, `dead_residue_summary.txt` | verified |

## 6. Pile burning from satellite detections

| Step | Command | Output | Status |
|---|---|---|---|
| 6.1 | `scripts/pile_burns.sh FROM=2012 TO=2023` | `out/spatial/pile_burns/after/` | verified |
| 6.2 | `scripts/pile_burns.sh FROM=2015 TO=2023 CONTROL=1` | `out/spatial/pile_burns/control/` | verified |

## 7. Comparisons with other estimates

| Step | Command | Output | Status |
|---|---|---|---|
| 7.1 | `scripts/fetch_vri.sh 2022`; `scripts/extract_vri175.sh 2022`; for each TSA: `scripts/vri_overlay.sh <TSA name> 2023 data/vri/VEG_COMP_LYR_R1_POLY_2022.gdb.zip analysis/out/<tsa dir>` (dirs as in `collect_validation.py`); `python analysis/collect_validation.py` | `out/validation_summary.csv` | not yet run in this repository |
| 7.2 | `scripts/fetch_barrette.sh`; `python analysis/normalized_compare.py` | `out/normalized/normalized_table.csv` | verified locally (BC 42.8 vs Barrette 49.0 odt/ha; published 48.9) |

## 8. Figures

`python analysis/figures/make_paper_figures.py` → `analysis/out/figures/fig01…fig08 .png/.pdf`. Status: verified for Figures 1 and 3–8; Figure 2 needs step 7.
