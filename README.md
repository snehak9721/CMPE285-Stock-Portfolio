# CMPE 285 - Stock Portfolio Suggestion Engine

A working Streamlit application integrating the UI, strategy allocation,
market-data, and QA modules.

## Run

1. Install Python 3.11 or newer.
2. Open a terminal in this folder.
3. Run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Windows PowerShell activation: `.venv\\Scripts\\Activate.ps1`.

## Implemented project features

- USD amount input and $5,000 minimum validation
- Exactly 1-2 strategy selection (five strategy choices)
- Generate button with error feedback
- Allocation table, basic portfolio metrics, allocation bar chart
- Five business-day **mock** portfolio trend
- CSV download
- Persistent results while the page reruns; change notice when inputs change

**IMPORTANT:** The strategy mappings are documented in `STRATEGY_METHODOLOGY.md` and are educational project mappings, not verified investment recommendations. Live prices and five-trading-day history are provided by the market-data layer when available; mock mode remains available for repeatable testing.

## Backend integration contract

The integrated backend exposes this interface:

```python
generate_portfolio(amount: float, strategies: list[str]) -> dict
```

Expected dictionary:
- `holdings`: pandas DataFrame with `ticker`, `weight` (0-1), `allocated_usd`, `price_usd`, `shares`, `current_value_usd`
- `history`: pandas DataFrame with `date`, `portfolio_value_usd`; 5 *trading* days
- `total_value_usd`: float
- `cash_usd`: float
- `as_of`: readable market price timestamp including timezone/delay info
- `data_source`: e.g., name of live API or `MOCK`

Strategy mappings and allocation rules are documented in
`STRATEGY_METHODOLOGY.md`. Market quotes and historical valuation are provided
by `market_data.py`; the current adapter uses the agreed contract.

### Integration acceptance checks

- [ ] Enter $4,999 -> error; enter $5,000 -> accepted
- [ ] No strategies -> error; cannot select more than two
- [ ] All five strategies are selectable
- [ ] Allocations + uninvested cash equal initial investment (allow tiny rounding tolerance)
- [ ] Duplicate holdings from two strategies are merged
- [ ] Dates in actual history represent five trading sessions
- [ ] Real market quote timestamps, errors, and delayed-data notices displayed
- [ ] App works in a clean environment using requirements.txt

## Market Data

Member 3 owns quotes and the five-trading-day valuation. The provider is Yahoo Finance through `yfinance` (`yfinance>=0.2.50`). Every Yahoo call goes through `_raw_download` in `market_data.py`, so a later provider swap stays inside that module. Tickers are requested together in one `yf.download` batch.

**Latest available price** is the newest 1-minute close from the last five sessions, or the last adjusted daily close when an intraday bar is missing. The timestamp is that bar's own time, shown in US/Eastern, with a market-open or last-close note. Yahoo prices can be delayed by about 15 minutes during the session, and an early-close day ends at that early close.

**Five trading days** use adjusted daily closes. The request covers about a month (`period="1mo"`), drops empty sessions, and keeps the last five rows that have data, so weekends, holidays, and Monday mornings still return five trading sessions. The portfolio trend multiplies those closes by the same share counts on every day (`get_portfolio_value_history`). The chart adds uninvested cash on top of that securities total. A holding with no history is left out of the total and named in a warning. Gaps inside the window are forward-filled and named in that same warning.

**Caching.** Latest prices are reused for 60 seconds. Daily history is reused for 1 hour. Inside `streamlit run`, those TTLs also use `@st.cache_data`. The functions stay importable when Streamlit is not running, and a failed request falls back to the last saved value (`source="cache"`) or to offline prices (`source="fallback"`) instead of crashing.

**Mock mode.** `MARKET_DATA_MODE=mock` returns deterministic prices for the strategy tickers (from Member 2's `SAMPLE_PRICES` when that module is present). Member 2 and Member 4 can test without the network, and the app still starts if Yahoo is down.

```bash
MARKET_DATA_MODE=mock streamlit run app.py
```

**API check** (this hits Yahoo Finance):

```bash
python scripts/check_market_api.py
```

**Tests** (yfinance is mocked; no network):

```bash
python -m pytest
```

Member 4's integration acceptance suite is in
`tests/test_member4_integration.py`. It maps one-to-one to the ten detailed
procedures in `GRADER_TEST_CASES.md`; `CMPE285-SETUP-QA.md` contains the
clean-machine setup and release gate.

Set `RUN_NETWORK_TESTS=1` to include the optional live Yahoo test.
