# Flow A in Tableau Prep — build spec

Reproduces `scripts/build_crosswalk.py` step for step. One flow, 10 steps,
one output. When it is built, `python scripts/verify_prep_output.py` prints
`MATCH`.

**Folder rules that apply here:** read from `data/raw/` and
`data/reference/`, write only to `data/processed/`. The manual crosswalk in
`data/reference/` is hand-built and unregenerable — this flow reads it and
must never target it as an output.

## What Flow A actually does

Contracts are tagged with a District Engineering Office name, not a province
code. `Agusan del Sur 1st DEO` has to become PSGC `1600300000`. Three moves:

1. Collapse 248,220 contracts to 220 distinct DEO strings, carrying a
   contract count and a peso total.
2. Strip the `DEO` suffix and match the remainder against official province
   names. That resolves 167 of them.
3. Overlay 53 hand-coded exceptions — HUC city offices, region-level offices,
   name variants — that no string rule can reach.

**The 53 manual rows split 31 / 22.** Thirty-one get a real PSGC code. The
other **22 are deliberately left blank**: 16 region-level offices (`Region X`,
`Cordillera Administrative Region`, …) and 6 national management clusters
(`Bureau of Construction`, `Flood Control Management Cluster`, …). They carry
a `note` explaining why and no code, because no province-level assignment is
honest for them.

So the final 22 blanks are not match failures — they are the intended answer,
and every blank row has a `note`. That distinction matters when you debug:
a blank *with* a note is correct, a blank *without* one is a bug.

> These 22 offices hold **22,616 contracts (9.1% of rows) and ₱2.02 trillion
> — 31.7% of all committed value.** Nearly a third of the money cannot be put
> on a province map at all. That is a headline limitation for the analysis,
> not a rounding error, and it is why the flow keeps these rows instead of
> dropping them.

## Target output

`data/processed/deo_psgc_crosswalk_prep.csv`

| | |
|---|---|
| Columns | `province, adm2_psgc, adm2_en, note, contracts, value` |
| Rows | 220 (one per raw DEO string) |
| Blank `adm2_psgc` | 22 |
| Rows with a `note` | 53 |
| Distinct PSGC codes | 79 |

## Graph

```
[1 Input] dpwh_transparency_data.csv
    |
    +-> [2 Clean] cleaned_name -> [3 Aggregate] by DEO --+
                                                         |
[4 Input] PH_Adm2_ProvDists.csv                          |
    |                                                    |
    +-> [5 Clean] Prov only ------------------> [6 Join 1] LEFT
                                                         |
[7 Input] deo_manual_crosswalk.csv --------> [8 Join 2] LEFT
                                                         |
                                             [9 Clean] overlay + pad
                                                         |
                                             [10 Output] CSV
```

---

## Step 1 — Input: contracts

**Connect To Data → Text file →** `data/raw/dpwh_transparency_data.csv`

Prep reads the CSV; the Python script reads the Parquet. Same data, and the
CSV has `province` as a flat column, so there is no nested field to unpack.

- **Data Sample tab → "Use all data".** This is the one setting people miss.
  The default is a sample, and a sample will silently give you fewer than 220
  DEO strings. Everything downstream will look plausible and be wrong.
- In the Fields list, uncheck everything except `province` and `budget`.
  Dropping 22 unused columns at the source is most of your performance.
- Field types: `province` = String, `budget` = Number (decimal).

**Checkpoint:** 248,220 rows.

## Step 2 — Clean: `cleaned_name`

Add a Clean step. Create two calculated fields.

**`cleaned_name`**
```
TRIM(REGEXP_REPLACE([province], '\s+(\d+(st|nd|rd|th)?\s+)?DEO$', ''))
```

Same pattern as `strip_deo()` in the Python. It strips a trailing `DEO` with
an optional ordinal:

| Input | Output |
|---|---|
| `Abra DEO` | `Abra` |
| `Agusan del Sur 1st DEO` | `Agusan del Sur` |
| `Metro Manila 1st DEO` | `Metro Manila` (matches no province — handled at Step 8) |

