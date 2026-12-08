"""Normalized cross-study comparison of BC harvest residue by ecozone (per ha harvested).

Usage: python normalized_compare.py [barrette_bc.gpkg]   (default ../data/barrette2018/bc.gpkg, scripts/fetch_barrette.sh)
Inputs : 2023 overlay tables (out/spatial/overlay/2023, via series_analysis.rows), Barrette GeoPackage
Outputs: out/normalized/normalized_table.csv, normalized_table.md, normalized_compare.png

Rule: recompute this study's estimate in each study's definition (sum only matching components), undo published
net-downs, and compare per ha harvested within ecozones. This study's ecozone comes from BEC zone (as in series.py).

Published values used (gross = netted x 2; 1 kg/m2 = 10 t/ha):
  Dymond et al. (2010) FEM, Table 4, clearcut residue (tops, branches, foliage; no stumps), 2005-2020 projection.
  Mansuy et al. (2017) B&B, Table 1, harvest residue (branches + foliage), 2002-2011 observed (MODIS).
  Barrette et al. (2018) NRCan maps, branches + foliage, 1985-2015 cut rate, read at the cells where we harvested in 2023.
"""
from __future__ import annotations

import csv
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tsa_residue import coef, sp, f  # noqa: E402

BGPKG = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "data/barrette2018/bc.gpkg"
OUT = HERE / "out/normalized"
OUT.mkdir(parents=True, exist_ok=True)
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}
EZ_NAME = {13: "Pacific Maritime", 14: "Montane Cordillera", 12: "Boreal Cordillera", 9: "Boreal Plains", 4: "Taiga Plains"}
# netted kg/m2 per ha harvested -> gross odt/ha = x 20
DYMOND = {13: 6.7, 14: 3.1, 12: 3.6, 9: 3.5, 4: 5.3}
MANSUY = {13: 3.1, 14: 1.9, 12: 1.4, 9: 0.9, 4: 0.7}
COMPS = ("tops_stumps", "sapling", "bark_residue", "branches", "foliage", "merch_stumps")
WASTE = 0.0375  # measured merchantable waste, odt per m3 harvested (HBS 2022-23); stands in for stem left on site

# 1. 2023 harvested pieces (yearly overlay tables, scripts/residue_year.sh YEAR=2023) with ecozone and all components.
#    The tables locate each piece by its 10 km cell; the piece is placed at the cell centre for the map join.
from series_analysis import rows as piece_rows  # noqa: E402

pts = OUT / "pieces_components.csv"
with open(pts, "w", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["x", "y", "ez", "ha", "m3", *COMPS])
    for r, bec, v, ha, mix, ez in piece_rows(2023):
        c = coef(ez, mix, v) or coef(14, mix, v)
        if not c:
            continue
        m3 = v * ha
        w.writerow([int(r["cx"]) * 10000 + 5000, int(r["cy"]) * 10000 + 5000, ez, round(ha, 4), round(m3, 1),
                    *(round(c[k] * m3, 3) for k in COMPS)])

# 2. Barrette per-ha value at the cell holding each piece
work = OUT / "join.gpkg"
work.unlink(missing_ok=True)
subprocess.run(["ogr2ogr", "-f", "GPKG", str(work), str(BGPKG), "barrette", "-nln", "barrette"], check=True)
subprocess.run(["ogr2ogr", "-f", "GPKG", "-update", str(work), str(pts), "-nln", "ours", "-oo", "X_POSSIBLE_NAMES=x",
                "-oo", "Y_POSSIBLE_NAMES=y", "-oo", "AUTODETECT_TYPE=YES", "-a_srs", "EPSG:3005"], check=True)
joined = OUT / "pieces_barrette.csv"
sql = ("SELECT o.ez, o.ha, o.m3, o.tops_stumps, o.sapling, o.bark_residue, o.branches, o.foliage, o.merch_stumps, "
       "(b.BranchBr + b.BranchNe + b.FoliageBr + b.FoliageNe) / b.totCut AS b_bf_ha "
       "FROM ours o LEFT JOIN barrette b ON ST_Intersects(b.Shape, o.geom) AND b.totCut > 0 "
       "AND b.OBJECTID IN (SELECT id FROM rtree_barrette_Shape r WHERE r.minx <= ST_X(o.geom) AND r.maxx >= ST_X(o.geom) "
       "AND r.miny <= ST_Y(o.geom) AND r.maxy >= ST_Y(o.geom))")
subprocess.run(["ogr2ogr", "-f", "CSV", str(joined), str(work), "-dialect", "SQLite", "-sql", sql], check=True)

S = defaultdict(lambda: defaultdict(float))
for r in csv.DictReader(open(joined)):
    ez = int(f(r["ez"]))
    for key in ("all", ez):
        s = S[key]
        ha = f(r["ha"])
        s["ha"] += ha; s["m3"] += f(r["m3"])
        for k in COMPS:
            s[k] += f(r[k])
        if r["b_bf_ha"] not in ("", None):
            s["b_ha"] += ha; s["b_bf"] += f(r["b_bf_ha"]) * ha

