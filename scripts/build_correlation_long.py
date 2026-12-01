"""Signed correlation matrix in long form, for a heat-map object in SAS Viya.

Viya's built-in Correlation Matrix colours by |r| ("Weak -> Strong") and gives
no way to print the coefficient on the tile. Both matter here: the finding is
a SIGN difference (value per km2 goes negative against need while value per
capita sits at zero, and area goes positive while density goes negative), and
the magnitudes are all in the 0.2-0.4 band where colour alone cannot be read.

This writes one row per (year, sample, method, x, y) so a Heat Map object with
x, y as categories and r as the colour measure — plus r on the data label —
draws the matrix with sign and value. `lower_triangle` reproduces Viya's
triangular layout when filtered to True.

The value columns are log10-transformed before Pearson, which is what the Viya
calculated items do; Spearman is rank-based and needs no transform, so it is
computed on the raw columns and reported as the headline in CLAUDE.md §11.
"""
import numpy as np
import pandas as pd

SRC = "data/processed/province_year.csv"
OUT = "data/processed/province_corr_long.csv"

# Order fixes the axis order and the triangle. Need first, then the two
# normalisers whose disagreement is the finding, then the mechanism (area vs
# density), then delivery. mean_progress is dropped: r = 0.80 with
# completed_share because both measure the same thing.
MEASURES = [
    ("poverty_incidence",    "Poverty incidence (%)",   False),
    ("value_per_km2_m",      "Value per km2",           True),
    ("value_per_capita",     "Value per capita",        True),
    ("area_km2",             "Land area",               True),
    ("pop_density",          "Population density",      True),
    ("completed_share",      "Completed share",         False),
    ("median_duration_days", "Median duration (days)",  False),
]
COLS   = [m[0] for m in MEASURES]
LABELS = {m[0]: m[1] for m in MEASURES}
LOGGED = {m[0] for m in MEASURES if m[2]}

df = pd.read_csv(SRC)
df = df[df.year.isin([2018, 2021, 2023])]     # poverty exists only here

rows = []
for year, d in df.groupby("year"):
    for sample, sub in (("all 82 units", d), ("excl. BARMM (n=77)", d[~d.deo_absent])):
        for method in ("spearman", "pearson"):
            m = sub[COLS].copy()
            if method == "pearson":
                for c in LOGGED:
                    m[c] = np.log10(m[c].where(m[c] > 0))
            r = m.corr(method=method)
            n = m.notna().all(axis=1).sum()
            for i, x in enumerate(COLS):
                for j, y in enumerate(COLS):
                    rows.append({
                        "year": year, "sample": sample, "method": method,
                        "x": x, "y": y,
                        "x_label": LABELS[x] + (" (log10)" if method == "pearson" and x in LOGGED else ""),
                        "y_label": LABELS[y] + (" (log10)" if method == "pearson" and y in LOGGED else ""),
                        "x_order": i, "y_order": j,
                        "r": round(r.loc[x, y], 3),
                        "abs_r": round(abs(r.loc[x, y]), 3),
                        "r_label": f"{r.loc[x, y]:+.2f}",
                        # Conventional bands on |r|: <0.3 weak, 0.3-0.7 moderate, >=0.7 strong
                        "strength": ("strong" if abs(r.loc[x, y]) >= 0.7 else
                                     "moderate" if abs(r.loc[x, y]) >= 0.3 else "weak"),
                        "label_full": (f"{r.loc[x, y]:+.2f} " +
                                       ("(strong)" if abs(r.loc[x, y]) >= 0.7 else
                                        "(moderate)" if abs(r.loc[x, y]) >= 0.3 else "(weak)")),
                        "n": int(n),
                        "lower_triangle": j > i,
                        "diagonal": i == j,
                    })

out = pd.DataFrame(rows)
out.to_csv(OUT, index=False)
print(f"{len(out):,} rows -> {OUT}")

# Headline, so the number Viya shows can be checked against the one in CLAUDE.md
h = out[(out.method == "spearman") & (out.x == "poverty_incidence") & (out.y != "poverty_incidence")]
print(h.pivot_table(index=["sample", "y"], columns="year", values="r").round(2).to_string())
