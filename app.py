"""Zippto Night Owl Analytics — Interactive Executive Dashboard.

Dark navy / cyan business analytics dashboard built with Streamlit & Plotly.
Reads compact, verified, non-PII aggregate CSVs exported by the DuckDB pipeline
so it runs instantaneously both locally and on Streamlit Community Cloud.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dashboard_data import (  # noqa: E402
    PALETTE,
    apply_plotly_theme,
    fmt_inr,
    fmt_inr_signed,
    load_dashboard_data,
    read_sql_text,
)

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Dark Navy / Cyan Styling
st.markdown(
    f"""
    <style>
    .stApp {{
        background: radial-gradient(circle at 15% 10%, #111F38 0%, {PALETTE['bg']} 55%);
        color: {PALETTE['text']};
    }}
    .hero-banner {{
        background: linear-gradient(135deg, #0F1D36 0%, #112A46 55%, #0D3A4F 100%);
        border: 1px solid #1E3A5F;
        border-radius: 14px;
        padding: 1.25rem 1.6rem;
        margin-bottom: 1.1rem;
    }}
    .hero-title {{
        font-size: 1.65rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        color: #F8FAFC;
        margin: 0;
    }}
    .hero-sub {{
        color: {PALETTE['cyan']};
        font-size: 0.92rem;
        margin-top: 0.25rem;
    }}
    .kpi-card {{
        background: {PALETTE['card']};
        border: 1px solid {PALETTE['card_border']};
        border-radius: 12px;
        padding: 0.95rem 1.1rem;
        height: 100%;
    }}
    .kpi-label {{
        font-size: 0.76rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: {PALETTE['muted']};
        margin-bottom: 0.25rem;
    }}
    .kpi-value {{
        font-size: 1.48rem;
        font-weight: 700;
        color: #F8FAFC;
        line-height: 1.2;
    }}
    .kpi-delta {{
        font-size: 0.78rem;
        margin-top: 0.25rem;
        color: {PALETTE['muted']};
    }}
    .pos {{ color: {PALETTE['green']}; }}
    .neg {{ color: {PALETTE['red']}; }}
    .warn {{ color: {PALETTE['amber']}; }}
    .note-box {{
        background: rgba(34, 211, 238, 0.08);
        border-left: 3px solid {PALETTE['cyan']};
        border-radius: 0 8px 8px 0;
        padding: 0.75rem 1rem;
        font-size: 0.86rem;
        color: #CBD5E1;
        margin: 0.6rem 0;
    }}
    div[data-testid="stSidebar"] {{
        background-color: #09101C;
        border-right: 1px solid {PALETTE['card_border']};
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


def kpi_card(label: str, value: str, sub: str = "", cls: str = "") -> str:
    return (
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value {cls}">{value}</div>'
        f'<div class="kpi-delta">{sub}</div>'
        f'</div>'
    )


def main() -> None:
    data = load_dashboard_data()
    cube = data["orders_cube"]
    daily = data["daily_cube"]
    dq_json = data["dq_json"]
    ue_json = data["ue_json"]
    exp_json = data["exp_json"]

    # Sidebar Navigation & Global Filters
    st.sidebar.markdown("## 🦉 Zippto Night Owl")
    st.sidebar.caption("Executive Analytics · v1.1 Verified")

    page = st.sidebar.radio(
        "Navigate",
        [
            "1. Executive Overview",
            "2. Data Quality",
            "3. Night vs Day Economics",
            "4. Customer Behaviour",
            "5. Experiment Results",
            "6. Business Questions (12)",
            "7. CFO Decision",
        ],
    )

    st.sidebar.markdown("---")
    st.sidebar.markdown("### Global Filters")
    st.sidebar.caption("Filters dynamically slice order-level charts. Headline official Q1–Q12 & ITT metrics remain labelled as **Overall**.")

    all_cities = sorted(cube["city"].unique().tolist())
    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)

    band_order = [
        "00-04 Night",
        "04-06 Early Morning",
        "06-12 Morning",
        "12-17 Afternoon",
        "17-22 Evening Peak",
        "22-24 Late Night",
    ]
    all_bands = [b for b in band_order if b in cube["hour_band"].unique()]
    sel_bands = st.sidebar.multiselect("Hour Band (IST)", all_bands, default=all_bands)

    week_min, week_max = int(cube["week_num"].min()), int(cube["week_num"].max())
    sel_weeks = st.sidebar.slider("Week Range (W9 = Launch)", week_min, week_max, (week_min, week_max))

    exp_opts = ["All", "free_delivery", "control"]
    sel_exp = st.sidebar.selectbox("Experiment Group", exp_opts, index=0)

    cm_mode = st.sidebar.radio(
        "Revenue / Refund Basis",
        ["Cost Sheet Baseline", "Refund-Adjusted Margin (22% net)"],
        help=(
            "Cost Sheet Baseline follows cost_sheet.json verbatim: 22%*(GMV - discount) + delivery fee. "
            "Refund-Adjusted Margin deducts lost gross margin on refunded GMV: 22%*(GMV - discount - refund) + delivery fee."
        ),
    )
    use_adj = cm_mode.startswith("Refund-Adjusted")
    nr_col = "net_revenue_refund_adj_margin" if use_adj else "net_revenue_cost_sheet"
    cm_col = "contribution_refund_adj_margin" if use_adj else "contribution_cost_sheet"

    # Filtered cube
    f = cube[
        cube["city"].isin(sel_cities)
        & cube["hour_band"].isin(sel_bands)
        & cube["week_num"].between(sel_weeks[0], sel_weeks[1])
    ].copy()
    if sel_exp != "All":
        f = f[f["experiment_group"] == sel_exp]

    is_filtered = (
        len(sel_cities) != len(all_cities)
        or len(sel_bands) != len(all_bands)
        or sel_weeks != (week_min, week_max)
        or sel_exp != "All"
    )
    scope_badge = "FILTERED SLICE" if is_filtered else "FULL 16-WEEK UNIVERSE"

    refresh_ts = dq_json.get("generated_at_utc", "")[:19].replace("T", " ") + " UTC"
    st.sidebar.markdown("---")
    st.sidebar.caption(f"Pipeline refresh: `{refresh_ts}`")
    st.sidebar.caption("Data: Zippto Night Owl v1.1 (no PII)")

    # Hero header
    st.markdown(
        f"""
        <div class="hero-banner">
          <div class="hero-title">ZIPPTO NIGHT OWL ANALYTICS</div>
          <div class="hero-sub">Midnight-to-4 AM IST Grocery Delivery · Unit Economics, A/B Experiment & CFO Decision &nbsp;|&nbsp; Active Scope: <b>{scope_badge}</b></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if f.empty:
        st.warning("No orders match the current filter selection. Please widen your filters in the sidebar.")
        return

    # Helper to compute safe ratio metrics
    f_orders = float(f["delivered_orders"].sum())
    f_gmv = float(f["gmv"].sum())
    f_refund = float(f["refund_amount"].sum())
    f_net_gmv = float(f["net_gmv"].sum())
    f_net_rev = float(f[nr_col].sum())
    f_cm = float(f[cm_col].sum())
    f_night_ord = float(f.loc[f["is_night"], "delivered_orders"].sum())
    f_post_ord = float(f.loc[f["since_launch"], "delivered_orders"].sum())
    f_post_night_ord = float(f.loc[f["since_launch"] & f["is_night"], "delivered_orders"].sum())
    f_on_time = float(f["on_time_orders"].sum())

    # =========================================================================
    # PAGE 1: EXECUTIVE OVERVIEW
    # =========================================================================
    if page == "1. Executive Overview":
        st.subheader("Executive Overview")
        if is_filtered:
            st.markdown(
                '<div class="note-box">Showing <b>filtered metrics</b> based on your sidebar selections. '
                'Official overall headline benchmarks (all 16 weeks: 316,981 delivered orders; post-launch W9–W16: 173,726) are shown in sub-labels for reference.</div>',
                unsafe_allow_html=True,
            )

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.markdown(kpi_card("Delivered Orders", f"{int(f_orders):,}", f"Overall 16w: {dq_json['row_reconciliation']['cleaned_delivered_orders']:,}"), unsafe_allow_html=True)
        c2.markdown(kpi_card("Gross GMV", fmt_inr(f_gmv), f"Net GMV: {fmt_inr(f_net_gmv)}"), unsafe_allow_html=True)
        c3.markdown(kpi_card("Net Revenue", fmt_inr(f_net_rev), cm_mode), unsafe_allow_html=True)
        c4.markdown(kpi_card("AOV (GMV)", f"₹{f_gmv / f_orders:,.2f}", f"On-time: {100 * f_on_time / f_orders:.1f}%"), unsafe_allow_html=True)
        cm_per_ord = f_cm / f_orders
        c5.markdown(kpi_card("CM / Order", fmt_inr_signed(cm_per_ord), f"Total CM: {fmt_inr(f_cm)}", "pos" if cm_per_ord >= 0 else "neg"), unsafe_allow_html=True)
        post_share = (100 * f_post_night_ord / f_post_ord) if f_post_ord > 0 else 0.0
        c6.markdown(kpi_card("Night Share (Post-Launch)", f"{post_share:.2f}%", f"{int(f_post_night_ord):,} / {int(f_post_ord):,} W9–16"), unsafe_allow_html=True)

        st.markdown("")
        left, right = st.columns([1.35, 1])

        with left:
            w_df = f.groupby(["week_num", "day_part"], as_index=False).agg(
                delivered_orders=("delivered_orders", "sum"),
                gmv=("gmv", "sum"),
                cm=(cm_col, "sum"),
            )
            fig = px.bar(
                w_df,
                x="week_num",
                y="delivered_orders",
                color="day_part",
                title="Weekly Delivered Orders (Day vs Night, IST)",
                color_discrete_map={"Day": PALETTE["blue"], "Night": PALETTE["cyan"]},
                labels={"week_num": "Week (W9 = Launch)", "delivered_orders": "Delivered Orders", "day_part": "Day Part"},
            )
            fig.add_vline(x=8.5, line_dash="dash", line_color=PALETTE["amber"], annotation_text="Night Owl Launch (Sep 28)", annotation_position="top right")
            st.plotly_chart(apply_plotly_theme(fig, 380), width="stretch")

        with right:
            wc_df = f.groupby(["week_num", "day_part"], as_index=False).agg(
                delivered_orders=("delivered_orders", "sum"),
                cm=(cm_col, "sum"),
            )
            wc_df["cm_per_order"] = wc_df["cm"] / wc_df["delivered_orders"]
            fig2 = px.line(
                wc_df,
                x="week_num",
                y="cm_per_order",
                color="day_part",
                markers=True,
                title=f"Weekly Contribution Margin / Order ({cm_mode})",
                color_discrete_map={"Day": PALETTE["green"], "Night": PALETTE["red"]},
                labels={"week_num": "Week", "cm_per_order": "CM / Order (₹)", "day_part": "Day Part"},
            )
            fig2.add_hline(y=0, line_dash="dot", line_color=PALETTE["muted"])
            fig2.add_vline(x=8.5, line_dash="dash", line_color=PALETTE["amber"])
            st.plotly_chart(apply_plotly_theme(fig2, 380), width="stretch")

        # Drill-down: Week -> Daily trend
        with st.expander("🔎 Drill-Down: Week → Daily Order Volume & Revenue (filters by City & Week)"):
            sel_drill_w = st.selectbox("Select Week to inspect daily breakdown", sorted(daily["week_num"].unique()), index=max(0, len(daily["week_num"].unique()) - 1))
            d_sub = daily[(daily["week_num"] == sel_drill_w) & (daily["city"].isin(sel_cities))]
            d_grp = d_sub.groupby(["order_date_ist", "day_part"], as_index=False).agg(
                delivered_orders=("delivered_orders", "sum"),
                net_gmv=("net_gmv", "sum"),
                cm=(cm_col, "sum"),
            )
            fig_d = px.bar(
                d_grp,
                x="order_date_ist",
                y="delivered_orders",
                color="day_part",
                barmode="stack",
                title=f"Daily Delivered Orders — Week {sel_drill_w}",
                color_discrete_map={"Day": PALETTE["blue"], "Night": PALETTE["cyan"]},
                labels={"order_date_ist": "Date (IST)", "delivered_orders": "Orders"},
            )
            st.plotly_chart(apply_plotly_theme(fig_d, 310), width="stretch")

        # Post-launch city overview table
        st.markdown("#### City Snapshot (Filtered Slice)")
        city_tbl = f.groupby("city", as_index=False).agg(
            delivered_orders=("delivered_orders", "sum"),
            night_orders=("delivered_orders", lambda s: s[f.loc[s.index, "is_night"]].sum()),
            gmv=("gmv", "sum"),
            refund_amount=("refund_amount", "sum"),
            net_gmv=("net_gmv", "sum"),
            total_cm=(cm_col, "sum"),
            on_time_orders=("on_time_orders", "sum"),
        )
        city_tbl["Night Share %"] = (100 * city_tbl["night_orders"] / city_tbl["delivered_orders"]).round(2)
        city_tbl["Refund Rate %"] = (100 * city_tbl["refund_amount"] / city_tbl["gmv"]).round(2)
        city_tbl["On-Time %"] = (100 * city_tbl["on_time_orders"] / city_tbl["delivered_orders"]).round(2)
        city_tbl["CM / Order (₹)"] = (city_tbl["total_cm"] / city_tbl["delivered_orders"]).round(2)
        display_c = city_tbl[["city", "delivered_orders", "night_orders", "Night Share %", "net_gmv", "Refund Rate %", "On-Time %", "CM / Order (₹)"]].sort_values("net_gmv", ascending=False)
        display_c.columns = ["City", "Delivered Orders", "Night Orders", "Night Share %", "Net GMV (₹)", "Refund Rate %", "On-Time %", "CM / Order (₹)"]
        st.dataframe(display_c, hide_index=True, width="stretch")

    # =========================================================================
    # PAGE 2: DATA QUALITY
    # =========================================================================
    elif page == "2. Data Quality":
        st.subheader("Data Quality & Cleaning Reconciliation")
        st.caption("Overall pipeline audit log (independent of sidebar filters). Raw files in `data/raw/` remain untouched.")
        rc = dq_json["row_reconciliation"]

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.markdown(kpi_card("Raw Order Rows", f"{rc['raw_orders_rows']:,}", "orders.csv untouched"), unsafe_allow_html=True)
        c2.markdown(kpi_card("UTC Rows Converted", f"{rc['raw_utc_rows_legacy_pos']:,}", f"{100*rc['raw_utc_rows_legacy_pos']/rc['raw_orders_rows']:.1f}% (legacy_pos)", "warn"), unsafe_allow_html=True)
        c3.markdown(kpi_card("Duplicates Removed", f"{rc['genuine_duplicate_rows_removed']:,}", f"{rc['exact_full_row_duplicates']:,} exact + {rc['genuine_duplicate_rows_removed']-rc['exact_full_row_duplicates']:,} hidden", "warn"), unsafe_allow_html=True)
        c4.markdown(kpi_card("Test Rows Excluded", f"{rc['test_rows_removed_after_dedup']:,}", "All C_TEST_QA"), unsafe_allow_html=True)
        c5.markdown(kpi_card("Clean Delivered", f"{rc['cleaned_delivered_orders']:,}", f"+ {rc['cleaned_refund_rows']:,} refunds linked", "pos"), unsafe_allow_html=True)

        st.markdown("")
        col_l, col_r = st.columns([1.2, 1])
        with col_l:
            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["absolute", "relative", "relative", "relative", "relative", "total"],
                    x=["Raw Rows", "Duplicates", "QA Test Rows", "Cancelled", "Refund Rows (-R)", "Delivered Orders"],
                    y=[
                        rc["raw_orders_rows"],
                        -rc["genuine_duplicate_rows_removed"],
                        -rc["test_rows_removed_after_dedup"],
                        -rc["cleaned_cancelled_orders"],
                        -rc["cleaned_refund_rows"],
                        rc["cleaned_delivered_orders"],
                    ],
                    connector={"line": {"color": PALETTE["slate"]}},
                    decreasing={"marker": {"color": PALETTE["red"]}},
                    increasing={"marker": {"color": PALETTE["cyan"]}},
                    totals={"marker": {"color": PALETTE["green"]}},
                )
            )
            fig_wf.update_layout(title="Row Reconciliation Waterfall: Raw → Cleaned Delivered Grain")
            st.plotly_chart(apply_plotly_theme(fig_wf, 360), width="stretch")

        with col_r:
            st.markdown("#### Key Forensic Catches")
            st.markdown(
                f"""
                - **Hidden Cross-System Duplicates:** Naive `drop_duplicates()` catches only **{rc['exact_full_row_duplicates']:,}** rows. Normalizing timestamps to IST & city spellings exposes **{rc['genuine_duplicate_rows_removed']:,}** genuine duplicate pairs (**{rc['cross_system_duplicate_pairs']:,}** `app`/`legacy_pos` pairs with 0.0s IST diff).
                - **Refund Timestamp Lag (+6h):** All **{rc['cleaned_refund_rows']:,}** `-R` refund rows are logged **exactly 360 min after** the original order. **{rc['refunds_crossing_night_day']:,}** cross the night/day boundary and **{rc['refunds_crossing_launch']:,}** cross the launch date! Linking by `base_order_id` prevents severe misattribution.
                - **City Spellings Standardized:** **{rc['raw_city_variants']}** raw strings (**{rc['city_spellings_normalized']:,}** rows rewritten) mapped to 4 canonical cities with **0** mismatches against `stores.csv`.
                - **Zero-Order Store-Nights Spine:** Complete Cartesian spine of `16 × 56 = 896` store-nights guarantees fixed costs (`₹2,300/store/night`) are never dropped.
                """
            )

        st.markdown("#### Complete Data Quality Issue Log")
        st.dataframe(data["dq_table"], hide_index=True, width="stretch")

    # =========================================================================
    # PAGE 3: NIGHT VS DAY ECONOMICS
    # =========================================================================
    elif page == "3. Night vs Day Economics":
        st.subheader("Unit Economics: Night vs Day (Overall Post-Launch W9–W16)")
        if is_filtered:
            st.info("This page displays **Overall Post-Launch (W9–W16)** unit economics so store-night fixed costs reconcile cleanly; sidebar filters slice Page 1 charts.")
        n = ue_json["night_post_launch"]
        d = ue_json["day_post_launch"]
        cm_n = n["cm_per_order_refund_adj"] if use_adj else n["cm_per_order_cost_sheet"]
        cm_d = d["cm_per_order_refund_adj"] if use_adj else d["cm_per_order_cost_sheet"]
        var_n = n["variable_cm_excl_store_refund_adj"] if use_adj else n["variable_cm_excl_store_cost_sheet"]
        tot_n = n["total_contribution_refund_adj"] if use_adj else n["total_contribution_cost_sheet"]
        be_n = n["breakeven_orders_per_store_night_adj"] if use_adj else n["breakeven_orders_per_store_night_cs"]

        st.markdown(
            f'<div class="note-box"><b>Active Cost Basis:</b> {cm_mode} &nbsp;|&nbsp; '
            f'Gross margin = 22% &nbsp;|&nbsp; Packaging = ₹7/order &nbsp;|&nbsp; Rider cost = ₹58 (00–03), ₹42 (04–05, 22–23), ₹34 (06–21) &nbsp;|&nbsp; '
            f'Night store fixed cost = ₹2,300 × 896 store-nights = <b>{fmt_inr(n["store_night_cost_total"])}</b> (zero-order store-nights: <b>{n["zero_order_store_nights"]}</b>)</div>',
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.markdown(kpi_card("Night CM / Order", fmt_inr_signed(cm_n), f"Overall ({n['delivered_orders']:,} orders)", "pos" if cm_n >= 0 else "neg"), unsafe_allow_html=True)
        c2.markdown(kpi_card("Day CM / Order", fmt_inr_signed(cm_d), f"Overall ({d['delivered_orders']:,} orders)", "pos" if cm_d >= 0 else "neg"), unsafe_allow_html=True)
        c3.markdown(kpi_card("Night Var CM (Ex-Store)", fmt_inr_signed(var_n), "Before ₹2,300 fixed store cost", "pos" if var_n >= 0 else "neg"), unsafe_allow_html=True)
        c4.markdown(kpi_card("Total Night CM (8w)", fmt_inr(tot_n), "Includes all 896 store-nights", "pos" if tot_n >= 0 else "neg"), unsafe_allow_html=True)
        be_txt = f"{be_n:.1f} orders" if be_n else "Never (>₹0?)"
        c5.markdown(kpi_card("Break-Even / Store-Night", be_txt, f"Actual avg: {n['actual_avg_orders_per_store_night']:.1f} orders", "warn"), unsafe_allow_html=True)

        st.markdown("")
        left, right = st.columns([1.3, 1])

        with left:
            hr = data["hourly"]
            y_col = "cm_per_order_adj" if use_adj else "cm_per_order_cs"
            fig_h = go.Figure()
            colors = [PALETTE["red"] if h < 4 else (PALETTE["amber"] if h in (4, 5, 22, 23) else PALETTE["green"]) for h in hr["hour_ist"]]
            fig_h.add_trace(go.Bar(x=hr["hour_ist"], y=hr[y_col], marker_color=colors, name="CM / Order (₹)"))
            fig_h.add_hline(y=0, line_color=PALETTE["text"], line_width=1)
            fig_h.update_layout(
                title=f"Contribution Margin per Order by Hour of Day (IST) — {cm_mode}",
                xaxis_title="Hour of Day (IST)",
                yaxis_title="CM / Order (₹)",
                xaxis=dict(tickmode="linear", dtick=1),
            )
            st.plotly_chart(apply_plotly_theme(fig_h, 390), width="stretch")

        with right:
            # Per-order unit economics waterfall (Night post-launch)
            net_r_po = (n["net_revenue_refund_adj_margin"] if use_adj else n["net_revenue_cost_sheet"]) / n["delivered_orders"]
            rider_po = n["rider_cost"] / n["delivered_orders"]
            pack_po = n["packaging_cost"] / n["delivered_orders"]
            store_po = n["store_night_cost_total"] / n["delivered_orders"]
            fig_nw = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["absolute", "relative", "relative", "relative", "total"],
                    x=["Net Revenue", "Rider Cost", "Packaging", "Night Store Cost", "CM / Order"],
                    y=[net_r_po, -rider_po, -pack_po, -store_po, cm_n],
                    text=[f"₹{net_r_po:.1f}", f"-₹{rider_po:.1f}", f"-₹{pack_po:.1f}", f"-₹{store_po:.1f}", f"₹{cm_n:+.1f}"],
                    textposition="outside",
                    decreasing={"marker": {"color": PALETTE["red"]}},
                    increasing={"marker": {"color": PALETTE["cyan"]}},
                    totals={"marker": {"color": PALETTE["red"] if cm_n < 0 else PALETTE["green"]}},
                )
            )
            fig_nw.update_layout(title="Night Order Unit Economics Waterfall (₹/Order)", yaxis_title="₹ per Delivered Night Order")
            st.plotly_chart(apply_plotly_theme(fig_nw, 390), width="stretch")

        # City vs Store Drill-down
        st.markdown("#### City Night Profitability & Store Drill-Down")
        cn = data["city_night"].copy()
        city_cm_col = "cm_per_order_adj" if use_adj else "cm_per_order_cs"
        c_left, c_right = st.columns(2)
        with c_left:
            fig_c = px.bar(
                cn.sort_values(city_cm_col),
                x="city",
                y=city_cm_col,
                color=city_cm_col,
                color_continuous_scale="RdYlGn",
                color_continuous_midpoint=0,
                text_auto=".2f",
                title="Night CM / Order by City (incl. ₹2,300/store/night)",
                labels={"city": "City", city_cm_col: "CM / Night Order (₹)"},
            )
            fig_c.add_hline(y=0, line_dash="dot", line_color=PALETTE["text"])
            st.plotly_chart(apply_plotly_theme(fig_c, 350), width="stretch")

        with c_right:
            drill_city = st.selectbox("Drill down from City → Dark Stores", cn["city"].tolist())
            snp = data["store_night_perf"]
            snp_c = snp[snp["city"] == drill_city].copy()
            s_cm_col = "cm_per_order_adj" if use_adj else "cm_per_order_cs"
            fig_s = px.bar(
                snp_c.sort_values(s_cm_col),
                x="store_id",
                y=s_cm_col,
                color=s_cm_col,
                color_continuous_scale="RdYlGn",
                color_continuous_midpoint=0,
                text_auto=".2f",
                title=f"Store-Level Night CM / Order — {drill_city}",
                labels={"store_id": "Store ID", s_cm_col: "CM / Night Order (₹)"},
            )
            fig_s.add_hline(y=0, line_dash="dot", line_color=PALETTE["text"])
            st.plotly_chart(apply_plotly_theme(fig_s, 350), width="stretch")

        # 3-Way Sensitivity Table
        st.markdown("#### Refund Accounting Sensitivity (Night vs Day Post-Launch)")
        sens = pd.DataFrame([
            {
                "Basis": "1. Cost Sheet Baseline: 22%*(GMV - discount) + delivery_fee",
                "Night CM / Order (₹)": round(n["cm_per_order_cost_sheet"], 2),
                "Day CM / Order (₹)": round(d["cm_per_order_cost_sheet"], 2),
                "Total Night CM (₹)": round(n["total_contribution_cost_sheet"], 0),
                "Night Var CM Ex-Store (₹)": round(n["variable_cm_excl_store_cost_sheet"], 2),
            },
            {
                "Basis": "2. Refund-Adjusted Margin: 22%*(GMV - discount - refund) + delivery_fee",
                "Night CM / Order (₹)": round(n["cm_per_order_refund_adj"], 2),
                "Day CM / Order (₹)": round(d["cm_per_order_refund_adj"], 2),
                "Total Night CM (₹)": round(n["total_contribution_refund_adj"], 0),
                "Night Var CM Ex-Store (₹)": round(n["variable_cm_excl_store_refund_adj"], 2),
            },
            {
                "Basis": "3. Full Refund Absorbed: Baseline Net Revenue - 100% Refund",
                "Night CM / Order (₹)": round(n["cm_per_order_full_refund"], 2),
                "Day CM / Order (₹)": round(d["cm_per_order_full_refund"], 2),
                "Total Night CM (₹)": round(n["total_contribution_full_refund"], 0),
                "Night Var CM Ex-Store (₹)": round(n["variable_cm_excl_store_cost_sheet"] - (n["refund_amount"] / n["delivered_orders"]), 2),
            },
        ])
        st.dataframe(sens, hide_index=True, width="stretch")

        # Cost reconciliation footnote
        rec = ue_json["reconciliation"]
        st.caption(
            f"Store-night cost reconciliation: Spine total = ₹{rec['store_night_cost_total_spine']:,.2f} | "
            f"Allocated to orders = ₹{rec['store_night_cost_allocated_orders']:,.2f} | "
            f"Zero-order nights = ₹{rec['zero_order_store_night_cost']:,.2f} | Diff = ₹{rec['diff_inr']:.6f}"
        )

    # =========================================================================
    # PAGE 4: CUSTOMER BEHAVIOUR
    # =========================================================================
    elif page == "4. Customer Behaviour":
        st.subheader("Customer Behaviour: Retention, Refunds & Delivery SLA (Overall Post-Launch)")
        if is_filtered:
            st.info("This page displays **Overall Post-Launch (W9–W16)** customer metrics.")
        cr = data["city_repeat"]
        nf = data["night_freq"]
        n = ue_json["night_post_launch"]
        d = ue_json["day_post_launch"]

        tot_c1 = int(cr["night_customers_1plus"].sum())
        tot_c2 = int(cr["night_customers_2plus"].sum())
        rep_rate = 100.0 * tot_c2 / tot_c1

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(kpi_card("Night Repeat Rate", f"{rep_rate:.2f}%", f"{tot_c2:,} / {tot_c1:,} night customers (2+ orders)", "pos"), unsafe_allow_html=True)
        c2.markdown(kpi_card("Night Refund Rate", f"{n['refund_rate_gmv_pct']:.2f}%", f"vs Day: {d['refund_rate_gmv_pct']:.2f}% (GMV basis)", "warn"), unsafe_allow_html=True)
        c3.markdown(kpi_card("Night On-Time %", f"{n['on_time_pct']:.2f}%", f"vs Day: {d['on_time_pct']:.2f}% (<= promised)", "pos" if n["on_time_pct"] >= d["on_time_pct"] else "warn"), unsafe_allow_html=True)
        c4.markdown(kpi_card("Night AOV (GMV)", f"₹{n['gmv']/n['delivered_orders']:,.2f}", f"vs Day: ₹{d['gmv']/d['delivered_orders']:,.2f}"), unsafe_allow_html=True)

        st.markdown("")
        col1, col2 = st.columns(2)
        with col1:
            fig_f = px.bar(
                nf,
                x="orders_bucket",
                y="customer_count",
                text_auto=",",
                title="Night Order Frequency Distribution (Customers with ≥1 Night Order)",
                color_discrete_sequence=[PALETTE["cyan"]],
                labels={"orders_bucket": "Night Orders Placed (W9–W16)", "customer_count": "Unique Customers"},
            )
            st.plotly_chart(apply_plotly_theme(fig_f, 360), width="stretch")

        with col2:
            fig_r = px.bar(
                cr,
                x="city",
                y="repeat_rate_pct",
                text_auto=".2f",
                title="Night Repeat Rate (%) by City",
                color_discrete_sequence=[PALETTE["teal"]],
                labels={"city": "City", "repeat_rate_pct": "Repeat Rate (2+ Orders %)"},
            )
            st.plotly_chart(apply_plotly_theme(fig_r, 360), width="stretch")

        col3, col4 = st.columns(2)
        hr = data["hourly"]
        with col3:
            fig_ot = px.line(
                hr,
                x="hour_ist",
                y="on_time_pct",
                markers=True,
                title="On-Time Delivery % by Hour (IST, Delivered ≤ Promised)",
                color_discrete_sequence=[PALETTE["green"]],
                labels={"hour_ist": "Hour (IST)", "on_time_pct": "On-Time %"},
            )
            fig_ot.add_vrect(x0=-0.4, x1=3.4, fillcolor=PALETTE["cyan"], opacity=0.1, line_width=0, annotation_text="Night")
            st.plotly_chart(apply_plotly_theme(fig_ot, 340), width="stretch")

        with col4:
            fig_rf = px.line(
                hr,
                x="hour_ist",
                y="refund_rate_pct",
                markers=True,
                title="Refund Rate (Refunded GMV / GMV %) by Hour (Original Order Time)",
                color_discrete_sequence=[PALETTE["amber"]],
                labels={"hour_ist": "Hour (IST)", "refund_rate_pct": "Refund Rate %"},
            )
            fig_rf.add_vrect(x0=-0.4, x1=3.4, fillcolor=PALETTE["cyan"], opacity=0.1, line_width=0, annotation_text="Night")
            st.plotly_chart(apply_plotly_theme(fig_rf, 340), width="stretch")

    # =========================================================================
    # PAGE 5: EXPERIMENT RESULTS
    # =========================================================================
    elif page == "5. Experiment Results":
        st.subheader("A/B Experiment: Free Delivery vs Control (ITT, Overall All 42,000 Assigned Users)")
        if is_filtered:
            st.info("ITT experiment results are always computed on **all 42,000 assigned users** to preserve randomization integrity.")
        bal = exp_json["balance_checks"]
        no = exp_json["night_orders_per_user"]
        conv = exp_json["conversion"]
        aov = exp_json["night_aov_purchasers"]
        vcm_u = exp_json["night_var_cm_per_user_refund_adj"] if use_adj else exp_json["night_var_cm_per_user_cost_sheet"]
        acm_u = exp_json["night_cm_per_user_refund_adj"] if use_adj else exp_json["night_cm_per_user_cost_sheet"]
        day_u = exp_json["day_orders_per_user"]
        wt = exp_json["weekly_lift_trend"]

        srm_ok = bal["srm_50_50"]["balanced_at_001"]
        st.markdown(
            f'<div class="note-box"><b>Randomization & SRM Check:</b> '
            f'free_delivery = <b>{exp_json["n_free_delivery"]:,}</b> | control = <b>{exp_json["n_control"]:,}</b> | '
            f'SRM χ² p = <b>{bal["srm_50_50"]["p_value"]:.4f}</b> ({ "PASS" if srm_ok else "FAIL"}) | '
            f'City balance p = <b>{bal["city_distribution"]["p_value"]:.4f}</b> | '
            f'Pre-launch orders/user p = <b>{bal["pre_launch_orders_per_user"]["p_value"]:.4f}</b> | '
            f'Pre-launch GMV/user p = <b>{bal["pre_launch_gmv_per_user"]["p_value"]:.4f}</b><br/>'
            f'<b>Audit Note — Incremental vs Allocated Profit:</b> Primary profit KPI uses <b>Variable Night CM / Assigned User</b> (excl. sunk ₹2,300 fixed store cost) so incremental orders aren\'t double-charged fixed cost. Allocated CM/user ({fmt_inr_signed(acm_u["abs_diff"])}/user) is shown in the table below for completeness.</div>',
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.markdown(kpi_card("Night Orders / User Lift", f"{no['rel_lift_pct']:+.2f}%", f"{no['treat_mean']:.4f} vs {no['ctrl_mean']:.4f} (p={no['welch_p_value']:.2e})", "pos" if no["rel_lift_pct"] > 0 else "neg"), unsafe_allow_html=True)
        c2.markdown(kpi_card("Night Conversion Lift", f"{conv['rel_lift_pct']:+.2f}%", f"{100*conv['treat_mean']:.2f}% vs {100*conv['ctrl_mean']:.2f}% (p={conv['z_p_value']:.2e})", "pos" if conv["rel_lift_pct"] > 0 else "neg"), unsafe_allow_html=True)
        c3.markdown(kpi_card("Night AOV Diff (Purchasers)", fmt_inr_signed(aov["abs_diff"]), f"₹{aov['treat_mean']:.1f} vs ₹{aov['ctrl_mean']:.1f} (p={aov['boot_p_value']:.3f})", "warn"), unsafe_allow_html=True)
        c4.markdown(kpi_card("Var CM / User Diff (Ex-Fixed)", fmt_inr_signed(vcm_u["abs_diff"]), f"₹{vcm_u['treat_mean']:+.2f} vs ₹{vcm_u['ctrl_mean']:+.2f} (p={vcm_u['welch_p_value']:.2e})", "pos" if vcm_u["abs_diff"] >= 0 else "neg"), unsafe_allow_html=True)
        c5.markdown(kpi_card("Day Orders / User Diff", f"{day_u['abs_diff']:+.4f}", f"Cannibalization p={day_u['welch_p_value']:.3f}", "warn"), unsafe_allow_html=True)

        st.markdown("")
        col1, col2 = st.columns([1.15, 1])
        wl = data["exp_weekly_lift"]
        with col1:
            we = data["exp_weekly"]
            fig_w = px.line(
                we,
                x="week_num",
                y="night_orders_per_user",
                color="experiment_group",
                markers=True,
                title="Weekly Night Orders per Assigned User (W9–W16)",
                color_discrete_map={"free_delivery": PALETTE["cyan"], "control": PALETTE["slate"]},
                labels={"week_num": "Week", "night_orders_per_user": "Night Orders / Assigned User"},
            )
            st.plotly_chart(apply_plotly_theme(fig_w, 350), width="stretch")

        with col2:
            fig_l = go.Figure()
            fig_l.add_trace(go.Bar(x=wl["week_num"], y=wl["rel_lift_pct"], marker_color=PALETTE["teal"], name="Weekly % Lift"))
            trend_y = wt["intercept"] + wt["slope_pct_pts_per_week"] * wl["week_num"]
            fig_l.add_trace(go.Scatter(x=wl["week_num"], y=trend_y, mode="lines", line=dict(color=PALETTE["amber"], dash="dash"), name=f"Trend ({wt['slope_pct_pts_per_week']:+.2f} pp/wk, p={wt['p_value']:.3f})"))
            fig_l.update_layout(title="Weekly Relative Lift (%) — Novelty / Fading Check", xaxis_title="Week", yaxis_title="Lift vs Control (%)")
            st.plotly_chart(apply_plotly_theme(fig_l, 350), width="stretch")

        st.markdown("#### Full Statistical Summary Table (User-Level Bootstrap 95% CIs, 2,000 iterations)")
        em = data["exp_metrics"].copy()
        st.dataframe(em, hide_index=True, width="stretch")

        # Manipulation check + city heterogeneous effects
        c_mc, c_ch = st.columns(2)
        with c_mc:
            st.markdown("#### Delivery Fee Manipulation Check")
            mc_df = pd.DataFrame(exp_json["manipulation_check"])
            st.dataframe(mc_df, hide_index=True, width="stretch")
        with c_ch:
            st.markdown("#### City-Level Experiment Lift (Night Orders / User)")
            ec = data["exp_city"]
            fig_ec = px.bar(
                ec,
                x="city",
                y="night_orders_per_user",
                color="experiment_group",
                barmode="group",
                title="Night Orders / Assigned User by City",
                color_discrete_map={"free_delivery": PALETTE["cyan"], "control": PALETTE["slate"]},
            )
            st.plotly_chart(apply_plotly_theme(fig_ec, 310), width="stretch")

    # =========================================================================
    # PAGE 6: ALL 12 BUSINESS QUESTIONS
    # =========================================================================
    elif page == "6. Business Questions (12)":
        st.subheader("All 12 Business Questions — Verified SQL Answers")
        ans = data["answers"].copy()
        search = st.text_input("Search questions, definitions, or results", "")
        if search:
            mask = ans.apply(lambda r: search.lower() in str(r.values).lower(), axis=1)
            ans = ans[mask]

        st.dataframe(
            ans[["question_number", "question", "result", "sql_file"]],
            hide_index=True,
            width="stretch",
        )

        st.markdown("#### Inspect SQL Query & Validation Notes")
        q_pick = st.selectbox("Select Question", data["answers"]["question_number"].tolist())
        row = data["answers"][data["answers"]["question_number"] == q_pick].iloc[0]
        st.markdown(f"**{row['question_number']}: {row['question']}**")
        st.success(f"Answer: {row['result']}")
        st.caption(f"**Definition:** {row['business_definition']}")
        st.caption(f"**Validation Notes:** {row['validation_notes']}")
        st.code(read_sql_text(row["sql_file"]), language="sql")

    # =========================================================================
    # PAGE 7: CFO DECISION
    # =========================================================================
    elif page == "7. CFO Decision":
        st.subheader("CFO Recommendation & Strategic Decision")
        n = ue_json["night_post_launch"]
        d = ue_json["day_post_launch"]
        no = exp_json["night_orders_per_user"]
        vcm_u_cs = exp_json["night_var_cm_per_user_cost_sheet"]
        vcm_u_adj = exp_json["night_var_cm_per_user_refund_adj"]
        cm_u_cs = exp_json["night_cm_per_user_cost_sheet"]
        tot_cm_cs = n["total_contribution_cost_sheet"]
        tot_cm_adj = n["total_contribution_refund_adj"]
        var_cs = n["variable_cm_excl_store_cost_sheet"]
        var_adj = n["variable_cm_excl_store_refund_adj"]

        # Dynamic decision logic strictly grounded in actual metrics
        if n["cm_per_order_cost_sheet"] >= 0 and vcm_u_cs["abs_diff"] >= 0:
            verdict, v_cls = "CONTINUE & SCALE", "pos"
        elif var_cs > 0 and n["cm_per_order_cost_sheet"] < 0:
            verdict, v_cls = "MODIFY (DO NOT SCALE AS-IS)", "warn"
        else:
            verdict, v_cls = "STOP / PAUSE NIGHT PROGRAM", "neg"

        st.markdown(
            f"""
            <div class="hero-banner">
              <div class="kpi-label">DEFENSIBLE CFO VERDICT</div>
              <div class="hero-title {v_cls}" style="font-size:2rem;">{verdict}</div>
              <div class="hero-sub">Based on verified post-launch unit economics (W9–W16, 29,343 night orders, 896 store-nights) and the 42,000-user randomized free-delivery experiment.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("#### Observed Facts (Quantified Evidence)")
        e1, e2, e3 = st.columns(3)
        e1.markdown(
            kpi_card(
                "1. Unit Economics (Night)",
                fmt_inr_signed(n["cm_per_order_cost_sheet"]),
                f"Cost-sheet CM/order (total {fmt_inr(tot_cm_cs)}). Refund-adj: {fmt_inr_signed(n['cm_per_order_refund_adj'])}/order ({fmt_inr(tot_cm_adj)} total). Var CM ex-store: {fmt_inr_signed(var_cs)}.",
                "pos" if n["cm_per_order_cost_sheet"] >= 0 else "neg",
            ),
            unsafe_allow_html=True,
        )
        e2.markdown(
            kpi_card(
                "2. Free-Delivery Demand Lift",
                f"{no['rel_lift_pct']:+.2f}%",
                f"95% CI [{no['rel_ci95_low_pct']:+.2f}%, {no['rel_ci95_high_pct']:+.2f}%], p={no['welch_p_value']:.2e}. W9 +36.6% → W16 -0.03% (p={exp_json['weekly_lift_trend']['w16_welch_p_value']:.3f}).",
                "warn",
            ),
            unsafe_allow_html=True,
        )
        e3.markdown(
            kpi_card(
                "3. Incremental Profit Impact",
                fmt_inr_signed(vcm_u_cs["abs_diff"]) + "/user",
                f"Variable Night CM/user (excl. sunk fixed cost): ₹{vcm_u_cs['treat_mean']:+.2f} vs ₹{vcm_u_cs['ctrl_mean']:+.2f} (p={vcm_u_cs['welch_p_value']:.2e}). Refund-adj: {fmt_inr_signed(vcm_u_adj['abs_diff'])}. (Alloc CM/user: {fmt_inr_signed(cm_u_cs['abs_diff'])}.)",
                "pos" if vcm_u_cs["abs_diff"] >= 0 else "neg",
            ),
            unsafe_allow_html=True,
        )

        st.markdown("")
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("#### Recommended Actions (Opinions / Proposals)")
            st.markdown(
                """
                - **End blanket free delivery immediately:** Restore the ₹25 night fee (+₹25/order margin; cuts break-even from 61.7 → 37.1 orders/store-night).
                - **Continue Bengaluru at ₹25 fee:** Only city **clearly profitable** on a standalone 100%-control counterfactual (**+₹7.64/order; +₹72.6K** over 8w; refund-adj **+₹4.62/order**).
                - **Optimize Mumbai (near break-even):** Standalone 100%-control volume is **36.5 vs 37.1** break-even (**-₹1.11/order; -₹9.1K** baseline, **-₹4.08/order** refund-adj). Tune hub hours/staffing or push +1–2 orders/store-night (or MOV-gated promos) before adding hubs.
                - **Consolidate Hyderabad & Gurugram dark stores** from 4 → 2 night hubs per city (together drive **83.8%** of blended losses) while monitoring delivery SLA (`80.3%` on-time).
                """
            )
        with col_b:
            st.markdown("#### Key Risks & Limitations")
            st.markdown(
                """
                - **Blended vs standalone store cost:** Observed control CM mixes fixed cost over boosted treatment+control volume. The table below scales control volume to 100% of users to remove that distortion.
                - **Refund accounting ambiguity:** `cost_sheet.json` states `0.22*(GMV - discount) + delivery_fee` without explicitly naming refunds; all three bases lead to the same MODIFY decision.
                - **8-week observation window:** Longer-term LTV beyond Week 16 is unobserved, though W16 lift had already faded to -0.03% (p = 0.994).
                - **Rider radius & SLA risk:** Consolidating HYD/GUR hubs may erode the 80.3% on-time rate or lose demand.
                """
            )

        st.markdown("#### Standalone 100%-Control Counterfactual by City (₹25 Fee, No Free-Delivery Subsidy)")
        sc = data["standalone_ctrl"][[
            "city", "est_orders_per_store_night", "breakeven_orders_per_sn_cs",
            "var_cm_cs_per_order", "standalone_cm_cs_per_order", "standalone_cm_adj_per_order",
            "standalone_total_cm_cs",
        ]].copy()
        sc.columns = [
            "City", "Est. Orders/Store-Night (100% Ctrl)", "Break-Even Orders/SN",
            "Var CM Ex-Store (₹)", "Standalone CM/Order Baseline (₹)", "Standalone CM/Order Refund-Adj (₹)",
            "Est. 8w Standalone CM (₹)",
        ]
        st.dataframe(sc.round(2), hide_index=True, width="stretch")


if __name__ == "__main__":
    main()
