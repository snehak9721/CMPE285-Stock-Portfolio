"""Market data for the Stock Portfolio Suggestion Engine.

Yahoo Finance (yfinance) is the only network provider. Core functions work
without a running Streamlit session. Latest figures are the most recent
available trade or close. These are delayed latest available prices.

History uses adjusted daily closes (yfinance ``auto_adjust=True``).
"""

from __future__ import annotations

import copy
import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

logger = logging.getLogger(__name__)

EASTERN = ZoneInfo("America/New_York")

LATEST_TTL_SECONDS = 60
HISTORY_TTL_SECONDS = 3600
RETRY_BACKOFF_SECONDS = 0.5
HISTORY_LOOKBACK = "1mo"
INTRADAY_LOOKBACK = "5d"

# Used only when Member 2's strategy module cannot be imported.
_FALLBACK_UNIVERSE = (
    "AAPL",
    "ADBE",
    "MSFT",
    "NVDA",
    "AMZN",
    "GOOGL",
    "VTI",
    "IXUS",
    "ILTB",
    "JNJ",
    "COST",
    "BRK-B",
    "JPM",
    "VTV",
)
_FALLBACK_PRICES: dict[str, float] = {
    "AAPL": 250.0,
    "ADBE": 315.0,
    "MSFT": 485.0,
    "NVDA": 195.0,
    "AMZN": 230.0,
    "GOOGL": 190.0,
    "VTI": 325.0,
    "IXUS": 75.0,
    "ILTB": 52.0,
    "JNJ": 175.0,
    "COST": 950.0,
    "BRK-B": 505.0,
    "JPM": 305.0,
    "VTV": 185.0,
}
_MOCK_FACTORS = (0.973, 0.986, 0.979, 0.994, 1.000)
_MOCK_AS_OF = datetime(2026, 1, 5, 16, 0, tzinfo=EASTERN)

_ttl_cache: dict[tuple, tuple[float, object]] = {}
_last_good_price: dict[str, dict] = {}
_last_good_close: dict[str, pd.Series] = {}
_st_wrapped: dict[str, object] = {}


class MarketDataError(Exception):
    """Market data could not be returned in a usable form."""


def market_data_mode() -> str:
    """Return ``mock`` when ``MARKET_DATA_MODE=mock``, otherwise ``live``."""
    mode = os.getenv("MARKET_DATA_MODE", "live").strip().lower()
    return "mock" if mode == "mock" else "live"


def clear_caches() -> None:
    """Drop TTL entries, last-good quotes, and any Streamlit cache wrappers."""
    _ttl_cache.clear()
    _last_good_price.clear()
    _last_good_close.clear()
    for cached in _st_wrapped.values():
        clear = getattr(cached, "clear", None)
        if clear is not None:
            try:
                clear()
            except Exception:
                logger.debug("Could not clear a Streamlit cache.", exc_info=True)
    _st_wrapped.clear()


def expire_ttl_caches() -> None:
    """Drop fresh TTL entries but keep last-good quotes for fallback."""
    _ttl_cache.clear()
    for cached in _st_wrapped.values():
        clear = getattr(cached, "clear", None)
        if clear is not None:
            try:
                clear()
            except Exception:
                logger.debug("Could not clear a Streamlit cache.", exc_info=True)


def get_ticker_universe() -> list[str]:
    """Strategy tickers from Member 2, or the built-in list if that import fails."""
    try:
        from mock_backend import STRATEGIES
    except Exception:
        logger.warning("Could not import strategy tickers; using the built-in universe.")
        return list(_FALLBACK_UNIVERSE)

    ordered: list[str] = []
    for tickers in STRATEGIES.values():
        for ticker in tickers:
            symbol = str(ticker).strip().upper()
            if symbol and symbol not in ordered:
                ordered.append(symbol)
    return ordered or list(_FALLBACK_UNIVERSE)


