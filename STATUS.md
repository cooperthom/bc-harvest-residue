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

1. **End-to-end run:** done (2026-12-08) for stages 1–9; results in `docs/EXPECTED_RESULTS.md`. Not yet run:
   the FPInterface and national-map comparisons (items 3–4), so Figure 2 is not reproduced.
2. **HBS chain:** done. `literature/hbs_requests.csv` lists all 345 reports by request number; `hbs_build.py`
   downloads and parses them. Still to decide: archive the PDFs (public, but the delivery service can change).
3. **Comparison with national maps:** done. `normalized_compare.py` reads the 2023 overlay tables (pieces at their
   10 km cell centre for the map join); `scripts/fetch_barrette.sh` downloads the maps. Reproduces BC 42.8 vs 49.0
   odt/ha (published 48.9).
4. **FPInterface comparison:** confirm `collect_validation.py` with `scripts/vri_overlay.sh` per TSA; list the
   report URLs in `analysis/literature/tsa_crosswalk.csv`.
5. **Pinned environment:** done (`requirements.txt`, `environment.yml`); the conda environment is tested (all runs).
   The `Dockerfile` is not yet built (no container runtime on the machines used); build it once before release.
6. **Archive:** decide on a Zenodo (or similar) deposit of the derived tables used for the figures, with a DOI to
   cite in the paper; the repository itself holds no data.
7. **Licence and citation:** done (MIT; `CITATION.cff` without ORCID; add ORCID and `date-released` at release).
8. **Unused parts:** `params.csv` is read only by the single-TSA report in `tsa_residue.py` (kept as a tool; not used
   for any published number).
9. **Review:** done (dated decision notes rewritten as method statements; no machine paths, names of
   collaborators or tool references remain).
