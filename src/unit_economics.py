"""Unit economics analysis for the cleaned Zippto Night Owl orders.

This module intentionally does not modify source or M1 cleaning outputs.
The primary population excludes test orders (already done in M1), exact
duplicates (already removed in M1), and any order ID that M1 marked as
requires_reconciliation.  Refund records remain visible but are never counted
as customer orders.

Revenue convention:
- GMV and net revenue use delivered, reconciled customer orders only.
- CANCELLED orders are counted as orders and disclosed, but cannot contribute
  delivered merchandise GMV or platform net revenue unless the business
  provides a separate rule.
- REFUNDED rows are contra-revenue events.  The cost sheet does not give a
  confirmed refund net-revenue reversal rule, so this file does not invent one.
  Refund GMV is disclosed separately.

Cost convention:
- Rider cost is one cost_rider_by_hour lookup per delivered order, using that
  order's IST hour.  The rider cost table has no city dimension, so city does
  not change the lookup.
- Packaging is INR 7.00 per delivered order.
- Night-store cost is not allocated because the cost sheet gives no launch date
  or store-night calendar needed to count "every night since launch".
- Contribution margin therefore is the measured contribution margin before
  night-store operating cost.  It is not a full profit margin.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
ORDERS_PATH = ROOT / "data" / "processed" / "orders_primary.csv"
RIDER_COST_PATH = ROOT / "data" / "processed" / "cost_rider_by_hour_cleaned.csv"
COST_SHEET_PATH = ROOT / "data" / "processed" / "cost_sheet.json"
REFUND_EVENTS_PATH = ROOT / "data" / "processed" / "refund_events_by_id.csv"
SUMMARY_PATH = ROOT / "data" / "processed" / "unit_economics_summary.csv"
SEGMENT_PATH = ROOT / "data" / "processed" / "night_vs_non_night_summary.csv"
RECONCILIATION_PATH = ROOT / "data" / "processed" / "reconciliation_impact.csv"
REPORT_PATH = ROOT / "reports" / "unit_economics_report.md"


METRIC_COLUMNS = [
    "total_orders",
    "delivered_orders",
    "cancelled_orders",
    "refund_events",
    "unknown_time_classification_orders",
    "total_gmv",
    "total_discounts",
    "delivery_fees",
    "net_revenue",
    "rider_costs",
    "packaging_costs",
    "other_operating_costs",
    "total_variable_costs",
    "contribution_margin",
    "contribution_margin_percentage",
    "average_order_value",
    "average_contribution_margin_per_order",
]


def as_float(value: object) -> float | None:
    """Return a float for a numeric value, preserving missing values as None."""
    if value is None or pd.isna(value):
        return None
    return float(value)


def sum_filled(series: pd.Series) -> float:
    """Sum an observed financial column without silently filling missing values."""
    if series.isna().any():
        raise ValueError(
            f"Missing financial values found in {series.name}; "
            "do not replace them with zero."
        )
    return float(series.sum())


def calculate_metrics(
    frame: pd.DataFrame,
    rider_lookup: dict[int, float],
    refund_scope: str = "all",
    refund_attribution: dict[str, str] | None = None,
) -> dict[str, float | int | None]:
    """Calculate one scope of unit economics.

    Cancelled and refunded rows are not delivered customer orders for this
    revenue and direct-cost base.  Refund events are counted separately.
    """
    total_orders = int(
        ((frame["status"].str.upper() == "DELIVERED")
         | (frame["status"].str.upper() == "CANCELLED")).sum()
    )
    delivered = frame.loc[frame["status"].str.upper() == "DELIVERED"].copy()
    cancelled = frame.loc[frame["status"].str.upper() == "CANCELLED"].copy()
    delivered_count = len(delivered)
    cancelled_count = len(cancelled)
    refund_attribution = refund_attribution or {}
    if refund_scope == "all":
        refund_events = len(refund_attribution)
    else:
        refund_events = sum(
            1
            for classification in refund_attribution.values()
            if classification == refund_scope
        )
    customer_frame = frame.loc[
        frame["status"].str.upper().isin(["DELIVERED", "CANCELLED"])
    ]
    unknown_time_orders = int(customer_frame["is_night_order"].isna().sum())

    if not delivered.empty:
        gmv = sum_filled(delivered["gmv"])
        discounts = sum_filled(delivered["discount"])
        fees = sum_filled(delivered["delivery_fee"])

        if delivered["order_hour_ist"].isna().any():
            raise ValueError("Delivered orders contain missing IST hours")
        delivered_hours = delivered["order_hour_ist"].astype(int)
        missing_hours = sorted(set(delivered_hours).difference(rider_lookup))
        if missing_hours:
            raise ValueError(f"Missing rider cost hours: {missing_hours}")
        rider_costs = float(
            delivered_hours.map(rider_lookup).sum()
        )
    else:
        gmv = 0.0
        discounts = 0.0
        fees = 0.0
        rider_costs = 0.0

    # Exact cost-sheet formula: 22% of (GMV - discount) + delivery fee.
    net_revenue = 0.22 * (gmv - discounts) + fees
    packaging_costs = 7.0 * delivered_count
    total_variable_costs = rider_costs + packaging_costs
    contribution_margin = net_revenue - total_variable_costs
    cm_percentage = (
        contribution_margin / net_revenue * 100
        if net_revenue != 0
        else None
    )
    average_order_value = gmv / delivered_count if delivered_count else None
    average_cm_per_order = (
        contribution_margin / total_orders if total_orders else None
    )

    return {
        "total_orders": total_orders,
        "delivered_orders": delivered_count,
        "cancelled_orders": cancelled_count,
        "refund_events": refund_events,
        "unknown_time_classification_orders": unknown_time_orders,
        "total_gmv": gmv,
        "total_discounts": discounts,
        "delivery_fees": fees,
        "net_revenue": net_revenue,
        "rider_costs": rider_costs,
        "packaging_costs": packaging_costs,
        "other_operating_costs": None,
        "total_variable_costs": total_variable_costs,
        "contribution_margin": contribution_margin,
        "contribution_margin_percentage": cm_percentage,
        "average_order_value": average_order_value,
        "average_contribution_margin_per_order": average_cm_per_order,
    }


def reconciliation_impact(
    excluded: pd.DataFrame,
    rider_lookup: dict[int, float],
) -> pd.DataFrame:
    """Build a sensitivity table for unresolved repeated IDs."""
    delivered = excluded.loc[
        excluded["status"].str.upper() == "DELIVERED"
    ].copy()
    cancelled = excluded.loc[
        excluded["status"].str.upper() == "CANCELLED"
    ].copy()
    refunded = excluded.loc[
        (excluded["status"].str.upper() == "REFUNDED")
        & excluded["is_refund_record"].fillna(False).astype(bool)
    ].copy()

    delivered_gmv = (
        sum_filled(delivered["gmv"]) if not delivered.empty else 0.0
    )
    delivered_discounts = (
        sum_filled(delivered["discount"]) if not delivered.empty else 0.0
    )
    delivered_fees = (
        sum_filled(delivered["delivery_fee"]) if not delivered.empty else 0.0
    )

    if not delivered.empty:
        missing = delivered["order_hour_ist"].isna().any()
        if missing:
            rider_sensitivity = None
        else:
            hours = delivered["order_hour_ist"].astype(int)
            if set(hours).difference(rider_lookup):
                rider_sensitivity = None
            else:
                rider_sensitivity = float(hours.map(rider_lookup).sum())
    else:
        rider_sensitivity = 0.0

    refund_gmv = (
        sum_filled(refunded["gmv"]) if not refunded.empty else 0.0
    )
    status_counts = excluded["status"].value_counts(dropna=False).to_dict()
    other_status_rows = int(
        len(excluded.loc[
            ~excluded["status"].isin(["DELIVERED", "CANCELLED", "REFUNDED"])
        ])
    )
    unknown_time_rows = int(excluded["is_night_order"].isna().sum())

    row = {
        "scope": "excluded_unresolved_repeated_ids",
        "source_rows": len(excluded),
        "distinct_order_ids": int(excluded["order_id"].nunique()),
        "delivered_rows": int(status_counts.get("DELIVERED", 0)),
        "cancelled_rows": int(status_counts.get("CANCELLED", 0)),
        "refund_source_rows": int(status_counts.get("REFUNDED", 0)),
        "refund_event_distinct_ids": int(refunded["order_id"].nunique()),
        "other_status_rows": other_status_rows,
        "status_DELIVERED": int(status_counts.get("DELIVERED", 0)),
        "status_CANCELLED": int(status_counts.get("CANCELLED", 0)),
        "status_REFUNDED": int(status_counts.get("REFUNDED", 0)),
        "status_OTHER_or_NULL": other_status_rows,
        "delivered_gmv_potential": delivered_gmv,
        "delivered_discounts_potential": delivered_discounts,
        "delivery_fees_potential": delivered_fees,
        "refund_gmv_potential": refund_gmv,
        "rider_cost_potential": rider_sensitivity,
        "packaging_cost_potential": 7.0 * len(delivered),
        "net_revenue_potential_excluding_refund_rule": (
            0.22 * (delivered_gmv - delivered_discounts)
            + delivered_fees
        ),
        "night_rows": int(excluded["is_night_order"].fillna(False).sum()),
        "non_night_rows": int(
            (~excluded["is_night_order"].fillna(False)).sum()
            - unknown_time_rows
        ),
        "unknown_time_rows": unknown_time_rows,
    }
    return pd.DataFrame([row])


def format_markdown_table(frame: pd.DataFrame) -> str:
    """Render a compact markdown table without changing numeric precision."""
    if frame.empty:
        return "| (none) |\n"
    headers = list(frame.columns)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for _, row in frame.iterrows():
        values = []
        for column in headers:
            value = row[column]
            if pd.isna(value):
                values.append("N/A")
            elif isinstance(value, (int, float)) and column not in {"scope"}:
                values.append(f"{float(value):,.2f}")
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def main() -> None:
    orders = pd.read_csv(ORDERS_PATH)
    rider = pd.read_csv(RIDER_COST_PATH)
    refund_events = pd.read_csv(REFUND_EVENTS_PATH)

    with COST_SHEET_PATH.open("r", encoding="utf-8") as handle:
        cost_sheet = json.load(handle)

    gross_margin = float(cost_sheet["gross_margin_on_goods"])
    packaging_cost = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    if gross_margin != 0.22:
        raise ValueError("Cost sheet gross margin changed; review formula before run")
    if packaging_cost != 7.0:
        raise ValueError("Cost sheet packaging cost changed; review formula before run")

    rider_lookup = {
        int(row["hour"]): float(row["rider_cost_per_order"])
        for _, row in rider.iterrows()
    }

    required_order_columns = {
        "order_id",
        "status",
        "gmv",
        "discount",
        "delivery_fee",
        "is_night_order",
        "order_hour_ist",
        "requires_reconciliation",
        "is_refund_record",
    }
    missing = required_order_columns.difference(orders.columns)
    if missing:
        raise ValueError(f"orders_primary.csv missing columns: {sorted(missing)}")

    # Primary M2 population: exclude test orders (already absent), exact
    # duplicates (already removed), and unresolved repeated order IDs.
    eligible = orders.loc[
        ~orders["requires_reconciliation"].fillna(False).astype(bool)
    ].copy()
    eligible["status"] = eligible["status"].astype("string").str.strip().str.upper()

    excluded = orders.loc[
        orders["requires_reconciliation"].fillna(False).astype(bool)
    ].copy()
    excluded["status"] = excluded["status"].astype("string").str.strip().str.upper()

    delivered_lookup: dict[str, list[pd.Series]] = {}
    for _, delivered_row in eligible.loc[
        eligible["status"].eq("DELIVERED")
    ].iterrows():
        delivered_lookup.setdefault(str(delivered_row["order_id"]), []).append(delivered_row)

    refund_attribution: dict[str, str] = {}
    for refund_id, refund_rows in eligible.loc[
        eligible["status"].eq("REFUNDED")
        & eligible["is_refund_record"].fillna(False).astype(bool)
    ].groupby("order_id", sort=True):
        original_id = (
            str(refund_rows["original_order_id"].iloc[0])
            if "original_order_id" in refund_rows.columns
            and pd.notna(refund_rows["original_order_id"].iloc[0])
            else str(refund_id).removesuffix("-R")
        )
        original_rows = delivered_lookup.get(original_id, [])
        if len(original_rows) == 1:
            night_value = original_rows[0]["is_night_order"]
            if pd.isna(night_value):
                classification = "unknown"
            else:
                classification = "night" if bool(night_value) else "non_night"
        else:
            classification = "unknown"
        refund_attribution[str(refund_id)] = classification

    overall = calculate_metrics(
        eligible, rider_lookup, "all", refund_attribution
    )
    night = eligible.loc[
        eligible["is_night_order"].fillna(False).astype(bool)
    ].copy()
    non_night = eligible.loc[
        eligible["is_night_order"].notna()
        & ~eligible["is_night_order"].astype(bool)
    ].copy()
    unknown_time = eligible.loc[
        eligible["status"].str.upper().isin(["DELIVERED", "CANCELLED"])
        & eligible["is_night_order"].isna()
    ].copy()
    night_metrics = calculate_metrics(
        night, rider_lookup, "night", refund_attribution
    )
    non_night_metrics = calculate_metrics(
        non_night, rider_lookup, "non_night", refund_attribution
    )
    unknown_time_metrics = calculate_metrics(
        unknown_time, rider_lookup, "unknown", refund_attribution
    )

    overall_row = {"scope": "all_eligible"} | overall
    segment_rows = [
        {"scope": "night"} | night_metrics,
        {"scope": "non_night"} | non_night_metrics,
        {"scope": "unknown_time"} | unknown_time_metrics,
    ]

    pd.DataFrame([overall_row]).to_csv(SUMMARY_PATH, index=False)
    pd.DataFrame(segment_rows).to_csv(SEGMENT_PATH, index=False)

    recon_df = reconciliation_impact(excluded, rider_lookup)

    quarantine_path = ROOT / "data" / "processed" / "exact_duplicate_rows_quarantine.csv"
    exact_duplicate_count = len(pd.read_csv(quarantine_path))
    recon_df["exact_duplicate_quarantine_rows_across_source_csvs"] = exact_duplicate_count

    all_cleaned = pd.read_csv(ROOT / "data" / "processed" / "orders_all_cleaned.csv")
    test_orders = pd.read_csv(ROOT / "data" / "processed" / "test_orders.csv")
    m1_unresolved_rows = int(all_cleaned["requires_reconciliation"].fillna(False).sum())
    m1_unresolved_ids = int(
        all_cleaned.loc[
            all_cleaned["requires_reconciliation"].fillna(False),
            "order_id",
        ].nunique()
    )
    test_reconciled_rows = int(test_orders["requires_reconciliation"].fillna(False).sum())
    test_reconciled_ids = int(
        test_orders.loc[
            test_orders["requires_reconciliation"].fillna(False),
            "order_id",
        ].nunique()
    )
    m1_unresolved_id_set = set(
        all_cleaned.loc[
            all_cleaned["requires_reconciliation"].fillna(False),
            "order_id",
        ].dropna().astype(str)
    )
    m2_unresolved_id_set = set(
        excluded["order_id"].dropna().astype(str)
    )
    test_unresolved_id_set = set(
        test_orders.loc[
            test_orders["requires_reconciliation"].fillna(False),
            "order_id",
        ].dropna().astype(str)
    )
    removed_m1_ids = m1_unresolved_id_set - m2_unresolved_id_set
    removed_ids_equal_test_ids = removed_m1_ids == test_unresolved_id_set
    test_ids_subset_m1 = test_unresolved_id_set.issubset(m1_unresolved_id_set)
    m2_ids_subset_m1 = m2_unresolved_id_set.issubset(m1_unresolved_id_set)
    recon_df["m1_unresolved_rows"] = m1_unresolved_rows
    recon_df["m1_unresolved_distinct_ids"] = m1_unresolved_ids
    recon_df["test_rows_with_reconciliation_in_m1"] = test_reconciled_rows
    recon_df["test_distinct_ids_with_reconciliation_in_m1"] = test_reconciled_ids
    recon_df["difference_m1_minus_primary_rows"] = (
        m1_unresolved_rows - len(excluded)
    )
    recon_df["difference_m1_minus_primary_distinct_ids"] = (
        m1_unresolved_ids - int(excluded["order_id"].nunique())
    )
    reconciliation_rows_check = (
        m1_unresolved_rows - len(excluded) == test_reconciled_rows
    )
    reconciliation_ids_check = (
        m1_unresolved_ids - int(excluded["order_id"].nunique())
        == test_reconciled_ids
    )
    reconciliation_difference_explained = (
        reconciliation_rows_check
        and reconciliation_ids_check
        and removed_ids_equal_test_ids
        and test_ids_subset_m1
        and m2_ids_subset_m1
    )
    recon_df["difference_rows_check"] = reconciliation_rows_check
    recon_df["difference_distinct_ids_check"] = reconciliation_ids_check
    recon_df["difference_explained_by_test_orders"] = (
        reconciliation_difference_explained
    )
    recon_df["removed_m1_ids_equal_test_unresolved_ids"] = (
        removed_ids_equal_test_ids
    )
    recon_df["test_unresolved_ids_subset_m1"] = test_ids_subset_m1
    recon_df["m2_unresolved_ids_subset_m1"] = m2_ids_subset_m1
    recon_df["removed_m1_unresolved_distinct_ids"] = len(removed_m1_ids)
    recon_df["test_unresolved_distinct_ids_actual"] = len(test_unresolved_id_set)
    recon_df.to_csv(RECONCILIATION_PATH, index=False)

    night_total = night_metrics["total_orders"] or 0
    non_night_total = non_night_metrics["total_orders"] or 0
    unknown_time_total = unknown_time_metrics["total_orders"] or 0
    eligible_total = overall["total_orders"] or 0
    reconciliation_ok = (
        night_total + non_night_total + unknown_time_total == eligible_total
    )

    delivered_total = overall["delivered_orders"] or 0
    refund_events_count = overall["refund_events"] or 0
    eligible_refund_rows = int(
        eligible.loc[
            eligible["status"].eq("REFUNDED")
            & eligible["is_refund_record"].fillna(False).astype(bool),
            "order_id",
        ].nunique()
    )

    better_segment = (
        "Night"
        if (night_metrics["contribution_margin_percentage"] or float("-inf"))
        > (non_night_metrics["contribution_margin_percentage"] or float("-inf"))
        else "Non-night"
    )

    summary_table = pd.DataFrame([overall_row])
    summary_table = summary_table[
        ["scope"] + [column for column in METRIC_COLUMNS if column in summary_table]
    ]

    segment_table = pd.DataFrame(segment_rows)[
        ["scope"]
        + [column for column in METRIC_COLUMNS if column in pd.DataFrame(segment_rows)]
    ]

    eligible_refund_records = eligible.loc[
        eligible["status"].eq("REFUNDED")
        & eligible["is_refund_record"].fillna(False).astype(bool)
    ]
    refund_gmv = (
        float(eligible_refund_records["gmv"].sum())
        if not eligible_refund_records.empty
        else 0.0
    )

    refund_event_summary = pd.read_csv(REFUND_EVENTS_PATH)
    refund_summary_required = {
        "refund_order_id",
        "refund_gmv",
    }.issubset(refund_event_summary.columns)
    if refund_summary_required:
        eligible_refund_ids = set(
            eligible_refund_records["order_id"].dropna().astype(str)
        )
        summary_refunds = refund_event_summary[
            refund_event_summary["refund_order_id"].astype("string").isin(
                eligible_refund_ids
            )
        ].copy()
        summary_refunds = summary_refunds[
            summary_refunds["refund_gmv"].notna()
        ]

        record_gmv_by_id = (
            eligible_refund_records.assign(
                order_id=eligible_refund_records["order_id"].astype(str)
            )
            .groupby("order_id", sort=True)["gmv"]
            .sum()
        )
        summary_gmv_by_id = (
            summary_refunds.assign(
                refund_order_id=summary_refunds["refund_order_id"].astype(str)
            )
            .groupby("refund_order_id", sort=True)["refund_gmv"]
            .sum()
        )
        refund_gmv_independent_available = (
            len(summary_refunds) == len(eligible_refund_ids)
            and set(summary_gmv_by_id.index) == eligible_refund_ids
            and set(record_gmv_by_id.index) == eligible_refund_ids
        )
        if refund_gmv_independent_available:
            compared_gmv = record_gmv_by_id.compare(
                summary_gmv_by_id.rename_axis("order_id"),
                result_names=("eligible_records", "event_summary"),
            )
            refund_gmv_independent_pass = compared_gmv.empty
            refund_gmv_independent_total_match = (
                record_gmv_by_id.sum() == summary_gmv_by_id.sum()
            )
            refund_gmv_independent_pass = (
                refund_gmv_independent_pass
                and refund_gmv_independent_total_match
            )
            refund_gmv_independent_pass = bool(refund_gmv_independent_pass)
        else:
            refund_gmv_independent_pass = False
            refund_gmv_independent_available = False
    else:
        refund_gmv_independent_available = False
        refund_gmv_independent_pass = False

    recon_df["independent_refund_gmv_validation_available"] = (
        refund_gmv_independent_available
    )
    recon_df["independent_refund_gmv_validation_pass"] = (
        refund_gmv_independent_pass
    )
    recon_df.to_csv(RECONCILIATION_PATH, index=False)

    report = f"""# Zippto Night Owl - M2 Unit Economics

