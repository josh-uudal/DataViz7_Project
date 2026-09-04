"""Assign every contract to a province.

Coordinates are primary: 214,747 of 248,220 rows carry a real project site (see
CLAUDE.md §6), and a point-in-polygon join resolves them without touching the
DEO name at all. The DEO crosswalk is the fallback for the 13.5% with no
coordinate — which matters because the crosswalk alone leaves 31.7% of
committed value unassigned, nearly all of it in region-level offices.

Output: data/processed/contracts_geocoded.csv, a narrow key table to join back
onto the contracts, plus a dissolved province layer for the choropleth.
"""
import sys, time
import pandas as pd
import geopandas as gpd
import pyarrow.parquet as pq

SHP        = "zip://data/raw/PH_Adm2_ProvDists.shp.zip!PH_Adm2_ProvDists.shp.shp"
CONTRACTS  = "data/raw/dpwh_transparency_data.parquet"
CROSSWALK  = "data/processed/deo_psgc_crosswalk.csv"
POVERTY    = "data/processed/poverty_by_province.csv"
POLYGONS   = "data/processed/provinces_dissolved.gpkg"   # cached, 44s to rebuild
OUT        = "data/processed/contracts_geocoded.csv"
COAST_SNAP_M = 2000        # see step 3

SGA_CODE = "1909900000"     # Special Geographic Area, merged into Cotabato below

# The four merges that take 88 shapefile rows to the 82 analysis units.
REMAP = {"1303900000": "1300000000",   # NCR districts -> one NCR, or the
         "1307400000": "1300000000",   # choropleth has a hole where Metro
         "1307500000": "1300000000",   # Manila should be
         "1307600000": "1300000000",
         "0990100000": "1900700000",   # City of Isabela -> Basilan
         "1908800000": "1908700000",   # Maguindanao del Sur -> Maguindanao
         # The Special Geographic Area: 63 barangays that left Cotabato for
         # BARMM in 2022. 79 contracts land in it and 69 of those come from
         # Cotabato DEOs, so DPWH still administers it as Cotabato. Merging
         # keeps the map whole. Caveat for the write-up: PSA's 2023 Cotabato
         # poverty figure EXCLUDES these barangays (CLAUDE.md §8).
         SGA_CODE: "1204700000"}
NAMES = {"1300000000": "National Capital Region",
         "1900700000": "Basilan",
         "1908700000": "Maguindanao"}


def province_layer():
    """Dissolve the shapefile to the analysis geography. Cached: the dissolve
    runs over 210MB of geometry and takes ~45s."""
    try:
        return gpd.read_file(POLYGONS)
    except Exception:
        pass
    t = time.time()
    # Name the layer. The zip holds a second shapefile whose key is psgc_code,
    # and the zip root resolves to THAT one.
    g = gpd.read_file(SHP).to_crs(4326)
    assert len(g) == 88, len(g)
    g["adm2_psgc"] = g.adm2_psgc.astype(str).str.zfill(10)
    # Remap by explicit code, never by geo_level: that column is null on City
    # of Isabela and on the SGA, so a `== "Prov"` filter silently drops both.
    g["unit_psgc"] = g.adm2_psgc.replace(REMAP)
    d = g.dissolve(by="unit_psgc")[["adm2_en", "geometry"]].reset_index()
    d["adm2_en"] = d.apply(lambda r: NAMES.get(r.unit_psgc, r.adm2_en), axis=1)
    print(f"  dissolved 88 -> {len(d)} units in {time.time() - t:.0f}s")
    d.to_file(POLYGONS, driver="GPKG")
    return d


print("1. province layer")
polys = province_layer()
units = set(polys.unit_psgc)
pov = set(pd.read_csv(POVERTY, dtype=str).adm2_psgc)
if units != pov:
    sys.exit(f"unit codes do not match the poverty table: {units ^ pov}")
print(f"   {len(polys)} polygons, codes match the poverty table exactly")

print("2. contracts")
df = pq.read_table(CONTRACTS, columns=["contractId", "location", "budget",
                                       "latitude", "longitude"]).to_pandas()
df["deo"] = pd.json_normalize(df.pop("location"))["province"].values
N, VALUE = len(df), df.budget.sum()
print(f"   {N:,} rows, {VALUE/1e12:.3f}e12 committed")

print("3. point-in-polygon")
has_xy = df.latitude.notna()
pts = gpd.GeoDataFrame(
    df[has_xy][["contractId", "budget", "deo"]],
    geometry=gpd.points_from_xy(df.loc[has_xy, "longitude"],   # lon = x FIRST
                                df.loc[has_xy, "latitude"]),
    crs="EPSG:4326")
print(f"   {len(pts):,} rows with coordinates ({100*len(pts)/N:.1f}%)")

