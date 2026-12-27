"""Compute all 12 business questions via documented DuckDB SQL files.

Generates sql/q01_*.sql through sql/q12_*.sql, executes each against
data/processed/zippto_analytics.duckdb, and writes reports/answers.csv
and reports/answers.md.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "processed" / "zippto_analytics.duckdb"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
DQ_PATH = REPORTS_DIR / "data_quality_report.json"

QUERIES: list[dict[str, str]] = [
    {
        "num": "Q1",
        "filename": "q01_delivered_orders_all_16_weeks.sql",
        "question": "How many delivered orders are there after cleaning (all 16 weeks)?",
        "definition": "Count of unique non-test orders with status = 'DELIVERED' after deduplicating on (order_id, status), normalizing city spellings, and converting timestamps to Asia/Kolkata across all 16 weeks (2026-08-03 to 2026-11-22 IST).",
        "sql": """-- Q1: Total delivered orders after cleaning across all 16 weeks
SELECT
    COUNT(*) AS delivered_orders,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    MIN(order_date_ist) AS min_date_ist,
    MAX(order_date_ist) AS max_date_ist
FROM v_delivered_orders;""",
    },
    {
        "num": "Q2",
        "filename": "q02_net_gmv_by_city_since_launch.sql",
        "question": "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
        "definition": "Sum of GMV minus linked refund amounts (refunds attributed to original delivered order via base_order_id) for delivered orders placed on or after 2026-09-28 00:00:00 IST, ranked descending by city.",
        "sql": """-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM v_delivered_orders
WHERE since_launch
GROUP BY city
ORDER BY city_rank;""",
    },
    {
        "num": "Q3",
        "filename": "q03_night_order_share_since_launch.sql",
        "question": "What share of orders since launch are night orders (%)?",
        "definition": "Delivered orders placed 00:00 inclusive to 04:00 exclusive IST divided by all delivered orders placed on or after 2026-09-28 00:00:00 IST, expressed as a percentage.",
        "sql": """-- Q3: Night orders as a percentage of delivered orders since launch
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM v_delivered_orders
WHERE since_launch;""",
    },
    {
        "num": "Q4",
        "filename": "q04_aov_night_vs_day_since_launch.sql",
        "question": "What is the average order value (GMV) of night orders and of day orders since launch?",
        "definition": "Mean gross GMV per delivered order (SUM(gmv) / COUNT(delivered orders)) for night (00:00-04:00 IST) versus day (04:00-24:00 IST) since 2026-09-28 00:00:00 IST. Net GMV AOV also shown for reference.",
        "sql": """-- Q4: Night vs day average GMV (AOV) per delivered order since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS avg_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr,
    ROUND(AVG(discount), 2) AS avg_discount_inr,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee_inr
FROM v_delivered_orders
WHERE since_launch
GROUP BY day_part
ORDER BY day_part DESC;""",
    },
    {
        "num": "Q5",
        "filename": "q05_on_time_pct_night_vs_day.sql",
        "question": "What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?",
        "definition": "Percentage of delivered orders since 2026-09-28 00:00:00 IST where delivered_minutes <= promised_minutes ('within the promised minutes'). Strict '<' also provided as a sensitivity note.",
        "sql": """-- Q5: On-time delivery percentage for night vs day since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_lte_count,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct_lte,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes < promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct_strict_lt,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes
FROM v_delivered_orders
WHERE since_launch
GROUP BY day_part
ORDER BY day_part DESC;""",
    },
    {
        "num": "Q6",
        "filename": "q06_contribution_margin_night_vs_day.sql",
        "question": "What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?",
        "definition": "Per cost_sheet.json: Net revenue = 0.22*(GMV - discount) + delivery_fee; Contribution = Net revenue - rider_cost - packaging_cost - allocated_night_store_cost (using complete 16x56=896 store-night spine). Both exact cost_sheet baseline AND refund-adjusted margin sensitivity (0.22*(GMV - discount - refund) + delivery_fee) are reported.",
        "sql": """-- Q6: Contribution margin per order for night vs day since launch (incl. zero-order store-nights)
