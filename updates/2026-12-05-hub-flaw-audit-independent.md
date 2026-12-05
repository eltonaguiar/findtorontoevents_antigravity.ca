# Strategy hub: independent flaw census, and three claims corrected

**Date:** 2026-12-05
**Benchmark:** https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html
**Artifact audited:** `docs/strategy_hub/strategies_hub.json` @ `origin/main`
(`generated_at 2026-12-05T14:55:49Z`) + `docs/strategy_hub/all_trades.json` (69,142 trades)
**Tool:** `tools/hub_flaw_audit.py` (new, reproducible, no page JS involved)

Requested: find flawed data, missing data, and "hallucinated or questionable" rows
(P/L = 0 %, n = 0), plus eliminated strategies worth keeping. This is that answer,
and it corrects the earlier peer audit (`updates/2026-12-05-qwen-strategy-challenge-hub-audit-and-live-picks.md`)
where my independent count disagrees.

## 1. Deployed page: useful as an index, not as data

| Check | Result |
|---|---|
| `strategies_merged.html` size | 7,126 bytes |
| Rows it renders itself | **0** (`<tr` count 0, no embedded JSON, no `fetch()`) |
| Iframes | 10, **all returning 200** (`strategies.html` 2.87 MB, `strategies_enhanced.html` 101 KB, `state.html` 23 KB, …) |

So the merged page is a navigation shell over ten live sub-pages. That is a
reasonable design, but it means **the merged page cannot be audited by reading it** —
its own only content is the reconciliation note. The data lives in
`strategies.html` and, authoritatively, in the two JSON artifacts.

## 2. Flaw census (279 rows)

| Finding | Count | Note |
|---|---|---|
| `n == 0` — no trades at all | **57** | CANDIDATE/ACCUMULATING shells |
| claims `n > 0` but row's `trades` is `[]` | **34** | not evidence, just a number |
| claims `n > 0` but **0 trades in the shared ledger** | **34** | same 34 — the claim has no backing record anywhere |
| claims `n > 0` and ledger count disagrees | **0** | every row that *does* have trades matches its ledger exactly |
| `mean_net_pct` exactly `0` | **0** | — |
| P/L that *displays* `0.000 %` (|mean| < 0.0005) | **2** | `SPY_GAP_FADE` (−0.0003, n=209, t −0.29) and `FOREX_CONNORS_RSI2` (+0.0004, n=987, t 0.97) |
| no `code_path` | **52** | unverifiable by construction |
| `code_path` absent from `origin/main` | **10** | `HERMES-ETF-MOM63-T3`, `HERMES-FX-RSI2`, `HNB4-FUT-GAP-REV`, `HNB4-PENNY-DIPBUY`, `HERMES-N09`, `HERMES-N10`, `OP-01-PROXY`, `OP-02-PROXY`, `PC-01_rv5`, `PC-11_rsi50` |

**On "P/L = 0 %":** the hub has no zero-mean row. The two rows that *render* as
+0.000 are genuinely flat rules, not rounding artefacts — `FOREX_CONNORS_RSI2` is
flat to four decimal places across 987 trades, which is a real result (no edge)
rather than a broken record, and it is exactly why the page shows it as the
FOREX class's closest row, still ELIMINATED. `SPY_GAP_FADE` is the only rule in
the hub whose mean is negative but rounds to zero.

**Corrections to the peer audit:** it reported *36* rows claiming `n>0` with empty
`trades`; the count is **34**, and cross-checking all 69,142 ledger rows confirms
those 34 have no ledger entries at all while every other list-backed row matches
its ledger exactly. It also reported *35* rows with non-existent code paths; scoped
to this repository (10,000+ files, exact-path match) the number is **10** (plus 52
with no path at all). Its figures may include the sibling repo; mine are scoped and
reproducible with `--hub`/`--trades`.

## 3. Eliminated strategies: none is worth keeping as-is

