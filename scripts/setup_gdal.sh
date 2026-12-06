#!/usr/bin/env bash
# One-time: install GDAL command-line tools in user space (micromamba + conda-forge), cached under data/cache (only needed if GDAL >= 3.6 with Python bindings and numpy is not installed).
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
C="${CACHE_DIR:-$ROOT/data/cache}"; mkdir -p "$C"; cd "$C"
if [ ! -x "$C/bin/micromamba" ]; then
  curl -fsSL https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj bin/micromamba
fi
export MAMBA_ROOT_PREFIX="$C/mamba"
[ -x "$C/gdal-env/bin/ogr2ogr" ] || "$C/bin/micromamba" create -y -q -p "$C/gdal-env" -c conda-forge gdal numpy python=3.12 >/dev/null
"$C/gdal-env/bin/ogr2ogr" --version
