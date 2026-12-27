# Zippto Night Owl Analytics — Final Report

**Date:** 27 December 2026 | **Dataset:** Zippto Night Owl v1.1 (India AI Open Round 2) | **Author:** Data Analytics & Strategy

## 1. Executive Summary
Zippto launched **Night Owl** (00:00–04:00 IST grocery delivery) on **28 September 2026 (Week 9)** across 16 night-enabled dark stores (4 each in Bengaluru, Mumbai, Gurugram, Hyderabad), paired with a 42,000-user randomized **free-delivery experiment**.

- **Verdict: MODIFY Night Owl — do not scale the current configuration and do not shut it down entirely.**
- **Demand is real:** Night accounts for **16.89%** (`29,343 / 173,726`) of post-launch delivered orders with an **85.72%** repeat rate (`7,687 / 8,968` night customers placing 2+ orders).
- **Overall night unit economics destroy margin today:** **-Rs. 21.52/order** (**-Rs. 6,31,513** total over 8 weeks) on the `cost_sheet.json` baseline, and **-Rs. 24.36/order** (**-Rs. 7,14,893**) when deducting lost 22% margin on refunded GMV — compared to **+Rs. 97.17/order** for daytime orders.
- **Root cause:** Not variable economics (night orders earn **+Rs. 48.71/order** before fixed store cost), but **blanket free delivery** plus **under-utilized stores in Hyderabad & Gurugram**.
- **Experiment proves free delivery is unprofitable and transient:** While overall night orders/assigned user rose **+14.85%** (`0.7467` vs `0.6501`, Welch `p = 1.66e-10`; exact `+14.8550%`), new-user conversion barely moved (**+1.67%**, `p = 0.377`), weekly lift decayed at **-4.26 pp/week** (`p = 0.0022`) reaching **-0.03% in Week 16** (`p = 0.994`), and **variable contribution margin** (excl. sunk fixed store cost) fell by **-Rs. 12.48 per assigned user** (`+Rs. 27.82` vs `+Rs. 40.30`, Welch `p = 5.50e-48`). *(Allocated CM diff incl. sunk fixed store cost is `-Rs. 19.17/user`.)*

## 2. Business Problem & Scope
Determine whether Zippto's midnight-to-4 AM grocery delivery program creates profitable customer habits or destroys contribution margin, evaluate the randomized free-delivery experiment, and deliver a defensible CFO recommendation.

- **Timeframe:** 16 weeks (`2026-08-03` to `2026-11-22` IST; refund records extend +6h to `2026-11-23`). Pre-launch = Weeks 1–8; Post-launch = Weeks 9–16 (`>= 2026-09-28 00:00:00 IST`).
- **Night Definition:** Orders placed `00:00` inclusive to `04:00` exclusive in `Asia/Kolkata` (IST).

## 3. Dataset Description & Reproducible Cleaning Log
Raw files in `data/raw/` were preserved untouched (SHA-256 checksums recorded in `reports/data_quality_report.json`). No personal customer PII exists in the dataset; all IDs are synthetic.

| Stage | Count | Detail |
|---|---|---|
| Raw `orders.csv` rows | `340,249` | `102,224` UTC (`legacy_pos`) + `238,025` IST (`app`) |
| Duplicate rows removed | `-3,702` | `1,133` exact full-row + `2,569` hidden cross-system UTC/IST or city-variant duplicates |
| QA test rows removed (after dedup) | `-900` | `is_test = True`, 100% matched to `C_TEST_QA` |
| Unique non-test rows remaining | `335,647` | `316,981` DELIVERED, `10,005` REFUNDED, `8,661` CANCELLED |
| City spellings normalized | `102,359` | 13 raw variants → 4 canonical cities (0 store mismatches) |
| Refund linkage (`-R` stripped) | `10,005` | All logged +360 min after original order (`4,303` cross night/day; `33` cross launch) |

## 4. Analytical Data Model (DuckDB)
Built reproducibly by `src/build_duckdb.py` (`sql/00_schema_and_views.sql`):
- `v_delivered_orders`: strictly 1 row per unique non-test `order_id` (`316,981` rows), refunds pre-aggregated by `base_order_id`.
- `v_order_economics`: adds hourly rider cost (`cost_rider_by_hour.csv`), packaging (`Rs. 7`), allocated night store cost (`Rs. 2,300/store/night`), and 3-way revenue/contribution calculations.
- `v_store_nights`: full Cartesian spine of `16 × 56 = 896` store-nights (`Rs. 20,60,800` total; `0` zero-order store-nights in observed window, but architecture guarantees zero-order costs are never dropped).
- `v_customer_metrics`: all `42,000` assigned users for intent-to-treat experiment evaluation.

