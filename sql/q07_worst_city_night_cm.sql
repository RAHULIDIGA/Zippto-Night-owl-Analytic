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
