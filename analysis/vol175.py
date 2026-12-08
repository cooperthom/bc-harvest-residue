"""Coastal utilisation: use VRI LIVE_STAND_VOLUME_175 (17.5 cm DBH) for stands in coastal BEC zones.

B.C. coast volume models (and Boudewyn et al. 2007's B.C. coastal fits) use 17.5 cm utilisation; the overlays carry only
LIVE_STAND_VOLUME_125. out/vri175/vri175_<vintage>.csv (FEATURE_ID, LIVE_STAND_VOLUME_125, LIVE_STAND_VOLUME_175,
DEAD_STAND_VOLUME_175) is extracted from the VRI rank-1 layer for CWH, CDF and MH polygons (scripts/extract_vri175.sh).
Set COAST_175=0 to switch off (sensitivity).
"""
from __future__ import annotations

import csv
import os
from functools import lru_cache
from pathlib import Path

COAST = {"CWH", "CDF", "MH"}
D = Path(__file__).resolve().parent / "out/vri175"
ON = os.environ.get("COAST_175", "1") != "0"
VINTAGE = {"bc_2016": 2015, "bc_2019": 2018, "bc_2023": 2022}


@lru_cache(maxsize=None)
def _table(vintage: int) -> dict[int, float]:
    out = {}
    with open(D / f"vri175_{vintage}.csv") as fh:
        for r in csv.DictReader(fh):
            try:
                out[int(r["FEATURE_ID"])] = float(r["LIVE_STAND_VOLUME_175"] or 0)
            except ValueError:
                pass
    return out


def live(fid, bec: str, live125: float, vintage: int) -> float:
    """Volume for the Boudewyn models: 17.5 cm on the coast (when known), 12.5 cm elsewhere."""
    if not ON or bec not in COAST or not fid:
        return live125
    if not (D / f"vri175_{vintage}.csv").exists():
        return live125
    v = _table(vintage).get(int(float(fid)))
    return live125 if v is None else v
