import pytest

from mock_backend import STRATEGIES, generate_portfolio


EXPECTED_STRATEGIES = {
    "Ethical Investing",
    "Growth Investing",
    "Index Investing",
    "Quality Investing",
    "Value Investing",
}


def test_all_required_strategies_are_available():
    assert set(STRATEGIES) == EXPECTED_STRATEGIES


def test_each_strategy_has_at_least_three_securities():
    assert all(len(tickers) >= 3 for tickers in STRATEGIES.values())
    assert all(len(tickers) == len(set(tickers)) for tickers in STRATEGIES.values())


@pytest.mark.parametrize("strategy", sorted(EXPECTED_STRATEGIES))
def test_each_strategy_allocates_the_full_amount(strategy):
    result = generate_portfolio(5000, [strategy])
    assert result["holdings"]["ticker"].is_unique
    assert result["holdings"]["allocated_usd"].sum() == pytest.approx(5000)
    assert result["holdings"]["weight"].sum() == pytest.approx(1)


def test_duplicate_security_is_merged_across_two_strategies():
    result = generate_portfolio(10000, ["Ethical Investing", "Quality Investing"])
    holdings = result["holdings"].set_index("ticker")
    assert list(holdings.index).count("MSFT") == 1
    assert holdings.loc["MSFT", "weight"] == pytest.approx(1 / 3)
