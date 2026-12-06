#!/usr/bin/env bash
# Download the FAIB permanent sample plot compilation used for the small-tree calibration and the branch check.
# Source: B.C. Forest Analysis and Inventory Branch, ground plot compilations (public FTP), PSP folder.
# Files: faib_tree_detail.csv (all trees, ~700 MB), faib_header.csv, faib_sample_byvisit.csv, data dictionary.
# Output: analysis/out/faib_psp/. Record the access date: the compilation is updated in place.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); OUT="$ROOT/analysis/out/faib_psp"; mkdir -p "$OUT"
B='ftp://ftp.for.gov.bc.ca/HTS/external/!publish/ground_plot_compilations/psp'
for f in faib_tree_detail.csv faib_header.csv faib_sample_byvisit.csv; do
  [ -s "$OUT/$f" ] || curl -fsSL --retry 5 -o "$OUT/$f" "$B/$f"
done
curl -fsSL --list-only "$B/" | grep -i 'data_dictionary' | head -1 | while read -r d; do [ -s "$OUT/$d" ] || curl -fsSL -o "$OUT/$d" "$B/$d"; done
date -u +%F > "$OUT/ACCESSED"
