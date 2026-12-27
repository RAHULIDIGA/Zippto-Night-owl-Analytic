"""Completely Independent From-Scratch Audit of Zippto Night Owl Analytics.

Recomputes EVERY key metric directly from untouched raw files in data/raw/
using pure Pandas / NumPy / SciPy (zero imports from src/, zero DuckDB views).
Compares independent results against reports/answers.csv,
reports/unit_economics_summary.json, reports/experiment_summary.json,
and data/processed/aggregates/*.csv, flagging any discrepancy or flawed assumption.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"
AGG = ROOT / "data" / "processed" / "aggregates"
SQL_DIR = ROOT / "sql"


def main() -> None:
    findings: list[dict[str, str]] = []

    def check(name: str, expected, actual, tol: float = 0.01, note: str = "") -> None:
        if isinstance(expected, (int, float, np.number)) and isinstance(actual, (int, float, np.number)):
            ok = abs(float(expected) - float(actual)) <= tol
            status = "PASS" if ok else "MISMATCH"
            detail = f"independent={actual}, reported={expected}, diff={float(actual)-float(expected):+.6f}"
        else:
            ok = expected == actual
            status = "PASS" if ok else "MISMATCH"
            detail = f"independent={actual}, reported={expected}"
        print(f"[{status}] {name}: {detail}" + (f" | {note}" if note else ""))
        if not ok:
            findings.append({"severity": "HIGH", "check": name, "detail": detail, "note": note})

    # ------------------------------------------------------------------
    # 1. Load raw files directly (no parquet, no DuckDB)
    # ------------------------------------------------------------------
    raw_orders = pd.read_csv(RAW / "orders.csv", dtype={"created_at": str}, low_memory=False)
    customers = pd.read_csv(RAW / "customers.csv")
    stores = pd.read_csv(RAW / "stores.csv")
    riders = pd.read_csv(RAW / "riders.csv")
    exp_assign = pd.read_csv(RAW / "experiment_assignment.csv")
    rider_cost_tbl = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))

    print("=== A. RAW SCHEMA & KEY INTEGRITY AUDIT ===")
    print(f"Raw orders: {len(raw_orders):,} rows x {raw_orders.shape[1]} cols")
    print(f"Any whitespace in order_id? {raw_orders['order_id'].str.strip().ne(raw_orders['order_id']).sum()}")
    print(f"Any lowercase in order_id? {raw_orders['order_id'].str.upper().ne(raw_orders['order_id']).sum()}")
    print(f"Any null in critical cols: {raw_orders[['order_id','customer_id','store_id','rider_id','city','created_at','source_system','status','gmv','discount','delivery_fee','promised_minutes','is_test']].isna().sum().to_dict()}")
    print(f"Any discount > gmv (non-refund)? {((raw_orders['status']!='REFUNDED') & (raw_orders['discount'] > raw_orders['gmv'])).sum()}")
    print(f"Any negative promised_minutes? {(raw_orders['promised_minutes'] <= 0).sum()}")
    print(f"Any negative delivered_minutes? {(raw_orders['delivered_minutes'].dropna() <= 0).sum()}")
    print(f"Any duplicate customer_id in experiment_assignment? {exp_assign['customer_id'].duplicated().sum()}")
    print(f"Any rider city mismatch vs order store city? {(raw_orders.merge(riders, on='rider_id', suffixes=('_o','_r')).merge(stores, on='store_id').pipe(lambda d: d['city_r'] != d['city'])).sum()}")
    print(f"Any customer city mismatch vs order store city (non-test)? {(raw_orders[~raw_orders['is_test']].merge(customers, on='customer_id', suffixes=('_o','_c')).merge(stores, on='store_id').pipe(lambda d: d['city_c'] != d['city'])).sum()}")

    # ------------------------------------------------------------------
    # 2. Independent UTC -> IST verification (including hour-distribution proof!)
    # ------------------------------------------------------------------
    print("\n=== B. UTC -> IST CONVERSION AUDIT (Q11) ===")
    z_mask = raw_orders["created_at"].str.endswith("Z")
    iso_mask = raw_orders["created_at"].str.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
    leg_mask = raw_orders["source_system"] == "legacy_pos"
    check("UTC mask consistency (Z vs regex)", int(z_mask.sum()), int(iso_mask.sum()), tol=0)
    check("UTC mask consistency (Z vs legacy_pos)", int(z_mask.sum()), int(leg_mask.sum()), tol=0)

    # Convert UTC rows with +05:30 explicitly using Timedelta to avoid any tz database quirk!
    ts_naive_ist = pd.Series(pd.NaT, index=raw_orders.index, dtype="datetime64[ns]")
    ts_naive_ist.loc[z_mask] = (
        pd.to_datetime(raw_orders.loc[z_mask, "created_at"].str.rstrip("Z").str.replace("T", " "), format="%Y-%m-%d %H:%M:%S")
        + pd.Timedelta(hours=5, minutes=30)
    )
    ts_naive_ist.loc[~z_mask] = pd.to_datetime(raw_orders.loc[~z_mask, "created_at"], format="%Y-%m-%d %H:%M:%S")
    assert ts_naive_ist.notna().all()

    # Cross-check: compare hour distributions of app vs converted legacy_pos post-launch!
    post_mask_ind = ts_naive_ist >= pd.Timestamp("2026-09-28 00:00:00")
    app_h = ts_naive_ist[(~z_mask) & post_mask_ind & (raw_orders["status"] == "DELIVERED")].dt.hour.value_counts(normalize=True).sort_index()
    leg_h = ts_naive_ist[z_mask & post_mask_ind & (raw_orders["status"] == "DELIVERED")].dt.hour.value_counts(normalize=True).sort_index()
    max_h_diff = float((app_h - leg_h).abs().max())
    print(f"Max hourly share diff (app vs converted legacy_pos post-launch): {max_h_diff:.4f} (expected small < 0.01)")
    # Verify pre-launch night orders == 0 for BOTH systems independently!
    pre_del = (ts_naive_ist < pd.Timestamp("2026-09-28 00:00:00")) & (raw_orders["status"] == "DELIVERED")
    print(f"Pre-launch night orders (app): {int((ts_naive_ist[pre_del & (~z_mask)].dt.hour < 4).sum())}")
    print(f"Pre-launch night orders (legacy_pos after +5:30): {int((ts_naive_ist[pre_del & z_mask].dt.hour < 4).sum())}")
    print(f"Pre-launch night orders (legacy_pos RAW UTC hour < 4, i.e., if NOT converted!): {int((pd.to_datetime(raw_orders.loc[pre_del & z_mask, 'created_at'], utc=True).dt.hour < 4).sum())}")
    print(f"Exact midnight boundary rows (2026-09-28 00:00:00 IST): {int((ts_naive_ist == pd.Timestamp('2026-09-28 00:00:00')).sum())}")
    print(f"Rows crossing date boundary during UTC->IST conversion: {int((raw_orders.loc[z_mask, 'created_at'].str.slice(0,10) != ts_naive_ist.loc[z_mask].dt.strftime('%Y-%m-%d')).sum()):,}")
    print(f"Rows crossing NIGHT/DAY boundary during UTC->IST conversion: {int(((pd.to_datetime(raw_orders.loc[z_mask, 'created_at'], utc=True).dt.hour < 4) != (ts_naive_ist.loc[z_mask].dt.hour < 4)).sum()):,}")
    check("Q11 raw UTC rows", 102224, int(z_mask.sum()), tol=0)

    # ------------------------------------------------------------------
    # 3. Independent Duplicate Audit (Q10)
    # ------------------------------------------------------------------
    print("\n=== C. DUPLICATE REMOVAL AUDIT (Q10) ===")
    exact_raw_dups = int(raw_orders.duplicated().sum())
    # Canonicalize city using stores.csv ONLY (independent of any manual alias dict!)
    store_to_city = stores.set_index("store_id")["city"].to_dict()
    df_ind = raw_orders.copy()
    df_ind["ts_ist"] = ts_naive_ist
    df_ind["city_canon"] = df_ind["store_id"].map(store_to_city)
    # Check duplicate on ALL canonical fields except source_system/raw strings
    canon_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city_canon",
        "ts_ist", "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    canon_dups = int(df_ind.duplicated(subset=canon_cols).sum())
    oid_dups = int(df_ind.duplicated(subset=["order_id"]).sum())
    oid_status_dups = int(df_ind.duplicated(subset=["order_id", "status"]).sum())
    check("Q10 exact full-row duplicates", 1133, exact_raw_dups, tol=0)
    check("Q10 canon_cols dups == order_id dups", oid_dups, canon_dups, tol=0)
    check("Q10 oid_status dups == reported 3,702", 3702, oid_status_dups, tol=0)
    nontest_dups = int(df_ind[~df_ind["is_test"]].duplicated(subset=["order_id"]).sum())
    test_dups = int(df_ind[df_ind["is_test"]].duplicated(subset=["order_id"]).sum())
    print(f"  Breakdown: non-test dups = {nontest_dups:,}, test dups = {test_dups:,}, sum = {nontest_dups + test_dups:,}")

    # Deduplicate & filter non-test
    clean = df_ind.drop_duplicates(subset=["order_id"], keep="first")
    clean = clean[~clean["is_test"]].copy()
    deliv = clean[clean["status"] == "DELIVERED"].copy()
    ref = clean[clean["status"] == "REFUNDED"].copy()
    canc = clean[clean["status"] == "CANCELLED"].copy()

    # ------------------------------------------------------------------
    # 4. Independent All 12 Business Questions Audit
    # ------------------------------------------------------------------
    print("\n=== D. ALL 12 BUSINESS QUESTIONS INDEPENDENT CHECK ===")
    check("Q1 delivered orders (16w)", 316981, len(deliv), tol=0)

    # Refunds via base_order_id
    ref["base_order_id"] = ref["order_id"].str[:-2]
    assert (ref["order_id"].str[-2:] == "-R").all()
    ref_map = ref.groupby("base_order_id")["gmv"].sum().mul(-1)  # positive refund INR
    deliv["refund_inr"] = deliv["order_id"].map(ref_map).fillna(0.0)
    deliv["net_gmv"] = deliv["gmv"] - deliv["refund_inr"]
    deliv["hour"] = deliv["ts_ist"].dt.hour
    deliv["date"] = deliv["ts_ist"].dt.date
    deliv["is_night"] = deliv["hour"].isin([0, 1, 2, 3])
    deliv["since_launch"] = deliv["ts_ist"] >= pd.Timestamp("2026-09-28 00:00:00")

    # Sanity check: refund_inr == 0 for any order whose original wasn't delivered?
    orphan_ref = set(ref["base_order_id"]) - set(deliv["order_id"])
    check("Orphan refunds count", 0, len(orphan_ref), tol=0)
    # Sanity check: check if ANY discount or delivery fee was refunded
    print(f"  Max abs(refund discount): {ref['discount'].abs().max()}, Max abs(refund delivery_fee): {ref['delivery_fee'].abs().max()}")

    post = deliv[deliv["since_launch"]].copy()
    post_night = post[post["is_night"]]
    post_day = post[~post["is_night"]]

    # Q2: Net GMV by city since launch
    q2_ind = post.groupby("city_canon")["net_gmv"].sum().sort_values(ascending=False)
    for city, exp_val in [
        ("Bengaluru", 32123771.74),
        ("Mumbai", 29164027.49),
        ("Gurugram", 17017372.66),
        ("Hyderabad", 16815852.52),
    ]:
        check(f"Q2 Net GMV {city}", exp_val, float(q2_ind[city]), tol=0.05)

    # Q3: Night share
    q3_ind = 100.0 * len(post_night) / len(post)
    check("Q3 night share %", 16.8904, q3_ind, tol=0.001)

    # Q4: AOV GMV night vs day
    check("Q4 night AOV (GMV)", 475.08, float(post_night["gmv"].mean()), tol=0.01)
    check("Q4 day AOV (GMV)", 575.30, float(post_day["gmv"].mean()), tol=0.01)

    # Q5: On-time %
    check("Q5 night on-time % (<=)", 80.31, float(100 * (post_night["delivered_minutes"] <= post_night["promised_minutes"]).mean()), tol=0.01)
    check("Q5 day on-time % (<=)", 66.58, float(100 * (post_day["delivered_minutes"] <= post_day["promised_minutes"]).mean()), tol=0.01)

    # Q6 & Q7: Unit Economics
    gm = float(cost_sheet["gross_margin_on_goods"])
    pack = float(cost_sheet["packaging_cost_per_order"])
    store_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    rc_map = rider_cost_tbl.set_index("hour")["rider_cost_per_order"].to_dict()

    post["rider_cost"] = post["hour"].map(rc_map)
    post["net_rev_cs"] = gm * (post["gmv"] - post["discount"]) + post["delivery_fee"]
    post["net_rev_adj"] = gm * (post["gmv"] - post["discount"] - post["refund_inr"]) + post["delivery_fee"]

    n_stores = int(stores["night_enabled"].sum())
    n_nights = int((post["date"].max() - post["date"].min()).days + 1)
    total_store_cost = n_stores * n_nights * store_rate

    pn = post[post["is_night"]]
    pd_ = post[~post["is_night"]]
    night_cm_cs = (pn["net_rev_cs"].sum() - pn["rider_cost"].sum() - pack * len(pn) - total_store_cost) / len(pn)
    night_cm_adj = (pn["net_rev_adj"].sum() - pn["rider_cost"].sum() - pack * len(pn) - total_store_cost) / len(pn)
    day_cm_cs = (pd_["net_rev_cs"].sum() - pd_["rider_cost"].sum() - pack * len(pd_)) / len(pd_)
    day_cm_adj = (pd_["net_rev_adj"].sum() - pd_["rider_cost"].sum() - pack * len(pd_)) / len(pd_)

    check("Q6 night store-nights count", 896, n_stores * n_nights, tol=0)
    check("Q6 night CM/order (cost_sheet)", -21.52, float(night_cm_cs), tol=0.01)
    check("Q6 night CM/order (refund_adj)", -24.36, float(night_cm_adj), tol=0.01)
    check("Q6 day CM/order (cost_sheet)", 97.17, float(day_cm_cs), tol=0.01)
    check("Q6 day CM/order (refund_adj)", 94.88, float(day_cm_adj), tol=0.01)

    # Zero-order store-nights check (from raw!)
    all_night_stores = stores.loc[stores["night_enabled"], "store_id"].tolist()
    all_dates = pd.date_range(post["date"].min(), post["date"].max(), freq="D").date
    actual_sn = pn.groupby(["store_id", "date"]).size()
    zero_sn = sum((s, d) not in actual_sn.index for s in all_night_stores for d in all_dates)
    check("Zero-order store-nights", 0, zero_sn, tol=0)

    # Q7: City night CM/order
    print("\n  Independent Q7 City Night CM/order:")
    for city in ["Hyderabad", "Gurugram", "Mumbai", "Bengaluru"]:
        c_ord = pn[pn["city_canon"] == city]
        c_stores = int(stores[(stores["city"] == city) & (stores["night_enabled"])].shape[0])
        c_sc = c_stores * n_nights * store_rate
        c_cm_cs = (c_ord["net_rev_cs"].sum() - c_ord["rider_cost"].sum() - pack * len(c_ord) - c_sc) / len(c_ord)
        print(f"    {city}: orders={len(c_ord):,}, store_cost={c_sc:,.0f}, CM/order={c_cm_cs:+.4f}")

    # Q8: Night repeat rate
    cust_n = post_night.groupby("customer_id").size()
    q8_ind = 100.0 * (cust_n >= 2).sum() / len(cust_n)
    check("Q8 night repeat rate %", 85.72, float(q8_ind), tol=0.01)

    # Q9: Refund rate
    q9_n = 100.0 * post_night["refund_inr"].sum() / post_night["gmv"].sum()
    q9_d = 100.0 * post_day["refund_inr"].sum() / post_day["gmv"].sum()
    check("Q9 night refund rate %", 2.72, float(q9_n), tol=0.01)
    check("Q9 day refund rate %", 1.81, float(q9_d), tol=0.01)

    # Q12: Experiment night orders per assigned user
    print("\n=== E. A/B EXPERIMENT INDEPENDENT AUDIT (INCL. FIXED-COST CHECK!) ===")
    exp_m = exp_assign.merge(
        post_night.groupby("customer_id").size().rename("n_ord"), on="customer_id", how="left"
    )
    exp_m["n_ord"] = exp_m["n_ord"].fillna(0)
    t_grp = exp_m[exp_m["experiment_group"] == "free_delivery"]["n_ord"]
    c_grp = exp_m[exp_m["experiment_group"] == "control"]["n_ord"]
    q12_t = float(t_grp.mean())
    q12_c = float(c_grp.mean())
    q12_lift = 100.0 * (q12_t - q12_c) / q12_c
    check("Q12 free_delivery orders/user", 0.7467, q12_t, tol=0.0001)
    check("Q12 control orders/user", 0.6501, q12_c, tol=0.0001)
    print(f"  Q12 EXACT relative lift = {q12_lift:.6f}% (SQL rounded 2dp = {round(q12_lift + 1e-12, 2)}%, Python :.2f = {q12_lift:.2f}%)")
    if abs(round(q12_lift, 2) - 14.86) > 0.001:
        findings.append({
            "severity": "LOW",
            "check": "Q12 rounding inconsistency",
            "detail": f"Exact={q12_lift:.6f}% -> SQL printed +14.86%, Python/CFO memo printed +14.85%",
            "note": "Use consistent decimal precision / explicit exact value +14.855% -> +14.86% (standard half-up) everywhere.",
        })

    # CRITICAL SENIOR-ANALYST CHECK: Variable CM per assigned user (EXCLUDING sunk fixed store cost!)
    pn_e = pn.merge(exp_assign[["customer_id", "experiment_group"]], on="customer_id", how="left")
    pn_e["var_cm_cs"] = pn_e["net_rev_cs"] - pn_e["rider_cost"] - pack
    pn_e["var_cm_adj"] = pn_e["net_rev_adj"] - pn_e["rider_cost"] - pack
    u_var = exp_assign.merge(
        pn_e.groupby("customer_id")[["var_cm_cs", "var_cm_adj"]].sum(), on="customer_id", how="left"
    ).fillna(0.0)
    tv = u_var[u_var["experiment_group"] == "free_delivery"]["var_cm_cs"]
    cv = u_var[u_var["experiment_group"] == "control"]["var_cm_cs"]
    welch_v = stats.ttest_ind(tv, cv, equal_var=False)
    print(f"\n  [CRITICAL AUDIT FINDING] Variable Night CM / Assigned User (EXCLUDING sunk fixed store cost):")
    print(f"    free_delivery: INR {tv.mean():+.2f} | control: INR {cv.mean():+.2f} | DIFF = INR {tv.mean()-cv.mean():+.2f} (p={welch_v.pvalue:.3e})")
    tva = u_var[u_var["experiment_group"] == "free_delivery"]["var_cm_adj"]
    cva = u_var[u_var["experiment_group"] == "control"]["var_cm_adj"]
    print(f"    (refund-adj)  free_delivery: INR {tva.mean():+.2f} | control: INR {cva.mean():+.2f} | DIFF = INR {tva.mean()-cva.mean():+.2f}")
    # Also check ALL-order (Night+Day) variable CM per assigned user!
    pe = post.merge(exp_assign[["customer_id", "experiment_group"]], on="customer_id", how="left")
    pe["var_cm_cs"] = pe["net_rev_cs"] - pe["rider_cost"] - pack
    ua = exp_assign.merge(pe.groupby("customer_id")["var_cm_cs"].sum(), on="customer_id", how="left").fillna(0.0)
    ta = ua[ua["experiment_group"] == "free_delivery"]["var_cm_cs"]
    ca = ua[ua["experiment_group"] == "control"]["var_cm_cs"]
    welch_a = stats.ttest_ind(ta, ca, equal_var=False)
    print(f"    Total Post-Launch Var CM (Night+Day) / user: INR {ta.mean():+.2f} vs {ca.mean():+.2f} (diff INR {ta.mean()-ca.mean():+.2f}, p={welch_a.pvalue:.4f})")

    # Check promo_code interaction (does NIGHT15 stack with free_delivery?)
    print("\n  Promo code x experiment_group (night orders):")
    print(pd.crosstab(pn_e["promo_code"].fillna("NONE"), pn_e["experiment_group"], margins=True))
    print(f"  Avg discount (free_delivery vs control): {pn_e.groupby('experiment_group')['discount'].mean().to_dict()}")
    print(f"  Avg delivery_fee (free_delivery vs control): {pn_e.groupby('experiment_group')['delivery_fee'].value_counts().to_dict()}")

    # Check Week 16 p-value individually!
    w0 = pd.Timestamp("2026-08-03 00:00:00")
    pn_e["week_num"] = ((pn_e["ts_ist"] - w0).dt.days // 7) + 1
    w16 = exp_assign.merge(
        pn_e[pn_e["week_num"] == 16].groupby("customer_id").size().rename("n16"), on="customer_id", how="left"
    ).fillna({"n16": 0})
    w16_t = w16[w16["experiment_group"] == "free_delivery"]["n16"]
    w16_c = w16[w16["experiment_group"] == "control"]["n16"]
    w16_p = stats.ttest_ind(w16_t, w16_c, equal_var=False).pvalue
    print(f"  Week 16 alone: {w16_t.mean():.4f} vs {w16_c.mean():.4f} (Welch p={w16_p:.4f})")
    w9 = exp_assign.merge(
        pn_e[pn_e["week_num"] == 9].groupby("customer_id").size().rename("n9"), on="customer_id", how="left"
    ).fillna({"n9": 0})
    w9_t = w9[w9["experiment_group"] == "free_delivery"]["n9"]
    w9_c = w9[w9["experiment_group"] == "control"]["n9"]
    w9_p = stats.ttest_ind(w9_t, w9_c, equal_var=False).pvalue
    print(f"  Week 9 alone:  {w9_t.mean():.4f} vs {w9_c.mean():.4f} (Welch p={w9_p:.3e})")

    # Check standalone city profitability under 100% control volume!
    # Wait: if BOTH groups paid ₹25 fee (no free-delivery lift), what is expected control volume per store-night?
    print("\n  [CRITICAL AUDIT FINDING] Counterfactual 100% Control Pricing (scaling control orders to 100% of users):")
    ctrl_share = len(c_grp) / len(exp_m)
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        c_ord = pn_e[(pn_e["city_canon"] == city) & (pn_e["experiment_group"] == "control")]
        c_stores = int(stores[(stores["city"] == city) & (stores["night_enabled"])].shape[0])
        c_sn = c_stores * n_nights
        est_orders_100pct = len(c_ord) / ctrl_share
        est_orders_per_sn = est_orders_100pct / c_sn
        est_var_cm_per_ord = c_ord["var_cm_cs"].mean()
        est_tot_cm_100pct = est_orders_100pct * est_var_cm_per_ord - (c_sn * store_rate)
        est_cm_per_ord_100pct = est_tot_cm_100pct / est_orders_100pct
        print(
            f"    {city:9s}: est_orders/sn={est_orders_per_sn:5.2f} (vs blended {len(pn_e[pn_e['city_canon']==city])/c_sn:5.2f}), "
            f"var_cm={est_var_cm_per_ord:+6.2f}, standalone_CM/ord={est_cm_per_ord_100pct:+6.2f}, "
            f"standalone_8w_CM=INR {est_tot_cm_100pct:+10,.0f}"
        )

    # Check Bengaluru/Mumbai/Gurugram/Hyderabad blended vs refund-adjusted!
    print("\n  Standalone 100% Control Pricing (REFUND-ADJUSTED MARGIN):")
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        c_ord = pn_e[(pn_e["city_canon"] == city) & (pn_e["experiment_group"] == "control")]
        c_stores = int(stores[(stores["city"] == city) & (stores["night_enabled"])].shape[0])
        c_sn = c_stores * n_nights
        est_orders_100pct = len(c_ord) / ctrl_share
        est_var_adj = c_ord["var_cm_adj"].mean()
        est_tot_adj = est_orders_100pct * est_var_adj - (c_sn * store_rate)
        est_cm_adj = est_tot_adj / est_orders_100pct
        print(f"    {city:9s}: var_cm_adj={est_var_adj:+6.2f}, standalone_CM/ord_adj={est_cm_adj:+6.2f}, standalone_8w_CM_adj=INR {est_tot_adj:+10,.0f}")

    # Check dashboard CSV consistency vs independent totals
    print("\n=== F. DASHBOARD AGGREGATES & REPORT CONSISTENCY ===")
    cube = pd.read_csv(AGG / "orders_cube.csv")
    daily = pd.read_csv(AGG / "daily_cube.csv")
    sn_csv = pd.read_csv(AGG / "store_nights_summary.csv")
    check("orders_cube total delivered orders", len(deliv), int(cube["delivered_orders"].sum()), tol=0)
    check("daily_cube total delivered orders", len(deliv), int(daily["delivered_orders"].sum()), tol=0)
    check("orders_cube total GMV", float(deliv["gmv"].sum()), float(cube["gmv"].sum()), tol=0.1)
    check("orders_cube total refund", float(deliv["refund_inr"].sum()), float(cube["refund_amount"].sum()), tol=0.1)
    check("orders_cube total store_cost_alloc", total_store_cost, float(cube["night_store_cost_allocated"].sum()), tol=0.1)
    check("store_nights_summary total fixed cost", total_store_cost, float(sn_csv["store_night_cost_inr"].sum()), tol=0.1)

    # Check Q10 SQL file isn't hardcoded!
    q10_sql = (SQL_DIR / "q10_duplicate_order_rows_removed.sql").read_text(encoding="utf-8")
    if "340249" in q10_sql and "read_csv" not in q10_sql:
        print("[AUDIT BUG] sql/q10_duplicate_order_rows_removed.sql uses HARDCODED constants (1133, 2569, 3702, 340249) instead of querying raw orders.csv dynamically!")
        findings.append({
            "severity": "MEDIUM",
            "check": "Q10 SQL hardcoded values",
            "detail": "sql/q10_duplicate_order_rows_removed.sql hardcodes duplicate counts instead of deriving them dynamically from data/raw/orders.csv",
            "note": "Rewrite Q10 SQL to dynamically compute exact_full_row_duplicates, cross_system/city duplicates, and genuine_duplicate_rows_removed directly from raw orders.csv.",
        })

    # Check app.py Page 1 & Page 3 zero-order / filtered city store-cost behavior
    print("\n=== G. AUDIT SUMMARY ===")
    print(f"Total automated findings flagged: {len(findings)}")
    for f in findings:
        print(f"  - [{f['severity']}] {f['check']}: {f['detail']}")


if __name__ == "__main__":
    main()
