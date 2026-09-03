"""Flow A: build deo_psgc_crosswalk.csv (one row per raw DEO string).

Strips the DEO suffix, matches the result exactly against PSGC province names,
then overlays scripts/deo_manual_crosswalk.csv for the 53 cases the regex
cannot reach (HUC city offices, region-level offices, name variants,
many-to-one). Uncoded rows are KEPT with blank codes so unassigned contracts
stay countable downstream.

The matching is deliberately exact-string only, with every exception listed in
the manual CSV, so the Tableau Prep flow can reproduce this output step for
step. Do not add fuzzy matching here without adding it there too.
"""
import re, sys
import pandas as pd, pyarrow.parquet as pq

CONTRACTS = "data/raw/dpwh_transparency_data.parquet"
PROVINCES = "data/raw/PH_Adm2_ProvDists.csv"
MANUAL    = "data/reference/deo_manual_crosswalk.csv"
OUT       = "data/processed/deo_psgc_crosswalk.csv"


def pad(code):
    """PSGC is 10 digits. Region I-IX codes lose their leading zero everywhere."""
    c = "" if pd.isna(code) else str(code).strip()
    return c.zfill(10) if c else ""


def strip_deo(s):
    return re.sub(r"\s+(\d+(st|nd|rd|th)?\s+)?DEO$", "", s).strip()


# --- distinct DEO strings, keyed on the RAW string (never the cleaned name) ---
tbl = pq.read_table(CONTRACTS, columns=["location", "budget"]).to_pandas()
tbl["province"] = pd.json_normalize(tbl.pop("location"))["province"].values
deo = (tbl.groupby("province", dropna=False)
          .agg(contracts=("budget", "size"), value=("budget", "sum"))
          .reset_index())
n_contracts, total_value = len(tbl), tbl.budget.sum()

# --- auto-match against province rows only ---
prov = pd.read_csv(PROVINCES, dtype=str)
prov = prov[prov.geo_level == "Prov"]
assert prov.adm2_en.is_unique, "province names must be unique or the join inflates"
lookup = {r.adm2_en: (pad(r.adm2_psgc), r.adm2_en) for r in prov.itertuples()}

hits = deo.province.map(strip_deo).map(lookup)
deo["adm2_psgc"] = [h[0] if isinstance(h, tuple) else "" for h in hits]
deo["adm2_en"]   = [h[1] if isinstance(h, tuple) else "" for h in hits]
deo["note"]      = ""
n_auto = (deo.adm2_psgc != "").sum()

# --- overlay the manual table, matched on the normalised raw string ---
man = pd.read_csv(MANUAL, dtype=str).fillna("")
man["adm2_psgc"] = man.adm2_psgc.map(pad)
unresolved = []
for m in man.itertuples():
    sel = deo.province == m.province
    if sel.sum() != 1:
        unresolved.append((m.province, int(sel.sum())))
        continue
    deo.loc[sel, ["adm2_psgc", "adm2_en", "note"]] = [m.adm2_psgc, m.adm2_en, m.note]
if unresolved:
    sys.exit(f"manual rows matching != 1 DEO string: {unresolved}")

# --- assertions ---
assert deo.province.is_unique, "crosswalk must be one row per raw DEO string"
assert deo.contracts.sum() == n_contracts, "contract count changed during build"
bad = deo[(deo.adm2_psgc != "") & (deo.adm2_psgc.str.len() != 10)]
assert bad.empty, f"PSGC codes not 10 digits: {bad.province.tolist()}"

# --- report ---
un = deo[deo.adm2_psgc == ""]
print(f"DEO strings: {len(deo)}  |  auto-matched {n_auto}  |  manual {len(man)}")
print(f"distinct PSGC codes: {deo.loc[deo.adm2_psgc != '', 'adm2_psgc'].nunique()}")
print(f"unassigned: {len(un)} offices, {un.contracts.sum():,} contracts "
      f"({100 * un.contracts.sum() / n_contracts:.1f}% of rows), "
      f"{100 * un.value.sum() / total_value:.1f}% of value")
coded = set(deo.loc[deo.adm2_psgc != "", "adm2_psgc"])
missing = prov[~prov.adm2_psgc.map(pad).isin(coded)]
print("provinces with no DEO:", ", ".join(missing.adm2_en) or "none")

deo[["province", "adm2_psgc", "adm2_en", "note", "contracts", "value"]].to_csv(OUT, index=False)
print("wrote", OUT)
