"""Member 4 end-to-end acceptance tests.

These tests exercise the public contract used by the Streamlit app.  They use
the deterministic market-data fixture installed by ``conftest.py`` and never
require Yahoo Finance or an internet connection.
"""

from __future__ import annotations

import pandas as pd
import pytest

from mock_backend import STRATEGIES, generate_portfolio


REQUIRED_HOLDING_COLUMNS = {
    "ticker",
    "weight",
    "allocated_usd",
    "price_usd",
    "shares",
    "current_value_usd",
}
REQUIRED_PORTFOLIO_KEYS = {
    "holdings",
    "history",
    "total_value_usd",
    "cash_usd",
    "as_of",
    "data_source",
}


def test_case_01_minimum_investment_is_accepted():
    result = generate_portfolio(5000, ["Growth Investing"])

    assert result["holdings"]["allocated_usd"].sum() == pytest.approx(5000)
    assert result["cash_usd"] == pytest.approx(0)


def test_case_02_below_minimum_is_rejected():
    with pytest.raises(ValueError, match=r"at least \$5,000"):
        generate_portfolio(4999.99, ["Growth Investing"])


def test_empty_strategy_selection_is_rejected():
    with pytest.raises(ValueError, match="one or two distinct strategies"):
        generate_portfolio(5000, [])


def test_case_03_portfolio_contract_has_all_required_fields():
    result = generate_portfolio(12500, ["Ethical Investing"])

    assert REQUIRED_PORTFOLIO_KEYS <= set(result)
    assert REQUIRED_HOLDING_COLUMNS <= set(result["holdings"].columns)
    assert {"date", "portfolio_value_usd"} <= set(result["history"].columns)
    assert isinstance(result["holdings"], pd.DataFrame)
    assert isinstance(result["history"], pd.DataFrame)


@pytest.mark.parametrize("strategy", sorted(STRATEGIES))
def test_case_04_each_strategy_has_three_unique_holdings(strategy):
    result = generate_portfolio(5000, [strategy])
    holdings = result["holdings"]

    assert len(holdings) >= 3
    assert holdings["ticker"].is_unique
    assert (holdings["shares"] > 0).all()


def test_case_05_two_strategies_split_money_equally():
    result = generate_portfolio(10000, ["Ethical Investing", "Growth Investing"])
    holdings = result["holdings"]

    ethical = holdings[holdings["ticker"].isin(STRATEGIES["Ethical Investing"])]
    growth = holdings[holdings["ticker"].isin(STRATEGIES["Growth Investing"])]
    assert ethical["allocated_usd"].sum() == pytest.approx(5000)
    assert growth["allocated_usd"].sum() == pytest.approx(5000)


def test_case_06_duplicate_ticker_is_merged_and_weights_are_combined():
    result = generate_portfolio(10000, ["Ethical Investing", "Quality Investing"])
    holdings = result["holdings"].set_index("ticker")

    assert list(holdings.index).count("MSFT") == 1
    assert holdings.loc["MSFT", "weight"] == pytest.approx(1 / 3)


def test_case_07_allocations_and_cash_account_for_every_dollar():
    amount = 17777.77
    result = generate_portfolio(amount, ["Value Investing"])
    holdings = result["holdings"]

    assert holdings["allocated_usd"].sum() + result["cash_usd"] == pytest.approx(amount)
    assert holdings["weight"].sum() + result["cash_usd"] / amount == pytest.approx(1)


def test_case_08_history_has_five_weekday_sessions():
    result = generate_portfolio(7500, ["Index Investing"])
    history = result["history"].copy()
    dates = pd.to_datetime(history["date"])

    assert len(history) == 5
    assert dates.is_monotonic_increasing
    assert all(day < 5 for day in dates.dt.dayofweek)
    assert dates.dt.normalize().is_unique


def test_case_09_history_values_use_fixed_share_holdings():
    result = generate_portfolio(10000, ["Quality Investing"])
    holdings = result["holdings"]
    history = result["history"]

    # A fixed-share valuation must change with the deterministic five-day
    # prices, while still ending at the current securities value plus cash.
    assert history["portfolio_value_usd"].nunique() > 1
    expected_last = holdings["current_value_usd"].sum() + result["cash_usd"]
    assert history["portfolio_value_usd"].iloc[-1] == pytest.approx(expected_last, abs=0.02)


def test_case_10_market_status_and_source_are_visible_for_delivery():
    result = generate_portfolio(5000, ["Value Investing"])

    assert result["data_source"].lower() in {"mock", "fallback", "cache", "yfinance"}
    assert result["as_of"]
    assert result["holdings"]["as_of"].notna().all()
