#!/usr/bin/env bash
# Coastal 17.5 cm utilisation volumes from a VRI rank-1 release, for analysis/vol175.py.
# Usage: scripts/extract_vri175.sh <VRI year>   (expects data/vri/VEG_COMP_LYR_R1_POLY_<year>.gdb.zip)
# Output: analysis/out/vri175/vri175_<year>.csv (FEATURE_ID, LIVE_STAND_VOLUME_125, LIVE_STAND_VOLUME_175,
# DEAD_STAND_VOLUME_175) for polygons in the CWH, CDF and MH zones.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); V=${1:?VRI year}
Z="$ROOT/data/vri/VEG_COMP_LYR_R1_POLY_$V.gdb.zip"; OUT="$ROOT/analysis/out/vri175"; mkdir -p "$OUT"
L=$(ogrinfo -ro -q "/vsizip/$Z" | sed -n 's/^\(Layer: \|[0-9]*: \)\([^ ]*\) .*/\2/p' | grep -i "r1_poly" | head -1)
ogr2ogr -f CSV "$OUT/vri175_$V.csv" "/vsizip/$Z" -dialect SQLite -sql \
  "SELECT FEATURE_ID, LIVE_STAND_VOLUME_125, LIVE_STAND_VOLUME_175, DEAD_STAND_VOLUME_175 FROM \"$L\" WHERE BEC_ZONE_CODE IN ('CWH','CDF','MH')"
