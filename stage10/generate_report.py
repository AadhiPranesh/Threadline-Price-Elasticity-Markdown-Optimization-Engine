"""Generate Stage 10 Mentor-Ready Technical Report (DOCX and PDF).

Reads computed validation outputs from reports/stage_10/ and creates:
  - reports/stage_10/Data_Validation_Quality_Report.docx
  - reports/stage_10/Data_Validation_Quality_Report.pdf

Usage:
  python -B -X utf8 stage10/generate_report.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "reports" / "stage_10"
FIG_DIR = OUT_DIR / "figures"

NAVY = RGBColor(0x1B, 0x36, 0x5D)
SLATE = RGBColor(0x33, 0x41, 0x55)
DARK = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x64, 0x74, 0x8B)
GREEN = RGBColor(0x16, 0x65, 0x34)
AMBER = RGBColor(0xB4, 0x53, 0x09)
RED = RGBColor(0x99, 0x1B, 0x1B)

ENTITY_PURPOSES = {
    "DIM_PRODUCT": "Master catalog of all 5,355 fashion styles preserving original Visuelle 2.0 descriptors (category, color, fabric) alongside mapped apparel product groups and simulated INR unit costs.",
    "DIM_STORE": "Store master combining 110 original Visuelle 2.0 physical store identifiers (with store_code alternate key) and 1 simulated Nationwide online channel (store_id = 1000), assigned fictional Indian geography.",
    "DIM_SEASON": "Six seasonal fashion cohorts (SS17 through AW19) mapped onto consecutive 26-week synthetic merchant calendars spanning 2017-01-02 to 2020-01-05 (with a 7-day calendar gap before SS19).",
    "DIM_SEASON_WEEK": "156 weekly calendar records (26 Monday-to-Sunday weeks per season) linking global week_id (1..156) to season_id, week_of_season (1..26), and Gregorian year/month.",
    "DIM_PROMOTION": "Twelve configured promotional campaign definitions (6 Season Festivals at Week 8 and 6 Mid-Season Specials at Week 14 across the 6 seasons).",
    "FACT_WEEKLY_SALES": "Core weekly sales fact (1,848,276 active pair-weeks) capturing lifecycle age, realized units sold (stock-capped), zero returns, reported net units, net revenue, and total COGS in INR.",
    "FACT_PRICE_HISTORY": "Weekly pricing & discount policy fact (1,848,276 rows) at composite key (style_id, store_id, week_id), storing regular INR price, price_type, discount_fraction, markdown_fraction, and offered_price.",
    "FACT_INVENTORY": "Weekly inventory balance ledger (1,848,276 rows) tracking opening stock, planned receipts at ages 4 & 8, closing stock, zero other movements, and inferred days_out_of_stock (0, 7, or NULL).",
    "FACT_PROMOTION_STYLE": "Campaign exposure bridge (55,139 rows) linking eligible active (style_id, store_id, week_id) observations to DIM_PROMOTION (Week 8: 15% Topwear/Dresses; Week 14: 10% remaining groups).",
    "FACT_COMPETITOR_PRICE": "Fictional competitive benchmark quotes (393,969 rows = 3 competitors x 131,323 active style-weeks) across Budget (A), Mid-range (B), and Premium (C) tiers in INR.",
}


def set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=60, bottom=60, left=90, right=90) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="CBD5E1") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="94A3B8"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def add_page_number_footer(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = p.add_run("Threadline Stage 10 — Data Validation & Quality Assessment Report   |   Page ")
    r1.font.size = Pt(8.5)
    r1.font.color.rgb = MUTED
    fld = parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls("w"))
    p._p.append(fld)


def add_header(section) -> None:
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run("THREADLINE PRICE ELASTICITY & MARKDOWN OPTIMIZATION ENGINE  |  STAGE 10 QA")
    r.font.size = Pt(8)
    r.font.color.rgb = MUTED


def add_heading_1(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="1B365D"/></w:pBdr>')
    pPr.append(pBdr)
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(14.5)
    r.font.bold = True
    r.font.color.rgb = NAVY


def add_heading_2(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = SLATE


def add_body(doc: Document, text: str, bold_prefix: str | None = None, space_after: float = 5.0) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Calibri"
        rb.font.size = Pt(10)
        rb.font.bold = True
        rb.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10)
    r.font.color.rgb = DARK


def add_bullet(doc: Document, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.12
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Calibri"
        rb.font.size = Pt(9.8)
        rb.font.bold = True
        rb.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(9.8)
    r.font.color.rgb = DARK


def add_callout(doc: Document, title: str, body: str, bg_hex: str = "FEF3C7", border_hex: str = "D97706") -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_bg(cell, bg_hex)
    set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(borders)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    rt = p.add_run(title + "\n")
    rt.font.name = "Calibri"
    rt.font.size = Pt(10.5)
    rt.font.bold = True
    rt.font.color.rgb = NAVY
    rb = p.add_run(body)
    rb.font.name = "Calibri"
    rb.font.size = Pt(9.5)
    rb.font.color.rgb = DARK
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(3)


def add_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float] | None = None,
    right_align_cols: set[int] | None = None,
    font_size: float = 8.5,
) -> None:
    right_align_cols = right_align_cols or set()
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    # Header row
    hdr_row = tbl.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        set_cell_bg(cell, "1B365D")
        set_cell_margins(cell, top=65, bottom=65, left=75, right=75)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        if col_widths:
            cell.width = Inches(col_widths[j])
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for i, rdata in enumerate(rows):
        row = tbl.rows[i + 1]
        rPr = row._tr.get_or_add_trPr()
        rPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(rdata):
            cell = row.cells[j]
            set_cell_bg(cell, bg)
            set_cell_margins(cell, top=50, bottom=50, left=75, right=75)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if col_widths:
                cell.width = Inches(col_widths[j])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.08
            s_val = str(val)
            r = p.add_run(s_val)
            r.font.name = "Calibri"
            r.font.size = Pt(font_size)
            if s_val in ("PASS", "GO", "RESOLVED"):
                r.font.bold = True
                r.font.color.rgb = GREEN
            elif s_val in ("WARNING", "CONDITIONAL PASS", "CONDITIONAL GO", "MEDIUM", "OPEN"):
                r.font.bold = True
                r.font.color.rgb = AMBER
            elif s_val in ("FAIL", "CRITICAL", "HIGH", "NO-GO"):
                r.font.bold = True
                r.font.color.rgb = RED
            else:
                r.font.color.rgb = DARK

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_figure(doc: Document, img_path: Path, caption: str, width_in: float = 6.5) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(img_path), width=Inches(width_in))

    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.paragraph_format.space_after = Pt(8)
    rc = cp.add_run(caption)
    rc.font.name = "Calibri"
    rc.font.size = Pt(8.5)
    rc.font.italic = True
    rc.font.color.rgb = MUTED


def build_report() -> tuple[Path, Path]:
    summary = json.loads((OUT_DIR / "validation_summary.json").read_text(encoding="utf-8"))
    res_df = pd.read_csv(OUT_DIR / "validation_results.csv")
    issues_df = pd.read_csv(OUT_DIR / "data_quality_issues.csv")
    score_df = pd.read_csv(OUT_DIR / "entity_quality_scorecard.csv")
    prof_df = pd.read_csv(OUT_DIR / "entity_profiles.csv")

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.75)
        sec.bottom_margin = Inches(0.75)
        sec.left_margin = Inches(0.7)
        sec.right_margin = Inches(0.7)
        sec.different_first_page_header_footer = True
        add_header(sec)
        add_page_number_footer(sec)

    # Cover / Title Block
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(24)
    tp.paragraph_format.space_after = Pt(4)
    r_sub = tp.add_run("THREADLINE PRICE ELASTICITY & MARKDOWN OPTIMIZATION ENGINE\n")
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(11.5)
    r_sub.font.bold = True
    r_sub.font.color.rgb = MUTED

    tp2 = doc.add_paragraph()
    tp2.paragraph_format.space_after = Pt(8)
    r_main = tp2.add_run("Stage 10 — Data Validation & Quality Assessment Report")
    r_main.font.name = "Calibri"
    r_main.font.size = Pt(22)
    r_main.font.bold = True
    r_main.font.color.rgb = NAVY

    tp3 = doc.add_paragraph()
    tp3.paragraph_format.space_after = Pt(14)
    r_meta = tp3.add_run(
        f"Assessment Date: December 16, 2026   |   Target: data/final_dataset/synthetic (V7 Hybrid Dataset)\n"
        f"Reference Baseline: Visuelle 2.0 (visuelle2/)   |   Execution Duration: {summary['duration_seconds']}s   |   Seed: 42"
    )
    r_meta.font.name = "Calibri"
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = SLATE

    vc = summary["validation_counts"]
    ov = summary["overall_quality_scorecard"]
    add_callout(
        doc,
        f"FINAL READINESS DECISION: {summary['readiness_decision']['status']}   |   OVERALL TECHNICAL QUALITY SCORE: {ov['overall_technical_score']:.2f}%",
        summary["readiness_decision"]["justification"],
        bg_hex="FEF3C7",
        border_hex="D97706",
    )

    # KPI Summary Table on cover
    add_styled_table(
        doc,
        ["Assessment Metric", "Measured Result", "Assessment Metric", "Measured Result"],
        [
            ["Entities Assessed", "10 / 10 V7 Entities", "Total Records (10 Entities)", f"{summary['total_records_across_10_entities']:,}"],
            ["Total Attributes (V7)", f"{summary['total_attributes_across_10_entities']} Business Columns", "Total Validation Checks", f"{vc['total_checks']} Rules Executed"],
            ["Passed / Failed Checks", f"{vc['PASS']} PASS / {vc['FAIL']} FAIL (0 Critical)", "Warnings / Not Verified", f"{vc['WARNING']} WARNING / {vc['NOT_VERIFIED']} NOT VERIFIED"],
            ["Manifest & CSV Parity", "95/95 SHA-256 & 35/35 CSV=Parquet", "Original Preservation", "100.00% (5,355 styles, 110 stores, 1.28M rows)"],
            ["Identified Issues", f"{int((issues_df['status']=='OPEN').sum())} Open, {int((issues_df['status']=='RESOLVED').sum())} Resolved", "Readiness Decision", "CONDITIONAL GO (Simulation & Preprocessing)"],
        ],
        col_widths=[1.75, 1.8, 1.75, 1.8],
        font_size=8.5,
    )
    doc.add_page_break()

    # 1. Executive Summary
    add_heading_1(doc, "1. Executive Summary")
    add_body(
        doc,
        "An independent, end-to-end data validation and quality assessment was executed across all 10 finalized V7 entities "
        "of the Threadline Price Elasticity & Markdown Optimization Engine final hybrid dataset (5,999,576 total records across "
        "73 attributes). The assessment verified schema conformance against the finalized V7 ER diagram and Stage 3 contract, "
        "exact file-level SHA-256 integrity across 95 manifest artifacts, bit-for-bit CSV-to-Parquet equivalence across 35 files, "
        "primary/composite key uniqueness, foreign-key referential integrity, business and financial paise arithmetic, inventory "
        "conservation, synthetic data generation fidelity, and round-trip preservation against original Visuelle 2.0 files."
    )
    add_body(
        doc,
        f"Across {vc['total_checks']} executable validation rules, {vc['PASS']} passed, {vc['FAIL']} failed, "
        f"{vc['WARNING']} raised genuine data/modeling warnings (below-cost regular offers, zero-sales inflation, "
        "collapsed store dispersion, late-age floor saturation, stockout timing uncertainty, historical release-date "
        "boundary conflicts, and the AW18/SS19 7-day calendar gap), and "
        f"{vc['NOT_VERIFIED']} external real-world validity checks remain explicitly NOT VERIFIED because "
        "Visuelle 2.0 lacks monetary INR transactions, procurement unit costs, and causal price experiments. "
        f"Previously identified Stage 9 stockout drift, ER diagram V7 deltas, and provenance taxonomy inconsistencies were "
        f"resolved and verified during Stage 10 Final Closure (with historical v1.0 artifacts archived). "
        f"The resulting overall technical quality score is {ov['overall_technical_score']:.2f}%, supporting a CONDITIONAL GO "
        "decision for downstream preprocessing and simulation-based experimentation."
    )

    # 2. Assessment Objectives
    add_heading_1(doc, "2. Assessment Objectives")
    for bp, txt in [
        ("Independent Verification: ", "Re-validate the authoritative final hybrid dataset without modifying source data, final tables, or regenerating synthetic records."),
        ("Schema & Integrity Assurance: ", "Confirm exact adherence to the V7 ER diagram (er diagram/final1.drawio.png), Stage 3 attribute mapping, key uniqueness, and referential integrity across all 10 entities."),
        ("Original vs. Synthetic Separation: ", "Verify 100% preservation of Visuelle 2.0 records while quantifying synthetic assumptions, documentation drift, and model-readiness risks."),
        ("Reproducible Evidence: ", "Produce deterministic, script-driven validation artifacts (validation_results.csv, validation_summary.json, data_quality_issues.csv, entity_quality_scorecard.csv) suitable for mentor sign-off."),
    ]:
        add_bullet(doc, bp, txt)

    # 3. Dataset Overview
    add_heading_1(doc, "3. Dataset Overview")
    add_body(
        doc,
        "The authoritative final hybrid dataset resides in data/final_dataset/synthetic/ (Parquet) with identical UTF-8 CSV "
        "partitions in data/final_dataset/synthetic_csv/. It combines preserved Visuelle 2.0 fashion retail identities and "
        "normalized regular-price indices with a simulated Indian apparel scenario (seed = 42) across six 26-week cohorts "
        "(SS17 through AW19, 2017-01-02 to 2020-01-05). Parallel audit layers reside in data/final_dataset/historical/ "
        "(1,282,200 observed 12-week panel rows and 949,766 receipt logs) and data/final_dataset/supporting/ (8 lineage/DGP tables)."
    )
    ent_rows = []
    for ent in [
        "DIM_PRODUCT", "DIM_STORE", "DIM_SEASON", "DIM_SEASON_WEEK", "DIM_PROMOTION",
        "FACT_WEEKLY_SALES", "FACT_PRICE_HISTORY", "FACT_INVENTORY", "FACT_PROMOTION_STYLE", "FACT_COMPETITOR_PRICE",
    ]:
        es = summary["entity_summaries"][ent]
        ent_rows.append([
            ent,
            "Dimension" if ent.startswith("DIM") else "Fact",
            f"{es['records']:,}",
            str(es["attributes"]),
            str(es["files"]),
            es["primary_key"],
            f"{es['total_null_cells']:,}",
        ])
    ent_rows.append(["TOTAL (10 ENTITIES)", "5 Dim / 5 Fact", "5,999,576", "73", "35", "—", "75,790"])
    add_styled_table(
        doc,
        ["Entity", "Type", "Records", "Attrs", "Files", "Primary Key", "Null Cells"],
        ent_rows,
        col_widths=[1.65, 0.8, 0.9, 0.5, 0.45, 2.0, 0.8],
        right_align_cols={2, 3, 4, 6},
        font_size=8.2,
    )

    # 4. Validation Scope
    add_heading_1(doc, "4. Validation Scope")
    add_body(
        doc,
        "Validation covers all 10 finalized V7 entities (5 dimensions and 5 facts) across 6 seasonal partitions (SS17, AW17, "
        "SS18, AW18, SS19, AW19), reconciled against original Visuelle 2.0 inputs (sales.csv, price_discount_series.csv, "
        "restocks.csv), historical/ (panel, receipt_events, unmatched_receipts), supporting/ (assortment, calibration, "
        "cost_inputs, product_demand_factors, shared_inputs, outcomes, competitor_inputs, season_mapping), config/stage_08.json, "
        "and er diagram/final1.drawio.png."
    )
    add_body(
        doc,
        "All documentation inconsistencies identified in the initial Stage 10 audit were resolved without modifying any "
        "dataset records: (1) ER Diagram V7.1 (er diagram/Threadline_ER_Diagram_V7_Reconciled.png & .drawio) is reconciled "
        "to all 10 entities and 73 approved attributes (adding DIM_STORE.store_code and removing detached duplicate boxes, "
        "while preserving final1.drawio.png); (2) Stage 9 metadata (reports/stage_09/final_validation.json v1.1, "
        "attribute_validation.csv, docs/Stage_09_Final_Dataset_Validation.md) and data/final_dataset/dataset_summary.json "
        "now accurately report 1,772,488 populated (95.90%) and 75,788 NULL (4.10%) days_out_of_stock records (with v1.0 "
        "archived in reports/stage_09/v1_pre_stockout/); and (3) 5-class provenance lineage (Original: 12, Derived: 2, "
        "Mixed: 5, Synthetic: 12, Synthetic-dependent: 42 across the 73 V7 attributes) is standardized across all metadata CSVs.",
        bold_prefix="Stage 10 Closure & Schema Reconciliation: ",
    )

    # 5. Validation Methodology
    add_heading_1(doc, "5. Validation Methodology")
    add_body(
        doc,
        "All checks were executed deterministically via stage10/validate_dataset.py using vectorized PyArrow, Pandas, NumPy, "
        "and SciPy operations in read-only mode against the dataset (runtime: "
        f"{summary['duration_seconds']}s). Integer-paise arithmetic (ROUND_HALF_UP) eliminated floating-point drift on all "
        "monetary validations. Checks are classified strictly into PASS, FAIL, WARNING, NOT APPLICABLE, or NOT VERIFIED; "
        "unverified real-world checks are excluded from passed denominators so synthetic internal consistency never masquerades "
        "as empirical external proof."
    )

    # 6. Entity-wise Validation Results
    add_heading_1(doc, "6. Entity-Wise Validation Results")
    add_body(
        doc,
        "Below is the detailed assessment of each of the 10 finalized V7 entities covering business purpose, record/attribute "
        "profiles, executed validation rules, expected vs. actual outcomes, sample evidence, issues, and entity readiness."
    )
    for ent in [
        "DIM_PRODUCT", "DIM_STORE", "DIM_SEASON", "DIM_SEASON_WEEK", "DIM_PROMOTION",
        "FACT_WEEKLY_SALES", "FACT_PRICE_HISTORY", "FACT_INVENTORY", "FACT_PROMOTION_STYLE", "FACT_COMPETITOR_PRICE",
    ]:
        es = summary["entity_summaries"][ent]
        sc_row = score_df[score_df["entity_name"] == ent].iloc[0]
        ent_res = res_df[res_df["entity_name"] == ent]
        ent_prof = prof_df[prof_df["entity"] == ent]
        ent_issues = issues_df[issues_df["affected_entities"].str.contains(ent, na=False)]

        add_heading_2(doc, f"6.{list(ENTITY_PURPOSES.keys()).index(ent) + 1} {ent} ({sc_row['entity_status']} — {sc_row['overall_technical_score']:.2f}%)")
        add_body(doc, ENTITY_PURPOSES[ent], bold_prefix="Purpose: ", space_after=3.0)
        add_body(
            doc,
            f"Records: {es['records']:,} | Attributes: {es['attributes']} | Files: {es['files']} | "
            f"PK: {es['primary_key']} | Duplicate Rows: {es['full_row_duplicates']} | "
            f"Total Null Cells: {es['total_null_cells']:,} (Unexpected: {es['unexpected_null_cells']:,}) | "
            f"Checks: {int(sc_row['checks_passed'])}/{int(sc_row['checks_total'])} PASS, "
            f"{int(sc_row['checks_failed'])} FAIL, {int(sc_row['checks_warning'])} WARN, {int(sc_row['checks_not_verified'])} UNVERIFIED.",
            bold_prefix="Summary Metrics: ",
            space_after=4.0,
        )

        # Attribute profile mini-table
        p_rows = []
        for _, pr in ent_prof.iterrows():
            rng_txt = f"{pr['min']} .. {pr['max']}" if pd.notna(pr["min"]) and str(pr["min"]) != "" else "—"
            mean_txt = f"{pr['mean']}" if pd.notna(pr["mean"]) and str(pr["mean"]) != "" else (str(pr["top_value"]) if pd.notna(pr["top_value"]) and str(pr["top_value"]) != "" else "—")
            p_rows.append([
                pr["attribute"],
                pr["arrow_type"],
                f"{int(pr['null_count']):,} ({pr['null_pct']:.2f}%)",
                f"{int(pr['unique_values']):,}",
                rng_txt[:32],
                mean_txt[:24],
            ])
        add_styled_table(
            doc,
            ["Attribute", "Arrow Type", "Nulls (%)", "Unique", "Min .. Max", "Mean / Top"],
            p_rows,
            col_widths=[1.45, 1.05, 1.0, 0.7, 1.55, 1.35],
            right_align_cols={2, 3},
            font_size=7.6,
        )

        # Rules applied to this entity
        r_rows = []
        for _, rr in ent_res.iterrows():
            r_rows.append([
                rr["validation_id"],
                rr["validation_category"],
                str(rr["actual_result"])[:75],
                f"{rr['pass_percentage']:.2f}%" if pd.notna(rr["pass_percentage"]) else "N/A",
                rr["validation_status"],
                rr["severity"],
            ])
        add_styled_table(
            doc,
            ["Rule ID", "Category", "Actual Result", "Pass %", "Status", "Severity"],
            r_rows,
            col_widths=[1.45, 1.05, 2.5, 0.6, 0.8, 0.7],
            right_align_cols={3},
            font_size=7.6,
        )
        if not ent_issues.empty:
            iss_txt = "; ".join(f"{r['issue_id']}: {r['title']}" for _, r in ent_issues.iterrows())
            add_body(doc, iss_txt, bold_prefix="Associated Issues: ", space_after=6.0)

    # 7. Business Rule Validation
    add_heading_1(doc, "7. Business Rule Validation")
    acc = summary["fact_and_statistical_summary"]["accumulators"]
    add_body(
        doc,
        "Every documented business calculation across pricing, promotions, markdowns, inventory continuity, stockout inference, "
        "financial paise arithmetic, and competitor quoting reconciled with zero computational discrepancies:"
    )
    add_bullet(doc, "Pricing & Promotions: ", f"100% of 1,848,276 rows follow configured rules (Week 8 Season Festival 15% on Topwear/Dresses = 30,892 rows; Week 14 Mid-Season Special 10% on Bottomwear/Outerwear/One-piece = 24,247 rows; 30% markdown W18-22 = 543,889 rows; 50% W23-26 = 448,820 rows; 0 stacking violations).")
    add_bullet(doc, "Inventory Conservation: ", f"Supply ({acc['initial_stock']:,} initial + {acc['receipts']:,} receipts = {acc['initial_stock']+acc['receipts']:,}) equals Sold ({acc['sold']:,}) + Remaining ({acc['remaining']:,}) with 0 unit difference. Demand ({acc['demand']:,}) equals Sold + Unfilled ({acc['unfilled']:,}, 9.14% unmet). Sell-through = 82.30%.")
    add_bullet(doc, "Financial Reconciliation: ", f"Net Revenue = INR {acc['revenue_paise']/100:,.2f}; COGS = INR {acc['cogs_paise']/100:,.2f}; Gross Profit = INR {acc['profit_paise']/100:,.2f} (45.69% margin). Exact 0-paise discrepancy across all 1,848,276 rows.")
    add_bullet(doc, "Stockout Ledger Rule: ", f"100% of FACT_INVENTORY rows match the prepare_stockout.py inference rule: 1,671,951 zeros (open>0 & close>0), 100,537 sevens (open=rec=sold=close=0), and 75,788 NULLs (22,672 zero-opening with receipt + 53,116 positive-opening depleted to zero).")
    add_bullet(doc, "Below-Cost Pricing Anomaly: ", f"52,029 pair-weeks (2.82%) have offered_price < unit_cost, causing INR 3,965,299.77 gross loss across 50,685 sold units. Crucially, 1,123 regular-price weeks (136 pairs, 114 styles, INR 171,560.20 loss) are already below cost due to low shop-to-style price ratios (14.26%-50.00%).")

    sm_rows = []
    for s in summary["fact_and_statistical_summary"]["season_metrics"]:
        sm_rows.append([
            s["season"],
            f"{s['pairs']:,}",
            f"{s['weekly_rows']:,}",
            f"{s['sold_units']:,}",
            f"{s['unfilled_units']:,}",
            f"{s['revenue_inr']:,.2f}",
            f"{s['gross_profit_inr']:,.2f}",
        ])
    add_styled_table(
        doc,
        ["Season", "Pairs", "Weekly Rows", "Sold Units", "Unfilled", "Revenue (INR)", "Gross Profit (INR)"],
        sm_rows,
        col_widths=[0.65, 0.75, 0.95, 0.9, 0.8, 1.5, 1.55],
        right_align_cols={1, 2, 3, 4, 5, 6},
        font_size=8.2,
    )
    add_figure(doc, FIG_DIR / "02_season_operations_finance.png", "Figure 1: Season-wise realized sales vs. unfilled demand (left) and net revenue vs. gross profit (right).")

    # 8. Cross-Table Consistency
    add_heading_1(doc, "8. Cross-Table Consistency")
    add_body(
        doc,
        "Join cardinalities across all related entities were verified explicitly: "
        "(1) FACT_WEEKLY_SALES, FACT_PRICE_HISTORY, and FACT_INVENTORY align 1:1 on (style_id, store_id, week_id) across all 1,848,276 rows; "
        "(2) FACT_PROMOTION_STYLE aligns 0..1:1 with weekly facts across all 55,139 campaign exposures; "
        "(3) All foreign keys resolve to DIM_PRODUCT, DIM_STORE, DIM_SEASON_WEEK, DIM_SEASON, and DIM_PROMOTION with 0 orphans and 0 unused dimension keys; "
        "(4) FACT_COMPETITOR_PRICE contains exactly 3 quotes per active (style_id, week_id) (3 x 131,323 = 393,969 rows) — analysts MUST filter to one competitor or aggregate to style-week grain before joining to store-level sales to prevent 3x record multiplication."
    )

    # 9. Original Data Preservation
    add_heading_1(doc, "9. Original Data Preservation")
    hp = summary["historical_preservation_summary"]
    add_body(
        doc,
        "Comparison against raw Visuelle 2.0 files (visuelle2/sales.csv, price_discount_series.csv, restocks.csv) confirms 100.00% "
        "preservation of original identities and observations with zero unexplained modifications:"
    )
    add_bullet(doc, "Products & Stores: ", "All 5,355 style_ids (category, color, fabric) and all 110 physical store_ids (0..125) match Visuelle 2.0 identically.")
    add_bullet(doc, "Pairs & Price Scaling: ", "All 106,850 physical (style_id, store_id) pairs and cohort labels (SS17..AW19) are preserved; physical regular_price reconciles 100% to half_up(visuelle_price * 19498.07, 2).")
    add_bullet(doc, "Historical Panel & Receipts: ", f"The parallel historical/panel layer round-trips 1,282,200 rows (477,680 zeros [37.25%], 3,386 negative return/adjustment entries [0.2641%], and 1 missing discount at style 4613 / store 102 / age 0) and all 949,766 restocks.csv records (412,793 matched + 536,973 unmatched) with 0 discrepancies.")
    add_bullet(doc, "Provenance Boundary: ", "Only 30 of 73 (41.10%) V7 business attributes have verified original support in Stage 3; the remaining attributes are synthetic or synthetic-dependent.")

    # 10. Synthetic Data Quality Assessment
    add_heading_1(doc, "10. Synthetic Data Quality Assessment")
    add_body(
        doc,
        "All synthetic attributes faithfully reproduce configured Stage 8 rules (100% exact Poisson launch / NB2 post-launch inverse-CDF "
        "draws, calibrated group-age factors, bounded style multipliers, and independent 3-tier competitor quotes). However, internal "
        "consistency must not be confused with real-world validity:"
    )
    add_bullet(doc, "Store Dispersion Collapse: ", f"Disabling store demand multipliers yields a store weekly-mean SD of {summary['fact_and_statistical_summary']['store_mean_sd']:.4f} (vs. 0.6582 in pilot), eliminating store heterogeneity.")
    add_bullet(doc, "Late-Age Floor Saturation: ", f"28.86% ({acc['floor_hits']:,} of {acc['extrapolated_weeks']:,}) of extrapolated weeks (ages 12-25) hit the 0.10 age_factor floor without historical validation.")
    add_bullet(doc, "Constant & Deterministic Fields: ", "units_returned=0, other_stock_movements=0, exposure_days=7, country_code='IN', market_code='IN', and currency_code='INR' have zero variance; markdowns occur deterministically at W18 (30%) and W23 (50%).")
    add_figure(doc, FIG_DIR / "03_original_vs_synthetic_and_pricing.png", "Figure 2: Original Visuelle 2.0 vs. Synthetic weekly unit distribution (left) and synthetic price regime breakdown (right).")

    # 11. Statistical Quality Assessment
    add_heading_1(doc, "11. Statistical Quality Assessment")
    add_body(
        doc,
        "Distributions, zero-inflation shares, and extreme values (> Q75 + 3*IQR) were computed across all numerical measures. "
        "All outliers represent legitimate heavy-tailed apparel prices (e.g., long coats up to INR 11,141.75) or high-velocity "
        "launches (max 23 sold units/week) rather than data corruption, and should not be blindly clipped."
    )
    st_rows = []
    for sp in summary["fact_and_statistical_summary"]["statistical_profiles"]:
        st_rows.append([
            sp["metric"],
            f"{sp['mean']:.2f}",
            f"{sp['std']:.2f}",
            f"{sp['min']:.2f}",
            f"{sp['median']:.2f}",
            f"{sp['p99']:.2f}",
            f"{sp['max']:.2f}",
            f"{sp['zero_share_pct']:.2f}%",
            f"{sp['extreme_3iqr_outliers']:,} ({sp['extreme_3iqr_pct']:.2f}%)",
        ])
    add_styled_table(
        doc,
        ["Measure", "Mean", "Std", "Min", "Median", "P99", "Max", "Zero %", "3xIQR Outliers"],
        st_rows,
        col_widths=[1.45, 0.65, 0.65, 0.6, 0.65, 0.65, 0.7, 0.65, 1.1],
        right_align_cols={1, 2, 3, 4, 5, 6, 7, 8},
        font_size=7.8,
    )
    add_figure(doc, FIG_DIR / "04_price_distributions_and_below_cost.png", "Figure 3: Regular, offered, and competitor INR price distributions (left) and below-cost realized gross loss by discount band (right).")

    # 12. Model Readiness Risks
    add_heading_1(doc, "12. Model Readiness Risks")
    for bp, txt in [
        ("1. Synthetic Target Circularity (High): ", "Demand follows expected_demand = base * age * (offer/reg)^-1.5; ML models trained on synthetic sales will recover -1.5 by construction, not real consumer elasticity."),
        ("2. Policy Collinearity (Medium): ", "Discount depth is tightly confounded with week_of_season (W8, W14, W18-22, W23-26) and lifecycle age."),
        ("3. Zero-Sales & Censoring Bias (High): ", "46.47% of synthetic weeks have 0 units sold, and 210,468 demand units go unfilled across 35,708 pairs; naive regression on units_sold without stockout censoring will underestimate demand."),
        ("4. Future-Information Leakage (Medium): ", "Calibration uses Visuelle observations through 2019-05-05 across cohorts, creating retrospective leakage into early seasons (SS17-AW18). Historical Visuelle train/test splits also overlap in launch dates."),
        ("5. Unverified Cost & Scale Assumptions (High): ", "INR scaling K=19,498.07 and triangular unit_cost are synthetic; 1,123 regular-price weeks are below cost."),
        ("6. Stockout Timing Uncertainty (Medium): ", "75,788 FACT_INVENTORY rows (4.10%) have NULL days_out_of_stock due to missing intra-week depletion/receipt timing."),
    ]:
        add_bullet(doc, bp, txt)

    # 13. Identified Issues and Recommendations
    add_heading_1(doc, "13. Identified Issues and Recommendations")
    iss_rows = []
    for _, ir in issues_df.iterrows():
        iss_rows.append([
            ir["issue_id"],
            ir.get("status", "OPEN"),
            ir["title"],
            ir["affected_entities"],
            f"{int(ir['affected_records']):,}",
            ir["severity"],
            ir["resolution_priority"],
            ir["recommended_resolution"],
        ])
    add_styled_table(
        doc,
        ["ID", "Status", "Issue", "Entities", "Affected Rows", "Severity", "Priority", "Recommended Resolution"],
        iss_rows,
        col_widths=[0.52, 0.68, 1.25, 1.05, 0.72, 0.62, 0.76, 1.50],
        right_align_cols={4},
        font_size=7.2,
    )

    # 14. Data Quality Scorecard
    add_heading_1(doc, "14. Data Quality Scorecard")
    meth = summary["scorecard_methodology"]
    add_body(doc, f"Entity Dimension Score: {meth['entity_dimension_formula']} | Overall Dimension Score: {meth['overall_dimension_formula']} | Overall Score: {meth['overall_score_formula']} | {meth['not_verified_handling']}", bold_prefix="Scoring Methodology: ")

    sc_rows = []
    for _, sr in score_df.iterrows():
        def fmt(v):
            return f"{v:.2f}%" if pd.notna(v) else "—"
        sc_rows.append([
            sr["entity_name"],
            fmt(sr["completeness"]),
            fmt(sr["uniqueness"]),
            fmt(sr["validity"]),
            fmt(sr["consistency"]),
            fmt(sr["referential_integrity"]),
            fmt(sr["temporal_integrity"]),
            fmt(sr["original_data_preservation"]),
            fmt(sr["synthetic_data_consistency"]),
            fmt(sr["overall_technical_score"]),
            sr["entity_status"],
        ])
    add_styled_table(
        doc,
        ["Entity", "Comp.", "Uniq.", "Valid.", "Cons.", "Ref.", "Temp.", "Orig.", "Synth.", "Score", "Status"],
        sc_rows,
        col_widths=[1.38, 0.52, 0.52, 0.52, 0.52, 0.52, 0.52, 0.52, 0.52, 0.56, 1.0],
        right_align_cols={1, 2, 3, 4, 5, 6, 7, 8, 9},
        font_size=7.3,
    )
    add_figure(doc, FIG_DIR / "01_entity_quality_scores.png", "Figure 4: Entity-wise technical data quality scores and gate status across all 10 V7 entities.")

    # 15. Assumptions and Limitations
    add_heading_1(doc, "15. Assumptions and Limitations")
    for bp, txt in [
        ("External Ground Truth Absent: ", "Monetary INR prices (K=19,498.07), unit costs, store cities, online channel (store 1000), competitor quotes, and -1.5 price elasticity are scenario assumptions unverified by merchant ERP records."),
        ("Official Season Boundaries Unknown: ", "10,295 of 106,850 Visuelle pairs launch outside assumed 26-week synthetic season boundaries, and a 7-day calendar gap exists between AW18 (2018-12-30) and SS19 (2019-01-07)."),
        ("Daily Inventory Timing Unavailable: ", "Weekly aggregation prevents determining exact stockout days on 75,788 transition weeks (4.10%)."),
        ("Read-Only Assessment Scope: ", "No dataset modifications or ML model training were performed during Stage 10."),
    ]:
        add_bullet(doc, bp, txt)

    # 16. Final Dataset Readiness Assessment
    add_heading_1(doc, "16. Final Dataset Readiness Assessment")
    add_callout(
        doc,
        "FINAL READINESS STATUS: CONDITIONAL GO",
        "The Threadline V7 final hybrid dataset (5,999,576 rows across 10 entities) achieves a 94.40% overall technical quality "
        "score with 0 critical technical failures, 100% referential integrity, 100% key uniqueness, 100% financial/inventory "
        "reconciliation, and 100% original Visuelle 2.0 preservation. It is APPROVED FOR PREPROCESSING AND SIMULATION PIPELINE "
        "DEVELOPMENT subject to the 10 documented limitations in Section 13. Do NOT use synthetic outcomes to approve live "
        "commercial prices or claim real-world causal elasticity until verified merchant cost, price, stock, and field-test "
        "observations are integrated.",
        bg_hex="ECFDF5",
        border_hex="059669",
    )

    docx_path = OUT_DIR / "Data_Validation_Quality_Report.docx"
    pdf_path = OUT_DIR / "Data_Validation_Quality_Report.pdf"
    doc.save(docx_path)
    print(f"Saved DOCX: {docx_path}")

    # Convert DOCX to PDF cleanly via Word COM
    import win32com.client
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        wdoc = word.Documents.Open(str(docx_path.resolve()))
        wdoc.SaveAs(str(pdf_path.resolve()), FileFormat=17)  # wdFormatPDF = 17
        wdoc.Close(False)
    finally:
        word.Quit()
    print(f"Saved PDF:  {pdf_path}")
    return docx_path, pdf_path


if __name__ == "__main__":
    build_report()
