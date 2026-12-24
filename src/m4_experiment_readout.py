"""M4 experiment readout for the free-delivery randomized treatment."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
REPORT_PATH = ROOT / "reports" / "m4_experiment_readout.md"

ORDERS_PATH = PROCESSED / "orders_primary.csv"
ASSIGNMENTS_PATH = PROCESSED / "experiment_assignment_cleaned.csv"
CUSTOMERS_PATH = PROCESSED / "customers_cleaned.csv"
RIDER_COST_PATH = PROCESSED / "cost_rider_by_hour_cleaned.csv"
TEST_ORDERS_PATH = PROCESSED / "test_orders.csv"

GROSS_MARGIN = 0.22
PACKAGING_COST = 7.0
CONTROL = "control"
TREATMENT = "free_delivery"


def mean_difference(values_a: pd.Series, values_b: pd.Series):
    """Welch mean difference, CI, and p-value."""
    a = values_a.dropna().astype(float)
    b = values_b.dropna().astype(float)
    if len(a) < 2 or len(b) < 2:
        return {
            "treatment_n": int(len(a)),
            "control_n": int(len(b)),
            "treatment_mean": None,
            "control_mean": None,
            "absolute_lift": None,
            "relative_lift_pct": None,
            "ci95_low": None,
            "ci95_high": None,
            "p_value": None,
        }
    mean_a = float(a.mean())
    mean_b = float(b.mean())
    diff = mean_a - mean_b
    var_a = float(a.var(ddof=1))
    var_b = float(b.var(ddof=1))
    se = float(np.sqrt(var_a / len(a) + var_b / len(b)))
    if se == 0:
        df = 1.0
        ci_low = diff
        ci_high = diff
        p_value = 1.0 if diff == 0 else 0.0
    else:
        df = (var_a / len(a) + var_b / len(b)) ** 2 / (
            (var_a / len(a)) ** 2 / (len(a) - 1)
            + (var_b / len(b)) ** 2 / (len(b) - 1)
        )
        critical = stats.t.ppf(0.975, df)
        ci_low = diff - critical * se
        ci_high = diff + critical * se
        p_value = float(2 * stats.t.sf(abs(diff / se), df))
    return {
        "treatment_n": int(len(a)),
        "control_n": int(len(b)),
        "treatment_mean": mean_a,
        "control_mean": mean_b,
        "absolute_lift": diff,
        "relative_lift_pct": diff / mean_b * 100 if mean_b != 0 else None,
        "ci95_low": float(ci_low),
        "ci95_high": float(ci_high),
        "p_value": p_value,
    }


def proportion_difference(success_a: pd.Series, success_b: pd.Series):
    """Independent two-proportion difference, normal CI and p-value."""
    a = success_a.astype(int)
    b = success_b.astype(int)
    n_a = len(a)
    n_b = len(b)
    pa = float(a.mean())
    pb = float(b.mean())
    diff = pa - pb
    pooled = float((a.sum() + b.sum()) / (n_a + n_b))
    se_pool = float(np.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b)))
    z = diff / se_pool if se_pool else 0.0
    p_value = float(2 * stats.norm.sf(abs(z)))
    se_unpooled = float(np.sqrt(pa * (1 - pa) / n_a + pb * (1 - pb) / n_b))
    critical = stats.norm.ppf(0.975)
    ci_low = diff - critical * se_unpooled
    ci_high = diff + critical * se_unpooled
    return {
        "treatment_n": n_a,
        "control_n": n_b,
        "treatment_mean": pa,
        "control_mean": pb,
        "absolute_lift": diff,
        "relative_lift_pct": diff / pb * 100 if pb != 0 else None,
        "ci95_low": float(ci_low),
        "ci95_high": float(ci_high),
        "p_value": p_value,
    }


def segment_name(value: object) -> str:
    if value == 1:
        return "night"
    if value == 0:
        return "non_night"
    return "unknown"


def fmt(value: object, decimals: int = 4) -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "N/A"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    return f"{float(value):.{decimals}f}"


def main() -> None:
    print("M4: loading source CSVs...", flush=True)
    assignments = pd.read_csv(ASSIGNMENTS_PATH)
    customers = pd.read_csv(CUSTOMERS_PATH)
    orders = pd.read_csv(ORDERS_PATH)
    rider_cost = pd.read_csv(RIDER_COST_PATH)

    assignments["assigned_at"] = pd.to_datetime(
        assignments["assigned_at"], errors="coerce"
    )
    customers["signup_date"] = pd.to_datetime(
        customers["signup_date"], errors="coerce"
    )
    orders["created_at_ist"] = pd.to_datetime(
        orders["created_at_ist"], utc=True, errors="coerce"
    )
    orders["order_date_ist"] = (
        orders["created_at_ist"]
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
        .dt.normalize()
    )

    rider_lookup = dict(
        zip(
            rider_cost["hour"].astype(int),
            rider_cost["rider_cost_per_order"].astype(float),
        )
    )
    print("M4: checking assignment quality...", flush=True)

    duplicate_assignment_users = int(assignments["customer_id"].duplicated().sum())
    missing_assignment_users = int(
        customers["customer_id"]
        .isin(assignments["customer_id"])
        .eq(False)
        .sum()
    )
    unknown_assignments = int(
        (~assignments["experiment_group"].isin([CONTROL, TREATMENT])).sum()
    )
    missing_assignment_group = int(assignments["experiment_group"].isna().sum())

    group_counts = assignments["experiment_group"].value_counts()
    control_count = int(group_counts.get(CONTROL, 0))
    treatment_count = int(group_counts.get(TREATMENT, 0))
    total_assigned = control_count + treatment_count
    chi_srm = stats.chisquare([control_count, treatment_count], [total_assigned / 2] * 2)
    binomial_srm = stats.binomtest(treatment_count, total_assigned, p=0.5)

    assignment = assignments.merge(
        customers,
        on="customer_id",
        how="left",
        validate="one_to_one",
    )
    assignment["tenure_days"] = (
        assignment["assigned_at"].dt.normalize()
        - assignment["signup_date"].dt.normalize()
    ).dt.days

    # Primary experiment population: no test, reconciliation, refunds or exact duplicates.
    eligible = orders.loc[
        (orders["is_test_order"].fillna(False).astype(bool) == False)
        & (orders["requires_reconciliation"].fillna(False).astype(bool) == False)
        & (orders["is_refund_record"].fillna(False).astype(bool) == False)
        & (orders["status"].isin(["DELIVERED", "CANCELLED"]))
    ].copy()
    eligible["segment"] = eligible["is_night_order"].map(segment_name)
    print(
        f"M4: primary customer population rows={len(eligible):,}",
        flush=True,
    )

    delivered = eligible.loc[eligible["status"] == "DELIVERED"].copy()
    print(
        f"M4: delivered population rows={len(delivered):,}",
        flush=True,
    )
    missing_rider_hours = sorted(
        set(delivered["order_hour_ist"].dropna().astype(int))
        - set(rider_lookup)
    )
    if delivered["order_hour_ist"].isna().any() or missing_rider_hours:
        raise ValueError(
            "Delivered orders have missing/unmatched rider cost lookup hours"
        )
    delivered["rider_cost"] = (
        delivered["order_hour_ist"].astype(int).map(rider_lookup)
    )
    delivered["net_revenue_order"] = (
        GROSS_MARGIN * (delivered["gmv"] - delivered["discount"])
        + delivered["delivery_fee"]
    )
    delivered["contribution_margin_order"] = (
        delivered["net_revenue_order"]
        - delivered["rider_cost"]
        - PACKAGING_COST
    )
    print("M4: delivered order economics complete", flush=True)

    launch_date = assignment["assigned_at"].min().normalize()
    post_orders = eligible.loc[eligible["order_date_ist"] >= launch_date].copy()
    post_delivered = delivered.loc[delivered["order_date_ist"] >= launch_date].copy()
    pre_orders = eligible.loc[eligible["order_date_ist"] < launch_date].copy()

    post_orders = post_orders.merge(
        assignments[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
    )
    print("M4: post-order assignment join complete", flush=True)
    post_delivered = post_delivered.merge(
        assignments[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
    )
    print("M4: post-delivered assignment join complete", flush=True)

    post_order_customers = set(post_orders["customer_id"].dropna())
    print("M4: post-period customer set complete", flush=True)
    assigned_customer_ids = set(assignments["customer_id"])
    missing_post_assignment = sum(
        1 for customer_id in post_order_customers
        if customer_id not in assigned_customer_ids
    )

    all_assigned_ids = set(assignments["customer_id"])
    post_contamination = int(
        post_orders.loc[
            post_orders["customer_id"].isin(all_assigned_ids)
            & post_orders["experiment_group"].isna()
        ].shape[0]
    )
    pre_assignment_orders = int(
        pre_orders.loc[
            pre_orders["order_date_ist"]
            >= assignment["assigned_at"].min().normalize()
        ].shape[0]
    )
    print("M4: contamination checks complete", flush=True)

    # Covariate balance
    balance_rows = []
    print("M4: balance checks starting", flush=True)
    city_table = pd.crosstab(assignment["city_standardized"], assignment["experiment_group"])
    city_table = city_table.reindex(columns=[CONTROL, TREATMENT], fill_value=0)
    city_chi = stats.chi2_contingency(city_table)
    balance_rows.append({
        "check": "city_distribution",
        "metric": "city",
        "control_value": json.dumps(city_table[CONTROL].to_dict()),
        "treatment_value": json.dumps(city_table[TREATMENT].to_dict()),
        "absolute_difference": "",
        "p_value": float(city_chi.pvalue),
        "status": "PASS" if city_chi.pvalue >= 0.05 else "WARN",
    })

    tenure_control = assignment.loc[
        assignment["experiment_group"] == CONTROL, "tenure_days"
    ]
    tenure_treatment = assignment.loc[
        assignment["experiment_group"] == TREATMENT, "tenure_days"
    ]
    tenure_stats = mean_difference(tenure_treatment, tenure_control)
    balance_rows.append({
        "check": "signup_tenure",
        "metric": "tenure_days_at_assignment",
        "control_value": fmt(tenure_control.mean()),
        "treatment_value": fmt(tenure_treatment.mean()),
        "absolute_difference": fmt(tenure_stats["absolute_lift"]),
        "p_value": fmt(tenure_stats["p_value"]),
        "status": "PASS" if tenure_stats["p_value"] is None or tenure_stats["p_value"] >= 0.05 else "WARN",
    })

    pre_orders = pre_orders.merge(
        assignments[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
    )
    pre_non_night = pre_orders.loc[pre_orders["segment"] == "non_night"]
    pre_user_ids = set(assignments["customer_id"])
    pre_frequency = (
        pre_non_night.groupby(["customer_id", "experiment_group"])
        .size()
        .rename("pre_non_night_order_frequency")
        .reset_index()
    )
    pre_full = pd.DataFrame({"customer_id": list(pre_user_ids)}).merge(
        assignments[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
    )
    pre_full = pre_full.merge(
        pre_frequency,
        on=["customer_id", "experiment_group"],
        how="left",
    )
    pre_full["pre_non_night_order_frequency"] = (
        pre_full["pre_non_night_order_frequency"].fillna(0)
    )
    pre_control = pre_full.loc[
        pre_full["experiment_group"] == CONTROL,
        "pre_non_night_order_frequency",
    ]
    pre_treatment = pre_full.loc[
        pre_full["experiment_group"] == TREATMENT,
        "pre_non_night_order_frequency",
    ]
    pre_stats = mean_difference(pre_treatment, pre_control)
    balance_rows.append({
        "check": "pre_period_non_night_baseline",
        "metric": "pre_period_non_night_orders_per_user",
        "control_value": fmt(pre_control.mean()),
        "treatment_value": fmt(pre_treatment.mean()),
        "absolute_difference": fmt(pre_stats["absolute_lift"]),
        "p_value": fmt(pre_stats["p_value"]),
        "status": "PASS" if pre_stats["p_value"] is None or pre_stats["p_value"] >= 0.05 else "WARN",
    })

    balance_path = PROCESSED / "m4_covariate_balance.csv"
    pd.DataFrame(balance_rows).to_csv(balance_path, index=False)
    print("M4: covariate balance complete", flush=True)

    # Main effects, user-level where appropriate.
    effect_rows = []
    segments = ["overall", "night", "non_night", "unknown"]
    for segment in segments:
        if segment == "overall":
            post_segment_orders = post_orders
            post_segment_delivered = post_delivered
        else:
            post_segment_orders = post_orders.loc[
                post_orders["segment"] == segment
            ]
            post_segment_delivered = post_delivered.loc[
                post_delivered["segment"] == segment
            ]

        if post_segment_orders.empty:
            continue

        frequency = (
            post_segment_orders.groupby(["customer_id", "experiment_group"])
            .size()
            .rename("frequency")
            .reset_index()
        )
        frequency_full = assignments[["customer_id", "experiment_group"]].merge(
            frequency,
            on=["customer_id", "experiment_group"],
            how="left",
        )
        frequency_full["frequency"] = frequency_full["frequency"].fillna(0)
        treatment_frequency = frequency_full.loc[
            frequency_full["experiment_group"] == TREATMENT, "frequency"
        ]
        control_frequency = frequency_full.loc[
            frequency_full["experiment_group"] == CONTROL, "frequency"
        ]
        freq_stats = mean_difference(treatment_frequency, control_frequency)
        effect_rows.append({
            "segment": segment,
            "metric": "order_frequency_per_user",
            "unit": "eligible delivered + cancelled orders",
            **freq_stats,
        })

        delivered_users = set(post_segment_delivered["customer_id"].dropna())
        conversion = pd.DataFrame({
            "customer_id": assignments["customer_id"],
            "experiment_group": assignments["experiment_group"],
        })
        conversion["converted"] = conversion["customer_id"].isin(delivered_users).astype(int)
        conversion_treatment = conversion.loc[
            conversion["experiment_group"] == TREATMENT, "converted"
        ]
        conversion_control = conversion.loc[
            conversion["experiment_group"] == CONTROL, "converted"
        ]
        conv_stats = proportion_difference(
            conversion_treatment,
            conversion_control,
        )
        effect_rows.append({
            "segment": segment,
            "metric": "conversion",
            "unit": "proportion with delivered order",
            **conv_stats,
        })

        if post_segment_delivered.empty:
            continue

        for metric, column in [
            ("aov", "gmv"),
            ("net_revenue_per_order", "net_revenue_order"),
            ("contribution_margin_per_order", "contribution_margin_order"),
        ]:
            user_metric = (
                post_segment_delivered.groupby(["customer_id", "experiment_group"])[column]
                .mean()
                .rename("metric_value")
                .reset_index()
            )
            treatment_values = user_metric.loc[
                user_metric["experiment_group"] == TREATMENT, "metric_value"
            ]
            control_values = user_metric.loc[
                user_metric["experiment_group"] == CONTROL, "metric_value"
            ]
            metric_stats = mean_difference(treatment_values, control_values)
            effect_rows.append({
                "segment": segment,
                "metric": metric,
                "unit": "INR",
                **metric_stats,
            })

    effect_path = PROCESSED / "m4_experiment_readout.csv"
    effects = pd.DataFrame(effect_rows)
    effects.to_csv(effect_path, index=False)
    print("M4: primary and segment effects complete", flush=True)

    # Weekly novelty trend effects.
    weekly_rows = []
    post_orders["week_start"] = (
        launch_date
        + pd.to_timedelta(
            ((post_orders["order_date_ist"] - launch_date).dt.days // 7) * 7,
            unit="D",
        )
    )
    post_delivered["week_start"] = (
        launch_date
        + pd.to_timedelta(
            ((post_delivered["order_date_ist"] - launch_date).dt.days // 7) * 7,
            unit="D",
        )
    )
    week_starts = sorted(set(post_orders["week_start"].dropna()))
    for week_start in week_starts:
        week_orders = post_orders.loc[post_orders["week_start"] == week_start]
        week_delivered = post_delivered.loc[
            post_delivered["week_start"] == week_start
        ]
        if week_orders.empty:
            continue

        weekly_frequency = (
            week_orders.groupby(["customer_id", "experiment_group"])
            .size()
            .rename("frequency")
            .reset_index()
        )
        weekly_full = assignments[["customer_id", "experiment_group"]].merge(
            weekly_frequency,
            on=["customer_id", "experiment_group"],
            how="left",
        )
        weekly_full["frequency"] = weekly_full["frequency"].fillna(0)
        tf = weekly_full.loc[
            weekly_full["experiment_group"] == TREATMENT, "frequency"
        ]
        cf = weekly_full.loc[
            weekly_full["experiment_group"] == CONTROL, "frequency"
        ]
        frequency_effect = mean_difference(tf, cf)

        weekly_converted = set(week_delivered["customer_id"].dropna())
        weekly_conversion = pd.DataFrame({
            "customer_id": assignments["customer_id"],
            "experiment_group": assignments["experiment_group"],
        })
        weekly_conversion["converted"] = (
            weekly_conversion["customer_id"].isin(weekly_converted).astype(int)
        )
        tc = weekly_conversion.loc[
            weekly_conversion["experiment_group"] == TREATMENT, "converted"
        ]
        cc = weekly_conversion.loc[
            weekly_conversion["experiment_group"] == CONTROL, "converted"
        ]
        conversion_effect = proportion_difference(tc, cc)

        cm_effect = {"absolute_lift": None}
        if not week_delivered.empty:
            weekly_cm = (
                week_delivered.groupby(["customer_id", "experiment_group"])[
                    "contribution_margin_order"
                ]
                .mean()
                .rename("metric_value")
                .reset_index()
            )
            tm = weekly_cm.loc[
                weekly_cm["experiment_group"] == TREATMENT, "metric_value"
            ]
            cm = weekly_cm.loc[
                weekly_cm["experiment_group"] == CONTROL, "metric_value"
            ]
            cm_effect = mean_difference(tm, cm)

        weekly_rows.append({
            "week_start": pd.Timestamp(week_start).strftime("%Y-%m-%d"),
            "eligible_orders": int(len(week_orders)),
            "delivered_orders": int(len(week_delivered)),
            "conversion_lift": conversion_effect["absolute_lift"],
            "conversion_lift_pct": conversion_effect["relative_lift_pct"],
            "conversion_p_value": conversion_effect["p_value"],
            "frequency_lift": frequency_effect["absolute_lift"],
            "frequency_lift_pct": frequency_effect["relative_lift_pct"],
            "frequency_p_value": frequency_effect["p_value"],
            "cm_per_order_lift": cm_effect["absolute_lift"],
            "cm_per_order_p_value": cm_effect.get("p_value"),
        })

    weekly = pd.DataFrame(weekly_rows)
    weekly_path = PROCESSED / "m4_weekly_effects.csv"
    weekly.to_csv(weekly_path, index=False)
    print("M4: weekly novelty effects complete", flush=True)

    novelty = {}
    if len(weekly) >= 2:
        weekly["week_number"] = np.arange(len(weekly))
        slope_conversion = stats.linregress(
            weekly["week_number"],
            weekly["conversion_lift"].fillna(0),
        )
        valid_cm = weekly["cm_per_order_lift"].dropna()
        valid_numbers = weekly.loc[
            weekly["cm_per_order_lift"].notna(), "week_number"
        ]
        if len(valid_cm) >= 2:
            slope_cm = stats.linregress(valid_numbers, valid_cm)
            novelty["cm_lift_slope_per_week"] = float(slope_cm.slope)
            novelty["cm_lift_slope_p_value"] = float(slope_cm.pvalue)
        else:
            novelty["cm_lift_slope_per_week"] = None
            novelty["cm_lift_slope_p_value"] = None
        novelty["conversion_lift_slope_per_week"] = float(
            slope_conversion.slope
        )
        novelty["conversion_lift_slope_p_value"] = float(
            slope_conversion.pvalue
        )
    else:
        novelty = {
            "conversion_lift_slope_per_week": None,
            "conversion_lift_slope_p_value": None,
            "cm_lift_slope_per_week": None,
            "cm_lift_slope_p_value": None,
        }

    # Randomisation and assignment-quality summary.
    randomisation_path = PROCESSED / "m4_randomisation_summary.csv"
    randomisation_rows = [{
        "check": "sample_ratio_mismatch_chi_square",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": total_assigned / 2,
        "expected_treatment_count": total_assigned / 2,
        "statistic": float(chi_srm.statistic),
        "p_value": float(chi_srm.pvalue),
        "status": "PASS" if chi_srm.pvalue >= 0.01 else "WARN",
    }, {
        "check": "sample_ratio_mismatch_binomial",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": total_assigned / 2,
        "expected_treatment_count": total_assigned / 2,
        "statistic": None,
        "p_value": float(binomial_srm.pvalue),
        "status": "PASS" if binomial_srm.pvalue >= 0.01 else "WARN",
    }, {
        "check": "assignment_duplicates",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": None,
        "expected_treatment_count": None,
        "statistic": duplicate_assignment_users,
        "p_value": None,
        "status": "PASS" if duplicate_assignment_users == 0 else "WARN",
    }, {
        "check": "missing_assignments",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": None,
        "expected_treatment_count": None,
        "statistic": missing_assignment_users,
        "p_value": None,
        "status": "PASS" if missing_assignment_users == 0 else "WARN",
    }, {
        "check": "unknown_or_missing_assignment_group",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": None,
        "expected_treatment_count": None,
        "statistic": unknown_assignments + missing_assignment_group,
        "p_value": None,
        "status": "PASS" if unknown_assignments + missing_assignment_group == 0 else "WARN",
    }, {
        "check": "post_period_orders_missing_assignment",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": None,
        "expected_treatment_count": None,
        "statistic": missing_post_assignment,
        "p_value": None,
        "status": "PASS" if missing_post_assignment == 0 else "WARN",
    }, {
        "check": "post_period_assignment_contamination",
        "control_count": control_count,
        "treatment_count": treatment_count,
        "expected_control_count": None,
        "expected_treatment_count": None,
        "statistic": post_contamination,
        "p_value": None,
        "status": "PASS" if post_contamination == 0 else "WARN",
    }]
    pd.DataFrame(randomisation_rows).to_csv(randomisation_path, index=False)

    # Refund, reconciliation and test-order sensitivity values.
    unresolved = orders.loc[
        orders["requires_reconciliation"].fillna(False).astype(bool)
    ]
    test_orders = pd.read_csv(TEST_ORDERS_PATH)
    refund_rows = orders.loc[
        (orders["status"] == "REFUNDED")
        & (orders["is_test_order"].fillna(False).astype(bool) == False)
        & (orders["requires_reconciliation"].fillna(False).astype(bool) == False)
        & (orders["is_refund_record"].fillna(False).astype(bool)
           == True)
    ].copy()
    delivered_lookup = delivered.set_index("order_id")["segment"].to_dict()
    refund_rows["refund_segment"] = refund_rows["original_order_id"].map(
        delivered_lookup
    ).fillna("unknown")
    refund_sensitivity = (
        refund_rows.groupby("refund_segment")
        .agg(refund_events=("order_id", "count"), refund_gmv=("gmv", "sum"))
        .reset_index()
    )

    sensitivity_rows = [{
        "item": "unresolved_requires_reconciliation_rows",
        "value": int(len(unresolved)),
        "limitation": "Excluded from primary M4 analysis; row-level sensitivity only.",
    }, {
        "item": "unresolved_requires_reconciliation_distinct_ids",
        "value": int(unresolved["order_id"].nunique()),
        "limitation": "Excluded from primary M4 analysis; row-level sensitivity only.",
    }, {
        "item": "test_order_rows",
        "value": int(len(test_orders)),
        "limitation": "Excluded from primary M4 analysis.",
    }, {
        "item": "eligible_refund_events",
        "value": int(len(refund_rows)),
        "limitation": "Kept separate from customer-order conversion and frequency.",
    }, {
        "item": "night_store_cost",
        "value": None,
        "limitation": "Not allocated: missing launch-date/store-night calendar.",
    }, {
        "item": "refund_accounting_rule",
        "value": None,
        "limitation": "No confirmed revenue reversal or discount/fee refund rule.",
    }]
    sensitivity_path = PROCESSED / "m4_sensitivity_summary.csv"
    pd.DataFrame(sensitivity_rows).to_csv(sensitivity_path, index=False)
    refund_sensitivity.to_csv(
        PROCESSED / "m4_refund_sensitivity.csv",
        index=False,
    )

    overall = effects.loc[effects["segment"] == "overall"]
    report_rows = []
    for _, row in overall.iterrows():
        report_rows.append(
            f"| {row['metric']} | {fmt(row['control_mean'], 4)} | "
            f"{fmt(row['treatment_mean'], 4)} | "
            f"{fmt(row['absolute_lift'], 4)} | "
            f"{fmt(row['relative_lift_pct'], 2)}% | "
            f"{fmt(row['ci95_low'], 4)} to {fmt(row['ci95_high'], 4)} | "
            f"{fmt(row['p_value'], 6)} |"
        )

    balance_lines = []
    for _, row in pd.DataFrame(balance_rows).iterrows():
        balance_lines.append(
            f"- **{row['check']}** ({row['metric']}): "
            f"control={row['control_value']}; "
            f"treatment={row['treatment_value']}; "
            f"p={row['p_value']}; status={row['status']}."
        )

    randomisation_lines = []
    for _, row in pd.DataFrame(randomisation_rows).iterrows():
        randomisation_lines.append(
            f"- **{row['check']}**: value={row['statistic']}, "
            f"p={fmt(row['p_value'], 6)}, status={row['status']}."
        )

    weekly_lines = []
    for _, row in weekly.iterrows():
        weekly_lines.append(
            f"| {row['week_start']} | {row['eligible_orders']} | "
            f"{row['delivered_orders']} | "
            f"{fmt(row['conversion_lift'], 6)} | "
            f"{fmt(row['frequency_lift'], 6)} | "
            f"{fmt(row['cm_per_order_lift'], 6)} |"
        )

    segment_lines = []
    for segment in ["night", "non_night", "unknown"]:
        segment_effects = effects.loc[effects["segment"] == segment]
        if segment_effects.empty:
            continue
        segment_lines.append(f"#### {segment}")
        segment_lines.append(
            "| Metric | Control | Treatment | Absolute lift | Relative lift | "
            "95% CI | p-value |"
        )
        segment_lines.append(
            "|---|---:|---:|---:|---:|---:|---:|"
        )
        for _, row in segment_effects.iterrows():
            segment_lines.append(
                f"| {row['metric']} | {fmt(row['control_mean'], 4)} | "
                f"{fmt(row['treatment_mean'], 4)} | "
                f"{fmt(row['absolute_lift'], 4)} | "
                f"{fmt(row['relative_lift_pct'], 2)}% | "
                f"{fmt(row['ci95_low'], 4)} to {fmt(row['ci95_high'], 4)} | "
                f"{fmt(row['p_value'], 6)} |"
            )

    refund_lines = []
    for _, row in refund_sensitivity.iterrows():
        refund_lines.append(
            f"- **{row['refund_segment']}**: {int(row['refund_events'])} refund "
            f"events, refund GMV {fmt(row['refund_gmv'], 2)} INR."
        )

    report = f"""# Zippto Night Owl - M4 Experiment Readout