rows = []
for key in (13, 14, 12, 9, 4, "all"):
    s = S[key]
    if not s["ha"]:
        continue
    ha = s["ha"]
    bf = (s["branches"] + s["foliage"]) / ha
    # Dymond et al. (2010, sect. 2.2): above-ground biomass left on site (slash: tops, branches, foliage; the model leaves 15% of
    # merchantable stemwood), no stumps. Here: residue without stumps + foliage + measured merchantable waste.
    tops_hi = (s["branches"] + s["foliage"] + s["tops_stumps"] - s["merch_stumps"] + s["sapling"] + s["bark_residue"] + WASTE * s["m3"]) / ha
    excl_fol = (s["tops_stumps"] + s["sapling"] + s["bark_residue"] + s["branches"]) / ha
    name = EZ_NAME.get(key, "BC, area-weighted") if key != "all" else "BC, area-weighted"
    if key == "all":
        dy = sum(DYMOND[e] * 20 * S[e]["ha"] for e in DYMOND if S[e]["ha"]) / ha
        ma = sum(MANSUY[e] * 20 * S[e]["ha"] for e in MANSUY if S[e]["ha"]) / ha
    else:
        dy, ma = DYMOND[key] * 20, MANSUY[key] * 20
    ba = s["b_bf"] / s["b_ha"] if s["b_ha"] else float("nan")
    rows.append({
        "ecozone": name, "our_ha_2023": round(ha), "our_m3_per_ha": round(s["m3"] / ha),
        "ours_branch_foliage": round(bf, 1), "barrette_branch_foliage": round(ba, 1), "mansuy_branch_foliage": round(ma, 1),
        "ours_dymond_def_low": round(bf, 1), "ours_dymond_def_high": round(tops_hi, 1), "dymond_tops_branch_foliage": round(dy, 1),
        "ours_gross_excl_foliage": round(excl_fol, 1),
        "ratio_ours_barrette": round(bf / ba, 2) if ba == ba else "",
        "ratio_ours_mansuy": round(bf / ma, 2),
        "ratio_dymond_range": f"{bf / dy:.2f}-{tops_hi / dy:.2f}",
    })

cols = list(rows[0])
with open(OUT / "normalized_table.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)

md = ["| Ecozone | Our 2023 ha | Our m³/ha | Branches+foliage: ours | Barrette | Mansuy | Dymond definition: ours (branches+foliage – full) | Dymond |",
      "|---|---|---|---|---|---|---|---|"]
for r in rows:
    md.append(f"| {r['ecozone']} | {r['our_ha_2023']:,} | {r['our_m3_per_ha']} | {r['ours_branch_foliage']} | "
              f"{r['barrette_branch_foliage']} | {r['mansuy_branch_foliage']} | "
              f"{r['ours_dymond_def_low']}–{r['ours_dymond_def_high']} | {r['dymond_tops_branch_foliage']} |")
(OUT / "normalized_table.md").write_text("\n".join(md) + "\n\nUnits: gross odt per ha harvested. Published net-downs undone (x2).\n")
print("\n".join(md))

# 3. figure: grouped bars per ecozone (gross odt/ha)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5), dpi=170, gridspec_kw={"width_ratios": [3, 2]})
labs = [r["ecozone"].replace(" ", "\n", 1) for r in rows]
x = range(len(rows))
wdt = 0.26
a1.bar([i - wdt for i in x], [r["ours_branch_foliage"] for r in rows], wdt, label="This study (2023)", color="#2b6c8f")
a1.bar(list(x), [r["barrette_branch_foliage"] for r in rows], wdt, label="Barrette et al. 2018 (same cells)", color="#9cc3d5")
a1.bar([i + wdt for i in x], [r["mansuy_branch_foliage"] for r in rows], wdt, label="Mansuy et al. 2017", color="#d9d9d9", edgecolor="#888")
a1.set_xticks(list(x)); a1.set_xticklabels(labs, fontsize=8.5)
a1.set_ylabel("Branches + foliage, gross odt per ha harvested")
a1.set_title("Same definition: branches + foliage", fontsize=10.5)
a1.legend(fontsize=8, frameon=False)
a1.spines[["top", "right"]].set_visible(False)
a2.bar([i - 0.2 for i in x], [r["ours_dymond_def_high"] for r in rows], 0.4, color="#cfe0ea", label="This study, Dymond definition (no stumps, + waste)")
a2.bar([i - 0.2 for i in x], [r["ours_dymond_def_low"] for r in rows], 0.4, color="#2b6c8f", label="This study, branches + foliage (lower)")
a2.bar([i + 0.2 for i in x], [r["dymond_tops_branch_foliage"] for r in rows], 0.4, color="#e0a458", label="Dymond et al. 2010 (gross)")
a2.set_xticks(list(x)); a2.set_xticklabels(labs, fontsize=8.5)
a2.set_title("Dymond's definition: above-ground slash, no stumps", fontsize=10.5)
a2.legend(fontsize=7.5, frameon=False)
a2.spines[["top", "right"]].set_visible(False)
fig.text(0.01, -0.02, "Published net-downs undone (×2). Ecozone of this study's stands assigned from BEC zone. Barrette values read at the 10 km cells containing our 2023 harvest. "
         "Dymond: 2005–2020 projection; Mansuy: 2002–2011 MODIS; Barrette: 1985–2015 cut rate.", fontsize=7.5, color="#444")
fig.tight_layout()
fig.savefig(OUT / "normalized_compare.png", bbox_inches="tight")
print("figure ->", OUT / "normalized_compare.png")
