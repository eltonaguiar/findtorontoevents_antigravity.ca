# An OKX failover mirror that has been NXDOMAIN

**Date:** 2026-12-10 · found by sweeping every external host the code calls

## How it surfaced

After `dlob.drift.trade` turned out to be dead (#1947), I extracted every `https://host` literal from the
live code surface (`alpha_engine/`, `tools/`, `scripts/`, `copy_trader_intel/`, `ml_gatekeeper/`,
`prediction_market_agents/`) and DNS-resolved all 343 clean hosts. **22 do not resolve.** The ones that
matter are the API hosts, not the content URLs:

| host | refs | status |
|---|---|---|
| `aws.okx.com` | 4 | **NXDOMAIN** — `www.okx.com` answers `172.64.144.82` |
| `models.inference.ai.azure.com` | 4 | NXDOMAIN — already documented as dead in `tools/consult_multi.py:273` |
| `api.coincap.io` | 1 | NXDOMAIN — successor `rest.coincap.io` answers |
| `open-api.bitget.com` | 1 | NXDOMAIN |
| `data.cftc.gov`, `fapi.binance.us`, `data.messari.io`, `api.zulutrade.com`, `app.trdr.io`, `subgraph.satsuma-prod.com`, `dydx-mainnet-indexer.allthatnode.com` | 1 each | NXDOMAIN |
| 7 Toronto event-site domains + `some-options-flow-site.com` | 1 each | content placeholders, not integrations |

## Change

`aws.okx.com` removed from all four failover lists — it is first-listed **after** `www.okx.com`, so the
real cost was a wasted resolution + connection attempt every time the primary failed. Nothing could ever
have failed over to it:

- `copy_trader_intel/okx_scraper.py`
- `copy_trader_intel/okx_futures_scraper.py`
- `copy_trader_intel/live_intelligence_gather.py`
- `alpha_engine/coinalyze_client.py`

Both docstrings that advertised "3 mirrors (… OKX AWS …)" now say 2, with the reason and the date. All four
files compile.

## Deliberately not touched

`api.coincap.io` → `rest.coincap.io` and the Bitget/CFTC/Messari hosts are **single-reference** sites with
different request shapes; migrating them is a real change with its own verification, not a find-and-replace.
They are recorded in the issue opened alongside this PR instead of being guessed at.

## Scope

Low-risk cleanup plus an inventory. The sweep found no second case as severe as Drift (a whole source
silently producing nothing), because the other dead hosts are either already handled, secondary mirrors, or
non-integration URLs.
