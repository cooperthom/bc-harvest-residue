"""Uncertainty and global sensitivity of the adopted 2023 provincial estimate .

Usage: python uncertainty.py   (after series.py)
Inputs : 2023 overlay pieces via series_analysis.collect (cutblocks started in 2023 x VRI 2022), the library,
         out/faib_psp/psp_calibration_plots.csv + faib_header.csv (bootstrap of the small-tree calibration),
         out/series/series.csv (2023 dead share), harvest_history_bc.csv (2023 actual harvest).
Outputs: out/uncertainty/uncertainty_summary.txt, uncertainty.json, totals.json (cached component totals).

Method. The 2023 province is summed once into component totals (odt), using the same stand filter, ecozones, species
mixing and coast 17.5 cm volume as series.py. Every uncertain input acts on those totals, so each draw is exact
for global multipliers and cheap: Monte Carlo (n = 20,000) for the interval, Saltelli sampling with Jansen
estimators for first-order (S1) and total (ST) Sobol indices. The harvest is fixed at the actual 2023 volume: this is
the uncertainty of the estimate for that harvest, not of future supply. Not covered: the stand inventory itself (VRI
volume and species error), the choice of the Boudewyn models (the uncalibrated small-tree term is reported
separately as a structural case), and spatial variation in recovery.
"""
from __future__ import annotations

import csv
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import sp, f  # noqa: E402
from residue_yield.boudewyn import biomass  # noqa: E402
from residue_yield.coefficients import _cal  # noqa: E402

OUT = HERE / "out/uncertainty"; OUT.mkdir(parents=True, exist_ok=True)
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}
DIB0 = 0.9
import os as _os
# Province-wide VRI volume bias SD. Base 10%; block match of 27 timber marks (scaled vs VRI standing) is consistent with
# no bias but spreads ~23% (bootstrap SD of the pooled log ratio): run with VRI_SD=0.23 for that wider case.
VRI_SD = float(_os.environ.get("VRI_SD", "0.10"))  # stump inside/outside-bark diameter ratio used in psp_calibration.py
KEYS = ("Bm", "TP", "ST", "BnCal", "BnRaw", "Sap", "Br", "Fol", "kTP", "kST", "kBn", "kSap", "m3")


# 1. component totals ---------------------------------------------------------------------------------------------
def piece_totals(ez: int, mix: dict, v: float) -> dict | None:
    acc = dict.fromkeys(KEYS, 0.0); w = 0.0
    for (g, s), share in mix.items():
        b = None
        for e in (ez, 14):
            try:
                b = biomass("BC", e, g, s, v); e_used = e; break
            except KeyError:
                continue
        if b is None:
            continue
        st, tp, bnf = _cal(e_used, v)
        k = b.bark / b.stemwood if b.stemwood else 0.0
        bn = b.nonmerch_stemwood * bnf
        part = {"Bm": b.merch_stemwood, "TP": tp * b.merch_stemwood, "ST": st * b.merch_stemwood, "BnCal": bn,
                "BnRaw": b.nonmerch_stemwood, "Sap": b.sapling_stemwood, "Br": b.branches, "Fol": b.foliage,
                "kTP": k * tp * b.merch_stemwood, "kST": k * st * b.merch_stemwood, "kBn": k * bn, "kSap": k * b.sapling_stemwood}
        for kk, x in part.items():
            acc[kk] += share * x
        w += share
    if not w:
        return None
    return {kk: x / w for kk, x in acc.items()}  # odt per ha


def totals() -> dict:
    """2023 component totals (odt) over the harvested stands, from the yearly overlay tables (series_analysis.collect)."""
    cache = OUT / "totals.json"
    if cache.exists():
        return json.loads(cache.read_text())
    import series_analysis  # noqa: PLC0415 (imports this module; import here to avoid a cycle)
    T = series_analysis.collect(2023)["T"]
    cache.write_text(json.dumps(T, indent=1))
    return T


