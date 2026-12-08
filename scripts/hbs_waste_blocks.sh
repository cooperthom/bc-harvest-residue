#!/usr/bin/env bash
# Billed waste by district and the cut-block points of waste-billed marks (after analysis/hbs_build.py).
# 1. analysis/hbs_waste_ratios.py on every district table (fetches FTEN cut blocks per mark, WFS, cached)
# 2. analysis/hbs_province.py (province table, 2022-23)
# 3. interior points of all those blocks -> analysis/out/hbs/mark_blocks.csv.gz (input to scripts/disturb_points.sh)
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); cd "$ROOT/analysis"; PY=${PY:-python3}
args=(); for f in out/hbs/hbs_*.csv; do n=$(basename "$f" .csv); n=${n#hbs_}
  case "$n" in hog|span|flows) continue;; esac; args+=("$n=$f"); done
$PY hbs_waste_ratios.py "${args[@]}"
$PY hbs_province.py
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
for g in out/hbs/ften_*.gpkg; do [ "$(basename "$g")" = ften_hog.gpkg ] && continue
  "$ROOT/scripts/mark_block_points.sh" "$g" "$tmp/$(basename "$g" .gpkg).csv.gz"; done
{ echo "mark,x,y,ha,start"; for p in "$tmp"/*.csv.gz; do zcat "$p" | tail -n +2; done; } | gzip -9 > out/hbs/mark_blocks.csv.gz
echo "waste-billed block points: $(zcat out/hbs/mark_blocks.csv.gz | tail -n +2 | wc -l)"
