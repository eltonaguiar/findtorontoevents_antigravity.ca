# SEC EDGAR Company Facts PoC — equity quality factors

Status: DONE (real data, verified HTTP 200)

## Files
- `edgar_companyfacts_poc.py` — fetches company_tickers.json + per-ticker companyfacts, computes ROE / profit margin / revenue growth from us-gaap XBRL (annual 10-K + latest balance sheet).
- `results/edgar_quality_metrics.json` — machine-readable per-ticker metrics + gaps.
- `results/edgar_quality_metrics.csv` — compact table.

## Method
- Ticker->CIK from `https://www.sec.gov/files/company_tickers.json`.
- Facts from `https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json` (descriptive UA, <=10 req/s).
- Net income / revenue from latest 10-K/10-K/A filings (tags merged & deduped across us-gaap taxonomy changes).
  Equity = latest point-in-time StockholdersEquity.
- ROE = NI/equity; margin = NI/revenue; revenue growth vs prior fiscal year.

## Findings (as of fetch)
| ticker | cik | roe | margin | rev growth | as_of |
|---|---|---|---|---|---|
| AAPL | 320193 | 1.18 | 0.276 | +15.1% | 2026-09-26 |
| MSFT | 789019 | 0.284 | 0.403 | +17.8% | 2026-06-30 |
| JPM | 19617 | 0.153 | 0.313 | +2.8% | 2025-12-31 |
| XOM | 34088 | 0.113 | 0.087 | -5.0% | 2025-12-31 |
| PG | 80424 | 0.290 | 0.184 | +3.3% | 2026-06-30 |
| JNJ | 200406 | 0.329 | 0.285 | +6.1% | 2025-12-28 |

Plausibility: ok (all margins within -50%..+80%; positive equity; ROE 11-118%).

## Data gaps / caveats
- XOM: SEC ticker map points to ExxonMobil Holdings (CIK 2115436, sparse 10-Q-only); used operating registrant Exxon Mobil Corp CIK 34088.
- Revenue tag migrated for AAPL/MSFT/JNJ (Revenues -> RevenueFromContractWithCustomerExcludingAssessedTax / SalesRevenueNet); merged all tags.
- PG equity uses noncontrolling-interest-inclusive tag.
- as_of = fiscal period end of latest 10-K; mix of fiscal year-ends.

## Integration sketch (paper sim quality filter)
Add post-momentum gate: require ROE > 8% AND profit_margin > 0 (optionally revenue_growth > 0); exclude (not fail) candidates whose data_gap != 'ok'. Universe expansion to SPY: holdings list -> CIK map (one call) -> ~500 companyfacts calls cached daily.
