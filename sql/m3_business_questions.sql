-- === 01_cities_by_order_volume ===
-- 1. Which cities generate the highest number of eligible customer orders?

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    city_standardized AS city,
    COUNT(*) AS order_volume
FROM segmented_orders
GROUP BY city_standardized
ORDER BY order_volume DESC, city ASC
LIMIT 20;

-- === 02_late_night_orders_by_city ===
-- 2. Which cities have the highest late-night order volume?

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    city_standardized AS city,
    COUNT(*) AS late_night_order_volume
FROM segmented_orders
WHERE time_segment = 'night'
GROUP BY city_standardized
ORDER BY late_night_order_volume DESC, city ASC
LIMIT 20;

-- === 03_night_vs_non_night ===
-- 3. Compare night vs non-night customer orders, GMV and M2 net revenue.

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    time_segment,
    COUNT(*) AS customer_orders,
    SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    SUM(CASE WHEN status = 'DELIVERED' THEN gmv ELSE 0 END) AS total_gmv,
    SUM(CASE WHEN status = 'DELIVERED' THEN discount ELSE 0 END) AS total_discounts,
    SUM(CASE WHEN status = 'DELIVERED' THEN delivery_fee ELSE 0 END) AS delivery_fees,
    CASE
        WHEN SUM(CASE WHEN status = 'DELIVERED' AND gmv IS NULL THEN 1 ELSE 0 END) > 0
          OR SUM(CASE WHEN status = 'DELIVERED' AND discount IS NULL THEN 1 ELSE 0 END) > 0
          OR SUM(CASE WHEN status = 'DELIVERED' AND delivery_fee IS NULL THEN 1 ELSE 0 END) > 0
        THEN NULL
        ELSE 0.22 * (
            SUM(CASE WHEN status = 'DELIVERED' THEN gmv ELSE 0 END)
            - SUM(CASE WHEN status = 'DELIVERED' THEN discount ELSE 0 END)
        ) + SUM(CASE WHEN status = 'DELIVERED' THEN delivery_fee ELSE 0 END)
    END AS net_revenue,
    SUM(CASE WHEN status = 'DELIVERED' AND gmv IS NULL THEN 1 ELSE 0 END) AS gmv_missing_delivered,
    SUM(CASE WHEN status = 'DELIVERED' AND discount IS NULL THEN 1 ELSE 0 END) AS discount_missing_delivered,
    SUM(CASE WHEN status = 'DELIVERED' AND delivery_fee IS NULL THEN 1 ELSE 0 END) AS delivery_fee_missing_delivered
FROM segmented_orders
GROUP BY time_segment
ORDER BY CASE time_segment
    WHEN 'night' THEN 1
    WHEN 'non_night' THEN 2
    ELSE 3
END;

-- === 04_stores_by_order_volume ===
-- 4. Which stores receive the highest number of eligible customer orders?

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    o.store_id,
    s.city_standardized AS store_city,
    s.night_enabled,
    COUNT(*) AS order_volume
FROM segmented_orders o
LEFT JOIN stores_cleaned s ON s.store_id = o.store_id
GROUP BY o.store_id, s.city_standardized, s.night_enabled
ORDER BY order_volume DESC, o.store_id ASC
LIMIT 20;

-- === 05_orders_by_hour ===
-- 5. Which hours generate the highest eligible customer order volume?

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    order_hour_ist AS ist_hour,
    COUNT(*) AS order_volume
FROM segmented_orders
WHERE order_hour_ist IS NOT NULL
GROUP BY order_hour_ist
ORDER BY order_volume DESC, ist_hour ASC;

-- === 06_cancellation_rate_by_segment ===
-- 6. What is the cancellation rate for night vs non-night orders?

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    time_segment,
    COUNT(*) AS eligible_customer_orders,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    100.0 * SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) / COUNT(*) AS cancellation_rate_pct
FROM segmented_orders
GROUP BY time_segment
ORDER BY CASE time_segment
    WHEN 'night' THEN 1
    WHEN 'non_night' THEN 2
    ELSE 3
END;

-- === 07_cancellation_rate_by_city ===
-- 7. Which cities have the highest cancellation rates?

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    city_standardized AS city,
    COUNT(*) AS eligible_customer_orders,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    100.0 * SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) / COUNT(*) AS cancellation_rate_pct
