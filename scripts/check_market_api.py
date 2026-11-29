#!/usr/bin/env python3
"""Fetch latest available prices and five-day history for every strategy ticker.

This is the market-data API check. It always uses live mode.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["MARKET_DATA_MODE"] = "live"

from market_data import get_current_prices, get_price_history, get_ticker_universe  # noqa: E402


def main() -> int:
    tickers = get_ticker_universe()
    print(f"Strategy tickers ({len(tickers)}): {', '.join(tickers)}")
    print("Provider: Yahoo Finance via yfinance")
    print("Prices below are the latest available and can be delayed.")
    print()

    started = time.perf_counter()
    quotes = get_current_prices(tickers)
    latest_latency = time.perf_counter() - started

    started = time.perf_counter()
    history = get_price_history(tickers, days=5)
    history_latency = time.perf_counter() - started

    ok = [ticker for ticker, quote in quotes.items() if quote.get("error") is None and quote.get("price") is not None]
    failed = [ticker for ticker in quotes if ticker not in ok]

    print(f"Latest prices OK: {len(ok)}")
    print(f"Latest prices failed: {len(failed)}")
    if failed:
        print("Failed tickers: " + ", ".join(failed))
    print(f"Latest-price latency: {latest_latency:.2f}s")
    print(f"Five-day history latency: {history_latency:.2f}s")
    if history_latency < 0.05:
        print("History reused the daily batch already requested for latest prices.")
    print(f"History source: {history.attrs.get('source')}")
    excluded = history.attrs.get("excluded_tickers") or []
    if excluded:
        print("Left out of history: " + ", ".join(excluded))
    print()
    print("As-of timestamps (US/Eastern):")
    for ticker in tickers:
        quote = quotes[ticker]
        price = quote.get("price")
        price_text = f"{price:.2f}" if isinstance(price, (int, float)) else "n/a"
        print(
            f"  {ticker:6}  price={price_text:>10}  "
            f"as_of={quote.get('as_of')}  "
            f"status={quote.get('market_status')}  "
            f"source={quote.get('source')}  "
            f"error={quote.get('error')}"
        )
    print()
    print("Five trading-day adjusted closes:")
    if history.empty:
        print("  (no history rows)")
    else:
        print(history.round(2).to_string())
    print()
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"API check failed: {exc}")
        sys.exit(1)
