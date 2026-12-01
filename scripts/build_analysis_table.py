"""Flow B: one row per province per year, allocation joined to need.

Inputs are all keyed on adm2_psgc, which is why so much effort went into the
crosswalk and the polygon dissolve: both sides now carry identical unit codes,
so this is a plain tabular join.

Poverty exists only for 2018, 2021 and 2023, so those columns are null in the
other years. That is deliberate — treating need as three snapshots is more
honest than interpolating it, and it gives the small-multiple layout.

Output: data/processed/province_year.csv, 82 units x 11 years.
"""
import sys
import pandas as pd
import pyarrow.parquet as pq

CONTRACTS = "data/raw/dpwh_transparency_data.parquet"
GEOCODED  = "data/processed/contracts_geocoded.csv"
POVERTY   = "data/processed/poverty_by_province.csv"
PROVAREA  = "data/raw/PH_Adm2_ProvDists.csv"
POPULATION = "data/processed/population_by_province.csv"
OUT       = "data/processed/province_year.csv"

# Same merges the polygon dissolve applies, so areas add up to the 82 units.
UNIT_REMAP = {"1303900000": "1300000000", "1307400000": "1300000000",
              "1307500000": "1300000000", "1307600000": "1300000000",
              "0990100000": "1900700000", "1908800000": "1908700000",
              "1909900000": "1204700000"}


def check(label, got, want):
    if got != want:
        sys.exit(f"FAILED {label}: {got} != {want}")
    print(f"   ok  {label}: {got}")


print("1. contracts")
df = pq.read_table(CONTRACTS, columns=[
    "contractId", "budget", "infraYear", "status", "progress",
    "startDate", "completionDate", "category"]).to_pandas()
N, VALUE = len(df), df.budget.sum()
print(f"   {N:,} rows, {VALUE/1e12:.4f}e12 committed")

print("2. attach province")
geo = pd.read_csv(GEOCODED, dtype={"adm2_psgc": str})
df = df.merge(geo, on="contractId", how="left")
check("row count after the geocode join", len(df), N)
check("value after the geocode join", round(df.budget.sum(), 2), round(VALUE, 2))

placed = df[df.adm2_psgc.notna()].copy()
lost = df[df.adm2_psgc.isna()]
print(f"   placed {len(placed):,} ({100*len(placed)/N:.1f}%), "
      f"{100*placed.budget.sum()/VALUE:.1f}% of value")
print(f"   unplaced {len(lost):,}, {100*lost.budget.sum()/VALUE:.1f}% of value "
      "— excluded below, reported in the limitations")

print("3. aggregate to province x year")
placed["year"] = placed.infraYear.astype(int)
dur = (pd.to_datetime(placed.completionDate) - pd.to_datetime(placed.startDate)).dt.days
placed["duration"] = dur.where(placed.status == "Completed")

g = placed.groupby(["adm2_psgc", "adm2_en", "year"]).agg(
    contracts=("contractId", "size"),
    value=("budget", "sum"),
    completed=("status", lambda s: (s == "Completed").sum()),
    terminated=("status", lambda s: (s == "Terminated").sum()),
    mean_progress=("progress", "mean"),
    median_duration_days=("duration", "median"),
).reset_index()
g["completed_share"] = (g.completed / g.contracts).round(4)
check("value preserved through the aggregate",
      round(g.value.sum(), 2), round(placed.budget.sum(), 2))

# Every unit gets every year, so a province with no contracts in a year is a
# visible zero rather than a missing row that silently drops out of a chart.
pov = pd.read_csv(POVERTY, dtype={"adm2_psgc": str})
units = pov[["adm2_psgc", "adm2_en"]].drop_duplicates()
years = sorted(g.year.unique())
grid = units.merge(pd.DataFrame({"year": years}), how="cross")
out = grid.merge(g.drop(columns="adm2_en"), on=["adm2_psgc", "year"], how="left")
for c in ("contracts", "value", "completed", "terminated"):
    out[c] = out[c].fillna(0)
check("grid size", len(out), len(units) * len(years))
check("no province lost", out.adm2_psgc.nunique(), 82)
check("value preserved through the grid",
      round(out.value.sum(), 2), round(placed.budget.sum(), 2))

print("4. join need")
out = out.merge(
    pov[["adm2_psgc", "year", "poverty_incidence", "poor_families_000",
         "total_families_000", "huc_share_of_families",
         "reduced_interpretability"]],
    on=["adm2_psgc", "year"], how="left")
check("row count after the poverty join", len(out), len(grid))
have = out.poverty_incidence.notna()
check("rows carrying need", int(have.sum()), 82 * 3)

print("5. normalisers")
# Raw contract value is confounded by province size, so it cannot answer the
# allocation-versus-need question on its own. Two denominators are available
# without the census: poor families (need itself) and land area. Per-capita is
# still wanted later, but note CLAUDE.md §8 — roads and flood control scale
# with area and terrain as much as with headcount, so area is arguably the
# better denominator for this sector, not merely the available one.
area = pd.read_csv(PROVAREA, dtype={"adm2_psgc": str})
area["adm2_psgc"] = area.adm2_psgc.str.zfill(10).replace(UNIT_REMAP)
area = area.groupby("adm2_psgc", as_index=False).area_km2.sum()
out = out.merge(area, on="adm2_psgc", how="left")
check("row count after the area join", len(out), len(grid))
check("every unit has an area", int(out.area_km2.isna().sum()), 0)

