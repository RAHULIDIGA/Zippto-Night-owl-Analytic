-- Q1: Total delivered orders after cleaning across all 16 weeks
SELECT
    COUNT(*) AS delivered_orders,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    MIN(order_date_ist) AS min_date_ist,
    MAX(order_date_ist) AS max_date_ist
FROM v_delivered_orders;
