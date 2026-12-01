"""Flat contract-level table for SAS Studio (Import File step).

The raw file failed SAS Studio's Analyze step: 95 MB, a UTF-8 BOM, 255-char
descriptions with embedded commas and quotes. This writes the cleaned
contract table with none of that — short columns only, no BOM, ISO dates,
0/1 flags, and no comma inside any value — so the import needs no options.

Columns come from the raw file plus Flow D (contract_attributes.csv) and the
geocode (contracts_geocoded.csv); the cleaning rules are the ones in
build_contract_attributes.py. One label differs: delivery_state
"Complete, not closed" is written as "Complete (not closed)" so the file
carries no quoted fields at all.
"""
import numpy as np
import pandas as pd

RAW   = "data/raw/dpwh_transparency_data.csv"
ATTR  = "data/processed/contract_attributes.csv"
GEO   = "data/processed/contracts_geocoded.csv"
OUT   = "data/processed/contracts_sas.csv"

raw = pd.read_csv(RAW, usecols=[
    "contractId", "status", "budget", "progress", "province", "region",
    "startDate", "completionDate", "infraYear"], encoding="utf-8-sig")
attr = pd.read_csv(ATTR, usecols=[
    "contractId", "category_clean", "n_contractors", "fund_prefix",
    "delivery_state", "duration_days", "duration_usable", "site_contracts"])
geo = pd.read_csv(GEO, usecols=["contractId", "adm2_en", "geo_source"])

df = raw.merge(attr, on="contractId", how="left", validate="1:1")
df = df.merge(geo, on="contractId", how="left", validate="1:1")
assert len(df) == len(raw) == 248_220, len(df)

df["budget_zero"]  = (df.budget == 0).astype(int)
df["log10_budget"] = np.where(df.budget > 0, np.log10(df.budget.where(df.budget > 0)), np.nan)
df["duration_usable"] = df.duration_usable.astype(int)
df["duration_days"] = df.duration_days.astype("Int64")
df["site_contracts"] = df.site_contracts.astype("Int64")
df["n_contractors"] = df.n_contractors.astype("Int64")
df["delivery_state"] = df.delivery_state.replace({"Complete, not closed": "Complete (not closed)"})
df = df.rename(columns={"province": "deo", "adm2_en": "province"})

cols = ["contractId", "infraYear", "status", "delivery_state", "progress",
        "budget", "budget_zero", "log10_budget", "category_clean", "fund_prefix",
        "startDate", "completionDate", "duration_days", "duration_usable",
        "n_contractors", "site_contracts", "region", "deo", "province", "geo_source"]
df = df[cols]

# No value may contain a comma or a quote, so the file has no quoted fields.
for c in df.columns[df.dtypes == object].tolist() + df.select_dtypes("str").columns.tolist():
    bad = df[c].astype(str).str.contains(r'[,"]', na=False)
    assert not bad.any(), (c, df.loc[bad, c].unique()[:5])

df["progress"]     = df.progress.round(1)
df["budget"]       = df.budget.round(2)
df["log10_budget"] = df.log10_budget.round(4)
df.to_csv(OUT, index=False, encoding="utf-8", lineterminator="\n")

# Lite copy: only what the histogram and box plot need, in case the full file
# is still too large for SAS Studio's Analyze step.
LITE = ["contractId", "infraYear", "delivery_state", "budget", "log10_budget",
        "category_clean", "duration_days", "duration_usable", "province"]
df[LITE].to_csv(OUT.replace(".csv", "_lite.csv"), index=False, encoding="utf-8", lineterminator="\n")

# Checks — same numbers as build_contract_attributes.py
print(f"{len(df):,} rows x {len(cols)} cols -> {OUT}")
print("budget_zero        ", df.budget_zero.sum(), "(7065)")
print("complete not closed", (df.delivery_state == "Complete (not closed)").sum(), "(7482)")
print("duration_usable    ", df.duration_usable.sum(), "(205955)")
print("Multiple           ", (df.category_clean == "Multiple").sum(), "(1205)")
print("joint ventures     ", (df.n_contractors > 1).sum(), "(11625)")
