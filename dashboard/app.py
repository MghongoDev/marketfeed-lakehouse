"""Streamlit view of the Equibles insider marts. Local use only until consent."""
import os
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVE_DIR = Path(os.getenv("SERVE_DIR", PROJECT_ROOT / "data" / "serve"))

st.set_page_config(
    page_title="MarketFeed insider activity",
    page_icon=":bar_chart:",
    layout="wide",
)

st.title("MarketFeed insider activity")
st.warning(
    "Local only. Equibles has not given written consent to publish prices or "
    "figures derived from them. Do not share screenshots or a public URL."
)


@st.cache_data(show_spinner=False)
def load(name):
    path = SERVE_DIR / f"{name}.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


activity = load("insider_activity_by_ticker")
returns = load("price_vs_insider_activity")
context = load("insider_macro_context")
run_log = load("pipeline_run_log")

if activity.empty:
    st.info(
        "No exported marts yet. Run `python scripts/export_gold_marts.py` after "
        "`dbt build`."
    )
    st.stop()

tickers = sorted(activity["ticker"].dropna().unique())
selected = st.sidebar.multiselect("Tickers", tickers, default=tickers)
if not selected:
    st.stop()

activity = activity[activity["ticker"].isin(selected)]
returns = returns[returns["ticker"].isin(selected)]
context = context[context["ticker"].isin(selected)]

net_total = activity["net_value"].sum()
buy_total = activity["buy_value"].sum()
sell_total = activity["sell_value"].sum()
clusters = int(activity["cluster_buy"].fillna(False).sum())

left, middle, right, last = st.columns(4)
left.metric("Net insider value", f"${net_total:,.0f}")
middle.metric("Buy value", f"${buy_total:,.0f}")
right.metric("Sell value", f"${sell_total:,.0f}")
last.metric("Cluster-buy weeks", f"{clusters:,}")

st.subheader("Weekly net insider value")
weekly = (
    activity.groupby(["week_start", "ticker"], as_index=False)["net_value"].sum()
)
st.bar_chart(weekly.pivot(index="week_start", columns="ticker", values="net_value"))

st.subheader("Cluster-buy events")
cluster_rows = activity[activity["cluster_buy"].fillna(False)]
if cluster_rows.empty:
    st.caption("No cluster buys in the exported window.")
else:
    st.dataframe(
        cluster_rows[
            ["ticker", "week_start", "distinct_buyers", "net_value", "buy_value"]
        ].sort_values(["week_start", "ticker"], ascending=False),
        hide_index=True,
        use_container_width=True,
    )

st.subheader("Post-filing returns against the tracked-ticker benchmark")
horizons = {
    "return_1d": "1 day",
    "return_5d": "5 days",
    "return_20d": "20 days",
}
benchmarks = {
    "benchmark_return_1d": "1 day",
    "benchmark_return_5d": "5 days",
    "benchmark_return_20d": "20 days",
}
insider = returns.melt(
    id_vars=["ticker"],
    value_vars=list(horizons),
    var_name="column",
    value_name="return",
)
insider["horizon"] = insider["column"].map(horizons)
bench = returns.melt(
    id_vars=["ticker"],
    value_vars=list(benchmarks),
    var_name="column",
    value_name="return",
)
bench["horizon"] = bench["column"].map(benchmarks)
chart = pd.DataFrame(
    {
        "Insider": insider.groupby("horizon")["return"].mean(),
        "Benchmark": bench.groupby("horizon")["return"].mean(),
    }
).reindex(["1 day", "5 days", "20 days"])
st.bar_chart(chart)

st.subheader("Monthly insider value with macro context")
if context.empty:
    st.caption("No macro context rows in the exported window.")
else:
    st.line_chart(
        context.pivot(
            index="month_start", columns="ticker", values="net_value"
        ).sort_index()
    )

st.subheader("Freshness")
if run_log.empty:
    st.caption("No pipeline run log exported.")
else:
    latest = run_log.sort_values("logged_at").iloc[-1]
    st.write(
        f"Last run: {latest['logged_at']} | {latest['dag_id']} | "
        f"{latest['status']} | endpoint {latest['endpoint']}"
    )
if not returns.empty and returns["entry_date"].notna().any():
    st.caption(f"Latest entry date in the return mart: {returns['entry_date'].max()}")

with st.expander("Limitations"):
    st.markdown(
        """
- Coverage is US filers on the Equibles Free plan and the tracked tickers only.
- Ten tickers cannot support a claim about insider trading behaviour.
- Filing dates have no time of day, so entry is the first trading day after the filing.
- `adjustedClose` includes dividends and is restated after later dividends.
- Returns are null when the future price is missing or an unadjusted split falls in the window.
- Results are exploratory, not investment advice.
        """
    )

st.caption("Data by Equibles. Local use only until written consent.")
