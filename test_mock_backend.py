import pytest
from mock_backend import generate_portfolio, money_cents, round_money

def test_minimum_amount():
    with pytest.raises(ValueError):
        generate_portfolio(4999, ["Index Investing"])

def test_one_strategy_three_holdings():
    result = generate_portfolio(5000, ["Index Investing"])
    assert len(result["holdings"]) >= 3
    assert result["holdings"]["weight"].sum() == pytest.approx(1)
    assert result["holdings"]["allocated_usd"].sum() == pytest.approx(5000)

def test_portfolio_total_matches_rounded_holding_values():
    # These cents round down individually but the raw sum rounds up.
    raw_values = [1.004, 1.004]
    rounded_values = [round_money(value) for value in raw_values]
    assert rounded_values == [1.00, 1.00]
    assert sum(money_cents(value) for value in rounded_values) == 200
    assert round(sum(raw_values), 2) == 2.01

    result = generate_portfolio(10000, ["Index Investing"])
    holdings = result["holdings"]
    csv_values = [float(f"{value:.2f}") for value in holdings["current_value_usd"]]
    assert sum(money_cents(value) for value in csv_values) + money_cents(result["cash_usd"]) == money_cents(
        result["total_value_usd"]
    )


def test_two_strategies_merge_duplicates():
    result = generate_portfolio(10000, ["Ethical Investing", "Quality Investing"])
    holdings = result["holdings"]
    assert holdings["ticker"].is_unique
    assert holdings["weight"].sum() == pytest.approx(1)
    assert len(result["history"]) == 5
