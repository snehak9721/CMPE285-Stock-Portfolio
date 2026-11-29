# Strategy Mapping and Allocation Methodology

This document records the Member 2 decisions used by the Stock Portfolio
Suggestion Engine. The mappings are educational project data, not personalized
investment advice or a guarantee of performance.

## Strategy mapping

| Strategy | Securities | Selection rationale |
|---|---|---|
| Ethical Investing | AAPL, ADBE, MSFT | Large technology companies selected as an illustrative screen for products, services, and corporate-responsibility considerations. The engine does not claim that any company is fully ethical. |
| Growth Investing | NVDA, AMZN, GOOGL | Companies commonly associated with technology-led expansion, innovation, and reinvestment for future growth. |
| Index Investing | VTI, IXUS, ILTB | Broad U.S. equity, international equity, and U.S. long-term bond ETF exposure. This provides diversification across asset classes and regions. |
| Quality Investing | MSFT, JNJ, COST | Established companies selected as illustrative examples of durable businesses, recognizable brands, and relatively stable operating histories. |
| Value Investing | BRK-B, JPM, VTV | A diversified holding company, a financial company, and a value-oriented ETF selected to represent the value style. |

Each strategy contains at least three securities, as required by the project.
The ticker `BRK-B` is the Yahoo Finance symbol used by the data provider.

## Allocation rules

1. The investment amount must be at least $5,000.
2. The user may select one or two distinct strategies.
3. One selected strategy receives 100% of the investment amount.
4. Two selected strategies receive 50% each.
5. Securities within each selected strategy receive equal weight.
6. If the same security appears in both selected strategies, its weights are
   combined and the security appears only once in the holdings table.
7. Allocations are rounded to cents using a largest-remainder approach so the
   allocated dollars equal the input amount, subject to any cash retained when
   a holding cannot be priced.
8. Fractional shares are supported. Share counts remain fixed while the
   five-trading-day portfolio history is calculated.

## Example

For a $10,000 portfolio using Ethical Investing and Quality Investing:

- each strategy receives $5,000;
- AAPL and ADBE receive $1,666.67 each before cent reconciliation;
- MSFT appears in both strategies and receives approximately $3,333.33;
- the final cent-level allocation is reconciled by the backend.

## Scope note

The strategy labels describe simplified classroom methodologies. The engine
uses the mapping to demonstrate validation, allocation, quote retrieval, and
portfolio valuation. It does not evaluate risk tolerance, taxes, fees,
liquidity, suitability, or an investor's personal circumstances.
