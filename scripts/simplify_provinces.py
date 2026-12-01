"""Simplify the dissolved province layer for display in Tableau.

The source is 202 MB: 82 polygons made of 3,721 parts and 13.1 million
vertices, because the shapefile traces every islet at full coastline
resolution. Tableau will crawl on that, and cannot read GeoPackage anyway.

At 0.001 degrees (~111 m) this drops to 80,917 vertices and 3.6 MB — 162x
smaller — while total area changes by less than 0.005%.

Why not topojson, which would be the textbook answer: its toposimplify
allocates a dense (n_arcs x max_arc_len x 2) array, which is 13.1 GiB for this
layer's 277,677 arcs. It cannot run here.

The tradeoff of plain Douglas-Peucker is that each province's boundary moves
independently, so shared borders can separate by up to ~2x the tolerance
(~220 m) and show as hairline gaps. At national zoom the Philippines is about
1,800 km across, so a 1,000 px map is ~1.8 km per pixel and a 220 m gap is
about a tenth of a pixel — invisible. It only shows if a reader zooms past
roughly 1:20,000. Acceptable for a dashboard; not acceptable for analysis,
which is why the full-resolution layer is kept for the point-in-polygon join.

DISPLAY ONLY. Never join contracts against this file.
"""
import os

import geopandas as gpd

SRC = "data/processed/provinces_dissolved.gpkg"
OUT_JSON = "data/processed/provinces_simplified.geojson"
OUT_SHP = "data/processed/provinces_simplified_shp"
TOLERANCE = 0.001

g = gpd.read_file(SRC)
before = g.to_crs(32651).area.sum()
print(f"source: {len(g)} units, {os.path.getsize(SRC)/1e6:.0f} MB")

s = g.copy()
s["geometry"] = g.geometry.simplify(TOLERANCE, preserve_topology=True)

assert len(s) == 82, f"{len(s)} units after simplify, expected 82"
assert s.unit_psgc.is_unique, "unit codes must survive as the join key"
assert not s.geometry.is_empty.any(), "a province simplified away to nothing"
bad = ~s.geometry.is_valid
if bad.any():
    s.loc[bad, "geometry"] = s.loc[bad, "geometry"].buffer(0)
    print(f"  repaired {bad.sum()} invalid geometries")

after = s.to_crs(32651).area.sum()
assert abs(after / before - 1) < 0.01, "area moved more than 1% — tolerance too coarse"
vtx = s.geometry.apply(lambda x: sum(
    len(p.exterior.coords) for p in (x.geoms if x.geom_type == "MultiPolygon" else [x])))
print(f"  tolerance {TOLERANCE} deg (~{TOLERANCE*111000:.0f} m)")
print(f"  vertices {vtx.sum():,} (was 13,148,845)  |  area change {100*(after/before-1):+.3f}%")

for path in (OUT_JSON,):
    if os.path.exists(path):
        os.remove(path)
s.to_file(OUT_JSON, driver="GeoJSON")
os.makedirs(OUT_SHP, exist_ok=True)
s.to_file(os.path.join(OUT_SHP, "provinces_simplified.shp"))
shp_mb = sum(os.path.getsize(os.path.join(OUT_SHP, f))
             for f in os.listdir(OUT_SHP)) / 1e6
print(f"\nwrote {OUT_JSON}  ({os.path.getsize(OUT_JSON)/1e6:.2f} MB)")
print(f"wrote {OUT_SHP}/  ({shp_mb:.2f} MB) — connect Tableau to the .shp")
