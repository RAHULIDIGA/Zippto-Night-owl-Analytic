# Build Status Checklist — Zippto Night Owl Analytics

- [x] **Phase 1: Data Discovery** — Extracted and profiled all 9 raw files; created `docs/data_dictionary.md` and `docs/data_relationships.md`.
- [x] **Phase 2: Reproducible Data Cleaning** — Built and executed `src/data_cleaning.py`; generated cleaned Parquet files + `reports/data_quality_report.csv` & `.json` (raw SHA-256 checksums captured).
- [x] **Phase 3: Analytical Data Model (DuckDB)** — Built `data/processed/zippto_analytics.duckdb` + `sql/00_schema_and_views.sql` with verified grain and referential integrity.
- [x] **Phase 4: All 12 Business Questions** — Generated `sql/q01_*.sql`–`sql/q12_*.sql`, `reports/answers.csv`, and `reports/answers.md`.
- [x] **Phase 5: Unit Economics** — Computed full hourly/city/store/week/pricing economics, complete 896 store-night spine, break-even analysis, and 3-way refund sensitivity (`reports/unit_economics_summary.json` + compact non-PII `data/processed/aggregates/`).
- [x] **Phase 6: A/B Experiment Analysis** — Executed SRM check, baseline balance checks, manipulation check, ITT conversion/frequency/CM, purchaser AOV ratio bootstrap, 2,000-iteration user-level bootstrap CIs, novelty-decay OLS trend, and day-order cannibalization check (`reports/experiment_summary.json`).
- [x] **Phase 7: Interactive Streamlit Dashboard** — Built dark navy/cyan `app.py` with all 7 sections, global filters, city→store & week→day drill-downs, revenue-basis toggle, and `.streamlit/config.toml`.
- [x] **Phase 8: Final Report & CFO Memo** — Generated high-res charts in `assets/`, `reports/final_report.md`, `reports/final_report.pdf`, and strictly 1-page `reports/cfo_memo.pdf`.
- [x] **Phase 9: AI Judgment** — Documented in `docs/ai_judgment.md` with real bugs caught & fixed.
- [x] **Phase 10: Automated Validation** — `tests/test_validation.py` executed: **12/12 PASSED**.
- [ ] **Phase 11: GitHub Push & Live Streamlit Cloud Deployment** — Repo structure, `.gitignore`, `requirements.txt`, and exact deployment instructions ready. Remote push & live Streamlit Cloud URL require user's GitHub/Streamlit authentication (not yet deployed).
