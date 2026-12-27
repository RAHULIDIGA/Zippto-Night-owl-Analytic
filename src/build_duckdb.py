"""Build reproducible DuckDB analytical database and documented SQL views/tables.

Creates data/processed/zippto_analytics.duckdb directly from the cleaned parquet
outputs produced by src/data_cleaning.py. Verifies referential integrity, unique
order grain, and reconciliation totals.
"""

from __future__ import annotations

from pathlib import Path
import json
import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SQL_DIR = PROJECT_ROOT / "sql"
DB_PATH = PROCESSED_DIR / "zippto_analytics.duckdb"


def _p(name: str) -> str:
    return (PROCESSED_DIR / name).as_posix()


def build_database() -> duckdb.DuckDBPyConnection:
    SQL_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))

    # Base tables loaded directly from reproducible cleaned parquet outputs
    con.execute(f"""
        CREATE TABLE orders_all_clean AS SELECT * FROM read_parquet('{_p("orders_all_clean.parquet")}');
        CREATE TABLE orders_delivered_base AS SELECT * FROM read_parquet('{_p("orders_delivered.parquet")}');
        CREATE TABLE orders_cancelled AS SELECT * FROM read_parquet('{_p("orders_cancelled.parquet")}');
        CREATE TABLE refunds AS SELECT * FROM read_parquet('{_p("refunds.parquet")}');
        CREATE TABLE customers AS SELECT * FROM read_parquet('{_p("customers.parquet")}');
        CREATE TABLE stores AS SELECT * FROM read_parquet('{_p("stores.parquet")}');
        CREATE TABLE riders AS SELECT * FROM read_parquet('{_p("riders.parquet")}');
        CREATE TABLE experiment_assignment AS SELECT * FROM read_parquet('{_p("experiment_assignment.parquet")}');
        CREATE TABLE cost_rider_by_hour AS SELECT * FROM read_parquet('{_p("cost_rider_by_hour.parquet")}');
        CREATE TABLE store_nights AS SELECT * FROM read_parquet('{_p("store_nights.parquet")}');
    """)

    # Load cost sheet parameters table
    with open(PROJECT_ROOT / "data" / "raw" / "cost_sheet.json", "r", encoding="utf-8") as f:
        cs = json.load(f)
    con.execute("""
        CREATE TABLE cost_parameters (
            gross_margin_on_goods DOUBLE,
            packaging_cost_per_order DOUBLE,
            night_store_cost_per_store_per_night_inr DOUBLE,
            notes VARCHAR
        );
    """)
    con.execute(
        "INSERT INTO cost_parameters VALUES (?, ?, ?, ?)",
        [
            float(cs["gross_margin_on_goods"]),
            float(cs["packaging_cost_per_order"]),
            float(cs["night_store_cost_per_store_per_night_inr"]),
            cs["notes"],
        ],
    )

    # Documented SQL views (analytical layer)
    schema_sql = """
    -- 1. Refund summary at base_order_id grain (prevents any fan-out)
    CREATE OR REPLACE VIEW v_refunds_by_order AS
    SELECT
        base_order_id AS order_id,
        COUNT(*) AS refund_txn_count,
        SUM(refund_amount) AS refund_amount,
        MAX(refunded_at_ist) AS refunded_at_ist
    FROM refunds
    GROUP BY base_order_id;

    -- 2. Cleaned delivered orders view (strictly 1 row per order_id)
    CREATE OR REPLACE VIEW v_delivered_orders AS
    SELECT
        o.order_id,
        o.customer_id,
        o.store_id,
        o.rider_id,
        o.city,
        o.created_at_raw,
        o.created_at_ist,
        o.order_date_ist,
        o.hour_ist,
        o.hour_band,
        o.week_num,
        o.source_system,
        o.is_original_utc,
        o.is_night,
        CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS day_part,
        o.since_launch,
        o.gmv,
        o.discount,
        o.delivery_fee,
        o.promo_code,
        o.promised_minutes,
        o.delivered_minutes,
        (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
        COALESCE(r.refund_txn_count, 0) AS refund_txn_count,
        COALESCE(r.refund_amount, 0.0) AS refund_amount,
        (COALESCE(r.refund_txn_count, 0) > 0) AS is_refunded,
        (o.gmv - COALESCE(r.refund_amount, 0.0)) AS net_gmv,
        s.night_enabled,
        e.experiment_group,
        e.assigned_at,
        c.signup_date
    FROM orders_delivered_base o
    LEFT JOIN v_refunds_by_order r ON o.order_id = r.order_id
    LEFT JOIN stores s ON o.store_id = s.store_id
    LEFT JOIN experiment_assignment e ON o.customer_id = e.customer_id
    LEFT JOIN customers c ON o.customer_id = c.customer_id;

    -- 3. Order-level unit economics view (strictly 1 row per delivered order_id)
    CREATE OR REPLACE VIEW v_order_economics AS
    WITH store_night_alloc AS (
        SELECT
            store_id,
            order_date_ist,
            store_night_cost_inr,
            night_delivered_orders,
            CASE
                WHEN night_delivered_orders > 0
                THEN store_night_cost_inr / night_delivered_orders
                ELSE 0.0
            END AS allocated_store_cost
        FROM store_nights
    )
    SELECT
        d.*,
        cr.rider_cost_per_order AS rider_cost,
        cp.packaging_cost_per_order AS packaging_cost,
        CASE
            WHEN d.since_launch AND d.is_night THEN COALESCE(sn.allocated_store_cost, 0.0)
            ELSE 0.0
        END AS night_store_cost_allocated,
        -- Baseline cost_sheet.json formula: 22% * (GMV - discount) + delivery_fee
        (cp.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee) AS net_revenue_cost_sheet,
        -- Refund-adjusted margin formula: 22% * (GMV - discount - refund) + delivery_fee
        (cp.gross_margin_on_goods * (d.gmv - d.discount - d.refund_amount) + d.delivery_fee) AS net_revenue_refund_adj_margin,
        -- Conservative full-refund deduction: net_revenue_cost_sheet - refund_amount
        (cp.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee - d.refund_amount) AS net_revenue_full_refund,
        -- Contribution margins under all three revenue treatments
        (cp.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee)
            - cr.rider_cost_per_order
            - cp.packaging_cost_per_order
            - CASE WHEN d.since_launch AND d.is_night THEN COALESCE(sn.allocated_store_cost, 0.0) ELSE 0.0 END
            AS contribution_cost_sheet,
        (cp.gross_margin_on_goods * (d.gmv - d.discount - d.refund_amount) + d.delivery_fee)
            - cr.rider_cost_per_order
            - cp.packaging_cost_per_order
            - CASE WHEN d.since_launch AND d.is_night THEN COALESCE(sn.allocated_store_cost, 0.0) ELSE 0.0 END
            AS contribution_refund_adj_margin,
        (cp.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee - d.refund_amount)
            - cr.rider_cost_per_order
            - cp.packaging_cost_per_order
            - CASE WHEN d.since_launch AND d.is_night THEN COALESCE(sn.allocated_store_cost, 0.0) ELSE 0.0 END
            AS contribution_full_refund
    FROM v_delivered_orders d
    CROSS JOIN cost_parameters cp
    LEFT JOIN cost_rider_by_hour cr ON d.hour_ist = cr.hour
    LEFT JOIN store_night_alloc sn
        ON d.store_id = sn.store_id
        AND d.order_date_ist = sn.order_date_ist;

    -- 4. Store-night cost & profitability spine (includes zero-order store-nights)
    CREATE OR REPLACE VIEW v_store_nights AS
    SELECT
        sn.store_id,
        sn.city,
        sn.order_date_ist,
        sn.week_num,
        sn.night_delivered_orders,
        sn.is_zero_order_night,
        sn.store_night_cost_inr,
        COALESCE(o.gmv, 0.0) AS gmv,
        COALESCE(o.net_gmv, 0.0) AS net_gmv,
        COALESCE(o.discount, 0.0) AS discount,
        COALESCE(o.delivery_fee, 0.0) AS delivery_fee,
        COALESCE(o.refund_amount, 0.0) AS refund_amount,
        COALESCE(o.net_revenue_cost_sheet, 0.0) AS net_revenue_cost_sheet,
        COALESCE(o.net_revenue_refund_adj_margin, 0.0) AS net_revenue_refund_adj_margin,
        COALESCE(o.rider_cost, 0.0) AS rider_cost,
        COALESCE(o.packaging_cost, 0.0) AS packaging_cost,
        COALESCE(o.net_revenue_cost_sheet, 0.0)
            - COALESCE(o.rider_cost, 0.0)
            - COALESCE(o.packaging_cost, 0.0)
            - sn.store_night_cost_inr AS store_night_contribution_cost_sheet,
        COALESCE(o.net_revenue_refund_adj_margin, 0.0)
            - COALESCE(o.rider_cost, 0.0)
            - COALESCE(o.packaging_cost, 0.0)
            - sn.store_night_cost_inr AS store_night_contribution_refund_adj
    FROM store_nights sn
    LEFT JOIN (
        SELECT
            store_id,
            order_date_ist,
            SUM(gmv) AS gmv,
            SUM(net_gmv) AS net_gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_amount) AS refund_amount,
            SUM(net_revenue_cost_sheet) AS net_revenue_cost_sheet,
            SUM(net_revenue_refund_adj_margin) AS net_revenue_refund_adj_margin,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost
        FROM v_order_economics
        WHERE since_launch AND is_night
        GROUP BY store_id, order_date_ist
    ) o ON sn.store_id = o.store_id AND sn.order_date_ist = o.order_date_ist;

    -- 5. Assigned-user experiment & customer-level metrics (all 42,000 assigned users)
    CREATE OR REPLACE VIEW v_customer_metrics AS
    SELECT
        c.customer_id,
        c.city,
        c.signup_date,
        e.experiment_group,
        e.assigned_at,
        COALESCE(pre.pre_orders, 0) AS pre_launch_orders,
        COALESCE(pre.pre_gmv, 0.0) AS pre_launch_gmv,
        COALESCE(post.post_orders, 0) AS post_launch_orders,
        COALESCE(post.post_day_orders, 0) AS post_launch_day_orders,
        COALESCE(post.post_night_orders, 0) AS post_launch_night_orders,
        (COALESCE(post.post_night_orders, 0) >= 1) AS converted_night,
        (COALESCE(post.post_night_orders, 0) >= 2) AS repeat_night,
        COALESCE(post.post_night_gmv, 0.0) AS post_launch_night_gmv,
        COALESCE(post.post_night_refund, 0.0) AS post_launch_night_refund,
        COALESCE(post.post_night_contrib_cs, 0.0) AS post_launch_night_contrib_cost_sheet,
        COALESCE(post.post_night_contrib_adj, 0.0) AS post_launch_night_contrib_refund_adj,
        COALESCE(post.post_all_contrib_cs, 0.0) AS post_launch_all_contrib_cost_sheet,
        COALESCE(post.post_all_contrib_adj, 0.0) AS post_launch_all_contrib_refund_adj,
        COALESCE(post.post_all_gmv, 0.0) AS post_launch_all_gmv
    FROM customers c
    INNER JOIN experiment_assignment e ON c.customer_id = e.customer_id
    LEFT JOIN (
        SELECT
            customer_id,
            COUNT(*) AS pre_orders,
            SUM(gmv) AS pre_gmv
        FROM v_order_economics
        WHERE NOT since_launch
        GROUP BY customer_id
    ) pre ON c.customer_id = pre.customer_id
    LEFT JOIN (
        SELECT
            customer_id,
            COUNT(*) AS post_orders,
            SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS post_day_orders,
            SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS post_night_orders,
            SUM(CASE WHEN is_night THEN gmv ELSE 0.0 END) AS post_night_gmv,
            SUM(CASE WHEN is_night THEN refund_amount ELSE 0.0 END) AS post_night_refund,
            SUM(CASE WHEN is_night THEN contribution_cost_sheet ELSE 0.0 END) AS post_night_contrib_cs,
            SUM(CASE WHEN is_night THEN contribution_refund_adj_margin ELSE 0.0 END) AS post_night_contrib_adj,
            SUM(contribution_cost_sheet) AS post_all_contrib_cs,
            SUM(contribution_refund_adj_margin) AS post_all_contrib_adj,
            SUM(gmv) AS post_all_gmv
        FROM v_order_economics
        WHERE since_launch
        GROUP BY customer_id
    ) post ON c.customer_id = post.customer_id;
    """
    con.execute(schema_sql)

    # Save documented DDL file
    (SQL_DIR / "00_schema_and_views.sql").write_text(schema_sql.strip() + "\n", encoding="utf-8")

    # Referential integrity & reconciliation assertions
    n_base = con.execute("SELECT COUNT(*) FROM orders_delivered_base").fetchone()[0]
    n_view = con.execute("SELECT COUNT(*) FROM v_order_economics").fetchone()[0]
    n_uniq = con.execute("SELECT COUNT(DISTINCT order_id) FROM v_order_economics").fetchone()[0]
    assert n_base == n_view == n_uniq, f"Order grain broken: base={n_base}, view={n_view}, uniq={n_uniq}"

    n_cust = con.execute("SELECT COUNT(*) FROM v_customer_metrics").fetchone()[0]
    assert n_cust == 42000, f"Expected 42,000 customers, got {n_cust}"

    gmv_base, ref_base = con.execute("SELECT SUM(gmv), SUM(refund_amount) FROM orders_delivered_base").fetchone()
    gmv_view, ref_view = con.execute("SELECT SUM(gmv), SUM(refund_amount) FROM v_order_economics").fetchone()
    assert abs(gmv_base - gmv_view) < 1e-4, f"GMV mismatch: {gmv_base} vs {gmv_view}"
    assert abs(ref_base - ref_view) < 1e-4, f"Refund mismatch: {ref_base} vs {ref_view}"

    ref_total = con.execute("SELECT SUM(refund_amount) FROM refunds").fetchone()[0]
    assert abs(ref_total - ref_view) < 1e-4, f"Refund table mismatch: {ref_total} vs {ref_view}"

    sn_total = con.execute("SELECT SUM(store_night_cost_inr) FROM v_store_nights").fetchone()[0]
    sn_alloc = con.execute("SELECT SUM(night_store_cost_allocated) FROM v_order_economics").fetchone()[0]
    sn_zero = con.execute("SELECT COUNT(*) FROM v_store_nights WHERE is_zero_order_night").fetchone()[0]
    print(f"DuckDB built successfully at {DB_PATH}")
    print(f"  v_order_economics rows = {n_view:,} (100% unique order_id)")
    print(f"  v_customer_metrics rows = {n_cust:,}")
    print(f"  Total GMV = INR {gmv_view:,.2f} | Total Refunds = INR {ref_view:,.2f}")
    print(f"  Store-nights total cost = INR {sn_total:,.2f} | Allocated = INR {sn_alloc:,.2f} | Zero-order nights = {sn_zero}")
    return con


if __name__ == "__main__":
    con = build_database()
    con.close()
