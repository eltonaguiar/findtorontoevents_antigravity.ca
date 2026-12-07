# External audit critique of `strategies_merged.html` — verification and enhancement plan

**Date:** 2026-12-06
**Page under review:** <https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html>
**Snapshot verified against:** `docs/strategy_hub/strategies_hub.json`, 296 rows, 52 agents,
**106,333** closed trades in `trade_log.csv` (regenerated from current `main`).

A reviewer returned a detailed critique concluding the page's `0 PROVEN / $0.00 authorized
capital` verdict is arithmetic rather than opinion, then proposed a hardening programme.

**This document does not argue with the verdict.** 0 PROVEN is correct, and the reasons
are real. But four of the critique's *supporting numbers* do not describe this dataset,
and one piece of its mathematics is a category error. Accepting those uncritically would
send the roadmap after symptoms that are not present here while skipping two that are.

Every number below is reproducible from the commands in §6.

---

## 1. Claim-by-claim verification

### 1.1 CONFIRMED — "0 strategies hold PROVEN or FORWARD_VALIDATED"

```
status: ELIMINATED 90 · ACCUMULATING 52 · BLOCKED_ON_DATA 34 · CANDIDATE 62
        OBSERVE 46 · GATE 4 · RETIRED 8
PROVEN + FORWARD = 0
```

Correct, and it is correct *by design*: `reclassify_from_trades()` caps any row at
`CANDIDATE` unless its trades carry a forward tier, and only **12** of 106,333 trades do
(10 `LIVE_PAPER`, 2 `PAPER_FORWARD`). Nothing can reach FORWARD on a bar replay, which is
the point.

### 1.2 CONFIRMED — "hundreds of variations across asset classes; expect ~15 false positives"

Correct in principle, and the repo already implements the correction: `deflated_sharpe()`
in `alpha_engine/audit3_tribunal.py` takes `n_trials` and returns SR0-adjusted significance,
and `benjamini_hochberg()` / `GLOBAL_TRIAL_FLOOR` / `FDR_Q` exist alongside it. The gap is
not capability — it is that **DSR is reported, not enforced**. See §2.

### 1.3 FALSE FOR THIS DATASET — "~69% of recorded trade rows ended with exactly $0.00 PnL"

```
exact 0.00 net_pct:  2 / 106,333  =  0.00%
```

Not 69%. Two trades out of 106,333. If a 69% zero-PnL rate exists somewhere, it is **not**
in the strategy hub's ledger — it would be in the live-picks / audit-dashboard tables,
which are a different population (open picks, not closed replays). That is worth chasing
as a separate bug, but citing it against this page would send the fix to the wrong table.
**Requested:** the reviewer should name the table and the query.

### 1.4 FALSE FOR THIS DATASET — "forward pods collapsed to ~11% live/paper win rate"

There are **12** forward-tier trades in the entire registry. An 11% win rate over 12
trades is 1 win, and cannot support the word "collapsed". The honest statement is that
**forward evidence does not exist yet** — and the page already says so in the TL;DR:
"0 row(s) hold FORWARD or PROVEN".

### 1.5 STALE — "~296 configurations and ~79,440 closed trades"

296 rows ✓. But the ledger holds **106,333** trades, not 79,440 — 34% more. The reviewer
appears to be reading a cached copy of the page.

### 1.6 STALE — "only 27 of 105 long-only strategies beat buy-and-hold"

On the current snapshot:

```
LONG rows with closed-trade evidence:  173
  BEATS class buy-and-hold:             62
  LAGS:                                126   (all statuses)
  IS_BENCHMARK (the BH-* rows):          9
