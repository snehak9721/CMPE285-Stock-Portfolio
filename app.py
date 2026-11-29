
"""CMPE 285 Stock Portfolio Suggestion Engine dashboard."""

import altair as alt
import pandas as pd
import streamlit as st

from market_data import market_data_mode
from mock_backend import STRATEGIES, generate_portfolio

# ----------------------------------------------------
# PAGE CONFIGURATION
# ----------------------------------------------------

st.set_page_config( 
    page_title="Stock Portfolio Suggestion Engine",
    page_icon="📈",
    layout="wide",
)

st.title("Stock Portfolio Suggestion Engine")
st.caption("CMPE 285 | Team Project | Integrated Application")

if market_data_mode() == "mock":
    st.warning(
        "DEMO MODE: MARKET_DATA_MODE=mock is on. Prices and the five-day "
        "trend are deterministic offline data, not market quotes or investment advice."
    )
else:
    st.caption(
        "Prices are the latest available from Yahoo Finance and can be delayed. "
        "They are not investment advice."
    )

# ----------------------------------------------------
# SIDEBAR - USER INPUTS
# ----------------------------------------------------

strategy_options = list(STRATEGIES)

with st.sidebar:
    st.header("Build Your Portfolio")

    amount = st.number_input(
        "Investment Amount (USD)",
        min_value=0.0,
        value=10000.0,
        step=500.0,
        format="%.2f",
    )

    st.caption("Minimum investment: $5,000 USD")

    st.divider()

    st.subheader("Investment Strategies")

    primary_strategy = st.selectbox(
        "Primary Investment Strategy",
        options=strategy_options,
        index=None,
        placeholder="Select your first strategy",
    )

    remaining_strategies = [
        strategy
        for strategy in strategy_options
        if strategy != primary_strategy
    ]

    secondary_strategy = st.selectbox(
        "Second Investment Strategy (Optional)",
        options=remaining_strategies,
        index=None,
        placeholder="Optional: Select a second strategy",
    )

    strategies = []

    if primary_strategy:
        strategies.append(primary_strategy)

    if secondary_strategy and primary_strategy:
        strategies.append(secondary_strategy)

    st.divider()

    generate = st.button(
        "Generate Portfolio",
        type="primary",
        use_container_width=True,
    )

# ----------------------------------------------------
# INPUT VALIDATION
# ----------------------------------------------------

if generate:

    if amount < 5000:
        st.error("Please enter an investment amount of at least $5,000.")
        st.session_state.pop("portfolio", None)

    elif not primary_strategy:
        st.error("Please select at least one investment strategy.")
        st.session_state.pop("portfolio", None)

    else:
        try:
            with st.spinner("Fetching latest available prices..."):
                portfolio_result = generate_portfolio(amount, strategies)

            st.session_state["portfolio"] = portfolio_result

            st.session_state["inputs"] = (
                amount,
                list(strategies),
            )

            st.success("Portfolio generated successfully!")

        except Exception as error:
            st.session_state.pop("portfolio", None)
            st.error(f"Unable to generate portfolio: {error}")

# ----------------------------------------------------
# INITIAL APPLICATION STATE
# ----------------------------------------------------

if "portfolio" not in st.session_state:

    st.info(
        "Enter an amount of at least $5,000, "
        "select one or two investment strategies, "
        "and click Generate Portfolio."
    )

    st.stop()

portfolio = st.session_state["portfolio"]

prior_amount, prior_strategies = st.session_state["inputs"]

if amount != prior_amount or strategies != prior_strategies:
    st.info(
        "Your inputs have changed. "
        "Click Generate Portfolio to update the results."
    )

holdings = portfolio["holdings"]
history = portfolio["history"]

market_warnings = portfolio.get("warnings") or []
if market_warnings:
    affected = portfolio.get("affected_tickers") or []
    notice = "Market data warning. "
    if affected:
        notice += "Affected tickers: " + ", ".join(affected) + ". "
    notice += " ".join(market_warnings)
    st.warning(notice)

