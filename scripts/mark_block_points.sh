#!/usr/bin/env bash
# Interior points of the FTEN cut blocks of billed timber marks, for scripts/disturb_points.sh.
# Usage: scripts/mark_block_points.sh <ften.gpkg> <out.csv.gz>
#   e.g. analysis/out/hbs/ften_hog.gpkg (hbs_hog_match.py) -> analysis/out/hbs/mark_blocks_hog.csv.gz
#        analysis/out/hbs/ften_<district>.gpkg (hbs_waste_ratios.py), concatenated -> mark_blocks.csv.gz
# Columns: mark, x, y (BC Albers, m), ha, start (year of DISTURBANCE_START_DATE).
set -euo pipefail
IN=${1:?ften gpkg}; OUT=${2:?out.csv.gz}
{ echo "mark,x,y,ha,start"
  ogr2ogr -f CSV /vsistdout/ "$IN" -dialect SQLite -sql "SELECT TIMBER_MARK mark, ROUND(ST_X(ST_PointOnSurface(geom))) x, \
ROUND(ST_Y(ST_PointOnSurface(geom))) y, ROUND(ST_Area(geom)/1e4,2) ha, substr(DISTURBANCE_START_DATE,1,4) start \
FROM ften WHERE TIMBER_MARK IS NOT NULL" | tail -n +2; } | gzip -9 > "$OUT"
