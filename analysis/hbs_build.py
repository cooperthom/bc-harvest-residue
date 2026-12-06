"""Download the Harvest Billing System reports used in this study and parse them into tables.

Usage: python hbs_build.py [--no-download]
Inputs : literature/hbs_requests.csv, the request numbers of every report used (Mark Monthly Scaling History,
         HBS3R441; requested through the public HBS form, see scripts/hbs_rollout.sh). Each report is public at
         https://a100.gov.bc.ca/pub/hbs/ReportDelivery/<request>.pdf.
Outputs: out/hbs/pdf/<request>.pdf (downloaded, 5 s apart) and, via hbs_parse.py:
         out/hbs/hbs_<District>.csv  waste and normal billing by timber mark, 2022-2023, one file per district
         out/hbs/hbs_hog.csv         hogged tree material (bush grind) by mark, 2022-2023
         out/hbs/hbs_span.csv        normal billing and grind by mark, 2019-2021 and 2024
         Fibre-flow reports (group "flows") are downloaded but not parsed here; they are not used in the paper.
"""
from __future__ import annotations

import csv
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE / "out/hbs"; PDF = H / "pdf"
URL = "https://a100.gov.bc.ca/pub/hbs/ReportDelivery/{}.pdf"


def download(reqs: list[dict]) -> None:
    PDF.mkdir(parents=True, exist_ok=True)
    for r in reqs:
        p = PDF / f"{r['request']}.pdf"
        if p.exists() and p.stat().st_size > 0:
            continue
        subprocess.run(["curl", "-fsSL", "--retry", "4", "-m", "300", "-o", str(p), URL.format(r["request"])], check=True)
        if p.read_bytes()[:4] != b"%PDF":
            p.unlink(); raise SystemExit(f"request {r['request']}: not a PDF (report no longer served?)")
        time.sleep(5)


def parse(out: Path, reqs: list[dict]) -> None:
    pdfs = [str(PDF / f"{r['request']}.pdf") for r in reqs]
    subprocess.run([sys.executable, str(HERE / "hbs_parse.py"), str(out), *pdfs], check=True)
    print(f"{out.name}: {len(pdfs)} reports")


def main() -> None:
    reqs = list(csv.DictReader(open(HERE / "literature/hbs_requests.csv")))
    if "--no-download" not in sys.argv:
        download(reqs)
    by_dist = defaultdict(list)
    for r in reqs:
        if r["group"] == "waste_normal":
            by_dist[r["district"]].append(r)
    for d, rs in sorted(by_dist.items()):
        parse(H / f"hbs_{d}.csv", rs)
    parse(H / "hbs_hog.csv", [r for r in reqs if r["group"] == "grind"])
    parse(H / "hbs_span.csv", [r for r in reqs if r["group"] == "span"])


if __name__ == "__main__":
    main()
