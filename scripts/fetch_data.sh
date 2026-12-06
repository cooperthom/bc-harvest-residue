#!/usr/bin/env bash
# Download the Boudewyn et al. (2007) parameter tables (NFI "current version").
# Source page: https://nfi.nfis.org/en/biomass_models
# The CSVs are not committed; this script restores them and prints their SHA-256 (compare with docs/DATA_SOURCES.md).
set -euo pipefail
dir="$(cd "$(dirname "$0")/.." && pwd)/analysis/data/boudewyn2007"
mkdir -p "$dir"
for t in 3 4 5 6 7; do
  curl -sSfL -o "$dir/appendix2_table${t}.csv" \
    "https://nfi.nfis.org/resources/biomass_models/appendix2_table${t}.csv"
done
sha256sum "$dir"/*.csv
