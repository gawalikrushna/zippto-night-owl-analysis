# Initial Data Quality Audit

- Generated: `2026-12-21T11:47:05+05:30`
- Scope: read-only inspection of CSV and JSON files under `data/`.
- Source files are not changed, cleaned, filtered, or deleted by this script.
- Counts and checks below are computed from the files present at run time.

## How to read this report

Missing values are values pandas recognizes as null. Inferred data types are pandas' types at load time, not guaranteed business types. Duplicate records and repeated IDs are reported for review; they are not assumed to be invalid. Relationship checks use column-name matches and should be confirmed against the dataset documentation.

## File inventory and structure
### `data/cost_rider_by_hour.csv`
- Rows: **24**; columns: **2**.
- Exact duplicate rows beyond the first copy: **0**; rows in any exact-duplicate group: **0**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `hour` | `int64` | 0 | 0.00% | 24 |
| `rider_cost_per_order` | `float64` | 0 | 0.00% | 3 |

**Duplicate ID check**
- No columns named `id` or ending in `_id` were found.


### `data/cost_sheet.json`
- Rows: **1**; columns: **4**. JSON object/list is represented as a flattened table for row/column reporting.
- Exact duplicate rows beyond the first copy: **0**; rows in any exact-duplicate group: **0**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `gross_margin_on_goods` | `float64` | 0 | 0.00% | 1 |
| `packaging_cost_per_order` | `float64` | 0 | 0.00% | 1 |
| `night_store_cost_per_store_per_night_inr` | `float64` | 0 | 0.00% | 1 |
| `notes` | `str` | 0 | 0.00% | 1 |

**Duplicate ID check**
- No columns named `id` or ending in `_id` were found.


### `data/customers.csv`
- Rows: **42,000**; columns: **3**.
- Exact duplicate rows beyond the first copy: **0**; rows in any exact-duplicate group: **0**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `customer_id` | `str` | 0 | 0.00% | 42,000 |
| `city` | `str` | 0 | 0.00% | 4 |
| `signup_date` | `str` | 0 | 0.00% | 400 |

**Duplicate ID check**
- `customer_id`: 0 distinct non-missing IDs occur more than once, affecting 0 rows (0 repeated occurrences after the first).

**Observed city values**
- `city`: 4 unique non-missing values.
  `Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`

**Date and timestamp review**
- `customers.csv.signup_date`: 42,000 non-missing values; 42,000 parse as datetimes; 0 do not parse. Explicit timezone suffix counts: none found. Values without an explicit offset: 42,000 (their timezone cannot be inferred from the text alone).
  Example stored value(s) without explicit offset: `2026-04-28`, `2026-02-14`.
  Offset-free values span `2025-06-30T00:00:00` to `2026-08-03T00:00:00` as timezone-naive values. They are not labeled UTC or IST.

### `data/experiment_assignment.csv`
- Rows: **42,000**; columns: **3**.
- Exact duplicate rows beyond the first copy: **0**; rows in any exact-duplicate group: **0**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `customer_id` | `str` | 0 | 0.00% | 42,000 |
| `experiment_group` | `str` | 0 | 0.00% | 2 |
| `assigned_at` | `str` | 0 | 0.00% | 1 |

**Duplicate ID check**
- `customer_id`: 0 distinct non-missing IDs occur more than once, affecting 0 rows (0 repeated occurrences after the first).


**Date and timestamp review**
- `experiment_assignment.csv.assigned_at`: 42,000 non-missing values; 42,000 parse as datetimes; 0 do not parse. Explicit timezone suffix counts: none found. Values without an explicit offset: 42,000 (their timezone cannot be inferred from the text alone).
  Example stored value(s) without explicit offset: `2026-09-28`.
  Offset-free values span `2026-09-28T00:00:00` to `2026-09-28T00:00:00` as timezone-naive values. They are not labeled UTC or IST.

