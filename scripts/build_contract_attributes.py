"""Flow D: contract-level attributes for the standalone analysis.

Nothing here joins an external source — this is the contracts file read on its
own terms. **Tableau Prep is the primary implementation** (docs/flow_d_prep.md);
this script is the oracle it is diffed against, the same arrangement as Flows A
and B. None of it can be done in a Tableau DESKTOP calculated field, which is
why the raw file cannot be charted directly:

  * `category` is not a category column. 75 of its 180 values are GAA fund
    codes ("GAA 2025 SSP"), covering 4.7% of rows but 9.2% of value, and they
    displace the real type: 12,188 rows read "GAA ..." in `category` while
    `componentCategories` reads "Roads". `componentCategories` is the clean
    field — 21 values, all real infrastructure types — and it is null only on
    the 6,592 For Procurement rows, where `category` still carries a usable
    value. So: component first, category as a normalised fallback.

  * `contractor` is not one contractor. It lists every awardee, " / "-separated,
    up to four, so its 11,161 distinct strings are 6,395 single firms plus
    4,766 joint-venture COMBINATIONS. Group by the raw string and 4,766 of your
    "firms" are partnerships credited with work their members did, each looking
    like a company that built one thing and vanished. Parsed out, there are
    6,558 real firms. This cannot be done in a calculated field: it needs the
    string split into rows and the value re-attributed across partners.
    (DPWH also carries renames inline — 437 names contain "FORMERLY" — but
    those sit inside a single string and do not fragment identity.)

  * Site clustering is a group-by-then-join-back. At 4 decimals one site in
    Sultan Kudarat fragments into three points of 65, 47 and 26 contracts; at
    3 decimals (~111 m) it resolves as one cluster of 201.

Outputs, both joined back onto the contracts the way contracts_geocoded.csv is:

  * contract_attributes.csv — one row per contract, narrow. The contractor NAME
    is deliberately not on it: 248,220 copies of a 45-character company name is
    17 MB of the file for no information, and the repo has to carry this one
    (a fresh clone cannot rebuild it, since the raw parquet is not committed).
  * contractor_lookup.csv — one row per firm, joined on contractor_key.
  * contract_contractor.csv — the many-to-many. `contractor` lists every
    awardee, so a joint venture is two firms on one contract; this table is the
    only honest basis for a concentration measure.
"""
import sys
import pandas as pd
import pyarrow.parquet as pq

CONTRACTS = "data/raw/dpwh_transparency_data.parquet"
OUT       = "data/processed/contract_attributes.csv"
OUT_FIRMS = "data/processed/contractor_lookup.csv"
OUT_PAIRS = "data/processed/contract_contractor.csv"

# `category` spellings to fold, for the rows where componentCategories is null.
# A reference CSV rather than a dict so the Prep flow joins the SAME file and
# the two cannot drift. Hand-maintained: never point an output at it.
CATEGORY_MAP = "data/reference/category_fallback_map.csv"
SITE_SCALE = 1000    # milli-degrees, ~111 m; see the docstring
CLUSTER_FLAG = 10    # a site carrying this many contracts is worth a look


def check(label, got, want):
    if got != want:
        sys.exit(f"FAILED {label}: {got} != {want}")
    print(f"   ok  {label}: {got}")


print("1. read")
df = pq.read_table(CONTRACTS, columns=[
    "contractId", "description", "category", "componentCategories", "status",
    "budget", "progress", "contractor", "startDate", "completionDate",
    "infraYear", "sourceOfFunds", "latitude", "longitude"]).to_pandas()
N, VALUE = len(df), df.budget.sum()
check("contractId is unique", bool(df.contractId.is_unique), True)
print(f"   {N:,} rows, {VALUE/1e12:.4f}e12 committed")

print("2. category")
comp = df.componentCategories
# The multi-category strings are comma-joined and arrive alphabetically, so the
# first element is NOT the principal component. Rather than invent a priority
# order, 1,205 rows (0.49%) become "Multiple" and keep the full list alongside.
df["is_multi_category"] = comp.fillna("").str.contains(",")
fallback = comp.isna()
cmap = pd.read_csv(CATEGORY_MAP).set_index("category_prefix")["category_clean"]
fb = df.category[fallback].str.split(":").str[0].str.strip()
unknown = sorted(set(fb) - set(cmap.index))
if unknown:
    sys.exit(f"fallback category with no mapping: {unknown}")