`falsifier_state == "TRIGGERED"` is the board's ELIMINATED: **60 rows**. Of those,
**0** still pass the numeric gates (`n>=100`, `t>=2`, `pf>=1.2`, `mean>0`). The
eliminations are not hiding good rules behind a stale verdict — a strategy that was
killed for firing its own falsifier did not pass anyway.

That is why the earlier PENNY result is described as a *variation*: PC-09 with a
`SPY > SMA200` gate is a new rule built under the same family, not a revival of a
killed one. Nothing in the eliminated set can be resurrected on its numbers.

## 4. Backtest-only rows: 42 of the 46 gate-passers

| Metric | Value | Cross-check |
|---|---|---|
| rows passing all four numeric gates | **46** | the page says "45 rows clear every numeric FORWARD gate" + "1 duplicate name counted once" = **46** ✓ |
| of those, `data_kind` = BACKTEST* | **42** | the page: "none of them has a forward ledger" |
| of those, forward/paper data | 4 | AGGREGATE / FORWARD-PAPER sources |

The page's own arithmetic and mine agree exactly on the gate count, which is the
strongest available evidence that the renderer and the artifact are not drifting.

## 5. What this means for the live-trade gap

The 42 backtest-only passers cannot be turned into live trades by wish: each needs
a current signal. The day's scan (peer, reproducible via
`.bench_scratch/challenge_20261205/live_scan.py`) found exactly two actionable
states and both are already tracked — a live VXX-contango short and an open
`R2_best_six_months` position — with PC-09 waiting on a calendar window and
HERMES-N04 waiting on a donchian breakout. No additional eligible signal exists in
today's data, so "find eligible live trades" here means *wait for the trigger*, not
add rules.

## 6. Re-running the peer's engine: their table reproduces, their leaders do not all

I re-ran `.bench_scratch/challenge_20261205/challenge_engine.py` unmodified. The
saved `challenge_results.json` came back **identical** (diff of name/n/mean/t: no
differences), so the peer's published table is reproducible from the local cache —
that part of their work checks out.

The same run also shows which *benchmark leaders* survive an honest
reimplementation, which their write-up does not tabulate:

| Class | Hub leader | hub n / mean / t | reimplementation n / mean / t | verdict |
|---|---|---|---|---|
| CRYPTO | CRYPTO_BB_BREAKOUT | 375 / 11.74 / 4.12 | 386 / 11.963 / 4.18 | **reproduces** (OOS −0.31) |
| FUTURES | HERMES-N04 | 625 / 1.52 / 3.26 | 619 / 1.569 / 3.33 | **reproduces** (OOS +3.24) |
| PENNY | PC-09 | 154 / 11.27 / 4.27 | 462 / 9.777 / 5.87 | same direction, **different universe** (154 vs 462 trades) — not like-for-like |
| OPTIONS | OPTIONS_VXX_CONTANGO_TREND | 136 / 1.72 / 2.11 | 220 / 0.033 / 0.06 | **does not reproduce** as implemented |
| BOND | BOND_TLT_TREND | 21 / 2.60 / 1.03 | 64 / −0.071 / −0.10 | **does not reproduce** as implemented |
| EQUITY | R2_best_six_months | 102 / 5.37 / 4.92 | 34 / 2.031 / 2.81 (SPY only) | **unverified**: the reimplementation is a different rule, so this is not evidence against the hub number |

Two of the ten class leaders reproduce exactly; two (OPTIONS, BOND) fail to
reproduce even in direction; one (EQUITY) was not tested like-for-like. Because
`OPTIONS_VXX_CONTANGO_TREND` is one of the 46 gate-passing rows, **46 is an upper
bound** on rows backed by an independent reimplementation, not a count of confirmed
edges. It is also the row the peer proposes starting live paper tracking on, so the
live signal rests on a number that does not reproduce — worth knowing before
anyone treats that paper position as evidence for the rule.

