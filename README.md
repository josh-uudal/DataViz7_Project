# DPWH Infrastructure Allocation Analysis

Is DPWH infrastructure contract value allocated toward the Philippine provinces
with the greatest need? CS ELEC 3C (Data Analysis and Visualization) final
course project, aligned with SDG 9 and SDG 10.

248,220 DPWH contracts (2016–2025) are joined to PSA poverty statistics, PSGC
province boundaries and HDX population. Poverty incidence is the need
indicator. The main finding: poorer provinces receive less contract value per
km², while value per person barely changes with poverty, so allocation tracks
population rather than need.

## Links

| What | Where |
|---|---|
| Interactive dashboard (graded) | **[Tableau Public](https://public.tableau.com/app/profile/joshua.uriel.udal/viz/dpwh_allocation_presentation_2026-12-1/Forthepublic)** |
| Supplementary contract map | <https://dpwh-site-map.pages.dev/> (separate project) |
| Raw contracts extract | [Google Drive](https://drive.google.com/drive/folders/1-uXqOPcLLkkRWPgIwn9ItiZhAHLL-Pdy?usp=sharing) |
| Large processed datasets (`dpwh_processed_data.zip`) | [Google Drive](https://drive.google.com/drive/folders/1kb3onHK-K1XBhfsukhxwr45d6bAPmbIZ?usp=sharing); extract at the repo root |
| Packaged workbook (`.twbx`, opens with data included) | [Google Drive](https://drive.google.com/drive/folders/1kb3onHK-K1XBhfsukhxwr45d6bAPmbIZ?usp=sharing) |

## Layout

Files marked **cloud** are too large for the repo; get them from the links
above and put them at the path shown.

```
datavis_project/
├── README.md
├── requirements.txt
├── .gitignore
├── .gitattributes                         keeps git out of CSV line endings (load-bearing)
│
├── data/
│   ├── raw/                               source downloads. NEVER edit these.
│   │   ├── dpwh_transparency_data.csv        92 MB   <- cloud (Drive)
│   │   ├── dpwh_transparency_data.parquet    24 MB   <- cloud (Drive)
│   │   ├── PH_Adm2_ProvDists.shp.zip        301 MB   <- download, see below
│   │   ├── PH_Adm2_ProvDists.csv             PSGC codes + province names, land area
│   │   ├── 1F3DF01A.csv                      PSA Table 1a, poverty incidence
│   │   ├── 1F3DF05A.csv                      PSA Table 5a, magnitude of poor families
│   │   └── phl_admpop_adm2_2022..2025_v2.csv HDX population, one file per year
│   │
│   ├── reference/                         hand-built. NOT regenerable.
│   │   ├── deo_manual_crosswalk.csv          53 office -> province mappings, each with a note
│   │   └── category_fallback_map.csv         17 old category spellings -> clean category
│   │
│   └── processed/                         script output. Safe to delete and rebuild.
│       ├── deo_psgc_crosswalk.csv            220 DEO strings -> PSGC
│       ├── deo_psgc_crosswalk_prep.csv       Tableau Prep version, for diffing
│       ├── psa_name_crosswalk.csv            142 rows, Prep's input for the poverty flow
│       ├── poverty_by_province.csv           82 units x 3 years
│       ├── population_by_province.csv        82 units x 4 years
│       ├── contracts_geocoded.csv            248,220 contracts -> province
│       ├── province_year.csv                 THE ANALYSIS TABLE: 82 x 11 = 902 rows
│       ├── province_year_prep.csv            Prep version, for diffing
│       ├── provinces_simplified_shp/         1.3 MB display geometry for Tableau
│       ├── contract_attributes.csv           Flow D, 248,220 x 16          <- cloud
│       ├── contract_attributes_prep.csv      Prep version (dashboard uses) <- cloud
│       ├── contractor_lookup.csv             Flow D, 6,558 firms           <- cloud
│       ├── contractor_lookup_prep.csv        Prep version (dashboard uses) <- cloud
│       ├── contract_contractor.csv           Flow D, 253,310 contract-firm pairs <- cloud
│       ├── contract_contractor_prep.csv      Prep version (dashboard uses) <- cloud
│       ├── province_corr_long.csv            correlation matrix, long form <- cloud
│       ├── contracts_sas.csv                 SAS Viya import, 20 cols      <- cloud
│       ├── contracts_sas_lite.csv            SAS Viya import, 9 cols       <- cloud
│       └── provinces_dissolved.gpkg          202 MB, rebuilt locally, never shared
│
├── scripts/
│   ├── build_crosswalk.py                 Flow A: DEO names -> PSGC codes
│   ├── build_poverty.py                   PSA tables -> need, cities folded into provinces
│   ├── build_population.py                HDX population -> denominators
│   ├── build_geocoded_contracts.py        point-in-polygon + crosswalk fallback
│   ├── build_analysis_table.py            Flow B: joins everything into province_year.csv
│   ├── simplify_provinces.py              202 MB geometry -> 1.3 MB for display
│   ├── build_contract_attributes.py       Flow D: category, contractors, sites, delivery state
│   ├── build_correlation_long.py          correlation matrix with sign and value
│   ├── build_sas_export.py                flat contract table SAS Viya can import
│   ├── contract_level.sas                 SAS Studio code route for the EDA charts
│   ├── verify_prep_output.py              diffs Prep output against Python output
│   ├── make_cleaning_pdf.py               builds docs/flow_ab_data_cleaning.pdf
│   └── make_summary_pdf.py                builds docs/project_summary.pdf
│
├── flows/                                 Tableau Prep versions of the pipeline
│   ├── FlowA.tfl                          DEO crosswalk
│   ├── FlowB.tfl                          analysis join
│   └── FlowD.tfl                          contract attributes
│
└── dashboard/
    ├── dpwh_allocation_presentation.twb   the dashboard workbook (published to Tableau Public)
    └── dpwh_allocation.twb                working sheets the dashboards are built from
```

Three rules the folder names enforce:

1. **`data/raw/` is read-only.** Clean into new files; never edit a source in
   place. The contracts extract is a dated snapshot of data under active audit.
2. **`data/reference/` cannot be rebuilt.** `deo_manual_crosswalk.csv` holds 53
   hand-coded office-to-province mappings with the reasoning in a `note`
   column. Never point a script or a Tableau Prep output at this folder.
3. **`data/processed/` is disposable.** Delete it and the scripts below
   rebuild it.

## Setup

1. Clone the repo.
2. Install Python 3.10+ and the packages:
   ```bash
   pip install -r requirements.txt
   ```
3. Download the contracts extract (both `.csv` and `.parquet`) from the Drive
   link and put them in `data/raw/`.
4. Download **`PH_Adm2_ProvDists.shp.zip`** (301 MB) from the web interface of
   [altcoder/philippines-psgc-shapefiles](https://github.com/altcoder/philippines-psgc-shapefiles)
   into `data/raw/`. Do **not** `git clone` that repo: it uses git-lfs and
   pulls over 3 GB. The zip holds two shapefiles; the scripts pick the right
   one by name.
5. Either rebuild `data/processed/` (next section) or download
   `dpwh_processed_data.zip` from the Drive link and extract it at the repo
   root. Its paths start at `data/processed/`, so every file lands in place.

## Rebuild

Everything in `data/processed/` regenerates from `data/raw/` in this order:

```bash
python scripts/build_crosswalk.py           # -> deo_psgc_crosswalk.csv
python scripts/build_poverty.py             # -> poverty_by_province.csv, psa_name_crosswalk.csv
python scripts/build_population.py          # -> population_by_province.csv
python scripts/build_geocoded_contracts.py  # -> contracts_geocoded.csv   (~2 min)
python scripts/build_analysis_table.py      # -> province_year.csv
python scripts/simplify_provinces.py        # -> provinces_simplified_shp/
python scripts/build_contract_attributes.py # -> contract_attributes, contractor_lookup, contract_contractor
python scripts/build_correlation_long.py    # -> province_corr_long.csv
python scripts/build_sas_export.py          # -> contracts_sas.csv, contracts_sas_lite.csv
```

Order matters: each script reads the outputs of the ones before it. Every
script checks its row counts, so a broken step stops the chain instead of
writing a wrong file.

The `*_prep.csv` files come from the Tableau Prep flows, not the scripts. To
check the Prep and Python versions agree:

```bash
python scripts/verify_prep_output.py        # all five comparisons; each must print MATCH
python scripts/verify_prep_output.py attributes firms pairs   # just Flow D
```

## Why two pipelines

Flows A, B and D are each built twice, once in Python and once in Tableau
Prep, and `verify_prep_output.py` diffs them field by field. Prep shows the
cleaning steps visually; Python makes them reviewable and repeatable. The
Python matcher is deliberately exact-string only, with every exception listed
in the manual crosswalk, so Prep can mirror it exactly.

## Opening the Tableau files

**Quickest way to look at the dashboards:** open the Tableau Public link, or
download the packaged workbook (`.twbx`) from the Links table. The `.twbx`
carries its own data extracts and opens on any machine with no setup.

The `.twb` in `dashboard/` is the same workbook without data, kept in the repo
because it is plain text and diffs. **Flows and workbooks store absolute file
paths**, so on a new machine Tableau will report missing data the first time.
Nothing is broken.

- **Flows** (`.tfl`): open in Prep Builder, click each input step, and point
  it at your copy of the file under `data/`.
- **Workbooks** (`.twb`): when Tableau asks to locate a data source, point it
  at the matching file in `data/processed/` (or `data/raw/` for the contracts
  CSV). Keeping the folder structure intact lets Tableau resolve most paths on
  its own.

Save workbooks as **`.twb`**, never `.twbx`: the packaged format embeds the
data and is too large for the repo.

## Data sources

| What | Source | Licence |
|---|---|---|
| DPWH contracts | [BetterGov.ph Open Data Portal](https://data.bettergov.ph/datasets/19), scraped from the DPWH Transparency Portal | CC0 1.0 |
| Poverty incidence and magnitude | PSA OpenSTAT, Tables 1a and 5a | CC BY 4.0 |
| Province boundaries and PSGC codes | [altcoder/philippines-psgc-shapefiles](https://github.com/altcoder/philippines-psgc-shapefiles) | — |
| Population | [HDX COD-PS](https://data.humdata.org/dataset/cod-ps-phl) (OCHA, from PSA census data) | CC BY |
| Office -> province crosswalk | hand-built by the team | — |

## Limitations

- Contract value is money **committed**, not paid: the `amountPaid` column is
  zero in all 248,220 rows.
- Contract end dates are contractual deadlines, not observed completion dates.
- The contracts file is a third-party extraction, not an official download.
- 2024–2025 data is incomplete; poverty data exists only for 2018, 2021 and
  2023.
- BARMM provinces have no DPWH district office, so they are excluded from the
  statistics and shown greyed out on maps.
- Results show relationships, not causes.

## Related work

Two civic-tech projects use the same data and are cited rather than duplicated:
[csiiiv/dpwh-contracts-dashboard](https://github.com/csiiiv/dpwh-contracts-dashboard)
(record explorer) and [philgeps.bettergov.ph](https://philgeps.bettergov.ph)
(PHILGEPS awards). Neither joins province-level geography to poverty, which is
where this project puts its weight.
