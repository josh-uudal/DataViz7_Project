# DPWH Infrastructure Allocation Analysis

Does DPWH infrastructure contract allocation flow toward the provinces with the
greatest need, or away from them, and has that pattern changed over time?

Undergraduate data visualization course project. Poverty incidence (PSA) is the
need indicator; ~248,000 DPWH contracts 2016–2025 are the spine.

## Layout

Set your folder up to look exactly like this. Two files are **not in the repo**
and two do not exist yet — both marked below.

```
datavis_project/
├── README.md
├── .gitignore
├── .gitattributes                         keeps git out of CSV line endings (load-bearing)
│
├── data/
│   ├── raw/                               source downloads. NEVER edit these.
│   │   ├── dpwh_transparency_data.parquet    24 MB   ← Drive, not in repo
│   │   ├── dpwh_transparency_data.csv        92 MB   ← Drive, not in repo
│   │   ├── PH_Adm2_ProvDists.csv             88 rows, PSGC codes + province names
│   │   ├── PH_Adm2_ProvDists.shp.zip         ← NOT YET DOWNLOADED, see below
│   │   ├── 1F3DF01A.csv                      PSA Table 1a, poverty incidence
│   │   └── 1F3DF05A.csv                      PSA Table 5a, magnitude of poor families
│   │
│   ├── reference/                         hand-built. NOT regenerable.
│   │   └── deo_manual_crosswalk.csv          53 rows, each with a `note` saying why
│   │
│   └── processed/                         script output. Safe to delete.
│       ├── deo_psgc_crosswalk.csv            220 DEO strings -> PSGC  (build_crosswalk.py)
│       ├── deo_psgc_crosswalk_prep.csv       the Tableau Prep version of the same thing
│       ├── poverty_by_province.csv           82 units x 3 years      (build_poverty.py)
│       └── psa_name_crosswalk.csv            142 rows, Prep's input for Flow B
│
├── scripts/
│   ├── build_crosswalk.py                 Flow A
│   ├── build_poverty.py                   Flow B
│   └── verify_prep_output.py              diffs Prep output against Python output
│
└── flows/
    └── FlowA.tfl                          Tableau Prep version of Flow A
```

Three rules that the folder names are trying to enforce:

1. **`data/raw/` is read-only.** Clean into new files; never edit a source in
   place. The contracts extract is a dated snapshot of data under active audit.
2. **`data/reference/` cannot be rebuilt.** `deo_manual_crosswalk.csv` is 53
   hand-coded District Engineering Office → PSGC mappings with the reasoning in
   a `note` column. Losing it means redoing the judgment calls. Never point a
   script or a Tableau Prep output at this folder.
3. **`data/processed/` is disposable.** Delete the whole folder and the two
   scripts rebuild it. If a file there is precious, it is in the wrong folder.

### Still to download

`data/raw/PH_Adm2_ProvDists.shp.zip` — the province geometry, needed for the
point-in-polygon join. Get it from the **web interface** of
[altcoder/philippines-psgc-shapefiles](https://github.com/altcoder/philippines-psgc-shapefiles);
do **not** `git clone` that repo, it uses git-lfs and pulls over 3 GB.

## Rebuild

```bash
python scripts/build_crosswalk.py      # -> data/processed/deo_psgc_crosswalk.csv
python scripts/build_poverty.py        # -> data/processed/poverty_by_province.csv
python scripts/verify_prep_output.py   # Prep output vs Python output; prints MATCH
```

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
