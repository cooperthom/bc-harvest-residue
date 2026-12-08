"""Figures for the FRST 547 term paper (BC harvest residue), academic style.

Usage: python make_paper_figures.py
Inputs: analysis outputs under ../out/, ../harvest_history_bc.csv, and
        ../out/spatial/pile_burns/{after,control}/pile_burns_summary.txt (scripts/pile_burns.sh).
Outputs: figNN_<name>.png (300 dpi) and .pdf (vector) in ../out/figures/.
Style: serif type, 6.5 in wide (full text width), no titles in the image (captions go in the paper),
greyscale-safe palette with distinct markers and line styles.
"""
from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
EXP = HERE.parent  # the analysis/ folder
O = EXP / "out"
PB = O / "spatial/pile_burns"
FIG = O / "figures"
rd = lambda p: list(csv.DictReader(open(p)))  # noqa: E731
f = float

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Liberation Serif", "Times New Roman", "DejaVu Serif"],
    "font.size": 10, "axes.labelsize": 10, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": 8.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.8,
    "xtick.major.width": 0.8, "ytick.major.width": 0.8, "lines.linewidth": 1.4,
    "legend.frameon": False, "savefig.dpi": 300, "savefig.bbox": "tight", "pdf.fonttype": 42,
})
DARK, MID, LIGHT, ACC = "#1b1b1b", "#6b6b6b", "#bdbdbd", "#b35806"   # black, greys, one accent (orange-brown)
W = 6.5


def save(fig, name):
    for ext in ("png", "pdf"):
        FIG.mkdir(parents=True, exist_ok=True)
        fig.savefig(FIG / f"{name}.{ext}")
    plt.close(fig)
    print("wrote", name)


