import io

import dash
from dash import Input, Output, State, dcc, html
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_utils import (
    build_cohort_matrix,
    build_pareto_df,
    build_pdf_report,
    make_sample_transactions,
    normalize_transactions,
    parse_uploaded_file,
)

DEFAULT_DF = normalize_transactions(make_sample_transactions())

app = dash.Dash(__name__, title="Financial & Cohort Analyzer")
server = app.server

CARD_STYLE = {
    "backgroundColor": "#161b22",
    "border": "1px solid #30363d",
    "borderRadius": "10px",
    "padding": "16px",
    "color": "#e6edf3",
}

BTN_STYLE = {
    "padding": "14px 18px",
    "borderRadius": "10px",
    "border": "1px solid #30363d",
    "backgroundColor": "#21262d",
    "color": "#e6edf3",
    "cursor": "pointer",
    "whiteSpace": "nowrap",
}

app.layout = html.Div(
    style={
        "backgroundColor": "#0d1117",
        "color": "#e6edf3",
        "minHeight": "100vh",
        "fontFamily": "Inter, system-ui, -apple-system, sans-serif",
        "padding": "24px",
    },
    children=[
        dcc.Store(id="dataset-store", data=DEFAULT_DF.to_json(date_format="iso", orient="split")),
        dcc.Download(id="download-pdf"),
        html.Div(
            style={"maxWidth": "1280px", "margin": "0 auto"},
            children=[
                html.H1("Financial & Cohort Analyzer", style={"marginBottom": "6px"}),
                html.P(
                    "Upload a transactional CSV or Excel file (Customer_ID, Order_Date, Category, Amount) "
                    "or explore the built-in sample dataset.",
                    style={"color": "#8b949e", "marginTop": "0", "marginBottom": "20px"},
                ),
                html.Div(
                    style={"display": "flex", "gap": "12px", "alignItems": "center", "marginBottom": "16px"},
                    children=[
                        dcc.Upload(
                            id="upload-data",
                            children=html.Div([
                                "Drag & drop a ",
                                html.Strong(".csv"),
                                " or ",
                                html.Strong(".xlsx"),
                                " file here, or click to select",
                            ]),
                            style={
                                "flex": "1",
                                "padding": "14px",
                                "borderWidth": "1px",
                                "borderStyle": "dashed",
                                "borderColor": "#58a6ff",
                                "borderRadius": "10px",
                                "textAlign": "center",
                                "backgroundColor": "#161b22",
                                "cursor": "pointer",
                            },
                            multiple=False,
                        ),
                        html.Button("Reset to Sample Data", id="reset-sample-btn", n_clicks=0, style=BTN_STYLE),
                        html.Button(
                            "Download PDF Report",
                            id="download-pdf-btn",
                            n_clicks=0,
                            style={**BTN_STYLE, "backgroundColor": "#1f6feb", "borderColor": "#388bfd"},
                        ),
                    ],
                ),
                html.Div(id="status-banner", style={"marginBottom": "18px", "color": "#7ee787"}),
                html.Div(
                    id="kpi-row",
                    style={
                        "display": "grid",
                        "gridTemplateColumns": "repeat(4, 1fr)",
                        "gap": "12px",
                        "marginBottom": "20px",
                    },
                ),
                dcc.Tabs(
                    id="main-tabs",
                    value="tab-pareto",
                    colors={"border": "#30363d", "primary": "#58a6ff", "background": "#161b22"},
                    children=[
                        dcc.Tab(
                            label="Overview & Pareto (80/20)",
                            value="tab-pareto",
                            style={"color": "#e6edf3"},
                            selected_style={"color": "#ffffff", "backgroundColor": "#1f6feb"},
                        ),
                        dcc.Tab(
                            label="Waterfall Bridge",
                            value="tab-waterfall",
                            style={"color": "#e6edf3"},
                            selected_style={"color": "#ffffff", "backgroundColor": "#1f6feb"},
                        ),
                        dcc.Tab(
                            label="Retention Cohorts",
                            value="tab-cohorts",
                            style={"color": "#e6edf3"},
                            selected_style={"color": "#ffffff", "backgroundColor": "#1f6feb"},
                        ),
                    ],
                ),
                html.Div(id="tab-content", style={"marginTop": "16px"}),
            ],
        ),
    ],
)


@app.callback(
    Output("dataset-store", "data"),
    Output("status-banner", "children"),
    Input("upload-data", "contents"),
    State("upload-data", "filename"),
    Input("reset-sample-btn", "n_clicks"),
    prevent_initial_call=True,
)
def handle_data_update(contents, filename, _reset_clicks):
    triggered = dash.ctx.triggered_id
    if triggered == "reset-sample-btn" or not contents:
        df = DEFAULT_DF
        return df.to_json(date_format="iso", orient="split"), f"Loaded built-in sample dataset ({len(df):,} rows)."

    try:
        df = parse_uploaded_file(contents, filename)
        return (
            df.to_json(date_format="iso", orient="split"),
            f"Loaded '{filename}' successfully ({len(df):,} valid rows, {df['Customer_ID'].nunique():,} unique customers).",
        )
    except Exception as exc:
        return dash.no_update, html.Span(f"Upload error: {exc}", style={"color": "#f85149"})