# ----------------------------------------------------
# PORTFOLIO OVERVIEW
# ----------------------------------------------------

st.subheader("Portfolio Overview")

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        "Initial Investment",
        f"${prior_amount:,.2f}",
    )

with col2:
    st.metric(
        "Current Portfolio Value",
        f"${portfolio['total_value_usd']:,.2f}",
        delta=round(portfolio["total_value_usd"] - prior_amount, 2),
    )

with col3:
    st.metric(
        "Number of Securities",
        len(holdings),
    )

st.caption(
    f"Selected Strategies: {', '.join(prior_strategies)} "
    f"| Data source: {portfolio.get('data_source', 'unknown')} "
    f"| Quote Status: {portfolio['as_of']}"
)

st.divider()

# ----------------------------------------------------
# PORTFOLIO HOLDINGS AND ALLOCATION
# ----------------------------------------------------

left, right = st.columns([3, 2])

with left:

    st.subheader("Suggested Holdings")

    view = holdings.rename(
        columns={
            "ticker": "Ticker",
            "weight": "Weight",
            "allocated_usd": "Allocation ($)",
            "price_usd": "Latest Available Price ($)",
            "shares": "Fractional Shares",
            "current_value_usd": "Current Value ($)",
            "as_of": "As Of",
        }
    )
    display_columns = [
        "Ticker",
        "Weight",
        "Allocation ($)",
        "Latest Available Price ($)",
        "Fractional Shares",
        "Current Value ($)",
        "As Of",
    ]
    view = view[[column for column in display_columns if column in view.columns]]

    st.dataframe(
        view.style.format(
            {
                "Weight": "{:.1%}",
                "Allocation ($)": "${:,.2f}",
                "Latest Available Price ($)": "${:,.2f}",
                "Fractional Shares": "{:.4f}",
                "Current Value ($)": "${:,.2f}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "Share counts use the last adjusted close. "
        "The price and current value use the latest available price, which can be delayed."
    )

with right:

    st.subheader("Allocation by Security")

    allocation_chart = (
        alt.Chart(holdings)
        .mark_bar(color="#2E86C1")
        .encode(
            x=alt.X(
                "ticker:N",
                title="Stock / ETF",
                sort=None,
            ),
            y=alt.Y(
                "allocated_usd:Q",
                title="Investment Allocation (USD)",
            ),
            tooltip=[
                alt.Tooltip("ticker:N", title="Ticker"),
                alt.Tooltip(
                    "allocated_usd:Q",
                    title="Allocation",
                    format="$,.2f",
                ),
            ],
        )
        .properties(height=300)
    )

    st.altair_chart(
        allocation_chart,
        use_container_width=True,
    )

# ----------------------------------------------------
# PORTFOLIO ALLOCATION SUMMARY
# ----------------------------------------------------

st.subheader("Portfolio Allocation Summary")

allocated_total = float(holdings["allocated_usd"].sum())
uninvested_cash = prior_amount - allocated_total

# Avoid displaying tiny floating-point differences
if abs(uninvested_cash) < 0.005:
    uninvested_cash = 0.0

summary_col1, summary_col2, summary_col3 = st.columns(3)

with summary_col1:
    st.metric(
        "Total Allocated",
        f"${allocated_total:,.2f}"
    )

with summary_col2:
    st.metric(
        "Uninvested Cash",
        f"${uninvested_cash:,.2f}"
    )

with summary_col3:
    st.metric(
        "Total Accounted For",
        f"${allocated_total + uninvested_cash:,.2f}"
    )


st.divider()

# ----------------------------------------------------
# FIVE-DAY PORTFOLIO TREND
# ----------------------------------------------------

st.subheader("Five Trading-Day Portfolio Trend")

history_df = history.copy()

history_df["date"] = pd.to_datetime(
    history_df["date"],
    errors="coerce",
)

history_df["portfolio_value_usd"] = pd.to_numeric(
    history_df["portfolio_value_usd"],
    errors="coerce",
)

history_df = history_df.dropna(
    subset=["date", "portfolio_value_usd"]
)

history_df = history_df.sort_values("date")

# Aggregate intraday observations to their final
# observation for each date.
history_df["trading_date"] = history_df["date"].dt.normalize()

history_df = (
    history_df.groupby("trading_date", as_index=False)
    .last()
    .tail(5)
)

# Create readable labels for the horizontal axis.
history_df["date_label"] = (
    history_df["trading_date"].dt.strftime("%b %d")
)

if not history_df.empty:

    trend_chart = (
        alt.Chart(history_df)
        .mark_line(
            point=True,
            strokeWidth=3,
            color="#2E86C1",
        )
        .encode(
            x=alt.X(
                "date_label:N",
                title="Trading Date",
                sort=None,
            ),
            y=alt.Y(
                "portfolio_value_usd:Q",
                title="Portfolio Value (USD)",
                scale=alt.Scale(zero=False),
            ),
            tooltip=[
                alt.Tooltip(
                    "date_label:N",
                    title="Date",
                ),
                alt.Tooltip(
                    "portfolio_value_usd:Q",
                    title="Portfolio Value",
                    format="$,.2f",
                ),
            ],
        )
        .properties(height=350)
    )

    st.altair_chart(
        trend_chart,
        use_container_width=True,
    )

    st.caption(
        "Each point is the same share counts times that day's adjusted close, "
        "plus uninvested cash. It is not a stack of separate ticker charts."
    )

    with st.expander("View Five-Day Portfolio History"):

        history_view = history_df[
            ["date_label", "portfolio_value_usd"]
        ].rename(
            columns={
                "date_label": "Date",
                "portfolio_value_usd": "Portfolio Value ($)",
            }
        )

        st.dataframe(
            history_view,
            use_container_width=True,
            hide_index=True,
        )

else:
    st.warning("No portfolio history is available.")




# ----------------------------------------------------
# DOWNLOAD PORTFOLIO
# ----------------------------------------------------

st.divider()
st.subheader("Export Portfolio")

# Use the same holdings data shown in the dashboard
export_df = holdings.copy()

# Format monetary values to 2 decimal places
for column in [
    "allocated_usd",
    "price_usd",
    "current_value_usd",
    "reference_price",
    "latest_price",
]:
    if column in export_df.columns:
        export_df[column] = export_df[column].map(
            lambda value: f"{value:.2f}"
        )

# Format fractional shares to 4 decimal places
export_df["shares"] = export_df["shares"].map(
    lambda value: f"{value:.4f}"
)

# Format portfolio weights to 6 decimal places
export_df["weight"] = export_df["weight"].map(
    lambda value: f"{value:.6f}"
)

# Export the same holdings displayed in the dashboard
csv = export_df.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Portfolio CSV",
    data=csv,
    file_name="portfolio_demo.csv",
    mime="text/csv",
)


# ----------------------------------------------------
# DOWNLOAD ALLOCATION SUMMARY CSV
# ----------------------------------------------------

summary_df = pd.DataFrame([
    {
        "Metric": "Initial Investment",
        "Amount USD": round(prior_amount, 2)
    },
    {
        "Metric": "Total Allocated",
        "Amount USD": round(allocated_total, 2)
    },
    {
        "Metric": "Uninvested Cash",
        "Amount USD": round(uninvested_cash, 2)
    },
    {
        "Metric": "Total Accounted For",
        "Amount USD": round(
            allocated_total + uninvested_cash, 2
        )
    }
])

st.download_button(
    label="Download Allocation Summary CSV",
    data=summary_df.to_csv(index=False),
    file_name="allocation_summary.csv",
    mime="text/csv"
)

