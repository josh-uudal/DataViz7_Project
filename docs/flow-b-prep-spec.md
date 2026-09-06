# Flow B in Tableau Prep — build spec

Builds `poverty_by_province.csv` from the two PSA tables **entirely in Tableau
Prep**. No Python artifact is an input. `scripts/build_poverty.py` is the
independent checker, not a prerequisite.

**Inputs** — all raw or hand-built:

| File | Folder | Role |
|---|---|---|
| `1F3DF01A.csv` | `data/raw/` | PSA Table 1a, poverty incidence (%) |
| `1F3DF05A.csv` | `data/raw/` | PSA Table 5a, magnitude of poor families ('000) |
| `PH_Adm2_ProvDists.csv` | `data/raw/` | PSGC codes and province names |
| `psa_manual_fixes.csv` | `data/reference/` | 8 hand-coded exceptions |

**Output:** `data/processed/poverty_by_province_prep.csv`

Verified before writing: this design reproduces `poverty_by_province.csv`
exactly — 246 rows, every column matching to zero difference.

---

## What the flow has to figure out

The PSA tables are a printed report saved as CSV. There are no codes, no keys,
and the hierarchy is encoded as leading dots:

```
PHILIPPINES r1, 1/, 2/, 3/                    depth 0   national
..National Capital Region (NCR) 1/, 2/, a/    depth 2   region
....1st District                              depth 4   NCR district (no data)
......City of Manila a/, b/, c/               depth 6   NCR city
....Leyte (w/o the City of Tacloban) 1/       depth 4   province remainder
....City of Tacloban a/, b/                   depth 4   HUC
```

Five problems, and how Prep solves each without Python:

| Problem | Solution |
|---|---|
| Footnote markers (`1/`, `a/`, `r1`, `*`) glued to names | `REGEXP_REPLACE` |
| Depth is leading dots | `LEN(REGEXP_EXTRACT(…,'^(\.*)'))` |
| The two tables spell the same row differently | Join on the **cleaned** name — 142/142, unique |
| Which rows are HUCs, and whose | PSA says so itself in `(w/o the City of X)`; parse it and self-join |
| Which depth-6 rows to keep | **The only order-dependent call** — 2 rows named in `psa_manual_fixes.csv` |

That last one is worth understanding. There are 19 rows at depth 6: 17 NCR
cities, which are real data because their depth-4 ancestors are all `..`, and
`Maguindanao del Norte` / `Maguindanao del Sur`, which are a 2023-only
sub-breakdown of a `Maguindanao` row that already carries the full total.
Telling them apart means asking "is my ancestor populated?", which needs the
*previous row* — the one thing Prep cannot see. So those two are named
explicitly in the reference file, and everything else at depth 6 is an NCR city
by elimination.

## The arithmetic

Incidence is the **share** of families who are poor; Table 5a gives the
**count** of poor families. So:

```
families = poor / (incidence / 100)
```

Folding an HUC back into its province is then `sum(poor) / sum(families)` — a
correctly population-weighted mean computed from these two files alone. No
census, no external population data.

## Target output

| | |
|---|---|
| Columns | `adm2_psgc, adm2_en, year, poverty_incidence, poor_families_000, total_families_000, source_rows, huc_share_of_families, reduced_interpretability` |
| Rows | 246 (82 units × 3 years) |
| `source_rows > 1` | 54 |
| `reduced_interpretability = True` | 24 |

## Graph

```
[I1] 1F3DF01A ─►[A1] clean ─┬─────────────────────────►[M1] join ─►[M2] exclude
                            │                              ▲         │
                            └►[H1..H6] HUC map ──┐          │       [M3] depth
                                                 │      [A2] clean    │
[I2] 1F3DF05A ───────────────────────────────────┼─────────┘        [M4] join HUC map
                                                 │                    │
[I4] psa_manual_fixes ───────────────────────────┘                  [M5] classify
                                                                      │
[I3] PH_Adm2_ProvDists ──────────────────────────────►[M6..M8] resolve codes
                                                                      │
                                            [P1]◄─── pivot ───►[P2]   │
                                                      │               │
                                                   [M9] join name+year
                                                      │
                                          [M10] numbers + families
                                                │            │
                                     [G1] aggregate      [G2] HUC only
                                                └──►[M11] join◄┘
                                                      │
                                                 [F1] final ─►[Output]
```

---

# Inputs

## I1 — Table 1a

**Connect To Data → Text file →** `data/raw/1F3DF01A.csv`

| Setting | Value |
|---|---|
| Field separator | **Semicolon** `;` |
| Text qualifier | Double quote `"` |
| Character set | **windows-1252** — and identical on I1 and I2 |
| Generate field names automatically | **On** |

- **Character set matters, and I1 and I2 must use the SAME one.** Both files are
  cp1252. Each contains two `0xF1` bytes — the ñ in `City of Las Piñas` and
  `City of Parañaque`, both NCR cities. M1 joins Table 1a to Table 5a **on the
  cleaned name**, so if the two inputs are read with different charsets those
  two names disagree and the rows are silently dropped: NCR loses 2 of its 17
  source rows and its poverty figures come out wrong, while all 246 output rows
  and every other province still look perfect.
- **Prep may not list `windows-1252` under that name.** In this build it appears
  as **`ibm-5348_P100-1997`** — IBM's CCSID 5348 alias for the same encoding.
  `ISO-8859-1` is equally correct for these files (the encodings differ only in
  bytes `0x80`–`0x9F`, and neither table contains one). What is *not* optional
  is that both inputs agree.
- **Never leave either input on UTF-8.** A lone `0xF1` is invalid UTF-8, and a
  mismatch here is the failure mode above.

- **Generate field names automatically** because row 1 is a title, row 2 is
  blank and row 3 is the real header. Prep has no "skip rows" option, so let it
  call the columns `F1…F4` and treat everything as data — the junk rows fall
  out at A1 when the cleaned name doesn't match anything.

**Checkpoint:** 145 rows (142 data + 3 junk), 4 fields.

## I2 — Table 5a

Same four settings. **This file has 16 columns.** Only `F1` and the three
`Estimate ('000)` columns matter; the rest are coefficients of variation,
standard errors and confidence intervals.

**Uncheck `F5` through `F16`.**

**Checkpoint:** 145 rows, 4 fields kept.

## I3 — Provinces

`data/raw/PH_Adm2_ProvDists.csv`

- **Set `adm2_psgc` to String.** Prep types it as a number and eats the leading
  zero on all 47 Region I–IX codes.
- Filter `[geo_level] = 'Prov'`, then remove `geo_level`.

**Checkpoint:** 82 rows.

## I4 — Manual fixes

`data/reference/psa_manual_fixes.csv` — 8 rows, UTF-8.

Hand-built and unregenerable. Read it; never point an output near it.

| `kind` | Rows | Used at |
|---|---|---|
| `exclude` | 2 | M2 |
| `huc_parent` | 2 | H6 |
| `name_fix` | 2 | M6 |
| `unit_code` | 2 | M8 |

---

# Cleaning the two tables

## A1 — Clean Table 1a

Rename `F1` → `geolocation`, `F2` → `2018`, `F3` → `2021`, `F4` → `2023`.
Leave everything **String** — the year columns hold `..` and `-`, and an early
type change would let Prep coerce them silently.

**`depth`**
```
LEN(REGEXP_EXTRACT([geolocation], '^(\.*)'))
```

**`name_raw`** — strip leading dots, then footnote markers
```
TRIM(REGEXP_REPLACE(
     REGEXP_REPLACE([geolocation], '^\.*', ''),
     '(\s*,?\s*(\*+|r\d+|[0-9a-z]{1,2}/))+\s*$', ''))
```

**`name`** — repair one PSA typo
```
IF (LEN([name_raw]) - LEN(REPLACE([name_raw], '(', ''))) >
   (LEN([name_raw]) - LEN(REPLACE([name_raw], ')', '')))
THEN [name_raw] + ')'
ELSE [name_raw]
END
```
Table 5a writes `Palawan (w/o the City of Puerto Princesa` with no closing
bracket. Counting brackets and appending one is cheaper than special-casing the
row, and it is the same repair the Python makes.

**Checkpoint:** 145 rows. `name` is blank on the 3 junk rows.

## A2 — Clean Table 5a

Identical: rename `F1` → `geolocation`, `F2`–`F4` → the three years, and build
`name_raw` and `name` with the **same two expressions**. `depth` is not needed
here.

**Checkpoint:** 145 rows.

---

# Building the HUC map

PSA states every HUC pairing itself, in the parent's own name:
`Leyte (w/o the City of Tacloban)` means Tacloban is an HUC of Leyte. This
branch turns 15 such rows into a lookup of 19 cities.

Branch off **A1**.

## H1 — Keep only the "(w/o …)" rows

```
REGEXP_MATCH([name], '\(w/o the (City|Cities) of ')
```

**Checkpoint:** 15 rows.

## H2 — Extract stem and city list

**`stem`** — the province without its parenthetical
```
TRIM(REGEXP_EXTRACT([name], '^(.*?)\s*\(w/o the (?:City|Cities) of'))
```

**`city_list`**
```
REGEXP_EXTRACT([name], '\(w/o the (?:City|Cities) of (.*)\)$')
```

## H3 — Normalise the separators

PSA separates multiple cities three different ways — a comma, the word `and`,
or a run of two spaces (`Cebu  Lapu-Lapu and Mandaue`). Prep's Custom Split
takes one delimiter, so unify them first.

**`city_list_pipe`**
```
REGEXP_REPLACE([city_list], ',|\s+and\s+|\s{2,}', '|')
```

## H4 — Split, then pivot to rows

- Right-click `city_list_pipe` → **Split Values → Custom Split**, delimiter
  `|`, split off **3** columns. Three is enough: no row names more than three
  cities.
- Add a **Pivot** step, **Columns to Rows**, pivoting the three split columns.
  Rename the value field to **`city`**; the names field can be discarded.
- Filter out the empties: `LEN(TRIM([city])) > 0`

**Checkpoint:** 17 rows.

## H5 — Normalise the city key

PSA writes the same city differently in the parenthetical and in its own row —
`Gen. Santos` vs `General Santos`, `City of Lapu-Lapu (Opon)` vs
`City of Lapu-Lapu`. Both sides of the eventual join must be normalised the
same way.

**`city_key`**
```
TRIM(REGEXP_REPLACE(
     REGEXP_REPLACE(
       REPLACE(LOWER(REGEXP_REPLACE([city], '\s*\([^)]*\)\s*$', '')), 'gen.', 'general'),
       '^city of\s+', ''),
     '\s+', ' '))
```

Reading outward: drop a trailing alias in brackets, lowercase, expand `gen.`,
drop a leading `city of`, collapse runs of spaces.

Keep only `city_key` and `stem`.

## H6 — Union in the two manual pairings

Two HUC-equivalent cities have no `(w/o …)` row anywhere, so PSA never states
their parent. Add a **Union** step joining this branch to **I4** filtered to
`[kind] = 'huc_parent'`, mapping `key` → `city_key` and `value` → `stem`.

Apply the same `city_key` normalisation to `key` before the union — the file
stores `Isabela City`, the branch produces lowercase keys.

**Checkpoint:** 19 rows, 19 distinct `city_key` values.

---

# The main branch

## M1 — Join 1a to 5a

| | |
|---|---|
| Type | **Inner** |
| Condition | `name` = `name` |

This is the step that replaces the old Python-generated crosswalk. After
cleaning, the two tables agree on all 142 names and each is unique, so a plain
inner join aligns them — and discards the 3 junk rows for free.

Rename the year fields to keep the sides apart: `2018_inc`, `2021_inc`,
`2023_inc` from 1a and `2018_mag`, `2021_mag`, `2023_mag` from 5a.

**Checkpoint:** 142 rows. Anything less means the cleaning expressions differ
between A1 and A2 — they must be character-identical.

## M2 — Drop the excluded rows

Left join to **I4** filtered to `[kind] = 'exclude'`, on `name` = `key`, then
keep only rows where the join found nothing:
```
ISNULL([key])
```

**Checkpoint:** 140 rows.

## M3 — Keep depths 4 and 6

```
[depth] = 4 OR [depth] = 6
```
Drops the national total and the 18 regional totals, which would double count.

**Checkpoint:** 121 rows.

## M4 — Join the HUC map

**`name_key`** — the same normalisation as H5, applied to `name`:
```
TRIM(REGEXP_REPLACE(
     REGEXP_REPLACE(
       REPLACE(LOWER(REGEXP_REPLACE([name], '\s*\([^)]*\)\s*$', '')), 'gen.', 'general'),
       '^city of\s+', ''),
     '\s+', ' '))
```

Then **Left** join to **H6** on `name_key` = `city_key`, bringing in `stem`.

**Checkpoint:** 121 rows.

## M5 — Classify

**`is_without`**
```
REGEXP_MATCH([name], '\(w/o the (City|Cities) of ')
```

**`role`**
```
IF [depth] = 6 THEN 'ncr_city'
ELSEIF [is_without] THEN 'province'
ELSEIF NOT ISNULL([stem]) THEN 'huc'
ELSEIF ENDSWITH([name], 'District') THEN 'excluded'
ELSE 'province'
END
```

**`parent`**
```
IF [depth] = 6 THEN 'NCR'
ELSEIF [is_without] THEN TRIM(REGEXP_EXTRACT([name], '^(.*?)\s*\(w/o the (?:City|Cities) of'))
ELSEIF NOT ISNULL([stem]) THEN [stem]
ELSE [name]
END
```

> **The order of these branches is load-bearing.** `is_without` must be tested
> **before** `stem`. For Iloilo and Cebu the HUC shares its province's name, so
> `Iloilo (w/o the City of Iloilo)` normalises to `iloilo` — the same key as
> the city — and would be misread as an HUC of itself. Testing `is_without`
> first makes the province-remainder row win.

Then filter:
```
[role] != 'excluded'
```
This removes the 4 NCR district rows, which carry no data anyway.

**Checkpoint:** 117 rows — 81 `province`, 19 `huc`, 17 `ncr_city`.

## M6 — Apply the name fixes

Left join to **I4** filtered to `[kind] = 'name_fix'`, on `parent` = `key`.

**`parent_fixed`**
```
IFNULL([value], [parent])
```

PSA writes `Mt. Province` and `Tawi-tawi`; the shapefile writes
`Mountain Province` and `Tawi-Tawi`. Without this, two provinces fail to
resolve.

## M7 — Look up the PSGC code

Left join to **I3** on `parent_fixed` = `adm2_en`.

## M8 — Apply the unit codes

Left join to **I4** filtered to `[kind] = 'unit_code'`, on `parent_fixed` =
`key`. Then:

**`adm2_psgc`**
```
IF NOT ISNULL([adm2_psgc_fix]) THEN [adm2_psgc_fix]
ELSE RIGHT('0000000000' + [adm2_psgc_prov], 10)
END
```

**`adm2_en`**
```
IFNULL([value_unit], [parent_fixed])
```

Two units resolve here rather than through the shapefile. **NCR** is not a
province at all — the shapefile carries it as four districts — and its 17 city
rows fold into one unit. **Maguindanao** is in the shapefile as the 2022
split, but PSA reports it undivided for all three years and DPWH does not split
it either, so the analysis unit is the merged province.

`RIGHT('0000000000' + code, 10)` is a zero-pad: 47 of the shapefile's codes are
9 characters and need their leading zero back.

**Checkpoint:** 117 rows, every `adm2_psgc` non-null and 10 characters. If any
row has a null code, a `parent_fixed` matched neither the shapefile nor the
fixes file — that is a real error, not a warning.

---

# Reshape and aggregate

## P1 — Pivot Table 1a's years

Branch from M8. **Pivot → Columns to Rows** on `2018_inc`, `2021_inc`,
`2023_inc`. Rename `Pivot1 Names` → `year_raw`, `Pivot1 Values` → `incidence`.

**`year`**
```
LEFT([year_raw], 4)
```

**Checkpoint:** 351 rows (117 × 3).

## P2 — Pivot Table 5a's years

Same, on `2018_mag`, `2021_mag`, `2023_mag` → `year_raw`, `poor`, and the same
`year` calculation.

**Checkpoint:** 351 rows.

## M9 — Join the two long tables

| | |
|---|---|
| Type | **Inner** |
| Condition 1 | `name` = `name` |
| Condition 2 | `year` = `year` |

**Both conditions.** On `name` alone you get a 3× cross product — 1,053 rows
and every figure inflated.

**Checkpoint:** 351 rows.

## M10 — Numbers, then families

**`incidence_n`**
```
IF [incidence] = '..' OR [incidence] = '-' OR [incidence] = '' THEN NULL
ELSE FLOAT([incidence]) END
```

**`poor_n`**
```
IF [poor] = '..' OR [poor] = '-' OR [poor] = '' THEN NULL
ELSE FLOAT([poor]) END
```

PSA writes `..` for "not available" and `-` for "no observation". Converting
them explicitly beats letting Prep coerce, because a silent coercion is a
divergence you would never see.

Filter:
```
NOT ISNULL([incidence_n]) AND NOT ISNULL([poor_n]) AND [incidence_n] > 0
```

**`families`**
```
[poor_n] / ([incidence_n] / 100)
```

**`row_flag`** = `1`, type Number — so the next step can count rows null-safely.

**Checkpoint:** 349 rows. Exactly two drop: `City of San Juan` for 2021 and
2023, which PSA publishes as `-`. More than two means the null handling is
catching something it shouldn't.

## G1 — Aggregate by unit and year

| Grouped | Aggregated |
|---|---|
| `adm2_psgc` | `poor_n` → **SUM** → `poor_sum` |
| `adm2_en` | `families` → **SUM** → `fam_sum` |
| `year` | `row_flag` → **SUM** → `source_rows` |

**Checkpoint:** 246 rows.

## G2 — Aggregate the HUC families

Branch from **M10** again — a second Aggregate on the same input, not
downstream of G1.

Filter first:
```
[role] = 'huc'
```

`huc` only. The 17 `ncr_city` rows are not HUCs folded into a province — they
*constitute* the NCR unit — and counting them here would put NCR's HUC share
at 100%.

| Grouped | Aggregated |
|---|---|
| `adm2_psgc` | `families` → **SUM** → `huc_fam` |
| `year` | |

**Checkpoint:** 51 rows — 19 HUC rows collapse into 17 parent provinces, × 3
years. Not to be confused with the 54 rows that end up with `source_rows > 1`,
which is 18 units because NCR is also built from multiple source rows.

## M11 — Join the HUC share back

| | |
|---|---|
| Type | **Left** (G1 on the left) |
| Condition 1 | `adm2_psgc` = `adm2_psgc` |
| Condition 2 | `year` = `year` |

Left, not inner — only 17 of the 82 units have an HUC.

**Checkpoint:** 246 rows, 51 with a non-null `huc_fam`.

## F1 — Final fields

**`huc_share_raw`**
```
IFNULL([huc_fam], 0) / [fam_sum]
```

**`poverty_incidence`** — `ROUND(100 * [poor_sum] / [fam_sum], 2)`
**`poor_families_000`** — `ROUND([poor_sum], 2)`
**`total_families_000`** — `ROUND([fam_sum], 2)`
**`huc_share_of_families`** — `ROUND([huc_share_raw], 3)`

**`reduced_interpretability`**
```
[huc_share_raw] > 1.0 / 3.0
```

The flag tests the **unrounded** share, matching the Python, which stores
`round(share, 3)` but branches on `share`. No row currently sits within 0.014
of the boundary so it cannot change an answer today — mirror it anyway, because
the point of two pipelines is that they agree for the right reasons.

Set `year` to a whole number. Remove every working field: `geolocation`,
`name`, `name_raw`, `name_key`, `depth`, `role`, `parent`, `parent_fixed`,
`stem`, `is_without`, `key`, `value`, `incidence`, `poor`, `incidence_n`,
`poor_n`, `families`, `row_flag`, `year_raw`, `poor_sum`, `fam_sum`,
`huc_fam`, `huc_share_raw`.

**Remaining, in order:** `adm2_psgc`, `adm2_en`, `year`, `poverty_incidence`,
`poor_families_000`, `total_families_000`, `source_rows`,
`huc_share_of_families`, `reduced_interpretability`.

## Output

| | |
|---|---|
| Path | `data/processed/poverty_by_province_prep.csv` |
| Output type | **Comma Separated Values (.csv)** — Prep defaults to `.hyper` |
| Write Option | Replace table |

Save as `flows/FlowB.tfl` and Run Flow.

---

## Verify

```bash
python scripts/build_poverty.py          # the independent reference
python scripts/verify_prep_output.py poverty
```

Expect `MATCH`. The preset diffs `poverty_by_province_prep.csv` against
`poverty_by_province.csv` on `adm2_psgc + year`, comparing every shared column:
text exactly, floats within a relative tolerance so summation-order noise
between the two engines cannot fail the run.

The same script verifies Flow A with no arguments.

## If a check fails

| Symptom | Cause |
|---|---|
| M1 gives fewer than 142 rows | A1 and A2 cleaning expressions are not identical |
| NCR `source_rows` is 15/14/14 instead of 17/16/16 | I1 and I2 use different character sets; `Las Piñas` and `Parañaque` fail the M1 name join |
| M9 gives 1,053 rows | Missing the `year` condition on the join |
| Iloilo or Cebu classified `huc` | M5 tests `stem` before `is_without` |
| NCR `huc_share_of_families` = 1.0 | G2 filtered on something other than `role = 'huc'` |
| 84 units instead of 82 | The two `exclude` rows are not being dropped at M2 |
| PSGC codes 9 chars | `adm2_psgc` typed as Number on I3 |
| Null `adm2_psgc` at M8 | A `parent_fixed` matched neither the shapefile nor `name_fix` |
| More than 2 rows dropped at M10 | Null handling catching a real value |
| `year` reads `2018.0` | Set `year` to whole number in F1 |

## Known limitation, carried from the data

`build_poverty.py` reconciles every unit against PSA's own regional totals. Two
of three years reconcile exactly. **BARMM 2023 is short 14.72k poor families**
because PSA's regional total includes the Special Geographic Area — 63
ex-Cotabato barangays that joined BARMM in 2022 — but publishes no province row
for it, so it cannot be placed on a map. Flow B inherits this. It is a data
limitation, not a bug, and belongs in your limitations section.
