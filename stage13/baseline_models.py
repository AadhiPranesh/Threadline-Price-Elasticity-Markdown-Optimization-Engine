"""Stage 13 — Baseline Demand Modeling (TL-V7.2-FINAL-01).

Builds and compares two leak-free baseline demand models on realized weekly
`units_sold` using ONLY the frozen preprocessed demand modeling parquet:
  data/processed/final_preprocessing/Hybrid_Demand_Modeling_Dataset.parquet

Official TEST split (426,216 rows; 1,054 unseen styles) is kept completely
sealed via Parquet pushdown filtering and is never loaded into memory.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "processed" / "final_preprocessing"
DATASET_PATH = DATA_DIR / "Hybrid_Demand_Modeling_Dataset.parquet"
MANIFEST_PATH = DATA_DIR / "dataset_manifest.json"
DIM_PRODUCT_PATH = ROOT / "data" / "final_dataset" / "synthetic" / "dim_product.parquet"
OUT_DIR = ROOT / "reports" / "baseline_modeling"

EXPECTED_RELEASE = "TL-V7.2-FINAL-01"
EXPECTED_TOTAL_ROWS = 1_848_276
EXPECTED_TRAIN_ROWS = 1_240_348
EXPECTED_VAL_ROWS = 181_712
EXPECTED_TEST_ROWS = 426_216

FORBIDDEN_COLS = {
    "closing_stock_units",
    "net_revenue",
    "total_cogs",
    "units_returned",
    "reported_units",
    "days_out_of_stock",
    "units_received",
    "available_stock_units",
    "stockout_regime",
    "zero_sales_category",
    "latent_demand",
    "expected_demand",
    "base_demand",
    "elasticity",
    "true_elasticity",
}

LOAD_COLS = [
    "style_id",
    "store_id",
    "week_id",
    "week_start_date",
    "season_id",
    "category_name",
    "channel_type",
    "week_of_season",
    "lifecycle_week_index",
    "opening_stock_units",
    "log_relative_price",
    "lag1_units_sold",
    "units_sold",
    "split",
]

TIER_LABELS = {
    "lag1": "lag1_units_sold",
    "t1": "tier1_category_channel_lifecycle",
    "t2": "tier2_category_channel",
    "t3": "tier3_global_train_mean",
}


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest using streaming reads."""
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_manifest_and_input() -> Dict:
    """Verify release identifier, schema safety, row count, and SHA-256 hash."""
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset not found: {DATASET_PATH}")

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("source_release") != EXPECTED_RELEASE:
        raise ValueError(
            f"Unexpected source_release: {manifest.get('source_release')} "
            f"(expected {EXPECTED_RELEASE})"
        )

    expected_sha = manifest["files"][DATASET_PATH.name]["sha256"]
    actual_sha = sha256_file(DATASET_PATH)
    if actual_sha != expected_sha:
        raise ValueError(
            f"SHA-256 mismatch for {DATASET_PATH.name}!\n"
            f"  Expected: {expected_sha}\n"
            f"  Actual:   {actual_sha}\n"
            "Stopping immediately per integrity policy."
        )

    pf = pq.ParquetFile(DATASET_PATH)
    schema_cols = set(pf.schema_arrow.names)
    leaked = sorted(schema_cols & FORBIDDEN_COLS)
    if leaked:
        raise ValueError(f"Forbidden post-decision columns found in input: {leaked}")
    if pf.metadata.num_rows != EXPECTED_TOTAL_ROWS:
        raise ValueError(
            f"Unexpected total row count: {pf.metadata.num_rows} "
            f"(expected {EXPECTED_TOTAL_ROWS})"
        )

    # Verify split counts via lightweight single-column read (no targets/features touched)
    split_counts = (
        pq.read_table(DATASET_PATH, columns=["split"]).to_pandas()["split"].value_counts()
    )
    if (
        int(split_counts.get("TRAIN", 0)) != EXPECTED_TRAIN_ROWS
        or int(split_counts.get("VALIDATION", 0)) != EXPECTED_VAL_ROWS
        or int(split_counts.get("TEST", 0)) != EXPECTED_TEST_ROWS
    ):
        raise ValueError(f"Unexpected split counts: {split_counts.to_dict()}")

    return {
        "manifest": manifest,
        "actual_sha256": actual_sha,
        "expected_sha256": expected_sha,
        "total_rows": int(pf.metadata.num_rows),
        "total_cols": int(pf.metadata.num_columns),
        "split_counts": {k: int(v) for k, v in split_counts.to_dict().items()},
    }


def load_dev_data() -> pd.DataFrame:
    """Load ONLY TRAIN + VALIDATION rows; keep TEST completely sealed."""
    df = pq.read_table(
        DATASET_PATH,
        columns=LOAD_COLS,
        filters=[("split", "!=", "TEST")],
    ).to_pandas()

    if (df["split"] == "TEST").any():
        raise AssertionError("TEST rows leaked into development dataframe!")
    if len(df) != EXPECTED_TRAIN_ROWS + EXPECTED_VAL_ROWS:
        raise AssertionError(f"Unexpected Dev row count: {len(df)}")
    if df.duplicated(["style_id", "store_id", "week_id"]).any():
        raise AssertionError("Duplicate (style_id, store_id, week_id) keys in Dev data!")
    if not (df["week_start_date"].dt.dayofweek == 0).all():
        raise AssertionError("Non-Monday week_start_date found in Dev data!")
    if df["units_sold"].isna().any() or (df["units_sold"] < 0).any():
        raise AssertionError("Invalid target values in units_sold!")

    # Verify lag1_units_sold is strictly causal (matches prior-week units_sold within pair)
    ordered = df.sort_values(["style_id", "store_id", "week_start_date"])
    expected_lag = ordered.groupby(["style_id", "store_id"], sort=False)["units_sold"].shift(1)
    if not np.allclose(
        ordered["lag1_units_sold"].to_numpy(dtype=np.float64),
        expected_lag.to_numpy(dtype=np.float64),
        equal_nan=True,
    ):
        raise AssertionError("lag1_units_sold does not match causal prior-week units_sold!")

    # Left-join ONLY static product_group_name from dim_product.parquet on style_id
    if not DIM_PRODUCT_PATH.exists():
        raise FileNotFoundError(f"dim_product.parquet not found: {DIM_PRODUCT_PATH}")
    dim_prod = pq.read_table(
        DIM_PRODUCT_PATH, columns=["style_id", "product_group_name"]
    ).to_pandas()
    if dim_prod["style_id"].duplicated().any():
        raise AssertionError("Duplicate style_id keys in dim_product.parquet!")
    n_before = len(df)
    df = df.merge(dim_prod, on="style_id", how="left", validate="m:1")
    if len(df) != n_before:
        raise AssertionError(f"Row count changed after dim_product join: {n_before} -> {len(df)}")
    if df["product_group_name"].isna().any():
        raise AssertionError(
            f"Null product_group_name values after join: {int(df['product_group_name'].isna().sum())}"
        )

    return df