WITH store_night_totals AS (
    SELECT
        SUM(store_night_cost_inr) AS total_store_night_cost,
        SUM(CASE WHEN is_zero_order_night THEN store_night_cost_inr ELSE 0.0 END) AS zero_order_store_cost,
        SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM v_store_nights
),
by_part AS (
    SELECT
        day_part,
        COUNT(*) AS delivered_orders,
        SUM(net_revenue_cost_sheet) AS total_net_rev_cs,
        SUM(net_revenue_refund_adj_margin) AS total_net_rev_adj,
        SUM(net_revenue_full_refund) AS total_net_rev_full_ref,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(night_store_cost_allocated) AS total_alloc_store_cost
    FROM v_order_economics
    WHERE since_launch
    GROUP BY day_part
)
SELECT
    b.day_part,
    b.delivered_orders,
    ROUND(b.total_net_rev_cs / b.delivered_orders, 2) AS net_rev_per_order_cs,
    ROUND(b.total_net_rev_adj / b.delivered_orders, 2) AS net_rev_per_order_refund_adj,
    ROUND(b.total_rider_cost / b.delivered_orders, 2) AS rider_cost_per_order,
    ROUND(b.total_packaging_cost / b.delivered_orders, 2) AS packaging_cost_per_order,
    ROUND((CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END) / b.delivered_orders, 2) AS night_store_cost_per_order,
    ROUND((b.total_net_rev_cs - b.total_rider_cost - b.total_packaging_cost - (CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END)) / b.delivered_orders, 2) AS cm_per_order_cost_sheet,
    ROUND((b.total_net_rev_adj - b.total_rider_cost - b.total_packaging_cost - (CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END)) / b.delivered_orders, 2) AS cm_per_order_refund_adj,
    ROUND((b.total_net_rev_full_ref - b.total_rider_cost - b.total_packaging_cost - (CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END)) / b.delivered_orders, 2) AS cm_per_order_full_refund,
    s.zero_order_store_nights
FROM by_part b
CROSS JOIN store_night_totals s
ORDER BY b.day_part DESC;""",
    },
    {
        "num": "Q7",
        "filename": "q07_worst_city_night_cm.sql",
        "question": "Which city has the most negative contribution margin per night order?",
        "definition": "Contribution margin per delivered night order (00:00-04:00 IST, since launch 2026-09-28) by city, including full city store-night fixed costs (4 night-enabled stores x 56 nights x INR 2,300 = INR 5,15,200 per city). Ranked ascending (most negative first).",
        "sql": """-- Q7: City contribution margin per night order since launch (most negative first)
WITH city_store_nights AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(store_night_cost_inr) AS total_store_night_cost
    FROM v_store_nights
    GROUP BY city
),
city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(refund_amount) AS refund_amount,
        SUM(net_revenue_cost_sheet) AS net_rev_cs,
        SUM(net_revenue_refund_adj_margin) AS net_rev_adj,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM v_order_economics
    WHERE since_launch AND is_night
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    s.store_nights,
    ROUND(o.gmv / o.night_orders, 2) AS aov_gmv,
    ROUND(s.total_store_night_cost / o.night_orders, 2) AS store_cost_per_order,
    ROUND((o.net_rev_cs - o.rider_cost - o.packaging_cost - s.total_store_night_cost) / o.night_orders, 2) AS cm_per_order_cost_sheet,
    ROUND((o.net_rev_adj - o.rider_cost - o.packaging_cost - s.total_store_night_cost) / o.night_orders, 2) AS cm_per_order_refund_adj,
    ROUND(o.net_rev_cs - o.rider_cost - o.packaging_cost - s.total_store_night_cost, 2) AS total_cm_cost_sheet
