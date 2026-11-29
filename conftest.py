"""Keep the default test run offline and isolated from Yahoo Finance."""

import pytest

import market_data


@pytest.fixture(autouse=True)
def _offline_market_data(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_MODE", "mock")
    market_data.clear_caches()
    yield
    market_data.clear_caches()
