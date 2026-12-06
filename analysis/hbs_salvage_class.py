"""Do beetle- and fire-salvage marks leave residue like other marks? Billing check by disturbance class.

Usage: .venv/bin/python hbs_salvage_class.py [disturb_csv]
Inputs : mark_blocks_disturb.csv.gz (scripts/disturb_points.sh: per FTEN block point, years of moderate+ mountain
         pine beetle attack and last fire year in the 12 years before harvest start), out/hbs/hog_life.csv (grind vs
         modelled recoverable, 2019-24), out/hbs/hbs_<district>.csv (2022-23 waste and normal billing by mark).
Outputs: out/hbs/salvage_class.csv, salvage_class_summary.txt

Marks are classed by area-weighted share of their blocks: beetle (>= 50% of area attacked), fire (>= 50% burned), clean
(< 10% of either), mixed (the rest). The model's recoverable per m3 is computed on live inventory volume, while billed
volume includes salvaged dead wood. If dead wood carries residue like live, the grind ratio is the same across classes;
if it carries none, salvage marks fall to roughly (1 - dead share) of the clean ratio.
"""
from __future__ import annotations

import csv
import os
import gzip
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"
SUF = "_all" if os.environ.get("ALL_YEARS") == "1" else ""
SRCS = [Path(a) for a in sys.argv[1:]] or sorted((HERE / "out/spatial/disturb_points").glob("**/*_disturb.csv.gz"))


def main() -> None:
    A = defaultdict(lambda: [0.0, 0.0, 0.0])
    seen = set()
    for src in SRCS:  # several point sets (waste-matched blocks, grind-mark blocks); a mark is taken from the first set holding it
        new = set()
        for r in csv.DictReader(gzip.open(src, "rt")):
            if r["mark"] in seen:
                continue
            new.add(r["mark"]); a = A[r["mark"]]; ha = float(r["ha"] or 0)
            a[0] += ha; a[1] += ha * (int(r["ibm_years"]) > 0); a[2] += ha * (r["fire_year"] != "")
        seen |= new
    cls = {}
    for m, (ha, b, fi) in A.items():
        if ha <= 0:
            continue
        b, fi = b / ha, fi / ha
        cls[m] = ("beetle" if b >= 0.5 else "fire" if fi >= 0.5 else "clean" if b < 0.1 and fi < 0.1 else "mixed", b, fi)
    waste, norm = defaultdict(float), defaultdict(float)
    for fn in sorted(H.glob("hbs_*.csv")):
        if fn.name in ("hbs_hog.csv", "hbs_flows.csv", "hbs_reports.csv", "hbs_span.csv"):
            continue
        for r in csv.DictReader(open(fn)):
            if r["unit_type"] == "MARK" and r["month"][:4] in ("2022", "2023"):
                if r["billing_type"] == "Waste":
                    waste[r["unit"]] += float(r["m3"] or 0)
                elif r["billing_type"] == "Normal":
                    norm[r["unit"]] += float(r["m3"] or 0)
    hog = {r["mark"]: r for r in csv.DictReader(open(H / f"hog_life{SUF}.csv"))}
    rows = []
    for m, (c, b, fi) in cls.items():
        h = hog.get(m, {})
        rows.append({"mark": m, "class": c, "beetle_share": round(b, 2), "burned_share": round(fi, 2),
                     "waste_m3": round(waste.get(m, 0)), "normal_m3": round(norm.get(m, 0)),
                     "waste_share": round(waste[m] / (waste[m] + norm[m]), 3) if norm.get(m, 0) > 0 else "",
                     "grind_ratio": h.get("ratio_life", ""), "grind_m3": h.get("hog_m3_2019_24", ""),
                     "recov_per_m3": h.get("recov_per_m3", ""), "billed_2019_24": h.get("normal_m3_2019_24", "")})
    with open(H / f"salvage_class{SUF}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    L = ["Billing by disturbance class of each mark's blocks (moderate+ beetle attack or fire in the 12 years before harvest)", "",
         f"{'class':8}{'marks':>7}{'waste marks':>12}{'waste pooled':>13}{'waste median':>13}{'grind marks':>12}{'grind pooled':>13}{'grind median':>13}"]
    for c in ("clean", "mixed", "beetle", "fire"):
        rs = [r for r in rows if r["class"] == c]
        ws = [r for r in rs if r["waste_share"] != "" and r["normal_m3"] >= 1000]
        gs = [r for r in rs if r["grind_ratio"] not in ("", None)]
        wp = sum(r["waste_m3"] for r in ws) / sum(r["waste_m3"] + r["normal_m3"] for r in ws) if ws else float("nan")
        wm = statistics.median(r["waste_share"] for r in ws) if ws else float("nan")
        gp = (sum(float(r["grind_m3"]) * 0.4 for r in gs) / sum(float(r["recov_per_m3"]) * float(r["billed_2019_24"]) for r in gs)) if gs else float("nan")
        gm = statistics.median(float(r["grind_ratio"]) for r in gs) if gs else float("nan")
        L.append(f"{c:8}{len(rs):>7}{len(ws):>12}{wp:>13.1%}{wm:>13.1%}{len(gs):>12}{gp:>13.0%}{gm:>13.0%}")
    L += ["", "waste share = billed merchantable waste / (waste + normal), 2022-23, marks with >= 1,000 m3 normal billing.",
          "grind = Hogged Tree Material x 0.40 odt/m3 over 2019-24 / (model recoverable per m3 of live volume x billed 2019-24 volume).",
          "If salvaged dead wood carried no residue, beetle and fire marks would fall to about (1 - dead share) of the clean grind ratio."]
    (H / f"salvage_class{SUF}_summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