def get_current_prices(tickers: list[str]) -> dict[str, dict]:
    """Latest available price for each ticker.

    Every requested ticker is present. ``price`` is a float, or ``None`` when
    that symbol has no data. ``as_of`` is an ISO 8601 timestamp in US/Eastern
    when a price exists. ``source`` is ``yfinance``, ``cache``, ``fallback``,
    or ``mock``. ``error`` is ``None`` on a clean provider read.
    """
    symbols = _clean_tickers(tickers)
    if market_data_mode() == "mock":
        return _mock_current_prices(symbols)

    cache_key = ("latest", tuple(symbols))
    cached = _ttl_get(cache_key)
    if cached is not None:
        logger.info("TTL cache hit for latest prices: %s", ", ".join(symbols))
        return cached

    try:
        quotes = _fetch_latest_quotes(symbols)
    except MarketDataError as exc:
        logger.warning("Latest prices unavailable after retry: %s", exc)
        return _prices_from_cache_or_fallback(symbols, str(exc))

    _ttl_set(cache_key, quotes, LATEST_TTL_SECONDS)
    return quotes


def get_price_history(tickers: list[str], days: int = 5) -> pd.DataFrame:
    """Adjusted closes for the last ``days`` trading sessions.

    The index is those trading dates (timezone-naive calendar dates). Columns
    are tickers that had at least one price. Tickers with no data are omitted
    and listed in ``df.attrs['excluded_tickers']``. Missing values inside the
    window are forward-filled and listed in ``df.attrs['filled_tickers']``.
    """
    symbols = _clean_tickers(tickers)
    days = _clean_days(days)
    if market_data_mode() == "mock":
        return _mock_price_history(symbols, days)

    cache_key = ("history", tuple(symbols), days)
    cached = _ttl_get(cache_key)
    if cached is not None:
        logger.info("TTL cache hit for price history: %s", ", ".join(symbols))
        return cached

    try:
        closes = _fetch_daily_closes(symbols)
    except MarketDataError as exc:
        logger.warning("Price history unavailable after retry: %s", exc)
        return _history_from_cache_or_fallback(symbols, days, str(exc))

    frame = _window_closes(closes, symbols, days)
    frame.attrs["source"] = "yfinance"
    frame.attrs["error"] = None
    _remember_closes(frame)
    _ttl_set(cache_key, frame, HISTORY_TTL_SECONDS)
    return frame


def get_portfolio_value_history(holdings, days: int = 5) -> pd.DataFrame:
    """Value one fixed set of share counts over the last ``days`` trading days.

    ``holdings`` is a DataFrame or a list of dicts with ``ticker`` and
    ``shares`` (fractional shares allowed). Rows are trading days. Columns are
    ``date``, ``total_value``, then one dollar-value column per ticker
    (``shares * adjusted close``). ``total_value`` is the sum of those
    holdings only; uninvested cash is not included. The same share counts are
    used on every day.
    """
    positions = _coerce_holdings(holdings)
    days = _clean_days(days)
    symbols = list(positions)
    history = get_price_history(symbols, days=days)

    rows: list[dict] = []
    for stamp, prices in history.iterrows():
        record: dict[str, object] = {"date": _naive_timestamp(stamp)}
        total = 0.0
        for ticker, shares in positions.items():
            if ticker not in history.columns:
                continue
            close = prices[ticker]
            if pd.isna(close):
                record[ticker] = float("nan")
                continue
            value = float(shares) * float(close)
            record[ticker] = value
            total += value
        record["total_value"] = total
        rows.append(record)

    columns = ["date", "total_value", *[ticker for ticker in positions if ticker in history.columns]]
    frame = pd.DataFrame(rows)
    if frame.empty:
        frame = pd.DataFrame(columns=columns)
    else:
        ordered = [column for column in columns if column in frame.columns]
        frame = frame[ordered]
    frame.attrs["excluded_tickers"] = list(history.attrs.get("excluded_tickers", []))
    frame.attrs["filled_tickers"] = list(history.attrs.get("filled_tickers", []))
    frame.attrs["notes"] = list(history.attrs.get("notes", []))
    frame.attrs["source"] = history.attrs.get("source")
    frame.attrs["error"] = history.attrs.get("error")
    return frame


