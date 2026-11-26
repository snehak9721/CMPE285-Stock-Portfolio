import pytest
from mock_backend import generate_portfolio

def test_minimum_amount():
    with pytest.raises(ValueError):
        generate_portfolio(4999, ["Index Investing"])

def test_one_strategy_three_holdings():
    result = generate_portfolio(5000, ["Index Investing"])
    assert len(result["holdings"]) >= 3
    assert result["holdings"]["weight"].sum() == pytest.approx(1)
    assert result["holdings"]["allocated_usd"].sum() == pytest.approx(5000)

def test_two_strategies_merge_duplicates():
    result = generate_portfolio(10000, ["Ethical Investing", "Quality Investing"])
    holdings = result["holdings"]
    assert holdings["ticker"].is_unique
    assert holdings["weight"].sum() == pytest.approx(1)
    assert len(result["history"]) == 5