## Scope and data rules

This analysis uses the M1 cleaned primary order table. Exact duplicate copies
and test orders are already excluded by M1. This report also excludes
{len(excluded):,.0f} primary-table rows with `requires_reconciliation=True`,
covering {excluded["order_id"].nunique():,.0f} unresolved repeated order IDs.
The excluded rows are shown separately in `reconciliation_impact.csv`.

M1 has **{m1_unresolved_rows:,} rows across {m1_unresolved_ids:,} unresolved repeated
IDs** in `orders_all_cleaned.csv`. The M2 primary population excludes test orders,
so it contains only **{len(excluded):,} rows across {excluded["order_id"].nunique():,}
IDs** in `orders_primary.csv`.

M1-minus-M2 reconciliation validation:
- Row difference **{"PASS" if reconciliation_rows_check else "FAIL"}**:
  {m1_unresolved_rows:,} - {len(excluded):,} =
  {m1_unresolved_rows - len(excluded):,}; test reconciled rows =
  {test_reconciled_rows:,}.
- Distinct-ID difference **{"PASS" if reconciliation_ids_check else "FAIL"}**:
  {m1_unresolved_ids:,} - {excluded["order_id"].nunique():,} =
  {m1_unresolved_ids - excluded["order_id"].nunique():,}; test reconciled IDs =
  {test_reconciled_ids:,}.