FROM city_orders o
JOIN city_store_nights s ON o.city = s.city
ORDER BY cm_per_order_cost_sheet ASC;""",
    },
    {
        "num": "Q8",
        "filename": "q08_night_repeat_rate.sql",
        "question": "What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?",
        "definition": "Count of unique customers with >= 2 delivered night orders (00:00-04:00 IST) since 2026-09-28 divided by unique customers with >= 1 delivered night order in the same period, expressed as a percentage.",
        "sql": """-- Q8: Night repeat rate since launch (>=2 night orders among >=1 night order customers)
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM v_delivered_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers_1plus,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS night_customers_2plus,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 4) AS avg_night_orders_per_night_customer
FROM cust_night;""",
    },
    {
        "num": "Q9",
        "filename": "q09_refund_rate_night_vs_day.sql",
        "question": "What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?",
        "definition": "Sum of refunded GMV (linked via base_order_id to original delivered order) divided by sum of gross GMV of delivered orders since 2026-09-28 00:00:00 IST, expressed as a percentage, for night vs day.",
        "sql": """-- Q9: Refund rate (refunded GMV / GMV) for night vs day since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_order_count,
    ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 4) AS refunded_order_share_pct,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 4) AS refund_rate_gmv_pct
FROM v_delivered_orders
WHERE since_launch
GROUP BY day_part
ORDER BY day_part DESC;""",
    },
    {
        "num": "Q10",
        "filename": "q10_duplicate_order_rows_removed.sql",
        "question": "How many duplicate order rows did you remove?",
        "definition": "Genuine duplicate rows sharing identical (order_id, status) and identical business attributes after normalizing timestamps to Asia/Kolkata and city spellings, computed dynamically from raw orders.csv. Distinguishes exact full-row duplicates (1,133) from hidden cross-system/city-variant duplicates (2,569). Total = 3,702 (3,685 non-test + 17 test).",
        "sql": """-- Q10: Dynamically compute exact & genuine duplicate order rows directly from raw orders.csv
