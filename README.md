# 🦉 Zippto Night Owl Analytics

**Decision-grade analytics evaluating whether Zippto's midnight-to-4 AM IST grocery delivery program creates profitable customer habits or destroys contribution margin.**

> **CFO Verdict: MODIFY (Do Not Scale As-Is)**
> Night demand is strong (**16.89%** of post-launch orders; **85.72%** repeat rate) and variable-margin positive (**+₹48.71/order** before fixed store cost). However, blanket free delivery and under-utilized Hyderabad/Gurugram hubs push the program to **-₹21.52/order (-₹6.32 L total; -₹24.36/order refund-adjusted)**. By Week 16, free-delivery volume lift decayed from **+36.57% → -0.03%** (`p = 0.994`) while destroying **-₹12.48 per assigned user** in variable margin (excl. sunk fixed store cost; `-₹19.17/user` allocated). **Action:** End blanket free delivery immediately (restoring the ₹25 fee), keep **Bengaluru** (standalone **`+₹7.64/order; +₹72.6K/8w`**), optimize near-break-even **Mumbai** (standalone `36.5 vs 37.1` → **`-₹1.11/order; -₹9.1K/8w`**), and consolidate **Hyderabad & Gurugram** from 4 → 2 night-enabled hubs per city.

![Night CM per Order by City & Pricing](assets/chart_city_pricing_cm.png)

---

## Project Architecture

```text
zippto-night-owl-analytics/
├── app.py                              # Interactive Streamlit dashboard (7 pages, dark navy/cyan theme)
├── .streamlit/config.toml              # Dark navy/cyan Streamlit theme config
├── src/
│   ├── profile_raw.py                  # Deep forensic profiling of raw CSV/JSON inputs
│   ├── data_cleaning.py                # Reproducible Phase 2 cleaning pipeline -> data/processed/
│   ├── build_duckdb.py                 # Phase 3 DuckDB database & analytical SQL views
│   ├── business_questions.py           # Phase 4 runner for all 12 SQL questions
│   ├── unit_economics.py               # Phase 5 unit economics + compact dashboard aggregate cubes
│   ├── experiment_analysis.py          # Phase 6 ITT A/B test, bootstrap CIs & novelty decay
│   ├── dashboard_data.py               # Shared Streamlit data loader & Plotly theme helpers
│   ├── generate_charts_and_reports.py  # Generates assets/*.png, final_report.pdf & 1-page cfo_memo.pdf
│   └── run_pipeline.py                 # One-command end-to-end pipeline orchestrator
├── sql/
│   ├── 00_schema_and_views.sql         # Documented DuckDB analytical DDL & views
│   └── q01_*.sql … q12_*.sql           # One standalone SQL file per business question
├── data/
│   ├── raw/                            # Untouched source files (gitignored for public repo safety)
│   └── processed/
│       └── aggregates/                 # Compact, non-PII summary CSVs powering Streamlit Cloud
├── reports/
│   ├── answers.csv / answers.md        # All 12 verified business question answers + SQL
│   ├── data_quality_report.csv / .json # Full cleaning log + SHA-256 raw checksums
│   ├── unit_economics_summary.json     # Reconciled P&L, break-even & 3-way refund sensitivity
│   ├── experiment_summary.json         # Full A/B statistics, SRM, balance checks & CIs
│   ├── final_report.md / .pdf          # Submission-ready multi-page analytics report
│   └── cfo_memo.pdf                    # Strictly one-page executive CFO decision memo
├── docs/
│   ├── data_dictionary.md              # Schema & metric definitions
│   ├── data_relationships.md           # ERD & fan-out prevention rules
│   ├── ai_judgment.md                  # AI usage, verification & real bugs caught
│   └── build_status.md                 # Build checklist
├── tests/
│   └── test_validation.py              # 12 automated pytest data/SQL/stat integrity checks
├── assets/                             # High-resolution report charts (PNG)
├── requirements.txt
└── .gitignore
```

## Quick Start (Local)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional, if raw dataset placed in data/raw/) Rebuild entire DuckDB pipeline
python src/run_pipeline.py
python src/generate_charts_and_reports.py

# 3. Run automated validation suite (12/12 checks)
pytest -v tests/test_validation.py