{"The entire difference is explained by test orders already excluded from M2."
 if reconciliation_difference_explained else
 "The entire difference is NOT confirmed to be explained by test orders; reconciliation requires further review."}

Set-based reconciliation:
- Removed M1 unresolved IDs exactly equal unresolved test-order IDs:
  {"PASS" if removed_ids_equal_test_ids else "FAIL"}.
- Test unresolved IDs are a subset of M1 unresolved IDs:
  {"PASS" if test_ids_subset_m1 else "FAIL"}.
- M2 unresolved IDs are a subset of M1 unresolved IDs:
  {"PASS" if m2_ids_subset_m1 else "FAIL"}.

Refund rows are not customer orders. They are linked contra-revenue events,
and no rider or packaging cost is charged twice for a refund.

## Overall unit economics

{format_markdown_table(summary_table)}

## Night vs non-night

{format_markdown_table(segment_table)}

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
  INR {night_store_cost:,.0f} per night-enabled store per night, but the source
  data does not provide launch dates or a store-night calendar. It cannot be
  allocated without inventing that missing information.
- **Refund net-revenue reversal:** N/A. The cost sheet does not confirm whether
  the 22% revenue rule or original discount/fee should be reversed by refund
  events. This is therefore disclosed as refund GMV only.

For this population, **{night_total:,.0f} night orders + {non_night_total:,.0f}
non-night orders + {unknown_time_total:,.0f} unknown-time orders =
{eligible_total:,.0f} eligible customer orders**.
The night/non-night/unknown reconciliation is
{"PASS" if reconciliation_ok else "FAIL"}.
Missing `is_night_order` values are reported only in the unknown-time group
and are never silently changed to non-night.

