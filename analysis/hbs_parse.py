"""Parse emailed HBS "Mark Monthly Scaling History" PDFs (report HBS3R441) into tidy CSV.

Usage: .venv/bin/python hbs_parse.py <out.csv> <report.pdf> [<report.pdf> ...]
Output columns: request, billing_type, scale_from, scale_to, group_district, unit_type, unit, month, m3

How the reports are obtained (public, no login): open
https://a100.gov.bc.ca/pub/hbs/opq/ftas/invoiceSummary.do?actionType=P400&radSelectedReport=scaling,
set the scaling months (max one year), a scope (TSA, district harvested, licence or up to 10 marks; province-wide is
refused), product, grade and billing type, then "Configure PDF Report" -> grouping, detail line "Volume" ->
"Send PDF Report". The PDF arrives by e-mail. The on-screen "View PDF Preview" returned HTTP 500 in Nov 2026.

Grouping "District and Mark" repeats a mark once per district heading (logs scaled in different districts), so sum
across rows when aggregating by mark. Waste billings appear under the heading "Timber Pricing Branch".
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pymupdf

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def tokens(pdf: Path) -> list[str]:
    doc = pymupdf.open(pdf)
    return [x.strip() for p in doc for x in p.get_text().split("\n") if x.strip()]


def num(s: str) -> float:
    return float(s.replace(",", ""))


def parse(pdf: Path):
    t = tokens(pdf)
    text = " ".join(t)
    req = re.search(r"HBS3R441\s+(\d+)", text)
    rng = re.search(r"From:\s*(\d{4}-\d{2}-\d{2})\s+To:\s*(\d{4}-\d{2}-\d{2})", text)
    bill = re.search(r"Billing Type:.*?Mgmt Unit|Billing Type:", text)
    # filter values are listed after their labels in the same order; billing type is the 4th value after "Species:"
    i = t.index("Species:") if "Species:" in t else -1
    labels = []
    while i >= 0 and i < len(t) and t[i].endswith(":"):
        labels.append(t[i]); i += 1
    values = t[i:i + len(labels)] if i >= 0 else []
    filt = dict(zip(labels, values))
    months = [m for m in t if re.fullmatch(r"\d{4}-[A-Z][a-z]{2}", m)]
    seen, cols = set(), []
    for m in months:
        if m not in seen:
            seen.add(m); cols.append(m)
    rows, district, unit_type, i = [], "", "", 0
    while i < len(t):
        tok = t[i]
        if tok == "DISTRICT:":
            district = t[i + 1]
        elif tok.startswith("MGMT UNIT TYPE:"):
            unit_type = tok.split(":", 1)[1].strip()
        if tok == "MARK:" or tok.startswith("MGMT UNIT ID:"):
            unit = t[i + 1] if tok == "MARK:" else tok.split(":", 1)[1].strip()
            j = i + (2 if tok == "MARK:" else 1)
            if unit in ("MARK TOTAL", "M3") or j >= len(t) or t[j] != "M3":
                i += 1
                continue
            try:
                vals = [num(v) for v in t[j + 1:j + 1 + len(cols) + 1]]
            except ValueError:
                i += 1
                continue
            if True:
                for c, v in zip(cols, vals[:-1]):
                    rows.append({"request": req.group(1) if req else "", "billing_type": filt.get("Billing Type:", ""),
                                 "scale_from": rng.group(1) if rng else "", "scale_to": rng.group(2) if rng else "",
                                 "group_district": district, "unit_type": "MARK" if tok == "MARK:" else unit_type,
                                 "unit": unit, "month": c, "m3": v})
                i = j + 1 + len(cols) + 1
                continue
        i += 1
    return rows


def main() -> None:
    out = Path(sys.argv[1])
    allrows = []
    for p in sys.argv[2:]:
        r = parse(Path(p))
        tot = sum(x["m3"] for x in r)
        units = len({x["unit"] for x in r})
        print(f"{Path(p).name}: request {r[0]['request'] if r else '(empty report)'}, {r[0]['billing_type'] if r else ''}, "
              f"{units} units, {tot:,.0f} m3")
        allrows += r
    cols = ["request", "billing_type", "scale_from", "scale_to", "group_district", "unit_type", "unit", "month", "m3"]
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader(); w.writerows(allrows)
    print("wrote", out, len(allrows), "rows")


if __name__ == "__main__":
    main()
