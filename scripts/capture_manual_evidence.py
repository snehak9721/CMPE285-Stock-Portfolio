"""Capture the ten manual acceptance cases from a running Streamlit app."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from playwright.sync_api import Page, sync_playwright


STRATEGIES = (
    "Ethical Investing",
    "Growth Investing",
    "Index Investing",
    "Quality Investing",
    "Value Investing",
)


def choose_strategy(page: Page, index: int, strategy: str | None) -> None:
    box = page.locator('[data-testid="stSelectbox"]').nth(index)
    clear_button = box.locator('button[aria-label*="Clear"]')
    if clear_button.count():
        clear_button.click()
        page.wait_for_timeout(300)
    if strategy is None:
        return
    box.click()
    page.get_by_role("option", name=strategy, exact=True).click()


def set_inputs(
    page: Page,
    amount: str,
    primary: str | None,
    secondary: str | None = None,
) -> None:
    page.get_by_label("Investment Amount (USD)").fill(amount)
    choose_strategy(page, 0, primary)
    choose_strategy(page, 1, secondary)


def generate(page: Page, output: Path, filename: str) -> None:
    page.get_by_role("button", name="Generate Portfolio", exact=True).click()
    page.wait_for_timeout(1200)
    page.screenshot(path=str(output / filename), full_page=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--output", default="evidence")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MARKET_DATA_MODE", "mock")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(args.url, wait_until="networkidle")

        set_inputs(page, "10000", None, None)
        generate(page, output, "case0-empty-strategy.png")

        set_inputs(page, "4999", STRATEGIES[1], None)
        generate(page, output, "case1-below-minimum.png")

        set_inputs(page, "5000", STRATEGIES[1], None)
        generate(page, output, "case2-minimum-valid.png")

        set_inputs(page, "12500", STRATEGIES[0], None)
        generate(page, output, "case3-contract-fields.png")

        for number, strategy in enumerate(STRATEGIES, start=1):
            set_inputs(page, "5000", strategy, None)
            generate(page, output, f"case4-{number}-{strategy.split()[0].lower()}.png")

        set_inputs(page, "10000", STRATEGIES[0], STRATEGIES[1])
        generate(page, output, "case5-two-strategy-split.png")

        set_inputs(page, "10000", STRATEGIES[0], STRATEGIES[3])
        generate(page, output, "case6-duplicate-ticker-merge.png")

        set_inputs(page, "17777.77", STRATEGIES[4], None)
        generate(page, output, "case7-non-round-reconciliation.png")

        set_inputs(page, "7500", STRATEGIES[2], None)
        generate(page, output, "case8-five-day-history.png")

        set_inputs(page, "10000", STRATEGIES[3], None)
        generate(page, output, "case9-fixed-share-trend.png")

        set_inputs(page, "5000", STRATEGIES[4], None)
        generate(page, output, "case10-source-timestamp.png")

        browser.close()

    print(f"Saved evidence screenshots to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