def attach_latest_prices(portfolio, prices: dict[str, dict] | None = None):
    """Add ``latest_price``, ``as_of``, and ``current_value`` to holdings.

    ``current_value`` is ``shares * latest_price``. Existing columns, including
    any ``reference_price`` used to size the position, are kept.
    """
    if isinstance(portfolio, pd.DataFrame):
        frame = portfolio.copy()
        if prices is None:
            prices = get_current_prices(frame["ticker"].astype(str).tolist())
        latest = frame["ticker"].map(
            lambda ticker: (prices.get(str(ticker).upper()) or {}).get("price")
        )
        as_of = frame["ticker"].map(
            lambda ticker: (prices.get(str(ticker).upper()) or {}).get("as_of")
        )
        frame["latest_price"] = pd.to_numeric(latest, errors="coerce")
        frame["as_of"] = as_of
        frame["current_value"] = frame["shares"].astype(float) * frame["latest_price"]
        return frame

    if isinstance(portfolio, list):
        if prices is None:
            prices = get_current_prices([str(row["ticker"]) for row in portfolio])
        enriched = []
        for row in portfolio:
            quote = prices.get(str(row["ticker"]).upper()) or {}
            updated = dict(row)
            updated["latest_price"] = quote.get("price")
            updated["as_of"] = quote.get("as_of")
            price = quote.get("price")
            updated["current_value"] = None if price is None else float(row["shares"]) * float(price)
            enriched.append(updated)
        return enriched

    raise MarketDataError("portfolio must be a DataFrame or a list of holdings.")


def summarize_quotes(quotes: dict[str, dict]) -> dict[str, object]:
    """Portfolio-level source label, readable as-of text, and warning lines."""
    warnings: list[str] = []
    affected: list[str] = []
    stamps: list[datetime] = []
    statuses: list[str] = []

    for ticker, quote in quotes.items():
        error = quote.get("error")
        if error:
            affected.append(ticker)
            warnings.append(f"{ticker}: {error}")
        as_of = _parse_as_of(quote.get("as_of"))
        if as_of is not None and quote.get("price") is not None:
            stamps.append(as_of)
            status = quote.get("market_status")
            if status:
                statuses.append(str(status))

    if market_data_mode() == "mock":
        data_source = "MOCK"
    else:
        sources = {quote.get("source") for quote in quotes.values()}
        if "fallback" in sources or not quotes:
            data_source = "fallback"
        elif "cache" in sources:
            data_source = "cache"
        else:
            data_source = "yfinance"

    if stamps:
        oldest = min(stamps)
        status = statuses[0] if statuses and len(set(statuses)) == 1 else "latest available"
        as_of = (
            f"Latest available price as of {_format_stamp(oldest)} ({status}). "
            "This timestamp is the latest available bar and can be delayed."
        )
    elif data_source == "MOCK":
        as_of = (
            "Mock mode: deterministic offline prices as of "
            f"{_format_stamp(_MOCK_AS_OF)} (last close). Not a market quote."
        )
    else:
        as_of = "Fallback prices because Yahoo Finance data was unavailable. These are not live market quotes."

    return {
        "as_of": as_of,
        "data_source": data_source,
        "warnings": warnings,
        "affected_tickers": affected,
    }


def fallback_price(ticker: str) -> float | None:
    """Deterministic offline price, or ``None`` if the ticker is unknown."""
    return _price_book().get(ticker.strip().upper())


