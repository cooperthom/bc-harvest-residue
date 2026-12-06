"""Correct 2010-2011 for inventory lag in recording beetle kill, using the beetle map.

Usage: .venv/bin/python vri_lag_correct.py
Inputs : overlay pieces and disturbance tables (see series.py, disturb_compare.py), harvest_history_bc.csv.
Outputs: out/series/vri_lag_correct.csv, vri_lag_correct_summary.txt

The 2009 and 2010 inventories record about half the dead volume per unit of beetle exposure that the 2011-2012
inventories do, for cutblocks with the same exposure (~59% of area moderate+ attacked). Correction, per 10 km cell:
fit dead share = a + b x beetle-hit share across cells in the reference years (2012-2013, volume weighted); in each
2010-2011 cell where the inventory dead share is below the fitted value, move that much of the cell's standing volume
from live to dead (every piece's live m3/ha scaled by the same factor), and rerun the residue model on the reduced live
volume. Gross residue is then per m3 of corrected live volume times the actual harvest, as in series.py.
"""
from __future__ import annotations

import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import coef, f  # noqa: E402
from series import parts  # noqa: E402
from series_analysis import rows as piece_rows  # noqa: E402
from disturb_compare import disturb  # noqa: E402

OUT = HERE / "out/series"
REF, FIX = (2012, 2013), (2010, 2011)
GROSS = ("tops_stumps", "sapling", "bark_residue", "branches")


def pieces(y):
    out = []
    for r, bec, v, ha, mix, ez in piece_rows(y):
        out.append(((int(r["cx"]), int(r["cy"])), v, f(r["dead"]), ha, mix, ez))
    return out


def per_cell(ps):
    P = defaultdict(lambda: [0.0, 0.0])
    for k, v, d, ha, *_ in ps:
        P[k][0] += v * ha; P[k][1] += d * ha
    return P


def gross(ps, scale=None):
    m3 = g = 0.0
    for k, v, d, ha, mix, ez in ps:
        s = scale.get(k, 1.0) if scale else 1.0
        vv = v * s
        if vv < 20:
            continue
        c = coef(ez, mix, vv) or coef(14, mix, vv)
        if not c:
            continue
        m3 += vv * ha; g += sum(c[x] for x in GROSS) * vv * ha
    return g / m3, m3


def main() -> None:
    harv = {int(r["year"]): float(r["total_harvest_mm3"]) for r in csv.DictReader(open(HERE / "harvest_history_bc.csv"))}
    xs, ys, ws = [], [], []
    for y in REF:
        D, P = disturb(y), per_cell(pieces(y))
        for k, (live, dead) in P.items():
            if k in D and D[k][0] > 20 and live > 0:
                xs.append(D[k][1] / D[k][0]); ys.append(dead / (live + dead)); ws.append(live)
    X = np.column_stack([np.ones(len(xs)), xs]); W = np.sqrt(np.array(ws))
    a, b = np.linalg.lstsq(X * W[:, None], np.array(ys) * W, rcond=None)[0]
    L = [f"Inventory lag correction for 2010-2011 (reference fit {REF[0]}-{REF[1]}: dead share = {a:.3f} + {b:.3f} x beetle-hit share, "
         f"{len(xs)} cell-years)", "",
         f"{'year':>5}{'dead obs':>10}{'dead fit':>10}{'odt/m3 obs':>12}{'odt/m3 fix':>12}{'gross obs':>11}{'gross fix':>11}{'recov fix':>11}"]
    rows = []
    for y in FIX + REF:
        D, ps = disturb(y), pieces(y)
        P = per_cell(ps); scale = {}
        dead0 = sum(p[1] for p in P.values()); tot = sum(p[0] + p[1] for p in P.values())
        dead1 = 0.0
        for k, (live, dead) in P.items():
            t = live + dead; obs = dead / t if t else 0.0
            tgt = a + b * (D[k][1] / D[k][0]) if k in D and D[k][0] > 0 else obs
            if y in FIX and tgt > obs:
                scale[k] = (1 - tgt) / (1 - obs); dead1 += tgt * t
            else:
                dead1 += dead
        pm0, _ = gross(ps); pm1, _ = gross(ps, scale if y in FIX else None)
        sr = {int(r["year"]): r for r in csv.DictReader(open(OUT / "series.csv"))}[y]
        rec_ratio = float(sr["recoverable_x_actual_harvest_mt"]) / float(sr["gross_x_actual_harvest_mt"])
        row = {"year": y, "dead_obs": round(dead0 / tot, 3), "dead_fixed": round(dead1 / tot, 3), "odt_m3_obs": round(pm0, 4),
               "odt_m3_fixed": round(pm1, 4), "gross_obs_mt": round(pm0 * harv[y], 2), "gross_fixed_mt": round(pm1 * harv[y], 2),
               "recov_fixed_mt": round(pm1 * harv[y] * rec_ratio, 2)}
        rows.append(row)
        L.append(f"{y:>5}{row['dead_obs']:>10.1%}{row['dead_fixed']:>10.1%}{pm0:>12.4f}{pm1:>12.4f}{row['gross_obs_mt']:>11.2f}"
                 f"{row['gross_fixed_mt']:>11.2f}{row['recov_fixed_mt']:>11.2f}")
        print(L[-1], flush=True)
    with open(OUT / "vri_lag_correct.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    # elasticity with corrected 2010-2011
    sr = list(csv.DictReader(open(OUT / "series.csv"))); fix = {r["year"]: r for r in rows}
    x, yl, yd = [], [], []
    for r in sr:
        yy = int(r["year"]); g = fix[yy]["gross_fixed_mt"] if yy in FIX else float(r["gross_x_actual_harvest_mt"])
        d = fix[yy]["dead_fixed"] if yy in FIX else float(r["dead_share_of_volume"])
        x.append(math.log(float(r["actual_harvest_mm3"]))); yl.append(math.log(g)); yd.append(math.log(g * (1 - d)))
    for lab, Y in (("dead volume carries residue like live", yl), ("dead volume carries no residue", yd)):
        n = len(x); mx, my = sum(x) / n, sum(Y) / n; sxx = sum((u - mx) ** 2 for u in x)
        bb = sum((u - mx) * (v - my) for u, v in zip(x, Y)) / sxx
        se = math.sqrt(sum((v - my - bb * (u - mx)) ** 2 for u, v in zip(x, Y)) / (n - 2) / sxx)
        L.append(f"Elasticity 2010-2023 with corrected 2010-2011 ({lab}): {bb:.2f} (SE {se:.2f})")
    L += ["", "Reference years are shown with the fit applied to nothing (obs = fix) as a check.",
          "Recoverable uses each year's recoverable/gross ratio from series.csv."]
    (OUT / "vri_lag_correct_summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L[-6:]))


if __name__ == "__main__":
    main()
