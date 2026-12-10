# Harvest residue in British Columbia, 2010–2024

Code and documentation for estimating the harvest residue (tops, stumps, small trees, saplings, bark and branches;
foliage excluded) left by timber harvesting in British Columbia, from the stands actually cut, and for checking the
estimate against independent records: Harvest Billing System grind and waste billing, satellite active-fire
detections, FPInterface reports, tree-level biomass equations and national residue maps.

All inputs are public. No input data or results are stored in this repository; the scripts download each dataset
from its publisher and rebuild every table and figure.

## Contents

| Path | What |
|---|---|
| `analysis/src/residue_yield/` | Volume-to-biomass model (Boudewyn et al. 2007) and residue coefficients |
| `analysis/*.py` | Analysis steps (calibration, annual series, uncertainty, disturbance, billing records, checks) |
| `analysis/figures/make_paper_figures.py` | Figures 1–8 |
| `analysis/literature/` | Parameter tables transcribed from publications, with the script that builds them in `tools/` |
| `analysis/tests/` | Unit tests for the model |
| `scripts/` | Data acquisition and spatial overlays (bash, GDAL, curl) |
| `tools/` | Scripts that rebuild parameter tables from published papers |
| `docs/PIPELINE.md` | Order of steps, commands, run times and outputs |
| `docs/DATA_SOURCES.md` | Every dataset: publisher, URL, licence, version used |
| `docs/METHODS.md` | Model equations, parameters and decision rules |
| `docs/EXPECTED_RESULTS.md` | Headline numbers a reproduction should match |

## Requirements

- Linux or macOS, bash, curl.
- Python 3.12 with the packages in `requirements.txt`, or the full conda environment in `environment.yml`
  (includes GDAL), or the container in `Dockerfile` (provided for convenience; the published results were produced
  with the conda environment).
- GDAL 3.6 or later with command-line tools and Python bindings (`ogr2ogr`, `ogrinfo`, `gdal_rasterize`,
  `osgeo.gdal`). `scripts/setup_gdal.sh` installs a local copy with micromamba if none is available.
- Disk: about 60 GB for the VRI releases 2009–2023 (3–4 GB each), cached under `data/`.
- Time: each harvest-year overlay takes about 20–40 minutes on 32 cores.

## Reproducing

See `docs/PIPELINE.md`. In short:

```
pip install -r requirements.txt
scripts/fetch_data.sh                      # Boudewyn et al. (2007) parameter tables
scripts/fetch_faib_psp.sh                  # FAIB permanent sample plots
python analysis/psp_calibration.py         # small-tree calibration -> analysis/psp_calibration.csv
for y in $(seq 2010 2024); do scripts/residue_year.sh YEAR=$y; done
python analysis/series.py && python analysis/series_analysis.py && python analysis/uncertainty.py
```

Billing records (Harvest Billing System) are requested through a public web form that e-mails each report to the
requester; `scripts/hbs_rollout.sh` takes the requester's e-mail address as an argument.

## Citation

See `CITATION.cff`.

## Licence

Code: see `LICENSE`. Input data remain under their publishers' licences (`docs/DATA_SOURCES.md`).