def _fetch_latest_quotes(symbols: list[str]) -> dict[str, dict]:
    intraday = _optional_download(symbols, period=INTRADAY_LOOKBACK, interval="1m", auto_adjust=False)
    daily = _optional_download(symbols, period=HISTORY_LOOKBACK, interval="1d", auto_adjust=True)
    if intraday is None and daily is None:
        raise MarketDataError("Yahoo Finance did not return latest prices or daily closes.")

    intraday_closes = (
        _normalize_close_frame(intraday, symbols, prefer_adjusted=False)
        if intraday is not None
        else pd.DataFrame(columns=symbols)
    )
    daily_closes = (
        _normalize_close_frame(daily, symbols, prefer_adjusted=True)
        if daily is not None
        else pd.DataFrame(columns=symbols)
    )
    quotes: dict[str, dict] = {}
    for ticker in symbols:
        price, as_of = _latest_point(intraday_closes, ticker)
        source_note = "intraday"
        if price is None:
            price, as_of = _latest_point(daily_closes, ticker, daily_bar=True)
            source_note = "daily close"
        if price is None:
            quotes[ticker] = {
                "ticker": ticker,
                "price": None,
                "as_of": None,
                "source": "yfinance",
                "error": "No price data returned (invalid or delisted ticker).",
                "market_status": None,
            }
            continue
        status = _market_status(as_of)
        quote = {
            "ticker": ticker,
            "price": float(price),
            "as_of": as_of.isoformat(),
            "source": "yfinance",
            "error": None,
            "market_status": status,
        }
        _last_good_price[ticker] = dict(quote)
        logger.info(
            "Latest available price for %s is %s as of %s via %s (%s).",
            ticker,
            quote["price"],
            quote["as_of"],
            source_note,
            status,
        )
        quotes[ticker] = quote
    return quotes


def _fetch_daily_closes(symbols: list[str]) -> pd.DataFrame:
    frame = _download_with_retry(symbols, period=HISTORY_LOOKBACK, interval="1d", auto_adjust=True)
    closes = _normalize_close_frame(frame, symbols, prefer_adjusted=True)
    if closes.dropna(how="all").empty:
        raise MarketDataError("Yahoo Finance returned no daily closes.")
    return closes


def _optional_download(
    symbols: list[str],
    *,
    period: str,
    interval: str,
    auto_adjust: bool,
) -> pd.DataFrame | None:
    try:
        return _download_with_retry(symbols, period=period, interval=interval, auto_adjust=auto_adjust)
    except MarketDataError as exc:
        logger.warning("%s %s download failed: %s", period, interval, exc)
        return None


def _download_with_retry(
    symbols: list[str],
    *,
    period: str,
    interval: str,
    auto_adjust: bool,
) -> pd.DataFrame:
    last_error: Exception | None = None
    for attempt in (1, 2):
        try:
            frame = _cached_raw_download(tuple(symbols), period, interval, auto_adjust)
            return frame
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Yahoo Finance %s request failed on attempt %s: %s",
                interval,
                attempt,
                exc,
            )
            if attempt == 1:
                time.sleep(RETRY_BACKOFF_SECONDS)
    raise MarketDataError(str(last_error)) from last_error


def _cached_raw_download(
    symbols: tuple[str, ...],
    period: str,
    interval: str,
    auto_adjust: bool,
) -> pd.DataFrame:
    """Fetch one batch. Memory cache is always on; Streamlit cache is used in the app."""
    key = ("raw", symbols, period, interval, bool(auto_adjust))
    cached = _ttl_get(key)
    if cached is not None:
        return cached
    ttl = LATEST_TTL_SECONDS if interval == "1m" else HISTORY_TTL_SECONDS
    runner = _streamlit_cached(_raw_download, f"yf-{interval}-{period}-{bool(auto_adjust)}", ttl)
    frame = runner(symbols, period, interval, auto_adjust)
    _ttl_set(key, frame, ttl)
    return frame


def _raw_download(
    symbols: tuple[str, ...],
    period: str,
    interval: str,
    auto_adjust: bool,
) -> pd.DataFrame:
    import yfinance as yf

    logger.info(
        "Requesting Yahoo Finance batch: tickers=%s period=%s interval=%s auto_adjust=%s",
        ",".join(symbols),
        period,
        interval,
        auto_adjust,
    )
    frame = yf.download(
        list(symbols),
        period=period,
        interval=interval,
        auto_adjust=auto_adjust,
        progress=False,
        threads=True,
        group_by="column",
    )
    if isinstance(frame, pd.Series):
        frame = frame.to_frame()
    if frame is None or frame.empty:
        raise MarketDataError(
            f"Yahoo Finance returned an empty {interval} frame for {', '.join(symbols)}."
        )
    return frame


