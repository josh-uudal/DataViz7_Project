"""Diff the Tableau Prep crosswalk against the Python one. They must agree.

Usage: python scripts/verify_prep_output.py [prep_csv]
"""
import sys
import pandas as pd

PY_OUT = "data/processed/deo_psgc_crosswalk.csv"
prep_path = sys.argv[1] if len(sys.argv) > 1 else "data/processed/deo_psgc_crosswalk_prep.csv"

kw = dict(dtype=str, keep_default_na=False, encoding="utf-8-sig")
py, tp = pd.read_csv(PY_OUT, **kw), pd.read_csv(prep_path, **kw)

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
check("distinct PSGC codes", tp.loc[tp.adm2_psgc != "", "adm2_psgc"].nunique(),
      py.loc[py.adm2_psgc != "", "adm2_psgc"].nunique())
check("blank PSGC rows", int((tp.adm2_psgc == "").sum()), int((py.adm2_psgc == "").sum()))
check("rows with a note", int((tp.note != "").sum()), int((py.note != "").sum()))

if sorted(tp.columns) == sorted(py.columns):
    m = py.merge(tp, on="province", how="outer", suffixes=("_py", "_tp"), indicator=True)
    check("DEO strings present on both sides", int((m._merge == "both").sum()), len(py))
    for col in ("adm2_psgc", "adm2_en", "note"):
        bad = m[(m._merge == "both") & (m[f"{col}_py"] != m[f"{col}_tp"])]
        check(f"{col} disagreements", len(bad), 0)
        if len(bad):
            print(bad[["province", f"{col}_py", f"{col}_tp"]].head(15).to_string(index=False))

print("\nMATCH" if not fails else f"\n{len(fails)} check(s) failed: {', '.join(fails)}")
sys.exit(1 if fails else 0)
