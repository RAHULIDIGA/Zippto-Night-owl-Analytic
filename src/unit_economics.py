"""Phase 5: Unit Economics & Pre-Aggregated Dashboard Cubes.

Computes transparent contribution margin breakdowns by:
- Day part (Night vs Day), overall & post-launch
- Hour band & exact hour (00-23 IST)
- City & store (with drill-down support)
- Week & date (with drill-down support)
- Experiment group
- Complete store-nights spine (including zero-order nights)
- Revenue-formula sensitivity (cost_sheet baseline vs refund-adjusted margin vs full-refund deduction)
- Break-even night orders per store-night & delivery-fee sensitivity

Also exports compact, non-PII aggregate CSVs to data/processed/aggregates/
so the Streamlit dashboard runs cleanly both locally and on Streamlit Cloud.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "processed" / "zippto_analytics.duckdb"
AGG_DIR = PROJECT_ROOT / "data" / "processed" / "aggregates"
REPORTS_DIR = PROJECT_ROOT / "reports"


def run_unit_economics() -> dict[str, Any]:
    AGG_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH), read_only=True)

    # 1. Core cube for Streamlit interactive filters (city x hour_band x week_num x day_part x experiment_group)
    # Compact (~1,500 rows) — zero customer-level/PII data!
    filter_cube = con.execute("""
        SELECT
            city,
            store_id,
            night_enabled,
            week_num,
            order_date_ist,
            hour_band,
            hour_ist,
            day_part,
            is_night,
            since_launch,
            experiment_group,
            COUNT(*) AS delivered_orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_amount) AS refund_amount,
            SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
            SUM(net_gmv) AS net_gmv,
            SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
            SUM(CASE WHEN delivered_minutes < promised_minutes THEN 1 ELSE 0 END) AS strict_on_time_orders,
            SUM(delivered_minutes) AS sum_delivered_minutes,
            SUM(promised_minutes) AS sum_promised_minutes,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost,
            SUM(night_store_cost_allocated) AS night_store_cost_allocated,
            SUM(net_revenue_cost_sheet) AS net_revenue_cost_sheet,
            SUM(net_revenue_refund_adj_margin) AS net_revenue_refund_adj_margin,
            SUM(net_revenue_full_refund) AS net_revenue_full_refund,
            SUM(contribution_cost_sheet) AS contribution_cost_sheet,
            SUM(contribution_refund_adj_margin) AS contribution_refund_adj_margin,
            SUM(contribution_full_refund) AS contribution_full_refund
        FROM v_order_economics
        GROUP BY 1,2,3,4,5,6,7,8,9,10,11
    """).fetchdf()
    # Aggregate to two fast cubes: one without order_date_ist (for super fast global filtering) and one daily
    core_cube = filter_cube.groupby(
        ["city", "store_id", "night_enabled", "week_num", "hour_band", "hour_ist", "day_part", "is_night", "since_launch", "experiment_group"],
        as_index=False,
    ).sum(numeric_only=True)
    daily_cube = filter_cube.groupby(
        ["city", "week_num", "order_date_ist", "day_part", "is_night", "since_launch"],
        as_index=False,
    ).sum(numeric_only=True)
    core_cube.to_csv(AGG_DIR / "orders_cube.csv", index=False)
    daily_cube.to_csv(AGG_DIR / "daily_cube.csv", index=False)

    # 2. Store-nights spine export (all 896 store-nights)
    sn_df = con.execute("SELECT * FROM v_store_nights ORDER BY order_date_ist, city, store_id").fetchdf()
    sn_df.to_csv(AGG_DIR / "store_nights_summary.csv", index=False)

    # 3. Night vs Day unit economics summary (post-launch)
    nd_summary = con.execute("""
        SELECT
            day_part,
            COUNT(*) AS delivered_orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_amount) AS refund_amount,
            SUM(net_gmv) AS net_gmv,
            SUM(net_revenue_cost_sheet) AS net_rev_cs,
            SUM(net_revenue_refund_adj_margin) AS net_rev_adj,
            SUM(net_revenue_full_refund) AS net_rev_full_ref,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost,
            SUM(night_store_cost_allocated) AS night_store_cost_allocated,
            SUM(contribution_cost_sheet) AS contrib_cs,
            SUM(contribution_refund_adj_margin) AS contrib_adj,
            SUM(contribution_full_refund) AS contrib_full_ref,
            AVG(CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_gmv_pct
        FROM v_order_economics
        WHERE since_launch
        GROUP BY day_part
        ORDER BY day_part DESC
    """).fetchdf()
    nd_summary.to_csv(AGG_DIR / "night_vs_day_summary.csv", index=False)

    # 4. City night economics
    city_night = con.execute("""
        WITH csn AS (
            SELECT city, COUNT(*) AS store_nights, SUM(store_night_cost_inr) AS total_store_cost,
                   SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_nights
            FROM v_store_nights
            GROUP BY city
        )
        SELECT
            o.city,
            COUNT(*) AS night_orders,
            csn.store_nights,
            csn.zero_order_nights,
            ROUND(1.0 * COUNT(*) / csn.store_nights, 2) AS avg_orders_per_store_night,
            SUM(o.gmv) AS gmv,
            SUM(o.discount) AS discount,
            SUM(o.delivery_fee) AS delivery_fee,
            SUM(o.refund_amount) AS refund_amount,
            SUM(o.net_revenue_cost_sheet) AS net_rev_cs,
            SUM(o.net_revenue_refund_adj_margin) AS net_rev_adj,
            SUM(o.rider_cost) AS rider_cost,
            SUM(o.packaging_cost) AS packaging_cost,
            csn.total_store_cost,
            SUM(o.net_revenue_cost_sheet) - SUM(o.rider_cost) - SUM(o.packaging_cost) - csn.total_store_cost AS total_contrib_cs,
            SUM(o.net_revenue_refund_adj_margin) - SUM(o.rider_cost) - SUM(o.packaging_cost) - csn.total_store_cost AS total_contrib_adj,
            (SUM(o.net_revenue_cost_sheet) - SUM(o.rider_cost) - SUM(o.packaging_cost) - csn.total_store_cost) / COUNT(*) AS cm_per_order_cs,
            (SUM(o.net_revenue_refund_adj_margin) - SUM(o.rider_cost) - SUM(o.packaging_cost) - csn.total_store_cost) / COUNT(*) AS cm_per_order_adj,
            (SUM(o.net_revenue_cost_sheet) - SUM(o.rider_cost) - SUM(o.packaging_cost)) / COUNT(*) AS var_cm_excl_store_cs,
            (SUM(o.net_revenue_refund_adj_margin) - SUM(o.rider_cost) - SUM(o.packaging_cost)) / COUNT(*) AS var_cm_excl_store_adj
        FROM v_order_economics o
        JOIN csn ON o.city = csn.city
        WHERE o.since_launch AND o.is_night
        GROUP BY o.city, csn.store_nights, csn.zero_order_nights, csn.total_store_cost
        ORDER BY cm_per_order_cs ASC
    """).fetchdf()
    city_night.to_csv(AGG_DIR / "city_night_economics.csv", index=False)

    # 5. Store-level night economics
    store_night_perf = con.execute("""
        WITH ssn AS (
            SELECT store_id, city, COUNT(*) AS store_nights, SUM(store_night_cost_inr) AS total_store_cost
            FROM v_store_nights
            GROUP BY store_id, city
        )
        SELECT
            s.city,
            s.store_id,
            s.store_nights,
            COUNT(o.order_id) AS night_orders,
            ROUND(1.0 * COUNT(o.order_id) / s.store_nights, 2) AS avg_orders_per_night,
            SUM(o.gmv) AS gmv,
            SUM(o.net_revenue_cost_sheet) AS net_rev_cs,
            SUM(o.net_revenue_refund_adj_margin) AS net_rev_adj,
            SUM(o.rider_cost) AS rider_cost,
            SUM(o.packaging_cost) AS packaging_cost,
            s.total_store_cost,
            SUM(o.net_revenue_cost_sheet) - SUM(o.rider_cost) - SUM(o.packaging_cost) - s.total_store_cost AS total_contrib_cs,
            (SUM(o.net_revenue_cost_sheet) - SUM(o.rider_cost) - SUM(o.packaging_cost) - s.total_store_cost) / NULLIF(COUNT(o.order_id), 0) AS cm_per_order_cs,
            (SUM(o.net_revenue_refund_adj_margin) - SUM(o.rider_cost) - SUM(o.packaging_cost) - s.total_store_cost) / NULLIF(COUNT(o.order_id), 0) AS cm_per_order_adj
        FROM ssn s
        LEFT JOIN v_order_economics o
            ON s.store_id = o.store_id AND o.since_launch AND o.is_night
        GROUP BY s.city, s.store_id, s.store_nights, s.total_store_cost
        ORDER BY cm_per_order_cs ASC
    """).fetchdf()
    store_night_perf.to_csv(AGG_DIR / "store_night_performance.csv", index=False)

    # 6. Hourly economics (post-launch)
    hourly_df = con.execute("""
        SELECT
            hour_ist,
            hour_band,
            day_part,
            COUNT(*) AS delivered_orders,
            AVG(gmv) AS aov_gmv,
            AVG(net_revenue_cost_sheet) AS avg_net_rev_cs,
            AVG(net_revenue_refund_adj_margin) AS avg_net_rev_adj,
            AVG(rider_cost) AS avg_rider_cost,
            AVG(packaging_cost) AS avg_packaging_cost,
            AVG(night_store_cost_allocated) AS avg_store_cost,
            AVG(contribution_cost_sheet) AS cm_per_order_cs,
            AVG(contribution_refund_adj_margin) AS cm_per_order_adj,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_pct
        FROM v_order_economics
        WHERE since_launch
        GROUP BY 1,2,3
        ORDER BY hour_ist
    """).fetchdf()
    hourly_df.to_csv(AGG_DIR / "hourly_economics.csv", index=False)

    # 7. Customer behaviour distributions (repeat rate, order frequency histogram — NO PII/IDs!)
    night_freq = con.execute("""
        WITH cn AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM v_delivered_orders
            WHERE since_launch AND is_night
            GROUP BY customer_id
        )
        SELECT
            CASE WHEN night_orders >= 6 THEN '6+' ELSE CAST(night_orders AS VARCHAR) END AS orders_bucket,
            MIN(night_orders) AS sort_key,
            COUNT(*) AS customer_count
        FROM cn
        GROUP BY 1
        ORDER BY sort_key
    """).fetchdf()
    night_freq.to_csv(AGG_DIR / "night_order_frequency_dist.csv", index=False)

    city_repeat = con.execute("""
        WITH cn AS (
            SELECT city, customer_id, COUNT(*) AS night_orders
            FROM v_delivered_orders
            WHERE since_launch AND is_night
            GROUP BY city, customer_id
        )
        SELECT
            city,
            COUNT(*) AS night_customers_1plus,
            SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS night_customers_2plus,
            100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*) AS repeat_rate_pct,
            AVG(night_orders) AS avg_night_orders
        FROM cn
        GROUP BY city
        ORDER BY repeat_rate_pct DESC
    """).fetchdf()
    city_repeat.to_csv(AGG_DIR / "city_night_repeat.csv", index=False)

    # 8. Reconciliation totals & break-even calculations
    total_sn_cost = float(sn_df["store_night_cost_inr"].sum())
    zero_sn_count = int(sn_df["is_zero_order_night"].sum())
    night_row = nd_summary[nd_summary["day_part"] == "Night"].iloc[0]
    day_row = nd_summary[nd_summary["day_part"] == "Day"].iloc[0]

    night_orders = int(night_row["delivered_orders"])
    var_cm_cs_per_order = (float(night_row["net_rev_cs"]) - float(night_row["rider_cost"]) - float(night_row["packaging_cost"])) / night_orders
    var_cm_adj_per_order = (float(night_row["net_rev_adj"]) - float(night_row["rider_cost"]) - float(night_row["packaging_cost"])) / night_orders

    breakeven_orders_cs = (2300.0 / var_cm_cs_per_order) if var_cm_cs_per_order > 0 else None
    breakeven_orders_adj = (2300.0 / var_cm_adj_per_order) if var_cm_adj_per_order > 0 else None

    # Reconciliation check: sum of order-level allocated store cost + zero-order store cost == total store-night cost
    alloc_sum = float(night_row["night_store_cost_allocated"])
    zero_sn_cost = float(sn_df.loc[sn_df["is_zero_order_night"], "store_night_cost_inr"].sum())
    assert abs((alloc_sum + zero_sn_cost) - total_sn_cost) < 1e-3, "Store-night cost reconciliation failed!"

    # Free-delivery vs control night order unit economics check
    exp_order_econ = con.execute("""
        SELECT
            experiment_group,
            COUNT(*) AS night_orders,
            AVG(gmv) AS aov_gmv,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue_cost_sheet) AS avg_net_rev_cs,
            AVG(net_revenue_refund_adj_margin) AS avg_net_rev_adj,
            AVG(rider_cost) AS avg_rider_cost,
            AVG(packaging_cost) AS avg_packaging_cost,
            AVG(night_store_cost_allocated) AS avg_store_cost_alloc,
            AVG(contribution_cost_sheet) AS cm_per_order_cs,
            AVG(contribution_refund_adj_margin) AS cm_per_order_adj,
            AVG(contribution_cost_sheet + night_store_cost_allocated) AS var_cm_excl_store_cs,
            AVG(contribution_refund_adj_margin + night_store_cost_allocated) AS var_cm_excl_store_adj
        FROM v_order_economics
        WHERE since_launch AND is_night
        GROUP BY experiment_group
        ORDER BY experiment_group DESC
    """).fetchdf()
    exp_order_econ.to_csv(AGG_DIR / "exp_night_order_economics.csv", index=False)

    # All-16-weeks weekly summary (for Executive Overview trends)
    weekly_summary = con.execute("""
        SELECT
            week_num,
            day_part,
            since_launch,
            COUNT(*) AS delivered_orders,
            SUM(gmv) AS gmv,
            SUM(net_gmv) AS net_gmv,
            SUM(refund_amount) AS refund_amount,
            SUM(net_revenue_cost_sheet) AS net_rev_cs,
            SUM(net_revenue_refund_adj_margin) AS net_rev_adj,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost,
            SUM(night_store_cost_allocated) AS store_cost_alloc,
            SUM(contribution_cost_sheet) AS contrib_cs,
            SUM(contribution_refund_adj_margin) AS contrib_adj,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct
        FROM v_order_economics
        GROUP BY 1,2,3
        ORDER BY 1,2 DESC
    """).fetchdf()
    weekly_summary.to_csv(AGG_DIR / "weekly_summary.csv", index=False)

    # All-time overall KPI summary for quick cross-check
    all_time_kpis = con.execute("""
        SELECT
            COUNT(*) AS delivered_orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_amount) AS refund_amount,
            SUM(net_gmv) AS net_gmv,
            SUM(net_revenue_cost_sheet) AS net_rev_cs,
            SUM(net_revenue_refund_adj_margin) AS net_rev_adj,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost,
            SUM(night_store_cost_allocated) AS store_cost_alloc,
            SUM(contribution_cost_sheet) AS contrib_cs,
            SUM(contribution_refund_adj_margin) AS contrib_adj,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct
        FROM v_order_economics
    """).fetchdf().iloc[0].to_dict()

    con.close()

    summary: dict[str, Any] = {
        "night_post_launch": {
            "delivered_orders": night_orders,
            "gmv": float(night_row["gmv"]),
            "discount": float(night_row["discount"]),
            "delivery_fee": float(night_row["delivery_fee"]),
            "refund_amount": float(night_row["refund_amount"]),
            "net_gmv": float(night_row["net_gmv"]),
            "net_revenue_cost_sheet": float(night_row["net_rev_cs"]),
            "net_revenue_refund_adj_margin": float(night_row["net_rev_adj"]),
            "net_revenue_full_refund": float(night_row["net_rev_full_ref"]),
            "rider_cost": float(night_row["rider_cost"]),
            "packaging_cost": float(night_row["packaging_cost"]),
            "store_night_cost_total": total_sn_cost,
            "zero_order_store_nights": zero_sn_count,
            "total_contribution_cost_sheet": float(night_row["net_rev_cs"] - night_row["rider_cost"] - night_row["packaging_cost"] - total_sn_cost),
            "total_contribution_refund_adj": float(night_row["net_rev_adj"] - night_row["rider_cost"] - night_row["packaging_cost"] - total_sn_cost),
            "total_contribution_full_refund": float(night_row["net_rev_full_ref"] - night_row["rider_cost"] - night_row["packaging_cost"] - total_sn_cost),
            "cm_per_order_cost_sheet": float((night_row["net_rev_cs"] - night_row["rider_cost"] - night_row["packaging_cost"] - total_sn_cost) / night_orders),
            "cm_per_order_refund_adj": float((night_row["net_rev_adj"] - night_row["rider_cost"] - night_row["packaging_cost"] - total_sn_cost) / night_orders),
            "cm_per_order_full_refund": float((night_row["net_rev_full_ref"] - night_row["rider_cost"] - night_row["packaging_cost"] - total_sn_cost) / night_orders),
            "variable_cm_excl_store_cost_sheet": var_cm_cs_per_order,
            "variable_cm_excl_store_refund_adj": var_cm_adj_per_order,
            "breakeven_orders_per_store_night_cs": breakeven_orders_cs,
            "breakeven_orders_per_store_night_adj": breakeven_orders_adj,
            "actual_avg_orders_per_store_night": night_orders / len(sn_df),
            "on_time_pct": float(night_row["on_time_pct"]),
            "refund_rate_gmv_pct": float(night_row["refund_rate_gmv_pct"]),
        },
        "day_post_launch": {
            "delivered_orders": int(day_row["delivered_orders"]),
            "gmv": float(day_row["gmv"]),
            "net_gmv": float(day_row["net_gmv"]),
            "net_revenue_cost_sheet": float(day_row["net_rev_cs"]),
            "net_revenue_refund_adj_margin": float(day_row["net_rev_adj"]),
            "rider_cost": float(day_row["rider_cost"]),
            "packaging_cost": float(day_row["packaging_cost"]),
            "total_contribution_cost_sheet": float(day_row["contrib_cs"]),
            "total_contribution_refund_adj": float(day_row["contrib_adj"]),
            "total_contribution_full_refund": float(day_row["contrib_full_ref"]),
            "cm_per_order_cost_sheet": float(day_row["contrib_cs"] / day_row["delivered_orders"]),
            "cm_per_order_refund_adj": float(day_row["contrib_adj"] / day_row["delivered_orders"]),
            "cm_per_order_full_refund": float(day_row["contrib_full_ref"] / day_row["delivered_orders"]),
            "on_time_pct": float(day_row["on_time_pct"]),
            "refund_rate_gmv_pct": float(day_row["refund_rate_gmv_pct"]),
        },
        "reconciliation": {
            "store_night_cost_total_spine": total_sn_cost,
            "store_night_cost_allocated_orders": alloc_sum,
            "zero_order_store_night_cost": zero_sn_cost,
            "diff_inr": abs((alloc_sum + zero_sn_cost) - total_sn_cost),
        },
        "all_time_kpis": {k: float(v) for k, v in all_time_kpis.items()},
        "city_night": city_night.to_dict(orient="records"),
        "exp_night_order_economics": exp_order_econ.to_dict(orient="records"),
    }

    with open(REPORTS_DIR / "unit_economics_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=== UNIT ECONOMICS COMPLETE ===")
    n = summary["night_post_launch"]
    d = summary["day_post_launch"]
    print(f"Night ({n['delivered_orders']:,} orders): CM/order cost_sheet = INR {n['cm_per_order_cost_sheet']:+.2f} | refund-adj = INR {n['cm_per_order_refund_adj']:+.2f} | full-refund = INR {n['cm_per_order_full_refund']:+.2f}")
    print(f"  Var CM excl. store cost: cost_sheet = INR {n['variable_cm_excl_store_cost_sheet']:+.2f} | refund-adj = INR {n['variable_cm_excl_store_refund_adj']:+.2f}")
    print(f"  Total Night CM: cost_sheet = INR {n['total_contribution_cost_sheet']:+,.2f} | refund-adj = INR {n['total_contribution_refund_adj']:+,.2f}")
    print(f"  Avg orders/store-night = {n['actual_avg_orders_per_store_night']:.2f} | Break-even (cs) = {n['breakeven_orders_per_store_night_cs']}")
    print(f"Day ({d['delivered_orders']:,} orders): CM/order cost_sheet = INR {d['cm_per_order_cost_sheet']:+.2f} | refund-adj = INR {d['cm_per_order_refund_adj']:+.2f}")
    print("City Night CM/order (cost_sheet):")
    for r in summary["city_night"]:
        print(f"  {r['city']}: INR {r['cm_per_order_cs']:+.2f}/order (total INR {r['total_contrib_cs']:+,.2f}, avg {r['avg_orders_per_store_night']:.1f}/store-night)")
    return summary


if __name__ == "__main__":
    run_unit_economics()
