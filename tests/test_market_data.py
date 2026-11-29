"""Unit tests for market data. Yahoo Finance is mocked; nothing here uses the network."""

from __future__ import annotations

import os
from datetime import datetime

import pandas as pd
import pytest

import market_data
from market_data import (
    MarketDataError,
    attach_latest_prices,
    get_current_prices,
    get_portfolio_value_history,
    get_price_history,
)

TRADING_DAYS = pd.to_datetime(
    [
        "2026-11-12",
        "2026-11-13",
        "2026-11-16",
        "2026-11-17",
        "2026-11-18",
        "2026-11-19",
        "2026-11-20",
        "2026-11-23",
        "2026-11-24",
        "2026-11-25",
        "2026-11-27",
    ]
)


def _use_live(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_MODE", "live")
    monkeypatch.setattr(market_data.time, "sleep", lambda *_args, **_kwargs: None)
    market_data.clear_caches()


def _frame(index, values, layout):
    tickers = list(values)
    if layout == "flat":
        ticker = tickers[0]
        return pd.DataFrame({"Open": values[ticker], "Close": values[ticker]}, index=index)
    if layout == "price_first":
        data = {}
        for ticker, series in values.items():
            data[("Open", ticker)] = series
            data[("Close", ticker)] = series
        frame = pd.DataFrame(data, index=index)
        frame.columns = pd.MultiIndex.from_tuples(frame.columns, names=["Price", "Ticker"])
        return frame
    if layout == "ticker_first":
        data = {}
        for ticker, series in values.items():
            data[(ticker, "Open")] = series
            data[(ticker, "Close")] = series
        frame = pd.DataFrame(data, index=index)
        frame.columns = pd.MultiIndex.from_tuples(frame.columns, names=["Ticker", "Price"])
        return frame
    raise AssertionError(layout)


def _install_download(monkeypatch, daily_values, *, layout="price_first", intraday=None, fail=False, omit=()):
    def raw(symbols, period, interval, auto_adjust):
        if fail:
            raise ConnectionError("yahoo unreachable")
        requested = [ticker for ticker in symbols if ticker not in omit]
        if interval == "1m":
            prices = intraday or {ticker: [daily_values[ticker][-1]] for ticker in requested}
            stamp = pd.Timestamp("2026-11-27 15:59", tz="America/New_York")
            return _frame([stamp], {ticker: prices[ticker] for ticker in requested}, "price_first")
        index = TRADING_DAYS
        values = {ticker: list(daily_values[ticker]) for ticker in requested}
        if len(requested) == 1 and layout == "flat":
            return _frame(index, values, "flat")
        return _frame(index, values, layout)

    monkeypatch.setattr(market_data, "_raw_download", raw)


def _series(start, count=11):
    return [start + offset for offset in range(count)]


def test_current_prices_include_every_ticker(monkeypatch):
    _use_live(monkeypatch)
    _install_download(
        monkeypatch,
        {"AAPL": _series(100), "MSFT": _series(200)},
    )

    prices = get_current_prices(["aapl", "MSFT"])

    assert set(prices) == {"AAPL", "MSFT"}
    for ticker, quote in prices.items():
        assert quote["ticker"] == ticker
        assert {"ticker", "price", "as_of", "source", "error"} <= set(quote)
        assert quote["source"] == "yfinance"
        assert quote["error"] is None
        assert isinstance(quote["price"], float)
        stamp = datetime.fromisoformat(quote["as_of"])
        assert stamp.tzinfo is not None
        assert stamp.hour == 15 and stamp.minute == 59


def test_bad_ticker_does_not_drop_the_others(monkeypatch):
    _use_live(monkeypatch)
    _install_download(monkeypatch, {"AAPL": _series(100)}, omit=("NOTATICKER",))

    prices = get_current_prices(["AAPL", "NOTATICKER"])

    assert prices["AAPL"]["error"] is None
    assert prices["AAPL"]["price"] == pytest.approx(110)
    assert prices["NOTATICKER"]["price"] is None
    assert prices["NOTATICKER"]["error"]
    assert "delisted" in prices["NOTATICKER"]["error"]

    history = get_price_history(["AAPL", "NOTATICKER"], days=5)
    assert list(history.columns) == ["AAPL"]
    assert "NOTATICKER" in history.attrs["excluded_tickers"]
    assert len(history) == 5


def test_network_failure_uses_cache_then_fallback(monkeypatch):
    _use_live(monkeypatch)
    state = {"fail": False}

    def raw(symbols, period, interval, auto_adjust):
        if state["fail"]:
            raise ConnectionError("yahoo unreachable")
        if interval == "1m":
            stamp = pd.Timestamp("2026-11-27 15:59", tz="America/New_York")
            return _frame([stamp], {"AAPL": [188.5]}, "price_first")
        return _frame(TRADING_DAYS, {"AAPL": _series(100)}, "flat")

    monkeypatch.setattr(market_data, "_raw_download", raw)

    first = get_current_prices(["AAPL"])
    assert first["AAPL"]["source"] == "yfinance"
    assert first["AAPL"]["price"] == pytest.approx(188.5)

    state["fail"] = True
    market_data.expire_ttl_caches()
    cached = get_current_prices(["AAPL"])
    assert cached["AAPL"]["source"] == "cache"
    assert cached["AAPL"]["price"] == pytest.approx(188.5)
    assert cached["AAPL"]["error"]

    state["fail"] = False
    market_data.expire_ttl_caches()
    saved_history = get_price_history(["AAPL"], days=5)
    assert saved_history.attrs["source"] == "yfinance"
    state["fail"] = True
    market_data.expire_ttl_caches()
    cached_history = get_price_history(["AAPL"], days=5)
    assert cached_history.attrs["source"] == "cache"
    assert len(cached_history) == 5

    market_data.clear_caches()
    fallback = get_current_prices(["AAPL"])
    history = get_price_history(["AAPL"], days=5)
    assert fallback["AAPL"]["source"] == "fallback"
    assert fallback["AAPL"]["price"] == pytest.approx(250.0)
    assert fallback["AAPL"]["error"]
    assert len(history) == 5
    assert history.attrs["source"] == "fallback"


def test_history_keeps_five_trading_days_across_gaps(monkeypatch):
    _use_live(monkeypatch)
    _install_download(monkeypatch, {"AAPL": _series(100), "MSFT": _series(200)})

    history = get_price_history(["AAPL", "MSFT"], days=5)

    assert len(history) == 5
    assert list(history.index) == list(TRADING_DAYS[-5:])
    weekend = {pd.Timestamp("2026-11-14"), pd.Timestamp("2026-11-15"), pd.Timestamp("2026-11-21"), pd.Timestamp("2026-11-22")}
    holiday = pd.Timestamp("2026-11-26")
    assert weekend.isdisjoint(history.index)
    assert holiday not in history.index
    assert history["AAPL"].iloc[-1] == pytest.approx(110)
    assert history["MSFT"].iloc[0] == pytest.approx(206)


@pytest.mark.parametrize("layout", ["price_first", "ticker_first"])
def test_multiindex_and_single_ticker_columns(monkeypatch, layout):
    _use_live(monkeypatch)
    _install_download(
        monkeypatch,
        {"AAPL": _series(10), "MSFT": _series(20)},
        layout=layout,
    )

    many = get_price_history(["AAPL", "MSFT"], days=5)
    assert list(many.columns) == ["AAPL", "MSFT"]
    assert len(many) == 5

    _install_download(monkeypatch, {"AAPL": _series(10)}, layout="flat")
    market_data.expire_ttl_caches()
    single = get_price_history(["AAPL"], days=5)
    assert list(single.columns) == ["AAPL"]
    assert len(single) == 5
    assert single["AAPL"].iloc[-1] == pytest.approx(20)


def test_history_forward_fills_inside_the_window(monkeypatch):
    _use_live(monkeypatch)
    apple = _series(100)
    microsoft = _series(200)
    apple[-4] = float("nan")
    _install_download(monkeypatch, {"AAPL": apple, "MSFT": microsoft})

    history = get_price_history(["AAPL", "MSFT"], days=5)

    assert len(history) == 5
    assert history["AAPL"].iloc[1] == pytest.approx(history["AAPL"].iloc[0])
    assert history["MSFT"].isna().sum() == 0
    assert history.attrs["filled_tickers"] == ["AAPL"]


def test_portfolio_value_uses_fixed_fractional_shares(monkeypatch):
    _use_live(monkeypatch)
    _install_download(
        monkeypatch,
        {"AAPL": _series(100), "MSFT": _series(40)},
    )
    holdings = [
        {"ticker": "AAPL", "shares": 1.5},
        {"ticker": "MSFT", "shares": 0.25},
    ]

    valued = get_portfolio_value_history(holdings, days=5)
    closes = get_price_history(["AAPL", "MSFT"], days=5)

    assert list(valued.columns[:2]) == ["date", "total_value"]
    assert len(valued) == 5
    for position, (_stamp, row) in enumerate(valued.iterrows()):
        apple = 1.5 * float(closes["AAPL"].iloc[position])
        microsoft = 0.25 * float(closes["MSFT"].iloc[position])
        assert row["AAPL"] == pytest.approx(apple)
        assert row["MSFT"] == pytest.approx(microsoft)
        assert row["total_value"] == pytest.approx(apple + microsoft)
    assert valued["AAPL"].iloc[0] / closes["AAPL"].iloc[0] == pytest.approx(1.5)
    assert valued["AAPL"].iloc[-1] / closes["AAPL"].iloc[-1] == pytest.approx(1.5)


def test_mock_mode_is_deterministic(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_MODE", "mock")
    market_data.clear_caches()

    first = get_current_prices(["msft", "AAPL"])
    second = get_current_prices(["AAPL", "MSFT"])
    assert first["AAPL"]["price"] == second["AAPL"]["price"] == pytest.approx(250.0)
    assert first["MSFT"]["price"] == pytest.approx(485.0)
    assert first["AAPL"]["source"] == "mock"
    assert first["AAPL"]["as_of"] == second["AAPL"]["as_of"]
    assert first["AAPL"]["error"] is None

    history_a = get_price_history(["AAPL", "MSFT"], days=5)
    history_b = get_price_history(["AAPL", "MSFT"], days=5)
    pd.testing.assert_frame_equal(history_a, history_b)
    assert len(history_a) == 5
    assert history_a["AAPL"].iloc[-1] == pytest.approx(250.0)
    assert list(history_a.index.dayofweek) == [0, 1, 2, 3, 4] or all(
        day < 5 for day in history_a.index.dayofweek
    )

    holdings = pd.DataFrame([{"ticker": "AAPL", "shares": 2.5}])
    valued = get_portfolio_value_history(holdings, days=5)
    assert valued["total_value"].iloc[-1] == pytest.approx(2.5 * 250.0)
    enriched = attach_latest_prices(holdings, prices=first)
    assert enriched.loc[0, "latest_price"] == pytest.approx(250.0)
    assert enriched.loc[0, "current_value"] == pytest.approx(625.0)


def test_empty_request_raises_market_data_error():
    with pytest.raises(MarketDataError):
        get_current_prices([])
    with pytest.raises(MarketDataError):
        get_portfolio_value_history([{"ticker": "AAPL"}])


@pytest.mark.network
@pytest.mark.skipif(
    os.getenv("RUN_NETWORK_TESTS") != "1",
    reason="Set RUN_NETWORK_TESTS=1 to call Yahoo Finance.",
)
def test_live_aapl_quote(monkeypatch):
    _use_live(monkeypatch)
    prices = get_current_prices(["AAPL"])
    history = get_price_history(["AAPL"], days=5)
    assert prices["AAPL"]["price"] > 0
    assert prices["AAPL"]["error"] is None
    assert len(history) == 5
