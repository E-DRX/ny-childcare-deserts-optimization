"""Small reporting layer for tables and lightweight Plotly figures."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from parameters import NEW_COST, U5_COST


def build_zip_agg(
    zipcode: int,
    zip_rows,
    new_rows,
    exp_rows,
    existing_facilities_data: pd.DataFrame,
    zipcode_general_data: pd.DataFrame,
) -> dict | None:
    """Build a per-ZIP summary row for analysis charts."""
    zinfo = zipcode_general_data.loc[zipcode_general_data["zipcode"] == zipcode]
    if zinfo.empty:
        return None
    zinfo = zinfo.iloc[0]

    z_exist = existing_facilities_data.loc[existing_facilities_data["zipcode"] == zipcode]
    exist_total = int(z_exist["total_capacity"].sum()) if not z_exist.empty else 0
    exist_05 = int(z_exist["(0-5)_capacity"].sum()) if not z_exist.empty else 0

    z_exp = [r for r in exp_rows if r["zipcode"] == zipcode]
    exp_total = int(sum(r["expand_total"] for r in z_exp)) if z_exp else 0
    exp_05 = int(sum(r["expand_0_5"] for r in z_exp)) if z_exp else 0

    z_new = [r for r in new_rows if r["zipcode"] == zipcode]
    new_total = int(sum(r["capacity"] for r in z_new)) if z_new else 0
    new_05 = int(sum(r["under5_assigned"] for r in z_new)) if z_new else 0

    zr = [r for r in zip_rows if r["zipcode"] == zipcode]
    if zr and zr[0].get("obj_zip") is not None:
        total_invest = float(zr[0]["obj_zip"])
    else:
        build_fixed = sum(NEW_COST.get(r.get("size"), 0) for r in z_new)
        total_invest = build_fixed + U5_COST * (exp_05 + new_05)

    high_demand = (zinfo["employment rate"] >= 0.60) or (zinfo["avg_income"] < 60000)
    post_total = exist_total + exp_total + new_total
    post_05 = exist_05 + exp_05 + new_05
    need_total = int(zr[0].get("need_total", 0)) if zr else 0
    need_05 = int(zr[0].get("need_0_5", 0)) if zr else 0

    return {
        "ZIP": int(zipcode),
        "Employment Rate": float(zinfo["employment rate"]),
        "Average Income": float(zinfo["avg_income"]),
        "Population (0-12)": int(zinfo["population_(0-12)"]),
        "Population (0-5)": int(zinfo["population_(0-5)"]),
        "Existing Total Capacity": exist_total,
        "Existing 0-5 Capacity": exist_05,
        "Expansion Capacity": exp_total,
        "Expansion 0-5 Capacity": exp_05,
        "New Facilities Capacity": new_total,
        "New Facilities 0-5 Capacity": new_05,
        "Pre-Optimization Capacity": exist_total,
        "Post-Optimization Capacity": post_total,
        "Added Capacity": exp_total + new_total,
        "Remaining Total Gap": max(need_total - (exp_total + new_total), 0),
        "Pre-Optimization 0-5 Capacity": exist_05,
        "Post-Optimization 0-5 Capacity": post_05,
        "Added 0-5 Capacity": exp_05 + new_05,
        "Remaining 0-5 Gap": max(need_05 - (exp_05 + new_05), 0),
        "Slots Needed Total": need_total,
        "Slots Needed 0-5": need_05,
        "Total Investment": float(total_invest),
        "High Demand Area": bool(high_demand),
    }


def build_zip_summary_dataframe(
    zipcodes,
    zip_rows,
    new_rows,
    exp_rows,
    existing_facilities_data: pd.DataFrame,
    zipcode_general_data: pd.DataFrame,
) -> pd.DataFrame:
    """Return a derived ZIP-level reporting table from model outputs and base data."""
    rows = []
    for z in zipcodes:
        row = build_zip_agg(z, zip_rows, new_rows, exp_rows, existing_facilities_data, zipcode_general_data)
        if row is not None:
            rows.append(row)
    return pd.DataFrame(rows).sort_values("ZIP") if rows else pd.DataFrame()


def build_manhattan_summary(zip_rows, new_rows, exp_rows, existing_facilities_data, zipcode_general_data):
    """Return Manhattan ZIP summaries used in the original visual analysis."""
    return build_zip_summary_dataframe(
        range(10001, 10033),
        zip_rows,
        new_rows,
        exp_rows,
        existing_facilities_data,
        zipcode_general_data,
    )


def _save_plotly(fig: go.Figure, output_path: Path | str, static: bool = True) -> dict:
    """Save HTML and, when optional image support is installed, a PNG copy."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(output_path)

    saved = {"html": str(output_path), "png": None}
    if static:
        png_path = output_path.with_suffix(".png")
        try:
            fig.write_image(png_path)
            saved["png"] = str(png_path)
        except Exception:
            saved["png"] = None
    return saved


