"""Province-wide check of Boudewyn branch and foliage biomass against tree-level equations on FAIB permanent sample plots.

Usage: .venv/bin/python branch_check.py
Inputs (out/faib_psp/, not committed): faib_tree_detail.csv, faib_header.csv, faib_sample_byvisit.csv (FAIB PSPs, public FTP);
  literature/ung2008_table4.csv (Ung et al. 2008 DBH + height equations, tree_equations.py).
Outputs: out/faib_psp/branch_check_plots.csv, branch_check_summary.txt

Same plots and basis as psp_calibration.py: latest visit, live trees, plots with every live tree measured for height
(> 1.3 m), net merchantable volume (sum VOL_DWB x PHF of merchantable-size trees; 12.5 cm interior, 17.5 cm coast)
>= 50 m3/ha, tag limit <= 4 cm. Boudewyn branches/foliage at that net volume and the plot's species mix and ecozone,
against the sum over tagged trees of the tree-level equations x PHF. Both are equations: no PSP measures branch mass.
The comparison shows where the stand-level shortcut departs from tree-level allometry, not which is right.
Ratios are pooled (sum mine / sum tree-level); the plot-level spread is the CV of plot ratios.
"""
from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import sp, f  # noqa: E402
from psp_calibration import COAST, VCLS, ecozone  # noqa: E402
from tree_equations import bc_code, params as tree_params  # noqa: E402
from residue_yield.boudewyn import biomass  # noqa: E402

D = HERE / "out/faib_psp"
def boudewyn_crown(ez: int, mix: dict, v: float):
    br = fo = w = 0.0
    for (g, s), share in mix.items():
        b = None
        for e in (ez, 14):
            try:
                b = biomass("BC", e, g, s, v); break
            except KeyError:
                continue
        if b is None:
            continue
        br += share * b.branches; fo += share * b.foliage; w += share
    return (br / w, fo / w) if w else (None, None)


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
                trees[s].append((f(r["DBH"]), f(r["HEIGHT"]), f(r["PHF_TREE"]), r["SPECIES"], f(r["VOL_DWB"])))
    rows = []
    for s, ts in trees.items():
        h = hdr.get(s)
        if not h or tag.get(s) is None or tag[s] > 4 or any(t[1] <= 1.3 for t in ts):
            continue
        bec = h["BEC_ZONE"]; lim = 17.5 if bec in COAST else 12.5
        vnet = sum(t[4] * t[2] for t in ts if t[0] >= lim)
        if vnet < 50:
            continue
        lead = defaultdict(float)
        for t in ts:
            if t[0] >= lim and sp(t[3]):
                lead[sp(t[3])] += t[4] * t[2]
        tot = sum(lead.values())
        if not tot:
            continue
        ez = ecozone(bec, f(h["BC_ALBERS_X"]), f(h["BC_ALBERS_Y"]))
        mb, mf = boudewyn_crown(ez, {k: v / tot for k, v in lead.items()}, vnet)
        if mb is None:
            continue
        tb = tf = 0.0
        for d, ht, phf, spc, _ in ts:
            code = bc_code(spc)
            for comp in ("branches", "foliage"):
                a, b, c = tree_params(code, comp)
                kg = a * min(d, 150) ** b * min(ht, 80) ** c * phf / 1000
                if comp == "branches":
                    tb += kg
                else:
                    tf += kg
        rows.append({"site": s, "bec": bec, "ez": ez, "region": "coast" if bec in COAST else "interior", "vnet": round(vnet, 1),
                     "mine_branch": round(mb, 3), "tree_branch": round(tb, 3), "mine_fol": round(mf, 3), "tree_fol": round(tf, 3)})
    with open(D / "branch_check_plots.csv", "w", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    def line(lab, rs):
        if len(rs) < 20:
            return None
        rb = sum(r["mine_branch"] for r in rs) / sum(r["tree_branch"] for r in rs)
        rf = sum(r["mine_fol"] for r in rs) / sum(r["tree_fol"] for r in rs)
        pr = [r["mine_branch"] / r["tree_branch"] for r in rs if r["tree_branch"] > 0]
        cv = statistics.pstdev(pr) / statistics.mean(pr)
        return f"{lab:30s}{len(rs):>6}{statistics.median(r['vnet'] for r in rs):>9.0f}{rb:>10.2f}{rf:>10.2f}{cv:>10.0%}"

    L = [f"Boudewyn (stand-level) vs tree-level branches and foliage (Ung et al. 2008), FAIB PSPs (net volume basis).",
         "ratio = sum(Boudewyn) / sum(tree-level); plot CV = spread of plot branch ratios.", "",
         f"{'group':30s}{'plots':>6}{'med m3':>9}{'branches':>10}{'foliage':>10}{'plot CV':>10}"]
    groups = [("ALL", rows), ("coast", [r for r in rows if r["region"] == "coast"]), ("interior", [r for r in rows if r["region"] == "interior"]), ("", [])]
    groups += [(f"BEC {b}", [r for r in rows if r["bec"] == b]) for b in sorted({r["bec"] for r in rows})] + [("", [])]
    for reg in ("coast", "interior"):
        for lo, hi in VCLS:
            groups.append((f"{reg} {lo}-{'+' if hi > 1e8 else int(hi)}", [r for r in rows if r["region"] == reg and lo <= r["vnet"] < hi]))
    for lab, rs in groups:
        if not lab:
            L.append(""); continue
        x = line(lab, rs)
        if x:
            L.append(x)
    (D / "branch_check_summary.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
