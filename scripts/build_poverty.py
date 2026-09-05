"""Parse PSA poverty Tables 1a and 5a into one row per analysis unit per year.

The PSA tables ship names only, no PSGC codes, so this builds its own
name-to-PSGC crosswalk. Two things make that tractable:

  * Rows read `Province (w/o the City of X)` with the HUC as a sibling row, so
    PSA states the province/HUC pairing itself — it does not have to be guessed.
  * Incidence is a share of families and Table 5a gives the count of poor
    families, so total families = poor / incidence. Folding an HUC back into
    its province is then sum(poor) / sum(families), a correctly population-
    weighted mean computed entirely from these two files. No census needed.

Hierarchy is leading dots: 0 PHILIPPINES, 2 region, 4 province / HUC / NCR
district, 6 NCR city. NCR cities sit at SIX dots, not four.
"""
import io, re, sys
import pandas as pd

INCIDENCE = "data/raw/1F3DF01A.csv"     # Table 1a, poverty incidence among families (%)
MAGNITUDE = "data/raw/1F3DF05A.csv"     # Table 5a, magnitude of poor families ('000)
PROVINCES = "data/raw/PH_Adm2_ProvDists.csv"
OUT       = "data/processed/poverty_by_province.csv"
NAME_CW   = "data/processed/psa_name_crosswalk.csv"   # Prep's input; see CLAUDE.md §7
YEARS     = ["2018", "2021", "2023"]

NCR_PSGC = "1300000000"
FOOTNOTE = re.compile(r'(\s*,?\s*(\*+|r\d+|[0-9a-z]{1,2}/))+\s*$')
WITHOUT  = re.compile(r'^(.*?)\s*\(w/o the (?:City|Cities) of (.*)\)$')
ALIAS    = re.compile(r'\s*\([^)]*\)\s*$')          # "City of Lapu-Lapu (Opon)"


def city_key(name):
    """PSA writes the same city differently in the parenthetical and the row:
    'Gen. Santos' vs 'General Santos', 'Cagayan de Oro' vs 'Cagayan De Oro',
    and it appends aliases like '(Opon)'. Normalise before pairing."""
    n = ALIAS.sub("", name).lower().replace("gen.", "general")
    n = re.sub(r"^city of\s+", "", n)
    return re.sub(r"\s+", " ", n).strip()

# PSA spellings the shapefile does not share.
NAME_FIX = {"Mt. Province": "Mountain Province", "Tawi-tawi": "Tawi-Tawi"}

# PSA reports Maguindanao undivided for all three years; the shapefile carries
# the 2022 split. DPWH does not split it either, so the analysis unit is the
# merged province and the two polygons get dissolved to match.
MERGED = {"Maguindanao": ("1908700000", "Maguindanao")}

# HUC-equivalent cities PSA lists at province level with no "w/o" parent.
# Both are folded the same way their DEOs were (see CLAUDE.md §4).
EXTRA_HUC_PARENT = {"Isabela City": "Basilan", "Cotabato City": "Maguindanao"}


def read_table(path, n_values):
    """-> DataFrame[depth, name, <n_values> floats]. cp1252, ';'-delimited, '..'/'-' missing."""
    out = []
    for line in io.open(path, encoding="cp1252"):
        m = re.match(r'^"(\.*)([^"]*)";(.*)$', line.rstrip("\n"))
        if not m:
            continue
        name = FOOTNOTE.sub("", m.group(2)).strip()
        if name.count("(") > name.count(")"):       # PSA typo in Table 5a:
            name += ")"                             # "Palawan (w/o the City of Puerto Princesa"
        if name == "Geolocation":
            continue
        vals = [None if v.strip() in ("..", "-", "") else float(v)
                for v in m.group(3).split(";")[:n_values]]
        out.append([len(m.group(1)), m.group(1) + m.group(2), name] + vals)
    return pd.DataFrame(out, columns=["depth", "raw", "name"] + YEARS)