def save_manhattan_capacity_chart(manhattan_df: pd.DataFrame, output_path: Path | str) -> go.Figure | None:
    """Save the Manhattan stacked capacity chart as HTML."""
    if manhattan_df.empty:
        return None
    fig = go.Figure()
    fig.add_trace(
        go.Bar(name="Existing seats", x=manhattan_df["ZIP"], y=manhattan_df["Existing Total Capacity"])
    )
    fig.add_trace(go.Bar(name="Expanded seats", x=manhattan_df["ZIP"], y=manhattan_df["Expansion Capacity"]))
    fig.add_trace(go.Bar(name="New facility seats", x=manhattan_df["ZIP"], y=manhattan_df["New Facilities Capacity"]))
    fig.update_layout(
        title_text="Manhattan Child Care Capacity After Optimization",
        xaxis_title="ZIP Code",
        yaxis_title="Capacity (seats)",
        barmode="stack",
        height=500,
        width=900,
        xaxis=dict(tickangle=45),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    _save_plotly(fig, output_path)
    return fig


def save_manhattan_investment_scatter(manhattan_df: pd.DataFrame, output_path: Path | str) -> go.Figure | None:
    """Save an investment-vs-income scatter plot for Manhattan ZIP codes."""
    if manhattan_df.empty:
        return None
    colors = manhattan_df["High Demand Area"].map({True: "#c44e52", False: "#4c78a8"})
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=manhattan_df["Average Income"],
            y=manhattan_df["Total Investment"],
            mode="markers+text",
            text=manhattan_df["ZIP"].astype(str),
            textposition="top center",
            marker=dict(
                size=12,
                color=colors,
                line=dict(width=1, color="#333333"),
            ),
            hovertemplate=(
                "ZIP %{text}<br>"
                "Average income: $%{x:,.0f}<br>"
                "Investment: $%{y:,.0f}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title_text="Manhattan Investment vs. Income",
        xaxis_title="Average individual income",
        yaxis_title="Optimized investment",
        height=520,
        width=900,
    )
    _save_plotly(fig, output_path)
    return fig


def save_model_cost_comparison(run_summary: dict, output_path: Path | str) -> go.Figure | None:
    """Save a simple cost comparison when Q1/Q2 summary values are available."""
    labels, values = [], []
    budgeting = run_summary.get("budgeting_model", {})
    realistic = run_summary.get("realistic_model", {})
    if budgeting.get("objective") is not None:
        labels.append("Q1 budgeting")
        values.append(budgeting["objective"])
    if realistic.get("total_cost") is not None:
        labels.append("Q2 realistic")
        values.append(realistic["total_cost"])
    if len(labels) < 2:
        return None

    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=["#4c78a8", "#59a14f"]))
    fig.update_layout(
        title_text="Model Cost Comparison",
        xaxis_title="Model",
        yaxis_title="Objective / total cost",
        height=420,
        width=720,
    )
    _save_plotly(fig, output_path)
    return fig
