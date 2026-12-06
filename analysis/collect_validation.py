"""Run validate_tsa.py for every finished TSA and write out/validation_summary.csv.

Groups: direct = FPI gross parsed, residue-only run; indirect = FPI recovered only;
excluded = beetle-era runs that count salvage stems as biomass, or <100 ha harvested.
"""
import csv, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
TSAS = {"kamloops": "Kamloops TSA", "fraser": "Fraser TSA", "lillooet": "Lillooet TSA", "bulkley": "Bulkley TSA",
        "arrowsmith": "Arrowsmith TSA", "north_island": "North Island TSA", "okanagan": "Okanagan TSA",
        "cranbrook": "Cranbrook TSA", "fort_nelson": "Fort Nelson TSA", "queen_charlotte": "Haida Gwaii TSA",
        "cascadia": "Cascadia TSA", "dawson_creek": "Dawson Creek TSA", "invermere": "Invermere TSA",
        "fort_st_john": "Fort St. John TSA", "morice": "Morice TSA", "pacific": "Pacific TSA", "quesnel": "Quesnel TSA",
        "arrow_boundary_kl": "Arrow, Boundary and Kootenay Lake TSA",
        "100_mile_house": "100 Mile House TSA", "lakes": "Lakes TSA", "mackenzie": "Mackenzie TSA", "williams_lake": "Williams Lake TSA", "prince_george": "Prince George TSA"}
BEETLE = {"100 Mile House TSA", "Lakes TSA", "Mackenzie TSA", "Williams Lake TSA", "Prince George TSA"}
def main():
    rows = []
    for d, name in TSAS.items():
        p = HERE / f"out/{d}/pieces_2023.csv"
        if not p.exists():
            continue
        out = subprocess.run([sys.executable, str(HERE / "validate_tsa.py"), str(p), "auto", name], capture_output=True, text=True).stdout
        line = next(l for l in out.splitlines() if l.startswith("SUMMARY,"))[len("SUMMARY,"):]
        s = [name] + line[len(name) + 1:].split(",")
        ha = float(out.split("ours ")[1].split(" ha")[0].replace(",", ""))
        name_, _, ov, fv = s[0], s[1], s[2], s[3]
        if len(s) == 9 and s[5]:   # direct: ours_g, fpi_g, ours_ha, fpi_ha, adj
            g, fg, oh, fh, adj = map(float, s[4:9])
            grp = "excluded (beetle stems in FPI)" if name in BEETLE else "direct"
            rows.append([name, grp, round(ha), ov, fv, "gross", fg, g, adj, oh, fh])
        else:                      # indirect: ours_g,"",ours_ha,"","",rec_ours,rec_fpi,adj
            rec_o, rec_f = float(s[9]), float(s[10])
            adj = float(s[11]) if len(s) > 11 and s[11] else ""
            grp = "excluded (<100 ha)" if ha < 100 else "indirect"
            rows.append([name, grp, round(ha), ov, fv, "recovered", rec_f, rec_o, adj, "", ""])
    with open(HERE / "out/validation_summary.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["tsa", "group", "ours_ha", "ours_m3ha", "fpi_m3ha", "basis", "fpi_odt_m3", "ours_odt_m3", "ours_vol_adj_odt_m3", "ours_odt_ha", "fpi_odt_ha"])
        w.writerows(rows)
    for r in rows:
        y = r[8] if r[8] != "" else r[7]
        print(f"{r[0][:34]:<35}{r[1]:<30}{r[5]:<10} FPI {r[6]:.3f} ours {y:.3f} ({y/r[6]-1:+.0%})")


if __name__ == "__main__":
    main()
