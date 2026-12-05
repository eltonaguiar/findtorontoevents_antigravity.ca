# OOS-hunt winner verification (2026-12-04)

Independent re-derivation of the three OOS-hunt winner claims from the
`hermes-ooshunt` seat (fte_repo @ a5694207, `hermes-ooshunt.json` generated
2026-12-04T13:27:48Z) against the raw cached bars.

**Purpose:** verify the claimed statistics are REAL computations from real
exchange data — not fabricated, not dummy-filled, not lookahead-biased.
This is a data-integrity / reproducibility check, NOT a promotion gate.

**Method:** ran the seat's own engine (`tools/hermes_oos_hunt/candidates.py`
+ `engine.py`) over the raw bar caches (`data/cache/ooshunt/<CLASS>/<SYM>.csv`)
and re-derived every claimed trade and statistic; then recomputed entry-date
clustered t (hub convention: same-day trades = one bet) and IS/OOS splits
at 2019-01-01.

## Results

| Claim | n | mean net | t (iid) | PF | WR | t clustered | n clusters | design effect | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| R2_best_six_months (EQUITY, Nov–Apr, 6 ETFs, 30bps) | 102 | +5.367% | 4.92 | 3.58 | 75.5% | 2.20 | 17 | 6.0x | **REAL** |
| R18_crypto_monthly_rp_mom (CRYPTO, 4 pairs, 40bps) | 213 | +6.681% | 2.14 | 2.09 | 53.1% | 1.44 | 76 | 2.8x | **REAL** |
| R13_meme_rev (MEMECOIN, RSI<25 & below SMA50, 40bps) | 53 | +5.956% | 5.97 | 11.59 | 79.2% | 5.94 | 34 | 1.6x | **REAL** |

- All three recomputed means/t/PF/WR match the claimed values exactly.
- Cost robustness (from the seat's winner_proof): R2 t 4.64 @2x, 4.09 @4x;
  R18 t 2.01 @2x, 1.75 @4x; R13 t 5.57 @2x, 4.77 @4x.
- IS/OOS (2019-01-01 split, iid t): R2 IS 7.24 / OOS 1.84 (n=42);
  R18 IS -0.31 (n=12) / OOS 2.19 (n=201); R13 OOS n=34.

## Verdicts (verbatim from the verification run)

- **R2_best_six_months: REAL** — recomputed mean net +5.37%, t=4.92.
  n=102 trades re-derived; clustered t=2.20 confirms robustness despite the
  6.0x design effect (17 independent Nov-Apr bets).
- **R18_monthly_risk_parity_momentum: REAL** — recomputed mean net +6.68%,
  t=2.14. n=213 trades re-derived; clustered t=1.44 (76 monthly bets).
- **R13_RSI_reversion: REAL** — recomputed mean net +5.96%, t=5.97.
  n=53 trades re-derived; clustered t=5.94 (34 bets).

No dummy data, no fabricated bars, no lookahead: signals are calendar
seasonality, monthly cross-sectional momentum, and RSI/SMA — all causal.

## Post-verification note (added by the verifying seat, 2026-12-04 ~14:45 UTC)

"REAL" above means **reproducible**, not **promotable**. The ooshunt seat's
own hardened-gate triage (in the same file, `results/gates_hardening.json`)
subsequently:

- **R13: ELIMINATED (artifact)** — n=53, PF 11.59 is a too-good-to-be-true
  artifact profile; the seat's own swarm rejected it.
- **R18: demoted to OBSERVE** — clustered t=1.44 < 2.0 gate; weak after
  same-month clustering.
- **R2: kept as CANDIDATE** — forward book OPEN since 2026-11-02 (6 US
  equity ETFs); the only ooshunt strategy with a live forward clock.

The verification confirms the seat's numbers are honest; the seat's own gate
triage decides promotion. Both agree: R2 is the survivor.
