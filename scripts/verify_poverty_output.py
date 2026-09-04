"""Diff the Tableau Prep poverty output against the Python one. They must agree.

Usage: python scripts/verify_poverty_output.py [prep_csv]
"""
import sys
import pandas as pd

PY_OUT = "data/processed/poverty_by_province.csv"
prep_path = sys.argv[1] if len(sys.argv) > 1 else "data/processed/poverty_by_province_prep.csv"

kw = dict(dtype={"adm2_psgc": str}, encoding="utf-8-sig")
py, tp = pd.read_csv(PY_OUT, **kw), pd.read_csv(prep_path, **kw)
py["adm2_psgc"] = py.adm2_psgc.str.zfill(10)
tp["adm2_psgc"] = tp.adm2_psgc.str.zfill(10)

fails = []
def check(label, got, want):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}: {got}" + ("" if ok else f"  (expected {want})"))
    if not ok:
        fails.append(label)

print(f"{prep_path} vs {PY_OUT}")
check("columns (as a set)", sorted(tp.columns), sorted(py.columns))
if list(tp.columns) != list(py.columns):
    print(f"  note  column ORDER differs, harmless: {list(tp.columns)}")
check("rows", len(tp), len(py))
check("distinct provinces", int(tp.adm2_psgc.nunique()), int(py.adm2_psgc.nunique()))
check("years", sorted(tp.year.unique().tolist()), sorted(py.year.unique().tolist()))

if sorted(tp.columns) == sorted(py.columns):
    m = py.merge(tp, on=["adm2_psgc", "year"], how="outer", suffixes=("_py", "_tp"), indicator=True)
    check("province-years present on both sides", int((m._merge == "both").sum()), len(py))

    py_only = m[m._merge == "left_only"]
    tp_only = m[m._merge == "right_only"]
    if len(py_only):
        print("  python-only rows:")
        print(py_only[["adm2_psgc", "year"]].to_string(index=False))
    if len(tp_only):
        print("  prep-only rows:")
        print(tp_only[["adm2_psgc", "year"]].to_string(index=False))

    both = m[m._merge == "both"]
    for col in ["poverty_incidence", "poor_families_000", "total_families_000", "huc_share_of_families"]:
        diff = (both[f"{col}_py"].astype(float) - both[f"{col}_tp"].astype(float)).abs()
        bad = both[diff > 0.01]
        check(f"{col} disagreements (tol 0.01)", len(bad), 0)
        if len(bad):
            print(bad[["adm2_psgc", "adm2_en_py", "year", f"{col}_py", f"{col}_tp"]].head(15).to_string(index=False))

    for col in ["adm2_en", "source_rows", "reduced_interpretability"]:
        bad = both[both[f"{col}_py"].astype(str) != both[f"{col}_tp"].astype(str)]
        check(f"{col} disagreements", len(bad), 0)
        if len(bad):
            print(bad[["adm2_psgc", f"{col}_py", f"{col}_tp"]].head(15).to_string(index=False))

print("\nMATCH" if not fails else f"\n{len(fails)} check(s) failed: {', '.join(fails)}")
sys.exit(1 if fails else 0)
