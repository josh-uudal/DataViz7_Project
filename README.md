# DPWH Infrastructure Allocation Analysis

Does DPWH infrastructure contract allocation flow toward the provinces with the
greatest need, or away from them, and has that pattern changed over time?

Undergraduate data visualization course project. Poverty incidence (PSA) is the
need indicator; ~248,000 DPWH contracts 2016–2025 are the spine.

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

`data/raw/PH_Adm2_ProvDists.shp.zip` — I did not download this for now because I don't think
we need it for now

## Rebuild

```bash
python scripts/build_crosswalk.py      # -> data/processed/deo_psgc_crosswalk.csv
python scripts/build_poverty.py        # -> data/processed/poverty_by_province.csv
python scripts/verify_prep_output.py   # Prep output vs Python output; prints MATCH
```

Requires `pandas` and `pyarrow`.

## Joining money to need

Two more scripts turn the pieces above into one analysis table. Run in order:

1. `python scripts/build_dpwh.py`
   - reads the contracts CSV + `deo_psgc_crosswalk.csv`
   - checks every DEO string has a province code
   - keeps only infraYear `2018 / 2021 / 2023` (the years PSA has poverty for)
   - sums budget and contract count per province per year
   - writes `data/processed/contracts_by_province.csv`

2. `python scripts/build_analysis.py`
   - joins `contracts_by_province.csv` to `poverty_by_province.csv` on province code + year
   - adds `value_per_poor_family` (pesos committed / poor family)
   - writes `data/processed/money_vs_need.csv` — one row per province per year, the file the charts sit on

### What the final table leaves out

- **Contracts with no province.** Some contracts belong to national offices
  (Bureau of Construction, the Management Clusters) or region-wide offices
  ("Region I"), not to a single province. They can't be placed on the map, so
  the rollup drops them: ~9% of contracts, ~32% of the pesos. Meaning, the province map
  only covers about two-thirds of the money unfortunately.

- **BARMM provinces.** Lanao del Sur, Maguindanao, Sulu, and Tawi-Tawi get their
  roads from the Bangsamoro regional government, not national DPWH, so they have
  almost no contracts in this data. They have poverty numbers but no money
  numbers, so the join drops them. They're among the poorest provinces, so the
  analysis really covers "DPWH-funded provinces only". Not sure what we can do here

Let me know your thoughts on this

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
