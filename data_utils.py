import base64
import io
import tempfile

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def make_sample_transactions(n_rows: int = 800, seed: int = 42) -> pd.DataFrame:
    """Generate realistic transactional data for immediate testing."""
    rng = np.random.default_rng(seed)
    customers = [f"CUST-{i:03d}" for i in range(1, 141)]
    categories = ["Subscriptions", "Add-ons", "Consulting", "Hardware", "Refunds / Credits"]
    cat_weights = [0.34, 0.24, 0.18, 0.14, 0.10]

    start_date = pd.Timestamp("2025-01-01")
    dates = start_date + pd.to_timedelta(rng.integers(0, 365, size=n_rows), unit="D")

    chosen_cats = rng.choice(categories, size=n_rows, p=cat_weights)
    amounts = []
    for cat in chosen_cats:
        if cat == "Subscriptions":
            amounts.append(round(float(rng.normal(120, 30)), 2))
        elif cat == "Add-ons":
            amounts.append(round(float(rng.normal(45, 15)), 2))
        elif cat == "Consulting":
            amounts.append(round(float(rng.normal(320, 95)), 2))
        elif cat == "Hardware":
            amounts.append(round(float(rng.normal(190, 60)), 2))
        else:
            amounts.append(round(-abs(float(rng.normal(65, 25))), 2))

    df = pd.DataFrame({
        "Customer_ID": rng.choice(customers, size=n_rows),
        "Order_Date": pd.to_datetime(dates),
        "Category": chosen_cats,
        "Amount": amounts,
    })
    return df.sort_values("Order_Date").reset_index(drop=True)


def parse_uploaded_file(contents: str, filename: str) -> pd.DataFrame:
    """Decode a Dash dcc.Upload base64 string into a normalized DataFrame."""
    _, content_string = contents.split(",", 1)
    decoded = base64.b64decode(content_string)

    if filename.lower().endswith(".csv"):
        df = pd.read_csv(io.StringIO(decoded.decode("utf-8", errors="replace")))
    elif filename.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(decoded))
    else:
        raise ValueError("Unsupported file type. Please upload a .csv, .xlsx, or .xls file.")

    return normalize_transactions(df)


def normalize_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize common column names so varied CSV/Excel files work smoothly."""
    rename_map = {}
    for col in df.columns:
        low = col.strip().lower().replace(" ", "_")
        if low in {"customer_id", "customer", "client_id", "user_id"}:
            rename_map[col] = "Customer_ID"
        elif low in {"order_date", "date", "transaction_date", "created_at", "timestamp"}:
            rename_map[col] = "Order_Date"
        elif low in {"category", "segment", "product", "type", "plan"}:
            rename_map[col] = "Category"
        elif low in {"amount", "revenue", "total", "value", "price", "net_amount"}:
            rename_map[col] = "Amount"

    out = df.rename(columns=rename_map).copy()

    required = {"Customer_ID", "Order_Date", "Category", "Amount"}
    missing = required - set(out.columns)
    if missing:
        raise ValueError(
            f"Missing required columns after auto-mapping: {sorted(missing)}. "
            f"Found columns: {list(df.columns)}"
        )

    out["Customer_ID"] = out["Customer_ID"].astype(str).str.strip()
    out["Order_Date"] = pd.to_datetime(out["Order_Date"], errors="coerce")
    out["Category"] = out["Category"].fillna("Uncategorized").astype(str).str.strip()
    out["Amount"] = pd.to_numeric(out["Amount"], errors="coerce")

    out = out.dropna(subset=["Order_Date", "Amount"]).sort_values("Order_Date").reset_index(drop=True)
    return out


def build_pareto_df(df: pd.DataFrame, group_col: str = "Category") -> pd.DataFrame:
    """Compute positive value totals and cumulative percentage for Pareto (80/20)."""
    pos = df[df["Amount"] > 0].groupby(group_col, as_index=False)["Amount"].sum()
    pos = pos.sort_values("Amount", ascending=False).reset_index(drop=True)
    total = pos["Amount"].sum()
    if total == 0 or pos.empty:
        return pd.DataFrame(columns=[group_col, "Amount", "CumPct"])
    pos["CumPct"] = (pos["Amount"].cumsum() / total) * 100.0
    return pos


def build_cohort_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Build a month-over-month customer retention percentage matrix."""
    temp = df[df["Amount"] > 0].copy()
    if temp.empty:
        return pd.DataFrame()

    temp["OrderMonth"] = temp["Order_Date"].dt.to_period("M")
    temp["CohortMonth"] = temp.groupby("Customer_ID")["OrderMonth"].transform("min")

    temp["CohortIndex"] = (
        (temp["OrderMonth"].dt.year - temp["CohortMonth"].dt.year) * 12
        + (temp["OrderMonth"].dt.month - temp["CohortMonth"].dt.month)
    )

    cohort_counts = (
        temp.groupby(["CohortMonth", "CohortIndex"])["Customer_ID"]
        .nunique()
        .reset_index()
    )
    pivot_counts = cohort_counts.pivot(
        index="CohortMonth", columns="CohortIndex", values="Customer_ID"
    )
    if pivot_counts.empty or 0 not in pivot_counts.columns:
        return pd.DataFrame()

    cohort_sizes = pivot_counts[0]
    retention = pivot_counts.divide(cohort_sizes, axis=0) * 100.0
    retention.index = retention.index.astype(str)
    retention.columns = [f"Month +{int(c)}" for c in retention.columns]
    return retention.round(1)