def panel(ax, letter):
    ax.text(-0.12, 1.04, f"({letter})", transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")


# 1. Uncertainty drivers -----------------------------------------------------------------------------
def fig01():
    u = json.loads((O / "uncertainty/uncertainty.json").read_text())
    lab = {"e_branch": "Branch equation error", "c": "Roadside recovery factor", "vri": "Inventory volume bias",
           "r": "Extra retention (one-way)", "e_stem": "Stem equation error", "aged": "Aged slash (one-way)",
           "top": "Smaller top diameter (one-way)", "dead": "Dead volume, no residue (one-way)",
           "bn": "Small-tree calibration", "ib": "In-block to roadside share", "dib": "Stump bark ratio"}
    base = u["base"]["recoverable_mt"]
    rows = sorted(u["oat_recoverable"].items(), key=lambda kv: -(max(kv[1]) - min(kv[1])))
    fig, ax = plt.subplots(figsize=(W, 3.4))
    for i, (k, (lo, hi)) in enumerate(rows):
        one = k in u["one_sided"]
        lo, hi = min(lo, hi), max(lo, hi)
        ax.barh(i, hi - lo, left=lo, height=0.6, color="white" if one else MID, edgecolor=DARK, linewidth=0.7,
                hatch="////" if one else None)
        s = u["sobol_recoverable"].get(k)
        name = lab.get(k, k) + (f"  [{s[1]:.2f}]" if s and not one else "")
        ax.text(min(lo, base) - 0.03, i, name, ha="right", va="center", fontsize=8.5)
    ax.axvline(base, color=DARK, lw=1)
    ax.set_yticks([]); ax.spines["left"].set_visible(False); ax.invert_yaxis()
    ax.set_xlim(1.2, 3.65); ax.set_xlabel("Recoverable residue, 2023 (Mt oven-dry)")
    ax.text(base, -0.9, f"base {base:.2f}", ha="center", fontsize=8.5)
    save(fig, "fig01_uncertainty_drivers")


# 2. Validation ---------------------------------------------------------------------------------------
def fig02():
    v = [r for r in rd(O / "validation_summary.csv") if r["group"] == "direct"]
    s = [r for r in rd(O / "normalized/normalized_table.csv") if r["ecozone"] in
         ("Pacific Maritime", "Montane Cordillera", "Boreal Plains", "BC, area-weighted")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(W, 3.0), gridspec_kw={"width_ratios": [1, 1.25]})
    x = np.array([f(r["fpi_odt_ha"]) for r in v]); y = np.array([f(r["ours_odt_ha"]) for r in v])
    lim = (25, 95)
    a.fill_between(lim, [l * 0.85 for l in lim], [l * 1.15 for l in lim], color="#e6e6e6", lw=0)
    a.plot(lim, lim, color=DARK, lw=0.8)
    a.scatter(x, y, s=22, color=DARK, zorder=3)
    off = {"Kamloops": (-6, 6, "right"), "Lillooet": (-6, -11, "right"), "Okanagan": (2, -12, "left"),
           "Bulkley": (6, -3, "left"), "Arrowsmith": (-6, 3, "right"), "North Island": (6, 3, "left"),
           "Fraser": (6, -3, "left")}
    for r, xi, yi in zip(v, x, y):
        n = r["tsa"].replace(" TSA", ""); dx, dy, ha = off.get(n, (4, -3, "left"))
        a.annotate(n, (xi, yi), xytext=(dx, dy), textcoords="offset points", fontsize=7.5, ha=ha)
    a.set_xlim(lim); a.set_ylim(lim); a.set_aspect("equal")
    a.set_xlabel("FPInterface (odt/ha)"); a.set_ylabel("This study (odt/ha)"); panel(a, "a")
    names = [r["ecozone"].replace("BC, area-weighted", "BC (area-weighted)").replace(" ", "\n", 1) for r in s]
    xx = np.arange(len(s)); w = 0.26
    for j, (key, lab, col, h) in enumerate((("ours_branch_foliage", "This study", DARK, None),
                                            ("barrette_branch_foliage", "Barrette et al. (2018)", MID, None),
                                            ("mansuy_branch_foliage", "Mansuy et al. (2017)", "white", "////"))):
        b.bar(xx + (j - 1) * w, [f(r[key]) for r in s], w, color=col, edgecolor=DARK, lw=0.6, hatch=h, label=lab)
    b.set_xticks(xx); b.set_xticklabels(names, fontsize=8)
    b.set_ylabel("Branches + foliage (odt/ha)"); b.legend(loc="upper right"); panel(b, "b")
    fig.tight_layout(w_pad=2)
    save(fig, "fig02_validation")


# shared: corrected series --------------------------------------------------------------------------
def series():
    sr = {int(r["year"]): r for r in rd(O / "series/series.csv")}
    fix = {int(r["year"]): r for r in rd(O / "series/vri_lag_correct.csv") if int(r["year"]) in (2010, 2011)}
    band = {int(r["year"]): r for r in rd(O / "series/year_uncertainty.csv")}
    harv = {int(r["year"]): r for r in rd(EXP / "harvest_history_bc.csv")}
    out = []
    for y in sorted(sr):
        r = sr[y]; rec = f(r["recoverable_x_actual_harvest_mt"]); g = f(r["gross_x_actual_harvest_mt"])
        pm = f(r["gross_odt_per_m3"]); dead = f(r["dead_share_of_volume"]); k = 1.0
        if y in fix:
            k = f(fix[y]["gross_fixed_mt"]) / g; g = f(fix[y]["gross_fixed_mt"]); rec *= k
            pm = f(fix[y]["odt_m3_fixed"]); dead = f(fix[y]["dead_fixed"])
        b = band[y]; kb = rec / f(b["recoverable_mt"])
        out.append({"year": y, "harvest": f(r["actual_harvest_mm3"]), "aac": f(harv[y]["total_aac_mm3"]),
                    "gross": g, "rec": rec, "p5": f(b["rec_p5"]) * kb, "p95": f(b["rec_p95"]) * kb, "pm": pm,
                    "dead": dead, "pine": f(r["pine_lead_share_of_area"]), "thin": f(r["share_area_lt150"]),
                    "corr": y in fix})
    return out


# 3. Annual series ------------------------------------------------------------------------------------
def fig03():
    S = series(); yr = [s["year"] for s in S]
    fig, ax = plt.subplots(figsize=(W, 3.2))
    ax.fill_between(yr, [s["p5"] for s in S], [s["p95"] for s in S], color="#d9d9d9", lw=0, label="90% interval")
    ax.plot(yr, [s["rec"] for s in S], color=DARK, marker="o", ms=4, label="Recoverable residue")
    ax.plot([s["year"] for s in S if s["corr"]], [s["rec"] for s in S if s["corr"]], ls="none", marker="o", ms=6,
            mfc="white", mec=DARK, mew=1.2, label="Corrected for inventory lag")
    ax.errorbar([2024], [3.13], yerr=[[0.11], [0.12]], fmt="s", ms=4.5, mfc="white", mec=DARK, ecolor=DARK,
                capsize=2.5, lw=1, label="2024, provisional")
    ax.set_ylabel("Recoverable residue (Mt oven-dry)"); ax.set_ylim(0, 8)
    ax2 = ax.twinx(); ax2.spines["right"].set_visible(True)
    ax2.plot(yr, [s["harvest"] for s in S], color=MID, ls="--", marker="^", ms=3.5, label="Harvest (right axis)")
    ax2.set_ylabel("Harvest (Mm³)"); ax2.set_ylim(0, 80)
    ax.set_xticks(range(2010, 2025, 2)); ax.set_xlim(2009.5, 2024.6)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", ncol=2)
    save(fig, "fig03_annual_series")


# 4. AAC vs harvest -----------------------------------------------------------------------------------
def fig04():
    S = series(); yr = [s["year"] for s in S]
    fig, (a, b) = plt.subplots(1, 2, figsize=(W, 2.9))
    a.plot(yr, [s["aac"] for s in S], color=DARK, ls="-", marker="s", ms=3.5, label="Allowable annual cut")
    a.plot(yr, [s["harvest"] for s in S], color=MID, ls="--", marker="o", ms=3.5, label="Actual harvest")
    a.set_ylim(0, 100); a.set_ylabel("Volume (Mm³)"); a.legend(loc="lower left"); panel(a, "a")
    b.plot(yr, [s["rec"] * s["aac"] / s["harvest"] for s in S], color=DARK, ls="-", marker="s", ms=3.5,
           label="Scaled to the AAC")
    b.plot(yr, [s["rec"] for s in S], color=MID, ls="--", marker="o", ms=3.5, label="Scaled to actual harvest")
    b.set_ylim(0, 8); b.set_ylabel("Recoverable residue (Mt oven-dry)"); b.legend(loc="lower left"); panel(b, "b")
    for ax in (a, b):
        ax.set_xticks(range(2010, 2024, 3))
    fig.tight_layout(w_pad=2)
    save(fig, "fig04_aac_vs_harvest")


# 5. Stand mix ----------------------------------------------------------------------------------------
def fig05():
    S = series(); yr = [s["year"] for s in S]
    fig, (a, b) = plt.subplots(1, 2, figsize=(W, 2.9))
    a.plot(yr, [s["pm"] for s in S], color=DARK, marker="o", ms=3.5)
    a.plot([s["year"] for s in S if s["corr"]], [s["pm"] for s in S if s["corr"]], ls="none", marker="o", ms=5.5,
           mfc="white", mec=DARK, mew=1.1)
    a.set_ylim(0.15, 0.22); a.set_ylabel("Gross residue (odt per m³ harvested)"); panel(a, "a")
    b.plot(yr, [100 * s["pine"] for s in S], color=DARK, marker="o", ms=3.5, label="Pine-led area")
    b.plot(yr, [100 * s["thin"] for s in S], color=MID, ls="--", marker="^", ms=3.5, label="Area < 150 m³/ha")
    b.plot(yr, [100 * s["dead"] for s in S], color=ACC, ls=":", marker="s", ms=3.5, label="Dead share of volume")
    b.set_ylim(0, 80); b.set_ylabel("Share of cut (%)"); b.legend(loc="upper right"); panel(b, "b")
    for ax in (a, b):
        ax.set_xticks(range(2010, 2024, 3))
    fig.tight_layout(w_pad=2)
    save(fig, "fig05_stand_mix")


# 6. Beetle, fire and inventory dead share ------------------------------------------------------------
def fig06():
    d = rd(O / "series/disturb_compare.csv"); fix = {int(r["year"]): r for r in rd(O / "series/vri_lag_correct.csv")}
    yr = [int(r["year"]) for r in d]
    fig, ax = plt.subplots(figsize=(W, 3.0))
    ax.axvspan(2009.5, 2011.5, color="#eeeeee", lw=0)
    ax.text(2010.5, 4, "lagging\ninventory", ha="center", va="bottom", fontsize=8, color=MID)
    ax.plot(yr, [100 * f(r["beetle_share"]) for r in d], color=DARK, marker="o", ms=3.5,
            label="Beetle-attacked cut area (moderate+)")
    ax.plot(yr, [100 * f(r["burned_share"]) for r in d], color=ACC, ls="-.", marker="D", ms=3.2,
            label="Burned cut area (wildfire)")
    ax.plot(yr, [100 * f(r["vri_dead_share"]) for r in d], color=MID, ls="--", marker="^", ms=3.5,
            label="Inventory dead share, as recorded")
    ax.plot([2010, 2011], [100 * f(fix[y]["dead_fixed"]) for y in (2010, 2011)], ls="none", marker="^", ms=6,
            mfc="white", mec=MID, mew=1.1, label="Inventory dead share, corrected")
    ax.set_ylim(0, 70); ax.set_ylabel("Share (%)"); ax.set_xticks(range(2010, 2024, 2))
    ax.legend(loc="upper right")
    save(fig, "fig06_beetle_fire_inventory")


# 7. Dead-wood billing test ---------------------------------------------------------------------------
def fig07():
    cls = rd(O / "hbs/salvage_class_all.csv")
    m = {r["mark"]: r for r in rd(O / "hbs/hog_marks_all.csv")}
    rows = []
    for r in rd(O / "hbs/hog_life_all.csv"):
        mm = m.get(r["mark"])
        if r["ratio_life"] in ("", None) or not mm or mm["dead_share"] in ("", None):
            continue
        p, B = f(r["recov_per_m3"]), f(r["normal_m3_2019_24"])
        if p > 0 and B > 0:
            rows.append({"g": f(r["hog_m3_2019_24"]) * 0.4, "e": p * B, "d": f(mm["dead_share"])})
    crow = [{"g": f(r["grind_m3"]) * 0.4, "e": f(r["recov_per_m3"]) * f(r["billed_2019_24"]), "c": r["class"]}
            for r in cls if r["grind_ratio"] not in ("", None)]
    random.seed(11)

    def ci(rs):
        pool = lambda x: sum(i["g"] for i in x) / sum(i["e"] for i in x)  # noqa: E731
        bs = sorted(pool([random.choice(rs) for _ in rs]) for _ in range(2000))
        return 100 * pool(rs), 100 * bs[100], 100 * bs[1900], len(rs)
    A = [(lab, ci([r for r in crow if r["c"] == c])) for c, lab in (("clean", "Clean"), ("beetle", "Beetle"), ("fire", "Fire"))]
    Bn = [(lab, ci([r for r in rows if lo <= r["d"] < hi])) for lab, lo, hi in
          (("< 10%", 0, 0.1), ("10–30%", 0.1, 0.3), ("≥ 30%", 0.3, 2))]
    fig, (a, b) = plt.subplots(1, 2, figsize=(W, 2.9), sharey=True)
    for ax, data, xl, letter in ((a, A, "Disturbance class of the mark's blocks", "a"),
                                 (b, Bn, "Inventory dead share of the mark's stands", "b")):
        x = np.arange(len(data))
        v = [d[1][0] for d in data]; lo = [d[1][0] - d[1][1] for d in data]; hi = [d[1][2] - d[1][0] for d in data]
        ax.bar(x, v, 0.55, color=LIGHT, edgecolor=DARK, lw=0.7)
        ax.errorbar(x, v, yerr=[lo, hi], fmt="none", ecolor=DARK, capsize=3, lw=0.9)
        ax.set_xticks(x); ax.set_xticklabels([f"{d[0]}\n(n = {d[1][3]})" for d in data])
        ax.axhline(100, color=DARK, lw=0.7, ls=":"); ax.set_xlabel(xl); panel(ax, letter)
    a.set_ylabel("Grind / modelled recoverable (%)"); a.set_ylim(0, 200)
    dhi = np.mean([r["d"] for r in rows if r["d"] >= 0.3])  # mean dead share of the >= 30% group
    nores = Bn[0][1][0] * (1 - dhi)   # expected ratio if dead volume carried no residue
    b.plot([1.72, 2.28], [nores] * 2, color=ACC, lw=1.6, ls="--")
    b.text(2.3, nores, "expected if dead\nwood left no residue", fontsize=7.5, color=ACC, va="center")
    print("fig07 mean dead share >=30% group", round(dhi, 3), "no-residue expectation", round(nores, 1))
    fig.tight_layout(w_pad=1.5)
    save(fig, "fig07_dead_wood_billing")
    return A, Bn


# 8. Pile-burn detections -----------------------------------------------------------------------------
def fig08():
    def parse(job):
        t = (PB / job / "pile_burns_summary.txt").read_text()
        out = {}
        for y, b, a in re.findall(r"(\d{4}): \d+ blocks, [\d,]+ ha; .*?: ([\d.]+)% of blocks, ([\d.]+)% of area", t):
            out[int(y)] = (f(b), f(a))
        return out
    after, ctl = parse("after"), parse("control")
    yr = sorted(after)
    fig, ax = plt.subplots(figsize=(W, 3.0))
    ax.plot(yr, [after[y][1] for y in yr], color=DARK, marker="o", ms=4, label="Cut area, 3 seasons after harvest")
    ax.plot(yr, [after[y][0] for y in yr], color=MID, ls="--", marker="^", ms=3.5, label="Blocks, 3 seasons after harvest")
    cy = sorted(ctl)
    ax.plot(cy, [ctl[y][1] for y in cy], color=DARK, ls=":", marker="o", ms=4, mfc="white",
            label="Cut area, 3 seasons before harvest (control)")
    ax.plot([2023], [after[2023][1]], ls="none", marker="o", ms=7, mfc="none", mec=ACC, mew=1.2,
            label="Window incomplete")
    ax.set_ylim(0, 75); ax.set_ylabel("With ≥ 1 detection (%)"); ax.set_xlabel("Harvest year")
    ax.set_xticks(yr[::1]); ax.tick_params(axis="x", labelsize=8)
    ax.legend(loc="upper center", ncol=2)
    save(fig, "fig08_pile_burns")
    return after, ctl


if __name__ == "__main__":
    failed = []
    for fn in (fig01, fig02, fig03, fig04, fig05, fig06, fig07, fig08):
        try:
            fn()
        except FileNotFoundError as e:   # a figure whose inputs have not been built yet
            failed.append(fn.__name__); print(f"{fn.__name__}: skipped, missing input {e.filename}")
    if failed:
        raise SystemExit(f"figures not made: {', '.join(failed)}")
