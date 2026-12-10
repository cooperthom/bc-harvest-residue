# Methods

## 1. Stands harvested

For harvest year Y, cutblocks with `HARVEST_START_YEAR_CALENDAR = Y` (consolidated cutblocks) are intersected with the
VRI rank-1 layer released for year Y−1, so each piece carries the stand as inventoried before harvest. Pieces are
kept if `BCLCS_LEVEL_2 = 'T'` (treed) and live volume ≥ 20 m³/ha.

- Volume: VRI live stand volume at 12.5 cm utilisation (net); in coastal BEC zones (CWH, CDF, MH) the 17.5 cm
  volume, matching the coastal fits of the biomass model.
- Ecozone (for model parameters): CWH, CDF, MH → 13 (Pacific Maritime); SWB → 12; BWBS → 9, or 4 north-east of
  x = 1,000,000 m and y = 1,450,000 m (BC Albers); other zones → 14 (Montane Cordillera).
- Species mix: the six VRI species codes and percentages, mapped to the model's genus and species codes.
- Start-year blocks hold 53–77% of each year's harvest volume; residue per m³ from them is applied to the actual
  harvest (Environmental Reporting BC). If the unmapped volume resembles the previous year's blocks, residue per m³
  changes by less than 1%.

## 2. Volume to biomass

Boudewyn et al. (2007), NFI "current version" parameter tables, per species at the stand's volume V (m³/ha):

- merchantable stem wood b_m = a·V^b (table 3);
- non-merchantable trees b_nm = b_m × max(1, min(k + a·b_m^b, cap)) (table 4);
- saplings b_s = b_nm × factor (table 5);
- total = b_s / p_stemwood, with bark, branch and foliage shares from the multinomial logit in ln(V + 5)
  (table 6), held at the end values outside the fitted volume range (table 7).

Stand values are the share-weighted means over the species mix.

## 3. Residue components (odt per m³ of merchantable volume)

- Tops and stumps of merchantable trees: shares of b_m from FAIB plot volumes. Stump: 30 cm cylinder at
  1.15 × DBH × DIB/DOB (0.9), inside bark; stump bark added once. Top: whole-stem minus merchantable minus stump.
- Small (non-merchantable) trees: (b_nm − b_m) × calibration factor.
- Saplings, bark on residue parts, branches. Foliage is computed but excluded from residue.
- Gross woody residue = tops and stumps + small trees + saplings + bark on residue parts + branches; foliage and
  merchantable waste are reported separately.
- Modelled recoverable = (gross − stumps) × 0.575 (in-block to roadside) × 0.725 (roadside recovery). The two
  factors are mid-points of FPInterface ranges (0.56–0.59; 0.60 in 2023 runs to 0.85 in 2012–2021 runs).

## 4. Small-tree calibration

FAIB permanent sample plots, latest visit, live trees, plots with every live tree measured for height, net
merchantable volume ≥ 50 m³/ha. Observed stem wood of non-merchantable trees from Ung et al. (2008) Table 4
(DBH and height). 6,681 plots compared with the model; the 6,320 with tag limit ≤ 4 cm set the factors, by region
(coast, interior) × net volume class (50–150, 150–250, 250–400, ≥ 400 m³/ha), interpolated linearly between class
median volumes and clamped beyond the end classes.

## 5. Uncertainty

Component totals for 2023 are computed once; each uncertain input scales them. Monte Carlo n = 20,000 for the 90%
interval; Sobol first-order and total indices with Saltelli sampling and Jansen estimators (N = 16,384).

| Input | Distribution |
|---|---|
| Stem equation error | normal, CV 8% (Paré et al. 2013) |
| Branch equation error | normal, CV 18% (Paré et al. 2013) |
| Small-tree calibration | normal, SD 5.6% (25 km cluster bootstrap of plots) |
| Stump DIB/DOB | uniform 0.85–0.95 |
| In-block to roadside share | uniform 0.56–0.59 |
| Roadside recovery | uniform 0.60–0.85 |
| Inventory volume bias | lognormal SD 10% (wide case 23%); residue scales with bias^−0.77 |

One-way adjustments (reported separately): smaller top diameter (−9%), aged slash (−10%), extra retention (0–20%),
salvaged dead volume carrying no residue.

Annual bands use the same draws in every year, so shared errors cancel in year-to-year changes (assumes the same
inventory bias each year).

## 6. Annual series and decomposition

Elasticity of residue to harvest: OLS slope of ln(gross residue) on ln(harvest), 2010–2023. Decomposition of the
change in residue per m³ into stand mix and within-stratum rate over strata of region × volume class × pine lead,
with midpoint weights.

## 7. Inventory-lag correction (2010–2011)

Beetle exposure: share of cut area with moderate or worse mountain pine beetle attack (aerial overview survey, IBM,
severity M/S/V) in the 12 years before harvest, from polygons rasterized at 200 m and sampled at each block's interior
point. Across 10 km cells in 2012–2013, dead share = 0.018 + 0.456 × beetle-hit share (volume-weighted, 2,808
cell-years). In 2010–2011 cells with recorded dead share below the fitted value, volume is moved from live to dead
and the model is rerun on the reduced live volume.

## 8. Billing records

Hogged tree material (bush grind), billed volume (m³) × 0.40 odt/m³, compared with modelled recoverable residue per
m³ of live volume × billed normal volume, by timber mark; marks linked to FTEN blocks and to the pre-harvest VRI
(2015, 2018 or 2022 release by harvest start year). Pooled ratio = Σ grind / Σ modelled recoverable; intervals by
bootstrap over marks. Fitted share of dead volume leaving no residue (θ): weighted least squares of the per-mark
ratio on the mark's inventory dead share, θ = −slope / intercept.

## 9. Pile-burn detections

VIIRS 375 m (S-NPP) active-fire records, type 0, September–April, outside that calendar year's wildfire perimeters
(January–April also the previous year's). Cutblocks rasterized at 100 m with block identifiers; a detection hits
every block with a cell in the 3 × 3 window around it; window September of the harvest year to April three years
later; one detection counts. Control: same blocks over the three seasons before harvest. Coordinates are converted
to BC Albers (EPSG:3005) with the closed-form Albers equal-area equations.

## Files not used for published numbers

`analysis/params.csv` is read only by the single-area report in `analysis/tsa_residue.py`; no result in the paper
depends on it.