def _save_fig_png(fig: go.Figure, path: str, width: int = 900, height: int = 460) -> None:
    """Save a Plotly figure as a PNG using Kaleido if available, else fallback to Matplotlib."""
    try:
        fig.write_image(path, width=width, height=height, scale=2)
    except Exception:
        plt.figure(figsize=(9, 4.5), dpi=150)
        for trace in fig.data:
            if trace.type == "bar":
                plt.bar(trace.x, trace.y, label=trace.name or "")
            elif trace.type == "scatter":
                plt.plot(trace.x, trace.y, marker="o", label=trace.name or "")
            elif trace.type == "waterfall":
                plt.bar(trace.x, trace.y, label=trace.name or "")
            elif trace.type == "heatmap":
                plt.imshow(trace.z, aspect="auto", cmap="Blues")
                plt.colorbar(label="Retention %")
                plt.xticks(range(len(trace.x)), trace.x, rotation=45, ha="right")
                plt.yticks(range(len(trace.y)), trace.y)
        if any(getattr(t, "name", None) for t in fig.data if t.type != "heatmap"):
            plt.legend()
        plt.title(fig.layout.title.text or "Chart")
        plt.tight_layout()
        plt.savefig(path)
        plt.close()


def build_pdf_report(df: pd.DataFrame) -> bytes:
    """Build a multi-page PDF containing KPIs and all 3 visualizations."""
    styles = getSampleStyleSheet()
    net_total = df["Amount"].sum()
    tx_count = len(df)
    uniq_customers = df["Customer_ID"].nunique()
    avg_order = df["Amount"].mean()

    pareto = build_pareto_df(df, "Category")
    fig_pareto = make_subplots(specs=[[{"secondary_y": True}]])
    fig_pareto.add_trace(go.Bar(x=pareto["Category"], y=pareto["Amount"], name="Positive Amount ($)"), secondary_y=False)
    fig_pareto.add_trace(
        go.Scatter(x=pareto["Category"], y=pareto["CumPct"], name="Cumulative %", mode="lines+markers"),
        secondary_y=True,
    )
    fig_pareto.update_layout(title="Category Pareto (80/20) Analysis", template="plotly_white")

    by_cat = df.groupby("Category", as_index=False)["Amount"].sum().sort_values("Amount", ascending=False)
    fig_wf = go.Figure(
        go.Waterfall(
            name="Net Bridge",
            orientation="v",
            measure=["relative"] * len(by_cat) + ["total"],
            x=list(by_cat["Category"]) + ["Net Total"],
            y=list(by_cat["Amount"]) + [float(by_cat["Amount"].sum())],
        )
    )
    fig_wf.update_layout(title="Net Amount Waterfall Bridge by Category", template="plotly_white")

    cohort_df = build_cohort_matrix(df)
    fig_cohort = go.Figure(
        data=go.Heatmap(
            z=cohort_df.fillna(0).values,
            x=cohort_df.columns,
            y=cohort_df.index,
            colorscale="Blues",
        )
    )
    fig_cohort.update_layout(title="Customer Retention Cohort Matrix (%)", template="plotly_white")

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = f"{tmpdir}/financial_cohort_report.pdf"
        p1, p2, p3 = f"{tmpdir}/pareto.png", f"{tmpdir}/waterfall.png", f"{tmpdir}/cohort.png"
        _save_fig_png(fig_pareto, p1)
        _save_fig_png(fig_wf, p2)
        _save_fig_png(fig_cohort, p3)

        doc = SimpleDocTemplate(pdf_path, pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
        story = [
            Paragraph("Financial & Cohort Analysis Report", styles["Title"]),
            Spacer(1, 12),
            Table(
                [
                    ["Net Amount", "Transactions", "Unique Customers", "Avg Transaction"],
                    [f"${net_total:,.2f}", f"{tx_count:,}", f"{uniq_customers:,}", f"${avg_order:,.2f}"],
                ],
                colWidths=[1.6 * inch] * 4,
                style=TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f6feb")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("PADDING", (0, 0), (-1, -1), 8),
                ]),
            ),
            Spacer(1, 18),
            Paragraph("1. Category Pareto (80/20) Analysis", styles["Heading2"]),
            RLImage(p1, width=6.8 * inch, height=3.4 * inch),
            PageBreak(),
            Paragraph("2. Net Amount Waterfall Bridge", styles["Heading2"]),
            RLImage(p2, width=6.8 * inch, height=3.4 * inch),
            Spacer(1, 18),
            Paragraph("3. Customer Retention Cohort Matrix", styles["Heading2"]),
            RLImage(p3, width=6.8 * inch, height=3.4 * inch),
        ]
        doc.build(story)

        with open(pdf_path, "rb") as f:
            return f.read()