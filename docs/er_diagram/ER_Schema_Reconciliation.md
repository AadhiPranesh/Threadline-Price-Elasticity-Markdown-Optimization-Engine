# Threadline V7.1 ER Diagram & Schema Reconciliation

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
| Provenance classification | 4-letter Stage 3 tags (`D, E, C, M`) | Standardized 5-class lineage (`Original`: 12, `Derived`: 2, `Mixed`: 5, `Synthetic`: 12, `Synthetic-dependent`: 42) | Standardized across ER diagram and provenance CSVs |
