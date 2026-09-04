"""Join DPWH processed data to PSA processed data: one row per province per poverty year.

Left side  : data/processed/contracts_by_province.csv   (build_dpwh.py)
Right side : data/processed/poverty_by_province.csv      (build_poverty.py)
Key        : adm2_psgc + year   (2018, 2021, 2023)

Adds value_per_poor_family - pesos committed per poor family - which is the
figure the "does the money follow need?" comparison is built on.
"""
import pandas as pd

MONEY   = "data/processed/contracts_by_province.csv"
NEED    = "data/processed/poverty_by_province.csv"
OUT     = "data/processed/money_vs_need.csv" # Result

kw = dict(dtype={"adm2_psgc": str}) # String type to preserve leading zeroes in province codes
money = pd.read_csv(MONEY, **kw).rename(columns={"infraYear": "year"})
need  = pd.read_csv(NEED, **kw)

# Normalize the province codes to 10 digits (PSGC standard) so they can be joined
for d in (money, need):
    d["adm2_psgc"] = d.adm2_psgc.str.zfill(10)

# Outer join
m = money.merge(need, on=["adm2_psgc", "year"], how="outer",
                suffixes=("", "_need"), indicator=True)

# Report the rows that don't line up 
money_only = m[m._merge == "left_only"]
need_only  = m[m._merge == "right_only"]
print(f"matched province-years: {(m._merge == 'both').sum()}")
if len(money_only):
    print(f"contracts but no poverty figure ({len(money_only)}): "
          + ", ".join(sorted(money_only.adm2_en.dropna().unique())))
if len(need_only):
    print(f"poverty figure but no contracts ({len(need_only)}): "
          + ", ".join(sorted(need_only.adm2_en_need.dropna().unique())))

# Keep the matched rows and normalise 
df = m[m._merge == "both"].copy()
df["adm2_en"] = df.adm2_en.fillna(df.adm2_en_need)
df["poor_families"] = df.poor_families_000 * 1000
df["total_families"] = df.total_families_000 * 1000
df["value_per_poor_family"] = (df.value / df.poor_families).round(2)
df["value_per_family"]      = (df.value / df.total_families).round(2)

# Final "out" dataframe columns
out = df[["adm2_psgc", "adm2_en", "year", "contracts", "value",
          "poverty_incidence", "poor_families", "total_families",
          "value_per_poor_family", "value_per_family",
          "reduced_interpretability"]].sort_values(["adm2_en", "year"])

assert not out.duplicated(["adm2_psgc", "year"]).any(), "one row per province per year"
print(f"\nrows: {len(out)}  |  provinces: {out.adm2_psgc.nunique()}  |  years: {sorted(map(int, out.year.unique()))}")

# Correlation stuff, got negative results
print(out.groupby("year").apply(
    lambda g: g.value.corr(g.poverty_incidence), include_groups=False)
    .rename("corr(value, poverty_incidence)").to_string())

# Create the csv file
out.to_csv(OUT, index=False)
print("wrote", OUT)
