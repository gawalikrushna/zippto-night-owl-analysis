"""M3 SQL business analysis for Zippto Night Owl.

This module is read-only with respect to M1 and M2 source files. It creates
an SQLite database and generated M3 outputs only.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
RESULT_DIR = ROOT / "reports" / "m3_query_results"
DB_PATH = PROCESSED / "m3_sqlite.db"
SQL_PATH = SQL_DIR / "m3_business_questions.sql"
REPORT_PATH = ROOT / "reports" / "m3_sql_business_analysis_report.md"
SCHEMA_PATH = ROOT / "reports" / "m3_schema_reference.md"


SOURCE_FILES = {
    "orders_primary": "orders_primary.csv",
    "customers_cleaned": "customers_cleaned.csv",
    "stores_cleaned": "stores_cleaned.csv",
    "riders_cleaned": "riders_cleaned.csv",
    "experiment_assignment_cleaned": "experiment_assignment_cleaned.csv",
    "cost_rider_by_hour_cleaned": "cost_rider_by_hour_cleaned.csv",
    "refund_events_by_id": "refund_events_by_id.csv",
}


ORDER_COLUMNS = {
    "order_id": "TEXT",
    "customer_id": "TEXT",
    "store_id": "TEXT",
    "rider_id": "TEXT",
    "city": "TEXT",
    "created_at": "TEXT",
    "source_system": "TEXT",
    "status": "TEXT",
    "gmv": "REAL",
    "discount": "REAL",
    "delivery_fee": "REAL",
    "promo_code": "TEXT",
    "promised_minutes": "INTEGER",
    "delivered_minutes": "REAL",
    "is_test": "INTEGER",
    "source_row_number": "INTEGER",
    "had_exact_duplicate_copy": "INTEGER",
    "city_standardized": "TEXT",
    "city_mapping_status": "TEXT",
    "order_id_repeated_in_source": "INTEGER",
    "requires_reconciliation": "INTEGER",
    "is_test_order": "INTEGER",
    "is_refund_record": "INTEGER",
    "original_order_id": "TEXT",
    "refund_link_status": "TEXT",
    "counts_as_new_customer_order": "INTEGER",
    "created_at_ist": "TEXT",
    "timestamp_conversion_status": "TEXT",
    "order_date_ist": "TEXT",
    "order_hour_ist": "INTEGER",
    "is_night_order": "INTEGER",
    "has_repeated_order_id_after_exact_dedup": "INTEGER",
}

TABLE_COLUMNS = {
    "orders_primary": ORDER_COLUMNS,
    "customers_cleaned": {
        "customer_id": "TEXT",
        "city": "TEXT",
        "signup_date": "TEXT",
        "source_row_number": "INTEGER",
        "had_exact_duplicate_copy": "INTEGER",
        "city_standardized": "TEXT",
        "city_mapping_status": "TEXT",
    },
    "stores_cleaned": {
        "store_id": "TEXT",
        "city": "TEXT",
        "night_enabled": "INTEGER",
        "source_row_number": "INTEGER",
        "had_exact_duplicate_copy": "INTEGER",
        "city_standardized": "TEXT",
        "city_mapping_status": "TEXT",
    },
    "riders_cleaned": {
        "rider_id": "TEXT",
        "city": "TEXT",
        "source_row_number": "INTEGER",
        "had_exact_duplicate_copy": "INTEGER",
        "city_standardized": "TEXT",
        "city_mapping_status": "TEXT",
    },
    "experiment_assignment_cleaned": {
        "customer_id": "TEXT",
        "experiment_group": "TEXT",
        "assigned_at": "TEXT",
        "source_row_number": "INTEGER",
        "had_exact_duplicate_copy": "INTEGER",
    },
    "cost_rider_by_hour_cleaned": {
        "hour": "INTEGER",
        "rider_cost_per_order": "REAL",
        "source_row_number": "INTEGER",
        "had_exact_duplicate_copy": "INTEGER",
    },
    "refund_events_by_id": {
        "refund_order_id": "TEXT",
        "original_order_id": "TEXT",
        "source_row_count": "INTEGER",
        "source_row_numbers": "TEXT",
        "source_systems": "TEXT",
        "observed_cities": "TEXT",
        "refund_gmv": "REAL",
        "gmv_consistent": "INTEGER",
        "refund_discount": "REAL",
        "discount_consistent": "INTEGER",
        "refund_delivery_fee": "REAL",
        "delivery_fee_consistent": "INTEGER",
        "has_repeated_refund_id": "INTEGER",
        "requires_reconciliation": "INTEGER",
        "had_exact_duplicate_copy": "INTEGER",
        "refund_link_status": "TEXT",
        "counts_as_new_customer_order": "INTEGER",
        "requires_amount_review": "INTEGER",
        "event_summary_status": "TEXT",
    },
}


PRIMARY_CTE = """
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
)"""


QUERIES = {
    "01_cities_by_order_volume": """
