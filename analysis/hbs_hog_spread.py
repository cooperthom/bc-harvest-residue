import csv
import math
import sys
from collections import defaultdict

import numpy as np


def read_marks(path):
    rows = {}
    with open(path, newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            mark = row["mark"].strip()
            if not mark or mark in rows:
                raise ValueError(f"{path}: blank or duplicate mark {mark!r}")
            rows[mark] = row
    return rows


def number(row, key):
    raw = row.get(key)
    if raw is None or not raw.strip():
        return math.nan
    value = float(raw)
    return value if math.isfinite(value) else math.nan


def positive_log(value):
    return math.log(value) if value > 0 else math.nan


def boolean(row, key):
    value = (row.get(key) or "").strip().lower()
    if not value:
        return math.nan
    return float({"true": True, "false": False, "1": True, "0": False}[value])


PREDICTORS = (
    "log(recov_per_m3)",
    "log(normal_m3_2019_24)",
    "normal_over_cruise",
    "grind_lag_years",
    "area_ok",
    "usable_share",
    "log(area_ratio)",
    "billed_m3_per_ha",
)


def observations(life, check):
    rows = []
    for mark, row in life.items():
        billed = number(row, "normal_m3_2019_24")
        ratio = number(row, "ratio_life")
        grind = number(row, "hog_m3_2019_24")
        if grind == 0 or not (billed > 0 and ratio > 0):
            continue
        area = check.get(mark, {})
        hectares = number(area, "ha_blocks")
        values = (
            positive_log(number(row, "recov_per_m3")),
            positive_log(billed),
            number(row, "normal_over_cruise"),
            number(row, "first_grind_year") - number(row, "first_log_year"),
            boolean(row, "area_ok"),
            number(area, "usable_share"),
            positive_log(number(area, "area_ratio")),
            billed / hectares if hectares > 0 else math.nan,
        )
        rows.append((ratio, (row.get("district") or "").strip(), values))
    return rows


def fit(title, rows, columns=(), district=False):
    rows = [
        (ratio, group, values)
        for ratio, group, values in rows
        if (group or not district)
        and all(math.isfinite(values[i]) for i in columns)
    ]
    n = len(rows)
    print(f"\n{title}")
    if not n:
        print("n=0; no eligible complete cases.")
        return None

    names = ["intercept"]
    design = [np.ones(n)]
    if district:
        groups = np.array([group for _, group, _ in rows])
        levels, counts = np.unique(groups, return_counts=True)
        reference = levels[np.argmax(counts)]
        print(f"District reference: {reference}")
        singletons = levels[counts == 1]
        if len(singletons):
            print("Singleton district contrasts have no reported HC1 inference: "
                  + ", ".join(singletons))
        for level in levels:
            if level != reference:
                names.append(f"district[{level}]")
                design.append((groups == level).astype(float))
    else:
        singletons = ()

    for i in columns:
        names.append(PREDICTORS[i])
        design.append(np.array([values[i] for _, _, values in rows]))

    x = np.column_stack(design)
    y = np.log([ratio for ratio, _, _ in rows])
    p = x.shape[1]
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank < p:
        print(f"n={n}; rank={rank}/{p}; coefficients are not separately identified.")
        return None

    residuals = y - x @ beta
    centered = y - y.mean()
    total = centered @ centered
    r2 = 1 - (residuals @ residuals) / total if total > 0 else math.nan
    print(f"n={n}  R2={r2:.4f}  residual_df={n - p}")

    se = np.full(p, np.nan)
    if n > p:
        # HC1 covariance is n/(n-p) times scores @ scores.T.
        # Only its diagonal is needed for the coefficient table.
        scores = np.linalg.pinv(x) * residuals
        se = np.sqrt((n / (n - p)) * np.sum(scores**2, axis=1))

    singleton_terms = {f"district[{level}]" for level in singletons}
    pvalues = {}
    print(f"{'term':<28} {'coefficient':>12} {'HC1 SE':>12} {'p (normal)':>12}")
    for name, estimate, error in zip(names, beta, se):
        if name in singleton_terms:
            error = math.nan
        pvalue = (
            math.erfc(abs(estimate / error) / math.sqrt(2))
            if math.isfinite(error) and error > 0
            else math.nan
        )
        pvalues[name] = pvalue
        error_text = f"{error:.5g}" if math.isfinite(error) else "NA"
        p_text = f"{pvalue:.4g}" if math.isfinite(pvalue) else "NA"
        print(f"{name:<28} {estimate:12.5g} {error_text:>12} {p_text:>12}")
    return pvalues


def main(life_path, check_path):
    life = read_marks(life_path)
    check = read_marks(check_path)
    rows = observations(life, check)
    print(f"Life marks: {len(life)}  Matched marks: {len(life.keys() & check.keys())}")
    print(f"Zero grind (all life marks): "
          f"{sum(number(r, 'hog_m3_2019_24') == 0 for r in life.values())}")
    print(f"Eligible for log-ratio analysis: {len(rows)}")
    print("HC1 coefficient p-values are two-sided normal approximations, "
          "with no adjustment for multiple comparisons.")

    by_district = defaultdict(list)
    for ratio, group, _ in rows:
        by_district[group or "(missing)"].append(ratio)
    print("\nDistrict medians among eligible marks")
    print(f"{'district':<24} {'n':>5} {'median ratio':>14}")
    for group, ratios in sorted(by_district.items()):
        print(f"{group:<24} {len(ratios):5d} {np.median(ratios):14.4f}")

    complete = [
        row for row in rows
        if row[1] and all(math.isfinite(value) for value in row[2])
    ]
    fit("District only on the full-model sample", complete, district=True)
    results = fit(
        "Full model on complete cases",
        complete,
        columns=tuple(range(len(PREDICTORS))),
        district=True,
    )

    print("\nOne-predictor fits using available cases")
    fit("District only", rows, district=True)
    for i, name in enumerate(PREDICTORS):
        fit(name, rows, columns=(i,))

    print("\nAdjusted results at the nominal 5% level")
    if results is None:
        print("The full model could not estimate separate adjusted effects.")
        return
    tested = [name for name in PREDICTORS if math.isfinite(results[name])]
    significant = [name for name in tested if results[name] < 0.05]
    if significant:
        print("Significant beyond district: " + ", ".join(significant))
    elif len(tested) == len(PREDICTORS):
        print("Nothing beyond district is individually significant.")
    elif tested:
        print("No tested predictor is individually significant beyond district.")
    if len(tested) < len(PREDICTORS):
        print("Adjusted inference unavailable for: "
              + ", ".join(name for name in PREDICTORS if name not in tested))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 -I script.py hog_life.csv hog_check.csv")
    main(sys.argv[1], sys.argv[2])