## 5. Answers to All 12 Business Questions
| # | Question | Verified Result | SQL File |
|---|---|---|---|
| Q1 | How many delivered orders are there after cleaning (all 16 weeks)? | 316,981 delivered orders | `sql/q01_delivered_orders_all_16_weeks.sql` |
| Q2 | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | #1 Bengaluru: INR 32,123,771.74 | #2 Mumbai: INR 29,164,027.49 | #3 Gurugram: INR 17,017,372.66 | #4 Hyderabad: INR 16,815,852.52 | `sql/q02_net_gmv_by_city_since_launch.sql` |
| Q3 | What share of orders since launch are night orders (%)? | 16.89% (29,343 / 173,726) | `sql/q03_night_order_share_since_launch.sql` |
| Q4 | What is the average order value (GMV) of night orders and of day orders since launch? | Night: INR 475.08 (net GMV/order: INR 462.16) | Day: INR 575.30 (net GMV/order: INR 564.89) | `sql/q04_aov_night_vs_day_since_launch.sql` |
| Q5 | What is the on-time % (delivered within the promised minutes) for night and for day orders since launch? | Night: 80.31% | Day: 66.58% | `sql/q05_on_time_pct_night_vs_day.sql` |
| Q6 | What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | Night: INR -21.52 (refund-adj: INR -24.36) | Day: INR +97.17 (refund-adj: INR +94.88) | `sql/q06_contribution_margin_night_vs_day.sql` |
| Q7 | Which city has the most negative contribution margin per night order? | Hyderabad (INR -52.14/night order; refund-adj: INR -54.67) | `sql/q07_worst_city_night_cm.sql` |
| Q8 | What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more? | 85.72% (7,687 / 8,968 night customers) | `sql/q08_night_repeat_rate.sql` |
| Q9 | What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch? | Night: 2.72% | Day: 1.81% | `sql/q09_refund_rate_night_vs_day.sql` |
| Q10 | How many duplicate order rows did you remove? | 3,702 duplicate rows removed (1,133 exact + 2,569 hidden UTC/IST or city-variant) | `sql/q10_duplicate_order_rows_removed.sql` |
| Q11 | How many raw rows have timestamps stamped in UTC? | 102,224 raw rows stamped in UTC | `sql/q11_raw_utc_timestamp_rows.sql` |
| Q12 | Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift? | free_delivery: 0.7467 | control: 0.6501 | Lift: +14.85% | `sql/q12_experiment_night_orders_per_assigned_user.sql` |

Full SQL queries and detailed result tables are in [`reports/answers.md`](answers.md) and [`reports/answers.csv`](answers.csv).

## 6. Unit Economics Analysis & Sensitivity
### Night vs Day (Post-Launch W9–W16)
| Metric | Night (00–04 IST) | Day (04–24 IST) |
|---|---|---|
| Delivered Orders | `29,343` | `144,383` |
| Gross GMV | `Rs. 13,940,154.26` | `Rs. 83,063,651.18` |
| Refund Rate (GMV %) | `2.72%` | `1.81%` |
| On-Time Delivery % (`<= promised`) | `80.31%` | `66.58%` |
| Var CM Ex-Store (cost_sheet) | `Rs. +48.71/order` | `Rs. +97.17/order` |
| CM / Order (cost_sheet baseline) | **`Rs. -21.52`** | **`Rs. +97.17`** |
| CM / Order (refund-adjusted margin) | `Rs. -24.36` | `Rs. +94.88` |
| CM / Order (full refund absorbed) | `Rs. -34.44` | `Rs. +86.76` |
| Total Contribution (8 weeks, baseline) | **`Rs. -631,513.43`** | **`Rs. +14,030,313.76`** |