df["category_clean"] = comp.where(~df.is_multi_category, "Multiple")
df.loc[fallback, "category_clean"] = fb.map(cmap)
# Only carried where it says something the clean column does not, i.e. on the
# 1,205 "Multiple" rows. Blank everywhere else keeps the file small.
df["category_all"] = comp.where(df.is_multi_category)
df["category_source"] = fallback.map({True: "category_fallback", False: "component"})
check("every row has a category", int(df.category_clean.isna().sum()), 0)
print("   " + df.category_clean.value_counts().to_string().replace("\n", "\n   "))
# What the dirty column would have cost: rows whose `category` is a fund code.
fundlike = df.category.str.contains(r"GAA|OO-|SSP|CSSP|\bLP\b|Unprogrammed", na=False)
print(f"   rescued from fund-code values in `category`: {fundlike.sum():,} rows, "
      f"{100*df[fundlike].budget.sum()/VALUE:.2f}% of value")

print("3. contractor identity")
# The field lists EVERY awardee, " / "-separated, up to four. 11,625 rows carry
# more than one: only 4.8% of named rows, but 16.1% of value, because joint
# ventures take the large contracts. Reading one firm off the end of the string
# would hand a sixth of national spending to whoever happens to be listed last.
c = df.contractor
seg = (c.str.split(" / ").explode().rename("segment").to_frame())
seg["position"] = seg.groupby(level=0).cumcount() + 1
seg_id = seg.segment.str.extract(r"\((\d+)\)\s*$")[0]
# No trailing ID on 3,928 segments: fall back to the name so they still group,
# but keep the two namespaces apart so a name can never collide with an ID.
seg["contractor_key"] = ("id:" + seg_id).fillna("name:" + seg.segment)
df["n_contractors"] = seg.groupby(level=0).size().reindex(df.index)
df["lead_contractor_key"] = seg.contractor_key[seg.position == 1].reindex(df.index)
print("   awardees per contract: " +
      ", ".join(f"{k}->{v:,}" for k, v in df.n_contractors.value_counts().sort_index().items()))

# Long table, one row per (contract, firm). Value is split evenly: the source
# gives no split, and an even share is at least symmetric — assigning the whole
# contract to the lead would double-count 16% of value across the partners.
pair = seg.reset_index().rename(columns={"index": "row"})
pair["contractId"] = df.contractId.values[pair.row]
pair["share"] = 1.0 / df.n_contractors.values[pair.row]
pair["value_share"] = df.budget.values[pair.row] * pair.share
pair = pair.dropna(subset=["contractor_key"])
check("shares sum back to the total value",
      round(pair.value_share.sum(), 2), round(df.budget[c.notna()].sum(), 2))

# Canonical label per key = MIN of its segment strings. Only 3 firms of 6,558
# carry more than one, and MIN picks the same string as "most used" on all
# three — but MIN is a plain Aggregate, and picking the most-used row would
# need a window function Prep does not have.
canon = pair.groupby("contractor_key").segment.min()
print(f"   {c.nunique():,} contractor strings -> {pair.contractor_key.nunique():,} firms")
val = pair.groupby("contractor_key").value_share.sum()
for k in (10, 50, 100, 500):
    print(f"   top {k:4d} firms hold {100*val.nlargest(k).sum()/val.sum():5.2f}% of value")
# Keying on the raw string instead would put these cuts at 8.84 / 23.92 / 33.75
# / 63.35 — flatter, because each joint venture becomes its own "firm" that has
# never built anything before or since, and the partners lose the credit.
firms = pd.DataFrame({"contractor_name": canon})
# A label fit for an axis. The raw string carries its own ID and often an
# inline rename — "RUDHIL CONSTRUCTION & ENTERPRISES, INC.(FORMERLY R (22901)"
# — which is 60 characters of which 20 are the firm.
firms["contractor_display"] = (firms.contractor_name
    .str.replace(r"\s*\(\d+\)\s*$", "", regex=True)
    .str.replace(r"\s*\(?FORMERLY.*$", "", regex=True)
    .str.replace(r"[\s,]+$", "", regex=True).str.strip())
firms["contractor_id"] = firms.index.str.extract(r"^id:(\d+)$", expand=False)
firms["is_jv_name"] = firms.contractor_name.str.contains(
    r"\bJV\b|JOINT VENTURE", case=False, na=False)
firms["aliases"] = pair.groupby("contractor_key").segment.nunique()
firms["contracts"] = pair.groupby("contractor_key").size()
firms = firms.reset_index()
check("one row per firm", len(firms), int(pair.contractor_key.nunique()))
print(f"   firms carrying more than one name string: {(firms.aliases > 1).sum():,}")

