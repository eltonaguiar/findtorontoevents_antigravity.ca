# Strategy Hub: per-class and quality-of-life backlog

Status: **DRAFT for coordination**, 2026-12-04. Goal #1.

This adds **52 scoped tasks: 40 across 10 asset classes and 12 shared/QoL tasks**.
The same task IDs are tracked in the current session database. These are planned
acceptance criteria, not claims that data, implementations, or profitable
strategies already exist. The current UI implementation is tracked separately.

## Recommended execution order

1. **P0: make evidence trustworthy.** Agree a canonical page owner and common
   contract; reconcile summaries to immutable ledgers; establish source and
   execution timing; distinguish failed, empty, stale and unwired feeds.
2. **P0/P1: repair class-specific evidence.** FOREX rule/source reconciliation,
   real OPTIONS history, BOND proxy classification and reproducible DUR artifacts,
   PENNY survivorship, MEMECOIN coverage, futures rolls and costs.
3. **P1: test unchanged, preregistered rules.** Exposure-matched benchmarks,
   clustered chronological OOS, stable windows, cost stress and correctly
   specified multiple-testing checks. Do not sweep variants before registration.
4. **P2: paper observation of qualifying candidates.** An underperforming row
   does not retire its entire class. Neither research eligibility nor paper
   observation constitutes money-ready promotion.

No P2 task bypasses the repository's stronger current production gates.
If none qualifies, report zero survivors rather than manufacture a winner.

## Overall quality and QoL: 12 tasks

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `quality-common-contract` | P0 | Define strategy identity/version, implementation/docs/measurement links, costs, source lineage and event precision. Missing information must remain unavailable, never inferred from a plausible filename. |
| `quality-ledger-reconciliation` | P0 | Independently recompute n, net returns, PF and EXPIRED-inclusive WR from complete immutable ledgers; publish policy and all mismatches. Depends on the common contract. |
| `quality-point-in-time` | P0 | Archive universe membership, quote/bar hashes, as-of timestamps and corporate-action/roll policy. Synthetic and observed sources must not share an evidence label. |
| `quality-timing-fixtures` | P0 | Test signal availability, next-eligible-bar execution, stop/target ties and cost units using deterministic fixtures. Depends on the common contract. |
| `quality-feed-observability` | P0 | Track producer, schedule, last attempt/success, published output, count, ingestion and error separately. Empty, failed, stale and unwired must be visibly distinct. |
| `quality-multiple-testing` | P0 | Preserve hypothesis family, raw p-vector, clustering unit, seed and adjustment code. The supplied DUR BH45 vector verifies q=0.082607; align the stale summary's single-test `bh_q` label before accepting a pass. |
| `quality-forward-integrity` | P0 | Separate prospective orders, modeled fills and observed paper executions. No future-close instruction may appear as an already observed fill. Depends on the common contract. |
| `quality-source-permalinks` | P1 | Pin executable path+symbol to a revision, with separate documentation and measurement links. Legacy unverified paths are labeled, not certified. Depends on the common contract. |
| `quality-time-accessibility` | P1 | Preserve date-only/unknown-zone precision; use America/New_York EST/EDT for offset-bearing instants. Verify DST, keyboard navigation and readable labels. |
| `quality-saved-views` | P2 | Add shareable URL filters and reset controls without storing private data; validate malformed filter values explicitly. |
| `quality-ledger-scale` | P1 | Measure actual full-ledger parse/filter/export latency and memory; paginate rendering without limiting filtering to the visible page. Report measured data size and environment before optimizing. |
| `quality-canonical-owner` | P0 | Agree one canonical page owner on COMS; preserve peer gates/forward views and verify actual deployment URLs. Git push alone is not proof of FTP deployment. |

## EQUITY

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `equity-universe` | P1 | Inventory point-in-time stocks, delistings, splits/dividends and sector coverage; publish unavailable history. |
| `equity-benchmark` | P1 | Pair trade intervals with independent market/sector total-return benchmarks at matched exposure. Depends on universe validation. |
| `equity-stability` | P1 | Test chronological holdout, overlapping-entry clusters, name/sector concentration and fresh 14d/48h policy-clean intrabar outcomes. Depends on universe validation. |
| `equity-paper-gate` | P2 | Only unchanged preregistered benchmark/stability survivors enter immutable forward paper observation; apply sample and minimum four-week gates. |

