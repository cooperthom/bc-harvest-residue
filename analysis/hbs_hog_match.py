"""Bush grind (HBS Hogged Tree Material) vs modelled residue on the same timber marks' blocks.

Usage: .venv/bin/python hbs_hog_match.py
Inputs : out/hbs/hbs_hog.csv (hbs_parse.py on the HF reports), literature/hbs_requests.csv,
         VRI 2015/2018/2022 rank-1 zips in data/vri (path via VRI_DIR env)
Outputs: out/hbs/ften_hog.gpkg (cached), out/hbs/hog_marks.csv, hog_summary.txt, hog_vs_model.png

Pre-harvest stands: blocks whose harvest started >= 2022 use VRI 2022, 2019-2021 use VRI 2018, earlier VRI 2015.
Hog volume (m3, mostly weight-scaled) -> odt with 0.40 odt/m3 (range 0.35-0.45 reported).
Model: gross residue excl. foliage (Boudewyn); recoverable = gross x 0.575 x (0.60-0.85), mid 0.725.
One-sided test: delivered grind should not exceed modelled recoverable residue on the same blocks.
"""
from __future__ import annotations

import csv
import hashlib
import time
import os
import re
import statistics
import subprocess
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vol175 import live as live175, VINTAGE  # noqa: E402
from tsa_residue import coef, sp, f  # noqa: E402

H = HERE / "out/hbs"
VRI = Path(os.environ.get("VRI_DIR", HERE.parent / "data/vri"))
WFS = ("https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json&srsName=EPSG:3005"
       "&typeName=pub:WHSE_FOREST_TENURE.FTEN_CUT_BLOCK_POLY_SVW&count=10000&CQL_FILTER=")
BEC_EZ = {"CWH": 13, "CDF": 13, "MH": 13, "SWB": 12, "BWBS": 9}
FIELDS = ("FEATURE_ID,BCLCS_LEVEL_2,BEC_ZONE_CODE,LIVE_STAND_VOLUME_125,DEAD_STAND_VOLUME_125,"
          + ",".join(f"SPECIES_CD_{i},SPECIES_PCT_{i}" for i in range(1, 7)))
ODT, ODT_LO, ODT_HI = 0.40, 0.35, 0.45
IB, RD_LO, RD_MID, RD_HI = 0.575, 0.60, 0.725, 0.85

def _manifest():
    """request -> [request, district, district_code, year, billing] from literature/hbs_requests.csv."""
    return {r["request"]: [r["request"], r["district"], r["district_code"], r["year"], r["billing"]]
            for r in csv.DictReader(open(HERE / "literature/hbs_requests.csv"))}

req = _manifest()
HOG, DIST = defaultdict(float), {}
for r in csv.DictReader(open(H / "hbs_hog.csv")):
    if r["unit_type"] == "MARK" and float(r["m3"]):
        HOG[r["unit"]] += float(r["m3"]); DIST[r["unit"]] = req[r["request"]][1]
# ALL_YEARS=1: also marks with grind only in 2019-21 or 2024 (hbs_span.csv from hbs_rollout.sh ROLLOUT_KIND=span);
# their 2022-23 HOG is 0, and hbs_hog_life.py computes the 2019-24 ratios.
if os.environ.get("ALL_YEARS") == "1" and (H / "hbs_span.csv").exists():
    sreq = req
    for r in csv.DictReader(open(H / "hbs_span.csv")):
        q = sreq.get(r["request"])
        if q and q[4] == "hog" and r["unit_type"] == "MARK" and float(r["m3"] or 0):
            HOG.setdefault(r["unit"], 0.0); DIST.setdefault(r["unit"], q[1])
marks = sorted(HOG)

g = H / "ften_hog.gpkg"
have = set()
if g.exists():
    have = {l.strip() for l in subprocess.run(["ogr2ogr", "-f", "CSV", "/vsistdout/", str(g), "-dialect", "SQLite", "-sql",
            "SELECT DISTINCT TIMBER_MARK FROM ften"], capture_output=True, text=True, check=True).stdout.splitlines()[1:]}
