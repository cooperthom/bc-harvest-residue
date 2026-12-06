"""Beetle and fire history of start-year cutblocks vs the inventory's dead volume and residue per m3, 2010-2023.

Usage: python disturb_compare.py
Inputs : out/spatial/disturbance/**/disturb_<Y>.csv.gz (scripts/disturb_years.sh: per cutblock, 10 km cell, area, first/last
         year of moderate+ mountain pine beetle attack (aerial overview survey) and last fire year in Y-12..Y-1),
         out/series/year_totals.json is not used; pieces come from the same overlay parts as series.py.
Outputs: out/series/disturb_compare.csv, disturb_compare_summary.txt

Per year: share of cut area beetle-hit or burned vs the inventory dead share of volume. Per 10 km cell and year: beetle-hit
share of cut area vs inventory dead share and gross residue per m3; the slope of dead share on beetle share by inventory
vintage shows whether older inventories record the kill.
"""
from __future__ import annotations

import csv
import gzip
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import coef, f  # noqa: E402
from series import parts, RES, BEC_EZ, COAST  # noqa: E402
from series_analysis import rows as piece_rows  # noqa: E402

OUT = HERE / "out/series"


def disturb(year: int):
    fs = sorted((HERE / "out/spatial/disturbance").glob(f"**/disturb_{year}.csv.gz"))
    cell = defaultdict(lambda: [0.0, 0.0, 0.0])
    if not fs:
        return None
    with gzip.open(fs[-1], "rt") as fh:
        for r in csv.DictReader(fh):
            c = cell[(int(r["cx"]), int(r["cy"]))]; ha = float(r["ha"])
            c[0] += ha; c[1] += ha * (r["ibm_first"] != ""); c[2] += ha * (r["fire_year"] != "")
    return cell


def main() -> None:
    out, L = [], ["Beetle (moderate+ attack, 12 years before harvest) and fire vs inventory dead share, start-year cutblocks", "",
                  f"{'year':>5}{'VRI':>6}{'beetle':>8}{'burned':>8}{'dead/vol':>10}{'dead/beetle':>12}{'slope':>8}{'cells':>7}"
                  f"{'odt/m3 hit':>11}{'odt/m3 not':>11}"]
    for y in range(2010, 2024):
        D = disturb(y)
        if D is None or not parts(y):
            continue
        P = defaultdict(lambda: [0.0, 0.0, 0.0])  # live m3, dead m3, gross odt per cell
        for r, bec, v, ha, mix, ez in piece_rows(y):
            c = coef(ez, mix, v) or coef(14, mix, v)
            if not c:
                continue
            p = P[(int(r["cx"]), int(r["cy"]))]
            p[0] += v * ha; p[1] += f(r["dead"]) * ha
            p[2] += (c["tops_stumps"] + c["sapling"] + c["bark_residue"] + c["branches"]) * v * ha
        cells = [k for k in P if k in D and D[k][0] > 20 and P[k][0] > 0]
        bs = np.array([D[k][1] / D[k][0] for k in cells]); ds = np.array([P[k][1] / (P[k][0] + P[k][1]) for k in cells])
        w = np.array([P[k][0] for k in cells])
        X = np.column_stack([np.ones(len(bs)), bs]); W = np.sqrt(w)
        slope = float(np.linalg.lstsq(X * W[:, None], ds * W, rcond=None)[0][1])
        hit = [k for k in cells if D[k][1] / D[k][0] >= 0.5]; nh = [k for k in cells if D[k][1] / D[k][0] < 0.1]
        pm = lambda ks: sum(P[k][2] for k in ks) / sum(P[k][0] for k in ks) if ks else float("nan")  # noqa: E731
        tot = sum(D[k][0] for k in D); bh = sum(D[k][1] for k in D) / tot; fb = sum(D[k][2] for k in D) / tot
        dead = sum(p[1] for p in P.values()) / sum(p[0] + p[1] for p in P.values())
        row = {"year": y, "vri": y - 1, "beetle_share": round(bh, 3), "burned_share": round(fb, 3), "vri_dead_share": round(dead, 3),
               "dead_over_beetle": round(dead / bh, 2) if bh else "", "cell_slope_dead_on_beetle": round(slope, 2), "cells": len(cells),
               "odt_m3_beetle_cells": round(pm(hit), 4), "odt_m3_clean_cells": round(pm(nh), 4)}
        out.append(row)
        L.append(f"{y:>5}{y - 1:>6}{bh:>8.1%}{fb:>8.1%}{dead:>10.1%}{row['dead_over_beetle']:>12}{slope:>8.2f}{len(cells):>7}"
                 f"{row['odt_m3_beetle_cells']:>11.3f}{row['odt_m3_clean_cells']:>11.3f}")
        print(L[-1], flush=True)
    with open(OUT / "disturb_compare.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(out[0])); wr.writeheader(); wr.writerows(out)
    L += ["", "slope: volume-weighted fit across 10 km cells of inventory dead share on beetle-hit share of cut area.",
          "odt/m3: gross residue per m3 of live volume in cells with >= 50% vs < 10% of cut area beetle-hit."]
    (OUT / "disturb_compare_summary.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