-- 1. Which cities generate the highest number of eligible customer orders?
""" + PRIMARY_CTE + """
SELECT
    city_standardized AS city,
    COUNT(*) AS order_volume
FROM segmented_orders
GROUP BY city_standardized
ORDER BY order_volume DESC, city ASC
LIMIT 20;
""",
    "02_late_night_orders_by_city": """
-- 2. Which cities have the highest late-night order volume?
""" + PRIMARY_CTE + """
SELECT
    city_standardized AS city,
    COUNT(*) AS late_night_order_volume
FROM segmented_orders
WHERE time_segment = 'night'
GROUP BY city_standardized
ORDER BY late_night_order_volume DESC, city ASC
LIMIT 20;
""",
    "03_night_vs_non_night": """
-- 3. Compare night vs non-night customer orders, GMV and M2 net revenue.
""" + PRIMARY_CTE + """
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
""",
    "04_stores_by_order_volume": """
-- 4. Which stores receive the highest number of eligible customer orders?
""" + PRIMARY_CTE + """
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
""",
    "05_orders_by_hour": """
-- 5. Which hours generate the highest eligible customer order volume?
""" + PRIMARY_CTE + """
SELECT
    order_hour_ist AS ist_hour,
    COUNT(*) AS order_volume
FROM segmented_orders
WHERE order_hour_ist IS NOT NULL
GROUP BY order_hour_ist
ORDER BY order_volume DESC, ist_hour ASC;
""",
    "06_cancellation_rate_by_segment": """
-- 6. What is the cancellation rate for night vs non-night orders?
""" + PRIMARY_CTE + """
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
""",
    "07_cancellation_rate_by_city": """
-- 7. Which cities have the highest cancellation rates?
""" + PRIMARY_CTE + """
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
""",
    "08_average_order_value": """
-- 8. Compare average order value for night vs non-night delivered orders.
""" + PRIMARY_CTE + """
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
""",
    "09_refund_events": """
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
""",
    "10_delivery_times": """
-- 10. Compare delivered minutes between night and non-night orders.
""" + PRIMARY_CTE + """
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
""",
    "11_rider_cost_by_hour": """
-- 11. Analyze rider costs across delivered IST hours.
""" + PRIMARY_CTE + """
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
""",
    "12_contribution_margin": """
