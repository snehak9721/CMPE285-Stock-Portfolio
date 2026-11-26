# CMPE 285 - Member 1 Frontend Starter

A **working offline Streamlit prototype** for the Stock Portfolio Suggestion Engine.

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

## What Member 1 has implemented

- USD amount input and $5,000 minimum validation
- Exactly 1-2 strategy selection (five strategy choices)
- Generate button with error feedback
- Allocation table, basic portfolio metrics, allocation bar chart
- Five business-day **mock** portfolio trend
- CSV download
- Persistent results while the page reruns; change notice when inputs change

**IMPORTANT:** All prices, ticker mappings, and history in `mock_backend.py` are placeholders. They are not actual market data or verified strategy recommendations. Replace the adapter with your team backend before final submission.

## Backend integration contract

Ask Members 2 and 3 to implement a function with this exact interface (or agree to change it together):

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

Member 2 owns strategy research and weights. Member 3 owns real quotes and historical valuation. Member 1 should modify the import in `app.py` when their backend is ready.

### Integration acceptance checks

- [ ] Enter $4,999 -> error; enter $5,000 -> accepted
- [ ] No strategies -> error; cannot select more than two
- [ ] All five strategies are selectable
- [ ] Allocations + uninvested cash equal initial investment (allow tiny rounding tolerance)
- [ ] Duplicate holdings from two strategies are merged
- [ ] Dates in actual history represent five trading sessions
- [ ] Real market quote timestamps, errors, and delayed-data notices displayed
- [ ] App works in a clean environment using requirements.txt
