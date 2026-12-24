# Zippto Night Owl - M3 SQL Business Analysis

## 1. Project Objective

This report answers 12 business questions using the cleaned M1 SQLite
population and M2 unit-economics conventions.

## 2. Dataset Overview

The M3 database imports cleaned M1 order, customer, store, rider,
experiment, rider-cost, refund-event, and cost-sheet data.

| Table | Imported rows |
| --- | ---: |
| `orders_primary` | 338,205 |
| `customers_cleaned` | 42,000 |
| `stores_cleaned` | 28 |
| `riders_cleaned` | 240 |
| `experiment_assignment_cleaned` | 42,000 |
| `cost_rider_by_hour_cleaned` | 24 |
| `refund_events_by_id` | 10,005 |
| `cost_sheet` | 4 |

The detailed schema is documented in
[M3 Schema Reference](m3_schema_reference.md).

## 3. Database Structure

- SQLite database: `data/processed/m3_sqlite.db`
- Primary analytical table: `orders_primary`
- Join tables: customers, stores, riders, experiment assignments,
  rider-cost hours and refund-event summary
- Indexes cover order IDs, status, city, store, rider, hour, night
  classification, reconciliation, refunds and original refund linkage

## 4. SQL Methodology

- Test orders are excluded.
- Unresolved repeated order IDs are excluded from primary financial analysis.
- Refund records are excluded from customer-order counts.
- Night means IST 00:00 inclusive through 04:00 exclusive.
- Missing night classifications remain `unknown`; they are not converted
  to non-night.
- M2 net revenue uses 22% of delivered GMV minus delivered discount plus
  delivered delivery fee.
- M2 contribution margin is net revenue minus rider cost minus INR 7
  packaging cost. Night-store cost is not allocated because required
  launch-date/store-night data is missing.
- Refund events use the linked original delivered order's IST classification
  when the link is reliable.

## 5. Business Questions and Results

### 1. Which cities generate the highest number of orders?

**Actual SQL result**

| city | order_volume |
| --- | --- |
| Bengaluru | 109154 |
| Mumbai | 98939 |
| Gurugram | 57842 |
| Hyderabad | 57230 |

**Business interpretation**

**Bengaluru** has the highest eligible customer order volume with 109,154 orders.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 2. Which cities have the highest late-night order volume?

**Actual SQL result**

| city | late_night_order_volume |
| --- | --- |
| Bengaluru | 10439 |
| Mumbai | 9290 |
| Gurugram | 5420 |
| Hyderabad | 5218 |

**Business interpretation**

**Bengaluru** has the highest late-night volume with 10,439 orders.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 3. Compare night vs non-night orders, GMV and revenue.

**Actual SQL result**

| time_segment | customer_orders | delivered_orders | cancelled_orders | total_gmv | total_discounts | delivery_fees | net_revenue | gmv_missing_delivered | discount_missing_delivered | delivery_fee_missing_delivered |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| night | 30367 | 29121 | 1246 | 13,833,979.18 | 316,213.5 | 337,175 | 3,311,083.4496 | 0 | 0 | 0 |
| non_night | 292798 | 285447 | 7351 | 164,423,309.65 | 3,364,277.49 | 4,281,705 | 39,714,692.0752 | 0 | 0 | 0 |

**Business interpretation**

Night orders account for 30,367 eligible customer orders and non-night orders for 292,798. Net revenue follows M2's delivered-order formula.

**SQL**

```sql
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
```

**Limitations**

- Unknown night classification is preserved as a separate segment.

### 4. Which stores receive the highest number of orders?

**Actual SQL result**

