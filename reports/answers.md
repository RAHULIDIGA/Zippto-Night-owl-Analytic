# Zippto Night Owl — Answers to All 12 Business Questions

> **Global Definitions (from `questions.md`):**
> - **Night** = order placed between `00:00` inclusive and `04:00` exclusive **IST** (`Asia/Kolkata`).
> - **Since launch** = order placed on or after **28 September 2026, 00:00:00 IST** (Weeks 9–16).
> - **Cleaned dataset** = unique, non-test `DELIVERED` orders (`316,981` total; `173,726` since launch); city names standardized; refunds linked via `base_order_id` (`-R` stripped).
> - **Unit economics** = `cost_sheet.json` (`22% * (GMV - discount) + delivery_fee` minus `rider_cost`, `INR 7` packaging, and `INR 2,300/store/night` across all `896` store-nights), alongside refund-adjusted margin sensitivity.

## Q1: How many delivered orders are there after cleaning (all 16 weeks)?
**Result:** 316,981 delivered orders

- **Definition:** Count of unique non-test orders with status = 'DELIVERED' after deduplicating on (order_id, status), normalizing city spellings, and converting timestamps to Asia/Kolkata across all 16 weeks (2026-08-03 to 2026-11-22 IST).
- **SQL File:** [`sql/q01_delivered_orders_all_16_weeks.sql`](../sql/q01_delivered_orders_all_16_weeks.sql)
- **Validation Notes:** Unique order_id=316,981; date span 2026-08-03 00:00:00 to 2026-11-22 00:00:00 IST.

```sql
-- Q1: Total delivered orders after cleaning across all 16 weeks
SELECT
    COUNT(*) AS delivered_orders,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    MIN(order_date_ist) AS min_date_ist,
    MAX(order_date_ist) AS max_date_ist
FROM v_delivered_orders;
```

Result table:

| delivered_orders | unique_order_ids | min_date_ist | max_date_ist |
| --- | --- | --- | --- |
| 316981 | 316981 | 2026-08-03 00:00:00 | 2026-11-22 00:00:00 |

---

## Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
**Result:** #1 Bengaluru: INR 32,123,771.74 | #2 Mumbai: INR 29,164,027.49 | #3 Gurugram: INR 17,017,372.66 | #4 Hyderabad: INR 16,815,852.52

- **Definition:** Sum of GMV minus linked refund amounts (refunds attributed to original delivered order via base_order_id) for delivered orders placed on or after 2026-09-28 00:00:00 IST, ranked descending by city.
- **SQL File:** [`sql/q02_net_gmv_by_city_since_launch.sql`](../sql/q02_net_gmv_by_city_since_launch.sql)
- **Validation Notes:** Net GMV = Gross GMV minus linked refunds attributed to original order date/city.

```sql
-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM v_delivered_orders
WHERE since_launch
GROUP BY city
ORDER BY city_rank;
```

Result table:

| city_rank | city | delivered_orders | gross_gmv_inr | refunded_gmv_inr | net_gmv_inr |
| --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | 58749 | 32768928.7 | 645156.96 | 32123771.74 |
| 2 | Mumbai | 53326 | 29750190.0 | 586162.51 | 29164027.49 |
| 3 | Gurugram | 31009 | 17351666.92 | 334294.26 | 17017372.66 |
| 4 | Hyderabad | 30642 | 17133019.82 | 317167.3 | 16815852.52 |

---

## Q3: What share of orders since launch are night orders (%)?
**Result:** 16.89% (29,343 / 173,726)

- **Definition:** Delivered orders placed 00:00 inclusive to 04:00 exclusive IST divided by all delivered orders placed on or after 2026-09-28 00:00:00 IST, expressed as a percentage.
- **SQL File:** [`sql/q03_night_order_share_since_launch.sql`](../sql/q03_night_order_share_since_launch.sql)
- **Validation Notes:** Exact: 16.8904%. Pre-launch night orders = 0.

```sql
-- Q3: Night orders as a percentage of delivered orders since launch
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM v_delivered_orders
WHERE since_launch;
```

Result table:

| night_orders | total_orders_since_launch | night_share_pct |
| --- | --- | --- |
| 29343.0 | 173726 | 16.8904 |

---

## Q4: What is the average order value (GMV) of night orders and of day orders since launch?
**Result:** Night: INR 475.08 (net GMV/order: INR 462.16) | Day: INR 575.30 (net GMV/order: INR 564.89)

