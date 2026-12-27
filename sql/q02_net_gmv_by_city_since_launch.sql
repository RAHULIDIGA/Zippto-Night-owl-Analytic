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
