"""Bush grind vs model, restricted to timber marks whose mapped block area matches the official net area.

Usage: .venv/bin/python hbs_hog_check.py
Inputs : out/hbs/hog_marks.csv (hbs_hog_match.py); Timber Mark Information pages (P480, cached in out/hbs/p480/)
Outputs: out/hbs/hog_check.csv, hog_check_summary.txt, hog_vs_model.png (replaces the first figure)

A mark's FTEN polygons can cover only part of what was logged (or the mark covers road permits, decks, other
sources), which inflates grind per hectare. Comparisons use marks whose FTEN area is 0.8-1.25 x the P480 net
merchantable area; grind and model are compared as totals per mark (odt), not per hectare.
"""
from __future__ import annotations

import csv
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import re
import subprocess
import time

H = HERE / "out/hbs"
CACHE = H / "p480"
CACHE.mkdir(exist_ok=True)
B = "https://a100.gov.bc.ca"


def p480(mark: str) -> dict:
    """Public Timber Mark Information page (cached; 2 s between live lookups). Same parsing as hbs_survey_method.py."""
    f = CACHE / (re.sub(r"[^A-Za-z0-9]", "_", mark) + ".html")
    if not f.exists() or f.stat().st_size < 2000:
        jar = CACHE / "jar"
        jar.unlink(missing_ok=True)
        subprocess.run(["curl", "-sL", "-m", "60", "-c", str(jar), "-b", str(jar), f"{B}/pub/hbs/opq/P480.jsp", "-o", "/dev/null"], check=True)
        subprocess.run(["curl", "-sL", "-m", "90", "-c", str(jar), "-b", str(jar), "-X", "POST", f"{B}/pub/hbs/opq/timberMarkQuery.do",
                        "--data-urlencode", f"timberMark={mark}", "--data", "actionType=Submit&pageName=P480", "-o", str(f)], check=True)
        time.sleep(2.0)
    s = re.sub(r"<!--.*?-->", " ", f.read_text(encoding="latin-1"), flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s).replace("&nbsp;", " ")
    s = re.sub(r"\s+", " ", s)
    g = lambda pat: (re.search(pat, s).group(1) if re.search(pat, s) else "")
    return {"net_merch_ha": g(r"Total Merchantable Area:\s*([\d.,]+)\s*Ha").replace(",", ""),
            "cruise_m3": g(r"Cruise Volume.*?Total:\s*([\d,]+)").replace(",", "")}
rows = list(csv.DictReader(open(H / "hog_marks.csv")))
out = []
for r in rows:
    info = p480(r["mark"])
    net = float(info["net_merch_ha"] or 0)
    ratio = float(r["ha_blocks"]) / net if net else None
    out.append({**r, "p480_net_ha": net, "cruise_m3": info["cruise_m3"], "area_ratio": round(ratio, 2) if ratio else "",
                "area_ok": bool(ratio and 0.8 <= ratio <= 1.25)})
with open(H / "hog_check.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)

ok = [r for r in out if r["area_ok"]]
bad = [r for r in out if not r["area_ok"]]
f = lambda r, k: float(r[k])
L = [f"Bush grind marks matched to blocks and stands: {len(out)}; mapped area within 0.8-1.25 x official net area: {len(ok)}",
     f"  area mismatch: {len(bad)} marks (median mapped/official {statistics.median([r['area_ratio'] for r in bad if r['area_ratio'] != ''] or [0]):.2f})"]
for lab, rs in (("area-consistent marks", ok), ("all matched marks (for reference)", out)):
    g = sum(f(r, "hog_odt") for r in rs); m = sum(f(r, "model_recov_mid") for r in rs); gr = sum(f(r, "model_gross_odt") for r in rs)
    rat = sorted(f(r, "hog_odt") / f(r, "model_recov_mid") for r in rs if f(r, "model_recov_mid") > 0)
    over = [r for r in rs if f(r, "hog_odt") * 0.35 / 0.40 > f(r, "model_recov_hi")]
    over_gross = [r for r in rs if f(r, "hog_odt") * 0.35 / 0.40 > f(r, "model_gross_odt")]
    L += [f"[{lab}] {len(rs)} marks, {sum(f(r, 'ha_blocks') for r in rs):,.0f} ha",
          f"  grind {g:,.0f} odt = {g / gr:.0%} of modelled gross, {g / m:.0%} of modelled recoverable (mid)",
          f"  per mark grind/recoverable: median {statistics.median(rat):.0%}, IQR {statistics.quantiles(rat, n=4)[0]:.0%}-{statistics.quantiles(rat, n=4)[2]:.0%}",
          f"  exceed recoverable even at bounds: {len(over)}; exceed modelled GROSS residue: {len(over_gross)}"
          + (f" ({', '.join(r['mark'] + '/' + r['district'] for r in over_gross[:8])})" if over_gross else "")]
(H / "hog_check_summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(6.6, 5.8), dpi=170)
for r in out:
    x, y = f(r, "model_recov_mid"), f(r, "hog_odt")
    if x <= 0 or y <= 0:
        continue
    ax.scatter(x, y, s=18, color="#2b6c8f" if r["area_ok"] else "#c8c8c8", alpha=0.85, lw=0, zorder=3 if r["area_ok"] else 2)
lo, hi = 10, 3e5
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
ax.plot([lo, hi], [lo, hi], ls="--", color="#666", lw=0.9)
ax.text(hi * 0.6, hi * 0.75, "grind = modelled recoverable", ha="right", fontsize=8, color="#555")
ax.set_xlabel("Modelled recoverable residue on the mark's blocks (odt)"); ax.set_ylabel("Bush grind delivered, HBS 2022–23 (odt)")
ok_g = sum(f(r, "hog_odt") for r in ok); ok_m = sum(f(r, "model_recov_mid") for r in ok)
ax.set_title(f"Where residue was ground, pooled delivery was {ok_g / ok_m:.0%} of modelled recoverable\n(blue: {len(ok)} timber marks with consistent block area)", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
fig.text(0.01, -0.02, "Grey: mapped block area differs from the official net area (mapping incomplete or grind from other sources). "
         "Grind m³ × 0.40 odt/m³. Model: Boudewyn residue excl. foliage × 0.575 × 0.725.", fontsize=7, color="#444", wrap=True)
fig.savefig(H / "hog_vs_model.png", bbox_inches="tight")
print("figure ->", H / "hog_vs_model.png")
