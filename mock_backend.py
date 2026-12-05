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
# Member 2 strategy universe. These are implementation mappings for the class
# project, not personalized investment recommendations.
SAMPLE_PRICES = {"AAPL": 250.0, "ADBE": 315.0, "MSFT": 485.0,
                 "NVDA": 195.0, "AMZN": 230.0, "GOOGL": 190.0,
                 "VTI": 325.0, "IXUS": 75.0, "ILTB": 52.0,
                 "JNJ": 175.0, "COST": 950.0, "BRK-B": 505.0,
                 "JPM": 305.0, "VTV": 185.0}

def round_money(value: float) -> float:
    """Round to cents the same way the CSV export prints each holding."""
    return money_cents(value) / 100


def money_cents(value: float) -> int:
    """Convert a dollar amount to integer cents using two-decimal rounding."""
    text = f"{float(value):.2f}"
    sign = -1 if text.startswith("-") else 1
    dollars, cents = text.lstrip("-").split(".")
    return sign * (int(dollars) * 100 + int(cents))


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

    # Weights above are Member 2's strategy split. Prices and the five-day
    # trend come from Member 3. Share counts stay fixed across that window.
    from market_data import (
        MarketDataError,
        fallback_price,
        get_current_prices,
        get_portfolio_value_history,
        get_price_history,
        summarize_quotes,
    )

    tickers = [ticker for ticker, _weight in sorted_holdings]
    warnings: list[str] = []
    affected: list[str] = []

    try:
        quotes = get_current_prices(tickers)
    except MarketDataError as exc:
        quotes = {}
        warnings.append(str(exc))

    try:
        closes = get_price_history(tickers, days=5)
    except MarketDataError as exc:
        closes = pd.DataFrame()
        warnings.append(str(exc))

    summary = summarize_quotes(quotes)
    warnings.extend(summary["warnings"])
    affected.extend(summary["affected_tickers"])
    for note in list(closes.attrs.get("notes", [])):
        if note not in warnings:
            warnings.append(note)
    for ticker in list(closes.attrs.get("filled_tickers", [])):
        if ticker not in affected:
            affected.append(ticker)
    for ticker in list(closes.attrs.get("excluded_tickers", [])):
        if ticker not in affected:
            affected.append(ticker)
        message = (
            f"{ticker}: no adjusted-close history; "
            "left out of the 5-day portfolio total."
        )
        if message not in warnings:
            warnings.append(message)

    rows = []
    for (_ticker, _original_weight), allocated in zip(sorted_holdings, allocations):
        ticker = _ticker
        quote = quotes.get(ticker, {})
        latest = quote.get("price")
        reference = None
        if ticker in getattr(closes, "columns", []) and closes[ticker].notna().any():
            reference = float(closes[ticker].dropna().iloc[-1])
        if reference is None:
            reference = float(latest) if latest else fallback_price(ticker)
        if latest is None:
            latest = reference
        if reference is None or latest is None or reference <= 0 or latest <= 0:
            if ticker not in affected:
                affected.append(ticker)
            warnings.append(
                f"{ticker}: no usable price; holding left out and its dollars stayed in cash."
            )
            continue

        shares = allocated / float(reference)
        rows.append({
            "ticker": ticker,
            "weight": allocated / amount,
            "allocated_usd": allocated,
            "price_usd": float(latest),
            "shares": shares,
            "current_value_usd": round_money(shares * float(latest)),
            "reference_price": float(reference),
            "latest_price": float(latest),
            "as_of": quote.get("as_of"),
        })

    if not rows:
        raise MarketDataError("No holdings could be priced.")

    holdings_df = pd.DataFrame(rows)
    total_allocated = float(holdings_df["allocated_usd"].sum())
    cash_usd = round(amount - total_allocated, 2)

    try:
        value_history = get_portfolio_value_history(
            holdings_df[["ticker", "shares"]],
            days=5,
        )
    except MarketDataError as exc:
        warnings.append(str(exc))
        value_history = pd.DataFrame()

    if value_history.empty or "total_value" not in value_history.columns:
        dates = pd.bdate_range(end=pd.Timestamp(date.today()), periods=5)
        securities = amount - cash_usd
        history = pd.DataFrame({
            "date": dates,
            "portfolio_value_usd": [
                round(securities * factor + cash_usd, 2)
                for factor in (0.973, 0.986, 0.979, 0.994, 1.0)
            ],
        })
        warnings.append("Price history was unavailable, so the trend uses an offline fallback.")
    else:
        history = pd.DataFrame({
            "date": pd.to_datetime(value_history["date"]),
            "portfolio_value_usd": (
                value_history["total_value"].astype(float) + cash_usd
            ).round(2),
        })

    data_source = summary["data_source"]
    history_source = closes.attrs.get("source")
    if history_source == "fallback" and data_source in {"yfinance", "cache"}:
        data_source = "fallback"
    elif history_source == "cache" and data_source == "yfinance":
        data_source = "cache"

    holding_cents = sum(money_cents(value) for value in holdings_df["current_value_usd"])
    total_value_usd = (holding_cents + money_cents(cash_usd)) / 100

    return {
        "holdings": holdings_df,
        "history": history,
        "as_of": summary["as_of"],
        "total_value_usd": total_value_usd,
        "cash_usd": cash_usd,
        "data_source": data_source,
        "warnings": warnings,
        "affected_tickers": affected,
    }