## Segment conclusion

The **{better_segment}** segment has the better contribution margin percentage
at **{max(night_metrics["contribution_margin_percentage"] or 0, non_night_metrics["contribution_margin_percentage"] or 0):.2f}%**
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
  **{sum(1 for value in refund_attribution.values() if value == "night"):,.0f}**.
- Eligible refund events classified non-night:
  **{sum(1 for value in refund_attribution.values() if value == "non_night"):,.0f}**.
- Eligible refund events left unknown:
  **{sum(1 for value in refund_attribution.values() if value == "unknown"):,.0f}**.

- Eligible refund events: **{refund_events_count:,.0f}**.
- Refund-event GMV in the eligible population: **INR {refund_gmv:,.2f}**.
- Independent refund GMV validation against `refund_events_by_id.csv`:
  **{"PASS" if refund_gmv_independent_pass else ("UNAVAILABLE" if not refund_gmv_independent_available else "FAIL")}**.
- Eligible delivered orders: **{delivered_total:,.0f}**.
- Refund events are excluded from customer order counts.
- Exact duplicate rows were already removed by M1 and are not counted here.
- Unresolved repeated rows are row-level sensitivity figures, not confirmed
  additional revenue or profit. They are not added to primary results.
- The reconciliation impact status breakdown is:
  **DELIVERED {int(recon_df.iloc[0]["status_DELIVERED"])},
  CANCELLED {int(recon_df.iloc[0]["status_CANCELLED"])},
  REFUNDED {int(recon_df.iloc[0]["status_REFUNDED"])},
  OTHER/NULL {int(recon_df.iloc[0]["status_OTHER_or_NULL"])}**.