def _streamlit_cached(func, name: str, ttl: int):
    try:
        import streamlit as st
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        if get_script_run_ctx(suppress_warning=True) is None:
            return func
        wrapped = _st_wrapped.get(name)
        if wrapped is None:
            wrapped = st.cache_data(ttl=ttl, show_spinner=False)(func)
            _st_wrapped[name] = wrapped
        return wrapped
    except Exception:
        logger.debug("Streamlit cache is not active.", exc_info=True)
        return func


def _normalize_close_frame(
    frame: pd.DataFrame,
    tickers: list[str],
    *,
    prefer_adjusted: bool = True,
) -> pd.DataFrame:
    """Return a Close/Adj Close frame indexed by time with one column per ticker.

    Handles a flat single-ticker frame and both MultiIndex layouts yfinance uses
    (price-then-ticker, or ticker-then-price).
    """
    if frame is None or frame.empty:
        return pd.DataFrame(columns=tickers)

    field = _close_field_name(frame, prefer_adjusted=prefer_adjusted)
    if isinstance(frame.columns, pd.MultiIndex):
        level0 = set(frame.columns.get_level_values(0))
        level1 = set(frame.columns.get_level_values(1))
        if field in level0:
            closes = frame[field].copy()
        elif field in level1:
            closes = frame.xs(field, axis=1, level=1).copy()
        else:
            closes = pd.DataFrame(index=frame.index)
    else:
        if field not in frame.columns:
            closes = pd.DataFrame(index=frame.index)
        elif len(tickers) == 1:
            closes = frame[[field]].rename(columns={field: tickers[0]})
        else:
            closes = frame[[field]].copy()
            closes.columns = tickers[:1]

    closes = closes.reindex(columns=tickers)
    closes = closes.apply(pd.to_numeric, errors="coerce")
    closes = closes.sort_index()
    return closes


def _close_field_name(frame: pd.DataFrame, *, prefer_adjusted: bool) -> str:
    if isinstance(frame.columns, pd.MultiIndex):
        labels = set(frame.columns.get_level_values(0)) | set(frame.columns.get_level_values(1))
    else:
        labels = set(frame.columns)
    if prefer_adjusted and "Adj Close" in labels:
        return "Adj Close"
    if "Close" in labels:
        return "Close"
    if "Adj Close" in labels:
        return "Adj Close"
    return "Close"


def _window_closes(closes: pd.DataFrame, symbols: list[str], days: int) -> pd.DataFrame:
    frame = closes.reindex(columns=symbols).sort_index()
    frame = frame.dropna(how="all")
    excluded = [ticker for ticker in symbols if ticker not in frame.columns or frame[ticker].isna().all()]
    keep = [ticker for ticker in symbols if ticker not in excluded]
    frame = frame[keep] if keep else frame.iloc[0:0]
    frame = frame.tail(days)

    filled: list[str] = []
    notes: list[str] = []
    for ticker in list(frame.columns):
        if frame[ticker].isna().any() and frame[ticker].notna().any():
            frame[ticker] = frame[ticker].ffill()
            filled.append(ticker)
            notes.append(f"{ticker}: forward-filled missing adjusted closes inside the {days}-day window.")
        if frame[ticker].isna().all():
            excluded.append(ticker)
            frame = frame.drop(columns=[ticker])

    frame.index = _naive_timestamp(frame.index).normalize()
    frame.index.name = "date"
    frame.attrs["excluded_tickers"] = excluded
    frame.attrs["filled_tickers"] = filled
    frame.attrs["notes"] = notes
    if excluded:
        notes.append(
            "No adjusted-close history for "
            + ", ".join(excluded)
            + "; those tickers were left out of the window."
        )
        frame.attrs["notes"] = notes
        logger.warning("Leaving tickers out of price history: %s", ", ".join(excluded))
    return frame


def _latest_point(
    closes: pd.DataFrame,
    ticker: str,
    *,
    daily_bar: bool = False,
) -> tuple[float | None, datetime | None]:
    if closes.empty or ticker not in closes.columns:
        return None, None
    series = closes[ticker].dropna()
    if series.empty:
        return None, None
    stamp = _to_eastern(series.index[-1], daily_bar=daily_bar)
    return float(series.iloc[-1]), stamp


