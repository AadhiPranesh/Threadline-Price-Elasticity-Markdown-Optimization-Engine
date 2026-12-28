"""Generate reconciled V7 ER diagram (PNG + editable Draw.io XML + Markdown reconciliation).

Preserves er diagram/final1.drawio.png and writes:
  - er diagram/Threadline_ER_Diagram_V7_Reconciled.png
  - er diagram/Threadline_ER_Diagram_V7_Reconciled.drawio
  - er diagram/ER_Schema_Reconciliation.md
"""
from __future__ import annotations

import html
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ER_DIR = PROJECT_ROOT / "er diagram"
PROV_PATH = PROJECT_ROOT / "data" / "final_dataset" / "synthetic_csv" / "attribute_provenance.csv"

PROV_COLORS = {
    "Original": "#15803D",
    "Derived": "#0369A1",
    "Mixed": "#7C3AED",
    "Synthetic": "#B45309",
    "Synthetic-dependent": "#334155",
}

ENTITIES_META = {
    "DIM_SEASON": {
        "kind": "DIM", "x": 0.4, "y": 4.2, "w": 4.3,
        "uq": "UQ: season_name + season_year",
        "keys": {"season_id": "PK", "season_name": "UQ*", "season_year": "UQ*"},
    },
    "DIM_SEASON_WEEK": {
        "kind": "DIM", "x": 5.3, "y": 3.8, "w": 4.5,
        "uq": "UQ: season_id + week_start_date",
        "keys": {"week_id": "PK", "season_id": "FK,UQ*", "week_start_date": "UQ*"},
    },
    "DIM_PROMOTION": {
        "kind": "DIM", "x": 5.3, "y": 8.0, "w": 4.5,
        "uq": "",
        "keys": {"promo_id": "PK"},
    },
    "DIM_PRODUCT": {
        "kind": "DIM", "x": 5.3, "y": 11.2, "w": 4.5,
        "uq": "",
        "keys": {"style_id": "PK"},
    },
    "DIM_STORE": {
        "kind": "DIM", "x": 5.3, "y": 14.8, "w": 4.5,
        "uq": "UQ: store_code (NULL for store 1000)",
        "keys": {"store_id": "PK", "store_code": "UQ"},
    },
    "FACT_COMPETITOR_PRICE": {
        "kind": "FACT", "x": 11.4, "y": 14.45, "w": 5.2,
        "uq": "UQ: style_id + week_id + competitor_name + market_code",
        "keys": {"comp_price_id": "PK", "style_id": "FK,UQ*", "week_id": "FK,UQ*", "competitor_name": "UQ*", "market_code": "UQ*"},
    },
    "FACT_PROMOTION_STYLE": {
        "kind": "FACT", "x": 11.4, "y": 11.2, "w": 5.2,
        "uq": "UQ: promo_id + style_id + store_id + week_id",
        "keys": {"promo_style_id": "PK", "promo_id": "FK,UQ*", "style_id": "FK,UQ*", "store_id": "FK,UQ*", "week_id": "FK,UQ*"},
    },
    "FACT_PRICE_HISTORY": {
        "kind": "FACT", "x": 11.4, "y": 7.9, "w": 5.2,
        "uq": "PK/UQ: style_id + store_id + week_id",
        "keys": {"style_id": "PK,FK", "store_id": "PK,FK", "week_id": "PK,FK"},
    },
    "FACT_INVENTORY": {
        "kind": "FACT", "x": 11.4, "y": 4.25, "w": 5.2,
        "uq": "UQ: style_id + store_id + week_id",
        "keys": {"inventory_id": "PK", "style_id": "FK,UQ*", "store_id": "FK,UQ*", "week_id": "FK,UQ*"},
    },
    "FACT_WEEKLY_SALES": {
        "kind": "FACT", "x": 11.4, "y": 0.15, "w": 5.2,
        "uq": "UQ: style_id + store_id + week_id",
        "keys": {"sales_id": "PK", "style_id": "FK,UQ*", "store_id": "FK,UQ*", "week_id": "FK,UQ*"},
    },
}


