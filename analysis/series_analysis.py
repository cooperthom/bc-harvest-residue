"""Eight-year series: (1) what drove the change in residue, (2) uncertainty band for every year.

Usage: python series_analysis.py   (overlay tables as for series.py; OVERLAY_DIR to override)
Inputs : yearly overlay parts (see series.py), harvest_history_bc.csv, the PSP calibration (via uncertainty.py).
Outputs: out/series/decomposition.csv, decomposition_summary.txt, year_uncertainty.csv, year_uncertainty_summary.txt,
         year_totals.json (cached component totals per year).

1. Decomposition. Gross residue G = H x p, with H the actual harvest and p gross odt per m3 of standing live volume
   in the year's start blocks. ln G changes by d ln H + d ln p. Residue per m3 is split over strata s (region x
   volume class x pine lead): p = sum_s w_s r_s, w = share of volume, r = odt per m3 in the stratum. The change is
   split with midpoint weights into stand mix (sum dw x mean r) and within-stratum rate (sum mean w x dr); the two
   add up exactly. Single-dimension splits show which part of the mix carries the effect.
2. Uncertainty. Each year's component totals go through uncertainty.model with the same inputs and the same random
   draws in every year (equation and calibration errors are shared by all years). This gives a 90% band per year and
   a band on the 2016 -> 2023 change, where the shared errors largely cancel.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "src"))
from tsa_residue import coef, sp, f  # noqa: E402
import uncertainty as U  # noqa: E402
from series import parts, RES, BEC_EZ, COAST  # noqa: E402

OUT = HERE / "out/series"; OUT.mkdir(parents=True, exist_ok=True)
VB = [(20, 150), (150, 250), (250, 400), (400, 1e9)]
YEARS = range(2010, 2025)


def rows(year: int):
    for fn in parts(year):
        with gzip.open(fn, "rt") as fh:
            for r in csv.DictReader(fh):
                bec = r["bec"]
                v = f(r["v175"]) if bec in COAST and r["v175"] not in ("", None) else f(r["v125"])
                if r["l2"] != "T" or v < 20:
                    continue
                mix = {}
                for i in range(1, 7):
                    k = sp(r[f"s{i}"])
                    if k:
                        mix[k] = mix.get(k, 0) + f(r[f"p{i}"]) / 100
                ez = 4 if r["ne"] == "1" else BEC_EZ.get(bec, 14)
                yield r, bec, v, f(r["ha"]), mix, ez


def collect(year: int) -> dict:
    T = dict.fromkeys(U.KEYS, 0.0); strata = defaultdict(lambda: [0.0, 0.0]); dead = live = 0.0
    for r, bec, v, ha, mix, ez in rows(year):
        c = coef(ez, mix, v) or coef(14, mix, v)
        p = U.piece_totals(ez, mix, v)
        if not c or not p:
            continue
        m3 = v * ha
        for k in U.KEYS[:-1]:
            T[k] += p[k] * ha
        T["m3"] += m3
        reg = "coast" if bec in COAST else "interior"
        vb = next(f"{lo}-{int(hi) if hi < 1e8 else '+'}" for lo, hi in VB if lo <= v < hi)
        pine = "pine" if (r["s1"] or "").upper().startswith("PL") else "other"
        s = strata[f"{reg}|{vb}|{pine}"]
        s[0] += m3; s[1] += (c["tops_stumps"] + c["sapling"] + c["bark_residue"] + c["branches"]) * m3
        live += m3; dead += f(r["dead"]) * ha
    return {"T": T, "strata": dict(strata), "dead_share": dead / (live + dead)}


def split(a: dict, b: dict, dims: tuple[int, ...]):
    """Mix and rate effects on gross odt/m3 from year a to b, strata merged to the given key dimensions."""
    def agg(S):
        o = defaultdict(lambda: [0.0, 0.0])
        for k, (m3, g) in S.items():
            kk = "|".join(k.split("|")[i] for i in dims); o[kk][0] += m3; o[kk][1] += g
        tot = sum(x[0] for x in o.values())
        return {k: (m3 / tot, g / m3) for k, (m3, g) in o.items()}
    A, B = agg(a), agg(b); mix = rate = 0.0
    for k in set(A) | set(B):
        wa, ra = A.get(k, (0.0, None)); wb, rb = B.get(k, (0.0, None))
        ra = rb if ra is None else ra; rb = ra if rb is None else rb
        mix += (wb - wa) * (ra + rb) / 2; rate += (wa + wb) / 2 * (rb - ra)
    return mix, rate


def main() -> None:
    harv = {int(r["year"]): float(r["total_harvest_mm3"]) * 1e6 for r in csv.DictReader(open(HERE / "harvest_history_bc.csv"))}
    cache = OUT / "year_totals.json"
    Y = json.loads(cache.read_text()) if cache.exists() else {}
    for y in YEARS:
        if str(y) not in Y and parts(y):
            Y[str(y)] = collect(y); print("collected", y, flush=True)
    cache.write_text(json.dumps(Y, indent=1))
    yrs = sorted(int(y) for y in Y if int(y) in harv)  # years without a harvest total are collected but skipped

    # 1. decomposition ----------------------------------------------------------------------------------------------
    pm = {y: sum(g for _, g in Y[str(y)]["strata"].values()) / sum(m for m, _ in Y[str(y)]["strata"].values()) for y in yrs}
    L = ["Why gross residue changed, 2016-2023 (gross odt = harvest x odt per m3; per-m3 change split by stand mix)", ""]
    D = []
    pairs = [(yrs[0], yrs[-1])] + list(zip(yrs, yrs[1:]))
    for a, b in pairs:
        dlnG = math.log(harv[b] * pm[b] / (harv[a] * pm[a])); dlnH = math.log(harv[b] / harv[a]); dlnp = math.log(pm[b] / pm[a])
        mix, rate = split(Y[str(a)]["strata"], Y[str(b)]["strata"], (0, 1, 2))
        dp = pm[b] - pm[a]
        row = {"from": a, "to": b, "gross_change_pct": round((math.exp(dlnG) - 1) * 100, 1),
               "harvest_share_of_lnchange": round(dlnH / dlnG, 3) if dlnG else None,
               "per_m3_change_pct": round((pm[b] / pm[a] - 1) * 100, 2),
               "mix_odt_m3": round(mix, 5), "rate_odt_m3": round(rate, 5)}
        for lab, dims in (("mix_region", (0,)), ("mix_volclass", (1,)), ("mix_pine", (2,))):
            row[lab] = round(split(Y[str(a)]["strata"], Y[str(b)]["strata"], dims)[0], 5)
        D.append(row)
        if (a, b) == pairs[0]:
            L += [f"{a} -> {b}: gross residue {row['gross_change_pct']:+.1f}% "
                  f"(harvest {(harv[b] / harv[a] - 1) * 100:+.1f}%, residue per m3 {row['per_m3_change_pct']:+.2f}%)",
                  f"  In log terms {dlnH / dlnG:.0%} of the change is harvest, {dlnp / dlnG:.0%} is residue per m3.",
                  f"  Residue per m3 {pm[a]:.4f} -> {pm[b]:.4f} odt/m3 ({dp:+.4f}):",
                  f"    stand mix (region x volume class x pine lead) {mix:+.4f}, within-stratum rate {rate:+.4f}",
                  f"    mix by one dimension at a time: region {row['mix_region']:+.4f}, volume class {row['mix_volclass']:+.4f}, "
                  f"pine lead {row['mix_pine']:+.4f}", "", "Year to year:",
                  f"{'years':>11}{'gross %':>9}{'per m3 %':>10}{'mix':>9}{'rate':>9}{'region':>9}{'vol cls':>9}{'pine':>9}"]
        else:
            L.append(f"{a}->{b:>6}{row['gross_change_pct']:>9.1f}{row['per_m3_change_pct']:>10.2f}{mix:>9.4f}{rate:>9.4f}"
                     f"{row['mix_region']:>9.4f}{row['mix_volclass']:>9.4f}{row['mix_pine']:>9.4f}")
    with open(OUT / "decomposition.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(D[0])); w.writeheader(); w.writerows(D)
    L += ["", "Volume shares by stratum (first and last year):"]
    for k in sorted(set(Y[str(yrs[0])]["strata"]) | set(Y[str(yrs[-1])]["strata"])):
        sh = []
        for y in (yrs[0], yrs[-1]):
            S = Y[str(y)]["strata"]; tot = sum(m for m, _ in S.values()); m, g = S.get(k, (0.0, 0.0))
            sh.append(f"{m / tot:6.1%} at {g / m if m else float('nan'):.3f}")
        L.append(f"  {k:28s} {sh[0]:>18}   {sh[1]:>18}")
    (OUT / "decomposition_summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))

    # 2. uncertainty per year (same draws every year) ----------------------------------------------------------------
    sd_bn = U.bn_bootstrap()
    IN = {"e_stem": ("n", 1.0, 0.08), "e_branch": ("n", 1.0, 0.18), "bn": ("n", 1.0, sd_bn), "dib": ("u", 0.85, 0.95),
          "ib": ("u", 0.56, 0.59), "c": ("u", 0.60, 0.85), "vri": ("ln", 0.0, U.VRI_SD)}
    rng = np.random.default_rng(42); N = 20_000
    X = {k: (rng.normal(a, b, N) if t == "n" else rng.uniform(a, b, N) if t == "u" else rng.lognormal(a, b, N)) for k, (t, a, b) in IN.items()}
    X |= {"top": np.ones(1), "aged": np.ones(1), "r": np.zeros(1), "dead": np.zeros(1)}
    base = {k: np.array([1.0]) for k in ("e_stem", "e_branch", "bn", "top", "aged", "c", "ib", "vri")}
    base |= {"dib": np.array([0.9]), "ib": np.array([0.575]), "c": np.array([0.725]), "r": np.zeros(1), "dead": np.zeros(1)}
    q = lambda a: [round(float(np.percentile(a, p)), 2) for p in (5, 50, 95)]  # noqa: E731
    out, draws = [], {}
    for y in yrs:
        T = Y[str(y)]["T"]; sc = harv[y] / T["m3"]; ds = Y[str(y)]["dead_share"]
        g0, r0 = (float(v[0]) for v in U.model(T, base, sc, ds))
        G, R = U.model(T, X, sc, ds); draws[y] = R
        out.append({"year": y, "gross_mt": round(g0, 2), "gross_p5": q(G)[0], "gross_p95": q(G)[2],
                    "recoverable_mt": round(r0, 2), "rec_p5": q(R)[0], "rec_p95": q(R)[2],
                    "rec_dead_none_mt": round(float(U.model(T, base | {"dead": np.ones(1)}, sc, ds)[1][0]), 2)})
    with open(OUT / "year_uncertainty.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    ch = draws[yrs[-1]] / draws[yrs[0]] - 1
    L = [f"Residue by year with 90% bands (Monte Carlo n={N}, same draws every year; VRI SD {U.VRI_SD:.0%})", "",
         f"{'year':>6}{'gross':>8}{'90% band':>14}{'recov':>8}{'90% band':>14}{'dead=0':>8}"]
    for o in out:
        L.append(f"{o['year']:>6}{o['gross_mt']:>8.2f}{o['gross_p5']:>7.2f}-{o['gross_p95']:<6.2f}{o['recoverable_mt']:>8.2f}"
                 f"{o['rec_p5']:>7.2f}-{o['rec_p95']:<6.2f}{o['rec_dead_none_mt']:>8.2f}")
    L += ["", f"Recoverable change {yrs[0]} -> {yrs[-1]}: median {np.median(ch):+.1%} (90%: {np.percentile(ch, 5):+.1%} to "
          f"{np.percentile(ch, 95):+.1%}). Shared errors cancel in the ratio; the change is known far better than the level.",
          "dead=0: recoverable if salvaged dead volume carries no residue (one-way adjustment, outside the band).",
          "Each year's base is from the yearly overlay; 2023 matches uncertainty.py."]
    (OUT / "year_uncertainty_summary.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
