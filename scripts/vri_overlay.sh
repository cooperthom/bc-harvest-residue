#!/usr/bin/env bash
# Pre-harvest stand attributes for cutblocks in one TSA.
# Cutblocks harvested in year Y (consolidated cutblocks, calendar start year) are overlaid
# on the VRI vintage Y-1 (rank-1 layer), so attributes describe the stand before harvest.
#
# Usage: vri_overlay.sh <tsa_name_prefix> <harvest_year> <vri_zip> <workdir>
#   e.g. vri_overlay.sh Kamloops 2023 data/vri/VEG_COMP_LYR_R1_POLY_2022.gdb.zip analysis/out/kamloops
# Inputs are public BC open data (WFS + pub.data.gov.bc.ca); nothing here is committed.
set -euo pipefail
tsa=$1; year=$2; vri=$3; wd=$4
mkdir -p "$wd"; cd "$wd"
W="https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json&srsName=EPSG:3005"
enc() { python3 -I -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$1"; }

[ -f tsa.json ] || curl -sSfL -m 120 -o tsa.json \
  "$W&typeName=pub:WHSE_ADMIN_BOUNDARIES.FADM_TSA_SV&CQL_FILTER=$(enc "TSA_NUMBER_DESCRIPTION LIKE '${tsa}%'")"
read -r xmin ymin xmax ymax < <(ogrinfo -so -al tsa.json | sed -n 's/^Extent: (\(.*\), \(.*\)) - (\(.*\), \(.*\))/\1 \2 \3 \4/p')

curl -sSfL -m 600 -o "cb_$year.json" \
  "$W&typeName=pub:WHSE_FOREST_VEGETATION.VEG_CONSOLIDATED_CUT_BLOCKS_SP&count=20000&CQL_FILTER=$(enc "HARVEST_START_YEAR_CALENDAR=$year AND BBOX(SHAPE,$xmin,$ymin,$xmax,$ymax,'EPSG:3005')")"

rm -f work.gpkg cbclip.gpkg
# Cutblocks clipped to the TSA, dissolved into one clip mask.
ogr2ogr -f GPKG cbclip.gpkg "cb_$year.json" -nln cb -clipsrc tsa.json -nlt PROMOTE_TO_MULTI -makevalid
ogr2ogr -f GPKG -update cbclip.gpkg cbclip.gpkg -nln mask -dialect SQLite \
  -sql "SELECT ST_Union(geom) AS geom FROM cb"
# VRI pieces inside harvested area (geometry clipped to the mask; attributes kept).
ogr2ogr -f GPKG work.gpkg "/vsizip/$vri" VEG_COMP_LYR_R1_POLY -nln pieces \
  -spat "$xmin" "$ymin" "$xmax" "$ymax" -clipsrc cbclip.gpkg -clipsrclayer mask \
  -nlt PROMOTE_TO_MULTI -makevalid \
  -select FEATURE_ID,BCLCS_LEVEL_2,BEC_ZONE_CODE,PROJ_AGE_1,LIVE_STAND_VOLUME_125,DEAD_STAND_VOLUME_125,SPECIES_CD_1,SPECIES_PCT_1,SPECIES_CD_2,SPECIES_PCT_2,SPECIES_CD_3,SPECIES_PCT_3,SPECIES_CD_4,SPECIES_PCT_4,SPECIES_CD_5,SPECIES_PCT_5,SPECIES_CD_6,SPECIES_PCT_6
ogr2ogr -f CSV "pieces_$year.csv" work.gpkg -dialect SQLite -sql "
  SELECT FEATURE_ID, BCLCS_LEVEL_2, BEC_ZONE_CODE, PROJ_AGE_1,
         LIVE_STAND_VOLUME_125 AS live_m3ha, DEAD_STAND_VOLUME_125 AS dead_m3ha,
         SPECIES_CD_1 s1, SPECIES_PCT_1 p1, SPECIES_CD_2 s2, SPECIES_PCT_2 p2,
         SPECIES_CD_3 s3, SPECIES_PCT_3 p3, SPECIES_CD_4 s4, SPECIES_PCT_4 p4,
         SPECIES_CD_5 s5, SPECIES_PCT_5 p5, SPECIES_CD_6 s6, SPECIES_PCT_6 p6,
         ST_Area("$(ogrinfo -so work.gpkg pieces | sed -n 's/^Geometry Column = //p')") / 10000.0 AS ha
  FROM pieces"
echo "wrote $wd/pieces_$year.csv ($(($(wc -l < "pieces_$year.csv") - 1)) pieces)"