def render_png(prov_df: pd.DataFrame) -> Path:
    fig, ax = plt.subplots(figsize=(17.5, 19.2), dpi=180)
    fig.patch.set_facecolor("#0F172A")
    ax.set_facecolor("#0F172A")
    ax.set_xlim(0, 17.2)
    ax.set_ylim(0, 19.3)
    ax.axis("off")

    # Title & Legend
    ax.text(0.4, 18.75, "THREADLINE | RECONCILED BUSINESS ER DIAGRAM V7.1", fontsize=17, fontweight="bold", color="#F8FAFC")
    ax.text(0.4, 18.40, "Price Elasticity & Markdown Optimization Engine  |  10 Entities  |  73 Approved Attributes  |  Reconciled Physical Schema", fontsize=10.5, color="#94A3B8")

    lx = 0.4
    for cls, col in PROV_COLORS.items():
        cnt = int((prov_df["provenance_classification"] == cls).sum())
        rect = patches.FancyBboxPatch((lx, 17.82), 2.35, 0.36, boxstyle="round,pad=0.04", facecolor=col, edgecolor="none")
        ax.add_patch(rect)
        ax.text(lx + 1.175, 18.00, f"{cls} ({cnt})", ha="center", va="center", fontsize=8.8, fontweight="bold", color="#FFFFFF")
        lx += 2.55

    # Draw entities
    row_h = 0.28
    hdr_h = 0.42
    boxes = {}
    for ent, meta in ENTITIES_META.items():
        sub = prov_df[prov_df["entity"] == ent]
        n_attrs = len(sub)
        total_h = hdr_h + n_attrs * row_h + (0.28 if meta["uq"] else 0.08)
        x, y, w = meta["x"], meta["y"], meta["w"]
        boxes[ent] = (x, y, w, total_h)

        # Card body
        card = patches.FancyBboxPatch((x, y), w, total_h, boxstyle="round,pad=0.02", facecolor="#1E293B", edgecolor="#475569", linewidth=1.2)
        ax.add_patch(card)

        # Header bar
        hdr_color = "#1E40AF" if meta["kind"] == "DIM" else "#0F766E"
        hdr = patches.FancyBboxPatch((x, y + total_h - hdr_h), w, hdr_h, boxstyle="round,pad=0.02", facecolor=hdr_color, edgecolor="none")
        ax.add_patch(hdr)
        ax.text(x + 0.12, y + total_h - hdr_h / 2, f"{ent}  ({n_attrs})", va="center", fontsize=10, fontweight="bold", color="#FFFFFF")

        # Attribute rows
        cur_y = y + total_h - hdr_h - row_h
        for _, r in sub.iterrows():
            attr = r["attribute"]
            dtype = r["data_type"]
            pcls = r["provenance_classification"]
            klabel = meta["keys"].get(attr, "")
            # Subtle divider
            ax.plot([x + 0.05, x + w - 0.05], [cur_y + row_h, cur_y + row_h], color="#334155", linewidth=0.5)
            if klabel:
                kcol = "#F59E0B" if "PK" in klabel else "#38BDF8"
                ax.text(x + 0.10, cur_y + row_h / 2, klabel, va="center", fontsize=7.2, fontweight="bold", color=kcol)
            ax.text(x + 0.72, cur_y + row_h / 2, attr, va="center", fontsize=8.0, color="#F1F5F9", fontweight="bold" if "PK" in klabel else "normal")
            ax.text(x + w - 1.38, cur_y + row_h / 2, dtype, va="center", ha="right", fontsize=7.0, color="#94A3B8")
            badge = patches.FancyBboxPatch((x + w - 1.30, cur_y + 0.04), 1.20, row_h - 0.08, boxstyle="round,pad=0.02", facecolor=PROV_COLORS[pcls], edgecolor="none")
            ax.add_patch(badge)
            short_lbl = {"Synthetic-dependent": "Synth-dep", "Original": "Original", "Derived": "Derived", "Mixed": "Mixed", "Synthetic": "Synthetic"}[pcls]
            ax.text(x + w - 0.70, cur_y + row_h / 2, short_lbl, va="center", ha="center", fontsize=6.6, fontweight="bold", color="#FFFFFF")
            cur_y -= row_h

        if meta["uq"]:
            ax.text(x + 0.12, y + 0.12, meta["uq"], va="center", fontsize=7.0, style="italic", color="#94A3B8")

    # Relationship connectors (parent right -> child left)
    rels = [
        ("DIM_SEASON", "DIM_SEASON_WEEK", "1 : N"),
        ("DIM_PROMOTION", "FACT_PROMOTION_STYLE", "1 : N"),
        ("DIM_PRODUCT", "FACT_COMPETITOR_PRICE", "1 : N"),
        ("DIM_PRODUCT", "FACT_PROMOTION_STYLE", "1 : N"),
        ("DIM_PRODUCT", "FACT_PRICE_HISTORY", "1 : N"),
        ("DIM_PRODUCT", "FACT_INVENTORY", "1 : N"),
        ("DIM_PRODUCT", "FACT_WEEKLY_SALES", "1 : N"),
        ("DIM_STORE", "FACT_PROMOTION_STYLE", "1 : N"),
        ("DIM_STORE", "FACT_PRICE_HISTORY", "1 : N"),
        ("DIM_STORE", "FACT_INVENTORY", "1 : N"),
        ("DIM_STORE", "FACT_WEEKLY_SALES", "1 : N"),
        ("DIM_SEASON_WEEK", "FACT_COMPETITOR_PRICE", "1 : N"),
        ("DIM_SEASON_WEEK", "FACT_PROMOTION_STYLE", "1 : N"),
        ("DIM_SEASON_WEEK", "FACT_PRICE_HISTORY", "1 : N"),
        ("DIM_SEASON_WEEK", "FACT_INVENTORY", "1 : N"),
        ("DIM_SEASON_WEEK", "FACT_WEEKLY_SALES", "1 : N"),
    ]
    colors_rel = {"DIM_SEASON": "#38BDF8", "DIM_PROMOTION": "#FBBF24", "DIM_PRODUCT": "#34D399", "DIM_STORE": "#A78BFA", "DIM_SEASON_WEEK": "#60A5FA"}
    for idx_r, (p_ent, c_ent, card_txt) in enumerate(rels):
        px, py, pw, ph = boxes[p_ent]
        cx, cy, cw, ch = boxes[c_ent]
        x1 = px + pw
        y1 = py + ph * (0.25 + 0.5 * ((idx_r % 5) / 4.0))
        x2 = cx
        y2 = cy + ch * (0.30 + 0.4 * ((idx_r % 4) / 3.0))
        mid_x = (x1 + x2) / 2 + ((idx_r % 5) - 2) * 0.14
        col = colors_rel[p_ent]
        ax.plot([x1, mid_x, mid_x, x2], [y1, y1, y2, y2], color=col, linewidth=1.0, alpha=0.72)
        ax.scatter([x2], [y2], color=col, s=16, zorder=5)

    out_png = ER_DIR / "Threadline_ER_Diagram_V7_Reconciled.png"
    fig.savefig(out_png, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_png


def write_drawio_xml(prov_df: pd.DataFrame) -> Path:
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    cid = 2
    ent_ids = {}
    for ent, meta in ENTITIES_META.items():
        sub = prov_df[prov_df["entity"] == ent]
        ex = int(meta["x"] * 75)
        ey = int((18.0 - meta["y"]) * 75)
        ew = int(meta["w"] * 75)
        eh = 34 + len(sub) * 24 + (20 if meta["uq"] else 4)
        eid = str(cid); cid += 1
        ent_ids[ent] = eid
        fill = "#1E40AF" if meta["kind"] == "DIM" else "#0F766E"
        cells.append(
            f'<mxCell id="{eid}" value="{html.escape(ent)} ({len(sub)})" '
            f'style="swimlane;fontStyle=1;align=center;verticalAlign=top;childLayout=stackLayout;horizontal=1;startSize=30;horizontalStack=0;resizeParent=1;resizeParentMax=0;resizeLast=0;collapsible=0;marginBottom=0;fillColor={fill};fontColor=#FFFFFF;strokeColor=#475569;" '
            f'vertex="1" parent="1"><mxGeometry x="{ex}" y="{ey - eh}" width="{ew}" height="{eh}" as="geometry"/></mxCell>'
        )
        for _, r in sub.iterrows():
            aid = str(cid); cid += 1
            klabel = meta["keys"].get(r["attribute"], "")
            ktxt = f"[{klabel}] " if klabel else ""
            label = f"{ktxt}{r['attribute']} : {r['data_type']} ({r['provenance_classification']})"
            cells.append(
                f'<mxCell id="{aid}" value="{html.escape(label)}" '
                f'style="text;strokeColor=#334155;fillColor=#1E293B;fontColor=#F1F5F9;align=left;verticalAlign=middle;spacingLeft=6;spacingRight=6;overflow=hidden;rotatable=0;points=[[0,0.5],[1,0.5]];portConstraint=eastwest;" '
                f'vertex="1" parent="{eid}"><mxGeometry y="30" width="{ew}" height="24" as="geometry"/></mxCell>'
            )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<mxfile host="app.diagrams.net" agent="Stage10-Reconciler">\n'
        '  <diagram id="threadline-v7-1" name="V7.1 Reconciled">\n'
        '    <mxGraphModel dx="1600" dy="1400" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="1654" pageHeight="1800">\n'
        '      <root>\n        ' + "\n        ".join(cells) + '\n      </root>\n    </mxGraphModel>\n  </diagram>\n</mxfile>\n'
    )
    out_xml = ER_DIR / "Threadline_ER_Diagram_V7_Reconciled.drawio"
    out_xml.write_text(xml, encoding="utf-8")
    return out_xml