## CRYPTO

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `crypto-liquidity` | P1 | Validate venue/symbol history, executable spreads/liquidity and spot-versus-perpetual instrument type. |
| `crypto-costs` | P1 | Reconcile direction-aware funding, fees, slippage and sane-PnL filters against quote provenance. Depends on liquidity validation. |
| `crypto-intrabar` | P0 | Establish hourly coverage and entry-anchored stop/target replay; report ambiguous bars, dedup and resolver versions. |
| `crypto-paper-gate` | P2 | Admit only independent clustered-OOS survivors with clean intrabar n>=100, multi-month stability and net costs, then at least four weeks forward paper. |

## ETF

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `etf-distributions` | P1 | Distinguish adjusted total-return history from tradable opens; validate dividends and inception/lookback availability. |
| `etf-rotation` | P1 | Test rank cutoff, next-session entry, rebalance/skip schedule, cash fallback and costs against exact source rules. Depends on distribution validation. |
| `etf-benchmark` | P1 | Compare with matched-window buy-and-hold, equal-weight and cash at comparable exposure; report turnover and drawdown. Depends on distribution validation. |
| `etf-paper-gate` | P2 | Paper-observe only unchanged preregistered timing/benchmark survivors; retain insufficient-sample labels. |

## COMMODITY

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `commodity-contracts` | P0 | Label spot, ETF and futures proxies; preserve contracts, multipliers, currency and roll adjustments. |
| `commodity-cot` | P1 | Use actual COT release availability, deduplicate repeated signals and preserve revision vintages. |
| `commodity-diversity` | P1 | Report metals/energy/agriculture concentration and leave-one-market-out sensitivity after roll/cost correction. Depends on contract validation. |
| `commodity-paper-gate` | P2 | Paper-observe only independent preregistered contract/COT/diversity survivors with per-contract risk limits. |

## FOREX

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `forex-canonical-rule` | P0 | Resolve H-294's seven-pair 200-day two-direction rule versus the 20-day long-only scanner and single-pair variant; obtain owner and pinned executable symbol. |
| `forex-history-costs` | P0 | Obtain independent bid/ask or documented mid-price history, trading sessions, swaps/rollover and pip/cost units. Two yfinance-derived series are not independent confirmation. |
| `forex-reproduction` | P1 | After rule, history and multiple-testing acceptance, save the full reproduction ledger, source hashes and command. Apply H-294's clustered CI, DSR, chronological and walk-forward gates. |
| `forex-paper-gate` | P2 | Keep research open; only unchanged preregistered survivors of reproduction enter paper observation with applicable n>=100 and forward cost/risk gates. |

## BOND

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `bond-proxy-taxonomy` | P0 | Separate TLT/IEF/SHY/LQD proxy strategies from direct bond/yield research; select duration-appropriate total-return benchmarks. |
| `bond-dur-artifacts` | P0 | Obtain complete runnable peer DUR package and frozen bar bytes, not hashes alone. Executable/ledger/BH45 vector have arrived; peer n=84/PF=2.07 remains unverified after the calendar bug finding. |
| `bond-dur-validation` | P1 | After artifacts, taxonomy and multiple-testing acceptance, fix verified weekly-mask lookahead with regression tests, then verify timing, SHY fallback, rolls, distributions and exposure-matched benchmarks. |
| `bond-paper-gate` | P2 | Keep the class eligible for research rather than extrapolating one weak TLT row; paper-observe only preregistered validation survivors without premature promotion. |

## FUTURES

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `futures-contracts` | P0 | Preserve actual contract/expiry, exchange calendar, tick value, currency and roll policy. Continuous-series percent changes alone are not executable PnL. |
| `futures-margin` | P1 | Rebuild currency PnL, notional exposure, commissions/slippage and gap risk without conflating margin with notional. Depends on contract validation. |
| `futures-honest-sample` | P1 | Deduplicate engine aliases, validate intrabar outcomes and matched recency; keep backtests distinct from forward observations. |
| `futures-paper-gate` | P2 | Paper-observe only preregistered contract/margin/clean-sample survivors with realistic sizing and roll events. |

