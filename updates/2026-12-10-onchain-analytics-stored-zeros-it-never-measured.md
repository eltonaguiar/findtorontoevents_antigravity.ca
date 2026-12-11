# onchain_analytics.py stored `whale_count: 0` rows it never measured

**Date:** 2026-12-10 · **File:** `scripts/onchain_analytics.py` · **Found while** reviewing `worldclass-intelligence`

## What was broken

Three defects stacked into a producer that looks like it works:

1. **A placeholder address.** `coins = [('ETH', '0x...')]` — `'0x...'` is not an Ethereum address, so the Etherscan call
   could never succeed.
2. **A bare `except:` returning a number.** `fetch_onchain_metrics` ended in `except: return {'whale_count': 0}`. Every
   failure — missing API key, bad address, HTTP error, JSON error — became the measurement "0 whales".
3. **A store that raised into a swallowing step.** `store_onchain` called `connect_db()` unguarded, and the run log shows
   `1045 (28000): Access denied for user 'ejaguiar1_stocks'@'13.71.231.37'` from this file. Nothing checked the result, so
   the workflow stayed green.

Net effect: the pipeline had a table of zero rows that looked like data, an error nobody saw, and no way to tell the
difference. This is the "produce nothing, silently" pattern the corpus tracks as SILENT_FAILURE.

## What changed

- `fetch_onchain_metrics` returns **`None` when nothing was measured** — never a fabricated zero — and names the reason
  (`ETHERSCAN_KEY is not set`, `etherscan returned status=…`, `whale fetch failed …: <ExceptionType>: <msg>`) as a `::warning`.
- `is_real_address()` requires `0x` + 40 hex chars, so the placeholder is skipped **before** any request:
  `::warning title=onchain::skipping ETH: no contract address configured (placeholder '0x...') - nothing to measure`.
- `store_onchain` returns True only on a committed row and reports failures as `::error title=onchain::could not store ETH:
  RuntimeError: 1045 (28000): Access denied …`.
- The run ends with `::notice title=onchain summary::written=N skipped=M`, so an all-skipped run is visible in the summary
  instead of looking productive.
- `web3` is only constructed when `INFURA_URL` is set; `mysql.connector` import failure degrades to a clear error instead of
  an ImportError traceback.

## How it was verified

The module was executed against stubbed `requests` / `mysql` drivers in four configurations:

| configuration | output |
|---|---|
| placeholder address (today's config) | `::warning … no contract address configured (placeholder '0x...')`, `written=0 skipped=1`, no store attempt |
| real address, no `ETHERSCAN_KEY` | `::warning … ETHERSCAN_KEY is not set`, skipped |
| real address + key, Etherscan `status: "0"` | `::warning … etherscan returned status=0 message=NOTOK`, skipped |
| real address + key + whales, DB refusing | `::error … could not store ETH: RuntimeError: 1045 (28000): Access denied for user 'ejaguiar1_stocks'@'13.71.231.37'` |

## What the next run must show

Either `written=1`, or a `::warning` naming the missing piece of configuration. It must never again print a bare
`ETH: {'whale_count': 0}` with no explanation.

**Not fixed here:** the placeholder address and the missing ETHERSCAN_KEY are configuration, not code. Until someone supplies a
real contract and a key, this producer legitimately writes nothing — and now says so.