# A coordinate rounded to 4dp is ~11m. A point that precise cannot be the
# site of projects run by three different District Engineering Offices — it is
# an office being stamped in place of the project. Six points qualify (four of
# them in Metro Manila, i.e. head office), covering 112 rows and 0.04% of
# value; 30 of them are contracts whose own descriptions say Davao Occidental.
# Drop the coordinate on those and let the DEO crosswalk place them.
# Lowering this to >=2 offices would catch 767 rows / 0.48% of value, but a
# genuine site can plausibly be worked by two offices across years.
pt_key = pd.DataFrame({"k": list(zip(pts.geometry.y.round(4),
                                     pts.geometry.x.round(4))),
                       "deo": pts.deo.values})
per_point = pt_key.groupby("k").deo.nunique()
stamped = pt_key.k.isin(per_point[per_point >= 3].index).values
print(f"   office-stamped coordinates dropped: {stamped.sum():,} rows "
      f"on {(per_point >= 3).sum()} points")
pts = pts[~stamped]

hit = gpd.sjoin(pts, polys[["unit_psgc", "adm2_en", "geometry"]],
                how="left", predicate="within")
if len(hit) != len(pts):
    sys.exit(f"spatial join fanned out: {len(hit):,} from {len(pts):,} "
             "— dissolved polygons must not overlap")

miss = hit.unit_psgc.isna()
print(f"   inside a province {(~miss).sum():,}  |  outside every polygon {miss.sum():,} "
      f"({100*miss.mean():.2f}%)")

# Nearly all of the misses sit just off a coastline: seawalls, ports, bridge
# approaches and reclamation, where the project really is in that province but
# the polygon stops at the shore. 1,730 of 1,933 are within 500m of land.
# Snap those; leave anything genuinely out at sea unplaced rather than
# attributing it to a province it is not in. Metres, so this runs in UTM 51N.
near = gpd.sjoin_nearest(
    hit[miss][["contractId", "budget", "deo", "geometry"]].to_crs(32651),
    polys[["unit_psgc", "adm2_en", "geometry"]].to_crs(32651),
    how="left", max_distance=COAST_SNAP_M, distance_col="m")
near = near[near.unit_psgc.notna()]
hit = hit.set_index("contractId")
hit.loc[near.contractId, ["unit_psgc", "adm2_en"]] = near.set_index("contractId")[["unit_psgc", "adm2_en"]]
hit["snapped"] = False
hit.loc[near.contractId, "snapped"] = True
hit = hit.reset_index()
print(f"   snapped to shore within {COAST_SNAP_M}m: {len(near):,}  |  "
      f"still unplaced {hit.unit_psgc.isna().sum():,} "
      f"({100*hit[hit.unit_psgc.isna()].budget.sum()/VALUE:.2f}% of value)")

print("4. coalesce with the DEO crosswalk")
cw = pd.read_csv(CROSSWALK, dtype=str).set_index("province")
df = df.merge(hit[["contractId", "unit_psgc", "adm2_en", "snapped"]].rename(
                  columns={"unit_psgc": "poly_psgc", "adm2_en": "poly_en"}),
              on="contractId", how="left")
if len(df) != N:
    sys.exit(f"row count changed in the polygon merge: {len(df):,} vs {N:,}")
df["cw_psgc"] = df.deo.map(cw.adm2_psgc).replace("", pd.NA)
df["cw_en"] = df.deo.map(cw.adm2_en).replace("", pd.NA)

df["adm2_psgc"] = df.poly_psgc.fillna(df.cw_psgc)
# Name comes from ONE authority: the dissolved polygon layer, which defines the
# analysis units. The crosswalk labels a DEO with its own province, so
# 1908700000 reads "Maguindanao del Norte" there and "Maguindanao" here — both
# correct at their own level of geography, but one code must not carry two
# names or every group-by splits it in two.
df["adm2_en"] = df.adm2_psgc.map(polys.set_index("unit_psgc").adm2_en)
df["geo_source"] = df.poly_psgc.notna().map({True: "polygon", False: "none"})
df.loc[df.snapped.fillna(False), "geo_source"] = "polygon_snapped"
df.loc[df.poly_psgc.isna() & df.cw_psgc.notna(), "geo_source"] = "crosswalk"

got = df.adm2_psgc.notna()
print(f"   {got.sum():,} of {N:,} rows assigned ({100*got.mean():.1f}%), "
      f"{100*df[got].budget.sum()/VALUE:.1f}% of value")
print("   " + df.geo_source.value_counts().to_string().replace("\n", "\n   "))

print("5. disagreement between the two keys")
both = df[df.poly_psgc.notna() & df.cw_psgc.notna()]
bad = both[both.poly_psgc != both.cw_psgc]
print(f"   {len(bad):,} of {len(both):,} rows disagree ({100*len(bad)/len(both):.2f}%)")
pairs = (bad.groupby(["cw_en", "poly_en"]).size()
            .sort_values(ascending=False).head(12))
print("   most common DEO-province -> polygon-province pairs:")
for (a, b), n in pairs.items():
    print(f"     {n:5d}  {a} -> {b}")

out = df[["contractId", "adm2_psgc", "adm2_en", "geo_source"]]
assert len(out) == N
out.to_csv(OUT, index=False)
print(f"\nwrote {OUT}  ({len(out):,} rows)")
