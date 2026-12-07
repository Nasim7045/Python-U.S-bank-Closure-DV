from pathlib import Path
import dash
from dash import Input, Output, State, dcc, html, dash_table
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def load_fdic_data(csv_path: str) -> pd.DataFrame:
    try:
        df = pd.read_csv(csv_path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df = pd.read_csv(csv_path, encoding="cp1252")

    rename_map = {}
    for col in df.columns:
        key = col.strip().lower().replace(" ", "_").replace("-", "_")
        if key in {"bank_name", "institution_name", "name"}:
            rename_map[col] = "Bank_Name"
        elif key in {"city"}:
            rename_map[col] = "City"
        elif key in {"state", "state_st", "st"}:
            rename_map[col] = "State"
        elif key in {"cert", "cert_no", "certificate_number"}:
            rename_map[col] = "Cert"
        elif key in {"acquiring_institution", "acquirer", "acquiring_bank"}:
            rename_map[col] = "Acquiring_Institution"
        elif key in {"closing_date", "close_date", "date_closed"}:
            rename_map[col] = "Closing_Date"

    out = df.rename(columns=rename_map).copy()
    out["Closing_Date"] = pd.to_datetime(out["Closing_Date"], errors="coerce")
    out = out.dropna(subset=["Closing_Date"]).copy()
    out["Close_Year"] = out["Closing_Date"].dt.year
    out["State"] = out["State"].astype(str).str.strip().str.upper()
    out["Acquiring_Institution"] = (
        out["Acquiring_Institution"].fillna("None / No Acquirer").astype(str).str.strip()
    )
    out["Closing_Date_Str"] = out["Closing_Date"].dt.strftime("%Y-%m-%d")
    return out.sort_values("Closing_Date", ascending=False).reset_index(drop=True)


BASE_DIR = Path(__file__).resolve().parent
DF = load_fdic_data(str(BASE_DIR / "download-data (1).csv"))
MIN_YEAR, MAX_YEAR = int(DF["Close_Year"].min()), int(DF["Close_Year"].max())
ALL_STATES = sorted(DF["State"].unique())

app = dash.Dash(__name__, title="FDIC Interactive BI Explorer")

CARD = {
    "backgroundColor": "#161b22",
    "border": "1px solid #30363d",
    "borderRadius": "10px",
    "padding": "14px",
}

app.layout = html.Div(
    style={
        "backgroundColor": "#0d1117",
        "color": "#e6edf3",
        "minHeight": "100vh",
        "fontFamily": "Inter, system-ui, -apple-system, sans-serif",
        "padding": "20px",
    },
    children=[
        dcc.Store(id="active-state-filter", data=None),
        dcc.Store(id="active-year-filter", data=None),
        html.Div(
            style={"maxWidth": "1380px", "margin": "0 auto"},
            children=[
                # Header + Reset
                html.Div(
                    style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "marginBottom": "14px"},
                    children=[
                        html.Div([
                            html.H1("FDIC Bank Failures — Interactive BI Dashboard", style={"margin": 0, "fontSize": "24px"}),
                            html.Div(id="filter-status", style={"color": "#58a6ff", "fontSize": "13px", "marginTop": "4px"}),
                        ]),
                        html.Button(
                            "Clear Chart Selections",
                            id="reset-btn",
                            n_clicks=0,
                            style={
                                "padding": "10px 16px",
                                "borderRadius": "8px",
                                "border": "1px solid #30363d",
                                "backgroundColor": "#21262d",
                                "color": "#e6edf3",
                                "cursor": "pointer",
                            },
                        ),
                    ],
                ),

                # Top Slicers (Power BI style)
                html.Div(
                    style={**CARD, "display": "grid", "gridTemplateColumns": "2fr 1fr", "gap": "20px", "marginBottom": "16px"},
                    children=[
                        html.Div([
                            html.Label("Closing Year Range Slicer", style={"fontSize": "12px", "color": "#8b949e"}),
                            dcc.RangeSlider(
                                id="year-slider",
                                min=MIN_YEAR,
                                max=MAX_YEAR,
                                step=1,
                                value=[MIN_YEAR, MAX_YEAR],
                                marks={y: str(y) for y in range(MIN_YEAR, MAX_YEAR + 1, 2)},
                            ),
                        ]),
                        html.Div([
                            html.Label("State Slicer (or click map/bars)", style={"fontSize": "12px", "color": "#8b949e"}),
                            dcc.Dropdown(
                                id="state-dropdown",
                                options=[{"label": s, "value": s} for s in ALL_STATES],
                                multi=True,
                                placeholder="All States...",
                                style={"color": "#0d1117"},
                            ),
                        ]),
                    ],
                ),

                # KPI Row
                html.Div(
                    id="kpi-cards",
                    style={"display": "grid", "gridTemplateColumns": "repeat(4, 1fr)", "gap": "12px", "marginBottom": "16px"},
                ),

                # Row 1: US Map + Yearly Timeline
                html.Div(
                    style={"display": "grid", "gridTemplateColumns": "1.1fr 1fr", "gap": "14px", "marginBottom": "14px"},
                    children=[
                        html.Div(style=CARD, children=[dcc.Graph(id="us-map", config={"displayModeBar": False})]),
                        html.Div(style=CARD, children=[dcc.Graph(id="year-bar", config={"displayModeBar": False})]),
                    ],
                ),

                # Row 2: Top Acquirers + Drill-down Data Table
                html.Div(
                    style={"display": "grid", "gridTemplateColumns": "1fr 1.2fr", "gap": "14px"},
                    children=[
                        html.Div(style=CARD, children=[dcc.Graph(id="acq-bar", config={"displayModeBar": False})]),
                        html.Div(
                            style=CARD,
                            children=[
                                html.H3("Filtered Bank Records (Search & Sort)", style={"marginTop": 0, "fontSize": "16px"}),
                                dash_table.DataTable(
                                    id="bank-table",
                                    columns=[
                                        {"name": "Date", "id": "Closing_Date_Str"},
                                        {"name": "Bank Name", "id": "Bank_Name"},
                                        {"name": "City", "id": "City"},
                                        {"name": "State", "id": "State"},
                                        {"name": "Acquirer", "id": "Acquiring_Institution"},
                                    ],
                                    page_size=10,
                                    sort_action="native",
                                    filter_action="native",
                                    style_table={"overflowX": "auto"},
                                    style_header={"backgroundColor": "#21262d", "color": "#e6edf3", "fontWeight": "600", "border": "1px solid #30363d"},
                                    style_cell={"backgroundColor": "#0d1117", "color": "#e6edf3", "border": "1px solid #21262d", "fontSize": "12px", "textAlign": "left", "padding": "6px"},
                                    style_filter={"backgroundColor": "#161b22", "color": "#e6edf3"},
                                ),
                            ],
                        ),
                    ],
                ),
            ],
        ),
    ],
)