- **Definition:** Mean gross GMV per delivered order (SUM(gmv) / COUNT(delivered orders)) for night (00:00-04:00 IST) versus day (04:00-24:00 IST) since 2026-09-28 00:00:00 IST. Net GMV AOV also shown for reference.
- **SQL File:** [`sql/q04_aov_night_vs_day_since_launch.sql`](../sql/q04_aov_night_vs_day_since_launch.sql)
- **Validation Notes:** Mean gross GMV per delivered order since 2026-09-28.

```sql
-- Q4: Night vs day average GMV (AOV) per delivered order since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS avg_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr,
    ROUND(AVG(discount), 2) AS avg_discount_inr,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee_inr
FROM v_delivered_orders
WHERE since_launch
GROUP BY day_part
ORDER BY day_part DESC;
```

Result table:

| day_part | delivered_orders | avg_gmv_inr | avg_net_gmv_inr | avg_discount_inr | avg_delivery_fee_inr |
| --- | --- | --- | --- | --- | --- |
| Night | 29343 | 475.08 | 462.16 | 10.84 | 11.58 |
| Day | 144383 | 575.3 | 564.89 | 11.73 | 15.0 |

---

## Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
**Result:** Night: 80.31% | Day: 66.58%

- **Definition:** Percentage of delivered orders since 2026-09-28 00:00:00 IST where delivered_minutes <= promised_minutes ('within the promised minutes'). Strict '<' also provided as a sensitivity note.
- **SQL File:** [`sql/q05_on_time_pct_night_vs_day.sql`](../sql/q05_on_time_pct_night_vs_day.sql)
- **Validation Notes:** Uses delivered_minutes <= promised_minutes. Sensitivity: Night strict '<': 71.66% (avg 12.51m vs 15.00m promised) | Day strict '<': 55.62% (avg 9.12m vs 10.00m promised)

```sql
-- Q5: On-time delivery percentage for night vs day since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_lte_count,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct_lte,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes < promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct_strict_lt,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes
FROM v_delivered_orders
WHERE since_launch
GROUP BY day_part
ORDER BY day_part DESC;
```

Result table:

| day_part | delivered_orders | on_time_lte_count | on_time_pct_lte | on_time_pct_strict_lt | avg_delivered_minutes | avg_promised_minutes |
| --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 23566.0 | 80.3122 | 71.6593 | 12.51 | 15.0 |
| Day | 144383 | 96136.0 | 66.584 | 55.625 | 9.12 | 10.0 |

---

## Q6: What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?
**Result:** Night: INR -21.52 (refund-adj: INR -24.36) | Day: INR +97.17 (refund-adj: INR +94.88)

- **Definition:** Per cost_sheet.json: Net revenue = 0.22*(GMV - discount) + delivery_fee; Contribution = Net revenue - rider_cost - packaging_cost - allocated_night_store_cost (using complete 16x56=896 store-night spine). Both exact cost_sheet baseline AND refund-adjusted margin sensitivity (0.22*(GMV - discount - refund) + delivery_fee) are reported.
- **SQL File:** [`sql/q06_contribution_margin_night_vs_day.sql`](../sql/q06_contribution_margin_night_vs_day.sql)
- **Validation Notes:** Zero-order store-nights=0. Full-refund sensitivity: Night: INR -34.44 | Day: INR +86.76

```sql
-- Q6: Contribution margin per order for night vs day since launch (incl. zero-order store-nights)
WITH store_night_totals AS (
    SELECT
        SUM(store_night_cost_inr) AS total_store_night_cost,
        SUM(CASE WHEN is_zero_order_night THEN store_night_cost_inr ELSE 0.0 END) AS zero_order_store_cost,
        SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM v_store_nights
),
by_part AS (
    SELECT
        day_part,
        COUNT(*) AS delivered_orders,
        SUM(net_revenue_cost_sheet) AS total_net_rev_cs,
        SUM(net_revenue_refund_adj_margin) AS total_net_rev_adj,
        SUM(net_revenue_full_refund) AS total_net_rev_full_ref,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(night_store_cost_allocated) AS total_alloc_store_cost
    FROM v_order_economics
    WHERE since_launch
    GROUP BY day_part
)
SELECT
    b.day_part,
    b.delivered_orders,
    ROUND(b.total_net_rev_cs / b.delivered_orders, 2) AS net_rev_per_order_cs,
    ROUND(b.total_net_rev_adj / b.delivered_orders, 2) AS net_rev_per_order_refund_adj,
    ROUND(b.total_rider_cost / b.delivered_orders, 2) AS rider_cost_per_order,
    ROUND(b.total_packaging_cost / b.delivered_orders, 2) AS packaging_cost_per_order,
    ROUND((CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END) / b.delivered_orders, 2) AS night_store_cost_per_order,
    ROUND((b.total_net_rev_cs - b.total_rider_cost - b.total_packaging_cost - (CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END)) / b.delivered_orders, 2) AS cm_per_order_cost_sheet,
    ROUND((b.total_net_rev_adj - b.total_rider_cost - b.total_packaging_cost - (CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END)) / b.delivered_orders, 2) AS cm_per_order_refund_adj,
    ROUND((b.total_net_rev_full_ref - b.total_rider_cost - b.total_packaging_cost - (CASE WHEN b.day_part = 'Night' THEN s.total_store_night_cost ELSE 0.0 END)) / b.delivered_orders, 2) AS cm_per_order_full_refund,
    s.zero_order_store_nights
FROM by_part b
CROSS JOIN store_night_totals s
ORDER BY b.day_part DESC;
```

