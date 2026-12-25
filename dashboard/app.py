"""Interactive M5 dashboard for the cleaned Zippto Night Owl analyses."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
LAUNCH_DATE = pd.Timestamp("2026-09-28")

NIGHT = "Night (0-3)"
NON_NIGHT = "Non-night (4-23)"
UNKNOWN = "Unknown"
GROUP_LABELS = {"control": "Control", "free_delivery": "Treatment"}
GROSS_MARGIN = 0.22
PACKAGING_COST = 7.0
DASHBOARD_CSS = """
<style>
.stApp {
    background:
        radial-gradient(circle at 5% 0%, rgba(39, 75, 112, 0.24), transparent 28rem),
        #0B111B;
    color: #E7EDF5;
}
[data-testid="stAppViewContainer"] { background: transparent; }
[data-testid="stHeader"] { background: rgba(11, 17, 27, 0.72); }
[data-testid="stSidebar"] {
    background: #0E1724;
    border-right: 1px solid #202C3D;
}
.block-container {
    max-width: 1500px;
    padding-top: 2rem;
    padding-bottom: 2rem;
}
h1, h2, h3 { letter-spacing: -0.025em; }
[data-testid="stMetric"] label {
    color: #AAB8CA;
    font-size: 0.82rem;
    font-weight: 600;
}
[data-testid="stMetricValue"] {
    color: #F5F8FC;
    font-size: 1.8rem;
    font-weight: 700;
}
[data-testid="stVerticalBlockBorderWrapper"] {
    background: linear-gradient(145deg, rgba(20, 32, 49, 0.9), rgba(14, 23, 36, 0.94));
    border: 1px solid #26364B;
    border-radius: 16px;
}
[data-testid="stTabs"] [role="tablist"] {
    gap: 0.5rem;
    border-bottom: 1px solid #26364B;
}
[data-testid="stTabs"] button[role="tab"] {
    border-radius: 9px 9px 0 0;
    color: #AAB8CA;
    font-weight: 600;
}
[data-testid="stTabs"] button[aria-selected="true"] {
    color: #F4F7FC;
    background: #172438;
}
[data-testid="stExpander"] {
    border: 1px solid #26364B;
    border-radius: 12px;
    background: rgba(15, 24, 37, 0.8);
}
[data-testid="stCaptionContainer"] { color: #91A2B7; }
hr { border-color: #26364B; }
</style>
"""

ORDER_COLUMNS = [
    "order_id",
    "customer_id",
    "city_standardized",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes",
    "is_test_order",
    "is_refund_record",
    "requires_reconciliation",
    "order_date_ist",
    "order_hour_ist",
    "is_night_order",
]


@st.cache_data(show_spinner="Loading cleaned M1-M4 data...")
def load_dashboard_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read cleaned outputs once and prepare reusable order-level measures."""
    orders = pd.read_csv(PROCESSED / "orders_primary.csv", usecols=ORDER_COLUMNS)
    assignments = pd.read_csv(
        PROCESSED / "experiment_assignment_cleaned.csv",
        usecols=["customer_id", "experiment_group"],
    )
    rider_costs = pd.read_csv(
        PROCESSED / "cost_rider_by_hour_cleaned.csv",
        usecols=["hour", "rider_cost_per_order"],
    )
    experiment_readout = pd.read_csv(PROCESSED / "m4_experiment_readout.csv")
    refund_sensitivity = pd.read_csv(
        PROCESSED / "m4_refund_sensitivity.csv",
        usecols=["refund_gmv"],
    )

    # Keep the nullable source flag intact; Unknown is a separate display band.
    orders["hour_band"] = orders["is_night_order"].map(
        {True: NIGHT, False: NON_NIGHT}
    ).fillna(UNKNOWN)
    orders["city"] = orders["city_standardized"].fillna("Unknown city")
    orders["status"] = orders["status"].astype("string").str.strip().str.upper()
    orders["order_date"] = pd.to_datetime(
        orders["order_date_ist"], errors="coerce"
    ).dt.normalize()
    days_from_launch = (orders["order_date"] - LAUNCH_DATE).dt.days
    orders["week_start"] = LAUNCH_DATE + pd.to_timedelta(
        (days_from_launch // 7) * 7, unit="D"
    )

    # Use the M2 reconciliation flag, plus explicit test/refund guards, to form
    # the customer-order population. Refund events remain disclosed separately.
    flags = ["is_test_order", "is_refund_record", "requires_reconciliation"]
    for column in flags:
        orders[column] = orders[column].fillna(False).astype(bool)
    eligible = orders.loc[
        ~orders["is_test_order"]
        & ~orders["is_refund_record"]
        & ~orders["requires_reconciliation"]
        & orders["status"].isin(["DELIVERED", "CANCELLED"])
    ].copy()

    delivered = eligible["status"].eq("DELIVERED")
    financial_columns = ["gmv", "discount", "delivery_fee"]
    if eligible.loc[delivered, financial_columns].isna().any().any():
        raise ValueError("Delivered orders contain missing GMV, discount, or fee values.")

    rider_lookup = dict(
        zip(
            rider_costs["hour"].astype(int),
            rider_costs["rider_cost_per_order"].astype(float),
        )
    )
    hours = pd.to_numeric(eligible["order_hour_ist"], errors="coerce").astype("Int64")
    eligible["rider_cost"] = hours.map(rider_lookup).where(delivered, 0.0)
    if eligible.loc[delivered, "rider_cost"].isna().any():
        raise ValueError("A delivered order has a missing or unmatched IST rider-cost hour.")

    eligible["net_revenue"] = (
        GROSS_MARGIN * (eligible["gmv"] - eligible["discount"])
        + eligible["delivery_fee"]
    ).where(delivered, 0.0)
    eligible["packaging_cost"] = delivered.astype(float) * PACKAGING_COST
    eligible["contribution_margin"] = (
        eligible["net_revenue"]
        - eligible["rider_cost"]
        - eligible["packaging_cost"]
    )
    promised = pd.to_numeric(eligible["promised_minutes"], errors="coerce")
    actual = pd.to_numeric(eligible["delivered_minutes"], errors="coerce")
    eligible["on_time"] = (actual <= promised).where(delivered)

    if assignments["customer_id"].duplicated().any():
        raise ValueError("Experiment assignments contain duplicate customer IDs.")
    assignments["group_label"] = assignments["experiment_group"].map(GROUP_LABELS)
    eligible = eligible.merge(
        assignments[["customer_id", "group_label"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    return eligible, assignments, experiment_readout, refund_sensitivity, rider_costs


def apply_filters(
    orders: pd.DataFrame,
    city: str,
    hour_band: str,
    week: str,
    experiment_group: str,
) -> pd.DataFrame:
    """Apply the sidebar selections without reclassifying unknown night values."""
    selected = orders
    if city != "All cities":
        selected = selected.loc[selected["city"].eq(city)]
    if hour_band != "All bands":
        selected = selected.loc[selected["hour_band"].eq(hour_band)]
    if week != "All weeks":
        selected = selected.loc[
            selected["week_start"].dt.strftime("%Y-%m-%d").eq(week)
        ]
    if experiment_group != "All groups":
        selected = selected.loc[
            selected["group_label"].eq(experiment_group)
            & selected["order_date"].ge(LAUNCH_DATE)
        ]
    return selected


def money(value: float | int | None) -> str:
    """Format Indian rupee values for compact KPI labels."""
    if value is None or pd.isna(value):
        return "N/A"
    return f"₹{value:,.2f}"


def compact_money(value: float | int | None) -> str:
    """Choose a compact lakhs or millions label without changing the value."""
    if value is None or pd.isna(value):
        return "N/A"
    if abs(value) >= 1_000_000:
        return f"₹{value / 1_000_000:,.2f}M"
    if abs(value) >= 100_000:
        return f"₹{value / 100_000:,.2f}L"
    return money(value)


def style_figure(figure: go.Figure, height: int = 440) -> go.Figure:
    """Apply the shared dark, transparent presentation to Plotly figures."""
    figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0, 0, 0, 0)",
        plot_bgcolor="rgba(0, 0, 0, 0)",
        font=dict(family="Inter, Segoe UI, sans-serif", color="#E6EDF7", size=12),
        hoverlabel=dict(
            bgcolor="#142033",
            bordercolor="#35445C",
            font_color="#F4F7FC",
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.12,
            xanchor="left",
            x=0,
            title_text="",
        ),
        margin=dict(l=12, r=12, t=58, b=28),
        height=height,
    )
    figure.update_xaxes(showgrid=False, linecolor="#35445C", ticks="outside")
    figure.update_yaxes(
        showgrid=True,
        gridcolor="#26344A",
        zerolinecolor="#35445C",
        linecolor="#35445C",
        ticks="outside",
    )
    return figure


def render_kpis(orders: pd.DataFrame) -> None:
    """Render six measures using the same filtered population."""
    delivered = orders.loc[orders["status"].eq("DELIVERED")]
    order_count = len(orders)
    delivered_count = len(delivered)
    gmv = float(delivered["gmv"].sum())
    contribution_margin = float(delivered["contribution_margin"].sum())
    customer_orders = orders.dropna(subset=["customer_id"])
    customer_count = customer_orders["customer_id"].nunique()
    repeat_customers = (
        customer_orders.groupby("customer_id").size().gt(1).sum()
        if customer_count
        else 0
    )
    known_delivery_times = delivered["on_time"].dropna()
    on_time_rate = (
        float(known_delivery_times.mean()) * 100
        if not known_delivery_times.empty
        else None
    )

    metrics = [
        (
            "Total Orders",
            f"{order_count:,}",
            "Delivered + cancelled eligible orders",
        ),
        ("GMV", compact_money(gmv), "Delivered-order merchandise value"),
        (
            "AOV",
            money(gmv / delivered_count if delivered_count else None),
            "GMV per delivered order",
        ),
        (
            "Margin per Order",
            money(contribution_margin / order_count if order_count else None),
            "M2 baseline: Night ₹46.70 · Non-night ₹94.88",
        ),
        (
            "Repeat Rate",
            f"{repeat_customers / customer_count:.1%}" if customer_count else "N/A",
            "Customers with more than one eligible order",
        ),
        (
            "On-Time %",
            f"{on_time_rate:.1f}%" if on_time_rate is not None else "N/A",
            "Delivered within the promised time",
        ),
    ]
    for start in (0, 3):
        for column, (label, value, caption) in zip(
            st.columns(3), metrics[start : start + 3]
        ):
            with column:
                with st.container(border=True):
                    st.metric(label, value)
                    st.caption(caption)


def render_unit_economics(orders: pd.DataFrame) -> None:
    """Compare night segments and city economics using the filtered orders."""
    st.subheader("Night vs non-night and city unit economics")
    if orders.empty:
        st.info("No orders match the current filters.")
        return

    grouped_economics = (
        orders.groupby(["city", "hour_band"], dropna=False)
        .agg(
            eligible_orders=("order_id", "size"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            contribution_margin=("contribution_margin", "sum"),
        )
        .reset_index()
    )
    component_labels = {
        "net_revenue": "Net revenue",
        "rider_cost": "Rider cost",
        "packaging_cost": "Packaging",
        "contribution_margin": "Contribution margin",
    }
    chart_columns = st.columns(2)
    with chart_columns[0]:
        st.markdown("#### Night vs non-night")
        by_band = (
            grouped_economics.groupby("hour_band", dropna=False)[
                ["eligible_orders", *component_labels]
            ]
            .sum()
            .reset_index()
        )
        segment_economics = by_band.melt(
            id_vars=["hour_band", "eligible_orders"],
            value_vars=list(component_labels),
            var_name="component",
            value_name="total_inr",
        )
        segment_economics["INR per eligible order"] = (
            segment_economics["total_inr"]
            / segment_economics["eligible_orders"]
        )
        segment_economics["component"] = segment_economics["component"].map(
            component_labels
        )
        segment_figure = px.bar(
            segment_economics,
            x="hour_band",
            y="INR per eligible order",
            color="component",
            barmode="group",
            category_orders={"hour_band": [NIGHT, NON_NIGHT, UNKNOWN]},
            labels={
                "hour_band": "Hour band",
                "component": "Unit economics",
            },
            custom_data=["eligible_orders"],
            hover_data={
                "INR per eligible order": ":,.2f",
            },
        )
        style_figure(segment_figure)
        segment_figure.update_traces(
            hovertemplate=(
                "<b>%{x}</b><br>%{fullData.name}: "
                "₹%{y:,.2f} per eligible order<br>"
                "Eligible orders: %{customdata[0]:,}<extra></extra>"
            )
        )
        segment_figure.update_yaxes(title_text="INR per eligible order", tickprefix="₹")
        st.plotly_chart(segment_figure, width="stretch")

    with chart_columns[1]:
        st.markdown("#### City unit economics")
        city_economics = grouped_economics.melt(
            id_vars=["city", "hour_band", "eligible_orders"],
            value_vars=list(component_labels),
            var_name="component",
            value_name="total_inr",
        )
        city_economics["INR per eligible order"] = (
            city_economics["total_inr"] / city_economics["eligible_orders"]
        )
        city_economics["component"] = city_economics["component"].map(
            component_labels
        )
        city_figure = px.bar(
            city_economics,
            x="city",
            y="INR per eligible order",
            color="hour_band",
            barmode="group",
            facet_col="component",
            facet_col_wrap=2,
            category_orders={"hour_band": [NIGHT, NON_NIGHT, UNKNOWN]},
            labels={
                "city": "City",
                "hour_band": "Hour band",
                "component": "",
            },
            custom_data=["component", "eligible_orders"],
            hover_data={
                "INR per eligible order": ":,.2f"
            },
        )
        city_figure.for_each_annotation(
            lambda annotation: annotation.update(
                text=annotation.text.split("=")[-1]
            )
        )
        style_figure(city_figure, height=500)
        city_figure.update_traces(
            hovertemplate=(
                "<b>%{x}</b><br>Hour band: %{fullData.name}<br>"
                "%{customdata[0]}: ₹%{y:,.2f} per eligible order<br>"
                "Eligible orders: %{customdata[1]:,}<extra></extra>"
            )
        )
        city_figure.update_yaxes(title_text="INR per eligible order", tickprefix="₹")
        st.plotly_chart(city_figure, width="stretch")
    st.caption(
        "Revenue and direct costs are divided by delivered plus cancelled orders. "
        "Contribution margin is before the unallocated night-store cost."
    )


def render_weekly_trends(orders: pd.DataFrame, experiment_group: str) -> None:
    """Plot post-launch order volume and contribution margin for both arms."""
    st.subheader("Weekly experiment trend")
    post_period = orders.loc[
        orders["order_date"].ge(LAUNCH_DATE)
        & orders["group_label"].isin(["Control", "Treatment"])
    ].copy()
    if experiment_group != "All groups":
        post_period = post_period.loc[
            post_period["group_label"].eq(experiment_group)
        ]
    if post_period.empty:
        st.info("No post-launch experiment orders match the current filters.")
        return

    weekly = (
        post_period.groupby(["week_start", "group_label"], dropna=False)
        .agg(
            orders=("order_id", "size"),
            contribution_margin=("contribution_margin", "sum"),
        )
        .reset_index()
        .sort_values("week_start")
    )
    weekly["week"] = weekly["week_start"].dt.strftime("%b %d, %Y")
    volume_chart, margin_chart = st.columns(2)
    with volume_chart:
        volume_figure = px.line(
            weekly,
            x="week",
            y="orders",
            color="group_label",
            markers=True,
            labels={
                "week": "Week starting",
                "orders": "Eligible orders",
                "group_label": "Group",
            },
            color_discrete_map={"Control": "#64A8FF", "Treatment": "#FF9C66"},
        )
        style_figure(volume_figure)
        volume_figure.update_traces(
            hovertemplate=(
                "<b>%{x}</b><br>%{fullData.name}: "
                "%{y:,.0f} eligible orders<extra></extra>"
            )
        )
        volume_figure.update_yaxes(title_text="Eligible orders", tickformat=",")
        st.plotly_chart(
            volume_figure,
            width="stretch",
        )
    with margin_chart:
        margin_figure = px.line(
            weekly,
            x="week",
            y="contribution_margin",
            color="group_label",
            markers=True,
            labels={
                "week": "Week starting",
                "contribution_margin": "Contribution margin (INR)",
                "group_label": "Group",
            },
            color_discrete_map={"Control": "#64A8FF", "Treatment": "#FF9C66"},
        )
        style_figure(margin_figure)
        margin_figure.update_traces(
            hovertemplate=(
                "<b>%{x}</b><br>%{fullData.name}: "
                "₹%{y:,.2f} contribution margin<extra></extra>"
            )
        )
        margin_figure.update_yaxes(
            title_text="Contribution margin (INR)",
            tickprefix="₹",
            tickformat=",.0f",
        )
        st.plotly_chart(
            margin_figure,
            width="stretch",
        )
    st.caption(
        "Weekly values include assigned customers from the M4 launch date onward; "
        "contribution margin is total INR for delivered orders in each arm."
    )


def render_experiment_lift(
    experiment_readout: pd.DataFrame,
    selected_hour_band: str,
) -> None:
    """Show M4's user-level lift estimates and reported 95% confidence intervals."""
    st.subheader("Experiment lift summary")
    segment = {
        "All bands": "overall",
        NIGHT: "night",
        NON_NIGHT: "non_night",
        UNKNOWN: "unknown",
    }[selected_hour_band]
    metrics = [
        "conversion",
        "order_frequency_per_user",
        "aov",
        "contribution_margin_per_order",
    ]
    selected = experiment_readout.loc[
        experiment_readout["segment"].eq(segment)
        & experiment_readout["metric"].isin(metrics)
    ].copy()
    if selected.empty:
        st.info(f"M4 has no experiment readout for the {segment} segment.")
        return

    display_names = {
        "conversion": "Conversion",
        "order_frequency_per_user": "Frequency / user",
        "aov": "AOV (INR)",
        "contribution_margin_per_order": "CM / order (INR)",
    }
    selected["Metric"] = selected["metric"].map(display_names)

    def format_metric_value(row: pd.Series, column: str) -> str:
        value = row[column]
        if pd.isna(value):
            return "N/A"
        if row["metric"] == "conversion":
            return f"{value:.1%}"
        if row["metric"] == "order_frequency_per_user":
            return f"{value:.3f}"
        return f"₹{value:,.2f}"

    def format_interval(row: pd.Series) -> str:
        low, high = row["ci95_low"], row["ci95_high"]
        if pd.isna(low) or pd.isna(high):
            return "N/A"
        if row["metric"] == "conversion":
            return f"{low:.2%} to {high:.2%}"
        return f"{low:,.3f} to {high:,.3f}"

    selected["Control"] = selected.apply(
        lambda row: format_metric_value(row, "control_mean"), axis=1
    )
    selected["Treatment"] = selected.apply(
        lambda row: format_metric_value(row, "treatment_mean"), axis=1
    )
    selected["Treatment - control"] = selected.apply(
        lambda row: (
            f"{row['absolute_lift'] * 100:+.2f} pp"
            if row["metric"] == "conversion" and pd.notna(row["absolute_lift"])
            else (
                f"{row['absolute_lift']:+.3f}"
                if row["metric"] == "order_frequency_per_user"
                and pd.notna(row["absolute_lift"])
                else (
                    f"{money(row['absolute_lift'])}"
                    if pd.notna(row["absolute_lift"])
                    else "N/A"
                )
            )
        ),
        axis=1,
    )
    selected["95% CI (lift)"] = selected.apply(format_interval, axis=1)
    selected["p-value"] = selected["p_value"].map(
        lambda value: f"{value:.3g}" if pd.notna(value) else "N/A"
    )
    table = (
        selected.set_index("metric")
        .reindex(metrics)
        .dropna(subset=["Metric"])
        .reset_index(drop=True)
    )
    display_columns = [
        "Metric",
        "Control",
        "Treatment",
        "Treatment - control",
        "95% CI (lift)",
        "p-value",
    ]
    display_table = table[display_columns]
    significance_styles = pd.DataFrame(
        "", index=display_table.index, columns=display_table.columns
    )
    for row_index, p_value in enumerate(table["p_value"]):
        if pd.notna(p_value) and p_value < 0.05:
            significance_styles.loc[
                row_index, ["95% CI (lift)", "p-value"]
            ] = "background-color: #123A32; color: #A6F0D0; font-weight: 700"
    st.dataframe(
        display_table.style.apply(lambda _: significance_styles, axis=None),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"M4 precomputed user-level inference for the {segment.replace('_', ' ')} "
        "segment. The lift table always compares both arms; City, Week, and the "
        "selected Experiment Group filter do not recalculate these estimates. "
        "Conversion confidence intervals are in percentage points."
    )


def render_drilldown(orders: pd.DataFrame) -> None:
    """Show filtered order rows and let users download the same selection."""
    st.subheader("Filtered order explorer")
    columns = [
        "order_id",
        "customer_id",
        "city",
        "order_date",
        "order_hour_ist",
        "hour_band",
        "group_label",
        "status",
        "gmv",
        "net_revenue",
        "rider_cost",
        "packaging_cost",
        "contribution_margin",
        "on_time",
    ]
    detail = orders.loc[:, columns].sort_values(
        ["order_date", "order_hour_ist"], ascending=False, na_position="last"
    )
    detail = detail.rename(
        columns={
            "order_id": "Order ID",
            "customer_id": "Customer ID",
            "city": "City",
            "order_date": "Order date",
            "order_hour_ist": "Hour (IST)",
            "hour_band": "Hour band",
            "group_label": "Experiment group",
            "status": "Status",
            "gmv": "GMV (INR)",
            "net_revenue": "Net revenue (INR)",
            "rider_cost": "Rider cost (INR)",
            "packaging_cost": "Packaging cost (INR)",
            "contribution_margin": "Contribution margin (INR)",
            "on_time": "On time",
        }
    )
    download_column, summary_column = st.columns([2, 8])
    with download_column:
        st.download_button(
            "Download filtered CSV",
            data=detail.to_csv(index=False).encode("utf-8"),
            file_name="zippto_filtered_orders.csv",
            mime="text/csv",
            disabled=detail.empty,
            width="stretch",
        )
    with summary_column:
        st.caption(f"{len(detail):,} matching eligible orders")
    st.dataframe(
        detail,
        hide_index=True,
        width="stretch",
        height=600,
        column_config={
            "Order date": st.column_config.DateColumn("Order date", format="MMM D, YYYY"),
            "Hour (IST)": st.column_config.NumberColumn("Hour (IST)", format="%d"),
            "GMV (INR)": st.column_config.NumberColumn("GMV (INR)", format="₹%.2f"),
            "Net revenue (INR)": st.column_config.NumberColumn(
                "Net revenue (INR)", format="₹%.2f"
            ),
            "Rider cost (INR)": st.column_config.NumberColumn(
                "Rider cost (INR)", format="₹%.2f"
            ),
            "Packaging cost (INR)": st.column_config.NumberColumn(
                "Packaging cost (INR)", format="₹%.2f"
            ),
            "Contribution margin (INR)": st.column_config.NumberColumn(
                "Contribution margin (INR)", format="₹%.2f"
            ),
            "On time": st.column_config.CheckboxColumn("On time"),
        },
    )


def reset_filter_state() -> None:
    """Reset only the sidebar widget selections to their default values."""
    st.session_state["city_filter"] = "All cities"
    st.session_state["hour_band_filter"] = "All bands"
    st.session_state["week_filter"] = "All weeks"
    st.session_state["experiment_group_filter"] = "All groups"


def main() -> None:
    """Assemble the dashboard from cached cleaned outputs and sidebar filters."""
    st.set_page_config(
        page_title="Zippto Night Owl — Executive Analytics Dashboard",
        page_icon="🦉",
        layout="wide",
    )
    st.markdown(DASHBOARD_CSS, unsafe_allow_html=True)
    st.title("Zippto Night Owl — Executive Analytics Dashboard")
    st.markdown(
        '<p style="color:#AAB8CA;font-size:1.05rem;margin-top:-0.45rem;">'
        "Night orders are CM-positive before fixed store costs, but free delivery "
        "reduces margin per order by INR 25.04."
        "</p>",
        unsafe_allow_html=True,
    )

    orders, _, experiment_readout, refund_sensitivity, _ = load_dashboard_data()
    cities = ["All cities", *sorted(orders["city"].dropna().unique().tolist())]
    weeks = ["All weeks", *sorted(orders["week_start"].dropna().dt.strftime("%Y-%m-%d").unique().tolist())]

    with st.sidebar:
        st.markdown("### Dashboard filters")
        selected_city = st.selectbox("City", cities, key="city_filter")
        selected_band = st.selectbox(
            "Hour Band",
            ["All bands", NIGHT, NON_NIGHT, UNKNOWN],
            key="hour_band_filter",
        )
        selected_week = st.selectbox("Week", weeks, key="week_filter")
        selected_group = st.selectbox(
            "Experiment Group",
            ["All groups", "Control", "Treatment"],
            key="experiment_group_filter",
        )

    filtered = apply_filters(
        orders,
        selected_city,
        selected_band,
        selected_week,
        selected_group,
    )
    active_filter_count = sum(
        (
            selected_city != "All cities",
            selected_band != "All bands",
            selected_week != "All weeks",
            selected_group != "All groups",
        )
    )
    with st.sidebar:
        with st.container(border=True):
            st.markdown("#### Reset / Summary")
            st.button(
                "Reset filters",
                on_click=reset_filter_state,
                width="stretch",
            )
            st.markdown(f"**{active_filter_count} of 4 filters active**")
            st.caption(
                f"{len(filtered):,} eligible orders · "
                f"{filtered['customer_id'].nunique():,} customers"
            )
            st.caption(
                f"{filtered['city'].nunique():,} cities · "
                f"{filtered['week_start'].nunique():,} weeks represented"
            )

    overview_tab, experiment_tab, explorer_tab = st.tabs(
        ["Executive Overview", "Experiment Readout (M4)", "Data Explorer"]
    )
    with overview_tab:
        render_kpis(filtered)
        st.caption(
            "Selecting Control or Treatment limits these order metrics to that "
            "assigned group from the M4 launch date onward."
        )
        render_unit_economics(filtered)

    with experiment_tab:
        render_weekly_trends(filtered, selected_group)
        st.divider()
        render_experiment_lift(experiment_readout, selected_band)

    with explorer_tab:
        render_drilldown(filtered)

    refund_gmv = float(refund_sensitivity["refund_gmv"].sum())
    with st.expander("Data limitations & methodology", expanded=False):
        st.markdown(
            "- **Unresolved IDs:** 5,116 unresolved rows covering 2,558 IDs are "
            "excluded from the customer-order population.\n"
            f"- **Refunds:** Refund GMV ({money(refund_gmv)}) is disclosed "
            "separately and excluded from order GMV and contribution margin; "
            "the refund revenue-reversal rule is unconfirmed.\n"
            "- **Fixed store cost:** INR 2,300 per night-enabled store per night "
            "is unallocated because launch dates and a store-night calendar are "
            "unavailable. Contribution margin is before this cost.\n"
            "- **Night classification:** Unknown values remain Unknown and are "
            "not classified as Non-night."
        )


if __name__ == "__main__":
    main()
