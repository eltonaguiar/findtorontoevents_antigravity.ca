# Derivatives data: add OKX as a third source and stamp `available`

**Date:** 2026-12-07
**Files:** `alpha_engine/coinalyze_client.py`, `tests/test_coinalyze_geoblock_fallback.py`

## What was broken

`alpha_engine/coinalyze_client.py` feeds `oi_change_24h`, `funding_rate` and
`long_short_ratio` into the scanner's signal enrichment. Both of its sources
are unreachable from GitHub-hosted runners:

| Host | From CI | Evidence |
|---|---|---|
| `fapi*.binance.com` | HTTP **451** | alpha-engine-fast run 47764372926: 220 + 220 + 16 + 16 requests, all 451 |
| `api.bybit.com` | HTTP **403** (Cloudflare) | alpha-engine-fast run 47769189578: 259 × "Bybit API error …: 403", zero successes |

So every symbol returned the neutral defaults `oi=0`, `funding_rate=0`,
`long_short_ratio=1.0` while the job reported SUCCESS. Those defaults are
**indistinguishable from a genuinely flat market**, so the ML ranker learned
from a constant feature and no consumer could tell it was reading placeholders.

The fourth path, Coinalyze's aggregated API, is dead in this repo: it needs
`COINALYZE_API_KEY`, and that name is not among the 89 repository secrets, so
`_coinalyze_get()` returns `None` before it ever makes a request.

## What changed

**1. OKX v5 public market data as the third source.** Reachable from the runner
IPs and already serving this repo's copy-trader pipeline (`copy_trader_intel`
uses `okx.com` / `aws.okx.com`). Three new helpers:

- `_okx_open_interest()` — `/api/v5/public/open-interest` gives `oiUsd`
  directly, and `/api/v5/rubik/stat/contracts/open-interest-volume` gives the
  24h change (newest point vs the closest point ≥ 24h older).
- `_okx_funding_rate()` — `/api/v5/public/funding-rate`.
- `_okx_long_short_ratio()` — `/api/v5/rubik/stat/contracts/long-short-account-ratio`,
  which already returns long/short, converted here to long/short *account
  shares* to match the existing return shape.

Symbols map `BTCUSDT → BTC-USDT-SWAP`; non-USDT symbols return `None` rather
than a wrong instrument.

**2. The same one-probe breaker as the other hosts.** One 401/403/451 on OKX and
the host is skipped for the rest of the process, so a block costs one request
instead of one per symbol per endpoint.

**3. `source` and `available` on every result.** Each getter now reports which
source answered (`binance` / `bybit` / `okx` / `unavailable`), and
`get_derivatives_snapshot()` adds `available: bool` plus a comma-joined
`source`. `available: False` means the numbers are placeholders — a data outage,
not a flat market. `get_derivatives_batch()`'s exception fallback carries the
same two fields.

The chain is unchanged for a working host: Binance first, Bybit next, OKX last.

## How it was verified

- `python3 -m py_compile alpha_engine/coinalyze_client.py` — OK.
- `python3 -m pytest tests/test_coinalyze_geoblock_fallback.py -q` — **7 passed**.
  New cases cover the CI scenario (fapi 451 **and** Bybit 403 **and** OKX
  healthy → real values, `source=okx`, `available=True`), the per-host breaker
  (one Bybit probe, one OKX probe across five symbols), the long/short →
  account-share conversion, non-perp rejection, and `available=False` when
  every source 404s.
- Live run against the real API with fapi and Bybit forced off (what CI looks
  like), 2026-12-07:
  - `BTCUSDT source=okx oi=$1,664,831,053 chg=8.27% funding=-0.000091 ls=2.030 BULLISH`
  - `ETHUSDT source=okx oi=$1,056,956,974 chg=6.51% funding=-0.000013 ls=2.210 BULLISH`
  - `SOLUSDT source=okx oi=$173,511,550 chg=13.43% funding=-0.000045 ls=2.970 BULLISH`

## Limitation

The live check ran from a residential IP with the two blocked hosts forced off,
which exercises the OKX code path and its real response shape but does not
prove OKX answers from a GitHub runner IP. The next `ALPHA ENGINE FAST` run
(`` `3 * * * *` ``) will show `Derivatives data for N/M symbols` with non-zero
values; if OKX is also blocked the log will show one `OKX blocked (HTTP 403)`
line and consumers will see `available: False` instead of pretending the market
is flat.