inc = read_table(INCIDENCE, 3)                       # % of families
mag = read_table(MAGNITUDE, 3)                       # thousands of poor families
assert len(inc) == len(mag) == 142, (len(inc), len(mag))
assert inc.name.tolist() == mag.name.tolist(), "the two tables must be row-aligned"

prov = pd.read_csv(PROVINCES, dtype=str).query("geo_level == 'Prov'")
psgc = {r.adm2_en: str(r.adm2_psgc).zfill(10) for r in prov.itertuples()}

# --- classify every row and give it a parent analysis unit -------------------
has_data = inc[YEARS].notna().any(axis=1)
parent, huc_of, d4, d4_has_data = {}, {}, None, False
for d, n, filled in zip(inc.depth, inc.name, has_data):
    if d == 6:
        # A depth-6 row counts only when its depth-4 ancestor is empty. The four
        # NCR districts are all "..", so their cities are the real data. But PSA
        # also nests Maguindanao del Norte/del Sur under a populated Maguindanao
        # row (and only fills them for 2023) — those are a sub-breakdown of a
        # total already counted, so including them would double count.
        parent[n] = "NCR" if not d4_has_data else None
    elif d == 4:
        d4, d4_has_data = n, filled
        w = WITHOUT.match(n)
        if w:                                        # "Leyte (w/o the City of Tacloban)"
            stem = w.group(1)
            parent[n] = stem
            # "Cebu  Lapu-Lapu and Mandaue" — comma, "and", or a run of spaces
            for city in re.split(r",|\band\b|\s{2,}", w.group(2)):
                if city.strip():
                    huc_of[city_key(city)] = stem
        elif n.endswith("District"):                 # NCR district, carries no data
            parent[n] = None
        else:
            parent[n] = n                            # plain province, or an HUC row
for city, stem in EXTRA_HUC_PARENT.items():
    huc_of[city_key(city)] = stem

# Which rows ARE the HUC. Skip the "(w/o ...)" rows: for Cebu and Iloilo the
# city shares its province's name, so stripping the parenthetical would make
# the province-remainder row look like the city it excludes.
huc_rows = {n for n in inc.name
            if not WITHOUT.match(n) and city_key(n) in huc_of}
for n in huc_rows:
    parent[n] = huc_of[city_key(n)]

# --- resolve each parent name to a PSGC code --------------------------------
def resolve(stem):
    if stem == "NCR":
        return NCR_PSGC, "National Capital Region"
    if stem in MERGED:
        return MERGED[stem]
    stem = NAME_FIX.get(stem, stem)
    return (psgc[stem], stem) if stem in psgc else (None, stem)

df = inc[inc.depth >= 4].copy()
df["parent"] = df.name.map(parent)
unresolved = sorted({p for p in df.parent.dropna() if resolve(p)[0] is None})
if unresolved:
    sys.exit(f"no PSGC code for: {unresolved}")

# --- fold: sum poor families and total families, then recompute the rate -----
long = []
for year in YEARS:
    i = inc.set_index(inc.index)[year]
    m = mag.set_index(mag.index)[year]
    part = df.assign(incidence=i[df.index].values, poor=m[df.index].values)
    part = part[part.parent.notna() & part.incidence.notna() & part.poor.notna()]
    part = part[part.incidence > 0]
    part["families"] = part.poor / (part.incidence / 100.0)
    # §5 mitigation 2: how much of the merged unit is the HUC, not the province?
    is_huc = part.name.isin(huc_rows)
    huc_fam = part[is_huc].groupby("parent").families.sum()

    g = part.groupby("parent").agg(poor=("poor", "sum"), families=("families", "sum"),
                                   units=("name", "size"))
    for stem, r in g.iterrows():
        code, label = resolve(stem)
        share = float(huc_fam.get(stem, 0.0)) / r.families
        long.append(dict(adm2_psgc=code, adm2_en=label, year=int(year),
                         poverty_incidence=round(100 * r.poor / r.families, 2),
                         poor_families_000=round(r.poor, 2),
                         total_families_000=round(r.families, 2),
                         source_rows=int(r.units),
                         huc_share_of_families=round(share, 3),
                         reduced_interpretability=bool(share > 1 / 3)))

