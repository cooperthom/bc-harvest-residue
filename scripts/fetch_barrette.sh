#!/usr/bin/env bash
# Barrette et al. (2018) logging-residue forecast maps (Natural Resources Canada, Open Government Licence - Canada),
# layer PrevisionResidusForestierCanada, reprojected to BC Albers and limited to British Columbia's extent.
# Output: data/barrette2018/bc.gpkg (layer `barrette`, geometry column `Shape`) for analysis/normalized_compare.py.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); D="$ROOT/data/barrette2018"; mkdir -p "$D"
U=https://ftp.maps.canada.ca/pub/nrcan_rncan/Forestry-industry_Industrie-forestiere/forecasting-logging-residues_prevision-residus-forestiers/forecasting_logging_residues_canada.gdb.zip
[ -s "$D/gdb.zip" ] || curl -fsSL --retry 4 -o "$D/gdb.zip" "$U"
[ -s "$D/bc.gpkg" ] || ogr2ogr -f GPKG "$D/bc.gpkg" "/vsizip/$D/gdb.zip/forecasting_logging_residues_canada.gdb" \
  PrevisionResidusForestierCanada -nln barrette -t_srs EPSG:3005 -lco GEOMETRY_NAME=Shape -nlt PROMOTE_TO_MULTI \
  -spat 200000 300000 1900000 1800000 -spat_srs EPSG:3005
ogrinfo -so "$D/bc.gpkg" barrette | grep "Feature Count"
