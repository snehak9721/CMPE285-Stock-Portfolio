"""Offline demonstration adapter. NOT real investment advice or market quotes."""
from datetime import date
import pandas as pd

STRATEGIES = {
    "Ethical Investing": ["AAPL", "ADBE", "MSFT"],
    "Growth Investing": ["NVDA", "AMZN", "GOOGL"],
    "Index Investing": ["VTI", "IXUS", "ILTB"],
    "Quality Investing": ["MSFT", "JNJ", "COST"],
    "Value Investing": ["BRK-B", "JPM", "VTV"],
}
# Illustrative placeholder tickers; final choices must be confirmed by Member 2.
SAMPLE_PRICES = {"AAPL": 250.0, "ADBE": 315.0, "MSFT": 485.0,
                 "NVDA": 195.0, "AMZN": 230.0, "GOOGL": 190.0,
                 "VTI": 325.0, "IXUS": 75.0, "ILTB": 52.0,
                 "JNJ": 175.0, "COST": 950.0, "BRK-B": 505.0,
                 "JPM": 305.0, "VTV": 185.0}

def allocate_exact_cents(amount, weights):
    """Allocate money in cents without rounding discrepancies."""
    from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

    total_cents = int(
        (Decimal(str(amount)) * 100).to_integral_value(
            rounding=ROUND_HALF_UP
        )
    )

    exact = [
        Decimal(total_cents) * Decimal(str(weight))
        for weight in weights
    ]

    base = [
        int(value.to_integral_value(rounding=ROUND_FLOOR))
        for value in exact
    ]

    remaining = total_cents - sum(base)

    order = sorted(
        range(len(weights)),
        key=lambda i: exact[i] - base[i],
        reverse=True,
    )

    for i in order[:remaining]:
        base[i] += 1

    return [cents / 100 for cents in base]

def generate_portfolio(amount: float, strategies: list[str]) -> dict:
    """Return an offline demo portfolio. Backend team can replace this interface."""
    if amount < 5000:
        raise ValueError("Investment amount must be at least $5,000.")
    if not 1 <= len(strategies) <= 2 or len(set(strategies)) != len(strategies):
        raise ValueError("Select one or two distinct strategies.")
    if any(s not in STRATEGIES for s in strategies):
        raise ValueError("Unknown strategy.")

    weights = {}
    for strategy in strategies:
        tickers = STRATEGIES[strategy]
        for ticker in tickers:
            weights[ticker] = weights.get(ticker, 0) + 1 / len(strategies) / len(tickers)
    
    # Calculate exact cent allocations using largest-remainder rounding
    sorted_holdings = sorted(weights.items())

    weight_values = [
        weight for ticker, weight in sorted_holdings
    ]

    allocations = allocate_exact_cents(
        amount,
        weight_values
    )

    rows = []

    for (ticker, original_weight), allocated in zip(
        sorted_holdings,
        allocations
    ):
        price = SAMPLE_PRICES[ticker]

        # Calculate shares using finalized allocation
        shares = allocated / price

        # Calculate portfolio value using the same shares
        current_value = shares * price

        # Recalculate weight based on finalized allocation
        actual_weight = allocated / amount

        rows.append({
            "ticker": ticker,
            "weight": actual_weight,
            "allocated_usd": allocated,
            "price_usd": price,
            "shares": shares,
            "current_value_usd": current_value
        })


    # Five BUSINESS dates, simulated historical movements. Not market data.
    days = pd.bdate_range(end=pd.Timestamp(date.today()), periods=5)
    daily_factors = [0.973, 0.986, 0.979, 0.994, 1.000]
    history = pd.DataFrame({"date": days, "portfolio_value_usd":
                            [round(amount * f, 2) for f in daily_factors]})
 
    holdings_df = pd.DataFrame(rows)

    total_allocated = float(
        holdings_df["allocated_usd"].sum()
    )

    cash_usd = round(amount - total_allocated, 2)

    total_value_usd = (
        float(holdings_df["current_value_usd"].sum())
        + cash_usd
    )

    return {
        "holdings": holdings_df,
        "history": history,
        "as_of": "Sample data - not a live quote",
        "total_value_usd": round(total_value_usd, 2),
        "cash_usd": cash_usd,
        "data_source": "MOCK"
    }

