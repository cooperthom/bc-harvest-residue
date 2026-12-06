#!/usr/bin/env bash
# Province-wide pre-harvest stand overlay for one harvest year (public data only), reduced to a compact table.
# Args: YEAR=<harvest start year> [PAR=<parallel tiles, default: CPU count>] [KEEP_ZIP=1]
# Cutblocks started in YEAR (consolidated cutblocks, WFS) are overlaid on VRI rank-1 of YEAR-1 in 80 tiles
# (10 x 2 x 4 = 80 tiles). Output: pieces aggregated by VRI polygon x 10 km cell,
# gzipped and split into parts of 30,000 rows (analysis/out/spatial/overlay/YEAR/pieces_YEAR.partNN.csv.gz). Needs scripts/setup_gdal.sh first.
set -euo pipefail
YEAR=; PAR=${THREADS:-$(nproc)}; KEEP_ZIP=0
for a in "$@"; do case "$a" in YEAR=*) YEAR=${a#*=};; PAR=*) PAR=${a#*=};; KEEP_ZIP=*) KEEP_ZIP=${a#*=};; esac; done
[ -n "$YEAR" ] || { echo "YEAR= required"; exit 2; }
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
C="${CACHE_DIR:-$ROOT/data/cache}"; mkdir -p "$C"
[ -d "$C/gdal-env/bin" ] && export PATH="$C/gdal-env/bin:$PATH"   # GDAL from scripts/setup_gdal.sh, if used
OUT_DIR="${OUT_DIR:-$ROOT/analysis/out/spatial/overlay/$YEAR}"; mkdir -p "$OUT_DIR"
command -v ogr2ogr >/dev/null || { echo "GDAL missing: run setup_gdal.sh"; exit 3; }
V=$((YEAR - 1)); VRI="$C/vri/VEG_COMP_LYR_R1_POLY_$V.gdb.zip"; mkdir -p "$C/vri"
if [ ! -s "$VRI" ]; then
  echo "$(date +%H:%M) downloading VRI $V"
  base="https://pub.data.gov.bc.ca/datasets/02dba161-fdb7-48ae-a4bb-bd6ef017c36d/$V"
  for nm in VEG_COMP_LYR_R1_POLY_$V VEG_COMP_LYR_R1_POLY1_$V; do   # the 2016 release is named ..._POLY1_2016
    for t in 1 2 3 4 5; do   # large zips sometimes drop mid-transfer: resume (-C -) and retry
      curl -fsSL -C - -o "$VRI.part" "$base/$nm.gdb.zip" && { mv "$VRI.part" "$VRI"; break 2; }
      echo "$(date +%H:%M) $nm download failed (try $t, $(stat -c %s "$VRI.part" 2>/dev/null || echo 0) bytes)"; sleep $((t * 60))
    done; rm -f "$VRI.part"
  done
  [ -s "$VRI" ] || { echo "VRI $V not found"; exit 4; }
fi
# layer name varies by release (VEG_COMP_LYR_R1_POLY[_YYYY], VEG_R1_POLY, veg_comp_lyr_r1_poly, Veg_Comp_Lyr_R1_Poly)
LAYER=$(ogrinfo -ro -q "/vsizip/$VRI" | sed -n 's/^\(Layer: \|[0-9]*: \)\([^ ]*\) .*/\2/p' | grep -i "r1_poly" | head -1 || true)
[ -n "$LAYER" ] || { echo "no R1 polygon layer in $VRI:"; ogrinfo -ro -q "/vsizip/$VRI"; exit 5; }
export LAYER; echo "layer $LAYER"
ogrinfo -so "/vsizip/$VRI" "$LAYER" > "$OUT_DIR/vri_fields_$V.txt" || true
nf=$(grep -ciE "^(LIVE_STAND_VOLUME_175|LIVE_STAND_VOLUME_125|FEATURE_ID):" "$OUT_DIR/vri_fields_$V.txt" || true); echo "$nf" > "$OUT_DIR/vri_fields_found.txt"
[ "$nf" -ge 3 ] || { echo "VRI $V lacks volume/FEATURE_ID fields (found $nf); field list in vri_fields_$V.txt"; exit 6; }
W=$(mktemp -d); mkdir -p "$W"; cd "$W"
# Cutblocks started in YEAR, paged (10,000 per request).
WFS="https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json&srsName=EPSG:3005&typeName=pub:WHSE_FOREST_VEGETATION.VEG_CONSOLIDATED_CUT_BLOCKS_SP&count=10000&sortBy=OBJECTID"
F=$(python3 -c "import urllib.parse;print(urllib.parse.quote('HARVEST_START_YEAR_CALENDAR=$YEAR'))")
start=0; rm -f cb.gpkg
while :; do
  ok=0; for t in 1 2 3 4 5; do  # WFS sometimes answers 400/5xx once; curl --retry skips 4xx
    curl -fsSL -m 900 -o page.json "$WFS&startIndex=$start&CQL_FILTER=$F" && { ok=1; break; }
    echo "$(date +%H:%M) cutblocks page $start failed (try $t)"; sleep $((t * 30)); done
  [ $ok = 1 ] || { echo "cutblocks page $start failed 5 times"; exit 22; }
  n=$(python3 -c "import json;print(len(json.load(open('page.json'))['features']))")
  [ "$n" -eq 0 ] && break
  ogr2ogr -f GPKG $([ -f cb.gpkg ] && echo -append) cb.gpkg page.json -nln cb -nlt PROMOTE_TO_MULTI -makevalid
  echo "$(date +%H:%M) cutblocks page $start: $n"; start=$((start + n)); [ "$n" -lt 10000 ] && break; sleep 2
done
echo "$start" > "$OUT_DIR/cutblocks_$YEAR.txt"
mv cb.gpkg cbclip.gpkg
FIELDS=FEATURE_ID,BCLCS_LEVEL_2,BEC_ZONE_CODE,PROJ_AGE_1,LIVE_STAND_VOLUME_125,LIVE_STAND_VOLUME_175,DEAD_STAND_VOLUME_125,SPECIES_CD_1,SPECIES_PCT_1,SPECIES_CD_2,SPECIES_PCT_2,SPECIES_CD_3,SPECIES_PCT_3,SPECIES_CD_4,SPECIES_PCT_4,SPECIES_CD_5,SPECIES_PCT_5,SPECIES_CD_6,SPECIES_PCT_6
CX="((MbrMinX(geom)+MbrMaxX(geom))/2.0)"; CY="((MbrMinY(geom)+MbrMaxY(geom))/2.0)"
read -r xmin xmax ymin ymax < <(ogrinfo -q cbclip.gpkg -dialect SQLite -sql "SELECT MIN($CX), MAX($CX), MIN($CY), MAX($CY) FROM cb" | awk -F'= ' '/\(Real\)/{print $2}' | xargs)
n=10; nx=2; ny=4; step=$(python3 -c "print(($xmax-$xmin)/$n + 1)")
run_tile() {
  s=$1; i=$2; j=$3; tag=s${s}_${i}_${j}
  read -r lo hi blo bhi < <(python3 -c "
xmin,xmax,ymin,ymax,step,n,nx,ny,s,i,j=$xmin,$xmax,$ymin,$ymax,$step,$n,$nx,$ny,$s,$i,$j
slo=-1e12 if s==0 else xmin+s*step; shi=1e12 if s==n-1 else xmin+(s+1)*step
a=max(slo,xmin-1); b=min(shi,xmax+1); w=(b-a)/nx; hgt=(ymax-ymin+2)/ny
lo=a+i*w; hi=a+(i+1)*w
lo=slo if i==0 else lo; hi=shi if i==nx-1 else hi
blo=-1e12 if j==0 else ymin-1+j*hgt; bhi=1e12 if j==ny-1 else ymin-1+(j+1)*hgt
print(lo,hi,blo,bhi)")
  c=tile_$tag.gpkg; rm -f $c work_$tag.gpkg
  ogr2ogr -f GPKG $c cbclip.gpkg -nln mask -dialect SQLite -sql "SELECT ST_Union(geom) AS geom FROM cb WHERE $CX >= $lo AND $CX < $hi AND $CY >= $blo AND $CY < $bhi"
  read -r a b c2 d < <(ogrinfo -so $c mask | sed -n 's/^Extent: (\(.*\), \(.*\)) - (\(.*\), \(.*\))/\1 \2 \3 \4/p') || true
  [ -z "${a:-}" ] && { echo "$tag empty"; rm -f $c; return; }
  ogr2ogr -f GPKG work_$tag.gpkg "/vsizip/$VRI" "$LAYER" -nln pieces -spat $a $b $c2 $d \
    -clipsrc $c -clipsrclayer mask -nlt PROMOTE_TO_MULTI -makevalid -select $FIELDS -lco GEOMETRY_NAME=geom 2>/dev/null
  # Reduce: one row per VRI polygon x 10 km cell (x, y = point on surface), area summed.
  ogr2ogr -f CSV red_$tag.csv work_$tag.gpkg -dialect SQLite -sql "SELECT CAST(ST_X(ST_PointOnSurface(geom))/10000 AS INTEGER) cx, CAST(ST_Y(ST_PointOnSurface(geom))/10000 AS INTEGER) cy, FEATURE_ID fid, BCLCS_LEVEL_2 l2, BEC_ZONE_CODE bec, PROJ_AGE_1 age, LIVE_STAND_VOLUME_125 v125, LIVE_STAND_VOLUME_175 v175, DEAD_STAND_VOLUME_125 dead, $(for k in 1 2 3 4 5 6; do printf 'SPECIES_CD_%s s%s, SPECIES_PCT_%s p%s, ' $k $k $k $k; done) SUM(ST_Area(geom))/1e4 ha, MAX(CASE WHEN BEC_ZONE_CODE='BWBS' AND ST_X(ST_PointOnSurface(geom))>1000000 AND ST_Y(ST_PointOnSurface(geom))>1450000 THEN 1 ELSE 0 END) ne FROM pieces GROUP BY cx, cy, FEATURE_ID"
  rm -f $c work_$tag.gpkg
  echo "$(date +%H:%M) $tag done"
}
export -f run_tile; export xmin xmax ymin ymax step n nx ny VRI FIELDS CX CY
for s in $(seq 0 9); do for i in 0 1; do for j in 0 1 2 3; do echo "$s $i $j"; done; done; done | xargs -P "$PAR" -L1 bash -c 'run_tile $0 $1 $2'
python3 - "$YEAR" "$OUT_DIR" <<'PY'
import csv, glob, gzip, io, sys
year, out = sys.argv[1], sys.argv[2]
rows, hdr = [], None
for f in sorted(glob.glob("red_*.csv")):
    with open(f) as fh:
        r = csv.reader(fh); h = next(r, None)
        if h: hdr = h; rows += [x for x in r]
ha = sum(float(x[hdr.index("ha")] or 0) for x in rows)
open(f"{out}/summary_{year}.txt", "w").write(f"year {year}: {len(rows)} rows, {ha:,.0f} ha\n")
part, buf = 0, []
def flush():
    global part, buf
    if not buf: return
    s = io.StringIO(); w = csv.writer(s); w.writerow(hdr); w.writerows(buf)
    gzip.open(f"{out}/pieces_{year}.part{part:02d}.csv.gz", "wt").write(s.getvalue()); part += 1; buf = []
for x in rows:
    buf.append(x)
    if len(buf) >= 30000: flush()
flush()
print(open(f"{out}/summary_{year}.txt").read())
if not rows: sys.exit("no pieces: reduce step returned nothing")
PY
ls -la "$OUT_DIR"
cd /; rm -rf "$W"; [ "$KEEP_ZIP" = 1 ] || rm -f "$VRI"
