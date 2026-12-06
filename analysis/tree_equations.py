"""Tree-level biomass equations of Ung et al. (2008), Table 4: biomass_kg = b1 * DBH_cm^b2 * H_m^b3.

The parameter table literature/ung2008_table4.csv is rebuilt from the published paper by
tools/parse_ung2008_table4.py. Components: wood, bark, branches, foliage.
Ung, C.-H., Bernier, P., and Guo, X.-J. 2008. Can. J. For. Res. 38: 1123-1132. doi:10.1139/X07-224.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "literature/ung2008_table4.csv"
SOFTWOODS, HARDWOODS = "All softwoods", "All hardwoods"
HARDWOOD_CODES = {"AT", "AC", "EP", "DR", "MB"}
# BC species code -> Ung et al. (2008) species. Codes not listed use the all-softwood or all-hardwood equations.
SPECIES = {"AC": "Red alder and black cottonwood", "AT": "Trembling aspen", "BL": "Subalpine fir",
           "CW": "Western redcedar", "EP": "White birch", "FD": "Douglas-fir", "HW": "Western hemlock",
           "PL": "Lodgepole pine", "SB": "Black spruce", "SE": "Engelmann spruce", "SW": "White spruce",
           "BA": "Pacific silver fir", "SS": "Sitka spruce", "DR": "Red alder and black cottonwood"}


def bc_code(s: str) -> str:
    """FAIB species code -> two-letter code used in SPECIES (variety and hybrid codes folded)."""
    s = (s or "").upper().strip()
    alias = {"SX": "SW", "S": "SW", "PLI": "PL", "P": "PL", "FDI": "FD", "F": "FD", "ACT": "AC", "B": "BL",
             "E": "EP", "EA": "EP", "H": "HW", "HWI": "HW", "C": "CW", "A": "AT", "SXW": "SW", "SXE": "SE"}
    return alias.get(s, s[:2])


@lru_cache(maxsize=None)
def table() -> dict[tuple[str, str], tuple[float, float, float]]:
    return {(r["species"], r["component"]): (float(r["b1"]), float(r["b2"]), float(r["b3"]))
            for r in csv.DictReader(open(TABLE))}


def params(code: str, component: str) -> tuple[float, float, float]:
    """Equation parameters for a two-letter BC species code and component."""
    t = table()
    name = SPECIES.get(code) or (HARDWOODS if code in HARDWOOD_CODES else SOFTWOODS)
    return t.get((name, component)) or t[(HARDWOODS if code in HARDWOOD_CODES else SOFTWOODS, component)]


def biomass_kg(code: str, component: str, dbh_cm: float, height_m: float) -> float:
    b1, b2, b3 = params(code, component)
    return b1 * dbh_cm ** b2 * height_m ** b3