### `data/orders.csv`
- Rows: **340,249**; columns: **15**.
- Exact duplicate rows beyond the first copy: **1,133**; rows in any exact-duplicate group: **2,266**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `order_id` | `str` | 0 | 0.00% | 336,547 |
| `customer_id` | `str` | 0 | 0.00% | 40,403 |
| `store_id` | `str` | 0 | 0.00% | 28 |
| `rider_id` | `str` | 0 | 0.00% | 240 |
| `city` | `str` | 0 | 0.00% | 13 |
| `created_at` | `str` | 0 | 0.00% | 333,070 |
| `source_system` | `str` | 0 | 0.00% | 2 |
| `status` | `str` | 0 | 0.00% | 3 |
| `gmv` | `float64` | 0 | 0.00% | 105,242 |
| `discount` | `float64` | 0 | 0.00% | 5,120 |
| `delivery_fee` | `float64` | 0 | 0.00% | 3 |
| `promo_code` | `str` | 280,899 | 82.56% | 2 |
| `promised_minutes` | `int64` | 0 | 0.00% | 2 |
| `delivered_minutes` | `float64` | 18,921 | 5.56% | 24 |
| `is_test` | `bool` | 0 | 0.00% | 2 |

**Duplicate ID check**
- `order_id`: 3,702 distinct non-missing IDs occur more than once, affecting 7,404 rows (3,702 repeated occurrences after the first).
- `customer_id`: 37,886 distinct non-missing IDs occur more than once, affecting 337,732 rows (299,846 repeated occurrences after the first).
- `store_id`: 28 distinct non-missing IDs occur more than once, affecting 340,249 rows (340,221 repeated occurrences after the first).
- `rider_id`: 240 distinct non-missing IDs occur more than once, affecting 340,249 rows (340,009 repeated occurrences after the first).

**Observed city values**
- `city`: 13 unique non-missing values.
  `Bangalore`, `Bengaluru`, `bengaluru `, `BLR`, `Bombay`, `Gurgaon`, `Gurugram`, `gurugram`, `Hyd`, `Hyderabad`, `hyderabad `, `mumbai`, `Mumbai`
**Observed status values**
- `status`: 3 unique non-missing values.
  `CANCELLED`, `DELIVERED`, `REFUNDED`

**Date and timestamp review**
- `orders.csv.created_at`: 340,249 non-missing values; 340,249 parse as datetimes; 0 do not parse. Explicit timezone suffix counts: `Z`: 102224. Values without an explicit offset: 238,025 (their timezone cannot be inferred from the text alone).
  Example stored value(s) with explicit offset: `2026-08-24T13:17:47Z`, `2026-11-18T16:38:54Z`.
  Example stored value(s) without explicit offset: `2026-11-10 18:02:19`, `2026-09-22 07:25:16`.
  Explicit-offset values span `2026-08-03T00:30:34+00:00` to `2026-11-22T23:33:47+00:00` (UTC); converting those instants to Asia/Kolkata gives `2026-08-03T06:00:34+05:30` to `2026-11-23T05:03:47+05:30`.
  Offset-free values span `2026-08-03T06:00:31` to `2026-11-23T04:33:26` as timezone-naive values. They are not labeled UTC or IST.
  Example conversion: `2026-08-24T13:17:47Z` -> `2026-08-24T13:17:47+00:00` UTC -> `2026-08-24T18:47:47+05:30` Asia/Kolkata. This is a conversion of the same instant, not evidence that the source value was originally recorded in IST.
  Example conversion: `2026-11-18T16:38:54Z` -> `2026-11-18T16:38:54+00:00` UTC -> `2026-11-18T22:08:54+05:30` Asia/Kolkata. This is a conversion of the same instant, not evidence that the source value was originally recorded in IST.