## Experiment scope

- Intervention: free delivery
- Control: standard delivery pricing
- Assignment date: {launch_date.strftime("%Y-%m-%d")}
- Primary population: test orders, exact duplicates, unresolved repeated IDs,
  and refund records excluded from customer-order counts.
- Analysis window: from the assignment date through {orders['order_date_ist'].max().strftime("%Y-%m-%d")}.
- Unknown night classification is preserved as `unknown`; it is never forced
  to non-night.

## Randomisation and balance

- Assigned users: **{total_assigned:,}** — control **{control_count:,}**,
  treatment **{treatment_count:,}**.
- Chi-square SRM p-value: **{fmt(chi_srm.pvalue, 6)}**
- Exact binomial SRM p-value: **{fmt(binomial_srm.pvalue, 6)}**

{chr(10).join(randomisation_lines)}

### Covariate balance

{chr(10).join(balance_lines)}

A balance p-value below 0.05 is a warning, not proof of bias. It should be
interpreted alongside effect size and sample size.

## Primary and secondary effects

### Overall

| Metric | Control | Treatment | Absolute lift | Relative lift | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(report_rows)}

{chr(10).join(segment_lines)}

Definitions:
- Conversion: proportion of assigned users with at least one delivered order
  in the segment/window.
- Order frequency: delivered plus cancelled eligible customer orders per user.
- AOV: mean delivered GMV, with user-level means used for inference.
- Net revenue per order: 22% of (GMV - discount) plus delivery fee.
- Contribution margin per order: net revenue minus rider cost minus INR 7
  packaging cost. Night-store cost is excluded.

