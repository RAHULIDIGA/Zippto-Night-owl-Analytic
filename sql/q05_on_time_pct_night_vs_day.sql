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
