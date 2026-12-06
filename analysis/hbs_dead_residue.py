"""Does salvaged dead wood leave residue? Fit grind against each mark's inventory dead share.

Usage: .venv/bin/python hbs_dead_residue.py
Inputs : out/hbs/hog_marks_all.csv (model recoverable per m3 of live volume, inventory live and dead m3 on the mark's
         blocks; ALL_YEARS=1 hbs_hog_match.py), out/hbs/hog_life_all.csv (grind and billed volume 2019-24),
         out/hbs/salvage_class_all.csv (beetle/fire class).
Outputs: out/hbs/dead_residue_summary.txt

Model: billed volume B includes dead wood; the residue model is per m3 of live volume. If a share theta of dead volume
carries no residue, expected grind per mark is k x p x B x (1 - theta x d), with p the modelled recoverable per m3, d the
inventory dead share of standing volume (dead / (live + dead)) and k a delivery factor common to all marks.
So the ratio r = grind / (p x B) has E[r] = k - k theta d. Fit by least squares weighted by p x B (the pooled form);
theta = -slope / intercept. theta = 0: dead wood carries residue like live; theta = 1: none. 90% interval from 4,000
bootstrap resamples of marks. Ratios are capped at 5 to stop a few marks with tiny billed volume from dominating.
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"
ODT, CAP = 0.40, 5.0


def fit(rows):
    r = np.array([min(x["r"], CAP) for x in rows]); d = np.array([x["d"] for x in rows]); w = np.array([x["w"] for x in rows])
    X = np.column_stack([np.ones(len(r)), d]); sw = np.sqrt(w)
    a, b = np.linalg.lstsq(X * sw[:, None], r * sw, rcond=None)[0]
    return a, b, -b / a


def main() -> None:
    m = {r["mark"]: r for r in csv.DictReader(open(H / "hog_marks_all.csv"))}
    cls = {r["mark"]: r["class"] for r in csv.DictReader(open(H / "salvage_class_all.csv"))}
    rows = []
    for r in csv.DictReader(open(H / "hog_life_all.csv")):
        mm = m.get(r["mark"])
        if not mm or mm["dead_share"] in ("", None) or r["ratio_life"] in ("", None):
            continue
        p, B = float(r["recov_per_m3"]), float(r["normal_m3_2019_24"])
        if B <= 0 or p <= 0:
            continue
        rows.append({"mark": r["mark"], "r": float(r["hog_m3_2019_24"]) * ODT / (p * B), "d": float(mm["dead_share"]), "w": p * B,
                     "cls": cls.get(r["mark"], "unclassed"), "use": float(mm["usable_share"])})
    random.seed(7)
    L = ["Grind vs inventory dead share per mark (2019-24 grind and billing; theta = share of dead volume carrying no residue)", ""]
    for lab, rs in (("All marks", rows), ("Usable share >= 0.8", [x for x in rows if x["use"] >= 0.8]),
                    ("Beetle, fire or mixed marks", [x for x in rows if x["cls"] in ("beetle", "fire", "mixed")]),
                    ("Clean marks", [x for x in rows if x["cls"] == "clean"])):
        if len(rs) < 15:
            L.append(f"{lab}: n={len(rs)} (too few)"); continue
        a, b, th = fit(rs)
        bs = sorted(fit([random.choice(rs) for _ in rs])[2] for _ in range(4000))
        d = [x["d"] for x in rs]
        L.append(f"{lab:30s} n={len(rs):3d}  dead share median {np.median(d):.2f} (IQR {np.percentile(d, 25):.2f}-{np.percentile(d, 75):.2f}, "
                 f"max {max(d):.2f})  k={a:.2f}  theta={th:+.2f} (90% {bs[200]:+.2f} to {bs[3800]:+.2f})")
    hi = [x for x in rows if x["d"] >= 0.3]; lo = [x for x in rows if x["d"] < 0.1]
    pool = lambda rs: sum(x["r"] * x["w"] for x in rs) / sum(x["w"] for x in rs)  # noqa: E731
    if hi and lo:
        L += ["", f"Pooled ratio, marks with dead share >= 0.30: {pool(hi):.0%} (n={len(hi)}); < 0.10: {pool(lo):.0%} (n={len(lo)}); "
              f"no-residue expectation for the first group about {pool(lo) * (1 - np.mean([x['d'] for x in hi])):.0%}."]
    L += ["", "Dead share is from the inventory vintage used for each mark's overlay (2015, 2018 or 2022; see hbs_hog_match.py);",
          "where the inventory postdates logging on part of a mark, dead share reflects the remaining stands."]
    (H / "dead_residue_summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