### City Breakdown (Night, Post-Launch)
| City | Night Orders | Orders/Store-Night | Var CM Ex-Store | CM/Order (Baseline) | CM/Order (Refund-Adj) | Total CM (Baseline) |
|---|---|---|---|---|---|---|
| Hyderabad | 5,061 | 22.59 | Rs. +49.65 | Rs. -52.14 | Rs. -54.67 | Rs. -263,896 |
| Gurugram | 5,239 | 23.39 | Rs. +47.68 | Rs. -50.65 | Rs. -53.49 | Rs. -265,380 |
| Mumbai | 8,973 | 40.06 | Rs. +48.01 | Rs. -9.41 | Rs. -12.34 | Rs. -84,422 |
| Bengaluru | 10,070 | 44.96 | Rs. +49.39 | Rs. -1.77 | Rs. -4.69 | Rs. -17,816 |

### Store-Night Cost Reconciliation
- Spine total (`16 stores × 56 nights × Rs. 2,300`): **`Rs. 2,060,800.00`**
- Allocated across orders: **`Rs. 2,060,800.00`**
- Zero-order store-nights: **`0`** (`Rs. 0.00`)
- Reconciliation difference: **`Rs. 0.000000`**

## 7. A/B Experiment: Free Delivery vs Control
- **Assignment integrity:** `21,098` `free_delivery` vs `20,902` `control` (`42,000` unique assigned users). SRM χ² `p = 0.3389` (PASS).
- **Baseline balance:** City `p = 0.4925`, pre-launch orders/user `p = 0.8257`, pre-launch GMV/user `p = 0.5337`. (Minor imbalance in signup tenure `p = 0.0088`, ~3 days difference on 200-day mean — noted as limitation.)
- **Manipulation check:** 100% of `free_delivery` night orders paid `Rs. 0` delivery fee; 100% of `control` night orders paid `Rs. 25`.
- **Key results (ITT, 2,000-iteration user-level bootstrap 95% CIs):**
  - **Night conversion:** `21.53%` vs `21.18%` (`+1.67%`, z-test `p = 0.3773` — **not statistically significant**).
  - **Night orders / assigned user:** `0.7467` vs `0.6501` (**`+14.85%` lift**, 95% CI `[+0.0664, +0.1276]`, Welch `p = 1.661e-10`).
  - **Night AOV (purchasers, ratio bootstrap):** `Rs. 475.54` vs `Rs. 474.54` (`Rs. +0.99`, `p = 0.729` — no basket lift).
  - **Night Var CM / assigned user (PRIMARY, excl. sunk fixed store cost):** `+Rs. 27.82` vs `+Rs. 40.30` (**`-Rs. 12.48/user`**, Welch `p = 5.50e-48`). *(Allocated CM incl. fixed store cost: `Rs. -24.58` vs `Rs. -5.41`, diff `Rs. -19.17/user`, `p = 4.881e-174`.)*
  - **Day orders / assigned user (cannibalization check):** `3.4539` vs `3.4213` (`+0.0326`, Welch `p = 0.2752` — no significant cannibalization).
  - **Novelty decay:** Weekly relative lift slopes downward at **`-4.26 pp/week`** (`p = 0.0022`), fading from `+36.57%` in W9 to **`-0.03%` in W16**.

## 8. Limitations, AI Judgment & Verification
- **Refund accounting ambiguity:** `cost_sheet.json` does not explicitly state whether gross margin is deducted on refunded orders; all three bases yield the same CFO conclusion.
- **Short observation window:** Only 8 post-launch weeks; long-term LTV beyond Week 16 is unobserved.
- **AI usage & real bugs caught:** Documented in [`docs/ai_judgment.md`](../docs/ai_judgment.md), including three real bugs caught and fixed during execution (cross-system duplicate deduplication, `exact_full_row_duplicates` ordering bug, and DuckDB `TIMESTAMP WITH TIME ZONE` auto-typing in Q11).
- **Automated validation:** `15/15` pytest checks in `tests/test_validation.py` + independent from-scratch audit (`tests/independent_audit.py`) PASS.

## 9. Final Recommendation & Dashboard Access
**Recommendation: MODIFY.** Retire blanket free delivery immediately, keep Bengaluru at Rs. 25 fee (standalone +Rs. 7.64/order; +Rs. 72.6K/8w), optimize near-break-even Mumbai (standalone 36.5 vs 37.1 orders/SN; -Rs. 1.11/order), consolidate Hyderabad & Gurugram dark stores from 4 to 2 night hubs per city, and address the elevated night refund rate (2.72% vs 1.81% day).

- Run dashboard locally: `streamlit run app.py`
