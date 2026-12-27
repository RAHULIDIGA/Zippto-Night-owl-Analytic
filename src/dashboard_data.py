"""Shared data-loading & theme helpers for the Zippto Night Owl Streamlit dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
AGG_DIR = PROJECT_ROOT / "data" / "processed" / "aggregates"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"

# Dark Navy / Cyan Business Analytics Theme Palette
PALETTE = {
    "bg": "#0B1220",
    "card": "#111C30",
    "card_border": "#1F304D",
    "text": "#E6EEF8",
    "muted": "#8DA2C0",
    "cyan": "#22D3EE",
    "blue": "#3B82F6",
    "teal": "#14B8A6",
    "amber": "#F59E0B",
    "red": "#F43F5E",
    "green": "#10B981",
    "slate": "#475569",
}


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:,.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:,.2f} L"
    return f"{sign}₹{av:,.{decimals}f}"


def fmt_inr_signed(val: float, decimals: int = 2) -> str:
    sign = "+" if val > 0 else ("-" if val < 0 else "")
    return f"{sign}₹{abs(val):,.{decimals}f}"


@st.cache_data(show_spinner=False)
def load_dashboard_data() -> dict[str, Any]:
    data: dict[str, Any] = {
        "orders_cube": pd.read_csv(AGG_DIR / "orders_cube.csv"),
        "daily_cube": pd.read_csv(AGG_DIR / "daily_cube.csv"),
        "store_nights": pd.read_csv(AGG_DIR / "store_nights_summary.csv"),
        "night_vs_day": pd.read_csv(AGG_DIR / "night_vs_day_summary.csv"),
        "city_night": pd.read_csv(AGG_DIR / "city_night_economics.csv"),
        "store_night_perf": pd.read_csv(AGG_DIR / "store_night_performance.csv"),
        "hourly": pd.read_csv(AGG_DIR / "hourly_economics.csv"),
        "night_freq": pd.read_csv(AGG_DIR / "night_order_frequency_dist.csv"),
        "city_repeat": pd.read_csv(AGG_DIR / "city_night_repeat.csv"),
        "exp_metrics": pd.read_csv(AGG_DIR / "experiment_metrics.csv"),
        "exp_weekly": pd.read_csv(AGG_DIR / "experiment_weekly.csv"),
        "exp_weekly_lift": pd.read_csv(AGG_DIR / "experiment_weekly_lift.csv"),
        "exp_city": pd.read_csv(AGG_DIR / "experiment_by_city.csv"),
        "exp_order_econ": pd.read_csv(AGG_DIR / "exp_night_order_economics.csv"),
        "standalone_ctrl": pd.read_csv(AGG_DIR / "city_standalone_control_counterfactual.csv"),
        "weekly_summary": pd.read_csv(AGG_DIR / "weekly_summary.csv"),
        "answers": pd.read_csv(REPORTS_DIR / "answers.csv"),
        "dq_table": pd.read_csv(REPORTS_DIR / "data_quality_report.csv"),
    }
    with open(REPORTS_DIR / "data_quality_report.json", "r", encoding="utf-8") as f:
        data["dq_json"] = json.load(f)
    with open(REPORTS_DIR / "unit_economics_summary.json", "r", encoding="utf-8") as f:
        data["ue_json"] = json.load(f)
    with open(REPORTS_DIR / "experiment_summary.json", "r", encoding="utf-8") as f:
        data["exp_json"] = json.load(f)
    return data


def read_sql_text(rel_path: str) -> str:
    p = PROJECT_ROOT / rel_path
    return p.read_text(encoding="utf-8") if p.exists() else "-- SQL file not found"


def apply_plotly_theme(fig, height: int = 380):
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(17,28,48,0)",
        plot_bgcolor="rgba(17,28,48,0.55)",
        font=dict(family="Inter, Segoe UI, sans-serif", color=PALETTE["text"], size=12),
        margin=dict(l=40, r=24, t=44, b=40),
        legend=dict(
            bgcolor="rgba(11,18,32,0.55)",
            bordercolor=PALETTE["card_border"],
            borderwidth=1,
            font=dict(size=11),
        ),
        xaxis=dict(gridcolor="rgba(148,163,184,0.12)", zerolinecolor="rgba(148,163,184,0.22)"),
        yaxis=dict(gridcolor="rgba(148,163,184,0.12)", zerolinecolor="rgba(148,163,184,0.22)"),
    )
    return fig
