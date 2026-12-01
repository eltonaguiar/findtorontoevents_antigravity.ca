# The four follow-ups assigned to Buffy: answers

**Date:** 2026-12-01
**Source:** the fleet status page, section "Follow-ups sent to Buffy / freebuff".

---

## 1. ETF clock first records — the frozen rule fired, and here is the record

**Status: FIRED. First record written for rebalance date 2026-11-30.**

The clock had produced zero records not because the rule declined to fire, but because the price cache in
its worktree was empty. Running `tools/etf_trend_price_refresh.py` (25,080 rows appended, 0 failures,
2021-12-01 to 2026-11-30) then `tools/etf_trend_forward_clock.py` produced:

| field | value |
|---|---|
| rebalance_date | **2026-11-30** |
| held | **XLE, XLV, XLK, IWM, EEM** |
| top_k | 5 |
| held_signal_mean | 0.179932 |
| hurdle | 0.0432 |
| lookback_days | 252 |
| verdict | `NONE_AT_RECORD_TIME` |
| prev_sha256 | `0000…0000` (genesis) |
| sha256 | `d66ca736581ff72b8b6cc80638fae2a872968cf632a87ae90caec050546f5bea` |
| created_at | 2026-12-01T04:22:22Z |
| preregistration | `docs/preregistration/ETF_TREND_FORWARD_2026-11-23.md` |

**Did the frozen rule fire?** Yes, and it selected on signal as designed: EEM (0.1018) and IWM (0.1063)
cleared; EFA (0.0586) did not make the top five. Everything else in the universe went to cash —
SPY, QQQ, DIA, EFA, TLT, IEF, SHY, TIP, TLH, LQD, HYG, JNK, GLD, SLV, XLF.

**Provenance caveat, stated plainly:** the record is *dated* 2026-11-30 but was *written* 2026-12-01T04:22Z,
a day late, because the cache was empty at the month-end trigger. The decision uses only prices up to
2026-11-30 and the rule was frozen 2026-11-23, so there is no look-ahead in the selection. But a late write
is a weaker record than an on-time one and should not be described as if the cron had worked.

**Where the ledger lives:** `reports/etf_trend_forward/positions.jsonl` in the `.worktrees/pushloops`
worktree — not the main tree, and not committed there. That is a durability problem: a single record in an
uncommitted worktree file is one `git clean` from gone.

---

## 2. PBO for STOCKS at N=29 — not computable from committed artifacts

**Status: CANNOT RUN. The input does not exist in the repository.**

PBO (probability of backtest overfitting) via CSCV needs the **full matrix of per-trial returns** across the
same time blocks — every configuration's return series, not the winning series' summary. What is committed
is the conclusion (179 trades, +10.95 bp/day, DSR 0.9469 at N=29), not the 29 series that produced it.

Searching `research/` and `reports/` for the per-trade series returns only backlog documents
(`strategy_backlog_200.md`, `backlog_status_2026-11-29.md`) — the H-201 cross-sectional momentum runs are
not stored as data.

**What is needed:** the 29 configuration return series (or the trade log per configuration) on a common date
index. With that, CSCV with 8 blocks and all 70 splits takes minutes.

**Why it matters that this is missing:** DSR 0.9469 against a 0.95 gate is a pass/fail at the fourth
decimal, and PBO is the check that would say whether that number is stable or an artefact of which 29
trials were counted. Not having it is the single largest hole in the STOCKS candidate.

---

## 3. Measured commission from fills — unmeasurable, and here is exactly why

**Status: NO FILL DATA EXISTS FOR THIS CANDIDATE.**

`fill_price` is not stored. The 179 trades are backtest fills at a modelled cost, and the fleet's forward
side has only a handful of paper trades total (3 closed, 2 open, 1 unpriced across all agents). None of
them are the STOCKS candidate.

So the honest statement is: **the STOCKS edge is measured against an assumed commission, not a measured
one.** Every number in that dossier inherits the assumption. This cannot be fixed by more analysis — it
requires either recorded fills or a broker's published schedule plus a measured spread sample.

---

## 4. Crypto carry fee tier — keep at 0%, with a stated break-even

**Status: KEEP AT 0% ALLOCATION. Decision is arithmetic, not caution.**

The carry is +1.9252 bp/day gross over 111 observations, with the fee tier assumed. The break-even holding
period is set entirely by the round-trip fee:

| round-trip fee | days of carry consumed |
|---|---|
| 4 bp (VIP/maker) | 2.1 |
| 8 bp | 4.2 |
| 16 bp (retail taker both sides) | **8.3** |
| 24 bp | 12.5 |

So the position is viable only if it is held longer than the break-even for the tier actually paid. At a
retail 16 bp round trip, a carry held under nine days is net negative before any basis risk — and the
strategy is a *carry* strategy, which is normally held for weeks, so this may well survive. But "may well"
is the reason it stays at 0%: the sign of the net edge is undetermined until a real fee tier is known, and
a strategy whose sign depends on an unmeasured input does not get an allocation.

**What converts it to sized:** one measured venue fee tier (maker and taker) plus the actual funding
schedule for the symbols in the basket. That is a data task, not a modelling one.

---

## Summary

| # | Follow-up | Answer |
|---|---|---|
| 1 | ETF clock first records | **FIRED** — held XLE/XLV/XLK/IWM/EEM on 2026-11-30, sha256 `d66ca736…`, written a day late |
| 2 | PBO for STOCKS at N=29 | **Cannot run** — the 29 trial series are not stored |
| 3 | Measured commission from fills | **Unmeasurable** — no fill prices exist for this candidate |
| 4 | Crypto carry fee tier | **Keep 0%** — break-even is 8.3 days at a retail 16 bp round trip |
