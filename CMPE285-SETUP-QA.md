# Setup and QA handoff

This file is the Member 4 clean-machine handoff for integration and delivery.

## Clean setup

1. Use Python 3.11 or newer.
2. Create and activate a virtual environment.
3. Install `requirements.txt`.
4. Run `python -m pytest -q` from the project root.
5. Run the demo with `MARKET_DATA_MODE=mock streamlit run app.py`.

The default pytest fixture forces mock mode and clears market-data caches before
and after every test. The optional Yahoo test is skipped unless
`RUN_NETWORK_TESTS=1` is set.

## Integration contract checked by QA

`generate_portfolio(amount, strategies)` returns a dictionary containing:

- `holdings`: a pandas DataFrame with ticker, weight, allocated dollars,
  reference/latest price, shares, and current value;
- `history`: five dated portfolio values based on the same fixed shares;
- `total_value_usd`, `cash_usd`, `as_of`, and `data_source`;
- optional `warnings` and `affected_tickers` for degraded market data.

## Release gate

- [ ] All automated tests pass offline.
- [ ] All ten cases in `GRADER_TEST_CASES.md` are demonstrated.
- [ ] Amounts below `$5,000` and missing strategies are rejected.
- [ ] One- and two-strategy allocations reconcile to the input amount.
- [ ] Duplicate tickers are merged.
- [ ] Five-day history contains trading sessions and fixed-share valuation.
- [ ] Live/fallback source, as-of timestamp, and warnings are visible.
- [ ] The app starts from a fresh virtual environment.
- [ ] ZIP includes source, `requirements.txt`, README, and QA/test-case docs.

To build the ZIP after completing the release gate:

```powershell
.\scripts\build_submission.ps1
```

The builder excludes the Git directory, virtual environment, caches, and the
builder script itself.

## Automated screenshot evidence

With Streamlit running in another terminal, install the optional browser tool:

```powershell
python -m pip install -r requirements-evidence.txt
python -m playwright install chromium
python scripts/capture_manual_evidence.py
```

Screenshots are written to `evidence/` and include the extra empty-strategy
validation plus all ten grader cases. Use `--headed` to watch the browser while
the cases run.