Result table:

| day_part | delivered_orders | net_rev_per_order_cs | net_rev_per_order_refund_adj | rider_cost_per_order | packaging_cost_per_order | night_store_cost_per_order | cm_per_order_cost_sheet | cm_per_order_refund_adj | cm_per_order_full_refund | zero_order_store_nights |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 113.71 | 110.87 | 58.0 | 7.0 | 70.23 | -21.52 | -24.36 | -34.44 | 0.0 |
| Day | 144383 | 138.99 | 136.69 | 34.81 | 7.0 | 0.0 | 97.17 | 94.88 | 86.76 | 0.0 |

---

## Q7: Which city has the most negative contribution margin per night order?
**Result:** Hyderabad (INR -52.14/night order; refund-adj: INR -54.67)

- **Definition:** Contribution margin per delivered night order (00:00-04:00 IST, since launch 2026-09-28) by city, including full city store-night fixed costs (4 night-enabled stores x 56 nights x INR 2,300 = INR 5,15,200 per city). Ranked ascending (most negative first).
- **SQL File:** [`sql/q07_worst_city_night_cm.sql`](../sql/q07_worst_city_night_cm.sql)
- **Validation Notes:** All cities (cost_sheet baseline): Hyderabad (INR -52.14), Gurugram (INR -50.65), Mumbai (INR -9.41), Bengaluru (INR -1.77)

```sql
-- Q7: City contribution margin per night order since launch (most negative first)
WITH city_store_nights AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(store_night_cost_inr) AS total_store_night_cost
    FROM v_store_nights
    GROUP BY city
),
city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(refund_amount) AS refund_amount,
        SUM(net_revenue_cost_sheet) AS net_rev_cs,
        SUM(net_revenue_refund_adj_margin) AS net_rev_adj,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM v_order_economics
    WHERE since_launch AND is_night
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    s.store_nights,
    ROUND(o.gmv / o.night_orders, 2) AS aov_gmv,
    ROUND(s.total_store_night_cost / o.night_orders, 2) AS store_cost_per_order,
    ROUND((o.net_rev_cs - o.rider_cost - o.packaging_cost - s.total_store_night_cost) / o.night_orders, 2) AS cm_per_order_cost_sheet,
    ROUND((o.net_rev_adj - o.rider_cost - o.packaging_cost - s.total_store_night_cost) / o.night_orders, 2) AS cm_per_order_refund_adj,
    ROUND(o.net_rev_cs - o.rider_cost - o.packaging_cost - s.total_store_night_cost, 2) AS total_cm_cost_sheet
FROM city_orders o
JOIN city_store_nights s ON o.city = s.city
ORDER BY cm_per_order_cost_sheet ASC;
```

Result table:

| city | night_orders | store_nights | aov_gmv | store_cost_per_order | cm_per_order_cost_sheet | cm_per_order_refund_adj | total_cm_cost_sheet |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Hyderabad | 5061 | 224 | 478.21 | 101.8 | -52.14 | -54.67 | -263896.17 |
| Gurugram | 5239 | 224 | 471.39 | 98.34 | -50.65 | -53.49 | -265379.95 |
| Mumbai | 8973 | 224 | 472.94 | 57.42 | -9.41 | -12.34 | -84421.58 |
| Bengaluru | 10070 | 224 | 477.32 | 51.16 | -1.77 | -4.69 | -17815.72 |

---

## Q8: What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
**Result:** 85.72% (7,687 / 8,968 night customers)

- **Definition:** Count of unique customers with >= 2 delivered night orders (00:00-04:00 IST) since 2026-09-28 divided by unique customers with >= 1 delivered night order in the same period, expressed as a percentage.
- **SQL File:** [`sql/q08_night_repeat_rate.sql`](../sql/q08_night_repeat_rate.sql)
- **Validation Notes:** Exact: 85.7159%. Avg night orders per night customer = 3.27.

