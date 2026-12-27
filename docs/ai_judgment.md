# AI Judgment, Assistance & Independent Verification

## Where AI Assisted
AI assisted with:
- Structuring the Python pipeline (`src/data_cleaning.py`, `src/build_duckdb.py`, `src/business_questions.py`, `src/unit_economics.py`, `src/experiment_analysis.py`, `src/generate_charts_and_reports.py`).
- Authoring DuckDB analytical SQL views (`sql/00_schema_and_views.sql`) and the 12 business-question queries (`sql/q01_*.sql` – `sql/q12_*.sql`).
- Scaffolding the Streamlit dashboard (`app.py`), automated pytest suite (`tests/test_validation.py`), and executive PDF reports.

## How Every Important Output Was Independently Validated
1. **Raw data preservation:** SHA-256 checksums captured for all 9 raw source files in `reports/data_quality_report.json`.
2. **Duplicate equivalence proof:** Every single one of the `3,702` duplicate `(order_id, status)` pairs was programmatically checked for exact equality across all 12 business columns after IST timestamp conversion and city normalization — `0` differences found, and `0.0` seconds difference across all `1,547` cross-system (`app` vs `legacy_pos`) pairs.
3. **Refund reconciliation:** Verified `10,005 / 10,005` refund rows link cleanly to `DELIVERED` orders via `-R` stripping (`0` orphans, `0` matched to `CANCELLED`), and refund sums match identically between `refunds`, `v_delivered_orders`, `v_order_economics`, and the dashboard cube.
4. **SQL vs Dashboard reconciliation:** `tests/test_validation.py::test_sql_vs_dashboard_cube_consistency` asserts exact equality (within floating-point tolerance) between DuckDB SQL totals and `data/processed/aggregates/orders_cube.csv`.
5. **Statistical verification:** Cross-checked classical parametric tests (Welch t-test, two-proportion z-test, Mann-Whitney U) against user-level nonparametric bootstrap 95% CIs (2,000 iterations), SRM χ² check, and baseline covariate balance tests.

## Real Mistakes / Failed Assumptions Caught & Corrected During Execution
1. **Order-of-operations bug in `exact_full_row_duplicates` (Phase 2):**
   - *What happened:* The initial draft of `src/data_cleaning.py` computed `exact_full_row_duplicates` after overwriting `orders["city"]` with the normalized canonical city name. That silently collapsed city-spelling-only duplicates into "exact" duplicates, reporting `2,155` instead of the true `1,133`.
   - *How caught:* Cross-checking the cleaning pipeline output against the independent raw forensic profiling script (`1,133`).
   - *Fix:* Computed `exact_dup_count` explicitly on the untouched original columns (`city_raw`, `created_at_raw`, etc.) → verified exact `1,133` exact full-row duplicates + `2,569` hidden cross-system/city-variant duplicates = `3,702` genuine duplicate rows removed.

2. **DuckDB auto-typing `created_at` as `TIMESTAMPTZ` in Q11 (Phase 4):**
   - *What happened:* `sql/q11_raw_utc_timestamp_rows.sql` originally ran `regexp_matches(created_at, ...)` on `read_csv_auto('data/raw/orders.csv')`. DuckDB auto-inferred `created_at` as `TIMESTAMP WITH TIME ZONE`, raising a `BinderException` instead of inspecting the raw string.
   - *Fix:* Added `types={'created_at': 'VARCHAR'}` to `read_csv_auto(...)`, verifying directly against raw strings that `102,224` rows match `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$` (100% coincident with `source_system = 'legacy_pos'`).

3. **Hidden cross-system duplicates & refund timestamp lag (Phase 1/2 discovery):**
   - *Naive trap avoided:* Standard `df.drop_duplicates()` would have kept `2,569` duplicate rows (double-counting GMV and orders), and attributing `-R` refunds by the refund row's own `created_at` (+6 hours after order creation) would have misattributed `4,303` day-order refunds into night hours (`00:00–04:00 IST`) and `33` pre-launch refunds into post-launch!
   - *Design catch:* Built deterministic tests in `tests/test_validation.py` ensuring unique `order_id` grain, zero orphan refunds, and exact refund sum reconciliation across views.

