"""Presentation summary: the whole project in five pages.

Source text: docs/presentation_summary.md. Figures are recomputed from
data/processed/ so every number on the page traces to the pipeline.
Rebuild with:  python scripts/make_summary_pdf.py
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether,
                                PageBreak, PageTemplate, Paragraph, Spacer,
                                Table, TableStyle)
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from scipy import stats

OUT = "docs/project_summary.pdf"
FIG = "docs/figures"
os.makedirs(FIG, exist_ok=True)

# ---------------------------------------------------------------- palette
BLUE, ORANGE = "#2a78d6", "#eb6834"          # categorical slots 1, 2
GREY, GRID = "#b4b2ab", "#e6e5e0"
INK_HEX, MUTED_HEX = "#1a1a1a", "#5f5f5f"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": GREY,
    "axes.labelcolor": MUTED_HEX, "xtick.color": MUTED_HEX,
    "ytick.color": MUTED_HEX, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.axisbelow": True,
})

py = pd.read_csv("data/processed/province_year.csv")

# ---------------------------------------------------------------- figure 1
d = py[py.year == 2023].copy()
d["y"] = np.log10(d.value_per_km2_m)
rho = stats.spearmanr(d.poverty_incidence, d.value_per_km2_m)[0]
fig, ax = plt.subplots(figsize=(6.6, 3.0), dpi=200)
for flag, col, lab in [(False, BLUE, "Served by a DPWH district office"),
                       (True, ORANGE, "No DPWH district office (BARMM)")]:
    s = d[d.deo_absent == flag]
    ax.scatter(s.poverty_incidence, s.y, s=22, color=col, label=lab,
               edgecolor="white", linewidth=0.8, zorder=3)
k, b = np.polyfit(d.poverty_incidence, d.y, 1)
xs = np.linspace(0, 38, 2)
ax.plot(xs, k * xs + b, color="#52514e", linewidth=1.4, zorder=2)
for name, txt, dx, dy in [("National Capital Region", "NCR  (tiny area)", 1.0, -0.05),
                          ("Zamboanga del Norte", "Zamboanga del Norte\n(poorest)", -7.5, 0.22),
                          ("Quirino", "Quirino", 0.8, -0.12)]:
    r = d[d.adm2_en == name].iloc[0]
    ax.annotate(txt, (r.poverty_incidence, r.y), xytext=(r.poverty_incidence + dx, r.y + dy),
                fontsize=7, color=INK_HEX,
                arrowprops=dict(arrowstyle="-", color=MUTED_HEX, linewidth=0.6))
ax.set_yticks([-0.5, 0, 0.5, 1, 1.5, 2])
ax.set_yticklabels(["₱0.3M", "₱1M", "₱3M", "₱10M", "₱30M", "₱100M"])
ax.set_xlabel("Poverty incidence among families, 2023 (%)")
ax.set_ylabel("Contract value per km² (log scale)")
ax.set_title(f"Poorer provinces tend to receive less contract value per km² (ρ = {rho:.2f})",
             loc="left", fontsize=9, color=INK_HEX, fontweight="bold")
ax.legend(frameon=False, fontsize=7, loc="upper right")
fig.tight_layout()
fig.savefig(f"{FIG}/fig1_scatter.png")
plt.close(fig)

# ---------------------------------------------------------------- figure 2
c = pd.read_parquet("data/raw/dpwh_transparency_data.parquet",
                    columns=["contractId", "budget", "infraYear"])
c["infraYear"] = pd.to_numeric(c.infraYear, errors="coerce")
a = pd.read_csv("data/processed/contract_attributes.csv",
                usecols=["contractId", "category_clean"]).merge(c, on="contractId")
a = a[a.infraYear.between(2016, 2024)]
t = a.pivot_table(index="infraYear", columns="category_clean", values="budget",
                  aggfunc="sum").fillna(0)
share = t.div(t.sum(axis=1), axis=0) * 100
fig, ax = plt.subplots(figsize=(3.3, 2.5), dpi=200)
for cat in ["Roads", "Buildings and Facilities", "Bridges"]:
    ax.plot(share.index, share[cat], color=GREY, linewidth=1.4)
    ax.text(2024.2, share[cat].iloc[-1], cat.replace(" and Facilities", ""),
            fontsize=6.5, color=MUTED_HEX, va="center")
fc = share["Flood Control and Drainage"]
ax.plot(fc.index, fc, color=ORANGE, linewidth=2.2)
ax.text(2024.2, fc.iloc[-1], "Flood\ncontrol", fontsize=6.5, color=INK_HEX,
        va="center", fontweight="bold")
for yr, off in ((2016, (0, 6)), (2024, (-4, -11))):
    ax.annotate(f"{fc[yr]:.1f}%", (yr, fc[yr]), xytext=off, textcoords="offset points",
                ha="center" if yr == 2016 else "right", fontsize=6.5, color=INK_HEX)
ax.set_xlim(2015.5, 2026.3)
ax.set_xticks([2016, 2018, 2020, 2022, 2024])
ax.set_ylim(0, 60)
ax.set_ylabel("Share of contract value (%)")
ax.set_title("Flood control: 1 in 7 pesos → 1 in 3", loc="left",
             fontsize=8, color=INK_HEX, fontweight="bold")
fig.tight_layout()
fig.savefig(f"{FIG}/fig2_flood.png")
plt.close(fig)

# ---------------------------------------------------------------- figure 3
q = py[py.year == 2023].copy()
q["quartile"] = pd.qcut(q.poverty_incidence, 4, labels=["Lowest\nneed", "2nd", "3rd", "Highest\nneed"])
g = q.groupby("quartile", observed=True).agg(km2=("value_per_km2_m", "median"),
                                             cap=("value_per_capita", "median"))
fig, axes = plt.subplots(1, 2, figsize=(3.3, 2.5), dpi=200)
for ax, col, lab, fmt in [(axes[0], "km2", "Per km² (₱M)", "{:.2f}"),
                          (axes[1], "cap", "Per person (₱)", "{:,.0f}")]:
    ax.bar(range(4), g[col], color=BLUE, width=0.65)
    for i, v in enumerate(g[col]):
        ax.text(i, v, fmt.format(v), ha="center", va="bottom", fontsize=6, color=INK_HEX)
    ax.set_xticks(range(4))
    ax.set_xticklabels(g.index, fontsize=5.8)
    ax.set_title(lab, fontsize=7.5, color=INK_HEX, loc="left")
    ax.grid(axis="x", visible=False)
    ax.set_yticklabels([])
    ax.tick_params(axis="y", length=0)
fig.suptitle("Per km² falls with need; per person does not", x=0.03, ha="left",
             fontsize=8, color=INK_HEX, fontweight="bold")
fig.tight_layout()
fig.savefig(f"{FIG}/fig3_quartiles.png")
plt.close(fig)

# ---------------------------------------------------------------- fonts
# The base-14 PDF fonts have no peso sign; DejaVu (shipped with matplotlib) does.
TTF = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
for name, file in [("Serif", "DejaVuSerif"), ("Serif-Bold", "DejaVuSerif-Bold"),
                   ("Serif-Italic", "DejaVuSerif-Italic"),
                   ("Serif-BoldItalic", "DejaVuSerif-BoldItalic"),
                   ("Sans", "DejaVuSans"), ("Sans-Bold", "DejaVuSans-Bold"),
                   ("Mono", "DejaVuSansMono")]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(TTF, file + ".ttf")))
for ital, bold, face in [(0, 0, "Serif"), (0, 1, "Serif-Bold"), (1, 0, "Serif-Italic"),
                         (1, 1, "Serif-BoldItalic")]:
    addMapping("Serif", bold, ital, face)
addMapping("Sans", 0, 0, "Sans"); addMapping("Sans", 1, 0, "Sans-Bold")

# ---------------------------------------------------------------- styles
INK, MUTED, RULE = colors.HexColor(INK_HEX), colors.HexColor(MUTED_HEX), colors.HexColor("#c8c8c8")
HEAD = colors.HexColor("#eef3fb")
ss = getSampleStyleSheet()
body = ParagraphStyle("body", parent=ss["Normal"], fontName="Serif", fontSize=8.7,
                      leading=11.9, alignment=TA_JUSTIFY, textColor=INK, spaceAfter=5)
h1 = ParagraphStyle("h1", parent=ss["Normal"], fontName="Sans-Bold", fontSize=10.5,
                    leading=13, textColor=INK, spaceBefore=8, spaceAfter=4)
title = ParagraphStyle("title", parent=ss["Normal"], fontName="Sans-Bold",
                       fontSize=15, leading=19, textColor=INK, spaceAfter=3)
sub = ParagraphStyle("sub", parent=ss["Normal"], fontName="Sans", fontSize=9,
                     leading=12, textColor=MUTED)
cell = ParagraphStyle("cell", parent=ss["Normal"], fontName="Serif", fontSize=7.6,
                      leading=9.8, textColor=INK)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Sans-Bold", fontSize=7.2)
cap = ParagraphStyle("cap", parent=ss["Normal"], fontName="Sans", fontSize=7.4,
                     leading=9.4, textColor=MUTED, spaceAfter=6)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=3)
callout = ParagraphStyle("callout", parent=body, fontName="Sans-Bold", fontSize=9,
                         leading=12.2, alignment=0, leftIndent=8, borderPadding=6,
                         backColor=HEAD, spaceBefore=4, spaceAfter=8)

W = 7.0 * inch
S = []
P = lambda t, st=body: S.append(Paragraph(t, st))
B = lambda t: S.append(Paragraph(t, bullet, bulletText="•"))
C = lambda t: f"<font face='Mono' size='7.4'>{t}</font>"


def table(rows, widths, head=True, align_right=()):
    data = [[Paragraph(str(x), cellb if (head and i == 0) else cell) for x in r]
            for i, r in enumerate(rows)]
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
          ("LINEBELOW", (0, -1), (-1, -1), 0.5, RULE),
          ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if head:
        st.append(("BACKGROUND", (0, 0), (-1, 0), HEAD))
    S.append(Table(data, colWidths=[w * inch for w in widths], style=TableStyle(st),
                   hAlign="LEFT"))
    S.append(Spacer(1, 6))


def rule():
    S.append(Table([[""]], colWidths=[W], rowHeights=[1],
                   style=TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.0, INK)])))
    S.append(Spacer(1, 6))


# ================================================================ PAGE 1
P("Does Infrastructure Money Follow Need?", title)
P("DPWH contract allocation versus provincial poverty, Philippines 2016–2025 &nbsp;|&nbsp; "
  "Data visualization course project &nbsp;|&nbsp; SDG 9 (primary), SDG 10 (secondary)", sub)
S.append(Spacer(1, 6))
rule()

P("1. The question", h1)
P("<b>Primary.</b> Does Department of Public Works and Highways (DPWH) contract allocation flow "
  "toward the provinces with the greatest need, or away from them, and has that pattern changed "
  "over time? <b>Secondary.</b> Money committed is not infrastructure delivered: do high-need "
  "provinces complete their contracts at the same rate, and what does DPWH actually build?")
P("<b>Need is measured by poverty incidence, not GDP.</b> A spending-versus-wealth comparison has "
  "a near-predetermined answer (larger, richer provinces absorb more) and fits at least four "
  "incompatible explanations. Poverty supplies a benchmark: a province with high need and low "
  "allocation is a finding with a name attached.")
P("<b>Answer in one sentence.</b>", body)
P("Allocation tracks population, not need. High-need provinces are larger but hold no more people, "
  "so they receive far less contract value per square kilometre, and the gap widened from 2.1× "
  "to 2.7× between 2016 and 2024.", callout)

P("2. Datasets, fields and roles", h1)
P("Four sources, joined on the 10-digit <b>PSGC code</b> (Philippine Standard Geographic Code). "
  "The contracts file is the spine; the other three supply geography, need, and a second "
  "denominator independent of need.")
table([
    ["Dataset", "Key fields used", "Role"],
    ["<b>DPWH Transparency contracts</b><br/>248,220 contracts × 24 fields, 2016–2026, "
     "₱6.379 trillion. Third-party extraction of the portal API (a dated snapshot).",
     C("contractId") + ", " + C("budget") + " (awarded value), " + C("latitude/longitude") +
     " (project site), " + C("province") + " (actually the District Engineering Office), " +
     C("componentCategories") + ", " + C("status/progress") + ", " + C("start/completionDate") +
     ", " + C("contractor") + " (up to 4 firms), " + C("infraYear") + ", " + C("sourceOfFunds"),
     "Allocation: how much money, where, for what, built by whom, and whether finished."],
    ["<b>PSGC provincial boundaries</b><br/>altcoder/philippines-psgc-shapefiles (MIT)",
     C("adm2_psgc") + ", " + C("adm2_en") + ", " + C("geo_level") + ", " + C("area_km2") +
     ", polygons", "Map geometry, land-area denominator, and the polygons that place each "
     "contract. 82 analysis units."],
    ["<b>PSA poverty statistics</b><br/>OpenSTAT Tables 1a and 5a (FIES), CC BY 4.0; "
     "2018, 2021, 2023",
     "Poverty incidence among families (rate, %); magnitude of poor families (count)",
     "Need. Both tables are required: the count lets cities be merged into provinces with "
     "correct weights. Only name-based join."],
    ["<b>Population</b><br/>OCHA HDX COD-PS, from the PSA 2020 census",
     C("ADM2_PCODE") + " (PSGC), population",
     "Value per person: a denominator that is independent of need."],
], [1.85, 3.0, 2.15])

P("<b>Fields that do not mean what they say.</b> " + C("province") + " holds the implementing "
  "District Engineering Office, not a province (220 offices). " + C("amountPaid") + " is zero in "
  "every row, so the study measures money <i>committed</i>, not disbursed. " + C("category") +
  " mixes in fund codes (9.5% of value), so " + C("componentCategories") + " is used. " +
  C("contractor") + " lists every joint-venture partner, so 11,161 strings resolve to 6,558 firms. "
  + C("completionDate") + " is largely the contractual deadline: 21.5% of completed contracts end "
  "exactly on a 30-day contract period.")

# ================================================================ PAGE 2
S.append(PageBreak())
P("3. Data preparation", h1)
P("Built in Python and reproduced in Tableau Prep; each Prep flow was diffed field by field "
  "against the Python output and matches exactly. Row count and total value are asserted after "
  "every join.")
for t_ in [
    "<b>Crosswalk.</b> 220 office names mapped to provinces: 167 by exact name after stripping the "
    "\"DEO\" suffix, 53 by hand (word-order variants, Upper/Lower Kalinga → Kalinga, city offices). "
    "22 regional and national offices deliberately left blank, because coding them would count "
    "the same territory twice.",
    "<b>Geocoding.</b> Each contract is placed by point-in-polygon on its own coordinates, with the "
    "office crosswalk as fallback. <b>98.8% of contracts and 97.1% of value assigned.</b> The "
    "crosswalk alone would have stranded 31.7% of value: the large multi-province projects run by "
    "regional offices (Region X alone ≈ ₱252B).",
    "<b>Validation.</b> Coordinates are real project sites (205,761 distinct points; largest cluster "
    "65 contracts). Where both keys exist they agree on 99.34% of rows, and every disagreement is "
    "between neighbouring provinces: roads crossing a border. Six points shared by three or more "
    "offices were office addresses stamped in place of the site; those 112 rows were re-placed.",
    "<b>Poverty.</b> PSA's dot-indented hierarchy parsed; highly urbanised cities folded into their "
    "provinces as Σ poor ÷ Σ families (never an average of rates). Reconciles exactly to PSA's own "
    "regional totals for 2018 and 2021.",
    "<b>Analysis table.</b> 82 provinces × 11 years = 902 rows: contracts, value, completion, "
    "duration, poverty, population, area, and normalised measures. A separate contract-level "
    "table cleans category, splits joint ventures evenly across partners, and clusters sites.",
    "<b>A bug the checks caught.</b> One early join inflated 248,220 rows to 275,908 through "
    "duplicate keys on the lookup side. The assertion after every join exists because of it.",
]:
    B(t_)

P("4. Key decisions", h1)
table([
    ["Decision", "Reason", "Cost or caveat"],
    ["Poverty as need; GDP dropped", "Gives a benchmark; GDP correlation is uninterpretable",
     "Poverty misses hazard exposure (NCR floods at 1.15% poverty)"],
    ["Coordinates first, office crosswalk as fallback", "Crosswalk alone loses 31.7% of value",
     "2.9% of value still unplaced"],
    ["Fold cities into provinces; NCR one unit", "NCR cannot split into cities, so no city "
     "elsewhere stands alone either", "Need is diluted where a city dominates: 8 provinces "
     "flagged (e.g. Davao del Sur, 73% city)"],
    ["BARMM excluded from statistics, kept grey on maps", "Basilan, Lanao del Sur, Maguindanao, "
     "Sulu, Tawi-Tawi have no DPWH district office", "6.2% of poor families. Results reported "
     "with and without; conclusion unchanged"],
    ["Spearman as the main test", "Skewed values, NCR outlier, monotonic pattern",
     "Pearson on log values run as a cross-check"],
    ["Value per poor family not reported", "Circular: poor families sit in both measures",
     "A placebo with no money in it scores −0.54 vs the real −0.78"],
    ["2026 filtered; 2025 out of trends", "Thousands of contracts not yet costed",
     "2024 slightly understated"],
    ["Joint-venture value split evenly", "Source gives no split; crediting the lead "
     "double-counts 16% of value", "An approximation"],
], [2.05, 2.55, 2.4])

# ================================================================ PAGE 3
S.append(PageBreak())
P("5. Correlation testing", h1)
P("<b>Method.</b> Spearman's ρ ranks the provinces on each variable and measures how well the two "
  "rankings agree: +1 means identical order, −1 reversed order, 0 no relationship. Because it uses "
  "ranks, NCR's ₱104M per km² (170 times Quirino's) cannot dominate it, and it requires only a "
  "consistent direction, not a straight line. Rough bands: below 0.3 weak, 0.3–0.7 moderate, above "
  "0.7 strong. With about 80 provinces, |ρ| above 0.22 is significant at the 5% level.")
S.append(Image(f"{FIG}/fig1_scatter.png", width=W, height=W * 3.0 / 6.6))
P("Figure 1. Contract value per km² against poverty incidence, 82 provinces, 2023. Fit line "
  "across all 82 (excluding BARMM, ρ = −0.32). NCR's high value reflects its 596 km² area; "
  "the poorest province, Zamboanga del Norte, sits mid-range, so the pattern is a tendency, "
  "not a rule.", cap)

table([
    ["Spearman ρ with poverty incidence", "2018", "2021", "2023"],
    ["Value per km²", "<b>−0.44</b> (p &lt; 0.001)", "<b>−0.34</b> (p = 0.002)", "<b>−0.38</b> (p &lt; 0.001)"],
    ["Value per km², excluding BARMM", "−0.37 (p &lt; 0.001)", "−0.30 (p = 0.009)", "−0.32 (p = 0.005)"],
    ["Value per person", "+0.09 (n.s.)", "−0.03 (n.s.)", "−0.10 (n.s.)"],
    ["Value per person, excluding BARMM", "+0.27 (p = 0.017)", "+0.09 (n.s.)", "+0.01 (n.s.)"],
], [2.5, 1.5, 1.5, 1.5])

P("<b>Reading it.</b> ρ = −0.38 means the poorer a province ranks, the lower it tends to rank on "
  "contract value per km²: a moderate, statistically significant pattern that holds in all three "
  "poverty years and with or without BARMM. Squared, poverty accounts for about a seventh of the "
  "variation. Per person there is no relationship. The two normalisers disagree, and the "
  "disagreement is the finding: poverty correlates with <b>land area (+0.32)</b> but not with "
  "<b>population (−0.01)</b>. High-need provinces are bigger, not more populous.")
P("<b>Cross-check.</b> Pearson on log values (2023, excluding BARMM, n = 77) agrees: −0.33 per km², "
  "−0.04 per person. The fitted slope means value per km² falls by about a third (×0.68) for every "
  "10 percentage points of poverty.")
P("<b>What is not claimed.</b> Not that allocation flows <i>away</i> from need (it fails the per-person "
  "test); not anything built on value per poor family (circular); not causation.")

# ================================================================ PAGE 4
S.append(PageBreak())
P("6. Findings, chart by chart", h1)
figs = Table([[Image(f"{FIG}/fig2_flood.png", width=3.4 * inch, height=3.4 * inch * 2.5 / 3.3),
               Image(f"{FIG}/fig3_quartiles.png", width=3.4 * inch, height=3.4 * inch * 2.5 / 3.3)]],
             colWidths=[3.5 * inch, 3.5 * inch])
S.append(figs)
P("Figure 2 (left). Share of contract value by type, 2016–2024. Figure 3 (right). Median "
  "allocation by 2023 need quartile, all 82 provinces: the lowest-need quartile receives "
  "3.3× more per km² than the highest (2.8× excluding BARMM), while per person shows no "
  "gradient.", cap)

for t_ in [
    "<b>What DPWH builds (C1).</b> Flood control rose from 14.8% of value in 2016 to 37.1% in 2024 "
    "(₱58B to ₱392B, 6.8×) while total spending grew 2.7×. It leans toward low-poverty provinces "
    "(33.9% of the lowest-need quartile's value against 23.7% of the highest's). Those provinces "
    "include flood-prone NCR, Bulacan and Pampanga, so this is not evidence of misdirection: "
    "poverty does not measure flood risk.",
    "<b>Need against allocation (A2 bivariate map, A3 quadrant).</b> Eleven provinces are in the "
    "highest-need, lowest-allocation tercile cell: Agusan del Sur, Cotabato, Davao Occidental, "
    "Eastern Samar, Negros Oriental, Northern Samar, Occidental Mindoro, Samar, Sarangani, Sultan "
    "Kudarat, Zamboanga del Norte. At median splits the count is twenty; the two cuts are reported "
    "separately, never together.",
    "<b>The gap over time (A5).</b> Lowest- versus highest-need quartile, value per km²: 2.09× in "
    "2016, 2.20× in 2018, 2.46× in 2021, 2.64× in 2023, 2.67× in 2024. The gap widened, it did not "
    "close. Quartiles are fixed on 2023 poverty; grouped by 2018 poverty the rise is smaller "
    "(2.03× to 2.24×) but in the same direction. Without flood control the gap still widens "
    "(1.69× to 2.32×), so flood control amplifies the trend but does not explain it.",
    "<b>Who builds it (C2, B3).</b> Nationally the contractor market looks competitive "
    "(concentration index HHI ≈ 0.003). By province it does not: in Abra one firm holds 65.5% of "
    "₱30.4B (HHI 0.46), and 9 of 82 provinces exceed the 0.15 \"moderately concentrated\" line. "
    "Across all 6,558 firms the Gini coefficient is 0.849; the top 1% hold 30.7% of value. "
    "Descriptive market structure, not evidence of impropriety.",
    "<b>Money against delivery (A6).</b> Completion is near-universal (2018 median 99.6%) and "
    "unrelated to allocation (ρ −0.22) or need (+0.14). High-need provinces finish their contracts "
    "at the same rate, which rules out the rival explanation that they receive less because they "
    "cannot absorb more. <b>The inequality is in allocation, not execution.</b>",
    "<b>Contract duration (B2, C3).</b> Median contract period: water 104 days, roads 137, buildings "
    "138, bridges 188, flood control 202. These are periods contracts were written for, not "
    "observed build times. 7,482 contracts sit at 100% progress but remain open.",
]:
    B(t_)

# ================================================================ PAGE 5
S.append(PageBreak())
P("7. Related work and the gap", h1)
table([
    ["Existing tool", "What it does", "What it cannot do"],
    ["csiiiv/dpwh-contracts-dashboard (GitHub)", "Record explorer: filter, sort, and group by "
     "contractor, region, office, year", "No province geography; no poverty or population"],
    ["philgeps.bettergov.ph", "Government procurement (PhilGEPS) awards explorer",
     "Record search and raw totals only"],
    ["transparency.bettergov.ph/dpwh", "Mirror and export of the DPWH portal",
     "Raw data; drops coordinates"],
], [2.2, 2.6, 2.2])
P("Existing public tools support record search and raw aggregation. None joins contracts to "
  "provincial poverty or population, so allocation relative to need is outside their scope. "
  "This project's contribution sits in those external joins, the coordinate-based geography that "
  "recovers the regional offices' spending, and district-level contractor concentration.")
P("<b>Companion web map</b> (dpwh-site-map.pages.dev). Built from this project's outputs: every "
  "geocoded contract on a map, drilling from region to province to municipality, with contract "
  "details on click and flagged site clusters (ten or more contracts within about 111 m, or a "
  "repeated description at one site), framed as worth a look rather than as evidence.")

P("8. Limitations", h1)
for t_ in [
    "<b>Committed, not spent.</b> " + C("amountPaid") + " is empty; end dates are largely contract "
    "deadlines rather than observed completion.",
    "<b>Snapshot.</b> Third-party extraction; sources disagree on row count (248k used, 209k, "
    "250k+ claimed), and DPWH data is under audit. 2024–2025 values are incomplete (7,065 contracts "
    "not yet costed).",
    "<b>Coverage.</b> National DPWH contracts only: no local government, other-agency or PPP "
    "spending. BARMM provinces have no DPWH district office and are excluded from statistics; "
    "their funding channel still needs a citable source.",
    "<b>Need.</b> Poverty is one kind of need. It cannot see flood or hazard exposure, and exists "
    "only for 2018, 2021 and 2023. Folding cities into provinces dilutes need in eight provinces.",
    "<b>Geometry.</b> NCR breaks the per-km² measure (1st of 77 per km², 73rd per person).",
    "<b>Relationship, not cause.</b> The correlations show a pattern, not why it exists.",
]:
    B(t_)

P("9. Conclusion", h1)
P("DPWH contract value is distributed roughly in proportion to people rather than to need. "
  "Because the poorest provinces are large and sparsely populated, that leaves them with about a "
  "third as much infrastructure investment per square kilometre as the least poor, and the gap "
  "has widened over nine years, amplified by the growth of flood control. They complete what they "
  "receive at the same rate as everyone else, so the inequality lies in allocation rather than "
  "execution. Measured against SDG 9's aim of equitable infrastructure and SDG 10's aim of "
  "reducing inequality within countries, population-proportional allocation is not neutral: it "
  "under-serves territory where poverty is concentrated.")


# ---------------------------------------------------------------- build
def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Sans", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.75 * inch, 0.5 * inch,
                      "DPWH Infrastructure Allocation Analysis · data snapshot: third-party "
                      "extraction of the DPWH Transparency Portal")
    canvas.drawRightString(7.75 * inch, 0.5 * inch, f"{doc.page}")
    canvas.restoreState()


doc = BaseDocTemplate(OUT, pagesize=LETTER, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                      topMargin=0.7 * inch, bottomMargin=0.75 * inch,
                      title="Does Infrastructure Money Follow Need?",
                      author="DPWH Infrastructure Allocation Analysis")
frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=footer)])
doc.build(S)
print("wrote", OUT)