# 4. Launch interactive Streamlit dashboard
streamlit run app.py
```

## Key Methodology & Assumptions
- **Night definition:** Orders placed `00:00` inclusive to `04:00` exclusive in **`Asia/Kolkata` (IST)**.
- **Since launch:** Orders placed on or after **`2026-09-28 00:00:00 IST`** (Weeks 9–16 of 16-week span `2026-08-03` – `2026-11-22`).
- **Refund attribution:** All `10,005` `REFUNDED` rows carry `-R` ID suffix and timestamp exactly `+360 min` after the original order. Stripping `-R` links refunds back to the original delivered order's date/hour/city/night flag (`4,303` would otherwise be misattributed across the night/day boundary!).
- **Net revenue & refund sensitivity:** `cost_sheet.json` states `0.22 × (GMV − discount) + delivery_fee` without explicitly naming refunds. Every key economic output is presented under **3 bases**: (1) Cost Sheet Baseline, (2) Refund-Adjusted Margin (`0.22 × (GMV − discount − refund) + delivery_fee`), and (3) Full Refund Absorbed.
- **Zero-order store-nights:** Complete Cartesian spine of `16 night-enabled stores × 56 post-launch nights = 896 store-nights` (`₹20,60,800` total fixed cost at `₹2,300/store/night`). Zero-order store-nights in the observed period = `0`, and the spine architecture guarantees they would never be dropped.
- **Experiment denominator:** Strict Intent-to-Treat (`ITT`) across all `42,000` assigned users (`21,098` `free_delivery`, `20,902` `control`), with 2,000-iteration user-level bootstrap 95% CIs to handle repeated orders clustered within users.

## Privacy & Redistribution Notes
- The dataset contains **zero personal customer information** (no names, emails, phones, or addresses — synthetic IDs only).
- Raw CSVs (`data/raw/`), customer-level Parquet files, and the DuckDB file are excluded via `.gitignore`.
- Only compact, pre-aggregated, non-PII summary tables in `data/processed/aggregates/` are included so Streamlit Cloud runs fast without exposing row-level data.

## GitHub Publication & Streamlit Community Cloud Deployment
> **Status:** Complete and deployment-ready locally. **Not yet pushed to GitHub or live on Streamlit Cloud** (requires your GitHub account authentication).

```bash
cd zippto-night-owl-analytics
git init
git add .
git commit -m "Initial commit: Zippto Night Owl Analytics submission"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/zippto-night-owl-analytics.git
git push -u origin main
```
Then deploy on [Streamlit Community Cloud](https://share.streamlit.io/):
1. Sign in with GitHub → **New app**.
2. Select repository `<YOUR_USERNAME>/zippto-night-owl-analytics`, branch `main`, main file path **`app.py`**.
3. Click **Deploy** — the app reads `data/processed/aggregates/*.csv` directly and loads in < 1 second.

## 20-Minute Walkthrough Script
1. **0:00–2:00 — Business Framing:** State the CFO question (profit vs habit formation) and the 3 headline facts (16.89% share, 85.72% repeat, -₹21.52/order baseline).
2. **2:00–5:00 — Data Forensics & Cleaning:** Open Dashboard Page 2 (`Data Quality`). Highlight the three real-world traps caught: `1,133` exact vs **`3,702`** total duplicates (cross-system UTC/IST & city aliases), **`102,224`** UTC rows (`legacy_pos`), and **`+360 min`** refund timestamp lag (`4,303` cross night/day!).
3. **5:00–8:00 — Analytical Model & All 12 Questions:** Show `docs/data_relationships.md`, `sql/00_schema_and_views.sql`, and Dashboard Page 6 (`Business Questions`). Explain fan-out prevention (pre-aggregating refunds by `base_order_id` and full `896` store-night spine).
4. **8:00–12:00 — Unit Economics Deep-Dive:** Open Page 3 (`Night vs Day Economics`). Walk the night waterfall (`+₹102`–`₹114` net rev − `₹58` rider − `₹7` packaging − `₹70.2` store fixed = `-₹21.52/order`), show the **47.2 orders/store-night** break-even vs **32.8 actual**, and toggle Refund-Adjusted Margin sensitivity. Drill down Bengaluru vs Hyderabad.
5. **12:00–16:00 — A/B Experiment & Novelty Decay:** Open Page 5 (`Experiment Results`). Confirm clean randomization (SRM `p = 0.339`), point out the **headline trap** (+14.86% orders/user looks exciting, *until* you see conversion isn't sig. `p = 0.377`, lift fades **`+36.6% → -0.03%` by W16**, and profit drops **`-₹19.17/user`**).
6. **16:00–18:30 — CFO Recommendation:** Open Page 7 (`CFO Decision`) and `reports/cfo_memo.pdf`. Walk through the standalone 100%-control table (**Bengaluru `+₹7.64/order` profitable**, **Mumbai `-₹1.11/order` near break-even**, **HYD/GUR `-₹43` to `-₹46/order`**).
7. **18:30–20:00 — Verification, AI Judgment & Q&A:** Highlight `tests/test_validation.py` (**15/15 passing**), `tests/independent_audit.py` (independent raw Pandas/SciPy audit), and `docs/ai_judgment.md` (real audit fixes: variable vs allocated CM, standalone vs blended counterfactual, dynamic Q10 SQL).
