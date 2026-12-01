"""Deliverable 3: dataset discussion + initial data cleaning, Flows A and B.

Two pages. Rebuild with:  python scripts/make_cleaning_pdf.py
"""
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

OUT = "docs/flow_ab_data_cleaning.pdf"

INK = colors.HexColor("#1a1a1a")
MUTED = colors.HexColor("#5f5f5f")
RULE = colors.HexColor("#c8c8c8")

ss = getSampleStyleSheet()
body = ParagraphStyle("body", parent=ss["Normal"], fontName="Times-Roman",
                      fontSize=9.3, leading=12.4, alignment=TA_JUSTIFY,
                      textColor=INK, spaceAfter=5.5)
h1 = ParagraphStyle("h1", parent=ss["Normal"], fontName="Helvetica-Bold",
                    fontSize=10.5, leading=13, textColor=INK,
                    spaceBefore=10, spaceAfter=4.5)
title = ParagraphStyle("title", parent=ss["Normal"], fontName="Helvetica-Bold",
                       fontSize=14.5, leading=18, textColor=INK, spaceAfter=3)
sub = ParagraphStyle("sub", parent=ss["Normal"], fontName="Helvetica",
                     fontSize=9.3, leading=12, textColor=MUTED)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=2,
                        spaceAfter=3.5)
num = ParagraphStyle("num", parent=body, leftIndent=15, bulletIndent=2,
                     spaceAfter=3)

S = []
P = lambda t, st=body: S.append(Paragraph(t, st))
B = lambda t: S.append(Paragraph(t, bullet, bulletText="•"))
N = lambda i, t: S.append(Paragraph(t, num, bulletText=f"{i}."))
C = lambda t: f"<font face='Courier'>{t}</font>"

P("Dataset Discussion and Initial Data Cleaning", title)
P("DPWH Infrastructure Allocation Analysis &nbsp;|&nbsp; Tableau Prep Flow A and Flow B", sub)
S.append(Spacer(1, 7))
S.append(Table([[""]], colWidths=[6.7 * inch], rowHeights=[1],
               style=TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.0, INK)])))
S.append(Spacer(1, 7))

# ------------------------------------------------------------------ dataset
P("The dataset", h1)

P("<b>Name.</b> DPWH Infrastructure Projects / Contracts Dataset. <b>Source.</b> DPWH "
  "Transparency Portal (transparency.dpwh.gov.ph), obtained as a third-party archival "
  "extraction of its public API.")

P("248,220 rows x 24 columns (95.5 MB CSV); one row is one contract, and " + C("contractId") +
  " is unique across all of them. Implementation years 2016-2026. Coverage is nationwide: "
  "18 DPWH regions, 220 District Engineering Offices, and project coordinates on 214,747 "
  "rows (86.5%). Total committed value is PHP 6.379 trillion across 21 infrastructure "
  "types and 6,558 contractor firms.")

P("Columns group into identity (" + C("contractId") + ", " + C("description") +
  "), classification (" + C("category") + ", " + C("componentCategories") + ", " +
  C("programName") + ", " + C("sourceOfFunds") + "), money (" + C("budget") + ", " +
  C("amountPaid") + "), delivery (" + C("status") + ", " + C("progress") + ", " +
  C("startDate") + ", " + C("completionDate") + ", " + C("infraYear") + "), location (" +
  C("province") + ", " + C("region") + ", " + C("latitude") + ", " + C("longitude") +
  "), and portal metadata.")

P("Three reference datasets are joined to it, all keyed on the Philippine Standard "
  "Geographic Code (PSGC): provincial boundaries from the altcoder PSGC shapefile "
  "repository (82 analysis units), poverty from PSA OpenStat Tables 1a and 5a (2018, 2021, "
  "2023), and 2020-census population from the OCHA Humanitarian Data Exchange.")

P("The file is a third-party compilation rather than an official download, and available "
  "extractions disagree on row count (~248,000 in use against 209,198 in a parallel "
  "extract). Raw files are kept untouched; all cleaning writes to new files.")

# ------------------------------------------------------------------ problems
P("Why it could not be used as delivered", h1)

B("<b>The province field does not contain provinces.</b> " + C("location.province") +
  " holds District Engineering Offices - DPWH administrative units aligned to "
  "congressional districts (\"Metro Manila 3rd DEO\"). There are 220 of them against 82 "
  "provinces, and no external dataset is keyed on them. Without a crosswalk, the contracts "
  "cannot be joined to poverty, population, or map geometry.")

B("<b>" + C("amountPaid") + " is zero in all 248,220 rows</b>, including contracts marked "
  "Completed at 100% progress. Empty rather than sparse, so it was dropped - the project "
  "measures money committed, not disbursed.")

B("<b>PSGC codes lose their leading zero in any spreadsheet.</b> Batangas arrives as "
  "401000000 instead of 0401000000, which would break the join on exactly the provinces "
  "that were hand-corrected.")

# ------------------------------------------------------------------ flow A
P("Flow A - building the DEO to PSGC crosswalk", h1)

