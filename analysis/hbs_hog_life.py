"""Bush grind vs modelled recoverable residue over each mark's billed life, 2019-2024 (timing check).

Usage: .venv/bin/python hbs_hog_life.py
Inputs : out/hbs/pdf/<request>.pdf for the requests in out/hbs/rollout_span_requests.csv (hbs_rollout.sh with
         ROLLOUT_KIND=span: normal billing and Hogged Tree Material by mark, 2019-2021 and 2024), the 2022-23 reports
         already parsed (hbs_<district>.csv normal, hbs_hog.csv grind), out/hbs/hog_marks.csv and hog_check.csv.
Outputs: out/hbs/hbs_span.csv (parsed), hog_life.csv, hog_life_summary.txt

The 2022-23 check divides grind in the window by logging in the window, but grinding lags logging, so marks logged
before 2022 and ground in 2022-23 inflate it. Here both sides are summed over 2019-2024 for the same marks: grind
(m3 x 0.40 odt/m3) / (modelled recoverable per m3 at mid recovery x billed normal volume).
Marks are the 2022-23 grind marks (hog_marks.csv); marks ground only in 2019-21 or 2024 are not in the sample.
"""
from __future__ import annotations

import csv
import os
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"
ODT = 0.40
SUF = "_all" if os.environ.get("ALL_YEARS") == "1" else ""  # _all: every mark with grind in 2019-24 (hog_marks_all.csv)


def parse_span() -> Path:
    out = H / "hbs_span.csv"
    reqs = [l.split(",")[0] for l in open(H / "rollout_span_requests.csv") if l.strip()]
    pdfs = [str(H / "pdf" / f"{r}.pdf") for r in reqs if (H / "pdf" / f"{r}.pdf").exists()]
    subprocess.run([sys.executable, str(HERE / "hbs_parse.py"), str(out), *pdfs], check=True, capture_output=True)
    return out


def main() -> None:
    kind = {l.split(",")[0]: l.strip().split(",")[4] for l in open(H / "rollout_span_requests.csv") if l.strip()}
    years = {l.split(",")[0]: l.strip().split(",")[3] for l in open(H / "rollout_span_requests.csv") if l.strip()}
    norm = defaultdict(lambda: defaultdict(float)); hog = defaultdict(lambda: defaultdict(float))
    for r in csv.DictReader(open(parse_span())):
        if r["unit_type"] != "MARK":
            continue
        y = years[r["request"]]
        if kind[r["request"]] == "hog":
            hog[r["unit"]][y] += float(r["m3"] or 0)
        elif r["billing_type"] == "Normal":
            norm[r["unit"]][y] += float(r["m3"] or 0)
    for fn in sorted(H.glob("hbs_*.csv")):  # 2022-23 normal billing
        if fn.name in ("hbs_hog.csv", "hbs_flows.csv", "hbs_reports.csv", "hbs_span.csv"):
            continue
        for r in csv.DictReader(open(fn)):
            if r["unit_type"] == "MARK" and r["billing_type"] == "Normal" and r["month"][:4] in ("2022", "2023"):
                norm[r["unit"]][r["month"][:4]] += float(r["m3"] or 0)
    for r in csv.DictReader(open(H / "hbs_hog.csv")):  # 2022-23 grind, all billing types
        if r["unit_type"] == "MARK":
            hog[r["unit"]][r["month"][:4]] += float(r["m3"] or 0)
    chk = {r["mark"]: r for r in csv.DictReader(open(H / "hog_check.csv"))}
    rows = []
    for r in csv.DictReader(open(H / f"hog_marks{SUF}.csv")):
        pm = float(r["model_recov_mid_per_m3"] or 0); m = r["mark"]
        if not pm:
            continue
        n, g = norm[m], hog[m]
        nt, gt = sum(n.values()), sum(g.values()); cr = float(chk.get(m, {}).get("cruise_m3") or 0)
        rows.append({"mark": m, "district": r["district"], "area_ok": chk.get(m, {}).get("area_ok", ""),
                     "recov_per_m3": pm, "normal_m3_2019_24": round(nt), "hog_m3_2019_24": round(gt),
                     "hog_m3_2022_23": round(g["2022"] + g["2023"]), "normal_m3_2022_23": round(n["2022"] + n["2023"]),
                     "cruise_m3": round(cr), "first_log_year": min((y for y, v in n.items() if v > 0), default=""),
                     "first_grind_year": min((y for y, v in g.items() if v > 0), default=""),
                     "ratio_life": round(gt * ODT / (pm * nt), 3) if nt > 0 else "",
                     "normal_over_cruise": round(nt / cr, 2) if cr > 0 else ""})
    with open(H / f"hog_life{SUF}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    def stats(rs):
        rs = [r for r in rs if r["ratio_life"] != ""]
        if len(rs) < 4:
            return f"  n={len(rs)}"
        pooled = sum(r["hog_m3_2019_24"] * ODT for r in rs) / sum(r["recov_per_m3"] * r["normal_m3_2019_24"] for r in rs)
        q = statistics.quantiles([r["ratio_life"] for r in rs], n=4)
        return (f"  n={len(rs):3d}  pooled {pooled:5.0%}  median {statistics.median(r['ratio_life'] for r in rs):5.0%}  "
                f"IQR {q[0]:.0%}-{q[2]:.0%}  above 100%: {sum(r['ratio_life'] > 1 for r in rs)}")

    done = [r for r in rows if r["normal_over_cruise"] != "" and r["normal_over_cruise"] >= 0.8]
    early = [r for r in rows if r["first_log_year"] and r["first_log_year"] < "2022"]
    L = ["Bush grind vs modelled recoverable (mid recovery), summed over 2019-2024 for the 2022-23 grind marks", "",
         "All marks:", stats(rows), "Area-consistent marks:", stats([r for r in rows if r["area_ok"] == "True"]),
         "Marks logged out (billed 2019-24 >= 0.8 x cruise):", stats(done),
         "Marks with logging before 2022:", stats(early), "",
         f"Grind 2019-24 vs 2022-23 on these marks: {sum(r['hog_m3_2019_24'] for r in rows):,} vs {sum(r['hog_m3_2022_23'] for r in rows):,} m3; "
         f"normal billing {sum(r['normal_m3_2019_24'] for r in rows):,} vs {sum(r['normal_m3_2022_23'] for r in rows):,} m3.",
         f"Billed 2019-24 / cruise, median {statistics.median(r['normal_over_cruise'] for r in rows if r['normal_over_cruise'] != ''):.2f}.",
         "Reference (hog_perm3_summary.txt): 2022-23 window, billed volume 159%; cruise volume 95%."]
    (H / f"hog_life{SUF}_summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
