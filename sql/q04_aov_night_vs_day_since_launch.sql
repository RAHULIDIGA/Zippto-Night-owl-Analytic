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