| store_id | store_city | night_enabled | order_volume |
| --- | --- | --- | --- |
| SBEN01 | Bengaluru | 1 | 16799 |
| SBEN02 | Bengaluru | 1 | 16701 |
| SBEN00 | Bengaluru | 1 | 16695 |
| SBEN03 | Bengaluru | 1 | 16677 |
| SMUM01 | Mumbai | 1 | 15358 |
| SMUM02 | Mumbai | 1 | 15237 |
| SMUM03 | Mumbai | 1 | 15115 |
| SMUM00 | Mumbai | 1 | 15109 |
| SBEN06 | Bengaluru | 0 | 14149 |
| SBEN04 | Bengaluru | 0 | 14078 |
| SBEN05 | Bengaluru | 0 | 14055 |
| SMUM06 | Mumbai | 0 | 12853 |
| SMUM04 | Mumbai | 0 | 12646 |
| SMUM05 | Mumbai | 0 | 12621 |
| SGUR02 | Gurugram | 1 | 8894 |
| SHYD01 | Hyderabad | 1 | 8893 |
| SHYD02 | Hyderabad | 1 | 8827 |
| SGUR01 | Gurugram | 1 | 8810 |
| SHYD03 | Hyderabad | 1 | 8789 |
| SGUR00 | Gurugram | 1 | 8776 |

**Business interpretation**

Store **SBEN01** receives the highest volume with 16,799 eligible customer orders.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 5. Which hours generate the highest order volume?

**Actual SQL result**

| ist_hour | order_volume |
| --- | --- |
| 19 | 26687 |
| 20 | 26577 |
| 21 | 23729 |
| 18 | 23488 |
| 17 | 20780 |
| 16 | 18025 |
| 22 | 17981 |
| 12 | 17753 |
| 11 | 17652 |
| 10 | 14793 |
| 14 | 14747 |
| 15 | 14674 |
| 13 | 14643 |
| 0 | 12687 |
| 9 | 12010 |
| 23 | 11711 |
| 1 | 9095 |
| 8 | 8717 |
| 7 | 5911 |
| 2 | 5500 |
| 3 | 3085 |
| 6 | 2920 |

**Business interpretation**

IST hour **19** has the highest eligible customer order volume with 26,687 orders.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 6. What is the cancellation rate for night vs non-night orders?

**Actual SQL result**

| time_segment | eligible_customer_orders | cancelled_orders | cancellation_rate_pct |
| --- | --- | --- | --- |
| night | 30367 | 1246 | 4.1031 |
| non_night | 292798 | 7351 | 2.5106 |

**Business interpretation**

Cancellation rates: night = 4.10%; non_night = 2.51%.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 7. Which cities have the highest cancellation rates?

**Actual SQL result**

| city | eligible_customer_orders | cancelled_orders | cancellation_rate_pct |
| --- | --- | --- | --- |
| Hyderabad | 57230 | 1618 | 2.8272 |
| Mumbai | 98939 | 2612 | 2.64 |
| Gurugram | 57842 | 1527 | 2.64 |
| Bengaluru | 109154 | 2840 | 2.6018 |

**Business interpretation**

Among cities with at least 100 eligible customer orders, **Hyderabad** has the highest cancellation rate at 2.83%.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 8. Compare average order value for night vs non-night orders.

**Actual SQL result**

| time_segment | delivered_orders | delivered_gmv | gmv_missing_delivered | average_order_value |
| --- | --- | --- | --- | --- |
| night | 29121 | 13,833,979.18 | 0 | 475.0517 |
| non_night | 285447 | 164,423,309.65 | 0 | 576.0205 |

**Business interpretation**

Night average delivered order value is INR 475.05; non-night is INR 576.02.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 9. Analyze refund events and compare night vs non-night refunds.

**Actual SQL result**

| refund_segment | refund_events | refund_gmv | refund_gmv_missing |
| --- | --- | --- | --- |
| night | 1336 | -373,833.2 | 0 |
| non_night | 8510 | -2,945,661.36 | 0 |
| unknown | 78 | -29,627.34 | 0 |

**Business interpretation**

Eligible refund event counts by original delivered order segment: night = 1,336; non_night = 8,510; unknown = 78.

**SQL**

```sql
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
```

**Limitations**

- Refund events remain unknown if the original delivered order cannot be linked reliably.

### 10. Compare delivery times between night and non-night orders.

**Actual SQL result**

