/*====================================================================
  Contract-level cleaning for the SAS histogram and box plot.
  Written for SAS Studio online (SAS OnDemand for Academics).

  ONE input file: data/raw/dpwh_transparency_data.csv (95 MB).
  Upload it in SAS Studio: Server Files and Folders -> your home folder
  -> New -> Folder "dpwh" -> Upload. Then set &root below to that
  folder's path; it looks like /home/u12345678/dpwh.

  Every check in step 3 prints an expected value in the comment beside
  it. Those come from the Python pipeline (build_contract_attributes.py)
  and must match. If one does not, stop before charting.
====================================================================*/

%let root = /home/u12345678/dpwh;      /* <-- your SAS Studio folder */
ods graphics on / width=1000px height=550px;


/*------------------------------------------------------------------
  1. IMPORT — read by DATA step, not PROC IMPORT. PROC IMPORT guesses
     column lengths from the first rows and silently truncates the
     255-character descriptions, and the file starts with a UTF-8 BOM
     that corrupts the first column name. Dates come in as text and are
     converted in step 2 so the 42,194 blank completion dates become
     clean missing values instead of an "invalid data" note each.
------------------------------------------------------------------*/
data raw;
  infile "&root/dpwh_transparency_data.csv"
         dsd dlm=',' firstobs=2 truncover lrecl=32767 encoding='utf-8';
  length contractId $8  description $255  category $189
         componentCategories $68  status $15  budget 8  amountPaid 8
         progress 8  province $49  region $32  contractor $249
         startDate_c $10  completionDate_c $10  infraYear 8
         programName $13  sourceOfFunds $89  isLive $5
         livestreamUrl $62  livestreamVideoId $13  livestreamDetectedAt $26
         latitude 8  longitude 8  reportCount 8  hasSatelliteImage $5;
  input contractId $ description $ category $ componentCategories $
        status $ budget amountPaid progress province $ region $
        contractor $ startDate_c $ completionDate_c $ infraYear
        programName $ sourceOfFunds $ isLive $ livestreamUrl $
        livestreamVideoId $ livestreamDetectedAt $ latitude longitude
        reportCount hasSatelliteImage $;
run;

/* Category fallback map, as a format. `category` is not a category
   column: 75 of its 180 values are GAA fund codes ("GAA 2025 SSP"),
   9.5% of value, and they displace the real type. componentCategories
   is the clean field, blank only on the 6,592 For Procurement rows;
   there, `category` is folded through this map. Same 17 rows as
   data/reference/category_fallback_map.csv. */
proc format;
  value $catfb
    'Buildings', 'Building', 'Buildings and Facilities' = 'Buildings and Facilities'
    'Roads', 'Road'                                     = 'Roads'
    'Bridges'                                           = 'Bridges'
    'Flood Control and Drainage', 'Flood Control'       = 'Flood Control and Drainage'
    'Water Provision and Storage', 'Water Supply (Level 1)',
    'Water Supply (Level 2)', 'Water Supply (Level 3)',
    'Water Supply (Level 2 & 3)'                        = 'Water Provision and Storage'
    'Septage and Sewerage Plants'                       = 'Septage and Sewerage Plants'
    'Electrical Work', 'Ports/Harbors', 'Dam'           = 'Other';
run;


