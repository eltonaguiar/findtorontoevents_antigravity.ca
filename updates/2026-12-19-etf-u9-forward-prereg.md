# 2026-12-19 — Pre-register H-324 (ETF U9 momentum forward paper test) and refresh H-119

## What was broken / missing

The ETF cross-sectional momentum lead from the 2026-12-19 robustness sweep had no
pre-registered forward test. The lead failed multiple testing and fell to t 1.41 on
total-return prices, so it cannot be called proven. Without a frozen forward rule, any
later test could be redefined after seeing the numbers.

H-119 (`crypto_rsi5070_us`) was already registered and tracked, but its registry result
was stale (last update 2026-11-19) and it had no fixed 90-day review date.

## What changed

1. `reports/hypothesis_registry.json`
   - Added **H-324** (`cross_sectional_momentum_u9`, PRE_REGISTERED): 90-day (63-session)
     forward paper test on 9 ETFs (SPY, QQQ, IWM, GLD, TLT, HYG, LQD, IEF, SHY), top 3 by
     252-session Adj Close total return, equal weight, 12 bps switch cost, decision close
     2026-12-18 (picks QQQ, SPY, IWM), clock 2026-12-21..2027-03-23, benchmark = same-universe
     equal-weight total return over the same 63 sessions. Gate: net cumulative excess ≤ 0%
     = KILL; > 0% = SURVIVE only (no promotion, no sizing); < 63 sessions = INSUFFICIENT.
   - Appended the 2026-12-19 tracker rerun to **H-119** result: n=455, net@16bp PF 1.0657
     (CI-LB 0.8849), failing gate net CI-LB > 1.15, status SHADOW_TRACKING; fixed the 90-day
     forward review for 2027-03-23 with no threshold change.
2. `docs/preregistration/ETF_U9_MOMENTUM_FORWARD_2026-12-21.md` — frozen rule, gate, data
   notes, exploratory evidence and the H-119 companion section.
3. `tools/etf_u9_momentum_forward.py` — stdlib harness with `--screen` and `--evaluate`;
   only KILL / SURVIVE / INSUFFICIENT verdicts, no promotion path.
4. `tests/test_etf_u9_momentum_forward.py` — 7 stdlib tests: look-ahead barrier in the
   screen, top-3 selection, cost charged once on the first session, INSUFFICIENT before
   63 sessions, KILL on non-positive excess, SURVIVE without promotion, stop at 63 sessions.
5. `state/h324/entries_2026-12-18.json` — frozen initial entries from the 2026-12-18 close.

## Verification

- `python3 -m pytest tests/test_etf_u9_momentum_forward.py -q` → **7 passed**.
- `python3 tools/etf_u9_momentum_forward.py --screen --as-of 2026-12-18 --bars-cache data/cache/hub_scan`
  → picks QQQ, SPY, IWM (momentum +13.44%, +9.87%, +9.09%).
- `python3 tools/etf_u9_momentum_forward.py --evaluate --entries state/h324/entries_2026-12-18.json`
  → `INSUFFICIENT`, `n_sessions = 0` (cache ends 2026-12-18).
- `python3 tools/crypto_rsi5070_forward_tracker.py --stdout` → n=455, net PF 1.0657,
  CI-LB 0.8849, SHADOW_TRACKING (H-119).
- Registry JSON parses after edit.

## Not done

- No promotion. 0 PROVEN. The forward clock has not started (first session 2026-12-21).
- No GHA workflow added: the clock has one decision date and one 63-session evaluation.
