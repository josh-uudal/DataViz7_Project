# DPWH Infrastructure Allocation Analysis

Does DPWH infrastructure contract allocation flow toward the provinces with the
greatest need, or away from them, and has that pattern changed over time?

Undergraduate data visualization course project. Poverty incidence (PSA) is the
need indicator; ~248,000 DPWH contracts 2016–2025 are the spine.

## Layout

Set your folder up to look like this. Four files are **not in the repo** because
they are too large — all marked below.

```
datavis_project/
├── README.md
├── .gitignore
├── .gitattributes                         keeps git out of CSV line endings (load-bearing)
│
├── data/
│   ├── raw/                               source downloads. NEVER edit these.
│   │   ├── dpwh_transparency_data.csv        92 MB   <- Drive, not in repo
│   │   ├── dpwh_transparency_data.parquet    24 MB   <- Drive, not in repo
│   │   ├── PH_Adm2_ProvDists.shp.zip        301 MB   <- download, not in repo
│   │   ├── PH_Adm2_ProvDists.csv             88 rows, PSGC codes + province names
│   │   ├── 1F3DF01A.csv                      PSA Table 1a, poverty incidence
│   │   ├── 1F3DF05A.csv                      PSA Table 5a, magnitude of poor families
│   │   └── phl_admpop_adm2_2022..2025_v2.csv HDX population, one file per year
│   │
│   ├── reference/                         hand-built. NOT regenerable.
│   │   └── deo_manual_crosswalk.csv          53 rows, each with a note saying why
│   │
│   └── processed/                         script output. Safe to delete.
│       ├── deo_psgc_crosswalk.csv            220 DEO strings -> PSGC
│       ├── deo_psgc_crosswalk_prep.csv       the Tableau Prep version, for diffing
│       ├── psa_name_crosswalk.csv            142 rows, Prep's input for the poverty flow
│       ├── poverty_by_province.csv           82 units x 3 years
│       ├── population_by_province.csv        82 units x 4 years
│       ├── contracts_geocoded.csv            248,220 contracts -> province
│       ├── province_year.csv                 THE ANALYSIS TABLE - 82 x 11 = 902 rows
│       ├── province_year_prep.csv            the Prep version, for diffing
│       ├── provinces_simplified_shp/         1.3 MB display geometry for Tableau
│       ├── provinces_dissolved.gpkg          202 MB  <- rebuilt locally, not in repo
│       └── provinces_simplified.geojson      same as the .shp  <- not in repo
│
├── scripts/
│   ├── build_crosswalk.py                 DEO names -> PSGC codes
│   ├── build_poverty.py                   PSA tables -> need, HUCs folded
│   ├── build_population.py                HDX projections -> denominators
│   ├── build_geocoded_contracts.py        point-in-polygon + crosswalk fallback
│   ├── build_analysis_table.py            joins everything into province_year.csv
│   ├── simplify_provinces.py              202 MB geometry -> 1.3 MB for display
│   └── verify_prep_output.py              diffs Prep output against Python output
│
├── flows/
│   ├── FlowA.tfl                          Prep version of the DEO crosswalk
│   └── FlowB.tfl                          Prep version of the analysis join
│
└── dashboard/
    └── dpwh_allocation.twb                the workbook - save it here, not .twbx
```

Three rules the folder names exist to enforce:

1. **`data/raw/` is read-only.** Clean into new files; never edit a source in
   place. The contracts extract is a dated snapshot of data under active audit.
2. **`data/reference/` cannot be rebuilt.** `deo_manual_crosswalk.csv` is 53
   hand-coded District Engineering Office to PSGC mappings with the reasoning in
   a `note` column. Losing it means redoing the judgment calls. Never point a
   script or a Tableau Prep output at this folder.
3. **`data/processed/` is disposable.** Delete the whole folder and the scripts
   below rebuild it. If a file there is precious, it is in the wrong folder.

### The two downloads a fresh clone needs

Neither is in the repo — both are too large.

