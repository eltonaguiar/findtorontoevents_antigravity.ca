# Hourly multi-family edge lab — 2026-12-02

Purpose: stop guessing which signal source works. Every hour, on the markets that are
actually open at that moment, four *independent* families score the same fixed universe
at the same time, and every pick is resolved against live prices with class-specific costs.
After a few dozen observations the ledger answers "analyst vs technical vs pattern vs
fundamental" with paired evidence instead of opinion.

## Families

| Family | Signal | Source |
|---|---|---|
| `analyst` | sell-side consensus mean (1-5), mean price-target upside, 30-day net upgrade/downgrade flow | `yfinance` `recommendations_summary`, `analyst_price_targets`, `upgrades_downgrades` |
| `technical` | EMA20/EMA50 spread in ATR units, MACD histogram in ATR units, 20-bar momentum, RSI(14) reversion | self-implemented (no `ta`/`pandas_ta` — both are unreliable under pandas 3.1) |
| `pattern` | hammer / shooting star / bull+bear engulfing / range-compression squeeze / 20-bar channel breakout | self-implemented candlestick geometry |
| `fundamental` | forward-vs-trailing PE (growth priced in), revenue growth, earnings growth, margin, leverage | `yfinance` `.info` |

Each family emits up to 2 picks per class, only when its normalised score clears its own
threshold. Entry is the **live quote**; TP = 1×ATR, SL = 2×ATR from daily bars; time exit
at 30h. Costs charged per class round trip: **equity 10 bp, crypto 20 bp, FX 4 bp**.

## Market clock

- EQUITY: Mon-Fri 13:30-20:00 UTC (US RTH)
- FOREX: Sun 21:00 - Fri 21:00 UTC
- CRYPTO: 24/7

## Run

```
python3 tools/hourly_multi_edge_lab.py --cycle    # one pick+resolve cycle
python3 tools/hourly_multi_edge_lab.py --report   # score the ledger only
python3 tools/hourly_multi_edge_lab.py --self-test
```

Installed cron: `7 * * * *` hourly, logging to `reports/hourly_edge_lab/cron.log`.

## Ledger

- `reports/hourly_edge_lab/picks.jsonl` — every emitted pick with family, score, entry, TP/SL, ATR, rationale detail
- `reports/hourly_edge_lab/resolved.jsonl` — closed picks with `exit_reason` (TP/SL/TIME), gross and net percent

## Cycle 1 — 2026-12-02T17:01Z

All three markets open. 13 picks emitted.

| Class | Family | Side | Symbol | Entry | Score |
|---|---|---|---|---|---|
| CRYPTO | pattern | SHORT | DOGEUSDT | 0.05901 | −1.00 (shooting star) |
| EQUITY | technical | SHORT | UNH | 357.06 | −0.46 |
| EQUITY | technical | SHORT | NVDA | 151.48 | −0.44 |
| EQUITY | pattern | LONG | AAPL | 351.34 | +1.00 (hammer) |
| EQUITY | pattern | SHORT | MSFT | 471.77 | −1.00 (break of 20-bar low) |
| EQUITY | analyst | LONG | MSFT | 471.77 | +1.00 |
| EQUITY | analyst | LONG | JPM | 326.12 | +1.00 |
| EQUITY | fundamental | LONG | MSFT | 471.77 | +1.00 |
| EQUITY | fundamental | LONG | NVDA | 151.48 | +1.00 |
| FOREX | technical | SHORT | AUDJPY=X | 106.81 | −0.36 |
| FOREX | technical | LONG | USDCAD=X | 1.4234 | +0.33 |
| FOREX | pattern | SHORT | EURUSD=X | 1.0838 | −1.00 (break of 20-bar low) |
| FOREX | pattern | SHORT | GBPUSD=X | 1.3005 | −1.00 (break of 20-bar low) |

Two things this already shows, before any resolution:

1. **The families genuinely disagree.** MSFT is LONG on analyst and fundamental (target
   upside and growth) and SHORT on pattern (fresh 20-bar low). NVDA is LONG on fundamental,
   SHORT on technical. That is the exercise working — a single blended score would have
   hidden it.
2. **Crypto produced no technical pick at all**, and that is correct: all 8 majors scored
   between −0.10 and +0.16 against a 0.30 threshold, RSI 40-49, every 20-day momentum
   negative, trend flat. The lab declines to manufacture conviction in chop.

## Honest limitations

- 13 picks in one hour is not a sample. Anything below ~30 resolved picks per family is noise.
- Overlapping signals within a family (MSFT appears twice on the same side from different
  families) means the effective number of independent bets is lower than the row count.
- The pattern family is a small hand-written pattern set, not a library classifier; it will
  need `predict_proba`-style scoring before its hit rate means anything.
- Nothing here is wired to the production pick pipeline. No orders, no capital.