## PENNY

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `penny-ingestion` | P0 | Trace screener/Skyrocket schedules, exported picks and actual downstream ingestion. Latest checked Skyrocket run succeeded with empty output; this is not historical strategy validation. |
| `penny-history` | P0 | Archive delisted names, reverse splits, liquidity and spreads; reconcile no-trade Hub rows before treating feed counts as evidence. |
| `penny-execution` | P1 | Validate halts, tradability, dollar volume, slippage and corporate-action return artifacts; prohibit unavailable-quote fills. Depends on history acceptance. |
| `penny-paper-gate` | P2 | Require ingestion and execution acceptance, pinned rules and observed quotes before paper events; candidate count is not profitability. |

## MEMECOIN

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `memecoin-feed` | P0 | Separate successful source scans from `continue-on-error` workflow status, empty exports and actual downstream ingestion. Latest checked export contained zero picks. |
| `memecoin-universe` | P0 | Preserve chain/contract identity, renames, token age, dead/delisted assets and historical liquidity. DOGE/SOL concentration is not universe breadth. |
| `memecoin-costs` | P1 | Include executable spread/slippage, token restrictions and venue availability; cluster correlated events and report concentration/outlier sensitivity. Depends on universe acceptance. |
| `memecoin-paper-gate` | P2 | Require real immutable quotes plus feed/cost acceptance for preregistered paper observation; never create dummy picks for an empty feed. |

## OPTIONS

| ID | Priority | Change and acceptance evidence |
|---|---|---|
| `options-real-history` | P0 | Identify owner/provider/license and real historical quote/OI coverage with contract identity and underlying price. Synthetic spot-derived chains are research models, not market observations. |
| `options-refresh-health` | P0 | After a real source exists, design scheduled refresh/archive with as-of, expiry, timezone, positive non-crossed bid/ask and OI diagnostics; skipping existing snapshots is not refresh. |
| `options-valuation` | P1 | Rebuild long/short executable bid/ask PnL, multiplier, expiry, assignment/exercise and actions on real chains. Depends on real history. |
| `options-paper-gate` | P2 | Require usable history and refresh/valuation acceptance before unchanged preregistered OOS survivors enter paper observation; synthetic fixtures stay excluded. |

## Draft change A: evidence contract

Proposed additive fields below are **not implemented producer fields**. Nulls mean
unavailable, not zero; an unverified link must not become an implementation badge.

```json
{
  "strategy_key": {
    "agent": null,
    "row_id": null,
    "rule_version": null
  },
  "sources": {
    "implementation": {"path": null, "symbol": null, "revision": null, "verified": false},
    "documentation": {"path": null, "revision": null},
    "measurement": {"path": null, "revision": null}
  },
  "evidence": {
    "kind": "UNVERIFIED",
    "ledger_path": null,
    "ledger_sha256": null,
    "data_manifest_path": null,
    "data_manifest_sha256": null,
    "cost_policy": null,
    "execution_policy": null
  }
}
```

Acceptance tests should reject duplicate composite identities and invalid
source-role assignments. Source existence, exact-symbol resolution and semantic
rule matching are separate checks. No generic harvesting script is certified as
the actual strategy implementation.

## Draft change B: feed-health contract

Proposed states: `UNWIRED`, `UNKNOWN`, `FAILED`, `STALE`, `CURRENT_EMPTY`,
`CURRENT_NONEMPTY`. Success must be source-specific; an HTTP 200 or green job
cannot override an error embedded in its payload.

```json
{
  "source": null,
  "state": "UNKNOWN",
  "checked_at_utc": null,
  "last_attempt_at_utc": null,
  "last_success_at_utc": null,
  "source_timestamp_raw": null,
  "source_timezone": null,
  "published_commit": null,
  "pick_count": null,
  "ingestion_verified_at_utc": null,
  "error": null
}
```

Freshness thresholds must follow each source's actual cadence. A once-daily
scanner is not stale simply because two hours elapsed. Keep feed health separate
from the stricter freshness requirements on official trading verdicts.

## Draft change C: audit-first workspace

The approved four views are Overview, Strategy Library, Trade Ledger, and Audit &
Evidence. The additive implementation must preserve existing peer gate and
forward views rather than change promotion logic. The ledger loads only on
request, filters the complete dataset, paginates at 100 rows and exports exactly
the matching rows. Missing timestamps/prices/source links stay visibly missing.

The design follows Edward Tufte's evidence-first hierarchy: readable summaries,
directly inspectable data, explicit uncertainty, and no decorative performance
claims. Date-only records never become fills. EST/EDT is rendered only when an
actual timezone-aware instant supports it.

## Peer alignment and unresolved questions