FROM segmented_orders
GROUP BY city_standardized
HAVING COUNT(*) >= 100
ORDER BY cancellation_rate_pct DESC, eligible_customer_orders DESC, city ASC
LIMIT 20;

-- === 08_average_order_value ===
-- 8. Compare average order value for night vs non-night delivered orders.

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    time_segment,
    SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN status = 'DELIVERED' THEN gmv ELSE 0 END) AS delivered_gmv,
    SUM(CASE WHEN status = 'DELIVERED' AND gmv IS NULL THEN 1 ELSE 0 END) AS gmv_missing_delivered,
    CASE
        WHEN SUM(CASE WHEN status = 'DELIVERED' AND gmv IS NULL THEN 1 ELSE 0 END) > 0
        THEN NULL
        ELSE 1.0 * SUM(CASE WHEN status = 'DELIVERED' THEN gmv ELSE 0 END)
             / NULLIF(SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END), 0)
    END AS average_order_value
FROM segmented_orders
WHERE status = 'DELIVERED'
GROUP BY time_segment
ORDER BY CASE time_segment
    WHEN 'night' THEN 1
    WHEN 'non_night' THEN 2
    ELSE 3
END;

-- === 09_refund_events ===
-- 9. Analyze eligible refund events by original delivered order night classification.
WITH eligible_refunds AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 1
      AND status = 'REFUNDED'
),
eligible_delivered_orders AS (
    SELECT DISTINCT order_id, is_night_order
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status = 'DELIVERED'
),
classified_refunds AS (
    SELECT
        r.order_id,
        r.gmv,
        d.is_night_order AS original_night
    FROM eligible_refunds r
    LEFT JOIN eligible_delivered_orders d
      ON d.order_id = r.original_order_id
)
SELECT
    CASE
        WHEN original_night = 1 THEN 'night'
        WHEN original_night = 0 THEN 'non_night'
        ELSE 'unknown'
    END AS refund_segment,
    COUNT(DISTINCT order_id) AS refund_events,
    SUM(gmv) AS refund_gmv,
    SUM(CASE WHEN gmv IS NULL THEN 1 ELSE 0 END) AS refund_gmv_missing
FROM classified_refunds
GROUP BY CASE
    WHEN original_night = 1 THEN 'night'
    WHEN original_night = 0 THEN 'non_night'
    ELSE 'unknown'
END
ORDER BY CASE
    WHEN CASE
        WHEN original_night = 1 THEN 'night'
        WHEN original_night = 0 THEN 'non_night'
        ELSE 'unknown'
    END = 'night' THEN 1
    WHEN CASE
        WHEN original_night = 1 THEN 'night'
        WHEN original_night = 0 THEN 'non_night'
        ELSE 'unknown'
    END = 'non_night' THEN 2
    ELSE 3
END;

-- === 10_delivery_times ===
-- 10. Compare delivered minutes between night and non-night orders.

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    time_segment,
    COUNT(*) AS delivered_orders_with_missing_and_observed,
    SUM(CASE WHEN delivered_minutes IS NOT NULL THEN 1 ELSE 0 END) AS observed_delivered_minutes,
    SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS missing_delivered_minutes,
    AVG(delivered_minutes) AS average_delivered_minutes,
    MIN(delivered_minutes) AS minimum_delivered_minutes,
    MAX(delivered_minutes) AS maximum_delivered_minutes
FROM segmented_orders
WHERE status = 'DELIVERED'
GROUP BY time_segment
ORDER BY CASE time_segment
    WHEN 'night' THEN 1
    WHEN 'non_night' THEN 2
    ELSE 3
END;

-- === 11_rider_cost_by_hour ===
-- 11. Analyze rider costs across delivered IST hours.

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    o.order_hour_ist AS ist_hour,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN r.hour IS NULL THEN 1 ELSE 0 END) AS missing_rider_lookup_orders,
    CASE
        WHEN SUM(CASE WHEN r.hour IS NULL THEN 1 ELSE 0 END) > 0
        THEN NULL
        ELSE SUM(r.rider_cost_per_order)
    END AS rider_cost_total,
    AVG(r.rider_cost_per_order) AS average_rider_cost