def write_reconciliation_md(prov_df: pd.DataFrame) -> Path:
    counts = prov_df["provenance_classification"].value_counts().to_dict()
    md = f"""# Threadline V7.1 ER Diagram & Schema Reconciliation

**Preserved Baseline:** `er diagram/final1.drawio.png` (V7, 72 fields + 2 detached boxes)  
**Reconciled Diagram:** `er diagram/Threadline_ER_Diagram_V7_Reconciled.png` & `.drawio` (V7.1, **10 entities, 73 approved attributes**)  
**Constraint:** Approved physical database schemas in `data/final_dataset/` were NOT modified.

## Reconciled Deltas vs. `final1.drawio.png`

| Item | `final1.drawio.png` (V7) | Reconciled Physical Schema (V7.1) | Resolution |
|---|---|---|---|
| `DIM_STORE.store_code` | Omitted (5 cols in `DIM_STORE`, 72 total) | Present (`int64`, UQ, NULL only for store `1000`; 6 cols, 73 total) | Added `DIM_STORE.store_code` to V7.1 diagram per Stage 3 approval |
| Detached bottom-left boxes | `unit_cost` & `offered_price` floating outside entities | Duplicates of `DIM_PRODUCT.unit_cost` & `FACT_PRICE_HISTORY.offered_price` | Removed detached duplicate boxes in V7.1 |
| `DIM_SEASON` unique keys | `season_name` & `season_year` annotated `UQ*` | Composite unique `(season_name, season_year)` | Clarified `UQ*` as composite key components |
| `FACT_INVENTORY.days_out_of_stock` | Marked `M` (Missing / all NULL) | `Synthetic-dependent` (`1,772,488` populated [95.90%], `75,788` NULL [4.10%]) | Updated provenance badge to `Synthetic-dependent` |
| Provenance classification | 4-letter Stage 3 tags (`D, E, C, M`) | Standardized 5-class lineage (`Original`: {counts.get('Original',0)}, `Derived`: {counts.get('Derived',0)}, `Mixed`: {counts.get('Mixed',0)}, `Synthetic`: {counts.get('Synthetic',0)}, `Synthetic-dependent`: {counts.get('Synthetic-dependent',0)}) | Standardized across ER diagram and provenance CSVs |
"""
    out_md = ER_DIR / "ER_Schema_Reconciliation.md"
    out_md.write_text(md, encoding="utf-8")
    return out_md


def main() -> None:
    prov_df = pd.read_csv(PROV_PATH)
    assert len(prov_df) == 73 and prov_df["entity"].nunique() == 10
    p1 = render_png(prov_df)
    p2 = write_drawio_xml(prov_df)
    p3 = write_reconciliation_md(prov_df)
    print("Generated ER artifacts:", p1, p2, p3)


if __name__ == "__main__":
    main()
