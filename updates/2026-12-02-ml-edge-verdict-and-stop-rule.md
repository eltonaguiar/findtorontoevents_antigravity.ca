# ML edge verdict per asset class + the stop-rule bug — 2026-12-02

Companion to `research/ML_EDGE_VERDICT_2026-12-02.md` (full tables). Registry entry: **H-281**, committed to `main` 2026-12-02 before any forward sample existed.

## What was wrong

Two separate things, one of them mine.

**1. The audit had no way to say "nothing here works."** Every surface reported a strategy tile, and `tier2_proven_strategies.cards` was empty while 163 hypotheses sat in the registry with 27 REFUTED. Reading the dashboard alone, crypto looks tradeable. It is not: WR 39.7%, PF 0.86 across 5,044 resolved picks, walk-forward OOS Sharpe **−3.13** with decay −1.3 and 22.6% consistency. Equity is worse per-trade (PF 0.65, n=23).

**2. My own portfolio code applied stops backwards.** I used `min(raw_pnl, stop_pnl)` to "cap" a position at its stop. That marks a short *through* the stop (QQQ −9.18% instead of the −4.50% it would have been closed at) and simultaneously *discards* a winner that reached its target (OPEN +8.81% became −4.50%). Reported the book at −3.05% when the realised figure was +0.58%. A stop is a **floor on the loss**, so the correct rule is `max(raw_pnl, stop_pnl)` when the stop level is negative.

## What changed

- `tools/h281_keltner_forward.py` — scores **only** trades that closed on/after 2026-12-02 for the exact frozen strategy name (no prefix matching, per the no-reselection clause). Exits 0 while accumulating, 1 on PASS, 2 on FAIL. Refuses to score at all if H-281 is missing from the registry.
- `reports/hypothesis_registry.json` — H-281 `PRE_REGISTERED`, `t_floor 3.2`, `min_forward_trades 72`, forward window locked at 2026-12-02. Committed to `main` via the contents API per M-107, on top of the live file (main moved 131→140 hypotheses between my read and write; the entry was rebuilt against the live copy, and H-281 was re-checked as free before the PUT).

## Verified

- `H-281 present on main: True`, status `PRE_REGISTERED`, `t_floor 3.2`, `forward_window_starts 2026-12-02`, registry at 141 hypotheses — read back from the GitHub API after the commit, not from the local copy.
- Local `reports/hypothesis_registry.json` is 2,754 lines ahead of `main` (other agents' uncommitted work), so the entry was built against the live file and **the local copy was left untouched**.
- Tracker run against the current ledger: `H-281` frozen, forward window open, **0 forward trades** → `UNTESTED`. That is the correct verdict today; the in-sample t=+3.73 is not a substitute.
- PR #1338 CI fully green on the cron-stagger commit: actionlint ×2, gate, lint-masking, test 3.11, test 3.12.

## The one survivor, and why it is only a maybe

`crypto_keltner_compression_expansion_v1`: n=72, WR 66.7%, +0.342%/trade net, **t=+3.73**. With 163 hypotheses registered, ~8 would clear |t|>2 by luck, so the bar is |t|≈3.2 — this clears it, barely. Its three correlated siblings do not: sol t=+2.01, xrp t=+1.79, eth t=+1.52. A family where one member sits at the tail and three cluster near 2 is the signature of a lucky draw, which is precisely what the forward window is for. No capital, paper only, and the tracker fails it automatically at 72 trades unless t stays above 3.2.

## Allocation now

| Class | Position |
|---|---|
| CRYPTO | H-281 only, paper, small. Everything else negative. |
| FOREX | **Zero.** WR 23.2%/PF 1.64 at n=95 with no forward-validated strategy — a 23% win rate with unsupported RR is not tradeable. |
| EQUITY | **Zero.** PF 0.65. |
| BOND / COMMODITY | **Zero.** n=4 / PF 0.09. |

Portfolio reality check from the live book: +0.58% realised with stops respected, **−1.06% without the single best pick**, median −0.26%, 2 winners of 6, on picks 10 days stale. Report that number, not the flattering one.
