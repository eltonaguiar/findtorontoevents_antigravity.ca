# Per-asset-class edge program (audit4 section 15)

**Date:** 2026-12-15
**Branch:** `edge-program/audit4-per-class`

## What was missing

The audit4 page could say which classes have data and which picks were
resolved, but it had no preregistered, per-class test that could *prove or
kill* a strategy idea. Any "this looks good" claim was post-hoc and
unreproducible, and a positive-looking backtest could not be distinguished
from a lucky one among the hundreds this fleet has tried.

## What was added

1. **A frozen plan** - `docs/edge_program/EDGE_PROGRAM.md`: the core rule
   (edge must name its payer, expect gross >= 4x cost, be low-turnover, and be
   judged on benchmark-excess net return), six gates, verdict mapping
   (`PROVEN` / `INSUFFICIENT_DATA` / `KILLED` / `NOT_PROVEN`), per-class plan,
   kill rules, and the honest list of missing data.
2. **A frozen preregistration** - `research/edge_program/specs.json`
   (`edge_program_specs.v1`, frozen 2026-12-15T18:30:00Z) with 7 specs across
   6 classes plus the protocol gates. The runner hashes this file (sha256) and
   stamps the hash into the artifact: editing a parameter voids the run.
3. **The runner** - `tools/edge_program.py` (stdlib only). Signal at close t,
   entry at open t+1, time exit, costs charged once per round trip at 2x the
   measured cost per class, every trade judged on excess over its stated
   benchmark. Statistics: month-cluster bootstrap (B=10,000), DSR on excess at
   the fleet trial count N=218, top-symbol concentration, both-halves check.
4. **The artifact** - `audit_dashboard/data/audit4_edge_program.json`
   (schema `audit4_edge_program.v1`), consumed by `tools/audit4_build.py`.
5. **audit4 section 15** - rendered into `audit_dashboard/audit4.html` from the
   artifact, with the spec hash, the unit of each number, and the limits.

## Result of the first certified run

Spec hash `f30c4095b501`, 10 class rows, **0 PROVEN**.

| class | test | n months | mean excess %/mo | CI-LB | DSR | verdict |
|---|---|---|---|---|---|---|
| EQUITY | 12-1 cross-sectional momentum vs SPY | 320 | +1.03 | +0.35 | 0.55 | NOT_PROVEN |
| BOND | TLT above 20d SMA vs holding TLT | 294 | -0.04 | -0.26 | 0.00 | NOT_PROVEN |
| COMMODITY | 12-1 cross-sectional vs EW universe | 201 | -0.33 | -0.98 | 0.00 | NOT_PROVEN |
| FOREX | 63d momentum long/short vs cash | 248 | -0.20 | -0.43 | 0.00 | NOT_PROVEN |
| FUTURES | 21d TSMOM vs holding the contracts | 316 | -0.59 | -1.49 | 0.00 | NOT_PROVEN |
| CRYPTO | 21d TSMOM vs holding each asset | 77 | -5.78 | -13.23 | 0.00 | NOT_PROVEN |
| ETF | Sleeve C vs 60/40 (drawdown claim only) | 252 | - | - | - | NOT_PROVEN |
| MEMECOIN / PENNY_STOCK / MUTUAL_FUND | no trustworthy data layer | - | - | - | - | INSUFFICIENT_DATA |

EQUITY is the only positive-excess row, and it fails two gates: DSR 0.55
(below 0.95 at N=218) and concentration (NVDA = 51% of |PnL|). That is a lead,
not an edge.

## Verification

- `python3 -m pytest tests/test_edge_program.py tests/test_audit4_build.py -q`
  -> 20 passed.
- `python3 tools/edge_program.py --data-root data/cache/hub_scan --check`
  reproduces the same verdicts; the artifact is deterministic given the data
  (bootstrap is seeded).
- `python3 tools/audit4_build.py --check` -> QA clean (10 class rows, all
  generated tables stamped with `data-src`/`data-build`, units and n present).

## Known limits (recorded in the artifact)

Daily bars only, so no TP/SL first-touch ordering; futures are front-month
proxies without roll adjustment; bond series are price-only; the equity
universe is not survivorship-free; crypto's history starts late (77 months).
A class without a test has no trustworthy data layer yet, not a missing
attempt.
