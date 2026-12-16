# Mark-price MTM enrichment for the funding-rate archive (#2396)

## What was broken

The funding-rate archive (`data/funding_rate_archive/{symbol}.jsonl`, written by
`tools/funding_rate_collector.py`) records only `funding_time_ms`, `funding_rate`
and `source`. It has no price, so a funding row cannot be marked to market: you can
compute a funding rate, but you cannot compute the *return* of any funding-carry
position at the same timestamp. Issue #2396 listed this as a data blocker.

Three of the four things #2396 asked for remain genuinely unavailable without a
signed key, but the fourth — **mark price at each funding interval** — is available
free and keyless from Binance USD-M.

## What was added

`tools/fetch_markprice_history.py` (stdlib only, no key, no login):

- reads `data/funding_rate_archive/{symbol}.jsonl`;
- for each funding timestamp calls
  `https://fapi.binance.com/fapi/v1/markPriceKlines?symbol=<S>&interval=1m&startTime=<ms>&limit=1`
  and takes the close of the 1-minute bar (the mark price at that instant);
- writes `data/funding_rate_archive_markprice/{symbol}.jsonl` with rows
  `{symbol, funding_time_ms, funding_rate, mark_price, source}`.

`write_rows` merges by `funding_time_ms` (dedupe, later write wins), keeps rows
time-sorted, and writes atomically via a `.tmp` + `os.replace`. `enrich` skips
timestamps already archived and **drops** any timestamp whose price fetch failed —
a null mark price would poison downstream MTM, so it is never written.

Usage:

```
python tools/fetch_markprice_history.py                 # all archived symbols
python tools/fetch_markprice_history.py --symbol BTCUSDT
python tools/fetch_markprice_history.py --symbol BTCUSDT --since 2026-01-01
```

The `funding-rate-collector.yml` daily cron now runs the enrichment after
collection and commits both archive directories.

## Verification

Backfilled all five archived symbols (window 2026-04-16 → 2026-12-16):

| symbol  | rows | prices | nulls | range |
|---------|-----:|-------:|------:|-------|
| BNBUSDT | 922  | 922    | 0     | 413.93 – 802.78 |
| BTCUSDT | 922  | 922    | 0     | 42,289.50 – 86,540.10 |
| ETHUSDT | 922  | 922    | 0     | 1,288.20 – 2,771.59 |
| SOLUSDT | 922  | 922    | 0     | 54.11 – 124.21 |
| XRPUSDT | 922  | 922    | 0     | 0.71 – 1.62 |

Timestamps sorted, median funding interval 8h on every symbol.

`tests/test_fetch_markprice_history.py` — 11 offline tests (no network):
garbage-line tolerance, dedupe/sort/atomic write, skip-existing, drop-failed-fetch,
`--since` filtering, empty-archive no-op, and `fetch_mark` parse/error/empty cases.

```
python -m pytest tests/test_fetch_markprice_history.py -q   # 11 passed
```

## Why this matters (and its limit)

With a mark price at each funding timestamp the archive can, for the first time,
compute funding carry and price return over the same window:

| symbol  | mean funding | ann. carry | mark return |
|---------|-------------:|-----------:|------------:|
| BNBUSDT | 0.406 bps    | 4.44%      | −30.16%     |
| BTCUSDT | 0.380 bps    | 4.16%      | −38.89%     |
| ETHUSDT | 0.284 bps    | 3.11%      | −41.35%     |
| SOLUSDT | 0.199 bps    | 2.18%      | −34.24%     |
| XRPUSDT | 0.295 bps    | 3.23%      | −46.45%     |

Positive funding carry of 2–4% annualised is real but tiny next to a 30–46%
mark-price drawdown over the same 8 months. A naive short-perp/long-spot carry
book would have collected the funding while eating the basis move, so funding
carry is **not** a standalone edge on this window — any funding-carry strategy must
be delta-neutral by construction or it is a directional bet in disguise.

## Still unavailable (unchanged from #2396)

- historical spot-margin borrow rates — Binance `sapi/v1/loan/*`, `sapi/v1/margin/*`
  require a signed key (400 without);
- USD-M perp maintenance-margin history — same;
- Earn APY history — same (DefiLlama yields is free but current-APY DeFi only).

These stay `DATA_UNAVAILABLE`; only the mark-price half of #2396 is closed.