```sql
-- Q8: Night repeat rate since launch (>=2 night orders among >=1 night order customers)
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM v_delivered_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers_1plus,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS night_customers_2plus,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 4) AS avg_night_orders_per_night_customer
FROM cust_night;
```

Result table:

| night_customers_1plus | night_customers_2plus | night_repeat_rate_pct | avg_night_orders_per_night_customer |
| --- | --- | --- | --- |
| 8968 | 7687.0 | 85.7159 | 3.272 |

---

## Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
**Result:** Night: 2.72% | Day: 1.81%

- **Definition:** Sum of refunded GMV (linked via base_order_id to original delivered order) divided by sum of gross GMV of delivered orders since 2026-09-28 00:00:00 IST, expressed as a percentage, for night vs day.
- **SQL File:** [`sql/q09_refund_rate_night_vs_day.sql`](../sql/q09_refund_rate_night_vs_day.sql)
- **Validation Notes:** Refunds linked to original order via base_order_id. Night refunded order share: 4.62% (INR 378,998.28 / INR 13,940,154.26) | Day refunded order share: 2.99% (INR 1,503,782.75 / INR 83,063,651.18)

```sql
-- Q9: Refund rate (refunded GMV / GMV) for night vs day since launch
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_order_count,
    ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 4) AS refunded_order_share_pct,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 4) AS refund_rate_gmv_pct
FROM v_delivered_orders
WHERE since_launch
GROUP BY day_part
ORDER BY day_part DESC;
```

Result table:

| day_part | delivered_orders | refunded_order_count | refunded_order_share_pct | refunded_gmv_inr | gross_gmv_inr | refund_rate_gmv_pct |
| --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 1357.0 | 4.6246 | 378998.28 | 13940154.26 | 2.7188 |
| Day | 144383 | 4320.0 | 2.992 | 1503782.75 | 83063651.18 | 1.8104 |

---

## Q10: How many duplicate order rows did you remove?
**Result:** 3,702 duplicate rows removed (1,133 exact + 2,569 hidden UTC/IST or city-variant)

- **Definition:** Genuine duplicate rows sharing identical (order_id, status) and identical business attributes after normalizing timestamps to Asia/Kolkata and city spellings, computed dynamically from raw orders.csv. Distinguishes exact full-row duplicates (1,133) from hidden cross-system/city-variant duplicates (2,569). Total = 3,702 (3,685 non-test + 17 test).
- **SQL File:** [`sql/q10_duplicate_order_rows_removed.sql`](../sql/q10_duplicate_order_rows_removed.sql)
- **Validation Notes:** Computed dynamically from raw orders.csv: non-test=3,685, test=17. Additionally removed 900 QA test rows after dedup.

```sql
-- Q10: Dynamically compute exact & genuine duplicate order rows directly from raw orders.csv
WITH raw_src AS (
    SELECT *
    FROM read_csv_auto('data/raw/orders.csv', types={'created_at': 'VARCHAR'}, ignore_errors=false)
),
normalized AS (
    SELECT
        *,
        CASE
            WHEN lower(trim(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
            WHEN lower(trim(city)) IN ('mumbai', 'bombay', 'mum') THEN 'Mumbai'
            WHEN lower(trim(city)) IN ('gurugram', 'gurgaon', 'ggn') THEN 'Gurugram'
            WHEN lower(trim(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
            ELSE city
        END AS city_norm,
        CASE
            WHEN source_system = 'legacy_pos'
            THEN CAST(strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE AS TIMESTAMP)
            ELSE CAST(strptime(created_at, '%Y-%m-%d %H:%M:%S') AS TIMESTAMP)
        END AS created_at_ist
    FROM raw_src
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, customer_id, store_id, rider_id, city,
                         created_at, source_system, status, gmv, discount,
                         delivery_fee, COALESCE(promo_code, '__NULL__'),
                         promised_minutes, COALESCE(CAST(delivered_minutes AS VARCHAR), '__NULL__'),
                         is_test
        ) AS rn_exact,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, status
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_ist
        ) AS rn_order_status
    FROM normalized
)
SELECT
    COUNT(*) AS raw_orders_rows,
    SUM(CASE WHEN rn_exact > 1 THEN 1 ELSE 0 END) AS exact_full_row_duplicates,
    SUM(CASE WHEN rn_order_status > 1 THEN 1 ELSE 0 END) AS genuine_duplicate_rows_removed,
    SUM(CASE WHEN rn_order_status > 1 THEN 1 ELSE 0 END) - SUM(CASE WHEN rn_exact > 1 THEN 1 ELSE 0 END) AS hidden_tz_or_city_duplicates,
    SUM(CASE WHEN rn_order_status > 1 AND NOT is_test THEN 1 ELSE 0 END) AS non_test_duplicates_removed,
    SUM(CASE WHEN rn_order_status > 1 AND is_test THEN 1 ELSE 0 END) AS test_duplicates_removed,
    SUM(CASE WHEN rn_order_status = 1 THEN 1 ELSE 0 END) AS rows_after_dedup,
    SUM(CASE WHEN rn_order_status = 1 AND is_test THEN 1 ELSE 0 END) AS remaining_test_rows_after_dedup
FROM ranked;
```