fetched = H / "ften_hog_fetched.txt"  # marks already asked for (some have no FTEN blocks)
asked = set(fetched.read_text().split()) if fetched.exists() else set(have)
todo = [m for m in marks if m not in asked]
if todo:
    for i in range(0, len(todo), 60):
        q = urllib.parse.quote("TIMBER_MARK IN (%s)" % ",".join("'" + m.replace("'", "''") + "'" for m in todo[i:i + 60]))
        page = H / "page.json"
        subprocess.run(["curl", "-sSfL", "--retry", "4", "--retry-all-errors", "-m", "600", "-o", str(page), WFS + q], check=True)
        if '"features":[]' in page.read_text()[:2000].replace(" ", ""):
            page.unlink(); continue
        subprocess.run(["ogr2ogr", "-f", "GPKG", *(["-update", "-append"] if g.exists() else []), str(g), str(page),
                        "-nln", "ften", "-nlt", "PROMOTE_TO_MULTI"], check=True)
        page.unlink(); time.sleep(3)
    fetched.write_text("\n".join(sorted(asked | set(todo))) + "\n")

out = subprocess.run(["ogr2ogr", "-f", "CSV", "/vsistdout/", str(g), "-dialect", "SQLite", "-sql",
                      "SELECT TIMBER_MARK m, min(DISTURBANCE_START_DATE) d0, max(DISTURBANCE_END_DATE) d1, "
                      "round(sum(ST_Area(geom))/1e4,1) ha FROM ften GROUP BY TIMBER_MARK"], capture_output=True, text=True, check=True).stdout
info = {r["m"]: r for r in csv.DictReader(out.splitlines())}


def vintage(d0: str) -> int:
    y = int(d0[:4]) if d0 else 2023
    return 2022 if y >= 2022 else 2018 if y >= 2019 else 2015


groups = defaultdict(list)
for m in marks:
    if m in info:
        groups[(DIST[m], vintage(info[m]["d0"]))].append(m)