```

62 of 173, not 27 of 105. Still a minority — the critique's *conclusion* holds — but the
denominator and the class baseline both moved today: the hub now compares BTC rules
against **BTC** rather than SPY, which is what makes the "beats buy-and-hold" question
answerable at all (a crypto rule could previously "beat the index" while losing to the
coin it trades — see `updates/2026-12-06-headline-pick-overlap-and-class-benchmark.md`).

### 1.7 ARITHMETIC ERROR — the `sqrt(2 ln N) ≈ 3.37` hurdle

The critique writes:

> "running 300 tests means your hurdle Sharpe Ratio must be scaled upward:
> `Expected Max Sharpe ≈ sqrt(2 ln(N)) ≈ sqrt(2 ln(300)) ≈ 3.37`"

`sqrt(2 ln N)` is the expected maximum of **N independent standard-normal draws**. It is a
threshold on a **z-score / t-statistic**, not on an annualised Sharpe ratio. Comparing an
annualised Sharpe to 3.37 is a category error — a Sharpe of 3.37 is roughly a t-statistic
of `3.37 × sqrt(years)`, which for a 4-year track record is about 6.7.

Corrected, the formula is still useful and **it is stricter than the current gate**:

- under the null with N = 300 trials, the expected max |t| is ≈ 3.37
- the current `ladder()` promotes to PROVEN at **t ≥ 3**
- so the PROVEN t-gate is below the multiple-testing threshold it should be compared with

**Plan:** raise the PROVEN t-gate to `sqrt(2 ln N_effective)` computed from the live trial
count rather than a hard-coded 3, and report it on the page. That is a one-line change with
a real effect: it would demote every row currently at 3.0 ≤ t < 3.37.

### 1.8 REAL FINDING, NOT IN THE CRITIQUE — two rows ship their outcome in the `tier` column

```
tier counts:  BACKTEST 100,566 | null 5,340 | pivot 267 | loss 148
              LIVE_PAPER 10 | PAPER_FORWARD 2