def _to_eastern(value, *, daily_bar: bool = False) -> datetime:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize(EASTERN)
        if daily_bar or (stamp.hour == 0 and stamp.minute == 0 and stamp.second == 0):
            stamp = stamp.replace(hour=16, minute=0, second=0, microsecond=0)
    else:
        stamp = stamp.tz_convert(EASTERN)
    return stamp.to_pydatetime()


def _market_status(as_of: datetime | None) -> str:
    now = datetime.now(EASTERN)
    if as_of is None or now.weekday() >= 5:
        return "last close"
    open_at = now.replace(hour=9, minute=30, second=0, microsecond=0)
    close_at = now.replace(hour=16, minute=0, second=0, microsecond=0)
    if open_at <= now <= close_at and as_of.astimezone(EASTERN).date() == now.date():
        return "market open"
    return "last close"


def _prices_from_cache_or_fallback(symbols: list[str], reason: str) -> dict[str, dict]:
    quotes: dict[str, dict] = {}
    for ticker in symbols:
        saved = _last_good_price.get(ticker)
        if saved and saved.get("price") is not None:
            quote = dict(saved)
            quote["source"] = "cache"
            quote["error"] = f"Latest request failed ({reason}); showing the last saved price."
            logger.warning("Using cached price for %s.", ticker)
            quotes[ticker] = quote
            continue
        price = fallback_price(ticker)
        quotes[ticker] = {
            "ticker": ticker,
            "price": price,
            "as_of": _MOCK_AS_OF.isoformat() if price is not None else None,
            "source": "fallback",
            "error": f"Yahoo Finance request failed ({reason}); using an offline fallback price."
            if price is not None
            else f"Yahoo Finance request failed ({reason}); no fallback price is configured.",
            "market_status": "last close" if price is not None else None,
        }
        logger.warning("Using fallback price for %s.", ticker)
    return quotes


def _history_from_cache_or_fallback(symbols: list[str], days: int, reason: str) -> pd.DataFrame:
    cached_columns = {
        ticker: _last_good_close[ticker]
        for ticker in symbols
        if ticker in _last_good_close and not _last_good_close[ticker].dropna().empty
    }
    if cached_columns:
        closes = pd.DataFrame(cached_columns).sort_index()
        frame = _window_closes(closes, symbols, days)
        frame.attrs["source"] = "cache"
        frame.attrs["error"] = f"History request failed ({reason}); showing the last saved closes."
        logger.warning("Using cached history after Yahoo Finance failed.")
        return frame

    frame = _mock_price_history(symbols, days)
    frame.attrs["source"] = "fallback"
    frame.attrs["error"] = f"Yahoo Finance request failed ({reason}); using offline fallback history."
    logger.warning("Using fallback history after Yahoo Finance failed.")
    return frame


def _remember_closes(frame: pd.DataFrame) -> None:
    for ticker in frame.columns:
        series = frame[ticker].dropna()
        if not series.empty:
            previous = _last_good_close.get(ticker)
            if previous is None:
                _last_good_close[ticker] = series.copy()
            else:
                _last_good_close[ticker] = pd.concat([previous, series]).sort_index()
                _last_good_close[ticker] = _last_good_close[ticker][~_last_good_close[ticker].index.duplicated(keep="last")]


def _mock_current_prices(symbols: list[str]) -> dict[str, dict]:
    book = _price_book()
    quotes: dict[str, dict] = {}
    for ticker in symbols:
        price = book.get(ticker)
        quotes[ticker] = {
            "ticker": ticker,
            "price": price,
            "as_of": _MOCK_AS_OF.isoformat() if price is not None else None,
            "source": "mock",
            "error": None if price is not None else "No offline mock price is configured for this ticker.",
            "market_status": "last close" if price is not None else None,
        }
    return quotes