**`row_flag`**
```
1
```
Type Number. This exists so the next step can count rows null-safely — see
the note under Step 3.

**Do not** enable any automatic cleaning operation (Trim Spaces, Fix Case,
Remove Punctuation) on `province`. The raw string is the join key for the
manual overlay and must stay byte-identical to what the Python sees.

## Step 3 — Aggregate

Add an Aggregate step. Drag fields into the two panes:

| Grouped Fields | Aggregated Fields |
|---|---|
| `province` | `row_flag` → set to **SUM** → rename `contracts` |
| `cleaned_name` | `budget` → set to **SUM** → rename `value` |

Grouping by both `province` and `cleaned_name` is safe: `cleaned_name` is a
pure function of `province`, so it cannot split a group.

> **Why `SUM(row_flag)` and not `COUNT(budget)`.** Tableau's `COUNT` skips
> nulls; the pandas `.size` it mirrors does not. Every budget is non-null
> today, so the two agree — until one isn't, and then the two pipelines
> diverge quietly, which is exactly the failure this whole two-pipeline setup
> exists to catch. Summing a constant 1 counts rows the way pandas does.

**Checkpoint:** 220 rows.

## Step 4 — Input: provinces

**Connect To Data → Text file →** `data/raw/PH_Adm2_ProvDists.csv` (88 rows)

- **Set `adm2_psgc` to String before doing anything else.** Prep types it as
  a number by default, which destroys the leading zero on all 47 Region I–IX
  codes — `102800000` should be `0102800000`. This is the single most likely
  way to end up with a flow that looks finished and is wrong. Click the type
  icon on the column header and pick String.
- Keep `adm2_psgc`, `adm2_en`, `geo_level`. Uncheck the rest.
- Rename `adm2_psgc` → `p_psgc`, `adm2_en` → `p_en`.

Renaming now avoids Prep auto-appending `-1` to collided field names after
the joins, which turns the Step 9 formulas into guesswork.

## Step 5 — Clean: provinces only

Add a Clean step. Filter to province rows only.

Right-click the `geo_level` column → **Filter → Calculation**, or use
Keep Only on the `Prov` value:
```
[geo_level] = 'Prov'
```

Then remove `geo_level` — it has served its purpose.

**Filter here, before the join, not after.** The file's 4 non-province rows
are NCR districts. They don't currently collide with any province name, so an
unfiltered join happens to produce the right row count today — but a filter
applied after a join cannot undo row inflation, and "no collisions right now"
is not a property you want load-bearing.

**Checkpoint:** 82 rows.

## Step 6 — Join 1: auto-match

Drag the Step 5 output onto the Step 3 output to create a Join.

| | |
|---|---|
| Join Type | **Left** |
| Left side | Step 3 (the 220 aggregated DEO strings) |
| Right side | Step 5 (the 82 provinces) |
| Condition | `cleaned_name` = `p_en` |

Left, not Inner. Unmatched DEO strings must survive with blank codes so
unassigned contracts stay countable — an inner join would drop 53 rows here
and you would never see them again.

**Checkpoint:** still 220 rows, 167 matched. If the count grew, the province
side has a duplicate name and Step 5's filter didn't take.

## Step 7 — Input: manual crosswalk

**Connect To Data → Text file →** `data/reference/deo_manual_crosswalk.csv`
(53 rows)

- Set `adm2_psgc` to String here too. Same leading-zero trap.
- Rename all four fields so nothing collides downstream:
  `province` → `m_province`, `adm2_psgc` → `m_psgc`,
  `adm2_en` → `m_en`, `note` → `m_note`.

This file is hand-built and cannot be regenerated. Read it, never write
anywhere near it.

## Step 8 — Join 2: manual overlay

Drag Step 7 onto the Step 6 output.

| | |
|---|---|
| Join Type | **Left** |
| Condition | `province` = `m_province` |

Note this joins on the **raw** `province` string, not `cleaned_name`. The
manual crosswalk was written against raw DEO strings on purpose — that is why
Step 2 had to leave `province` untouched.

