"""Diff a Tableau Prep output against the Python one. They must agree.

Two flows are built twice on purpose (CLAUDE.md §7). This is what stops them
from drifting apart silently.

Usage:
    python scripts/verify_prep_output.py            # every comparison below
    python scripts/verify_prep_output.py crosswalk  # just one
"""
import sys
import numpy as np
import pandas as pd

# name -> (python output, prep output, key columns)
COMPARISONS = {
    "crosswalk": ("data/processed/deo_psgc_crosswalk.csv",
                  "data/processed/deo_psgc_crosswalk_prep.csv",
                  ["province"]),
    "analysis":  ("data/processed/province_year.csv",
                  "data/processed/province_year_prep.csv",
                  ["adm2_psgc", "year"]),
    # Flow D. 248,220 rows a side, so this one takes a few seconds.
    "attributes": ("data/processed/contract_attributes.csv",
                   "data/processed/contract_attributes_prep.csv",
                   ["contractId"]),
    "firms":      ("data/processed/contractor_lookup.csv",
                   "data/processed/contractor_lookup_prep.csv",
                   ["contractor_key"]),
    # position is part of the key: 37 contracts list the same firm twice, and
    # without it the merge fans out and compares arbitrarily paired rows.
    "pairs":      ("data/processed/contract_contractor.csv",
                   "data/processed/contract_contractor_prep.csv",
                   ["contractId", "contractor_key", "position"]),
}

# Prep and pandas round and sum in different orders, so floats are compared
# with a tolerance rather than for equality. Anything above this is a real
# difference in the logic, not arithmetic noise.
RTOL = 1e-6


def decimals(s, cap=10):
    """How many decimal places the Python side actually kept in this column."""
    txt = s.dropna().astype(str)
    frac = txt[txt.str.contains(r"^-?\d+\.\d+$")].str.split(".").str[1]
    return int(min(frac.str.len().max(), cap)) if len(frac) else 0


def load(path, keys):
    df = pd.read_csv(path, dtype={"adm2_psgc": str, "province": str},
                     keep_default_na=False, na_values=[""], encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    missing = [k for k in keys if k not in df.columns]
    if missing:
        raise SystemExit(f"{path} has no {missing} column — check the output step")
    return df.sort_values(keys).reset_index(drop=True)


def compare(name, py_path, prep_path, keys):
    print(f"\n=== {name}: {prep_path} vs {py_path}")
    try:
        py, tp = load(py_path, keys), load(prep_path, keys)
    except FileNotFoundError as e:
        print(f"  SKIP  {e.filename} not found")
        return None

    fails = []

    def check(label, got, want):
        ok = got == want
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {got}"
              + ("" if ok else f"  (expected {want})"))
        if not ok:
            fails.append(label)

    check("rows", len(tp), len(py))

    only_py = set(map(tuple, py[keys].values)) - set(map(tuple, tp[keys].values))
    only_tp = set(map(tuple, tp[keys].values)) - set(map(tuple, py[keys].values))
    check("keys only in the Python output", len(only_py), 0)
    check("keys only in the Prep output", len(only_tp), 0)
    for label, s in (("python", only_py), ("prep", only_tp)):
        if s:
            print(f"        first few {label}-only: {sorted(s)[:5]}")

    shared = [c for c in py.columns if c in tp.columns and c not in keys]
    missing = [c for c in py.columns if c not in tp.columns]
    extra = [c for c in tp.columns if c not in py.columns]
    if missing:
        print(f"  note  columns absent from Prep (not compared): {missing}")
    if extra:
        print(f"  note  columns only in Prep (not compared): {extra}")

    if only_py or only_tp:
        print("  note  key sets differ, so values are not compared")
        return fails

    m = py[keys + shared].merge(tp[keys + shared], on=keys, suffixes=("_py", "_tp"))
    for col in shared:
        a, b = m[f"{col}_py"], m[f"{col}_tp"]
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            # The Python side rounds several columns for readability while Prep
            # keeps full precision, so 0.9986 and 0.998571429 are the same
            # number. Round both to whatever the Python column carries before
            # comparing; a real logic difference survives that, rounding does
            # not.
            dp = decimals(a)
            x, y = a.round(dp).to_numpy(float), b.round(dp).to_numpy(float)
            diff = pd.Series(~np.isclose(x, y, rtol=RTOL, atol=1e-9,
                                         equal_nan=True), index=a.index)
        else:
            diff = (a.fillna("") .astype(str).str.strip()
                    != b.fillna("").astype(str).str.strip())
        n = int(diff.sum())
        check(f"{col} differences", n, 0)
        if n:
            bad = m[diff].head(4)
            for r in bad.itertuples():
                k = " / ".join(str(getattr(r, x)) for x in keys)
                print(f"        {k}: python={getattr(r, col + '_py')} "
                      f"prep={getattr(r, col + '_tp')}")
    return fails


wanted = sys.argv[1:] or list(COMPARISONS)
results = {}
for name in wanted:
    if name not in COMPARISONS:
        raise SystemExit(f"unknown comparison {name!r}; pick from {list(COMPARISONS)}")
    results[name] = compare(name, *COMPARISONS[name])

print()
bad = {k: v for k, v in results.items() if v}
for name, fails in results.items():
    if fails is None:
        print(f"{name}: SKIPPED")
    elif fails:
        print(f"{name}: {len(fails)} check(s) failed — {', '.join(fails)}")
    else:
        print(f"{name}: MATCH")
sys.exit(1 if bad else 0)
