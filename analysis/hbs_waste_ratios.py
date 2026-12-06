"""Waste as a share of scaled harvest, by district and for block-matched timber marks.

Usage: .venv/bin/python hbs_waste_ratios.py <name>=<hbs_parse csv> [<name>=<csv> ...]
       e.g. Cascades=out/hbs/hbs_Cascades.csv NorthIsland=out/hbs/hbs_NorthIsland.csv
Writes out/hbs/ften_<name>.gpkg (FTEN cut blocks for the marks; cached) and out/hbs/waste_ratios.csv.

District ratio: all waste billed / all normal-billed volume, per calendar year, marks grouped by district harvested.
Matched ratio: marks whose FTEN blocks all started >= 2022-01-01 and ended <= 2023-06-30, with normal volume;
waste and normal summed over all years in the CSV (2022-2023, plus 2024 waste where requested).
"""
from __future__ import annotations

import csv
import statistics
import subprocess
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"
WFS = ("https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json&srsName=EPSG:3005"
       "&typeName=pub:WHSE_FOREST_TENURE.FTEN_CUT_BLOCK_POLY_SVW&count=10000&CQL_FILTER=")
D0, D1 = "2022-01-01", "2023-06-30"


def ften(name: str, marks: list[str]) -> dict:
    g = H / f"ften_{name}.gpkg"
    if g.exists() and (H / f"ften_{name}.partial").exists():
        g.unlink()
    if not g.exists():
        (H / f"ften_{name}.partial").touch()
        for i in range(0, len(marks), 60):
            q = urllib.parse.quote("TIMBER_MARK IN (%s)" % ",".join("'" + m.replace("'", "''") + "'" for m in marks[i:i + 60]))
            page = H / "page.json"
            subprocess.run(["curl", "-sSfL", "--retry", "4", "--retry-all-errors", "-m", "600", "-o", str(page), WFS + q], check=True)
            subprocess.run(["ogr2ogr", "-f", "GPKG", *(["-update", "-append"] if g.exists() else []), str(g), str(page),
                            "-nln", "ften", "-nlt", "PROMOTE_TO_MULTI"], check=True)
            page.unlink()
        (H / f"ften_{name}.partial").unlink()
    out = subprocess.run(["ogr2ogr", "-f", "CSV", "/vsistdout/", str(g), "-dialect", "SQLite", "-sql",
                          "SELECT TIMBER_MARK m, round(sum(ST_Area(geom))/1e4,1) ha, min(DISTURBANCE_START_DATE) d0, "
                          "max(DISTURBANCE_END_DATE) d1 FROM ften GROUP BY TIMBER_MARK"], capture_output=True, text=True, check=True).stdout
    return {r["m"]: r for r in csv.DictReader(out.splitlines())}


rows = []
for arg in sys.argv[1:]:
    name, path = arg.split("=", 1)
    N, W = defaultdict(float), defaultdict(float)
    NY, WY = defaultdict(float), defaultdict(float)
    for r in csv.DictReader(open(HERE / path)):
        if r["unit_type"] != "MARK":
            continue
        y = r["month"][:4]
        if r["billing_type"] == "Waste":
            W[r["unit"]] += float(r["m3"]); WY[y] += float(r["m3"])
        else:
            N[r["unit"]] += float(r["m3"]); NY[y] += float(r["m3"])
    f = ften(name, sorted(set(N) | set(W)))
    sel = [k for k, r in f.items() if r["d0"] and r["d1"] and r["d0"] >= D0 and r["d1"] <= D1 and N.get(k, 0) > 0]
    ws = sum(W.get(k, 0) for k in sel); ns = sum(N[k] for k in sel); ha = sum(float(f[k]["ha"]) for k in sel)
    rr = sorted(W.get(k, 0) / N[k] for k in sel)
    q = statistics.quantiles(rr, n=4) if len(rr) > 3 else [float("nan")] * 3
    row = {"district": name,
           **{f"district_ratio_{y}": round(WY[y] / NY[y], 4) for y in sorted(NY) if WY.get(y)},
           "marks_with_blocks": len(f), "matched_marks": len(sel), "matched_zero_waste": sum(1 for k in sel if W.get(k, 0) == 0),
           "matched_ha": round(ha), "matched_scaled_m3": round(ns), "matched_waste_m3": round(ws),
           "matched_pooled": round(ws / ns, 4) if ns else "", "matched_median": round(statistics.median(rr), 4) if rr else "",
           "matched_q1": round(q[0], 4), "matched_q3": round(q[2], 4),
           "scaled_m3_per_ha": round(ns / ha, 1) if ha else "", "waste_m3_per_ha": round(ws / ha, 1) if ha else ""}
    rows.append(row)
    print(row)

cols = sorted({k for r in rows for k in r}, key=lambda c: (not c.startswith("district"), c))
with open(H / "waste_ratios.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
print("wrote", H / "waste_ratios.csv")