M = defaultdict(lambda: defaultdict(float))
for (dist, vin), ms in sorted(groups.items()):
    tag = f"{dist}_{vin}" + ("" if os.environ.get("ALL_YEARS") != "1" else "_all" + hashlib.md5(" ".join(ms).encode()).hexdigest()[:6])
    blk = H / f"hogblk_{tag}.gpkg"; pcs = H / f"hogpcs_{tag}.gpkg"; csvp = H / f"hogpcs_{tag}.csv"
    if not csvp.exists():
        for p in (blk, pcs):
            p.unlink(missing_ok=True)
        inl = ",".join("'" + m.replace("'", "''") + "'" for m in ms)
        subprocess.run(["ogr2ogr", "-f", "GPKG", str(blk), str(g), "-dialect", "SQLite", "-nln", "blocks", "-nlt", "MULTIPOLYGON",
                        "-sql", f"SELECT TIMBER_MARK, ST_MakeValid(geom) AS geom FROM ften WHERE TIMBER_MARK IN ({inl})"], check=True)
        subprocess.run(["ogr2ogr", "-f", "GPKG", "-update", str(blk), str(blk), "-nln", "mask", "-dialect", "SQLite",
                        "-sql", "SELECT ST_Union(geom) AS geom FROM blocks"], check=True)
        ext = subprocess.run(["ogrinfo", "-so", str(blk), "mask"], capture_output=True, text=True).stdout
        x0, y0, x1, y1 = re.search(r"Extent: \((.*), (.*)\) - \((.*), (.*)\)", ext).groups()
        subprocess.run(["ogr2ogr", "-f", "GPKG", str(pcs), f"/vsizip/{VRI}/VEG_COMP_LYR_R1_POLY_{vin}.gdb.zip", "VEG_COMP_LYR_R1_POLY",
                        "-nln", "pieces", "-spat", x0, y0, x1, y1, "-clipsrc", str(blk), "-clipsrclayer", "mask",
                        "-nlt", "PROMOTE_TO_MULTI", "-makevalid", "-select", FIELDS], check=True)
        subprocess.run(["ogr2ogr", "-f", "GPKG", "-update", str(pcs), str(blk), "blocks", "-nln", "blocks"], check=True)
        gc = next(l.split("= ")[1].strip() for l in subprocess.run(["ogrinfo", "-so", str(pcs), "pieces"], capture_output=True,
                                                                    text=True).stdout.splitlines() if l.startswith("Geometry Column"))
        subprocess.run(["ogr2ogr", "-f", "CSV", str(csvp), str(pcs), "-dialect", "SQLite", "-sql",
                        f"SELECT b.TIMBER_MARK mark, ST_X(ST_PointOnSurface(p.{gc})) x, ST_Y(ST_PointOnSurface(p.{gc})) y, "
                        f"ST_Area(p.{gc})/1e4 ha, p.FEATURE_ID vri_fid, p.BCLCS_LEVEL_2, p.BEC_ZONE_CODE, p.LIVE_STAND_VOLUME_125 live, "
                        "p.DEAD_STAND_VOLUME_125 dead, " + ", ".join(f"p.SPECIES_CD_{i} s{i}, p.SPECIES_PCT_{i} p{i}" for i in range(1, 7)) +
                        f" FROM pieces p JOIN blocks b ON ST_Intersects(b.geom, ST_PointOnSurface(p.{gc}))"], check=True)
        for p in (blk, pcs):
            p.unlink(missing_ok=True)
        print(f"{tag}: {len(ms)} marks overlaid", flush=True)
    for r in csv.DictReader(open(csvp)):
        s = M[r["mark"]]; s["vintage"] = vin
        ha, v = f(r["ha"]), live175(r.get("vri_fid"), r["BEC_ZONE_CODE"], f(r["live"]), int(vin))
        s["ha_all"] += ha
        if r["BCLCS_LEVEL_2"] != "T" or v < 20:
            continue
        mix = {}
        for i in range(1, 7):
            k = sp(r[f"s{i}"])
            if k:
                mix[k] = mix.get(k, 0) + f(r[f"p{i}"]) / 100
        c = coef(BEC_EZ.get(r["BEC_ZONE_CODE"], 14), mix, v) or coef(14, mix, v)
        if not c:
            continue
        m3 = v * ha
        s["ha"] += ha; s["live_m3"] += m3; s["dead_m3"] += f(r["dead"]) * ha
        s["gross"] += (c["tops_stumps"] + c["sapling"] + c["bark_residue"] + c["branches"]) * m3
        s["stumps"] = s.get("stumps", 0.0) + c["merch_stumps"] * m3

rows = []
for m in marks:
    s = M.get(m)
    if not s or not s.get("ha"):
        continue
    scale = s["ha_all"] / s["ha"]  # extend modelled residue to unstocked/depleted parts of the blocks at the stocked rate
    gross = s["gross"] * scale
    avail = (s["gross"] - s.get("stumps", 0.0)) * scale  # stumps not recoverable
    rows.append({"mark": m, "district": DIST[m], "vintage": int(s["vintage"]), "ha_blocks": round(s["ha_all"], 1),
                 "usable_share": round(s["ha"] / s["ha_all"], 2), "hog_m3": round(HOG[m]), "hog_odt": round(HOG[m] * ODT),
                 "model_gross_odt": round(gross), "model_recov_lo": round(avail * IB * RD_LO), "model_recov_mid": round(avail * IB * RD_MID),
                 "model_recov_hi": round(avail * IB * RD_HI),
                 "hog_over_recov_mid": round(HOG[m] * ODT / (avail * IB * RD_MID), 3) if avail else "",
                 "hog_over_gross": round(HOG[m] * ODT / gross, 3) if gross else "",
                 "hog_odt_per_ha": round(HOG[m] * ODT / s["ha_all"], 1),
                 # per m3 of standing live volume on the mark's stocked mapped stands (independent of how much area is mapped)
                 "model_live_m3": round(s["live_m3"]),
                 "model_dead_m3": round(s["dead_m3"]),
                 "dead_share": round(s["dead_m3"] / (s["live_m3"] + s["dead_m3"]), 3) if s["live_m3"] + s["dead_m3"] else "",
                 "model_recov_mid_per_m3": round((s["gross"] - s.get("stumps", 0.0)) * IB * RD_MID / s["live_m3"], 4) if s["live_m3"] else ""})
