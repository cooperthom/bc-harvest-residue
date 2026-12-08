"""Compare this study's stand-by-stand residue with the FPInterface report for one TSA.

Usage: python validate_tsa.py <pieces_csv> <ecozone|auto> "<TSA name in crosswalk>"
Gross = non-merchantable biomass excl. foliage (tops/stumps, saplings, bark on residue, branches).
Recovered = this study's gross x FPInterface's own recovered/gross fraction for that run, so the
comparison isolates the biomass estimate. Prints one CSV-style summary line too.
"""
from __future__ import annotations
import csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vol175 import live as live175, VINTAGE  # noqa: E402
from tsa_residue import coef, sp, f  # noqa: E402

pieces, ez_arg, name = sys.argv[1], sys.argv[2], sys.argv[3]

# BEC zone -> Boudewyn/CBM ecozone. 'auto' uses this per stand; BWBS is Taiga Plains (4) in
# Fort Nelson and Boreal Plains (9) elsewhere. Species missing from an ecozone fall back to 14.
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}


def ecozone(bec: str) -> int:
    if ez_arg != "auto":
        return int(ez_arg)
    if bec == "BWBS" and "Fort Nelson" in name:
        return 4
    return BEC_EZ.get(bec, 14)


def coef_any(bec, mix, v):
    """Coefficients in the stand's ecozone; species absent there use ecozone 14."""
    ez = ecozone(bec)
    out, w = {}, 0.0
    for k, share in mix.items():
        c = coef(ez, {k: 1.0}, v) or (coef(14, {k: 1.0}, v) if ez != 14 else None)
        if not c:
            continue
        for kk, vv in c.items():
            out[kk] = out.get(kk, 0.0) + share * vv
        w += share
    return {kk: vv / w for kk, vv in out.items()} if w else None

fpi = next(r for r in csv.DictReader(open(Path(__file__).parent / "literature/tsa_crosswalk.csv")) if r["tsa"] == name)
G = V = A = 0.0; skipped = 0.0
for r in csv.DictReader(open(pieces)):
    v, a = live175(r.get("FEATURE_ID"), r["BEC_ZONE_CODE"], f(r["live_m3ha"]), 2022), f(r["ha"])
    if r["BCLCS_LEVEL_2"] != "T" or v < 20:
        continue
    mix = {}
    for i in range(1, 7):
        k = sp(r[f"s{i}"])
        if k: mix[k] = mix.get(k, 0) + f(r[f"p{i}"]) / 100
    c = coef_any(r["BEC_ZONE_CODE"], mix, v)
    if not c:
        skipped += a; continue
    # compare without merchantable-tree stumps: FPInterface gross and recovery exclude stump wood
    G += (c["tops_stumps"] - c["merch_stumps"] + c["sapling"] + c["bark_residue"] + c["branches"]) * v * a
    V += v * a; A += a
ours_g_m3, ours_g_ha, ours_vol = G / V, G / A, V / A
fa, fm = f(fpi["area_ha"]), f(fpi["merch_m3"])
fg = f(fpi["gross_nonmerch_odt"]); frr = f(fpi["recovered_residue_odt"])
fpi_vol = fm / fa if fa else None
frac = f(fpi["recovered_frac_of_gross"]) if fpi["recovered_frac_of_gross"] else None
print(f"{name}: ours {A:,.0f} ha, {V/1e6:.2f} Mm3, {ours_vol:.0f} m3/ha (skipped {skipped:,.0f} ha unmapped)")
print(f"  FPInterface run {fpi['run_date'] or fpi['report_date']}: {fpi_vol:.0f} m3/ha" if fpi_vol else "  FPInterface: no area")
row = [name, ez_arg, round(ours_vol), round(fpi_vol) if fpi_vol else ""]
if fg:
    print(f"  gross odt/m3: ours {ours_g_m3:.3f} vs FPI {fg/fm:.3f} ({ours_g_m3/(fg/fm)-1:+.0%});"
          f" odt/ha: ours {ours_g_ha:.1f} vs FPI {fg/fa:.1f} ({ours_g_ha/(fg/fa)-1:+.0%})")
    rec_ours = ours_g_m3 * frac
    print(f"  recovered odt/m3 (FPI frac {frac:.2f}): ours {rec_ours:.3f} vs FPI {frr/fm:.3f} ({rec_ours/(frr/fm)-1:+.0%})")
    adj = ours_g_m3 * (ours_vol / fpi_vol) ** 0.77
    print(f"  volume-adjusted per m3 (x (ours/FPI m3/ha)^0.77): ours {adj:.3f} vs FPI {fg/fm:.3f} ({adj/(fg/fm)-1:+.0%})")
    row += [round(ours_g_m3, 4), round(fg / fm, 4), round(ours_g_ha, 1), round(fg / fa, 1), round(adj, 4)]
else:
    rr_m3 = frr / fm
    road = f(fpi["roadside_recovery_frac"])
    rec_ours = ours_g_m3 * 0.575 * road * (0.8 if fpi["software_vintage"] in ("2012-2017", "2011 test case") else 1.0)
    adj = rec_ours * (ours_vol / fpi_vol) ** 0.77 if fpi_vol else None
    print(f"  FPI gross not parsed; recovered via 0.575 x roadside {road:.2f}: ours {rec_ours:.3f} vs FPI {rr_m3:.3f} ({rec_ours/rr_m3-1:+.0%})"
          + (f"; volume-adjusted {adj:.3f} ({adj/rr_m3-1:+.0%})" if adj else ""))
    row += [round(ours_g_m3, 4), "", round(ours_g_ha, 1), "", "", round(rec_ours, 4), round(rr_m3, 4), round(adj, 4) if adj else ""]
print("SUMMARY," + ",".join(map(str, row)))
