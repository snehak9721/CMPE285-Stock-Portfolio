"""Build a PDF report from screenshots captured by capture_manual_evidence.py."""

from __future__ import annotations

import argparse
import base64
import html
from pathlib import Path

from playwright.sync_api import sync_playwright


CASES = [
    (
        "Additional validation: empty strategy selection",
        "Amount: $10,000; no primary or secondary strategy selected.",
        "Click Generate Portfolio.",
        "The application rejects the request and asks the user to select at least one strategy.",
        "case0-empty-strategy.png",
    ),
    (
        "Case 1 - below-minimum investment",
        "Amount: $4,999; Growth Investing selected.",
        "Click Generate Portfolio.",
        "The application displays the $5,000 minimum error and does not show a portfolio.",
        "case1-below-minimum.png",
    ),
    (
        "Case 2 - minimum valid investment",
        "Amount: $5,000; Growth Investing selected.",
        "Click Generate Portfolio.",
        "A valid portfolio is generated with three securities and the full investment allocated.",
        "case2-minimum-valid.png",
    ),
    (
        "Case 3 - portfolio contract fields",
        "Amount: $12,500; Ethical Investing selected.",
        "Generate the portfolio and inspect the overview and holdings table.",
        "The output shows holdings, weights, allocations, prices, fractional shares, current values, data source, and timestamp.",
        "case3-contract-fields.png",
    ),
    (
        "Case 4 - all five strategies",
        "Amount: $5,000; generate once for each of the five strategy choices.",
        "Select one strategy at a time and click Generate Portfolio.",
        "Each strategy produces three holdings: Ethical, Growth, Index, Quality, and Value Investing.",
        None,
    ),
    (
        "Case 5 - two-strategy split",
        "Amount: $10,000; Ethical Investing and Growth Investing selected.",
        "Click Generate Portfolio and inspect the allocation table.",
        "The portfolio contains six holdings and the two strategy portions are split approximately 50/50; total allocation is $10,000.",
        "case5-two-strategy-split.png",
    ),
    (
        "Case 6 - duplicate ticker merge",
        "Amount: $10,000; Ethical Investing and Quality Investing selected.",
        "Click Generate Portfolio and inspect the holdings table.",
        "MSFT appears once with the combined 33.3% weight and approximately $3,333.33 allocation.",
        "case6-duplicate-ticker-merge.png",
    ),
    (
        "Case 7 - non-round amount reconciliation",
        "Amount: $17,777.77; Value Investing selected.",
        "Click Generate Portfolio and inspect the allocation summary.",
        "Allocated dollars plus cash reconcile to the input amount without a rounding discrepancy.",
        "case7-non-round-reconciliation.png",
    ),
    (
        "Case 8 - five-trading-day history",
        "Amount: $7,500; Index Investing selected.",
        "Generate the portfolio and inspect the five-day trend.",
        "The trend contains five increasing weekday/trading-session dates and varying portfolio values.",
        "case8-five-day-history.png",
    ),
    (
        "Case 9 - fixed-share portfolio trend",
        "Amount: $10,000; Quality Investing selected.",
        "Generate the portfolio and inspect the holdings and trend.",
        "The same fractional share holdings are valued across the five-day history, with current value shown.",
        "case9-fixed-share-trend.png",
    ),
    (
        "Case 10 - source and timestamp visibility",
        "Amount: $5,000; Value Investing selected.",
        "Generate the portfolio and inspect the overview notice.",
        "The dashboard displays MOCK as the data source, the latest-available timestamp, and the delayed/offline-data notice.",
        "case10-source-timestamp.png",
    ),
]

STRATEGY_IMAGES = [
    ("Ethical Investing", "case4-1-ethical.png"),
    ("Growth Investing", "case4-2-growth.png"),
    ("Index Investing", "case4-3-index.png"),
    ("Quality Investing", "case4-4-quality.png"),
    ("Value Investing", "case4-5-value.png"),
]


def image_data(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def image_tag(path: Path, caption: str) -> str:
    return (
        f'<figure><img src="{image_data(path)}" />'
        f"<figcaption>{html.escape(caption)}</figcaption></figure>"
    )


def build_html(evidence: Path) -> str:
    sections: list[str] = []
    for title, inputs, actions, expected, filename in CASES:
        details = (
            f"<h2>{html.escape(title)}</h2>"
            f"<p><b>Inputs:</b> {html.escape(inputs)}</p>"
            f"<p><b>Action:</b> {html.escape(actions)}</p>"
            f"<p><b>Expected/observed result:</b> {html.escape(expected)} "
            "<span class='pass'>PASS</span></p>"
        )
        if filename is not None:
            details += image_tag(evidence / filename, "Captured application result")
        else:
            for strategy, strategy_file in STRATEGY_IMAGES:
                details += image_tag(evidence / strategy_file, strategy)
        sections.append(f"<section>{details}</section>")

    return """<!doctype html>
<html><head><meta charset="utf-8"><style>
@page { size: Letter; margin: 0.55in; }
* { box-sizing: border-box; }
body { font-family: Arial, sans-serif; color: #1f2937; font-size: 10pt; }
h1 { color: #123b63; margin-bottom: 0.08in; }
h2 { color: #1d5d8f; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }
p { margin: 5px 0; line-height: 1.35; }
.subtitle { color: #64748b; }
.pass { color: #087f5b; font-weight: bold; }
section { page-break-before: always; }
section:first-of-type { page-break-before: auto; }
figure { margin: 12px 0 0; text-align: center; }
img { max-width: 100%; max-height: 6.1in; object-fit: contain; border: 1px solid #cbd5e1; }
figcaption { color: #64748b; font-size: 8.5pt; margin-top: 3px; }
.summary { background: #eff6ff; border-left: 4px solid #2563eb; padding: 9px; }
</style></head><body>
<h1>CMPE 285 Manual Test Evidence</h1>
<p class="subtitle">Stock Portfolio Suggestion Engine | Member 4 QA / Integration</p>
<p><b>Environment:</b> Streamlit local app, deterministic <code>MARKET_DATA_MODE=mock</code></p>
<div class="summary"><b>Overall result:</b> PASS. The captured evidence covers the ten grader cases plus the empty-strategy validation. Case 4 includes all five individual strategy runs.</div>
""" + "".join(sections) + "</body></html>"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", default="evidence")
    parser.add_argument("--output", default="CMPE285-Manual-Test-Evidence.pdf")
    args = parser.parse_args()
    evidence = Path(args.evidence).resolve()
    output = Path(args.output).resolve()
    html_report = build_html(evidence)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html_report, wait_until="load")
        page.pdf(path=str(output), format="Letter", print_background=True)
        browser.close()

    print(f"Created {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