**Checkpoint:** 220 rows, exactly 53 with a non-null `m_province`. Prep's
join pane shows unmatched counts for both sides — the **right side must show
0 unmatched**. A manual row matching nothing is a real error, not a warning;
the Python script exits rather than continue.

Expect the 53 matched rows to break down as 31 with a PSGC code and 22 with
an empty one. That is correct — see the split described at the top.

## Step 9 — Clean: overlay and pad

Add a Clean step. Manual wins where it matched, auto-match otherwise, blank
if neither. Three calculated fields.

**`adm2_psgc`**
```
IF NOT ISNULL([m_province]) THEN
    IIF(ISNULL([m_psgc]), '', RIGHT('0000000000' + [m_psgc], 10))
ELSEIF NOT ISNULL([p_psgc]) THEN
    RIGHT('0000000000' + [p_psgc], 10)
ELSE ''
END
```

**`adm2_en`**
```
IF NOT ISNULL([m_province]) THEN IFNULL([m_en], '')
ELSE IFNULL([p_en], '')
END
```

**`note`**
```
IF NOT ISNULL([m_province]) THEN IFNULL([m_note], '')
ELSE ''
END
```

Three things worth understanding rather than copying:

- **The branch tests `m_province`, not `m_psgc`.** The question being asked is
  *did the manual join match*, and 22 of the 53 manual rows match with a
  deliberately empty code. Branch on `m_psgc` and those 22 fall through to the
  auto branch: `adm2_psgc` still lands on `''` by luck, but **`note` comes out
  empty on all 22**, and the verifier's note-count check fails at 31 instead
  of 53. This is the most likely single mistake in the whole flow.
- **`RIGHT('0000000000' + code, 10)` is `zfill(10)`.** A 9-character code
  gains its leading zero; a 10-character code passes through untouched.
- **Everything resolves to `''`, never null.** The verifier reads both files
  with `keep_default_na=False`, so it compares empty strings; a null would
  read as a mismatch.

Then **remove** the working fields: `cleaned_name`, `row_flag`, `p_psgc`,
`p_en`, `m_province`, `m_psgc`, `m_en`, `m_note`.

**Remaining:** `province`, `adm2_psgc`, `adm2_en`, `note`, `contracts`,
`value`.

## Step 10 — Output

| | |
|---|---|
| Path | `data/processed/deo_psgc_crosswalk_prep.csv` |
| Output type | CSV |
| Write option | Replace table |

Field order should be `province, adm2_psgc, adm2_en, note, contracts, value`.
If Prep emits a different order the verifier still passes — it compares
columns as a set and prints a harmless note — but matching the order keeps
the two files diffable by eye.

Save the flow as `flows/FlowA.tfl`, then click **Run Flow**.

---

## Verify

```bash
python scripts/verify_prep_output.py
```

Expect `MATCH`. The script compares every shared column row by row, keyed on
`province`: text exactly, floats within a relative tolerance so that
summation-order noise between the two engines cannot fail the run.

`adm2_psgc` is compared as **text**, not as a number, precisely so a dropped
leading zero fails instead of passing — `0102800000` and `102800000` are the
same float.

Cross-check once against the Python script's console output:

```
DEO strings: 220  |  auto-matched 167  |  manual 53
distinct PSGC codes: 79
```

## If a check fails

| Symptom | Cause |
|---|---|
| PSGC codes 9 chars, or shown as numbers | `adm2_psgc` typed as Number at Step 4 or Step 7 |
| Fewer than 220 rows | Input sampling still on at Step 1 |
| More than 220 rows | `geo_level` filter missing at Step 5, or a join is not Left |
| Note count is 31, not 53 | Step 9 branching on `m_psgc` instead of `m_province` |
| Blank PSGC above 22, and those rows have **no** note | `cleaned_name` regex not matching — test it on `Agusan del Sur 1st DEO` |
| Blank PSGC below 22 | The 22 region/national offices got a code they shouldn't have |
| Right side unmatched > 0 at Step 8 | A manual crosswalk row matches no DEO string |
| Everything off by whitespace | An automatic cleaning operation is enabled on `province` |
