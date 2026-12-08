# Data sources

All inputs are public. Record the access date when you download; several sources are updated in place.

| Dataset | Publisher | Access | Licence | Version used | Used for |
|---|---|---|---|---|---|
| Biomass model parameters, appendix 2 tables 3–7 ("current version") | Natural Resources Canada, National Forest Inventory | https://nfi.nfis.org/en/biomass_models | Open Government Licence – Canada | SHA-256 below | Volume-to-biomass model (Boudewyn et al. 2007) |
| Vegetation Resources Inventory (VRI), rank-1 layer, releases 2009–2023 | B.C. Ministry of Forests | https://pub.data.gov.bc.ca/datasets/02dba161-fdb7-48ae-a4bb-bd6ef017c36d/ | Open Government Licence – British Columbia | Release for year Y−1 for harvest year Y | Pre-harvest stand volume, species, BEC zone, dead volume |
| Consolidated cutblocks (`WHSE_FOREST_VEGETATION.VEG_CONSOLIDATED_CUT_BLOCKS_SP`) | B.C. Ministry of Forests | WFS, https://openmaps.gov.bc.ca/geo/pub/wfs | OGL – BC | Accessed Nov 2026 | Harvested area by harvest start year |
| FTEN cut block polygons (`WHSE_FOREST_TENURE.FTEN_CUT_BLOCK_POLY_SVW`) | B.C. Ministry of Forests | WFS | OGL – BC | Accessed Nov 2026 | Linking timber marks to blocks |
| FAIB permanent sample plots (ground plot compilations, PSP) | B.C. Forest Analysis and Inventory Branch | ftp://ftp.for.gov.bc.ca/HTS/external/!publish/ground_plot_compilations/psp/ | OGL – BC | Data dictionary dated 2026-04-20 | Small-tree calibration; branch check |
| Harvest Billing System reports (Mark Monthly Scaling History, HBS3R441) | B.C. Ministry of Forests, Timber Pricing Branch | https://a100.gov.bc.ca/pub/hbs/ (public query form; report e-mailed) | OGL – BC | Billing months 2019-01 to 2024-12, requested Nov 2026 | Billed waste, bush grind (hogged tree material), normal billing |
| Timber Mark Information (P480) | B.C. Ministry of Forests | https://a100.gov.bc.ca/pub/hbs/opq/P480.jsp | OGL – BC | Nov 2026 | Cruise volume and net area per mark |
| Pest infestation polygons (aerial overview survey) | B.C. Ministry of Forests | https://pub.data.gov.bc.ca/datasets/450b67bb-02d5-4526-8bc0-ac7924125a1e/pest_infestation_poly.zip | OGL – BC | Last modified 2026-06-03 | Mountain pine beetle attack (IBM, severity M/S/V) |
| Historical fire perimeters (`WHSE_LAND_AND_NATURAL_RESOURCE.PROT_HISTORICAL_FIRE_POLYS_SP`) | BC Wildfire Service | WFS | OGL – BC | Accessed Nov 2026 | Wildfire history; excluding wildfire detections |
| VIIRS 375 m active fire (S-NPP), annual country files for Canada | NASA FIRMS | https://firms.modaps.eosdis.nasa.gov/data/country/ | NASA open data | 2012–2025 files, accessed Nov 2026 | Slash-pile burning detections |
| Timber harvest and allowable annual cut, B.C. | Environmental Reporting BC | https://catalogue.data.gov.bc.ca/ (bctimberharvest.xlsx), saved as `analysis/harvest_history_bc.csv` | OGL – BC | Release 2025-11-21 (to 2023) | Scaling to actual harvest; AAC comparison |
| FPInterface TSA biomass availability reports | FPInnovations for the B.C. Ministry of Forests | One PDF per TSA; URLs in `analysis/literature/tsa_crosswalk.csv` (column `url`) | Publisher's terms | 2017–2023 reports | Comparison per hectare |
| Logging residue forecast maps (Barrette et al. 2018), layer PrevisionResidusForestierCanada | Natural Resources Canada | https://ftp.maps.canada.ca/pub/nrcan_rncan/Forestry-industry_Industrie-forestiere/forecasting-logging-residues_prevision-residus-forestiers/forecasting_logging_residues_canada.gdb.zip | OGL – Canada | 2018 release | Comparison by ecozone (`scripts/fetch_barrette.sh`) |

## Parameter tables transcribed from publications

| File | Source | How built |
|---|---|---|
| `analysis/literature/ung2008_table4.csv` | Ung, Bernier and Guo (2008), Can. J. For. Res. 38: 1123–1132, Table 4 | `tools/parse_ung2008_table4.py` from the published PDF |
| `analysis/literature/tsa_crosswalk.csv` | FPInterface report metadata (TSA, year, author, region, roadside share) | Transcribed by hand from the reports |

## Checksums of the parameter tables used

```
a59eb36042b40ef2cb255f267074807b4271ca2f25642d842d86ae627def611a  appendix2_table3.csv
66466eac6b9d68d2bac13a92919ac87d3c6736e0bea47eaf9b785c5edcfc57fc  appendix2_table4.csv
d67b0446b2b218a7f832700462bb27a14d33a8afba95e05211bbcdd200df410e  appendix2_table5.csv
4773e639c7ebd0a7c031fbeba8089e73f678af173b1f552fb90dd2d44c94fc57  appendix2_table6.csv
3cb16cc2cc5d2278b6baaae17718c8e77eb2a94446b07061c7ec3a60efe9f97d  appendix2_table7.csv
```
