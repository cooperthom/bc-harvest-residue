#!/usr/bin/env bash
# Download one VRI rank-1 release (3-4 GB) to data/vri, resuming interrupted transfers.
# Usage: scripts/fetch_vri.sh <year> ...   (e.g. 2015 2018 2022 for analysis/hbs_hog_match.py)
# Source: B.C. Ministry of Forests, https://pub.data.gov.bc.ca/datasets/02dba161-fdb7-48ae-a4bb-bd6ef017c36d/<year>/
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); D="${VRI_DIR:-$ROOT/data/vri}"; mkdir -p "$D"
for V in "$@"; do
  Z="$D/VEG_COMP_LYR_R1_POLY_$V.gdb.zip"; [ -s "$Z" ] && continue
  base="https://pub.data.gov.bc.ca/datasets/02dba161-fdb7-48ae-a4bb-bd6ef017c36d/$V"
  for nm in VEG_COMP_LYR_R1_POLY_$V VEG_COMP_LYR_R1_POLY1_$V; do   # the 2016 release is named ..._POLY1_2016
    for t in 1 2 3 4 5; do
      curl -fsSL -C - -o "$Z.part" "$base/$nm.gdb.zip" && { mv "$Z.part" "$Z"; break 2; }
      sleep $((t * 60))
    done; rm -f "$Z.part"
  done
  [ -s "$Z" ] || { echo "VRI $V not found"; exit 4; }
  echo "VRI $V: $(stat -c %s "$Z") bytes"
done