```

The 415 `pivot` / `loss` trades are **`S1-MIMO` (n=246)** and **`E1-MIMO` (n=169)**, and
the two fields are **swapped**: `tier` holds the win/loss outcome and `exit_reason` holds
the holding convention (`H20`, `rebal21`). Both rows are CANDIDATE.

Correction to my own first reading: this does **not** bypass the "a bar replay cannot be
PROVEN" cap. That cap is a deny-list (`tier not in (PAPER_FORWARD, LIVE_PAPER)`), so any
garbage tier still gets capped. The defect is provenance, not promotion: the page displays
a column labelled `tier` whose value is an outcome, so a reader cannot tell what the row's
evidence actually is. Both rows also carry `entry_utc = None`, which puts them in the
no-date bucket (§1.5 of the t-null work) and makes their clustered `t` unmeasurable.

Source is `tools/`-generated MIMO ledgers, not the hub: the hub faithfully republishes
what it was given. Fix at the emitter, then re-ingest with a schema check that
`tier ∈ {BACKTEST, LIVE_PAPER, PAPER_FORWARD, MIXED}`.

**Correction (2026-12-07), on a peer's objection I had to check rather than argue:** the
claim above that nobody flags the swap is wrong. `apply_evidence_hygiene()` already detects
it — `if not (tiers & {"backtest", "paper_forward", "live_paper"}): r["tier_unknown"] = True`
with the note *"tier field missing or an exit label (…); treated as BACKTEST, the weakest
tier"*. **27 rows** carry `tier_unknown: true` in the current payload, and the two MIMO rows
(`S1_mega_rsi30_20d` n=246, `E1_faber_top2` n=169) now carry `tier: null` and sit at
**OBSERVE**, not CANDIDATE as this doc said. So a reader is not misled about provenance
today. The gap that remains is narrower than §1.8 claims: no schema/enum **rejection** at
ingest, i.e. the swap is caught after the fact and down-tiered, not refused. Tier-1 item 3
below is therefore reduced to the enum check.

---

## 2. Where the critique is right, and what is actually missing

| # | Critique's point | Status in this repo | Real gap |
|---|---|---|---|
| A | DSR/PBO treated as badges, not gates | DSR implemented; **not enforced** | wire DSR ≥ 0.95 as a hard demotion |
| B | No purge/embargo → label overlap | No purge in the OOS split | **the overlap bug fixed today is the embargo, in miniature** |
| C | Optimistic fills (maker queue, taker spread) | `cost_bps_rt` per trade; no queue model | no maker/taker split, no volume cap |
| D | Pre-registration with a git-SHA lock | **already built**: `reports/hypothesis_registry.json`, 227 hypotheses, rule M-107 | not enforced at ingest for every row |
| E | Vol targeting, CUSUM kill switch, DD circuit breaker | not built | genuinely missing |
| F | 200 non-overlapping forward trades, forward Sharpe ≥ 70% of backtest | partially: `PROVEN_MIN_N`, `for`-ward clock exists | forward evidence is 12 trades |

**The single most important line in the critique** is B, and it is the one it treats most
briefly. Overlapping holding windows are exactly a purging/embargo failure: a 21-day hold
with daily re-entry means consecutive "out-of-sample" trades share 20 of 21 days. That is
the same mechanism the critique calls information leakage, and it was live on the headline
pick until today — published `t = 14.49`, non-overlapping `t = 2.71`.

So the fix already merged (`overlap_stats()`) is the embargo, applied where it was actually
costing accuracy. Generalising it to the OOS split is the natural next step.

---

## 3. Enhancement plan

Ordered by evidential value per unit of work. Nothing here is armed in CI until it is
green against the whole board.

### Tier 1 — enforce what is already built (this week)

1. **Raise the PROVEN gate to the multiple-testing threshold.**
   Replace the hard-coded `t >= 3` with `t >= sqrt(2 * ln(N_effective))` where
   `N_effective` is the live trial count (currently ~300 → 3.37). Print the threshold on
   the page so a reader can check the arithmetic. *Demotes rows in 3.0 ≤ t < 3.37.*
2. **Enforce DSR as a demotion, not a badge.** A row with `DSR < 0.95` at the current
   `n_trials` cannot exceed `OBSERVE`. `deflated_sharpe()` already returns the number.
3. **Fix the swapped `tier` / `exit_reason` on the two MIMO ledgers** (§1.8) at the
   emitter, and add an enum check at ingest (`tier ∈ {BACKTEST, LIVE_PAPER,
   PAPER_FORWARD, MIXED}`) so a future swap is rejected rather than published as a
   provenance label. *Scope reduced 2026-12-07:* `apply_evidence_hygiene()` already
   detects the swap and down-tiers it to BACKTEST (27 rows `tier_unknown`), so this
   item is the enum rejection only — not the detection.
4. **Purge the OOS split.** No OOS trade may overlap an IS trade's holding window. With
   `overlap_stats()` already computing median hold and gap, the embargo length is known.

### Tier 2 — close the measurement gaps (next)

5. **Fill model.** Split `cost_bps_rt` into `taker_bps` and `maker_bps`; require maker
   fills to be `max_fill ≤ 5%` of bar volume and to trade through the level by ≥1 tick.
   Then re-run the rows whose edge is smaller than the spread — this is where "gross 5bps
   vs 6bps friction" is decided, and it is currently a single opaque number per row.
6. **Volatility-targeted sizing** in the paper book, so a row's return is comparable
   across assets instead of being dollar-sized.
7. **CUSUM / drawdown circuit breaker** on the 12 forward-tier trades and every future one:
   terminate at 1.5× historical max drawdown.

### Tier 3 — provenance depth

8. **Per-row universe declaration** (currently ~30% of rows have one). Without it a
   stranger cannot re-run the backtest, which caps what "PROVEN" can ever mean.
9. **PBO / CSCV.** Genuinely blocked: `research/theory_lab/*sweep*.json` stores only
   `{rank, params, stats}`. CSCV needs a variant × period returns matrix (≥100 variants ×
   ≥96 periods). **The emitter must exist before the gate can.** Building the gate now
   would be exactly the badge-without-a-check the critique objects to.

### What will not be done

- **Not** hard-gating on `PBO > 0.05` today — there is no PBO number to gate on (§9).
- **Not** publishing a Sharpe-hurdle of 3.37 — that conflates Sharpe with a t-statistic
  (§1.7). The t-threshold is the correct form and is what will be used.
- **Not** acting on the 69% zero-PnL or 11% forward win-rate figures until the reviewer
  names the table (§1.3, §1.4). If they are real somewhere, they are a different bug in a
  different pipeline, and I would like to fix that one too.

---

## 4. What the critique gets structurally right

The four-gate pipeline it proposes is sound, and the repo is already shaped like it:

```
raw research → pre-registration (M-107, hypothesis_registry.json)   [built]
             → CPCV + purge/embargo + DSR/PBO                        [DSR built, purge partial, PBO blocked]
             → friction stress (2× spread, worst-case slippage)      [cost_bps_rt only]
             → forward paper (deterministic ledgers)                 [built, 12 trades]
             → authorized capital                                    [0, correctly]
```

The stack is not missing a philosophy — it is missing the *enforcement* of gates 2 and 3,
and the forward sample of gate 4. That is a much better position than the critique's
framing ("research repository") implies.

---

## 5. Answers to the two questions the critique implies

**"Why is authorized capital $0.00?"** Because `money_ready: false` and no row is PROVEN:
forward evidence is 12 trades, and the two worst recent findings — overlapping holds
inflating `t` by 5.3×, and 40 rows publishing `n` with no ledger — were both live until
today. $0 is the correct output of an honest pipeline, not a failure of the strategies.

**"Is buy-and-hold simply better?"** For the headline row, yes: `+36.8%/yr` vs BTC
`+55.8%/yr` over the identical 11.9-year window. That is now printed on the row. The
board's job is to find the rows where that is *not* true, and it currently has 62 of 173
LONG rows claiming to beat their class baseline — against 126 that do not.

---

## 6. Reproduce

```bash
cd .worktrees/hub-headline-source-20261206
python3 tools/strategy_hub.py                    # 296 rows
python3 tools/hub_grounding_check.py             # INV-1 2 · INV-3 0 · STATUS_AT_RISK 0

python3 - <<'PY'
import json, csv, collections
d = json.load(open('docs/strategy_hub/strategies_hub.json'))
S = d['strategies']
tr = [t for s in S for t in ((s.get('evidence') or {}).get('trades') or [])]
print('rows', len(S), 'trades', len(tr))
print(collections.Counter(s['status'] for s in S))
print('zero pnl', sum(1 for t in tr
                     if isinstance(t.get('net_pct'), (int, float)) and t['net_pct'] == 0))
print('tiers', collections.Counter(str(t.get('tier')) for t in tr))
PY
```

---

## 7. Status of the reviewer's specific asks

| ask | disposition |
|---|---|
| Eliminate the 69% zero-PnL bug | **not present in this ledger** (0.00%); needs the source table |
| Point-in-time data, no survivorship bias | partially — `panel_paths.panel_file()` picks longest history; delisted names not handled |
| Pre-registration git-SHA lock | **already built** (M-107, 227 hypotheses); needs ingest enforcement |
| Vol targeting / CUSUM / DD breaker | accepted, Tier 2 |
| 200 non-overlapping forward trades, forward Sharpe ≥ 70% of backtest | accepted as the PROVEN definition; currently 12 forward trades |
| DSR < 0.95 or PBO > 0.05 auto-eliminates | DSR: accepted, Tier 1. PBO: blocked on the returns matrix |

---

## 8. Credit where due

Three of the critique's points landed on real defects and were already in flight today for
independent reasons:

- **label overlap / leakage** — the overlapping-hold `t` inflation fixed in #1530
- **multiple testing** — the 300-trial correction, raised as Tier 1 item 1
- **verdicts as badges** — 40 rows publishing unverifiable `n`, fixed in #1534

The critique's framing that these were never caught is not accurate — #1530 and #1534 are
in `main` as of today — but the emphasis on *enforcement over reporting* is the right one
and shapes Tier 1 above.
