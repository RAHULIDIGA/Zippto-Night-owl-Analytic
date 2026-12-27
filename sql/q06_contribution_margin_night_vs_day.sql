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
