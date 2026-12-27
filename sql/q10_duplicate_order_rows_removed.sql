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
