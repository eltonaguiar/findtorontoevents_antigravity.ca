# FOREX backlog 21-40 executed; PL=F cache added

**Date:** 2026-12-01
**New:** `tools/research/forex_backlog_2140.py`, `research/FOREX_BACKLOG_2140_2026-12-01.{json,md}`, `data/cache/longpanel/PL_F_1d.csv`

## Why

Two loose ends from the per-class programme: the FOREX block of
`research/BACKLOG_PER_CLASS_2026-12-01.md` (items 21-40) had never been run, and
`PL=F` had no committed daily series, so every futures cell touching platinum was
untestable offline (the resolver's last `no_price_available=1` was this symbol).

## What was added

- `data/cache/longpanel/PL_F_1d.csv` — 6,616 daily bars, 1997-10-29 → 2026-12-01, same
  `Date,Open,High,Low,Close,Volume` schema as the other futures caches (SI/HG/ZS/CL/GC/NG),
  fetched from Yahoo with `period=max`. Depth now matches the peer series.
- `tools/research/forex_backlog_2140.py` — one function per backlog item, each stating its
  pass condition before the number. Items whose data is absent (28 carry, 30 CB calendar,
  33 sub-hourly) are declared SKIPPED with the reason instead of estimated.
  `FOREX_REPO=<root>` lets it read the cache from outside a worktree, since `data/cache/*`
  is gitignored.

## Result (no edge, and one pivot)

- Directional: `range`-only AUC 0.4771–0.4980 across 8 pairs (8/8 below 0.50). The
  bid-ask-bounce test settles it: close-based 0.480–0.494 → **mid-based 0.485–0.503**.
- Cost: every FX daily mom20/rev5 cell is negative at 4 bps; cross-sectional FX momentum is
  Sharpe −0.53 @4bp and −1.04 @8bp over 5,320 days. **Kill.**
- Variance: ρ(range, next |return|) = 0.222–0.360, i.e. 10–20× the directional signal.
  Pivot to a volatility product, not another direction model.
- Data quality: `Volume == 0` on 100% of FX 1h bars (any volume filter silently empties the
  class); EURUSD is 8.8% flat-close bars; the two USDCHF caches correlate only 0.566 on
  daily returns over 2,021 shared days, so `data/forex_rate_cache/` should not be trusted
  until reconciled.

## Verification

`FOREX_REPO=<repo root> python3 tools/research/forex_backlog_2140.py` exits 0 and writes both
artefacts; every number in the `.md` is read from the `.json` at generation time rather than
transcribed. Item 29 was re-run at both cost levels; items 25/29 both fail the pre-declared
0.8-Sharpe bar, so no forward test is proposed for this class.
