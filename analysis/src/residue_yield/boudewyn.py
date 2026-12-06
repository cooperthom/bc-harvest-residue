"""Boudewyn et al. (2007) volume-to-biomass conversion, merchantable stands.

Input: merchantable volume (m3/ha) for one jurisdiction x ecozone x species. In B.C. the 2007 models were fitted to
NET merchantable volume (17.5 cm DBH coast, 12.5 cm interior), which is what VRI LIVE_STAND_VOLUME_* provides.

Parameter set (env BOUDEWYN_VERSION): "current" (default) = NFI "current version" tables, data/boudewyn2007/.
"published" = the report's own tables, NFI "old version (as published)", data/boudewyn2007_v2/ (reproduce the
report's worked example). Decision 2026-11-26: on 494 Prince George PSPs vs tree-level biomass (Ung et al. 2008),
published + net volume fixes merchantable stem wood (0.84 -> 0.93) but raises branches (1.18 -> 1.24) and foliage
(1.12 -> 1.26), and raises residue 40-60% for Fd, Hw, Cw outside the plot test (implied merch densities up to
0.6-0.67 odt/m3 for Hw and At). Branches and non-merchantable stems ARE the residue, so "current" stays the default;
"published" is a sensitivity case.
Changes 2026-11-26 (audit): proportions use lvol = ln(vol + 5); non-merchantable and sapling factors floored at 1.0.
Output: oven-dry biomass (t/ha) by component.

Model chain (NFI "current version" parameter tables, appendix 2):
  table 3  merchantable stemwood       b_m   = a * vol^b
  table 4  non-merchantable factor     nmf   = min(k + a * b_m^b, cap);  b_nm = b_m * nmf
           (b_nm = b_m + stemwood of non-merchantable-size trees; b_m already includes merch-tree stumps and tops)
  table 5  sapling factor (genus)      sf    = min(k + a * b_nm^b, cap); b_s  = b_nm * sf
           (b_s = b_nm + sapling stemwood)
  table 6  proportions of total tree biomass (multinomial logit on vol):
           p_stemwood, p_bark, p_branches, p_foliage
  table 7  volume bounds and caps: outside [vol_min, vol_max] the proportions are
           fixed at the low/high values.

Total = b_s / p_stemwood; bark/branches/foliage = Total * p_i.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import os

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "boudewyn2007"
DATA_DIR_V2 = Path(__file__).resolve().parents[2] / "data" / "boudewyn2007_v2"
VERSION = os.environ.get("BOUDEWYN_VERSION", "current")
GENUS_CODE = {"PICE": "1", "PINU": "2", "ABIE": "3", "TSUG": "4", "PSEU": "5", "LARI": "6", "THUJ": "7",
              "POPU": "9", "BETU": "10"}  # NFI genus codes used by the published table 5


@dataclass(frozen=True)
class Biomass:
    """Oven-dry tonnes per hectare by component."""

    merch_stemwood: float
    nonmerch_stemwood: float  # stems of non-merchantable-size trees (b_nm - b_m); merch stumps/tops are inside merch_stemwood
    sapling_stemwood: float
    bark: float  # all stem bark (merchantable + non-merchantable)
    branches: float
    foliage: float

    @property
    def stemwood(self) -> float:
        return self.merch_stemwood + self.nonmerch_stemwood + self.sapling_stemwood

    @property
    def total(self) -> float:
        return self.stemwood + self.bark + self.branches + self.foliage


def _num(v: str | None) -> float | str:
    try:
        return float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "" if v is None else v


@lru_cache(maxsize=None)
def _table(n: int) -> tuple[dict, ...]:
    path = DATA_DIR / f"appendix2_table{n}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing; run ./fetch_data.sh")
    with path.open(newline="", encoding="utf-8") as fh:
        return tuple({k: _num(v) for k, v in r.items()} for r in csv.DictReader(fh))


@lru_cache(maxsize=None)
def _table_v2(n: int) -> tuple[dict, ...]:
    with (DATA_DIR_V2 / f"appendix2_table{n}.csv").open(newline="", encoding="utf-8") as fh:
        return tuple({k: _num(v) for k, v in r.items()} for r in csv.DictReader(fh))


@lru_cache(maxsize=None)
def _canfi(juris: str, genus: str, species: str, variety: str) -> str:
    for r in _table(3):
        if r["juris_id"] == juris and r["genus"] == genus and r["species"] == species and r["variety"] == variety:
            return str(int(r["canfi_species"]))
    raise KeyError(f"no CANFI code for {genus} {species} {variety}")


def _row_v2(n: int, juris: str, ecozone: int, **keys) -> dict:
    ezk = "eco" if n == 6 else "ecozone"
    hits = [r for r in _table_v2(n) if r["jur"] == juris and int(r[ezk]) == ecozone
            and all(str(r[k]).split(".")[0] == v for k, v in keys.items())]
    if len(hits) != 1:
        raise KeyError(f"v2 table {n}: {len(hits)} rows for {juris} ez{ecozone} {keys}")
    return hits[0]


def _row(n: int, juris: str, ecozone: int, **keys) -> dict:
    if VERSION == "published":
        if n == 5:
            return _row_v2(5, juris, ecozone, genus=GENUS_CODE.get(keys["genus"], "?"))
        code = _canfi(juris, keys["genus"], keys["species"], keys.get("variety", ""))
        return _row_v2(n, juris, ecozone, species=code)
    hits = [
        r
        for r in _table(n)
        if r["juris_id"] == juris
        and int(r["ecozone"]) == ecozone
        and all(r[k] == v for k, v in keys.items())
    ]
    if len(hits) != 1:
        raise KeyError(f"table {n}: {len(hits)} rows for {juris} ez{ecozone} {keys}")
    return hits[0]


def _capped(k: float, a: float, b: float, cap: float, x: float) -> float:
    return max(1.0, min(k + a * x**b, cap))


def proportions(
    juris: str, ecozone: int, genus: str, species: str, vol: float, variety: str = ""
) -> tuple[float, float, float, float]:
    """(stemwood, bark, branches, foliage) shares of total tree biomass."""
    sp = dict(genus=genus, species=species, variety=variety)
    r6 = _row(6, juris, ecozone, **sp)
    r7 = _row(7, juris, ecozone, **sp)
    if vol < r7["vol_min"]:
        p = [r7[f"p_{c}_low"] for c in ("sw", "sb", "br", "fl")]
    elif vol > r7["vol_max"]:
        p = [r7[f"p_{c}_high"] for c in ("sw", "sb", "br", "fl")]
    else:
        e = [math.exp(r6[f"{c}1"] + r6[f"{c}2"] * vol + r6[f"{c}3"] * math.log(vol + 5)) for c in "abc"]
        den = 1.0 + sum(e)
        p = [1.0 / den] + [x / den for x in e]
    return tuple(p)  # type: ignore[return-value]


def biomass(
    juris: str, ecozone: int, genus: str, species: str, vol: float, variety: str = ""
) -> Biomass:
    """Biomass by component (odt/ha) for gross merchantable volume ``vol`` (m3/ha)."""
    if vol <= 0:
        return Biomass(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    sp = dict(genus=genus, species=species, variety=variety)
    r3 = _row(3, juris, ecozone, **sp)
    r4 = _row(4, juris, ecozone, **sp)
    b_m = r3["a"] * vol ** r3["b"]
    b_nm = b_m * _capped(r4["k"], r4["a"], r4["b"], r4["cap"], b_m)
    try:
        r5 = _row(5, juris, ecozone, genus=genus)
        b_s = b_nm * _capped(r5["k"], r5["a"], r5["b"], r5["cap"], b_nm)
    except KeyError:
        b_s = b_nm  # no sapling parameters for this genus/ecozone
    p_sw, p_sb, p_br, p_fl = proportions(juris, ecozone, genus, species, vol, variety)
    total = b_s / p_sw
    return Biomass(
        merch_stemwood=b_m,
        nonmerch_stemwood=b_nm - b_m,
        sapling_stemwood=b_s - b_nm,
        bark=total * p_sb,
        branches=total * p_br,
        foliage=total * p_fl,
    )