### `data/riders.csv`
- Rows: **240**; columns: **2**.
- Exact duplicate rows beyond the first copy: **0**; rows in any exact-duplicate group: **0**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `rider_id` | `str` | 0 | 0.00% | 240 |
| `city` | `str` | 0 | 0.00% | 4 |

**Duplicate ID check**
- `rider_id`: 0 distinct non-missing IDs occur more than once, affecting 0 rows (0 repeated occurrences after the first).

**Observed city values**
- `city`: 4 unique non-missing values.
  `Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`

### `data/stores.csv`
- Rows: **28**; columns: **3**.
- Exact duplicate rows beyond the first copy: **0**; rows in any exact-duplicate group: **0**. Duplicates are flagged for review, not removed.

| Column | Inferred dtype | Missing | Missing % | Distinct non-missing |
|---|---:|---:|---:|---:|
| `store_id` | `str` | 0 | 0.00% | 28 |
| `city` | `str` | 0 | 0.00% | 4 |
| `night_enabled` | `bool` | 0 | 0.00% | 2 |

**Duplicate ID check**
- `store_id`: 0 distinct non-missing IDs occur more than once, affecting 0 rows (0 repeated occurrences after the first).

**Observed city values**
- `city`: 4 unique non-missing values.
  `Bengaluru`, `Gurugram`, `Hyderabad`, `Mumbai`


## Relationship and key coverage checks
The following checks use matching column names as candidate keys. Coverage does not establish business meaning or data correctness.
- `orders.customer_id` -> `customers.customer_id`: 0 missing child keys; 917 non-missing child rows (1 distinct keys) have no matching parent key. This is a key-coverage check, not proof that the relationship is semantically correct.
- `orders.store_id` -> `stores.store_id`: 0 missing child keys; 0 non-missing child rows (0 distinct keys) have no matching parent key. This is a key-coverage check, not proof that the relationship is semantically correct.
- `orders.rider_id` -> `riders.rider_id`: 0 missing child keys; 0 non-missing child rows (0 distinct keys) have no matching parent key. This is a key-coverage check, not proof that the relationship is semantically correct.
- `experiment_assignment.customer_id` -> `customers.customer_id`: 0 missing child keys; 0 non-missing child rows (0 distinct keys) have no matching parent key. This is a key-coverage check, not proof that the relationship is semantically correct.
- `experiment_assignment.customer_id` -> `orders.customer_id`: 0 missing child keys; 1,598 non-missing child rows (1,598 distinct keys) have no matching parent key. This is a key-coverage check, not proof that the relationship is semantically correct.
- Experiment assignments: 0 repeated customer assignments after the first; inspect whether repeat assignment is allowed by the experiment design.
- Assignment groups in `experiment_group`: `control`, `free_delivery`.
**City consistency checks**
- Orders vs `customers` city: 339,332 matched rows had both city values; 56,866 differ after trimming whitespace and ignoring letter case.
- Orders vs `stores` city: 340,249 matched rows had both city values; 57,029 differ after trimming whitespace and ignoring letter case.
- Orders vs `riders` city: 340,249 matched rows had both city values; 57,029 differ after trimming whitespace and ignoring letter case.

## Possible test orders and refund records
- Test-order candidate indicator `is_test` is true: 917 rows.
- Rows matching at least one test-order indicator: **917**. These are candidates, not a confirmed exclusion list.
- Refund candidate indicator `status` contains a refund/chargeback status term: 10,128 rows.
- Rows matching at least one refund candidate indicator: **10,128**. Confirm these against the competition's refund definitions before analysis.

## Limitations and next steps

- Naive timestamps have no timezone offset in their stored text. Their timezone cannot be safely labeled UTC or IST without source documentation.
- UTC-to-Asia/Kolkata values are shown as conversions of parseable instants; this does not rewrite or reinterpret the source data.
- Candidate test/refund flags are for investigation only. Do not remove records based on this report alone.
- Confirm key definitions, status meanings, timestamp conventions, and experiment assignment rules before calculating business outcomes.
