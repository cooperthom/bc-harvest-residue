"""Rebuild Ung et al. (2008) Table 4 (DBH- and height-based tree biomass equations) from the published PDF.

Usage: python tools/parse_ung2008_table4.py <ung_2008.pdf> > analysis/literature/ung2008_table4.csv
Source: Ung, C.-H., Bernier, P., and Guo, X.-J. 2008. Canadian national biomass equations: new parameter estimates
that include British Columbia data. Can. J. For. Res. 38: 1123-1132. doi:10.1139/X07-224. Table 4.
Model: biomass_kg = b1 * DBH_cm^b2 * H_m^b3 per component (wood, bark, branches, foliage); a parameter printed as a
dash is absent from that equation and is written as 0 (b3 = 0 means a DBH-only form).
Requires pypdf.
"""
import csv
import re
import sys

import pypdf

COMPS = ("wood", "bark", "branches", "foliage")


def main(pdf: str) -> None:
    text = "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(pdf).pages)
    start = text.index("Table 4. Model parameter estimates")
    end = text.index("Table 5", start)
    rows, species = {}, None
    pat = re.compile(r"^(.*?)\s*/C12(wood|bark|branches|foliage)([123])\s+(\S+)(?:\s+(\S+))?\s*$")
    for line in text[start:end].splitlines():
        line = line.replace("–", "-").replace("——", "NA").strip()
        m = pat.match(line)
        if not m:
            continue
        name, comp, k, est, se = m.groups()
        if name and name != "Species":
            species = "Red alder and black cottonwood" if name in ("Red alder", "Black cottonwood") else name
        v = 0.0 if est == "NA" else float(est)
        s = "" if est == "NA" or se in (None, "NA") else float(se)
        rows.setdefault((species, comp), {})[k] = (v, s)
    w = csv.writer(sys.stdout)
    w.writerow(["species", "component", "b1", "b2", "b3", "se_b1", "se_b2", "se_b3", "source"])
    for (sp, comp), d in rows.items():
        g = lambda k, i: d.get(k, (0.0, ""))[i]  # noqa: E731
        w.writerow([sp, comp, g("1", 0), g("2", 0), g("3", 0), g("1", 1), g("2", 1), g("3", 1), "Ung et al. 2008, Table 4"])


if __name__ == "__main__":
    main(sys.argv[1])
