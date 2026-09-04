"""Roll the DPWH contracts up to one row per province per year.

Reads the contracts CSV, attaches a PSGC province code via deo_psgc_crosswalk.csv
(keyed on the raw DEO string), and aggregates budget + contract count by
adm2_psgc x infraYear. Contracts whose office has no province (national offices,
region-level offices) are KEPT and reported, but land on a blank code so they
stay countable without polluting the province map.
"""
import pandas as pd

CONTRACTS = "data/raw/dpwh_transparency_data.csv"
CROSSWALK = "data/processed/deo_psgc_crosswalk.csv"
OUT       = "data/processed/contracts_by_province.csv"
YEARS     = [2018, 2021, 2023]   # the only years PSA publishes poverty for

df = pd.read_csv(CONTRACTS, encoding="utf-8-sig", low_memory=False)
cw = pd.read_csv(CROSSWALK, encoding="utf-8-sig", dtype=str)
cw["province"] = cw.province.str.strip()
cw["adm2_psgc"] = cw.adm2_psgc.fillna("")

# Step 1: every contract DEO string must be in the crosswalk 
contract_deos = set(df["province"].dropna().str.strip()) #dropped missing values and stripped whitespace
unmatched = sorted(contract_deos - set(cw.province))
assert not unmatched, f"{len(unmatched)} DEO strings missing from crosswalk: {unmatched}"
print(f"DEO strings: {len(contract_deos)}, all covered by crosswalk")

# Step 2: attach the province code 
df["province"] = df["province"].str.strip()
df = df.merge(cw[["province", "adm2_psgc", "adm2_en"]], on="province", how="left") #left join to keep all contracts, even those with no province code
assert df.adm2_psgc.notna().all(), "left join dropped rows or left NaN codes"

n, value = len(df), df.budget.sum() # Budget is a column in the dataframe, summing it gives the total budget
un = df[df.adm2_psgc == ""]
print(f"contracts: {n:,}  |  total budget: {value:,.0f}")
print(f"unassigned (national / region-level offices): {len(un):,} contracts "
      f"({100 * len(un) / n:.1f}% of rows), {100 * un.budget.sum() / value:.1f}% of budget")
print("  offices:", ", ".join(sorted(un.province.unique())) or "none")

# Step 3: keep only the PSA poverty years (2018, 2021, 2023), then aggregate to province by year
coded = df[(df.adm2_psgc != "") & df.infraYear.isin(YEARS)]
print(f"kept {len(coded):,} contracts in {YEARS} "
      f"({100 * coded.budget.sum() / value:.1f}% of total budget)")
by_prov = (coded.groupby(["adm2_psgc", "adm2_en", "infraYear"])
                .agg(contracts=("contractId", "size"), value=("budget", "sum"))
                .reset_index()
                .sort_values(["adm2_en", "infraYear"]))

assert not by_prov.duplicated(["adm2_psgc", "infraYear"]).any(), "one row per province per year"
assert by_prov.contracts.sum() == len(coded), "contract count changed during aggregate"

print(f"\nprovince by year rows: {len(by_prov)}  |  provinces: {by_prov.adm2_psgc.nunique()}"
      f"  |  years: {by_prov.infraYear.min()}-{by_prov.infraYear.max()}")
by_prov.to_csv(OUT, index=False)
print("wrote", OUT)