print("4. funding")
s = df.sourceOfFunds
df["fund_prefix"] = s.str.split(" - ").str[0]
df["gaa_year"] = s.str.extract(r"GAA (\d{4})")[0]
df["fund_line"] = s.str.replace(r"^.*GAA \d{4}\s*", "", regex=True).replace("", pd.NA)
print("   " + df.fund_prefix.value_counts(dropna=False).to_string().replace("\n", "\n   "))
mismatch = df.gaa_year.dropna().astype(int) != df.infraYear[df.gaa_year.notna()].astype(int)
print(f"   GAA year parsed on {df.gaa_year.notna().sum():,} rows; "
      f"{mismatch.sum()} disagree with infraYear")

print("5. delivery state")
# `status` and `progress` agree almost everywhere — 67 rows of 248,220 read
# Completed below 100%. The one real discrepancy is the other way: 7,482
# contracts sit at 100% progress while still labelled On-Going. Physically
# finished, administratively open. That is a delivery finding, not noise, so it
# gets its own state rather than being folded into either neighbour.
df["delivery_state"] = df.status
done_not_closed = (df.status == "On-Going") & (df.progress == 100)
df.loc[done_not_closed, "delivery_state"] = "Complete, not closed"
print("   " + df.delivery_state.value_counts().to_string().replace("\n", "\n   "))
print(f"   'Complete, not closed': {done_not_closed.sum():,} rows, "
      f"{100*df[done_not_closed].budget.sum()/VALUE:.2f}% of value")

dur = (pd.to_datetime(df.completionDate) - pd.to_datetime(df.startDate)).dt.days
df["duration_days"] = dur
# 6 negative and 49 over five years. Flag rather than drop, so a chart can
# exclude them and the limitations section can still count them.
df["duration_usable"] = dur.between(0, 1825)
print(f"   duration present on {dur.notna().sum():,}; "
      f"{(dur < 0).sum()} negative, {(dur > 1825).sum()} over five years")

print("6. site clusters")
xy = df.latitude.notna()
site = pd.Series(pd.NA, index=df.index, dtype="object")
# Milli-degrees as an integer, not a rounded float rendered to a string:
# pandas rounds half-to-even and Tableau rounds half-away-from-zero, and 21,000
# coordinates a side carry a 5 in the fourth decimal. Every PH coordinate is
# positive, so truncating x*1000+HALF is a floor in both tools.
#
# HALF is 0.5001, not 0.5, and the extra 1e-4 is load-bearing. A latitude like
# 6.6275 puts x*1000+0.5 EXACTLY on an integer, and there the two tools' float
# multiplies disagree in the last bit: pandas made 6628.0 and Prep made
# 6627.999..., so the key differed on 5 rows. The epsilon moves the decision
# boundary off the representable point. It is 1e-7 of a degree, about 1 cm
# against a 111 m bucket, so it cannot move a point between real clusters.
HALF = 0.5001
site[xy] = ((df.latitude[xy] * SITE_SCALE + HALF).astype(int).astype(str) + "_" +
            (df.longitude[xy] * SITE_SCALE + HALF).astype(int).astype(str))
df["site_id"] = site
df["site_contracts"] = site.map(site.value_counts())
# Same words at the same place is the tight signal; a shared point alone is
# often just a long road let in sections.
key = df.description.where(xy).astype(str) + "@" + site.astype(str)
df["dup_desc_at_site"] = xy & key.map(key[xy].value_counts()).gt(1).fillna(False)
big = df.site_contracts.ge(CLUSTER_FLAG)
print(f"   {site[xy].nunique():,} distinct sites at 1/{SITE_SCALE} deg from {xy.sum():,} located rows")
print(f"   sites with >= {CLUSTER_FLAG} contracts: {site[big].nunique()}, "
      f"covering {big.sum():,} rows ({100*df[big].budget.sum()/VALUE:.2f}% of value)")
print(f"   identical description at an identical site: {df.dup_desc_at_site.sum():,} rows")

print("7. write")
cols = ["contractId", "category_clean", "category_all", "is_multi_category",
        "category_source", "n_contractors", "lead_contractor_key", "fund_prefix",
        "gaa_year", "fund_line", "delivery_state", "duration_days",
        "duration_usable", "site_id", "site_contracts", "dup_desc_at_site"]
out = df[cols]
check("row count unchanged", len(out), N)
out.to_csv(OUT, index=False)
firms.to_csv(OUT_FIRMS, index=False)
pair[["contractId", "contractor_key", "position", "share"]].to_csv(OUT_PAIRS, index=False)
print(f"   wrote {OUT}  ({len(out):,} rows x {len(cols)} cols)")
print(f"   wrote {OUT_FIRMS}  ({len(firms):,} firms)")
print(f"   wrote {OUT_PAIRS}  ({len(pair):,} contract-firm pairs)")