FROM segmented_orders o
LEFT JOIN cost_rider_by_hour_cleaned r ON r.hour = o.order_hour_ist
WHERE o.status = 'DELIVERED'
  AND o.order_hour_ist IS NOT NULL
GROUP BY o.order_hour_ist
ORDER BY o.order_hour_ist ASC;

-- === 12_contribution_margin ===
-- 12. Compare M2-style contribution margin for night vs non-night orders.

WITH eligible_customer_orders AS (
    SELECT *
    FROM orders_primary
    WHERE COALESCE(is_test_order, 0) = 0
      AND COALESCE(requires_reconciliation, 0) = 0
      AND COALESCE(is_refund_record, 0) = 0
      AND status IN ('DELIVERED', 'CANCELLED')
),
segmented_orders AS (
    SELECT *,
           CASE
               WHEN is_night_order = 1 THEN 'night'
               WHEN is_night_order = 0 THEN 'non_night'
               ELSE 'unknown'
           END AS time_segment
    FROM eligible_customer_orders
)
SELECT
    o.time_segment,
    SUM(CASE WHEN o.status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN o.status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    CASE
        WHEN SUM(CASE WHEN o.status = 'DELIVERED' AND (o.gmv IS NULL OR o.discount IS NULL OR o.delivery_fee IS NULL) THEN 1 ELSE 0 END) > 0
          OR SUM(CASE WHEN o.status = 'DELIVERED' AND r.hour IS NULL THEN 1 ELSE 0 END) > 0
        THEN NULL
        ELSE 0.22 * (
            SUM(CASE WHEN o.status = 'DELIVERED' THEN o.gmv ELSE 0 END)
            - SUM(CASE WHEN o.status = 'DELIVERED' THEN o.discount ELSE 0 END)
        )
        + SUM(CASE WHEN o.status = 'DELIVERED' THEN o.delivery_fee ELSE 0 END)
        - SUM(CASE WHEN o.status = 'DELIVERED' THEN r.rider_cost_per_order ELSE 0 END)
        - 7.0 * SUM(CASE WHEN o.status = 'DELIVERED' THEN 1 ELSE 0 END)
    END AS contribution_margin,
    CASE
        WHEN SUM(CASE WHEN o.status = 'DELIVERED' AND (o.gmv IS NULL OR o.discount IS NULL OR o.delivery_fee IS NULL) THEN 1 ELSE 0 END) > 0
          OR SUM(CASE WHEN o.status = 'DELIVERED' AND r.hour IS NULL THEN 1 ELSE 0 END) > 0
        THEN NULL
        ELSE (
            0.22 * (
                SUM(CASE WHEN o.status = 'DELIVERED' THEN o.gmv ELSE 0 END)
                - SUM(CASE WHEN o.status = 'DELIVERED' THEN o.discount ELSE 0 END)
            )
            + SUM(CASE WHEN o.status = 'DELIVERED' THEN o.delivery_fee ELSE 0 END)
            - SUM(CASE WHEN o.status = 'DELIVERED' THEN r.rider_cost_per_order ELSE 0 END)
            - 7.0 * SUM(CASE WHEN o.status = 'DELIVERED' THEN 1 ELSE 0 END)
        ) / NULLIF(
            0.22 * (
                SUM(CASE WHEN o.status = 'DELIVERED' THEN o.gmv ELSE 0 END)
                - SUM(CASE WHEN o.status = 'DELIVERED' THEN o.discount ELSE 0 END)
            )
            + SUM(CASE WHEN o.status = 'DELIVERED' THEN o.delivery_fee ELSE 0 END),
            0
        ) * 100.0
    END AS contribution_margin_pct,
    SUM(CASE WHEN o.status = 'DELIVERED' AND r.hour IS NULL THEN 1 ELSE 0 END) AS missing_rider_lookup_orders
FROM segmented_orders o
LEFT JOIN cost_rider_by_hour_cleaned r ON r.hour = o.order_hour_ist
GROUP BY o.time_segment
ORDER BY CASE o.time_segment
    WHEN 'night' THEN 1
    WHEN 'non_night' THEN 2
    ELSE 3
END;