/*------------------------------------------------------------------
  2. CLEAN
------------------------------------------------------------------*/
data contracts;
  set raw;

  /* 2a. Dates. ?? suppresses the invalid-data note on blanks. */
  format startDate completionDate yymmdd10. budget comma18.2;
  startDate      = input(startDate_c,      ?? yymmdd10.);
  completionDate = input(completionDate_c, ?? yymmdd10.);

  /* 2b. Duration. completionDate is largely the CONTRACTUAL end date —
     21.5% of durations land exactly on a 30-day multiple — so this is
     the period the contract was awarded for, not how long the work
     took. 6 rows are negative and 49 exceed five years: flagged, not
     dropped, so they can still be counted. A missing date fails the
     range test and reads 0. */
  duration_days   = completionDate - startDate;
  duration_usable = (0 <= duration_days <= 1825);

  /* 2c. Delivery state. status and progress agree almost everywhere
     (67 rows read Completed below 100%). The real discrepancy is 7,482
     contracts at 100% progress still labelled On-Going: physically
     finished, administratively open. Own state. */
  length delivery_state $22;
  delivery_state = status;
  if status = 'On-Going' and progress = 100 then delivery_state = 'Complete, not closed';

  /* 2d. Budget. 7,065 rows are 0 — uncosted pipeline, 4,084 of them in
     2025 and all 267 of 2026. Flagged and excluded from value charts.
     Value is log-normal, so charts use log10. */
  budget_zero = (budget = 0);
  if budget > 0 then log10_budget = log10(budget);

  /* 2e. Category. Comma-joined multi-type strings arrive alphabetically,
     so the first element is NOT the principal component; they become
     "Multiple" (1,205 rows). Blank componentCategories falls back to
     the mapped `category` prefix before any ':'. */
  length category_clean $30;
  if index(componentCategories, ',') > 0 then category_clean = 'Multiple';
  else if componentCategories ne ''        then category_clean = componentCategories;
  else category_clean = put(strip(scan(category, 1, ':')), $catfb.);

  /* 2f. Funding. "Outside Infra" is DPWH building for other agencies
     (DepEd school buildings, DA farm-to-market roads). */
  length fund_prefix $15;
  fund_prefix = strip(scan(sourceOfFunds, 1, '-'));

  /* 2g. Drop what carries nothing. amountPaid is 0 on every row (checked
     in step 3 before it goes); livestream fields are populated on 184
     rows; isLive / reportCount / hasSatelliteImage are portal metadata. */
  drop startDate_c completionDate_c isLive livestreamUrl
       livestreamVideoId livestreamDetectedAt reportCount hasSatelliteImage;
run;


/*------------------------------------------------------------------
  3. CHECKS — every number must match the comment
------------------------------------------------------------------*/
title "Step 3: cleaning checks";
proc sql;
  select count(*)                                     as rows               /* 248220 */
       , sum(amountPaid ne 0)                         as amountPaid_nonzero /*      0 */
       , sum(budget_zero)                             as budget_zero        /*   7065 */
       , sum(delivery_state = 'Complete, not closed') as done_not_closed    /*   7482 */
       , sum(status = 'Completed' and progress < 100) as completed_below100 /*     67 */
       , sum(category_clean = 'Multiple')             as multiple           /*   1205 */
       , sum(duration_usable)                         as duration_usable    /* 205955 */
       , sum(duration_days < 0)                       as duration_negative  /*      6 */
       , sum(duration_days > 1825)                    as duration_over5y    /*     49 */
  from contracts;
quit;

/* Expected: Buildings and Facilities 96855, Roads 94003, Flood Control
   and Drainage 35733, Bridges 13468, Water Provision and Storage 6942,
   Multiple 1205, Septage 7, Other 7. */
proc freq data=contracts;
  tables category_clean delivery_state fund_prefix / nocum;
run;

data contracts; set contracts; drop amountPaid; run;


/*------------------------------------------------------------------
  4. CHARTS
------------------------------------------------------------------*/

/* 4a. HISTOGRAM — contract duration at 5-day bins. This is the chart
   that shows the 30-day grid: spikes at 60, 90, 120, 150, 180 days.
   The box plot cannot show it; the histogram is where it lives. */
title  "Contract duration, 5-day bins (usable durations, up to 2 years)";
title2 "Spikes at 60 / 90 / 120 / 150 / 180 days: completionDate is the contractual end, not the observed finish";
proc sgplot data=contracts;
  where duration_usable and duration_days <= 730;
  histogram duration_days / binwidth=5 binstart=2.5 scale=count;
  refline 60 90 120 150 180 / axis=x lineattrs=(pattern=shortdash color=gray);
  xaxis label="Contract duration (days)" values=(0 to 730 by 90);
  yaxis label="Contracts";
run;

/* 4b. HISTOGRAM — contract value, log10. Raw value is one bar. */
title  "Contract value, log10 PHP (budget > 0)";
proc sgplot data=contracts;
  where budget > 0;
  histogram log10_budget / binwidth=0.1 scale=percent;
  xaxis label="log10(contract value, PHP)" values=(4 to 10 by 1);
  yaxis label="Share of contracts (%)";
run;

/* 4c. BOX PLOT — duration by infrastructure type. Same spec as the
   Tableau C3 sheet. Other and Septage are 7 rows each and are dropped
   so the axis is not two empty boxes. Title says "contract duration",
   never "how long work takes" (see 2b). */
title  "Contract duration by infrastructure type";
title2 "Flood control and bridges are written longer than roads and buildings";
proc sgplot data=contracts;
  where duration_usable and category_clean not in ('Other', 'Septage and Sewerage Plants');
  hbox duration_days / category=category_clean nooutliers;
  xaxis label="Contract duration (days)" min=0;
  yaxis label=" ";
run;

title; title2;
