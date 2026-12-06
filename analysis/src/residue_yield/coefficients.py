"""Residue coefficients in odt per m3 of merchantable volume harvested, by component.

Residue components left at harvest (whole-tree biomass minus what goes to the mill):
  tops_stumps   stumps and tops of merchantable-size trees (MERCH_TOPS_STUMPS x b_m; added 2026-11-26) plus
                non-merchantable stemwood (stems of non-merchantable-size trees, b_nm - b_m)
  sapling       sapling stemwood
  bark_residue  bark on merch tops, small trees and saplings (stump bark goes with stumps; log bark leaves with logs)
  branches
  foliage

Merchantable waste from waste surveys is a separate, additive term (``waste_coefficient``):
merchantable-spec wood left on the block. Boudewyn's merchantable stemwood assumes it is
all removed, so the two do not overlap.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path

from .boudewyn import biomass

PARAMS_PATH = Path(__file__).resolve().parents[2] / "params.csv"
# Merchantable-size trees' stump and top, and the non-merchantable-tree term, calibrated on FAIB PSPs (psp_calibration.py,
# 6,681 plots, all BEC zones; table psp_calibration.csv by region (coast = ecozone 13) x net volume class):
#   stump_share, top_share  shares of merchantable-tree whole-stem wood volume (stump = 30 cm cylinder at 1.15 x DBH x 0.9,
#                           inside bark; stump bark is added below)
#   bn_obs_over_mod         measured / Boudewyn stem wood of non-merchantable-size trees (DBH >= plot tag limit <= 4 cm)
# Stump and top shares are always applied. The b_n correction is the DEFAULT (decision 2026-11-26, "lower" case);
# NONMERCH_CAL=0 keeps Boudewyn's b_n (report-faithful upper bound, sensitivity). Stumps (wood + bark) stay in the
# ground: in gross, not in recoverable.
import os as _os

NONMERCH_CAL = _os.environ.get("NONMERCH_CAL", "1") == "1"
_CAL_PATH = Path(__file__).resolve().parents[2] / "psp_calibration.csv"


def _cal_rows():
    with _CAL_PATH.open(newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh)]


_CAL = _cal_rows() if _CAL_PATH.exists() else []
if not _CAL:
    raise FileNotFoundError(f"{_CAL_PATH} missing or empty: run psp_calibration.py (stump/top shares and b_n calibration)")


_KEYS = ("stump_share", "top_share", "bn_obs_over_mod")


def _cal(ecozone: int, vol: float) -> tuple[float, float, float]:
    """(stump_share, top_share, bn_factor) for a region and net volume (m3/ha).

    Factors are interpolated linearly in volume between the volume classes' median plot volumes (vol_mid) and held
    constant beyond the first and last class, so there are no steps at class edges (decision 2026-11-27).
    """
    region = "coast" if ecozone == 13 else "interior"
    rs = sorted((r for r in _CAL if r["region"] == region), key=lambda r: float(r["vol_mid"]))
    if not rs:
        raise KeyError(f"no calibration row for region {region!r}")
    xs = [float(r["vol_mid"]) for r in rs]
    if vol <= xs[0]:
        return tuple(float(rs[0][k]) for k in _KEYS)
    if vol >= xs[-1]:
        return tuple(float(rs[-1][k]) for k in _KEYS)
    i = next(j for j in range(1, len(xs)) if vol < xs[j])
    t = (vol - xs[i - 1]) / (xs[i] - xs[i - 1])
    return tuple(float(rs[i - 1][k]) + t * (float(rs[i][k]) - float(rs[i - 1][k])) for k in _KEYS)
COMPONENTS = ("tops_stumps", "sapling", "bark_residue", "branches", "foliage")


@dataclass(frozen=True)
class Coefficients:
    """odt per m3 merchantable volume."""

    merch_stemwood: float  # removed: b_m minus merchantable-tree stumps and tops
    tops_stumps: float
    sapling: float
    bark_residue: float
    branches: float
    foliage: float
    merch_tops: float = 0.0    # reporting only; included in tops_stumps
    merch_stumps: float = 0.0  # reporting only; included in tops_stumps; not recoverable

    @property
    def residue(self) -> float:
        return sum(getattr(self, c) for c in COMPONENTS)

    def as_dict(self) -> dict[str, float]:
        return asdict(self) | {"residue_total": self.residue}


def load_params(path: Path = PARAMS_PATH) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return {r["name"]: r for r in csv.DictReader(fh)}


def coefficients(
    juris: str, ecozone: int, genus: str, species: str, vol: float, variety: str = ""
) -> Coefficients:
    if vol <= 0:
        raise ValueError("merchantable volume must be positive")
    b = biomass(juris, ecozone, genus, species, vol, variety)
    stem = b.stemwood
    st_sh, tp_sh, bn_f = _cal(ecozone, vol)
    mt = tp_sh * b.merch_stemwood
    ms = st_sh * b.merch_stemwood
    mts = mt + ms
    bn = b.nonmerch_stemwood * (bn_f if NONMERCH_CAL else 1.0)
    bark_res = b.bark * (mt + bn + b.sapling_stemwood) / stem if stem else 0.0  # bark on recoverable stem parts
    ms = ms + (b.bark * ms / stem if stem else 0.0)  # stump wood + stump bark (not recoverable)
    return Coefficients(
        merch_stemwood=(b.merch_stemwood - mts) / vol,
        tops_stumps=(mt + ms + bn) / vol,  # ms includes stump bark
        merch_tops=mt / vol,
        merch_stumps=ms / vol,
        sapling=b.sapling_stemwood / vol,
        bark_residue=bark_res / vol,
        branches=b.branches / vol,
        foliage=b.foliage / vol,
    )


def waste_coefficient(waste_m3_ha: float, stand_vol_m3_ha: float, density_odt_m3: float) -> float:
    """Merchantable waste (waste-survey m3/ha) as odt per m3 harvested."""
    if stand_vol_m3_ha <= 0:
        raise ValueError("stand volume must be positive")
    return waste_m3_ha * density_odt_m3 / stand_vol_m3_ha


def recoverable(
    c: Coefficients, retained: float, recovery: float, include_foliage: bool = False
) -> float:
    """Recoverable residue odt/m3: (residue - retained share) x recovery."""
    if not (0 <= retained <= 1 and 0 <= recovery <= 1):
        raise ValueError("shares must be in [0, 1]")
    base = c.residue - c.merch_stumps - (0.0 if include_foliage else c.foliage)
    return base * (1 - retained) * recovery


def recoverable_of_dict(d: dict, retained: float, recovery: float) -> float:
    """Recoverable odt/m3 from a component dict with residue_total, foliage, waste."""
    in_forest = d["residue_total"] - d["foliage"] - d.get("merch_stumps", 0.0)
    return in_forest * (1 - retained) * recovery + d.get("waste", 0.0) * recovery
