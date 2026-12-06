"""How whole-tree biomass of the 2023 harvest splits into parts, and which parts each metric, model or study counts.

Usage: .venv/bin/python biomass_partition.py
Inputs : out/bc_2023/work*.gpkg (2023 cutblock x VRI 2022 pieces), the adopted residue library (src/residue_yield),
         measured merchantable waste 0.03-0.045 odt/m3 (HBS 2022-23; mid 0.0375).
Outputs: out/partition/biomass_partition.csv (odt per m3 harvested, 2023 volume-weighted), biomass_partition.png
Same stand filter, ecozones, species mixing and coast 17.5 cm volume as elasticity.py / bc_heatmap.py.
"""
from __future__ import annotations

import csv
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import sp, f  # noqa: E402
from vol175 import live as live175  # noqa: E402
from residue_yield.boudewyn import biomass  # noqa: E402
from residue_yield.coefficients import coefficients  # noqa: E402

D = HERE / "out/bc_2023"
OUT = HERE / "out/partition"; OUT.mkdir(parents=True, exist_ok=True)
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}
WASTE = 0.0375  # measured merchantable waste, odt/m3 (mid of 0.03-0.045)
PARTS = ["hauled_wood", "log_bark", "merch_tops", "merch_stumps", "small_trees", "saplings", "bark_residue", "branches", "foliage"]


def stand_parts(ez, mix, v):
    """odt per m3 by part for one stand, share-weighted over species at the stand's volume."""
    out = dict.fromkeys(PARTS, 0.0); w = 0.0
    for (g, s), share in mix.items():
        for e in (ez, 14):
            try:
                c = coefficients("BC", e, g, s, v); b = biomass("BC", e, g, s, v); break
            except KeyError:
                c = b = None
        if c is None:
            continue
        bark_total = b.bark / v
        small = c.tops_stumps - c.merch_tops - c.merch_stumps
        part = {"hauled_wood": c.merch_stemwood, "merch_tops": c.merch_tops, "merch_stumps": c.merch_stumps,
                "small_trees": small, "saplings": c.sapling, "bark_residue": c.bark_residue,
                "branches": c.branches, "foliage": c.foliage}
        # stump bark = merch_stumps - stump wood; stump wood = merch_stumps / (1 + bark/stem)
        k = b.bark / b.stemwood if b.stemwood else 0.0
        sb = c.merch_stumps - c.merch_stumps / (1 + k)
        part["log_bark"] = max(bark_total - c.bark_residue - sb, 0.0)  # total bark - residue bark - stump bark
        for kk, vv in part.items():
            out[kk] += share * vv
        w += share
    return {k: x / w for k, x in out.items()} if w else None


def main() -> None:
    tot = defaultdict(float); V = 0.0
    for wk in sorted(D.glob("work*.gpkg")):
        info = subprocess.run(["ogrinfo", "-so", str(wk), "pieces"], capture_output=True, text=True).stdout
        if "Geometry Column" not in info:
            continue
        g = next(l.split("= ")[1].strip() for l in info.splitlines() if l.startswith("Geometry Column"))
        tmp = OUT / (wk.stem + ".tmp.csv"); tmp.unlink(missing_ok=True)
        subprocess.run(["ogr2ogr", "-f", "CSV", str(tmp), str(wk), "-dialect", "SQLite", "-sql",
                        f"SELECT ST_X(ST_PointOnSurface({g})) x, ST_Y(ST_PointOnSurface({g})) y, ST_Area({g})/1e4 ha, "
                        "FEATURE_ID vri_fid, BCLCS_LEVEL_2, BEC_ZONE_CODE, LIVE_STAND_VOLUME_125 live, "
                        + ", ".join(f"SPECIES_CD_{i} s{i}, SPECIES_PCT_{i} p{i}" for i in range(1, 7)) + " FROM pieces"],
                       check=True, capture_output=True)
        for r in csv.DictReader(open(tmp)):
            ha = f(r["ha"]); v = live175(r["vri_fid"], r["BEC_ZONE_CODE"], f(r["live"]), 2022)
            if r["BCLCS_LEVEL_2"] != "T" or v < 20 or not r["x"]:
                continue
            mix = {}
            for i in range(1, 7):
                k = sp(r[f"s{i}"])
                if k:
                    mix[k] = mix.get(k, 0) + f(r[f"p{i}"]) / 100
            ez = BEC_EZ.get(r["BEC_ZONE_CODE"], 14)
            if r["BEC_ZONE_CODE"] == "BWBS" and f(r["x"]) > 1_000_000 and f(r["y"]) > 1_450_000:
                ez = 4
            p = stand_parts(ez, mix, v)
            if not p:
                continue
            m3 = v * ha; V += m3
            for k, x in p.items():
                tot[k] += x * m3
        tmp.unlink()
    per = {k: tot[k] / V for k in PARTS}
    per["merch_waste"] = WASTE
    per["hauled_wood"] -= WASTE  # waste is merchantable-size wood left on the block
    with open(OUT / "biomass_partition.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["part", "odt_per_m3", "share_of_whole_tree"])
        T = sum(per.values())
        for k, x in per.items():
            w.writerow([k, round(x, 4), round(x / T, 3)])
    print({k: round(x, 4) for k, x in per.items()}, "total", round(sum(per.values()), 4))


if __name__ == "__main__":
    main()
