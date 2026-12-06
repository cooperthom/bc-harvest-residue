# Status before release

Assembled 2026-12-06 from the working analysis. Not yet public.

## Done

- Model library, tests (37 pass), calibration and branch check moved; calibration and branch check rerun here.
- Tree-level equations rebuilt from Ung et al. (2008) Table 4 by script; all 44 equations shared with the earlier
  working table match exactly.
- Spatial overlay, disturbance, block-point and pile-burn scripts made standalone (no job queue, repository-relative
  paths, cache and output directories configurable by `CACHE_DIR` and `OUT_DIR`).
- Annual-series uncertainty now reads the same overlay tables as the series (no separate GeoPackage overlay).
- Hard-coded machine paths and personal references removed from code and parameter notes.
- Data sources, pipeline, methods and expected results documented.

## To do

1. **End-to-end run** on a clean machine from `docs/PIPELINE.md`, comparing with `docs/EXPECTED_RESULTS.md`.
   Steps marked "ported" have not been run in this repository.
2. **HBS chain:** script the parse step (which PDFs go to which `hbs_<district>.csv`, `hbs_hog.csv`) from the
   `rollout*_requests.csv` files; currently done by hand. Decide whether to archive the downloaded report PDFs
   (public data, but the service can change).
3. **Comparison with national maps** (`normalized_compare.py`): port from the 2023 GeoPackage overlay to the
   overlay tables, and script the Barrette et al. (2018) map download.
4. **FPInterface comparison:** confirm `collect_validation.py` with `scripts/vri_overlay.sh` per TSA; list the
   report URLs in `analysis/literature/tsa_crosswalk.csv`.
5. **Pinned environment:** record exact package and GDAL versions (`requirements.txt` has minimum versions only);
   optionally a container file.
6. **Archive:** decide on a Zenodo (or similar) deposit of the derived tables used for the figures, with a DOI to
   cite in the paper; the repository itself holds no data.
7. **Licence and citation:** choose the code licence (MIT drafted) and fill in `CITATION.cff` (authors, ORCID,
   version, date).
8. **Remove from scripts** anything not used by the paper (`params.csv` is read only by the single-TSA report in
   `tsa_residue.py`).
9. **Review:** read every script once more for comments that refer to the working environment.
