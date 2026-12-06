#!/usr/bin/env bash
# Beetle (moderate+ IBM) and fire history at supplied block points, using the rasters built by disturb_years.sh.
# Args: [IN=analysis/out/hbs/mark_blocks.csv.gz] [WINDOW=12] [RES=200]
# Input columns: mark, x, y (BC Albers), ha, start (harvest start year; blank -> 2022). Public data only
# (FTEN cut block points, derived from the BC Data Catalogue). Output: analysis/out/spatial/disturb_points/<input name>_disturb.csv.gz
set -euo pipefail
IN=analysis/out/hbs/mark_blocks.csv.gz; WINDOW=12; RES=200
for a in "$@"; do case "$a" in IN=*) IN=${a#*=};; WINDOW=*) WINDOW=${a#*=};; RES=*) RES=${a#*=};; esac; done
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
C="${CACHE_DIR:-$ROOT/data/cache}"; mkdir -p "$C"
[ -d "$C/gdal-env/bin" ] && export PATH="$C/gdal-env/bin:$PATH"   # GDAL from scripts/setup_gdal.sh, if used
OUT_DIR="${OUT_DIR:-$ROOT/analysis/out/spatial/disturb_points}"; mkdir -p "$OUT_DIR"
D="$C/disturb"
PY=$(command -v python3); [ -x "$C/gdal-env/bin/python" ] && PY="$C/gdal-env/bin/python"
"$PY" - "$IN" "$WINDOW" "$RES" "$D" "$OUT_DIR/$(basename "$IN" .csv.gz)_disturb.csv.gz" <<'PY'
import csv, gzip, os, sys
import numpy as np
from osgeo import gdal
gdal.UseExceptions()
IN, WIN, RES, D, OUT = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
rows = list(csv.DictReader(gzip.open(IN, "rt")))
x0, y1 = 200000.0, 1750000.0
cache = {}
def ras(kind, y):
    k = (kind, y)
    if k not in cache:
        p = f"{D}/{kind}_{y}_{RES}.tif"
        cache[k] = gdal.Open(p).ReadAsArray() if os.path.exists(p) else None
    return cache[k]
with gzip.open(OUT, "wt", newline="") as fh:
    w = csv.writer(fh); w.writerow(["mark", "ha", "start", "ibm_years", "ibm_last", "fire_year"])
    for r in rows:
        Y = int(r["start"]) if r["start"] else 2022
        c, rr = int((float(r["x"]) - x0) // RES), int((y1 - float(r["y"])) // RES)
        iy, fy = [], []
        for y in range(Y - WIN, Y):
            for kind, acc in (("ibm", iy), ("fire", fy)):
                a = ras(kind, y)
                if a is not None and 0 <= rr < a.shape[0] and 0 <= c < a.shape[1] and a[rr, c]:
                    acc.append(y)
        w.writerow([r["mark"], r["ha"], Y, len(iy), max(iy) if iy else "", max(fy) if fy else ""])
print(len(rows), "points;", sorted({k[1] for k, v in cache.items() if v is None}), "years without raster")
PY