-- 12. Compare M2-style contribution margin for night vs non-night orders.
""" + PRIMARY_CTE + """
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
""",
}


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def sql_value(value: str | None, data_type: str) -> object:
    if value is None or value == "":
        return None
    if data_type == "INTEGER":
        lowered = value.strip().lower()
        if lowered in {"true", "false"}:
            return 1 if lowered == "true" else 0
        try:
            return int(float(value))
        except ValueError:
            return None
    if data_type == "REAL":
        try:
            return float(value)
        except ValueError:
            return None
    return value


def create_database() -> dict[str, int]:
    SQL_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)

    if DB_PATH.exists():
        DB_PATH.unlink()

    connection = sqlite3.connect(DB_PATH)
    source_counts: dict[str, int] = {}

    for table_name, file_name in SOURCE_FILES.items():
        source_path = PROCESSED / file_name
        print(f"Importing {table_name}...", flush=True)
        with source_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = list(reader.fieldnames or [])
            column_types = TABLE_COLUMNS[table_name]
            missing_headers = [column for column in headers if column not in column_types]
            if missing_headers:
                raise ValueError(
                    f"{table_name} has unmapped CSV columns: {missing_headers}"
                )

            create_sql = ", ".join(
                f'"{column}" {column_types[column]}'
                for column in headers
            )
            connection.execute(
                f'CREATE TABLE "{table_name}" ({create_sql})'
            )

            placeholders = ", ".join("?" for _ in headers)
            insert_sql = (
                f'INSERT INTO "{table_name}" '
                f'({", ".join(f"\"{column}\"" for column in headers)}) '
                f"VALUES ({placeholders})"
            )

            source_count = 0
            batch = []
            for row in reader:
                batch.append(
                    tuple(sql_value(row[column], column_types[column]) for column in headers)
                )
                source_count += 1
                if len(batch) >= 5000:
                    connection.executemany(insert_sql, batch)
                    batch.clear()
            if batch:
                connection.executemany(insert_sql, batch)
            source_counts[table_name] = source_count

    connection.execute(
        "CREATE TABLE cost_sheet (parameter TEXT PRIMARY KEY, value_real REAL, value_text TEXT)"
    )
    with (PROCESSED / "cost_sheet.json").open("r", encoding="utf-8") as handle:
        cost_sheet = json.load(handle)
    for key, value in cost_sheet.items():
        if isinstance(value, (int, float)):
            connection.execute(
                "INSERT INTO cost_sheet VALUES (?, ?, NULL)",
                (key, float(value)),
            )
        else:
            connection.execute(
                "INSERT INTO cost_sheet VALUES (?, NULL, ?)",
                (key, str(value)),
            )
    source_counts["cost_sheet"] = len(cost_sheet)

    connection.executescript(
        """
        CREATE INDEX idx_orders_order_id ON orders_primary(order_id);
        CREATE INDEX idx_orders_status ON orders_primary(status);
        CREATE INDEX idx_orders_city ON orders_primary(city_standardized);
        CREATE INDEX idx_orders_store ON orders_primary(store_id);
        CREATE INDEX idx_orders_rider ON orders_primary(rider_id);
        CREATE INDEX idx_orders_hour ON orders_primary(order_hour_ist);
        CREATE INDEX idx_orders_night ON orders_primary(is_night_order);
        CREATE INDEX idx_orders_reconciliation ON orders_primary(requires_reconciliation);
        CREATE INDEX idx_orders_refund ON orders_primary(is_refund_record);
        CREATE INDEX idx_orders_original ON orders_primary(original_order_id);
        CREATE INDEX idx_customers_id ON customers_cleaned(customer_id);
        CREATE INDEX idx_stores_id ON stores_cleaned(store_id);
        CREATE INDEX idx_riders_id ON riders_cleaned(rider_id);
        CREATE INDEX idx_experiment_customer ON experiment_assignment_cleaned(customer_id);
        CREATE INDEX idx_rider_hour ON cost_rider_by_hour_cleaned(hour);
        CREATE INDEX idx_refund_id ON refund_events_by_id(refund_order_id);
        CREATE INDEX idx_refund_original ON refund_events_by_id(original_order_id);
        """
    )
    connection.commit()

    for table_name, file_name in SOURCE_FILES.items():
        source_count = source_counts[table_name]
        imported_count = connection.execute(
            f'SELECT COUNT(*) FROM "{table_name}"'
        ).fetchone()[0]
        if imported_count != source_count:
            raise ValueError(
                f"Import count mismatch for {table_name}: "
                f"{source_count} source vs {imported_count} imported"
            )

    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise ValueError(f"SQLite integrity check failed: {integrity}")

    connection.close()
    return source_counts


def format_sql(sql: str) -> str:
    return sql.strip() + "\n"


def execute_queries() -> tuple[dict[str, list[str]], dict[str, list[dict[str, object]]]]:
    SQL_DIR.mkdir(parents=True, exist_ok=True)
    parts = []
    for name, sql in QUERIES.items():
        parts.append(f"-- === {name} ===\n{format_sql(sql)}")
    SQL_PATH.write_text("\n".join(parts), encoding="utf-8")

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    headers_by_query: dict[str, list[str]] = {}
    results: dict[str, list[dict[str, object]]] = {}

    for name, sql in QUERIES.items():
        print(f"Executing {name}...", flush=True)
        cursor = connection.execute(sql)
        headers = [description[0] for description in cursor.description]
        rows = [dict(row) for row in cursor.fetchall()]
        headers_by_query[name] = headers
        results[name] = rows

        csv_path = RESULT_DIR / f"{name}.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)

    connection.close()
    return headers_by_query, results


def md_table(headers: list[str], rows: list[dict[str, object]]) -> str:
    if not rows:
        return "_No rows returned._"
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        values = []
        for header in headers:
            value = row.get(header)
            if value is None:
                values.append("N/A")
            elif isinstance(value, float):
                values.append(f"{value:,.4f}".rstrip("0").rstrip("."))
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def missing_and_duplicate_profile(table_name: str, file_name: str) -> dict[str, object]:
    path = PROCESSED / file_name
    headers: list[str] = []
    row_count = 0
    missing: dict[str, int] = {}
    key_counts: Counter[str] = Counter()
    primary_keys = {
        "orders_primary": "order_id",
        "customers_cleaned": "customer_id",
        "stores_cleaned": "store_id",
        "riders_cleaned": "rider_id",
        "experiment_assignment_cleaned": "customer_id",
        "cost_rider_by_hour_cleaned": "hour",
        "refund_events_by_id": "refund_order_id",
    }
    key = primary_keys[table_name]
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = list(reader.fieldnames or [])
        missing = {header: 0 for header in headers}
        for row in reader:
            row_count += 1
            for header in headers:
                value = row.get(header)
                if value is None or value.strip() == "":
                    missing[header] += 1
            key_value = row.get(key)
            if key_value is not None and key_value.strip():
                key_counts[key_value] += 1
    duplicate_key_values = sum(1 for count in key_counts.values() if count > 1)
    duplicate_extra_rows = sum(count - 1 for count in key_counts.values() if count > 1)
    return {
        "row_count": row_count,
        "columns": headers,
        "missing": missing,
        "primary_key": key,
        "duplicate_key_values": duplicate_key_values,
        "duplicate_extra_rows": duplicate_extra_rows,
    }


def generate_schema_report(source_counts: dict[str, int]) -> None:
    profiles = {
        table_name: missing_and_duplicate_profile(table_name, file_name)
        for table_name, file_name in SOURCE_FILES.items()
    }

    lines = [
        "# M3 Schema Reference",
        "",
        "## Scope",
        "",
        "This schema describes the cleaned M1 tables imported into the M3 SQLite",
        "database. It does not describe or modify raw datasets.",
        "",
        "## Imported Tables",
        "",
    ]
    for table_name in SOURCE_FILES:
        profile = profiles[table_name]
        lines.extend([
            f"### `{table_name}`",
            "",
            f"- Source CSV: `data/processed/{SOURCE_FILES[table_name]}`",
            f"- Imported row count: {source_counts[table_name]:,}",
            f"- Primary key / logical key: `{profile['primary_key']}`",
            f"- Duplicate key values: {profile['duplicate_key_values']:,}",
            f"- Duplicate extra rows: {profile['duplicate_extra_rows']:,}",
            "",
            "| Column | SQLite type | Missing values |",
            "| --- | --- | ---: |",
        ])
        for column in profile["columns"]:
            sqlite_type = TABLE_COLUMNS[table_name][column]
            missing_count = profile["missing"][column]
            lines.append(
                f"| `{column}` | `{sqlite_type}` | {missing_count:,} |"
            )
        lines.append("")

    lines.extend([
        "### `cost_sheet`",
        "",
        "- Source: `data/processed/cost_sheet.json`",
        "- Parameter primary key: `parameter`",
        "- SQLite types: `value_real REAL`, `value_text TEXT`",
        "- Values:",
        "",
        "| Parameter | Value |",
        "| --- | --- |",
    ])
    with (PROCESSED / "cost_sheet.json").open("r", encoding="utf-8") as handle:
        cost_sheet = json.load(handle)
    for key, value in cost_sheet.items():
        lines.append(f"| `{key}` | {value} |")

    lines.extend([
        "",
        "## Relationships",
        "",
        "- `orders_primary.customer_id` → `customers_cleaned.customer_id`",
        "- `orders_primary.store_id` → `stores_cleaned.store_id`",
        "- `orders_primary.rider_id` → `riders_cleaned.rider_id`",
        "- `orders_primary.order_id` → `refund_events_by_id.original_order_id`",
        "- `orders_primary.order_hour_ist` → `cost_rider_by_hour_cleaned.hour`",
        "- `orders_primary.customer_id` → `experiment_assignment_cleaned.customer_id`",
        "",
        "## Primary M3 Population Rules",
        "",
        "- Exclude test orders: `is_test_order = 0`",
        "- Exclude unresolved repeated IDs: `requires_reconciliation = 0`",
        "- Exclude refund rows from customer-order counts:",
        "  `is_refund_record = 0`",
        "- Customer-order statuses: `DELIVERED` and `CANCELLED`",
        "- Night: `is_night_order = 1`",
        "- Non-night: `is_night_order = 0`",
        "- Unknown: `is_night_order IS NULL`",
        "- Refund segment: original delivered order's `is_night_order`",
        "",
        "## Missing and Duplicate Notes",
        "",
        "Missing values are preserved as SQL NULL. They are never replaced by zero.",
        "Duplicate key counts above identify repeated logical keys, not exact",
        "duplicate source rows already handled by M1.",
        "",
    ])
    SCHEMA_PATH.write_text("\n".join(lines), encoding="utf-8")


def get_top_interpretation(name: str, headers: list[str], rows: list[dict[str, object]]) -> str:
    if not rows:
        return "No rows were returned for this query."
    if name == "01_cities_by_order_volume":
        first = rows[0]
        return f"**{first['city']}** has the highest eligible customer order volume with {first['order_volume']:,} orders."
    if name == "02_late_night_orders_by_city":
        first = rows[0]
        return f"**{first['city']}** has the highest late-night volume with {first['late_night_order_volume']:,} orders."
    if name == "03_night_vs_non_night":
        night = next((row for row in rows if row["time_segment"] == "night"), None)
        non_night = next((row for row in rows if row["time_segment"] == "non_night"), None)
        if night and non_night:
            return (
                f"Night orders account for {night['customer_orders']:,} eligible customer orders "
                f"and non-night orders for {non_night['customer_orders']:,}. "
                "Net revenue follows M2's delivered-order formula."
            )
    if name == "04_stores_by_order_volume":
        first = rows[0]
        return f"Store **{first['store_id']}** receives the highest volume with {first['order_volume']:,} eligible customer orders."
    if name == "05_orders_by_hour":
        first = rows[0]
        return f"IST hour **{first['ist_hour']}** has the highest eligible customer order volume with {first['order_volume']:,} orders."
    if name == "06_cancellation_rate_by_segment":
        parts = [
            f"{row['time_segment']} = {row['cancellation_rate_pct']:,.2f}%"
            for row in rows
        ]
        return "Cancellation rates: " + "; ".join(parts) + "."
    if name == "07_cancellation_rate_by_city":
        first = rows[0]
        return f"Among cities with at least 100 eligible customer orders, **{first['city']}** has the highest cancellation rate at {first['cancellation_rate_pct']:,.2f}%."
    if name == "08_average_order_value":
        night = next((row for row in rows if row["time_segment"] == "night"), None)
        non_night = next((row for row in rows if row["time_segment"] == "non_night"), None)
        if night and non_night:
            return (
                f"Night average delivered order value is INR {night['average_order_value']:,.2f}; "
                f"non-night is INR {non_night['average_order_value']:,.2f}."
            )
    if name == "09_refund_events":
        parts = [
            f"{row['refund_segment']} = {row['refund_events']:,}"
            for row in rows
        ]
        return "Eligible refund event counts by original delivered order segment: " + "; ".join(parts) + "."
    if name == "10_delivery_times":
        parts = []
        for row in rows:
            average = "N/A" if row["average_delivered_minutes"] is None else f"{row['average_delivered_minutes']:,.2f}"
            parts.append(f"{row['time_segment']} = {average} minutes")
        return "Observed average delivered times: " + "; ".join(parts) + "."
    if name == "11_rider_cost_by_hour":
        top = max(rows, key=lambda row: row["rider_cost_total"] if row["rider_cost_total"] is not None else float("-inf"))
        return f"Hour **{top['ist_hour']}** has the highest total rider cost in this delivered-order population: INR {top['rider_cost_total']:,.2f}."
    if name == "12_contribution_margin":
        available = [row for row in rows if row["contribution_margin_pct"] is not None]
        if available:
            night = next((row for row in available if row["time_segment"] == "night"), None)
            non_night = next((row for row in available if row["time_segment"] == "non_night"), None)
            if night and non_night:
                better = "night" if night["contribution_margin_pct"] > non_night["contribution_margin_pct"] else "non-night"
                better_row = night if better == "night" else non_night
                return f"The **{better}** segment has the better M2-style contribution margin percentage at {better_row['contribution_margin_pct']:,.2f}%."
    return "The result is shown in the table and should be interpreted within the stated data limitations."


def generate_report(
    source_counts: dict[str, int],
    headers_by_query: dict[str, list[str]],
    results: dict[str, list[dict[str, object]]],
) -> dict[str, bool]:
    questions = [
        "Which cities generate the highest number of orders?",
        "Which cities have the highest late-night order volume?",
        "Compare night vs non-night orders, GMV and revenue.",
        "Which stores receive the highest number of orders?",
        "Which hours generate the highest order volume?",
        "What is the cancellation rate for night vs non-night orders?",
        "Which cities have the highest cancellation rates?",
        "Compare average order value for night vs non-night orders.",
        "Analyze refund events and compare night vs non-night refunds.",
        "Compare delivery times between night and non-night orders.",
        "Analyze rider costs across different IST hours.",
        "Compare contribution margin between night and non-night orders.",
    ]

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    imported_counts = {
        table_name: connection.execute(
            f'SELECT COUNT(*) FROM "{table_name}"'
        ).fetchone()[0]
        for table_name in SOURCE_FILES
    }
    imported_counts["cost_sheet"] = connection.execute(
        "SELECT COUNT(*) FROM cost_sheet"
    ).fetchone()[0]
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    connection.close()

    validation = {
        "source_import_counts_match": all(
            source_counts[table_name] == imported_counts[table_name]
            for table_name in SOURCE_FILES
        ),
        "sqlite_integrity_pass": integrity == "ok",
        "all_queries_executed": len(results) == 12,
    }

    lines = [
        "# Zippto Night Owl - M3 SQL Business Analysis",
        "",
        "## 1. Project Objective",
        "",
        "This report answers 12 business questions using the cleaned M1 SQLite",
        "population and M2 unit-economics conventions.",
        "",
        "## 2. Dataset Overview",
        "",
        "The M3 database imports cleaned M1 order, customer, store, rider,",
        "experiment, rider-cost, refund-event, and cost-sheet data.",
        "",
        "| Table | Imported rows |",
        "| --- | ---: |",
    ]
    for table_name in SOURCE_FILES:
        lines.append(f"| `{table_name}` | {imported_counts[table_name]:,} |")
    lines.append("| `cost_sheet` | " + f"{imported_counts['cost_sheet']:,} |")

    lines.extend([
        "",
        "The detailed schema is documented in",
        "[M3 Schema Reference](m3_schema_reference.md).",
        "",
        "## 3. Database Structure",
        "",
        "- SQLite database: `data/processed/m3_sqlite.db`",
        "- Primary analytical table: `orders_primary`",
        "- Join tables: customers, stores, riders, experiment assignments,",
        "  rider-cost hours and refund-event summary",
        "- Indexes cover order IDs, status, city, store, rider, hour, night",
        "  classification, reconciliation, refunds and original refund linkage",
        "",
        "## 4. SQL Methodology",
        "",
        "- Test orders are excluded.",
        "- Unresolved repeated order IDs are excluded from primary financial analysis.",
        "- Refund records are excluded from customer-order counts.",
        "- Night means IST 00:00 inclusive through 04:00 exclusive.",
        "- Missing night classifications remain `unknown`; they are not converted",
        "  to non-night.",
        "- M2 net revenue uses 22% of delivered GMV minus delivered discount plus",
        "  delivered delivery fee.",
        "- M2 contribution margin is net revenue minus rider cost minus INR 7",
        "  packaging cost. Night-store cost is not allocated because required",
        "  launch-date/store-night data is missing.",
        "- Refund events use the linked original delivered order's IST classification",
        "  when the link is reliable.",
        "",
        "## 5. Business Questions and Results",
        "",
    ])

    names = list(QUERIES)
    for index, (name, question) in enumerate(zip(names, questions), start=1):
        sql = QUERIES[name].strip()
        headers = headers_by_query[name]
        rows = results[name]
        lines.extend([
            f"### {index}. {question}",
            "",
            "**Actual SQL result**",
            "",
            md_table(headers, rows),
            "",
            "**Business interpretation**",
            "",
            get_top_interpretation(name, headers, rows),
            "",
            "**SQL**",
            "",
            "```sql",
            sql,
            "```",
            "",
            "**Limitations**",
            "",
        ])
        if name == "03_night_vs_non_night":
            lines.append("- Unknown night classification is preserved as a separate segment.")
        elif name == "09_refund_events":
            lines.append("- Refund events remain unknown if the original delivered order cannot be linked reliably.")
        elif name == "11_rider_cost_by_hour":
            lines.append("- Rider lookup is global by IST hour and does not contain a city dimension.")
        elif name == "12_contribution_margin":
            lines.append("- Night-store cost is excluded because no complete store-night calendar or launch-date allocation is available.")
        else:
            lines.append("- Results describe observed data and do not establish causation.")
        lines.append("")

    lines.extend([
        "## 6. Key Findings",
        "",
        "The findings above are direct descriptions of the executed SQL results.",
        "No causal claims are made from descriptive comparisons.",
        "",
        "## 7. Data Limitations",
        "",
        "- Refund net-revenue reversal and original discount/fee treatment are not",
        "  confirmed by the cost sheet.",
        "- Night-store operating cost cannot be allocated without launch dates and",
        "  a store-night calendar.",
        "- Unresolved repeated IDs are excluded from primary financial results.",
        "- Missing values remain missing and are reported separately.",
        "- No causal inference is implied between time, city, store or experiment",
        "  characteristics and profitability.",
        "",
        "## 8. Final Validation",
        "",
        "| Check | Status |",
        "| --- | --- |",
        f"| Source-to-SQLite import counts match | {'PASS' if validation['source_import_counts_match'] else 'FAIL'} |",
        f"| SQLite integrity check | {'PASS' if validation['sqlite_integrity_pass'] else 'FAIL'} |",
        f"| All 12 queries executed | {'PASS' if validation['all_queries_executed'] else 'FAIL'} |",
        "",
        "## 9. Final Conclusion",
        "",
        "M3 has been completed using the cleaned M1 population and M2 accounting",
        "rules. Query results should be used for business observation, with the",
        "documented refund and night-store limitations.",
        "",
    ])

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return validation


def validate_against_m2(results: dict[str, list[dict[str, object]]]) -> dict[str, bool]:
    with (PROCESSED / "unit_economics_summary.csv").open(
        "r", encoding="utf-8", newline=""
    ) as handle:
        m2_row = next(csv.DictReader(handle))

    night_row = next(
        row for row in results["03_night_vs_non_night"]
        if row["time_segment"] == "night"
    )
    non_night_row = next(
        row for row in results["03_night_vs_non_night"]
        if row["time_segment"] == "non_night"
    )
    sql_gmv = float(night_row["total_gmv"]) + float(non_night_row["total_gmv"])
    sql_net = float(night_row["net_revenue"]) + float(non_night_row["net_revenue"])
    m2_gmv = float(m2_row["total_gmv"])
    m2_net = float(m2_row["net_revenue"])

    cm_rows = results["12_contribution_margin"]
    cm_night = next(row for row in cm_rows if row["time_segment"] == "night")
    cm_non_night = next(
        row for row in cm_rows if row["time_segment"] == "non_night"
    )
    sql_cm = float(cm_night["contribution_margin"]) + float(
        cm_non_night["contribution_margin"]
    )
    m2_cm = float(m2_row["contribution_margin"])

    return {
        "gmv_matches_m2": abs(sql_gmv - m2_gmv) < 0.01,
        "net_revenue_matches_m2": abs(sql_net - m2_net) < 0.01,
        "contribution_margin_matches_m2": abs(sql_cm - m2_cm) < 0.01,
    }


def main() -> None:
    source_counts = create_database()
    generate_schema_report(source_counts)
    headers_by_query, results = execute_queries()
    report_validation = generate_report(source_counts, headers_by_query, results)
    m2_validation = validate_against_m2(results)

    connection = sqlite3.connect(DB_PATH)
    table_counts = {
        table_name: connection.execute(
            f'SELECT COUNT(*) FROM "{table_name}"'
        ).fetchone()[0]
        for table_name in SOURCE_FILES
    }
    table_counts["cost_sheet"] = connection.execute(
        "SELECT COUNT(*) FROM cost_sheet"
    ).fetchone()[0]
    connection.close()

    print(
        json.dumps(
            {
                "database": str(DB_PATH),
                "table_counts": table_counts,
                "query_status": {
                    f"q{index:02d}": "PASS"
                    for index in range(1, 13)
                },
                "report_validation": report_validation,
                "m2_cross_checks": m2_validation,
            },
            indent=2,
            ensure_ascii=True,
        )
    )


if __name__ == "__main__":
    main()
