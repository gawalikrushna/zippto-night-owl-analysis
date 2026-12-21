"""Build auditable, non-destructive cleaned datasets for Zippto Night Owl."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIRECTORY = PROJECT_ROOT / "data"
PROCESSED_DIRECTORY = DATA_DIRECTORY / "processed"
REPORT_PATH = PROJECT_ROOT / "reports" / "data_quality_final_report.md"
IST_TIMEZONE = "Asia/Kolkata"

# This default is supported by the 1,547 matched app/legacy_pos timestamps
# described in reports/data_quality_investigation.md. It remains configurable.
DEFAULT_APP_NAIVE_TIMEZONE = "Asia/Kolkata"

# Include each observed spelling explicitly. Lookup is case-insensitive and
# ignores surrounding spaces, while the original city value remains unchanged.
CITY_MAPPING = {
    "Bengaluru": "Bengaluru",
    "bengaluru ": "Bengaluru",
    "Bangalore": "Bengaluru",
    "BLR": "Bengaluru",
    "Mumbai": "Mumbai",
    "Bombay": "Mumbai",
    "mumbai": "Mumbai",
    "Gurugram": "Gurugram",
    "Gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "Hyderabad": "Hyderabad",
    "hyderabad ": "Hyderabad",
    "Hyd": "Hyderabad",
}
CITY_LOOKUP = {
    raw_city.strip().casefold(): canonical_city
    for raw_city, canonical_city in CITY_MAPPING.items()
}
TIMEZONE_SUFFIX_PATTERN = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})$", re.IGNORECASE)

ORDER_REQUIRED_COLUMNS = {
    "order_id",
    "created_at",
    "source_system",
    "status",
    "is_test",
    "delivered_minutes",
}
GENERATED_ORDER_COLUMNS = {
    "source_row_number",
    "had_exact_duplicate_copy",
    "city_standardized",
    "city_mapping_status",
    "order_id_repeated_in_source",
    "has_repeated_order_id_after_exact_dedup",
    "requires_reconciliation",
    "created_at_ist",
    "timestamp_conversion_status",
    "order_date_ist",
    "order_hour_ist",
    "is_night_order",
    "is_test_order",
    "is_refund_record",
    "original_order_id",
    "refund_link_status",
    "counts_as_new_customer_order",
}


def sha256_file(path: Path) -> str:
    """Return a file's SHA-256 digest without loading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(path: Path) -> pd.DataFrame:
    """Read a source CSV; all writes go to the processed directory."""
    return pd.read_csv(path, low_memory=False)


def validate_new_columns(
    frame: pd.DataFrame, new_columns: set[str], path: Path
) -> None:
    """Avoid overwriting a source column with a generated field."""
    conflicts = sorted(set(frame.columns) & new_columns)
    if conflicts:
        raise ValueError(
            f"{path.name} already contains generated column(s): "
            + ", ".join(conflicts)
        )