P("Turns 220 office strings into a lookup carrying a padded 10-digit PSGC code, the "
  "official province name, and a written note for every office that could not be coded.")

N(1, "Input contracts, <b>encoding set to UTF-8</b> - under the default, " +
     C("Las Pi&ntilde;as-Muntinlupa DEO") + " corrupts and never matches its manual row.")
N(2, "<b>Aggregate to 220 rows</b> (group by " + C("province") + ", count contracts, sum "
     "budget). This is the only place row counts collapse; every later step runs on 220 rows.")
N(3, "Strip the office suffix: " +
     C("TRIM(REGEXP_REPLACE([province], '\\s+(\\d+(st|nd|rd|th)?\\s+)?DEO$', ''))") +
     ". The ordinal must be optional - \"Mindoro Occidental DEO\" carries no number.")
N(4, "Input the PSGC table with " + C("adm2_psgc") + " as <b>String</b>, filtered to " +
     C("geo_level = \"Prov\"") + " (82 rows, unique names).")
N(5, "Pad the code: " + C("RIGHT(\"0000000000\" + [adm2_psgc], 10)") + ".")
N(6, "Left join on cleaned name - <b>167 of 220 offices match automatically</b>.")
N(7, "Union <b>53 hand-coded rows</b>, then aggregate back to 220 taking <b>MAX</b> of "
     "code, name and note - MAX so the manual row beats the automatic blank; never SUM, "
     "which would add PSGC codes together.")

P("<b>Result:</b> 220 rows, 167 auto-matched, 53 manual, 79 distinct PSGC codes, 22 offices "
  "deliberately blank. The 53 manual rows fall into seven documented categories: "
  "region-level offices (16), HUCs folded into their province (14), NCR offices (10), "
  "functional offices (6), name variants (3), many-to-one offices (2), enclave cities (2).")

P("Uncoded offices <b>keep their rows with blank codes</b> rather than being deleted - a "
  "null that flows through the join stays countable. This matters: those 22 offices are "
  "9.1% of rows and <b>31.7% of committed value</b>, since regional offices hold the large "
  "multi-province projects. They are recovered by placing contracts on their own "
  "coordinates instead, with the crosswalk as fallback.")

P("An early version joined the full 248,220-row table straight to the geography lookup and "
  "produced <b>275,908 rows</b> - duplicate keys on the right side. Steps 2 and 4 exist to "
  "prevent it, and it was caught only because the count looked wrong.")

# ------------------------------------------------------------------ flow B
P("Flow B - the province-by-year analysis table", h1)

P("Reduces 248,220 contracts to one row per province per year, with allocation, need and "
  "normalisers side by side.")

N(1, "Input contracts - 248,220 rows, PHP 6.379 trillion, both re-checked after every "
     "later step.")
N(2, "Attach province. <b>Row count and total value must be unchanged</b> - this is a "
     "lookup, not a filter.")
N(3, "Aggregate by province and year: contracts, value, completed, terminated, mean "
     "progress, median duration.")
N(4, "Join poverty on PSGC code and year. Poverty exists only for 2018, 2021 and 2023, so "
     "other years are deliberately null rather than interpolated.")
N(5, "Join population and land area.")
N(6, "Output " + C("province_year.csv") + " - <b>82 units x 11 years = 902 rows</b>, "
     "25 columns.")

P("<b>245,361 of 248,220 rows (98.8%) and 97.1% of committed value</b> are placed; the "
  "remainder is reported as a number, not dropped.")

P("Three failures found while reproducing this in Prep, none of which changed a row count: "
  "Prep keeps <b>both</b> sides' key fields after a join, and keeping the wrong copy turns "
  "\"no contracts here\" into \"no province here\"; " + C("{FIXED}") + " expressions "
  "returned 82x the true total; and Tawi-Tawi 2018 - a BARMM province with zero contracts, "
  "and one of the five the analysis is about - was silently dropped by all three.")

# ------------------------------------------------------------------ verify
P("Verification", h1)

P("Each flow is built twice, in Prep and in Python, and diffed field by field by " +
  C("verify_prep_output.py") + ", which must print MATCH. Beyond that: total value after "
  "joining equals total before, every province either carries a value or a written reason, "
  "and unassigned rows are reported by both count and value.")


def furniture(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.8 * inch, 0.55 * inch,
                      "Dataset Discussion and Initial Data Cleaning — Flows A and B")
    canvas.drawRightString(7.7 * inch, 0.55 * inch, str(doc.page))
    canvas.restoreState()


doc = BaseDocTemplate(OUT, pagesize=LETTER, leftMargin=0.8 * inch,
                      rightMargin=0.8 * inch, topMargin=0.7 * inch,
                      bottomMargin=0.8 * inch,
                      title="Dataset Discussion and Initial Data Cleaning",
                      author="DPWH Infrastructure Allocation Analysis")
doc.addPageTemplates([PageTemplate(
    id="p",
    frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")],
    onPage=furniture)])
doc.build(S)
print("wrote", OUT)
