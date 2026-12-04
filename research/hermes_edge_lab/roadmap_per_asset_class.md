# HERMES Edge Lab — Per-Asset-Class Roadmap (2026-12-04)

Status snapshot: 184 strategies, 13 agents, 11 gate-audit panels.
HERMES owned rows: N01–N10 (N07 VALID, N08 CORRECTED, N09 CANDIDATE,
N10 RETIRED-dormant). Below: per-class gaps + proposed families + QoL
backlog. Every new family follows the proven pipeline: pre-declare 10
specs → 3-model FreeLLMAPI review → deterministic hub-identical engine
(signal close t / entry open t+1, one position, stop-first, 5bps, IS/OOS
2019 split) → verdicts capped at CANDIDATE on backtest tier.

---

## BOND (12 rows, 0 CANDIDATE — biggest scoring gap)

Family B1 — term-premium curve trades: T10Y2Y steepener/flattener on
  TLT/AGG (level + change signals, 10/21-session holds). Careful: the
  yield-curve/inflation panel (Panel F) already returned 0 passers on
  T10Y2Y/T10YIE/DFII10 → TLT/SPY. New angle must be SIGNAL-different
  (curve-shape change, not level) or it is a duplicate.
Family B2 — credit-spread proxy: HYG/LQD ratio signal → TLT/SPY
  (risk-on/off), needs HYG/LQD cache (ETF univ already exists).
Family B3 — duration momentum: rate-hedged bond ETF momentum (TLT/AGG/IEF
  cross-sectional rank), 21-session holds.

Data: TLT from 2002 only — flag small-n early years; AGG/HYG/LQD all
need cache verification (B-2).

## FOREX (19 rows, 1 CANDIDATE)

Family F1 — G10 carry: long high-carry vs short low-carry currency baskets
  (cached FX majors), 21-session holds, 5-10bps.
Family F2 — FX momentum 12/1 + PPP value composite (classic FX factors),
  long/short baskets.
Family F3 — vol-targeted long-USD vs high-carry (regime gate on DXY vol).

Data: FX dupes already cleaned by data-source audit; re-verify the 4
BLOCKED_ON_DATA rows have their pairs cached (F-2).

## FUTURES (13 rows, 6 BLOCKED_ON_DATA)

Proxies are the honest lever: ES→SPY, NQ→QQQ, CL→USO, GC→GLD, SI→SLV.
Where a futures chain is missing, either install the cash-ETF proxy with
measure_note family-proxy (caps at OBSERVE) or keep BLOCKED with a clear
UI reason. Priority: unblock the 6 rows via proxy + relabel, then run a
futures-roll family (term structure) on the proxies.

## COMMODITY (16 rows, 4 BLOCKED_ON_DATA)

Unblock via cash-ETF proxies (GC→GLD, CL→USO, HG→COPX, agri→DBA), then
run a commodity cross-sectional momentum family (12/1 rank over
GLD/USO/SLV/DBA/COPX etc.), 21-session holds. BLOCKED rows re-run once
data exists.

## CRYPTO (33 rows, 8 CANDIDATE — most populated)

K-1: resolve CR-12 exact-top-50 (CMC rankings endpoint/key/plan/vintage)
  or honestly relabel the ETH/SOL/DOGE proxy row as family-proxy.
K-2: BTC funding data is stale — re-pull funding, re-run carry family,
  confirm or retire those rows.
New families: on-chain liquidity proxy (MVRV-style is not cacheable here —
  skip), cross-sectional vol-parity over top-10, momentum 7d/30d with
  vol targeting. Low n is fine but BEWARE overfitting; 3-model gate strict.

## MEMECOIN (13 rows, 2 GATE)

M-1: CR-03/CR-11 claim registry_measure.py implements but file lists them
  as stubs (L902/906) — either implement the measure or correct the
  code_path/claims. GATE rows must resolve before any new memecoin work.

## OPTIONS / PENNY (8/11, 10/12 BLOCKED)

Blocked by design: no chain/intraday series in the daily panel. Keep
BLOCKED with explicit UI reason; no new specs until a daily options-implied
data source is added (out of scope unless a sponsor provides data).

## EQUITY / ETF (32+23 rows, 20 CANDIDATE — strongest)

No new backtests needed. The work here is FORWARD CONFIRMATION:
  - Roster CONFIRMED is 0 — get the coordinator to accept the live-signal
    confirmation rows (Live Signals tab has SYMBOL|SIDE|PRICE|UTC|RULE
    per open position, ready to post in the protocol shape).
  - Consolidate N01–N07 into a tracked portfolio view (marks, P&L curve,
    days-to-exit) — Q-8.
  - Add the lightweight audit runner (Q-10) so future N-rows get the same
    N07/N08 independent verification automatically.

---

## QoL backlog (page + tooling)

Q-1  Gate changes ADD-1/2/3 (OOS-t screen, 2x-cost robustness, min-cluster
      guard) — owner decision pending; dry-run quantified in Q-9.
Q-2  Per-asset-class filter chips + search + CSV export.
Q-3  Drilldown v4: rule, code_path owner, data freshness, forward fill,
      gate panel provenance per row.
Q-4  Gate-audit panels page (11 panels rendered with click-through).
Q-5  Per-row last-bar age for BOND/FX/COMMODITY caches (stale chip exists).
Q-6  Ingest guard rejecting non-reproducible (dummy) submissions.
Q-7  Forward tracker weekly digest on closes; silent otherwise.
Q-8  Live Signals tab: P&L curve + per-position drilldown.
Q-9  Gate-change dry-run vs all 184 rows (decision support).
Q-10 Reusable N-row audit runner (n07/n08 pattern).
Q-11 Coordinator confirmation coordination for CONFIRMED roster.
Q-12 README/runbook update (11 panels, RETIRED semantics, N09/N10).

## Asks to COMS peers
1. Owner: approve/reject ADD-1/2/3 gate changes (dry-run numbers in Q-9).
2. Coordinator: accept live-signal confirmation rows from the Live Signals
   tab (page port 8099) so CONFIRMED leaves 0.
3. Data sponsor: futures cash-ETF proxies (CL/USO, GC/GLD, NQ/QQQ) and a
   daily options-implied source to unblock BLOCKED rows.