out = pd.DataFrame(long).sort_values(["adm2_en", "year"])
assert out.adm2_psgc.notna().all()
assert not out.duplicated(["adm2_psgc", "year"]).any(), "one row per unit per year"

n_units = out.adm2_psgc.nunique()
print(f"units: {n_units}  |  rows: {len(out)}  |  years: {sorted(out.year.unique())}")
folded = out[out.source_rows > 1].adm2_en.unique()
print(f"units built by folding an HUC back in ({len(folded)}): {', '.join(sorted(folded))}")
covered = set(out.adm2_psgc)
missing = [r.adm2_en for r in prov.itertuples()
           if str(r.adm2_psgc).zfill(10) not in covered
           and str(r.adm2_psgc).zfill(10) != "1908800000"]
print("provinces with no poverty figure:", ", ".join(missing) or "none")

# --- reconcile against PSA's own regional totals -----------------------------
# Every unit's poor families must add back up to the region PSA put it in.
# The one known break is BARMM 2023: PSA's regional total includes the Special
# Geographic Area (63 ex-Cotabato barangays that joined BARMM in 2022) but
# publishes no province row for it, so it cannot be placed on the map.
region_of, cur = [], None
for d, n in zip(inc.depth, inc.name):
    if d == 2:
        cur = n
    region_of.append(cur)
inc_r = inc.assign(region=region_of)
kept = df.index[df.parent.notna()]
print("\nreconciliation vs PSA regional totals:")
for year in YEARS:
    mine = mag.loc[kept].groupby(inc_r.loc[kept].region)[year].sum()
    psa = mag[mag.depth == 2].assign(region=inc_r[inc.depth == 2].region).set_index("region")[year]
    gap = (mine - psa).dropna().round(2)
    off = gap[gap.abs() > 0.05]
    print(f"  {year}: " + ("all {} regions reconcile".format(len(psa)) if off.empty else
          "; ".join(f"{r} {v:+.2f}k" for r, v in off.items())))
out.to_csv(OUT, index=False)
print("wrote", OUT)

# --- name crosswalk, keyed on the VERBATIM Geolocation cell ------------------
# Everything positional or textual is resolved here, so a Tableau Prep flow can
# reproduce this file with a plain join and an aggregate — no regex, no
# dot-depth parsing, no dependence on row order (which Prep does not preserve).
cw = []
for raw, raw5, d, clean in zip(inc.raw, mag.raw, inc.depth, inc.name):
    par = parent.get(clean)
    if d < 4:
        role, why = "excluded", "region or national total; would double count"
    elif par is None:
        role = "excluded"
        why = ("NCR district row, carries no data" if clean.endswith("District")
               else "sub-breakdown of a province total already counted")
    elif clean in huc_rows:
        role, why = "huc", "folded into parent province"
    elif par == "NCR":
        role, why = "ncr_city", "NCR has no province-level equivalent"
    else:
        role = "province"
        why = "province remainder, HUC excluded by PSA" if WITHOUT.match(clean) else ""
    code, label = resolve(par) if par else ("", "")
    cw.append(dict(geolocation=raw, geolocation_5a=raw5, depth=d, role=role,
                   parent=par or "", adm2_psgc=code or "", adm2_en=label or "",
                   note=why))
cw = pd.DataFrame(cw)
assert cw.geolocation.is_unique, "Geolocation must be a usable join key"
# Table 5a spells 65 of the 142 rows differently from 1a -- NCR cities sit at
# four dots there instead of six, and the footnote markers differ. The Python
# gets away with it by relying on row alignment; Prep cannot, because it does
# not preserve row order. So carry BOTH verbatim keys and let Prep do two
# plain joins instead of re-implementing the footnote regex on its side.
assert cw.geolocation_5a.is_unique, "Table 5a Geolocation must be a usable join key"
assert cw[cw.role != "excluded"].adm2_psgc.ne("").all()
cw.to_csv(NAME_CW, index=False, encoding="utf-8")
print(f"wrote {NAME_CW}  ({cw.role.value_counts().to_dict()})")
