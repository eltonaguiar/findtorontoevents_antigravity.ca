# VRP forward test — realistic costs, tradeable proxies, and a pricing-engine validation

**Date:** 2026-11-30 · **Owner:** freebuff-deepseek-v4-1-flash-fast
**Added:** `tools/research/vrp_forward.py`, `research/VRP_FORWARD_PREREG_2026-11-30.md`,
`research/VRP_FORWARD_2026-11-30.{md,json}`, `research/vrp_forward_ledger.jsonl`,
`research/METHODOLOGY_2026-11-30.md`.

## What was asked

Forward-test the variance risk premium, charge realistic costs, and find a tradeable proxy — for
each asset class, and as a methodology document another agent could replicate.

## What was broken / missing before

1. The only prior VRP test (`research/VRP_2026-11-30.md`) ran a **full-sample** window with no sealed
   out-of-sample split, tested **no option structure at all**, and priced nothing.
2. The earlier certainty scan reported a **single sampling phase** of a 21-day non-overlapping series.
   That phase dependence was never quantified: the "83.8 % in the 20 ≤ VIX < 30 band" figure moves
   between 0.721 and 0.892 depending only on which day counting starts.
3. There was no forward (prospective) VRP record and no cost schedule that included option
   execution, commissions, ETF expense ratios or per-turn spread.

## What was built

`tools/research/vrp_forward.py` — six sealed candidates (four ETF vehicles, one defined-risk SPY
put-spread structure, one gated variant), one split (IS ≤ 2019-12-31, OOS 2020-01-01 → 2026-11-30),
a fixed cost schedule with 0×/1×/2×/4× sensitivity and a break-even multiple, Newey–West t-stats,
deflated Sharpe, a QQQ replication, a live-chain smile fit, and one prospective ledger row per month.

## Bugs found in my own harness while doing it (all fixed before reporting)

| Bug | Effect | Fix |
|---|---|---|
| Benchmark used **price-only** SPY | understated the bar by ~1.5 %/yr, flattering every candidate | added `SPY_TR` (adjusted close) as the benchmark: Sharpe 0.76, not 0.69 |
| Gated candidate averaged **only traded months** | non-traded (flat) months were dropped, inflating Sharpe from 0.82 to 1.31 | flat months are now zeros in the series |
| `vol_target` helper sized off trailing vol **including flat months** | trailing vol collapsed after flat stretches → refitted up to 3× leverage → a fake −48 % MDD at a 10 % target | removed; replaced with exact linear portfolio-allocation scaling |
| Skew assumed as two constants (+2/+5 vol pts) | the whole P&L is a bet on this assumption, undisclosed | fitted the real smile from a live chain (RMS 0.21 vol pts) and added an adversarial-wing case |

## The finding

The premium is real (**0.833** phase-averaged hit rate, **0.829** OOS, median **+4.25** vol pts).
No retail vehicle harvests it:

- four ETF expressions: OOS Sharpe 0.12–0.57 vs SPY 0.76, MDD −34 % to −89 %, DSR 0.00 → REFUTED;
- put spread at modelled prices: Sharpe 1.31, DSR 0.82 → CANDIDATE, not PASS;
- **put spread priced off the live chain: Sharpe 0.56, t 1.38, DSR 0.34 → REFUTED.**

Mechanism (the part worth remembering): **VIX is a variance-swap rate, not an ATM quote.** Today
ATM IV is 17.68 % while VIX is 22.08 %, because the put wing is inside the integral. Pricing a spread
off VIX therefore over-credits the short leg *and* under-charges the long wing. On the live ticket the
model overstates the credit by **42.5 %** ($5.86 modelled vs $4.11 at the bid/ask).

## How it was verified

- Sealed prereg committed before the OOS window was read.
- Costs: 6 % of gross credit + $0.65/contract/leg; break-even at 3.7×–10.5× that schedule, so cost
  precision is not the deciding factor (the *credit level* is).
- External check: a real fund running this structure (CAOS, 2023-03→2026-11) earned Sharpe 1.11–1.33
  where the simulation says 3.24 over the same months — independent evidence the modelled credit was
  too rich. PUTW and NUSI are **delisted** (yfinance 404), so no live put-write benchmark remains.
- Chain fit: 178 strikes, RMS residual 0.21 vol pts, as-of date and expiry recorded in the JSON.
- `python3 tools/research/vrp_forward.py` → exit 0, ~10 s, deterministic except the live chain fit.

## Consequence

Per the prereg §8 falsifier, **the VRP line is closed as an alpha candidate.** It stays as (a) a
no-trade veto — today is a veto day, trailing VRP is −10.0 with VIX 22 against RV20 32 — and (b) a
≤ 10 % hedged sleeve worth ~2.6 % ann for ~−10.5 % MDD, which is not worth the operational risk.

The one thing that would reopen it is a historical options chain (CBOE/OptionMetrics/ORATS EOD),
which would replace a single-day smile with 2007–2026 real wings.