def get_exact_duplicate_masks(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Identify exact full-row copies using only the source columns."""
    remove_mask = frame.duplicated(keep="first")
    group_mask = frame.duplicated(keep=False)
    return remove_mask, group_mask


def standardize_city_values(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Return standardized city values and an explanation for each value."""
    normalized = values.astype("string").str.strip().str.casefold()
    mapped = normalized.map(CITY_LOOKUP)
    standardized = mapped.where(mapped.notna(), values.astype("string"))

    status = pd.Series("unmapped_retained", index=values.index, dtype="string")
    status.loc[values.isna()] = "missing"
    status.loc[mapped.notna()] = "mapped"
    already_canonical = mapped.notna() & values.astype("string").eq(mapped)
    status.loc[already_canonical.fillna(False)] = "already_canonical"
    return standardized.astype("string"), status


def add_city_columns(frame: pd.DataFrame) -> None:
    """Add standardized city and mapping status without changing `city`."""
    if "city" not in frame.columns:
        return
    frame["city_standardized"], frame["city_mapping_status"] = (
        standardize_city_values(frame["city"])
    )


def parse_order_timestamps(
    frame: pd.DataFrame, app_naive_timezone: str
) -> None:
    """Add IST timestamps while treating aware and naive inputs separately."""
    raw_values = frame["created_at"].astype("string")
    has_explicit_offset = raw_values.str.contains(
        TIMEZONE_SUFFIX_PATTERN, na=False
    )
    source_system = frame["source_system"].astype("string").str.casefold()
    app_naive = (
        raw_values.notna()
        & ~has_explicit_offset
        & source_system.eq("app").fillna(False)
    )
    other_naive = raw_values.notna() & ~has_explicit_offset & ~app_naive

    local_times = pd.Series(
        pd.NaT,
        index=frame.index,
        dtype=f"datetime64[ns, {IST_TIMEZONE}]",
    )
    conversion_status = pd.Series(
        "unresolved_naive_timezone", index=frame.index, dtype="string"
    )
    conversion_status.loc[raw_values.isna()] = "timestamp_missing"

    # utc=True is used only for strings that explicitly contain a timezone.
    explicit_values = raw_values.loc[has_explicit_offset]
    if not explicit_values.empty:
        parsed_utc = pd.to_datetime(
            explicit_values, format="mixed", errors="coerce", utc=True
        )
        converted_ist = parsed_utc.dt.tz_convert(IST_TIMEZONE)
        local_times.loc[converted_ist.index] = converted_ist
        conversion_status.loc[parsed_utc.index] = "timestamp_unparseable"
        conversion_status.loc[parsed_utc.index[parsed_utc.notna()]] = (
            "explicit_offset_converted_to_Asia/Kolkata"
        )

    # App timestamps have no offset. Localize them using the configurable
    # assumption, then convert to the project's common Asia/Kolkata timezone.
    app_values = raw_values.loc[app_naive]
    if not app_values.empty:
        parsed_naive = pd.to_datetime(
            app_values, format="mixed", errors="coerce"
        )
        localized = parsed_naive.dt.tz_localize(
            app_naive_timezone, ambiguous="NaT", nonexistent="NaT"
        )
        converted_ist = localized.dt.tz_convert(IST_TIMEZONE)
        local_times.loc[converted_ist.index] = converted_ist
        conversion_status.loc[parsed_naive.index] = "timestamp_unparseable"
        unresolved_local_time = parsed_naive.notna() & localized.isna()
        conversion_status.loc[
            parsed_naive.index[unresolved_local_time]
        ] = "ambiguous_or_nonexistent_local_time"
        conversion_status.loc[converted_ist.index[converted_ist.notna()]] = (
            f"app_naive_assumed_{app_naive_timezone}"
        )

    conversion_status.loc[other_naive] = "unresolved_naive_timezone"
    frame["created_at_ist"] = local_times
    frame["timestamp_conversion_status"] = conversion_status
    frame["order_date_ist"] = local_times.dt.strftime("%Y-%m-%d").astype("string")
    frame["order_hour_ist"] = local_times.dt.hour.astype("Int64")
    frame["is_night_order"] = frame["order_hour_ist"].lt(4).astype("boolean")


def add_order_flags(
    frame: pd.DataFrame, raw: pd.DataFrame, duplicate_group_mask: pd.Series
) -> None:
    """Add source-repeat, test, refund, and reconciliation flags."""
    repeated_rows = raw.loc[duplicate_group_mask]
    unique_records_per_id = (
        repeated_rows.drop_duplicates()
        .groupby("order_id", dropna=False, sort=False)
        .size()
    )
    nonidentical_ids = set(unique_records_per_id[unique_records_per_id > 1].index)

    frame["order_id_repeated_in_source"] = frame["order_id"].isin(
        repeated_rows["order_id"].dropna().unique()
    )
    frame["requires_reconciliation"] = frame["order_id"].isin(nonidentical_ids)

    test_values = (
        frame["is_test"]
        .astype("string")
        .str.strip()
        .str.casefold()
    )
    frame["is_test_order"] = test_values.isin({"true", "1", "yes", "y"}).fillna(
        False
    )

    status = frame["status"].astype("string").str.strip().str.upper()
    frame["is_refund_record"] = status.eq("REFUNDED").fillna(False)
    order_ids = frame["order_id"].astype("string")
    has_refund_suffix = order_ids.str.endswith("-R", na=False)
    valid_refund_id = frame["is_refund_record"] & has_refund_suffix

    original_order_ids = pd.Series(pd.NA, index=frame.index, dtype="string")
    original_order_ids.loc[valid_refund_id] = order_ids.loc[
        valid_refund_id
    ].str.replace(r"-R$", "", regex=True)
    frame["original_order_id"] = original_order_ids

    delivered_ids = set(
        frame.loc[status.eq("DELIVERED"), "order_id"].dropna().astype(str)
    )
    refund_link_status = pd.Series(
        "not_refund_record", index=frame.index, dtype="string"
    )
    refund_link_status.loc[frame["is_refund_record"] & ~has_refund_suffix] = (
        "refund_suffix_missing"
    )
    linked = valid_refund_id & original_order_ids.isin(delivered_ids)
    refund_link_status.loc[valid_refund_id & ~linked] = (
        "original_delivered_order_not_found"
    )
    refund_link_status.loc[linked] = "linked_to_delivered_order"
    frame["refund_link_status"] = refund_link_status

    # Refund and test rows are events/data to retain, not new customer orders.
    frame["counts_as_new_customer_order"] = ~(
        frame["is_refund_record"] | frame["is_test_order"]
    )


def build_refund_event_summary(refund_records: pd.DataFrame) -> pd.DataFrame:
    """Create one countable row per refund ID without hiding source records."""
    summary_rows: list[dict[str, Any]] = []
    monetary_columns = ("gmv", "discount", "delivery_fee")

    for refund_id, group in refund_records.groupby("order_id", sort=True):
        monetary_values: dict[str, Any] = {}
        consistency: dict[str, bool] = {}
        for column in monetary_columns:
            values = group[column]
            is_consistent = values.nunique(dropna=False) == 1
            consistency[column] = bool(is_consistent)
            monetary_values[column] = (
                values.iloc[0] if is_consistent and pd.notna(values.iloc[0]) else pd.NA
            )

        amount_conflict = not all(consistency.values())
        repeated_id = len(group) > 1
        summary_rows.append(
            {
                "refund_order_id": refund_id,
                "original_order_id": group["original_order_id"].iloc[0],
                "source_row_count": len(group),
                "source_row_numbers": ", ".join(
                    str(value)
                    for value in sorted(group["source_row_number"].astype(int))
                ),
                "source_systems": ", ".join(
                    sorted(group["source_system"].dropna().astype(str).unique())
                ),
                "observed_cities": json.dumps(
                    sorted(group["city"].dropna().astype(str).unique()),
                    ensure_ascii=True,
                ),
                "refund_gmv": monetary_values["gmv"],
                "gmv_consistent": consistency["gmv"],
                "refund_discount": monetary_values["discount"],
                "discount_consistent": consistency["discount"],
                "refund_delivery_fee": monetary_values["delivery_fee"],
                "delivery_fee_consistent": consistency["delivery_fee"],
                "has_repeated_refund_id": repeated_id,
                "requires_reconciliation": bool(
                    group["requires_reconciliation"].any()
                ),
                "had_exact_duplicate_copy": bool(
                    group["had_exact_duplicate_copy"].any()
                ),
                "refund_link_status": (
                    group["refund_link_status"].iloc[0]
                    if group["refund_link_status"].nunique(dropna=False) == 1
                    else "conflicting_link_status"
                ),
                "counts_as_new_customer_order": False,
                "requires_amount_review": amount_conflict,
                "event_summary_status": (
                    "amount_conflict_review"
                    if amount_conflict
                    else (
                        "same_amount_grouped_once"
                        if repeated_id
                        else "single_source_row"
                    )
                ),
            }
        )

    return pd.DataFrame(summary_rows)


def json_safe_value(value: Any) -> Any:
    """Convert pandas values into values supported by JSON."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.isoformat()
    return value


def build_duplicate_quarantine(
    file_name: str,
    raw: pd.DataFrame,
    remove_mask: pd.Series,
    source_row_numbers: pd.Series,
) -> list[dict[str, Any]]:
    """Keep the original values and row position of every removed exact copy."""
    quarantine: list[dict[str, Any]] = []
    key_column = next(
        (
            column
            for column in ("order_id", "customer_id", "store_id", "rider_id")
            if column in raw.columns
        ),
        None,
    )
    for index in raw.index[remove_mask]:
        record = raw.loc[index]
        record_key = record[key_column] if key_column else pd.NA
        original_values = {
            column: json_safe_value(value)
            for column, value in record.items()
        }
        quarantine.append(
            {
                "source_file": file_name,
                "source_row_number": int(source_row_numbers.loc[index]),
                "record_key": record_key,
                "reason": (
                    "Exact full-row duplicate of an earlier source row; "
                    "excluded from cleaned tables and preserved here."
                ),
                "original_row_json": json.dumps(
                    original_values, ensure_ascii=True, allow_nan=False
                ),
            }
        )
    return quarantine


def append_note(notes: pd.Series, mask: pd.Series, note: str) -> None:
    """Add a short, row-specific explanation to the cleaning log."""
    notes.loc[mask] = notes.loc[mask] + "; " + note


def build_decision_log(
    file_name: str,
    enriched: pd.DataFrame,
    remove_mask: pd.Series,
    is_order_table: bool = False,
) -> pd.DataFrame:
    """Create one decision-log row for each source CSV row."""
    index = enriched.index
    record_key_column = next(
        (
            column
            for column in ("order_id", "customer_id", "store_id", "rider_id")
            if column in enriched.columns
        ),
        None,
    )
    record_key = (
        enriched[record_key_column].astype("string")
        if record_key_column
        else pd.Series(pd.NA, index=index, dtype="string")
    )
    notes = pd.Series(
        "Retained after the exact full-row duplicate check.",
        index=index,
        dtype="string",
    )
    notes.loc[remove_mask] = (
        "Exact full-row duplicate; excluded from cleaned tables and preserved "
        "in the duplicate quarantine."
    )

    city_original = (
        enriched["city"].astype("string")
        if "city" in enriched.columns
        else pd.Series(pd.NA, index=index, dtype="string")
    )
    city_standardized = (
        enriched["city_standardized"]
        if "city_standardized" in enriched.columns
        else pd.Series(pd.NA, index=index, dtype="string")
    )
    city_status = (
        enriched["city_mapping_status"]
        if "city_mapping_status" in enriched.columns
        else pd.Series(pd.NA, index=index, dtype="string")
    )
    city_changed = city_status.eq("mapped").fillna(False)
    append_note(notes, city_changed, "standardized city; original city preserved")

    log = pd.DataFrame(
        {
            "source_file": file_name,
            "source_row_number": enriched["source_row_number"],
            "record_key": record_key,
            "exact_duplicate_removed": remove_mask.astype(bool),
            "had_exact_duplicate_copy": enriched["had_exact_duplicate_copy"],
            "retained_in_cleaned_dataset": ~remove_mask,
            "retained_in_primary_orders": pd.NA,
            "retained_in_test_orders": pd.NA,
            "retained_in_refund_records": pd.NA,
            "city_original": city_original,
            "city_standardized": city_standardized,
            "city_mapping_status": city_status,
            "created_at_original": (
                enriched["created_at"].astype("string")
                if "created_at" in enriched.columns
                else pd.Series(pd.NA, index=index, dtype="string")
            ),
            "created_at_ist": (
                enriched["created_at_ist"].astype("string")
                if "created_at_ist" in enriched.columns
                else pd.Series(pd.NA, index=index, dtype="string")
            ),
            "timestamp_conversion_status": (
                enriched["timestamp_conversion_status"]
                if "timestamp_conversion_status" in enriched.columns
                else pd.Series(pd.NA, index=index, dtype="string")
            ),
            "order_id_repeated_in_source": pd.NA,
            "requires_reconciliation": pd.NA,
            "is_test_order": pd.NA,
            "is_refund_record": pd.NA,
            "original_order_id": pd.NA,
            "refund_link_status": pd.NA,
            "counts_as_new_customer_order": pd.NA,
            "delivered_minutes_missing": pd.NA,
            "decision_summary": notes,
        },
        index=index,
    )

    if not is_order_table:
        return log

    log["retained_in_primary_orders"] = (
        ~enriched["is_test_order"] & ~remove_mask
    )
    log["retained_in_test_orders"] = (
        enriched["is_test_order"] & ~remove_mask
    )
    log["retained_in_refund_records"] = (
        enriched["is_refund_record"] & ~remove_mask
    )
    for column in (
        "order_id_repeated_in_source",
        "requires_reconciliation",
        "is_test_order",
        "is_refund_record",
        "original_order_id",
        "refund_link_status",
        "counts_as_new_customer_order",
    ):
        log[column] = enriched[column]
    log["delivered_minutes_missing"] = enriched["delivered_minutes"].isna()

    append_note(
        notes,
        enriched["timestamp_conversion_status"].str.startswith(
            "app_naive_assumed_", na=False
        ),
        "app-naive timestamp localized using the configured timezone assumption",
    )
    append_note(
        notes,
        enriched["timestamp_conversion_status"].eq(
            "explicit_offset_converted_to_Asia/Kolkata"
        ),
        "explicit-offset timestamp converted to Asia/Kolkata",
    )
    append_note(
        notes,
        enriched["requires_reconciliation"],
        "non-identical repeated order ID; retained and flagged for reconciliation",
    )
    append_note(
        notes,
        enriched["is_test_order"],
        "test order; retained in test output and excluded from primary output",
    )
    append_note(
        notes,
        enriched["is_refund_record"],
        "refund event; retained, linked where possible, not a new customer order",
    )
    append_note(
        notes,
        enriched["delivered_minutes"].isna(),
        "delivered_minutes missing; retained without replacing with zero",
    )
    log["decision_summary"] = notes
    return log


def add_source_row_numbers(frame: pd.DataFrame) -> pd.Series:
    """Return CSV row positions, including the header as row one."""
    return pd.Series(range(2, len(frame) + 2), index=frame.index, dtype="int64")


def process_regular_csv(
    path: Path, output_directory: Path
) -> tuple[dict[str, Any], pd.DataFrame, list[dict[str, Any]]]:
    """Clean an ordinary CSV table without changing its source columns."""
    raw = read_csv(path)
    validate_new_columns(
        raw,
        {"source_row_number", "had_exact_duplicate_copy"}
        | ({"city_standardized", "city_mapping_status"} if "city" in raw else set()),
        path,
    )
    remove_mask, duplicate_group_mask = get_exact_duplicate_masks(raw)
    source_rows = add_source_row_numbers(raw)

    enriched = raw.copy()
    enriched["source_row_number"] = source_rows
    enriched["had_exact_duplicate_copy"] = duplicate_group_mask
    add_city_columns(enriched)
    cleaned = enriched.loc[~remove_mask].copy()

    output_path = output_directory / f"{path.stem}_cleaned.csv"
    cleaned.to_csv(output_path, index=False)
    decision_log = build_decision_log(path.name, enriched, remove_mask)
    quarantine = build_duplicate_quarantine(
        path.name, raw, remove_mask, source_rows
    )

    city_changed_before = 0
    city_changed_after = 0
    city_unmapped_after = 0
    if "city" in raw.columns:
        _, raw_city_status = standardize_city_values(raw["city"])
        city_changed_before = int(raw_city_status.eq("mapped").sum())
        city_changed_after = int(
            cleaned["city_mapping_status"].eq("mapped").sum()
        )
        city_unmapped_after = int(
            cleaned["city_mapping_status"].eq("unmapped_retained").sum()
        )

    summary = {
        "file_name": path.name,
        "output_name": output_path.name,
        "rows_before": len(raw),
        "exact_duplicates_removed": int(remove_mask.sum()),
        "rows_after": len(cleaned),
        "city_changed_before": city_changed_before,
        "city_changed_after": city_changed_after,
        "city_unmapped_after": city_unmapped_after,
        "original_columns": list(raw.columns),
        "cleaned_frame": cleaned,
    }
    return summary, decision_log, quarantine


def process_orders(
    path: Path,
    output_directory: Path,
    app_naive_timezone: str,
) -> tuple[dict[str, Any], pd.DataFrame, list[dict[str, Any]]]:
    """Prepare orders and the primary, test, and refund views."""
    raw = read_csv(path)
    missing_columns = sorted(ORDER_REQUIRED_COLUMNS - set(raw.columns))
    if missing_columns:
        raise ValueError(
            "orders.csv is missing required columns: " + ", ".join(missing_columns)
        )
    validate_new_columns(raw, GENERATED_ORDER_COLUMNS, path)

    remove_mask, duplicate_group_mask = get_exact_duplicate_masks(raw)
    source_rows = add_source_row_numbers(raw)
    enriched = raw.copy()
    enriched["source_row_number"] = source_rows
    enriched["had_exact_duplicate_copy"] = duplicate_group_mask
    add_city_columns(enriched)
    add_order_flags(enriched, raw, raw["order_id"].duplicated(keep=False))
    parse_order_timestamps(enriched, app_naive_timezone)

    clean_orders = enriched.loc[~remove_mask].copy()
    clean_orders["has_repeated_order_id_after_exact_dedup"] = (
        clean_orders["order_id"].duplicated(keep=False)
    )
    primary_orders = clean_orders.loc[~clean_orders["is_test_order"]].copy()
    test_orders = clean_orders.loc[clean_orders["is_test_order"]].copy()
    refund_records = clean_orders.loc[clean_orders["is_refund_record"]].copy()

    output_paths = {
        "all_orders": output_directory / "orders_all_cleaned.csv",
        "primary_orders": output_directory / "orders_primary.csv",
        "test_orders": output_directory / "test_orders.csv",
        "refund_records": output_directory / "refund_records.csv",
        "refund_event_summary": output_directory / "refund_events_by_id.csv",
    }
    refund_event_summary = build_refund_event_summary(refund_records)
    clean_orders.to_csv(output_paths["all_orders"], index=False)
    primary_orders.to_csv(output_paths["primary_orders"], index=False)
    test_orders.to_csv(output_paths["test_orders"], index=False)
    refund_records.to_csv(output_paths["refund_records"], index=False)
    refund_event_summary.to_csv(
        output_paths["refund_event_summary"], index=False
    )

    decision_log = build_decision_log(
        path.name, enriched, remove_mask, is_order_table=True
    )
    quarantine = build_duplicate_quarantine(
        path.name, raw, remove_mask, source_rows
    )

    raw_status = raw["status"].astype("string").str.strip().str.upper()
    test_mask = enriched["is_test_order"]
    refund_mask = enriched["is_refund_record"]
    raw_duplicate_ids = raw.loc[
        raw["order_id"].duplicated(keep=False), "order_id"
    ]
    unresolved_rows = int(enriched["requires_reconciliation"].sum())
    city_changed_before = 0
    city_changed_after = 0
    city_unmapped_after = 0
    if "city" in raw.columns:
        _, raw_city_status = standardize_city_values(raw["city"])
        city_changed_before = int(raw_city_status.eq("mapped").sum())
        city_changed_after = int(
            clean_orders["city_mapping_status"].eq("mapped").sum()
        )
        city_unmapped_after = int(
            clean_orders["city_mapping_status"].eq("unmapped_retained").sum()
        )

    summary = {
        "file_name": path.name,
        "output_name": output_paths["all_orders"].name,
        "rows_before": len(raw),
        "exact_duplicates_removed": int(remove_mask.sum()),
        "rows_after": len(clean_orders),
        "city_changed_before": city_changed_before,
        "city_changed_after": city_changed_after,
        "city_unmapped_after": city_unmapped_after,
        "original_columns": list(raw.columns),
        "raw_frame": raw,
        "enriched_raw": enriched,
        "cleaned_frame": clean_orders,
        "primary_frame": primary_orders,
        "test_frame": test_orders,
        "refund_frame": refund_records,
        "refund_event_summary": refund_event_summary,
        "output_paths": output_paths,
        "raw_status": raw_status,
        "test_mask": test_mask,
        "refund_mask": refund_mask,
        "repeated_ids": raw_duplicate_ids,
        "unresolved_reconciliation_rows": unresolved_rows,
        "raw_test_rows": int(test_mask.sum()),
        "clean_test_rows": len(test_orders),
        "raw_refund_rows": int(refund_mask.sum()),
        "clean_refund_rows": len(refund_records),
        "raw_refund_ids": int(
            raw.loc[raw_status.eq("REFUNDED"), "order_id"].nunique()
        ),
        "clean_refund_ids": int(refund_records["order_id"].nunique()),
        "missing_minutes_before": int(raw["delivered_minutes"].isna().sum()),
        "missing_minutes_after": int(
            clean_orders["delivered_minutes"].isna().sum()
        ),
        "timestamp_status_before": enriched[
            "timestamp_conversion_status"
        ].value_counts(dropna=False).to_dict(),
        "timestamp_status_after": clean_orders[
            "timestamp_conversion_status"
        ].value_counts(dropna=False).to_dict(),
        "raw_unique_order_ids": int(raw["order_id"].nunique()),
        "clean_unique_order_ids": int(clean_orders["order_id"].nunique()),
        "raw_repeated_id_groups": int(raw_duplicate_ids.nunique()),
        "clean_repeated_id_groups": int(
            clean_orders.loc[
                clean_orders["has_repeated_order_id_after_exact_dedup"],
                "order_id",
            ].nunique()
        ),
        "clean_reconciliation_rows": int(
            clean_orders["requires_reconciliation"].sum()
        ),
        "night_orders_after": int(clean_orders["is_night_order"].sum()),
        "refund_links": refund_records["refund_link_status"].value_counts(
            dropna=False
        ).to_dict(),
        "refund_amount_conflicts": int(
            refund_event_summary["requires_amount_review"].sum()
        ),
    }
    return summary, decision_log, quarantine


def check_city_values(frame: pd.DataFrame) -> bool:
    """Check that the standardized column matches the explicit mapping."""
    if "city" not in frame.columns:
        return True
    expected, _ = standardize_city_values(frame["city"])
    actual = frame["city_standardized"].astype("string")
    return bool(actual.equals(expected.astype("string")))


def build_validation_results(
    input_hashes_before: dict[Path, str],
    input_files: list[Path],
    output_directory: Path,
    table_summaries: list[dict[str, Any]],
    orders: dict[str, Any],
    decision_log: pd.DataFrame,
    duplicate_quarantine: pd.DataFrame,
) -> list[dict[str, str]]:
    """Run invariant checks and return a readable validation summary."""
    raw_orders = orders["raw_frame"]
    clean_orders = orders["cleaned_frame"]
    primary_orders = orders["primary_frame"]
    test_orders = orders["test_frame"]
    refund_records = orders["refund_frame"]
    refund_event_summary = orders["refund_event_summary"]

    all_csv_rows_match = all(
        item["rows_after"]
        == item["rows_before"] - item["exact_duplicates_removed"]
        for item in table_summaries
    )
    exact_duplicates_gone = all(
        item["cleaned_frame"][item["original_columns"]].duplicated().sum() == 0
        for item in table_summaries
    )
    source_columns_preserved = all(
        set(item["original_columns"]).issubset(item["cleaned_frame"].columns)
        for item in table_summaries
    )
    quarantine_complete = len(duplicate_quarantine) == sum(
        item["exact_duplicates_removed"] for item in table_summaries
    )
    unique_ids_preserved = (
        orders["raw_unique_order_ids"] == orders["clean_unique_order_ids"]
    )
    # Exact duplicate pairs have the same ID, so the precise expected value is
    # checked by rebuilding the non-identical repeated-ID set from source rows.
    raw_repeated = raw_orders.loc[
        raw_orders["order_id"].duplicated(keep=False)
    ].drop_duplicates()
    expected_repeated_groups = int(
        (raw_repeated.groupby("order_id").size() > 1).sum()
    )
    repeated_ids_flagged = (
        orders["clean_repeated_id_groups"] == expected_repeated_groups
    )
    no_test_orders_in_primary = not primary_orders["is_test_order"].any()
    test_output_is_test_only = bool(
        test_orders.empty or test_orders["is_test_order"].all()
    )
    order_outputs_partitioned = (
        set(primary_orders["source_row_number"]).isdisjoint(
            set(test_orders["source_row_number"])
        )
        and len(primary_orders) + len(test_orders) == len(clean_orders)
    )

    city_checks = all(
        check_city_values(item["cleaned_frame"])
        and item["city_unmapped_after"] == 0
        for item in table_summaries
        if "city" in item["original_columns"]
    )

    expected_hours = clean_orders["created_at_ist"].dt.hour.astype("Int64")
    expected_night = expected_hours.lt(4).astype("boolean")
    time_values_match = (
        clean_orders["order_hour_ist"].equals(expected_hours)
        and clean_orders["is_night_order"].equals(expected_night)
        and clean_orders["order_date_ist"].equals(
            clean_orders["created_at_ist"]
            .dt.strftime("%Y-%m-%d")
            .astype("string")
        )
    )
    known_timestamps_converted = not clean_orders[
        "timestamp_conversion_status"
    ].isin(
        {
            "timestamp_unparseable",
            "unresolved_naive_timezone",
            "ambiguous_or_nonexistent_local_time",
        }
    ).any()

    all_refunds_linked = bool(
        refund_records.empty
        or refund_records["refund_link_status"]
        .eq("linked_to_delivered_order")
        .all()
    )
    refunds_not_counted_as_orders = bool(
        refund_records.empty
        or (~refund_records["counts_as_new_customer_order"]).all()
    )
    one_summary_row_per_refund_id = (
        not refund_event_summary["refund_order_id"].duplicated().any()
        and len(refund_event_summary) == refund_records["order_id"].nunique()
    )
    conflicting_amounts_are_unset = True
    for column, consistency_column in (
        ("refund_gmv", "gmv_consistent"),
        ("refund_discount", "discount_consistent"),
        ("refund_delivery_fee", "delivery_fee_consistent"),
    ):
        conflicting = ~refund_event_summary[consistency_column]
        if conflicting.any() and refund_event_summary.loc[
            conflicting, column
        ].notna().any():
            conflicting_amounts_are_unset = False
    missing_values_preserved = (
        orders["missing_minutes_after"]
        == int(
            raw_orders.loc[
                ~raw_orders.duplicated(keep="first"), "delivered_minutes"
            ].isna().sum()
        )
    )

    current_hashes = {path: sha256_file(path) for path in input_files}
    sources_unchanged = current_hashes == input_hashes_before
    json_copy_checks = all(
        (output_directory / path.name).is_file()
        and sha256_file(path) == sha256_file(output_directory / path.name)
        for path in input_files
        if path.suffix.lower() == ".json"
    )

    results = [
        {
            "check": "CSV row counts and exact-duplicate quarantine",
            "status": "PASS"
            if all_csv_rows_match and exact_duplicates_gone and quarantine_complete
            else "FAIL",
            "details": (
                "Cleaned row counts equal source rows minus exact full-row "
                "copies; removed copies are preserved in quarantine."
            ),
        },
        {
            "check": "Original columns and distinct order IDs",
            "status": "PASS"
            if source_columns_preserved and unique_ids_preserved
            else "FAIL",
            "details": (
                f"All source columns remain, and distinct order IDs stay at "
                f"{orders['clean_unique_order_ids']:,}; non-identical repeats "
                "remain flagged."
            ),
        },
        {
            "check": "Repeated-ID reconciliation flags",
            "status": "PASS" if repeated_ids_flagged else "FAIL",
            "details": (
                f"{orders['clean_repeated_id_groups']:,} non-identical repeated "
                "IDs remain in the cleaned orders and are not removed."
            ),
        },
        {
            "check": "City mapping and original city preservation",
            "status": "PASS" if city_checks else "FAIL",
            "details": (
                "Standardized values match the explicit mapping; original city "
                "columns remain and no current source city is unmapped."
            ),
        },
        {
            "check": "Timezone conversion and night-hour derivation",
            "status": "PASS"
            if time_values_match and known_timestamps_converted
            else "WARN",
            "details": (
                "Order date/hour/night fields match created_at_ist. Any "
                "unparseable or unresolved timestamps remain visible by status."
            ),
        },
        {
            "check": "Test-order separation",
            "status": "PASS"
            if no_test_orders_in_primary
            and test_output_is_test_only
            and order_outputs_partitioned
            else "FAIL",
            "details": (
                "Primary and test outputs are disjoint, and together contain "
                "all exact-deduplicated order rows."
            ),
        },
        {
            "check": "Refund linkage and unique-ID event summary",
            "status": "PASS"
            if all_refunds_linked
            and refunds_not_counted_as_orders
            and one_summary_row_per_refund_id
            and conflicting_amounts_are_unset
            else "WARN",
            "details": (
                f"Refund rows remain available; the event summary has "
                f"{len(refund_event_summary):,} rows for distinct refund IDs. "
                "Conflicting amounts, if any, are left unset for review."
            ),
        },
        {
            "check": "Missing delivered_minutes preservation",
            "status": "PASS" if missing_values_preserved else "FAIL",
            "details": (
                "Missing values remain missing after exact duplicate handling; "
                "no missing duration was replaced with zero."
            ),
        },
        {
            "check": "Original dataset SHA-256 and JSON copies",
            "status": "PASS" if sources_unchanged and json_copy_checks else "FAIL",
            "details": (
                f"All {len(input_files)} source files have unchanged hashes; "
                "JSON files in processed/ are byte-for-byte copies."
            ),
        },
        {
            "check": "Row-level cleaning decision log",
            "status": "PASS"
            if len(decision_log) >= sum(item["rows_before"] for item in table_summaries)
            else "FAIL",
            "details": (
                "Each CSV source row has a logged decision; exact duplicate "
                "source values are also preserved in the quarantine."
            ),
        },
    ]
    return results


def build_final_report(
    table_summaries: list[dict[str, Any]],
    orders: dict[str, Any],
    validations: list[dict[str, str]],
    app_naive_timezone: str,
    json_files: list[Path],
) -> str:
    """Create a before/after report with reasons for all cleaning decisions."""
    total_exact_duplicates = sum(
        item["exact_duplicates_removed"] for item in table_summaries
    )
    total_clean_rows = sum(item["rows_after"] for item in table_summaries)
    city_tables = [
        item for item in table_summaries if "city" in item["original_columns"]
    ]
    raw_orders = orders["raw_frame"]
    clean_orders = orders["cleaned_frame"]
    timestamp_status = orders["timestamp_status_before"]
    timestamp_after = orders["timestamp_status_after"]
    raw_test_rows = orders["raw_test_rows"]
    clean_test_rows = orders["clean_test_rows"]
    raw_refund_rows = orders["raw_refund_rows"]
    clean_refund_rows = orders["clean_refund_rows"]
    missing_before = orders["missing_minutes_before"]
    missing_after = orders["missing_minutes_after"]

    app_naive_status = f"app_naive_assumed_{app_naive_timezone}"
    offset_status = "explicit_offset_converted_to_Asia/Kolkata"
    app_naive_before = timestamp_status.get(app_naive_status, 0)
    offset_before = timestamp_status.get(offset_status, 0)
    app_naive_after = timestamp_after.get(app_naive_status, 0)
    offset_after = timestamp_after.get(offset_status, 0)

    report_lines = [
        "# Final Data Cleaning Report",
        "",
        f"- Generated: `{datetime.now().astimezone().isoformat(timespec='seconds')}`",
        (
            "- Source files in `data/` were read only. Cleaned CSVs and "
            "decision records are written under `data/processed/`."
        ),
        (
            f"- Configured assumption for offset-free timestamps from "
            f"`source_system=app`: `{app_naive_timezone}`."
        ),
        (
            "- This assumption is configurable with `--app-naive-timezone`; "
            "explicit-offset values are parsed separately and converted to "
            "Asia/Kolkata."
        ),
        "",
        "## Before and after decisions",
        "",
        (
            "| Issue name | Rows affected before cleaning | Action taken | "
            "Rows affected after cleaning | Rows retained | Rows excluded | "
            "Reason |"
        ),
        "|---|---|---|---|---|---|---|",
    ]

    for item in table_summaries:
        report_lines.append(
            f"| Exact duplicate rows in `{item['file_name']}` "
            f"| {item['exact_duplicates_removed']:,} exact copies among "
            f"{item['rows_before']:,} source rows "
            "| Remove exact full-row copies from cleaned table; preserve "
            "removed row values and row positions in quarantine "
            f"| 0 exact duplicate copies in `{item['output_name']}`; "
            f"{item['rows_after']:,} rows output "
            f"| {item['rows_after']:,} in cleaned table "
            f"| {item['exact_duplicates_removed']:,} from cleaned table "
            " (preserved in quarantine) "
            "| Full-row equality is verifiable; this does not remove "
            "non-identical records sharing an ID. |"
        )

    report_lines.append(
        f"| Repeated order IDs | {orders['raw_repeated_id_groups']:,} IDs / "
        f"{int(raw_orders['order_id'].duplicated(keep=False).sum()):,} source "
        "rows | Keep non-identical records and add repeat/reconciliation flags "
        f"| {orders['clean_repeated_id_groups']:,} unresolved IDs / "
        f"{orders['clean_reconciliation_rows']:,} flagged rows "
        f"| {orders['clean_reconciliation_rows']:,} retained for review "
        "| 0 | Same ID does not prove records are invalid; only full-row "
        "copies are removed. |"
    )
    for item in city_tables:
        report_lines.append(
            f"| City standardization in `{item['file_name']}` "
            f"| {item['city_changed_before']:,} values differ from their "
            "canonical spelling "
            "| Add `city_standardized` and `city_mapping_status`; preserve "
            "the original `city` column "
            f"| {item['city_unmapped_after']:,} unrecognized values after "
            "mapping "
            f"| {item['rows_after']:,} rows retained "
            "| 0 | Explicit aliases normalize known spellings without "
            "overwriting source values. |"
        )

    report_lines.extend(
        [
            (
                f"| Order timestamp handling | {orders['rows_before']:,} timestamps "
                f"({app_naive_before:,} "
                "app-naive localized; "
                f"{offset_before:,} "
                "explicit-offset converted) "
                "| Preserve `created_at`; add `created_at_ist`, conversion status, "
                "IST date/hour, and night-window flag "
                f"| {app_naive_after:,} "
                "app-naive and "
                f"{offset_after:,} "
                "explicit-offset rows converted in the cleaned orders "
                f"| {len(clean_orders):,} cleaned order rows "
                "| 0 for timestamp handling "
                "| Naive values are localized only for app records using the "
                "documented configurable assumption; timestamps with unresolved "
                "zones are flagged, not guessed. |"
            ),
        ]
    )
    report_lines.append(
        f"| Test orders | {raw_test_rows:,} rows flagged by source `is_test` "
        f"| Keep in all-orders output and `test_orders.csv`; exclude from "
        "primary output "
        f"| {clean_test_rows:,} after exact duplicate handling "
        f"| {clean_test_rows:,} in test output "
        f"| {clean_test_rows:,} from primary output (retained separately) "
        "| The source test flag is the inclusion rule; test records are not "
        "deleted. |"
    )
    report_lines.append(
        f"| Refund events | {raw_refund_rows:,} rows with REFUNDED status "
        f"| Keep in all-orders and refund outputs; link `-R` IDs to delivered "
        "base orders; flag repeats; mark as not a new customer order "
        f"| {clean_refund_rows:,} rows after exact duplicate handling; "
        f"{orders['clean_refund_ids']:,} distinct refund IDs "
        f"| {clean_refund_rows:,} in refund output "
        f"| {raw_refund_rows - clean_refund_rows:,} exact copies from cleaned "
        "tables (preserved in quarantine); 0 excluded because they are refunds "
        "| Refund amounts are not assumed to be full reversals; repeated "
        "non-identical IDs remain for reconciliation. |"
    )
    report_lines.append(
        f"| Missing `delivered_minutes` | {missing_before:,} missing values "
        "| Preserve as missing; do not fill with zero "
        f"| {missing_after:,} missing values in exact-deduplicated orders "
        f"| {missing_after:,} missing values retained (additional exact-copy "
        f"rows, if any, are preserved in quarantine) "
        "| 0 due to missingness "
        "| Cancelled and refunded orders have no delivery duration; zero "
        "would falsely mean an instant delivery. |"
    )
    report_lines.extend(
        [
            "",
            "Rows excluded in this table are issue-specific and should not be "
            "added together: test rows are excluded from the primary view but "
            "kept in a separate file; exact duplicate rows are excluded from "
            "cleaned tables but kept in the quarantine.",
            "",
            "## Exact duplicate counts by source table",
            "",
            (
                "| Source CSV | Rows before | Exact duplicate copies "
                "quarantined | Rows in cleaned output |"
            ),
            "|---|---:|---:|---:|",
        ]
    )
    for item in table_summaries:
        report_lines.append(
            f"| `{item['file_name']}` | {item['rows_before']:,} | "
            f"{item['exact_duplicates_removed']:,} | {item['rows_after']:,} |"
        )
    report_lines.extend(
        [
            (
                f"| **Total CSV rows** | "
                f"**{sum(item['rows_before'] for item in table_summaries):,}** "
                f"| **{total_exact_duplicates:,}** | "
                f"**{total_clean_rows:,}** |"
            ),
            "",
            "## Cleaning decisions in plain language",
            "",
            "### Exact duplicates and repeated IDs",
            "",
            "An exact duplicate means every original source column has the same "
            "value as an earlier row. Only the later exact copy is omitted from "
            "the cleaned CSVs. Its original values and source row number are in "
            "`exact_duplicate_rows_quarantine.csv`, and its action is in "
            "`cleaning_decision_log.csv.gz`. Rows with the same order ID but any "
            "different field are retained and marked `requires_reconciliation`; "
            "they are not automatically treated as one valid or invalid order.",
            "",
            "### Cities",
            "",
            "The original `city` is preserved. The added `city_standardized` "
            "column uses the explicit 13-variant mapping from the investigation "
            "report, while `city_mapping_status` says whether the value was "
            "mapped, already canonical, missing, or not recognized. "
            "Unrecognized future values are retained rather than guessed.",
            "",
            "### Timestamps and night window",
            "",
            f"Explicit timezone values (including `Z`) are parsed as aware "
            f"timestamps and converted to `{IST_TIMEZONE}`. Only offset-free "
            f"`app` values use the configurable `{app_naive_timezone}` "
            "assumption; the raw `created_at` value is never overwritten. "
            "`order_date_ist`, `order_hour_ist`, and `is_night_order` use the "
            "converted timestamp, with 00:00 inclusive and 04:00 exclusive. "
            "Unresolved or malformed values receive a status and are not "
            "silently assigned a timezone.",
            "",
            "### Tests and refunds",
            "",
            "Rows with source `is_test = true` remain in `orders_all_cleaned.csv` "
            "and `test_orders.csv`, but are absent from `orders_primary.csv`. "
            "Refund rows remain in the all-orders, primary, and refund outputs; "
            "they have `is_refund_record = true`, a derived "
            "`original_order_id`, a `refund_link_status`, and "
            "`counts_as_new_customer_order = false`. Refund amounts are not "
            "assumed to equal the original order total. "
            "`refund_events_by_id.csv` contains one row per refund ID so its "
            "amount is not counted twice. The detailed `refund_records.csv` "
            "still retains non-identical repeated-ID rows; conflicting amounts "
            "in the summary are left blank and flagged for review.",
            "",
            "### Missing delivery duration",
            "",
            "Missing `delivered_minutes` values on cancelled and refunded rows "
            "remain missing. They are not replaced with zero, because that "
            "would incorrectly describe those records as instant deliveries.",
            "",
            "## Processed outputs",
            "",
            "| File | Purpose |",
            "|---|---|",
            (
                "| `orders_all_cleaned.csv` | All orders after exact-row "
                "deduplication, including tests and refunds. |"
            ),
            (
                "| `orders_primary.csv` | Exact-deduplicated orders excluding "
                "source-flagged tests; refund events remain. |"
            ),
            (
                "| `test_orders.csv` | Source-flagged test rows, separate "
                "from the primary view. |"
            ),
            (
                "| `refund_records.csv` | Detailed refund rows with "
                "original-order linkage and reconciliation flags. |"
            ),
            (
                "| `refund_events_by_id.csv` | One summary row per refund ID; "
                "consistent monetary values appear once, and conflicts are "
                "flagged rather than summed. |"
            ),
            (
                "| `*_cleaned.csv` | Exact-deduplicated versions of the other "
                "CSV tables; city columns are preserved and standardized "
                "columns are added where relevant. |"
            ),
            (
                "| `exact_duplicate_rows_quarantine.csv` | Original values "
                "and source row positions for every exact duplicate copy "
                "omitted from cleaned tables. |"
            ),
            (
                "| `cleaning_decision_log.csv.gz` | Compressed row-level "
                "record of flags, transformations, and dataset inclusion "
                "decisions. |"
            ),
            (
                "| `input_manifest.csv` | Input file sizes and SHA-256 "
                "fingerprints for reproducibility. |"
            ),
            "",
            "## Validation results",
            "",
            "| Check | Result | Details |",
            "|---|---|---|",
        ]
    )
    for path in json_files:
        report_lines.append(
            f"| `{path.name}` | Byte-for-byte copy of the source JSON. |"
        )
    for validation in validations:
        report_lines.append(
            f"| {validation['check']} | **{validation['status']}** | "
            f"{validation['details']} |"
        )
    report_lines.extend(
        [
            "",
            "## Important limitation",
            "",
            "This is a data-cleaning and preparation step only. It does not "
            "calculate unit economics, make business conclusions, or decide "
            "whether unresolved repeated IDs represent duplicate ingestion or "
            "multiple legitimate source events.",
            "",
        ]
    )
    return "\n".join(report_lines)


def run_pipeline(
    data_directory: Path = DATA_DIRECTORY,
    output_directory: Path = PROCESSED_DIRECTORY,
    report_path: Path = REPORT_PATH,
    app_naive_timezone: str = DEFAULT_APP_NAIVE_TIMEZONE,
) -> None:
    """Read source files, write processed datasets, and validate decisions."""
    data_directory = data_directory.resolve()
    output_directory = output_directory.resolve()
    report_path = report_path.resolve()
    if output_directory == data_directory:
        raise ValueError(
            "Processed output directory must not be the source data directory."
        )

    csv_files = sorted(data_directory.glob("*.csv"))
    json_files = sorted(data_directory.glob("*.json"))
    input_files = csv_files + json_files
    if not input_files:
        raise FileNotFoundError(f"No CSV or JSON inputs found in {data_directory}.")

    order_paths = [path for path in csv_files if path.name.casefold() == "orders.csv"]
    if len(order_paths) != 1:
        raise FileNotFoundError(
            f"Expected exactly one orders.csv in {data_directory}."
        )

    # Fail early on a misspelled timezone rather than producing partial output.
    try:
        pd.Timestamp("2000-01-01").tz_localize(app_naive_timezone)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Invalid app-naive timezone {app_naive_timezone!r}."
        ) from error

    input_hashes_before = {path: sha256_file(path) for path in input_files}
    output_directory.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    table_summaries: list[dict[str, Any]] = []
    decision_logs: list[pd.DataFrame] = []
    quarantine_rows: list[dict[str, Any]] = []

    for path in csv_files:
        if path.name.casefold() == "orders.csv":
            summary, decision_log, quarantine = process_orders(
                path, output_directory, app_naive_timezone
            )
        else:
            summary, decision_log, quarantine = process_regular_csv(
                path, output_directory
            )
        table_summaries.append(summary)
        decision_logs.append(decision_log)
        quarantine_rows.extend(quarantine)

    for path in json_files:
        shutil.copyfile(path, output_directory / path.name)

    quarantine_columns = [
        "source_file",
        "source_row_number",
        "record_key",
        "reason",
        "original_row_json",
    ]
    quarantine_frame = pd.DataFrame(
        quarantine_rows, columns=quarantine_columns
    )
    quarantine_frame.to_csv(
        output_directory / "exact_duplicate_rows_quarantine.csv", index=False
    )

    decision_log = pd.concat(decision_logs, ignore_index=True)
    json_log_rows = [
        {
            "source_file": path.name,
            "source_row_number": pd.NA,
            "record_key": pd.NA,
            "exact_duplicate_removed": False,
            "had_exact_duplicate_copy": False,
            "retained_in_cleaned_dataset": True,
            "retained_in_primary_orders": pd.NA,
            "retained_in_test_orders": pd.NA,
            "retained_in_refund_records": pd.NA,
            "city_original": pd.NA,
            "city_standardized": pd.NA,
            "city_mapping_status": pd.NA,
            "created_at_original": pd.NA,
            "created_at_ist": pd.NA,
            "timestamp_conversion_status": pd.NA,
            "order_id_repeated_in_source": pd.NA,
            "requires_reconciliation": pd.NA,
            "is_test_order": pd.NA,
            "is_refund_record": pd.NA,
            "original_order_id": pd.NA,
            "refund_link_status": pd.NA,
            "counts_as_new_customer_order": pd.NA,
            "delivered_minutes_missing": pd.NA,
            "decision_summary": (
                "Configuration JSON copied byte-for-byte; no cleaning applied."
            ),
        }
        for path in json_files
    ]
    if json_log_rows:
        decision_log = pd.concat(
            [decision_log, pd.DataFrame(json_log_rows)], ignore_index=True
        )
    decision_log.to_csv(
        output_directory / "cleaning_decision_log.csv.gz",
        index=False,
        compression="gzip",
    )

    orders = next(
        item for item in table_summaries if item["file_name"].casefold() == "orders.csv"
    )
    manifest_rows = []
    for path in input_files:
        summary = next(
            (
                item
                for item in table_summaries
                if item["file_name"] == path.name
            ),
            None,
        )
        manifest_rows.append(
            {
                "source_file": path.name,
                "size_bytes": path.stat().st_size,
                "sha256": input_hashes_before[path],
                "source_rows": summary["rows_before"] if summary else pd.NA,
                "copied_unchanged": path.suffix.lower() == ".json",
            }
        )
    pd.DataFrame(manifest_rows).to_csv(
        output_directory / "input_manifest.csv", index=False
    )

    validations = build_validation_results(
        input_hashes_before,
        input_files,
        output_directory,
        table_summaries,
        orders,
        decision_log,
        quarantine_frame,
    )
    if any(result["status"] == "FAIL" for result in validations):
        failed_checks = [
            result["check"]
            for result in validations
            if result["status"] == "FAIL"
        ]
        raise RuntimeError(
            "Cleaning validation failed: " + ", ".join(failed_checks)
        )

    report = build_final_report(
        table_summaries,
        orders,
        validations,
        app_naive_timezone,
        json_files,
    )
    report_path.write_text(report, encoding="utf-8")

    print(f"Processed datasets written to: {output_directory}")
    print(f"Final report written to: {report_path}")
    print(
        f"Orders: {orders['rows_before']:,} source rows -> "
        f"{orders['rows_after']:,} exact-deduplicated rows; "
        f"{orders['clean_test_rows']:,} test rows kept separately."
    )
    print(
        f"Exact duplicate rows quarantined: {len(quarantine_frame):,}; "
        f"cleaning decisions logged: {len(decision_log):,}."
    )
    for result in validations:
        print(f"{result['status']}: {result['check']}")


def parse_arguments() -> argparse.Namespace:
    """Read optional paths and the explicit naive-timezone assumption."""
    parser = argparse.ArgumentParser(
        description="Create auditable cleaned datasets without modifying source files."
    )
    parser.add_argument(
        "--data-directory",
        type=Path,
        default=DATA_DIRECTORY,
        help="Directory containing original CSV and JSON files.",
    )
    parser.add_argument(
        "--output-directory",
        type=Path,
        default=PROCESSED_DIRECTORY,
        help="Directory for cleaned datasets and decision logs.",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=REPORT_PATH,
        help="Path for the before/after cleaning report.",
    )
    parser.add_argument(
        "--app-naive-timezone",
        default=DEFAULT_APP_NAIVE_TIMEZONE,
        help=(
            "Timezone assumption for offset-free app timestamps "
            f"(default: {DEFAULT_APP_NAIVE_TIMEZONE})."
        ),
    )
    return parser.parse_args()


def main() -> None:
    """Run the cleaning pipeline with the provided command-line options."""
    arguments = parse_arguments()
    run_pipeline(
        data_directory=arguments.data_directory,
        output_directory=arguments.output_directory,
        report_path=arguments.report_path,
        app_naive_timezone=arguments.app_naive_timezone,
    )


if __name__ == "__main__":
    main()
