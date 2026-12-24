# M3 Schema Reference

## Scope

This schema describes the cleaned M1 tables imported into the M3 SQLite
database. It does not describe or modify raw datasets.

## Imported Tables

### `orders_primary`

- Source CSV: `data/processed/orders_primary.csv`
- Imported row count: 338,205
- Primary key / logical key: `order_id`
- Duplicate key values: 2,558
- Duplicate extra rows: 2,558

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `order_id` | `TEXT` | 0 |
| `customer_id` | `TEXT` | 0 |
| `store_id` | `TEXT` | 0 |
| `rider_id` | `TEXT` | 0 |
| `city` | `TEXT` | 0 |
| `created_at` | `TEXT` | 0 |
| `source_system` | `TEXT` | 0 |
| `status` | `TEXT` | 0 |
| `gmv` | `REAL` | 0 |
| `discount` | `REAL` | 0 |
| `delivery_fee` | `REAL` | 0 |
| `promo_code` | `TEXT` | 279,203 |
| `promised_minutes` | `INTEGER` | 0 |
| `delivered_minutes` | `REAL` | 18,811 |
| `is_test` | `INTEGER` | 0 |
| `source_row_number` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |
| `city_standardized` | `TEXT` | 0 |
| `city_mapping_status` | `TEXT` | 0 |
| `order_id_repeated_in_source` | `INTEGER` | 0 |
| `requires_reconciliation` | `INTEGER` | 0 |
| `is_test_order` | `INTEGER` | 0 |
| `is_refund_record` | `INTEGER` | 0 |
| `original_order_id` | `TEXT` | 328,119 |
| `refund_link_status` | `TEXT` | 0 |
| `counts_as_new_customer_order` | `INTEGER` | 0 |
| `created_at_ist` | `TEXT` | 0 |
| `timestamp_conversion_status` | `TEXT` | 0 |
| `order_date_ist` | `TEXT` | 0 |
| `order_hour_ist` | `INTEGER` | 0 |
| `is_night_order` | `INTEGER` | 0 |
| `has_repeated_order_id_after_exact_dedup` | `INTEGER` | 0 |

### `customers_cleaned`

- Source CSV: `data/processed/customers_cleaned.csv`
- Imported row count: 42,000
- Primary key / logical key: `customer_id`
- Duplicate key values: 0
- Duplicate extra rows: 0

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `customer_id` | `TEXT` | 0 |
| `city` | `TEXT` | 0 |
| `signup_date` | `TEXT` | 0 |
| `source_row_number` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |
| `city_standardized` | `TEXT` | 0 |
| `city_mapping_status` | `TEXT` | 0 |

### `stores_cleaned`

- Source CSV: `data/processed/stores_cleaned.csv`
- Imported row count: 28
- Primary key / logical key: `store_id`
- Duplicate key values: 0
- Duplicate extra rows: 0

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `store_id` | `TEXT` | 0 |
| `city` | `TEXT` | 0 |
| `night_enabled` | `INTEGER` | 0 |
| `source_row_number` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |
| `city_standardized` | `TEXT` | 0 |
| `city_mapping_status` | `TEXT` | 0 |

### `riders_cleaned`

- Source CSV: `data/processed/riders_cleaned.csv`
- Imported row count: 240
- Primary key / logical key: `rider_id`
- Duplicate key values: 0
- Duplicate extra rows: 0

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `rider_id` | `TEXT` | 0 |
| `city` | `TEXT` | 0 |
| `source_row_number` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |
| `city_standardized` | `TEXT` | 0 |
| `city_mapping_status` | `TEXT` | 0 |

### `experiment_assignment_cleaned`

- Source CSV: `data/processed/experiment_assignment_cleaned.csv`
- Imported row count: 42,000
- Primary key / logical key: `customer_id`
- Duplicate key values: 0
- Duplicate extra rows: 0

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `customer_id` | `TEXT` | 0 |
| `experiment_group` | `TEXT` | 0 |
| `assigned_at` | `TEXT` | 0 |
| `source_row_number` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |

### `cost_rider_by_hour_cleaned`

- Source CSV: `data/processed/cost_rider_by_hour_cleaned.csv`
- Imported row count: 24
- Primary key / logical key: `hour`
- Duplicate key values: 0
- Duplicate extra rows: 0

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `hour` | `INTEGER` | 0 |
| `rider_cost_per_order` | `REAL` | 0 |
| `source_row_number` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |

### `refund_events_by_id`

- Source CSV: `data/processed/refund_events_by_id.csv`
- Imported row count: 10,005
- Primary key / logical key: `refund_order_id`
- Duplicate key values: 0
- Duplicate extra rows: 0

| Column | SQLite type | Missing values |
| --- | --- | ---: |
| `refund_order_id` | `TEXT` | 0 |
| `original_order_id` | `TEXT` | 0 |
| `source_row_count` | `INTEGER` | 0 |
| `source_row_numbers` | `TEXT` | 0 |
| `source_systems` | `TEXT` | 0 |
| `observed_cities` | `TEXT` | 0 |
| `refund_gmv` | `REAL` | 0 |
| `gmv_consistent` | `INTEGER` | 0 |
| `refund_discount` | `REAL` | 0 |
| `discount_consistent` | `INTEGER` | 0 |
| `refund_delivery_fee` | `REAL` | 0 |
| `delivery_fee_consistent` | `INTEGER` | 0 |
| `has_repeated_refund_id` | `INTEGER` | 0 |
| `requires_reconciliation` | `INTEGER` | 0 |
| `had_exact_duplicate_copy` | `INTEGER` | 0 |
| `refund_link_status` | `TEXT` | 0 |
| `counts_as_new_customer_order` | `INTEGER` | 0 |
| `requires_amount_review` | `INTEGER` | 0 |
| `event_summary_status` | `TEXT` | 0 |

### `cost_sheet`

- Source: `data/processed/cost_sheet.json`
- Parameter primary key: `parameter`
- SQLite types: `value_real REAL`, `value_text TEXT`
- Values:

| Parameter | Value |
| --- | --- |
| `gross_margin_on_goods` | 0.22 |
| `packaging_cost_per_order` | 7.0 |
| `night_store_cost_per_store_per_night_inr` | 2300.0 |
| `notes` | Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders. |

## Relationships

- `orders_primary.customer_id` → `customers_cleaned.customer_id`
- `orders_primary.store_id` → `stores_cleaned.store_id`
- `orders_primary.rider_id` → `riders_cleaned.rider_id`
- `orders_primary.order_id` → `refund_events_by_id.original_order_id`
- `orders_primary.order_hour_ist` → `cost_rider_by_hour_cleaned.hour`
- `orders_primary.customer_id` → `experiment_assignment_cleaned.customer_id`

## Primary M3 Population Rules

- Exclude test orders: `is_test_order = 0`
- Exclude unresolved repeated IDs: `requires_reconciliation = 0`
- Exclude refund rows from customer-order counts:
  `is_refund_record = 0`
- Customer-order statuses: `DELIVERED` and `CANCELLED`
- Night: `is_night_order = 1`
- Non-night: `is_night_order = 0`
- Unknown: `is_night_order IS NULL`
- Refund segment: original delivered order's `is_night_order`

## Missing and Duplicate Notes

Missing values are preserved as SQL NULL. They are never replaced by zero.
Duplicate key counts above identify repeated logical keys, not exact
duplicate source rows already handled by M1.
