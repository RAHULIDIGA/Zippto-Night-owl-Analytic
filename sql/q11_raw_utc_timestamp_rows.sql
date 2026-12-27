-- Q11: Raw UTC rows in orders.csv (queried directly from untouched raw CSV)
SELECT
    source_system,
    COUNT(*) AS raw_rows,
    SUM(CASE WHEN regexp_matches(created_at, '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$') THEN 1 ELSE 0 END) AS iso_utc_z_rows
FROM read_csv_auto('data/raw/orders.csv', types={'created_at': 'VARCHAR'}, ignore_errors=false)
GROUP BY source_system
ORDER BY source_system;
