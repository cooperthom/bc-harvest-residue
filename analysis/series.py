"""Annual residue series, 2010-2023, from the yearly overlay tables (scripts/residue_year.sh).

Usage: python series.py   (overlay tables in out/spatial/overlay, or set OVERLAY_DIR)
Inputs : <overlay_dir>/**/pieces_<YEAR>.partNN.csv.gz (one row per VRI polygon x 10 km cell, area summed; public
         data only), harvest_history_bc.csv (actual harvest, Environmental Reporting BC).
Outputs: out/series/series.csv, series_summary.txt
Same stand rules as elasticity.py: treed pieces with >= 20 m3/ha live volume; ecozone from BEC zone (BWBS north-east of
1,000,000 / 1,450,000 m -> 4); coastal zones use LIVE_STAND_VOLUME_175 where present; gross residue = tops/stumps +
small trees + saplings + bark + branches (foliage excluded); recoverable = (gross - stumps) x 0.575 x 0.725.
Each year Y uses cutblocks started in Y on VRI Y-1.
"""
from __future__ import annotations

import csv
import gzip
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tsa_residue import coef, sp, f  # noqa: E402

RES = Path(os.environ.get("OVERLAY_DIR", HERE / "out/spatial/overlay"))
OUT = HERE / "out/series"; OUT.mkdir(parents=True, exist_ok=True)
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}
COAST = {"CWH", "CDF", "MH"}
VOL_BINS = [(20, 150), (150, 250), (250, 400), (400, 10_000)]


def parts(year: int) -> list[Path]:
    """Parts for a year from the most recent run directory (directories sort by name)."""
    found = defaultdict(list)
    for p in RES.glob(f"**/pieces_{year}.part*.csv.gz"):
        found[str(p.parent)].append(p)
    return sorted(found[max(found)]) if found else []


def year_stats(files: list[Path]) -> dict:
    S = defaultdict(float)
    for fn in files:
        with gzip.open(fn, "rt") as fh:
            for r in csv.DictReader(fh):
                ha = f(r["ha"]); bec = r["bec"]
                v = f(r["v175"]) if bec in COAST and r["v175"] not in ("", None) else f(r["v125"])
                S["all_ha"] += ha
                if r["l2"] != "T" or v < 20:
                    continue
                mix = {}
                for i in range(1, 7):
                    k = sp(r[f"s{i}"])
                    if k:
                        mix[k] = mix.get(k, 0) + f(r[f"p{i}"]) / 100
                ez = 4 if r["ne"] == "1" else BEC_EZ.get(bec, 14)
                c = coef(ez, mix, v) or coef(14, mix, v)
                if not c:
                    continue
                m3 = v * ha
                gross = (c["tops_stumps"] + c["sapling"] + c["bark_residue"] + c["branches"]) * m3
                S["ha"] += ha; S["m3"] += m3; S["gross"] += gross; S["stumps"] += c["merch_stumps"] * m3
                S["dead_m3"] += f(r["dead"]) * ha; S["age_ha"] += f(r["age"]) * ha
                if (r["s1"] or "").upper().startswith("PL"):
                    S["pine_ha"] += ha
                if bec in COAST:
                    S["coast_ha"] += ha
                for lo, hi in VOL_BINS:
                    if lo <= v < hi:
                        S[f"ha_{lo}"] += ha
    return S


def main() -> None:
    harv = {int(r["year"]): float(r["total_harvest_mm3"]) for r in csv.DictReader(open(HERE / "harvest_history_bc.csv"))}
    rows = []
    for y in range(2010, 2025):
        fs = parts(y)
        if not fs or y not in harv:
            continue
        S = year_stats(fs)
        pm = S["gross"] / S["m3"]; rec = (S["gross"] - S["stumps"]) / S["m3"] * 0.575 * 0.725
        rows.append({"year": y, "vri_vintage": y - 1, "actual_harvest_mm3": harv[y], "blocks_ha_all": round(S["all_ha"]),
                     "blocks_ha_usable": round(S["ha"]), "blocks_mm3_standing": round(S["m3"] / 1e6, 2), "m3_per_ha": round(S["m3"] / S["ha"]),
                     "dead_share_of_volume": round(S["dead_m3"] / (S["m3"] + S["dead_m3"]), 3),
                     "pine_lead_share_of_area": round(S["pine_ha"] / S["ha"], 3), "coast_share_of_area": round(S["coast_ha"] / S["ha"], 3),
                     "share_area_lt150": round(S["ha_20"] / S["ha"], 3), "gross_odt_per_m3": round(pm, 4),
                     "gross_x_actual_harvest_mt": round(pm * harv[y], 2), "recoverable_x_actual_harvest_mt": round(rec * harv[y], 2),
                     "start_year_share_of_harvest": round(S["m3"] / 1e6 / harv[y], 2)})
    with open(OUT / "series.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    L = ["Annual residue series (cutblocks started in Y on VRI Y-1; yearly overlay)", ""]
    keys = list(rows[0])
    for k in keys[1:]:
        L.append(f"{k:32}" + "".join(f"{r[k]:>10}" for r in rows))
    L.append(f"{'year':32}" + "".join(f"{r['year']:>10}" for r in rows))
    if len(rows) >= 3:
        x = [math.log(r["actual_harvest_mm3"]) for r in rows]
        for lab, key, adj in (("live-like", "gross_x_actual_harvest_mt", lambda r: 1.0),
                              ("dead volume at zero residue", "gross_x_actual_harvest_mt", lambda r: 1 - r["dead_share_of_volume"])):
            yv = [math.log(r[key] * adj(r)) for r in rows]
            mx, my = sum(x) / len(x), sum(yv) / len(yv)
            sxx = sum((a - mx) ** 2 for a in x); b = sum((a - mx) * (c - my) for a, c in zip(x, yv)) / sxx
            res = [c - (my + b * (a - mx)) for a, c in zip(x, yv)]
            se = math.sqrt(sum(e * e for e in res) / (len(x) - 2) / sxx) if len(x) > 2 else float("nan")
            L.append(f"Elasticity, log-log fit over {len(rows)} years ({lab}): {b:.2f} (SE {se:.2f})")
    (OUT / "series_summary.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
