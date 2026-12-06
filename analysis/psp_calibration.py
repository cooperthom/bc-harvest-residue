"""Province-wide check of the Boudewyn stem terms against FAIB permanent sample plots (PSPs), by BEC zone and volume class.

Usage: .venv/bin/python psp_calibration.py
Inputs (out/faib_psp/, not committed; FAIB public FTP ground_plot_compilations/psp/):
  faib_tree_detail.csv (all PSP trees), faib_header.csv (BEC, location), faib_sample_byvisit.csv (DBH_LIMIT_TAG),
  literature/ung2008_table4.csv (Ung et al. 2008 Table 4 tree-level equations; see tree_equations.py)
Outputs: out/faib_psp/psp_calibration_plots.csv, psp_calibration_summary.txt, nonmerch_calibration.csv; psp_calibration.csv

Definitions follow Boudewyn et al. (2007) p. 13-15:
  merchantable-sized trees  DBH >= 12.5 cm interior, 17.5 cm coast (CWH, CDF, MH); b_m = their whole-stem wood incl. stump and top
  nonmerch-sized trees      DBH below that limit and >= the plot's tagging limit (DBH_LIMIT_TAG); b_n = their stem wood
  volume for the models     net merchantable volume of merchantable-sized trees, sum(VOL_DWB x PHF_TREE)
Observed stem wood: CFS tree-level equations (Ung et al. 2008 DBH + height), the national equations Boudewyn's plot
biomass was compiled with. Stump/top of merchantable trees from FAIB volumes: stump = 30 cm cylinder at 1.15 x DBH x DIB_DOB (inside bark, to match
VOL_WSV from Kozak's inside-bark taper equations; stump bark is added in coefficients.py), top = VOL_WSV - VOL_MER - stump.
Plots: latest visit, live trees, every live tree with DBH > 0 and height > 1.3 m, net volume >= 50 m3/ha.
"""
from __future__ import annotations

DIB_DOB = 0.9  # inside-bark / outside-bark diameter at the stump (assumption; typical conifer bark)

import csv
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import sp  # noqa: E402
from residue_yield.boudewyn import biomass  # noqa: E402
from tree_equations import bc_code, params as tree_params  # noqa: E402

D = HERE / "out/faib_psp"
COAST = {"CWH", "CDF", "MH"}
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}
VCLS = [(50, 150), (150, 250), (250, 400), (400, 1e9)]
f = lambda x: float(x) if x not in ("", None) else 0.0  # noqa: E731


def ecozone(bec: str, x: float, y: float) -> int:
    if bec == "BWBS" and x > 1_000_000 and y > 1_450_000:
        return 4
    return BEC_EZ.get(bec, 14)


def model(ez: int, mix: dict, v: float):
    """Share-weighted b_m and b_n (odt/ha) at the plot's total net volume; falls back to ecozone 14."""
    bm = bn = w = 0.0
    for (g, s), share in mix.items():
        for e in (ez, 14):
            try:
                b = biomass("BC", e, g, s, v)
                break
            except KeyError:
                b = None
        if b is None:
            continue
        bm += share * b.merch_stemwood; bn += share * b.nonmerch_stemwood; w += share
    return (bm / w, bn / w) if w else (None, None)