4. **Missing optional dependency `tabulate` (Phase 4):**
   - *What happened:* `df.to_markdown()` in `src/business_questions.py` raised `ModuleNotFoundError: No module named 'tabulate'`.
   - *Fix:* Replaced with a clean zero-dependency `_df_to_markdown()` helper so the pipeline stays lightweight and self-contained.

5. **Minor rounding display difference on Q12 relative lift:**
   - *What happened:* Exact relative lift is `14.8549978%` (`(15754/21098 - 13589/20902) / (13589/20902)`). Earlier Q12 output showed `+14.86%` in SQL vs `+14.85%` in Python.
   - *Fix:* Standardized display across Q12 SQL, `answers.csv`, `answers.md`, reports, memo, and dashboard to **`+14.85%` (`+14.8550%` exact)**.

## Independent Senior-Analyst Audit Findings Fixed (Post-Build Audit)
A completely separate from-scratch script (`tests/independent_audit.py`) recomputed every KPI directly from untouched `data/raw/*` using pure Pandas/NumPy/SciPy (zero DuckDB views, zero imports from `src/`). All 12 business answers, UTC→IST conversions (`17,710` rows cross night/day; `3,490` pre-launch UTC rows would falsely appear at night without conversion), refunds (`0` orphans), zero-order store-nights (`0`), and dashboard cubes matched to **`0.000000` difference**. The audit ALSO caught and fixed **three substantive analytical/engineering defects**:

1. **Fixed-cost double-attribution in A/B profit metric (`-₹19.17/user` → true incremental `-₹12.48/user`):**
   - *Bug:* Comparing allocated `Night CM / assigned user` (`-₹24.58` vs `-₹5.41`, diff `-₹19.17/user`) charged ~₹70.2 of already-sunk fixed store-night cost onto every incremental free-delivery order.
   - *Fix:* Promoted **Variable Night CM / assigned user (excl. sunk fixed store cost)** as the primary A/B profit metric (`+₹27.82` vs `+₹40.30`, diff **`-₹12.48/user`**, Welch `p = 5.50e-48`; refund-adj `-₹12.73/user`), while retaining allocated CM/user for accounting transparency.

2. **Blended vs standalone 100%-control city counterfactual (Mumbai reassessment):**
   - *Bug:* Earlier CFO memo & README called Mumbai "already profitable (+₹4.31/order)" based on *blended* store-night cost (which spreads ₹2,300 across boosted treatment+control volume of 40.1/store-night).
   - *Fix:* Computed the standalone 100%-control counterfactual by scaling control volume to 100% of users: **Bengaluru** stays clearly profitable (**42.44 ord/SN → `+₹7.64/order`, `+₹72,585`/8w**; refund-adj `+₹4.62/order`), whereas **Mumbai** is **borderline negative (36.48 vs 37.1 break-even → `-₹1.11/order`, `-₹9,080`/8w**; refund-adj `-₹4.08/order`). Updated CFO memo, dashboard Page 7, final report, and README accordingly.

3. **Hardcoded constants in `sql/q10_duplicate_order_rows_removed.sql`:**
   - *Bug:* Q10 SQL returned literal integers (`340249`, `1133`, `2569`, `3702`, `900`) instead of querying raw `orders.csv`.
   - *Fix:* Rewrote Q10 SQL using `read_csv_auto(..., types={'created_at': 'VARCHAR'})` with inline UTC→IST conversion and window functions to derive `1,133`, `2,569`, and `3,702` dynamically, verified by `test_q10_sql_is_dynamic_and_accurate`.

4. **Raw `discount > gmv` anomaly verified:**
   - Audit found `171` non-refund rows with `discount > gmv` (`gmv = 1.0`, `SAVE15`/`NIGHT15`); confirmed **`171/171` are `is_test = True`** (`0` real non-test orders affected). Added `test_no_non_test_discount_exceeds_gmv`.

