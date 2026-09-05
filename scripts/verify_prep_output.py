"""Diff a Tableau Prep output against the Python one. They must agree.

Every shared column is compared row by row, keyed on the join column(s).
Strings must match exactly; float columns are compared with a relative
tolerance, because two engines summing the same float64s in a different order
never agree bit-for-bit (observed spread here is ~1e-15 relative).

Usage:
  verify_prep_output.py                          # crosswalk preset
  verify_prep_output.py poverty                  # named preset
  verify_prep_output.py somefile.csv             # crosswalk preset, other Prep file
  verify_prep_output.py py.csv prep.csv key[,key]
"""
import sys
import pandas as pd

RTOL = 1e-9

PRESETS = {
    "crosswalk": ("data/processed/deo_psgc_crosswalk.csv",
                  "data/processed/deo_psgc_crosswalk_prep.csv", ["province"]),
    "poverty":   ("data/processed/poverty_by_province.csv",
                  "data/processed/poverty_by_province_prep.csv", ["adm2_psgc", "year"]),
}

a = sys.argv[1:]
if len(a) == 3:
    py_path, prep_path, keys = a[0], a[1], a[2].split(",")
elif len(a) == 1 and a[0].endswith(".csv"):        # override just the Prep file
    py_path, _, keys = PRESETS["crosswalk"]
    prep_path = a[0]
elif len(a) <= 1:
    name = a[0] if a else "crosswalk"
    if name not in PRESETS:
        sys.exit(f"unknown preset {name!r}; try one of {sorted(PRESETS)}")
    py_path, prep_path, keys = PRESETS[name]
else:
    sys.exit(__doc__)

kw = dict(dtype=str, keep_default_na=False, encoding="utf-8-sig")
py, tp = pd.read_csv(py_path, **kw), pd.read_csv(prep_path, **kw)

fails = []
def check(label, got, want):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}: {got}" + ("" if ok else f"  (expected {want})"))
    if not ok:
        fails.append(label)


def as_floats(x, y):
    """Both sides as floats, or None if this column must be compared as text.

    A leading zero is significant in an identifier (PSGC codes are 10 digits,
    zero-padded), and float comparison would silently accept a code that lost
    one. So any column carrying such a value stays a string comparison.
    """
    if x.str.match(r"0\d").any() or y.str.match(r"0\d").any():
        return None
    try:
        return x.astype(float), y.astype(float)
    except ValueError:
        return None


print(f"{prep_path} vs {py_path}   key: {'+'.join(keys)}")
check("columns (as a set)", sorted(tp.columns), sorted(py.columns))
if list(tp.columns) != list(py.columns):
    print(f"  note  column ORDER differs, harmless: {list(tp.columns)}")
check("rows", len(tp), len(py))

missing = [k for k in keys if k not in py.columns or k not in tp.columns]
if missing:
    sys.exit(f"key column(s) absent from one or both files: {missing}")
check("key is unique", int(py.duplicated(keys).sum()) + int(tp.duplicated(keys).sum()), 0)

m = py.merge(tp, on=keys, how="outer", suffixes=("_py", "_tp"), indicator=True)
check("keys present on both sides", int((m._merge == "both").sum()), len(py))
only = m[m._merge != "both"]
if len(only):
    print(only[keys + ["_merge"]].head(15).to_string(index=False))

both = m[m._merge == "both"]
for col in [c for c in py.columns if c in set(tp.columns) and c not in keys]:
    x, y = both[f"{col}_py"], both[f"{col}_tp"]
    nums = as_floats(x, y)
    if nums is None:
        bad = both[x != y]
        check(f"{col} disagreements", len(bad), 0)
    else:
        fx, fy = nums
        bad = both[(fx - fy).abs() > RTOL * fx.abs().clip(lower=1.0)]
        check(f"{col} disagreements (rel tol {RTOL:g})", len(bad), 0)
    if len(bad):
        print(bad[keys + [f"{col}_py", f"{col}_tp"]].head(15).to_string(index=False))

print("\nMATCH" if not fails else f"\n{len(fails)} check(s) failed: {', '.join(fails)}")
sys.exit(1 if fails else 0)
