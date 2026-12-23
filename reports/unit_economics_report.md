# Zippto Night Owl - M2 Unit Economics

## Scope and data rules

This analysis uses the M1 cleaned primary order table. Exact duplicate copies
and test orders are already excluded by M1. This report also excludes
5,116 primary-table rows with `requires_reconciliation=True`,
covering 2,558 unresolved repeated order IDs.
The excluded rows are shown separately in `reconciliation_impact.csv`.

M1 has **5,138 rows across 2,569 unresolved repeated
IDs** in `orders_all_cleaned.csv`. The M2 primary population excludes test orders,
so it contains only **5,116 rows across 2,558
IDs** in `orders_primary.csv`.

M1-minus-M2 reconciliation validation:
- Row difference **PASS**:
  5,138 - 5,116 =
  22; test reconciled rows =
  22.
- Distinct-ID difference **PASS**:
  2,569 - 2,558 =
  11; test reconciled IDs =
  11.

The entire difference is explained by test orders already excluded from M2.

Set-based reconciliation:
- Removed M1 unresolved IDs exactly equal unresolved test-order IDs:
  PASS.
- Test unresolved IDs are a subset of M1 unresolved IDs:
  PASS.
- M2 unresolved IDs are a subset of M1 unresolved IDs:
  PASS.

Refund rows are not customer orders. They are linked contra-revenue events,
and no rider or packaging cost is charged twice for a refund.

## Overall unit economics

| scope | total_orders | delivered_orders | cancelled_orders | refund_events | unknown_time_classification_orders | total_gmv | total_discounts | delivery_fees | net_revenue | rider_costs | packaging_costs | other_operating_costs | total_variable_costs | contribution_margin | contribution_margin_percentage | average_order_value | average_contribution_margin_per_order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all_eligible | 323,165.00 | 314,568.00 | 8,597.00 | 9,924.00 | 0.00 | 178,257,288.83 | 3,680,490.99 | 4,618,880.00 | 43,025,775.52 | 11,625,880.00 | 2,201,976.00 | N/A | 13,827,856.00 | 29,197,919.52 | 67.86 | 566.67 | 90.35 |

## Night vs non-night

| scope | total_orders | delivered_orders | cancelled_orders | refund_events | unknown_time_classification_orders | total_gmv | total_discounts | delivery_fees | net_revenue | rider_costs | packaging_costs | other_operating_costs | total_variable_costs | contribution_margin | contribution_margin_percentage | average_order_value | average_contribution_margin_per_order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| night | 30,367.00 | 29,121.00 | 1,246.00 | 1,336.00 | 0.00 | 13,833,979.18 | 316,213.50 | 337,175.00 | 3,311,083.45 | 1,689,018.00 | 203,847.00 | N/A | 1,892,865.00 | 1,418,218.45 | 42.83 | 475.05 | 46.70 |
| non_night | 292,798.00 | 285,447.00 | 7,351.00 | 8,510.00 | 0.00 | 164,423,309.65 | 3,364,277.49 | 4,281,705.00 | 39,714,692.08 | 9,936,862.00 | 1,998,129.00 | N/A | 11,934,991.00 | 27,779,701.08 | 69.95 | 576.02 | 94.88 |
| unknown_time | 0.00 | 0.00 | 0.00 | 78.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | N/A | 0.00 | 0.00 | N/A | N/A | N/A |

## What the numbers mean

- **GMV:** gross merchandise value from delivered, reconciled customer orders.
  Cancelled orders are not included in delivered GMV.
- **Net revenue:** the cost-sheet formula is 22% of (delivered GMV - delivered
  discounts) + delivered delivery fees.
- **Variable costs shown:** rider cost plus packaging cost.
- **Contribution margin:** net revenue minus rider cost minus packaging cost.
- **Average contribution margin per order:** contribution margin divided by
  delivered plus cancelled customer orders (the order denominator), not the
  refund-event count.
- **Night-store cost:** N/A. The cost sheet provides
  INR 2,300 per night-enabled store per night, but the source
  data does not provide launch dates or a store-night calendar. It cannot be
  allocated without inventing that missing information.
- **Refund net-revenue reversal:** N/A. The cost sheet does not confirm whether
  the 22% revenue rule or original discount/fee should be reversed by refund
  events. This is therefore disclosed as refund GMV only.

For this population, **30,367 night orders + 292,798
non-night orders + 0 unknown-time orders =
323,165 eligible customer orders**.
The night/non-night/unknown reconciliation is
PASS.
Missing `is_night_order` values are reported only in the unknown-time group
and are never silently changed to non-night.

## Segment conclusion

The **Non-night** segment has the better contribution margin percentage
at **69.95%**
in this population. The difference should be interpreted with its direct-cost
base: it includes rider costs and packaging, but does not include the missing
night-store allocation.

## Rider cost allocation

The rider cost table is global by IST hour, not by city. Each eligible delivered
order receives the rider cost for its `order_hour_ist`:

- Hours 0-3: INR 58 per delivered order
- Hour 4-5: INR 42 per delivered order
- Hours 6-21: INR 34 per delivered order
- Hours 22-23: INR 42 per delivered order

City is not used because the rider table has no city dimension. A refund row
does not add another rider cost to the original delivered order.

## Refund and reconciliation checks

- Refund events are segmented using the matched original delivered order's
  IST timestamp and `is_night_order` value. An event remains unclassified only
  if the original delivered order cannot be matched uniquely or its night
  classification is missing.
- Eligible refund events classified night:
  **1,336**.
- Eligible refund events classified non-night:
  **8,510**.
- Eligible refund events left unknown:
  **78**.

- Eligible refund events: **9,924**.
- Refund-event GMV in the eligible population: **INR -3,349,121.90**.
- Independent refund GMV validation against `refund_events_by_id.csv`:
  **PASS**.
- Eligible delivered orders: **314,568**.
- Refund events are excluded from customer order counts.
- Exact duplicate rows were already removed by M1 and are not counted here.
- Unresolved repeated rows are row-level sensitivity figures, not confirmed
  additional revenue or profit. They are not added to primary results.
- The reconciliation impact status breakdown is:
  **DELIVERED 4826,
  CANCELLED 128,
  REFUNDED 162,
  OTHER/NULL 0**.
- Unresolved repeated-ID sensitivity is in
  `reconciliation_impact.csv`.

## Missing cost data

No launch-date or store-night calendar is available for the
INR 2,300 per night-enabled store per night cost. No refund
accounting rule is stated for reversing net revenue or original discount/fee.
These values are not estimated or fabricated.
