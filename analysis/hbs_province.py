"""Provincial table and map of HBS billed waste, 2022-2023, by natural resource district.

Usage: .venv/bin/python hbs_province.py
Inputs : out/hbs/hbs_<District>.csv (hbs_parse.py; Cascades/NorthIsland/PrinceGeorge use the earlier file names),
         out/hbs/waste_ratios.csv (hbs_waste_ratios.py), out/hbs/nr_districts.json (WFS ADM_NR_DISTRICTS_SPG, fetched if missing; map only),
         out/bc_2023/land_simple.gpkg (base map)
Outputs: out/hbs/province_waste.csv, province_summary.txt, province_waste_map.png

District share = all waste billed / all normal-billed scaled volume, 2022 + 2023 combined, timber marks of the district
harvested. Matched = marks with all blocks harvested 2022-01..2023-06 (see hbs_waste_ratios.py).
"""
from __future__ import annotations

import csv
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"
FILES: dict[str, str] = {}  # all districts: out/hbs/hbs_<District>.csv (hbs_build.py)
CODE = {"Cascades": "DCS", "PrinceGeorge": "DPG", "NorthIsland": "DNI", "100MileHouse": "DMH", "CampbellRiver": "DCR",
        "CaribooChilcotin": "DCC", "Chilliwack": "DCK", "CoastMountains": "DKM", "FortNelson": "DFN", "HaidaGwaii": "DQC",
        "Mackenzie": "DMK", "Nadina": "DND", "OkanaganShuswap": "DOS", "Peace": "DPC", "Quesnel": "DQU", "RockyMountain": "DRM",
        "SeaToSky": "DSQ", "Selkirk": "DSE", "SkeenaStikine": "DSS", "SouthIsland": "DSI", "StuartNechako": "DVA",
        "SunshineCoast": "DSC", "ThompsonRivers": "DKA"}
COAST = {"DCK", "DCR", "DNI", "DQC", "DSC", "DSI", "DSQ", "DKM"}

ratios = {r["district"]: r for r in csv.DictReader(open(H / "waste_ratios.csv"))}
rows = []
for name, code in CODE.items():
    f = H / FILES.get(name, f"hbs_{name}.csv")
    W, N = defaultdict(float), defaultdict(float)
    marks = set()
    for r in csv.DictReader(open(f)):
        if r["unit_type"] != "MARK":
            continue
        y = r["month"][:4]
        if y not in ("2022", "2023"):
            continue
        marks.add(r["unit"])
        (W if r["billing_type"] == "Waste" else N)[y] += float(r["m3"])
    q = ratios.get(name, {})
    w, n = sum(W.values()), sum(N.values())
    rows.append({"district": name, "code": code, "coast": code in COAST, "timber_marks": len(marks),
                 "waste_m3_2022_23": round(w), "normal_m3_2022_23": round(n), "district_share": round(w / n, 4) if n else "",
                 "matched_marks": q.get("matched_marks", ""), "matched_pooled": q.get("matched_pooled", ""),
                 "matched_median": q.get("matched_median", ""), "matched_waste_m3_per_ha": q.get("waste_m3_per_ha", ""),
                 "matched_scaled_m3_per_ha": q.get("scaled_m3_per_ha", "")})