| time_segment | delivered_orders_with_missing_and_observed | observed_delivered_minutes | missing_delivered_minutes | average_delivered_minutes | minimum_delivered_minutes | maximum_delivered_minutes |
| --- | --- | --- | --- | --- | --- | --- |
| night | 29121 | 29121 | 0 | 12.5135 | 4 | 27 |
| non_night | 285447 | 285447 | 0 | 9.1204 | 4 | 25 |

**Business interpretation**

Observed average delivered times: night = 12.51 minutes; non_night = 9.12 minutes.

**SQL**

```sql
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
```

**Limitations**

- Results describe observed data and do not establish causation.

### 11. Analyze rider costs across different IST hours.

**Actual SQL result**

| ist_hour | delivered_orders | missing_rider_lookup_orders | rider_cost_total | average_rider_cost |
| --- | --- | --- | --- | --- |
| 0 | 12189 | 0 | 706,962 | 58 |
| 1 | 8726 | 0 | 506,108 | 58 |
| 2 | 5265 | 0 | 305,370 | 58 |
| 3 | 2941 | 0 | 170,578 | 58 |
| 6 | 2851 | 0 | 96,934 | 34 |
| 7 | 5750 | 0 | 195,500 | 34 |
| 8 | 8491 | 0 | 288,694 | 34 |
| 9 | 11736 | 0 | 399,024 | 34 |
| 10 | 14419 | 0 | 490,246 | 34 |
| 11 | 17213 | 0 | 585,242 | 34 |
| 12 | 17303 | 0 | 588,302 | 34 |
| 13 | 14314 | 0 | 486,676 | 34 |
| 14 | 14372 | 0 | 488,648 | 34 |
| 15 | 14292 | 0 | 485,928 | 34 |
| 16 | 17584 | 0 | 597,856 | 34 |
| 17 | 20265 | 0 | 689,010 | 34 |
| 18 | 22878 | 0 | 777,852 | 34 |
| 19 | 26005 | 0 | 884,170 | 34 |
| 20 | 25916 | 0 | 881,144 | 34 |
| 21 | 23100 | 0 | 785,400 | 34 |
| 22 | 17524 | 0 | 736,008 | 42 |
| 23 | 11434 | 0 | 480,228 | 42 |

**Business interpretation**

Hour **19** has the highest total rider cost in this delivered-order population: INR 884,170.00.

**SQL**

```sql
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
```

**Limitations**

- Rider lookup is global by IST hour and does not contain a city dimension.

### 12. Compare contribution margin between night and non-night orders.

**Actual SQL result**

| time_segment | delivered_orders | cancelled_orders | contribution_margin | contribution_margin_pct | missing_rider_lookup_orders |
| --- | --- | --- | --- | --- | --- |
| night | 29121 | 1246 | 1,418,218.4496 | 42.8325 | 0 |
| non_night | 285447 | 7351 | 27,779,701.0752 | 69.9482 | 0 |

**Business interpretation**

The **non-night** segment has the better M2-style contribution margin percentage at 69.95%.

**SQL**

```sql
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
```

**Limitations**

- Night-store cost is excluded because no complete store-night calendar or launch-date allocation is available.

## 6. Key Findings

The findings above are direct descriptions of the executed SQL results.
No causal claims are made from descriptive comparisons.

## 7. Data Limitations

- Refund net-revenue reversal and original discount/fee treatment are not
  confirmed by the cost sheet.
- Night-store operating cost cannot be allocated without launch dates and
  a store-night calendar.
- Unresolved repeated IDs are excluded from primary financial results.
- Missing values remain missing and are reported separately.
- No causal inference is implied between time, city, store or experiment
  characteristics and profitability.

## 8. Final Validation

| Check | Status |
| --- | --- |
| Source-to-SQLite import counts match | PASS |
| SQLite integrity check | PASS |
| All 12 queries executed | PASS |

## 9. Final Conclusion

M3 has been completed using the cleaned M1 population and M2 accounting
rules. Query results should be used for business observation, with the
documented refund and night-store limitations.
