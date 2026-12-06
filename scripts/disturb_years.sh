#!/usr/bin/env bash
# Beetle and fire history of each year's start-year cutblocks (public data only).
# Args: FROM=2010 TO=2024 [WINDOW=12] [RES=200]
# For harvest year Y: cutblocks started in Y (consolidated cutblocks, WFS); for each block's interior point,
# was it under moderate-or-worse mountain pine beetle attack (aerial overview survey, IBM, severity M/S/V)
# or burned (historical fire perimeters) in Y-WINDOW..Y-1, and in which year first. Polygons are rasterized
# per year on a RES m grid (BC Albers) and sampled at the points.
# Output: analysis/out/spatial/disturbance/disturb_<Y>.csv.gz (cx, cy [10 km cell], ha, ibm_first, ibm_last, ibm_years, fire_year) and
# out/disturb_summary.txt. Needs scripts/setup_gdal.sh first.
set -euo pipefail
FROM=2010; TO=2024; WINDOW=12; RES=200
for a in "$@"; do case "$a" in FROM=*) FROM=${a#*=};; TO=*) TO=${a#*=};; WINDOW=*) WINDOW=${a#*=};; RES=*) RES=${a#*=};; esac; done
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
C="${CACHE_DIR:-$ROOT/data/cache}"; mkdir -p "$C"
[ -d "$C/gdal-env/bin" ] && export PATH="$C/gdal-env/bin:$PATH"   # GDAL from scripts/setup_gdal.sh, if used
OUT_DIR="${OUT_DIR:-$ROOT/analysis/out/spatial/disturbance}"; mkdir -p "$OUT_DIR"
command -v gdal_rasterize >/dev/null || { echo "GDAL missing: run setup_gdal.sh"; exit 3; }
python3 -c "from osgeo import gdal" 2>/dev/null || PY="$C/gdal-env/bin/python"; PY=${PY:-python3}
$PY -c "from osgeo import gdal; import numpy" || { echo "GDAL python bindings or numpy missing in gdal-env"; exit 3; }
D="$C/disturb"; mkdir -p "$D"; W=$(mktemp -d); cd "$W"
trap 'rm -rf "$W"' EXIT
WFSB="https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json&srsName=EPSG:3005&count=10000"
enc() { python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$1"; }
fetch() {  # fetch <typeName> <cql> <sortkey> <out.gpkg> <layer>
  local start=0 n ok t
  rm -f "$4"
  while :; do
    ok=0; for t in 1 2 3 4 5; do
      curl -fsSL -m 900 -o page.json "$WFSB&typeName=pub:$1&sortBy=$3&startIndex=$start&CQL_FILTER=$(enc "$2")" && { ok=1; break; }
      echo "$(date +%H:%M) $1 page $start failed (try $t)"; sleep $((t * 30)); done
    [ $ok = 1 ] || { echo "$1 page $start failed 5 times"; exit 22; }
    n=$(python3 -c "import json;print(len(json.load(open('page.json'))['features']))")
    [ "$n" -eq 0 ] && break
    ogr2ogr -f GPKG $([ -f "$4" ] && echo -append) "$4" page.json -nln "$5" -nlt PROMOTE_TO_MULTI -makevalid
    start=$((start + n)); [ "$n" -lt 10000 ] && break; sleep 2
  done
  echo "$(date +%H:%M) $5: $start features"
}

# 1. beetle polygons (all survey years, one zip)
PZ="$D/pest_infestation_poly.zip"
[ -s "$PZ" ] || { echo "$(date +%H:%M) downloading pest polygons"
  for t in 1 2 3 4 5; do curl -fsSL -C - -o "$PZ.part" https://pub.data.gov.bc.ca/datasets/450b67bb-02d5-4526-8bc0-ac7924125a1e/pest_infestation_poly.zip && { mv "$PZ.part" "$PZ"; break; }; sleep $((t * 60)); done; }
[ -s "$PZ" ] || { echo "pest zip download failed"; exit 4; }
# the zip holds a geodatabase or shapefile somewhere inside: unpack once and find it
PX="$D/pest_x"; [ -d "$PX" ] || { mkdir -p "$PX.tmp"; python3 -c "import zipfile,sys;zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$PZ" "$PX.tmp"; mv "$PX.tmp" "$PX"; }
find "$PX" -maxdepth 4 | head -20 > "$OUT_DIR/pest_zip_listing.txt"
PSRC=$(find "$PX" -maxdepth 4 \( -iname "*.gdb" -o -iname "*.shp" -o -iname "*.gpkg" \) | head -1)
[ -n "$PSRC" ] || { echo "no dataset in pest zip:"; cat "$OUT_DIR/pest_zip_listing.txt"; exit 5; }
PL=$(ogrinfo -ro -q "$PSRC" | sed -n 's/^\(Layer: \|[0-9]*: \)\([^ ]*\) .*/\2/p' | head -1)
echo "pest source $PSRC layer $PL"
ogrinfo -so "$PSRC" "$PL" > "$OUT_DIR/pest_fields.txt"
for fld in PEST_SPECIES_CODE PEST_SEVERITY_CODE CAPTURE_YEAR; do
  grep -qi "^$fld:" "$OUT_DIR/pest_fields.txt" || { echo "pest layer $PL lacks $fld (see pest_fields.txt)"; exit 6; }
done
Y0=$((FROM - WINDOW)); Y1=$((TO - 1))
[ -s "$D/ibm.gpkg" ] || ogr2ogr -f GPKG "$D/ibm.gpkg" "$PSRC" "$PL" -nln ibm -nlt PROMOTE_TO_MULTI -t_srs EPSG:3005 \
  -where "PEST_SPECIES_CODE = 'IBM' AND PEST_SEVERITY_CODE IN ('M','S','V') AND CAPTURE_YEAR >= $Y0" -select CAPTURE_YEAR
echo "$(date +%H:%M) ibm polygons: $(ogrinfo -so "$D/ibm.gpkg" ibm | sed -n 's/^Feature Count: //p')"
# 2. fire perimeters
[ -s "$D/fire.gpkg" ] || fetch WHSE_LAND_AND_NATURAL_RESOURCE.PROT_HISTORICAL_FIRE_POLYS_SP "FIRE_YEAR >= $Y0" OBJECTID "$D/fire.gpkg" fire

# 3. per-year rasters (byte, 1 = attacked/burned), BC Albers extent
EXT="200000 300000 1900000 1750000"
for y in $(seq $Y0 $Y1); do
  [ -s "$D/ibm_${y}_$RES.tif" ] || gdal_rasterize -q -burn 1 -where "CAPTURE_YEAR = $y" -l ibm -te $EXT -tr $RES $RES -ot Byte \
      -co COMPRESS=DEFLATE -a_nodata 0 -init 0 "$D/ibm.gpkg" "$D/ibm_${y}_$RES.tif"
  [ -s "$D/fire_${y}_$RES.tif" ] || gdal_rasterize -q -burn 1 -where "FIRE_YEAR = $y" -l fire -te $EXT -tr $RES $RES -ot Byte \
      -co COMPRESS=DEFLATE -a_nodata 0 -init 0 "$D/fire.gpkg" "$D/fire_${y}_$RES.tif"
done
echo "$(date +%H:%M) rasters $Y0-$Y1 ready"

# 4. each harvest year: block interior points, sample
for Y in $(seq $FROM $TO); do
  fetch WHSE_FOREST_VEGETATION.VEG_CONSOLIDATED_CUT_BLOCKS_SP "HARVEST_START_YEAR_CALENDAR=$Y" OBJECTID cb.gpkg cb
  rm -f pts.csv; ogr2ogr -f CSV pts.csv cb.gpkg -dialect SQLite \
    -sql "SELECT ST_X(ST_PointOnSurface(geom)) x, ST_Y(ST_PointOnSurface(geom)) y, ST_Area(geom)/1e4 ha FROM cb"
  $PY - "$Y" "$WINDOW" "$RES" "$D" <<'PY'
import csv, gzip, sys
import numpy as np
from osgeo import gdal
Y, WIN, RES, D = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
pts = [(float(r["x"]), float(r["y"]), float(r["ha"])) for r in csv.DictReader(open("pts.csv")) if r["x"]]
x0, y1 = 200000.0, 1750000.0
cols = np.array([int((p[0] - x0) // RES) for p in pts]); rows = np.array([int((y1 - p[1]) // RES) for p in pts])
def sample(kind, y):
    a = gdal.Open(f"{D}/{kind}_{y}_{RES}.tif").ReadAsArray()
    ok = (rows >= 0) & (rows < a.shape[0]) & (cols >= 0) & (cols < a.shape[1])
    v = np.zeros(len(pts), dtype=bool); v[ok] = a[rows[ok], cols[ok]] > 0
    return v
ibm = {y: sample("ibm", y) for y in range(Y - WIN, Y)}; fire = {y: sample("fire", y) for y in range(Y - WIN, Y)}
with gzip.open(f"disturb_{Y}.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh); w.writerow(["cx", "cy", "ha", "ibm_first", "ibm_last", "ibm_years", "fire_year"])
    for i, (x, yy, ha) in enumerate(pts):
        iy = [y for y in ibm if ibm[y][i]]; fy = [y for y in fire if fire[y][i]]
        w.writerow([int(x // 10000), int(yy // 10000), round(ha, 2), min(iy) if iy else "", max(iy) if iy else "", len(iy), max(fy) if fy else ""])
ha = sum(p[2] for p in pts); hi = sum(p[2] for i, p in enumerate(pts) if any(ibm[y][i] for y in ibm))
hf = sum(p[2] for i, p in enumerate(pts) if any(fire[y][i] for y in fire))
print(f"{Y}: {len(pts)} blocks, {ha:,.0f} ha; beetle-hit (M+ in {Y-WIN}-{Y-1}) {hi/ha:.1%}; burned {hf/ha:.1%}")
PY
  mv "disturb_$Y.csv.gz" "$OUT_DIR/"
done 2>&1 | tee -a "$OUT_DIR/disturb_summary.txt"
