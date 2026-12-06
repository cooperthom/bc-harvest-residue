"""Residue coefficients for one TSA from cutblock x VRI pieces (stand-by-stand).

Usage: .venv/bin/python tsa_residue.py out/merritt/pieces_2023.csv [ecozone=14]
Each treed piece uses its own pre-harvest live m3/ha and species mix; residue is summed
and divided by summed volume. Also reports the 'average stand' shortcut for contrast.
"""
from __future__ import annotations
import csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from residue_yield.coefficients import coefficients, load_params, recoverable_of_dict  # noqa: E402

MAP = {"PL": ("PINU", "CON"), "PY": ("PINU", "PON"), "F": ("PSEU", "MEN"), "S": ("PICE", "ENG"),
       "B": ("ABIE", "LAS"), "AT": ("POPU", "TRE"), "L": ("LARI", "OCC"), "H": ("TSUG", "HET"),
       "C": ("THUJ", "PLI"), "AC": ("POPU", "TRI"), "E": ("BETU", "PAP"), "PW": ("PINU", "MON"),
       # spruce by code (2026-11-26): white, black, Sitka explicit; hybrid (SX) and Engelmann stay Engelmann
       "SW": ("PICE", "GLA"), "SB": ("PICE", "MAR"), "SS": ("PICE", "SIT"), "SE": ("PICE", "ENG")}
COMP = ("tops_stumps", "sapling", "bark_residue", "branches", "foliage", "merch_tops", "merch_stumps")

def sp(code):
    code = (code or "").upper()
    for k in sorted(MAP, key=len, reverse=True):
        if code.startswith(k):
            return MAP[k]
    return None

def f(x):
    try: return float(x)
    except (TypeError, ValueError): return 0.0

def coef(ez, mix, vol):
    out = dict.fromkeys(COMP, 0.0); w = 0.0
    for (g, s), share in mix.items():
        try: c = coefficients("BC", ez, g, s, vol).as_dict()
        except KeyError: continue
        for k in COMP: out[k] += share * c[k]
        w += share
    return {k: v / w for k, v in out.items()} if w else None

def main(path, ez=14):
    rows = [r for r in csv.DictReader(open(path)) if r["BCLCS_LEVEL_2"] == "T" and f(r["live_m3ha"]) >= 20]
    tot = dict.fromkeys(COMP, 0.0); V = 0.0; A = 0.0; mixall = {}
    for r in rows:
        mix = {}
        for i in range(1, 7):
            k = sp(r[f"s{i}"])
            if k: mix[k] = mix.get(k, 0) + f(r[f"p{i}"]) / 100
        v, a = f(r["live_m3ha"]), f(r["ha"])
        c = coef(ez, mix, v)
        if not c: continue
        for k in COMP: tot[k] += c[k] * v * a
        for k, s_ in mix.items(): mixall[k] = mixall.get(k, 0) + s_ * v * a
        V += v * a; A += a
    stand = {k: tot[k] / V for k in COMP}
    mean_vol = V / A
    avg = coef(ez, {k: x / V for k, x in mixall.items()}, mean_vol)
    p = load_params()
    print(f"{path}: {A:,.0f} ha, {V/1e6:.2f} Mm3 live, mean {mean_vol:.0f} m3/ha")
    print(f"{'component':<14}{'stand-by-stand':>16}{'average stand':>15}")
    for k in COMP: print(f"{k:<14}{stand[k]:>16.3f}{avg[k]:>15.3f}")
    s1, s2 = sum(stand[k] for k in COMP[:5]), sum(avg[k] for k in COMP[:5])  # merch_tops/stumps already inside tops_stumps
    print(f"{'total':<14}{s1:>16.3f}{s2:>15.3f}   (avg-stand shortcut understates by {1 - s2/s1:.0%})")
    w = float(p["waste_interior_m3_ha"]["value"]) * float(p["wood_basic_density"]["value"]) / mean_vol
    print(f"waste term (interior district avg 29.84 m3/ha): {w:.3f} odt/m3")
    for case, ret, rec in (("low", 0.50, 0.35), ("base", 0.30, 0.52), ("high", 0.15, 0.75)):
        d = stand | {"residue_total": s1, "waste": w}
        print(f"recoverable {case:<5}: {recoverable_of_dict(d, ret, rec):.3f} odt/m3")

if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 14)