@app.callback(
    Output("download-pdf", "data"),
    Input("download-pdf-btn", "n_clicks"),
    State("dataset-store", "data"),
    prevent_initial_call=True,
)
def download_pdf(n_clicks, json_data):
    if not n_clicks or not json_data:
        return dash.no_update
    df = pd.read_json(io.StringIO(json_data), orient="split")
    df["Order_Date"] = pd.to_datetime(df["Order_Date"])
    pdf_bytes = build_pdf_report(df)
    return dcc.send_bytes(pdf_bytes, "financial_cohort_report.pdf")


@app.callback(
    Output("kpi-row", "children"),
    Input("dataset-store", "data"),
)
def update_kpis(json_data):
    df = pd.read_json(io.StringIO(json_data), orient="split")
    df["Order_Date"] = pd.to_datetime(df["Order_Date"])

    net_total = df["Amount"].sum()
    tx_count = len(df)
    uniq_customers = df["Customer_ID"].nunique()
    avg_order = df["Amount"].mean()

    kpis = [
        ("Net Amount", f"${net_total:,.2f}"),
        ("Transactions", f"{tx_count:,}"),
        ("Unique Customers", f"{uniq_customers:,}"),
        ("Avg Transaction", f"${avg_order:,.2f}"),
    ]

    return [
        html.Div(
            style=CARD_STYLE,
            children=[
                html.Div(label, style={"fontSize": "12px", "color": "#8b949e"}),
                html.Div(val, style={"fontSize": "22px", "fontWeight": "600", "marginTop": "4px"}),
            ],
        )
        for label, val in kpis
    ]


@app.callback(
    Output("tab-content", "children"),
    Input("main-tabs", "value"),
    Input("dataset-store", "data"),
)
def render_tab(tab, json_data):
    df = pd.read_json(io.StringIO(json_data), orient="split")
    df["Order_Date"] = pd.to_datetime(df["Order_Date"])

    if tab == "tab-pareto":
        pareto = build_pareto_df(df, "Category")
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(
            go.Bar(x=pareto["Category"], y=pareto["Amount"], name="Positive Amount ($)", marker_color="#58a6ff"),
            secondary_y=False,
        )
        fig.add_trace(
            go.Scatter(
                x=pareto["Category"],
                y=pareto["CumPct"],
                name="Cumulative %",
                mode="lines+markers",
                marker_color="#f78166",
            ),
            secondary_y=True,
        )
        fig.add_hline(y=80, line_dash="dash", line_color="#7ee787", secondary_y=True, annotation_text="80% Threshold")
        fig.update_layout(
            template="plotly_dark",
            title="Category Pareto (80/20) Analysis",
            hovermode="x unified",
            height=460,
        )
        fig.update_yaxes(title_text="Amount ($)", secondary_y=False)
        fig.update_yaxes(title_text="Cumulative %", range=[0, 105], secondary_y=True)
        return html.Div(style=CARD_STYLE, children=[dcc.Graph(figure=fig)])

    if tab == "tab-waterfall":
        by_cat = df.groupby("Category", as_index=False)["Amount"].sum().sort_values("Amount", ascending=False)
        labels = list(by_cat["Category"]) + ["Net Total"]
        values = list(by_cat["Amount"]) + [float(by_cat["Amount"].sum())]
        measures = ["relative"] * len(by_cat) + ["total"]

        fig = go.Figure(
            go.Waterfall(
                name="Net Bridge",
                orientation="v",
                measure=measures,
                x=labels,
                y=values,
                textposition="outside",
                text=[f"${v:,.0f}" for v in values],
                increasing={"marker": {"color": "#3fb950"}},
                decreasing={"marker": {"color": "#f85149"}},
                totals={"marker": {"color": "#58a6ff"}},
            )
        )
        fig.update_layout(
            template="plotly_dark",
            title="Net Amount Waterfall Bridge by Category",
            height=460,
        )
        return html.Div(style=CARD_STYLE, children=[dcc.Graph(figure=fig)])

    # tab-cohorts
    cohort_df = build_cohort_matrix(df)
    if cohort_df.empty:
        return html.Div(style=CARD_STYLE, children="Not enough positive transaction data to compute cohorts.")

    fig = go.Figure(
        data=go.Heatmap(
            z=cohort_df.values,
            x=cohort_df.columns,
            y=cohort_df.index,
            colorscale="Blues",
            text=cohort_df.values,
            texttemplate="%{text}%",
            hovertemplate="Cohort: %{y}<br>Period: %{x}<br>Retention: %{z}%<extra></extra>",
        )
    )
    fig.update_layout(
        template="plotly_dark",
        title="Customer Retention Cohort Matrix (% Active vs. First Purchase Month)",
        xaxis_title="Months Since First Purchase",
        yaxis_title="Acquisition Cohort Month",
        height=500,
    )
    return html.Div(style=CARD_STYLE, children=[dcc.Graph(figure=fig)])


if __name__ == "__main__":
    app.run(debug=True)