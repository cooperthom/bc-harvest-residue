"""Bush grind vs model per cubic metre: uses every matched timber mark, not only those whose mapped area is complete.

Usage: .venv/bin/python hbs_hog_perm3.py   (after hbs_hog_match.py and hbs_hog_check.py)
Inputs : out/hbs/hog_marks.csv (model per m3 of standing live volume on each mark's mapped stands),
         out/hbs/hog_check.csv (P480 cruise volume, area check), out/hbs/hbs_<district>.csv (normal billing by mark, 2022-23)
Outputs: out/hbs/hog_perm3.csv, hog_perm3_summary.txt

Why. Area-based comparison needs a mark's mapped blocks to cover everything it logged; 70 of 123 marks fail that test.
Residue per m3 depends on the stands, not on how much of them is mapped, so here the mark's own volume scales the
model: expected recoverable = model recoverable per m3 (mapped stands) x the mark's volume. Two volumes bound timing:
  billed  normal scaled volume 2022-23, the same window as the grind (grind lagging logging inflates the ratio)
  cruise  the mark's cruise volume from its Timber Mark Information page (whole mark; grind outside 2022-23 lowers it)
Assumes the mapped stands represent the mark's stands. Grind from road permits, decks or non-block sources stays in
the numerator, so ratios remain an upper bound for those marks.
"""
from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"


def billed_normal() -> dict[str, float]:
    v = defaultdict(float)
    for fn in sorted(H.glob("hbs_*.csv")):
        if fn.name in ("hbs_hog.csv", "hbs_flows.csv", "hbs_reports.csv"):
            continue
        for r in csv.DictReader(open(fn)):
            if r["unit_type"] == "MARK" and r["billing_type"] == "Normal" and r["month"][:4] in ("2022", "2023"):
                v[r["unit"]] += float(r["m3"] or 0)
    return v


def main() -> None:
    billed = billed_normal()
    chk = {r["mark"]: r for r in csv.DictReader(open(H / "hog_check.csv"))}
    rows = []
    for r in csv.DictReader(open(H / "hog_marks.csv")):
        pm = float(r["model_recov_mid_per_m3"] or 0)
        if not pm:
            continue
        c = chk.get(r["mark"], {})
        b, cr = billed.get(r["mark"], 0.0), float(c.get("cruise_m3") or 0)
        hog = float(r["hog_odt"])
        rows.append({"mark": r["mark"], "district": r["district"], "area_ok": c.get("area_ok", ""),
                     "area_ratio": c.get("area_ratio", ""), "hog_odt": hog, "recov_per_m3": pm,
                     "billed_m3": round(b), "cruise_m3": round(cr),
                     "ratio_billed": round(hog / (pm * b), 3) if b > 0 else "",
                     "ratio_cruise": round(hog / (pm * cr), 3) if cr > 0 else "",
                     "billed_over_cruise": round(b / cr, 2) if cr > 0 and b > 0 else ""})
    with open(H / "hog_perm3.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    def stats(rs, key, vol):
        rs = [r for r in rs if r[key] != ""]
        if not rs:
            return "  (none)"
        pooled = sum(r["hog_odt"] for r in rs) / sum(r["recov_per_m3"] * r[vol] for r in rs)
        q = statistics.quantiles([r[key] for r in rs], n=4)
        return (f"  n={len(rs):3d}  pooled {pooled:5.0%}  median {statistics.median(r[key] for r in rs):5.0%}  "
                f"IQR {q[0]:.0%}-{q[2]:.0%}  above 100%: {sum(r[key] > 1 for r in rs)}")

    ok = [r for r in rows if r["area_ok"] == "True"]
    bad = [r for r in rows if r["area_ok"] != "True"]
    L = ["Bush grind 2022-23 vs modelled recoverable residue (mid recovery), scaled per m3 by each mark's own volume", ""]
    for lab, rs in (("All matched marks", rows), ("Area-consistent marks (0.8-1.25x)", ok), ("Area-mismatched marks", bad)):
        L += [lab, " denominator = billed normal volume 2022-23:", stats(rs, "ratio_billed", "billed_m3"),
              " denominator = cruise volume (whole mark):", stats(rs, "ratio_cruise", "cruise_m3"), ""]
    bc = [r["billed_over_cruise"] for r in rows if r["billed_over_cruise"] != ""]
    L += [f"Billed 2022-23 / cruise volume per mark: median {statistics.median(bc):.2f} (IQR "
          f"{statistics.quantiles(bc, n=4)[0]:.2f}-{statistics.quantiles(bc, n=4)[2]:.2f}); values well below 1 mean much of the",
          "mark was logged outside 2022-23, so grind in the window may come from earlier logging (billed ratio too high).",
          "Area-based reference (hog_check_summary.txt): 53 area-consistent marks 80%, all 123 marks 50%."]
    (H / "hog_perm3_summary.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