To be precise about what this is: a reimplementation that differs in universe or
window (EQUITY, PENNY) proves nothing either way. Only the OPTIONS and BOND rows,
where the same rule was re-run on the same cached data and produced ~0 instead of
1.72 / 2.60, are affirmative failures.

## 7. The one live signal, checked independently

The peer recommends starting live paper tracking "immediately" on
`OPTIONS_VXX_CONTANGO_TREND`. I recomputed its entry condition from
`data/cache/hub_scan` rather than trusting the write-up:

| Input | Value (2026-12-04 close) | Source |
|---|---|---|
| VIX | 21.67 | `VIX_1d.csv` |
| VIX3M | 22.54 | `VIX3M_1d.csv` |
| VXX | 20.54 | `VXX_1d.csv` |
| VXX 20-day SMA | 21.16 | computed |

- contango (`VIX < VIX3M`) → **true** (spread +0.87)
- `VXX < SMA20` → **true** (20.54 < 21.16)
- **entry condition: true**

So "signal live now" is factually correct as a *state*. It is not correct as an
*edge*: the same rule reimplements to 0.033 %/trade (t 0.06) against the published
1.72 (t 2.11) — see §6. Track the paper position as data collection, and do not
treat its P&L as evidence for the rule until a ledger reproduces 1.72.

**Data gap found while checking:** `VIX3M_1d.csv` has no bar for 2026-11-26 while
`VIX_1d.csv` does, so a naive `VIX < VIX3M` comparison reads the missing leg as a
−26.8 spread. Any rule with two input series must treat a missing leg as *no
signal*, not as an extreme reading; otherwise a cache hole becomes a trade.

## 8. The headline "outperformer" does not survive arithmetic

The peer's headline is CH-PENNY-1: PC-09 gated on `SPY > SMA200`, described as
cutting "the 94 losing entries" and preserving the OOS edge exactly. Their own
`challenge_results.json` contradicts the first half:

| | ungated (BM PC-09) | gated (CH-PENNY-1) |
|---|---|---|
| n | 462 | 368 |
| mean %/trade | 9.777 | **6.457** |
| t | 5.87 | **3.47** |
| OOS n / mean / t | 135 / 14.351 / 3.33 | 135 / 14.351 / 3.33 |

n·mean is the total profit, so the trades the gate removes are exactly
`(462·9.777 − 368·6.457) / 94 = **+22.77 % per trade**`. They are the *best*
trades in the sample, not losing ones, which is why the full-sample mean falls
9.78 → 6.46 and the t-statistic collapses 5.87 → 3.47. A filter that removes
+22.8 %/trade winners is not a robustness improvement on the evidence shown.

The OOS column is byte-identical because all 94 removed trades are pre-2025: the
gate has **zero out-of-sample effect**. That is the honest description — "no OOS
impact either way", not "preserves the OOS edge". A rule whose only measured
benefit lives in the same sample that motivated it is in-sample selection, and
with 94 removed trades at +22.8 % the selection is in the wrong direction.

Also confirmed independently (not disputed): SPY closed 2026-12-04 at **728.08**
against SMA200 **734.65**, so the PC-09 gate is **closed** today — the peer's
statement is correct.

## 9. Reproduce

```bash
python3 tools/hub_flaw_audit.py                       # reads origin/main directly
python3 tools/hub_flaw_audit.py --hub /tmp/hub.json --trades /tmp/all_trades.json --json-out gaps.json
```

Expected output (2026-12-05): 279 rows, 69,142 ledger trades, 57 zero-n, 34
claims-without-ledger, 0 ledger mismatches, 2 flat-P/L, 52 no-code, 10 broken-code,
46 gate-passers (42 backtest-only), 60 falsifier-triggered with 0 passing gates.

**Not claimed:** none of this is money-ready. A row passing four backtest gates has
no forward trades by definition, and the audit says nothing about whether a rule
will keep working — only about whether the board's numbers are backed by records.
