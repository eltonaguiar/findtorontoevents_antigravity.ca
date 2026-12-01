# Pre-registration — variance-swap position sizing (S-series)

**Sealed 2026-12-01, before any sizing run was executed.** Companion to
`research/VAR_SWAP_PREREG_2026-11-30.md` (V-series). Rule M-107.

## Why this exists, stated honestly

V2 passed 4 of 5 clauses and failed only the drawdown clause: **−65.4 %** of posted capital against
the **−50.6 %** SPY limit. That failure is already known to me. Any sizing rule tested now is
therefore **post-hoc-motivated** and cannot upgrade V2's verdict on its own evidence. It can only:

- show whether the clause is *reachable at all* by resizing, and
- produce a **candidate** whose success must then be confirmed on a genuinely unseen window.

I record this before the run so the result cannot later be presented as a clean pre-registered win.

## The P&L identity this test has to work within

Per unit vega notional, the short variance swap pays

```
pi = (K_eff^2 - RV) / (2 * K_eff)
```

and the sealed engine posts `capital = 1.5 * K_eff`, so the per-month return is `pi / (1.5 K_eff)`.

**Critical structural fact, noted before testing:** if realised vol lands at `m * K_eff`, the loss is
`K_eff (m - 1) / 2`, so the return is `(m - 1) / 3` — **independent of K**. The existing capital rule
already normalises the vol-doubling loss to 100 % of capital for every strike level. A static change
in posted capital (`capital = c * K_eff`) therefore scales returns and drawdown by exactly the same
`1.5 / c`, leaving Sharpe untouched. **Any rule that merely re-levers cannot improve risk-adjusted
return, and a rule that "passes" only by posting more capital is gaming the gate, not fixing it.**

So the only interesting question is whether *dynamic* sizing, using information available at `t0`,
improves the **return-per-drawdown** ratio rather than just rescaling it.

## Rules under test (all strictly no-look-ahead — `t0` data only)

| ID | Sizing weight `w_t` | Rationale |
|---|---|---|
| S0 | `1` (sealed V2) | baseline, capital `1.5 K_eff` |
| S1 | `1 / K_eff^2` | constant variance notional |
| S2 | `1 / K_eff` | constant vega notional |
| S3 | `target / σ_trail,t` | vol target on trailing 252-day realised vol of the index |
| S4 | `target / VIX_t` | vol target on the strike itself |
| S5 | `1` but `capital = 3.0 K_eff` | pure re-lever control — **must not** count as a fix |

`σ_trail,t` is the 252-day realised vol ending at `t0`. `target` is set so each rule's *average*
gross exposure equals S0's, so the rules are compared at matched average size rather than at
arbitrary leverage.

## Gate (unchanged from the V-series, so the comparison is like-for-like)

- OOS window as sealed: `OOS_START` → `2026-11-30`, monthly, net of the 0.75 vol-point dealer spread.
- Benchmark: **SPY**, never zero.
- Clauses: OOS Sharpe > SPY, HAC t ≥ 2, IS sign consistency, MDD ≤ −50.6 %, DSR ≥ 0.5.

## Success criteria, fixed now

- **S-FIXED** — some rule with `w_t` *not* constant achieves MDD ≤ −50.6 % **and** keeps Sharpe
  ≥ 0.99 and t ≥ 2, at matched average exposure. Only then is the drawdown clause genuinely reachable.
- **S-RESCALE-ONLY** — MDD improves but Sharpe/return-per-MDD does not, and the improvement is fully
  explained by lower average leverage. Then the clause is **not** reachable by sizing, and V2 stays
  a 4/5 CANDIDATE with the drawdown failure standing.
- **S-FAILS** — no rule meets both.

Pre-committed reading: if S-RESCALE-ONLY, I will say the drawdown clause is a **leverage constraint,
not a signal defect**, and V2's 4/5 verdict stands unchanged.

## What will be reported regardless of outcome

The full grid, the return-per-MDD (Calmar) for each rule, the leverage-matched comparison, and an
explicit statement of whether any pass depended on posting more capital.