1. **`PH_Adm2_ProvDists.shp.zip`** (301 MB) — province geometry, needed for the
   point-in-polygon join. Get it from the **web interface** of
   [altcoder/philippines-psgc-shapefiles](https://github.com/altcoder/philippines-psgc-shapefiles).
   Do **not** `git clone` that repo; it uses git-lfs and pulls over 3 GB.
   The zip holds two shapefiles — the scripts name the right layer explicitly.
2. **The contracts extract** — see below.

## Rebuild

Everything in `data/processed/` regenerates from `data/raw/` in this order:

```bash
python scripts/build_crosswalk.py           # -> deo_psgc_crosswalk.csv
python scripts/build_poverty.py             # -> poverty_by_province.csv
python scripts/build_population.py          # -> population_by_province.csv
python scripts/build_geocoded_contracts.py  # -> contracts_geocoded.csv   (~2 min)
python scripts/build_analysis_table.py      # -> province_year.csv
python scripts/simplify_provinces.py        # -> display geometry
python scripts/verify_prep_output.py        # Prep vs Python; prints MATCH
```

Order matters: `build_analysis_table.py` consumes the output of the three
before it, and every script asserts its row counts, so a broken step stops the
chain rather than writing a wrong file.

Requires `pandas` and `pyarrow`.

## Getting the contracts file

`data/raw/dpwh_transparency_data.{csv,parquet}` is ~119 MB across the two
formats and is **not in the repo** — ask the team for the Google Drive link and
drop both files into `data/raw/`. The scripts read the Parquet; Tableau Prep
reads the CSV. Every other raw input is small and committed, so the pipeline is
readable without it.

[Google Drive Link Here](https://drive.google.com/drive/folders/1-uXqOPcLLkkRWPgIwn9ItiZhAHLL-Pdy?usp=sharing)

## Why two pipelines

Flow A (the DEO crosswalk) is built twice — once in Python, once in Tableau
Prep — and `verify_prep_output.py` diffs them field by field. The Python matcher
is deliberately exact-string only, with every exception listed in the manual
crosswalk, so Prep can mirror it exactly. Adding fuzzy matching to one without
the other makes them diverge silently.

## Opening the Tableau files

**Both the flows and the workbook store absolute input paths**, so the first
time you open them on your machine Tableau will report missing data. This is
normal — nothing is broken.

- **Flows** (`.tfl`): open in Prep Builder, click each input step, and re-point
  it to your copy of the file under `data/`. FlowA needs the contracts CSV,
  `PH_Adm2_ProvDists.csv` and `deo_manual_crosswalk.csv`; FlowB needs
  `contracts_geocoded.csv`, `poverty_by_province.csv`, `PH_Adm2_ProvDists.csv`
  and the contracts CSV.
- **Workbook** (`.twb`): if Tableau prompts to locate a data source, point it at
  the matching file in `data/processed/`. Keeping the repo folder structure
  intact gives Tableau the best chance of resolving the paths on its own.

Save the workbook as **`.twb`**, never `.twbx`. The packaged format embeds the
data extract — with a 92 MB source CSV that produces a file too large for the
repo. `.twbx` is gitignored for this reason.

## Data sources

| What | Source | Licence |
|---|---|---|
| DPWH contracts | third-party extraction of the DPWH transparency portal | see limitations |
| Province geometry / PSGC codes | [altcoder/philippines-psgc-shapefiles](https://github.com/altcoder/philippines-psgc-shapefiles) | — |
| Poverty incidence & magnitude | PSA OpenSTAT Tables 1a and 5a | CC BY 4.0 |

The contracts file is **not an official download** and its `amountPaid` column is
empty in all 248,220 rows, so nothing here supports a disbursement claim.
Figures are money committed, not disbursed.

## Related work

Two civic-tech projects use the same data and are cited rather than duplicated:
[csiiiv/dpwh-contracts-dashboard](https://github.com/csiiiv/dpwh-contracts-dashboard)
(record explorer) and [philgeps.bettergov.ph](https://philgeps.bettergov.ph)
(PHILGEPS awards). Neither joins province-level geography to poverty, which is
where this project puts its weight.