# 2. small-tree calibration spread: cluster bootstrap of the PSP plots ------------------------------------------------
def bn_bootstrap(n: int = 400, cell_m: float = 25_000) -> float:
    """Relative SD of the province b_n factor. Plots are resampled in 25 km clusters (installations are spatially
    clustered), class factors recomputed as sum(obs)/sum(mod), then weighted by plot count."""
    D2 = HERE / "out/faib_psp"
    xy = {r["SITE_IDENTIFIER"]: (f(r["BC_ALBERS_X"]), f(r["BC_ALBERS_Y"])) for r in csv.DictReader(open(D2 / "faib_header.csv"))}
    COAST = {"CWH", "CDF", "MH"}
    VCL = ((50, 150), (150, 250), (250, 400), (400, 1e12))
    groups = defaultdict(list)
    for r in csv.DictReader(open(D2 / "psp_calibration_plots.csv")):
        if r["tag_dbh"] == "" or float(r["tag_dbh"]) > 4:
            continue
        vn = float(r["vnet"])
        cls = next(i for i, (lo, hi) in enumerate(VCL) if lo <= vn < hi)
        x, y = xy.get(r["site"], (0.0, 0.0))
        groups[(int(x // cell_m), int(y // cell_m))].append((r["bec"] in COAST, cls, float(r["obs_nonmerch_wood"]), float(r["mod_bn"])))
    keys = list(groups)

    def factors(sample):
        o, m, n_ = defaultdict(float), defaultdict(float), defaultdict(int)
        for kk in sample:
            for coast, cls, ob, mo in groups[kk]:
                o[(coast, cls)] += ob; m[(coast, cls)] += mo; n_[(coast, cls)] += 1
        return {c: o[c] / m[c] for c in o if m[c] and n_[c] >= 10}, n_

    base, nb = factors(keys)
    rng = random.Random(42)
    rel = defaultdict(list)
    for _ in range(n):
        fb, _n = factors([rng.choice(keys) for _ in keys])
        for c in base:
            if c in fb:
                rel[c].append(fb[c] / base[c])
    sd = {c: float(np.std(v)) for c, v in rel.items()}
    W = sum(nb[c] for c in sd)
    return sum(sd[c] * nb[c] for c in sd) / W  # perfectly correlated across classes: conservative


# 3. model --------------------------------------------------------------------------------------------------------
def model(T: dict, x: dict[str, np.ndarray], scale: float, dead_share: float) -> tuple[np.ndarray, np.ndarray]:
    st = T["ST"] * (x["dib"] / DIB0) ** 2
    tp = T["TP"] + T["ST"] - st                      # top + stump = whole stem - merchantable: fixed by FAIB volumes
    bn = T["BnCal"] * x["bn"]
    bark = T["kTP"] * tp / T["TP"] + T["kST"] * st / T["ST"] + T["kBn"] * x["bn"] + T["kSap"]
    stump = st + T["kST"] * st / T["ST"]
    stem = (tp + st + bn + T["Sap"] + bark) * x["e_stem"]
    gross = stem + T["Br"] * x["e_branch"]
    rec = (gross - stump * x["e_stem"]) * (1 - x["r"]) * x["ib"] * x["c"] * x["top"] * x["aged"]
    # Inventory volume error: true volume = VRI x vri. Residue per ha ~ V^0.23 (power law, B10), so residue at a fixed
    # harvest scales with vri^(0.23 - 1) = vri^-0.77.
    s = scale * (1 - x["dead"] * dead_share) * x["vri"] ** -0.77 / 1e6
    return gross * s, rec * s


def main() -> None:
    T = totals()
    H = {r["year"]: float(r["total_harvest_mm3"]) for r in csv.DictReader(open(HERE / "harvest_history_bc.csv"))}["2023"] * 1e6
    s23 = {r["year"]: r for r in csv.DictReader(open(HERE / "out/series/series.csv"))}["2023"]  # from series.py
    scale, dead_share = H / T["m3"], float(s23["dead_share_of_volume"])
    sd_bn = bn_bootstrap()
    # name: (sampler, low, base, high, label/source)
    IN = {
        "e_stem":   ("n", 1 - 2 * 0.08, 1.00, 1 + 2 * 0.08, "Equation error, stem parts: stand CV 8% (Paré et al. 2013, Fig. 2)"),
        "e_branch": ("n", 1 - 2 * 0.18, 1.00, 1 + 2 * 0.18, "Equation error, branches: stand CV 18% (Paré et al. 2013, Fig. 2)"),
        "bn":       ("n", 1 - 2 * sd_bn, 1.00, 1 + 2 * sd_bn, f"Small-tree calibration factor, cluster bootstrap of PSPs (SD {sd_bn:.1%})"),
        "dib":      ("u", 0.85, 0.90, 0.95, "Stump inside/outside-bark diameter ratio (assumption)"),
        "ib":       ("u", 0.56, 0.575, 0.59, "In-block to roadside: FPInterface residue-only runs 0.56–0.59"),
        "c":        ("u", 0.60, 0.725, 0.85, "Roadside recovery: FPInterface 2023 runs 0.60, 2012–2021 runs 0.85"),
        "top":      ("u", 0.91, 1.00, 1.00, "Smaller top diameter moves wood to logs, up to −9% (FPInterface Quesnel)"),
        "aged":     ("u", 0.90, 1.00, 1.00, "Aged slash loss, up to −10% (FPInterface Quesnel)"),
        "r":        ("u", 0.00, 0.00, 0.20, "Extra retention beyond FPInterface in-block share, 0–20%"),
        "vri":      ("ln", math.exp(-2 * VRI_SD), 1.00, math.exp(2 * VRI_SD), f"Inventory volume bias, province-wide (SD {VRI_SD:.0%})"),
        "dead":     ("u", 0.00, 0.00, 1.00, f"Salvaged dead volume: residue like live (0) to none (1); dead share {dead_share:.1%}"),
    }
    ONE_SIDED = ("top", "aged", "r", "dead")  # can only lower recoverable: reported as separate adjustments
    names = [k for k in IN if k not in ONE_SIDED]

    def sample(n: int, rng: np.random.Generator) -> np.ndarray:
        cols = []
        for k in names:
            kind, lo, b, hi, _ = IN[k]
            cols.append(rng.lognormal(0.0, VRI_SD, n) if kind == "ln" else rng.normal(b, (hi - b) / 2, n) if kind == "n" else rng.uniform(lo, hi, n))  # normal/lognormal: low/high = ±2 SD
        return np.column_stack(cols)

    fixed = {k: np.array([IN[k][2]]) for k in ONE_SIDED}
    as_dict = lambda M: fixed | {k: M[:, i] for i, k in enumerate(names)}  # noqa: E731
    base = {k: np.array([IN[k][2]]) for k in IN}
    g0, r0 = (float(a[0]) for a in model(T, base, scale, dead_share))
    unc = {k: np.array([1.0 if k == "bn" else IN[k][2]]) for k in IN}
    gu, ru = (float(a[0]) for a in model(T | {"BnCal": T["BnRaw"], "kBn": T["kBn"] * T["BnRaw"] / T["BnCal"]}, unc, scale, dead_share))

    rng = np.random.default_rng(42)
    N = 20_000
    G, R = model(T, as_dict(sample(N, rng)), scale, dead_share)
    q = lambda a: tuple(float(np.percentile(a, p)) for p in (5, 50, 95))  # noqa: E731

    # Sobol (Saltelli 2010 sampling, Jansen estimators)
    Ns = 2 ** 14
    A, B = sample(Ns, rng), sample(Ns, rng)
    fA, fB = model(T, as_dict(A), scale, dead_share)[1], model(T, as_dict(B), scale, dead_share)[1]
    var = np.var(np.concatenate([fA, fB]))
    sob = {}
    for i, k in enumerate(names):
        ABi = A.copy(); ABi[:, i] = B[:, i]
        fABi = model(T, as_dict(ABi), scale, dead_share)[1]
        sob[k] = (float(np.mean(fB * (fABi - fA)) / var), float(0.5 * np.mean((fA - fABi) ** 2) / var))

    # one-at-a-time swings (two-sided inputs and one-way adjustments)
    oat = {}
    for k in list(IN):
        lo_hi = []
        for v in (IN[k][1], IN[k][3]):
            x = dict(base); x[k] = np.array([v])
            lo_hi.append(float(model(T, x, scale, dead_share)[1][0]))
        oat[k] = lo_hi

    L = [f"2023 BC harvest residue: uncertainty of the adopted estimate (actual harvest {H / 1e6:.1f} Mm3 fixed)", "",
         f"Base (adopted):      gross {g0:.2f} Mt, recoverable {r0:.2f} Mt",
         f"Monte Carlo n={N}:  gross median {q(G)[1]:.2f} (90%: {q(G)[0]:.2f}-{q(G)[2]:.2f}) Mt; "
         f"recoverable median {q(R)[1]:.2f} (90%: {q(R)[0]:.2f}-{q(R)[2]:.2f}) Mt",
         f"Structural case, uncalibrated small-tree term: gross {gu:.2f} Mt, recoverable {ru:.2f} Mt (outside the band)", "",
         "The band varies the two-sided inputs around the adopted assumptions. One-way adjustments are listed below it.", "",
         f"Recoverable: one-at-a-time swing and Sobol indices (n = {Ns} x {len(names) + 2})",
         f"{'input':58s}{'low':>7}{'high':>7}{'S1':>7}{'ST':>7}"]
    for k in sorted(names, key=lambda k: -sob[k][1]):
        L.append(f"{IN[k][4][:57]:58s}{oat[k][0]:7.2f}{oat[k][1]:7.2f}{sob[k][0]:7.2f}{sob[k][1]:7.2f}")
    L += ["", "One-way adjustments (recoverable at the adjustment's limit, all else at base):"]
    for k in ONE_SIDED:
        lo = min(oat[k]); L.append(f"  {IN[k][4][:80]:80s} {lo:5.2f} Mt ({lo / r0 - 1:+.0%})")
    L += ["", "Not covered: VRI volume/species error, choice of the Boudewyn models (see structural case), spatial variation",
          "in recovery. Equation error uses Paré's single-stand CVs applied province-wide (fully correlated), which is conservative:\n"
          "branch_check.py finds Boudewyn branches within 0.96x of tree-level equations over 6,320 PSPs (zones 0.77-1.36)."]
    (OUT / "uncertainty_summary.txt").write_text("\n".join(L) + "\n")
    (OUT / "uncertainty.json").write_text(json.dumps({
        "base": {"gross_mt": g0, "recoverable_mt": r0}, "uncalibrated_bn": {"gross_mt": gu, "recoverable_mt": ru},
        "mc_gross_p5_p50_p95": q(G), "mc_recoverable_p5_p50_p95": q(R), "sd_bn": sd_bn,
        "inputs": {k: IN[k][1:] for k in IN}, "one_sided": list(ONE_SIDED), "sobol_recoverable": sob, "oat_recoverable": oat}, indent=1))
    print("\n".join(L))


if __name__ == "__main__":
    main()