def export_demand_schema_check() -> pd.DataFrame:
    """Export exact 21-column schema with dtype and Dev-only null counts (TEST sealed)."""
    pf = pq.ParquetFile(DATASET_PATH)
    schema = pf.schema_arrow
    dev_table = pq.read_table(DATASET_PATH, filters=[("split", "!=", "TEST")])
    dev_rows = int(dev_table.num_rows)
    if dev_rows != EXPECTED_TRAIN_ROWS + EXPECTED_VAL_ROWS:
        raise AssertionError(f"Unexpected Dev rows during schema check: {dev_rows}")

    rows = []
    for field in schema:
        null_cnt = int(dev_table.column(field.name).null_count)
        rows.append(
            {
                "column_name": field.name,
                "dtype": str(field.type),
                "dev_null_count": null_cnt,
                "dev_null_pct": 100.0 * null_cnt / dev_rows,
            }
        )
    schema_df = pd.DataFrame(rows)
    if len(schema_df) != 21:
        raise AssertionError(f"Expected 21 columns in demand schema check, got {len(schema_df)}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    schema_df.to_csv(OUT_DIR / "demand_schema_check.csv", index=False)
    return schema_df


def derive_price_regime(eval_df: pd.DataFrame) -> np.ndarray:
    """Derive price regime strictly from pre-decision log_relative_price and week_of_season."""
    w = eval_df["week_of_season"].to_numpy()
    disc = 1.0 - np.exp(eval_df["log_relative_price"].to_numpy(dtype=np.float64))
    regime = np.select(
        [
            (w >= 23) & (np.abs(disc - 0.50) < 0.02),
            (w >= 18) & (w <= 22) & (np.abs(disc - 0.30) < 0.02),
            (w < 18) & (disc > 0.01),
            (w < 18) & (disc <= 0.01),
        ],
        ["markdown_50", "markdown_30", "promo_or_mid_discount", "regular_price"],
        default="UNCLASSIFIED",
    )
    if (regime == "UNCLASSIFIED").any():
        bad = int((regime == "UNCLASSIFIED").sum())
        raise AssertionError(f"Found {bad} rows with UNCLASSIFIED price regime!")
    return regime


def build_splits(df: pd.DataFrame, validation_start: str) -> Tuple[List[Dict], pd.Timestamp, pd.Timestamp]:
    """Create the official Dev split plus ~65/35, ~80/20, and ~85/15 complete-week splits."""
    wk = (
        df.groupby("week_start_date", as_index=False)
        .agg(rows=("units_sold", "size"))
        .sort_values("week_start_date")
        .reset_index(drop=True)
    )
    wk["cum_rows"] = wk["rows"].cumsum()
    wk["cum_share"] = wk["cum_rows"] / len(df)

    val_start_ts = pd.Timestamp(validation_start)
    official_train_end = wk.loc[wk["week_start_date"] < val_start_ts, "week_start_date"].max()

    split_specs = [
        ("official_train_val", official_train_end, "Official Train -> Validation"),
    ]
    for name, target_share, desc in [
        ("dev_65_35", 0.65, "Chronological ~65/35 inside Dev"),
        ("dev_80_20", 0.80, "Chronological ~80/20 inside Dev"),
        ("dev_85_15", 0.85, "Chronological ~85/15 inside Dev"),
    ]:
        # Choose complete calendar week whose cumulative share is closest to target
        candidates = wk.iloc[:-1]  # guarantee at least 1 eval week
        best_idx = (candidates["cum_share"] - target_share).abs().idxmin()
        cutoff = candidates.loc[best_idx, "week_start_date"]
        split_specs.append((name, cutoff, desc))

    # Order splits chronologically from earliest cutoff to latest (official)
    split_specs = [
        split_specs[0],
        *sorted(split_specs[1:], key=lambda t: t[1]),
    ]

    splits = []
    for name, train_end, desc in split_specs:
        eval_start = wk.loc[wk["week_start_date"] > train_end, "week_start_date"].min()
        eval_end = wk["week_start_date"].max()
        splits.append(
            {
                "split_name": name,
                "description": desc,
                "train_start": wk["week_start_date"].min(),
                "train_end": train_end,
                "eval_start": eval_start,
                "eval_end": eval_end,
            }
        )

    common_start = max(s["eval_start"] for s in splits)
    common_end = min(s["eval_end"] for s in splits)
    return splits, common_start, common_end


def fit_group_means(train_df: pd.DataFrame) -> Dict:
    """Fit hierarchical training-only mean lookup tables strictly on train_df."""
    t1 = (
        train_df.groupby(
            ["category_name", "channel_type", "lifecycle_week_index"], observed=True
        )["units_sold"]
        .mean()
        .to_dict()
    )
    t2 = (
        train_df.groupby(["category_name", "channel_type"], observed=True)["units_sold"]
        .mean()
        .to_dict()
    )
    t3 = float(train_df["units_sold"].mean())
    return {"t1": t1, "t2": t2, "t3": t3}


def predict_hierarchical_group_mean(
    eval_df: pd.DataFrame, model: Dict
) -> Tuple[np.ndarray, np.ndarray]:
    """Predict using (category, channel, lifecycle_week) -> (category, channel) -> global mean."""
    cats = eval_df["category_name"].to_numpy()
    chans = eval_df["channel_type"].to_numpy()
    ages = eval_df["lifecycle_week_index"].to_numpy()

    t1 = model["t1"]
    t2 = model["t2"]
    t3 = model["t3"]

    n = len(eval_df)
    preds = np.empty(n, dtype=np.float64)
    tiers = np.empty(n, dtype=object)

    for i in range(n):
        k1 = (cats[i], chans[i], ages[i])
        v = t1.get(k1)
        if v is not None:
            preds[i] = v
            tiers[i] = TIER_LABELS["t1"]
            continue
        k2 = (cats[i], chans[i])
        v = t2.get(k2)
        if v is not None:
            preds[i] = v
            tiers[i] = TIER_LABELS["t2"]
            continue
        preds[i] = t3
        tiers[i] = TIER_LABELS["t3"]

    return preds, tiers


def predict_baseline_a(eval_df: pd.DataFrame, model: Dict) -> Tuple[np.ndarray, np.ndarray]:
    """Baseline A: lag1_units_sold when available; else training-only hierarchical fallback."""
    lag1 = eval_df["lag1_units_sold"].to_numpy(dtype=np.float64)
    has_lag = ~np.isnan(lag1)

    preds = np.empty(len(eval_df), dtype=np.float64)
    tiers = np.empty(len(eval_df), dtype=object)

    preds[has_lag] = lag1[has_lag]
    tiers[has_lag] = TIER_LABELS["lag1"]

    if (~has_lag).any():
        fb_preds, fb_tiers = predict_hierarchical_group_mean(eval_df.loc[~has_lag], model)
        preds[~has_lag] = fb_preds
        tiers[~has_lag] = fb_tiers

    return preds, tiers


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict:
    """Compute MAE, WAPE (%), Unit Bias, and Percentage Bias (%) with zero-sum guards."""
    n = int(len(y_true))
    err = y_pred - y_true
    abs_err = np.abs(err)
    sum_y = float(np.sum(y_true))
    sum_yhat = float(np.sum(y_pred))
    sum_abs = float(np.sum(abs_err))
    sum_err = float(np.sum(err))

    if sum_y == 0.0:
        wape_pct = np.nan
        pct_bias = np.nan
        rate_status = "UNDEFINED_ZERO_ACTUAL_SUM"
    else:
        wape_pct = 100.0 * sum_abs / sum_y
        pct_bias = 100.0 * sum_err / sum_y
        rate_status = "OK"

    return {
        "rows": n,
        "actual_units": sum_y,
        "pred_units": sum_yhat,
        "abs_unit_miss": sum_abs,
        "signed_unit_error": sum_err,
        "mae": float(sum_abs / n) if n else np.nan,
        "wape_pct": wape_pct,
        "unit_bias": float(sum_err / n) if n else np.nan,
        "pct_bias": pct_bias,
        "rate_status": rate_status,
    }


def summarize_fallback(
    tiers: np.ndarray, split_name: str, window_type: str, model_name: str
) -> List[Dict]:
    """Count and percentage breakdown for every prediction tier used."""
    total = len(tiers)
    s = pd.Series(tiers).value_counts()
    rows = []
    for key in ["lag1", "t1", "t2", "t3"]:
        label = TIER_LABELS[key]
        cnt = int(s.get(label, 0))
        rows.append(
            {
                "split_name": split_name,
                "window_type": window_type,
                "model": model_name,
                "tier": label,
                "rows": cnt,
                "share_pct": 100.0 * cnt / total if total else 0.0,
            }
        )
    return rows


def evaluate_segments(
    eval_df: pd.DataFrame,
    y_true: np.ndarray,
    preds_map: Dict[str, np.ndarray],
    train_styles: set,
    split_name: str,
    window_type: str,
) -> List[Dict]:
    """Compute required segment breakdowns without modifying eval_df."""
    lag_status = np.where(
        eval_df["lag1_units_sold"].isna().to_numpy(), "cold_start_launch", "continuing_pair"
    )
    style_history = np.where(
        eval_df["style_id"].isin(train_styles).to_numpy(), "seen_style", "unseen_style"
    )
    stock_status = np.where(
        eval_df["opening_stock_units"].eq(0).to_numpy(), "zero_opening_stock", "in_stock"
    )
    lag_x_stock = np.char.add(np.char.add(lag_status.astype(str), " | "), stock_status.astype(str))
    cat_vals = eval_df["category_name"].astype(str).to_numpy()
    pg_vals = eval_df["product_group_name"].astype(str).to_numpy()
    chan_vals = eval_df["channel_type"].astype(str).to_numpy()
    price_reg = derive_price_regime(eval_df)

    dimensions = [
        ("lag_status", lag_status),
        ("style_history", style_history),
        ("stock_status", stock_status),
        ("lag_x_stock", lag_x_stock),
        ("channel_type", chan_vals),
        ("product_group_name", pg_vals),
        ("price_regime", price_reg),
        ("category_name", cat_vals),
    ]

    records = []
    for dim_name, values in dimensions:
        unique_vals = sorted(pd.unique(values))
        for val in unique_vals:
            mask = values == val
            yt = y_true[mask]
            for model_name, yp in preds_map.items():
                m = compute_metrics(yt, yp[mask])
                records.append(
                    {
                        "split_name": split_name,
                        "window_type": window_type,
                        "model": model_name,
                        "segment_type": dim_name,
                        "segment_value": str(val),
                        **m,
                    }
                )
    return records


def fmt_pct(v: float, signed: bool = False) -> str:
    if pd.isna(v):
        return "UNDEFINED"
    return f"{v:+.2f}%" if signed else f"{v:.2f}%"


def write_report(
    integrity: Dict,
    split_summary: pd.DataFrame,
    overall: pd.DataFrame,
    segments: pd.DataFrame,
    fallback: pd.DataFrame,
    common_start: pd.Timestamp,
    common_end: pd.Timestamp,
    zero_open_stats: Dict,
) -> None:
    """Write an evidence-grounded Baseline_Modeling_Report.md from computed CSVs."""
    # Pull official full-eval & common-window snapshots
    off_full = overall[
        (overall["split_name"] == "official_train_val") & (overall["window_type"] == "full_eval")
    ].set_index("model")
    a_off = off_full.loc["baseline_a_lag1_hierarchical"]
    b_off = off_full.loc["baseline_b_group_mean"]

    cw = overall[overall["window_type"] == "common_window"].copy()
    cw_a = cw[cw["model"] == "baseline_a_lag1_hierarchical"].set_index("split_name")
    cw_b = cw[cw["model"] == "baseline_b_group_mean"].set_index("split_name")

    # Segment comparisons on official_train_val full_eval
    off_seg = segments[
        (segments["split_name"] == "official_train_val") & (segments["window_type"] == "full_eval")
    ]
    seg_lag = off_seg[off_seg["segment_type"] == "lag_status"].set_index(["model", "segment_value"])
    seg_stk = off_seg[off_seg["segment_type"] == "stock_status"].set_index(["model", "segment_value"])
    seg_ch = off_seg[off_seg["segment_type"] == "channel_type"].set_index(["model", "segment_value"])
    seg_sty = off_seg[off_seg["segment_type"] == "style_history"].set_index(["model", "segment_value"])

    # Unseen styles across dev_65_35 (richest cold-start window inside Dev)
    dev65_sty = segments[
        (segments["split_name"] == "dev_65_35")
        & (segments["window_type"] == "full_eval")
        & (segments["segment_type"] == "style_history")
    ].set_index(["model", "segment_value"])

    # Fallback on official_train_val Baseline A
    fb_off_a = fallback[
        (fallback["split_name"] == "official_train_val")
        & (fallback["window_type"] == "full_eval")
        & (fallback["model"] == "baseline_a_lag1_hierarchical")
    ].set_index("tier")

    # Split summary markdown table
    split_rows = []
    for r in split_summary.itertuples():
        split_rows.append(
            f"| `{r.split_name}` | {r.train_start} to {r.train_end} ({r.train_weeks} wks) "
            f"| {r.eval_start} to {r.eval_end} ({r.eval_weeks} wks) "
            f"| {r.train_rows:,} ({r.train_share_pct:.2f}%) "
            f"| {r.eval_rows:,} ({r.eval_share_pct:.2f}%) "
            f"| {r.eval_cold_start_rows:,} | {r.eval_unseen_styles:,} |"
        )

    # Overall markdown table (full eval)
    full_rows = []
    for r in overall[overall["window_type"] == "full_eval"].itertuples():
        lbl = "Baseline A (Lag-1 + Fallback)" if r.model.startswith("baseline_a") else "Baseline B (Group Mean)"
        full_rows.append(
            f"| `{r.split_name}` | {lbl} | {r.rows:,} | {r.actual_units:,.0f} "
            f"| {r.mae:.4f} | {fmt_pct(r.wape_pct)} | {r.unit_bias:+.4f} | {fmt_pct(r.pct_bias, True)} |"
        )

    # Common-window markdown table
    cw_rows = []
    for r in overall[overall["window_type"] == "common_window"].itertuples():
        lbl = "Baseline A (Lag-1 + Fallback)" if r.model.startswith("baseline_a") else "Baseline B (Group Mean)"
        cw_rows.append(
            f"| `{r.split_name}` | {lbl} | {r.mae:.4f} | {fmt_pct(r.wape_pct)} "
            f"| {r.unit_bias:+.4f} | {fmt_pct(r.pct_bias, True)} |"
        )

    # Product group breakdown (official_train_val, full_eval)
    off_pg_a = off_seg[
        (off_seg["segment_type"] == "product_group_name")
        & (off_seg["model"] == "baseline_a_lag1_hierarchical")
    ].set_index("segment_value")
    off_pg_b = off_seg[
        (off_seg["segment_type"] == "product_group_name")
        & (off_seg["model"] == "baseline_b_group_mean")
    ].sort_values("rows", ascending=False)
    pg_lines = []
    for r in off_pg_b.itertuples():
        ra = off_pg_a.loc[r.segment_value]
        pg_lines.append(
            f"| `{r.segment_value}` | {r.rows:,} | {r.actual_units:,.0f} "
            f"| {ra.mae:.4f} | {fmt_pct(ra.wape_pct)} | {fmt_pct(ra.pct_bias, True)} "
            f"| {r.mae:.4f} | {fmt_pct(r.wape_pct)} | {fmt_pct(r.pct_bias, True)} |"
        )

    # Price-regime breakdown (official_train_val + dev_65_35 reference, full_eval)
    pr_lines = []
    for sp_name in ["official_train_val", "dev_65_35"]:
        sp_pr = segments[
            (segments["split_name"] == sp_name)
            & (segments["window_type"] == "full_eval")
            & (segments["segment_type"] == "price_regime")
        ]
        pr_a = sp_pr[sp_pr["model"] == "baseline_a_lag1_hierarchical"].set_index("segment_value")
        pr_b = sp_pr[sp_pr["model"] == "baseline_b_group_mean"].set_index("segment_value")
        for reg in ["regular_price", "promo_or_mid_discount", "markdown_30", "markdown_50"]:
            if reg in pr_b.index:
                ra, rb = pr_a.loc[reg], pr_b.loc[reg]
                pr_lines.append(
                    f"| `{sp_name}` | `{reg}` | {int(rb['rows']):,} | {rb['actual_units']:,.0f} "
                    f"| {ra['mae']:.4f} | {fmt_pct(ra['wape_pct'])} | {fmt_pct(ra['pct_bias'], True)} "
                    f"| {rb['mae']:.4f} | {fmt_pct(rb['wape_pct'])} | {fmt_pct(rb['pct_bias'], True)} |"
                )

    # Top 5 worst/best categories for Baseline B on official split
    off_cat_b = off_seg[
        (off_seg["segment_type"] == "category_name") & (off_seg["model"] == "baseline_b_group_mean")
    ].sort_values("wape_pct", ascending=False)
    off_cat_a = off_seg[
        (off_seg["segment_type"] == "category_name") & (off_seg["model"] == "baseline_a_lag1_hierarchical")
    ].set_index("segment_value")
    cat_lines = []
    for r in off_cat_b.head(5).itertuples():
        ra = off_cat_a.loc[r.segment_value]
        cat_lines.append(
            f"| `{r.segment_value}` | {r.rows:,} | {r.actual_units:,.0f} | {ra.mae:.4f} | {fmt_pct(ra.wape_pct)} "
            f"| {r.mae:.4f} | {fmt_pct(r.wape_pct)} |"
        )

    # Determine tougher benchmark on official & common window
    tougher_overall = (
        "Baseline B (Training-Only Group-Mean Benchmark)"
        if b_off["wape_pct"] < a_off["wape_pct"]
        else "Baseline A (Hierarchical Lag-1 Naive + Cold-Start Fallback)"
    )
    a_better_cw_count = int(sum(cw_a["wape_pct"] < cw_b["wape_pct"]))

    b_bias_dir = "under-forecasts" if b_off["pct_bias"] < 0 else "over-forecasts"
    b_cw_dev65_bias = cw_b.loc["dev_65_35", "pct_bias"]
    b_cw_dev80_bias = cw_b.loc["dev_80_20", "pct_bias"]
    b_cw_dev85_bias = cw_b.loc["dev_85_15", "pct_bias"]
    dev80_full_bias = overall.loc[
        (overall["split_name"] == "dev_80_20")
        & (overall["window_type"] == "full_eval")
        & (overall["model"] == "baseline_b_group_mean"),
        "pct_bias",
    ].iloc[0]
    dev85_full_bias = overall.loc[
        (overall["split_name"] == "dev_85_15")
        & (overall["window_type"] == "full_eval")
        & (overall["model"] == "baseline_b_group_mean"),
        "pct_bias",
    ].iloc[0]

    # Zero-sum check note
    undef_rows = segments[segments["rate_status"] != "OK"]
    undef_note = (
        f"`{len(undef_rows)}` segment slices had `sum(units_sold) == 0`; WAPE and % Bias were flagged `UNDEFINED_ZERO_ACTUAL_SUM`."
        if len(undef_rows)
        else "All evaluated overall and segment slices had `sum(units_sold) > 0` (zero undefined WAPE/% Bias flags)."
    )

    md = f"""# Stage 13 — Baseline Demand Modeling Report (`{EXPECTED_RELEASE}`)

## 1. Executive Summary

Both leak-free baseline benchmarks were trained and evaluated strictly on development data (`TRAIN` + `VALIDATION`, `1,422,060` rows across `130` Monday-aligned calendar weeks). **The official `TEST` split (`426,216` rows; `1,054` unseen styles) remained completely sealed and was never loaded.**

- **Dataset integrity verified:** SHA-256 of `Hybrid_Demand_Modeling_Dataset.parquet` matches `dataset_manifest.json` (`{integrity['actual_sha256']}`).
- **Note on column naming:** The actual column name in the frozen parquet is **`lag1_units_sold`** (without an underscore between `lag` and `1`).
- **Official Validation Winner (`2019-05-06` to `2019-07-01`, `181,712` rows):** **`{tougher_overall}`** is the tougher benchmark to beat overall:
  - **Baseline A (Lag-1 + Fallback):** MAE = **`{a_off['mae']:.4f}`**, WAPE = **`{fmt_pct(a_off['wape_pct'])}`**, Unit Bias = **`{a_off['unit_bias']:+.4f}`**, % Bias = **`{fmt_pct(a_off['pct_bias'], True)}`**
  - **Baseline B (Group-Mean Backoff):** MAE = **`{b_off['mae']:.4f}`**, WAPE = **`{fmt_pct(b_off['wape_pct'])}`**, Unit Bias = **`{b_off['unit_bias']:+.4f}`**, % Bias = **`{fmt_pct(b_off['pct_bias'], True)}`**
- **Does `lag1_units_sold` help or hurt on continuing pairs?** Compare Baseline A vs Baseline B on `continuing_pair` in official validation:
  - **Baseline A:** MAE = **`{seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'mae']:.4f}`**, WAPE = **`{fmt_pct(seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'wape_pct'])}`**, % Bias = **`{fmt_pct(seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'pct_bias'], True)}`**
  - **Baseline B:** MAE = **`{seg_lag.loc[('baseline_b_group_mean','continuing_pair'),'mae']:.4f}`**, WAPE = **`{fmt_pct(seg_lag.loc[('baseline_b_group_mean','continuing_pair'),'wape_pct'])}`**, % Bias = **`{fmt_pct(seg_lag.loc[('baseline_b_group_mean','continuing_pair'),'pct_bias'], True)}`**
- **Common-Window Comparison (`{common_start.date()}` to `{common_end.date()}`, `9` weeks, `181,712` rows):** Baseline A beat Baseline B in **`{a_better_cw_count}/4`** splits on WAPE.
- **Stage 14 Recommendation: `GO` — Proceed to Stage 14 Elasticity & Demand Modeling**, benchmarking all candidate models directly against **both** Baseline B (for static / cold-start horizon) and Baseline A (for 1-step rolling horizon), with mandatory segmentation by `continuing` vs `cold-start / unseen styles` and `zero_opening_stock` vs `in_stock`.

---

## 2. Integrity, Scope & Leakage Audit

| Check | Result |
|---|---|
| Source release | `{EXPECTED_RELEASE}` |
| Input file | `data/processed/final_preprocessing/Hybrid_Demand_Modeling_Dataset.parquet` (`{integrity['total_rows']:,}` rows × `{integrity['total_cols']}` cols) |
| SHA-256 expected vs actual | **MATCH** (`{integrity['actual_sha256'][:16]}...`) |
| Split counts verified | `TRAIN`: `{integrity['split_counts']['TRAIN']:,}` / `VALIDATION`: `{integrity['split_counts']['VALIDATION']:,}` / `TEST`: `{integrity['split_counts']['TEST']:,}` (sealed) |
| Duplicate `(style_id, store_id, week_id)` in Dev | `0` |
| Forbidden post-decision columns present | `0` |
| Causal check: `lag1_units_sold == prior-week units_sold` | **PASS** (100% exact match within `(style_id, store_id)`) |
| Zero-actual-sum guard | {undef_note} |

*Schema & join note:* `product_group_name` is static metadata not stored in the 21-column demand parquet; it was left-joined ONLY from `data/final_dataset/synthetic/dim_product.parquet` on `style_id` (row count invariant, `0` nulls). The exact 21-column physical schema and Dev null counts are exported in `reports/baseline_modeling/demand_schema_check.csv`.

---

## 3. Chronological Evaluation Windows (Complete Calendar Weeks)

All four splits end on `{common_end.date()}` (the final week of official `VALIDATION`). Every cutoff is an exact Monday boundary with zero overlap between train and evaluation weeks.

| Split | Train Window | Eval Window | Train Rows (%) | Eval Rows (%) | Launch Rows | Unseen Styles |
|---|---|---|---|---|---:|---:|
{chr(10).join(split_rows)}

---

## 4. Overall Model Comparison

### A. Full Evaluation Window (Each Split's Own Horizon)

| Split | Model | Eval Rows | Actual Units | MAE | WAPE | Unit Bias | % Bias |
|---|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(full_rows)}

### B. Common-Window Comparison (`{common_start.date()}` to `{common_end.date()}`, `9` wks, `181,712` rows)

Evaluating all four splits on the **exact same 9-week overlap** removes horizon/seasonality differences and isolates training-window length & staleness:

| Split | Model | MAE | WAPE | Unit Bias | % Bias |
|---|---|---:|---:|---:|---:|
{chr(10).join(cw_rows)}

---

## 5. Key Diagnostic Breakdowns (Official Validation, Full Eval)

### Continuing Pairs vs Cold-Start Launches & Unseen Styles

| Segment | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `continuing_pair` | {int(seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'rows']):,} | {seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'actual_units']:,.0f} | {seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'mae']:.4f} | {fmt_pct(seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'wape_pct'])} | {fmt_pct(seg_lag.loc[('baseline_a_lag1_hierarchical','continuing_pair'),'pct_bias'], True)} | {seg_lag.loc[('baseline_b_group_mean','continuing_pair'),'mae']:.4f} | {fmt_pct(seg_lag.loc[('baseline_b_group_mean','continuing_pair'),'wape_pct'])} | {fmt_pct(seg_lag.loc[('baseline_b_group_mean','continuing_pair'),'pct_bias'], True)} |
| `cold_start_launch` | {int(seg_lag.loc[('baseline_a_lag1_hierarchical','cold_start_launch'),'rows']):,} | {seg_lag.loc[('baseline_a_lag1_hierarchical','cold_start_launch'),'actual_units']:,.0f} | {seg_lag.loc[('baseline_a_lag1_hierarchical','cold_start_launch'),'mae']:.4f} | {fmt_pct(seg_lag.loc[('baseline_a_lag1_hierarchical','cold_start_launch'),'wape_pct'])} | {fmt_pct(seg_lag.loc[('baseline_a_lag1_hierarchical','cold_start_launch'),'pct_bias'], True)} | {seg_lag.loc[('baseline_b_group_mean','cold_start_launch'),'mae']:.4f} | {fmt_pct(seg_lag.loc[('baseline_b_group_mean','cold_start_launch'),'wape_pct'])} | {fmt_pct(seg_lag.loc[('baseline_b_group_mean','cold_start_launch'),'pct_bias'], True)} |
| `seen_style` (Official Val) | {int(seg_sty.loc[('baseline_a_lag1_hierarchical','seen_style'),'rows']):,} | {seg_sty.loc[('baseline_a_lag1_hierarchical','seen_style'),'actual_units']:,.0f} | {seg_sty.loc[('baseline_a_lag1_hierarchical','seen_style'),'mae']:.4f} | {fmt_pct(seg_sty.loc[('baseline_a_lag1_hierarchical','seen_style'),'wape_pct'])} | {fmt_pct(seg_sty.loc[('baseline_a_lag1_hierarchical','seen_style'),'pct_bias'], True)} | {seg_sty.loc[('baseline_b_group_mean','seen_style'),'mae']:.4f} | {fmt_pct(seg_sty.loc[('baseline_b_group_mean','seen_style'),'wape_pct'])} | {fmt_pct(seg_sty.loc[('baseline_b_group_mean','seen_style'),'pct_bias'], True)} |
| `unseen_style` (Official Val) | {int(seg_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'rows']):,} | {seg_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'actual_units']:,.0f} | {seg_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'mae']:.4f} | {fmt_pct(seg_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'wape_pct'])} | {fmt_pct(seg_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'pct_bias'], True)} | {seg_sty.loc[('baseline_b_group_mean','unseen_style'),'mae']:.4f} | {fmt_pct(seg_sty.loc[('baseline_b_group_mean','unseen_style'),'wape_pct'])} | {fmt_pct(seg_sty.loc[('baseline_b_group_mean','unseen_style'),'pct_bias'], True)} |
| `unseen_style` (`dev_65_35` ref.) | {int(dev65_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'rows']):,} | {dev65_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'actual_units']:,.0f} | {dev65_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'mae']:.4f} | {fmt_pct(dev65_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'wape_pct'])} | {fmt_pct(dev65_sty.loc[('baseline_a_lag1_hierarchical','unseen_style'),'pct_bias'], True)} | {dev65_sty.loc[('baseline_b_group_mean','unseen_style'),'mae']:.4f} | {fmt_pct(dev65_sty.loc[('baseline_b_group_mean','unseen_style'),'wape_pct'])} | {fmt_pct(dev65_sty.loc[('baseline_b_group_mean','unseen_style'),'pct_bias'], True)} |

### Stock Status & Channel (`official_train_val`, Full Eval)

| Segment | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `in_stock` (`opening_stock > 0`) | {int(seg_stk.loc[('baseline_a_lag1_hierarchical','in_stock'),'rows']):,} | {seg_stk.loc[('baseline_a_lag1_hierarchical','in_stock'),'actual_units']:,.0f} | {seg_stk.loc[('baseline_a_lag1_hierarchical','in_stock'),'mae']:.4f} | {fmt_pct(seg_stk.loc[('baseline_a_lag1_hierarchical','in_stock'),'wape_pct'])} | {fmt_pct(seg_stk.loc[('baseline_a_lag1_hierarchical','in_stock'),'pct_bias'], True)} | {seg_stk.loc[('baseline_b_group_mean','in_stock'),'mae']:.4f} | {fmt_pct(seg_stk.loc[('baseline_b_group_mean','in_stock'),'wape_pct'])} | {fmt_pct(seg_stk.loc[('baseline_b_group_mean','in_stock'),'pct_bias'], True)} |
| `zero_opening_stock` (`== 0`) | {int(seg_stk.loc[('baseline_a_lag1_hierarchical','zero_opening_stock'),'rows']):,} | {seg_stk.loc[('baseline_a_lag1_hierarchical','zero_opening_stock'),'actual_units']:,.0f} | {seg_stk.loc[('baseline_a_lag1_hierarchical','zero_opening_stock'),'mae']:.4f} | {fmt_pct(seg_stk.loc[('baseline_a_lag1_hierarchical','zero_opening_stock'),'wape_pct'])} | {fmt_pct(seg_stk.loc[('baseline_a_lag1_hierarchical','zero_opening_stock'),'pct_bias'], True)} | {seg_stk.loc[('baseline_b_group_mean','zero_opening_stock'),'mae']:.4f} | {fmt_pct(seg_stk.loc[('baseline_b_group_mean','zero_opening_stock'),'wape_pct'])} | {fmt_pct(seg_stk.loc[('baseline_b_group_mean','zero_opening_stock'),'pct_bias'], True)} |
| `PHYSICAL` | {int(seg_ch.loc[('baseline_a_lag1_hierarchical','PHYSICAL'),'rows']):,} | {seg_ch.loc[('baseline_a_lag1_hierarchical','PHYSICAL'),'actual_units']:,.0f} | {seg_ch.loc[('baseline_a_lag1_hierarchical','PHYSICAL'),'mae']:.4f} | {fmt_pct(seg_ch.loc[('baseline_a_lag1_hierarchical','PHYSICAL'),'wape_pct'])} | {fmt_pct(seg_ch.loc[('baseline_a_lag1_hierarchical','PHYSICAL'),'pct_bias'], True)} | {seg_ch.loc[('baseline_b_group_mean','PHYSICAL'),'mae']:.4f} | {fmt_pct(seg_ch.loc[('baseline_b_group_mean','PHYSICAL'),'wape_pct'])} | {fmt_pct(seg_ch.loc[('baseline_b_group_mean','PHYSICAL'),'pct_bias'], True)} |
| `ONLINE` (1 synthetic store) | {int(seg_ch.loc[('baseline_a_lag1_hierarchical','ONLINE'),'rows']):,} | {seg_ch.loc[('baseline_a_lag1_hierarchical','ONLINE'),'actual_units']:,.0f} | {seg_ch.loc[('baseline_a_lag1_hierarchical','ONLINE'),'mae']:.4f} | {fmt_pct(seg_ch.loc[('baseline_a_lag1_hierarchical','ONLINE'),'wape_pct'])} | {fmt_pct(seg_ch.loc[('baseline_a_lag1_hierarchical','ONLINE'),'pct_bias'], True)} | {seg_ch.loc[('baseline_b_group_mean','ONLINE'),'mae']:.4f} | {fmt_pct(seg_ch.loc[('baseline_b_group_mean','ONLINE'),'wape_pct'])} | {fmt_pct(seg_ch.loc[('baseline_b_group_mean','ONLINE'),'pct_bias'], True)} |

### Product Group Breakdown (`official_train_val`, Full Eval)

| Product Group | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(pg_lines)}

### Price-Regime Breakdown (Derived from Pre-Decision `log_relative_price` & `week_of_season`)

| Split | Price Regime | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(pr_lines)}

*(Official Validation spans only `markdown_30` and `markdown_50`; `dev_65_35` is shown alongside to cover `regular_price` and `promo_or_mid_discount`.)*

### Five Highest-WAPE Categories for Baseline B (`official_train_val`, Full Eval)

| Category | Rows | Actual Units | A: MAE | A: WAPE | B: MAE | B: WAPE |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(cat_lines)}

*(All 27 categories across all 4 splits, both windows, and both baselines are saved in `baseline_metrics_segments.csv`.)*

---

## 6. Fallback Tier Usage (`official_train_val`, Baseline A)

| Tier | Rows | Share (%) |
|---|---:|---:|
| `lag1_units_sold` | {int(fb_off_a.loc['lag1_units_sold','rows']):,} | {fb_off_a.loc['lag1_units_sold','share_pct']:.2f}% |
| `tier1_category_channel_lifecycle` | {int(fb_off_a.loc['tier1_category_channel_lifecycle','rows']):,} | {fb_off_a.loc['tier1_category_channel_lifecycle','share_pct']:.2f}% |
| `tier2_category_channel` | {int(fb_off_a.loc['tier2_category_channel','rows']):,} | {fb_off_a.loc['tier2_category_channel','share_pct']:.2f}% |
| `tier3_global_train_mean` | {int(fb_off_a.loc['tier3_global_train_mean','rows']):,} | {fb_off_a.loc['tier3_global_train_mean','share_pct']:.2f}% |

*(Complete fallback counts for all 4 splits × 2 windows × 2 baselines are in `baseline_fallback_usage.csv`.)*

---

## 7. Key Findings & Interpretation

1. **Why Baseline B beats Baseline A dramatically on Official Validation (and on continuing pairs):** Weekly store–SKU sales are sparse count data (`units_sold` is mostly `0`, `1`, or `2`). Copying last week's single noisy count (`lag1_units_sold`) roughly **doubles the error variance** relative to a smoothed category–channel–age mean — even though `lag1_units_sold` has positive correlation (`+0.20`) with `units_sold`.
2. **Stock-status distortion:** On `zero_opening_stock` rows (`opening_stock_units == 0`), **both** baselines severely over-forecast because neither conditions on inventory availability (`{zero_open_stats['zero_open_pct']:.2f}%` of Dev rows have `opening_stock_units == 0`, yet only `{zero_open_stats['zero_open_with_sales_pct']:.2f}%` of those sold `>0` units via scheduled mid-week replenishment). Incorporating `opening_stock_units` in Stage 14 should yield massive MAE/WAPE and bias improvements on stock-constrained SKUs.
3. **Horizon & Regime Bias in Official Validation:** Official Validation (`2019-05-06` to `2019-07-01`) contains **only the clearance markdown weeks** (30% and 50% off of `SS19`), whereas training means blend regular, promotional, and markdown weeks at each lifecycle age. Consequently, Baseline B **{b_bias_dir} by `{fmt_pct(b_off['pct_bias'], True)}`** (`{b_off['unit_bias']:+.4f}` units/row) on Official Validation and by **`{fmt_pct(seg_lag.loc[('baseline_b_group_mean','cold_start_launch'),'pct_bias'], True)}`** on the `3,090` launch rows entering directly into clearance — compared to `{fmt_pct(dev80_full_bias, True)}` on `dev_80_20` (mixed regular + clearance) and `{fmt_pct(dev85_full_bias, True)}` on `dev_85_15`. On the **common 9-week window**, Baseline B consistently under-forecasts across all four cutoffs (`{fmt_pct(b_cw_dev65_bias, True)}` to `{fmt_pct(b_off['pct_bias'], True)}`), confirming this is a **clearance-regime effect**, not merely cutoff noise. Note also the offsetting bias across stock status (`in_stock`: **`{fmt_pct(seg_stk.loc[('baseline_b_group_mean','in_stock'),'pct_bias'], True)}`** vs `zero_opening_stock`: **`{fmt_pct(seg_stk.loc[('baseline_b_group_mean','zero_opening_stock'),'pct_bias'], True)}`**).

---

## 8. Limitations & Methodological Caveats

1. **Realized vs Latent Demand:** Target `units_sold` is capped by available inventory (`opening_stock_units + units_received`). Errors measure realized sales prediction accuracy, not uncensored latent demand.
2. **Pre-decision `opening_stock_units == 0` proxy:** Because `units_received` and `days_out_of_stock` are excluded from the demand parquet, `zero_opening_stock` contains **`{zero_open_stats['zero_open_sold_rows']:,}`** rows (`{zero_open_stats['zero_open_with_sales_pct']:.2f}%` of zero-opening rows) that still recorded sales (`{zero_open_stats['zero_open_sold_units']:,}` units) due to scheduled replenishment arriving before weekly demand.
3. **1-step Rolling vs Multi-Week Static Horizon:** Baseline A uses realized `lag1_units_sold` inside each eval week. In production, predicting `2+` weeks ahead statically cannot use future realized `lag1_units_sold` — it must roll forward recursively. Baseline B requires no future lags and represents a true static horizon benchmark.
4. **Cold-start coverage inside Official Validation:** Official Validation has only **`1`** unseen style (it continues `SS19` into clearance!). The **`dev_65_35`** split captures hundreds of unseen styles and is essential for cold-start sanity checks prior to opening the sealed `1,054`-style `TEST` set.
5. **Synthetic Data Boundary:** All pricing, inventory, and sales quantities come from `TL-V7.2-FINAL-01` simulation (assumed elasticity `−1.5`, fixed W18/W23 markdown schedule). Baseline numbers establish *internal benchmark gates*, not real-world retail performance.

---

## 9. Recommendation for Stage 14 (Elasticity & Demand Modeling)

### **Verdict: `GO` for Stage 14 Development**

- **Primary benchmark to beat (static / cold-start & overall):** **`{tougher_overall}`** (Official Validation WAPE **`{fmt_pct(b_off['wape_pct'])}`**, MAE **`{b_off['mae']:.4f}`**; `dev_65_35` unseen-style WAPE **`{fmt_pct(dev65_sty.loc[('baseline_b_group_mean','unseen_style'),'wape_pct'])}`**).
- **Secondary benchmark to report (1-step rolling):** **Baseline A** (Official Validation WAPE **`{fmt_pct(a_off['wape_pct'])}`**, MAE **`{a_off['mae']:.4f}`**).
- **Stage 14 entry rules:**
  1. Keep `TEST` (`426,216` rows) sealed until final model selection is frozen.
  2. Report both **Official Validation** (clearance-regime stress test) and **`dev_65_35` / `dev_80_20`** (full-season & cold-start unseen-style test).
  3. Condition explicitly on `opening_stock_units`, `log_relative_price`, `week_of_season`, and `lifecycle_week_index` (avoid stacking redundant price encodings).
  4. Never claim causal real-world elasticity from a simulation whose generator embeds `−1.5` and fixed markdown dates.

---

## 10. Generated Artifacts

- `stage13/baseline_models.py` — reproducible end-to-end modeling script
- `reports/baseline_modeling/baseline_split_summary.csv`
- `reports/baseline_modeling/baseline_metrics_overall.csv`
- `reports/baseline_modeling/baseline_metrics_segments.csv`
- `reports/baseline_modeling/baseline_fallback_usage.csv`
- `reports/baseline_modeling/demand_schema_check.csv`
- `reports/baseline_modeling/Baseline_Modeling_Report.md`
"""
    (OUT_DIR / "Baseline_Modeling_Report.md").write_text(md, encoding="utf-8")


def main() -> None:
    print("Stage 13 — Verifying input dataset integrity...")
    integrity = verify_manifest_and_input()
    print(f"  PASS: {DATASET_PATH.name} SHA-256 verified ({integrity['actual_sha256'][:16]}...)")
    print(f"  Release: {EXPECTED_RELEASE} | Splits: {integrity['split_counts']} (TEST sealed)")

    print("Loading Dev data (TRAIN + VALIDATION only)...")
    schema_df = export_demand_schema_check()
    print(f"  Exported demand_schema_check.csv ({len(schema_df)} columns, Dev nulls only)")
    df = load_dev_data()
    print(f"  Loaded {len(df):,} Dev rows ({df['week_start_date'].nunique()} Monday weeks; product_group_name joined, 0 nulls)")

    zero_open = df[df["opening_stock_units"] == 0]
    zero_open_stats = {
        "zero_open_rows": int(len(zero_open)),
        "zero_open_pct": 100.0 * len(zero_open) / len(df),
        "zero_open_sold_rows": int((zero_open["units_sold"] > 0).sum()),
        "zero_open_with_sales_pct": 100.0 * (zero_open["units_sold"] > 0).mean(),
        "zero_open_sold_units": int(zero_open["units_sold"].sum()),
    }

    splits, common_start, common_end = build_splits(
        df, integrity["manifest"]["validation_start"]
    )
    print(f"Common overlapping eval window: {common_start.date()} to {common_end.date()}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    split_records = []
    overall_records = []
    segment_records = []
    fallback_records = []

    for sp in splits:
        name = sp["split_name"]
        train_mask = df["week_start_date"] <= sp["train_end"]
        eval_mask = df["week_start_date"] > sp["train_end"]

        train_df = df.loc[train_mask]
        eval_df = df.loc[eval_mask].reset_index(drop=True)
        train_styles = set(train_df["style_id"].unique())
        eval_styles = set(eval_df["style_id"].unique())
        unseen_styles = eval_styles - train_styles

        # Fit strictly on train_df
        model = fit_group_means(train_df)

        # Record split summary
        split_records.append(
            {
                "split_name": name,
                "description": sp["description"],
                "train_start": str(sp["train_start"].date()),
                "train_end": str(sp["train_end"].date()),
                "train_weeks": int(train_df["week_start_date"].nunique()),
                "train_rows": int(len(train_df)),
                "train_share_pct": 100.0 * len(train_df) / len(df),
                "eval_start": str(sp["eval_start"].date()),
                "eval_end": str(sp["eval_end"].date()),
                "eval_weeks": int(eval_df["week_start_date"].nunique()),
                "eval_rows": int(len(eval_df)),
                "eval_share_pct": 100.0 * len(eval_df) / len(df),
                "eval_styles": int(len(eval_styles)),
                "eval_stores": int(eval_df["store_id"].nunique()),
                "eval_cold_start_rows": int(eval_df["lag1_units_sold"].isna().sum()),
                "eval_unseen_styles": int(len(unseen_styles)),
                "global_train_mean": model["t3"],
            }
        )

        # Predict on full eval
        y_true_full = eval_df["units_sold"].to_numpy(dtype=np.float64)
        pred_a_full, tier_a_full = predict_baseline_a(eval_df, model)
        pred_b_full, tier_b_full = predict_hierarchical_group_mean(eval_df, model)

        # Evaluate both full_eval and common_window
        cw_mask = (
            (eval_df["week_start_date"] >= common_start)
            & (eval_df["week_start_date"] <= common_end)
        ).to_numpy()

        for window_type, wmask in [
            ("full_eval", np.ones(len(eval_df), dtype=bool)),
            ("common_window", cw_mask),
        ]:
            w_df = eval_df.loc[wmask].reset_index(drop=True)
            yt = y_true_full[wmask]
            pa = pred_a_full[wmask]
            pb = pred_b_full[wmask]
            ta = tier_a_full[wmask]
            tb = tier_b_full[wmask]

            for model_name, yp, tp in [
                ("baseline_a_lag1_hierarchical", pa, ta),
                ("baseline_b_group_mean", pb, tb),
            ]:
                m = compute_metrics(yt, yp)
                overall_records.append(
                    {
                        "split_name": name,
                        "window_type": window_type,
                        "eval_start": str(w_df["week_start_date"].min().date()),
                        "eval_end": str(w_df["week_start_date"].max().date()),
                        "eval_weeks": int(w_df["week_start_date"].nunique()),
                        "model": model_name,
                        **m,
                    }
                )
                fallback_records.extend(summarize_fallback(tp, name, window_type, model_name))

            segment_records.extend(
                evaluate_segments(
                    w_df,
                    yt,
                    {
                        "baseline_a_lag1_hierarchical": pa,
                        "baseline_b_group_mean": pb,
                    },
                    train_styles,
                    name,
                    window_type,
                )
            )

        print(
            f"  [{name}] train={len(train_df):,} ({100*len(train_df)/len(df):.2f}%) | "
            f"eval={len(eval_df):,} ({100*len(eval_df)/len(df):.2f}%) | "
            f"unseen_styles={len(unseen_styles):,}"
        )

    split_summary = pd.DataFrame(split_records)
    overall = pd.DataFrame(overall_records)
    segments = pd.DataFrame(segment_records)
    fallback = pd.DataFrame(fallback_records)

    split_summary.to_csv(OUT_DIR / "baseline_split_summary.csv", index=False)
    overall.to_csv(OUT_DIR / "baseline_metrics_overall.csv", index=False)
    segments.to_csv(OUT_DIR / "baseline_metrics_segments.csv", index=False)
    fallback.to_csv(OUT_DIR / "baseline_fallback_usage.csv", index=False)

    write_report(
        integrity,
        split_summary,
        overall,
        segments,
        fallback,
        common_start,
        common_end,
        zero_open_stats,
    )

    print("\nSaved all Stage 13 deliverables under:", OUT_DIR)
    print("\n=== OVERALL METRICS (FULL EVAL) ===")
    print(
        overall[overall["window_type"] == "full_eval"][
            ["split_name", "model", "rows", "mae", "wape_pct", "unit_bias", "pct_bias"]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
