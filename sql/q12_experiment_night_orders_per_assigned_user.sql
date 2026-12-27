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