WITH raw_src AS (
    SELECT *
    FROM read_csv_auto('data/raw/orders.csv', types={'created_at': 'VARCHAR'}, ignore_errors=false)
),
normalized AS (
    SELECT
        *,
        CASE
            WHEN lower(trim(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
            WHEN lower(trim(city)) IN ('mumbai', 'bombay', 'mum') THEN 'Mumbai'
            WHEN lower(trim(city)) IN ('gurugram', 'gurgaon', 'ggn') THEN 'Gurugram'
            WHEN lower(trim(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
            ELSE city
        END AS city_norm,
        CASE
            WHEN source_system = 'legacy_pos'
            THEN CAST(strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE AS TIMESTAMP)
            ELSE CAST(strptime(created_at, '%Y-%m-%d %H:%M:%S') AS TIMESTAMP)
        END AS created_at_ist
    FROM raw_src
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, customer_id, store_id, rider_id, city,
                         created_at, source_system, status, gmv, discount,
                         delivery_fee, COALESCE(promo_code, '__NULL__'),
                         promised_minutes, COALESCE(CAST(delivered_minutes AS VARCHAR), '__NULL__'),
                         is_test
        ) AS rn_exact,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, status
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_ist
        ) AS rn_order_status
    FROM normalized
)
SELECT
    COUNT(*) AS raw_orders_rows,
    SUM(CASE WHEN rn_exact > 1 THEN 1 ELSE 0 END) AS exact_full_row_duplicates,
    SUM(CASE WHEN rn_order_status > 1 THEN 1 ELSE 0 END) AS genuine_duplicate_rows_removed,
    SUM(CASE WHEN rn_order_status > 1 THEN 1 ELSE 0 END) - SUM(CASE WHEN rn_exact > 1 THEN 1 ELSE 0 END) AS hidden_tz_or_city_duplicates,
    SUM(CASE WHEN rn_order_status > 1 AND NOT is_test THEN 1 ELSE 0 END) AS non_test_duplicates_removed,
    SUM(CASE WHEN rn_order_status > 1 AND is_test THEN 1 ELSE 0 END) AS test_duplicates_removed,
    SUM(CASE WHEN rn_order_status = 1 THEN 1 ELSE 0 END) AS rows_after_dedup,
    SUM(CASE WHEN rn_order_status = 1 AND is_test THEN 1 ELSE 0 END) AS remaining_test_rows_after_dedup
FROM ranked;""",
    },
    {
        "num": "Q11",
        "filename": "q11_raw_utc_timestamp_rows.sql",
        "question": "How many raw rows have timestamps stamped in UTC?",
        "definition": "Raw rows in orders.csv whose created_at timestamp is stamped in UTC, identified by the evidence-based rule source_system = 'legacy_pos' (100% coincident with ISO-8601 regex ^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$, and verified 0.0s difference vs 'app' IST timestamps on all 1,547 cross-system duplicate pairs).",
        "sql": """-- Q11: Raw UTC rows in orders.csv (queried directly from untouched raw CSV)
SELECT
    source_system,
    COUNT(*) AS raw_rows,
    SUM(CASE WHEN regexp_matches(created_at, '^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$') THEN 1 ELSE 0 END) AS iso_utc_z_rows
FROM read_csv_auto('data/raw/orders.csv', types={'created_at': 'VARCHAR'}, ignore_errors=false)
GROUP BY source_system
ORDER BY source_system;""",
    },
    {
        "num": "Q12",
        "filename": "q12_experiment_night_orders_per_assigned_user.sql",
        "question": "Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift?",
        "definition": "Intent-to-treat (ITT) denominator includes ALL eligible assigned users (21,098 free_delivery, 20,902 control; total 42,000), not just purchasers. Numerator is delivered night orders (00:00-04:00 IST) placed since 2026-09-28 00:00:00 IST. Relative lift = (treatment - control) / control * 100.",
        "sql": """-- Q12: Experiment ITT night orders per assigned user and relative % lift since launch
WITH grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(post_launch_night_orders) AS total_night_orders,
        SUM(CASE WHEN converted_night THEN 1 ELSE 0 END) AS night_purchasers,
        1.0 * SUM(post_launch_night_orders) / COUNT(*) AS night_orders_per_user,
        100.0 * SUM(CASE WHEN converted_night THEN 1 ELSE 0 END) / COUNT(*) AS conversion_pct
    FROM v_customer_metrics
    GROUP BY experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.total_night_orders,
    g.night_purchasers,
    ROUND(g.conversion_pct, 4) AS conversion_pct,
    ROUND(g.night_orders_per_user, 6) AS night_orders_per_assigned_user,
    ROUND(100.0 * (g.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user, 4) AS relative_lift_pct_vs_control
FROM grp g
CROSS JOIN (SELECT night_orders_per_user FROM grp WHERE experiment_group = 'control') c
ORDER BY g.experiment_group DESC;""",
    },
]


def _df_to_markdown(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join(["---"] * len(cols)) + " |"
    body = [
        "| " + " | ".join(str(v) for v in row) + " |"
        for row in df.itertuples(index=False, name=None)
    ]
    return "\n".join([header, sep, *body])


def _format_answer(qnum: str, df: pd.DataFrame, dq: dict[str, Any]) -> tuple[str, str]:
    if qnum == "Q1":
        r = df.iloc[0]
        return f"{int(r['delivered_orders']):,} delivered orders", f"Unique order_id={int(r['unique_order_ids']):,}; date span {r['min_date_ist']} to {r['max_date_ist']} IST."
    if qnum == "Q2":
        parts = [f"#{int(r['city_rank'])} {r['city']}: INR {r['net_gmv_inr']:,.2f}" for _, r in df.iterrows()]
        return " | ".join(parts), "Net GMV = Gross GMV minus linked refunds attributed to original order date/city."
    if qnum == "Q3":
        r = df.iloc[0]
        return f"{r['night_share_pct']:.2f}% ({int(r['night_orders']):,} / {int(r['total_orders_since_launch']):,})", "Exact: {:.4f}%. Pre-launch night orders = 0.".format(r["night_share_pct"])
    if qnum == "Q4":
        parts = [f"{r['day_part']}: INR {r['avg_gmv_inr']:.2f} (net GMV/order: INR {r['avg_net_gmv_inr']:.2f})" for _, r in df.iterrows()]
        return " | ".join(parts), "Mean gross GMV per delivered order since 2026-09-28."
    if qnum == "Q5":
        parts = [f"{r['day_part']}: {r['on_time_pct_lte']:.2f}%" for _, r in df.iterrows()]
        notes = " | ".join([f"{r['day_part']} strict '<': {r['on_time_pct_strict_lt']:.2f}% (avg {r['avg_delivered_minutes']:.2f}m vs {r['avg_promised_minutes']:.2f}m promised)" for _, r in df.iterrows()])
        return " | ".join(parts), f"Uses delivered_minutes <= promised_minutes. Sensitivity: {notes}"
    if qnum == "Q6":
        parts = [f"{r['day_part']}: INR {r['cm_per_order_cost_sheet']:+.2f} (refund-adj: INR {r['cm_per_order_refund_adj']:+.2f})" for _, r in df.iterrows()]
        return " | ".join(parts), f"Zero-order store-nights={int(df.iloc[0]['zero_order_store_nights'])}. Full-refund sensitivity: " + " | ".join([f"{r['day_part']}: INR {r['cm_per_order_full_refund']:+.2f}" for _, r in df.iterrows()])
    if qnum == "Q7":
        worst = df.iloc[0]
        all_cities = ", ".join([f"{r['city']} (INR {r['cm_per_order_cost_sheet']:+.2f})" for _, r in df.iterrows()])
        return f"{worst['city']} (INR {worst['cm_per_order_cost_sheet']:+.2f}/night order; refund-adj: INR {worst['cm_per_order_refund_adj']:+.2f})", f"All cities (cost_sheet baseline): {all_cities}"
    if qnum == "Q8":
        r = df.iloc[0]
        return f"{r['night_repeat_rate_pct']:.2f}% ({int(r['night_customers_2plus']):,} / {int(r['night_customers_1plus']):,} night customers)", f"Exact: {r['night_repeat_rate_pct']:.4f}%. Avg night orders per night customer = {r['avg_night_orders_per_night_customer']:.2f}."
    if qnum == "Q9":
        parts = [f"{r['day_part']}: {r['refund_rate_gmv_pct']:.2f}%" for _, r in df.iterrows()]
        notes = " | ".join([f"{r['day_part']} refunded order share: {r['refunded_order_share_pct']:.2f}% (INR {r['refunded_gmv_inr']:,.2f} / INR {r['gross_gmv_inr']:,.2f})" for _, r in df.iterrows()])
        return " | ".join(parts), f"Refunds linked to original order via base_order_id. {notes}"
    if qnum == "Q10":
        r = df.iloc[0]
        return (
            f"{int(r['genuine_duplicate_rows_removed']):,} duplicate rows removed "
            f"({int(r['exact_full_row_duplicates']):,} exact + {int(r['hidden_tz_or_city_duplicates']):,} hidden UTC/IST or city-variant)",
            f"Computed dynamically from raw orders.csv: non-test={int(r['non_test_duplicates_removed']):,}, test={int(r['test_duplicates_removed']):,}. "
            f"Additionally removed {int(r['remaining_test_rows_after_dedup']):,} QA test rows after dedup.",
        )
    if qnum == "Q11":
        leg = df[df["source_system"] == "legacy_pos"].iloc[0]
        app = df[df["source_system"] == "app"].iloc[0]
        return f"{int(leg['iso_utc_z_rows']):,} raw rows stamped in UTC", f"100% of legacy_pos rows ({int(leg['raw_rows']):,}) match ISO-8601 UTC regex ending in 'Z'; 0 of {int(app['raw_rows']):,} app rows match."
    if qnum == "Q12":
        t = df[df["experiment_group"] == "free_delivery"].iloc[0]
        c = df[df["experiment_group"] == "control"].iloc[0]
        exact_lift = 100.0 * (
            (float(t["total_night_orders"]) / float(t["assigned_users"]))
            - (float(c["total_night_orders"]) / float(c["assigned_users"]))
        ) / (float(c["total_night_orders"]) / float(c["assigned_users"]))
        return (
            f"free_delivery: {t['night_orders_per_assigned_user']:.4f} | control: {c['night_orders_per_assigned_user']:.4f} | Lift: {exact_lift:+.2f}%",
            f"ITT denominators: free_delivery={int(t['assigned_users']):,} ({int(t['total_night_orders']):,} orders), control={int(c['assigned_users']):,} ({int(c['total_night_orders']):,} orders). Exact lift={exact_lift:+.4f}%.",
        )
    return "", ""


def run_questions() -> pd.DataFrame:
    SQL_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    with open(DQ_PATH, "r", encoding="utf-8") as f:
        dq = json.load(f)

    # Run from project root so relative read_csv_auto path resolves cleanly
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows: list[dict[str, str]] = []
    md_lines = [
        "# Zippto Night Owl — Answers to All 12 Business Questions",
        "",
        "> **Global Definitions (from `questions.md`):**",
        "> - **Night** = order placed between `00:00` inclusive and `04:00` exclusive **IST** (`Asia/Kolkata`).",
        "> - **Since launch** = order placed on or after **28 September 2026, 00:00:00 IST** (Weeks 9–16).",
        "> - **Cleaned dataset** = unique, non-test `DELIVERED` orders (`316,981` total; `173,726` since launch); city names standardized; refunds linked via `base_order_id` (`-R` stripped).",
        "> - **Unit economics** = `cost_sheet.json` (`22% * (GMV - discount) + delivery_fee` minus `rider_cost`, `INR 7` packaging, and `INR 2,300/store/night` across all `896` store-nights), alongside refund-adjusted margin sensitivity.",
        "",
    ]

    for q in QUERIES:
        sql_path = SQL_DIR / q["filename"]
        sql_path.write_text(q["sql"].strip() + "\n", encoding="utf-8")

        # Execute query with project root as cwd (DuckDB resolves relative CSV paths against process cwd)
        sql_exec = q["sql"].replace("'data/raw/orders.csv'", f"'{(PROJECT_ROOT / 'data' / 'raw' / 'orders.csv').as_posix()}'")
        df = con.execute(sql_exec).fetchdf()
        answer_text, notes = _format_answer(q["num"], df, dq)

        rows.append(
            {
                "question_number": q["num"],
                "question": q["question"],
                "business_definition": q["definition"],
                "result": answer_text,
                "sql_file": f"sql/{q['filename']}",
                "validation_notes": notes,
            }
        )

        md_lines.extend([
            f"## {q['num']}: {q['question']}",
            f"**Result:** {answer_text}",
            "",
            f"- **Definition:** {q['definition']}",
            f"- **SQL File:** [`sql/{q['filename']}`](../sql/{q['filename']})",
            f"- **Validation Notes:** {notes}",
            "",
            "```sql",
            q["sql"].strip(),
            "```",
            "",
            "Result table:",
            "",
            _df_to_markdown(df),
            "",
            "---",
            "",
        ])

    con.close()

    answers_df = pd.DataFrame(rows)
    answers_df.to_csv(REPORTS_DIR / "answers.csv", index=False)
    (REPORTS_DIR / "answers.md").write_text("\n".join(md_lines), encoding="utf-8")

    print("=== ALL 12 BUSINESS QUESTIONS COMPUTED ===")
    for _, r in answers_df.iterrows():
        print(f"{r['question_number']}: {r['result']}")
    return answers_df


if __name__ == "__main__":
    run_questions()