# Population: a single 2023 denominator, not year-matched. HDX only covers
# 2022-2025 while contracts run 2016-2025, and the choice is immaterial anyway
# — the headline correlations are identical to three decimals whether 2022,
# 2023, 2024 or 2025 population is used. 2023 matches the latest poverty year.
pop = pd.read_csv(POPULATION, dtype={"adm2_psgc": str}).query("year == 2023")
out = out.merge(pop[["adm2_psgc", "population"]], on="adm2_psgc", how="left")
check("row count after the population join", len(out), len(grid))
check("every unit has a population", int(out.population.isna().sum()), 0)
out["pop_density"] = (out.population / out.area_km2).round(1)

out["value_per_km2_m"] = (out.value / out.area_km2 / 1e6).round(3)
# Reported alongside per km2, never instead of it. The two disagree, and the
# disagreement is the finding: high-need provinces are larger (+0.32 with
# incidence) but hold no more people (-0.01), so allocation that tracks
# population leaves them far less per unit of territory.
out["value_per_capita"] = (out.value / out.population).round(1)

# CAUTION. poor_families is the denominator here AND the numerator of poverty
# incidence, so correlating this against incidence is partly circular — the
# placebo in step 6 measures how much. Use it descriptively ("what a poor
# family's province received"), not as evidence of a relationship with need.
out["value_per_poor_family_k"] = (
    out.value / (out.poor_families_000 * 1000) / 1e3).round(1)

# Share-vs-share avoids that trap: a province's cut of national contract value
# against its cut of national poor families. 1.0 means allocation exactly
# proportional to need. Both sides are shares, so neither is built from the
# other. Still fragile where the poor-family share is tiny.
for c, src in (("share_of_value", "value"), ("share_of_poor", "poor_families_000")):
    out[c] = out.groupby("year")[src].transform(lambda s: s / s.sum())
# Ratio from the unrounded shares, then round. Dividing already-rounded shares
# propagates their error into the ratio — it shifted Ilocos Norte 2023 from
# 175.59 to 176.04.
out["allocation_need_ratio"] = (out.share_of_value / out.share_of_poor).round(2)
out["share_of_value"] = out.share_of_value.round(6)
out["share_of_poor"] = out.share_of_poor.round(6)

# BARMM: these five have no DPWH district office, or reach the data only
# through a single city office, because their infrastructure runs through the
# regional government's own public works ministry. Their low allocation is a
# funding channel, not a spending decision, so including them in a correlation
# measures a jurisdictional boundary. Decision (2026-09-04): EXCLUDE from
# statistical claims, KEEP visible on maps with distinct shading. The flag
# carries that choice into Tableau instead of deleting the rows here — a
# deleted row cannot be shown as "not measured".
out["deo_absent"] = out.adm2_psgc.str.startswith("19")

out = out.sort_values(["adm2_en", "year"])
out.to_csv(OUT, index=False)
print(f"\nwrote {OUT}  ({len(out):,} rows, {out.adm2_psgc.nunique()} units "
      f"x {len(years)} years)")

print("\n6. sanity — allocation against need")
# Preliminary only. Raw value is confounded by province size; the normalised
# columns are the ones that speak to the question.
for year in (2018, 2021, 2023):
    y = out[(out.year == year) & out.poverty_incidence.notna()]
    pov_rank = y.poverty_incidence.rank()
    # The placebo has no allocation in it at all — it is the correlation the
    # per-poor-family measure would show if DPWH spent the same peso in every
    # province. Anything the real measure does not beat is arithmetic.
    placebo = pov_rank.corr((1 / y.poor_families_000).rank())
    # Headline measure reported both ways. Excluding the five DEO-absent
    # provinces is the honest basis for a claim about allocation; reporting
    # both shows the result does not depend on that choice.
    n = y[~y.deo_absent]
    nr = n.poverty_incidence.rank()
    print(f"   {year}   per km2 {pov_rank.corr(y.value_per_km2_m.rank()):+.3f}"
          f" (excl BARMM {nr.corr(n.value_per_km2_m.rank()):+.3f})"
          f"   per capita {pov_rank.corr(y.value_per_capita.rank()):+.3f}"
          f" (excl BARMM {nr.corr(n.value_per_capita.rank()):+.3f})"
          f"   | per poor family {pov_rank.corr(y.value_per_poor_family_k.rank()):+.3f}"
          f" (placebo {placebo:+.3f}, circular)")

y = out[(out.year == 2023) & out.poverty_incidence.notna()]
print("\n   2023, highest need — what they got per poor family:")
for t in y.nlargest(6, "poverty_incidence").itertuples():
    print(f"     {t.adm2_en:24s} {t.poverty_incidence:5.1f}%  "
          f"{t.value/1e9:7.1f}B  {t.value_per_poor_family_k:8.1f}k/family")
print("   2023, lowest need:")
for t in y.nsmallest(6, "poverty_incidence").itertuples():
    print(f"     {t.adm2_en:24s} {t.poverty_incidence:5.1f}%  "
          f"{t.value/1e9:7.1f}B  {t.value_per_poor_family_k:8.1f}k/family")