def _mock_price_history(symbols: list[str], days: int) -> pd.DataFrame:
    book = _price_book()
    end = pd.Timestamp(datetime.now(EASTERN).date())
    dates = pd.bdate_range(end=end, periods=days)
    factors = _factors_for(days)
    included = [ticker for ticker in symbols if ticker in book]
    excluded = [ticker for ticker in symbols if ticker not in book]
    data = {
        ticker: [round(book[ticker] * factor, 4) for factor in factors]
        for ticker in included
    }
    frame = pd.DataFrame(data, index=dates)
    frame.index.name = "date"
    frame.attrs["excluded_tickers"] = excluded
    frame.attrs["filled_tickers"] = []
    frame.attrs["notes"] = []
    frame.attrs["source"] = "mock" if market_data_mode() == "mock" else frame.attrs.get("source", "fallback")
    frame.attrs["error"] = None
    return frame


def _factors_for(days: int) -> list[float]:
    if days <= len(_MOCK_FACTORS):
        return list(_MOCK_FACTORS[-days:])
    extra = [0.97] * (days - len(_MOCK_FACTORS))
    return extra + list(_MOCK_FACTORS)


def _price_book() -> dict[str, float]:
    try:
        from mock_backend import SAMPLE_PRICES
        book = {str(ticker).upper(): float(price) for ticker, price in SAMPLE_PRICES.items()}
    except Exception:
        logger.debug("SAMPLE_PRICES is unavailable; using built-in fallback prices.", exc_info=True)
        book = {}
    for ticker, price in _FALLBACK_PRICES.items():
        book.setdefault(ticker, price)
    return book


def _coerce_holdings(holdings) -> dict[str, float]:
    if isinstance(holdings, pd.DataFrame):
        records = holdings.to_dict(orient="records")
    elif isinstance(holdings, list):
        records = holdings
    else:
        raise MarketDataError("holdings must be a list of dicts or a DataFrame with ticker and shares.")

    positions: dict[str, float] = {}
    for record in records:
        if "ticker" not in record or "shares" not in record:
            raise MarketDataError("Each holding needs ticker and shares.")
        ticker = str(record["ticker"]).strip().upper()
        shares = float(record["shares"])
        positions[ticker] = positions.get(ticker, 0.0) + shares
    if not positions:
        raise MarketDataError("holdings must include at least one position.")
    return positions


def _clean_tickers(tickers: list[str]) -> list[str]:
    if isinstance(tickers, str) or not isinstance(tickers, (list, tuple)):
        raise MarketDataError("tickers must be a list of strings.")
    cleaned: list[str] = []
    for ticker in tickers:
        if not isinstance(ticker, str) or not ticker.strip():
            raise MarketDataError("Every ticker must be a non-empty string.")
        symbol = ticker.strip().upper()
        if symbol not in cleaned:
            cleaned.append(symbol)
    if not cleaned:
        raise MarketDataError("At least one ticker is required.")
    return cleaned


def _clean_days(days: int) -> int:
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        raise MarketDataError("days must be a positive integer.")
    return days


def _naive_timestamp(value):
    """Calendar timestamps with the timezone removed, for charts and CSV output."""
    stamp = pd.Timestamp(value) if not isinstance(value, pd.DatetimeIndex) else value
    if isinstance(stamp, pd.DatetimeIndex):
        if stamp.tz is not None:
            stamp = stamp.tz_convert(EASTERN).tz_localize(None)
        return stamp
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert(EASTERN).tz_localize(None)
    return stamp


def _ttl_get(key: tuple):
    item = _ttl_cache.get(key)
    if item is None:
        return None
    saved_at, ttl, value = item
    if time.monotonic() - saved_at > ttl:
        return None
    return copy.deepcopy(value)


def _ttl_set(key: tuple, value, ttl: int) -> None:
    _ttl_cache[key] = (time.monotonic(), ttl, copy.deepcopy(value))


def _parse_as_of(value) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        stamp = value if value.tzinfo else value.replace(tzinfo=EASTERN)
        return stamp.astimezone(EASTERN)
    try:
        stamp = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=EASTERN)
    return stamp.astimezone(EASTERN)


def _format_stamp(stamp: datetime) -> str:
    local = stamp.astimezone(EASTERN)
    hour = local.hour % 12 or 12
    suffix = "AM" if local.hour < 12 else "PM"
    return f"{local.strftime('%B')} {local.day}, {local.year}, {hour}:{local.minute:02d} {suffix} ET"