Result table:

| raw_orders_rows | exact_full_row_duplicates | genuine_duplicate_rows_removed | hidden_tz_or_city_duplicates | non_test_duplicates_removed | test_duplicates_removed | rows_after_dedup | remaining_test_rows_after_dedup |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 340249 | 1133.0 | 3702.0 | 2569.0 | 3685.0 | 17.0 | 336547.0 | 900.0 |

---

## Q11: How many raw rows have timestamps stamped in UTC?
**Result:** 102,224 raw rows stamped in UTC

- **Definition:** Raw rows in orders.csv whose created_at timestamp is stamped in UTC, identified by the evidence-based rule source_system = 'legacy_pos' (100% coincident with ISO-8601 regex ^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$, and verified 0.0s difference vs 'app' IST timestamps on all 1,547 cross-system duplicate pairs).
- **SQL File:** [`sql/q11_raw_utc_timestamp_rows.sql`](../sql/q11_raw_utc_timestamp_rows.sql)
- **Validation Notes:** 100% of legacy_pos rows (102,224) match ISO-8601 UTC regex ending in 'Z'; 0 of 238,025 app rows match.

```sql
-- Q11: Raw UTC rows in orders.csv (queried directly from untouched raw CSV)
SELECT
    source_system,
    COUNT(*) AS raw_rows,
    SUM(CASE WHEN regexp_matches(created_at, '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$') THEN 1 ELSE 0 END) AS iso_utc_z_rows
FROM read_csv_auto('data/raw/orders.csv', types={'created_at': 'VARCHAR'}, ignore_errors=false)
GROUP BY source_system
ORDER BY source_system;
```

Result table:

| source_system | raw_rows | iso_utc_z_rows |
| --- | --- | --- |
| app | 238025 | 0.0 |
| legacy_pos | 102224 | 102224.0 |

---

## Q12: Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift?
**Result:** free_delivery: 0.7467 | control: 0.6501 | Lift: +14.85%

- **Definition:** Intent-to-treat (ITT) denominator includes ALL eligible assigned users (21,098 free_delivery, 20,902 control; total 42,000), not just purchasers. Numerator is delivered night orders (00:00-04:00 IST) placed since 2026-09-28 00:00:00 IST. Relative lift = (treatment - control) / control * 100.
- **SQL File:** [`sql/q12_experiment_night_orders_per_assigned_user.sql`](../sql/q12_experiment_night_orders_per_assigned_user.sql)
- **Validation Notes:** ITT denominators: free_delivery=21,098 (15,754 orders), control=20,902 (13,589 orders). Exact lift=+14.8550%.

```sql
-- Q12: Experiment ITT night orders per assigned user and relative % lift since launch
WITH grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(post_launch_night_orders) AS total_night_orders,
        SUM(CASE WHEN converted_night THEN 1 ELSE 0 END) AS night_purchasers,
        1.0 * SUM(post_launch_night_orders) / COUNT(*) AS night_orders_per_user,
        100.0 * SUM(CASE WHEN converted_night THEN 1 ELSE 0 END) / COUNT(*) AS conversion_pct
    FROM v_customer_metrics
    GROUP BY experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.total_night_orders,
    g.night_purchasers,
    ROUND(g.conversion_pct, 4) AS conversion_pct,
    ROUND(g.night_orders_per_user, 6) AS night_orders_per_assigned_user,
    ROUND(100.0 * (g.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user, 4) AS relative_lift_pct_vs_control
FROM grp g
CROSS JOIN (SELECT night_orders_per_user FROM grp WHERE experiment_group = 'control') c
ORDER BY g.experiment_group DESC;
```

Result table:

| experiment_group | assigned_users | total_night_orders | night_purchasers | conversion_pct | night_orders_per_assigned_user | relative_lift_pct_vs_control |
| --- | --- | --- | --- | --- | --- | --- |
| free_delivery | 21098 | 15754.0 | 4542.0 | 21.5281 | 0.746706 | 14.855 |
| control | 20902 | 13589.0 | 4426.0 | 21.175 | 0.650129 | 0.0 |

---
