#!/usr/bin/env bash
# Slash-pile burning on cutblocks from satellite active-fire detections (public data only).
# Args: FROM=2012 TO=2023 [AFTER=3] [RES=100]
# Detections: NASA FIRMS VIIRS 375 m annual country files for Canada (S-NPP 2012+, NOAA-20 2018+), kept in BC,
# Sep-Apr only (pile-burning season), type 0 (vegetation fire), and outside that fire season's wildfire perimeters
# (historical fire polygons, FIRE_YEAR = calendar year of the detection; Jan-Apr detections also tested against the
# previous year). Cutblocks: consolidated cutblocks by harvest start year Y, rasterized at RES m with the block id;
# a detection hits a block if any cell within one cell of it belongs to the block. A block is "burned" if hit in
# Sep of Y .. Apr of Y+AFTER.
# Output: analysis/out/spatial/pile_burns/{after,control}/pile_burns_<Y>.csv.gz (block id, cx, cy, ha, hits, first detection date, max FRP) and
# out/pile_burns_summary.txt. Needs scripts/setup_gdal.sh and disturb_years.sh (fire polygons) first.
set -euo pipefail
FROM=2012; TO=2023; AFTER=3; RES=100; CONTROL=0
for a in "$@"; do case "$a" in FROM=*) FROM=${a#*=};; TO=*) TO=${a#*=};; AFTER=*) AFTER=${a#*=};; RES=*) RES=${a#*=};; CONTROL=*) CONTROL=${a#*=};; esac; done
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
C="${CACHE_DIR:-$ROOT/data/cache}"; mkdir -p "$C"
[ -d "$C/gdal-env/bin" ] && export PATH="$C/gdal-env/bin:$PATH"   # GDAL from scripts/setup_gdal.sh, if used
OUT_DIR="${OUT_DIR:-$ROOT/analysis/out/spatial/pile_burns/$([ "$CONTROL" = 1 ] && echo control || echo after)}"; mkdir -p "$OUT_DIR"
PY=$(command -v python3); [ -x "$C/gdal-env/bin/python" ] && PY="$C/gdal-env/bin/python"
D="$C/piles"; mkdir -p "$D"; W=$(mktemp -d); cd "$W"; trap 'rm -rf "$W"' EXIT
[ -s "$C/disturb/fire.gpkg" ] || { echo "fire polygons missing: run disturb_years.sh first"; exit 3; }
FB=https://firms.modaps.eosdis.nasa.gov/data/country
# 1. detections, BC only
LAST=$((TO + AFTER + 1)); [ "$LAST" -gt 2025 ] && LAST=2025
for y in $(seq $FROM $LAST); do
  for s in viirs-snpp viirs-noaa20; do
    [ "$s" = viirs-noaa20 ] && [ "$y" -lt 2018 ] && continue
    out="$D/${s}_${y}_bc.csv"; [ -s "$out" ] && continue
    ok=0; for t in 1 2 3 4; do
      curl -fsSL -m 1800 -o raw.csv "$FB/$s/$y/${s}_${y}_Canada.csv" && { ok=1; break; }; sleep $((t * 60)); done
    [ $ok = 1 ] || { echo "$s $y: not available, skipped"; continue; }
    python3 - raw.csv "$out" <<'PY'
import csv, sys
r = csv.DictReader(open(sys.argv[1])); w = csv.writer(open(sys.argv[2], "w", newline=""))
w.writerow(["lat", "lon", "date", "frp", "conf"]); n = 0
for x in r:
    la, lo = float(x["latitude"]), float(x["longitude"])
    if 48.2 <= la <= 60.1 and -139.2 <= lo <= -114.0 and x.get("type", "0") == "0" and int(x["acq_date"][5:7]) in (9, 10, 11, 12, 1, 2, 3, 4):
        w.writerow([la, lo, x["acq_date"], x["frp"], x["confidence"]]); n += 1
print(sys.argv[2].split("/")[-1], n, "Sep-Apr BC detections")
PY
    rm -f raw.csv; sleep 5
  done
done
# 2. fire-perimeter rasters per year (exclude wildfire detections)
EXT="200000 300000 1900000 1750000"
for y in $(seq $FROM $LAST); do
  [ -s "$D/wf_${y}.tif" ] || gdal_rasterize -q -burn 1 -where "FIRE_YEAR = $y" -l fire -te $EXT -tr 200 200 -ot Byte \
    -co COMPRESS=DEFLATE -init 0 "$C/disturb/fire.gpkg" "$D/wf_${y}.tif"
done
# 3. per harvest year: blocks, raster of block ids, sample detections
WFS="https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json&srsName=EPSG:3005&typeName=pub:WHSE_FOREST_VEGETATION.VEG_CONSOLIDATED_CUT_BLOCKS_SP&count=10000&sortBy=OBJECTID"
for Y in $(seq $FROM $TO); do
  F=$(python3 -c "import urllib.parse;print(urllib.parse.quote('HARVEST_START_YEAR_CALENDAR=$Y'))"); start=0; rm -f cb.gpkg
  while :; do
    ok=0; for t in 1 2 3 4 5; do curl -fsSL -m 900 -o page.json "$WFS&startIndex=$start&CQL_FILTER=$F" && { ok=1; break; }; sleep $((t * 30)); done
    [ $ok = 1 ] || { echo "cutblocks $Y page $start failed"; exit 22; }
    n=$(python3 -c "import json;print(len(json.load(open('page.json'))['features']))"); [ "$n" -eq 0 ] && break
    ogr2ogr -f GPKG $([ -f cb.gpkg ] && echo -append) cb.gpkg page.json -nln cb -nlt PROMOTE_TO_MULTI -makevalid
    start=$((start + n)); [ "$n" -lt 10000 ] && break; sleep 2
  done
  ogr2ogr -f GPKG -overwrite cbi.gpkg cb.gpkg -dialect SQLite -nln cbi \
    -sql "SELECT geom, ROW_NUMBER() OVER () AS bid, ST_Area(geom)/1e4 AS ha, ST_X(ST_PointOnSurface(geom)) AS x, ST_Y(ST_PointOnSurface(geom)) AS y FROM cb"
  rm -f blocks.tif; gdal_rasterize -q -a bid -l cbi -te $EXT -tr $RES $RES -ot Int32 -co COMPRESS=DEFLATE -init 0 cbi.gpkg blocks.tif
  rm -f binfo.csv; ogr2ogr -f CSV binfo.csv cbi.gpkg -sql "SELECT bid, ha, x, y FROM cbi"
  $PY - "$Y" "$AFTER" "$RES" "$D" "$CONTROL" <<'PY'
import csv, glob, gzip, sys
import numpy as np
from osgeo import gdal, osr
gdal.UseExceptions()
Y, AFTER, RES, D = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
B = gdal.Open("blocks.tif").ReadAsArray(); x0, y1 = 200000.0, 1750000.0
import math
# BC Albers (EPSG:3005) by formula (no dependency on a PROJ database); GRS80, lat0 45, lon0 -126, sp 50/58.5,
# false easting 1,000,000. WGS84 vs NAD83 differ by ~1 m, far below the 375 m pixel.
_a, _e2 = 6378137.0, 0.00669438002290; _e = math.sqrt(_e2)
def _q(p):
    s = math.sin(p); return (1 - _e2) * (s / (1 - _e2 * s * s) - (1 / (2 * _e)) * math.log((1 - _e * s) / (1 + _e * s)))
def _m(p):
    s = math.sin(p); return math.cos(p) / math.sqrt(1 - _e2 * s * s)
_p0, _p1, _p2, _l0 = map(math.radians, (45.0, 50.0, 58.5, -126.0))
_n = (_m(_p1) ** 2 - _m(_p2) ** 2) / (_q(_p2) - _q(_p1)); _C = _m(_p1) ** 2 + _n * _q(_p1); _r0 = _a * math.sqrt(_C - _n * _q(_p0)) / _n
class _T:
    def TransformPoint(self, lon, lat):
        r = _a * math.sqrt(_C - _n * _q(math.radians(lat))) / _n; t = _n * (math.radians(lon) - _l0)
        return 1000000.0 + r * math.sin(t), _r0 - r * math.cos(t), 0.0
tr = _T()
wf = {}
def wildfire(y, X, Yc):
    if y not in wf:
        try: wf[y] = gdal.Open(f"{D}/wf_{y}.tif").ReadAsArray()
        except Exception: wf[y] = None
    a = wf[y]
    if a is None: return False
    r, c = int((y1 - Yc) // 200), int((X - x0) // 200)
    return 0 <= r < a.shape[0] and 0 <= c < a.shape[1] and a[r, c] > 0
CONTROL = int(sys.argv[5])
# CONTROL=1: the same blocks in the AFTER burning seasons BEFORE harvest (no piles yet): false-hit rate
lo, hi = (f"{Y - AFTER}-09-01", f"{Y}-04-30") if CONTROL else (f"{Y}-09-01", f"{Y + AFTER}-04-30")
hits = {}
for fn in sorted(glob.glob(f"{D}/viirs-*_bc.csv")):
    for r in csv.DictReader(open(fn)):
        if not (lo <= r["date"] <= hi):
            continue
        X, Yc, _ = tr.TransformPoint(float(r["lon"]), float(r["lat"]))
        yr, mo = int(r["date"][:4]), int(r["date"][5:7])
        if wildfire(yr, X, Yc) or (mo <= 4 and wildfire(yr - 1, X, Yc)):
            continue
        row, col = int((y1 - Yc) // RES), int((X - x0) // RES)
        if not (1 <= row < B.shape[0] - 1 and 1 <= col < B.shape[1] - 1):
            continue
        ids = set(np.unique(B[row - 1:row + 2, col - 1:col + 2]).tolist()) - {0}
        for b in ids:
            h = hits.setdefault(b, [0, r["date"], 0.0]); h[0] += 1; h[1] = min(h[1], r["date"]); h[2] = max(h[2], float(r["frp"] or 0))
n = ha = nb = hab = 0.0
with gzip.open(f"pile_burns_{Y}.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh); w.writerow(["bid", "cx", "cy", "ha", "hits", "first", "max_frp"])
    for r in csv.DictReader(open("binfo.csv")):
        b = int(r["bid"]); h = hits.get(b); a = float(r["ha"]); n += 1; ha += a
        if h: nb += 1; hab += a
        w.writerow([b, int(float(r["x"]) // 10000), int(float(r["y"]) // 10000), round(a, 2), h[0] if h else 0, h[1] if h else "", h[2] if h else ""])
print(("CONTROL (before harvest) " if CONTROL else "") + f"{Y}: {int(n)} blocks, {ha:,.0f} ha; with a Sep-Apr detection by Apr {Y + AFTER}: {nb / n:.1%} of blocks, {hab / ha:.1%} of area")
PY
  mv "pile_burns_$Y.csv.gz" "$OUT_DIR/pile_burns_$Y$([ "$CONTROL" = 1 ] && echo _control).csv.gz"
done 2>&1 | tee -a "$OUT_DIR/pile_burns_summary.txt"
