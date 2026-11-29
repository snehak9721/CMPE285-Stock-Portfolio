# CMPE 285 grader test cases

Member 4 owns this reproducible acceptance checklist. Run the automated suite
first, then use the Streamlit cases for visible UI evidence.

## Prerequisites

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The automated suite is offline and deterministic:

```powershell
python -m pytest -q
```

For every UI case below, start the app with `MARKET_DATA_MODE=mock` so the
expected values remain repeatable:

```powershell
$env:MARKET_DATA_MODE = "mock"
streamlit run app.py
```

## Ten cases

| # | Exact input/action | Expected result and verification |
|---|---|---|
| 1 | Enter `$4,999`, choose Growth Investing, click Generate | An error says the minimum is `$5,000`; no portfolio is shown. |
| 2 | Enter exactly `$5,000`, choose Growth Investing, click Generate | A portfolio is generated with at least three unique securities. |
| 3 | Enter `$12,500`, choose Ethical Investing only | The output contains ticker, allocation, weight, price, shares, current value, source, and as-of data. |
| 4 | Generate once for each of the five strategy choices | Each strategy produces at least three unique holdings and the five strategy names are selectable. |
| 5 | Enter `$10,000`, choose Ethical Investing and Growth Investing | Each strategy receives 50% before duplicate merging; total allocation plus cash equals `$10,000`. |
| 6 | Enter `$10,000`, choose Ethical Investing and Quality Investing | `MSFT` appears once, with the combined weight/allocation. |
| 7 | Enter `$17,777.77`, choose Value Investing | Allocation plus uninvested cash equals the input within one cent; the summary total matches. |
| 8 | Generate `$7,500` with Index Investing | The trend contains exactly five increasing weekday/trading-session dates. |
| 9 | Generate `$10,000` with Quality Investing and inspect the trend | The five points use the same share counts and prices vary across dates; current value is shown. |
| 10 | Generate `$5,000` with Value Investing and inspect the quote notice | The screen shows a data source, latest-available as-of timestamp, and any warning/fallback notice. |

For cases 1–10, capture the input, generated table/chart, and any error or
warning message. The automated equivalents are named
`test_case_01_...` through `test_case_10_...` in
`tests/test_member4_integration.py`.

As an additional validation smoke check, leave both strategy selectors empty,
click Generate, and verify that the app asks for at least one strategy.

## Delivery evidence

- Attach the `pytest -q` output showing all tests passed.
- Include screenshots or a short screen recording for the ten UI cases.
- State whether the demo used `MARKET_DATA_MODE=mock` or live Yahoo Finance.
- If live mode is used, preserve the displayed as-of timestamp and provider
  warning because market prices may be delayed or unavailable.
