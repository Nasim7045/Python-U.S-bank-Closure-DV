from pathlib import Path
import pandas as pd
import plotly.graph_objects as go


def load_fdic_data(csv_path: str) -> pd.DataFrame:
    """Load and normalize FDIC failed bank CSV columns across slight naming variations."""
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
        elif key in {"fund", "insurance_fund"}:
            rename_map[col] = "Fund"

    out = df.rename(columns=rename_map).copy()

    if "Closing_Date" not in out.columns:
        raise ValueError(f"Could not find a Closing Date column. Found: {list(df.columns)}")

    out["Closing_Date"] = pd.to_datetime(out["Closing_Date"], errors="coerce")
    out = out.dropna(subset=["Closing_Date"]).copy()

    out["Close_Year"] = out["Closing_Date"].dt.year
    out["Close_Month"] = out["Closing_Date"].dt.to_period("M").astype(str)

    if "State" in out.columns:
        out["State"] = out["State"].astype(str).str.strip().str.upper()
    else:
        out["State"] = "UNKNOWN"

    if "Acquiring_Institution" in out.columns:
        out["Acquiring_Institution"] = (
            out["Acquiring_Institution"]
            .fillna("None / No Acquirer")
            .astype(str)
            .str.strip()
        )
    else:
        out["Acquiring_Institution"] = "Unknown"

    if "Bank_Name" not in out.columns:
        out["Bank_Name"] = "Unnamed Bank"

    return out.sort_values("Closing_Date").reset_index(drop=True)


def build_report(csv_path: str, output_html: str = "fdic_failed_banks_report.html") -> None:
    df = load_fdic_data(csv_path)

    total_banks = len(df)
    unique_states = df["State"].nunique()
    year_min, year_max = int(df["Close_Year"].min()), int(df["Close_Year"].max())
    top_state = df["State"].value_counts().index[0]
    top_state_count = int(df["State"].value_counts().iloc[0])

    # 1. Failures by Year
    by_year = df.groupby("Close_Year").size().reset_index(name="Failures")
    fig_year = go.Figure(
        go.Bar(
            x=by_year["Close_Year"],
            y=by_year["Failures"],
            marker_color="#388bfd",
            hovertemplate="Year: %{x}<br>Closed Banks: %{y}<extra></extra>",
        )
    )
    fig_year.update_layout(
        template="plotly_dark",
        title="Bank Closures by Year",
        xaxis_title="Year",
        yaxis_title="Number of Banks",
        height=400,
    )
    fig_year.update_xaxes(type="category")

    # 2. Top 15 States
    by_state = df["State"].value_counts().head(15).sort_values(ascending=True)
    fig_state = go.Figure(
        go.Bar(
            x=by_state.values,
            y=by_state.index,
            orientation="h",
            marker_color="#3fb950",
            hovertemplate="State: %{y}<br>Closed Banks: %{x}<extra></extra>",
        )
    )
    fig_state.update_layout(
        template="plotly_dark",
        title="Top 15 States by Failed Banks",
        xaxis_title="Number of Banks",
        yaxis_title="State",
        height=450,
    )

    # 3. Top 12 Acquiring Institutions
    by_acq = df["Acquiring_Institution"].value_counts().head(12).sort_values(ascending=True)
    fig_acq = go.Figure(
        go.Bar(
            x=by_acq.values,
            y=by_acq.index,
            orientation="h",
            marker_color="#d29922",
            hovertemplate="Acquirer: %{y}<br>Banks Assumed: %{x}<extra></extra>",
        )
    )
    fig_acq.update_layout(
        template="plotly_dark",
        title="Top 12 Acquiring Institutions",
        xaxis_title="Banks Assumed",
        yaxis_title="Acquiring Institution",
        height=450,
        margin={"l": 240},
    )

    # Recent 15 closures table
    recent = df[["Closing_Date", "Bank_Name", "City", "State", "Acquiring_Institution"]].tail(15).iloc[::-1]
    recent_rows = "".join(
        f"<tr>"
        f"<td>{r['Closing_Date'].strftime('%Y-%m-%d')}</td>"
        f"<td>{r['Bank_Name']}</td>"
        f"<td>{r.get('City', '')}</td>"
        f"<td>{r['State']}</td>"
        f"<td>{r['Acquiring_Institution']}</td>"
        f"</tr>"
        for _, r in recent.iterrows()
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>FDIC Failed Banks Visual Report</title>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <style>
    body {{
      background: #0d1117;
      color: #e6edf3;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      margin: 0;
      padding: 28px;
    }}
    .container {{ max-width: 1200px; margin: 0 auto; }}
    .sub {{ color: #8b949e; margin-top: 4px; margin-bottom: 24px; }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 14px;
      margin-bottom: 24px;
    }}
    .card {{
      background: #161b22;
      border: 1px solid #30363d;
      border-radius: 10px;
      padding: 16px;
      margin-bottom: 20px;
    }}
    .kpi-label {{ font-size: 12px; color: #8b949e; }}
    .kpi-val {{ font-size: 22px; font-weight: 600; margin-top: 6px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #21262d; text-align: left; }}
    th {{ color: #8b949e; font-weight: 600; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>FDIC Failed Banks Visual Report</h1>
    <p class="sub">Source file: <strong>{Path(csv_path).name}</strong> &bull; Coverage: {year_min}–{year_max}</p>

    <div class="kpis">
      <div class="card"><div class="kpi-label">Total Failed Banks</div><div class="kpi-val">{total_banks:,}</div></div>
      <div class="card"><div class="kpi-label">Date Span</div><div class="kpi-val">{year_min} – {year_max}</div></div>
      <div class="card"><div class="kpi-label">States Represented</div><div class="kpi-val">{unique_states}</div></div>
      <div class="card"><div class="kpi-label">Most Affected State</div><div class="kpi-val">{top_state} ({top_state_count})</div></div>
    </div>

    <div class="card"><div id="chart-year"></div></div>
    <div class="card"><div id="chart-state"></div></div>
    <div class="card"><div id="chart-acq"></div></div>

    <div class="card">
      <h2 style="margin-top:0;">Most Recent 15 Bank Closures</h2>
      <table>
        <thead>
          <tr><th>Closing Date</th><th>Bank Name</th><th>City</th><th>State</th><th>Acquiring Institution</th></tr>
        </thead>
        <tbody>{recent_rows}</tbody>
      </table>
    </div>
  </div>

  <script>
    Plotly.newPlot("chart-year", {fig_year.to_json()}["data"], {fig_year.to_json()}["layout"], {{responsive: true}});
    Plotly.newPlot("chart-state", {fig_state.to_json()}["data"], {fig_state.to_json()}["layout"], {{responsive: true}});
    Plotly.newPlot("chart-acq", {fig_acq.to_json()}["data"], {fig_acq.to_json()}["layout"], {{responsive: true}});
  </script>
</body>
</html>
"""
    Path(output_html).write_text(html_doc, encoding="utf-8")
    print(f"Report saved to: {Path(output_html).resolve()}")


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    csv_file = base_dir / "download-data (1).csv"
    out_file = base_dir / "fdic_failed_banks_report.html"
    build_report(str(csv_file), str(out_file))
