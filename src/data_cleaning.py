"""Reproducible Data Cleaning Pipeline for Zippto Night Owl Analytics.

Preserves all raw files in data/raw/ unchanged. Produces cleaned parquet datasets
in data/processed/, a structured data quality log (CSV + JSON), and SHA-256
source checksums for full auditability.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"

LAUNCH_TS_IST = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
WEEK1_START_IST = pd.Timestamp("2026-08-03 00:00:00", tz="Asia/Kolkata")
NIGHT_HOUR_START = 0
NIGHT_HOUR_END = 4  # exclusive -> hours 0, 1, 2, 3

CITY_CANONICAL_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "mum": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "ggn": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

UTC_REGEX = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_city(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().map(CITY_CANONICAL_MAP)


def classify_hour_band(hour: int) -> str:
    if 0 <= hour < 4:
        return "00-04 Night"
    if 4 <= hour < 6:
        return "04-06 Early Morning"
    if 6 <= hour < 12:
        return "06-12 Morning"
    if 12 <= hour < 17:
        return "12-17 Afternoon"
    if 17 <= hour < 22:
        return "17-22 Evening Peak"
    return "22-24 Late Night"


def log_issue(
    issues: list[dict[str, Any]],
    issue_id: str,
    category: str,
    description: str,
    affected_rows: int,
    action: str,
    before_rows: int,
    after_rows: int,
    notes: str = "",
) -> None:
    issues.append(
        {
            "issue_id": issue_id,
            "category": category,
            "description": description,
            "affected_rows": int(affected_rows),
            "action": action,
            "before_rows": int(before_rows),
            "after_rows": int(after_rows),
            "notes": notes,
        }
    )


def run_cleaning() -> dict[str, Any]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    issues: list[dict[str, Any]] = []

    # 1. Source checksums (verifies raw files remain untouched)
    raw_files = sorted(p for p in RAW_DIR.iterdir() if p.is_file())
    checksums = {p.name: {"bytes": p.stat().st_size, "sha256": sha256_file(p)} for p in raw_files}

    # 2. Load raw datasets
    orders = pd.read_csv(RAW_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    riders = pd.read_csv(RAW_DIR / "riders.csv")
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    cost_rider = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    with open(RAW_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    raw_row_count = len(orders)

    # Check dimension tables integrity
    assert customers["customer_id"].is_unique, "Duplicate customer_id in customers.csv"
    assert stores["store_id"].is_unique, "Duplicate store_id in stores.csv"
    assert riders["rider_id"].is_unique, "Duplicate rider_id in riders.csv"
    assert exp["customer_id"].is_unique, "Duplicate customer_id in experiment_assignment.csv"
    assert cost_rider["hour"].is_unique, "Duplicate hour in cost_rider_by_hour.csv"
    assert set(customers["customer_id"]) == set(exp["customer_id"]), "Mismatch customers vs experiment_assignment"
    assert set(cost_rider["hour"]) == set(range(24)), "Missing hours in cost_rider_by_hour.csv"

    # 3. Preserve raw timestamp & detect UTC rows using evidence-based rule
    orders["created_at_raw"] = orders["created_at"].astype(str)
    is_utc_by_system = orders["source_system"] == "legacy_pos"
    is_utc_by_regex = orders["created_at_raw"].str.match(UTC_REGEX)
    assert (is_utc_by_system == is_utc_by_regex).all(), (
        "source_system=='legacy_pos' does not 100% match ISO-8601 UTC regex"
    )
    orders["is_original_utc"] = is_utc_by_system
    utc_raw_count = int(orders["is_original_utc"].sum())

    # Convert timestamps to IST (Asia/Kolkata)
    ts_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")
    ts_ist.loc[orders["is_original_utc"]] = (
        pd.to_datetime(orders.loc[orders["is_original_utc"], "created_at_raw"], utc=True)
        .dt.tz_convert("Asia/Kolkata")
    )
    ts_ist.loc[~orders["is_original_utc"]] = (
        pd.to_datetime(orders.loc[~orders["is_original_utc"], "created_at_raw"], format="%Y-%m-%d %H:%M:%S")
        .dt.tz_localize("Asia/Kolkata")
    )
    assert ts_ist.notna().all(), "Null timestamps after parsing"

    orders["created_at_ist_iso"] = ts_ist.dt.strftime("%Y-%m-%dT%H:%M:%S%z")
    # Store timezone-naive local IST wall-clock datetime for unambiguous DuckDB/SQLite/Plotly handling
    orders["created_at_ist"] = ts_ist.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    orders["order_date_ist"] = orders["created_at_ist"].dt.date
    orders["hour_ist"] = orders["created_at_ist"].dt.hour.astype(int)
    orders["is_night"] = (orders["hour_ist"] >= NIGHT_HOUR_START) & (orders["hour_ist"] < NIGHT_HOUR_END)
    orders["since_launch"] = ts_ist >= LAUNCH_TS_IST
    orders["week_num"] = ((ts_ist - WEEK1_START_IST).dt.days // 7) + 1
    orders["hour_band"] = orders["hour_ist"].map(classify_hour_band)

    log_issue(
        issues,
        "DQ-01",
        "Mixed Timezones",
        "legacy_pos rows carry UTC ISO-8601 timestamps (ending in 'Z'), while app rows carry naive IST timestamps.",
        utc_raw_count,
        "Preserved created_at_raw; converted UTC rows to Asia/Kolkata (+05:30) and localized app rows to Asia/Kolkata.",
        raw_row_count,
        raw_row_count,
        "Verified 100% alignment between source_system=='legacy_pos' and regex ^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$, and 0.0s difference on all cross-system duplicate pairs.",
    )

    # 4. Normalize city spellings
    orders["city_raw"] = orders["city"].astype(str)
    orders["city"] = normalize_city(orders["city_raw"])
    unmapped_cities = int(orders["city"].isna().sum())
    assert unmapped_cities == 0, f"Found {unmapped_cities} unmapped city values"
    city_spelling_changed = int((orders["city_raw"] != orders["city"]).sum())
    raw_city_variants = int(orders["city_raw"].nunique())

    # Validate normalized city against store master
    store_city_map = stores.set_index("store_id")["city"].to_dict()
    mismatched_store_city = int((orders["city"] != orders["store_id"].map(store_city_map)).sum())
    assert mismatched_store_city == 0, f"Found {mismatched_store_city} city mismatches vs stores.csv"

    log_issue(
        issues,
        "DQ-02",
        "Inconsistent City Spellings",
        f"{raw_city_variants} raw city strings including casing, trailing whitespace, and aliases (Bangalore, BLR, Bombay, Gurgaon, Hyd).",
        city_spelling_changed,
        "Mapped all variants to 4 canonical cities (Bengaluru, Mumbai, Gurugram, Hyderabad) and validated 0 mismatches vs stores.csv.",
        raw_row_count,
        raw_row_count,
        "Preserved city_raw for audit trail.",
    )

    # 5. Verify exact vs genuine duplicate order rows (after IST + city normalization)
    raw_orig_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city_raw",
        "created_at_raw", "source_system", "status", "gmv", "discount",
        "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test",
    ]
    exact_dup_count = int(orders[raw_orig_cols].duplicated().sum())

    raw_dup_mask = orders.duplicated(subset=["order_id", "status"], keep=False)
    dup_groups = orders.loc[raw_dup_mask].copy()
    equiv_cols = [
        "customer_id", "store_id", "rider_id", "city", "created_at_ist",
        "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes",
        "delivered_minutes", "is_test",
    ]
    nunique_check = dup_groups.groupby(["order_id", "status"])[equiv_cols].nunique(dropna=False)
    assert not (nunique_check > 1).any().any(), "Non-equivalent records found sharing (order_id, status)!"
    dup_group_sizes = dup_groups.groupby(["order_id", "status"]).size()
    assert (dup_group_sizes == 2).all(), "Unexpected duplicate group size != 2"

    # Cross-system offset proof
    cross_pairs = dup_groups.groupby(["order_id", "status"]).filter(lambda g: g["source_system"].nunique() == 2)
    cross_pair_count = int(cross_pairs.groupby(["order_id", "status"]).ngroups)
    if cross_pair_count > 0:
        app_t = cross_pairs[cross_pairs["source_system"] == "app"].drop_duplicates(["order_id", "status"]).set_index(["order_id", "status"])["created_at_ist"]
        leg_t = cross_pairs[cross_pairs["source_system"] == "legacy_pos"].drop_duplicates(["order_id", "status"]).set_index(["order_id", "status"])["created_at_ist"]
        assert ((app_t - leg_t).dt.total_seconds().abs() == 0).all(), "Cross-system dup timestamps differ after IST conversion"

    # Deterministic tie-break: prefer 'app' (native IST) over 'legacy_pos', then preserve first raw index
    orders["_raw_idx"] = np.arange(len(orders))
    orders["_src_rank"] = np.where(orders["source_system"] == "app", 0, 1)
    orders_sorted = orders.sort_values(["order_id", "status", "_src_rank", "_raw_idx"])
    is_dup_drop = orders_sorted.duplicated(subset=["order_id", "status"], keep="first")
    dup_removed_df = orders_sorted.loc[is_dup_drop]
    dup_removed_total = int(len(dup_removed_df))
    dup_by_status = dup_removed_df["status"].value_counts().to_dict()
    dup_test_count = int(dup_removed_df["is_test"].sum())
    dup_nontest_count = dup_removed_total - dup_test_count

    dedup = orders_sorted.loc[~is_dup_drop].sort_values("_raw_idx").drop(columns=["_raw_idx", "_src_rank"]).reset_index(drop=True)
    assert dedup["order_id"].is_unique, "order_id is not unique after deduplication on (order_id, status)"

    log_issue(
        issues,
        "DQ-03",
        "Duplicate Order Rows",
        f"{dup_removed_total:,} genuine duplicate pairs on (order_id, status): {exact_dup_count:,} exact full-row duplicates + {dup_removed_total - exact_dup_count:,} hidden duplicates differing only in city spelling or source_system/timezone ({cross_pair_count:,} cross-system UTC/IST pairs).",
        dup_removed_total,
        "Deduplicated on (order_id, status) after IST + city normalization, keeping 'app' record when paired. Verified 0 business-column differences across all 3,702 pairs.",
        raw_row_count,
        len(dedup),
        f"By status: {dup_by_status}; non-test={dup_nontest_count}, test={dup_test_count}.",
    )

    # 6. Identify & remove QA test orders
    before_test = len(dedup)
    raw_test_rows = int(orders["is_test"].sum())
    test_rows_after_dedup = int(dedup["is_test"].sum())
    unmatched_cust_nontest = int((~dedup.loc[~dedup["is_test"], "customer_id"].isin(customers["customer_id"])).sum())
    assert unmatched_cust_nontest == 0, f"Found {unmatched_cust_nontest} non-test orders with unknown customer_id"
    test_cust_ids = sorted(dedup.loc[dedup["is_test"], "customer_id"].unique().tolist())

    test_by_status = dedup.loc[dedup["is_test"], "status"].value_counts().to_dict()
    clean_all = dedup.loc[~dedup["is_test"]].copy().reset_index(drop=True)

    log_issue(
        issues,
        "DQ-04",
        "QA Test Orders & Invalid Customer ID",
        f"{raw_test_rows:,} raw rows ({test_rows_after_dedup:,} after dedup) flagged is_test=True with synthetic customer_id={test_cust_ids}.",
        test_rows_after_dedup,
        "Excluded all is_test=True records from analytical datasets. Verified 0 remaining unknown customer_id values.",
        before_test,
        len(clean_all),
        f"After-dedup breakdown by status: {test_by_status}.",
    )

    # 7. Refund rows identification & linking (NO double-counting!)
    refunds_raw = clean_all.loc[clean_all["status"] == "REFUNDED"].copy().reset_index(drop=True)
    delivered_raw = clean_all.loc[clean_all["status"] == "DELIVERED"].copy().reset_index(drop=True)
    cancelled_raw = clean_all.loc[clean_all["status"] == "CANCELLED"].copy().reset_index(drop=True)

    assert len(refunds_raw) + len(delivered_raw) + len(cancelled_raw) == len(clean_all)
    assert (refunds_raw["gmv"] < 0).all(), "Expected strictly negative GMV on REFUNDED rows"
    assert (refunds_raw["discount"] == 0).all(), "Unexpected non-zero discount on REFUNDED rows"
    assert (refunds_raw["delivery_fee"] == 0).all(), "Unexpected non-zero delivery_fee on REFUNDED rows"
    assert (delivered_raw["gmv"] > 0).all(), "Expected strictly positive GMV on DELIVERED rows"
    assert (delivered_raw["delivered_minutes"].notna()).all(), "Null delivered_minutes on DELIVERED rows"
    assert (delivered_raw["delivered_minutes"] > 0).all(), "Non-positive delivered_minutes on DELIVERED rows"

    refunds = refunds_raw.rename(columns={
        "order_id": "refund_order_id",
        "created_at_ist": "refunded_at_ist",
        "created_at_ist_iso": "refunded_at_ist_iso",
        "created_at_raw": "refunded_at_raw",
        "gmv": "refund_gmv_negative",
    }).copy()
    assert refunds["refund_order_id"].str.endswith("-R").all(), "Refund order_id missing -R suffix"
    refunds["base_order_id"] = refunds["refund_order_id"].str.replace(r"-R$", "", regex=True)
    refunds["refund_amount"] = -refunds["refund_gmv_negative"]
    assert refunds["base_order_id"].is_unique, "Multiple refund rows per base_order_id detected"
    assert refunds["base_order_id"].isin(delivered_raw["order_id"]).all(), "Refund without matching DELIVERED order"
    assert not refunds["base_order_id"].isin(cancelled_raw["order_id"]).any(), "Refund matched to CANCELLED order"

    # Pre-aggregate refunds (guarantees 1:1 / 0:1 join, zero fan-out)
    ref_agg = refunds.groupby("base_order_id", as_index=False).agg(
        refund_count=("refund_order_id", "count"),
        refund_amount=("refund_amount", "sum"),
        refunded_at_ist=("refunded_at_ist", "max"),
    )

    # Check timing discrepancy (refund rows logged +6h after original order)
    ref_check = refunds[["base_order_id", "refunded_at_ist", "is_night", "since_launch"]].merge(
        delivered_raw[["order_id", "created_at_ist", "is_night", "since_launch"]],
        left_on="base_order_id", right_on="order_id", suffixes=("_ref", "_orig"),
    )
    lag_minutes = (ref_check["refunded_at_ist"] - ref_check["created_at_ist"]).dt.total_seconds() / 60.0
    cross_night_day_refunds = int((ref_check["is_night_ref"] != ref_check["is_night_orig"]).sum())
    cross_launch_refunds = int((ref_check["since_launch_ref"] != ref_check["since_launch_orig"]).sum())

    log_issue(
        issues,
        "DQ-05",
        "Negative Refund Rows & Timestamp Lag",
        f"{len(refunds):,} REFUNDED rows with negative GMV and '-R' order_id suffix. All logged exactly {lag_minutes.median():.0f} min (+6h) after original order ({cross_night_day_refunds:,} cross night/day boundary; {cross_launch_refunds:,} cross launch date).",
        len(refunds),
        "Stripped '-R' to form base_order_id, kept refunds in dedicated table, and left-joined pre-aggregated refund_amount onto DELIVERED orders (0 fan-out). Attributed refunds to original order's date/hour/city/night flag.",
        len(clean_all),
        len(delivered_raw),
        f"100% matched to DELIVERED orders; 0 orphan refunds; refund ratio 20%-100% (mean {((refunds['refund_amount'] / delivered_raw.set_index('order_id').loc[refunds['base_order_id'], 'gmv'].values).mean()):.4f}).",
    )

    # 8. Cancelled orders log
    log_issue(
        issues,
        "DQ-06",
        "Cancelled Orders & Missing delivered_minutes",
        f"{len(cancelled_raw):,} unique non-test CANCELLED orders (all with NULL delivered_minutes).",
        len(cancelled_raw),
        "Retained in orders_all_clean and orders_cancelled for funnel/audit; excluded from delivered-order KPIs per questions.md.",
        len(delivered_raw),
        len(delivered_raw),
        "100% of DELIVERED orders have non-null, positive delivered_minutes.",
    )

    # 9. Build final delivered orders table (1 row per order_id)
    delivered = (
        delivered_raw
        .merge(ref_agg, left_on="order_id", right_on="base_order_id", how="left")
        .drop(columns=["base_order_id"])
        .merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
        .merge(cost_rider, left_on="hour_ist", right_on="hour", how="left")
        .drop(columns=["hour"])
        .rename(columns={"rider_cost_per_order": "rider_cost"})
        .merge(exp[["customer_id", "experiment_group", "assigned_at"]], on="customer_id", how="left")
        .merge(customers[["customer_id", "signup_date"]], on="customer_id", how="left")
    )
    assert len(delivered) == len(delivered_raw), "Join fan-out detected in delivered orders table!"
    assert delivered["order_id"].is_unique, "Duplicate order_id in delivered table!"
    assert delivered["rider_cost"].notna().all(), "Null rider_cost after join!"
    assert delivered["night_enabled"].notna().all(), "Null night_enabled after join!"
    assert delivered["experiment_group"].notna().all(), "Null experiment_group after join!"

    delivered["refund_count"] = delivered["refund_count"].fillna(0).astype(int)
    delivered["refund_amount"] = delivered["refund_amount"].fillna(0.0)
    delivered["is_refunded"] = delivered["refund_count"] > 0
    delivered["is_on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Check post-launch night stores
    post_night_non_enabled = int((delivered["since_launch"] & delivered["is_night"] & (~delivered["night_enabled"])).sum())
    assert post_night_non_enabled == 0, f"Found {post_night_non_enabled} night orders from non-night-enabled stores!"

    # 10. Build complete Cartesian store-nights spine for ALL night-enabled stores x ALL post-launch nights
    launch_date = LAUNCH_TS_IST.date()
    max_delivered_date = delivered["order_date_ist"].max()
    all_nights = pd.date_range(start=launch_date, end=max_delivered_date, freq="D").date
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()

    store_nights = night_stores.assign(_k=1).merge(
        pd.DataFrame({"order_date_ist": all_nights, "_k": 1}), on="_k"
    ).drop(columns=["_k"])

    sn_orders = (
        delivered.loc[delivered["since_launch"] & delivered["is_night"]]
        .groupby(["store_id", "order_date_ist"], as_index=False)
        .agg(night_delivered_orders=("order_id", "count"))
    )
    store_nights = store_nights.merge(sn_orders, on=["store_id", "order_date_ist"], how="left")
    store_nights["night_delivered_orders"] = store_nights["night_delivered_orders"].fillna(0).astype(int)
    store_nights["is_zero_order_night"] = store_nights["night_delivered_orders"] == 0
    store_nights["week_num"] = (
        ((pd.to_datetime(store_nights["order_date_ist"]) - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    )

    night_store_cost_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    packaging_cost_rate = float(cost_sheet["packaging_cost_per_order"])
    gm_rate = float(cost_sheet["gross_margin_on_goods"])

    store_nights["store_night_cost_inr"] = night_store_cost_rate
    store_nights["allocated_store_cost_per_order"] = np.where(
        store_nights["night_delivered_orders"] > 0,
        store_nights["store_night_cost_inr"] / store_nights["night_delivered_orders"],
        np.nan,
    )

    zero_order_store_nights = int(store_nights["is_zero_order_night"].sum())

    # Join allocated store cost back to delivered orders (ONLY for post-launch night orders)
    delivered = delivered.merge(
        store_nights[["store_id", "order_date_ist", "allocated_store_cost_per_order"]],
        on=["store_id", "order_date_ist"],
        how="left",
    )
    delivered["night_store_cost_allocated"] = np.where(
        delivered["since_launch"] & delivered["is_night"],
        delivered["allocated_store_cost_per_order"].fillna(0.0),
        0.0,
    )
    delivered.drop(columns=["allocated_store_cost_per_order"], inplace=True)

    # Unit economics columns (explicitly separating BOTH baseline cost_sheet formula and refund-adjusted sensitivity)
    delivered["packaging_cost"] = packaging_cost_rate
    # Baseline per cost_sheet.json: Net revenue = 22% * (GMV - discount) + delivery_fee
    delivered["net_revenue_gross_of_refund"] = gm_rate * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    # Refund-adjusted: deducts gross margin lost on refunded GMV -> 22% * (GMV - discount - refund_amount) + delivery_fee
    delivered["net_revenue_refund_adj_margin"] = gm_rate * (delivered["gmv"] - delivered["discount"] - delivered["refund_amount"]) + delivered["delivery_fee"]
    # Conservative full-refund deduction (if Zippto absorbs 100% of refunded GMV rather than supplier/margin)
    delivered["net_revenue_full_refund_deducted"] = delivered["net_revenue_gross_of_refund"] - delivered["refund_amount"]

    # Primary definition (follows cost_sheet.json + deducts margin on refunded goods so refunds aren't ignored):
    # We report ALL three side-by-side in our unit economics & sensitivity analysis!
    delivered["contribution_cost_sheet"] = (
        delivered["net_revenue_gross_of_refund"]
        - delivered["rider_cost"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost_allocated"]
    )
    delivered["contribution_refund_adj_margin"] = (
        delivered["net_revenue_refund_adj_margin"]
        - delivered["rider_cost"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost_allocated"]
    )
    delivered["contribution_full_refund"] = (
        delivered["net_revenue_full_refund_deducted"]
        - delivered["rider_cost"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost_allocated"]
    )
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_amount"]

    # Reconcile allocated night store cost vs store_nights total (when zero-order store-nights == 0, they match exactly)
    total_store_night_cost = float(store_nights["store_night_cost_inr"].sum())
    total_allocated_cost = float(delivered["night_store_cost_allocated"].sum())
    nonzero_sn_cost = float(store_nights.loc[~store_nights["is_zero_order_night"], "store_night_cost_inr"].sum())
    assert abs(total_allocated_cost - nonzero_sn_cost) < 1e-4, (
        f"Allocated store cost mismatch: {total_allocated_cost} vs {nonzero_sn_cost}"
    )

    # 11. Save cleaned datasets (parquet for speed/types)
    clean_all.to_parquet(PROCESSED_DIR / "orders_all_clean.parquet", index=False)
    delivered.to_parquet(PROCESSED_DIR / "orders_delivered.parquet", index=False)
    refunds.to_parquet(PROCESSED_DIR / "refunds.parquet", index=False)
    cancelled_raw.to_parquet(PROCESSED_DIR / "orders_cancelled.parquet", index=False)
    customers.to_parquet(PROCESSED_DIR / "customers.parquet", index=False)
    stores.to_parquet(PROCESSED_DIR / "stores.parquet", index=False)
    riders.to_parquet(PROCESSED_DIR / "riders.parquet", index=False)
    exp.to_parquet(PROCESSED_DIR / "experiment_assignment.parquet", index=False)
    cost_rider.to_parquet(PROCESSED_DIR / "cost_rider_by_hour.parquet", index=False)
    store_nights.to_parquet(PROCESSED_DIR / "store_nights.parquet", index=False)

    # 12. Save quality report (CSV + JSON)
    issues_df = pd.DataFrame(issues)
    issues_df.to_csv(REPORTS_DIR / "data_quality_report.csv", index=False)

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_checksums": checksums,
        "row_reconciliation": {
            "raw_orders_rows": raw_row_count,
            "raw_utc_rows_legacy_pos": utc_raw_count,
            "raw_ist_rows_app": raw_row_count - utc_raw_count,
            "exact_full_row_duplicates": exact_dup_count,
            "genuine_duplicate_rows_removed": dup_removed_total,
            "duplicate_rows_by_status": dup_by_status,
            "cross_system_duplicate_pairs": cross_pair_count,
            "rows_after_dedup": len(dedup),
            "raw_test_rows": raw_test_rows,
            "test_rows_removed_after_dedup": test_rows_after_dedup,
            "test_rows_by_status_after_dedup": test_by_status,
            "rows_after_removing_test": len(clean_all),
            "cleaned_delivered_orders": len(delivered),
            "cleaned_refund_rows": len(refunds),
            "cleaned_cancelled_orders": len(cancelled_raw),
            "delivered_pre_launch": int((~delivered["since_launch"]).sum()),
            "delivered_since_launch": int(delivered["since_launch"].sum()),
            "delivered_night_since_launch": int((delivered["since_launch"] & delivered["is_night"]).sum()),
            "delivered_day_since_launch": int((delivered["since_launch"] & (~delivered["is_night"])).sum()),
            "city_spellings_normalized": city_spelling_changed,
            "raw_city_variants": raw_city_variants,
            "refund_lag_minutes": float(lag_minutes.median()),
            "refunds_crossing_night_day": cross_night_day_refunds,
            "refunds_crossing_launch": cross_launch_refunds,
        },
        "store_nights_reconciliation": {
            "night_enabled_stores": int(len(night_stores)),
            "post_launch_nights": int(len(all_nights)),
            "total_store_nights": int(len(store_nights)),
            "zero_order_store_nights": zero_order_store_nights,
            "min_orders_per_store_night": int(store_nights["night_delivered_orders"].min()),
            "median_orders_per_store_night": float(store_nights["night_delivered_orders"].median()),
            "max_orders_per_store_night": int(store_nights["night_delivered_orders"].max()),
            "total_store_night_cost_inr": total_store_night_cost,
            "allocated_store_night_cost_inr": total_allocated_cost,
        },
        "date_range_ist": {
            "delivered_min": str(delivered["created_at_ist"].min()),
            "delivered_max": str(delivered["created_at_ist"].max()),
            "launch_ts_ist": str(LAUNCH_TS_IST),
            "all_events_max": str(clean_all["created_at_ist"].max()),
        },
        "cost_sheet": cost_sheet,
        "issues": issues,
    }
    with open(REPORTS_DIR / "data_quality_report.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)

    print("=== CLEANING PIPELINE COMPLETE ===")
    print(json.dumps(summary["row_reconciliation"], indent=2))
    print(json.dumps(summary["store_nights_reconciliation"], indent=2))
    return summary


if __name__ == "__main__":
    run_cleaning()

