"""Automated Validation Test Suite (Phase 10) for Zippto Night Owl Analytics.

Verifies:
1. Unique order grain in delivered orders & DuckDB analytical view
2. Timezone normalization & valid night/day classification (00:00-04:00 IST)
3. No unintended join fan-out / duplicate joins
4. Exact refund reconciliation (no double-counting, no orphan refunds)
5. Zero test orders in final delivered metrics
6. Correct launch-date filter (2026-09-28 00:00:00 IST)
7. Complete store-night spine & cost inclusion (including zero-order night rule)
8. Consistent KPI totals between DuckDB SQL and dashboard aggregate CSVs
9. Valid experiment denominators (ITT = all 42,000 assigned users) & CIs
10. All 12 business questions present and non-empty
11. Raw input files untouched / present
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
AGG_DIR = PROCESSED_DIR / "aggregates"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"
DB_PATH = PROCESSED_DIR / "zippto_analytics.duckdb"


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


def test_raw_files_present():
    expected = {
        "README.md",
        "questions.md",
        "orders.csv",
        "customers.csv",
        "stores.csv",
        "riders.csv",
        "experiment_assignment.csv",
        "cost_rider_by_hour.csv",
        "cost_sheet.json",
    }
    actual = {p.name for p in RAW_DIR.iterdir() if p.is_file()}
    assert expected.issubset(actual)


def test_unique_order_grain(con):
    total, uniq = con.execute("SELECT COUNT(*), COUNT(DISTINCT order_id) FROM v_order_economics").fetchone()
    assert total == uniq == 316981


def test_no_test_orders_in_final_metrics(con):
    cnt = con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE customer_id = 'C_TEST_QA'").fetchone()[0]
    assert cnt == 0
    cnt_clean = con.execute("SELECT COUNT(*) FROM orders_all_clean WHERE is_test = true").fetchone()[0]
    assert cnt_clean == 0


def test_valid_timezone_and_night_classification(con):
    bad_hours = con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE hour_ist < 0 OR hour_ist > 23").fetchone()[0]
    assert bad_hours == 0
    bad_night = con.execute("""
        SELECT COUNT(*) FROM v_delivered_orders
        WHERE (is_night AND hour_ist NOT IN (0, 1, 2, 3))
           OR (NOT is_night AND hour_ist IN (0, 1, 2, 3))
    """).fetchone()[0]
    assert bad_night == 0
    # Pre-launch must have zero night orders
    pre_night = con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE (NOT since_launch) AND is_night").fetchone()[0]
    assert pre_night == 0
    # Launch-date filter boundary verification
    bad_launch = con.execute("""
        SELECT COUNT(*) FROM v_delivered_orders
        WHERE (since_launch AND created_at_ist < TIMESTAMP '2026-09-28 00:00:00')
           OR (NOT since_launch AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00')
    """).fetchone()[0]
    assert bad_launch == 0


def test_utc_count_evidence_rule():
    raw_df = pd.read_csv(RAW_DIR / "orders.csv", usecols=["source_system", "created_at"])
    is_leg = raw_df["source_system"] == "legacy_pos"
    is_z = raw_df["created_at"].str.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
    assert (is_leg == is_z).all()
    assert int(is_leg.sum()) == 102224


def test_no_duplicate_joins_and_referential_integrity(con):
    # All customers, stores, riders, experiment assignments matched
    assert con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE experiment_group IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE night_enabled IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE rider_id NOT IN (SELECT rider_id FROM riders)").fetchone()[0] == 0
    # Store city matches order city 100%
    mismatch = con.execute("""
        SELECT COUNT(*) FROM v_delivered_orders d
        JOIN stores s ON d.store_id = s.store_id
        WHERE d.city <> s.city
    """).fetchone()[0]
    assert mismatch == 0


def test_refund_reconciliation_no_double_counting(con):
    ref_tbl = con.execute("SELECT COUNT(*), SUM(refund_amount) FROM refunds").fetchone()
    ord_ref = con.execute("SELECT SUM(refund_txn_count), SUM(refund_amount) FROM v_delivered_orders").fetchone()
    assert ref_tbl[0] == ord_ref[0] == 10005
    assert abs(ref_tbl[1] - ord_ref[1]) < 1e-4
    # Zero refunds attached to cancelled orders
    canc_ref = con.execute("""
        SELECT COUNT(*) FROM refunds r
        JOIN orders_cancelled c ON r.base_order_id = c.order_id
    """).fetchone()[0]
    assert canc_ref == 0
    # All net_gmv strictly >= 0 (no refund > GMV)
    neg_net_gmv = con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE net_gmv < -1e-6").fetchone()[0]
    assert neg_net_gmv == 0


def test_store_night_cost_inclusion(con):
    sn_rows, sn_cost, zero_cost = con.execute("""
        SELECT COUNT(*), SUM(store_night_cost_inr),
               SUM(CASE WHEN is_zero_order_night THEN store_night_cost_inr ELSE 0.0 END)
        FROM v_store_nights
    """).fetchone()
    assert sn_rows == 16 * 56 == 896
    assert abs(sn_cost - 896 * 2300.0) < 1e-4
    alloc_cost = con.execute("SELECT SUM(night_store_cost_allocated) FROM v_order_economics").fetchone()[0]
    assert abs((alloc_cost + zero_cost) - sn_cost) < 1e-3
    # No night orders from non-night-enabled stores
    bad_store = con.execute("""
        SELECT COUNT(*) FROM v_delivered_orders
        WHERE since_launch AND is_night AND NOT night_enabled
    """).fetchone()[0]
    assert bad_store == 0


def test_sql_vs_dashboard_cube_consistency(con):
    cube = pd.read_csv(AGG_DIR / "orders_cube.csv")
    sql_row = con.execute("""
        SELECT COUNT(*), SUM(gmv), SUM(refund_amount), SUM(rider_cost),
               SUM(packaging_cost), SUM(night_store_cost_allocated),
               SUM(contribution_cost_sheet), SUM(contribution_refund_adj_margin)
        FROM v_order_economics
    """).fetchone()
    assert int(cube["delivered_orders"].sum()) == sql_row[0]
    assert abs(float(cube["gmv"].sum()) - sql_row[1]) < 1e-2
    assert abs(float(cube["refund_amount"].sum()) - sql_row[2]) < 1e-2
    assert abs(float(cube["rider_cost"].sum()) - sql_row[3]) < 1e-2
    assert abs(float(cube["packaging_cost"].sum()) - sql_row[4]) < 1e-2
    assert abs(float(cube["night_store_cost_allocated"].sum()) - sql_row[5]) < 1e-2
    assert abs(float(cube["contribution_cost_sheet"].sum()) - sql_row[6]) < 1e-2
    assert abs(float(cube["contribution_refund_adj_margin"].sum()) - sql_row[7]) < 1e-2


def test_experiment_denominators_and_cis():
    with open(REPORTS_DIR / "experiment_summary.json", "r", encoding="utf-8") as f:
        exp = json.load(f)
    assert exp["n_assigned_total"] == 42000
    assert exp["n_free_delivery"] + exp["n_control"] == 42000
    assert exp["balance_checks"]["srm_50_50"]["balanced_at_001"] is True
    for key in [
        "conversion",
        "night_orders_per_user",
        "night_aov_purchasers",
        "night_cm_per_user_cost_sheet",
        "night_cm_per_user_refund_adj",
        "day_orders_per_user",
    ]:
        m = exp[key]
        assert m["ci95_low"] <= m["abs_diff"] <= m["ci95_high"], f"CI bounds invalid for {key}"
        p = m.get("boot_p_value", m.get("z_p_value", 0.5))
        assert 0.0 <= p <= 1.0


def test_all_12_business_questions_and_sql_files():
    ans = pd.read_csv(REPORTS_DIR / "answers.csv")
    assert len(ans) == 12
    assert ans["question_number"].tolist() == [f"Q{i}" for i in range(1, 13)]
    assert ans["result"].notna().all()
    assert (ans["result"].str.len() > 0).all()
    sql_files = list(SQL_DIR.glob("q*.sql"))
    assert len(sql_files) == 12
    for sf in ans["sql_file"]:
        assert (PROJECT_ROOT / sf).exists(), f"Missing SQL file: {sf}"


def test_cleaning_log_reconciliation():
    with open(REPORTS_DIR / "data_quality_report.json", "r", encoding="utf-8") as f:
        dq = json.load(f)
    rc = dq["row_reconciliation"]
    assert rc["raw_orders_rows"] - rc["genuine_duplicate_rows_removed"] == rc["rows_after_dedup"]
    assert rc["rows_after_dedup"] - rc["test_rows_removed_after_dedup"] == rc["rows_after_removing_test"]
    assert (
        rc["cleaned_delivered_orders"] + rc["cleaned_refund_rows"] + rc["cleaned_cancelled_orders"]
        == rc["rows_after_removing_test"]
    )
    assert rc["delivered_pre_launch"] + rc["delivered_since_launch"] == rc["cleaned_delivered_orders"]
    assert rc["delivered_night_since_launch"] + rc["delivered_day_since_launch"] == rc["delivered_since_launch"]


def test_no_non_test_discount_exceeds_gmv(con):
    cnt = con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE discount > gmv").fetchone()[0]
    assert cnt == 0, f"Found {cnt} non-test delivered orders where discount > gmv"


def test_q10_sql_is_dynamic_and_accurate(con):
    q10_sql = (SQL_DIR / "q10_duplicate_order_rows_removed.sql").read_text(encoding="utf-8")
    assert "read_csv_auto" in q10_sql, "Q10 SQL must read raw orders.csv dynamically, not hardcode constants"
    q10_exec = q10_sql.replace("'data/raw/orders.csv'", f"'{(RAW_DIR / 'orders.csv').as_posix()}'")
    r = con.execute(q10_exec).fetchdf().iloc[0]
    assert int(r["exact_full_row_duplicates"]) == 1133
    assert int(r["hidden_tz_or_city_duplicates"]) == 2569
    assert int(r["genuine_duplicate_rows_removed"]) == 3702


def test_experiment_variable_cm_and_standalone_counterfactual():
    with open(REPORTS_DIR / "experiment_summary.json", "r", encoding="utf-8") as f:
        exp = json.load(f)
    for key in ["night_var_cm_per_user_cost_sheet", "night_var_cm_per_user_refund_adj", "total_var_cm_per_user_cost_sheet"]:
        m = exp[key]
        assert m["ci95_low"] <= m["abs_diff"] <= m["ci95_high"], f"CI bounds invalid for {key}"
    # Variable CM diff must be less negative than allocated CM diff (fixed store cost not double-charged)
    assert exp["night_var_cm_per_user_cost_sheet"]["abs_diff"] > exp["night_cm_per_user_cost_sheet"]["abs_diff"]
    sc = exp["city_standalone_control_counterfactual"]
    assert len(sc) == 4
    sc_map = {r["city"]: r for r in sc}
    assert sc_map["Bengaluru"]["standalone_cm_cs_per_order"] > 0
    assert sc_map["Mumbai"]["standalone_cm_cs_per_order"] < 0  # borderline negative at 100% control volume!