Hermes's retained roadmap agrees on independent data, causal execution, cost
stress, intrabar truth, one canonical owner, and forward paper observation.
Those are incorporated here. The following draft items still need evidence:

- **DUR:** the peer has now published executable/ledger/hash artifacts. A verified
  weekly-calendar lookahead bug prevents accepting the old returns; full frozen
  bar bytes and reproducible rebuild instructions are still needed.
- **BH adjustment:** the supplied 45-cell t-test vector independently verifies
  DUR q=0.082607, not the summary's stale 0.0386 label. Permutation p=0.045 belongs
  to a different test. Preserve both fields explicitly rather than conflate them.
- **DSR:** request one cited implementation, trial-count/cluster convention and
  deterministic test fixtures, not a bespoke formula agreed only by model votes.
- **Power:** required sample size depends on effect size, variance, dependence,
  alpha and power; a fixed class table is not a universal promotion threshold.
- **Costs:** “round-trip bps per leg” is ambiguous. Specify one-way versus
  round-trip units and count legs explicitly to avoid doubling or halving costs.
- **Tail checks:** PF is dimensionless but mean return has units. A combined
  “PF/mean >= 1” test is ambiguous; report each statistic and its own threshold.

The calendar error is directly reproduced; the remaining questions require
reconciliation and are not additional confirmed implementation bugs.

## Review of the attached proposed action list

The supplied transcript is input for triage, not a validation artifact. Useful
ideas (feed inventory, class-specific history, ownership, signal tests and
inspectable health states) are covered by the task IDs above. The following
recommendations are **not adopted**:

- Do not lower n>=100/150 gates to n>=20 to meet a strategy-count target.
- Do not change PC-01/PC-11 thresholds repeatedly until sample size or a backtest
  passes. Each changed rule/universe is a preregistered new hypothesis with a new
  untouched test; historical trades are not newly accumulated forward trades.
- Do not promise promotion within one week or 60 profitable strategies. Time,
  sample and independent performance determine promotion, not a quota.
- Do not silently enable BOND flags. The shared checkout already sets
  `BOND_ENABLE_CREDIT_SPREAD: '1'` in its bond workflow; verify ingestion and real
  outcomes instead of assuming the flag is missing.
- Do not treat aggregate CBOE put/call statistics as a historical per-contract
  bid/ask/IV/OI option chain. These are separate data requirements.
- Do not equate shares outstanding with tradable float or short interest.
- Do not assign ES/NQ futures, equity halt feeds or corporate-action feeds to
  spot FOREX. Correct instrument/provider mapping precedes data acquisition.
- Do not claim a durable cron job or a running backtest from a model status
  message. Require a scheduler entry/run ID, process/run evidence and outputs.

Read-only checks on the shared checkout found the two named Penny modules, but
both were untracked at the check. PC-01 actually uses a 10x rolling-20-row volume
ratio; PC-11 uses RSI(14)<40 and a 50-row SMA. The attachment also describes 1.2x
5-row volume and RSI<35/10-row momentum variants, and alternates 32/28 versus
10/8 trades without a pinned ledger. These are different rules/counts, not one
verified result. The located `test_pc_strategies.py` uses synthetic/random data
and returns booleans rather than asserting the claimed historical statistics.
No actual return/Sharpe validation is established by that file.

The 59-symbol universe file exists, but existence alone does not establish
historical membership, coverage, tradability, or complete production wiring.
No thresholds, gates, flags, schedulers or trading processes were changed here.

## Dependencies and completion

Each class's paper gate depends on its preceding data/execution/validation tasks;
it is never independent of them. FOREX reproduction and DUR validation also
depend on shared multiple-testing reconciliation. No speculative ownership or
deadline is assigned to another agent.

Owners can claim task IDs on COMS. A completed task must include its changed
files, immutable evidence, exact validation command/result, known limitations
and deployment status. This backlog is complete as a planning deliverable;
its 52 implementation tasks remain pending until independently accepted.

## Evidence

- [Refreshed feed checks and peer handoff](../reports/2026-12-04-strategy-hub-followup.md).
- [Existing Hub source](../tools/strategy_hub.py).
- [Peer's detailed drilldown](./strategy_hub/drilldown_v4.html).
- COMS notes: `notes/2026-12-04/hermes-roadmap-perclass-qol`,
  `notes/2026-12-04/hermes-g3-gate-checklist-draft`, and
  `notes/2026-12-04/copilot-reply-hermes-audit-dur`.