with open(H / ("hog_marks_all.csv" if os.environ.get("ALL_YEARS") == "1" else "hog_marks.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
if os.environ.get("ALL_YEARS") == "1":
    print(f"{len(rows)} marks modelled -> hog_marks_all.csv"); sys.exit(0)

good = [r for r in rows if r["usable_share"] >= 0.8]
L = [f"Bush grind (HF), 2022-2023: {len(marks)} marks with volume, {sum(HOG.values()):,.0f} m3; {len(info)} marks with FTEN blocks; "
     f"{len(rows)} with VRI stands; {len(good)} with >= 80% of block area stocked in the VRI vintage"]
for lab, rs in (("all matched", rows), ("stocked >= 80%", good)):
    hog = sum(r["hog_odt"] for r in rs); gr = sum(r["model_gross_odt"] for r in rs); rc = sum(r["model_recov_mid"] for r in rs)
    over = [r for r in rs if r["hog_odt"] * ODT_LO / ODT > r["model_recov_hi"]]
    ratio = sorted(r["hog_over_recov_mid"] for r in rs if r["hog_over_recov_mid"] != "")
    L += [f"[{lab}] {len(rs)} marks, {sum(r['ha_blocks'] for r in rs):,.0f} ha",
          f"  delivered grind {hog:,.0f} odt vs modelled gross {gr:,.0f} odt and recoverable (mid) {rc:,.0f} odt",
          f"  pooled: grind = {hog / gr:.0%} of gross, {hog / rc:.0%} of modelled recoverable; per ha {hog / sum(r['ha_blocks'] for r in rs):.1f} odt/ha",
          f"  per mark grind/recoverable: median {statistics.median(ratio):.0%}, IQR {statistics.quantiles(ratio, n=4)[0]:.0%}-{statistics.quantiles(ratio, n=4)[2]:.0%}",
          f"  marks where grind exceeds modelled recoverable even at the bounds (0.35 odt/m3 vs high recovery): {len(over)}"
          + (f" ({', '.join(r['mark'] for r in over[:10])})" if over else "")]
(H / "hog_summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(6.4, 5.6), dpi=170)
for r in rows:
    col = "#2b6c8f" if r["usable_share"] >= 0.8 else "#bbbbbb"
    ax.scatter(r["model_recov_mid"] / r["ha_blocks"], r["hog_odt"] / r["ha_blocks"], s=max(8, r["ha_blocks"] / 4), color=col, alpha=0.75, lw=0)
lim = max(max(r["model_recov_mid"] / r["ha_blocks"] for r in rows), max(r["hog_odt"] / r["ha_blocks"] for r in rows)) * 1.05
ax.plot([0, lim], [0, lim], ls="--", color="#888", lw=0.8, label="grind = modelled recoverable")
ax.set_xlim(0, lim); ax.set_ylim(0, lim)
ax.set_xlabel("Modelled recoverable residue (odt/ha)"); ax.set_ylabel("Bush grind delivered, HBS (odt/ha, 0.40 odt/m³)")
ax.set_title("Delivered bush grind vs modelled recoverable residue,\nsame timber marks (2022–2023)", fontsize=10.5)
ax.legend(fontsize=8, frameon=False); ax.spines[["top", "right"]].set_visible(False)
fig.text(0.01, -0.02, "Points above the line: more delivered than the model says is recoverable. Grey: < 80% of block area stocked in the VRI vintage. "
         "Point size: block area.", fontsize=7, color="#444", wrap=True)
fig.savefig(H / "hog_vs_model.png", bbox_inches="tight")
print("figure ->", H / "hog_vs_model.png")