def main() -> None:
    hdr = {r["SITE_IDENTIFIER"]: r for r in csv.DictReader(open(D / "faib_header.csv"))}
    latest, tag = {}, {}
    for r in csv.DictReader(open(D / "faib_sample_byvisit.csv")):
        s, v = r["SITE_IDENTIFIER"], int(f(r["VISIT_NUMBER"]))
        if v >= latest.get(s, 0):
            latest[s] = v; tag[s] = f(r["DBH_LIMIT_TAG"])
    trees = defaultdict(list)
    with open(D / "faib_tree_detail.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            s = r["SITE_IDENTIFIER"]
            if r["LV_D"] == "L" and int(f(r["VISIT_NUMBER"])) == latest.get(s) and f(r["DBH"]) > 0:
                trees[s].append((f(r["DBH"]), f(r["HEIGHT"]), f(r["PHF_TREE"]), r["SPECIES"],
                                 f(r["VOL_WSV"]), f(r["VOL_MER"]), f(r["VOL_DWB"])))
    rows = []
    for s, ts in trees.items():
        h = hdr.get(s)
        if not h or any(t[1] <= 1.3 for t in ts):
            continue
        bec = h["BEC_ZONE"]; lim = 17.5 if bec in COAST else 12.5
        vnet = sum(t[6] * t[2] for t in ts if t[0] >= lim)
        if vnet < 50:
            continue
        lead = defaultdict(float)
        for t in ts:
            if t[0] >= lim and sp(t[3]):
                lead[sp(t[3])] += t[6] * t[2]
        tot = sum(lead.values())
        if not tot:
            continue
        mix = {k: v / tot for k, v in lead.items()}
        ez = ecozone(bec, f(h["BC_ALBERS_X"]), f(h["BC_ALBERS_Y"]))
        bm, bn = model(ez, mix, vnet)
        if bm is None:
            continue
        wm = wn = wsv = mer = stump = 0.0
        for d, ht, phf, spc, vw, vm, _ in ts:
            code = bc_code(spc)
            a, b, c = tree_params(code, "wood")
            kg = a * d ** b * ht ** c * phf / 1000
            if d >= lim:
                wm += kg; wsv += vw * phf; mer += vm * phf
                stump += min(math.pi / 4 * (d / 100 * 1.15 * DIB_DOB) ** 2 * 0.3, max(vw - vm, 0)) * phf
            elif d >= tag.get(s, 0):
                wn += kg
        rows.append({"site": s, "bec": bec, "ez": ez, "tsa": h["TSA_DESC"], "tag_dbh": tag.get(s, ""), "vnet": round(vnet, 1),
                     "obs_merch_wood": round(wm, 2), "obs_nonmerch_wood": round(wn, 2), "mod_bm": round(bm, 2), "mod_bn": round(bn, 2),
                     "wsv": round(wsv, 2), "mer": round(mer, 2), "stump_m3": round(stump, 2)})
    with open(D / "psp_calibration_plots.csv", "w", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    def summ(rs):
        o_m, m_m = sum(r["obs_merch_wood"] for r in rs), sum(r["mod_bm"] for r in rs)
        o_n, m_n = sum(r["obs_nonmerch_wood"] for r in rs), sum(r["mod_bn"] for r in rs)
        ws, me, st = sum(r["wsv"] for r in rs), sum(r["mer"] for r in rs), sum(r["stump_m3"] for r in rs)
        V = sum(r["vnet"] for r in rs)
        return (len(rs), m_m / o_m if o_m else float("nan"), o_n / V, m_n / V, (m_n / o_n) if o_n else float("nan"),
                st / ws if ws else 0, (ws - me - st) / ws if ws else 0)

    L = ["FAIB PSPs vs Boudewyn (current tables), latest visit, live trees, net vol >= 50 m3/ha; tagged-tree plots only.",
         "b_m ratio = model / tree-level merch-tree wood; b_n columns: odt per net m3 observed (tree-level, DBH >= tag limit) and",
         "modelled, and model/observed; stump and top as shares of merchantable-tree whole-stem volume (FAIB).", "",
         f"{'group':34s}{'n':>6}{'b_m ratio':>11}{'b_n obs':>9}{'b_n mod':>9}{'mod/obs':>9}{'stump':>8}{'top':>7}"]

    def line(lab, rs):
        if len(rs) < 10:
            return
        n, rm, on, mn, rn, st, tp = summ(rs)
        L.append(f"{lab:34s}{n:>6}{rm:>11.2f}{on:>9.3f}{mn:>9.3f}{rn:>9.2f}{st:>8.3f}{tp:>7.3f}")
    line("ALL", rows)
    line("tag limit <= 2 cm", [r for r in rows if r["tag_dbh"] != "" and r["tag_dbh"] <= 2])
    line("tag limit 2-4 cm", [r for r in rows if r["tag_dbh"] != "" and 2 < r["tag_dbh"] <= 4])
    line("tag limit > 4 cm", [r for r in rows if r["tag_dbh"] != "" and r["tag_dbh"] > 4])
    L.append("")
    for bec in sorted({r["bec"] for r in rows}):
        line(f"BEC {bec}", [r for r in rows if r["bec"] == bec])
    L.append("")
    for lo, hi in VCLS:
        line(f"net vol {lo}-{'+' if hi > 1e8 else int(hi)} m3/ha", [r for r in rows if lo <= r["vnet"] < hi])
    L.append("")
    cal = []
    for coast in (True, False):
        for lo, hi in VCLS:
            rs = [r for r in rows if (r["bec"] in COAST) == coast and lo <= r["vnet"] < hi and r["tag_dbh"] != "" and r["tag_dbh"] <= 4]
            if len(rs) >= 10:
                n, rm, on, mn, rn, st, tp = summ(rs)
                lab = f"{'coast' if coast else 'interior'} {lo}-{'+' if hi > 1e8 else int(hi)} (tag <= 4 cm)"
                line(lab, rs)
                cal.append({"region": "coast" if coast else "interior", "vol_lo": lo, "vol_hi": hi if hi < 1e8 else "",
                            "vol_mid": round(statistics.median(r["vnet"] for r in rs), 1),
                            "n_plots": n, "bn_obs_over_mod": round(1 / rn, 3), "stump_share": round(st, 3), "top_share": round(tp, 3)})
    for out in (D / "nonmerch_calibration.csv", HERE / "psp_calibration.csv"):  # root copy is read by coefficients.py
        with open(out, "w", newline="") as fo:
            w = csv.DictWriter(fo, fieldnames=list(cal[0])); w.writeheader(); w.writerows(cal)
    (D / "psp_calibration_summary.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