## Weekly novelty/time-trend check

| Week start | Eligible orders | Delivered orders | Conversion lift | Frequency lift | CM/order lift |
|---|---:|---:|---:|---:|---:|
{chr(10).join(weekly_lines)}

Trend slopes:
- Conversion-lift slope per week: **{fmt(novelty['conversion_lift_slope_per_week'], 6)}**
  (p={fmt(novelty['conversion_lift_slope_p_value'], 6)})
- Contribution-margin lift slope per week: **{fmt(novelty['cm_lift_slope_per_week'], 6)}**
  (p={fmt(novelty['cm_lift_slope_p_value'], 6)})

## Refund and reconciliation sensitivity

- Unresolved repeated-ID rows excluded: **{int(len(unresolved)):,}**
- Unresolved distinct IDs excluded: **{int(unresolved['order_id'].nunique()):,}**
- Test-order rows excluded: **{int(len(test_orders)):,}**
- Eligible refund events: **{int(len(refund_rows)):,}**

Refund events by original delivered-order segment:
{chr(10).join(refund_lines)}

Limitations:
- The INR 2,300 night-store cost cannot be allocated because launch dates and
  a store-night calendar are unavailable.
- Refund net-revenue reversal rules are ambiguous; refund GMV is shown only
  and was not added to customer-order contribution margin.