with open(H / "province_waste.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

f = lambda x: float(x) if x not in ("", None) else None
tot_w = sum(r["waste_m3_2022_23"] for r in rows); tot_n = sum(r["normal_m3_2022_23"] for r in rows)
cw = sum(r["waste_m3_2022_23"] for r in rows if r["coast"]); cn = sum(r["normal_m3_2022_23"] for r in rows if r["coast"])
iw, in_ = tot_w - cw, tot_n - cn
mm = sum(int(r["matched_marks"] or 0) for r in rows)
med = sorted(f(r["matched_median"]) for r in rows if f(r["matched_median"]) is not None and int(r["matched_marks"] or 0) >= 10)
L = ["HBS billed waste, BC, 2022-2023 (all 23 natural resource districts)",
     f"  timber marks with billing: {sum(r['timber_marks'] for r in rows):,}; waste {tot_w / 1e6:.2f} Mm3; normal scaled {tot_n / 1e6:.1f} Mm3",
     f"  province waste share {tot_w / tot_n:.1%} (coast {cw / cn:.1%}, interior {iw / in_:.1%})",
     f"  block-matched marks: {mm}; district medians (districts with >= 10 matched marks): "
     f"min {min(med):.1%}, median {med[len(med) // 2]:.1%}, max {max(med):.1%}",
     "  Forest Practices Board (2010a), 2004-2008: 4.3% province (coast 12.4%, N. Interior 2.6%, S. Interior 2.0%)", ""]
L += [f"  {r['district']:18} share {r['district_share']:.1%}  matched {r['matched_marks']:>3} marks, median "
      f"{(f(r['matched_median']) or 0):.1%}, {r['matched_waste_m3_per_ha'] or '-':>5} m3/ha" for r in sorted(rows, key=lambda r: -(r['district_share'] or 0))]
(H / "province_summary.txt").write_text("\n".join(L) + "\n")
print("\n".join(L))

# ---- map ----
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import Polygon
from matplotlib.colors import Normalize
csv.field_size_limit(sys.maxsize)


def rings(src, layer, extra=()):
    out = H / f"_{layer}.csv"
    subprocess.run(["ogr2ogr", "-f", "CSV", str(out), str(src), *( [layer] if layer else []), "-lco", "GEOMETRY=AS_WKT",
                    "-simplify", "500", *extra], check=True, capture_output=True)
    res = []
    for r in csv.DictReader(open(out)):
        for ring in re.findall(r"\(\(([^()]+)\)", r["WKT"]):
            res.append((r, [tuple(map(float, p.split()[:2])) for p in ring.split(",")]))
    out.unlink()
    return res


# Map (not used in the paper): district boundaries from the WFS; skipped without a land outline.
if not (H / "nr_districts.json").exists():
    subprocess.run(["curl", "-fsSL", "-m", "600", "-o", str(H / "nr_districts.json"),
                    "https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&outputFormat=json"
                    "&srsName=EPSG:3005&typeName=pub:WHSE_ADMIN_BOUNDARIES.ADM_NR_DISTRICTS_SPG"], check=True)
if not (HERE / "out/bc_2023/land_simple.gpkg").exists():
    print("province map skipped: out/bc_2023/land_simple.gpkg (land outline) not present"); sys.exit(0)
dist = rings(H / "nr_districts.json", "")
land = rings(HERE / "out/bc_2023/land_simple.gpkg", "land")
by = {r["code"]: r for r in rows}
fig, axes = plt.subplots(1, 2, figsize=(13, 5.6), dpi=170)
panels = [("Waste billed ÷ harvest scaled, 2022–23", "district_share", Normalize(0, 0.16), "YlOrBr", lambda v: f"{v:.0%}"),
          ("Waste per hectare, matched blocks (m³/ha)", "matched_waste_m3_per_ha", Normalize(0, 60), "PuBu", lambda v: f"{v:.0f}")]
for ax, (title, key, norm, cmap, fmt) in zip(axes, panels):
    for _, pts in land:
        ax.add_patch(Polygon(pts, closed=True, facecolor="#f2f2ee", edgecolor="#b0b0b0", lw=0.3))
    patches, vals = [], []
    for r, pts in dist:
        v = f(by.get(r["ORG_UNIT"], {}).get(key))
        if key == "matched_waste_m3_per_ha" and int(by.get(r["ORG_UNIT"], {}).get("matched_marks") or 0) < 10:
            v = None
        if key == "district_share" and (by.get(r["ORG_UNIT"], {}).get("normal_m3_2022_23") or 0) < 200_000:
            v = None
        if v is None:
            ax.add_patch(Polygon(pts, closed=True, facecolor="none", edgecolor="#888", lw=0.4, hatch="////"))
            continue
        patches.append(Polygon(pts, closed=True)); vals.append(v)
    pc = PatchCollection(patches, cmap=cmap, norm=norm, edgecolor="#555", linewidths=0.4)
    pc.set_array(vals); ax.add_collection(pc)
    cb = fig.colorbar(pc, ax=ax, shrink=0.55, orientation="horizontal", pad=0.01)
    ticks = [norm.vmin + i * (norm.vmax - norm.vmin) / 4 for i in range(5)]; cb.set_ticks(ticks); cb.set_ticklabels([fmt(t) for t in ticks])
    ax.set_xlim(250_000, 1_900_000); ax.set_ylim(350_000, 1_750_000)
    ax.set_aspect("equal"); ax.axis("off"); ax.set_title(title, fontsize=11)
fig.suptitle(f"Billed merchantable waste, BC natural resource districts, 2022–2023 (province {tot_w / tot_n:.1%} of harvest)", fontsize=12)
fig.text(0.01, 0.01, "Source: Harvest Billing System, Mark Monthly Scaling History (waste and normal billing by timber mark). "
         "Waste = surveyed avoidable merchantable waste (grades 1, 2, 4). Hatched: under 0.2 Mm³ harvest scaled (left) or fewer than 10 matched timber marks (right).", fontsize=7.5, color="#444")
fig.savefig(H / "province_waste_map.png", bbox_inches="tight")
print("map ->", H / "province_waste_map.png")