@app.callback(
    Output("active-state-filter", "data"),
    Output("active-year-filter", "data"),
    Input("us-map", "clickData"),
    Input("year-bar", "clickData"),
    Input("reset-btn", "n_clicks"),
    State("active-state-filter", "data"),
    State("active-year-filter", "data"),
    prevent_initial_call=True,
)
def handle_cross_filter(map_click, year_click, _reset, cur_state, cur_year):
    trig = dash.ctx.triggered_id
    if trig == "reset-btn":
        return None, None
    if trig == "us-map" and map_click:
        clicked_state = map_click["points"][0]["location"]
        return (None if cur_state == clicked_state else clicked_state), cur_year
    if trig == "year-bar" and year_click:
        clicked_year = int(year_click["points"][0]["x"])
        return cur_state, (None if cur_year == clicked_year else clicked_year)
    return cur_state, cur_year


@app.callback(
    Output("kpi-cards", "children"),
    Output("us-map", "figure"),
    Output("year-bar", "figure"),
    Output("acq-bar", "figure"),
    Output("bank-table", "data"),
    Output("filter-status", "children"),
    Input("year-slider", "value"),
    Input("state-dropdown", "value"),
    Input("active-state-filter", "data"),
    Input("active-year-filter", "data"),
)
def update_dashboard(year_range, dropdown_states, clicked_state, clicked_year):
    dff = DF[(DF["Close_Year"] >= year_range[0]) & (DF["Close_Year"] <= year_range[1])]
    if dropdown_states:
        dff = dff[dff["State"].isin(dropdown_states)]

    # Map uses state-unfiltered slice so you can still click other states easily
    state_counts = dff.groupby("State").size().reset_index(name="Failures")
    fig_map = px.choropleth(
        state_counts,
        locations="State",
        locationmode="USA-states",
        color="Failures",
        scope="usa",
        color_continuous_scale="Blues",
        title="Failures by State (Click any state to cross-filter)",
    )
    fig_map.update_layout(template="plotly_dark", margin={"l": 0, "r": 0, "t": 40, "b": 0}, height=360, paper_bgcolor="#161b22", geo_bgcolor="#161b22")

    # Apply clicked state & year cross-filters for downstream visuals
    sub = dff.copy()
    if clicked_state:
        sub = sub[sub["State"] == clicked_state]

    by_year = sub.groupby("Close_Year").size().reset_index(name="Failures")
    colors_yr = ["#f78166" if (clicked_year and y == clicked_year) else "#388bfd" for y in by_year["Close_Year"]]
    fig_year = go.Figure(go.Bar(x=by_year["Close_Year"], y=by_year["Failures"], marker_color=colors_yr))
    fig_year.update_layout(template="plotly_dark", title="Closures by Year (Click a bar to filter)", height=360, margin={"t": 40, "b": 30}, paper_bgcolor="#161b22", plot_bgcolor="#161b22")
    fig_year.update_xaxes(type="category")

    if clicked_year:
        sub = sub[sub["Close_Year"] == clicked_year]

    by_acq = sub["Acquiring_Institution"].value_counts().head(10).sort_values(ascending=True)
    fig_acq = go.Figure(go.Bar(x=by_acq.values, y=by_acq.index, orientation="h", marker_color="#3fb950"))
    fig_acq.update_layout(template="plotly_dark", title="Top 10 Acquiring Institutions", height=380, margin={"l": 210, "t": 40, "b": 30}, paper_bgcolor="#161b22", plot_bgcolor="#161b22")

    top_st = f"{sub['State'].value_counts().index[0]} ({sub['State'].value_counts().iloc[0]})" if not sub.empty else "—"
    top_ac = sub["Acquiring_Institution"].value_counts().index[0] if not sub.empty else "—"

    kpis = [
        ("Filtered Failed Banks", f"{len(sub):,}"),
        ("States Affected", f"{sub['State'].nunique()}"),
        ("Top State in View", top_st),
        ("Top Acquirer", top_ac[:28] + ("..." if len(top_ac) > 28 else "")),
    ]
    kpi_html = [
        html.Div(style=CARD, children=[
            html.Div(lbl, style={"fontSize": "12px", "color": "#8b949e"}),
            html.Div(val, style={"fontSize": "20px", "fontWeight": "600", "marginTop": "4px"}),
        ])
        for lbl, val in kpis
    ]

    active_tags = []
    if clicked_state:
        active_tags.append(f"State = {clicked_state}")
    if clicked_year:
        active_tags.append(f"Year = {clicked_year}")
    status = "Active cross-filters: " + " | ".join(active_tags) if active_tags else "Tip: Click any state on the map or any bar on the timeline to cross-filter everything."

    return kpi_html, fig_map, fig_year, fig_acq, sub.to_dict("records"), status


if __name__ == "__main__":
    app.run(debug=True)