"""Phase 6: A/B Experiment Analysis (Free Delivery vs Control).

Analyzes the randomized night free-delivery experiment strictly at the
assigned-user level (ITT, all 42,000 assigned users), plus conditional
purchaser AOV, unit economics, SRM & baseline balance checks, user-level
bootstrap 95% CIs, classical hypothesis tests, weekly novelty/fading trends,
and day-order cannibalization check.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "processed" / "zippto_analytics.duckdb"
AGG_DIR = PROJECT_ROOT / "data" / "processed" / "aggregates"
REPORTS_DIR = PROJECT_ROOT / "reports"

N_BOOTSTRAP = 2000
RNG_SEED = 42


def bootstrap_diff_ci(
    treat_vals: np.ndarray,
    ctrl_vals: np.ndarray,
    n_boot: int = N_BOOTSTRAP,
    seed: int = RNG_SEED,
) -> dict[str, float]:
    """User-level nonparametric bootstrap for mean(T) - mean(C) and relative lift."""
    rng = np.random.default_rng(seed)
    nt, nc = len(treat_vals), len(ctrl_vals)
    t_mean_obs = float(treat_vals.mean())
    c_mean_obs = float(ctrl_vals.mean())
    diff_obs = t_mean_obs - c_mean_obs

    # Vectorized chunked bootstrap to keep memory tiny & execution fast
    chunk = 250
    diffs = np.empty(n_boot, dtype=np.float64)
    rel_lifts = np.empty(n_boot, dtype=np.float64)
    idx = 0
    while idx < n_boot:
        b = min(chunk, n_boot - idx)
        t_idx = rng.integers(0, nt, size=(b, nt))
        c_idx = rng.integers(0, nc, size=(b, nc))
        tm = treat_vals[t_idx].mean(axis=1)
        cm = ctrl_vals[c_idx].mean(axis=1)
        diffs[idx:idx + b] = tm - cm
        rel_lifts[idx:idx + b] = np.where(cm != 0, 100.0 * (tm - cm) / np.abs(cm), np.nan)
        idx += b

    lo, hi = np.percentile(diffs, [2.5, 97.5])
    r_lo, r_hi = np.nanpercentile(rel_lifts, [2.5, 97.5])
    se = float(diffs.std(ddof=1))
    # Two-sided bootstrap p-value against H0: diff = 0
    p_boot = float(2.0 * min((diffs <= 0).mean(), (diffs >= 0).mean()))
    p_boot = max(p_boot, 1.0 / (n_boot + 1))
    return {
        "treat_mean": t_mean_obs,
        "ctrl_mean": c_mean_obs,
        "abs_diff": diff_obs,
        "rel_lift_pct": (100.0 * diff_obs / abs(c_mean_obs)) if c_mean_obs != 0 else float("nan"),
        "boot_se": se,
        "ci95_low": float(lo),
        "ci95_high": float(hi),
        "rel_ci95_low_pct": float(r_lo),
        "rel_ci95_high_pct": float(r_hi),
        "boot_p_value": min(1.0, p_boot),
    }


def run_experiment_analysis() -> dict[str, Any]:
    AGG_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH), read_only=True)

    # 1. Verify assignment uniqueness & pull assigned-user table
    users = con.execute("SELECT * FROM v_customer_metrics").fetchdf()
    assert len(users) == 42000, f"Expected 42,000 assigned users, got {len(users)}"
    assert users["customer_id"].is_unique, "Duplicate customer_id in v_customer_metrics!"

    treat = users[users["experiment_group"] == "free_delivery"]
    ctrl = users[users["experiment_group"] == "control"]
    n_t, n_c = len(treat), len(ctrl)
    assert n_t + n_c == len(users), "Unexpected experiment_group values!"

    # 2. Sample Ratio Mismatch (SRM) chi-square goodness-of-fit vs 50/50
    srm_stat, srm_p = stats.chisquare([n_t, n_c], f_exp=[len(users) / 2, len(users) / 2])

    # 3. Pre-treatment baseline balance checks
    city_ct = pd.crosstab(users["city"], users["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)

    users["signup_days_since_min"] = (pd.to_datetime(users["signup_date"]) - pd.to_datetime(users["signup_date"]).min()).dt.days
    t_pre_ord = treat["pre_launch_orders"].to_numpy(dtype=float)
    c_pre_ord = ctrl["pre_launch_orders"].to_numpy(dtype=float)
    t_pre_gmv = treat["pre_launch_gmv"].to_numpy(dtype=float)
    c_pre_gmv = ctrl["pre_launch_gmv"].to_numpy(dtype=float)
    t_signup = users.loc[users["experiment_group"] == "free_delivery", "signup_days_since_min"].to_numpy(dtype=float)
    c_signup = users.loc[users["experiment_group"] == "control", "signup_days_since_min"].to_numpy(dtype=float)

    balance = {
        "srm_50_50": {
            "free_delivery_n": int(n_t),
            "control_n": int(n_c),
            "free_delivery_share_pct": float(100.0 * n_t / len(users)),
            "chi2_stat": float(srm_stat),
            "p_value": float(srm_p),
            "balanced_at_001": bool(srm_p >= 0.001),
        },
        "city_distribution": {
            "chi2_stat": float(city_chi2),
            "p_value": float(city_p),
            "table": city_ct.to_dict(),
        },
        "pre_launch_orders_per_user": {
            "treat_mean": float(t_pre_ord.mean()),
            "ctrl_mean": float(c_pre_ord.mean()),
            "welch_t": float(stats.ttest_ind(t_pre_ord, c_pre_ord, equal_var=False).statistic),
            "p_value": float(stats.ttest_ind(t_pre_ord, c_pre_ord, equal_var=False).pvalue),
        },
        "pre_launch_gmv_per_user": {
            "treat_mean": float(t_pre_gmv.mean()),
            "ctrl_mean": float(c_pre_gmv.mean()),
            "welch_t": float(stats.ttest_ind(t_pre_gmv, c_pre_gmv, equal_var=False).statistic),
            "p_value": float(stats.ttest_ind(t_pre_gmv, c_pre_gmv, equal_var=False).pvalue),
        },
        "signup_tenure_days": {
            "treat_mean": float(t_signup.mean()),
            "ctrl_mean": float(c_signup.mean()),
            "welch_t": float(stats.ttest_ind(t_signup, c_signup, equal_var=False).statistic),
            "p_value": float(stats.ttest_ind(t_signup, c_signup, equal_var=False).pvalue),
        },
    }

    # 4. Primary & secondary ITT metrics (ALL 42,000 assigned users!)
    # 4a. Night conversion rate
    conv_t = treat["converted_night"].to_numpy(dtype=float)
    conv_c = ctrl["converted_night"].to_numpy(dtype=float)
    conv_boot = bootstrap_diff_ci(conv_t, conv_c, seed=42)
    z_conv, p_conv_z = proportions_ztest([int(conv_t.sum()), int(conv_c.sum())], [n_t, n_c])
    conv_ci_t = proportion_confint(int(conv_t.sum()), n_t, method="wilson")
    conv_ci_c = proportion_confint(int(conv_c.sum()), n_c, method="wilson")

    # 4b. Night orders per assigned user (PRIMARY Q12 metric!)
    no_t = treat["post_launch_night_orders"].to_numpy(dtype=float)
    no_c = ctrl["post_launch_night_orders"].to_numpy(dtype=float)
    no_boot = bootstrap_diff_ci(no_t, no_c, seed=43)
    welch_no = stats.ttest_ind(no_t, no_c, equal_var=False)
    mwu_no = stats.mannwhitneyu(no_t, no_c, alternative="two-sided")

    # 4c. Night contribution margin per assigned user
    # IMPORTANT (Audit Fix): Use VARIABLE CM (excl. sunk fixed store-night cost) as the
    # causal incremental profit metric in the A/B test! Charging allocated fixed store cost
    # (~Rs. 70.2/order) onto incremental treatment orders overstates the true profit loss.
    var_night_df = con.execute("""
        SELECT
            c.customer_id,
            c.experiment_group,
            COALESCE(n.var_night_cs, 0.0) AS var_night_cs,
            COALESCE(n.var_night_adj, 0.0) AS var_night_adj,
            COALESCE(a.var_all_cs, 0.0) AS var_all_cs,
            COALESCE(a.var_all_adj, 0.0) AS var_all_adj
        FROM v_customer_metrics c
        LEFT JOIN (
            SELECT customer_id,
                   SUM(contribution_cost_sheet + night_store_cost_allocated) AS var_night_cs,
                   SUM(contribution_refund_adj_margin + night_store_cost_allocated) AS var_night_adj
            FROM v_order_economics
            WHERE since_launch AND is_night
            GROUP BY customer_id
        ) n ON c.customer_id = n.customer_id
        LEFT JOIN (
            SELECT customer_id,
                   SUM(contribution_cost_sheet + night_store_cost_allocated) AS var_all_cs,
                   SUM(contribution_refund_adj_margin + night_store_cost_allocated) AS var_all_adj
            FROM v_order_economics
            WHERE since_launch
            GROUP BY customer_id
        ) a ON c.customer_id = a.customer_id
    """).fetchdf()
    vn_t = var_night_df[var_night_df["experiment_group"] == "free_delivery"]
    vn_c = var_night_df[var_night_df["experiment_group"] == "control"]

    var_cm_cs_t = vn_t["var_night_cs"].to_numpy(dtype=float)
    var_cm_cs_c = vn_c["var_night_cs"].to_numpy(dtype=float)
    var_cm_cs_boot = bootstrap_diff_ci(var_cm_cs_t, var_cm_cs_c, seed=51)
    welch_var_cm_cs = stats.ttest_ind(var_cm_cs_t, var_cm_cs_c, equal_var=False)

    var_cm_adj_t = vn_t["var_night_adj"].to_numpy(dtype=float)
    var_cm_adj_c = vn_c["var_night_adj"].to_numpy(dtype=float)
    var_cm_adj_boot = bootstrap_diff_ci(var_cm_adj_t, var_cm_adj_c, seed=52)
    welch_var_cm_adj = stats.ttest_ind(var_cm_adj_t, var_cm_adj_c, equal_var=False)

    var_all_cs_t = vn_t["var_all_cs"].to_numpy(dtype=float)
    var_all_cs_c = vn_c["var_all_cs"].to_numpy(dtype=float)
    var_all_cs_boot = bootstrap_diff_ci(var_all_cs_t, var_all_cs_c, seed=53)
    welch_var_all_cs = stats.ttest_ind(var_all_cs_t, var_all_cs_c, equal_var=False)

    # Also keep allocated CM/user for full accounting transparency
    cm_cs_t = treat["post_launch_night_contrib_cost_sheet"].to_numpy(dtype=float)
    cm_cs_c = ctrl["post_launch_night_contrib_cost_sheet"].to_numpy(dtype=float)
    cm_cs_boot = bootstrap_diff_ci(cm_cs_t, cm_cs_c, seed=44)
    welch_cm_cs = stats.ttest_ind(cm_cs_t, cm_cs_c, equal_var=False)

    cm_adj_t = treat["post_launch_night_contrib_refund_adj"].to_numpy(dtype=float)
    cm_adj_c = ctrl["post_launch_night_contrib_refund_adj"].to_numpy(dtype=float)
    cm_adj_boot = bootstrap_diff_ci(cm_adj_t, cm_adj_c, seed=45)
    welch_cm_adj = stats.ttest_ind(cm_adj_t, cm_adj_c, equal_var=False)

    # 4d. Total post-launch orders & contribution per assigned user (cannibalization check!)
    all_ord_t = treat["post_launch_orders"].to_numpy(dtype=float)
    all_ord_c = ctrl["post_launch_orders"].to_numpy(dtype=float)
    all_ord_boot = bootstrap_diff_ci(all_ord_t, all_ord_c, seed=46)

    day_ord_t = treat["post_launch_day_orders"].to_numpy(dtype=float)
    day_ord_c = ctrl["post_launch_day_orders"].to_numpy(dtype=float)
    day_ord_boot = bootstrap_diff_ci(day_ord_t, day_ord_c, seed=47)
    welch_day = stats.ttest_ind(day_ord_t, day_ord_c, equal_var=False)

    all_cm_cs_t = treat["post_launch_all_contrib_cost_sheet"].to_numpy(dtype=float)
    all_cm_cs_c = ctrl["post_launch_all_contrib_cost_sheet"].to_numpy(dtype=float)
    all_cm_cs_boot = bootstrap_diff_ci(all_cm_cs_t, all_cm_cs_c, seed=48)
    welch_all_cm_cs = stats.ttest_ind(all_cm_cs_t, all_cm_cs_c, equal_var=False)

    all_cm_adj_t = treat["post_launch_all_contrib_refund_adj"].to_numpy(dtype=float)
    all_cm_adj_c = ctrl["post_launch_all_contrib_refund_adj"].to_numpy(dtype=float)
    all_cm_adj_boot = bootstrap_diff_ci(all_cm_adj_t, all_cm_adj_c, seed=49)

    # 4e. Conditional purchaser metrics: AOV & night repeat rate among night purchasers
    # Note: User-level clustered bootstrap on order AOV
    night_orders_df = con.execute("""
        SELECT customer_id, experiment_group, gmv, delivery_fee, discount,
               contribution_cost_sheet, contribution_refund_adj_margin,
               contribution_cost_sheet + night_store_cost_allocated AS var_cm_cs
        FROM v_order_economics
        WHERE since_launch AND is_night
    """).fetchdf()

    purch_t = treat[treat["converted_night"]]
    purch_c = ctrl[ctrl["converted_night"]]
    # User-level average GMV per order among purchasers (unbiased cluster summary)
    no_t_ord = night_orders_df[night_orders_df["experiment_group"] == "free_delivery"]
    no_c_ord = night_orders_df[night_orders_df["experiment_group"] == "control"]
    aov_t = float(no_t_ord["gmv"].mean())
    aov_c = float(no_c_ord["gmv"].mean())
    # Cluster bootstrap for order-level AOV using user sums (ratio estimator)
    u_t = no_t_ord.groupby("customer_id").agg(gmv_sum=("gmv", "sum"), n=("gmv", "count"))
    u_c = no_c_ord.groupby("customer_id").agg(gmv_sum=("gmv", "sum"), n=("gmv", "count"))
    rng = np.random.default_rng(50)
    t_g, t_n = u_t["gmv_sum"].to_numpy(), u_t["n"].to_numpy()
    c_g, c_n = u_c["gmv_sum"].to_numpy(), u_c["n"].to_numpy()
    aov_diffs = np.empty(N_BOOTSTRAP)
    for b in range(N_BOOTSTRAP):
        ti = rng.integers(0, len(t_g), size=len(t_g))
        ci = rng.integers(0, len(c_g), size=len(c_g))
        aov_diffs[b] = (t_g[ti].sum() / t_n[ti].sum()) - (c_g[ci].sum() / c_n[ci].sum())
    aov_ci_lo, aov_ci_hi = np.percentile(aov_diffs, [2.5, 97.5])
    aov_p = min(1.0, float(2.0 * min((aov_diffs <= 0).mean(), (aov_diffs >= 0).mean())))

    # Repeat rate among night purchasers
    rep_t = purch_t["repeat_night"].to_numpy(dtype=float)
    rep_c = purch_c["repeat_night"].to_numpy(dtype=float)
    z_rep, p_rep_z = proportions_ztest([int(rep_t.sum()), int(rep_c.sum())], [len(rep_t), len(rep_c)])

    # Check actual delivery_fee manipulation check!
    fee_check = con.execute("""
        SELECT
            experiment_group,
            COUNT(*) AS night_orders,
            AVG(delivery_fee) AS avg_delivery_fee,
            SUM(CASE WHEN delivery_fee = 0 THEN 1 ELSE 0 END) AS free_fee_orders,
            100.0 * AVG(CASE WHEN delivery_fee = 0 THEN 1.0 ELSE 0.0 END) AS free_fee_pct,
            SUM(CASE WHEN promo_code = 'NIGHT15' THEN 1 ELSE 0 END) AS night15_orders
        FROM v_order_economics
        WHERE since_launch AND is_night
        GROUP BY experiment_group
        ORDER BY experiment_group DESC
    """).fetchdf()

    # 5. Weekly treatment effects (Weeks 9 to 16) — assess novelty or fading!
    weekly_exp = con.execute("""
        WITH w_orders AS (
            SELECT
                week_num,
                experiment_group,
                COUNT(*) AS night_orders,
                COUNT(DISTINCT customer_id) AS night_purchasers,
                SUM(gmv) AS night_gmv,
                SUM(delivery_fee) AS delivery_fee,
                SUM(contribution_cost_sheet) AS contrib_cs,
                SUM(contribution_refund_adj_margin) AS contrib_adj
            FROM v_order_economics
            WHERE since_launch AND is_night
            GROUP BY 1, 2
        ),
        grp_n AS (
            SELECT experiment_group, COUNT(*) AS assigned_users
            FROM v_customer_metrics
            GROUP BY 1
        )
        SELECT
            w.week_num,
            w.experiment_group,
            g.assigned_users,
            w.night_orders,
            w.night_purchasers,
            1.0 * w.night_orders / g.assigned_users AS night_orders_per_user,
            100.0 * w.night_purchasers / g.assigned_users AS weekly_conv_pct,
            w.night_gmv / w.night_orders AS aov_gmv,
            w.contrib_cs / w.night_orders AS cm_per_order_cs,
            w.contrib_cs / g.assigned_users AS cm_per_user_cs,
            w.contrib_adj / g.assigned_users AS cm_per_user_adj
        FROM w_orders w
        JOIN grp_n g ON w.experiment_group = g.experiment_group
        ORDER BY w.week_num, w.experiment_group DESC
    """).fetchdf()
    weekly_exp.to_csv(AGG_DIR / "experiment_weekly.csv", index=False)

    # Weekly lift summary table
    wt = weekly_exp[weekly_exp["experiment_group"] == "free_delivery"].set_index("week_num")
    wc = weekly_exp[weekly_exp["experiment_group"] == "control"].set_index("week_num")
    weekly_lift = pd.DataFrame({
        "week_num": wt.index,
        "treat_orders_per_user": wt["night_orders_per_user"].values,
        "ctrl_orders_per_user": wc["night_orders_per_user"].values,
        "abs_diff": (wt["night_orders_per_user"] - wc["night_orders_per_user"]).values,
        "rel_lift_pct": (100.0 * (wt["night_orders_per_user"] - wc["night_orders_per_user"]) / wc["night_orders_per_user"]).values,
        "treat_conv_pct": wt["weekly_conv_pct"].values,
        "ctrl_conv_pct": wc["weekly_conv_pct"].values,
        "cm_per_user_diff_cs": (wt["cm_per_user_cs"] - wc["cm_per_user_cs"]).values,
    })
    weekly_lift.to_csv(AGG_DIR / "experiment_weekly_lift.csv", index=False)

    # Trend test on weekly relative lift (OLS slope over weeks 9..16)
    slope, intercept, r_val, p_trend, std_err = stats.linregress(weekly_lift["week_num"], weekly_lift["rel_lift_pct"])

    # Standalone Week 9 & Week 16 Welch tests (quantify launch peak vs W16 fade)
    w_user_df = con.execute("""
        SELECT c.customer_id, c.experiment_group,
               COALESCE(w9.n, 0) AS n_w9,
               COALESCE(w16.n, 0) AS n_w16
        FROM v_customer_metrics c
        LEFT JOIN (SELECT customer_id, COUNT(*) AS n FROM v_order_economics WHERE week_num = 9 AND is_night GROUP BY 1) w9 ON c.customer_id = w9.customer_id
        LEFT JOIN (SELECT customer_id, COUNT(*) AS n FROM v_order_economics WHERE week_num = 16 AND is_night GROUP BY 1) w16 ON c.customer_id = w16.customer_id
    """).fetchdf()
    wt9 = w_user_df[w_user_df["experiment_group"] == "free_delivery"]["n_w9"]
    wc9 = w_user_df[w_user_df["experiment_group"] == "control"]["n_w9"]
    wt16 = w_user_df[w_user_df["experiment_group"] == "free_delivery"]["n_w16"]
    wc16 = w_user_df[w_user_df["experiment_group"] == "control"]["n_w16"]
    w9_p = float(stats.ttest_ind(wt9, wc9, equal_var=False).pvalue)
    w16_p = float(stats.ttest_ind(wt16, wc16, equal_var=False).pvalue)

    # Standalone 100%-control counterfactual by city (scales control volume to 100% of assigned users)
    ctrl_share = n_c / len(users)
    sc_df = con.execute("""
        WITH csn AS (
            SELECT city, COUNT(*) AS store_nights, SUM(store_night_cost_inr) AS fixed_cost
            FROM v_store_nights GROUP BY city
        )
        SELECT o.city, csn.store_nights, csn.fixed_cost,
               COUNT(*) AS ctrl_orders,
               AVG(o.contribution_cost_sheet + o.night_store_cost_allocated) AS var_cm_cs,
               AVG(o.contribution_refund_adj_margin + o.night_store_cost_allocated) AS var_cm_adj
        FROM v_order_economics o
        JOIN csn ON o.city = csn.city
        WHERE o.since_launch AND o.is_night AND o.experiment_group = 'control'
        GROUP BY o.city, csn.store_nights, csn.fixed_cost
        ORDER BY o.city
    """).fetchdf()
    standalone_rows = []
    for _, r in sc_df.iterrows():
        est_ord = float(r["ctrl_orders"]) / ctrl_share
        est_opsn = est_ord / float(r["store_nights"])
        tot_cs = est_ord * float(r["var_cm_cs"]) - float(r["fixed_cost"])
        tot_adj = est_ord * float(r["var_cm_adj"]) - float(r["fixed_cost"])
        standalone_rows.append({
            "city": r["city"],
            "store_nights": int(r["store_nights"]),
            "ctrl_orders_observed": int(r["ctrl_orders"]),
            "est_orders_100pct_ctrl": est_ord,
            "est_orders_per_store_night": est_opsn,
            "var_cm_cs_per_order": float(r["var_cm_cs"]),
            "var_cm_adj_per_order": float(r["var_cm_adj"]),
            "standalone_cm_cs_per_order": tot_cs / est_ord,
            "standalone_cm_adj_per_order": tot_adj / est_ord,
            "standalone_total_cm_cs": tot_cs,
            "standalone_total_cm_adj": tot_adj,
            "breakeven_orders_per_sn_cs": 2300.0 / float(r["var_cm_cs"]),
        })
    standalone_df = pd.DataFrame(standalone_rows).sort_values("standalone_cm_cs_per_order", ascending=False)
    standalone_df.to_csv(AGG_DIR / "city_standalone_control_counterfactual.csv", index=False)

    # 6. City-level experiment heterogeneous treatment effects
    city_exp = con.execute("""
        SELECT
            city,
            experiment_group,
            COUNT(*) AS assigned_users,
            SUM(post_launch_night_orders) AS night_orders,
            SUM(CASE WHEN converted_night THEN 1 ELSE 0 END) AS night_purchasers,
            1.0 * SUM(post_launch_night_orders) / COUNT(*) AS night_orders_per_user,
            100.0 * SUM(CASE WHEN converted_night THEN 1 ELSE 0 END) / COUNT(*) AS conv_pct,
            SUM(post_launch_night_contrib_cost_sheet) / COUNT(*) AS night_cm_per_user_cs,
            SUM(post_launch_night_contrib_refund_adj) / COUNT(*) AS night_cm_per_user_adj
        FROM v_customer_metrics
        GROUP BY 1, 2
        ORDER BY 1, 2 DESC
    """).fetchdf()
    city_exp.to_csv(AGG_DIR / "experiment_by_city.csv", index=False)

    # 7. Summary metrics CSV for Streamlit dashboard
    metrics_rows = [
        {
            "metric": "Night Conversion Rate (%)",
            "unit": "%",
            "control": 100.0 * conv_boot["ctrl_mean"],
            "free_delivery": 100.0 * conv_boot["treat_mean"],
            "abs_diff": 100.0 * conv_boot["abs_diff"],
            "rel_lift_pct": conv_boot["rel_lift_pct"],
            "ci95_low": 100.0 * conv_boot["ci95_low"],
            "ci95_high": 100.0 * conv_boot["ci95_high"],
            "p_value": float(p_conv_z),
            "test_used": "Two-proportion z-test + bootstrap CI",
            "scope": "ITT (42,000 assigned users)",
        },
        {
            "metric": "Night Orders / Assigned User",
            "unit": "orders",
            "control": no_boot["ctrl_mean"],
            "free_delivery": no_boot["treat_mean"],
            "abs_diff": no_boot["abs_diff"],
            "rel_lift_pct": no_boot["rel_lift_pct"],
            "ci95_low": no_boot["ci95_low"],
            "ci95_high": no_boot["ci95_high"],
            "p_value": float(no_boot["boot_p_value"]),
            "test_used": "User-level bootstrap (2,000) / Welch t",
            "scope": "ITT (42,000 assigned users)",
        },
        {
            "metric": "Day Orders / Assigned User (Cannibalization)",
            "unit": "orders",
            "control": day_ord_boot["ctrl_mean"],
            "free_delivery": day_ord_boot["treat_mean"],
            "abs_diff": day_ord_boot["abs_diff"],
            "rel_lift_pct": day_ord_boot["rel_lift_pct"],
            "ci95_low": day_ord_boot["ci95_low"],
            "ci95_high": day_ord_boot["ci95_high"],
            "p_value": float(welch_day.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT (42,000 assigned users)",
        },
        {
            "metric": "Total Orders / Assigned User (Night+Day)",
            "unit": "orders",
            "control": all_ord_boot["ctrl_mean"],
            "free_delivery": all_ord_boot["treat_mean"],
            "abs_diff": all_ord_boot["abs_diff"],
            "rel_lift_pct": all_ord_boot["rel_lift_pct"],
            "ci95_low": all_ord_boot["ci95_low"],
            "ci95_high": all_ord_boot["ci95_high"],
            "p_value": float(all_ord_boot["boot_p_value"]),
            "test_used": "User-level bootstrap (2,000)",
            "scope": "ITT (42,000 assigned users)",
        },
        {
            "metric": "Night AOV (GMV, Purchasers Only)",
            "unit": "INR",
            "control": aov_c,
            "free_delivery": aov_t,
            "abs_diff": aov_t - aov_c,
            "rel_lift_pct": 100.0 * (aov_t - aov_c) / aov_c,
            "ci95_low": float(aov_ci_lo),
            "ci95_high": float(aov_ci_hi),
            "p_value": aov_p,
            "test_used": "User-clustered ratio bootstrap (2,000)",
            "scope": "Conditional on night orders",
        },
        {
            "metric": "Night Var CM / Assigned User (PRIMARY — excl. fixed store cost)",
            "unit": "INR",
            "control": var_cm_cs_boot["ctrl_mean"],
            "free_delivery": var_cm_cs_boot["treat_mean"],
            "abs_diff": var_cm_cs_boot["abs_diff"],
            "rel_lift_pct": var_cm_cs_boot["rel_lift_pct"],
            "ci95_low": var_cm_cs_boot["ci95_low"],
            "ci95_high": var_cm_cs_boot["ci95_high"],
            "p_value": float(welch_var_cm_cs.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT incremental profit (42,000 users)",
        },
        {
            "metric": "Night Var CM / Assigned User (refund-adj, excl. fixed cost)",
            "unit": "INR",
            "control": var_cm_adj_boot["ctrl_mean"],
            "free_delivery": var_cm_adj_boot["treat_mean"],
            "abs_diff": var_cm_adj_boot["abs_diff"],
            "rel_lift_pct": var_cm_adj_boot["rel_lift_pct"],
            "ci95_low": var_cm_adj_boot["ci95_low"],
            "ci95_high": var_cm_adj_boot["ci95_high"],
            "p_value": float(welch_var_cm_adj.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT incremental profit (42,000 users)",
        },
        {
            "metric": "Total Post-Launch Var CM / Assigned User (Night+Day)",
            "unit": "INR",
            "control": var_all_cs_boot["ctrl_mean"],
            "free_delivery": var_all_cs_boot["treat_mean"],
            "abs_diff": var_all_cs_boot["abs_diff"],
            "rel_lift_pct": var_all_cs_boot["rel_lift_pct"],
            "ci95_low": var_all_cs_boot["ci95_low"],
            "ci95_high": var_all_cs_boot["ci95_high"],
            "p_value": float(welch_var_all_cs.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT incremental profit (42,000 users)",
        },
        {
            "metric": "Night Allocated CM / Assigned User (incl. fixed store alloc)",
            "unit": "INR",
            "control": cm_cs_boot["ctrl_mean"],
            "free_delivery": cm_cs_boot["treat_mean"],
            "abs_diff": cm_cs_boot["abs_diff"],
            "rel_lift_pct": cm_cs_boot["rel_lift_pct"],
            "ci95_low": cm_cs_boot["ci95_low"],
            "ci95_high": cm_cs_boot["ci95_high"],
            "p_value": float(welch_cm_cs.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT (42,000 assigned users)",
        },
        {
            "metric": "Night CM / Assigned User (refund-adj)",
            "unit": "INR",
            "control": cm_adj_boot["ctrl_mean"],
            "free_delivery": cm_adj_boot["treat_mean"],
            "abs_diff": cm_adj_boot["abs_diff"],
            "rel_lift_pct": cm_adj_boot["rel_lift_pct"],
            "ci95_low": cm_adj_boot["ci95_low"],
            "ci95_high": cm_adj_boot["ci95_high"],
            "p_value": float(welch_cm_adj.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT (42,000 assigned users)",
        },
        {
            "metric": "Total Post-Launch CM / Assigned User (cost_sheet)",
            "unit": "INR",
            "control": all_cm_cs_boot["ctrl_mean"],
            "free_delivery": all_cm_cs_boot["treat_mean"],
            "abs_diff": all_cm_cs_boot["abs_diff"],
            "rel_lift_pct": all_cm_cs_boot["rel_lift_pct"],
            "ci95_low": all_cm_cs_boot["ci95_low"],
            "ci95_high": all_cm_cs_boot["ci95_high"],
            "p_value": float(welch_all_cm_cs.pvalue),
            "test_used": "Welch t-test + user bootstrap CI",
            "scope": "ITT (42,000 assigned users)",
        },
    ]
    metrics_df = pd.DataFrame(metrics_rows)
    metrics_df.to_csv(AGG_DIR / "experiment_metrics.csv", index=False)

    con.close()

    summary: dict[str, Any] = {
        "n_assigned_total": int(len(users)),
        "n_free_delivery": int(n_t),
        "n_control": int(n_c),
        "balance_checks": balance,
        "manipulation_check": fee_check.to_dict(orient="records"),
        "conversion": {
            **conv_boot,
            "z_stat": float(z_conv),
            "z_p_value": float(p_conv_z),
            "wilson_ci_treat": [float(conv_ci_t[0]), float(conv_ci_t[1])],
            "wilson_ci_ctrl": [float(conv_ci_c[0]), float(conv_ci_c[1])],
        },
        "night_orders_per_user": {
            **no_boot,
            "welch_t": float(welch_no.statistic),
            "welch_p_value": float(welch_no.pvalue),
            "mwu_u": float(mwu_no.statistic),
            "mwu_p_value": float(mwu_no.pvalue),
        },
        "night_repeat_among_purchasers": {
            "treat_pct": float(100.0 * rep_t.mean()),
            "ctrl_pct": float(100.0 * rep_c.mean()),
            "treat_n": int(len(rep_t)),
            "ctrl_n": int(len(rep_c)),
            "z_stat": float(z_rep),
            "p_value": float(p_rep_z),
        },
        "night_aov_purchasers": {
            "treat_mean": aov_t,
            "ctrl_mean": aov_c,
            "abs_diff": float(aov_t - aov_c),
            "rel_lift_pct": float(100.0 * (aov_t - aov_c) / aov_c),
            "ci95_low": float(aov_ci_lo),
            "ci95_high": float(aov_ci_hi),
            "boot_p_value": aov_p,
        },
        "night_var_cm_per_user_cost_sheet": {
            **var_cm_cs_boot,
            "welch_t": float(welch_var_cm_cs.statistic),
            "welch_p_value": float(welch_var_cm_cs.pvalue),
        },
        "night_var_cm_per_user_refund_adj": {
            **var_cm_adj_boot,
            "welch_t": float(welch_var_cm_adj.statistic),
            "welch_p_value": float(welch_var_cm_adj.pvalue),
        },
        "total_var_cm_per_user_cost_sheet": {
            **var_all_cs_boot,
            "welch_t": float(welch_var_all_cs.statistic),
            "welch_p_value": float(welch_var_all_cs.pvalue),
        },
        "night_cm_per_user_cost_sheet": {
            **cm_cs_boot,
            "welch_t": float(welch_cm_cs.statistic),
            "welch_p_value": float(welch_cm_cs.pvalue),
        },
        "night_cm_per_user_refund_adj": {
            **cm_adj_boot,
            "welch_t": float(welch_cm_adj.statistic),
            "welch_p_value": float(welch_cm_adj.pvalue),
        },
        "day_orders_per_user": {
            **day_ord_boot,
            "welch_t": float(welch_day.statistic),
            "welch_p_value": float(welch_day.pvalue),
        },
        "total_orders_per_user": all_ord_boot,
        "total_cm_per_user_cost_sheet": {
            **all_cm_cs_boot,
            "welch_t": float(welch_all_cm_cs.statistic),
            "welch_p_value": float(welch_all_cm_cs.pvalue),
        },
        "total_cm_per_user_refund_adj": all_cm_adj_boot,
        "weekly_lift_trend": {
            "slope_pct_pts_per_week": float(slope),
            "intercept": float(intercept),
            "r_value": float(r_val),
            "p_value": float(p_trend),
            "std_err": float(std_err),
            "w9_welch_p_value": w9_p,
            "w16_welch_p_value": w16_p,
            "weekly_rows": weekly_lift.to_dict(orient="records"),
        },
        "city_standalone_control_counterfactual": standalone_df.to_dict(orient="records"),
        "city_breakdown": city_exp.to_dict(orient="records"),
        "bootstrap_iterations": N_BOOTSTRAP,
    }

    with open(REPORTS_DIR / "experiment_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=== EXPERIMENT ANALYSIS COMPLETE ===")
    print(f"SRM check: {n_t:,} vs {n_c:,} (p={srm_p:.4f})")
    print(f"Conversion: {100*conv_boot['treat_mean']:.2f}% vs {100*conv_boot['ctrl_mean']:.2f}% (lift {conv_boot['rel_lift_pct']:+.2f}%, p={p_conv_z:.3e})")
    print(f"Night orders/user: {no_boot['treat_mean']:.4f} vs {no_boot['ctrl_mean']:.4f} (lift {no_boot['rel_lift_pct']:+.2f}%, 95% CI [{no_boot['ci95_low']:+.4f}, {no_boot['ci95_high']:+.4f}], Welch p={welch_no.pvalue:.3e})")
    print(f"Night CM/user (cs): INR {cm_cs_boot['treat_mean']:+.2f} vs INR {cm_cs_boot['ctrl_mean']:+.2f} (diff INR {cm_cs_boot['abs_diff']:+.2f}, p={welch_cm_cs.pvalue:.3e})")
    print(f"Day orders/user: {day_ord_boot['treat_mean']:.4f} vs {day_ord_boot['ctrl_mean']:.4f} (diff {day_ord_boot['abs_diff']:+.4f}, p={welch_day.pvalue:.4f})")
    print(f"Weekly lift trend slope: {slope:+.2f} pp/week (p={p_trend:.4f})")
    return summary


if __name__ == "__main__":
    run_experiment_analysis()
