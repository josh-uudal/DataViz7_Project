"""Population by analysis unit, from the HDX COD-PS compilation of PSA figures.

Source: data.humdata.org/dataset/cod-ps-phl, files phl_admpop_adm2_<year>_v2.csv.
These are PSA **projections for 2022-2025**, not the 2020 census: OpenSTAT's
census table 0011A6DPHH0.px is broken server-side (CLAUDE.md §3).

The pcode is useless here. HDX carries the OLD 9-digit PSGC with ARMM as region
15, while everything else in this project uses the new 10-digit codes with
BARMM as 19 — Basilan is 150700000 there and 1900700000 here. Zero of 84 codes
match. So this joins on NAME, like the poverty table, and needs five fixes:
three provinces renamed since the HDX vintage, plus the two "not a province"
cities that fold exactly as they do everywhere else in the project.

Output: data/processed/population_by_province.csv, 82 units x 4 years.
"""
import glob
import re
import sys
import pandas as pd

SRC   = "data/raw/phl_admpop_adm2_*_v2.csv"
UNITS = "data/processed/province_year.csv"
OUT   = "data/processed/population_by_province.csv"

# Renamed since the HDX vintage, or written with a parenthetical alias.
RENAME = {
    "compostela valley": "Davao de Oro",          # renamed 2019
    "cotabato (north cotabato)": "Cotabato",
    "samar (western samar)": "Samar",
}
# The same two cities folded on the allocation and poverty sides (§4, §5).
# Population folds by simple sum — no weighting, unlike a rate.
FOLD = {
    "city of isabela (not a province)": "Basilan",
    "cotabato city (not a province)": "Maguindanao",
}

units = (pd.read_csv(UNITS, dtype={"adm2_psgc": str})[["adm2_psgc", "adm2_en"]]
           .drop_duplicates())
by_name = {n.lower(): (c, n) for c, n in zip(units.adm2_psgc, units.adm2_en)}

frames = []
for path in sorted(glob.glob(SRC)):
    year = int(re.search(r"_(\d{4})_v2", path).group(1))
    d = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    d["pop"] = pd.to_numeric(d.T_TL)

    key = d.ADM2_NAME.str.lower().str.strip()
    key = key.replace(RENAME | FOLD).str.lower()
    resolved = key.map(by_name)
    if resolved.isna().any():
        sys.exit(f"{path}: no analysis unit for {sorted(d.ADM2_NAME[resolved.isna()])}")

    d["adm2_psgc"] = [r[0] for r in resolved]
    d["adm2_en"] = [r[1] for r in resolved]
    g = d.groupby(["adm2_psgc", "adm2_en"], as_index=False)["pop"].sum()
    g["year"] = year

    assert len(g) == 82, f"{path}: {len(g)} units, expected 82"
    assert g["pop"].sum() == d["pop"].sum(), f"{path}: population lost in the fold"
    print(f"  {year}: {len(d)} source rows -> 82 units, "
          f"{g['pop'].sum()/1e6:.2f}M people")
    frames.append(g)

out = pd.concat(frames).sort_values(["adm2_en", "year"])
out = out.rename(columns={"pop": "population"})[
    ["adm2_psgc", "adm2_en", "year", "population"]]
assert not out.duplicated(["adm2_psgc", "year"]).any()

out.to_csv(OUT, index=False)
print(f"\nwrote {OUT}  ({len(out)} rows, {out.adm2_psgc.nunique()} units "
      f"x {out.year.nunique()} years)")
print("\nlargest and smallest, 2023:")
y = out[out.year == 2023].sort_values("population")
for t in list(y.tail(4).itertuples())[::-1] + list(y.head(3).itertuples()):
    print(f"  {t.adm2_en:26s} {t.population:>12,}")
