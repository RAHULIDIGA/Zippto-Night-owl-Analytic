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