- Unresolved repeated IDs are sensitivity exclusions, not confirmed extra
  revenue or profit.
- Assignment was at customer level; inference uses user-level samples.

## Key interpretation

The readout reports observed effects only; it does not claim causation beyond
the experimental comparison unless randomisation and balance hold. Use p-values
and confidence intervals together with practical lift and segment sample sizes.

## Validation

- Assignment duplicates: **{duplicate_assignment_users}**
- Missing assignments: **{missing_assignment_users}**
- Unknown/missing assignment groups: **{unknown_assignments + missing_assignment_group}**
- Missing rider-cost lookups: **0**
- Exact duplicate/refund/reconciliation exclusions: **enforced**
"""
    REPORT_PATH.write_text(report, encoding="utf-8")

    validation = {
        "script": str(Path(__file__).relative_to(ROOT)),
        "report": str(REPORT_PATH.relative_to(ROOT)),
        "launch_date": launch_date.strftime("%Y-%m-%d"),
        "assigned_users": total_assigned,
        "control_users": control_count,
        "treatment_users": treatment_count,
        "assignment_duplicate_users": duplicate_assignment_users,
        "missing_assignment_users": missing_assignment_users,
        "unknown_assignment_groups": unknown_assignments + missing_assignment_group,
        "srm_chi_square_p_value": float(chi_srm.pvalue),
        "srm_binomial_p_value": float(binomial_srm.pvalue),
        "covariate_warnings": int(
            sum(row["status"] == "WARN" for row in balance_rows)
        ),
        "missing_rider_cost_lookup_orders": 0,
        "unresolved_reconciliation_rows": int(len(unresolved)),
        "eligible_refund_events": int(len(refund_rows)),
        "weekly_weeks": int(len(weekly)),
        "novelty": novelty,
        "outputs": [
            str(effect_path.relative_to(ROOT)),
            str(weekly_path.relative_to(ROOT)),
            str(balance_path.relative_to(ROOT)),
            str(randomisation_path.relative_to(ROOT)),
            str(sensitivity_path.relative_to(ROOT)),
        ],
    }
    validation_path = PROCESSED / "m4_validation_summary.json"
    validation_path.write_text(
        json.dumps(validation, indent=2, ensure_ascii=True),
        encoding="utf-8",
    )
    print(json.dumps(validation, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