- Unresolved repeated-ID sensitivity is in
  `reconciliation_impact.csv`.

## Missing cost data

No launch-date or store-night calendar is available for the
INR {night_store_cost:,.0f} per night-enabled store per night cost. No refund
accounting rule is stated for reversing net revenue or original discount/fee.
These values are not estimated or fabricated.
"""

    REPORT_PATH.write_text(report, encoding="utf-8")

    status_totals = eligible["status"].value_counts(dropna=False).to_dict()
    refund_partition_total = sum(
        1 for value in refund_attribution.values()
    )
    validation_status = {
        "night_plus_non_night_plus_unknown_customer_orders": (
            night_total + non_night_total + unknown_time_total
            == eligible_total
        ),
        "refund_gmv_independent_validation_available": (
            refund_gmv_independent_available
        ),
        "refund_gmv_matches_refund_events_by_id": (
            refund_gmv_independent_pass
        ),
        "m1_minus_m2_rows_equals_test_reconciled_rows": reconciliation_rows_check,
        "m1_minus_m2_distinct_ids_equals_test_reconciled_ids": reconciliation_ids_check,
        "entire_reconciliation_difference_explained_by_test_orders": (
            reconciliation_difference_explained
        ),
        "removed_m1_ids_equal_test_unresolved_ids": removed_ids_equal_test_ids,
        "test_unresolved_ids_subset_m1": test_ids_subset_m1,
        "m2_unresolved_ids_subset_m1": m2_ids_subset_m1,
        "refund_events_partitioned": (
            refund_partition_total == refund_events_count
            and refund_partition_total == eligible_refund_rows
        ),
        "reconciliation_status_rows": (
            int(recon_df.iloc[0]["DELIVERED_rows"])
            if "DELIVERED_rows" in recon_df.columns
            else (
                int(recon_df.iloc[0]["status_DELIVERED"])
                + int(recon_df.iloc[0]["status_CANCELLED"])
                + int(recon_df.iloc[0]["status_REFUNDED"])
                + int(recon_df.iloc[0]["status_OTHER_or_NULL"])
                == len(excluded)
            )
        ),
        "primary_status_counts": status_totals,
        "financial_segment_gmv_reconciles": (
            night_metrics["total_gmv"] + non_night_metrics["total_gmv"]
            + unknown_time_metrics["total_gmv"]
            == overall["total_gmv"]
        ),
        "financial_segment_net_revenue_reconciles": (
            night_metrics["net_revenue"] + non_night_metrics["net_revenue"]
            + unknown_time_metrics["net_revenue"]
            == overall["net_revenue"]
        ),
    }

    print(
        json.dumps(
            {
                "overall": overall,
                "night": night_metrics,
                "non_night": non_night_metrics,
                "unknown_time": unknown_time_metrics,
                "night_plus_non_night_plus_unknown": (
                    night_total + non_night_total + unknown_time_total
                ),
                "eligible_customer_orders": eligible_total,
                "reconciliation_pass": reconciliation_ok,
                "eligible_refund_events": eligible_refund_rows,
                "refund_segment_counts": {
                    "night": sum(
                        1 for value in refund_attribution.values()
                        if value == "night"
                    ),
                    "non_night": sum(
                        1 for value in refund_attribution.values()
                        if value == "non_night"
                    ),
                    "unknown": sum(
                        1 for value in refund_attribution.values()
                        if value == "unknown"
                    ),
                },
                "m1_unresolved_rows": m1_unresolved_rows,
                "m1_unresolved_distinct_ids": m1_unresolved_ids,
                "test_reconciliation_difference_rows": test_reconciled_rows,
                "test_reconciliation_difference_distinct_ids": test_reconciled_ids,
                "excluded_unresolved_rows": len(excluded),
                "excluded_unresolved_distinct_ids": int(excluded["order_id"].nunique()),
                "reconciliation_status_counts": {
                    "DELIVERED": int(recon_df.iloc[0]["status_DELIVERED"]),
                    "CANCELLED": int(recon_df.iloc[0]["status_CANCELLED"]),
                    "REFUNDED": int(recon_df.iloc[0]["status_REFUNDED"]),
                    "OTHER_or_NULL": int(recon_df.iloc[0]["status_OTHER_or_NULL"]),
                },
                "exact_duplicate_quarantine_rows": exact_duplicate_count,
                "validation": validation_status,
            },
            indent=2,
            ensure_ascii=True,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
